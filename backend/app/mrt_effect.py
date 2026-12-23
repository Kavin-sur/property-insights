"""How much a new MRT station adds to nearby prices, measured from recorded sales each time the valuation model is trained.

For every station opening with enough sales before and after it, the blocks whose nearest station came at least
MIN_CUT_KM closer are compared with other flats of the same type in the same town. For each block and flat type the
change is the average price after opening less the average before, after removing the effect of storey and floor area
and the movement of the market. The gain is that change less the same change for blocks no new station came closer to.
The 95% range resamples blocks. Future predictions add this measured gain when an announced station opens, because the
valuation model's distance effect overstates it (it is learned from differences between places, not from openings).
"""

from __future__ import annotations

import numpy as np
import pandas as pd

WINDOW = 24  # months of sales used on each side of an opening
NEEDED = 12  # months of data that must exist on each side
MIN_CUT_KM = 0.3
UNTOUCHED_KM = 0.05  # a block whose distance fell by less than this is a comparison block
MIN_BLOCKS = 30  # with fewer, the gain is not measurable and nothing is added
MIN_CONTROLS = 3


def _none(reason: str) -> dict:
    return {"observed_pct": 0.0, "observed_ci_pct": None, "blocks": 0, "min_cut_km": MIN_CUT_KM, "note": reason}


def measure(tx: pd.DataFrame, amenities, predict=None) -> dict:
    """`predict(rows)` prices rows of sales with the valuation model, to compare its distance effect. Optional."""
    first, last = tx.month.min(), tx.month.max()
    months = pd.DateOffset(months=NEEDED)
    openings = sorted({d for d in amenities.mrt.opened if first + months <= d <= last - months})
    blocks = tx.drop_duplicates("address")[["address", "latitude", "longitude", "town"]]
    lat, lon = blocks.latitude.values, blocks.longitude.values
    cuts = []
    for d in openings:
        before = amenities.location_features(lat, lon, d - pd.Timedelta(days=1))["dist_mrt_km"]
        after = amenities.location_features(lat, lon, d)["dist_mrt_km"]
        cuts.append(pd.DataFrame({"address": blocks.address.values, "opened": d, "before": before, "after": after}))
    if not cuts:
        return _none("No station opened with enough sales before and after it.")
    cuts = pd.concat(cuts)
    cuts["cut"] = cuts.before - cuts.after
    gained = cuts[cuts.cut >= MIN_CUT_KM].sort_values("opened").drop_duplicates("address")
    touched = set(cuts[cuts.cut > UNTOUCHED_KM].address)

    found = []
    for d, g in gained.groupby("opened"):
        near = set(g.address)
        w = tx[(tx.month >= d - pd.DateOffset(months=WINDOW)) & (tx.month < d + pd.DateOffset(months=WINDOW))]
        w = w[w.town.isin(set(blocks[blocks.address.isin(near)].town))].copy()
        w["post"] = w.month >= d
        key = w.address + w.flat_type
        X, y = w[["storey_mid", "floor_area_sqm"]].astype(float), np.log(w.price_rel)
        Xd, yd = X - X.groupby(key).transform("mean"), y - y.groupby(key).transform("mean")
        w["adj"] = y - X.values @ np.linalg.lstsq(Xd.values, yd.values, rcond=None)[0]
        p = w.groupby(["town", "flat_type", "address", "post"]).adj.agg(["mean", "size"]).unstack("post").dropna()
        if p.empty:
            continue
        ch = pd.DataFrame(
            {
                "change": p["mean"][True] - p["mean"][False],
                "n": 1 / (1 / p["size"][True] + 1 / p["size"][False]),
            }
        ).reset_index()
        ctl = ch[~ch.address.isin(touched)]
        ctl = (
            ctl.assign(s=ctl.change * ctl.n)
            .groupby(["town", "flat_type"])
            .agg(s=("s", "sum"), n=("n", "sum"), k=("n", "size"))
        )
        ctl = ctl[ctl.k >= MIN_CONTROLS]
        t = ch[ch.address.isin(near)].join((ctl.s / ctl.n).rename("other"), on=["town", "flat_type"]).dropna()
        found.append(t.assign(gain=t.change - t.other))
    e = pd.concat(found) if found else pd.DataFrame()
    n_blocks = 0 if e.empty else e.address.nunique()
    if n_blocks < MIN_BLOCKS:
        return _none("Too few blocks came closer to a new station to measure its effect.")

    per = e.assign(s=e.gain * e.n).groupby("address").agg(s=("s", "sum"), n=("n", "sum"))
    s, n = per.s.values, per.n.values
    pick = np.random.default_rng(42).integers(0, n_blocks, (2000, n_blocks))
    boot = s[pick].sum(axis=1) / n[pick].sum(axis=1)

    def pct(x) -> float:
        return round(float(100 * (np.exp(x) - 1)), 1)

    used = gained[gained.address.isin(set(e.address))]
    names = amenities.mrt[amenities.mrt.opened.isin(set(used.opened))]
    out = {
        "observed_pct": max(0.0, pct(s.sum() / n.sum())),
        "observed_ci_pct": [pct(v) for v in np.percentile(boot, [2.5, 97.5])],
        "blocks": int(n_blocks),
        "min_cut_km": MIN_CUT_KM,
        "mean_cut_km": round(float(used.cut.mean()), 2),
        "first_opening": f"{used.opened.min():%Y-%m}",
        "last_opening": f"{used.opened.max():%Y-%m}",
        "stations": int(len(names)),
    }
    if predict is not None:
        rows = tx[tx.address.isin(set(e.address))].groupby(["address", "flat_type"]).tail(1)
        rows = rows.merge(used[["address", "before", "after"]], on="address")
        far, near_ = rows.assign(dist_mrt_km=rows.before), rows.assign(dist_mrt_km=rows.after)
        out["model_implied_pct"] = pct(np.log(predict(near_) / predict(far)).mean())
    return out
