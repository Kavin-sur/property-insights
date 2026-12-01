"""Market outlook model: how the HDB resale market is likely to move under an economic scenario.

The model is an error-correction regression on quarterly data (1995 onwards):

    g_t = c + m * g_{t-1} + a * gap_{t-1} + sum_j b_j * driver_{j,t-1} + e_t

  g_t      quarterly change of the HDB Resale Price Index, in log points (x100)
  gap      how far prices sit above (+) or below (-) their long-run level, which is set by
           household incomes (nominal GDP per person) and interest rates
  drivers  real GDP growth, CPI inflation, population growth, the 1-year Treasury bill yield,
           new HDB flats completed per 1,000 residents and recent cooling measures

Coefficients are fitted with economically expected signs, except the cooling-measure and supply effects,
which are set by assumption (see FIXED) (for example, higher interest rates
cannot raise prices), momentum is capped at 0.6 and the gap can only pull prices back towards
the long-run level. Forecasts run the equation forward quarter by quarter with the scenario's
assumed drivers. The same functions are used by the training pipeline and by the API.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

DRIVERS = ["gdp", "cpi", "pop", "rate", "supply", "cool"]
SIGN = {"gdp": 1, "cpi": 1, "pop": 1, "rate": -1, "supply": -1, "cool": -1}
LABEL = {"gdp": "GDP growth", "cpi": "Inflation", "pop": "Population growth", "rate": "Interest rates",
         "supply": "Housing supply", "cool": "Property taxes and cooling measures"}
HORIZONS_Q = {1: 4, 3: 12, 5: 20, 10: 40}
START = "1995Q1"


# ---------------------------------------------------------------- history
def load_history(raw: Path) -> pd.DataFrame:
    """Quarterly table of the price index and every driver, built from the raw economic files."""
    e = raw / "economic"
    rpi = pd.read_csv(e / "hdb_resale_price_index.csv")
    rpi.index = pd.PeriodIndex(rpi.quarter.str.replace("-", ""), freq="Q")
    q = pd.DataFrame({"rpi": rpi.value})
    q["g"] = np.log(q.rpi).diff() * 100
    q["p"] = np.log(q.rpi)

    ann = pd.read_csv(e / "sg_annual_indicators.csv").set_index("year")
    sup = pd.read_csv(e / "hdb_flats_completed.csv").set_index("year")
    tb = pd.read_csv(e / "sg_tbill_1y_yield.csv")
    tb.index = pd.PeriodIndex(tb.quarter.str.replace("-", ""), freq="Q")
    cm = pd.read_csv(e / "property_cooling_measures.csv")
    cm.index = pd.PeriodIndex(cm.quarter.str.replace("-", ""), freq="Q")

    years = q.index.year
    last_year = ann.index.max()
    fill = lambda s: s.reindex(np.minimum(years, last_year)).values     # latest year carried forward
    q["gdp"] = fill(ann.real_gdp_growth_pct)
    q["cpi"] = fill(ann.cpi_inflation_pct)
    q["pop"] = fill(ann.population_growth_pct)
    q["population"] = fill(ann.population)
    q["supply"] = fill(sup.hdb_flats_completed) / q.population * 1000
    q["rate"] = tb.value.reindex(q.index).ffill().values
    events = cm.groupby(level=0).direction.sum().reindex(q.index).fillna(0)
    q["cool"] = events.rolling(4, min_periods=1).sum()

    # household income proxy: log nominal GDP per person, annual values placed mid-year and interpolated
    lv = pd.DataFrame(index=ann.index)
    lv["inc"] = (np.log1p(ann.real_gdp_growth_pct / 100) + np.log1p(ann.cpi_inflation_pct / 100)
                 - np.log1p(ann.population_growth_pct / 100)).cumsum()
    pos = np.array([(y - years.min()) * 4 + 1.5 for y in lv.index])
    q["inc"] = np.interp(np.arange(len(q)), pos, lv.inc.values)
    # beyond the last annual value, keep growing at the last year's pace
    after = np.arange(len(q)) > pos[-1]
    q.loc[after, "inc"] = lv.inc.values[-1] + (np.arange(len(q))[after] - pos[-1]) / 4 * (lv.inc.values[-1] - lv.inc.values[-2])
    return q


def model_frame(q: pd.DataFrame) -> pd.DataFrame:
    f = pd.DataFrame({"g": q.g, "mom": q.g.shift(1), "p_l": q.p.shift(1), "inc_l": q.inc.shift(1), "rate_l": q.rate.shift(1),
                      "p": q.p, "inc": q.inc, "rate": q.rate})
    for d in DRIVERS:
        f[d] = q[d].shift(1)
    return f.dropna()[lambda d: d.index >= pd.Period(START, "Q")]


# ---------------------------------------------------------------- fitting
# Historical data alone cannot separate these two effects (cooling measures were announced when prices were
# already rising fast, and supply responds to demand), so their sizes are set by assumption rather than fitted:
#   cooling : -0.35 log points a quarter for each measure announced in the past year (about -3% per round in total)
#   supply  : -0.08 log points a quarter for each extra HDB flat completed per 1,000 residents a year
FIXED = {"cool": -0.35, "supply": -0.08}


def fit(frame: pd.DataFrame) -> dict:
    """Fit the anchor and the coefficients. Signs are constrained; FIXED coefficients are taken as given."""
    from scipy.optimize import lsq_linear
    A = np.column_stack([np.ones(len(frame)), frame.inc, frame.rate])
    anchor = np.linalg.lstsq(A, frame.p, rcond=None)[0]
    gap = (frame.p_l - (anchor[0] + anchor[1] * frame.inc_l + anchor[2] * frame.rate_l)) * 100
    free = [d for d in DRIVERS if d not in FIXED]
    y = frame.g.values - sum(FIXED[d] * frame[d].values for d in FIXED)
    Z = np.column_stack([np.ones(len(frame)), frame.mom, gap] + [SIGN[d] * frame[d] for d in free])
    lb = [-np.inf, 0, -0.5] + [0] * len(free)
    ub = [np.inf, 0.6, 0] + [np.inf] * len(free)
    b = lsq_linear(Z, y, bounds=(lb, ub)).x
    coef = {"const": b[0], "momentum": b[1], "gap": b[2]}
    coef.update({d: b[3 + i] * SIGN[d] for i, d in enumerate(free)})
    coef.update(FIXED)
    resid = y - Z @ b
    return {"anchor": [float(v) for v in anchor], "coef": {k: float(v) for k, v in coef.items()},
            "fixed": sorted(FIXED), "resid_sd": float(resid.std()), "r2": float(1 - resid.var() / frame.g.var())}


def simulate(params: dict, g0: float, p0: float, inc0: float, rate0: float, path: dict) -> np.ndarray:
    """Run the equation forward. path: per-quarter arrays for each driver plus 'inc_step' (income growth, log)."""
    c, a = params["coef"], params["anchor"]
    g, p, inc, rate = g0, p0, inc0, rate0
    out = []
    for t in range(len(path["gdp"])):
        gap = (p - (a[0] + a[1] * inc + a[2] * rate)) * 100
        g = c["const"] + c["momentum"] * g + c["gap"] * gap + sum(c[d] * path[d][t] for d in DRIVERS)
        p += g / 100
        inc += path["inc_step"][t]
        rate = path["rate"][t]
        out.append(g)
    return np.array(out)


def backtest(frame: pd.DataFrame, first_origin: str = "2005Q1") -> dict:
    """Refit at each past quarter, forecast with the drivers that actually happened, compare with the real index."""
    idx = list(frame.index)
    errs = {h: [] for h in HORIZONS_Q}
    naive = {h: [] for h in HORIZONS_Q}
    for i, o in enumerate(idx):
        if o < pd.Period(first_origin, "Q"):
            continue
        params = fit(frame[frame.index <= o])
        for yrs, h in HORIZONS_Q.items():
            if i + h >= len(idx):
                continue
            fut = frame.iloc[i + 1:i + 1 + h]
            path = {d: fut[d].values for d in DRIVERS}
            path["inc_step"] = np.diff(np.concatenate([[frame.inc.iloc[i]], fut.inc.values]))
            pred = simulate(params, frame.g.iloc[i], frame.p.iloc[i], frame.inc.iloc[i], frame.rate.iloc[i], path).sum()
            actual = fut.g.sum()
            errs[yrs].append(pred - actual)
            naive[yrs].append(frame.g[frame.index <= o].mean() * h - actual)
    out = {}
    for yrs, e in errs.items():
        e = np.array(e)
        to_pct = lambda lp: float((np.exp(np.abs(lp) / 100) - 1).mean() * 100)
        out[str(yrs)] = {"forecasts": int(len(e)),
                         "mean_abs_error_pct": round(to_pct(e), 1),
                         "naive_mean_abs_error_pct": round(to_pct(np.array(naive[yrs])), 1),
                         "abs_p90_log": float(np.percentile(np.abs(e), 90))}
    return out


# ---------------------------------------------------------------- scenarios and forecasts
def scenario_path(sc: dict, last: pd.Series, n_q: int = 40) -> dict:
    yearly = lambda key: np.repeat(np.asarray(sc[key], dtype=float), 4)[:n_q]
    gdp, cpi, pop, rate = yearly("gdp"), yearly("cpi"), yearly("pop"), yearly("rate")
    popl = last.population * np.exp(np.cumsum(np.log1p(pop / 100) / 4))
    supply = yearly("supply") / popl * 1000
    events = np.zeros(n_q)
    for k in sc.get("cooling_quarters", []):
        if 0 <= k < n_q:
            events[k] += 1
    cool = np.convolve(events, np.ones(4))[:n_q] + _carry_cooling(last, n_q)
    inc_step = (np.log1p(gdp / 100) + np.log1p(cpi / 100) - np.log1p(pop / 100)) / 4
    return {"gdp": gdp, "cpi": cpi, "pop": pop, "rate": rate, "supply": supply, "cool": cool, "inc_step": inc_step}


def _carry_cooling(last: pd.Series, n_q: int) -> np.ndarray:
    """measures announced in the last few quarters keep counting until they are a year old"""
    recent = last.get("recent_events", [])
    out = np.zeros(n_q)
    for age, v in enumerate(recent):          # age 0 = latest quarter
        for t in range(max(0, 3 - age)):
            out[t] += v
    return out


class MarketOutlook:
    """Loads the published outlook bundle and the scenarios, and answers forecasts quickly."""

    def __init__(self, artifacts: Path, raw: Path):
        version = (artifacts / "OUTLOOK_ACTIVE").read_text().strip()
        self.bundle = json.loads((artifacts / version / "outlook.json").read_text())
        self.params = self.bundle["params"]
        sc = json.loads((raw / "economic" / "scenarios.json").read_text())
        self.scenario_version = sc["version"]
        self.scenarios = {s["code"]: s for s in sc["scenarios"]}
        self.baseline = next(c for c, s in self.scenarios.items() if s["is_baseline"])
        self.last = pd.Series(self.bundle["last"])
        self._cache: dict[str, dict] = {}

    def list(self) -> list[dict]:
        return [{"code": c, "name": s["name"], "description": s["description"], "is_baseline": s["is_baseline"],
                 "assumptions": {k: s[k][:3] for k in ["gdp", "cpi", "pop", "rate", "supply"]} | {"cooling_quarters": s["cooling_quarters"]}}
                for c, s in self.scenarios.items()]

    def forecast(self, code: str) -> dict:
        if code in self._cache:
            return self._cache[code]
        sc = self.scenarios[code]
        L = self.last
        path = scenario_path(sc, L)
        g = simulate(self.params, L.g, L.p, L.inc, L.rate, path)
        cum = np.cumsum(g)
        # contribution of each driver: total change minus the change if that driver were held neutral
        neutral = {"gdp": 0.0, "cpi": 0.0, "pop": 0.0, "rate": L.rate, "supply": self.bundle["neutral_supply"], "cool": 0.0}
        contrib = {}
        for d in DRIVERS:
            sc0 = dict(sc)
            if d == "supply":
                p2 = dict(path, supply=np.full(40, neutral["supply"]))
            elif d == "cool":
                p2 = dict(path, cool=np.zeros(40))
            elif d == "rate":
                p2 = dict(path, rate=np.full(40, neutral["rate"]))
            else:
                sc0[d] = [0.0] * 10
                p2 = scenario_path(sc0, L)
                if d == "gdp":
                    p2 = dict(p2, cpi=path["cpi"], pop=path["pop"])
            g2 = simulate(self.params, L.g, L.p, L.inc, L.rate, p2)
            contrib[d] = np.cumsum(g) - np.cumsum(g2)
        start = pd.Period(self.bundle["last_quarter"], "Q")
        quarters = [str(start + i + 1) for i in range(40)]
        res = {"code": code, "quarters": quarters, "cum_log": cum.tolist(),
               "index": (L.rpi * np.exp(cum / 100)).tolist(),
               "contrib_log": {d: v.tolist() for d, v in contrib.items()}}
        self._cache[code] = res
        return res

    def change(self, code: str, years: int) -> dict:
        """market change from the latest index quarter to `years` ahead, with the back-tested range"""
        f = self.forecast(code)
        h = HORIZONS_Q[years]
        cum = f["cum_log"][h - 1]
        bt = self.bundle["backtest"][str(years)]
        parts = {d: f["contrib_log"][d][h - 1] for d in DRIVERS}
        parts["trend"] = cum - sum(parts.values())
        return {"log_change": cum, "pct": float(np.expm1(cum / 100) * 100),
                "low_log": cum - bt["abs_p90_log"], "high_log": cum + bt["abs_p90_log"], "parts_log": parts,
                "target_quarter": f["quarters"][h - 1]}
