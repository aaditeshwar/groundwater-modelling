"""Checks on the CoRE data extracted from the NFS mount for the pilot MWS (09c_extract_act4d_pilots.py).

1. Which pan-India hydrology version matches the CoRE API (07_fetch_mws_fortnight.py): per variable,
   correlation, ratio of sums and share of fortnights equal to 0.01 mm.
2. The MWS connectivity graph: downstream field against the inverse of the upstream lists, coverage of
   the pilots, links from outside the pilot set.
3. MOD16 AET (30 m, uncalibrated) against FLDAS ET from the hydrology layer, per water year (July-June).
4. Rabi blue-water proxy: AET November-March on double-cropped pixels minus single-kharif pixels of the
   same MWS and year (mm per season), by tehsil, against the MI Census 2017-18 rabi minor-irrigation IPU
   as a share of MWS area (from mi6_mws_pilots.csv), and the month-by-month excess.

Inputs : data/interim/{act4d_hydrology_pilots,mws_connectivity,act4d_et_pilots,mws_fortnight_pilots}.csv.gz,
         data/processed/mi6_mws_pilots.csv
Outputs: data/processed/act4d_hydrology_version_check.csv, act4d_et_vs_fldas_tehsil.csv,
         act4d_blue_proxy_tehsil.csv, act4d_blue_proxy_month.csv; summary printed
Usage: python scripts/44_act4d_checks.py [repo_root]
"""
import ast
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parents[1]
I, P = ROOT / "data" / "interim", ROOT / "data" / "processed"
DAYS = np.array([31, 31, 30, 31, 30, 31, 31, 28, 31, 30, 31, 30])  # July .. June
MONTHS = ["Jul", "Aug", "Sep", "Oct", "Nov", "Dec", "Jan", "Feb", "Mar", "Apr", "May", "Jun"]


def main():
    api = pd.read_csv(I / "mws_fortnight_pilots.csv.gz")
    api["uid"] = api.uid.astype(str)
    api["date"] = pd.to_datetime(api.date).dt.strftime("%Y-%m-%d")
    teh = api.drop_duplicates("uid").set_index("uid")[["state", "district", "tehsil", "area_ha"]]

    # 1. hydrology versions
    h = pd.read_csv(I / "act4d_hydrology_pilots.csv.gz", dtype={"uid": str})
    v = h.value.map(json.loads)
    for k in ["Precipitation", "RunOff", "ET", "DeltaG"]:
        h[k] = v.map(lambda d: d.get(k))
    m = h.merge(api.drop_duplicates(["uid", "date"]), on=["uid", "date"])
    rows = []
    for ver, g in m.groupby("version"):
        for a, b in [("Precipitation", "precip_mm"), ("RunOff", "runoff_mm"), ("ET", "et_mm")]:
            d = g[a] - g[b]
            rows.append(dict(version=ver, variable=a, n=len(g), corr=g[a].corr(g[b]), ratio_of_sums=g[a].sum() / g[b].sum(),
                             share_equal_0p01mm=(d.abs() < 0.01).mean(), last_date=h[h.version == ver].date.max()))
    vc = pd.DataFrame(rows)
    vc.to_csv(P / "act4d_hydrology_version_check.csv", index=False)
    print(vc.round(3).to_string(index=False))

    # 2. connectivity
    c = pd.read_csv(I / "mws_connectivity.csv.gz", dtype={"uid": str, "downstream": str})
    c["up"] = c.upstream.fillna("[]").map(lambda s: ast.literal_eval(s) if str(s).startswith("[") else [])
    inv = {}
    for u, ups in zip(c.uid, c.up):
        for x in ups:
            inv.setdefault(str(x), []).append(u)
    both = c.dropna(subset=["downstream"])
    agree = (both.downstream == both.uid.map(lambda u: (inv.get(u) or [None])[0])).mean()
    pil = set(api.uid)
    cp = c[c.uid.isin(pil)]
    ext = sum(str(x) not in pil for ups in cp.up for x in ups)
    print(f"connectivity: {len(c)} MWS; downstream given for {c.downstream.notna().mean():.1%}; agrees with upstream "
          f"lists {agree:.1%}; MWS with >1 downstream {sum(len(x) > 1 for x in inv.values())}; pilots in graph "
          f"{cp.uid.nunique()} of {len(pil)}; upstream links from outside the pilots {ext} of {sum(map(len, cp.up))}")

    # 3. AET vs FLDAS
    e = pd.read_csv(I / "act4d_et_pilots.csv.gz", dtype={"uid": str})
    e["mm"] = e.mm_day * DAYS[e.month - 1]
    e = e.join(teh, on="uid")
    ann = e[e.lulc == "all"].groupby(["uid", "var", "wyear"]).mm.sum().unstack("var")
    hh = h[h.version == "hydrology"].copy()
    d = pd.to_datetime(hh.date)
    hh["wyear"] = np.where(d.dt.month >= 7, d.dt.year, d.dt.year - 1)
    fl = hh.groupby(["uid", "wyear"])[["Precipitation", "ET", "RunOff"]].sum()
    a = ann.join(fl, how="inner").reset_index().join(teh, on="uid")
    a = a[a.wyear <= 2024]  # complete water years in both
    t = a.groupby("tehsil")[["Precipitation", "ET", "AET", "PET", "RunOff"]].median()
    t["AET_to_FLDAS"] = (a.AET / a.ET).groupby(a.tehsil).median()
    t.to_csv(P / "act4d_et_vs_fldas_tehsil.csv")
    print("AET (MOD16, uncalibrated) / FLDAS ET, median over MWS-years: %.2f; AET/P %.2f; FLDAS ET/P %.2f" % (
        (a.AET / a.ET).median(), (a.AET / a.Precipitation).median(), (a.ET / a.Precipitation).median()))

    # 4. rabi blue-water proxy
    r = e[(e["var"] == "AET") & e.month.between(5, 9)].groupby(["uid", "wyear", "lulc"]).mm.sum().unstack("lulc")
    r["blue_double"] = r["double"] - r["single_kharif"]
    r["blue_triple"] = r["triple"] - r["single_kharif"]
    r = r.join(teh, on="uid")
    s = r.groupby("tehsil")[["single_kharif", "double", "single_nonkharif", "triple", "blue_double", "blue_triple"]].median()
    px = e[(e["var"] == "AET") & (e.month == 1)].pivot_table(index=["uid", "wyear"], columns="lulc", values="n_px").fillna(0)
    px = (px[["double", "triple", "single_nonkharif"]].sum(axis=1) / px["all"]).rename("rabi_cropped_share").reset_index()
    s["rabi_cropped_share"] = px.join(teh, on="uid").groupby("tehsil").rabi_cropped_share.median()
    mp = pd.read_csv(P / "mi6_mws_pilots.csv")
    rc = [x for x in mp.columns if x.startswith("ipu_") and x.endswith("_rabi_ha")]
    g = mp.groupby("tehsil")
    s["mi_rabi_ipu_share"] = g.apply(lambda x: x[rc].sum().sum() / x.mws_area_ha.sum())
    s.to_csv(P / "act4d_blue_proxy_tehsil.csv")
    print(s.round(3).sort_values("mi_rabi_ipu_share").to_string())
    print("Spearman, tehsil rabi blue proxy (double - single kharif) vs MI rabi IPU share: %.2f (n=%d)" % (
        s.blue_double.corr(s.mi_rabi_ipu_share, method="spearman"), s.mi_rabi_ipu_share.notna().sum()))
    mm = e[e["var"] == "AET"].pivot_table(index=["uid", "wyear", "month"], columns="lulc", values="mm_day").reset_index()
    mo = pd.DataFrame({"double_minus_single_kharif": (mm.double - mm.single_kharif).groupby(mm.month).median(),
                       "single_nonkharif_minus_single_kharif": (mm.single_nonkharif - mm.single_kharif).groupby(mm.month).median()})
    mo.index = MONTHS
    mo.to_csv(P / "act4d_blue_proxy_month.csv")
    print(mo.round(2).T.to_string())


if __name__ == "__main__":
    main()
