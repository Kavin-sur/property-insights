"""Train the HDB valuation model and write a versioned model bundle.

Time-based split (no shuffling, so the evaluation mimics predicting future sales). The split moves with the data:
  test           the latest 9 months          (held-out metrics shown to users, FR-05)
  conformalize   the 6 months before that     (calibrates the prediction interval)
  train          everything earlier
With data to March 2024 this gives train 2017-01..2022-12, conformalize 2023-01..06 and test 2023-07..2024-03.

Target: sale price divided by the previous month's market level (SGD per sqm),
so the model learns relative value and an estimate follows the latest market level.
Interval: MAPIE split conformal with the gamma score |y - y_hat| / y_hat, which gives
an interval proportional to the estimate. Explanations: LightGBM's built-in TreeSHAP.
"""

from __future__ import annotations

import json
import sys
from datetime import UTC, datetime
from pathlib import Path

import lightgbm as lgb
import numpy as np
import pandas as pd
from mapie.regression import SplitConformalRegressor
from sklearn.metrics import mean_absolute_error, r2_score

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from app import mrt_effect  # noqa: E402
from app.features import CATEGORICAL, FEATURES, as_frame, load_amenities  # noqa: E402

PROC, ART, RAW = ROOT / "data" / "processed", ROOT / "artifacts", ROOT / "data" / "raw"
CONFIDENCE = 0.90
PARAMS = {
    "n_estimators": 1500,
    "learning_rate": 0.04,
    "num_leaves": 127,
    "min_child_samples": 30,
    "subsample": 0.8,
    "subsample_freq": 1,
    "colsample_bytree": 0.8,
    "reg_lambda": 1.0,
    "random_state": 42,
    "verbose": -1,
}


def mape(y, p):
    return float(np.mean(np.abs(y - p) / y))


def splits(tx: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    last = tx.month.max()
    test_from = last - pd.DateOffset(months=8)
    cal_from = test_from - pd.DateOffset(months=6)
    return tx[tx.month < cal_from], tx[(tx.month >= cal_from) & (tx.month < test_from)], tx[tx.month >= test_from]


def main(
    proc: Path = PROC, art: Path = ART, publish: bool = True, version: str | None = None, raw: Path = RAW
) -> tuple[str, dict]:
    """Train a valuation model into art/<version>. publish=False leaves the live pointer (ACTIVE) unchanged, so the
    automatic update can check the new model before it is used."""
    tx = pd.read_pickle(proc / "transactions.pkl")
    idx = pd.read_csv(proc / "market_index.csv", parse_dates=["month"])
    cats = {c: sorted(tx[c].dropna().unique().tolist()) for c in CATEGORICAL}

    tr, cal, te = splits(tx)

    def X(d):
        return as_frame(d, cats)

    model = lgb.LGBMRegressor(**PARAMS)
    model.fit(X(tr), tr.price_rel, categorical_feature=CATEGORICAL)

    scr = SplitConformalRegressor(estimator=model, confidence_level=CONFIDENCE, conformity_score="gamma", prefit=True)
    scr.conformalize(X(cal), cal.price_rel.values)
    point_rel, bounds_rel = scr.predict_interval(X(te))
    lo_rel, hi_rel = bounds_rel[:, 0, 0], bounds_rel[:, 1, 0]
    # the gamma score gives y_hat * (1 ± q); keep q so the API needs no MAPIE object at runtime
    q = float(np.median((hi_rel - point_rel) / point_rel))
    assert np.allclose((hi_rel - point_rel) / point_rel, q, rtol=1e-6), "unexpected interval shape"

    y = te.resale_price.values
    pred = point_rel * te.level_prev.values
    lo, hi = lo_rel * te.level_prev.values, hi_rel * te.level_prev.values

    # baseline: median relative price of the same town and flat type in the training period
    base_tbl = tr.groupby(["town", "flat_type"]).price_rel.median()
    base_rel = te.set_index(["town", "flat_type"]).index.map(base_tbl).to_numpy(dtype=float)
    base_rel = np.where(np.isnan(base_rel), tr.price_rel.median(), base_rel)
    base = base_rel * te.level_prev.values

    metrics = {
        "test_period": f"{te.month.min():%b %Y} – {te.month.max():%b %Y}",
        "test_sales": int(len(te)),
        "mae_sgd": round(float(mean_absolute_error(y, pred))),
        "mape": round(mape(y, pred), 4),
        "r2": round(float(r2_score(y, pred)), 4),
        "within_10pct": round(float(np.mean(np.abs(y - pred) / y <= 0.10)), 4),
        "baseline_mae_sgd": round(float(mean_absolute_error(y, base))),
        "baseline_mape": round(mape(y, base), 4),
        "interval_nominal_coverage": CONFIDENCE,
        "interval_observed_coverage": round(float(np.mean((y >= lo) & (y <= hi))), 4),
        "interval_half_width_pct": round(q, 4),
    }

    latest = idx.iloc[-1]
    version = version or f"val-hdb-{datetime.now(UTC):%Y%m%d}"
    out = art / version
    out.mkdir(parents=True, exist_ok=True)
    model.booster_.save_model(str(out / "model.txt"))
    bundle = {
        "model_id": version,
        "task_type": "valuation",
        "property_segment": "hdb",
        "algorithm": "LightGBM",
        "features": FEATURES,
        "categories": cats,
        "params": PARAMS,
        "target": "resale_price / market_level_prev (SGD per sqm)",
        "conformal": {"method": "MAPIE SplitConformalRegressor, gamma score", "confidence_level": CONFIDENCE, "q": q},
        "market_level": {"month": f"{latest.month:%Y-%m}", "sgd_psm": float(latest.level_sgd_psm)},
        "data_period": {"start": f"{tx.month.min():%Y-%m}", "end": f"{tx.month.max():%Y-%m}", "sales": int(len(tx))},
        "splits": {
            "train": [f"{tr.month.min():%Y-%m}", f"{tr.month.max():%Y-%m}"],
            "conformalize": [f"{cal.month.min():%Y-%m}", f"{cal.month.max():%Y-%m}"],
            "test": [f"{te.month.min():%Y-%m}", f"{te.month.max():%Y-%m}"],
        },
        "metrics": metrics,
        # measured on the recorded sales; added to future prices when an announced station opens
        "new_mrt": mrt_effect.measure(tx, load_amenities(raw), lambda d: model.predict(X(d))),
        "trained_at": datetime.now(UTC).isoformat(timespec="seconds"),
    }
    (out / "bundle.json").write_text(json.dumps(bundle, indent=2))
    if publish:
        (art / "ACTIVE").write_text(version)  # the deployment pointer (MODEL_DEPLOYMENT in the manual)
    print(json.dumps(metrics, indent=2))
    print("published" if publish else "trained", version)
    return version, metrics


if __name__ == "__main__":
    main()
