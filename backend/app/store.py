"""Prediction snapshots and saved estimates.

Follows PREDICTION, FUTURE_PREDICTION and SAVED_PREDICTION in Section 9.2 of the specification. The prototype
uses SQLite so it runs without a database server; the full design uses PostgreSQL (see schema.sql).

Ownership (Sections 9.1.2 and 9.2.1)
- A prediction made while signed in belongs to that account (user_id).
- A prediction made without an account belongs to a guest session: only the SHA-256 hash of the guest token is
  stored, with an expiry. Knowing a prediction_id does not grant access.
- When the user signs in, the guest estimates of that browser are claimed by presenting the same token: user_id
  and claimed_at are set and the guest fields cleared. The estimate itself is never changed.
- Saving adds a SAVED_PREDICTION bookmark to an estimate the user owns. Deleting it removes only the bookmark.
"""

from __future__ import annotations

import hashlib
import json
import secrets
import sqlite3
import threading
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

GUEST_TTL = timedelta(days=7)
MAX_SAVED = 50

DDL = """
CREATE TABLE IF NOT EXISTS prediction (
    prediction_id        TEXT PRIMARY KEY,
    user_id              TEXT REFERENCES app_user(user_id),
    guest_session_hash   TEXT,
    guest_expires_at     TEXT,
    claimed_at           TEXT,
    model_id             TEXT NOT NULL,
    task_type            TEXT NOT NULL DEFAULT 'valuation' CHECK (task_type = 'valuation'),
    property_segment     TEXT NOT NULL,
    input_snapshot       TEXT NOT NULL,
    estimated_price_sgd  REAL NOT NULL CHECK (estimated_price_sgd > 0),
    lower_bound_sgd      REAL,
    upper_bound_sgd      REAL,
    coverage_level       REAL,
    explanation          TEXT,
    response_snapshot    TEXT NOT NULL,
    created_at           TEXT NOT NULL,
    CHECK (user_id IS NOT NULL OR (guest_session_hash IS NOT NULL AND guest_expires_at IS NOT NULL)),
    CHECK ((guest_session_hash IS NULL) = (guest_expires_at IS NULL)),
    CHECK ((lower_bound_sgd IS NULL AND upper_bound_sgd IS NULL AND coverage_level IS NULL)
        OR (lower_bound_sgd <= upper_bound_sgd AND coverage_level > 0 AND coverage_level < 1)),
    UNIQUE (prediction_id, user_id)
);
CREATE INDEX IF NOT EXISTS prediction_guest ON prediction(guest_session_hash);
CREATE TABLE IF NOT EXISTS future_prediction (
    future_prediction_id TEXT PRIMARY KEY,
    prediction_id        TEXT NOT NULL REFERENCES prediction(prediction_id),
    scenario_code        TEXT NOT NULL,
    scenario_version     TEXT NOT NULL,
    horizon_years        INTEGER NOT NULL CHECK (horizon_years IN (1, 3, 5, 10)),
    model_id             TEXT NOT NULL,
    task_type            TEXT NOT NULL DEFAULT 'market_outlook' CHECK (task_type = 'market_outlook'),
    aged_value_sgd       REAL NOT NULL CHECK (aged_value_sgd > 0),
    market_change_pct    REAL NOT NULL,
    predicted_price_sgd  REAL NOT NULL CHECK (predicted_price_sgd > 0),
    lower_bound_sgd      REAL,
    upper_bound_sgd      REAL,
    coverage_level       REAL,
    factor_contributions TEXT,
    created_at           TEXT NOT NULL,
    UNIQUE (prediction_id, scenario_code, horizon_years)
);
CREATE TABLE IF NOT EXISTS saved_prediction (
    saved_id       TEXT PRIMARY KEY,
    user_id        TEXT NOT NULL REFERENCES app_user(user_id),
    prediction_id  TEXT NOT NULL,
    label          TEXT CHECK (label IS NULL OR length(label) <= 80),
    saved_at       TEXT NOT NULL,
    UNIQUE (user_id, prediction_id),
    FOREIGN KEY (prediction_id, user_id) REFERENCES prediction(prediction_id, user_id)
);
"""


class SaveProblem(Exception):
    def __init__(self, code: str, message: str, status: int):
        super().__init__(message)
        self.code, self.message, self.status = code, message, status


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def open_db(path: Path) -> tuple[sqlite3.Connection, threading.Lock]:
    """One connection shared by the prediction and account stores; writes are serialised by the lock."""
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path), check_same_thread=False)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn, threading.Lock()


class PredictionStore:
    def __init__(self, conn: sqlite3.Connection, lock: threading.Lock):
        self._conn, self._lock = conn, lock
        cols = {r[1] for r in self._conn.execute("PRAGMA table_info(prediction)")}
        if cols and "claimed_at" not in cols:
            # A database from before accounts existed only holds 7-day guest estimates: start the tables again.
            self._conn.executescript("DROP TABLE IF EXISTS future_prediction; DROP TABLE IF EXISTS prediction;")
        self._conn.executescript(DDL)

    # ------------------------------------------------------------------ write
    def save(self, resp: dict, request: dict, user_id: str | None, guest_token: str | None) -> None:
        """Store a new estimate, owned by the signed-in user or else by the guest session."""
        now = datetime.now(UTC)
        outlook = resp["model"]["outlook"]
        guest = (hash_token(guest_token), (now + GUEST_TTL).isoformat()) if user_id is None else (None, None)
        with self._lock, self._conn:
            self._purge_expired(now)
            self._conn.execute(
                "INSERT INTO prediction (prediction_id, user_id, guest_session_hash, guest_expires_at, model_id,"
                " property_segment, input_snapshot, estimated_price_sgd, lower_bound_sgd, upper_bound_sgd,"
                " coverage_level, explanation, response_snapshot, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (
                    resp["prediction_id"],
                    user_id,
                    *guest,
                    resp["model"]["model_id"],
                    "hdb",
                    json.dumps(request),
                    resp["estimated_price"],
                    resp["lower_bound"],
                    resp["upper_bound"],
                    resp["coverage_level"],
                    json.dumps(resp["factors"]),
                    json.dumps(resp),
                    resp["created_at"],
                ),
            )
            for f in resp["future"]:
                for h in f["horizons"]:
                    if not h.get("available"):
                        continue
                    self._conn.execute(
                        "INSERT INTO future_prediction (future_prediction_id, prediction_id, scenario_code, scenario_version,"
                        " horizon_years, model_id, aged_value_sgd, market_change_pct, predicted_price_sgd, lower_bound_sgd,"
                        " upper_bound_sgd, coverage_level, factor_contributions, created_at)"
                        " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                        (
                            str(uuid.uuid4()),
                            resp["prediction_id"],
                            f["scenario"],
                            outlook["scenario_version"],
                            h["years"],
                            outlook["model_id"],
                            h["aged_value"],
                            h["market_change_pct"],
                            h["predicted_price"],
                            h["lower_bound"],
                            h["upper_bound"],
                            h["coverage_level"],
                            json.dumps(h["breakdown"]),
                            resp["created_at"],
                        ),
                    )

    def upgrade_snapshot(self, prediction_id: str, resp: dict) -> None:
        """Store the Premium version of a Free estimate. Saved figures are unchanged (checked by the estimator):
        the stored response gains the 10-year prediction and the economic breakdown, and FUTURE_PREDICTION
        gains the new horizons while the existing rows get the detailed breakdown."""
        stored = {k: v for k, v in resp.items() if k not in ("request", "saved_at", "label")}
        outlook = resp["model"]["outlook"]
        now = datetime.now(UTC).isoformat()
        with self._lock, self._conn:
            self._conn.execute(
                "UPDATE prediction SET response_snapshot = ? WHERE prediction_id = ?",
                (json.dumps(stored), prediction_id),
            )
            for f in resp["future"]:
                for h in f["horizons"]:
                    if not h.get("available"):
                        continue
                    done = self._conn.execute(
                        "UPDATE future_prediction SET factor_contributions = ? WHERE prediction_id = ?"
                        " AND scenario_code = ? AND horizon_years = ?",
                        (json.dumps(h["breakdown"]), prediction_id, f["scenario"], h["years"]),
                    ).rowcount
                    if done:
                        continue
                    self._conn.execute(
                        "INSERT INTO future_prediction (future_prediction_id, prediction_id, scenario_code, scenario_version,"
                        " horizon_years, model_id, aged_value_sgd, market_change_pct, predicted_price_sgd, lower_bound_sgd,"
                        " upper_bound_sgd, coverage_level, factor_contributions, created_at)"
                        " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                        (
                            str(uuid.uuid4()),
                            prediction_id,
                            f["scenario"],
                            outlook["scenario_version"],
                            h["years"],
                            outlook["model_id"],
                            h["aged_value"],
                            h["market_change_pct"],
                            h["predicted_price"],
                            h["lower_bound"],
                            h["upper_bound"],
                            h["coverage_level"],
                            json.dumps(h["breakdown"]),
                            now,
                        ),
                    )

    def _purge_expired(self, now: datetime) -> None:
        """Guest estimates are kept for GUEST_TTL; drop older ones when new ones are written."""
        expired = "SELECT prediction_id FROM prediction WHERE user_id IS NULL AND guest_expires_at < ?"
        self._conn.execute(f"DELETE FROM future_prediction WHERE prediction_id IN ({expired})", (now.isoformat(),))
        self._conn.execute("DELETE FROM prediction WHERE user_id IS NULL AND guest_expires_at < ?", (now.isoformat(),))

    def claim_guest(self, guest_token: str | None, user_id: str) -> int:
        """At sign-in, move this browser's unexpired guest estimates to the account. Returns how many moved."""
        if not guest_token:
            return 0
        t = datetime.now(UTC).isoformat()
        with self._lock, self._conn:
            cur = self._conn.execute(
                "UPDATE prediction SET user_id = ?, claimed_at = ?, guest_session_hash = NULL, guest_expires_at = NULL"
                " WHERE user_id IS NULL AND guest_session_hash = ? AND guest_expires_at >= ?",
                (user_id, t, hash_token(guest_token), t),
            )
        return cur.rowcount

    # ------------------------------------------------------------------ read
    def _owned(self, prediction_id: str, guest_token: str | None, user_id: str | None):
        """The row if the caller owns it (by account or by an unexpired guest session), else None."""
        row = self._conn.execute(
            "SELECT response_snapshot, input_snapshot, user_id, guest_session_hash, guest_expires_at"
            " FROM prediction WHERE prediction_id = ?",
            (prediction_id,),
        ).fetchone()
        if row is None:
            return None
        owner, ghash, gexp = row[2], row[3], row[4]
        if owner is not None:
            return row if owner == user_id else None
        if guest_token and ghash == hash_token(guest_token) and datetime.fromisoformat(gexp) >= datetime.now(UTC):
            return row
        return None

    def get(self, prediction_id: str, guest_token: str | None, user_id: str | None = None) -> dict | None:
        row = self._owned(prediction_id, guest_token, user_id)
        if row is None:
            return None
        out = json.loads(row[0])
        out["prediction_id"] = prediction_id
        out["request"] = json.loads(row[1])
        bm = self._bookmark(prediction_id, user_id) if user_id else None
        out["saved_at"] = bm[0] if bm else None
        out["label"] = bm[1] if bm else None
        return out

    def _bookmark(self, prediction_id: str, user_id: str):
        return self._conn.execute(
            "SELECT saved_at, label FROM saved_prediction WHERE prediction_id = ? AND user_id = ?",
            (prediction_id, user_id),
        ).fetchone()

    # ------------------------------------------------------------------ saved estimates (bookmarks)
    def bookmark(self, prediction_id: str, user_id: str, label: str | None) -> dict:
        owner = self._conn.execute(
            "SELECT user_id FROM prediction WHERE prediction_id = ?", (prediction_id,)
        ).fetchone()
        if owner is None or owner[0] != user_id:
            raise SaveProblem(
                "not_found", "This prediction has expired or belongs to someone else. Predict it again.", 404
            )
        bm = self._bookmark(prediction_id, user_id)
        if bm:
            return {"prediction_id": prediction_id, "saved_at": bm[0], "label": bm[1], "already_saved": True}
        if (
            self._conn.execute("SELECT COUNT(*) FROM saved_prediction WHERE user_id = ?", (user_id,)).fetchone()[0]
            >= MAX_SAVED
        ):
            raise SaveProblem(
                "limit_reached", f"You can keep up to {MAX_SAVED} saved predictions. Delete one first.", 409
            )
        t = datetime.now(UTC).isoformat()
        with self._lock, self._conn:
            self._conn.execute(
                "INSERT INTO saved_prediction VALUES (?,?,?,?,?)", (str(uuid.uuid4()), user_id, prediction_id, label, t)
            )
        return {"prediction_id": prediction_id, "saved_at": t, "label": label, "already_saved": False}

    def relabel(self, prediction_id: str, user_id: str, label: str | None) -> bool:
        with self._lock, self._conn:
            cur = self._conn.execute(
                "UPDATE saved_prediction SET label = ? WHERE prediction_id = ? AND user_id = ?",
                (label, prediction_id, user_id),
            )
        return cur.rowcount == 1

    def unbookmark(self, prediction_id: str, user_id: str) -> bool:
        """Removes only the bookmark. The estimate stays with its owner, unchanged."""
        with self._lock, self._conn:
            cur = self._conn.execute(
                "DELETE FROM saved_prediction WHERE prediction_id = ? AND user_id = ?", (prediction_id, user_id)
            )
        return cur.rowcount == 1

    def list_saved(self, user_id: str) -> list[dict]:
        rows = self._conn.execute(
            "SELECT p.prediction_id, p.response_snapshot, s.saved_at, s.label FROM saved_prediction s"
            " JOIN prediction p ON p.prediction_id = s.prediction_id AND p.user_id = s.user_id"
            " WHERE s.user_id = ? ORDER BY s.saved_at DESC",
            (user_id,),
        ).fetchall()
        return [summary(json.loads(snap), pid, saved_at, label) for pid, snap, saved_at, label in rows]

    def saved_counts(self) -> dict[str, int]:
        return dict(self._conn.execute("SELECT user_id, COUNT(*) FROM saved_prediction GROUP BY user_id").fetchall())

    def counts(self) -> dict:
        saved = self._conn.execute("SELECT COUNT(*) FROM saved_prediction").fetchone()[0]
        r = self._conn.execute(
            "SELECT SUM(user_id IS NOT NULL), SUM(user_id IS NULL), SUM(claimed_at IS NOT NULL) FROM prediction"
        ).fetchone()
        return {"saved": saved, "account": r[0] or 0, "guest": r[1] or 0, "claimed": r[2] or 0}

    @staticmethod
    def new_id() -> str:
        return str(uuid.uuid4())

    @staticmethod
    def new_token() -> str:
        return secrets.token_urlsafe(32)


def summary(snap: dict, prediction_id: str, saved_at: str | None, label: str | None = None) -> dict:
    """The fields a list or comparison needs, taken from a stored response."""
    u = snap["inputs_used"]
    base = snap["future"][0]
    by_year = {h["years"]: h for h in base["horizons"] if h.get("available")}
    five = by_year.get(5)
    three = by_year.get(3)
    other = snap["future"][1] if len(snap["future"]) > 1 else None
    return {
        "prediction_id": prediction_id,
        "saved_at": saved_at,
        "label": label,
        "created_at": snap["created_at"],
        "address": u["address"],
        "postal_code": u.get("postal_code"),
        "town": u.get("town"),
        "flat_type": u["flat_type"],
        "flat_model": u["flat_model"],
        "floor_area_sqm": u["floor_area_sqm"],
        "storey_range": u["storey_range"],
        "remaining_lease_years": u["remaining_lease_years"],
        "estimated_price": snap["estimated_price"],
        "lower_bound": snap["lower_bound"],
        "upper_bound": snap["upper_bound"],
        "price_psm": round(snap["estimated_price"] / u["floor_area_sqm"]),
        "nearest_mrt": snap["location"].get("nearest_mrt"),
        "dist_mrt_km": snap["location"].get("dist_mrt_km"),
        "future": {
            str(y): {k: h[k] for k in ("predicted_price", "lower_bound", "upper_bound", "market_change_pct")}
            for y, h in by_year.items()
        },
        "three_year_price": three["predicted_price"] if three else None,
        "five_year_price": five["predicted_price"] if five else None,
        "scenario": other["scenario"] if other else base["scenario"],
        "scenario_name": other["scenario_name"] if other else None,
        "top_factors": [{"name": f["name"], "effect_sgd": f["effect_sgd"]} for f in snap["factors"][:3]],
        "model_id": snap["model"]["model_id"],
    }
