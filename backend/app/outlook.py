"""Market outlook model: how the HDB resale market is likely to move under an economic scenario.

Quarterly error-correction model, fitted on data from 1995:

    g_t = c + m * g_{t-1} + a * pti_{t-1} + k * dinc_t + p * pop_t
          + r * (rate_t - rate_{t-4}) + s * (supply_t - typical supply) + v * cool_t

  g_t     quarterly change of the HDB Resale Price Index, in log points (x100)
  pti     log price-to-income ratio (x100): the index against household income (nominal GDP per person).
          Prices and incomes move together in the long run (unit elasticity), so a high ratio pulls growth
          down and a low ratio pushes it up. Fixing this link, instead of estimating it, removed most of the
          earlier model's long-horizon error.
  dinc    growth of income per person in the quarter (real GDP growth + inflation - population growth)
  pop     population growth (% a year)
  rate, supply, cool
          effects set by assumption (ASSUMED): the data cannot separate them reliably. Most HDB buyers can
          borrow at the HDB concessionary rate (CPF rate + 0.1%), so only changes in market rates matter,
          and only modestly; cooling measures were announced when prices were already rising fast; supply
          responds to demand.

Forecasts run the equation forward quarter by quarter with the scenario's assumed drivers. The back-test
refits the model every quarter from 2005 and forecasts *in real time*: future incomes and population are
taken from their 20-year averages, interest rates and supply stay at their latest values and no new
cooling measures are assumed. Ranges shown to users come from these real-time errors.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

from .settings import HORIZONS

DRIVERS = ["gdp", "cpi", "pop", "rate", "supply", "cool"]
LABEL = {
    "gdp": "GDP growth",
    "cpi": "Inflation",
    "pop": "Population growth",
    "rate": "Interest rates",
    "supply": "Housing supply",
    "cool": "Property taxes and cooling measures",
}
TREND_LABEL = "Prices catching up with incomes, and recent momentum"
HORIZONS_Q = {y: 4 * y for y in HORIZONS}  # in quarters
BACKTEST_FROM = "2005Q1"  # the first quarter a back-test forecast is made from
START = "1995Q1"
# Effects set by assumption, in log points a quarter:
#   rate   : per percentage point change in the 1-year T-bill yield over the past year
#   cool   : per cooling measure announced in the past year (about -1.4% per round in total)
#   supply : per extra HDB flat completed per 1,000 residents a year, above the long-run average
ASSUMED = {"rate": -0.25, "cool": -0.35, "supply": -0.08}
REAL_TIME_YEARS = 20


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

    def fill(annual: pd.Series) -> np.ndarray:
        """annual values onto quarters; the latest year is carried forward"""
        return annual.reindex(np.minimum(years, last_year)).values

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
    lv["inc"] = (
        np.log1p(ann.real_gdp_growth_pct / 100)
        + np.log1p(ann.cpi_inflation_pct / 100)
        - np.log1p(ann.population_growth_pct / 100)
    ).cumsum()
    pos = np.array([(y - years.min()) * 4 + 1.5 for y in lv.index])
    q["inc"] = np.interp(np.arange(len(q)), pos, lv.inc.values)
    # beyond the last annual value, keep growing at the last year's pace
    after = np.arange(len(q)) > pos[-1]
    q.loc[after, "inc"] = lv.inc.values[-1] + (np.arange(len(q))[after] - pos[-1]) / 4 * (
        lv.inc.values[-1] - lv.inc.values[-2]
    )
    q["pti"] = (q.p - q.inc) * 100
    q["dinc"] = q.inc.diff() * 100
    return q


def model_frame(q: pd.DataFrame) -> pd.DataFrame:
    """Rows used for fitting. Drivers enter with a one-quarter lag (they are published after the quarter ends);
    income growth and the price-to-income ratio are contemporaneous with the index."""
    f = pd.DataFrame({"g": q.g, "p": q.p, "inc": q.inc, "pti": q.pti, "dinc": q.dinc, "population": q.population})
    for d in DRIVERS:
        f[d] = q[d].shift(1)
    return f.dropna()[lambda d: d.index >= pd.Period(START, "Q")]


# ---------------------------------------------------------------- fitting and simulation
def _assumed(frame: pd.DataFrame, sup0: float) -> np.ndarray:
    a = ASSUMED
    return (
        a["rate"] * (frame.rate - frame.rate.shift(4)) + a["supply"] * (frame.supply - sup0) + a["cool"] * frame.cool
    ).values


def fit(frame: pd.DataFrame) -> dict:
    """Least squares for the fitted terms, after removing the assumed effects."""
    sup0 = float(frame.supply.mean())
    y = frame.g.values - _assumed(frame, sup0)
    Z = np.column_stack([np.ones(len(frame)), frame.pti.shift(1), frame.dinc, frame.g.shift(1), frame["pop"]])
    ok = ~np.isnan(Z).any(axis=1) & ~np.isnan(y)
    b = np.linalg.lstsq(Z[ok], y[ok], rcond=None)[0]
    resid = y[ok] - Z[ok] @ b
    coef = {"const": b[0], "price_to_income": b[1], "income": b[2], "momentum": b[3], "pop": b[4]} | ASSUMED
    return {
        "coef": {k: float(v) for k, v in coef.items()},
        "assumed": sorted(ASSUMED),
        "neutral_supply": sup0,
        "resid_sd": float(resid.std()),
        "r2": float(1 - resid.var() / frame.g.values[ok].var()),
    }


def simulate(params: dict, g0: float, pti0: float, rate_hist: list[float], path: dict) -> np.ndarray:
    """Run the equation forward. path: per-quarter arrays 'dinc' (log points), 'pop', 'rate', 'supply', 'cool'.
    rate_hist: the last four quarterly rates before the forecast starts."""
    c = params["coef"]
    sup0 = params["neutral_supply"]
    rates = np.concatenate([np.asarray(rate_hist, dtype=float)[-4:], np.asarray(path["rate"], dtype=float)])
    g, pti, out = g0, pti0, []
    for t in range(len(path["dinc"])):
        g = (
            c["const"]
            + c["momentum"] * g
            + c["price_to_income"] * pti
            + c["income"] * path["dinc"][t]
            + c["pop"] * path["pop"][t]
            + c["rate"] * (rates[t + 4] - rates[t])
            + c["supply"] * (path["supply"][t] - sup0)
            + c["cool"] * path["cool"][t]
        )
        pti += g - path["dinc"][t]
        out.append(g)
    return np.array(out)


def real_time_path(hist: pd.DataFrame, n_q: int) -> dict:
    """What a forecaster at the end of `hist` could assume without knowing the future."""
    w = REAL_TIME_YEARS * 4
    cool0 = float(hist.cool.iloc[-1])
    return {
        "dinc": np.full(n_q, hist.dinc.iloc[-w:].mean()),
        "pop": np.full(n_q, hist["pop"].iloc[-w:].mean()),
        "rate": np.full(n_q, hist.rate.iloc[-1]),
        "supply": np.full(n_q, hist.supply.iloc[-4:].mean()),
        "cool": np.array([max(0.0, cool0 * (1 - (t + 1) / 4)) for t in range(n_q)]),
    }


def backtest(frame: pd.DataFrame, first_origin: str = BACKTEST_FROM) -> dict:
    """Refit at each past quarter and forecast (a) in real time and (b) with the economy that actually followed.
    Compared with two simple forecasts: no change, and prices growing at their average rate since 1995."""
    idx = list(frame.index)
    keys = ("real_time", "known_economy", "average_growth", "no_change")
    errs = {y: {k: [] for k in keys} for y in HORIZONS_Q}
    for i, o in enumerate(idx):
        if o < pd.Period(first_origin, "Q"):
            continue
        hist = frame.iloc[: i + 1]
        params = fit(hist)
        rate_hist = hist.rate.values[-4:]
        for yrs, h in HORIZONS_Q.items():
            if i + h >= len(idx):
                continue
            fut = frame.iloc[i + 1 : i + 1 + h]
            actual = fut.g.sum()
            rt = simulate(params, hist.g.iloc[-1], hist.pti.iloc[-1], rate_hist, real_time_path(hist, h)).sum()
            known = simulate(
                params,
                hist.g.iloc[-1],
                hist.pti.iloc[-1],
                rate_hist,
                {d: fut[d].values for d in ("dinc", "pop", "rate", "supply", "cool")},
            ).sum()
            for k, pred in zip(keys, (rt, known, hist.g.mean() * h, 0.0), strict=True):
                errs[yrs][k].append(pred - actual)
    out = {}
    for yrs, e in errs.items():
        out[str(yrs)] = {
            "forecasts": len(e["real_time"]),
            "mean_abs_error_pct": _mean_abs_pct(e["real_time"]),
            "known_economy_mean_abs_error_pct": _mean_abs_pct(e["known_economy"]),
            "average_growth_mean_abs_error_pct": _mean_abs_pct(e["average_growth"]),
            "no_change_mean_abs_error_pct": _mean_abs_pct(e["no_change"]),
            "abs_p90_log": float(np.percentile(np.abs(e["real_time"]), 90)),
        }
    return out


def _mean_abs_pct(errors_log: list[float]) -> float:
    """mean absolute error in % from errors in log points"""
    return round(float((np.exp(np.abs(np.asarray(errors_log)) / 100) - 1).mean() * 100), 1)


# ---------------------------------------------------------------- scenarios and forecasts
def scenario_path(sc: dict, last: pd.Series, n_q: int = 40) -> dict:
    def yearly(key: str) -> np.ndarray:
        return np.repeat(np.asarray(sc[key], dtype=float), 4)[:n_q]

    gdp, cpi, pop, rate = yearly("gdp"), yearly("cpi"), yearly("pop"), yearly("rate")
    popl = last.population * np.exp(np.cumsum(np.log1p(pop / 100) / 4))
    supply = yearly("supply") / popl * 1000
    events = np.zeros(n_q)
    for k in sc.get("cooling_quarters", []):
        if 0 <= k < n_q:
            events[k] += 1
    cool = np.convolve(events, np.ones(4))[:n_q] + _carry_cooling(last, n_q)
    dinc = (np.log1p(gdp / 100) + np.log1p(cpi / 100) - np.log1p(pop / 100)) / 4 * 100
    return {"gdp": gdp, "cpi": cpi, "pop": pop, "rate": rate, "supply": supply, "cool": cool, "dinc": dinc}


def _carry_cooling(last: pd.Series, n_q: int) -> np.ndarray:
    """measures announced in the last few quarters keep counting until they are a year old"""
    recent = last.get("recent_events", [])
    out = np.zeros(n_q)
    for age, v in enumerate(recent):  # age 0 = latest quarter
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
        return [
            {
                "code": c,
                "name": s["name"],
                "description": s["description"],
                "is_baseline": s["is_baseline"],
                "assumptions": {k: s[k][:3] for k in ["gdp", "cpi", "pop", "rate", "supply"]}
                | {"cooling_quarters": s["cooling_quarters"]},
            }
            for c, s in self.scenarios.items()
        ]

    def _run(self, path: dict) -> np.ndarray:
        L = self.last
        return simulate(self.params, L.g, L.pti, L.rate_hist, path)

    def forecast(self, code: str) -> dict:
        if code in self._cache:
            return self._cache[code]
        sc = self.scenarios[code]
        L = self.last
        path = scenario_path(sc, L)
        cum = np.cumsum(self._run(path))
        # contribution of each driver: total change minus the change if that driver were held neutral
        n = len(path["dinc"])
        contrib = {}
        for d in DRIVERS:
            if d == "supply":
                p2 = dict(path, supply=np.full(n, self.params["neutral_supply"]))
            elif d == "cool":
                p2 = dict(path, cool=np.zeros(n))
            elif d == "rate":
                p2 = dict(path, rate=np.full(n, L.rate_hist[-1]))
            elif d == "pop":  # direct effect of more residents on demand; incomes per person unchanged
                p2 = dict(path, pop=np.zeros(n))
            else:  # GDP growth or inflation at zero: incomes per person grow more slowly
                p2 = dict(path, dinc=scenario_path(dict(sc, **{d: [0.0] * 10}), L)["dinc"])
            contrib[d] = cum - np.cumsum(self._run(p2))
        start = pd.Period(self.bundle["last_quarter"], "Q")
        quarters = [str(start + i + 1) for i in range(n)]
        res = {
            "code": code,
            "quarters": quarters,
            "cum_log": cum.tolist(),
            "index": (L.rpi * np.exp(cum / 100)).tolist(),
            "contrib_log": {d: v.tolist() for d, v in contrib.items()},
        }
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
        return {
            "log_change": cum,
            "pct": float(np.expm1(cum / 100) * 100),
            "low_log": cum - bt["abs_p90_log"],
            "high_log": cum + bt["abs_p90_log"],
            "parts_log": parts,
            "target_quarter": f["quarters"][h - 1],
        }
