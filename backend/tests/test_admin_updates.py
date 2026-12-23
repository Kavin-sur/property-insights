"""Admin pages and the automatic data update."""

import json
import shutil
import sqlite3
import threading
from datetime import UTC, datetime
from pathlib import Path

import pandas as pd
from fastapi.testclient import TestClient
from helpers import admin, new_user

from app.main import ARTIFACTS, PROCESSED, app
from app.updater import Updater, next_run

ROOT = Path(__file__).resolve().parents[1]


# ------------------------------------------------------------------ admin
def test_admin_pages_are_for_admins_only():
    c, _ = new_user("premium")
    assert c.get("/api/admin/overview").status_code == 403
    assert TestClient(app).get("/api/admin/users").status_code == 401
    o = admin().get("/api/admin/overview").json()
    assert o["accounts"]["admins"] >= 1 and o["data"]["transactions"] > 100_000
    assert o["analytics"]["intent"]["buying"] >= 1  # aggregate profile figures, no individuals
    assert o["updates"]["schedule"].startswith("03:00") and o["categories"] >= 10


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


def test_admins_can_read_the_update_record_but_not_change_models():
    a = admin()
    u = a.get("/api/admin/updates").json()
    assert u["live"]["valuation"]["model_id"] == (ARTIFACTS / "ACTIVE").read_text().strip()
    assert not u["schedule"]["enabled"]  # the tests switch the schedule off
    assert a.post("/api/admin/models/activate", json={"model_id": "val-hdb-20261130"}).status_code in (404, 405)
    assert a.get("/api/admin/models").status_code in (404, 405)


# ------------------------------------------------------------------ automatic update
def test_the_schedule_is_the_first_of_each_month_at_3am_singapore_time():
    assert next_run(datetime(2026, 12, 19, 14, 0, tzinfo=UTC)).isoformat() == "2026-12-31T19:00:00+00:00"
    assert next_run(datetime(2026, 12, 31, 19, 0, tzinfo=UTC)).isoformat() == "2027-01-31T19:00:00+00:00"


def make_updater(tmp: Path, sales: pd.DataFrame, rpi: pd.DataFrame, mape: float) -> tuple[Updater, Path, Path]:
    raw, proc, art = tmp / "raw", tmp / "processed", tmp / "artifacts"
    shutil.copytree(ROOT / "data" / "raw", raw)
    shutil.copytree(PROCESSED, proc)
    art.mkdir()
    live = (ARTIFACTS / "ACTIVE").read_text().strip()
    out_live = (ARTIFACTS / "OUTLOOK_ACTIVE").read_text().strip()
    shutil.copytree(ARTIFACTS / live, art / live)
    shutil.copytree(ARTIFACTS / out_live, art / out_live)
    (art / "ACTIVE").write_text(live)
    (art / "OUTLOOK_ACTIVE").write_text(out_live)

    def prepare(r, o):  # stand-in for the real pipeline: reuse the live processed files
        shutil.copytree(proc, o, dirs_exist_ok=True)

    def train(p, a, publish, version, raw=None):  # stand-in trainer: a candidate with the given error
        (a / version).mkdir()
        (a / version / "bundle.json").write_text("{}")
        return version, {"mape": mape, "test_period": "Jul 2023 – Mar 2024"}

    conn = sqlite3.connect(":memory:", check_same_thread=False)
    up = Updater(
        conn,
        threading.Lock(),
        raw=raw,
        processed=proc,
        artifacts=art,
        staging=tmp / "staging",
        sales=lambda after: sales,
        rpi=lambda: rpi,
        locate=lambda a: (1.35, 103.9, "123456"),
        prepare=prepare,
        train_valuation=train,
    )
    return up, art, raw


def test_no_new_data_changes_nothing(tmp_path):
    rpi = pd.read_csv(ROOT / "data" / "raw" / "economic" / "hdb_resale_price_index.csv")[["quarter", "value"]]
    up, art, _ = make_updater(tmp_path, pd.DataFrame(), rpi, 0.03)
    before = (art / "ACTIVE").read_text()
    r = up.run()
    assert r["status"] == "no_new_data" and (art / "ACTIVE").read_text() == before
    assert up.runs()[0]["status"] == "no_new_data"


def new_sales() -> pd.DataFrame:
    s = pd.read_csv(ROOT / "data" / "raw" / "hdb_resale_2017_onwards.csv").tail(50).copy()
    s["month"] = "2024-04"
    return s


def test_a_better_model_is_published_and_a_worse_one_is_not(tmp_path):
    rpi = pd.read_csv(ROOT / "data" / "raw" / "economic" / "hdb_resale_price_index.csv")[["quarter", "value"]]
    up, art, raw = make_updater(tmp_path / "a", new_sales(), rpi, 0.001)  # far better than the live model
    r = up.run()
    assert r["status"] == "published" and (art / "ACTIVE").read_text() == r["valuation_candidate"]
    assert pd.read_csv(raw / "hdb_resale_2017_onwards.csv", usecols=["month"]).month.max() == "2024-04"
    up2, art2, raw2 = make_updater(tmp_path / "b", new_sales(), rpi, 0.50)  # far worse
    before = (art2 / "ACTIVE").read_text()
    r2 = up2.run()
    assert r2["status"] == "kept_current" and (art2 / "ACTIVE").read_text() == before
    assert pd.read_csv(raw2 / "hdb_resale_2017_onwards.csv", usecols=["month"]).month.max() == "2024-03"
    assert "kept the live model" in r2["valuation_result"]


def test_a_failed_run_leaves_everything_as_it_was(tmp_path):
    rpi = pd.read_csv(ROOT / "data" / "raw" / "economic" / "hdb_resale_price_index.csv")[["quarter", "value"]]
    up, art, _ = make_updater(tmp_path, new_sales(), rpi, 0.001)

    def broken(*_a, **_k):
        raise OSError("data.gov.sg did not answer")

    up.sales = broken
    before = (art / "ACTIVE").read_text()
    r = up.run()
    assert r["status"] == "failed" and "did not answer" in r["message"] and (art / "ACTIVE").read_text() == before
    assert json.loads(json.dumps(up.runs()[0]))["status"] == "failed"
