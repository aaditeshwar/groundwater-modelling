"""Groundwater drawn for homes and animals, per micro-watershed (MWS), water year and season, by store.

Why (BALANCE_PROCESS_FLOW open item 1, 2026-12-21): until now homes and animals were taken out of groundwater only
in the village sheets (57), after the MWS fit, so the fitted balance never saw them. This table makes them a known
withdrawal in the MWS balance (49, CLOSED=1, read when present), using the same norms and attribution rules as 57
(config/village_balance_params.csv), so the MWS model and the village sheets agree.

Method, per MWS:
  people and animals = sum over linked rural villages of (village count x share of the village's area in the MWS)
    (data/processed/mws_village_links.csv from 61); towns are left out; a village without a livestock match takes its
    tehsil's animals-per-person rate.
  homes = people x lpcd_rural x (1 + conveyance_loss) x days; animals = sum of counts x litres per head x days,
    x livestock_summer_factor in summer.
  homes from groundwater: piped share x piped_from_deep_gw -> deep; non-piped: borewell -> deep, dug well -> shallow
    (half of dug-well use moves to borewells in summer), surface -> not groundwater.
  animals from groundwater: 1 - surface share, the surface share = livestock_surface_<season> x (water spread this
    season / kharif water spread, kharif = 1) x min(kharif water share / livestock_pond_area_full, 1); the rest half
    dug wells (shallow), half borewells (deep).
  In alluvium both go to the single store (shallow), as in 48.
Check: against CGWB block domestic extraction (extraction_dom, which includes livestock and rural water supply),
  per block, mm over the block.
Output: data/processed/people_animals_gw_mws.csv  uid, year, season, homes_mm, animals_mm, gw_shallow_mm, gw_deep_mm
Usage : python scripts/67_people_animals_mws.py [repo_root]
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parents[1]
P, I = ROOT / "data" / "processed", ROOT / "data" / "interim"
DAYS = {"K": 153, "R": 120, "Z": 92}
ANIMALS = {"cattle_total": "l_cattle", "buffalo_total": "l_buffalo", "pig_total": "l_pig", "sheep_total": "l_sheep",
           "goat_total": "l_goat"}


def main():
    k = pd.read_csv(ROOT / "config" / "village_balance_params.csv").set_index("key").value.astype(float).to_dict()
    L = pd.read_csv(P / "mws_village_links.csv", dtype={"uid": str})
    L = L[L.village_class == "rural"].copy()
    # fill unmatched livestock with the tehsil's animals per person
    m = L.livestock_matched.astype(bool)
    for c in ANIMALS:
        rate = (L[m].groupby("tehsil_dir")[c].sum() / L[m].groupby("tehsil_dir").total_population.sum()).fillna(0)
        L.loc[~m, c] = L.loc[~m, "total_population"] * L.loc[~m, "tehsil_dir"].map(rate).fillna(0)
    sh = L.share_of_village_in_mws.clip(0, 1)
    L["people"] = L.total_population.fillna(0) * sh
    L["lpd"] = sum(L[c].fillna(0) * sh * k[p] for c, p in ANIMALS.items())
    M = L.groupby("uid").agg(people=("people", "sum"), lpd=("lpd", "sum"), area_ha=("mws_area_ha", "first"))

    e = pd.read_csv(P / "et_by_cover_mws.csv.gz", dtype={"uid": str}, usecols=["uid", "year", "season", "water_share"])
    e = e[e.uid.isin(M.index)]
    wK = e[e.season == "K"].set_index(["uid", "year"]).water_share
    e["water_left"] = (e.water_share / e.set_index(["uid", "year"]).index.map(wK).values).fillna(0).clip(0, 1)
    e.loc[e.season == "K", "water_left"] = 1.0
    e["wK"] = e.set_index(["uid", "year"]).index.map(wK).values
    reg = pd.read_csv(I / "mws_regions_pilots.csv", dtype={"uid": str}).set_index("uid").subtype
    X = e.join(M, on="uid")
    days = X.season.map(DAYS)
    summer = X.season == "Z"
    to_mm = 1e-3 / (X.area_ha * 1e4) * 1000  # litres -> m3 -> mm over the MWS
    X["homes_mm"] = X.people * k["lpcd_rural"] * (1 + k["conveyance_loss"]) * days * to_mm
    X["animals_mm"] = X.lpd * days * np.where(summer, k["livestock_summer_factor"], 1.0) * to_mm
    piped, pdeep = k["piped_share"], k["piped_from_deep_gw"]
    dug = k["nonpiped_dugwell"] * np.where(summer, 1 - k["dugwell_summer_shift"], 1.0)
    bore = k["nonpiped_borewell"] + (k["nonpiped_dugwell"] - dug)
    h_deep = X.homes_mm * (piped * pdeep + (1 - piped) * bore)
    h_shal = X.homes_mm * (1 - piped) * dug
    base = X.season.map({"K": k["livestock_surface_kharif"], "R": k["livestock_surface_rabi"],
                         "Z": k["livestock_surface_zaid"]})
    s_surf = base * X.water_left * np.clip(X.wK.fillna(0) / k["livestock_pond_area_full"], 0, 1)
    a_gw = X.animals_mm * (1 - s_surf)
    X["gw_shallow_mm"] = h_shal + a_gw * k["livestock_gw_shallow"]
    X["gw_deep_mm"] = h_deep + a_gw * (1 - k["livestock_gw_shallow"])
    allu = X.uid.map(reg).eq("alluvium")
    X.loc[allu, "gw_shallow_mm"] = X.loc[allu, "gw_shallow_mm"] + X.loc[allu, "gw_deep_mm"]
    X.loc[allu, "gw_deep_mm"] = 0.0
    out = X[["uid", "year", "season", "homes_mm", "animals_mm", "gw_shallow_mm", "gw_deep_mm"]].fillna(0)
    out.round(3).to_csv(P / "people_animals_gw_mws.csv", index=False)
    yr = out.groupby(["uid", "year"]).sum(numeric_only=True).groupby("uid").mean()
    gw = yr.gw_shallow_mm + yr.gw_deep_mm
    print(f"{len(yr)} MWS: homes median {yr.homes_mm.median():.1f} mm/yr, animals {yr.animals_mm.median():.1f}, "
          f"from groundwater {gw.median():.1f} (90th pct {gw.quantile(0.9):.1f})")

    # check against CGWB domestic extraction per block
    c = pd.read_csv(P / "cgwb_block_resources.csv")
    c = c[c.year.isin([2023, 2024, 2025])].sort_values("year").drop_duplicates("unit", keep="last")
    c["u"] = c.unit.str.lower().str.strip()
    dom = (c.extraction_dom / c.total_area_ha * 1000).groupby(c.u).first()
    b = pd.read_csv(I / "gwra_blocks_2024.csv.gz")
    mb = pd.read_csv(I / "mws_gwra_blocks_2024.csv.gz", dtype={"uid": str}).merge(b[["block_idx", "block"]],
                                                                                   on="block_idx")
    mb["u"] = mb.block.str.lower().str.strip()
    mb["gw"] = mb.uid.map(gw)
    mb = mb.dropna(subset=["gw"])
    blk = (mb.gw * mb.intersect_ha).groupby(mb.u).sum() / mb.groupby("u").intersect_ha.sum()
    cmp = pd.DataFrame({"ours_mm": blk, "cgwb_dom_mm": dom.reindex(blk.index)}).dropna()
    cmp = cmp[cmp.cgwb_dom_mm > 0]
    r = cmp.ours_mm / cmp.cgwb_dom_mm
    print(f"vs CGWB domestic extraction, {len(cmp)} blocks: ours / CGWB median {r.median():.2f}, "
          f"IQR {r.quantile(0.25):.2f}-{r.quantile(0.75):.2f}; CGWB median {cmp.cgwb_dom_mm.median():.1f} mm/yr "
          f"(rural MWS only on our side; CGWB includes towns)")
    cmp.round(2).to_csv(P / "people_animals_vs_cgwb_dom.csv")


if __name__ == "__main__":
    main()
