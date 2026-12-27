"""Water balance, step 3: evapotranspiration by land cover, and which store each part comes from.

Why (docs/WATER_BALANCE.md): plants are the largest use of water in a rural MWS, and different covers draw on
different stores. Crops use rain held in the soil and, where irrigated, water from wells, tanks and canals. Trees
use soil water and, once the soil is dry and the water table is within reach, shallow groundwater. Shrubs and other
cover use soil water only. A monthly soil bucket per cover decides how much of each cover's ET the soil can supply.
What it cannot supply, and no other store can either, is a closure gap: the ET data, the rain and runoff data, or
the soil capacity are inconsistent there.

Method, per MWS and month (MOD16 water year starts in July; months mapped to the balance seasons K = Jun-Oct,
R = Nov-Feb, Z = Mar-May):
  ET by cover    MOD16 AET (CoRE 30 m, act4d_et_pilots) by class x class share of pixels; crops = single kharif,
                 single non-kharif, double, triple; orchards; trees; other (shrubs, barren, built-up, water).
                 Crops and orchards get the CoRE seasonal calibration offset in their crop months (as in 45),
                 trees in every month.
  Soil input     infiltration minus rain recharge: P - runoff (CoRE fortnightly) - rain recharge (the joint model,
                 spread over the season's months in proportion to P - runoff).
  Irrigation     ET-based blue water by source (45), given to the crop and orchard buckets.
  Bucket         capacity = available water capacity (CoRE soil_type, mm/m) x root depth (crops 1 m, orchards
                 1.5 m, trees 2 m, other 0.5 m); starts half full in June 2017; spill above capacity joins
                 drainage below the root zone (reported, not added to recharge).
  Trees          the part of tree ET that the soil cannot supply comes from the shallow aquifer when the model's
                 depth to water is within TREE_REACH_M (6 m); otherwise it is a gap.
  Open water     MOD16 gives the "other" class (which holds the water pixels) about 0.2 x PET even where water is
                 40-100% of it (checked 2026-12-20), so open-water evaporation is missing. It is added as
                 E_open = (KW x PET - AET_other) x water-spread share of the MWS in that season (LULC: kharif =
                 k + kr + krz water, rabi = kr + krz, summer = krz), KW = 1.05, PET from MOD16 ("all" class).
                 It is drawn from the surface water bodies, not the soil.
Outputs: data/processed/et_by_cover_mws.csv.gz  per MWS x water year x season, mm over the MWS:
           et_<cover>, et_soil_<cover>, crop_green, crop_blue, tree_gw, gap_<cover>, soil_spill, theta_end
Usage  : python scripts/62_et_by_cover.py [repo_root] [model_processed_dir] [ROOT_SCALE=2.5] [ET_TAG=_v2]
"""
import os
import sys
from pathlib import Path

# KEY=value arguments (ROOT_SCALE=2.5 ET_TAG=_v2) set the environment switches, for launchers that take no env prefix
for _a in [a for a in sys.argv[1:] if "=" in a and not a.startswith("/")]:
    os.environ[_a.split("=", 1)[0]] = _a.split("=", 1)[1]
    sys.argv.remove(_a)

import numpy as np
import pandas as pd

ROOT = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parents[1]
RUN = Path(sys.argv[2]) if len(sys.argv) > 2 else ROOT / "data" / "processed"
P, I = ROOT / "data" / "processed", ROOT / "data" / "interim"
ROOT_DEPTH = {"crops": 1.0, "orchards": 1.5, "trees": 2.0, "other": 0.5}
# ROOT_SCALE (environment, step 6 test): multiplies every root depth; output gets a suffix "_rs<scale>"
import os as _os
ROOT_SCALE = float(_os.environ.get("ROOT_SCALE", "1"))
ROOT_DEPTH = {k: v * ROOT_SCALE for k, v in ROOT_DEPTH.items()}
SUFFIX = "" if ROOT_SCALE == 1 else "_rs%g" % ROOT_SCALE
# ET_TAG (environment): appended to the output name, so a rebuilt table sits beside the one earlier runs used
SUFFIX += _os.environ.get("ET_TAG", "")
CROP_CLASSES = ["single_kharif", "single_nonkharif", "double", "triple"]
CROP_SEASONS = {"single_kharif": {"K"}, "single_nonkharif": {"R"}, "double": {"K", "R"}, "triple": {"K", "R", "Z"}}
TREE_REACH_M = 6.0
KW = 1.05
DAYS_IN = np.array([31, 31, 30, 31, 30, 31, 31, 28.25, 31, 30, 31, 30])  # July..June


def season_of_cal(m):
    return np.select([(m >= 6) & (m <= 10), (m >= 11) | (m <= 2)], ["K", "R"], "Z")


def monthly_et():
    e = pd.read_csv(I / "act4d_et_pilots.csv.gz", dtype={"uid": str})
    e = e[e["var"] == "AET"]
    cal = ((e.month + 5) % 12) + 1
    e["cal"] = cal
    e["cal_year"] = np.where(cal >= 7, e.wyear, e.wyear + 1)
    e["season"] = season_of_cal(cal)
    e["year"] = np.where(cal >= 6, e.cal_year, e.cal_year - 1)  # balance water year starts in June
    off = 0.65 - 0.47 * np.cos(2 * np.pi * cal / 12)
    in_season = np.array([(l in CROP_SEASONS and s in CROP_SEASONS[l]) for l, s in zip(e.lulc, e.season)])
    x = np.where(in_season | e.lulc.isin(["orchards", "trees"]).values, 1.0, 0.0)
    e["mm"] = (e.mm_day + x * off) * DAYS_IN[e.month.values - 1]
    allpx = e[e.lulc == "all"].set_index(["uid", "wyear", "month"]).n_px
    e = e[e.lulc.isin(CROP_CLASSES + ["orchards", "trees", "other"])].copy()
    e["share"] = e.n_px.values / allpx.reindex(pd.MultiIndex.from_frame(e[["uid", "wyear", "month"]])).values
    e["cover"] = np.where(e.lulc.isin(CROP_CLASSES), "crops", e.lulc)
    e["mm_mws"] = e.mm * e.share  # mm over the MWS
    m = e.groupby(["uid", "year", "season", "cal_year", "cal", "cover"]).agg(mm=("mm_mws", "sum"),
                                                                             share=("share", "sum")).reset_index()
    return m


def open_water():
    """open-water evaporation per MWS x water year x season, mm over the MWS"""
    e = pd.read_csv(I / "act4d_et_pilots.csv.gz", dtype={"uid": str})
    e = e[((e["var"] == "PET") & (e.lulc == "all")) | ((e["var"] == "AET") & (e.lulc == "other"))]
    v = e.pivot_table(index=["uid", "wyear", "month"], columns="var", values="mm_day").reset_index()
    cal = ((v.month + 5) % 12) + 1
    cal_year = np.where(cal >= 7, v.wyear, v.wyear + 1)
    v["season"] = season_of_cal(cal)
    v["year"] = np.where(cal >= 6, cal_year, cal_year - 1)
    v["excess"] = (KW * v.PET - v.AET.fillna(0)).clip(lower=0) * DAYS_IN[v.month.values - 1]
    lu = pd.concat([pd.read_csv(x, dtype={"uid": str}) for x in
                    [ROOT / "data/raw/core_stack/district_lulc/lulc_vector.csv",
                     ROOT / "data/raw/core_stack/district_lulc/lulc_vector_batch.csv"] if x.exists()])
    lu = lu.drop_duplicates(["uid", "year"])
    land = lu[[c for c in lu.columns if c.endswith("_area")]].sum(axis=1)
    wf = pd.DataFrame({"uid": lu.uid, "year": lu.year,
                       "K": (lu.k_water_area + lu.kr_water_area + lu.krz_water_area) / land,
                       "R": (lu.kr_water_area + lu.krz_water_area) / land, "Z": lu.krz_water_area / land})
    wf = wf.melt(id_vars=["uid", "year"], var_name="season", value_name="water_share").fillna(0)
    v = v.merge(wf, on=["uid", "year", "season"], how="left")
    v["e_open"] = v.excess * v.water_share.fillna(0)
    return v.groupby(["uid", "year", "season"]).agg(e_open=("e_open", "sum"),
                                                    water_share=("water_share", "mean")).reset_index()


def main():
    M = monthly_et()
    W = M.pivot_table(index=["uid", "year", "season", "cal_year", "cal"], columns="cover", values="mm",
                      fill_value=0.0)
    SH = M.pivot_table(index=["uid", "year", "season", "cal_year", "cal"], columns="cover", values="share",
                       fill_value=0.0)
    W = W.reset_index().sort_values(["uid", "cal_year", "cal"])
    SH = SH.reset_index().sort_values(["uid", "cal_year", "cal"])
    f = pd.read_csv(I / "mws_fortnight_pilots.csv.gz", dtype={"uid": str})
    f = f.drop_duplicates(["uid", "date"])  # an MWS that straddles tehsils is listed under each of them (found 27 Dec 2026): one row per MWS and date
    import rainsrc
    f = rainsrc.swap(f, I)  # RAIN=imd (rainsrc.py)
    d = pd.to_datetime(f.date)
    f["cal_year"], f["cal"] = d.dt.year, d.dt.month
    F = f.groupby(["uid", "cal_year", "cal"]).agg(P=("precip_mm", "sum"), Q=("runoff_mm", "sum")).reset_index()
    # every month of the ET record for every MWS (fix 2026-12-25): the ET table lacks whole months for many MWS
    # (July 2024 at 1,930 of 4,515 KRU MWS, July 2020, July-August 2025), and stepping only through months with ET
    # rows left their rain out of the bucket. A missing month takes that MWS's mean ET and cover shares for the same
    # calendar month over the other years.
    t0, t1 = W.cal_year.mul(12).add(W.cal).agg(["min", "max"])
    ym = np.arange(t0, t1 + 1)
    cy, cm = (ym - 1) // 12, (ym - 1) % 12 + 1
    grid = pd.DataFrame({"uid": np.repeat(W.uid.unique(), len(ym)), "cal_year": np.tile(cy, W.uid.nunique()),
                         "cal": np.tile(cm, W.uid.nunique())})
    grid["season"] = season_of_cal(grid.cal.values)
    grid["year"] = np.where(grid.cal >= 6, grid.cal_year, grid.cal_year - 1)
    filled = {}
    for name, T in (("W", W), ("SH", SH)):
        cols = [c for c in T.columns if c not in ("uid", "year", "season", "cal_year", "cal")]
        G = grid.merge(T.drop(columns=["year", "season"]), on=["uid", "cal_year", "cal"], how="left")
        miss = G[cols].isna().all(axis=1)
        clim = G.groupby(["uid", "cal"])[cols].transform("mean")
        G[cols] = G[cols].fillna(clim).fillna(0.0)
        filled[name] = int(miss.sum())
        if name == "W":
            W = G
        else:
            SH = G
    print(f"ET months missing and filled from the same month's mean: {filled['W']} MWS-months "
          f"({filled['W'] / len(grid):.1%})")
    W = W.merge(F, on=["uid", "cal_year", "cal"], how="left")
    J = pd.read_csv(RUN / "jointw_pilots_mws.csv.gz", dtype={"uid": str})[["uid", "year", "season", "recharge",
                                                                           "dtw1"]]
    W = W.merge(J.drop_duplicates(["uid", "year", "season"]), on=["uid", "year", "season"], how="left")
    wsum = W.groupby(["uid", "year", "season"]).apply(lambda g: (g.P - g.Q).clip(lower=0).sum(),
                                                       include_groups=False).rename("pq_season")
    W = W.join(wsum, on=["uid", "year", "season"])
    W["rech_m"] = W.recharge.fillna(0) * ((W.P - W.Q).clip(lower=0) / W.pq_season.where(W.pq_season > 0)).fillna(0)
    B = pd.read_csv(RUN / "blue_water_pilots_mws.csv.gz", dtype={"uid": str})
    B["season"] = B.season.map({"kharif": "K", "rabi": "R", "zaid": "Z"})
    B = B.rename(columns={"wyear": "year"})
    B["blue_crop"] = B.blue_mm - B.blue_orchard_mm
    B = B[["uid", "year", "season", "blue_crop", "blue_orchard_mm"]]
    # one row per MWS and season (fix 2026-12-25): the table has a row per tehsil where an MWS spans tehsils, and
    # merging those repeated the months, so their rain and ET ran through the bucket two to four times. Each row is
    # mm over the MWS from its tehsil's rates, so the mean is taken.
    nb = len(B)
    B = B.groupby(["uid", "year", "season"], as_index=False).mean(numeric_only=True)
    print(f"blue water: {nb} rows -> {len(B)} (one per MWS, year and season)")
    W = W.merge(B, on=["uid", "year", "season"], how="left").fillna({"blue_crop": 0, "blue_orchard_mm": 0})
    nmon = W.groupby(["uid", "year", "season"]).cal.transform("size")
    W["irr_crop"] = W.blue_crop / nmon
    W["irr_orch"] = W.blue_orchard_mm / nmon
    awc = pd.read_csv(ROOT / "data/raw/core_stack/static/soil_type.csv", dtype={"uid": str}).drop_duplicates("uid") \
        .set_index("uid").available_water_capacity_in_mm_per_m
    covers = ["crops", "orchards", "trees", "other"]
    for c in covers:
        if c not in W:
            W[c] = 0.0
    dup = W.duplicated(["uid", "cal_year", "cal"]).sum()
    if dup:
        sys.exit(f"{dup} repeated MWS-months before the bucket: check the merges")
    W = W.sort_values(["uid", "cal_year", "cal"])
    rows = []
    for uid, g in W.groupby("uid", sort=False):
        sh = SH[SH.uid == uid].set_index(["cal_year", "cal"])
        a = float(awc.get(uid, 130.0))
        theta = {c: 0.5 * a * ROOT_DEPTH[c] for c in covers}
        for r in g.itertuples(index=False):
            inp = max((r.P if r.P == r.P else 0) - (r.Q if r.Q == r.Q else 0) - r.rech_m, 0.0)  # mm over the MWS
            key = (r.cal_year, r.cal)
            out = {"uid": uid, "year": r.year, "season": r.season, "spill": 0.0, "tree_gw": 0.0}
            for c in covers:
                s_c = float(sh.loc[key, c]) if key in sh.index and c in sh.columns else 0.0
                et = getattr(r, c)
                if s_c <= 0:
                    out.update({f"et_{c}": 0.0, f"soil_{c}": 0.0, f"gap_{c}": 0.0, f"irr_{c}": 0.0})
                    continue
                # per unit area of the cover
                et_u = et / s_c
                cap = a * ROOT_DEPTH[c]
                irr_u = (r.irr_crop if c == "crops" else r.irr_orch if c == "orchards" else 0.0) / s_c
                avail = theta[c] + inp + irr_u
                use = min(et_u, avail)
                deficit = et_u - use
                th = avail - use
                spill = max(th - cap, 0.0)
                theta[c] = min(th, cap)
                gw = 0.0
                if c == "trees" and deficit > 0 and (r.dtw1 == r.dtw1) and r.dtw1 <= TREE_REACH_M:
                    gw, deficit = deficit, 0.0
                out[f"et_{c}"] = et
                out[f"soil_{c}"] = (use - min(irr_u, use)) * s_c  # soil water from rain
                out[f"irr_{c}"] = min(irr_u, use) * s_c
                out[f"gap_{c}"] = deficit * s_c
                out["spill"] += spill * s_c
                out["tree_gw"] += gw * s_c
            out["P"], out["Q"], out["rech"] = r.P, r.Q, r.rech_m
            rows.append(out)
    O = pd.DataFrame(rows).groupby(["uid", "year", "season"]).sum(numeric_only=True).reset_index()
    O["crop_green"], O["crop_blue"] = O.soil_crops, O.irr_crops
    O = O.merge(open_water(), on=["uid", "year", "season"], how="left").fillna({"e_open": 0.0})
    O.to_csv(P / f"et_by_cover_mws{SUFFIX}.csv.gz", index=False)
    yr = O.groupby(["uid", "year"]).sum(numeric_only=True).groupby("uid").mean()
    tot = yr[[f"et_{c}" for c in covers]].sum(axis=1)
    print("MWS:", O.uid.nunique(), "| median annual ET by cover (mm over MWS):",
          yr[[f"et_{c}" for c in covers]].median().round(0).to_dict(), "| total", round(tot.median()))
    print("median annual: rain", round(yr.P.median()), "runoff", round(yr.Q.median()), "rain recharge",
          round(yr.rech.median()), "| tree ET from groundwater", round(yr.tree_gw.median(), 1),
          "| gaps by cover:", yr[[f"gap_{c}" for c in covers]].median().round(1).to_dict(),
          "| open-water evaporation median / 90th pct:", round(yr.e_open.median(), 1), round(yr.e_open.quantile(0.9), 1))


if __name__ == "__main__":
    main()
