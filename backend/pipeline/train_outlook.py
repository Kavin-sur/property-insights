"""Train, back-test and publish the market outlook model (task 'market_outlook', segment 'hdb').

Input  : data/raw/economic/*.csv (HDB Resale Price Index, SingStat/MAS, World Bank, HDB, cooling measures)
Output : artifacts/<outlook-id>/outlook.json and artifacts/OUTLOOK_ACTIVE
"""

from __future__ import annotations

import json
import sys
from datetime import UTC, datetime
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from app.outlook import ASSUMED, REAL_TIME_YEARS, START, backtest, fit, load_history, model_frame  # noqa: E402

RAW, ART = ROOT / "data" / "raw", ROOT / "artifacts"


def main(raw: Path = RAW, art: Path = ART, publish: bool = True, version: str | None = None) -> tuple[str, dict]:
    """Fit and back-test the market outlook model into art/<version>; publish=False leaves OUTLOOK_ACTIVE unchanged."""
    q = load_history(raw)
    frame = model_frame(q)
    params = fit(frame)
    bt = backtest(frame)
    last_q = q.index[-1]
    cm = pd.read_csv(raw / "economic" / "property_cooling_measures.csv")
    cm.index = pd.PeriodIndex(cm.quarter.str.replace("-", ""), freq="Q")
    ev = cm.groupby(level=0).direction.sum()
    recent = [float(ev.get(last_q - k, 0)) for k in range(3)]
    last = {
        "rpi": float(q.rpi.iloc[-1]),
        "g": float(q.g.iloc[-1]),
        "p": float(q.p.iloc[-1]),
        "inc": float(q.inc.iloc[-1]),
        "pti": float(q.pti.iloc[-1]),
        "rate": float(q.rate.iloc[-1]),
        "rate_hist": [float(v) for v in q.rate.iloc[-4:]],
        "population": float(q.population.iloc[-1]),
        "recent_events": recent,
    }
    hist = q[q.index >= pd.Period("2005Q1", "Q")]
    version = version or f"mo-hdb-{datetime.now(UTC):%Y%m%d}"
    out = art / version
    out.mkdir(parents=True, exist_ok=True)
    bundle = {
        "model_id": version,
        "task_type": "market_outlook",
        "property_segment": "hdb",
        "method": "Error-correction model: prices follow household incomes in the long run, with momentum and population growth "
        "fitted on quarterly data; interest-rate, supply and cooling-measure effects set by assumption",
        "trained_on": f"{START} to {last_q}",
        "last_quarter": str(last_q),
        "params": params,
        "last": last,
        "assumed_effects": ASSUMED,
        "backtest": bt,
        "backtest_note": (
            f"Each quarter from 2005 Q1 the model is refitted on earlier data and forecasts in real time: incomes and population "
            f"grow at their {REAL_TIME_YEARS}-year averages, interest rates and supply stay at their latest values and no new "
            "cooling measures are assumed. Compared with a forecast that prices keep growing at their average rate since 1995."
        ),
        "index_history": [[str(i), float(v)] for i, v in hist.rpi.items()],
        "sources": {
            "price index": "HDB Resale Price Index (1Q2009 = 100), hdb.gov.sg",
            "interest rate": "1-Year Treasury Bills Yield, SingStat table M700071 (source MAS)",
            "GDP, inflation, population": "World Bank WDI via FRED and github.com/datasets",
            "housing supply": "HDB flats constructed (data.gov.sg) and HDB Key Statistics; gaps interpolated",
            "cooling measures": "Compiled by the project team from MAS, MND and HDB announcements",
        },
        "trained_at": datetime.now(UTC).isoformat(timespec="seconds"),
    }
    (out / "outlook.json").write_text(json.dumps(bundle, indent=2))
    if publish:
        (art / "OUTLOOK_ACTIVE").write_text(version)
    print(
        json.dumps(
            {
                "coef": {k: round(v, 3) for k, v in params["coef"].items()},
                "r2": round(params["r2"], 3),
                "backtest": {k: {kk: vv for kk, vv in v.items() if "abs_p90" not in kk} for k, v in bt.items()},
            },
            indent=1,
        )
    )
    print("published" if publish else "trained", version)
    return version, bt


if __name__ == "__main__":
    main()
