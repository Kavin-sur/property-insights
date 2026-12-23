"""Extra property details: categories that admins manage and sellers can add to a prediction.

Why this exists
The valuation model learns only from what official records contain: town, flat type and model, size, storey,
lease and location. It cannot see a renovated kitchen, extra air-conditioners or new flooring, yet these change
what a buyer pays. A user can add such details to a prediction. Each choice carries an adjustment, set by an admin,
that is applied on top of the model's estimate and shown separately, so the user always sees both the model's
figure and the effect of what they added. Details are optional; a user who is only checking prices skips them.

Rules (PROPERTY_CATEGORY, CATEGORY_OPTION and PREDICTION_DETAIL in Section 9.2)
- A category has an input type: 'choice' (pick one option), 'multi' (pick any), 'count' (a number of units, each
  worth the option's adjustment) or 'yesno' (one option that applies or not).
- An option's adjustment is a percentage of the model's estimate, between -10% and +10%.
- A category may have a useful life in years (renovations, appliances). Its adjustment then shrinks evenly from the
  year the work was done and reaches zero at the end of that life, both today and in future predictions.
- The adjustments added together are capped at +/-15% of the model's estimate, so details can refine but never
  override what the model learned from real sales.
- Admins add, edit and retire categories and options. A retired one is no longer offered, but predictions that used
  it keep the adjustment they were given; every prediction stores exactly what was applied.
"""

from __future__ import annotations

import sqlite3
import threading
import uuid
from datetime import UTC, datetime

INPUT_TYPES = ("choice", "multi", "count", "yesno")
MAX_OPTION_PCT = 10.0
TOTAL_CAP_PCT = 15.0
MAX_COUNT = 10
GROUPS = ["Renovation", "Fittings and appliances", "Condition and position"]

DDL = """
CREATE TABLE IF NOT EXISTS property_category (
    category_id    TEXT PRIMARY KEY,
    name           TEXT NOT NULL UNIQUE CHECK (length(name) BETWEEN 2 AND 60),
    group_name     TEXT NOT NULL CHECK (length(group_name) BETWEEN 2 AND 40),
    description    TEXT CHECK (description IS NULL OR length(description) <= 200),
    input_type     TEXT NOT NULL CHECK (input_type IN ('choice', 'multi', 'count', 'yesno')),
    unit_label     TEXT,
    max_count      INTEGER CHECK (max_count IS NULL OR max_count BETWEEN 1 AND 10),
    life_years     INTEGER CHECK (life_years IS NULL OR life_years BETWEEN 1 AND 50),
    status         TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'retired')),
    display_order  INTEGER NOT NULL DEFAULT 0,
    created_by     TEXT NOT NULL,
    created_at     TEXT NOT NULL,
    updated_at     TEXT NOT NULL,
    CHECK (input_type != 'count' OR (unit_label IS NOT NULL AND max_count IS NOT NULL))
);
CREATE TABLE IF NOT EXISTS category_option (
    option_id      TEXT PRIMARY KEY,
    category_id    TEXT NOT NULL REFERENCES property_category(category_id),
    label          TEXT NOT NULL CHECK (length(label) BETWEEN 1 AND 60),
    effect_pct     REAL NOT NULL CHECK (effect_pct BETWEEN -10 AND 10),
    status         TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'retired')),
    display_order  INTEGER NOT NULL DEFAULT 0,
    UNIQUE (category_id, label)
);
CREATE TABLE IF NOT EXISTS prediction_detail (
    prediction_id    TEXT NOT NULL REFERENCES prediction(prediction_id),
    category_id      TEXT NOT NULL REFERENCES property_category(category_id),
    option_id        TEXT NOT NULL REFERENCES category_option(option_id),
    quantity         INTEGER NOT NULL DEFAULT 1 CHECK (quantity BETWEEN 1 AND 10),
    year_done        INTEGER,
    effect_pct_today REAL NOT NULL,
    PRIMARY KEY (prediction_id, category_id, option_id)
);
"""

# The starting list. Adjustments are the project team's indicative figures from published renovation and resale
# guides; admins refine them and add categories that are missing.
SEED = [
    (
        "Kitchen renovation",
        "Renovation",
        "Work done on the kitchen since the flat was built.",
        "choice",
        None,
        None,
        15,
        [("Fully remodelled (cabinets, worktop, tiles)", 3.0), ("Partly updated (cabinets or worktop)", 1.5)],
    ),
    (
        "Bathroom renovation",
        "Renovation",
        "Work done on the bathrooms.",
        "choice",
        None,
        None,
        15,
        [("All bathrooms fully redone", 2.0), ("One bathroom redone", 1.0)],
    ),
    (
        "Flooring",
        "Renovation",
        "The main flooring in the living areas and bedrooms.",
        "choice",
        None,
        None,
        20,
        [("New vinyl or laminate throughout", 1.0), ("New homogeneous tiles or marble", 1.5)],
    ),
    (
        "Electrical rewiring",
        "Renovation",
        "The electrical wiring was replaced.",
        "yesno",
        None,
        None,
        30,
        [("Rewired", 0.8)],
    ),
    (
        "Built-in carpentry",
        "Renovation",
        "Wardrobes, cabinets and storage built into the flat.",
        "choice",
        None,
        None,
        15,
        [("Extensive (most rooms)", 1.5), ("Some (one or two rooms)", 0.7)],
    ),
    (
        "Air-conditioner units",
        "Fittings and appliances",
        "Air-conditioner units installed (indoor units).",
        "count",
        "units",
        6,
        10,
        [("Per unit", 0.4)],
    ),
    (
        "Water heater",
        "Fittings and appliances",
        "A storage or instant water heater installed.",
        "yesno",
        None,
        None,
        10,
        [("Installed", 0.2)],
    ),
    (
        "Window grilles and screens",
        "Fittings and appliances",
        "Grilles or mosquito screens on the windows.",
        "yesno",
        None,
        None,
        20,
        [("Installed", 0.3)],
    ),
    (
        "Overall condition",
        "Condition and position",
        "How ready the flat is to move into.",
        "choice",
        None,
        None,
        None,
        [("Move-in ready", 1.0), ("Needs some work", -2.0), ("Needs full renovation", -4.0)],
    ),
    (
        "View",
        "Condition and position",
        "What the main windows look out on.",
        "choice",
        None,
        None,
        None,
        [("Unblocked or greenery view", 2.0), ("Partly blocked", 0.5), ("Facing another block closely", -1.0)],
    ),
    (
        "Corner unit",
        "Condition and position",
        "The flat is at the end of its corridor or block.",
        "yesno",
        None,
        None,
        None,
        [("Corner unit", 1.0)],
    ),
    (
        "Facing a main road",
        "Condition and position",
        "Windows face a main road or expressway.",
        "yesno",
        None,
        None,
        None,
        [("Faces a main road", -1.5)],
    ),
]


class DetailProblem(Exception):
    def __init__(self, code: str, message: str, field: str | None = None, status: int = 422):
        super().__init__(message)
        self.code, self.message, self.field, self.status = code, message, field, status


def now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


class CategoryStore:
    def __init__(self, conn: sqlite3.Connection, lock: threading.Lock):
        self._conn, self._lock = conn, lock
        self._conn.executescript(DDL)
        if self._conn.execute("SELECT COUNT(*) FROM property_category").fetchone()[0] == 0:
            for i, (name, group, desc, kind, unit, max_count, life, options) in enumerate(SEED):
                self._insert(
                    {
                        "name": name,
                        "group_name": group,
                        "description": desc,
                        "input_type": kind,
                        "unit_label": unit,
                        "max_count": max_count,
                        "life_years": life,
                        "options": [{"label": lab, "effect_pct": pct} for lab, pct in options],
                    },
                    "system",
                    order=i,
                )

    # ------------------------------------------------------------------ reading
    def all(self, include_retired: bool = False) -> list[dict]:
        cur = self._conn.execute(
            "SELECT * FROM property_category"
            + ("" if include_retired else " WHERE status = 'active'")
            + " ORDER BY display_order, name"
        )
        cur.row_factory = sqlite3.Row
        cats = [dict(r) for r in cur.fetchall()]
        cur = self._conn.execute("SELECT * FROM category_option ORDER BY display_order, label")
        cur.row_factory = sqlite3.Row
        opts: dict[str, list] = {}
        for o in cur.fetchall():
            if include_retired or o["status"] == "active":
                opts.setdefault(o["category_id"], []).append(dict(o))
        for c in cats:
            c["options"] = opts.get(c["category_id"], [])
        return [c for c in cats if c["options"] or include_retired]

    def _get(self, category_id: str) -> dict | None:
        return next((c for c in self.all(include_retired=True) if c["category_id"] == category_id), None)

    # ------------------------------------------------------------------ admin changes
    def _check(self, c: dict) -> dict:
        name, group = " ".join(c["name"].split()), " ".join(c["group_name"].split())
        if not 2 <= len(name) <= 60:
            raise DetailProblem("invalid_category", "Give the category a name of 2 to 60 characters.", "name")
        if not 2 <= len(group) <= 40:
            raise DetailProblem("invalid_category", "Choose or type a group of 2 to 40 characters.", "group_name")
        kind = c["input_type"]
        if kind not in INPUT_TYPES:
            raise DetailProblem("invalid_category", "Choose how users answer this category.", "input_type")
        opts = [o for o in c["options"] if o.get("status", "active") == "active"]
        labels = [" ".join(o["label"].split()) for o in opts]
        if not opts or any(not 1 <= len(lab) <= 60 for lab in labels) or len(set(labels)) != len(labels):
            raise DetailProblem(
                "invalid_category", "Give each option a different label of up to 60 characters.", "options"
            )
        if kind in ("yesno", "count") and len(opts) != 1:
            raise DetailProblem("invalid_category", "This kind of category has exactly one option.", "options")
        if kind in ("choice", "multi") and len(opts) < 1:
            raise DetailProblem("invalid_category", "Add at least one option.", "options")
        for o in c["options"]:
            if not -MAX_OPTION_PCT <= float(o["effect_pct"]) <= MAX_OPTION_PCT:
                raise DetailProblem(
                    "invalid_category",
                    f"Each adjustment must be between -{MAX_OPTION_PCT:g}% and {MAX_OPTION_PCT:g}%.",
                    "options",
                )
        unit, max_count = c.get("unit_label"), c.get("max_count")
        if kind == "count":
            if not unit or not (isinstance(max_count, int) and 1 <= max_count <= MAX_COUNT):
                raise DetailProblem(
                    "invalid_category", f"Name the unit and set a maximum of 1 to {MAX_COUNT}.", "max_count"
                )
        else:
            unit, max_count = None, None
        life = c.get("life_years")
        if life is not None and not (isinstance(life, int) and 1 <= life <= 50):
            raise DetailProblem(
                "invalid_category", "Set a useful life of 1 to 50 years, or leave it empty.", "life_years"
            )
        desc = (c.get("description") or "").strip() or None
        if desc and len(desc) > 200:
            raise DetailProblem("invalid_category", "Keep the description to 200 characters.", "description")
        return {
            "name": name,
            "group_name": group,
            "description": desc,
            "input_type": kind,
            "unit_label": unit,
            "max_count": max_count,
            "life_years": life,
            "options": c["options"],
        }

    def _insert(self, c: dict, admin_email: str, order: int | None = None) -> str:
        c = self._check(c)
        cid, t = str(uuid.uuid4()), now()
        if order is None:
            order = (self._conn.execute("SELECT MAX(display_order) FROM property_category").fetchone()[0] or 0) + 1
        try:
            with self._lock, self._conn:
                self._conn.execute(
                    "INSERT INTO property_category (category_id, name, group_name, description, input_type, unit_label,"
                    " max_count, life_years, display_order, created_by, created_at, updated_at)"
                    " VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                    (
                        cid,
                        c["name"],
                        c["group_name"],
                        c["description"],
                        c["input_type"],
                        c["unit_label"],
                        c["max_count"],
                        c["life_years"],
                        order,
                        admin_email,
                        t,
                        t,
                    ),
                )
                for i, o in enumerate(c["options"]):
                    self._conn.execute(
                        "INSERT INTO category_option (option_id, category_id, label, effect_pct, display_order)"
                        " VALUES (?,?,?,?,?)",
                        (str(uuid.uuid4()), cid, " ".join(o["label"].split()), round(float(o["effect_pct"]), 2), i),
                    )
        except sqlite3.IntegrityError:
            raise DetailProblem("name_taken", "A category with this name already exists.", "name", 409) from None
        return cid

    def create(self, c: dict, admin_email: str) -> dict:
        return self._get(self._insert(c, admin_email))

    def update(self, category_id: str, c: dict) -> dict:
        """Change a category. Options with an option_id are updated, new ones added; leaving one out retires it."""
        old = self._get(category_id)
        if old is None:
            raise DetailProblem("not_found", "Category not found.", None, 404)
        if c["input_type"] != old["input_type"]:
            raise DetailProblem(
                "type_locked",
                "The answer type cannot change once a category exists. Retire it and add a new one.",
                "input_type",
            )
        c = self._check(c)
        known = {o["option_id"] for o in old["options"]}
        # An answer that was removed earlier and is typed in again comes back, instead of clashing with its old name
        retired = {o["label"]: o["option_id"] for o in old["options"] if o["status"] == "retired"}
        for o in c["options"]:
            if not o.get("option_id"):
                o["option_id"] = retired.get(" ".join(o["label"].split()))
        try:
            with self._lock, self._conn:
                self._conn.execute(
                    "UPDATE property_category SET name=?, group_name=?, description=?, unit_label=?, max_count=?,"
                    " life_years=?, updated_at=? WHERE category_id=?",
                    (
                        c["name"],
                        c["group_name"],
                        c["description"],
                        c["unit_label"],
                        c["max_count"],
                        c["life_years"],
                        now(),
                        category_id,
                    ),
                )
                kept = set()
                for i, o in enumerate(c["options"]):
                    label = " ".join(o["label"].split())
                    if o.get("option_id") in known:
                        kept.add(o["option_id"])
                        self._conn.execute(
                            "UPDATE category_option SET label=?, effect_pct=?, status='active', display_order=?"
                            " WHERE option_id=?",
                            (label, round(float(o["effect_pct"]), 2), i, o["option_id"]),
                        )
                    else:
                        self._conn.execute(
                            "INSERT INTO category_option (option_id, category_id, label, effect_pct, display_order)"
                            " VALUES (?,?,?,?,?)",
                            (str(uuid.uuid4()), category_id, label, round(float(o["effect_pct"]), 2), i),
                        )
                for oid in known - kept:
                    self._conn.execute("UPDATE category_option SET status='retired' WHERE option_id=?", (oid,))
        except sqlite3.IntegrityError:
            raise DetailProblem(
                "name_taken", "A category or option with this name already exists.", "name", 409
            ) from None
        return self._get(category_id)

    def set_status(self, category_id: str, status: str) -> dict:
        if self._get(category_id) is None:
            raise DetailProblem("not_found", "Category not found.", None, 404)
        with self._lock, self._conn:
            self._conn.execute(
                "UPDATE property_category SET status=?, updated_at=? WHERE category_id=?", (status, now(), category_id)
            )
        return self._get(category_id)

    def usage(self) -> dict[str, int]:
        """How many predictions used each category (admins see which details people add)."""
        return dict(
            self._conn.execute(
                "SELECT category_id, COUNT(DISTINCT prediction_id) FROM prediction_detail GROUP BY category_id"
            )
        )

    # ------------------------------------------------------------------ applying details to a prediction
    def resolve(self, choices: list[dict], lease_year: int | None, this_year: int) -> list[dict]:
        """Check the user's answers against the active categories and return what will be applied."""
        cats = {c["category_id"]: c for c in self.all()}
        seen, out = set(), []
        for ch in choices:
            c = cats.get(ch["category_id"])
            if c is None:
                raise DetailProblem(
                    "unknown_detail", "One of the details is no longer offered. Reload the form.", "details"
                )
            if c["category_id"] in seen:
                raise DetailProblem("duplicate_detail", f"'{c['name']}' was given twice.", "details")
            seen.add(c["category_id"])
            opts = {o["option_id"]: o for o in c["options"]}
            ids = list(dict.fromkeys(ch.get("option_ids") or []))
            if not ids or any(i not in opts for i in ids):
                raise DetailProblem("invalid_detail", f"Choose an answer for '{c['name']}'.", "details")
            if c["input_type"] in ("choice", "yesno", "count") and len(ids) != 1:
                raise DetailProblem("invalid_detail", f"Choose one answer for '{c['name']}'.", "details")
            qty = 1
            if c["input_type"] == "count":
                qty = ch.get("quantity") or 0
                if not 1 <= qty <= c["max_count"]:
                    raise DetailProblem(
                        "invalid_detail", f"Enter 1 to {c['max_count']} {c['unit_label']} for '{c['name']}'.", "details"
                    )
            year = ch.get("year_done")
            if c["life_years"] is None:
                year = None
            elif year is not None:
                earliest = lease_year or 1960
                if not earliest <= year <= this_year:
                    raise DetailProblem(
                        "invalid_detail",
                        f"The year for '{c['name']}' must be between {earliest} and {this_year}.",
                        "details",
                    )
            for i in ids:
                o = opts[i]
                out.append(
                    {
                        "category_id": c["category_id"],
                        "category": c["name"],
                        "group": c["group_name"],
                        "option_id": i,
                        "option": o["label"],
                        "quantity": qty,
                        "unit_label": c["unit_label"],
                        "year_done": year,
                        "life_years": c["life_years"],
                        "effect_pct": round(o["effect_pct"] * qty, 2),
                    }
                )
        return out

    def record(self, prediction_id: str, items: list[dict]) -> None:
        if not items:
            return
        with self._lock, self._conn:
            for it in items:
                self._conn.execute(
                    "INSERT INTO prediction_detail VALUES (?,?,?,?,?,?)",
                    (
                        prediction_id,
                        it["category_id"],
                        it["option_id"],
                        it["quantity"],
                        it["year_done"],
                        it["effect_pct_today"],
                    ),
                )


def effect_at(item: dict, this_year: float, years_ahead: float) -> float:
    """The item's adjustment (percent) a number of years from now. Work with a useful life wears off evenly."""
    pct = item["effect_pct"]
    if not item.get("life_years"):
        return pct
    age = max(0.0, this_year - (item["year_done"] or this_year)) + years_ahead
    return pct * max(0.0, 1 - age / item["life_years"])


def capped(total_pct: float) -> float:
    return max(-TOTAL_CAP_PCT, min(TOTAL_CAP_PCT, total_pct))


def apply(result: dict, items: list[dict], this_year: float) -> None:
    """Adjust a prediction in place for the user's extra details.

    Today: price x (1 + capped total). Future: the model's predicted price x (1 + capped total at that date), and the
    steps from today's price to the future price gain one line for details wearing off, so they still add up.
    """
    if not items:
        result["details"] = None
        return
    for it in items:
        it["effect_pct_today"] = round(effect_at(it, this_year, 0), 2)
    t0 = capped(sum(it["effect_pct_today"] for it in items)) / 100
    model_price = result["estimated_price"]
    for it in items:
        it["effect_sgd"] = round(model_price * it["effect_pct_today"] / 100, -2)
    result["details"] = {
        "model_estimate": model_price,
        "model_lower_bound": result["lower_bound"],
        "model_upper_bound": result["upper_bound"],
        "items": items,
        "total_pct": round(t0 * 100, 2),
        "total_sgd": round(model_price * t0, -3),
        "cap_pct": TOTAL_CAP_PCT,
        "capped": abs(sum(it["effect_pct_today"] for it in items)) > TOTAL_CAP_PCT,
    }
    result["estimated_price"] = round(model_price * (1 + t0), -3)
    result["lower_bound"] = round(result["lower_bound"] * (1 + t0), -3)
    result["upper_bound"] = round(result["upper_bound"] * (1 + t0), -3)
    for f in result["future"]:
        for h in f["horizons"]:
            if not h.get("available"):
                continue
            th = capped(sum(effect_at(it, this_year, h["years"]) for it in items)) / 100
            model_pred = h["predicted_price"]
            for b in h["breakdown"]:
                b["effect_sgd"] = round(b["effect_sgd"] * (1 + t0), -2)
            wear = model_pred * (th - t0)
            if abs(wear) >= 100:
                h["breakdown"].append(
                    {"key": "details", "name": "Your extra details wearing off with age", "effect_sgd": round(wear, -2)}
                )
                h["breakdown"].sort(key=lambda x: -abs(x["effect_sgd"]))
            h["details_pct"] = round(th * 100, 2)
            h["model_predicted_price"] = model_pred
            h["predicted_price"] = round(model_pred * (1 + th), -3)
            h["lower_bound"] = round(h["lower_bound"] * (1 + th), -3)
            h["upper_bound"] = round(h["upper_bound"] * (1 + th), -3)
            h["aged_value"] = round(h["aged_value"] * (1 + t0), -3)
