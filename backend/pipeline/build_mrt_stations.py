"""Build data/raw/mrt_stations_new.csv: MRT stations opened after November 2022, and announced future stations.

Locations
  operating stations : github.com/cheeaun/sgraildata, data/v1/sg-rail.geojson (ODbL)
  planned stations   : URA Master Plan 2025 Rail Station layer (data.gov.sg), copied in the same repository;
                       the centre of each station's footprint
Opening dates
  LTA announcements, listed in STAGES with their source. Update them when LTA announces a change, then rerun.

Usage
  python pipeline/build_mrt_stations.py <clone of cheeaun/sgraildata> data/raw/mrt_stations_new.csv

Needs shapely (pip install shapely). The CSV is committed, so the app and the Render build do not run this.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd
from shapely.geometry import shape
from shapely.ops import unary_union

TODAY = pd.Timestamp.now().normalize()

# stage: (opening date, source, line, stations)
STAGES = {
    "TEL4": (
        "23 June 2024",
        "LTA news release, 7 Mar 2024: TEL4 passenger service from 23 June 2024",
        "Thomson-East Coast Line",
        ["Tanjong Rhu", "Katong Park", "Tanjong Katong", "Marine Parade", "Marine Terrace", "Siglap", "Bayshore"],
    ),
    "PGC": ("10 December 2024", "LTA: Punggol Coast station opened 10 Dec 2024", "North East Line", ["Punggol Coast"]),
    "HUME": (
        "28 February 2025",
        "LTA news release, Mar 2025: Hume station opened 28 Feb 2025",
        "Downtown Line",
        ["Hume"],
    ),
    "CCL6": (
        "12 July 2026",
        "LTA news release, 14 May 2026: CCL6 passenger service from 12 July 2026",
        "Circle Line",
        ["Keppel", "Cantonment", "Prince Edward Road"],
    ),
    "TEL5": (
        "26 December 2026",
        "LTA news release, 4 Nov 2026: TEL5 and DTL3e open 26 Dec 2026",
        "Thomson-East Coast Line",
        ["Bedok South", "Sungei Bedok", "Xilin"],
    ),
    "JRL1": (
        "1 July 2028",
        "LTA factsheet, Mar 2026: JRL Stage 1 around mid-2028",
        "Jurong Region Line",
        [
            "Choa Chu Kang West",
            "Tengah",
            "Hong Kah",
            "Corporation",
            "Jurong West",
            "Bahar Junction",
            "Gek Poh",
            "Tawas",
        ],
    ),
    "JRL2": (
        "1 January 2029",
        "LTA: JRL Stage 2 in 2028, new date to be announced; assumed early 2029 after the Stage 1 delay",
        "Jurong Region Line",
        ["Tengah Plantation", "Tengah Park", "Bukit Batok West", "Toh Guan", "Jurong Town Hall", "Pandan Reservoir"],
    ),
    "JRL3": (
        "1 January 2030",
        "LTA: JRL Stage 3 in 2029, new date to be announced; assumed end-2029 after the Stage 1 delay",
        "Jurong Region Line",
        ["Nanyang Gateway", "Nanyang Crescent", "Peng Kang Hill", "Enterprise", "Tukang", "Jurong Hill", "Jurong Pier"],
    ),
    "CRL1": (
        "1 July 2030",
        "LTA: CRL Phase 1 opens in 2030 (mid-year assumed)",
        "Cross Island Line",
        [
            "Aviation Park",
            "Loyang",
            "Pasir Ris East",
            "Tampines North",
            "Defu",
            "Serangoon North",
            "Tavistock",
            "Teck Ghee",
        ],
    ),
    "CRLPE": (
        "1 July 2032",
        "LTA: CRL Punggol Extension in 2032 (mid-year assumed)",
        "Cross Island Line",
        ["Elias", "Riviera"],
    ),
    "CRL2": (
        "1 July 2032",
        "LTA: CRL Phase 2 in 2032 (mid-year assumed)",
        "Cross Island Line",
        ["Turf City", "Maju", "West Coast", "Jurong Lake District"],
    ),
    "NS3A": (
        "1 July 2034",
        "URA Master Plan 2025: NS3A (Brickland) station completes in 2034 (mid-year assumed)",
        "North-South Line",
        ["Brickland"],
    ),
}
ALREADY_OPEN = {"TEL4", "PGC", "HUME", "CCL6"}
# stations whose line differs from the rest of their stage
LINE_OVERRIDE = {"Xilin": "Downtown Line", "Sungei Bedok": "Thomson-East Coast and Downtown Lines"}


def load_json(path: Path) -> dict:
    with path.open() as f:
        return json.load(f)


def operating_stations(data: Path) -> dict[str, tuple[float, float]]:
    """name (upper case) -> (lat, lon)"""
    out = {}
    for f in load_json(data / "v1" / "sg-rail.geojson")["features"]:
        if f["properties"].get("stop_type") == "station":
            lon, lat = f["geometry"]["coordinates"]
            out[f["properties"]["name"].upper()] = (lat, lon)
    return out


def planned_stations(data: Path) -> dict[str, tuple[float, float]]:
    """name (upper case) -> centre of the station footprint(s) in the Master Plan layer"""
    shapes: dict[str, list] = {}
    for f in load_json(data / "raw" / "master-plan-2025-rail-station-layer-geojson.geojson")["features"]:
        name = f["properties"]["NAME"].upper().replace(" MRT STATION", "").replace(" STATION", "").strip()
        shapes.setdefault(name, []).append(shape(f["geometry"]))
    out = {}
    for name, parts in shapes.items():
        c = unary_union(parts).centroid
        out[name] = (c.y, c.x)
    return out


def build(repo: Path) -> pd.DataFrame:
    data = repo / "data"
    current, planned = operating_stations(data), planned_stations(data)
    rows, missing = [], []
    for stage, (opens, source, line, names) in STAGES.items():
        for name in names:
            key = name.upper()
            if stage in ALREADY_OPEN and key in current:
                (lat, lon), coord_source = current[key], "sgraildata (ODbL)"
            elif key in planned:
                (lat, lon), coord_source = planned[key], "URA Master Plan 2025 Rail Station layer"
            elif key in current:  # a new MRT station at an existing site, e.g. the Riviera LRT station
                (lat, lon), coord_source = current[key], "sgraildata (ODbL), existing station site"
            else:
                missing.append(name)
                continue
            rows.append(
                {
                    "mrt_station_name": f"{name} MRT Station",
                    "line": LINE_OVERRIDE.get(name, line),
                    "latitude": round(lat, 6),
                    "longitude": round(lon, 6),
                    "opening_date": opens,
                    "line_stage": stage,
                    "status": "open" if pd.to_datetime(opens) <= TODAY else "planned",
                    "date_source": source,
                    "coord_source": coord_source,
                }
            )
    if missing:
        raise SystemExit(f"No location found for: {', '.join(missing)}")
    return pd.DataFrame(rows)


def main() -> None:
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    stations = build(Path(sys.argv[1]))
    stations.to_csv(sys.argv[2], index=False)
    print(stations.groupby(["line_stage", "status"]).size().to_string())


if __name__ == "__main__":
    main()
