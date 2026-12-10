"""Prediction snapshot storage.

Follows the PREDICTION and FUTURE_PREDICTION tables in Section 9.2 of the specification. The prototype
uses SQLite so it runs without a database server; the full design uses PostgreSQL (see schema.sql).
Anonymous predictions belong to a guest session: only the SHA-256 hash of the guest token is stored,
and a prediction can only be read back with the same token.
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

DDL = """
CREATE TABLE IF NOT EXISTS prediction (
    prediction_id        TEXT PRIMARY KEY,
    user_id              TEXT,
    guest_session_hash   TEXT,
    guest_expires_at     TEXT,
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
    CHECK ((lower_bound_sgd IS NULL AND upper_bound_sgd IS NULL AND coverage_level IS NULL)
        OR (lower_bound_sgd <= upper_bound_sgd AND coverage_level > 0 AND coverage_level < 1))
);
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
"""


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


class PredictionStore:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(str(path), check_same_thread=False)
        self._conn.executescript(DDL)
        self._lock = threading.Lock()

    def save(self, guest_token: str, resp: dict, request: dict) -> None:
        now = datetime.now(UTC)
        outlook = resp["model"]["outlook"]
        with self._lock, self._conn:
            self._purge_expired(now)
            self._conn.execute(
                "INSERT INTO prediction (prediction_id, guest_session_hash, guest_expires_at, model_id, property_segment,"
                " input_snapshot, estimated_price_sgd, lower_bound_sgd, upper_bound_sgd, coverage_level, explanation,"
                " response_snapshot, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (
                    resp["prediction_id"],
                    hash_token(guest_token),
                    (now + GUEST_TTL).isoformat(),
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

    def _purge_expired(self, now: datetime) -> None:
        """Guest predictions are kept for GUEST_TTL; drop older ones when new ones are written."""
        expired = "SELECT prediction_id FROM prediction WHERE user_id IS NULL AND guest_expires_at < ?"
        self._conn.execute(f"DELETE FROM future_prediction WHERE prediction_id IN ({expired})", (now.isoformat(),))
        self._conn.execute("DELETE FROM prediction WHERE user_id IS NULL AND guest_expires_at < ?", (now.isoformat(),))

    def get(self, prediction_id: str, guest_token: str | None) -> dict | None:
        if not guest_token:
            return None
        row = self._conn.execute(
            "SELECT response_snapshot, guest_expires_at FROM prediction WHERE prediction_id = ? AND guest_session_hash = ?",
            (prediction_id, hash_token(guest_token)),
        ).fetchone()
        if not row or datetime.fromisoformat(row[1]) < datetime.now(UTC):
            return None
        return json.loads(row[0])

    @staticmethod
    def new_id() -> str:
        return str(uuid.uuid4())

    @staticmethod
    def new_token() -> str:
        return secrets.token_urlsafe(32)
