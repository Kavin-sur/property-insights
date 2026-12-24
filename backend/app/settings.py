"""Product settings in one place. Every value the pages show comes from here (through /api/meta), from the data or from
the trained models, so nothing has to be changed in two places. Those marked (env) can be set on the server.
"""

from __future__ import annotations

import os
from datetime import timedelta

# plans
PREMIUM_PRICE_SGD = float(os.environ.get("PREMIUM_PRICE_SGD", "9.90"))  # (env)
PREMIUM_PERIOD = timedelta(days=int(os.environ.get("PREMIUM_PERIOD_DAYS", "30")))  # (env)
HORIZONS = [1, 3, 5, 10]  # years ahead; the market model is back-tested at each of these
FREE_HORIZONS = [1, 3]  # the others are Premium
PREMIUM_HORIZONS = [y for y in HORIZONS if y not in FREE_HORIZONS]

# the one flat, and the one block, that visitors see on the landing page (env)
EXAMPLE_FLAT = {
    "property_type": "hdb",
    "address": os.environ.get("EXAMPLE_ADDRESS", "520275"),
    "flat_type": os.environ.get("EXAMPLE_FLAT_TYPE", "4 ROOM"),
    "floor_area_sqm": float(os.environ.get("EXAMPLE_FLOOR_AREA", "105")),
    "storey_range": os.environ.get("EXAMPLE_STOREYS", "10 TO 12"),
}
EXAMPLE_BLOCK = os.environ.get("EXAMPLE_BLOCK", "683297")  # near a station that has not opened yet

SOURCE_URL = os.environ.get("SOURCE_URL", "https://github.com/Kavin-sur/property-insights")  # (env)

# budget choices on the sign-up form: code, from, to (SGD)
BUDGETS = [
    ("under_400k", 0, 400_000),
    ("400k_600k", 400_000, 600_000),
    ("600k_800k", 600_000, 800_000),
    ("800k_1m", 800_000, 1_000_000),
    ("over_1m", 1_000_000, float("inf")),
]


# buying costs used by the offer check. Rates checked on 24 Dec 2026; update them here when the rules change.
STAMP_DUTY_BANDS = [  # Buyer's Stamp Duty for homes, from 15 Feb 2023: (slice of the price, rate)
    (180_000, 0.01),
    (180_000, 0.02),
    (640_000, 0.03),
    (500_000, 0.04),
    (1_500_000, 0.05),
    (float("inf"), 0.06),
]
LOAN_LIMIT = 0.75  # most a housing loan can cover, of the lower of the price and HDB's value
BUYING_SOURCES = {
    "stamp_duty": "https://www.iras.gov.sg/quick-links/tax-rates/stamp-duty",
    "loan": "https://www.hdb.gov.sg/residential/buying-a-flat/buying-procedure-for-resale-flats/plan-source-and-contract"
    "/mode-of-financing",
}


def years_text(years: list[int]) -> str:
    """[5, 10] -> '5 and 10'"""
    y = [str(v) for v in years]
    return y[0] if len(y) == 1 else f"{', '.join(y[:-1])} and {y[-1]}"


def short_money(v: float) -> str:
    return f"S${v / 1e6:g}m" if v >= 1e6 else f"S${v / 1e3:g}k"


def budget_label(lo: float, hi: float, money=short_money) -> str:
    if not lo:
        return f"Under {money(hi)}"
    return f"Over {money(lo)}" if hi == float("inf") else f"{money(lo)} to {money(hi)}"
