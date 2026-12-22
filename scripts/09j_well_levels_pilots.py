"""Seasonal water levels of every pilot well, from the processed campaign tables (CGWB dug wells, ABY, India-WRIS).

Why: 09e lists the wells inside the pilot MWS (data/interim/wells_mws_pilots.csv); the balance model (49) reads
their levels from data/interim/wells_levels_pilots.csv.gz. Rebuilding that table after new tehsils are added keeps
the two in step. Earlier rows (wells near the pilots, kept for reference) are kept.

Usage: python scripts/09j_well_levels_pilots.py [repo_root]
"""
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parents[1]
P, I = ROOT / "data" / "processed", ROOT / "data" / "interim"
Y0, Y1 = 2017, 2025


def main():
    w = pd.read_csv(I / "wells_mws_pilots.csv", dtype={"uid": str, "station_id": str})
    key = set(zip(w.source, w.station_id))
    lv = pd.concat([pd.read_csv(P / f"wells_levels_campaign_{s}.csv.gz", dtype={"station_id": str})
                    for s in ["cgwb_dugwell", "aby", "indiawris"]])
    lv = lv[pd.Series([k in key for k in zip(lv.source, lv.station_id)], index=lv.index) & lv.year.between(Y0, Y1)]
    f = I / "wells_levels_pilots.csv.gz"
    if f.exists():
        lv = pd.concat([pd.read_csv(f, dtype={"station_id": str}, low_memory=False), lv])
    lv = lv.drop_duplicates(["station_id", "year", "season", "source"])
    lv.to_csv(f, index=False)
    print(f"{len(lv)} readings, {lv.station_id.nunique()} stations; pilot wells with levels: "
          f"{sum(k in set(zip(lv.source, lv.station_id)) for k in key)} of {len(key)}")


if __name__ == "__main__":
    main()
