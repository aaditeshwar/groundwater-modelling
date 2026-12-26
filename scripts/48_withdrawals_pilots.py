"""Groundwater withdrawals per micro-watershed (MWS), water year and season, split into the shallow and deep
stores, with the annual volume set by CGWB and the pattern set by ET and the MI Census.

Where this fits (PROCESS_FLOW §5 item 8, strategy S3): these are the withdrawal terms of the two-store
groundwater balance (S4). Design agreed 2026-12-19: CGWB block irrigation extraction sets how much water,
ET-based irrigation and the MI Census say where, when and from which store.

Steps
 1. Block volume V[b, y] (ham) = CGWB irrigation extraction of the assessment unit, from the block layer
    (09d) filled with the parsed GWRA tables where the layer is empty (2025). Assessment year Y is taken to
    describe water year Y-1 (July Y-1 to June Y). Water years without an assessment (2017-2020) take the
    nearest assessment scaled by the block's ET-based groundwater irrigation that year over the assessment
    year's (ratio clipped to 0.5-2), so dry and wet years still differ. A block with no value in the nearest
    assessment takes the next nearest. Block geometry is the 2024 layer for all years.
 2. Within a block, V is shared among MWS in proportion to overlap area x demand index D. D is the mean of
    two indices, each scaled to an area-weighted mean of 1 within the block: ET-based groundwater
    irrigation (script 45, mm/yr, that water year) and MI Census pump energy per ha (script 47, all seasons).
    Where a block has no ET or no MI signal, the other index is used alone; with neither, area alone.
    The part of a block outside the pilot MWS is given index 1 (block average), so it keeps its share.
 3. Seasons: kharif share = MI kharif pump energy + 1/3 of perennial, over all energy (script 47). The rest
    is split between rabi and zaid in proportion to that water year's ET-based irrigation in rabi and zaid
    (script 45), which sees those seasons well and varies with the year. MWS without MI energy take the
    tehsil's kharif share.
 4. Stores: per season, the MI irrigated area (IPU) by well type in that season (kharif: kharif; rabi:
    rabi; zaid: other + perennial; perennial area is also counted in kharif and rabi). Dug wells -> shallow;
    medium and deep tube wells -> deep; shallow tube wells -> deep on hard rock (aquifer class from the CoRE
    API, script 08b). Missing -> tehsil shares. Alluvial MWS have a single unconfined store (agreed
    2026-12-19): all their withdrawal is put in it, reported in shallow_mm, with n_stores = 1.
 Surface-water irrigation is not touched here: it stays as estimated in script 45 (ET x MI surface share).

Checks printed: block volumes are conserved (sum over MWS equals V); shares by season and store per tehsil;
rank agreement between the two demand indices.

Inputs : data/interim/gwra_blocks_<y>.csv.gz, mws_gwra_blocks_<y>.csv.gz; data/processed/
         cgwb_block_resources.csv, blue_water_pilots_mws.csv.gz, mi6_mws_season_energy_pilots.csv;
         data/raw/core_stack/static/aquifer_vector.csv
Output : data/processed/gw_withdrawals_pilots.csv.gz  uid, wyear, season, gw_mm, shallow_mm, deep_mm,
         plus d_et, d_mi, d (demand indices), cgwb_year_used, scaled_by_et (bool)
         data/processed/gw_withdrawals_pilots_tehsil.csv (medians)
Usage  : python scripts/48_withdrawals_pilots.py [repo_root]
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parents[1]
I, P = ROOT / "data" / "interim", ROOT / "data" / "processed"
TYPES = ["dgw", "stw", "mtw", "dtw"]
ASSESS = [2022, 2023, 2024, 2025]          # CGWB assessment years available as polygons
WYEARS = list(range(2017, 2025))           # complete water years in the ET table
GEOM_YEAR = 2024


def block_volumes():
    """Block geometry from the 2024 overlay (complete for the pilots); volumes for every assessment year,
    matched to that geometry by state|district|block, with the 2025 layer gaps filled from parsed tables."""
    parsed = pd.read_csv(P / "cgwb_block_resources.csv")
    parsed["u"] = parsed.unit.str.lower().str.strip()
    vols = {}
    for y in ASSESS:
        b = pd.read_csv(I / f"gwra_blocks_{y}.csv.gz")
        b["agwd_irr"] = pd.to_numeric(b.agwd_irr, errors="coerce")
        pt = parsed[parsed.year == y].drop_duplicates("u").set_index("u")
        b["agwd_irr"] = b.agwd_irr.fillna(b.block.str.lower().str.strip().map(pt.extraction_irr))
        b["bkey"] = (b.state.astype(str) + "|" + b.district.astype(str) + "|" + b.block.astype(str)).str.lower()
        vols[y] = b.groupby("bkey").agwd_irr.first()
        if y == GEOM_YEAR:
            geom = pd.read_csv(I / f"mws_gwra_blocks_{y}.csv.gz", dtype={"uid": str}).merge(
                b[["block_idx", "bkey", "block_area_ha"]], on="block_idx")
    vol = pd.DataFrame(vols)  # bkey x assessment year, ham
    return geom, vol


def main():
    bw = pd.read_csv(P / "blue_water_pilots_mws.csv.gz", dtype={"uid": str})
    bw = bw.drop_duplicates(["uid", "wyear", "season"])  # an MWS that straddles tehsils is listed under each of them (found 27 Dec 2026): one row per MWS and date
    bw["et_gw_mm"] = bw.shallow_mm + bw.deep_mm
    et = bw.pivot_table(index=["uid", "wyear"], columns="season", values="et_gw_mm", aggfunc="sum").fillna(0)
    et["annual"] = et.sum(axis=1)
    tehsil_of = bw.drop_duplicates("uid").set_index("uid").tehsil

    mi = pd.read_csv(P / "mi6_mws_season_energy_pilots.csv", dtype={"uid": str}).groupby("uid").sum(
        numeric_only=True)
    e_all = mi[[c for c in mi.columns if c.startswith("e_")]].sum(axis=1, min_count=1)
    mi_area = mi.area_intersect_ha
    d_mi = (e_all / mi_area).rename("e_per_ha")

    geom, vol = block_volumes()
    rows = []
    for wy in WYEARS:
        m = geom.copy()
        m["wyear"] = wy
        # nearest assessment year (assessment Y describes water year Y-1) that has a value for this block
        order = sorted(ASSESS, key=lambda a: (abs((a - 1) - wy), -a))
        m["cgwb_year_used"] = np.nan
        m["agwd_irr"] = np.nan
        for ay in order:
            need = m.agwd_irr.isna()
            v = m.loc[need, "bkey"].map(vol[ay])
            m.loc[need, "agwd_irr"] = v
            m.loc[need & v.notna(), "cgwb_year_used"] = ay
        rows.append(m)
    ov = pd.concat(rows)
    ov = ov.join(et["annual"].rename("et_annual"), on=["uid", "wyear"])
    ov = ov.join(d_mi, on="uid")

    # ET scaling of block volume when the water year has no assessment of its own
    ov["scaled_by_et"] = ov.wyear != ov.cgwb_year_used - 1
    blk_et = (ov.et_annual * ov.intersect_ha).groupby([ov.bkey, ov.wyear]).sum()
    ref_wy = (ov.cgwb_year_used - 1).astype("Int64")
    ref_et = pd.Series(blk_et.reindex(list(zip(ov.bkey, ref_wy))).values, index=ov.index)
    own_et = pd.Series(blk_et.reindex(list(zip(ov.bkey, ov.wyear))).values, index=ov.index)
    ratio = (own_et / ref_et.replace(0, np.nan)).clip(0.5, 2.0).fillna(1.0)
    ov["vol_ham"] = ov.agwd_irr * np.where(ov.scaled_by_et, ratio, 1.0)

    # demand index within block: mean of ET and MI indices, each with area-weighted block mean 1
    def scaled(col):
        a = ov.intersect_ha * ov[col]
        mean = a.groupby([ov.bkey, ov.wyear]).transform("sum") / ov.intersect_ha.where(ov[col].notna()).groupby(
            [ov.bkey, ov.wyear]).transform("sum")
        return ov[col] / mean.replace(0, np.nan)
    ov["d_et"], ov["d_mi"] = scaled("et_annual"), scaled("e_per_ha")
    ov["d"] = ov[["d_et", "d_mi"]].mean(axis=1).fillna(1.0)
    seen = ov.intersect_ha.groupby([ov.bkey, ov.wyear]).transform("sum")
    unseen = (ov.block_area_ha - seen).clip(lower=0)  # block area outside the pilot MWS, index 1 assumed
    wsum = (ov.intersect_ha * ov.d).groupby([ov.bkey, ov.wyear]).transform("sum") + unseen
    ov["vol_mws_ham"] = ov.vol_ham * ov.intersect_ha * ov.d / wsum

    ov["vol_unseen_ham"] = ov.vol_ham * unseen / wsum
    cons = ov.groupby(["bkey", "wyear"]).agg(v=("vol_ham", "first"), s=("vol_mws_ham", "sum"), u=("vol_unseen_ham", "first"))
    print("volume conserved within blocks (pilot MWS + rest of block): max |sum/V - 1| = %.2e over %d block-years; "
          "block-years with no CGWB value: %d" % (((cons.s + cons.u) / cons.v - 1).abs().max(), cons.v.notna().sum(),
                                                  cons.v.isna().sum()))
    print("rank agreement of the two demand indices (MWS, 2023): Spearman %.2f" % ov[ov.wyear == 2023][
        ["d_et", "d_mi"]].corr(method="spearman").iloc[0, 1])

    mw = ov.groupby(["uid", "wyear"]).agg(vol_ham=("vol_mws_ham", "sum"), d_et=("d_et", "mean"),
                                         d_mi=("d_mi", "mean"), d=("d", "mean"),
                                         cgwb_year_used=("cgwb_year_used", "first"),
                                         scaled_by_et=("scaled_by_et", "first"))
    mws_area = ov.drop_duplicates("uid").set_index("uid").mws_area_ha
    mw["gw_mm"] = mw.vol_ham / mw.index.get_level_values("uid").map(mws_area) * 1000
    mw = mw.reset_index()

    # seasons
    kh = mi[[f"e_{t}_kharif" for t in TYPES]].sum(axis=1) + mi[[f"e_{t}_perennial" for t in TYPES]].sum(axis=1) / 3
    kshare = (kh / e_all).rename("kshare")
    teh_k = kshare.groupby(kshare.index.map(tehsil_of)).median()
    mw["kshare"] = mw.uid.map(kshare)
    mw["kshare"] = mw.kshare.fillna(mw.uid.map(tehsil_of).map(teh_k))
    # a tehsil with no MI energy at all (Jalandhar-1: no CoRE village carries a census code) takes the median
    # kharif share of the pilot tehsils on the same aquifer type (alluvial or hard rock)
    aqc = pd.read_csv(ROOT / "data" / "raw" / "core_stack" / "static" / "aquifer_vector.csv",
                      dtype={"uid": str}).drop_duplicates("uid").set_index("uid").aquifer_class
    is_al = aqc.str.contains("lluv", na=False)
    teh_al = is_al.groupby(is_al.index.map(tehsil_of)).mean() >= 0.5
    grp_k = teh_k.groupby(teh_k.index.map(teh_al)).median()
    miss = mw.kshare.isna()
    if miss.any():
        mw.loc[miss, "kshare"] = mw.loc[miss, "uid"].map(tehsil_of).map(teh_al).map(grp_k)
        mw["kshare"] = mw.kshare.fillna(teh_k.median())
        print("kharif share from the aquifer-type median for:",
              sorted(mw.loc[miss, "uid"].map(tehsil_of).dropna().unique()), grp_k.round(2).to_dict(),
              "; MWS with no tehsil:", mw.loc[miss, "uid"].map(tehsil_of).isna().sum())
    rz = et[["rabi", "zaid"]].reset_index()
    mw = mw.merge(rz, on=["uid", "wyear"], how="left")
    rz_tot = (mw.rabi + mw.zaid).replace(0, np.nan)
    mw["rabi_frac"] = (mw.rabi / rz_tot).fillna(0.6)  # 0.6 only where ET shows no rabi/zaid irrigation
    seas = {"kharif": mw.kshare, "rabi": (1 - mw.kshare) * mw.rabi_frac, "zaid": (1 - mw.kshare) * (1 - mw.rabi_frac)}

    # stores
    aq = pd.read_csv(ROOT / "data" / "raw" / "core_stack" / "static" / "aquifer_vector.csv",
                     dtype={"uid": str}).drop_duplicates("uid").set_index("uid")
    alluv = aq.aquifer_class.str.contains("lluv", na=False)
    ipu_season = {"kharif": ["kharif"], "rabi": ["rabi"], "zaid": ["other", "perennial"]}
    out = []
    for sn, share in seas.items():
        ip = {t: mi[[f"ipu_{t}_{s}_ha" for s in ipu_season[sn]]].sum(axis=1, min_count=1) for t in TYPES}
        al = alluv.reindex(mi.index).fillna(False)
        shallow = ip["dgw"].fillna(0) + np.where(al, ip["stw"].fillna(0), 0)
        deep = ip["mtw"].fillna(0) + ip["dtw"].fillna(0) + np.where(al, 0, ip["stw"].fillna(0))
        fs = (shallow / (shallow + deep).replace(0, np.nan)).rename("fs")
        teh_fs = fs.groupby(fs.index.map(tehsil_of)).median()
        f = mw.uid.map(fs).fillna(mw.uid.map(tehsil_of).map(teh_fs)).fillna(0.5)
        r = mw[["uid", "wyear", "d_et", "d_mi", "d", "cgwb_year_used", "scaled_by_et"]].copy()
        r["season"] = sn
        r["gw_mm"] = mw.gw_mm * share
        # alluvium: one unconfined store (agreed 2026-12-19); all withdrawal goes to it, reported as shallow
        one = mw.uid.map(alluv).fillna(False).astype(bool).values
        f = np.where(one, 1.0, f)
        r["n_stores"] = np.where(one, 1, 2)
        r["shallow_mm"], r["deep_mm"] = r.gw_mm * f, r.gw_mm * (1 - f)
        out.append(r)
    res = pd.concat(out).sort_values(["uid", "wyear", "season"])
    res.round(3).to_csv(P / "gw_withdrawals_pilots.csv.gz", index=False)

    res["tehsil"] = res.uid.map(tehsil_of)
    a = res.groupby(["tehsil", "uid", "wyear", "season"])[["gw_mm", "shallow_mm", "deep_mm"]].sum()
    t = a.groupby(["tehsil", "uid", "season"]).median().groupby(["tehsil", "season"]).median().unstack("season")
    t.columns = [f"{x}_{s}" for x, s in t.columns]
    ann = a.groupby(["tehsil", "uid", "wyear"]).gw_mm.sum()
    t["gw_annual_mm"] = ann.groupby(["tehsil", "uid"]).median().groupby("tehsil").median()
    yrs = ann.groupby(["tehsil", "wyear"]).median().unstack("wyear")
    t["annual_min_max_mm"] = yrs.min(axis=1).round(0).astype(int).astype(str) + "-" + yrs.max(axis=1).round(0).astype(
        int).astype(str)
    t.round(1).to_csv(P / "gw_withdrawals_pilots_tehsil.csv")
    pd.set_option("display.width", 250)
    cols = ["gw_annual_mm", "annual_min_max_mm", "gw_mm_kharif", "gw_mm_rabi", "gw_mm_zaid",
            "shallow_mm_rabi", "deep_mm_rabi"]
    print(t[cols].round(1).sort_values("gw_annual_mm").to_string())


if __name__ == "__main__":
    main()
