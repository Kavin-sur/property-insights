"""Town statistics for comparing areas (Premium), from the recorded HDB resale transactions.

Recent figures use the last 12 months of recorded sales. Today's level brings those medians to the current
market with the HDB Resale Price Index (the same adjustment the valuation model uses), so towns are compared
on equal terms. Quarterly medians give the price history for the comparison chart.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd

MIN_SALES = 20  # a recent median from fewer sales is too noisy to show


class TownStats:
    def __init__(self, processed: Path, index_factor: float, today_label: str):
        tx = pd.read_pickle(processed / "transactions.pkl")[
            ["month", "town", "flat_type", "floor_area_sqm", "resale_price", "remaining_lease_years"]
        ].copy()
        tx["psm"] = tx.resale_price / tx.floor_area_sqm
        tx["quarter"] = tx.month.dt.to_period("Q").astype(str)
        self.tx = tx
        self.last_month = tx.month.max()
        self.recent_from = self.last_month - pd.DateOffset(months=11)
        self.index_factor = index_factor
        self.today_label = today_label
        self.towns = sorted(tx.town.unique())
        self.flat_types = sorted(tx.flat_type.unique())

    def options(self) -> dict:
        return {"towns": self.towns, "flat_types": self.flat_types}

    def town(self, name: str, flat_type: str | None) -> dict | None:
        name = name.strip().upper()
        if name not in self.towns:
            return None
        d = self.tx[self.tx.town == name]
        if flat_type:
            d = d[d.flat_type == flat_type]
        recent = d[d.month >= self.recent_from]
        q = d.groupby("quarter").resale_price.agg(["median", "size"])
        history = [[k, round(v["median"])] for k, v in q.iterrows() if v["size"] >= 5]
        enough = len(recent) >= MIN_SALES
        med = float(recent.resale_price.median()) if enough else None
        three_years_ago = d[
            (d.month > self.last_month - pd.DateOffset(months=48))
            & (d.month <= self.last_month - pd.DateOffset(months=36))
        ]
        growth = None
        if enough and len(three_years_ago) >= MIN_SALES:
            growth = round((med / float(three_years_ago.resale_price.median()) - 1) * 100, 1)
        return {
            "town": name,
            "flat_type": flat_type,
            "period": f"{self.recent_from:%b %Y} – {self.last_month:%b %Y}",
            "sales": int(len(recent)),
            "enough_sales": enough,
            "median_price": round(med) if enough else None,
            "median_price_today": round(med * self.index_factor, -3) if enough else None,
            "today_label": self.today_label,
            "median_psm": round(float(recent.psm.median())) if enough else None,
            "median_area_sqm": round(float(recent.floor_area_sqm.median()), 1) if enough else None,
            "median_remaining_lease": round(float(recent.remaining_lease_years.median()), 1) if enough else None,
            "change_3y_pct": growth,
            "history": history,
        }
