"""The signed-in home page: what each user sees, decided from their profile (USER_PROFILE).

How the profile is used
- intent (buying, selling, investing, exploring): the main action and the order of the cards.
- towns: a card per town with its recent median price (brought to today's level) and 3-year change.
- flat_types: which flat type the town figures use. If none was chosen, household_size suggests one.
- budget_range (buyers and investors): towns whose median for that flat type falls inside the budget.
- age_range and marital_status (buyers): short eligibility notes taken from HDB's published rules, with a link,
  because who may buy an HDB flat depends on them.
- gender is not used to choose content. It is kept only for anonymous, aggregate figures on the admin page.
Every card says which profile answers produced it, and the profile can be changed at any time.
"""

from __future__ import annotations

from .insights import TownStats
from .settings import BUDGETS, FREE_HORIZONS, PREMIUM_HORIZONS, budget_label, years_text

HDB_COUPLES = (
    "https://www.hdb.gov.sg/cs/infoweb/residential/buying-a-flat/understanding-your-eligibility-and-housing-loan-options"
    "/flat-and-grant-eligibility/couples-and-families"
)
HDB_SINGLES = "https://www.mynicehome.gov.sg/get-started/hdb-buying-guide-singles/"
BUDGET_BANDS = {
    code: (lo, hi, budget_label(lo, hi, lambda v: f"S${v:,.0f}").replace("Under", "under").replace("Over", "over"))
    for code, lo, hi in BUDGETS
}
HOUSEHOLD_TYPES = {"1": ["3 ROOM"], "2": ["3 ROOM"], "3": ["4 ROOM"], "4": ["4 ROOM"], "5+": ["5 ROOM"]}
INTENT_TEXT = {
    "buying": "buying a flat",
    "selling": "selling a flat",
    "investing": "investing",
    "exploring": "exploring",
}
YOUNG = {"18-20", "21-29", "30-34"}


def flat_label(ft: str) -> str:
    return ft.title().replace(" Room", "-room").replace("Multi-Generation", "Multi-generation")


def primary_action(intent: str, premium: bool, first: bool) -> dict:
    if intent == "selling":
        return {
            "title": "Value your flat",
            "text": "Get today’s price and where it is heading. Add your renovations, fittings and the flat’s "
            "condition under Extra details if you want the estimate to reflect them.",
            "cta": "Value my flat",
            "route": "predict",
            "open_details": True,
        }
    if intent == "buying":
        return {
            "title": "Check a flat before you make an offer",
            "text": "See what it is worth today, the likely range, and what it could be worth in a few years.",
            "cta": "Check a flat",
            "route": "predict",
            "open_details": False,
        }
    if intent == "investing":
        return {
            "title": "See where prices are heading",
            "text": f"Compare {years_text(PREMIUM_HORIZONS)}-year predictions under different economic scenarios."
            if premium
            else f"Predict a flat {years_text(FREE_HORIZONS)} years ahead. Premium adds {years_text(PREMIUM_HORIZONS)} years and economic scenarios.",
            "cta": "Open the future outlook" if premium else "Predict a flat",
            "route": "outlook" if premium else "predict",
            "open_details": False,
        }
    return {
        "title": "Try your first prediction" if first else "Look at another flat",
        "text": "Enter any HDB address to see today’s price, why it is that price and the next few years.",
        "cta": "Predict a flat",
        "route": "predict",
        "open_details": False,
    }


def eligibility(p: dict) -> list[dict]:
    """Short notes from HDB's published rules for buying a resale flat. Shown to buyers only."""
    notes = []
    ms, young = p["marital_status"], p["age_range"] in YOUNG
    if ms in ("single", "divorced"):
        if young:
            notes.append(
                {
                    "title": "Buying on your own starts at 35",
                    "text": "Unmarried or divorced Singapore Citizens must be at least 35 to buy an HDB flat on "
                    "their own. Before then, couples can buy together under the Fiancé/Fiancée Scheme.",
                }
            )
        else:
            notes.append(
                {
                    "title": "You can buy a resale flat on your own",
                    "text": "Single Singapore Citizens aged 35 and above can buy a resale HDB flat of any type "
                    "except 3Gen flats, if they meet HDB’s other conditions.",
                }
            )
    elif ms == "engaged":
        notes.append(
            {
                "title": "The Fiancé/Fiancée Scheme",
                "text": "Engaged couples aged 21 and above can buy a resale flat before marrying, and submit the "
                "marriage certificate within 3 months after the purchase is completed.",
            }
        )
    elif ms == "married":
        notes.append(
            {
                "title": "Buying as a couple",
                "text": "Married couples aged 21 and above can buy a resale flat; at least one of you must be a "
                "Singapore Citizen and the other a Citizen or Permanent Resident.",
            }
        )
    elif ms == "widowed":
        notes.append(
            {
                "title": "Buying after losing a spouse",
                "text": "Widowed Singapore Citizens can buy an HDB flat from age 21, if they meet HDB’s other "
                "conditions.",
            }
        )
    for n in notes:
        n["link"] = HDB_SINGLES if ms in ("single", "divorced", "widowed") else HDB_COUPLES
        n["source"] = "HDB eligibility rules; check HDB before you commit, as rules and grants change."
    return notes


class Dashboard:
    def __init__(self, towns: TownStats):
        self.towns = towns
        self._medians: dict[tuple[str, str], dict] = {}

    def _town(self, town: str, ft: str | None) -> dict | None:
        key = (town, ft or "")
        if key not in self._medians:
            self._medians[key] = self.towns.town(town, ft)
        return self._medians[key]

    def build(self, user: dict, saved: list[dict], market: dict, premium: bool, prediction_count: int) -> dict:
        p = user.get("profile")
        if p is None:  # accounts made before profiles (the bootstrap admin): ask them to complete it
            return {"needs_profile": True, "user": user}
        types = p["flat_types"] or HOUSEHOLD_TYPES[p["household_size"]]
        ft = types[0]
        why_types = (
            f"your chosen flat type ({flat_label(ft)})"
            if p["flat_types"]
            else f"{flat_label(ft)}, which usually suits a household of {p['household_size']}"
        )
        town_cards = []
        for t in p["towns"]:
            s = self._town(t, ft)
            if s:
                town_cards.append(
                    {
                        "town": t,
                        "flat_type": ft,
                        "median_price_today": s["median_price_today"],
                        "change_3y_pct": s["change_3y_pct"],
                        "sales": s["sales"],
                        "period": s["period"],
                        "history": s["history"][-12:],
                    }
                )
        budget = None
        band = BUDGET_BANDS.get(p["budget_range"])
        if band and p["intent"] in ("buying", "investing"):
            lo, hi, text = band
            fits = []
            for t in self.towns.towns:
                s = self._town(t, ft)
                if s and s["median_price_today"] and lo <= s["median_price_today"] < hi:
                    fits.append(
                        {"town": t, "median_price_today": s["median_price_today"], "in_your_towns": t in p["towns"]}
                    )
            fits.sort(key=lambda x: (not x["in_your_towns"], x["median_price_today"]))
            budget = {
                "flat_type": ft,
                "band": text,
                "towns": fits[:8],
                "count": len(fits),
                "why": f"Your budget ({text}) and {why_types}.",
            }
        tips = []
        if p["intent"] == "selling":
            tips.append(
                {
                    "title": "Make the estimate reflect your flat",
                    "text": "Extra details (renovations, air-conditioners, flooring, condition, view) are optional. "
                    "Each one shows exactly how much it adds or takes away.",
                }
            )
            tips.append(
                {
                    "title": "Check your Minimum Occupation Period",
                    "text": "Most HDB flats can only be sold after the owners have lived in them for at least 5 "
                    "years. Check your flat’s date with HDB before you plan a sale.",
                }
            )
        notes = eligibility(p) if p["intent"] == "buying" else []
        return {
            "needs_profile": False,
            "greeting": user["name"].split()[0],
            "intent": p["intent"],
            "intent_text": INTENT_TEXT[p["intent"]],
            "primary_action": primary_action(p["intent"], premium, prediction_count == 0),
            "towns": town_cards,
            "towns_why": f"The towns you follow, for {why_types}. Medians of the latest 12 months of sales on record, brought to "
            f"{self.towns.today_label} prices.",
            "budget": budget,
            "eligibility": notes,
            "eligibility_why": f"Because you are {p['marital_status']} and aged {p['age_range']}." if notes else None,
            "tips": tips,
            "market": market,
            "saved": saved[:3],
            "saved_count": len(saved),
            "prediction_count": prediction_count,
            "premium": premium,
            "upsell": None
            if premium
            else [
                f"{years_text(PREMIUM_HORIZONS)}-year predictions",
                "Economic scenarios and the factors behind future prices",
                "Compare saved flats and towns side by side",
                "Downloadable PDF reports",
            ],
        }
