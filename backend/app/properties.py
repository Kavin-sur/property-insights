"""My properties: flats a user owns or is considering, each linked to its predictions (USER_PROPERTY).

A property keeps the details used for its next prediction. Editing them, for example after a renovation, or predicting
again adds a new result; earlier results are never changed. Removing a property keeps its predictions in the account.
Access follows the plan: every signed-in user can keep properties. "Own" or "considering" only says why the user keeps
the flat and which tools the page shows first.

The offer check compares an asking price with the estimate. It is a guide, not HDB's valuation, which HDB gives only
after the buyer has an Option to Purchase.
"""

from __future__ import annotations

import json
import sqlite3
import threading
import uuid
from datetime import UTC, datetime

from . import settings
from .store import SaveProblem, summary

MAX_PROPERTIES = 20
PURPOSES = ("own", "considering")
DDL = """
CREATE TABLE IF NOT EXISTS user_property (
    user_property_id  TEXT PRIMARY KEY,
    user_id           TEXT NOT NULL REFERENCES app_user(user_id),
    name              TEXT NOT NULL CHECK (length(name) BETWEEN 1 AND 80),
    purpose           TEXT NOT NULL CHECK (purpose IN ('own', 'considering')),
    property_segment  TEXT NOT NULL,
    input_snapshot    TEXT NOT NULL,
    asking_price_sgd  REAL CHECK (asking_price_sgd IS NULL OR asking_price_sgd > 0),
    created_at        TEXT NOT NULL,
    updated_at        TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS user_property_owner ON user_property(user_id, updated_at);
"""
COLS = "user_property_id, name, purpose, input_snapshot, asking_price_sgd, created_at, updated_at"


def now() -> str:
    return datetime.now(UTC).isoformat()


def title(address: str) -> str:
    return " ".join(w.capitalize() for w in address.split())


class PropertyStore:
    def __init__(self, conn: sqlite3.Connection, lock: threading.Lock):
        self._conn, self._lock = conn, lock
        self._conn.executescript(DDL)
        if "user_property_id" not in {r[1] for r in self._conn.execute("PRAGMA table_info(prediction)")}:
            self._conn.execute(
                "ALTER TABLE prediction ADD COLUMN user_property_id TEXT REFERENCES user_property(user_property_id)"
            )
        self._conn.execute("CREATE INDEX IF NOT EXISTS prediction_property ON prediction(user_property_id, created_at)")
        self._conn.commit()

    @staticmethod
    def _dict(row) -> dict:
        d = dict(
            zip(
                ["property_id", "name", "purpose", "inputs", "asking_price", "created_at", "updated_at"],
                row,
                strict=True,
            )
        )
        d["inputs"] = json.loads(d["inputs"])
        return d

    def get(self, property_id: str, user_id: str) -> dict:
        row = self._conn.execute(
            f"SELECT {COLS} FROM user_property WHERE user_property_id = ? AND user_id = ?",  # noqa: S608
            (property_id, user_id),
        ).fetchone()
        if row is None:  # same answer whether it does not exist or belongs to someone else
            raise SaveProblem("not_found", "Property not found.", 404)
        return self._dict(row)

    def list(self, user_id: str) -> list[dict]:
        rows = self._conn.execute(
            f"SELECT {COLS} FROM user_property WHERE user_id = ? ORDER BY updated_at DESC",  # noqa: S608
            (user_id,),
        ).fetchall()
        out = []
        for r in rows:
            d = self._dict(r)
            hist = self.history(d["property_id"], user_id)
            out.append(d | {"latest": hist[0] if hist else None, "results": len(hist)})
        return out

    def history(self, property_id: str, user_id: str) -> list[dict]:
        """Every result for the property, newest first, with what differs from the one before it."""
        rows = self._conn.execute(
            "SELECT prediction_id, response_snapshot, input_snapshot FROM prediction"
            " WHERE user_property_id = ? AND user_id = ? ORDER BY created_at",
            (property_id, user_id),
        ).fetchall()
        out, before = [], None
        for pid, snap, inputs in rows:
            s, req = json.loads(snap), json.loads(inputs)
            item = summary(s, pid, None, None)
            changed = []
            if before:
                b_item, b_req, b_snap = before
                if (req.get("details") or []) != (b_req.get("details") or []):
                    changed.append("Extra details")
                same = ("flat_type", "floor_area_sqm", "storey_range", "flat_model")
                if any(s["inputs_used"].get(k) != b_snap["inputs_used"].get(k) for k in same):
                    changed.append("Flat details")
                if (
                    s["model"]["model_id"] != b_snap["model"]["model_id"]
                    or s["market_level"]["label"] != b_snap["market_level"]["label"]
                ):
                    changed.append("Newer sales and prices")
                item["change"] = item["estimated_price"] - b_item["estimated_price"]
            out.append(item | {"changed": changed})
            before = (item, req, s)
        return out[::-1]

    def create(self, user_id: str, prediction_id: str, purpose: str, name: str | None, asking: float | None) -> str:
        """Keep the flat of a prediction the user owns, and link that prediction to it."""
        row = self._conn.execute(
            "SELECT input_snapshot, property_segment, user_property_id FROM prediction WHERE prediction_id = ? AND user_id = ?",
            (prediction_id, user_id),
        ).fetchone()
        if row is None:
            raise SaveProblem("not_found", "This prediction was not found. Predict it again.", 404)
        if row[2]:
            return row[2]  # already kept: a double click must not add it twice
        if (
            self._conn.execute("SELECT COUNT(*) FROM user_property WHERE user_id = ?", (user_id,)).fetchone()[0]
            >= MAX_PROPERTIES
        ):
            raise SaveProblem(
                "limit_reached", f"You can keep up to {MAX_PROPERTIES} properties. Remove one first.", 409
            )
        inputs = {k: v for k, v in json.loads(row[0]).items() if k != "scenario"}
        snap = self._conn.execute(
            "SELECT json_extract(response_snapshot, '$.inputs_used.address') FROM prediction WHERE prediction_id = ?",
            (prediction_id,),
        ).fetchone()[0]
        inputs["address"] = snap or inputs["address"]  # the block's own address, also when a postal code was typed
        pid, t = str(uuid.uuid4()), now()
        with self._lock, self._conn:
            self._conn.execute(
                "INSERT INTO user_property VALUES (?,?,?,?,?,?,?,?,?)",
                (pid, user_id, name or title(inputs["address"]), purpose, row[1], json.dumps(inputs), asking, t, t),
            )
            self._conn.execute(
                "UPDATE prediction SET user_property_id = ? WHERE prediction_id = ?", (pid, prediction_id)
            )
        return pid

    def update(self, property_id: str, user_id: str, changes: dict) -> None:
        cur = self.get(property_id, user_id) | changes
        with self._lock, self._conn:
            self._conn.execute(
                "UPDATE user_property SET name = ?, purpose = ?, asking_price_sgd = ?, updated_at = ?"
                " WHERE user_property_id = ?",
                (cur["name"], cur["purpose"], cur["asking_price"], now(), property_id),
            )

    def add_result(self, property_id: str, user_id: str, prediction_id: str, inputs: dict) -> None:
        with self._lock, self._conn:
            self._conn.execute(
                "UPDATE prediction SET user_property_id = ? WHERE prediction_id = ? AND user_id = ?",
                (property_id, prediction_id, user_id),
            )
            self._conn.execute(
                "UPDATE user_property SET input_snapshot = ?, updated_at = ? WHERE user_property_id = ?",
                (json.dumps(inputs), now(), property_id),
            )

    def of_prediction(self, prediction_id: str) -> str | None:
        row = self._conn.execute(
            "SELECT user_property_id FROM prediction WHERE prediction_id = ?", (prediction_id,)
        ).fetchone()
        return row and row[0]

    def remove(self, property_id: str, user_id: str) -> None:
        self.get(property_id, user_id)
        with self._lock, self._conn:
            self._conn.execute(
                "UPDATE prediction SET user_property_id = NULL WHERE user_property_id = ?", (property_id,)
            )
            self._conn.execute("DELETE FROM user_property WHERE user_property_id = ?", (property_id,))


# ------------------------------------------------------------------ offer check
def stamp_duty(price: float) -> int:
    """Buyer's Stamp Duty on a home (IRAS rates in settings), rounded down to the dollar."""
    duty, left = 0.0, price
    for band, rate in settings.STAMP_DUTY_BANDS:
        part = min(left, band)
        duty += part * rate
        left -= part
        if left <= 0:
            break
    return max(1, int(duty + 1e-6))


def upfront(asking: float, value: float) -> dict:
    """What the buyer pays without a loan if HDB values the flat at `value`."""
    base = min(asking, value)
    down = round(base * (1 - settings.LOAN_LIMIT))
    gap = round(max(0.0, asking - value))
    duty = stamp_duty(max(asking, value))
    return {
        "value": round(value),
        "down_payment": down,
        "cash_gap": gap,
        "stamp_duty": duty,
        "total": down + gap + duty,
    }


def offer_check(asking: float, snap: dict, budget_range: str | None) -> dict:
    est, lo, hi = snap["estimated_price"], snap["lower_bound"], snap["upper_bound"]
    typical = snap["model"]["metrics"]["mape"]  # how far the estimate usually is from the real price, from testing
    fair_lo, fair_hi = round(est * (1 - typical), -3), round(est * (1 + typical), -3)
    if asking > hi:
        verdict = "above_range"
    elif asking > fair_hi:
        verdict = "above"
    elif asking >= fair_lo:
        verdict = "close"
    elif asking >= lo:
        verdict = "below"
    else:
        verdict = "below_range"
    budget = None
    band = next(((a, b) for code, a, b in settings.BUDGETS if code == budget_range), None)
    if band:
        budget = {
            "label": settings.budget_label(*band),
            "fit": "over" if asking > band[1] else "under" if asking < band[0] else "within",
        }
    paid = asking + stamp_duty(asking)
    years = [
        {"years": h["years"], "predicted_price": h["predicted_price"], "covers": h["predicted_price"] >= paid}
        for h in snap["future"][0]["horizons"]
        if h.get("available")
    ]
    return {
        "asking_price": asking,
        "estimate": est,
        "lower_bound": lo,
        "upper_bound": hi,
        "usual_low": fair_lo,
        "usual_high": fair_hi,
        "typical_error_pct": round(typical * 100, 1),
        "difference": asking - est,
        "difference_pct": round((asking / est - 1) * 100, 1),
        "verdict": verdict,
        "budget": budget,
        "cash": [
            {"case": "asking", **upfront(asking, asking)},
            {"case": "estimate", **upfront(asking, est)},
            {"case": "low", **upfront(asking, lo)},
        ],
        "loan_limit_pct": round(settings.LOAN_LIMIT * 100),
        "break_even": {
            "price": round(paid),
            "growth_pct": round((paid / est - 1) * 100, 1),
            "first_year": next((y["years"] for y in years if y["covers"]), None),
            "years": years,
        },
        "sources": settings.BUYING_SOURCES,
    }
