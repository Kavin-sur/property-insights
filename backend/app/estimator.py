"""Current price estimates and future price predictions for HDB resale flats.

current price  = valuation model (LightGBM) at the market level of its training data, brought to today's
                 level with the official HDB Resale Price Index
future price   = value of the same flat at the target date, at today's level: shorter lease, plus the gain observed
                 when past MRT stations opened (app/mrt_effect.py) if an announced station brings the nearest MRT at least 0.3 km closer
                 x projected market change from the market outlook model under an economic scenario
"""

from __future__ import annotations

import json
import math
import re
from datetime import UTC, datetime
from pathlib import Path

import lightgbm as lgb
import numpy as np
import pandas as pd

from . import mrt_effect
from .features import (
    FACTOR_GROUPS,
    FEATURES,
    FLAT_TYPES,
    STOREY_RANGES,
    as_frame,
    haversine_km,
    load_amenities,
    storey_mid,
)
from .outlook import BACKTEST_FROM, DRIVERS, LABEL, START, TREND_LABEL, MarketOutlook
from .settings import FREE_HORIZONS, HORIZONS, PREMIUM_HORIZONS, years_text

ROOT = Path(__file__).resolve().parents[1]
AREA_TOLERANCE = 0.10  # accept floor areas up to 10% outside what has been sold in the block
UPCOMING_RADIUS_KM = 1.0
RARE_LEASE_SHARE = 0.004  # leases shorter than 99.6% of recorded sales are too rare for the model to have learned from


class ValidationProblem(Exception):
    """Input that cannot be estimated. `code` lets the UI show a specific message (FR-07)."""

    def __init__(
        self, code: str, message: str, field: str | None = None, suggestions: list[str] | None = None, status: int = 422
    ):
        super().__init__(message)
        self.code, self.message, self.field, self.suggestions, self.status = (
            code,
            message,
            field,
            suggestions or [],
            status,
        )


def normalise_address(s: str) -> str:
    s = re.sub(r"\s+", " ", s.strip().upper())
    s = re.sub(r"^BLK\.?\s+|^BLOCK\s+", "", s)
    s = re.sub(r"\s*SINGAPORE\s*\d{6}$", "", s)
    return s.replace("AVENUE", "AVE").replace("STREET", "ST").replace("ROAD", "RD").replace("DRIVE", "DR")


def storey_top(r: str) -> int:
    return int(r.split(" TO ")[1])


class Estimator:
    def __init__(
        self,
        artifacts: Path = ROOT / "artifacts",
        processed: Path = ROOT / "data" / "processed",
        raw: Path = ROOT / "data" / "raw",
    ):
        version = (artifacts / "ACTIVE").read_text().strip()
        self.bundle = json.loads((artifacts / version / "bundle.json").read_text())
        self.booster = lgb.Booster(model_file=str(artifacts / version / "model.txt"))
        self.cats = self.bundle["categories"]
        self.q = self.bundle["conformal"]["q"]
        self.level = self.bundle["market_level"]["sgd_psm"]
        self.outlook = MarketOutlook(artifacts, raw)

        self.blocks = pd.read_pickle(processed / "blocks.pkl").set_index("address")
        self.by_postal = {pc: a for a, pc in self.blocks.postal_code.dropna().items()}
        tx = pd.read_pickle(processed / "transactions.pkl")
        self.min_lease_seen = int(tx.remaining_lease_years.quantile(RARE_LEASE_SHARE) // 5 * 5)
        self.rare_lease_share = float((tx.remaining_lease_years < self.min_lease_seen).mean())
        self.recent = tx[tx.month >= tx.month.max() - pd.DateOffset(months=24)][
            ["address", "month", "flat_type", "storey_range", "floor_area_sqm", "resale_price"]
        ]

        # bring the valuation model's market level (its last data month) to today's level with the HDB RPI
        hist = dict(self.outlook.bundle["index_history"])
        lvl_month = pd.Period(self.bundle["market_level"]["month"], "M")
        self.index_then = hist[str(lvl_month.asfreq("Q"))]
        self.index_now = self.outlook.last.rpi
        self.index_factor = self.index_now / self.index_then
        self.today_q = pd.Period(self.outlook.bundle["last_quarter"], "Q")
        self.as_of_year = self.today_q.end_time.year + (self.today_q.end_time.month - 1) / 12
        self.today_date = self.today_q.end_time.normalize()
        self.amen = load_amenities(raw)
        # measured when the model was trained; measured now for a model trained before this was recorded with it
        self.new_mrt = self.bundle.get("new_mrt") or mrt_effect.measure(tx, self.amen)

    # ------------------------------------------------------------------ MRT stations over time
    def _mrt_at(self, b: pd.Series, when: pd.Timestamp) -> tuple[float, int]:
        """distance to the nearest station open on `when`, and that station's row in the station table"""
        f = self.amen.location_features([b.latitude], [b.longitude], when)
        name = f["nearest_mrt"][0]
        return float(f["dist_mrt_km"][0]), int(np.flatnonzero(self.amen.mrt.name.values == name)[0])

    def _station(self, i: int) -> dict:
        s = self.amen.mrt.iloc[i]
        return {
            "name": s["name"].replace(" MRT Station", ""),
            "line": s["line"] if isinstance(s["line"], str) else None,
            "opens": f"{s.opened:%b %Y}",
            "opens_date": s.opened.date().isoformat(),
        }

    def _upcoming(self, b: pd.Series) -> list[dict]:
        """announced stations within UPCOMING_RADIUS_KM that open after today"""
        m = self.amen.mrt
        d = haversine_km(b.latitude, b.longitude, m.latitude.values, m.longitude.values)
        sel = np.flatnonzero((m.opened.values > np.datetime64(self.today_date)) & (d <= UPCOMING_RADIUS_KM))
        return sorted(
            ({**self._station(int(i)), "dist_km": round(float(d[i]), 2)} for i in sel), key=lambda x: x["opens_date"]
        )

    # ------------------------------------------------------------------ lookup
    def resolve(self, text: str) -> str | None:
        t = text.strip()
        if re.fullmatch(r"\d{6}", t):
            return self.by_postal.get(t)
        a = normalise_address(t)
        return a if a in self.blocks.index else None

    def search(self, q: str, limit: int = 8) -> list[dict]:
        qs = q.strip()
        if re.fullmatch(r"\d{2,6}", qs):  # postal code, or the start of one
            hits = (
                self.blocks[self.blocks.postal_code.fillna("").str.startswith(qs)]
                .sort_values("n_sales", ascending=False)
                .head(limit)
            )
        else:
            qn = normalise_address(qs)
            if len(qn) < 2:
                return []
            toks = qn.split()
            mask = np.ones(len(self.blocks), dtype=bool)
            for t in toks:
                mask &= self.blocks.index.str.contains(re.escape(t), regex=True)
            hits = self.blocks[mask]
            starts = hits.index.str.startswith(toks[0] + " ")
            hits = hits.assign(_s=starts).sort_values(["_s", "n_sales"], ascending=[False, False]).head(limit)
        return [
            {
                "address": a,
                "postal_code": r.postal_code if isinstance(r.postal_code, str) else None,
                "town": r.town,
                "flat_types": sorted(r.flat_types.keys(), key=FLAT_TYPES.index),
            }
            for a, r in hits.iterrows()
        ]

    def block(self, text: str) -> dict:
        addr = self.resolve(text)
        if addr is None:
            raise ValidationProblem(
                "address_not_found",
                "We could not find that HDB block or postal code.",
                "address",
                [s["address"] for s in self.search(text, 5)],
                status=404,
            )
        b = self.blocks.loc[addr]
        top = int(b.highest_floor_recorded)
        types = {
            ft: {
                "typical_area": v["typical_area"],
                "min_area": round(v["min_area"] * (1 - AREA_TOLERANCE), 1),
                "max_area": round(v["max_area"] * (1 + AREA_TOLERANCE), 1),
                "recorded_min_area": v["min_area"],
                "recorded_max_area": v["max_area"],
                "flat_model": v["flat_model"],
                "models": v["models"],
                "sales": v["n_sales"],
            }
            for ft, v in sorted(b.flat_types.items(), key=lambda kv: FLAT_TYPES.index(kv[0]))
        }
        dist_now, st_now = self._mrt_at(b, self.today_date)
        return {
            "address": addr,
            "postal_code": b.postal_code if isinstance(b.postal_code, str) else None,
            "town": b.town,
            "lease_commence_year": int(b.lease_commence_year),
            "remaining_lease_years": round(99 - (self.as_of_year - int(b.lease_commence_year)), 1),
            "highest_floor_recorded": top,
            "storey_ranges": [r for r in STOREY_RANGES if int(r.split(" TO ")[0]) <= top],
            "flat_types": types,
            "all_flat_types": [f for f in FLAT_TYPES if f in self.cats["flat_type"]],
            "nearest_mrt": self._station(st_now)["name"] + " MRT Station",
            "dist_mrt_km": round(dist_now, 2),
            "upcoming_mrt": self._upcoming(b),
            "sales_recorded": int(b.n_sales),
        }

    def meta(self) -> dict:
        return {
            "supported_property_types": ["hdb"],
            "unsupported_property_types": {
                "condo": "Condominiums are not available yet. They need private transaction data from URA.",
                "landed": "Landed homes are not available yet. They need private transaction data from URA.",
            },
            "flat_types": [f for f in FLAT_TYPES if f in self.cats["flat_type"]],
            "storey_ranges": STOREY_RANGES,
            "horizons": HORIZONS,
            "free_horizons": FREE_HORIZONS,
            "today": {
                "quarter": str(self.today_q),
                "label": f"Q{self.today_q.quarter} {self.today_q.year}",
                "hdb_rpi": self.index_now,
            },
            "model": self.model_info(),
            "scenarios": self.outlook.list(),
            "stations": self.new_stations(),
            "lease": {"min_seen": self.min_lease_seen, "share_below": round(self.rare_lease_share, 4)},
        }

    def new_stations(self) -> dict:
        """Stations added to the base list: how many have opened by today and how many are still to come."""
        m = self.amen.mrt
        new, opened = m[m.is_new], m.opened <= pd.Timestamp.now()
        return {
            "after": f"{m[~m.is_new].opened.max():%Y-%m}",
            "total": int(len(new)),
            "to_come": int((~opened[new.index]).sum()),
            "last_year": int(new.opened.dt.year.max()) if len(new) else None,
        }

    def model_info(self) -> dict:
        b, o = self.bundle, self.outlook.bundle
        return {
            "model_id": b["model_id"],
            "algorithm": b["algorithm"],
            "property_segment": b["property_segment"],
            "data_period": b["data_period"],
            "splits": b["splits"],
            "market_level_month": b["market_level"]["month"],
            "metrics": b["metrics"],
            "interval_method": b["conformal"]["method"],
            "trained_at": b["trained_at"],
            "index_adjustment": {
                "from": str(pd.Period(b["market_level"]["month"], "M").asfreq("Q")),
                "to": str(self.today_q),
                "factor": round(self.index_factor, 4),
            },
            "outlook": {
                "model_id": o["model_id"],
                "method": o["method"],
                "trained_on": o["trained_on"],
                "backtest": {
                    k: {kk: vv for kk, vv in v.items() if kk != "abs_p90_log"} for k, v in o["backtest"].items()
                },
                "backtest_note": o["backtest_note"],
                "backtest_from": BACKTEST_FROM,
                "history_from": START,
                "sources": o["sources"],
                "scenario_version": self.outlook.scenario_version,
            },
            "new_mrt": {"check": self.new_mrt, "radius_km": UPCOMING_RADIUS_KM},
        }

    # ------------------------------------------------------------------ validation
    def _validate(self, req) -> tuple[str, pd.Series, dict]:
        if req.property_type != "hdb":
            raise ValidationProblem(
                "unsupported_property_type",
                self.meta()["unsupported_property_types"][req.property_type],
                "property_type",
            )
        addr = self.resolve(req.address)
        if addr is None:
            raise ValidationProblem(
                "address_not_found",
                "We could not find that HDB block or postal code. Choose an address from the suggestions.",
                "address",
                [s["address"] for s in self.search(req.address, 5)],
            )
        b = self.blocks.loc[addr]
        info = b.flat_types.get(req.flat_type)
        if req.flat_type not in self.cats["flat_type"]:
            raise ValidationProblem("invalid_flat_type", "Choose a flat type from the list.", "flat_type")
        if info is None:
            have = ", ".join(t.title() for t in sorted(b.flat_types, key=FLAT_TYPES.index))
            raise ValidationProblem(
                "flat_type_not_in_block",
                f"No {req.flat_type.title()} flats have been sold in this block. It has {have}.",
                "flat_type",
            )
        if req.storey_range not in STOREY_RANGES:
            raise ValidationProblem("invalid_storey_range", "Choose a storey range from the list.", "storey_range")
        top = int(b.highest_floor_recorded)
        if int(req.storey_range.split(" TO ")[0]) > top:
            raise ValidationProblem(
                "storey_above_block",
                f"The highest floor sold in this block is floor {top}. Choose a lower storey range.",
                "storey_range",
            )
        lo, hi = info["min_area"] * (1 - AREA_TOLERANCE), info["max_area"] * (1 + AREA_TOLERANCE)
        if not lo <= req.floor_area_sqm <= hi:
            raise ValidationProblem(
                "floor_area_out_of_range",
                f"{req.flat_type.title()} flats in this block are {info['min_area']:.0f}–{info['max_area']:.0f} sqm. Check the floor area.",
                "floor_area_sqm",
            )
        if req.flat_model and req.flat_model not in info["models"]:
            raise ValidationProblem(
                "invalid_flat_model",
                f"Flat models sold here for {req.flat_type.title()}: {', '.join(info['models'])}.",
                "flat_model",
            )
        flat_model = req.flat_model or info["flat_model"]
        lease = req.lease_commence_year or int(b.lease_commence_year)
        return addr, b, {"flat_model": flat_model, "lease_commence_year": lease, "warnings": []}

    # ------------------------------------------------------------------ model helpers
    def _row(self, b: pd.Series, req, flat_model: str, remaining: float, dist_mrt_km: float) -> pd.DataFrame:
        row = {
            "town": b.town,
            "flat_type": req.flat_type,
            "flat_model": flat_model,
            "floor_area_sqm": req.floor_area_sqm,
            "storey_mid": storey_mid(req.storey_range),
            "remaining_lease_years": remaining,
            "dist_mrt_km": dist_mrt_km,
            "dist_cbd_km": b.dist_cbd_km,
            "dist_mall_km": b.dist_mall_km,
            "dist_primary_km": b.dist_primary_km,
            "n_primary_1km": b.n_primary_1km,
            "latitude": b.latitude,
            "longitude": b.longitude,
        }
        return as_frame(pd.DataFrame([row]), self.cats)

    def _value_today(self, X: pd.DataFrame) -> float:
        return float(self.booster.predict(X)[0]) * self.level * self.index_factor

    # ------------------------------------------------------------------ current estimate
    def estimate(self, req) -> dict:
        addr, b, extra = self._validate(req)
        remaining = 99.0 - (self.as_of_year - extra["lease_commence_year"])
        if remaining <= 0:
            raise ValidationProblem(
                "lease_expired", "The lease commencement year gives no remaining lease.", "lease_commence_year"
            )
        dist_now, st_now = self._mrt_at(
            b, self.today_date
        )  # stations open today, including those opened since the data ended
        station_now = self._station(st_now)
        X = self._row(b, req, extra["flat_model"], remaining, dist_now)
        price = self._value_today(X)
        contrib = self.booster.predict(X, pred_contrib=True)[0] * self.level * self.index_factor
        shap_sgd = dict(zip(FEATURES, contrib[:-1], strict=True))
        base = float(contrib[-1])
        details = {
            "Floor area": f"{req.floor_area_sqm:g} sqm",
            "Flat type": req.flat_type.title(),
            "Flat model": extra["flat_model"],
            "Storey level": f"Storey {req.storey_range.lower()}",
            "Remaining lease": f"About {remaining:.0f} years (lease from {extra['lease_commence_year']})",
            "Town": b.town.title(),
            "Exact location within the town": "Position of the block compared with the rest of the town",
            "Distance to nearest MRT station": f"{dist_now:.2f} km to {station_now['name']} (straight line)",
            "Distance to the city centre": f"{b.dist_cbd_km:.1f} km to Raffles Place (straight line)",
            "Distance to nearest shopping mall": f"{b.dist_mall_km:.2f} km to {b.nearest_mall} (straight line)",
            "Primary schools nearby": f"{int(b.n_primary_1km)} within 1 km; nearest {b.dist_primary_km:.2f} km",
        }
        factors = sorted(
            (
                {"name": g, "effect_sgd": round(sum(shap_sgd[f] for f in fs)), "detail": details[g]}
                for g, fs in FACTOR_GROUPS.items()
            ),
            key=lambda f: -abs(f["effect_sgd"]),
        )
        comps = (
            self.recent[(self.recent.address == addr) & (self.recent.flat_type == req.flat_type)]
            .sort_values("month", ascending=False)
            .head(5)
        )
        return {
            "created_at": datetime.now(UTC).isoformat(timespec="seconds"),
            "estimated_price": round(price, -3),
            "lower_bound": round(price * (1 - self.q), -3),
            "upper_bound": round(price * (1 + self.q), -3),
            "coverage_level": self.bundle["conformal"]["confidence_level"],
            "baseline_price": round(base, -3),
            "market_level": {"quarter": str(self.today_q), "label": f"Q{self.today_q.quarter} {self.today_q.year}"},
            "factors": factors,
            "inputs_used": {
                "address": addr,
                "postal_code": b.postal_code if isinstance(b.postal_code, str) else None,
                "town": b.town,
                "flat_type": req.flat_type,
                "flat_model": extra["flat_model"],
                "floor_area_sqm": req.floor_area_sqm,
                "storey_range": req.storey_range,
                "lease_commence_year": extra["lease_commence_year"],
                "remaining_lease_years": round(remaining, 1),
                "flat_model_defaulted": req.flat_model is None,
                "lease_defaulted": req.lease_commence_year is None,
                "warnings": extra["warnings"],
            },
            "location": {
                "latitude": float(b.latitude),
                "longitude": float(b.longitude),
                "nearest_mrt": station_now["name"] + " MRT Station",
                "dist_mrt_km": round(dist_now, 2),
                "upcoming_mrt": self._upcoming(b),
            },
            "comparables": [
                {
                    "month": f"{r.month:%b %Y}",
                    "flat_type": r.flat_type,
                    "storey_range": r.storey_range,
                    "floor_area_sqm": float(r.floor_area_sqm),
                    "resale_price": float(r.resale_price),
                }
                for r in comps.itertuples()
            ],
            "model": self.model_info(),
            "_ctx": (b, req, extra, remaining, price, dist_now),
        }

    # ------------------------------------------------------------------ future predictions
    def future(self, current: dict, scenario: str, horizons: list[int]) -> dict:
        b, req, extra, remaining, price, dist_now = current["_ctx"]
        w_val = math.log1p(self.q)
        out = []
        for h in horizons:
            left = remaining - h
            if left <= 0:
                out.append({"years": h, "available": False, "reason": "The lease ends before this date."})
                continue
            m = self.outlook.change(scenario, h)
            tq = pd.Period(m["target_quarter"], "Q")
            # 1) ageing: same flat and location, shorter lease. An older lease never raises the value.
            aged_lease = self._value_today(self._row(b, req, extra["flat_model"], left, dist_now))
            aged = min(aged_lease, price)
            # 2) new MRT station open by the target date that brings the nearest station >= 0.3 km closer: observed average gain
            dist_then, st_then = self._mrt_at(b, tq.end_time.normalize())
            mrt_gain, station = 0.0, None
            if dist_now - dist_then >= self.new_mrt["min_cut_km"] and self.new_mrt["observed_pct"] > 0:
                mrt_gain = aged * self.new_mrt["observed_pct"] / 100
                station = {
                    **self._station(st_then),
                    "dist_km": round(dist_then, 2),
                    "previous_dist_km": round(dist_now, 2),
                }
            value = aged + mrt_gain
            # 3) market change under the scenario
            pred = value * math.exp(m["log_change"] / 100)
            w = math.sqrt(w_val**2 + (self.outlook.bundle["backtest"][str(h)]["abs_p90_log"] / 100) ** 2)
            market_sgd = pred - value
            parts = m["parts_log"]
            tot = sum(parts.values()) or 1.0
            breakdown = [
                {"key": d, "name": LABEL.get(d, TREND_LABEL), "effect_sgd": round(market_sgd * parts[d] / tot, -2)}
                for d in DRIVERS + ["trend"]
            ]
            breakdown.append(
                {
                    "key": "ageing",
                    "name": f"Property ageing (lease falls to {left:.0f} years)",
                    "effect_sgd": round(aged - price, -2),
                }
            )
            if station:
                breakdown.append(
                    {
                        "key": "new_mrt",
                        "name": f"New MRT station: {station['name']} opens {station['opens']} ({station['dist_km']:.2f} km)",
                        "effect_sgd": round(mrt_gain, -2),
                    }
                )
            out.append(
                {
                    "years": h,
                    "available": True,
                    "target": f"Q{tq.quarter} {tq.year}",
                    "predicted_price": round(pred, -3),
                    "lower_bound": round(pred * math.exp(-w), -3),
                    "upper_bound": round(pred * math.exp(w), -3),
                    "coverage_level": 0.9,
                    "aged_value": round(value, -3),
                    "market_change_pct": round(m["pct"], 1),
                    "remaining_lease_years": round(left, 1),
                    "new_mrt": station,
                    "breakdown": sorted(breakdown, key=lambda x: -abs(x["effect_sgd"])),
                    "backtest_mean_abs_error_pct": self.outlook.bundle["backtest"][str(h)]["mean_abs_error_pct"],
                }
            )
        sc = self.outlook.scenarios[scenario]
        return {"scenario": scenario, "scenario_name": sc["name"], "description": sc["description"], "horizons": out}

    def lease_curve(self, req, years: range | None = None) -> list[list[float]]:
        """Value of the same flat at today's market level for different remaining leases (all else unchanged)."""
        years = years or range(95, self.min_lease_seen - 1, -5)
        _, b, extra = self._validate(req)
        dist_now, _ = self._mrt_at(b, self.today_date)
        return [
            [y, round(self._value_today(self._row(b, req, extra["flat_model"], float(y), dist_now)), -3)] for y in years
        ]

    def predict(self, req, scenarios: list[str], premium: bool) -> dict:
        cur = self.estimate(req)
        horizons = HORIZONS if premium else FREE_HORIZONS
        cur["future"] = [self.future(cur, s, horizons) for s in scenarios]
        cur["access"] = {
            "plan": "premium" if premium else "free",
            "horizons": horizons,
            "locked": []
            if premium
            else [
                f"{years_text(PREMIUM_HORIZONS)}-year predictions",
                "other economic scenarios",
                "economic factor breakdown",
            ],
        }
        if (
            not premium
        ):  # the economic factor breakdown is a Premium feature (FR-39): keep market growth, ageing and new MRT
            for f in cur["future"]:
                for h in f["horizons"]:
                    if h.get("available"):
                        own = [x for x in h["breakdown"] if x["key"] in ("ageing", "new_mrt")]
                        market = {
                            "key": "market",
                            "name": "Market growth under the baseline outlook",
                            "effect_sgd": round(h["predicted_price"] - h["aged_value"], -2),
                        }
                        h["breakdown"] = sorted([market] + own, key=lambda x: -abs(x["effect_sgd"]))
        bt = self.outlook.bundle["backtest"]
        model_month = f"{datetime.strptime(self.bundle['data_period']['end'], '%Y-%m'):%B %Y}"
        cur["limitations"] = [
            "Indicative estimate and projections, not a formal valuation or a guaranteed price.",
            f"Today’s price comes from sales up to {model_month}, adjusted to {cur['market_level']['label']} prices with the official HDB Resale Price Index.",
            "Future prices assume the economic scenario shown. Scenario values are our own illustrative assumptions, not official forecasts.",
            f"Tested on past years, the market outlook was off by {bt['5']['mean_abs_error_pct']}% on average over 5 years and {bt['10']['mean_abs_error_pct']}% over 10 years, so read the range, not just the middle figure.",
            f"An announced MRT station that brings the nearest station at least {self.new_mrt['min_cut_km']} km closer adds {self.new_mrt['observed_pct']}%, the average gain measured when past stations opened, from its announced opening date. A delay moves the gain later.",
            "Distances are straight-line distances.",
        ]
        shortest = min(
            (h["remaining_lease_years"] for f in cur["future"] for h in f["horizons"] if h.get("available")), default=99
        )
        if shortest < self.min_lease_seen:
            cur["limitations"].append(
                f"By the later dates the lease falls below {self.min_lease_seen} years. Few flats with so little lease were sold in "
                "the data, so the model probably understates how much value the flat loses."
            )
        cur.pop("_ctx")
        return cur

    def premium_version(self, snap: dict, new: dict) -> dict | None:
        """The Premium version of an estimate saved on the Free plan: adds the 5 and 10-year predictions and the economic
        factor breakdown. `new` is the same request predicted again with Premium (extra details applied). Returns None
        when anything the user saw would change (a model, the market level or a detail's adjustment changed since),
        because saved figures must never change; the user can predict the flat again instead."""
        keys = ("estimated_price", "lower_bound", "upper_bound", "market_level")
        if any(new[k] != snap[k] for k in keys) or new["model"]["model_id"] != snap["model"]["model_id"]:
            return None
        if any(new["model"]["outlook"][k] != snap["model"]["outlook"][k] for k in ("model_id", "scenario_version")):
            return None
        for old_f, new_f in zip(snap["future"], new["future"], strict=True):
            fresh = {h["years"]: h for h in new_f["horizons"]}
            for h in old_f["horizons"]:
                if not h.get("available"):
                    continue
                n = fresh.get(h["years"])
                same = n and all(n[k] == h[k] for k in ("target", "predicted_price", "lower_bound", "upper_bound"))
                if not same:
                    return None
        return snap | {
            "future": new["future"],
            "access": new["access"],
            "limitations": new["limitations"],
            "details": new.get("details"),
        }

    def outlook_series(self, scenario: str) -> dict:
        f = self.outlook.forecast(scenario)
        bt = self.outlook.bundle["backtest"]
        # range band: interpolate the back-tested 90th-percentile error between the 1, 3, 5 and 10-year horizons
        hq = np.array([4, 12, 20, 40])
        err = np.array([bt[k]["abs_p90_log"] for k in ("1", "3", "5", "10")])
        widths = np.interp(np.arange(1, 41), np.concatenate([[0], hq]), np.concatenate([[0], err]))
        idx = np.array(f["index"])
        return {
            "scenario": scenario,
            "name": self.outlook.scenarios[scenario]["name"],
            "history": self.outlook.bundle["index_history"],
            "forecast": [
                [q, round(v, 1), round(v * math.exp(-w / 100), 1), round(v * math.exp(w / 100), 1)]
                for q, v, w in zip(f["quarters"], idx, widths, strict=True)
            ],
        }
