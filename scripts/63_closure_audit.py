"""Water balance, step 4: audit the data against the balance identity before any fitting.

Why (docs/WATER_BALANCE.md): before estimating unknowns, check where the known and prior terms alone already
break conservation of mass or physical limits. Those places are data gaps or wrong assumptions, and they tell
which unknowns the data can and cannot pin down.

Checks, per rural MWS (61) x water year x season, all in mm over the MWS:
  A. Soil. From 62: ET each cover wanted that the soil (plus irrigation for crops) could not supply ("gap"), and
     infiltration beyond the soil's capacity ("spill", water going below the root zone).
     A gap means ET is over-stated, or rain, runoff, recharge or irrigation is wrong. A spill larger than the
     CGWB-based recharge means recharge or runoff is under-stated.
  B. Shallow groundwater, where shallow wells exist. Storage change implied by the wells:
        dS1_obs = -(median change in depth to water of the MWS's shallow wells / well factor A) x Sy1 x 1000
     Known and prior inflows and outflows (no fitting):
        known = rain recharge + other recharge + stream seepage + return flow (CGWB-based)
                - shallow pumping (CGWB volumes, W1) - tree uptake from groundwater (62)
     The residual  r = dS1_obs - known  must equal -drainage - leakage + lateral flow. Drainage is between 0 and
     the telemetric bound (recession x Sy, 49 DIS_CAP); leakage and lateral flow are small in most MWS. So:
        r >  +LAT_MAX           inflow missing (recharge, canals, lateral) or pumping over-stated
        r <  -(DIS_MAX+LAT_MAX) pumping under-stated, Sy too high or recharge over-stated
     with LAT_MAX = 20 mm per season (my pick; lateral flows in the fitted model are a few mm).
  C. CGWB volume in MWS that the rural rule dropped: per block, the share of CGWB-based irrigation volume falling in
     dropped MWS against their share of the block's cropped area.
The well factor A and Sy1 come from the combined-setup fit (53) and GEC-2015; they are the only fitted numbers used.

Outputs: data/processed/closure_audit_mws.csv.gz, closure_audit_blocks.csv, printed summary
Usage  : python scripts/63_closure_audit.py [repo_root] [model_processed_dir]
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parents[1]
RUN = Path(sys.argv[2]) if len(sys.argv) > 2 else ROOT / "data" / "processed"
P, I = ROOT / "data" / "processed", ROOT / "data" / "interim"
SY1 = {"alluvium": 0.12, "basalt": 0.02, "granite_gneiss": 0.015, "sedimentary": 0.025, "schist_quartzite": 0.015}
FALL_M_MONTH = {"granite_gneiss": 0.185, "schist_quartzite": 0.185, "basalt": 0.48, "sedimentary": 0.16,
                "alluvium": 0.17}
DAYS = {"K": 153, "R": 120, "Z": 92}
LAT_MAX = 20.0


def main():
    S = pd.read_csv(P / "rural_mws.csv", dtype={"uid": str})
    reg = pd.read_csv(I / "mws_regions_pilots.csv", dtype={"uid": str})[["uid", "subtype"]]
    E = pd.read_csv(P / "et_by_cover_mws.csv.gz", dtype={"uid": str})
    J = pd.read_csv(RUN / "jointw_pilots_mws.csv.gz", dtype={"uid": str})
    A = E.merge(J, on=["uid", "year", "season"], how="inner").merge(reg, on="uid", how="left") \
        .merge(S[["uid", "kept", "crop", "trees", "shrubs", "built", "area_ha"]], on="uid", how="left")
    A = A[A.kept == True].copy()
    covers = ["crops", "orchards", "trees", "other"]
    A["et_total"] = A[[f"et_{c}" for c in covers]].sum(axis=1) + A.e_open
    A["soil_gap"] = A[[f"gap_{c}" for c in covers]].sum(axis=1)
    A["known_in"] = A.recharge + A.other_recharge + A.channel + A["return"]
    A["known_out"] = A.W1 + A.tree_gw
    A["dis_max"] = A.subtype.map(FALL_M_MONTH).fillna(0.185) * A.subtype.map(SY1).fillna(0.015) * 1000 / 30 * \
        A.season.map(DAYS)
    A.loc[A.season == "K", "dis_max"] = np.inf  # the telemetric bound is for the dry seasons only

    # B. wells: median shallow-well change per MWS x year x season, scaled by the well factor
    sp = pd.read_csv(RUN / "jointw_predictions_spatial.csv.gz", dtype={"uid": str, "station_id": str})
    sp = sp[~sp.deep].copy()  # A: the well factor from the combined-setup fit
    sp["dh_mws"] = sp.ddtw / sp.A.clip(lower=0.1)
    # well changes span May->Nov (span 0 = season K) and Nov->May (span 1 = seasons R + Z)
    obs = sp.groupby(["uid", "year", "span"]).agg(dh=("dh_mws", "median"), n_wells=("well", "nunique")).reset_index()
    A["span"] = np.where(A.season == "K", 0, 1)
    g = A.groupby(["uid", "year", "span"]).agg(known_in=("known_in", "sum"), known_out=("known_out", "sum"),
                                                dis_max=("dis_max", "sum"), subtype=("subtype", "first"),
                                                soil_gap=("soil_gap", "sum"), spill=("spill", "sum"),
                                                recharge=("recharge", "sum")).reset_index()
    g = g.merge(obs, on=["uid", "year", "span"], how="left")
    g["sy1"] = g.subtype.map(SY1).fillna(0.015)
    g["ds1_obs"] = -g.dh * g.sy1 * 1000
    g["residual"] = g.ds1_obs - (g.known_in - g.known_out)
    g["flag_gw"] = np.select([g.dh.isna(), g.residual > LAT_MAX, g.residual < -(g.dis_max + LAT_MAX)],
                             ["no wells", "inflow missing or pumping over-stated",
                              "pumping under-stated or Sy/recharge too high"], "closes")
    g.to_csv(P / "closure_audit_mws.csv.gz", index=False)

    # A. soil summary
    yr = A.groupby(["uid", "year"]).agg(et=("et_total", "sum"), gap=("soil_gap", "sum"), spill=("spill", "sum"),
                                        rech=("recharge", "sum"), P=("P", "sum"), Q=("Q", "sum"),
                                        e_open=("e_open", "sum"), subtype=("subtype", "first")).reset_index()
    m = yr.groupby("uid").mean(numeric_only=True).join(yr.groupby("uid").subtype.first())
    m["gap_share"] = m.gap / m.et.where(m.et > 0)
    print("A. SOIL (rural MWS, mean water year, mm): median ET %.0f, gap %.0f (%.0f%% of ET), spill %.0f, "
          "CGWB-based rain recharge %.0f, open-water evaporation %.1f" % (
              m.et.median(), m.gap.median(), 100 * m.gap_share.median(), m.spill.median(), m.rech.median(),
              m.e_open.median()))
    print("   MWS where the gap exceeds 10%% of ET: %.0f%%; where spill exceeds the recharge prior: %.0f%%"
          % (100 * (m.gap_share > 0.1).mean(), 100 * (m.spill > m.rech).mean()))
    print("   by aquifer type (median gap share, spill, recharge):")
    print(m.groupby("subtype").agg(gap_share=("gap_share", "median"), spill=("spill", "median"),
                                   rech=("rech", "median"), n=("et", "size")).round(2).to_string())
    w = g[g.dh.notna()]
    print("B. SHALLOW GROUNDWATER where wells exist: %d MWS-season pairs in %d MWS" % (len(w), w.uid.nunique()))
    print(w.groupby("span").flag_gw.value_counts(normalize=True).round(2).unstack().to_string())
    print("   median residual (mm) by span and aquifer type:")
    print(w.groupby(["subtype", "span"]).residual.median().round(0).unstack().to_string())

    # C. CGWB irrigation volume in dropped MWS
    cg = pd.read_csv(RUN / "cgwb_mws_pilots.csv.gz", dtype={"uid": str})
    blk = cg.drop_duplicates("uid").set_index("uid").blocks
    wd = pd.read_csv(RUN / "gw_withdrawals_pilots.csv.gz", dtype={"uid": str})
    vol = wd.groupby(["uid", "wyear"]).gw_mm.sum().groupby("uid").mean().rename("gw_mm")
    D = S.set_index("uid").join(vol).join(blk).reset_index()
    D["vol"] = D.gw_mm * D.area_ha
    D["crop_ha"] = D.crop * D.area_ha
    # an MWS spanning several blocks is shared equally between them (overlap areas are not stored)
    D["block"] = D.blocks.astype(str).str.split("; ")
    D["w"] = 1.0 / D.block.str.len()
    D = D.explode("block")
    D["vol_w"], D["crop_w"] = D.vol * D.w, D.crop_ha * D.w
    D["drop"] = ~D.kept.astype(bool)
    b = D.groupby("block").apply(lambda x: pd.Series({
        "dropped_vol_share": x.loc[x["drop"], "vol_w"].sum() / max(x.vol_w.sum(), 1e-9),
        "dropped_crop_share": x.loc[x["drop"], "crop_w"].sum() / max(x.crop_w.sum(), 1e-9),
        "n_dropped": int(x["drop"].sum()), "n": len(x)}), include_groups=False)
    b.to_csv(P / "closure_audit_blocks.csv")
    bb = b[b.n_dropped > 0]
    print("C. CGWB irrigation volume in dropped MWS: %d blocks with dropped MWS; median share of volume %.3f vs share "
          "of cropped area %.3f; largest differences:" % (len(bb), bb.dropped_vol_share.median(),
                                                           bb.dropped_crop_share.median()))
    print(bb.assign(diff=bb.dropped_vol_share - bb.dropped_crop_share).sort_values("diff", key=abs,
          ascending=False).head(8).round(3).to_string())
    print("   all blocks: CGWB volume in dropped MWS %.1f%% of total, their cropped area %.1f%%" % (
        100 * D.loc[D["drop"], "vol_w"].sum() / D.vol_w.sum(), 100 * D.loc[D["drop"], "crop_w"].sum() / D.crop_w.sum()))


if __name__ == "__main__":
    main()
