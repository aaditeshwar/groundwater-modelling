"""MI Census 2017-18 pumping by season and well type, carried from villages to micro-watersheds (MWS).

Where this fits (PROCESS_FLOW §5 item 8, strategy S3): CGWB gives each block's annual groundwater
irrigation volume but no seasons; ET sees rabi and zaid irrigation but not kharif irrigation (paddy). The
MI Census scheme files record, per well, the hours it was run in each season and its pump horsepower.
Within one MWS the same wells lift from about the same depth in every season, so the share of pump energy
(HP x hours) used in kharif is a fair estimate of the share of the year's pumping done in kharif. The
irrigated area by season and well type (IPU) gives the split between dug wells and tube wells.

Inputs : data/processed/mi6_village/MI6_GW_{DGW,STW,MTW,DTW}_<ST>_village.csv.gz (script 40)
         data/processed/mi6_village_irrigation.csv.gz (script 41), data/processed/mi6_core_village_xwalk.csv
         (script 43), data/raw/core_stack/villages/*/*__*/mws_villages.csv (script 08)
Output : data/processed/mi6_mws_season_energy_pilots.csv, one row per MWS:
         e_<type>_<season>   HP x pump hours, in-use wells; season kharif, rabi, perennial, other
                             (perennial and other: pump hours x mean HP of the village's in-use wells)
         ipu_<type>_<season>_ha irrigated area by season (all four seasons)
         n_in_use_<type>, matched_ha, area_intersect_ha
Usage  : python scripts/47_mi6_season_energy_to_mws.py [repo_root]
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parents[1]
P = ROOT / "data" / "processed"
V = ROOT / "data" / "raw" / "core_stack" / "villages"
TYPES = ["dgw", "stw", "mtw", "dtw"]
SEASONS = ["kharif", "rabi", "perennial", "other"]


def norm(s):
    return s.astype(str).str.upper().str.strip().str.replace(r"\s+", " ", regex=True)


def village_energy(states):
    per_type = []
    for t in TYPES:
        rows = []
        for st in states:
            f = P / "mi6_village" / f"MI6_GW_{t.upper()}_{st}_village.csv.gz"
            if not f.exists():
                continue
            d = pd.read_csv(f, low_memory=False)
            hp_mean = d.hp_sum_in_use / d.n_in_use.where(d.n_in_use > 0)
            out = pd.DataFrame({"st": st, "district": norm(d.district), "block_tehsil": norm(d.block_tehsil),
                                "village": norm(d.village)})
            out[f"e_{t}_kharif"] = d.hp_x_hours_kharif
            out[f"e_{t}_rabi"] = d.hp_x_hours_rabi
            out[f"e_{t}_perennial"] = d.pump_hours_perennial * hp_mean
            out[f"e_{t}_other"] = d.pump_hours_other * hp_mean
            for s in SEASONS:
                out[f"ipu_{t}_{s}_ha"] = d[f"ipu_{s}_ha"]
            out[f"n_in_use_{t}"] = d.n_in_use
            rows.append(out.groupby(["st", "district", "block_tehsil", "village"]).sum(min_count=1))
        if rows:
            per_type.append(pd.concat(rows))
    return pd.concat(per_type, axis=1).reset_index()


def main():
    u = pd.read_csv(P / "mi6_village_irrigation.csv.gz", low_memory=False)
    u = u[u.in_schedule == 1].reset_index(drop=True)
    u["key"] = u.index  # same key as census_key in the crosswalk (script 43)
    xw = pd.read_csv(P / "mi6_core_village_xwalk.csv", dtype={"vill_id": str})
    keys = set(xw.census_key.dropna().astype(int))
    uu = u[u.key.isin(keys)].copy()
    for c in ["district", "block_tehsil", "village"]:
        uu[c] = norm(uu[c])
    ve = village_energy(sorted(uu.st.unique()))
    cols = [c for c in ve.columns if c.startswith(("e_", "ipu_", "n_in_use_"))]
    uu = uu[["key", "st", "district", "block_tehsil", "village"]].merge(
        ve, on=["st", "district", "block_tehsil", "village"], how="left").drop_duplicates("key")
    print("crosswalked census villages:", len(uu), "with well records:", uu[cols].notna().any(axis=1).sum())

    out = []
    for d in sorted(V.glob("*/*__*")):
        f = d / "mws_villages.csv"
        if not f.exists():
            continue
        ov = pd.read_csv(f, dtype={"vill_id": str})
        ov["w"] = ov.area_intersect_ha / ov.groupby("vill_id").area_intersect_ha.transform("sum")
        teh = d.name.split("__", 1)[1].replace("_", " ")
        m = xw[(xw.tehsil.str.lower() == teh.lower()) & xw.census_key.notna() & (xw.vill_id != "0")]
        m = m.drop_duplicates("vill_id")[["vill_id", "census_key"]]
        j = ov.merge(m, on="vill_id", how="left").merge(uu, left_on="census_key", right_on="key", how="left")
        for c in cols:
            j[c] = j[c] * j.w
        j["matched_ha"] = np.where(j.census_key.notna(), j.area_intersect_ha, 0)
        g = j.groupby("mws_uid")[cols + ["matched_ha", "area_intersect_ha"]].sum(min_count=1).reset_index()
        g.insert(0, "tehsil", teh)
        out.append(g)
    res = pd.concat(out).rename(columns={"mws_uid": "uid"})
    res.to_csv(P / "mi6_mws_season_energy_pilots.csv", index=False)
    e = res.groupby("tehsil")[[c for c in cols if c.startswith("e_")]].sum()
    s = pd.DataFrame({sn: e[[f"e_{t}_{sn}" for t in TYPES]].sum(axis=1) for sn in SEASONS})
    print((s.div(s.sum(axis=1), axis=0) * 100).round(1).to_string())


if __name__ == "__main__":
    main()
