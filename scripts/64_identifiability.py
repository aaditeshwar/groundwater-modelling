"""Water balance, step 5: which data constrain which unknowns, and how tightly.

Why: before solving the balance (step 6), each unknown needs a prior and a statement of what can be learned
about it. Where two unknowns enter the data only as a sum (e.g. drainage and lateral outflow in the dry season),
the data pin the sum, not each part; the solver then needs a prior to split them, and the result is reported
as a combined quantity with an interval.

Numbers computed here (rural MWS, combined setup):
  1. Storage change from wells: sampling error from the spread of wells within an MWS-span, and the error from
     specific yield (GEC-2015 ranges: alluvium 0.08-0.16, basalt 0.01-0.03, granite/schist 0.01-0.02,
     sedimentary 0.015-0.035; taken as +- half the range around the value used).
  2. Pumping: spread between the two independent estimates, MI Census energy/schedule (mi6_pumping_volume_mws)
     and the CGWB-based share-out (gw_withdrawals, scaled by ET), as a factor (IQR of their log ratio).
  3. Drainage: width of the physical bound 0..telemetric recession x Sy for the dry seasons.
  4. Recharge: soil spill (water leaving the root zone, 62) against CGWB rain recharge, as a factor.
  5. Missing monsoon inflow (canal/tank seepage): size of the positive monsoon residual where wells exist.
  6. Industry: CGWB industrial extraction as a share of total extraction in the pilot blocks.
  7. Deep store and leakage: MWS with deep wells.
Output: data/processed/identifiability.csv and printed summary; the table goes into docs/WATER_BALANCE.md.
Usage : python scripts/64_identifiability.py [repo_root] [model_processed_dir]
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parents[1]
RUN = Path(sys.argv[2]) if len(sys.argv) > 2 else ROOT / "data" / "processed"
P, I = ROOT / "data" / "processed", ROOT / "data" / "interim"
SY1 = {"alluvium": 0.12, "basalt": 0.02, "granite_gneiss": 0.015, "sedimentary": 0.025, "schist_quartzite": 0.015}
SY_HALF = {"alluvium": 0.04, "basalt": 0.01, "granite_gneiss": 0.005, "sedimentary": 0.01, "schist_quartzite": 0.005}


def iqr_factor(x):
    x = np.log(x[np.isfinite(x) & (x > 0)])
    return float(np.exp((np.quantile(x, 0.75) - np.quantile(x, 0.25)) / 2)), float(np.exp(np.median(x)))


def main():
    S = pd.read_csv(P / "rural_mws.csv", dtype={"uid": str})
    kept = set(S.uid[S.kept.astype(bool)])
    reg = pd.read_csv(I / "mws_regions_pilots.csv", dtype={"uid": str})[["uid", "subtype"]]
    rows = []

    # 1. storage change from wells
    sp = pd.read_csv(RUN / "jointw_predictions_spatial.csv.gz", dtype={"uid": str, "station_id": str})
    sp = sp[(~sp.deep) & sp.uid.isin(kept)].merge(reg, on="uid", how="left")
    sp["dh"] = sp.ddtw / sp.A.clip(lower=0.1)
    g = sp.groupby(["uid", "year", "span"]).agg(n=("dh", "size"), sd=("dh", "std"), med=("dh", "median"),
                                                subtype=("subtype", "first")).reset_index()
    g["sy"] = g.subtype.map(SY1).fillna(0.015)
    g["se_mm"] = 1.25 * g.sd / np.sqrt(g.n) * g.sy * 1000
    g["sy_err_mm"] = g.med.abs() * g.subtype.map(SY_HALF).fillna(0.005) * 1000
    m2 = g[g.n >= 2]
    for st, x in g.groupby("subtype"):
        rows.append(dict(term="storage change S1 (wells)", group=st, n=x.uid.nunique(),
                         sampling_mm=round(m2[m2.subtype == st].se_mm.median(), 1),
                         sy_mm=round(x.sy_err_mm.median(), 1), size_mm=round((x.med.abs() * x.sy * 1000).median(), 1)))
    print("1. wells: %d MWS with shallow wells, %d MWS-spans with 2+ wells; share of MWS with 1 well only %.0f%%"
          % (g.uid.nunique(), len(m2), 100 * (g.groupby("uid").n.max() == 1).mean()))

    # 2. pumping: MI vs CGWB-based
    mi = pd.read_csv(P / "mi6_pumping_volume_mws.csv", dtype={"uid": str})
    mi = mi[mi.uid.isin(kept)].groupby("uid").mm.sum()
    wd = pd.read_csv(RUN / "gw_withdrawals_pilots.csv.gz", dtype={"uid": str})
    wd = wd[wd.uid.isin(kept)].groupby(["uid", "wyear"]).gw_mm.sum().groupby("uid").mean()
    j = pd.concat([mi.rename("mi"), wd.rename("cgwb")], axis=1).dropna().join(reg.set_index("uid"))
    for st, x in j.groupby("subtype"):
        f, med = iqr_factor((x.mi / x.cgwb).values)
        rows.append(dict(term="pumping W (MI vs CGWB)", group=st, n=len(x), factor=round(f, 2),
                         median_ratio=round(med, 2), size_mm=round(x.cgwb.median(), 1)))

    # 3. drainage bound, 4. recharge vs spill, 5. monsoon residual
    a = pd.read_csv(P / "closure_audit_mws.csv.gz", dtype={"uid": str})
    a = a[a.uid.isin(kept)]
    for st, x in a.groupby("subtype"):
        d = x[x.span == 1]
        rows.append(dict(term="drainage D (dry-season bound)", group=st, n=d.uid.nunique(),
                         size_mm=round(d.dis_max.median(), 1)))
        y = x.groupby("uid")[["spill", "recharge"]].sum()
        f, med = iqr_factor((y.spill / y.recharge).values)
        rows.append(dict(term="recharge (spill vs CGWB)", group=st, n=len(y), factor=round(f, 2),
                         median_ratio=round(med, 2), size_mm=round(y.recharge.median() / a.year.nunique(), 1)))
        w = x[(x.span == 0) & x.dh.notna()]
        if len(w):
            rows.append(dict(term="missing monsoon inflow (residual)", group=st, n=w.uid.nunique(),
                             size_mm=round(w.residual.median(), 1),
                             share_positive=round((w.residual > 20).mean(), 2)))

    # 6. industry
    cb = pd.read_csv(RUN / "cgwb_block_resources.csv")
    cg = pd.read_csv(RUN / "cgwb_mws_pilots.csv.gz", dtype={"uid": str})
    blocks = set(b for s in cg[cg.uid.isin(kept)].blocks.dropna() for b in str(s).split("; "))
    cb = cb[cb.unit.isin(blocks)].sort_values("year").drop_duplicates("unit", keep="last")
    ind = cb.extraction_ind.sum() / cb.extraction_total.sum()
    blk = (cb.extraction_ind / cb.extraction_total).replace([np.inf], np.nan)
    rows.append(dict(term="industry (CGWB share of extraction)", group="all", n=len(cb),
                     size_mm=round(100 * ind, 2), share_positive=round((blk > 0.05).mean(), 2)))
    print("6. industry: %.1f%% of CGWB extraction in %d pilot blocks; blocks over 5%%: %d; top: %s" % (
        100 * ind, len(cb), int((blk > 0.05).sum()),
        cb.assign(s=blk).nlargest(4, "s")[["unit", "s"]].round(2).values.tolist()))

    # 7. deep wells
    dsp = pd.read_csv(RUN / "jointw_predictions_spatial.csv.gz", dtype={"uid": str, "station_id": str})
    nd = dsp[dsp.deep & dsp.uid.isin(kept)].uid.nunique()
    rows.append(dict(term="deep store / leakage (deep wells)", group="all", n=nd))

    T = pd.DataFrame(rows)
    T.to_csv(P / "identifiability.csv", index=False)
    print(T.to_string())


if __name__ == "__main__":
    main()
