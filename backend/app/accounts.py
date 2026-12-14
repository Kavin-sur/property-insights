"""User accounts, sessions, subscriptions, simulated payments and the admin audit log.

Tables follow APP_USER, SUBSCRIPTION and SIM_PAYMENT in Section 9.2.4 of the specification. Two prototype
differences, because sign-in does not use Firebase here:
- APP_USER stores password_hash in place of firebase_uid (the full design keeps no passwords).
- USER_SESSION holds server-side sessions in place of verified Firebase ID tokens.
APP_USER.status (disable an account) and ADMIN_AUDIT support the keep-in-view admin user management.

Premium is never stored on the account: it is derived from SUBSCRIPTION (status 'active' and the current time
before current_period_end), as the specification requires.

Security choices
- Passwords are hashed with scrypt (Python standard library) and a random 16-byte salt per account.
- A session is a random 256-bit token in an HttpOnly cookie. Only its SHA-256 hash is stored.
- Failed logins are limited per email address and per client address.
- The same error is returned for an unknown email and a wrong password, and an unknown email still pays the
  cost of a hash, so responses do not reveal which accounts exist.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import re
import secrets
import sqlite3
import threading
import time
import uuid
from collections import defaultdict, deque
from datetime import UTC, datetime, timedelta

PLAN_CODE = "premium_monthly"
PREMIUM_PRICE_SGD = 9.90
PERIOD = timedelta(days=30)
SESSION_LONG = timedelta(days=30)  # "Keep me logged in"
SESSION_SHORT = timedelta(hours=12)
MAX_FAILURES, FAILURE_WINDOW = 5, 15 * 60  # per email address
MAX_CLIENT_FAILURES = 30  # per client address: higher, since many people can share one (a campus network)
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_SCRYPT = {"n": 2**14, "r": 8, "p": 1, "dklen": 32}

DDL = """
CREATE TABLE IF NOT EXISTS app_user (
    user_id        TEXT PRIMARY KEY,
    email          TEXT NOT NULL UNIQUE,
    password_hash  TEXT NOT NULL,
    display_name   TEXT,
    role           TEXT NOT NULL DEFAULT 'user' CHECK (role IN ('user', 'admin')),
    status         TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'disabled')),
    created_at     TEXT NOT NULL,
    last_login_at  TEXT
);
CREATE TABLE IF NOT EXISTS user_session (
    token_hash  TEXT PRIMARY KEY,
    user_id     TEXT NOT NULL REFERENCES app_user(user_id),
    created_at  TEXT NOT NULL,
    expires_at  TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS subscription (
    subscription_id       TEXT PRIMARY KEY,
    user_id               TEXT NOT NULL REFERENCES app_user(user_id),
    plan_code             TEXT NOT NULL DEFAULT 'premium_monthly',
    status                TEXT NOT NULL CHECK (status IN ('active', 'expired')),
    current_period_start  TEXT NOT NULL,
    current_period_end    TEXT NOT NULL,
    cancel_requested_at   TEXT,
    created_at            TEXT NOT NULL,
    CHECK (current_period_end > current_period_start),
    UNIQUE (subscription_id, user_id)
);
CREATE UNIQUE INDEX IF NOT EXISTS one_active_subscription ON subscription(user_id) WHERE status = 'active';
CREATE TABLE IF NOT EXISTS sim_payment (
    payment_id       TEXT PRIMARY KEY,
    user_id          TEXT NOT NULL REFERENCES app_user(user_id),
    subscription_id  TEXT,
    request_key      TEXT NOT NULL UNIQUE,
    scenario         TEXT NOT NULL CHECK (scenario IN ('succeed', 'decline', 'error')),
    outcome          TEXT NOT NULL CHECK (outcome IN ('succeeded', 'failed')),
    amount_sgd       REAL NOT NULL CHECK (amount_sgd >= 0),
    created_at       TEXT NOT NULL,
    CHECK (outcome = 'failed' OR subscription_id IS NOT NULL),
    FOREIGN KEY (subscription_id, user_id) REFERENCES subscription(subscription_id, user_id)
);
CREATE TABLE IF NOT EXISTS admin_audit (
    audit_id    TEXT PRIMARY KEY,
    admin_id    TEXT NOT NULL,
    action      TEXT NOT NULL,
    target      TEXT,
    detail      TEXT,
    created_at  TEXT NOT NULL
);
"""

PAYMENT_MESSAGES = {
    "decline": ("payment_declined", "The demonstration payment was declined. Your plan is still Free.", 402),
    "error": ("payment_error", "The payment service did not respond. Nothing was charged. Try again.", 502),
}


class AccountProblem(Exception):
    def __init__(self, code: str, message: str, field: str | None = None, status: int = 400):
        super().__init__(message)
        self.code, self.message, self.field, self.status = code, message, field, status


def now() -> datetime:
    return datetime.now(UTC)


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    key = hashlib.scrypt(password.encode(), salt=salt, **_SCRYPT)
    b64 = lambda b: base64.b64encode(b).decode()  # noqa: E731
    return f"scrypt${_SCRYPT['n']}${_SCRYPT['r']}${_SCRYPT['p']}${b64(salt)}${b64(key)}"


def verify_password(password: str, stored: str) -> bool:
    try:
        _, n, r, p, salt, key = stored.split("$")
        expected = base64.b64decode(key)
        got = hashlib.scrypt(
            password.encode(), salt=base64.b64decode(salt), n=int(n), r=int(r), p=int(p), dklen=len(expected)
        )
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(got, expected)


_DUMMY_HASH = hash_password(secrets.token_urlsafe(16))


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def check_password_rules(password: str, email: str) -> None:
    if len(password) < 8:
        raise AccountProblem("weak_password", "Use at least 8 characters.", "password", 422)
    if len(password) > 128:
        raise AccountProblem("weak_password", "Use 128 characters or fewer.", "password", 422)
    if password.lower() == email.lower() or password.lower() in {"password", "12345678", "password1", "qwerty123"}:
        raise AccountProblem("weak_password", "Choose a password that is harder to guess.", "password", 422)
    if not (re.search(r"[A-Za-z]", password) and re.search(r"\d", password)):
        raise AccountProblem("weak_password", "Use at least one letter and one number.", "password", 422)


class AccountStore:
    def __init__(self, conn: sqlite3.Connection, lock: threading.Lock):
        self._conn, self._lock = conn, lock
        self._conn.executescript(DDL)
        self._failures: dict[str, deque] = defaultdict(deque)

    # ------------------------------------------------------------------ reading
    def _one(self, sql: str, *args) -> dict | None:
        cur = self._conn.execute(sql, args)
        cur.row_factory = sqlite3.Row
        r = cur.fetchone()
        return dict(r) if r else None

    def _active_subscription(self, user_id: str) -> dict | None:
        """The active subscription, if any. Expires it first when its period has ended (Section 9.2.4)."""
        sub = self._one("SELECT * FROM subscription WHERE user_id = ? AND status = 'active'", user_id)
        if sub and datetime.fromisoformat(sub["current_period_end"]) <= now():
            with self._lock, self._conn:
                self._conn.execute(
                    "UPDATE subscription SET status = 'expired' WHERE subscription_id = ?", (sub["subscription_id"],)
                )
            return None
        return sub

    def _public(self, u: dict | None) -> dict | None:
        if u is None:
            return None
        sub = self._active_subscription(u["user_id"])
        cancelled = bool(sub and sub["cancel_requested_at"])
        return {
            "user_id": u["user_id"],
            "email": u["email"],
            "name": u["display_name"] or u["email"].split("@")[0],
            "role": u["role"],
            "plan": "premium" if sub else "free",
            "premium": bool(sub) or u["role"] == "admin",  # admins can see every feature they manage
            "plan_renews_at": sub["current_period_end"] if sub and not cancelled else None,
            "plan_ends_at": sub["current_period_end"] if cancelled else None,
            "status": u["status"],
            "created_at": u["created_at"],
            "last_login_at": u["last_login_at"],
        }

    def get(self, user_id: str) -> dict | None:
        return self._public(self._one("SELECT * FROM app_user WHERE user_id = ?", user_id))

    # ------------------------------------------------------------------ register, login, sessions
    def register(self, email: str, password: str, name: str, role: str = "user") -> dict:
        email = email.strip().lower()
        name = " ".join(name.split())
        if not EMAIL_RE.match(email) or len(email) > 320:
            raise AccountProblem("invalid_email", "Enter a valid email address.", "email", 422)
        if not 1 <= len(name) <= 100:
            raise AccountProblem("invalid_name", "Enter your name (up to 100 characters).", "name", 422)
        check_password_rules(password, email)
        uid = str(uuid.uuid4())
        try:
            with self._lock, self._conn:
                self._conn.execute(
                    "INSERT INTO app_user (user_id, email, password_hash, display_name, role, created_at, last_login_at)"
                    " VALUES (?,?,?,?,?,?,?)",
                    (uid, email, hash_password(password), name, role, now().isoformat(), now().isoformat()),
                )
        except sqlite3.IntegrityError:
            raise AccountProblem(
                "email_taken", "An account with this email already exists. Log in instead.", "email", 409
            ) from None
        return self.get(uid)

    def _throttled(self, keys: list[str]) -> int:
        """Seconds to wait if any key has too many recent failures, else 0."""
        t = time.monotonic()
        wait = 0
        for k in keys:
            q = self._failures[k]
            while q and t - q[0] > FAILURE_WINDOW:
                q.popleft()
            if len(q) >= (MAX_FAILURES if k.startswith("e:") else MAX_CLIENT_FAILURES):
                wait = max(wait, int(FAILURE_WINDOW - (t - q[0])) + 1)
        return wait

    def login(self, email: str, password: str, client: str) -> dict:
        email = email.strip().lower()
        keys = [f"e:{email}", f"c:{client}"]
        wait = self._throttled(keys)
        if wait:
            raise AccountProblem(
                "too_many_attempts",
                f"Too many failed attempts. Try again in {max(1, round(wait / 60))} minutes.",
                None,
                429,
            )
        row = self._one("SELECT * FROM app_user WHERE email = ?", email)
        ok = verify_password(password, row["password_hash"] if row else _DUMMY_HASH) and row is not None
        if not ok:
            for k in keys:
                self._failures[k].append(time.monotonic())
            raise AccountProblem("invalid_credentials", "The email or password is incorrect.", None, 401)
        if row["status"] != "active":
            raise AccountProblem("account_disabled", "This account has been disabled. Contact support.", None, 403)
        for k in keys:
            self._failures.pop(k, None)
        with self._lock, self._conn:
            self._conn.execute(
                "UPDATE app_user SET last_login_at = ? WHERE user_id = ?", (now().isoformat(), row["user_id"])
            )
        return self.get(row["user_id"])

    def start_session(self, user_id: str, remember: bool) -> tuple[str, timedelta]:
        token, t = secrets.token_urlsafe(32), now()
        life = SESSION_LONG if remember else SESSION_SHORT
        with self._lock, self._conn:
            self._conn.execute("DELETE FROM user_session WHERE expires_at < ?", (t.isoformat(),))
            self._conn.execute(
                "INSERT INTO user_session VALUES (?,?,?,?)",
                (token_hash(token), user_id, t.isoformat(), (t + life).isoformat()),
            )
        return token, life

    def end_session(self, token: str | None) -> None:
        if token:
            with self._lock, self._conn:
                self._conn.execute("DELETE FROM user_session WHERE token_hash = ?", (token_hash(token),))

    def user_for_session(self, token: str | None) -> dict | None:
        if not token:
            return None
        r = self._conn.execute(
            "SELECT user_id, expires_at FROM user_session WHERE token_hash = ?", (token_hash(token),)
        ).fetchone()
        if not r or datetime.fromisoformat(r[1]) < now():
            return None
        u = self.get(r[0])
        return u if u and u["status"] == "active" else None

    def change_password(self, user_id: str, current: str, new: str, keep_token: str | None) -> None:
        row = self._one("SELECT * FROM app_user WHERE user_id = ?", user_id)
        if not verify_password(current, row["password_hash"]):
            raise AccountProblem("invalid_credentials", "Your current password is incorrect.", "current_password", 401)
        check_password_rules(new, row["email"])
        with self._lock, self._conn:
            self._conn.execute("UPDATE app_user SET password_hash = ? WHERE user_id = ?", (hash_password(new), user_id))
            # sign out every other device
            self._conn.execute(
                "DELETE FROM user_session WHERE user_id = ? AND token_hash != ?",
                (user_id, token_hash(keep_token or "")),
            )

    # ------------------------------------------------------------------ subscription (simulated payment)
    def _new_subscription(self, user_id: str) -> str:
        """Insert an active subscription for one period. Call inside the lock and a transaction."""
        sid, t = str(uuid.uuid4()), now()
        self._conn.execute(
            "INSERT INTO subscription (subscription_id, user_id, plan_code, status, current_period_start,"
            " current_period_end, created_at) VALUES (?,?,?,?,?,?,?)",
            (sid, user_id, PLAN_CODE, "active", t.isoformat(), (t + PERIOD).isoformat(), t.isoformat()),
        )
        return sid

    def pay(self, user_id: str, request_key: str, scenario: str) -> dict:
        """One simulated payment attempt. A retry with the same request_key returns the first result."""
        earlier = self._one("SELECT * FROM sim_payment WHERE request_key = ?", request_key)
        if earlier:
            if earlier["user_id"] != user_id:
                raise AccountProblem("request_key_used", "This payment request was already used.", None, 409)
            if earlier["outcome"] == "succeeded":
                return self.get(user_id)
            code, msg, status = PAYMENT_MESSAGES[earlier["scenario"]]
            raise AccountProblem(code, msg, None, status)
        active = self._active_subscription(user_id)
        if active and not active["cancel_requested_at"]:
            raise AccountProblem("already_premium", "You already have Premium.", None, 409)
        t = now().isoformat()
        with self._lock, self._conn:
            if scenario == "succeed":
                if active:  # cancelled but still running: the payment resumes renewal of the same period
                    self._conn.execute(
                        "UPDATE subscription SET cancel_requested_at = NULL WHERE subscription_id = ?",
                        (active["subscription_id"],),
                    )
                    sid = active["subscription_id"]
                else:
                    sid = self._new_subscription(user_id)
                outcome = "succeeded"
            else:
                sid, outcome = None, "failed"
            self._conn.execute(
                "INSERT INTO sim_payment VALUES (?,?,?,?,?,?,?,?)",
                (str(uuid.uuid4()), user_id, sid, request_key, scenario, outcome, PREMIUM_PRICE_SGD, t),
            )
        if outcome == "failed":
            code, msg, status = PAYMENT_MESSAGES[scenario]
            raise AccountProblem(code, msg, None, status)
        return self.get(user_id)

    def cancel(self, user_id: str) -> dict:
        """Stops renewal. Premium continues until current_period_end."""
        active = self._active_subscription(user_id)
        if not active or active["cancel_requested_at"]:
            raise AccountProblem("not_subscribed", "There is no active subscription to cancel.", None, 409)
        with self._lock, self._conn:
            self._conn.execute(
                "UPDATE subscription SET cancel_requested_at = ? WHERE subscription_id = ?",
                (now().isoformat(), active["subscription_id"]),
            )
        return self.get(user_id)

    def payments(self, user_id: str, limit: int = 5) -> list[dict]:
        rows = self._conn.execute(
            "SELECT scenario, outcome, amount_sgd, created_at FROM sim_payment WHERE user_id = ?"
            " ORDER BY created_at DESC LIMIT ?",
            (user_id, limit),
        ).fetchall()
        return [dict(zip(["scenario", "outcome", "amount_sgd", "created_at"], r, strict=True)) for r in rows]

    # ------------------------------------------------------------------ admin
    def list_users(self) -> list[dict]:
        cur = self._conn.execute("SELECT * FROM app_user ORDER BY created_at DESC")
        cur.row_factory = sqlite3.Row
        return [self._public(dict(r)) for r in cur.fetchall()]

    def admin_update(self, admin: dict, user_id: str, changes: dict) -> dict:
        target = self.get(user_id)
        if target is None:
            raise AccountProblem("not_found", "Account not found.", None, 404)
        if user_id == admin["user_id"] and (changes.get("role") == "user" or changes.get("status") == "disabled"):
            raise AccountProblem(
                "self_change", "You cannot remove your own admin access or disable yourself.", None, 409
            )
        with self._lock, self._conn:
            if "role" in changes:
                self._conn.execute("UPDATE app_user SET role = ? WHERE user_id = ?", (changes["role"], user_id))
            if "status" in changes:
                self._conn.execute("UPDATE app_user SET status = ? WHERE user_id = ?", (changes["status"], user_id))
                if changes["status"] == "disabled":
                    self._conn.execute("DELETE FROM user_session WHERE user_id = ?", (user_id,))
        if "plan" in changes:
            active = self._active_subscription(user_id)
            with self._lock, self._conn:
                if changes["plan"] == "premium" and not active:
                    self._new_subscription(user_id)  # granted by an admin: no payment record
                elif changes["plan"] == "free" and active:
                    self._conn.execute(
                        "UPDATE subscription SET status = 'expired' WHERE subscription_id = ?",
                        (active["subscription_id"],),
                    )
        self.audit(admin, "update_user", target["email"], ", ".join(f"{k}={v}" for k, v in changes.items()))
        return self.get(user_id)

    def audit(self, admin: dict, action: str, target: str | None, detail: str | None) -> None:
        with self._lock, self._conn:
            self._conn.execute(
                "INSERT INTO admin_audit VALUES (?,?,?,?,?,?)",
                (str(uuid.uuid4()), admin["email"], action, target, detail, now().isoformat()),
            )

    def audit_log(self, limit: int = 20) -> list[dict]:
        rows = self._conn.execute(
            "SELECT admin_id, action, target, detail, created_at FROM admin_audit ORDER BY created_at DESC LIMIT ?",
            (limit,),
        ).fetchall()
        return [dict(zip(["admin", "action", "target", "detail", "created_at"], r, strict=True)) for r in rows]

    def counts(self) -> dict:
        users, admins = self._conn.execute("SELECT COUNT(*), SUM(role = 'admin') FROM app_user").fetchone()
        premium = self._conn.execute(
            "SELECT COUNT(*) FROM subscription WHERE status = 'active' AND current_period_end > ?", (now().isoformat(),)
        ).fetchone()[0]
        pay = self._conn.execute("SELECT COUNT(*), SUM(outcome = 'failed') FROM sim_payment").fetchone()
        return {
            "users": users,
            "admins": admins or 0,
            "premium": premium,
            "payments": pay[0],
            "failed_payments": pay[1] or 0,
        }

    def ensure_admin(self, email: str, password: str, name: str = "Admin") -> None:
        """Create the bootstrap admin from environment variables if it does not exist yet."""
        row = self._one("SELECT * FROM app_user WHERE email = ?", email.strip().lower())
        if row is None:
            self.register(email, password, name, role="admin")
        elif row["role"] != "admin":
            with self._lock, self._conn:
                self._conn.execute("UPDATE app_user SET role = 'admin' WHERE user_id = ?", (row["user_id"],))
