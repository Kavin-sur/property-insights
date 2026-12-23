"""Automatic data and model updates (scheduled; no admin trains or publishes models).

Every month (03:00 Singapore time on the 1st) the system runs one update:
1. Download new HDB resale sales from data.gov.sg ("Resale flat prices based on registration date from Jan-2017
   onwards") for the months after the latest one held, and new quarters of the HDB Resale Price Index.
2. Find map coordinates and postal codes for blocks that have not been seen before (OneMap search).
3. Build everything in a staging folder, so the live data is untouched while the update runs:
   - new sales: clean the data, rebuild the features and train a new valuation model;
   - a new index quarter: refit and back-test the market outlook model, which also moves today's market level.
4. Check the candidates against the live models:
   - valuation: the new model and the live model are both scored on the newest 9 months of sales, which neither
     was trained on; the new one is published only if its average error is no worse;
   - market outlook: published only if its 1-year back-test error is no more than 1 point worse than the live one.
5. Publish what passed by moving the staged files into place and switching the model pointers; the web server
   then reloads. Anything that failed or did not pass leaves the live data and models as they were.
Each run is recorded in DATA_UPDATE_RUN, which admins can read but not change.

Run by hand (for example from a cron job):  python -m app.updater
In the web server a background thread starts the same command in a separate, lower-priority process, so training
never slows down page requests. Set AUTO_UPDATE=off to stop the schedule (the tests do this).
"""

from __future__ import annotations

import json
import os
import shutil
import sqlite3
import subprocess
import sys
import threading
import time
import traceback
import urllib.parse
import urllib.request
import uuid
from collections.abc import Callable
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW, PROCESSED, ARTIFACTS = ROOT / "data" / "raw", ROOT / "data" / "processed", ROOT / "artifacts"
STAGING = ROOT / "data" / "staging"
SALES_DATASET = "d_8b84c4ee58e3cfc0ece0d773c8ca6abc"  # data.gov.sg, HDB resale prices from Jan 2017
RPI_DATASET = "d_14f63e595975691e7c24a27ae4c07c79"  # data.gov.sg, HDB Resale Price Index (1Q2009 = 100)
SGT = timezone(timedelta(hours=8))
SCHEDULE_TEXT = "03:00 Singapore time on the 1st of every month"
VALUATION_TOLERANCE = 0.001  # the new model may be at most 0.1 point worse on average error (noise)
OUTLOOK_TOLERANCE = 1.0  # percentage points on the 1-year back-test error
SALES_COLUMNS = [
    "month",
    "town",
    "flat_type",
    "block",
    "street_name",
    "storey_range",
    "floor_area_sqm",
    "flat_model",
    "lease_commence_date",
    "remaining_lease",
    "resale_price",
]

DDL = """
CREATE TABLE IF NOT EXISTS data_update_run (
    run_id                TEXT PRIMARY KEY,
    trigger               TEXT NOT NULL CHECK (trigger IN ('schedule', 'command')),
    started_at            TEXT NOT NULL,
    finished_at           TEXT,
    status                TEXT NOT NULL CHECK (status IN ('running', 'no_new_data', 'published', 'kept_current', 'failed')),
    new_sales             INTEGER NOT NULL DEFAULT 0,
    new_quarters          INTEGER NOT NULL DEFAULT 0,
    data_to               TEXT,
    valuation_candidate   TEXT,
    valuation_result      TEXT,
    outlook_candidate     TEXT,
    outlook_result        TEXT,
    message               TEXT
);
"""


def next_run(after: datetime) -> datetime:
    """The next scheduled time: 03:00 SGT on the 1st of a month, strictly after `after`."""
    a = after.astimezone(SGT)
    candidate = a.replace(day=1, hour=3, minute=0, second=0, microsecond=0)
    if candidate <= a:
        y, m = (a.year + 1, 1) if a.month == 12 else (a.year, a.month + 1)
        candidate = candidate.replace(year=y, month=m)
    return candidate.astimezone(UTC)


# ---------------------------------------------------------------- talking to the data sources
def _get_json(url: str, params: dict) -> dict:
    headers = {"accept": "application/json", "user-agent": "property-insights-updater"}
    if os.environ.get("DATA_GOV_API_KEY"):
        headers["x-api-key"] = os.environ["DATA_GOV_API_KEY"]
    req = urllib.request.Request(url + "?" + urllib.parse.urlencode(params), headers=headers)
    with urllib.request.urlopen(req, timeout=60) as r:  # noqa: S310 - fixed https hosts
        return json.loads(r.read())


def fetch_sales(after_month: str, until: datetime | None = None) -> pd.DataFrame:
    """Sales registered in the months after `after_month` (YYYY-MM), one request per month (paged)."""
    until = until or datetime.now(SGT)
    month = pd.Period(after_month, "M") + 1
    last = pd.Period(until.strftime("%Y-%m"), "M")
    rows: list[dict] = []
    while month <= last:
        offset = 0
        while True:
            data = _get_json(
                "https://data.gov.sg/api/action/datastore_search",
                {
                    "resource_id": SALES_DATASET,
                    "limit": 5000,
                    "offset": offset,
                    "filters": json.dumps({"month": str(month)}),
                },
            )
            recs = data["result"]["records"]
            rows += recs
            if len(recs) < 5000:
                break
            offset += 5000
            time.sleep(0.5)
        month += 1
        time.sleep(0.5)  # stay well inside the public rate limit
    if not rows:
        return pd.DataFrame(columns=SALES_COLUMNS)
    df = pd.DataFrame(rows)[SALES_COLUMNS]
    df["floor_area_sqm"] = df.floor_area_sqm.astype(float)
    df["resale_price"] = df.resale_price.astype(float)
    df["lease_commence_date"] = df.lease_commence_date.astype(int)
    return df


def fetch_rpi() -> pd.DataFrame:
    """The whole price index series (about 150 quarters): quarter 'YYYY-Qn' and value."""
    data = _get_json("https://data.gov.sg/api/action/datastore_search", {"resource_id": RPI_DATASET, "limit": 1000})
    df = pd.DataFrame(data["result"]["records"])
    return pd.DataFrame({"quarter": df["quarter"].str.upper(), "value": df["index"].astype(float)})


def geocode(address: str) -> tuple[float, float, str | None] | None:
    """Latitude, longitude and postal code for 'BLOCK STREET' from OneMap's public search, or None."""
    data = _get_json(
        "https://www.onemap.gov.sg/api/common/elastic/search",
        {"searchVal": address, "returnGeom": "Y", "getAddrDetails": "Y", "pageNum": 1},
    )
    for r in data.get("results", []):
        if f"{r.get('BLK_NO', '')} {r.get('ROAD_NAME', '')}".strip().upper() == address:
            pc = r.get("POSTAL")
            return float(r["LATITUDE"]), float(r["LONGITUDE"]), pc if pc and pc != "NIL" else None
    return None


# ---------------------------------------------------------------- the update itself
class Updater:
    def __init__(
        self,
        conn: sqlite3.Connection,
        lock: threading.Lock,
        raw: Path = RAW,
        processed: Path = PROCESSED,
        artifacts: Path = ARTIFACTS,
        staging: Path = STAGING,
        sales: Callable = fetch_sales,
        rpi: Callable = fetch_rpi,
        locate: Callable = geocode,
        train_valuation: Callable | None = None,
        train_outlook: Callable | None = None,
        prepare: Callable | None = None,
    ):
        self._conn, self._lock = conn, lock
        self.raw, self.processed, self.artifacts, self.staging = raw, processed, artifacts, staging
        self.sales, self.rpi, self.locate = sales, rpi, locate
        self._train_valuation, self._train_outlook, self._prepare = train_valuation, train_outlook, prepare
        self._conn.executescript(DDL)

    # ---------------------------------------------------------------- records
    def runs(self, limit: int = 12) -> list[dict]:
        cur = self._conn.execute("SELECT * FROM data_update_run ORDER BY started_at DESC LIMIT ?", (limit,))
        cur.row_factory = sqlite3.Row
        return [dict(r) for r in cur.fetchall()]

    def _record(self, run_id: str, **fields) -> None:
        cols = ", ".join(f"{k} = ?" for k in fields)
        with self._lock, self._conn:
            self._conn.execute(f"UPDATE data_update_run SET {cols} WHERE run_id = ?", (*fields.values(), run_id))  # noqa: S608

    # ---------------------------------------------------------------- pieces
    def _pipeline(self):
        sys.path.insert(0, str(ROOT))
        from pipeline import prepare_data, train, train_outlook  # noqa: PLC0415 - heavy imports only when needed

        return (
            self._prepare or prepare_data.main,
            self._train_valuation or train.main,
            self._train_outlook or train_outlook.main,
        )

    def _score_live_on(self, proc: Path, test_from: pd.Timestamp) -> float:
        """Average error of the live valuation model on the staged test months."""
        import lightgbm as lgb  # noqa: PLC0415

        from .features import as_frame  # noqa: PLC0415

        version = (self.artifacts / "ACTIVE").read_text().strip()
        bundle = json.loads((self.artifacts / version / "bundle.json").read_text())
        booster = lgb.Booster(model_file=str(self.artifacts / version / "model.txt"))
        tx = pd.read_pickle(proc / "transactions.pkl")
        te = tx[tx.month >= test_from]
        pred = booster.predict(as_frame(te, bundle["categories"])) * te.level_prev.values
        return float((abs(te.resale_price.values - pred) / te.resale_price.values).mean())

    def _add_locations(self, raw: Path, new: pd.DataFrame) -> int:
        """Coordinates and postal codes for blocks not seen before. Blocks that cannot be found are left out."""
        coords_f, postal_f = raw / "hdb_block_coordinates.csv", raw / "hdb_block_postal_codes.csv"
        coords = pd.read_csv(coords_f)
        known = set(coords.address.str.strip().str.upper())
        addrs = sorted(set((new.block.astype(str).str.strip() + " " + new.street_name.str.strip()).str.upper()) - known)
        found_c, found_p = [], []
        for a in addrs:
            try:
                hit = self.locate(a)
            except OSError:
                hit = None
            if hit:
                found_c.append({"address": a, "latitude": hit[0], "longitude": hit[1]})
                if hit[2]:
                    found_p.append({"address": a, "postal_code": hit[2]})
            time.sleep(0.25 if self.locate is geocode else 0)
        if found_c:
            pd.concat([coords, pd.DataFrame(found_c)], ignore_index=True).to_csv(coords_f, index=False)
        if found_p:
            postal = pd.read_csv(postal_f, dtype={"postal_code": str})
            pd.concat([postal, pd.DataFrame(found_p)], ignore_index=True).to_csv(postal_f, index=False)
        return len(found_c)

    # ---------------------------------------------------------------- one run
    def run(self, trigger: str = "command") -> dict:
        run_id = str(uuid.uuid4())
        with self._lock, self._conn:
            if self._conn.execute("SELECT 1 FROM data_update_run WHERE status = 'running'").fetchone():
                return {"status": "skipped", "message": "Another update is still running."}
            self._conn.execute(
                "INSERT INTO data_update_run (run_id, trigger, started_at, status) VALUES (?,?,?, 'running')",
                (run_id, trigger, datetime.now(UTC).isoformat(timespec="seconds")),
            )
        stage = self.staging / run_id
        try:
            result = self._run(run_id, stage)
        except Exception as e:  # noqa: BLE001 - any failure leaves the live data and models unchanged
            result = {"status": "failed", "message": f"{type(e).__name__}: {e}"[:500]}
            traceback.print_exc()
        finally:
            shutil.rmtree(stage, ignore_errors=True)
        self._record(run_id, finished_at=datetime.now(UTC).isoformat(timespec="seconds"), **result)
        return {"run_id": run_id, **result}

    def _run(self, run_id: str, stage: Path) -> dict:
        prepare, train_val, train_out = self._pipeline()
        sales_f = self.raw / "hdb_resale_2017_onwards.csv"
        rpi_f = self.raw / "economic" / "hdb_resale_price_index.csv"
        held = pd.read_csv(sales_f, usecols=["month"]).month.max()
        new_sales = self.sales(held)
        rpi_live = pd.read_csv(rpi_f)
        new_q = self.rpi()
        new_q = new_q[~new_q.quarter.isin(set(rpi_live.quarter))]
        new_q = new_q[new_q.quarter > rpi_live.quarter.max()]
        self._record(run_id, new_sales=int(len(new_sales)), new_quarters=int(len(new_q)))
        if new_sales.empty and new_q.empty:
            return {
                "status": "no_new_data",
                "data_to": held,
                "message": "No new sales or index quarters were published.",
            }

        # stage copies of the raw data and add what is new
        s_raw, s_proc, s_art = stage / "raw", stage / "processed", stage / "artifacts"
        shutil.copytree(self.raw, s_raw)
        s_art.mkdir(parents=True)
        located = 0
        if not new_sales.empty:
            pd.concat([pd.read_csv(s_raw / sales_f.name), new_sales[SALES_COLUMNS]], ignore_index=True).to_csv(
                s_raw / sales_f.name, index=False
            )
            located = self._add_locations(s_raw, new_sales)
        if not new_q.empty:
            src = "HDB Resale Price Index (1Q2009 = 100), data.gov.sg"
            pd.concat([rpi_live, new_q.assign(source=src)], ignore_index=True).to_csv(
                s_raw / "economic" / rpi_f.name, index=False
            )
        stamp = datetime.now(UTC).strftime("%Y%m%d%H%M")
        out: dict = {"data_to": new_sales.month.max() if not new_sales.empty else held}

        # market outlook (a new index quarter)
        publish_outlook = None
        if not new_q.empty:
            live_id = (self.artifacts / "OUTLOOK_ACTIVE").read_text().strip()
            live_bt = json.loads((self.artifacts / live_id / "outlook.json").read_text())["backtest"]["1"]
            try:
                cand, bt = train_out(s_raw, s_art, publish=False, version=f"mo-hdb-{stamp}")
                ok = bt["1"]["mean_abs_error_pct"] <= live_bt["mean_abs_error_pct"] + OUTLOOK_TOLERANCE
                out["outlook_candidate"] = cand
                out["outlook_result"] = (
                    f"1-year back-test error {bt['1']['mean_abs_error_pct']}% vs live {live_bt['mean_abs_error_pct']}%: "
                    + ("published" if ok else "kept the live model")
                )
                publish_outlook = cand if ok else None
            except Exception as e:  # noqa: BLE001 - e.g. the yearly indicators do not reach the new quarter yet
                out["outlook_result"] = f"could not be refitted ({type(e).__name__}: {e})"[:300]

        # valuation (new sales)
        publish_val = None
        if not new_sales.empty:
            prepare(s_raw, s_proc)
            cand, metrics = train_val(s_proc, s_art, publish=False, version=f"val-hdb-{stamp}", raw=s_raw)
            tx = pd.read_pickle(s_proc / "transactions.pkl")
            test_from = tx.month.max() - pd.DateOffset(months=8)
            live = self._score_live_on(s_proc, test_from)
            ok = metrics["mape"] <= live + VALUATION_TOLERANCE
            out["valuation_candidate"] = cand
            out["valuation_result"] = (
                f"error on {metrics['test_period']}: new {metrics['mape'] * 100:.2f}% vs live {live * 100:.2f}%"
                + (f"; {located} new blocks located" if located else "")
                + (": published" if ok else ": kept the live model")
            )
            publish_val = cand if ok else None

        if not (publish_val or publish_outlook):
            return out | {"status": "kept_current", "message": "Candidates did not beat the live models."}

        # publish: move the staged data and models into place, then switch the pointers
        for f in s_raw.rglob("*.csv"):
            dest = self.raw / f.relative_to(s_raw)
            if publish_val or f.name == rpi_f.name:
                shutil.copy2(f, dest)
        if publish_val:
            for f in s_proc.iterdir():
                shutil.copy2(f, self.processed / f.name)
            shutil.copytree(s_art / publish_val, self.artifacts / publish_val)
            (self.artifacts / "ACTIVE").write_text(publish_val)
        if publish_outlook:
            shutil.copytree(s_art / publish_outlook, self.artifacts / publish_outlook)
            (self.artifacts / "OUTLOOK_ACTIVE").write_text(publish_outlook)
        return out | {"status": "published", "message": "New data and models are live."}


# ---------------------------------------------------------------- the schedule inside the web server
class Schedule:
    """Starts `python -m app.updater` at each scheduled time and calls `on_published` when a run published."""

    def __init__(self, updater: Updater, on_published: Callable[[], None]):
        self.updater, self.on_published = updater, on_published
        self.enabled = os.environ.get("AUTO_UPDATE", "on") != "off"
        self.next_at = next_run(datetime.now(UTC))
        if self.enabled:
            threading.Thread(target=self._loop, daemon=True, name="data-update-schedule").start()

    def _loop(self) -> None:
        while True:
            while datetime.now(UTC) < self.next_at:
                time.sleep(min(300, max(1, (self.next_at - datetime.now(UTC)).total_seconds())))
            before = {r["run_id"] for r in self.updater.runs(50)}
            cmd = [sys.executable, "-m", "app.updater", "--trigger", "schedule"]
            if hasattr(os, "nice"):
                cmd = ["nice", "-n", "10", *cmd]
            subprocess.run(cmd, cwd=ROOT, check=False)  # noqa: S603 - fixed command
            new = [r for r in self.updater.runs(50) if r["run_id"] not in before]
            if any(r["status"] == "published" for r in new):
                self.on_published()
            self.next_at = next_run(datetime.now(UTC))

    def info(self) -> dict:
        return {
            "enabled": self.enabled,
            "schedule": SCHEDULE_TEXT,
            "next_run": self.next_at.isoformat(timespec="minutes"),
        }


def main() -> None:
    import argparse  # noqa: PLC0415

    from .store import open_db  # noqa: PLC0415

    ap = argparse.ArgumentParser(description="Run one automatic data and model update.")
    ap.add_argument("--trigger", choices=["schedule", "command"], default="command")
    args = ap.parse_args()
    conn, lock = open_db(Path(os.environ.get("APP_DB", ROOT / "data" / "app.sqlite3")))
    print(json.dumps(Updater(conn, lock).run(args.trigger), indent=2))


if __name__ == "__main__":
    main()
