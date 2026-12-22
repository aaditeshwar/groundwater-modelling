"""Groundwater pumped per micro-watershed (MWS) and season estimated from the MI Census 2017-18 itself:
pump horsepower x hours run, divided by the lift. An estimate of extraction independent of CGWB and of ET.

Where this fits (PROCESS_FLOW §5 item 12; joint error model): CGWB block extraction, ET-based irrigation and
the MI Census each carry their own errors, and the wells are the referee. This script gives the MI-based
volume so the three can be compared and, later, reconciled with bounded bias factors in one model.

Physics: hydraulic power = rho g Q H, so volume over a season
    V = eta x (HP x hours) x 745.7 W/HP x 3600 s/h / (1000 kg/m3 x 9.81 m/s2 x H)
      = eta x E[HP h] x 273.6 / H   [m3]
  eta: overall pump-set ("wire-to-water") efficiency; 0.35 here (farm pump sets in India are often
       0.25-0.45; it becomes a bounded, fitted factor in the joint model). V scales linearly with eta.
  H: total head = lift + 5 m (drawdown, friction, delivery). Lift = the MI village schedule water level
     (post-monsoon for kharif, mean of pre and post for rabi, pre-monsoon for perennial and other seasons),
     capped at the median well depth of that well type in the village. The schedule levels run ~1.7x deeper
     than observation wells (scripts/42), which fits pumping levels. Missing level: tehsil median.
  E: HP x hours by well type and season (kharif, rabi from hp_x_hours; perennial and other from pump hours
     x mean HP of the village's in-use wells), from the MI scheme files (script 40).
Villages are carried to MWS through the CoRE village crosswalk and overlap shares (scripts 43, 47).

Comparison printed per tehsil (mm/yr over the MWS area, medians over MWS):
  MI volume (this script), CGWB irrigation extraction spread to MWS (script 46, 2022-2024 median),
  ET-based groundwater irrigation (script 45, 2017-2024 median), and the wells' November->May fall x Sy
  (shallow-store wells, Sy by aquifer sub-type as in script 49; the fall also includes natural discharge and
  is offset by any dry-season recharge, so it is a rough upper bound on net dry-season withdrawal).
Outputs: data/processed/mi6_pumping_volume_mws.csv (uid, season, volume_m3, mm, by store),
         data/processed/extraction_sources_tehsil.csv
Usage  : python scripts/51_mi6_pumping_volume.py [repo_root]
"""
import importlib.util
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parents[1]
I, P = ROOT / "data" / "interim", ROOT / "data" / "processed"
V = ROOT / "data" / "raw" / "core_stack" / "villages"
ETA, LOSS_M = 0.35, 5.0
TYPES = ["dgw", "stw", "mtw", "dtw"]
SEASONS = ["kharif", "rabi", "perennial", "other"]
SY1 = {"alluvium": 0.12, "basalt": 0.02, "granite_gneiss": 0.015, "sedimentary": 0.025, "schist_quartzite": 0.015}


def norm(s):
    return s.astype(str).str.upper().str.strip().str.replace(r"\s+", " ", regex=True)


def village_table(states):
    out = []
    for t in TYPES:
        for st in states:
            f = P / "mi6_village" / f"MI6_GW_{t.upper()}_{st}_village.csv.gz"
            if not f.exists():
                continue
            d = pd.read_csv(f, low_memory=False)
            hp = d.hp_sum_in_use / d.n_in_use.where(d.n_in_use > 0)
            r = pd.DataFrame({"st": st, "district": norm(d.district), "block_tehsil": norm(d.block_tehsil),
                              "village": norm(d.village), "type": t, "depth": d.depth_median_m,
                              "E_kharif": d.hp_x_hours_kharif, "E_rabi": d.hp_x_hours_rabi,
                              "E_perennial": d.pump_hours_perennial * hp, "E_other": d.pump_hours_other * hp})
            out.append(r)
    v = pd.concat(out)
    return v.groupby(["st", "district", "block_tehsil", "village", "type"]).agg(
        depth=("depth", "median"), **{f"E_{s}": (f"E_{s}", "sum") for s in SEASONS}).reset_index()


def main():
    u = pd.read_csv(P / "mi6_village_irrigation.csv.gz", low_memory=False)
    u = u[u.in_schedule == 1].reset_index(drop=True)
    u["key"] = u.index
    xw = pd.read_csv(P / "mi6_core_village_xwalk.csv", dtype={"vill_id": str})
    uu = u[u.key.isin(set(xw.census_key.dropna().astype(int)))].copy()
    for c in ["district", "block_tehsil", "village"]:
        uu[c] = norm(uu[c])
    vt = village_table(sorted(uu.st.unique()))
    j = uu[["key", "st", "district", "block_tehsil", "village", "gwl_pre_m", "gwl_post_m"]].merge(
        vt, on=["st", "district", "block_tehsil", "village"], how="inner")
    # lift by season (m), tehsil median where missing, capped at the median well depth of the type
    for c in ["gwl_pre_m", "gwl_post_m"]:
        j.loc[(j[c] <= 0) | (j[c] > 200), c] = np.nan
        j[c] = j[c].fillna(j.groupby("block_tehsil")[c].transform("median")).fillna(j[c].median())
    lift = {"kharif": j.gwl_post_m, "rabi": (j.gwl_pre_m + j.gwl_post_m) / 2, "perennial": j.gwl_pre_m,
            "other": j.gwl_pre_m}
    for s in SEASONS:
        L = lift[s].clip(lower=1.0)
        L = np.where(j.depth.notna(), np.minimum(L, j.depth), L)
        j[f"V_{s}"] = ETA * j[f"E_{s}"].fillna(0) * 273.6 / (L + LOSS_M)
    vcols = [f"V_{s}" for s in SEASONS]

    rows = []
    for d in sorted(V.glob("*/*__*")):
        f = d / "mws_villages.csv"
        if not f.exists():
            continue
        ov = pd.read_csv(f, dtype={"vill_id": str})
        ov["w"] = ov.area_intersect_ha / ov.groupby("vill_id").area_intersect_ha.transform("sum")
        teh = d.name.split("__", 1)[1].replace("_", " ")
        m = xw[(xw.tehsil.str.lower() == teh.lower()) & xw.census_key.notna() & (xw.vill_id != "0")]
        m = m.drop_duplicates("vill_id")[["vill_id", "census_key"]]
        x = ov.merge(m, on="vill_id").merge(j[["key", "type"] + vcols], left_on="census_key", right_on="key")
        for c in vcols:
            x[c] = x[c] * x.w
        g = x.groupby(["mws_uid", "type"])[vcols].sum().reset_index()
        g.insert(0, "tehsil", teh)
        rows.append(g)
    mv = pd.concat(rows).rename(columns={"mws_uid": "uid"})
    mv["uid"] = mv.uid.astype(str)
    area = pd.read_csv(I / "mws_fortnight_pilots.csv.gz", usecols=["uid", "area_ha"], dtype={"uid": str}) \
        .drop_duplicates("uid").set_index("uid").area_ha
    reg = pd.read_csv(I / "mws_regions_pilots.csv", dtype={"uid": str}).set_index("uid")
    mv["alluvial"] = mv.uid.map(reg.subtype).eq("alluvium")
    mv["store"] = np.where(mv.alluvial | (mv.type == "dgw"), "shallow", "deep")
    long = mv.melt(id_vars=["tehsil", "uid", "type", "store"], value_vars=vcols, var_name="season",
                   value_name="volume_m3")
    long["season"] = long.season.str[2:]
    long["mm"] = long.volume_m3 / (long.uid.map(area) * 1e4) * 1000
    long.round(3).to_csv(P / "mi6_pumping_volume_mws.csv", index=False)

    # comparison per tehsil (mm/yr over MWS area; medians over MWS)
    mi = long.groupby(["tehsil", "uid"]).mm.sum()
    mi_dry = long[long.season.isin(["rabi", "other"])].groupby(["tehsil", "uid"]).mm.sum() + \
        long[long.season == "perennial"].groupby(["tehsil", "uid"]).mm.sum().reindex(
            long.groupby(["tehsil", "uid"]).mm.sum().index).fillna(0) * 2 / 3
    t = pd.DataFrame({"mi_volume_mm": mi.groupby("tehsil").median(),
                      "mi_dry_season_mm": mi_dry.groupby("tehsil").median()})
    cg = pd.read_csv(P / "cgwb_mws_pilots.csv.gz", dtype={"uid": str})
    cg = cg[cg.year.between(2022, 2024)].groupby("uid").irr_mm.median()
    teh_of = long.drop_duplicates("uid").set_index("uid").tehsil
    t["cgwb_irr_mm"] = cg.groupby(cg.index.map(teh_of)).median()
    bw = pd.read_csv(P / "blue_water_pilots_tehsil.csv", index_col=0)
    t["et_gw_mm"] = bw.gw_blue_annual_mm
    # wells: Nov -> May fall x Sy, shallow-store wells
    sp = pd.read_csv(P / "balance_predictions_spatial.csv.gz", dtype={"uid": str})
    sp = sp[(sp.span == 1) & (~sp.deep)]
    sp["sy"] = sp.uid.map(reg.subtype).map(SY1)
    sp["fall_mm"] = sp.ddtw * sp.sy * 1000
    t["wells_dry_fall_x_sy_mm"] = sp.groupby("tehsil").fall_mm.median()
    t["n_well_changes"] = sp.groupby("tehsil").size()
    t.round(1).to_csv(P / "extraction_sources_tehsil.csv")
    pd.set_option("display.width", 200)
    print(t.round(1).sort_values("wells_dry_fall_x_sy_mm").to_string())
    ok = t.dropna()
    print("Spearman with wells' dry-season fall x Sy (n=%d tehsils):" % len(ok))
    for c in ["mi_dry_season_mm", "mi_volume_mm", "cgwb_irr_mm", "et_gw_mm"]:
        print(f"  {c}: {ok[c].corr(ok.wells_dry_fall_x_sy_mm, method='spearman'):.2f}")


if __name__ == "__main__":
    main()
