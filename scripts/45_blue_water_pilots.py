"""Irrigation (blue) water use per micro-watershed (MWS) and season, split by water source and aquifer store.

Where this fits (docs/PROCESS_FLOW.md, strategy steps S2-S3): the two-store groundwater balance needs, for
every MWS and season, how much water was taken out of the shallow store (dug wells) and the deep store
(tube/bore wells), and how much came from surface water instead. This script makes that withdrawal series
for the pilot MWS from three things:
  1. MOD16 AET downscaled to 30 m (act4d NFS rasters), mean per MWS, LULC v4 class and month
     (data/interim/act4d_et_pilots.csv.gz, from scripts/09c_extract_act4d_pilots.py);
  2. the MI Census 2017-18 irrigated area (IPU) by scheme type, rabi, mapped to MWS
     (data/processed/mi6_mws_pilots.csv, from scripts/43_mi6_to_core_villages.py);
  3. the aquifer class of each MWS from SEFT v2-reconciled (computed/<state>/<district>/mws.parquet).

Method
  Calibration (draft ET paper, Algorithm 1, crop rule, significant terms only), made season-aware as agreed:
      ET_cal = ET + x * (0.65 - 0.47 cos(theta)),  theta = 2*pi*calendar_month/12,
      x = 1 in the seasons the class carries a crop, 0 otherwise:
        single kharif: kharif; single non-kharif: rabi; double: kharif + rabi; triple/perennial: all year.
      Seasons on the water year (July-June): kharif Jul-Oct, rabi Nov-Feb, zaid Mar-Jun.
      Tree pixels are not calibrated here (they carry no irrigation); the tree rules are in
      config/et_calibration_rules.csv for later.
  Blue water per class = calibrated ET of the class minus calibrated ET of single-kharif pixels of the same
      MWS, year and month (the local rain-fed reference), summed over the season, floored at 0.
      Single non-kharif pixels are treated as rain-fed (no excess found in rabi).
      Triple/perennial (incl. sugarcane) is irrigated in every season.
  MWS blue water (mm over the MWS) = sum over double and triple classes of class share x class blue water.
  Source split: shares of MI Census rabi IPU by scheme type within the MWS (tehsil shares where the MWS has
      no matched MI area). Surface = surface flow + surface lift + canal; canal = max(GIA rabi - MI rabi IPU, 0)
      only in states whose village schedules passed the QA (config list USABLE), else canal is not estimated.
  Stores: dug wells -> shallow; medium and deep tube wells -> deep; shallow tube wells -> shallow where the
      MWS aquifer is alluvial (one unconfined aquifer), deep otherwise (they then tap fractures below the
      weathered zone). The same rabi shares are used in all seasons (the MI Census gives no zaid split).
  Check: tehsil groundwater blue water (all seasons) against CGWB GWRA irrigation extraction per ha of the
      matching assessment unit (gross draft, ham -> mm), 2023-2025.

Outputs: data/processed/blue_water_pilots_mws.csv.gz (uid, wyear, season, blue_mm, sw/shallow/deep mm),
         data/processed/blue_water_pilots_tehsil.csv (medians, CGWB comparison)
Usage: python scripts/45_blue_water_pilots.py [repo_root] [seft_v2_reconciled_dir]
"""
import settings  # .env: paths to the NFS mount, key files, SEFT
import glob
import json
import os
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parents[1]
SEFT = Path(sys.argv[2]) if len(sys.argv) > 2 else Path(settings.SEFT_DIR)
I, P = ROOT / "data" / "interim", ROOT / "data" / "processed"
DAYS = np.array([31, 31, 30, 31, 30, 31, 31, 28, 31, 30, 31, 30])  # July .. June
# Triple-cropped pixels in rabi (2026-12-20). The wells could not tell "triple = kharif + rabi + zaid" (A) from
# "triple = kharif + zaid" (B) apart, and LULC triple area is far above DES summer area, so triple is mostly
# perennial cover. TRIPLE_RABI (environment): "1" = A, "0" = B, "district" (default) = a blend: the share of a
# district's triple area that is counted as cropped and irrigated in rabi is
#   f = DES area of perennial crops (Whole Year season, plus sugarcane in any season) / LULC triple area, capped at 1
# (median over 2017-2022; districts without DES perennial crops get f = 0). "cane": the sugarcane map's share of the
# MWS's triple pixels plus the district share of other perennial crops (see triple_rabi_share).
TRIPLE_RABI = os.environ.get("TRIPLE_RABI", "district")
CROPS = {"single_kharif": {"kharif"}, "single_nonkharif": {"rabi"},
         "double": {"kharif", "rabi"}, "triple": {"kharif", "rabi", "zaid"}}
DES_NAME = {"Amaravati": "amravati", "Bolangir (Balangir)": "balangir", "Kalaburagi": "gulbarga",
            "Bara banki": "barabanki"}


def triple_rabi_share(pil):
    """per-MWS share f of triple area counted in rabi"""
    if TRIPLE_RABI in ("1", "0"):
        return pd.Series(float(TRIPLE_RABI), index=pil.uid)
    des = pd.read_csv(P / "des_crop_apy.csv.gz")
    cane = des.crop.str.lower().str.startswith("sugarcane")
    if TRIPLE_RABI == "cane":
        # 2026-12-20: sugarcane from the 10 m map (Di Tommaso et al. 2024, band 2, script 09k) as the share of each
        # MWS's triple pixels that are cane; other perennial crops (DES Whole Year, not cane) by district as before
        des = des[~cane]
        cane = des.crop.str.lower().str.startswith("sugarcane")
    per = des[(des.season == "Whole Year") | cane]
    per = per[per.year_start.between(2017, 2022)].groupby(
        [per.state.str.lower(), per.district.str.lower(), "year_start"]).area_ha.sum()
    lu = pd.concat([pd.read_csv(f, dtype={"uid": str}) for f in
                    [ROOT / "data/raw/core_stack/district_lulc/lulc_vector.csv",
                     ROOT / "data/raw/core_stack/district_lulc/lulc_vector_batch.csv"] if f.exists()])
    home = lu.groupby(["uid", "district"]).size().reset_index().sort_values(0, ascending=False).drop_duplicates("uid")
    lu = lu.merge(home[["uid", "district"]], on=["uid", "district"]).drop_duplicates(["uid", "year"])
    tri = lu[lu.year.between(2017, 2022)].groupby(["state", "district", "year"]).triply_cropped_area.sum()
    f = {}
    for (st, di), g in tri.groupby(level=[0, 1]):
        dn = DES_NAME.get(di, di.lower())
        r = [per.get((st.lower(), dn, y), 0.0) / t for (_, _, y), t in g.items() if t > 0]
        f[di] = float(np.clip(np.median(r), 0, 1)) if r else 0.0
    print("share of triple area counted in rabi, by district:", {k: round(v, 2) for k, v in sorted(f.items())})
    out = pd.Series(pil.district.map(f).fillna(1.0).values, index=pil.uid)
    if TRIPLE_RABI == "cane":
        sc = pd.read_csv(I / "sugarcane_mws_pilots.csv", dtype={"uid": str})
        fc = sc[sc.band == 2].set_index("uid").f_cane_triple.reindex(out.index).fillna(0.0)
        out = pd.Series(pil.district.map(f).fillna(0.0).values, index=pil.uid)
        out = (out + fc).clip(0, 1)
        print("triple share in rabi with the cane map: median %.2f, MWS with cane on > half of triple pixels: %d"
              % (out.median(), int((fc > 0.5).sum())))
    return out
USABLE = {"Arunachal Pradesh", "Chhattisgarh", "Himachal Pradesh", "Haryana", "Jammu and Kashmir", "Kerala",
          "Meghalaya", "Madhya Pradesh", "Odisha", "Punjab", "Rajasthan", "Sikkim", "Uttarakhand"}
# CGWB assessment unit for each pilot tehsil; None where no unit of that name was found
CGWB_UNIT = {"Visnagar": "visnagar", "Pehowa": "pehowa", "Godda": "godda", "Challakere": "challakere",
             "Mulbagal": "mulabagilu", "Gaurihar": "gaurihar", "Warud": "warud", "Baramati": "baramati",
             "Daund": "daund", "Balangir": "balangir", "Mandalgarh": "mandalgarh", "Baghpat": "baghpat",
             "Karwi": "karwi"}


def season(month_idx):
    return np.select([month_idx <= 4, month_idx <= 8], ["kharif", "rabi"], "zaid")


# Orchards and plantations (LULC v4 class 13): calibrated with the fallback agroforestry rule in every month
# (x = 1, canopy all year; agreed 2026-12-19 that orchards are treated as trees). Irrigation is counted only
# in the dry seasons (rabi, zaid), as their ET above single-kharif pixels; their kharif ET is taken as rain-fed.
ORCHARD_BLUE_SEASONS = {"rabi", "zaid"}
CALIBRATE = True  # False gives the uncalibrated variant, for comparison


def blue_by_class(e, calibrate=None, ftri=None):
    calibrate = CALIBRATE if calibrate is None else calibrate
    e = e[e["var"] == "AET"].copy()
    e["season"] = season(e.month)
    cal_month = ((e.month + 5) % 12) + 1
    off = 0.65 - 0.47 * np.cos(2 * np.pi * cal_month / 12)
    x = np.array([1.0 if (l == "orchards" or (l in CROPS and s in CROPS[l])) else 0.0
                  for l, s in zip(e.lulc, e.season)])
    fr = e.uid.map(ftri).fillna(1.0).values if ftri is not None else np.ones(len(e))
    tr = ((e.lulc == "triple") & (e.season == "rabi")).values
    x = np.where(tr, x * fr, x)
    e["mm"] = (e.mm_day + (x * off if calibrate else 0)) * DAYS[e.month - 1]
    classes = list(CROPS) + ["orchards"]
    v = e[e.lulc.isin(classes)].groupby(["uid", "wyear", "season", "lulc"]).mm.sum().unstack("lulc")
    if "orchards" not in v:
        v["orchards"] = np.nan
    b = pd.DataFrame({c: (v[c] - v["single_kharif"]).clip(lower=0) for c in ["double", "triple", "orchards"]})
    dry = b.index.get_level_values("season").isin(list(ORCHARD_BLUE_SEASONS))
    b.loc[~dry, "orchards"] = 0.0
    if ftri is not None:
        rabi = b.index.get_level_values("season") == "rabi"
        b.loc[rabi, "triple"] = b.loc[rabi, "triple"] * b.index[rabi].get_level_values("uid").map(ftri).fillna(1.0).values
    px = e[e.month == 1].drop_duplicates(["uid", "wyear", "lulc"]).pivot_table(
        index=["uid", "wyear"], columns="lulc", values="n_px").fillna(0)
    for c in ["double", "triple", "orchards"]:
        if c not in px:
            px[c] = 0.0
    f = px[["double", "triple", "orchards"]].div(px["all"], axis=0).rename(columns=lambda c: "f_" + c)
    b = b.reset_index().merge(f.reset_index(), on=["uid", "wyear"])
    b["blue_orchard_mm"] = b.orchards.fillna(0) * b.f_orchards
    b["blue_mm"] = b.double.fillna(0) * b.f_double + b.triple.fillna(0) * b.f_triple + b.blue_orchard_mm
    return b


def aquifer(uids):
    rows = []
    for fp in glob.glob(str(SEFT / "data" / "computed" / "*" / "*" / "mws.parquet")):
        d = pd.read_parquet(fp, columns=["uid", "record"])
        d = d[d.uid.astype(str).isin(uids)]
        for u, r in zip(d.uid.astype(str), d.record):
            j = json.loads(r).get("ind", {})
            rows.append((u, j.get("aquifer_class"), j.get("aquifer_alluvium_pct")))
    a = pd.DataFrame(rows, columns=["uid", "aquifer_class", "alluvium_pct"])
    # a MWS can sit in two district files; keep the record that has a class
    a = a.sort_values("aquifer_class", na_position="last").drop_duplicates("uid")
    a = a[a.aquifer_class.notna()]
    a["aquifer_source"] = "seft"
    # preferred: the CoRE API layer fetched by scripts/08b_fetch_static_layers.py
    api = ROOT / "data" / "raw" / "core_stack" / "static" / "aquifer_vector.csv"
    if api.exists():
        b = pd.read_csv(api, dtype={"uid": str}).drop_duplicates("uid")  # a MWS can be listed in two tehsils
        b = b.rename(columns={"pct_alluvium": "alluvium_pct"})[["uid", "aquifer_class", "alluvium_pct"]]
        b["aquifer_source"] = "core_api"
        a = pd.concat([b, a[~a.uid.isin(b.uid)]])
    a["alluvial"] = a.aquifer_class.fillna("").str.contains("lluv") | (a.alluvium_pct.fillna(0) >= 50)
    return a


# Where SEFT has no aquifer class for a MWS: states of the Indo-Gangetic and north Gujarat alluvium are
# taken as alluvial (a coarse default, flagged in the output; replace with the CGWB aquifer layer at scale).
ALLUVIAL_STATES = {"Haryana", "Punjab", "Uttar Pradesh", "Bihar", "West Bengal", "Gujarat"}


def source_shares(mp, aq):
    mp = mp.rename(columns={"mws_uid": "uid"}).copy()
    mp["uid"] = mp.uid.astype(str)
    g = mp.groupby(["state", "tehsil", "uid"])[["ipu_dgw_rabi_ha", "ipu_stw_rabi_ha", "ipu_mtw_rabi_ha",
                                                "ipu_dtw_rabi_ha", "ipu_sf_rabi_ha", "ipu_sl_rabi_ha",
                                                "gia_rabi_ha"]].sum().reset_index()
    mi = g[[c for c in g.columns if c.startswith("ipu_")]].sum(axis=1)
    g["canal"] = np.where(g.state.isin(USABLE), (g.gia_rabi_ha - mi).clip(lower=0), 0.0)
    g = g.merge(aq[["uid", "alluvial", "aquifer_source"]], on="uid", how="left")
    miss = g.alluvial.isna()
    g.loc[miss, "alluvial"] = g.loc[miss, "state"].isin(ALLUVIAL_STATES)
    g.loc[miss, "aquifer_source"] = "state_default"
    g["shallow"] = g.ipu_dgw_rabi_ha + np.where(g.alluvial.fillna(False), g.ipu_stw_rabi_ha, 0)
    g["deep"] = g.ipu_mtw_rabi_ha + g.ipu_dtw_rabi_ha + np.where(g.alluvial.fillna(False), 0, g.ipu_stw_rabi_ha)
    g["sw"] = g.ipu_sf_rabi_ha + g.ipu_sl_rabi_ha + g.canal
    tot = g[["shallow", "deep", "sw"]].sum(axis=1)
    sh = g[["shallow", "deep", "sw"]].div(tot.where(tot > 0), axis=0)
    teh = g.groupby("tehsil")[["shallow", "deep", "sw"]].sum()
    teh = teh.div(teh.sum(axis=1), axis=0)
    sh = sh.fillna(pd.DataFrame(teh.loc[g.tehsil].values, columns=teh.columns, index=g.index))
    return pd.concat([g[["state", "tehsil", "uid", "alluvial", "aquifer_source"]], sh.add_prefix("s_")], axis=1)


ST_CODE = {"punjab": "PJ", "kerala": "KL", "bihar": "BH", "chhattisgarh": "CG", "uttar pradesh": "UP",
           "karnataka": "KR", "andhra pradesh": "AP", "rajasthan": "RJ", "maharashtra": "MH"}


def district_shares(state, district, alluvial):
    """Rabi source shares for a whole census district: used when no CoRE village of the tehsil carries a census
    code (Jalandhar-1: CoRE villages have vill_id 0), so no village could be matched to the MI Census."""
    u = pd.read_csv(P / "mi6_village_irrigation.csv.gz", low_memory=False)
    u = u[(u.in_schedule == 1) & (u.st == ST_CODE.get(state.lower())) &
          (u.district.astype(str).str.upper() == district.upper())]
    if u.empty:
        return None
    c = u[["ipu_dgw_rabi_ha", "ipu_stw_rabi_ha", "ipu_mtw_rabi_ha", "ipu_dtw_rabi_ha", "ipu_sf_rabi_ha",
           "ipu_sl_rabi_ha", "gia_rabi_ha"]].sum()
    mi = c[[k for k in c.index if k.startswith("ipu_")]].sum()
    canal = max(c.gia_rabi_ha - mi, 0) if state in USABLE else 0.0
    sh = c.ipu_dgw_rabi_ha + (c.ipu_stw_rabi_ha if alluvial else 0)
    dp = c.ipu_mtw_rabi_ha + c.ipu_dtw_rabi_ha + (0 if alluvial else c.ipu_stw_rabi_ha)
    sw = c.ipu_sf_rabi_ha + c.ipu_sl_rabi_ha + canal
    t = sh + dp + sw
    return {"s_shallow": sh / t, "s_deep": dp / t, "s_sw": sw / t} if t > 0 else None


# Kharif paddy (2026-12-20). Irrigated kharif paddy has about the ET of rain-fed kharif crops, so "ET above
# single-kharif pixels" misses it. Where the paddy maps (Zhao et al. 2026, script 09h) show rice, the kharif
# irrigation requirement is added explicitly:
#   IR = max(ET_kharif + PERC - EFF x P_kharif, 0) mm on the paddy area,
#   ET_kharif = calibrated AET of single-kharif (else any crop) pixels, July-October; P_kharif = June-October rain;
#   PERC = 300 mm puddling and percolation (my pick; field values 200-500 mm), EFF = 0.7 effective rain.
# MWS paddy share = f_paddy, interpolated linearly between the 2015 and 2024 maps. PADDY=0 switches it off.
PADDY = os.environ.get("PADDY", "1") != "0"
PERC, EFF = 300.0, 0.7


def paddy_kharif(e, pil):
    f = I / "paddy_mws_pilots.csv"
    if not (PADDY and f.exists()):
        return None
    pm = pd.read_csv(f, dtype={"uid": str}).pivot_table(index="uid", columns="paddy_year", values="f_paddy")
    e = e[(e["var"] == "AET") & (e.month <= 4) & e.lulc.isin(["single_kharif", "crop_any"])].copy()
    cal_month = ((e.month + 5) % 12) + 1
    e["mm"] = (e.mm_day + 0.65 - 0.47 * np.cos(2 * np.pi * cal_month / 12)) * DAYS[e.month - 1]
    et = e.groupby(["uid", "wyear", "lulc"]).mm.sum().unstack("lulc")
    et_k = et.get("single_kharif", pd.Series(np.nan, index=et.index)).fillna(et.get("crop_any"))
    fo = pd.read_csv(I / "mws_fortnight_pilots.csv.gz", usecols=["uid", "date", "precip_mm"], dtype={"uid": str})
    fo["date"] = pd.to_datetime(fo.date)
    fo = fo[fo.date.dt.month.between(6, 10)]
    pk = fo.groupby(["uid", fo.date.dt.year.rename("wyear")]).precip_mm.sum()
    d = et_k.rename("et_k").to_frame().join(pk.rename("p_k"), how="left").reset_index()
    d["ir_mm"] = (d.et_k + PERC - EFF * d.p_k.fillna(0)).clip(lower=0)
    f15, f24 = d.uid.map(pm.get(2015)), d.uid.map(pm.get(2024))
    w = ((d.wyear - 2015) / 9).clip(0, 1)
    d["f_paddy"] = (f15 * (1 - w) + f24 * w).fillna(f15).fillna(f24).fillna(0)
    d["paddy_mm"] = d.f_paddy * d.ir_mm
    print("kharif paddy requirement (median over MWS-years where paddy share > 0.1): IR %.0f mm on paddy, "
          "%.0f mm over the MWS" % (d[d.f_paddy > 0.1].ir_mm.median(), d[d.f_paddy > 0.1].paddy_mm.median()))
    return d[["uid", "wyear", "f_paddy", "ir_mm", "paddy_mm"]]


def main():
    pil = pd.read_csv(I / "mws_fortnight_pilots.csv.gz", usecols=["uid", "state", "district", "tehsil", "area_ha"],
                      dtype={"uid": str}).drop_duplicates("uid")
    ftri = triple_rabi_share(pil)
    et_raw = pd.read_csv(I / "act4d_et_pilots.csv.gz", dtype={"uid": str})
    b = blue_by_class(et_raw, ftri=ftri)
    pk = paddy_kharif(et_raw, pil)
    b["blue_paddy_mm"] = 0.0
    if pk is not None:
        b = b.merge(pk[["uid", "wyear", "paddy_mm", "f_paddy"]], on=["uid", "wyear"], how="left")
        kh = b.season == "kharif"
        b.loc[kh, "blue_paddy_mm"] = b.loc[kh, "paddy_mm"].fillna(0)
        b["blue_mm"] = b.blue_mm + b.blue_paddy_mm
        b = b.drop(columns=["paddy_mm"])
    else:
        b["f_paddy"] = np.nan
    aq = aquifer(set(pil.uid))
    sh = source_shares(pd.read_csv(P / "mi6_mws_pilots.csv"), aq)
    # MWS with no matched MI Census village: tehsil shares, and aquifer from the aquifer table
    full = pil[["uid", "state", "tehsil"]].merge(sh.drop(columns=["state", "tehsil"]), on="uid", how="left")
    teh = sh.groupby("tehsil")[["s_shallow", "s_deep", "s_sw"]].mean()
    nomi = full.s_deep.isna()
    for c in ["s_shallow", "s_deep", "s_sw"]:
        full.loc[nomi, c] = full.loc[nomi, "tehsil"].map(teh[c])
    full["mi_shares"] = np.where(nomi, "tehsil_mean", "mws")
    # tehsils with no matched census village at all: census district shares
    left = full.s_deep.isna()
    if left.any():
        dmap = pil.drop_duplicates("tehsil").set_index("tehsil").district
        for te in full.loc[left, "tehsil"].unique():
            rows = left & (full.tehsil == te)
            st = full.loc[rows, "state"].iloc[0]
            alluv = bool(aq.set_index("uid").alluvial.reindex(full.loc[rows, "uid"]).fillna(
                st in ALLUVIAL_STATES).mean() >= 0.5)
            d = district_shares(st, dmap[te], alluv)
            if d:
                for c, v in d.items():
                    full.loc[rows, c] = v
                full.loc[rows, "mi_shares"] = "district"
                print(f"{te}: no matched census village; census district {dmap[te]} shares used "
                      + ", ".join(f"{k}={v:.2f}" for k, v in d.items()))
    a2 = aq.set_index("uid")
    full.loc[nomi, "alluvial"] = full.loc[nomi, "uid"].map(a2.alluvial)
    full.loc[nomi, "aquifer_source"] = full.loc[nomi, "uid"].map(a2.aquifer_source)
    miss = full.alluvial.isna()
    full.loc[miss, "alluvial"] = full.loc[miss, "state"].isin(ALLUVIAL_STATES)
    full.loc[miss, "aquifer_source"] = "state_default"
    # an MWS that straddles tehsils is listed under each of them (found 27 Dec 2026): one row per MWS and date here too: the source shares of the tehsil the MWS is filed under are kept
    sh = full.merge(pil[["uid", "tehsil"]].rename(columns={"tehsil": "_t0"}), on="uid", how="left")
    sh = sh.assign(_own=(sh.tehsil == sh._t0)).sort_values("_own", ascending=False).drop_duplicates("uid") \
        .drop(columns=["_t0", "_own"])
    b = b.merge(sh.drop(columns=["state", "tehsil"]), on="uid", how="left").merge(pil[["uid", "tehsil"]], on="uid")
    for s in ["shallow", "deep", "sw"]:
        b[f"{s}_mm"] = b.blue_mm * b[f"s_{s}"]
    keep = ["uid", "tehsil", "wyear", "season", "f_double", "f_triple", "f_orchards", "double", "triple", "orchards",
            "blue_orchard_mm", "blue_paddy_mm", "f_paddy", "blue_mm",
            "alluvial", "aquifer_source", "s_shallow", "s_deep", "s_sw", "shallow_mm", "deep_mm", "sw_mm"]
    b[keep].round(3).to_csv(P / "blue_water_pilots_mws.csv.gz", index=False)

    # tehsil summary: median over MWS of the median over years, by season
    yr = b[b.wyear <= 2024]
    t = yr.groupby(["tehsil", "uid", "season"])[["blue_mm", "shallow_mm", "deep_mm", "sw_mm"]].median()
    t = t.groupby(["tehsil", "season"]).median().unstack("season")
    t.columns = [f"{a}_{s}" for a, s in t.columns]
    ann = yr.groupby(["tehsil", "uid", "wyear"])[["shallow_mm", "deep_mm"]].sum().sum(axis=1)
    t["gw_blue_annual_mm"] = ann.groupby(["tehsil", "uid"]).median().groupby("tehsil").median()
    t["aquifer_alluvial_share"] = sh.groupby("tehsil").alluvial.mean()
    t["aquifer_defaulted_share"] = (sh.aquifer_source == "state_default").groupby(sh.tehsil).mean()

    # CGWB irrigation extraction spread onto MWS by block polygons (scripts/46), 2022-2024 median, mm
    cgm = pd.read_csv(P / "cgwb_mws_pilots.csv.gz", dtype={"uid": str})
    cgm = cgm[cgm.year.between(2022, 2024)].groupby("uid").irr_mm.median()
    t["cgwb_irr_extraction_mm"] = cgm.rename_axis("uid").reset_index().merge(pil[["uid", "tehsil"]]).groupby(
        "tehsil").irr_mm.median()
    t["orchard_blue_annual_mm"] = yr.groupby(["tehsil", "uid", "wyear"]).blue_orchard_mm.sum().groupby(
        ["tehsil", "uid"]).median().groupby("tehsil").median()
    t["ratio_gw_blue_to_cgwb"] = t.gw_blue_annual_mm / t.cgwb_irr_extraction_mm
    t.round(3).to_csv(P / "blue_water_pilots_tehsil.csv")
    pd.set_option("display.width", 250)
    print(t[["blue_mm_kharif", "blue_mm_rabi", "blue_mm_zaid", "shallow_mm_rabi", "deep_mm_rabi", "sw_mm_rabi",
             "orchard_blue_annual_mm", "gw_blue_annual_mm", "cgwb_irr_extraction_mm", "ratio_gw_blue_to_cgwb",
             "aquifer_alluvial_share", "aquifer_defaulted_share"]].round(2).sort_values("ratio_gw_blue_to_cgwb").to_string())
    print("aquifer found for %d of %d pilot MWS; MWS with no MI-based shares: %d" % (
        aq.uid.nunique(), pil.uid.nunique(), b.drop_duplicates("uid").s_deep.isna().sum()))


if __name__ == "__main__":
    main()
