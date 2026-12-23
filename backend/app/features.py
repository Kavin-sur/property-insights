"""Feature engineering shared by the training pipeline and the API.

Keeping one implementation guarantees that inference uses exactly the same
preprocessing as training (Section 9.1.2, step 2 of the technical manual).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

EARTH_KM = 6371.0088
CBD = (1.2840, 103.8510)  # Raffles Place

FLAT_TYPES = ["1 ROOM", "2 ROOM", "3 ROOM", "4 ROOM", "5 ROOM", "EXECUTIVE", "MULTI-GENERATION"]
STOREY_RANGES = [f"{a:02d} TO {a + 2:02d}" for a in range(1, 50, 3)]

# model input columns, in order
NUMERIC = [
    "floor_area_sqm",
    "storey_mid",
    "remaining_lease_years",
    "dist_mrt_km",
    "dist_cbd_km",
    "dist_mall_km",
    "dist_primary_km",
    "n_primary_1km",
    "latitude",
    "longitude",
]
CATEGORICAL = ["town", "flat_type", "flat_model"]
FEATURES = CATEGORICAL + NUMERIC

# how raw features are grouped when explaining an estimate to a user (FR-04)
FACTOR_GROUPS = {
    "Floor area": ["floor_area_sqm"],
    "Flat type": ["flat_type"],
    "Flat model": ["flat_model"],
    "Storey level": ["storey_mid"],
    "Remaining lease": ["remaining_lease_years"],
    "Town": ["town"],
    "Exact location within the town": ["latitude", "longitude"],
    "Distance to nearest MRT station": ["dist_mrt_km"],
    "Distance to the city centre": ["dist_cbd_km"],
    "Distance to nearest shopping mall": ["dist_mall_km"],
    "Primary schools nearby": ["dist_primary_km", "n_primary_1km"],
}


def haversine_km(lat1, lon1, lat2, lon2):
    """Great-circle distance; broadcasts over numpy arrays."""
    lat1, lon1, lat2, lon2 = map(np.radians, (lat1, lon1, lat2, lon2))
    a = np.sin((lat2 - lat1) / 2) ** 2 + np.cos(lat1) * np.cos(lat2) * np.sin((lon2 - lon1) / 2) ** 2
    return 2 * EARTH_KM * np.arcsin(np.sqrt(a))


def storey_mid(storey_range: str) -> float:
    m = re.match(r"^\s*(\d+)\s*TO\s*(\d+)\s*$", str(storey_range))
    if not m:
        raise ValueError(f"Unrecognised storey range: {storey_range!r}")
    return (int(m.group(1)) + int(m.group(2))) / 2


def remaining_lease_years(lease_commence_year: float, sale_year_fraction: float) -> float:
    """HDB leases are 99 years from the lease commencement year."""
    return 99.0 - (sale_year_fraction - lease_commence_year)


@dataclass
class Amenities:
    """Point sets used for straight-line distance features."""

    mrt: pd.DataFrame  # name, latitude, longitude, opened (Timestamp)
    malls: pd.DataFrame  # name, latitude, longitude
    schools: pd.DataFrame  # name, latitude, longitude

    def location_features(self, lat: np.ndarray, lon: np.ndarray, as_of: np.ndarray | pd.Timestamp) -> dict:
        """Distance features for each point. MRT stations count only once they had opened by `as_of`."""
        lat = np.asarray(lat, dtype=float)[:, None]
        lon = np.asarray(lon, dtype=float)[:, None]
        d_mrt = haversine_km(lat, lon, self.mrt.latitude.values[None, :], self.mrt.longitude.values[None, :])
        as_of = np.asarray(pd.to_datetime(as_of), dtype="datetime64[ns]").reshape(-1, 1)
        opened = self.mrt.opened.values.astype("datetime64[ns]")[None, :] <= as_of
        d_mrt = np.where(opened, d_mrt, np.inf)
        mrt_idx = d_mrt.argmin(axis=1)
        d_mall = haversine_km(lat, lon, self.malls.latitude.values[None, :], self.malls.longitude.values[None, :])
        d_sch = haversine_km(lat, lon, self.schools.latitude.values[None, :], self.schools.longitude.values[None, :])
        return {
            "dist_mrt_km": d_mrt.min(axis=1),
            "nearest_mrt": self.mrt.name.values[mrt_idx],
            "dist_cbd_km": haversine_km(lat[:, 0], lon[:, 0], CBD[0], CBD[1]),
            "dist_mall_km": d_mall.min(axis=1),
            "nearest_mall": self.malls.name.values[d_mall.argmin(axis=1)],
            "dist_primary_km": d_sch.min(axis=1),
            "n_primary_1km": (d_sch <= 1.0).sum(axis=1),
        }


def load_amenities(raw_dir) -> Amenities:
    """MRT stations from mrt_stations.csv (to Nov 2022) plus mrt_stations_new.csv (opened since, and announced future
    stations with their LTA opening dates). Each station counts only from its opening date, so stations that open
    after the training data ends do not change the training features."""
    mrt = pd.read_csv(f"{raw_dir}/mrt_stations.csv").rename(columns={"mrt_station_name": "name"})
    mrt["line"] = None
    mrt["is_new"] = False
    new_path = Path(raw_dir) / "mrt_stations_new.csv"
    if new_path.exists():
        new = pd.read_csv(new_path).rename(columns={"mrt_station_name": "name"}).assign(is_new=True)
        mrt = pd.concat(
            [mrt, new[["name", "line", "latitude", "longitude", "opening_date", "is_new"]]], ignore_index=True
        )
    mrt["opened"] = pd.to_datetime(mrt.opening_date, format="%d %B %Y")
    malls = pd.read_csv(f"{raw_dir}/malls.csv")[["name", "latitude", "longitude"]]
    schools = pd.read_csv(f"{raw_dir}/primary_schools.csv")[["name", "latitude", "longitude"]]
    return Amenities(
        mrt[["name", "line", "latitude", "longitude", "opened", "is_new"]].reset_index(drop=True), malls, schools
    )


def as_frame(rows: pd.DataFrame, categories: dict[str, list[str]]) -> pd.DataFrame:
    """Order columns and apply the training-time category levels (unknown levels become NaN)."""
    X = rows[FEATURES].copy()
    for c in CATEGORICAL:
        X[c] = pd.Categorical(X[c], categories=categories[c])
    for c in NUMERIC:
        X[c] = X[c].astype(float)
    return X
