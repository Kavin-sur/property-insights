"""Creating an account with a verified email, signing in, resetting a password, the profile, deleting an account,
saved predictions, payments and Premium features."""

import json
import sqlite3
import uuid
from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient
from helpers import GOOD, PASSWORD, PROFILE, admin, allow_codes, latest_code, new_user, pay, signup

import app.main as m
from app.main import app


def db():
    return m._conn


# ------------------------------------------------------------------ creating an account
def test_an_account_exists_only_after_the_email_is_verified():
    allow_codes()
    c, email = TestClient(app), f"new-{uuid.uuid4().hex[:8]}@example.com"
    r = c.post("/api/auth/signup/start", json={"email": email})
    assert r.status_code == 202 and r.json()["resend_after"] == 60
    assert db().execute("SELECT COUNT(*) FROM app_user WHERE email = ?", (email,)).fetchone()[0] == 0
    code = latest_code(c, email)
    stored = db().execute("SELECT code_hash FROM email_code WHERE email = ?", (email,)).fetchone()[0]
    assert code not in stored and len(stored) == 64  # only a keyed hash of the code is kept
    ticket = c.post("/api/auth/signup/verify", json={"email": email, "code": code}).json()["signup_ticket"]
    assert db().execute("SELECT COUNT(*) FROM app_user WHERE email = ?", (email,)).fetchone()[0] == 0
    body = {"signup_ticket": ticket, "name": "Kavin", "password": PASSWORD, "profile": PROFILE, "accept_terms": True}
    r = c.post("/api/auth/signup/complete", json=body)
    assert r.status_code == 201
    u = r.json()["user"]
    assert u["email_verified"] and u["profile"]["towns"] == ["TAMPINES", "BEDOK"] and u["plan"] == "free"
    assert c.get("/api/auth/me").json()["user"]["email"] == email  # signed in straight away
    assert c.post("/api/auth/signup/complete", json=body).status_code == 410  # the ticket works once


def test_signing_up_with_a_registered_email_reveals_nothing():
    owner, email = signup()
    allow_codes()
    c = TestClient(app)
    r = c.post("/api/auth/signup/start", json={"email": email})
    assert r.status_code == 202 and set(r.json()) == {"email", "resend_after", "expires_in_minutes"}
    assert c.get("/api/demo/inbox", params={"email": email}).json() == []
    msg = owner.get("/api/demo/inbox", params={"email": email}).json()[0]
    assert "already have" in msg["subject"]  # the owner is told instead of being sent a code
    assert db().execute("SELECT COUNT(*) FROM app_user WHERE email = ?", (email,)).fetchone()[0] == 1


def test_wrong_codes_run_out_and_old_codes_expire():
    allow_codes()
    c, email = TestClient(app), f"new-{uuid.uuid4().hex[:8]}@example.com"
    c.post("/api/auth/signup/start", json={"email": email})
    right = latest_code(c, email)
    wrong = "000000" if right != "000000" else "111111"
    for left in (4, 3, 2, 1):
        r = c.post("/api/auth/signup/verify", json={"email": email, "code": wrong})
        assert r.status_code == 400 and f"{left} tr" in r.json()["message"]
    c.post("/api/auth/signup/verify", json={"email": email, "code": wrong})
    r = c.post("/api/auth/signup/verify", json={"email": email, "code": right})
    assert r.status_code == 429  # even the right code is refused after 5 wrong tries
    allow_codes()
    c.post("/api/auth/signup/start", json={"email": email})
    with db():
        db().execute("UPDATE email_code SET expires_at = '2000-01-01T00:00:00+00:00' WHERE email = ?", (email,))
    r = c.post("/api/auth/signup/verify", json={"email": email, "code": latest_code(c, email)})
    assert r.status_code == 410 and r.json()["code"] == "code_expired"


def test_codes_cannot_be_requested_again_straight_away():
    allow_codes()
    c, email = TestClient(app), f"new-{uuid.uuid4().hex[:8]}@example.com"
    assert c.post("/api/auth/signup/start", json={"email": email}).status_code == 202
    r = c.post("/api/auth/signup/start", json={"email": email})
    assert r.status_code == 429 and r.json()["code"] == "resend_wait"


def test_sign_up_checks_the_profile_password_and_terms():
    allow_codes()
    c, email = TestClient(app), f"new-{uuid.uuid4().hex[:8]}@example.com"
    c.post("/api/auth/signup/start", json={"email": email})
    ticket = c.post("/api/auth/signup/verify", json={"email": email, "code": latest_code(c, email)}).json()[
        "signup_ticket"
    ]
    base = {"signup_ticket": ticket, "name": "Kavin", "password": PASSWORD, "profile": PROFILE, "accept_terms": True}
    r = c.post("/api/auth/signup/complete", json={**base, "profile": {**PROFILE, "towns": ["ATLANTIS"]}})
    assert r.status_code == 422 and r.json()["field"] == "towns"
    r = c.post("/api/auth/signup/complete", json={**base, "profile": {**PROFILE, "marital_status": "complicated"}})
    assert r.status_code == 422 and r.json()["field"] == "marital_status"
    assert c.post("/api/auth/signup/complete", json={**base, "accept_terms": False}).status_code == 422
    r = c.post("/api/auth/signup/complete", json={**base, "password": "short"})
    assert r.status_code == 422 and r.json()["code"] == "weak_password"
    assert c.post("/api/auth/signup/complete", json=base).status_code == 201  # still usable after the errors


# ------------------------------------------------------------------ signing in
def test_login_logout():
    c, email = signup()
    c.post("/api/auth/logout")
    assert c.get("/api/auth/me").json()["user"] is None
    r = c.post("/api/auth/login", json={"email": email.upper(), "password": PASSWORD})
    assert r.status_code == 200 and r.json()["user"]["email"] == email


def test_login_errors_do_not_reveal_which_accounts_exist():
    _, email = signup()
    c = TestClient(app)
    a = c.post("/api/auth/login", json={"email": email, "password": "wrong-pass-1"})
    b = c.post("/api/auth/login", json={"email": "nobody-here@example.com", "password": "wrong-pass-1"})
    assert a.status_code == b.status_code == 401 and a.json()["message"] == b.json()["message"]


def test_repeated_failed_logins_are_slowed_down():
    _, email = signup()
    c = TestClient(app)
    for _ in range(5):
        c.post("/api/auth/login", json={"email": email, "password": "wrong-pass-1"})
    r = c.post("/api/auth/login", json={"email": email, "password": PASSWORD})
    assert r.status_code == 429


def test_passwords_sessions_and_codes_are_stored_only_as_hashes():
    c, email = signup()
    row = db().execute("SELECT password_hash FROM app_user WHERE email = ?", (email,)).fetchone()
    assert row[0].startswith("scrypt$") and PASSWORD not in row[0]
    token = c.cookies.get("pi_session")
    assert db().execute("SELECT COUNT(*) FROM user_session WHERE token_hash = ?", (token,)).fetchone()[0] == 0


def test_cross_site_writes_are_refused():
    c, _ = signup()
    r = c.post("/api/predictions", json=GOOD, headers={"Origin": "https://evil.example"})
    assert r.status_code == 403 and r.json()["code"] == "cross_site_request"


# ------------------------------------------------------------------ forgotten password
def test_reset_a_forgotten_password_with_an_emailed_code():
    c, email = signup()
    allow_codes()
    v = TestClient(app)
    assert v.post("/api/auth/password/forgot", json={"email": email}).status_code == 202
    assert v.get("/api/demo/inbox", params={"email": email}).json() == []  # another browser cannot read the code
    code = latest_code(c, email)
    r = v.post("/api/auth/password/reset", json={"email": email, "code": code, "new_password": "brand-new-9"})
    assert r.status_code == 200
    assert c.get("/api/auth/me").json()["user"] is None  # every session ends
    assert v.post("/api/auth/login", json={"email": email, "password": PASSWORD}).status_code == 401
    assert v.post("/api/auth/login", json={"email": email, "password": "brand-new-9"}).status_code == 200
    again = v.post("/api/auth/password/reset", json={"email": email, "code": code, "new_password": "other-pass-9"})
    assert again.status_code == 410  # the code works once
    assert "was changed" in c.get("/api/demo/inbox", params={"email": email}).json()[0]["subject"]


def test_forgot_password_answers_the_same_for_unknown_addresses():
    allow_codes()
    v = TestClient(app)
    r = v.post("/api/auth/password/forgot", json={"email": "nobody-at-all@example.com"})
    assert r.status_code == 202 and v.get("/api/demo/inbox", params={"email": "nobody-at-all@example.com"}).json() == []


# ------------------------------------------------------------------ profile and deleting an account
def test_profile_can_be_changed():
    c, _ = signup()
    p = {**PROFILE, "intent": "selling", "towns": ["PUNGGOL"]}
    r = c.put("/api/account/profile", json={"name": "Kavin S", "profile": p})
    assert r.status_code == 200 and r.json()["user"]["name"] == "Kavin S"
    assert c.get("/api/auth/me").json()["user"]["profile"]["towns"] == ["PUNGGOL"]
    assert c.get("/api/dashboard").json()["intent"] == "selling"


def test_deleting_an_account_removes_personal_data():
    c, email = signup()
    pid = c.post("/api/predictions", json=GOOD).json()["prediction_id"]
    c.post("/api/saved", json={"prediction_id": pid})
    assert c.post("/api/account/delete", json={"password": "wrong-pass-1"}).status_code == 401
    assert c.post("/api/account/delete", json={"password": PASSWORD}).status_code == 200
    assert c.get("/api/auth/me").json()["user"] is None
    assert db().execute("SELECT COUNT(*) FROM app_user WHERE email = ?", (email,)).fetchone()[0] == 0
    assert db().execute("SELECT COUNT(*) FROM prediction WHERE prediction_id = ?", (pid,)).fetchone()[0] == 0
    assert TestClient(app).post("/api/auth/login", json={"email": email, "password": PASSWORD}).status_code == 401
    signup(email)  # the address can be used again


# ------------------------------------------------------------------ saved predictions
def test_save_list_label_open_and_delete_the_bookmark_only():
    c, _ = new_user()
    pid = c.post("/api/predictions", json=GOOD).json()["prediction_id"]
    assert c.post("/api/saved", json={"prediction_id": pid, "label": "Parents’ flat"}).status_code == 201
    assert c.post("/api/saved", json={"prediction_id": pid}).json()["already_saved"]
    lst = c.get("/api/saved").json()
    assert lst[0]["prediction_id"] == pid and lst[0]["label"] == "Parents’ flat"
    assert c.patch(f"/api/saved/{pid}", json={"label": "Mum and dad"}).json()["label"] == "Mum and dad"
    assert c.delete(f"/api/saved/{pid}").status_code == 204
    assert c.get("/api/saved").json() == []
    assert c.get(f"/api/predictions/{pid}").status_code == 200  # the estimate itself is kept


def test_a_bookmark_must_point_at_an_estimate_the_user_owns():
    c, _ = new_user()
    other, _ = new_user()
    pid = other.post("/api/predictions", json=GOOD).json()["prediction_id"]
    assert c.post("/api/saved", json={"prediction_id": pid}).status_code == 404


# ------------------------------------------------------------------ payments and Premium
def test_payment_outcomes_are_recorded_and_premium_comes_from_the_subscription():
    c, _ = new_user()
    r = pay(c, "decline")
    assert r.status_code == 402 and not c.get("/api/auth/me").json()["user"]["premium"]
    assert pay(c, "error").status_code == 502
    r = pay(c)
    assert r.status_code == 200 and r.json()["user"]["premium"] and r.json()["user"]["plan_renews_at"]
    assert [p["outcome"] for p in c.get("/api/subscription/payments").json()] == ["succeeded", "failed", "failed"]


def test_a_retried_payment_cannot_pay_twice():
    c, _ = new_user()
    key = str(uuid.uuid4())
    assert pay(c, key=key).status_code == 200
    assert pay(c, key=key).status_code == 200
    assert len(c.get("/api/subscription/payments").json()) == 1


def test_cancel_keeps_premium_until_the_period_ends_and_can_be_resumed():
    c, _ = new_user("premium")
    u = c.post("/api/subscription/cancel").json()["user"]
    assert u["premium"] and u["plan_ends_at"] and not u["plan_renews_at"]
    assert pay(c).status_code == 409  # this month is already paid for
    u = c.post("/api/subscription/resume").json()["user"]
    assert u["plan_renews_at"] and not u["plan_ends_at"]
    assert len(c.get("/api/subscription/payments").json()) == 1  # resuming costs nothing
    assert c.post("/api/subscription/resume").status_code == 409


def end_period(email: str, days_ago: int) -> None:
    end = datetime.now(UTC) - timedelta(days=days_ago)
    with db():
        db().execute(
            "UPDATE subscription SET current_period_end = ?, current_period_start = ?"
            " WHERE user_id = (SELECT user_id FROM app_user WHERE email = ?)",
            (end.isoformat(), (end - timedelta(days=30)).isoformat(), email),
        )


def test_a_cancelled_subscription_expires_when_its_period_ends():
    c, email = new_user("premium")
    c.post("/api/subscription/cancel")
    end_period(email, 1)
    assert not c.get("/api/auth/me").json()["user"]["premium"]
    assert pay(c).json()["user"]["premium"]  # and can be bought again


def test_an_active_subscription_renews_each_month():
    c, email = new_user("premium")
    end_period(email, 35)  # two periods have ended since
    u = c.get("/api/auth/me").json()["user"]
    assert u["premium"] and u["plan_renews_at"] > datetime.now(UTC).isoformat()
    assert len(c.get("/api/subscription/payments").json()) == 3  # the first payment and two renewals
    c.get("/api/auth/me")
    assert len(c.get("/api/subscription/payments").json()) == 3


def test_admin_reset_codes_never_appear_on_screen():
    allow_codes()
    v = TestClient(app)
    v.post("/api/auth/signup/start", json={"email": "admin@example.com"})
    allow_codes()
    v.post("/api/auth/password/forgot", json={"email": "admin@example.com"})
    assert v.get("/api/demo/inbox", params={"email": "admin@example.com"}).json() == []


def test_password_checks_inside_the_account_are_limited():
    c, _ = signup()
    for _ in range(5):
        assert c.post("/api/account/delete", json={"password": "wrong-pass-1"}).status_code == 401
    assert c.post("/api/account/delete", json={"password": PASSWORD}).status_code == 429


def test_premium_features_need_premium():
    c, _ = new_user()
    pid = c.post("/api/predictions", json=GOOD).json()["prediction_id"]
    assert c.get(f"/api/predictions/{pid}/report.pdf").status_code == 403
    assert c.get("/api/compare/towns", params={"town": ["TAMPINES", "PUNGGOL"]}).status_code == 403
    assert TestClient(app).get(f"/api/predictions/{pid}/report.pdf").status_code == 401


def test_pdf_report_matches_the_prediction():
    c, _ = new_user("premium")
    p = c.post("/api/predictions", json={**GOOD, "scenario": "slowdown"}).json()
    r = c.get(f"/api/predictions/{p['prediction_id']}/report.pdf")
    assert r.status_code == 200 and r.headers["content-type"] == "application/pdf"
    assert r.content.startswith(b"%PDF") and len(r.content) > 5000
    other, _ = new_user("premium")
    assert other.get(f"/api/predictions/{p['prediction_id']}/report.pdf").status_code == 404


def test_a_prediction_saved_on_free_gains_premium_details_after_upgrading():
    c, _ = new_user()
    free = c.post("/api/predictions", json=GOOD).json()
    pid = free["prediction_id"]
    c.post("/api/saved", json={"prediction_id": pid})
    hz = {h["years"]: h for h in free["future"][0]["horizons"]}
    assert not hz.get(5, {}).get("available")
    assert pay(c).status_code == 200
    up = c.get(f"/api/predictions/{pid}").json()
    uhz = {h["years"]: h for h in up["future"][0]["horizons"]}
    assert up["access"]["plan"] == "premium" and uhz[5]["available"] and uhz[10]["available"]
    for k in ("estimated_price", "lower_bound", "upper_bound", "prediction_id", "created_at"):
        assert up[k] == free[k]  # saved figures are kept
    rows = db().execute("SELECT horizon_years FROM future_prediction WHERE prediction_id = ?", (pid,)).fetchall()
    assert sorted(r[0] for r in rows) == [1, 3, 5, 10]  # stored for good, not only shown


def test_a_free_prediction_from_an_older_model_is_not_changed_on_upgrade():
    c, _ = new_user()
    pid = c.post("/api/predictions", json=GOOD).json()["prediction_id"]
    snap = json.loads(
        db().execute("SELECT response_snapshot FROM prediction WHERE prediction_id = ?", (pid,)).fetchone()[0]
    )
    snap["model"]["model_id"] = "val-hdb-20240101"
    snap["estimated_price"] -= 4000
    with db():
        db().execute("UPDATE prediction SET response_snapshot = ? WHERE prediction_id = ?", (json.dumps(snap), pid))
    pay(c)
    r = c.get(f"/api/predictions/{pid}").json()
    assert r["access"]["plan"] == "free" and r["access"]["premium_needs_new_prediction"]
    assert r["estimated_price"] == snap["estimated_price"]


def test_compare_saved_predictions_and_towns():
    c, _ = new_user("premium")
    ids = []
    area = c.get("/api/blocks/683297").json()["flat_types"]["4 ROOM"]["typical_area"]
    for body in (GOOD, {**GOOD, "address": "683297", "floor_area_sqm": area}):
        pid = c.post("/api/predictions", json=body).json()["prediction_id"]
        c.post("/api/saved", json={"prediction_id": pid})
        ids.append(pid)
    rows = c.get("/api/compare/saved", params={"id": ids}).json()
    assert [r["prediction_id"] for r in rows] == ids and all(r["five_year_price"] for r in rows)
    t = c.get("/api/compare/towns", params={"town": ["TAMPINES", "PUNGGOL"], "flat_type": "4 ROOM"}).json()
    assert [x["town"] for x in t] == ["TAMPINES", "PUNGGOL"] and all(x["median_price"] for x in t)


def test_database_rejects_a_bad_role():
    try:
        db().execute(
            "INSERT INTO app_user (user_id, email, password_hash, role, email_verified_at, created_at)"
            " VALUES ('x', 'x@example.com', 'x', 'owner', '2026', '2026')"
        )
        raise AssertionError("expected the CHECK constraint to fail")
    except sqlite3.IntegrityError:
        pass


def test_admin_account_is_ready():
    assert admin().get("/api/auth/me").json()["user"]["role"] == "admin"
