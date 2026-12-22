"""Clean the DES district crop table and derive dominant crops per district and season.

Input : data/raw/des/DES_district_crop_APY_2010-11_to_2022-23.csv (scraped from DES APY reports)
Output: data/processed/des_crop_apy.csv.gz          tidy rows, one per state/district/year/crop/season
        data/processed/des_dominant_crops.csv       mean 2017-18..2022-23 area per district/season/crop,
                                                    with share of season area and rank
        data/processed/qa/des_flags.csv             rows failing checks

Usage: python scripts/30_des_crops.py [repo_root]
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw" / "des" / "DES_district_crop_APY_2010-11_to_2022-23.csv"
PROC = ROOT / "data" / "processed"

# Irrigation water-demand class used later for blue-water priors (my grouping; FAO-56
# season-total crop water requirements: high > 600 mm, medium 400-600, low < 400).
WATER_CLASS = {
    "Rice": "high", "Sugarcane": "high", "Banana": "high", "Wheat": "medium", "Maize": "medium",
    "Cotton(lint)": "medium", "Onion": "medium", "Potato": "medium", "Soyabean": "medium",
    "Groundnut": "medium", "Sunflower": "medium", "Turmeric": "high", "Ginger": "high",
    "Tapioca": "medium", "Sweet potato": "medium", "Garlic": "medium", "Dry chillies": "medium",
    "Coriander": "low", "Rapeseed &Mustard": "low", "Gram": "low", "Barley": "low", "Jowar": "low",
    "Bajra": "low", "Ragi": "low", "Small millets": "low", "Moong(Green Gram)": "low", "Urad": "low",
    "Arhar/Tur": "low", "Masoor": "low", "Moth": "low", "Horse-gram": "low", "Sesamum": "low",
    "Linseed": "low", "Castor seed": "low", "Guar seed": "low", "Safflower": "low", "Niger seed": "low",
    "Khesari": "low", "Cowpea(Lobia)": "low", "Peas & beans (Pulses)": "low",
    "Other  Rabi pulses": "low", "Other Kharif pulses": "low", "Other Summer Pulses": "medium",
    "Other Cereals": "low", "other oilseeds": "low", "Tobacco": "medium", "Jute": "medium",
    "Mesta": "medium", "Sannhamp": "low", "Arecanut": "high", "Coconut": "high",
    "Black pepper": "high", "Cardamom": "high", "Cashewnut": "medium",
}


def main():
    PROC.mkdir(parents=True, exist_ok=True)
    (PROC / "qa").mkdir(exist_ok=True)
    d = pd.read_csv(RAW, dtype=str)
    for c in ["state", "district", "crop", "season"]:
        d[c] = d[c].str.strip()
    d["year_start"] = d["year"].str[:4].astype(int)
    for c in ["area_ha", "production_t", "yield_t_per_ha"]:
        d[c] = pd.to_numeric(d[c], errors="coerce")
    d["water_class"] = d["crop"].map(WATER_CLASS).fillna("unclassified")

    flags = []
    dup = d.duplicated(["state", "district", "year_start", "crop", "season"], keep=False)
    flags.append(d[dup].assign(flag="duplicate key"))
    flags.append(d[d["area_ha"] < 0].assign(flag="negative area"))
    # yield implied by production/area should match the reported yield (coconut etc. use nuts, skip those)
    imp = d["production_t"] / d["area_ha"]
    bad = (d["area_ha"] > 10) & (d["yield_t_per_ha"] > 0) & ((imp / d["yield_t_per_ha"] - 1).abs() > 0.05)
    flags.append(d[bad & ~d["crop"].isin(["Coconut", "Cotton(lint)", "Jute", "Mesta", "Sannhamp"])].assign(flag="yield != production/area (>5%)"))
    flags = pd.concat(flags)
    flags.to_csv(PROC / "qa" / "des_flags.csv", index=False)
    d = d.drop_duplicates(["state", "district", "year_start", "crop", "season"])

    cols = ["state", "district", "year", "year_start", "season", "crop", "water_class", "area_ha", "production_t", "yield_t_per_ha"]
    d[cols].sort_values(cols[:6]).to_csv(PROC / "des_crop_apy.csv.gz", index=False, compression="gzip")

    recent = d[d["year_start"] >= 2017]
    nyears = recent.groupby(["state", "district"])["year_start"].nunique().rename("n_years")
    m = recent.groupby(["state", "district", "season", "crop", "water_class"], as_index=False)["area_ha"].sum()
    m = m.merge(nyears, on=["state", "district"])
    m["mean_area_ha"] = m["area_ha"] / m["n_years"]
    m["season_share"] = m["mean_area_ha"] / m.groupby(["state", "district", "season"])["mean_area_ha"].transform("sum")
    m["rank"] = m.groupby(["state", "district", "season"])["mean_area_ha"].rank(ascending=False, method="first").astype(int)
    m = m.drop(columns="area_ha").sort_values(["state", "district", "season", "rank"])
    m.to_csv(PROC / "des_dominant_crops.csv", index=False)
    print(f"rows {len(d)}, districts {d.groupby(['state','district']).ngroups}, flags {len(flags)}")
    print(flags["flag"].value_counts().to_string())


if __name__ == "__main__":
    main()
