"""Clean the HDB resale data and build model-ready features.

Input  : data/raw/*.csv
Output : data/processed/transactions.pkl   one row per sale with all features
         data/processed/blocks.pkl          one row per block address, with its postal code, flat types,
                                            floor-area range and highest recorded floor (used by the API)
         data/processed/market_index.csv    monthly market price level used to normalise prices
"""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from app.features import load_amenities, storey_mid  # noqa: E402

RAW, OUT = ROOT / "data" / "raw", ROOT / "data" / "processed"
CHUNK = 20_000  # sales per batch when computing distance features


def market_index(tx: pd.DataFrame) -> pd.DataFrame:
    """Market price level per month: median price per sqm over a trailing 3-month window.

    A sale in month m is normalised by the level of month m-1, so a model never uses
    information from the month it is predicting. A new estimate uses the latest month.
    """
    monthly = tx.groupby("month").apply(
        lambda g: pd.Series({"psm_sum": (g.resale_price / g.floor_area_sqm).median(), "n": len(g)}),
        include_groups=False,
    )
    monthly["level_sgd_psm"] = monthly["psm_sum"].rolling(3, min_periods=1).median()
    monthly = monthly.reset_index()[["month", "level_sgd_psm", "n"]]
    monthly["level_prev"] = monthly["level_sgd_psm"].shift(1).fillna(monthly["level_sgd_psm"].iloc[0])
    return monthly


def main(raw: Path = RAW, out: Path = OUT) -> dict:
    """Build the processed files from the raw files. Folders are arguments so the automatic update can build into
    a staging folder first and only replace the live files when the new model passes its checks."""
    out.mkdir(parents=True, exist_ok=True)
    tx = pd.read_csv(raw / "hdb_resale_2017_onwards.csv")
    n0 = len(tx)
    tx["month"] = pd.to_datetime(tx["month"], format="%Y-%m")
    tx["address"] = tx.block.astype(str).str.strip().str.upper() + " " + tx.street_name.str.strip().str.upper()
    tx = tx[(tx.resale_price > 0) & (tx.floor_area_sqm > 0)].copy()

    coords = pd.read_csv(raw / "hdb_block_coordinates.csv")[["address", "latitude", "longitude"]]
    coords["address"] = coords.address.str.strip().str.upper()
    coords = coords.drop_duplicates("address")
    tx = tx.merge(coords, on="address", how="inner")

    tx["storey_mid"] = tx.storey_range.map(storey_mid)
    year_frac = tx.month.dt.year + (tx.month.dt.month - 1) / 12
    tx["remaining_lease_years"] = 99.0 - (year_frac - tx.lease_commence_date)

    am = load_amenities(raw)
    # distance features in batches, so memory stays low enough for small build machines (e.g. Render)
    parts = []
    for start in range(0, len(tx), CHUNK):
        part = tx.iloc[start : start + CHUNK]
        parts.append(
            pd.DataFrame(
                am.location_features(part.latitude.values, part.longitude.values, part.month.values), index=part.index
            )
        )
    tx = tx.join(pd.concat(parts))

    idx = market_index(tx)
    tx = tx.merge(idx[["month", "level_prev"]], on="month")
    tx["price_rel"] = tx.resale_price / tx.level_prev  # model target: price relative to market level
    tx = tx.sort_values("month").reset_index(drop=True)

    # one row per block: what the API needs to resolve an address and to limit the form to what exists there
    latest = tx.month.max()
    tx["storey_top"] = tx.storey_range.str.split(" TO ").str[1].astype(int)
    blk = (
        tx.groupby("address")
        .agg(
            block=("block", "first"),
            street_name=("street_name", "first"),
            town=("town", "first"),
            latitude=("latitude", "first"),
            longitude=("longitude", "first"),
            lease_commence_year=("lease_commence_date", lambda s: int(s.mode().iloc[0])),
            highest_floor_recorded=("storey_top", "max"),
            n_sales=("resale_price", "size"),
        )
        .reset_index()
    )
    per_type = {}
    for (a, ft), g in tx.groupby(["address", "flat_type"]):
        models = g.flat_model.value_counts()
        per_type.setdefault(a, {})[ft] = {
            "flat_model": models.index[0],
            "models": models.index.tolist(),
            "typical_area": float(g.floor_area_sqm.median()),
            "min_area": float(g.floor_area_sqm.min()),
            "max_area": float(g.floor_area_sqm.max()),
            "n_sales": int(len(g)),
        }
    blk["flat_types"] = blk.address.map(per_type)
    postal = pd.read_csv(raw / "hdb_block_postal_codes.csv", dtype={"postal_code": str})[["address", "postal_code"]]
    blk = blk.merge(postal, on="address", how="left")
    now_loc = am.location_features(blk.latitude.values, blk.longitude.values, latest)
    for k, v in now_loc.items():
        blk[k] = v

    tx.to_pickle(out / "transactions.pkl")
    blk.to_pickle(out / "blocks.pkl")
    idx.to_csv(out / "market_index.csv", index=False)
    print(f"rows in {n0}, kept {len(tx)}; blocks {len(blk)}; months {tx.month.min():%Y-%m}..{latest:%Y-%m}")
    return {"rows_in": int(n0), "rows_kept": int(len(tx)), "blocks": int(len(blk)), "latest_month": f"{latest:%Y-%m}"}


if __name__ == "__main__":
    main()
