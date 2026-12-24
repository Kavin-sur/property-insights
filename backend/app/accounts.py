"""User accounts, email verification, profiles, sessions, subscriptions, simulated payments and the admin audit log.

Tables: APP_USER, USER_PROFILE, EMAIL_CODE, USER_SESSION, SUBSCRIPTION, SIM_PAYMENT and ADMIN_AUDIT (Section 9.2).

Creating an account follows the usual three steps of a real product:
1. The visitor enters an email address. A 6-digit code is emailed to it. The response is the same whether or not
   the address already has an account (an existing owner is emailed a notice instead of a code), so the form
   cannot be used to find out who is registered.
2. The visitor enters the code. Only its keyed hash is stored; it expires after 15 minutes, can be tried 5 times and
   is used once. A correct code returns a short-lived sign-up ticket.
3. With the ticket, the visitor sets a password and fills in the profile. Only now is APP_USER created, with
   email_verified_at set, so every account has a verified address.
Forgotten passwords are reset the same way with a code sent to the account's address.

Premium is never stored on the account: it is derived from SUBSCRIPTION (status 'active' and the current time
before current_period_end).

Security choices
- Passwords are hashed with scrypt (Python standard library) and a random 16-byte salt per account.
- A session is a random 256-bit token in an HttpOnly cookie. Only its SHA-256 hash is stored.
- Failed logins, code requests and code attempts are limited per email address and per client address.
- The same error is returned for an unknown email and a wrong password, and an unknown email still pays the
  cost of a hash, so responses do not reveal which accounts exist.
- Deleting an account removes the profile, sessions and predictions and anonymises the account row; payment records
  are kept without personal details.
"""

from __future__ import annotations

import base64
import contextlib
import hashlib
import hmac
import json
import os
import re
import secrets
import sqlite3
import threading
import time
import uuid
from collections import defaultdict, deque
from datetime import UTC, datetime, timedelta

from . import mailer
from .settings import BUDGETS as BUDGET_BANDS
from .settings import PREMIUM_PERIOD as PERIOD
from .settings import PREMIUM_PRICE_SGD

PLAN_CODE = "premium_monthly"
SESSION_LONG = timedelta(days=30)  # "Keep me logged in"
SESSION_SHORT = timedelta(hours=12)
MAX_FAILURES, FAILURE_WINDOW = 5, 15 * 60  # per email address
MAX_CLIENT_FAILURES = 30  # per client address: higher, since many people can share one (a campus network)
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_SCRYPT = {"n": 2**14, "r": 8, "p": 1, "dklen": 32}
SUPPORT_CODE_MINUTES = 60  # a reset started by an admin: the user may not be at their inbox
CODE_MINUTES = 15  # how long an emailed code works
CODE_ATTEMPTS = 5  # wrong tries before a new code is needed
TICKET_MINUTES = 30  # time to finish the sign-up form after the email is verified
RESEND_SECONDS = 60  # wait before another code can be sent to the same address
MAX_CODES_PER_HOUR = 5  # per email address
MAX_CLIENT_CODES_PER_HOUR = 30  # per client address
# a stable secret keys the code hashes; without one, codes simply stop working after a restart (they expire anyway)
_CODE_KEY = (os.environ.get("SECRET_KEY") or secrets.token_hex(32)).encode()

# profile choices (USER_PROFILE); the dashboard uses them to decide what to show
AGE_RANGES = ["18-20", "21-29", "30-34", "35-44", "45-54", "55-64", "65+"]
MARITAL = ["single", "engaged", "married", "divorced", "widowed"]
GENDERS = ["female", "male", "other", "prefer_not_to_say"]
HOUSEHOLD = ["1", "2", "3", "4", "5+"]
INTENTS = ["buying", "selling", "investing", "exploring"]
BUDGETS = [code for code, _, _ in BUDGET_BANDS] + ["not_sure"]
MAX_TOWNS = 6

DDL = """
CREATE TABLE IF NOT EXISTS app_user (
    user_id        TEXT PRIMARY KEY,
    email          TEXT NOT NULL UNIQUE,
    password_hash  TEXT NOT NULL,
    display_name   TEXT,
    role           TEXT NOT NULL DEFAULT 'user' CHECK (role IN ('user', 'admin')),
    status         TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'disabled', 'deleted')),
    email_verified_at TEXT NOT NULL,
    created_at     TEXT NOT NULL,
    last_login_at  TEXT
);
CREATE TABLE IF NOT EXISTS user_profile (
    user_id          TEXT PRIMARY KEY REFERENCES app_user(user_id),
    age_range        TEXT NOT NULL CHECK (age_range IN ('18-20','21-29','30-34','35-44','45-54','55-64','65+')),
    marital_status   TEXT NOT NULL CHECK (marital_status IN ('single','engaged','married','divorced','widowed')),
    gender           TEXT NOT NULL CHECK (gender IN ('female','male','other','prefer_not_to_say')),
    household_size   TEXT NOT NULL CHECK (household_size IN ('1','2','3','4','5+')),
    intent           TEXT NOT NULL CHECK (intent IN ('buying','selling','investing','exploring')),
    budget_range     TEXT NOT NULL CHECK (budget_range IN ('under_400k','400k_600k','600k_800k','800k_1m','over_1m','not_sure')),
    towns            TEXT NOT NULL,
    flat_types       TEXT NOT NULL,
    marketing_opt_in INTEGER NOT NULL DEFAULT 0 CHECK (marketing_opt_in IN (0, 1)),
    terms_accepted_at TEXT NOT NULL,
    updated_at       TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS email_code (
    code_id            TEXT PRIMARY KEY,
    email              TEXT NOT NULL,
    purpose            TEXT NOT NULL CHECK (purpose IN ('signup', 'reset')),
    code_hash          TEXT NOT NULL,
    attempts           INTEGER NOT NULL DEFAULT 0 CHECK (attempts >= 0),
    expires_at         TEXT NOT NULL,
    verified_at        TEXT,
    ticket_hash        TEXT UNIQUE,
    ticket_expires_at  TEXT,
    used_at            TEXT,
    created_at         TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS email_code_lookup ON email_code(email, purpose, created_at);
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
    "decline": ("payment_declined", "The payment was declined. Nothing was charged and your plan is still Free.", 402),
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


def code_hash(email: str, purpose: str, code: str) -> str:
    return hmac.new(_CODE_KEY, f"{purpose}:{email}:{code}".encode(), hashlib.sha256).hexdigest()


def new_code() -> str:
    return f"{secrets.randbelow(10**6):06d}"


class AccountStore:
    def __init__(self, conn: sqlite3.Connection, lock: threading.Lock):
        self._conn, self._lock = conn, lock
        cols = {r[1] for r in self._conn.execute("PRAGMA table_info(app_user)")}
        if cols and "email_verified_at" not in cols:
            # A database from before email verification: its accounts were never verified, so start again.
            self._conn.executescript(
                "DROP TABLE IF EXISTS saved_prediction; DROP TABLE IF EXISTS prediction_detail;"
                " DROP TABLE IF EXISTS future_prediction; DROP TABLE IF EXISTS prediction;"
                " DROP TABLE IF EXISTS sim_payment; DROP TABLE IF EXISTS subscription;"
                " DROP TABLE IF EXISTS user_session; DROP TABLE IF EXISTS app_user;"
            )
        self._conn.executescript(DDL)
        self._failures: dict[str, deque] = defaultdict(deque)
        self._sends: dict[str, deque] = defaultdict(deque)

    # ------------------------------------------------------------------ reading
    def _one(self, sql: str, *args) -> dict | None:
        cur = self._conn.execute(sql, args)
        cur.row_factory = sqlite3.Row
        r = cur.fetchone()
        return dict(r) if r else None

    def _active_subscription(self, user_id: str) -> dict | None:
        """The active subscription, if any (Section 9.2.4). When its period has ended it expires if the user
        cancelled, and otherwise renews month by month up to today, with one simulated payment per month."""
        sql = "SELECT * FROM subscription WHERE user_id = ? AND status = 'active'"
        sub = self._one(sql, user_id)
        if sub is None or datetime.fromisoformat(sub["current_period_end"]) > now():
            return sub
        with self._lock, self._conn:
            sub = self._one(sql, user_id)  # read again: another request may have just handled it
            if sub is None or datetime.fromisoformat(sub["current_period_end"]) > now():
                return sub
            sid = sub["subscription_id"]
            if sub["cancel_requested_at"]:
                self._conn.execute("UPDATE subscription SET status = 'expired' WHERE subscription_id = ?", (sid,))
                return None
            # Premium granted by an admin has no payments, so it renews without adding any
            paid = self._one(
                "SELECT 1 AS x FROM sim_payment WHERE subscription_id = ? AND outcome = 'succeeded' LIMIT 1", sid
            )
            start = datetime.fromisoformat(sub["current_period_start"])
            end = datetime.fromisoformat(sub["current_period_end"])
            while end <= now():
                if paid:
                    self._record_payment(user_id, sid, f"renewal:{sid}:{end.date()}", "succeed", "succeeded", end)
                start, end = end, end + PERIOD
            self._conn.execute(
                "UPDATE subscription SET current_period_start = ?, current_period_end = ? WHERE subscription_id = ?",
                (start.isoformat(), end.isoformat(), sid),
            )
        return self._one(sql, user_id)

    def _record_payment(self, user_id, sid, key, scenario, outcome, at: datetime) -> None:
        """Add a simulated payment. Call inside the lock and a transaction."""
        self._conn.execute(
            "INSERT INTO sim_payment VALUES (?,?,?,?,?,?,?,?)",
            (str(uuid.uuid4()), user_id, sid, key, scenario, outcome, PREMIUM_PRICE_SGD, at.isoformat()),
        )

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
            "email_verified": bool(u["email_verified_at"]),
            "created_at": u["created_at"],
            "last_login_at": u["last_login_at"],
            "profile": self.profile(u["user_id"]),
        }

    def get(self, user_id: str) -> dict | None:
        return self._public(self._one("SELECT * FROM app_user WHERE user_id = ?", user_id))

    # ------------------------------------------------------------------ profile
    def profile(self, user_id: str) -> dict | None:
        p = self._one("SELECT * FROM user_profile WHERE user_id = ?", user_id)
        if p is None:
            return None
        p["towns"], p["flat_types"] = json.loads(p["towns"]), json.loads(p["flat_types"])
        p["marketing_opt_in"] = bool(p["marketing_opt_in"])
        p.pop("user_id")
        return p

    @staticmethod
    def check_profile(p: dict, valid_towns: set[str], valid_flat_types: set[str]) -> dict:
        """Check every profile field against its list of choices. Returns the cleaned profile."""
        choices = {
            "age_range": AGE_RANGES,
            "marital_status": MARITAL,
            "gender": GENDERS,
            "household_size": HOUSEHOLD,
            "intent": INTENTS,
            "budget_range": BUDGETS,
        }
        out = {}
        for k, allowed in choices.items():
            if p.get(k) not in allowed:
                raise AccountProblem("invalid_profile", "Choose one of the options.", k, 422)
            out[k] = p[k]
        towns = list(dict.fromkeys(t.strip().upper() for t in p.get("towns") or []))
        if not 1 <= len(towns) <= MAX_TOWNS or any(t not in valid_towns for t in towns):
            raise AccountProblem("invalid_profile", f"Choose 1 to {MAX_TOWNS} towns from the list.", "towns", 422)
        types = list(dict.fromkeys(p.get("flat_types") or []))
        if len(types) > len(valid_flat_types) or any(t not in valid_flat_types for t in types):
            raise AccountProblem("invalid_profile", "Choose flat types from the list.", "flat_types", 422)
        out["towns"], out["flat_types"] = towns, types
        out["marketing_opt_in"] = bool(p.get("marketing_opt_in"))
        return out

    def _write_profile(self, user_id: str, p: dict, terms_at: str | None = None) -> None:
        t = now().isoformat()
        self._conn.execute(
            "INSERT INTO user_profile (user_id, age_range, marital_status, gender, household_size, intent, budget_range,"
            " towns, flat_types, marketing_opt_in, terms_accepted_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)"
            " ON CONFLICT(user_id) DO UPDATE SET age_range=excluded.age_range, marital_status=excluded.marital_status,"
            " gender=excluded.gender, household_size=excluded.household_size, intent=excluded.intent,"
            " budget_range=excluded.budget_range, towns=excluded.towns, flat_types=excluded.flat_types,"
            " marketing_opt_in=excluded.marketing_opt_in, updated_at=excluded.updated_at",
            (
                user_id,
                p["age_range"],
                p["marital_status"],
                p["gender"],
                p["household_size"],
                p["intent"],
                p["budget_range"],
                json.dumps(p["towns"]),
                json.dumps(p["flat_types"]),
                int(p["marketing_opt_in"]),
                terms_at or t,
                t,
            ),
        )

    def update_profile(self, user_id: str, name: str, p: dict) -> dict:
        name = " ".join(name.split())
        if not 1 <= len(name) <= 100:
            raise AccountProblem("invalid_name", "Enter your name (up to 100 characters).", "name", 422)
        with self._lock, self._conn:
            self._conn.execute("UPDATE app_user SET display_name = ? WHERE user_id = ?", (name, user_id))
            self._write_profile(user_id, p)
        return self.get(user_id)

    # ------------------------------------------------------------------ emailed codes (sign-up and reset)
    def _send_allowed(self, email: str, client: str) -> None:
        """Refuse when the same address or client asked for too many codes recently."""
        t = time.monotonic()
        for key, limit in ((f"e:{email}", MAX_CODES_PER_HOUR), (f"c:{client}", MAX_CLIENT_CODES_PER_HOUR)):
            q = self._sends[key]
            while q and t - q[0] > 3600:
                q.popleft()
            if len(q) >= limit:
                raise AccountProblem(
                    "too_many_codes", "Too many codes were requested. Try again in an hour.", "email", 429
                )
        last = self._sends[f"e:{email}"]
        if last and t - last[-1] < RESEND_SECONDS:
            wait = int(RESEND_SECONDS - (t - last[-1])) + 1
            raise AccountProblem("resend_wait", f"Wait {wait} seconds before asking for another code.", "email", 429)
        self._sends[f"e:{email}"].append(t)
        self._sends[f"c:{client}"].append(t)

    def _issue_code(self, email: str, purpose: str, minutes: int = CODE_MINUTES) -> str:
        code, t = new_code(), now()
        with self._lock, self._conn:
            # a new code replaces any earlier one for the same address and purpose
            self._conn.execute(
                "UPDATE email_code SET used_at = ? WHERE email = ? AND purpose = ? AND used_at IS NULL",
                (t.isoformat(), email, purpose),
            )
            self._conn.execute(
                "INSERT INTO email_code (code_id, email, purpose, code_hash, expires_at, created_at) VALUES (?,?,?,?,?,?)",
                (
                    str(uuid.uuid4()),
                    email,
                    purpose,
                    code_hash(email, purpose, code),
                    (t + timedelta(minutes=minutes)).isoformat(),
                    t.isoformat(),
                ),
            )
        return code

    def _check_code(self, email: str, purpose: str, code: str) -> dict:
        """The code row if `code` is right. Counts wrong tries; a used, expired or over-tried code fails."""
        row = self._one(
            "SELECT * FROM email_code WHERE email = ? AND purpose = ? AND used_at IS NULL AND verified_at IS NULL"
            " ORDER BY created_at DESC LIMIT 1",
            email,
            purpose,
        )
        if row is None or datetime.fromisoformat(row["expires_at"]) < now():
            raise AccountProblem("code_expired", "This code has expired. Ask for a new one.", "code", 410)
        if row["attempts"] >= CODE_ATTEMPTS:
            raise AccountProblem("too_many_attempts", "Too many wrong codes. Ask for a new one.", "code", 429)
        if not hmac.compare_digest(row["code_hash"], code_hash(email, purpose, code.strip())):
            with self._lock, self._conn:
                self._conn.execute("UPDATE email_code SET attempts = attempts + 1 WHERE code_id = ?", (row["code_id"],))
            left = CODE_ATTEMPTS - row["attempts"] - 1
            msg = (
                f"That code is not right. {left} {'try' if left == 1 else 'tries'} left."
                if left
                else "That code is not right. Ask for a new one."
            )
            raise AccountProblem("invalid_code", msg, "code", 400)
        return row

    @staticmethod
    def _clean_email(email: str) -> str:
        email = email.strip().lower()
        if not EMAIL_RE.match(email) or len(email) > 254:
            raise AccountProblem("invalid_email", "Enter a valid email address.", "email", 422)
        return email

    def exists(self, email: str) -> bool:
        return self._one("SELECT 1 AS x FROM app_user WHERE email = ?", email.strip().lower()) is not None

    def signup_start(self, email: str, client: str) -> dict:
        """Step 1: email a code, or tell an existing owner they already have an account. Same answer either way."""
        email = self._clean_email(email)
        self._send_allowed(email, client)
        existing = self._one("SELECT status FROM app_user WHERE email = ?", email)
        try:
            if existing:
                mailer.already_registered(email)
            else:
                mailer.signup_code(email, self._issue_code(email, "signup"), CODE_MINUTES)
        except mailer.MailError as e:
            raise AccountProblem(
                "mail_failed", "We could not send the email just now. Try again in a minute.", "email", 502
            ) from e
        return {"email": email, "resend_after": RESEND_SECONDS, "expires_in_minutes": CODE_MINUTES}

    def signup_verify(self, email: str, code: str) -> dict:
        """Step 2: a correct code returns a sign-up ticket for finishing the form."""
        email = self._clean_email(email)
        row = self._check_code(email, "signup", code)
        ticket, t = secrets.token_urlsafe(32), now()
        with self._lock, self._conn:
            self._conn.execute(
                "UPDATE email_code SET verified_at = ?, ticket_hash = ?, ticket_expires_at = ? WHERE code_id = ?",
                (
                    t.isoformat(),
                    token_hash(ticket),
                    (t + timedelta(minutes=TICKET_MINUTES)).isoformat(),
                    row["code_id"],
                ),
            )
        return {"email": email, "signup_ticket": ticket, "expires_in_minutes": TICKET_MINUTES}

    def signup_complete(self, ticket: str, name: str, password: str, profile: dict) -> dict:
        """Step 3: create the account for the verified address, with its profile. The ticket works once."""
        row = self._one("SELECT * FROM email_code WHERE ticket_hash = ? AND purpose = 'signup'", token_hash(ticket))
        if row is None or row["used_at"] or datetime.fromisoformat(row["ticket_expires_at"]) < now():
            raise AccountProblem(
                "ticket_expired", "Your email check has expired. Start again with your email address.", None, 410
            )
        email = row["email"]
        name = " ".join(name.split())
        if not 1 <= len(name) <= 100:
            raise AccountProblem("invalid_name", "Enter your name (up to 100 characters).", "name", 422)
        check_password_rules(password, email)
        uid, t = str(uuid.uuid4()), now().isoformat()
        try:
            with self._lock, self._conn:
                self._conn.execute(
                    "INSERT INTO app_user (user_id, email, password_hash, display_name, role, email_verified_at,"
                    " created_at, last_login_at) VALUES (?,?,?,?,?,?,?,?)",
                    (uid, email, hash_password(password), name, "user", row["verified_at"], t, t),
                )
                self._write_profile(uid, profile, terms_at=t)
                self._conn.execute("UPDATE email_code SET used_at = ? WHERE code_id = ?", (t, row["code_id"]))
        except sqlite3.IntegrityError:
            raise AccountProblem(
                "email_taken", "An account with this email already exists. Log in instead.", "email", 409
            ) from None
        with contextlib.suppress(mailer.MailError):  # the main action already happened
            mailer.welcome(email, name)
        return self.get(uid)

    def forgot_password(self, email: str, client: str) -> dict:
        """Email a reset code if an active account has this address. The answer never says whether it does."""
        email = self._clean_email(email)
        self._send_allowed(email, client)
        row = self._one("SELECT status FROM app_user WHERE email = ?", email)
        if row and row["status"] == "active":
            try:
                mailer.reset_code(email, self._issue_code(email, "reset"), CODE_MINUTES)
            except mailer.MailError as e:
                raise AccountProblem(
                    "mail_failed", "We could not send the email just now. Try again in a minute.", "email", 502
                ) from e
        return {"email": email, "resend_after": RESEND_SECONDS, "expires_in_minutes": CODE_MINUTES}

    def reset_password(self, email: str, code: str, new: str) -> None:
        email = self._clean_email(email)
        row = self._check_code(email, "reset", code)
        user = self._one("SELECT * FROM app_user WHERE email = ? AND status = 'active'", email)
        if user is None:  # the account was disabled after the code was sent
            raise AccountProblem("code_expired", "This code has expired. Ask for a new one.", "code", 410)
        check_password_rules(new, email)
        t = now().isoformat()
        with self._lock, self._conn:
            self._conn.execute(
                "UPDATE app_user SET password_hash = ? WHERE user_id = ?", (hash_password(new), user["user_id"])
            )
            self._conn.execute("DELETE FROM user_session WHERE user_id = ?", (user["user_id"],))
            self._conn.execute(
                "UPDATE email_code SET verified_at = ?, used_at = ? WHERE code_id = ?", (t, t, row["code_id"])
            )
        self._failures.pop(f"e:{email}", None)
        with contextlib.suppress(mailer.MailError):
            mailer.password_changed(email)

    # ------------------------------------------------------------------ accounts created without the email flow
    def register(self, email: str, password: str, name: str, role: str = "user") -> dict:
        """Create an account directly. Used only for the bootstrap admin, whose address comes from the server's
        configuration, and by tests. Visitors always go through signup_start, signup_verify and signup_complete."""
        email = self._clean_email(email)
        name = " ".join(name.split())
        check_password_rules(password, email)
        uid, t = str(uuid.uuid4()), now().isoformat()
        with self._lock, self._conn:
            self._conn.execute(
                "INSERT INTO app_user (user_id, email, password_hash, display_name, role, email_verified_at, created_at,"
                " last_login_at) VALUES (?,?,?,?,?,?,?,?)",
                (uid, email, hash_password(password), name, role, t, t, t),
            )
        return self.get(uid)

    def _throttled(self, keys: list[str]) -> int:
        """Seconds to wait if any key has too many recent failures, else 0."""
        t = time.monotonic()
        wait = 0
        for k in keys:
            q = self._failures[k]
            while q and t - q[0] > FAILURE_WINDOW:
                q.popleft()
            if len(q) >= (MAX_CLIENT_FAILURES if k.startswith("c:") else MAX_FAILURES):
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
        row = self._one("SELECT * FROM app_user WHERE email = ? AND status != 'deleted'", email)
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

    def _confirm_password(self, row: dict, password: str, message: str, field: str) -> None:
        """Check the password again before a sensitive change, with the same limit on wrong tries as logging in."""
        key = f"p:{row['user_id']}"
        if self._throttled([key]):
            raise AccountProblem(
                "too_many_attempts", f"Too many wrong tries. Try again in {FAILURE_WINDOW // 60} minutes.", field, 429
            )
        if not verify_password(password, row["password_hash"]):
            self._failures[key].append(time.monotonic())
            raise AccountProblem("invalid_credentials", message, field, 401)
        self._failures.pop(key, None)

    def change_password(self, user_id: str, current: str, new: str, keep_token: str | None) -> None:
        row = self._one("SELECT * FROM app_user WHERE user_id = ?", user_id)
        self._confirm_password(row, current, "Your current password is incorrect.", "current_password")
        check_password_rules(new, row["email"])
        with self._lock, self._conn:
            self._conn.execute("UPDATE app_user SET password_hash = ? WHERE user_id = ?", (hash_password(new), user_id))
            # sign out every other device
            self._conn.execute(
                "DELETE FROM user_session WHERE user_id = ? AND token_hash != ?",
                (user_id, token_hash(keep_token or "")),
            )
        with contextlib.suppress(mailer.MailError):
            mailer.password_changed(row["email"])

    def delete_account(self, user_id: str, password: str) -> None:
        """Remove the user's personal data. Predictions, bookmarks, profile and sessions go; the account row is kept
        only as an anonymous record so payment history stays consistent."""
        row = self._one("SELECT * FROM app_user WHERE user_id = ?", user_id)
        self._confirm_password(row, password, "Your password is incorrect.", "password")
        if (
            row["role"] == "admin"
            and self._conn.execute(
                "SELECT COUNT(*) FROM app_user WHERE role = 'admin' AND status = 'active'"
            ).fetchone()[0]
            <= 1
        ):
            raise AccountProblem("last_admin", "The last admin account cannot be deleted.", None, 409)
        self._erase(user_id)

    def _erase(self, user_id: str) -> None:
        with self._lock, self._conn:
            for sql in (
                "DELETE FROM saved_prediction WHERE user_id = ?",
                "DELETE FROM prediction_detail WHERE prediction_id IN (SELECT prediction_id FROM prediction WHERE user_id = ?)",
                "DELETE FROM future_prediction WHERE prediction_id IN (SELECT prediction_id FROM prediction WHERE user_id = ?)",
                "DELETE FROM prediction WHERE user_id = ?",
                "DELETE FROM user_property WHERE user_id = ?",
                "DELETE FROM user_profile WHERE user_id = ?",
                "DELETE FROM user_session WHERE user_id = ?",
                "DELETE FROM email_code WHERE email = (SELECT email FROM app_user WHERE user_id = ?)",
            ):
                self._conn.execute(sql, (user_id,))
            self._conn.execute(
                "UPDATE subscription SET status = 'expired' WHERE user_id = ? AND status = 'active'", (user_id,)
            )
            self._conn.execute(
                "UPDATE app_user SET email = ?, display_name = NULL, password_hash = ?, status = 'deleted', role = 'user'"
                " WHERE user_id = ?",
                (f"deleted-{user_id}@deleted.invalid", hash_password(secrets.token_urlsafe(16)), user_id),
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
        # A cancelled plan that is still running is already paid for: it is resumed, not bought again.
        if self._active_subscription(user_id):
            raise AccountProblem("already_premium", "You already have Premium.", None, 409)
        outcome = "succeeded" if scenario == "succeed" else "failed"
        try:
            with self._lock, self._conn:
                sid = self._new_subscription(user_id) if outcome == "succeeded" else None
                self._record_payment(user_id, sid, request_key, scenario, outcome, now())
        except sqlite3.IntegrityError:  # two requests at once: only the first may create the subscription
            raise AccountProblem("already_premium", "You already have Premium.", None, 409) from None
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

    def resume(self, user_id: str) -> dict:
        """Undo a cancellation before the period ends. Nothing is paid now: the current month is already paid for."""
        active = self._active_subscription(user_id)
        if not active or not active["cancel_requested_at"]:
            raise AccountProblem("nothing_to_resume", "There is no cancelled subscription to resume.", None, 409)
        with self._lock, self._conn:
            self._conn.execute(
                "UPDATE subscription SET cancel_requested_at = NULL WHERE subscription_id = ?",
                (active["subscription_id"],),
            )
        return self.get(user_id)

    def payments(self, user_id: str, limit: int = 12) -> list[dict]:
        rows = self._conn.execute(
            "SELECT scenario, outcome, amount_sgd, created_at FROM sim_payment WHERE user_id = ?"
            " ORDER BY created_at DESC LIMIT ?",
            (user_id, limit),
        ).fetchall()
        return [dict(zip(["scenario", "outcome", "amount_sgd", "created_at"], r, strict=True)) for r in rows]

    # ------------------------------------------------------------------ admin
    def list_users(self) -> list[dict]:
        cur = self._conn.execute("SELECT * FROM app_user WHERE status != 'deleted' ORDER BY created_at DESC")
        cur.row_factory = sqlite3.Row
        return [self._public(dict(r)) for r in cur.fetchall()]

    def admin_update(self, admin: dict, user_id: str, changes: dict) -> dict:
        target = self._target(user_id)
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

    def _target(self, user_id: str) -> dict:
        target = self.get(user_id)
        if target is None or target["status"] == "deleted":
            raise AccountProblem("not_found", "Account not found.", None, 404)
        return target

    def admin_view(self, user_id: str) -> dict:
        """One account with everything an admin needs to support it. Never includes the password or its hash."""
        user, t = self._target(user_id), now().isoformat()
        sub = self._active_subscription(user_id)
        paid = sub and self._one(
            "SELECT 1 AS x FROM sim_payment WHERE subscription_id = ? AND outcome = 'succeeded'",
            sub["subscription_id"],
        )
        sessions = self._conn.execute(
            "SELECT COUNT(*) FROM user_session WHERE user_id = ? AND expires_at > ?", (user_id, t)
        ).fetchone()[0]
        row = self._one("SELECT email_verified_at FROM app_user WHERE user_id = ?", user_id)
        return {
            "user": user | {"email_verified_at": row["email_verified_at"]},
            "subscription": sub
            and {
                "started_at": sub["created_at"],
                "period_end": sub["current_period_end"],
                "renews": not sub["cancel_requested_at"],
                "source": "paid" if paid else "granted",
            },
            "sessions": sessions,
            "payments": self.payments(user_id),
            "history": self._history(user["email"]),
        }

    def _history(self, email: str, limit: int = 20) -> list[dict]:
        """Admin actions on one account, including those made under addresses it had before."""
        emails, current = [email], email
        while row := self._one(
            "SELECT target FROM admin_audit WHERE action = 'change_email' AND detail = ?"
            " ORDER BY created_at DESC LIMIT 1",
            f"new address {current}",
        ):
            if row["target"] in emails:
                break
            current = row["target"]
            emails.append(current)
        rows = self._conn.execute(
            "SELECT admin_id, action, detail, created_at FROM admin_audit"  # noqa: S608
            f" WHERE target IN ({','.join('?' * len(emails))}) ORDER BY created_at DESC LIMIT ?",
            (*emails, limit),
        ).fetchall()
        return [dict(zip(["admin", "action", "detail", "created_at"], r, strict=True)) for r in rows]

    def admin_edit(self, admin: dict, user_id: str, name: str, email: str, profile: dict | None) -> dict:
        """Correct a user's name, email address or profile answers. The log names the fields, not the answers."""
        target = self._target(user_id)
        name, email = " ".join(name.split()), self._clean_email(email)
        if not 1 <= len(name) <= 100:
            raise AccountProblem("invalid_name", "Enter a name (up to 100 characters).", "name", 422)
        moved = email != target["email"]
        if moved and user_id == admin["user_id"]:
            raise AccountProblem("self_change", "You cannot change your own email address here.", "email", 409)
        old = target["profile"]
        if profile and not (old and old["marketing_opt_in"]):
            profile = profile | {"marketing_opt_in": False}  # only the user can agree to market emails
        fields = [k.replace("_", " ") for k in profile or {} if not old or profile[k] != old[k]]
        if name != target["name"]:
            fields.insert(0, "name")
        try:
            with self._lock, self._conn:
                self._conn.execute("UPDATE app_user SET display_name = ? WHERE user_id = ?", (name, user_id))
                if profile and fields:
                    self._write_profile(user_id, profile)
                if moved:  # confirmed by the admin with the user; both addresses are told, and every session ends
                    self._conn.execute(
                        "UPDATE app_user SET email = ?, email_verified_at = ? WHERE user_id = ?",
                        (email, now().isoformat(), user_id),
                    )
                    self._conn.execute("DELETE FROM user_session WHERE user_id = ?", (user_id,))
                    self._conn.execute(
                        "DELETE FROM email_code WHERE email IN (?, ?) AND used_at IS NULL", (email, target["email"])
                    )
        except sqlite3.IntegrityError:
            raise AccountProblem("email_taken", "Another account already uses this email.", "email", 409) from None
        if fields:
            self.audit(admin, "edit_details", target["email"], ", ".join(fields))
        if moved:
            self.audit(admin, "change_email", target["email"], f"new address {email}")
            for to in (target["email"], email):
                with contextlib.suppress(mailer.MailError):
                    mailer.email_changed(to, target["email"], email)
        return self.admin_view(user_id)

    def admin_send_reset(self, admin: dict, user_id: str) -> None:
        """Email the user a reset code. Admins never see the code or set a password."""
        target = self._target(user_id)
        if target["status"] != "active":
            raise AccountProblem("not_active", "Set the account to Active first.", None, 409)
        self._send_allowed(target["email"], f"admin:{admin['user_id']}")
        code = self._issue_code(target["email"], "reset", SUPPORT_CODE_MINUTES)
        try:
            mailer.support_reset(target["email"], code, SUPPORT_CODE_MINUTES)
        except mailer.MailError as e:
            raise AccountProblem("mail_failed", "The email could not be sent. Try again in a minute.", None, 502) from e
        self.audit(admin, "send_reset", target["email"], None)

    def admin_sign_out(self, admin: dict, user_id: str) -> None:
        target = self._target(user_id)
        if user_id == admin["user_id"]:
            raise AccountProblem("self_change", "Use Log out to end your own session.", None, 409)
        with self._lock, self._conn:
            self._conn.execute("DELETE FROM user_session WHERE user_id = ?", (user_id,))
        self.audit(admin, "sign_out", target["email"], None)

    def admin_delete(self, admin: dict, user_id: str, confirm_email: str) -> None:
        target = self._target(user_id)
        if user_id == admin["user_id"]:
            raise AccountProblem("self_change", "Delete your own account from your account page.", None, 409)
        if confirm_email.strip().lower() != target["email"]:
            raise AccountProblem("confirm_mismatch", "The email does not match this account.", "confirm_email", 422)
        self._erase(user_id)
        self.audit(admin, "delete_user", target["email"], None)
        with contextlib.suppress(mailer.MailError):
            mailer.account_deleted(target["email"])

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
        users, admins = self._conn.execute(
            "SELECT COUNT(*), SUM(role = 'admin') FROM app_user WHERE status != 'deleted'"
        ).fetchone()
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

    def analytics(self) -> dict:
        """Aggregate profile figures for the admin overview. Counts only; no individual is identifiable."""

        def by(col: str) -> dict:
            rows = self._conn.execute(
                f"SELECT p.{col}, COUNT(*) FROM user_profile p JOIN app_user u ON u.user_id = p.user_id"  # noqa: S608
                f" WHERE u.status = 'active' GROUP BY p.{col}"
            ).fetchall()
            return dict(rows)

        towns: dict[str, int] = {}
        for (t,) in self._conn.execute(
            "SELECT p.towns FROM user_profile p JOIN app_user u ON u.user_id = p.user_id WHERE u.status = 'active'"
        ):
            for town in json.loads(t):
                towns[town] = towns.get(town, 0) + 1
        since = (now() - timedelta(days=30)).isoformat()
        return {
            "intent": by("intent"),
            "age_range": by("age_range"),
            "marital_status": by("marital_status"),
            "gender": by("gender"),
            "top_towns": sorted(towns.items(), key=lambda kv: -kv[1])[:8],
            "signups_30d": self._conn.execute(
                "SELECT COUNT(*) FROM app_user WHERE created_at >= ? AND status != 'deleted'", (since,)
            ).fetchone()[0],
            "logins_30d": self._conn.execute(
                "SELECT COUNT(*) FROM app_user WHERE last_login_at >= ? AND status != 'deleted'", (since,)
            ).fetchone()[0],
        }

    def ensure_admin(self, email: str, password: str, name: str = "Admin") -> None:
        """Create the bootstrap admin from environment variables if it does not exist yet."""
        row = self._one("SELECT * FROM app_user WHERE email = ?", email.strip().lower())
        if row is None:
            self.register(email, password, name, role="admin")
        elif row["role"] != "admin":
            with self._lock, self._conn:
                self._conn.execute("UPDATE app_user SET role = 'admin' WHERE user_id = ?", (row["user_id"],))
