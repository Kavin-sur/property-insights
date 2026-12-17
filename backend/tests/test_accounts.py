"""Accounts, saved predictions, comparison, the PDF report and the admin API."""

import sqlite3
import uuid

from fastapi.testclient import TestClient

from app.main import ARTIFACTS, app

GOOD = {
    "property_type": "hdb",
    "address": "275 TAMPINES ST 22",
    "flat_type": "4 ROOM",
    "floor_area_sqm": 105,
    "storey_range": "07 TO 09",
}
PASSWORD = "secret-123"


def new_user(plan: str = "free") -> tuple[TestClient, str]:
    c = TestClient(app)
    email = f"user-{uuid.uuid4().hex[:8]}@example.com"
    r = c.post("/api/auth/register", json={"name": "Test User", "email": email, "password": PASSWORD})
    assert r.status_code == 201, r.text
    if plan == "premium":
        assert pay(c).status_code == 200
    return c, email


def pay(c: TestClient, scenario: str = "succeed", key: str | None = None):
    return c.post("/api/subscription", json={"request_key": key or str(uuid.uuid4()), "scenario": scenario})


def admin() -> TestClient:
    c = TestClient(app)
    assert (
        c.post("/api/auth/login", json={"email": "admin@example.com", "password": "admin-pass-123"}).status_code == 200
    )
    return c


# ------------------------------------------------------------------ accounts
def test_register_login_logout():
    c, email = new_user()
    me = c.get("/api/auth/me").json()["user"]
    assert me["email"] == email and me["plan"] == "free" and me["role"] == "user" and not me["premium"]
    c.post("/api/auth/logout")
    assert c.get("/api/auth/me").json()["user"] is None
    r = c.post("/api/auth/login", json={"email": email.upper(), "password": PASSWORD})  # email is not case-sensitive
    assert r.status_code == 200 and r.json()["user"]["email"] == email


def test_login_errors_do_not_reveal_which_accounts_exist():
    _, email = new_user()
    c = TestClient(app)
    wrong = c.post("/api/auth/login", json={"email": email, "password": "not-it-123"}).json()
    unknown = c.post("/api/auth/login", json={"email": "nobody@example.com", "password": "not-it-123"}).json()
    assert wrong == unknown and wrong["code"] == "invalid_credentials"


def test_repeated_failed_logins_are_slowed_down():
    _, email = new_user()
    c = TestClient(app)
    codes = [c.post("/api/auth/login", json={"email": email, "password": f"wrong-{i}1"}).status_code for i in range(6)]
    assert codes[:5] == [401] * 5 and codes[5] == 429
    # even the right password waits until the window passes
    assert c.post("/api/auth/login", json={"email": email, "password": PASSWORD}).status_code == 429


def test_password_rules_and_duplicate_email():
    c = TestClient(app)
    weak = c.post("/api/auth/register", json={"name": "A", "email": "weak@example.com", "password": "short"})
    assert weak.status_code == 422 and weak.json()["field"] == "password"
    letters = c.post("/api/auth/register", json={"name": "A", "email": "weak@example.com", "password": "onlyletters"})
    assert letters.status_code == 422
    _, email = new_user()
    dup = c.post("/api/auth/register", json={"name": "A", "email": email, "password": PASSWORD})
    assert dup.status_code == 409 and dup.json()["code"] == "email_taken"


def test_passwords_and_sessions_are_stored_only_as_hashes():
    c, email = new_user()
    import app.main as m

    row = m._conn.execute("SELECT password_hash FROM app_user WHERE email = ?", (email,)).fetchone()
    assert row[0].startswith("scrypt$") and PASSWORD not in row[0]
    token = c.cookies.get("pi_session")
    stored = [r[0] for r in m._conn.execute("SELECT token_hash FROM user_session")]
    assert token and token not in stored


def test_cross_site_writes_are_refused():
    c, _ = new_user()
    r = c.post(
        "/api/subscription",
        json={"request_key": str(uuid.uuid4()), "scenario": "succeed"},
        headers={"Origin": "https://evil.example"},
    )
    assert r.status_code == 403 and r.json()["code"] == "cross_site_request"


# ------------------------------------------------------------------ ownership and saving (Section 9.2.1)
def db():
    import app.main as m

    return m._conn


def test_estimates_made_while_signed_in_belong_to_the_account():
    c, email = new_user()
    pid = c.post("/api/predictions", json=GOOD).json()["prediction_id"]
    row = (
        db()
        .execute(
            "SELECT p.guest_session_hash, u.email FROM prediction p JOIN app_user u ON u.user_id = p.user_id"
            " WHERE p.prediction_id = ?",
            (pid,),
        )
        .fetchone()
    )
    assert row == (None, email)


def test_guest_estimates_are_claimed_at_sign_in_with_the_same_token():
    guest = TestClient(app)
    pid = guest.post("/api/predictions", json=GOOD).json()["prediction_id"]
    assert guest.post("/api/saved", json={"prediction_id": pid}).json()["code"] == "login_required"
    thief, _ = new_user()  # another browser cannot take someone else's estimate by its ID
    assert thief.post("/api/saved", json={"prediction_id": pid}).status_code == 404
    r = guest.post(
        "/api/auth/register", json={"name": "G", "email": f"g-{uuid.uuid4().hex[:6]}@example.com", "password": PASSWORD}
    )
    assert r.json()["claimed"] == 1
    owner, ghash, claimed_at = (
        db()
        .execute("SELECT user_id, guest_session_hash, claimed_at FROM prediction WHERE prediction_id = ?", (pid,))
        .fetchone()
    )
    assert owner == r.json()["user"]["user_id"] and ghash is None and claimed_at
    assert guest.post("/api/saved", json={"prediction_id": pid}).status_code == 201


def test_save_list_label_open_and_delete_the_bookmark_only():
    c, _ = new_user()
    pid = c.post("/api/predictions", json=GOOD).json()["prediction_id"]
    r = c.post("/api/saved", json={"prediction_id": pid, "label": "  Parents'   flat "})
    assert r.status_code == 201 and not r.json()["already_saved"] and r.json()["label"] == "Parents' flat"
    assert c.post("/api/saved", json={"prediction_id": pid}).json()["already_saved"]
    items = c.get("/api/saved").json()
    assert [i["prediction_id"] for i in items] == [pid] and items[0]["label"] == "Parents' flat"
    assert c.patch(f"/api/saved/{pid}", json={"label": "Our flat"}).json()["label"] == "Our flat"
    snap = c.get(f"/api/predictions/{pid}").json()
    assert snap["saved_at"] and snap["label"] == "Our flat" and snap["request"]["flat_type"] == "4 ROOM"
    other, _ = new_user()
    assert other.get(f"/api/predictions/{pid}").status_code == 404
    assert other.delete(f"/api/saved/{pid}").status_code == 404
    assert c.delete(f"/api/saved/{pid}").status_code == 204
    assert c.get("/api/saved").json() == []
    kept = c.get(f"/api/predictions/{pid}")  # the estimate itself is kept
    assert kept.status_code == 200 and kept.json()["saved_at"] is None


def test_a_bookmark_must_point_at_an_estimate_the_user_owns():
    c, _ = new_user()
    other, _ = new_user()
    pid = other.post("/api/predictions", json=GOOD).json()["prediction_id"]
    uid = c.get("/api/auth/me").json()["user"]["user_id"]
    import sqlite3

    try:
        db().execute(
            "INSERT INTO saved_prediction VALUES ('x', ?, ?, NULL, '2026-12-14')", (uid, pid)
        )  # composite key to PREDICTION(prediction_id, user_id)
        raise AssertionError("expected the foreign key to fail")
    except sqlite3.IntegrityError:
        pass


# ------------------------------------------------------------------ subscription and simulated payment (Section 9.2.4)
def test_payment_outcomes_are_recorded_and_premium_comes_from_the_subscription():
    c, _ = new_user()
    uid = c.get("/api/auth/me").json()["user"]["user_id"]
    declined = pay(c, "decline")
    assert declined.status_code == 402 and declined.json()["code"] == "payment_declined"
    error = pay(c, "error")
    assert error.status_code == 502 and error.json()["code"] == "payment_error"
    assert c.get("/api/auth/me").json()["user"]["plan"] == "free"
    u = pay(c).json()["user"]
    assert u["premium"] and u["plan_renews_at"]
    rows = db().execute(
        "SELECT scenario, outcome, subscription_id IS NOT NULL FROM sim_payment WHERE user_id = ?", (uid,)
    )
    assert sorted(rows.fetchall()) == [("decline", "failed", 0), ("error", "failed", 0), ("succeed", "succeeded", 1)]
    sub = db().execute("SELECT status, plan_code FROM subscription WHERE user_id = ?", (uid,)).fetchall()
    assert sub == [("active", "premium_monthly")]
    assert "plan" not in {r[1] for r in db().execute("PRAGMA table_info(app_user)")}  # not stored on the account


def test_a_retried_payment_cannot_pay_twice():
    c, _ = new_user()
    key = str(uuid.uuid4())
    assert pay(c, key=key).status_code == 200
    assert pay(c, key=key).status_code == 200  # same key: the first result, nothing new
    uid = c.get("/api/auth/me").json()["user"]["user_id"]
    assert db().execute("SELECT COUNT(*) FROM sim_payment WHERE user_id = ?", (uid,)).fetchone()[0] == 1
    assert pay(c).json()["code"] == "already_premium"  # a new key while active
    other, _ = new_user()
    assert pay(other, key=key).status_code == 409  # someone else's key


def test_cancel_keeps_premium_until_the_period_ends_and_can_be_resumed():
    c, _ = new_user("premium")
    u = c.post("/api/subscription/cancel").json()["user"]
    assert u["premium"] and u["plan_ends_at"] and not u["plan_renews_at"]
    assert c.post("/api/subscription/cancel").status_code == 409
    u = pay(c).json()["user"]  # paying again resumes renewal of the same subscription
    assert u["plan_renews_at"] and not u["plan_ends_at"]
    uid = u["user_id"]
    assert db().execute("SELECT COUNT(*) FROM subscription WHERE user_id = ?", (uid,)).fetchone()[0] == 1


def test_an_ended_period_expires_the_subscription():
    c, _ = new_user("premium")
    uid = c.get("/api/auth/me").json()["user"]["user_id"]
    db().execute(
        "UPDATE subscription SET current_period_start = '2026-01-01T00:00:00+00:00',"
        " current_period_end = '2026-02-01T00:00:00+00:00' WHERE user_id = ?",
        (uid,),
    )
    assert not c.get("/api/auth/me").json()["user"]["premium"]
    assert db().execute("SELECT status FROM subscription WHERE user_id = ?", (uid,)).fetchone()[0] == "expired"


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
    assert "attachment" in r.headers["content-disposition"]
    other, _ = new_user("premium")
    assert other.get(f"/api/predictions/{p['prediction_id']}/report.pdf").status_code == 404


def test_a_prediction_saved_on_free_gains_premium_details_after_upgrading():
    c, _ = new_user()
    free = c.post("/api/predictions", json=GOOD).json()
    pid = free["prediction_id"]
    c.post("/api/saved", json={"prediction_id": pid})
    hz = {h["years"]: h for h in free["future"][0]["horizons"]}
    assert not hz.get(10, {}).get("available") and free["access"]["plan"] == "free"
    assert pay(c).status_code == 200
    up = c.get(f"/api/predictions/{pid}").json()
    uhz = {h["years"]: h for h in up["future"][0]["horizons"]}
    assert up["access"]["plan"] == "premium" and uhz[10]["available"]
    assert {b["key"] for b in uhz[5]["breakdown"]} - {"ageing", "new_mrt"} != {"market"}  # economic factors shown
    for k in ("estimated_price", "lower_bound", "upper_bound", "prediction_id", "created_at"):  # saved figures kept
        assert up[k] == free[k]
    assert not hz.get(5, {}).get("available") and uhz[5]["available"]  # 5 years is Premium too
    for y in (1, 3):
        assert uhz[y]["predicted_price"] == hz[y]["predicted_price"]
    assert up["saved_at"]
    import app.main as m

    rows = m._conn.execute("SELECT horizon_years FROM future_prediction WHERE prediction_id = ?", (pid,)).fetchall()
    assert sorted(r[0] for r in rows) == [1, 3, 5, 10]  # stored for good, not only shown
    assert c.get(f"/api/predictions/{pid}/report.pdf").status_code == 200
    other = c.post("/api/predictions", json={**GOOD, "storey_range": "10 TO 12"}).json()
    c.post("/api/saved", json={"prediction_id": other["prediction_id"]})
    rows = c.get("/api/compare/saved", params={"id": [pid, other["prediction_id"]]}).json()
    assert all("10" in r["future"] for r in rows)


def test_a_free_prediction_from_an_older_model_is_not_changed_on_upgrade():
    c, _ = new_user()
    pid = c.post("/api/predictions", json=GOOD).json()["prediction_id"]
    c.post("/api/saved", json={"prediction_id": pid})
    import json

    import app.main as m

    snap = json.loads(
        m._conn.execute("SELECT response_snapshot FROM prediction WHERE prediction_id = ?", (pid,)).fetchone()[0]
    )
    snap["model"]["model_id"] = "val-hdb-20240101"  # as if it had been made with an earlier model
    snap["estimated_price"] -= 4000
    with m._conn:
        m._conn.execute("UPDATE prediction SET response_snapshot = ? WHERE prediction_id = ?", (json.dumps(snap), pid))
    pay(c)
    r = c.get(f"/api/predictions/{pid}").json()
    assert r["access"]["plan"] == "free" and r["access"]["premium_needs_new_prediction"]
    assert r["estimated_price"] == snap["estimated_price"]  # the saved figures are never changed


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
    assert [x["town"] for x in t] == ["TAMPINES", "PUNGGOL"]
    assert all(x["median_price"] and x["sales"] >= 20 and len(x["history"]) > 20 for x in t)
    bad = c.get("/api/compare/towns", params={"town": ["TAMPINES", "ATLANTIS"]})
    assert bad.status_code == 422 and bad.json()["code"] == "unknown_town"


# ------------------------------------------------------------------ admin
def test_admin_pages_are_for_admins_only():
    c, _ = new_user("premium")
    assert c.get("/api/admin/overview").status_code == 403
    assert TestClient(app).get("/api/admin/users").status_code == 401
    a = admin()
    o = a.get("/api/admin/overview").json()
    assert o["accounts"]["admins"] >= 1 and o["data"]["transactions"] > 100_000
    assert a.get("/api/auth/me").json()["user"]["premium"]  # admins can use every feature


def test_admin_changes_plans_and_is_audited_but_cannot_lock_itself_out():
    c, email = new_user()
    a = admin()
    uid = next(u["user_id"] for u in a.get("/api/admin/users").json() if u["email"] == email)
    assert a.patch(f"/api/admin/users/{uid}", json={"plan": "premium"}).json()["premium"]
    assert c.get("/api/auth/me").json()["user"]["premium"]
    a.patch(f"/api/admin/users/{uid}", json={"status": "disabled"})
    assert c.get("/api/auth/me").json()["user"] is None  # disabled accounts are signed out
    me = a.get("/api/auth/me").json()["user"]["user_id"]
    assert a.patch(f"/api/admin/users/{me}", json={"role": "user"}).status_code == 409
    assert any(x["target"] == email for x in a.get("/api/admin/overview").json()["audit"])


def test_admin_publishes_a_model_version():
    a = admin()
    models = a.get("/api/admin/models").json()
    val = [m for m in models if m["task"] == "valuation"]
    assert sum(m["active"] for m in val) == 1
    assert a.post("/api/admin/models/activate", json={"model_id": "val-xyz-00000000"}).status_code == 404
    others = [m for m in val if not m["active"]]
    if not others:  # a fresh deployment has a single trained version
        return
    current = next(m for m in val if m["active"])["model_id"]
    try:
        after = a.post("/api/admin/models/activate", json={"model_id": others[0]["model_id"]}).json()["models"]
        assert next(m for m in after if m["active"] and m["task"] == "valuation")["model_id"] == others[0]["model_id"]
        assert TestClient(app).get("/api/health").json()["model_id"] == others[0]["model_id"]
    finally:
        a.post("/api/admin/models/activate", json={"model_id": current})
        assert (ARTIFACTS / "ACTIVE").read_text().strip() == current


def test_database_rejects_a_bad_role():
    import app.main as m

    try:
        m._conn.execute(
            "INSERT INTO app_user (user_id, email, display_name, password_hash, role, created_at)"
            " VALUES ('x', 'x@example.com', 'x', 'x', 'owner', '2026')"
        )
        raise AssertionError("expected the CHECK constraint to fail")
    except sqlite3.IntegrityError:
        pass
