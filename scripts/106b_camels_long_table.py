#!/usr/bin/env python
"""Long-record training table for stage 1 from CAMELS-IND alone: 1980-2020, rain-based features.

Why (plan P6, 3 Jan 2027): the overlap of CAMELS-IND flow (to 2020, thinning after 2018) with CoRE's hydrology (from
July 2017) gives 141 gauge-seasons at 85 gauges (106): too few to learn from. CAMELS-IND ships, for every catchment,
daily catchment-mean rain (IMD grid), potential and actual evapotranspiration (GLEAM) for 1980-2020. Rain is the
one input that is the same product in our sub-basins (IMD grid on MWS, script 79), so a prior built on the season's
rain, the rain of the seasons before, and fixed catchment attributes can be applied there without reconciling two
ET or runoff products. GLEAM's rain-minus-ET is written too, to test how much an ET term adds.

Steps: gauges accepted by 106's area check (<gauges csv>); Lyne-Hollick baseflow with the closed-station screen, as
106; seasonal means where 90% of days were measured; features per gauge-season: p0, p1, p2 (rain of the season and
of the two before, mm/day), wb0..wb2 (rain minus GLEAM AET), pet0 (GLEAM PET), log_area, season.
Usage : python scripts/106b_camels_long_table.py <root> [gauges=data/interim/stage1_camels_gauges.csv]
            [camels=...] [out=data/interim/stage1_camels_long] [first_wy=1981] [last_wy=2019]
Output: <out>_train.csv in the layout of 98b_stage1_pool.py (plus p1, p2, pet0 for its feats= argument).
"""
import importlib.util
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(sys.argv[1]).resolve()
A = dict(a.split("=", 1) for a in sys.argv[2:] if "=" in a)
CAM = Path(A.get("camels", ROOT / "data/raw/streamflow/camels_ind/CAMELS_IND_Catchments_Streamflow_Sufficient"))
OUT = A.get("out", str(ROOT / "data/interim/stage1_camels_long"))
DAYS = np.array([153.0, 120.0, 92.0])
EPS = 0.01


def lyne_fn():
    spec = importlib.util.spec_from_file_location("m87", Path(__file__).with_name("87_baseflow_cwc.py"))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m.lyne_hollick


def seas(idx):
    mth = idx.month
    s = np.where((mth >= 6) & (mth <= 10), 0, np.where((mth >= 11) | (mth <= 2), 1, 2))
    wy = np.where(mth >= 6, idx.year, idx.year - 1)
    return s, wy


def baseflow(x, lyne):
    v = x.values.astype(float)
    bf = np.full(len(v), np.nan)
    xi = x.interpolate(limit=5, limit_area="inside").values
    run = np.isfinite(xi)
    i = 0
    while i < len(xi):
        if not run[i]:
            i += 1
            continue
        k = i
        while k < len(xi) and run[k]:
            k += 1
        if k - i >= 30:
            bf[i:k] = lyne(xi[i:k])
        i = k
    bf[~np.isfinite(v)] = np.nan
    z = pd.Series(v == 0)
    rid = (z != z.shift()).cumsum()
    rl = z.groupby(rid).transform("sum").values
    last = pd.Series(np.where(v > 0, v, np.nan)).ffill().values
    med = np.nanmedian(np.where(v > 0, v, np.nan)) if (v > 0).any() else np.nan
    bf[z.values & (rl >= 3) & (np.isnan(last) | (last >= 0.05 * med))] = np.nan      # closed-station zeros
    return bf


def main():
    G = pd.read_csv(A.get("gauges", ROOT / "data/interim/stage1_camels_gauges.csv"))
    G = G[G.accepted]
    lyne = lyne_fn()
    q = pd.read_csv(CAM / "streamflow_timeseries" / "streamflow_observed.csv")
    q.index = pd.to_datetime(dict(year=q.year, month=q.month, day=q.day))
    q = q.drop(columns=["year", "month", "day"])
    y0, y1 = int(A.get("first_wy", "1981")), int(A.get("last_wy", "2019"))
    rows = []
    for g in G.itertuples():
        gid = int(g.gauge_id)
        fp = CAM / "catchment_mean_forcings" / f"{gid:05d}.csv"
        if str(gid) not in q or not fp.exists():
            continue
        f = pd.read_csv(fp)
        f.index = pd.to_datetime(dict(year=f.year, month=f.month, day=f.day))
        s, wy = seas(f.index)
        F = pd.DataFrame({"p": f["prcp(mm/day)"].values, "aet": f["aet_gleam(mm/day)"].values, "pet": f["pet_gleam(mm/day)"].values,
                          "s": s, "wy": wy}).groupby(["wy", "s"]).agg(p=("p", "mean"), aet=("aet", "mean"), pet=("pet", "mean"), n=("p", "count")).reset_index()
        F = F[F.n >= 0.95 * DAYS[F.s.values]]
        F["t"] = F.wy * 3 + F.s
        F["wb"] = F.p - F.aet
        F = F.set_index("t")
        x = q[str(gid)]
        bf = pd.Series(baseflow(x, lyne), index=x.index)
        bs, bwy = seas(bf.index)
        B = pd.DataFrame({"bf": bf.values, "s": bs, "wy": bwy}).groupby(["wy", "s"]).bf.agg(["mean", "count"]).reset_index()
        B = B[(B["count"] >= 0.9 * DAYS[B.s.values]) & B.wy.between(y0, y1)]
        for b in B.itertuples():
            t = b.wy * 3 + b.s
            if not all(k in F.index for k in (t, t - 1, t - 2)):
                continue
            mm = b.mean * 86.4 / g.cwc_area
            rows.append(dict(gauge=gid, kind="whole", wy=b.wy, s=b.s, y=np.log(max(mm, 0.0) + EPS), inc_mm=mm,
                             wb0=F.wb[t], wb1=F.wb[t - 1], wb2=F.wb[t - 2], p0=F.p[t], p1=F.p[t - 1], p2=F.p[t - 2], pet0=F.pet[t],
                             log_area=np.log(max(g.cwc_area, 1.0)), s_K=float(b.s == 0), s_R=float(b.s == 1), s_Z=float(b.s == 2),
                             basin="".join(ch if ch.isalpha() else "_" for ch in str(g.river_basin)).strip("_"), area_km2=g.cwc_area, mws_km2=g.mws_km2))
    T = pd.DataFrame(rows)
    T["basin"] = T.basin.str.replace(r"_+", "_", regex=True)
    T.to_csv(OUT + "_train.csv", index=False)
    print(f"long table: {T.gauge.nunique()} gauges, {len(T)} gauge-seasons, water years {int(T.wy.min())}-{int(T.wy.max())}; by season {T.s.value_counts().sort_index().to_dict()}")
    print(T.groupby("basin").agg(gauges=("gauge", "nunique"), n=("y", "size"), median_log_bf=("y", "median"), median_rain=("p0", "median")).round(2).to_string())
    per = T.groupby("gauge").agg(n=("y", "size"), bf=("inc_mm", "median"), p=("p0", "median"))
    imp = T[(T.s == 0) & (T.inc_mm > T.p0)]
    print(f"seasons per gauge: median {per.n.median():.0f}, range {per.n.min()}-{per.n.max()}; monsoon baseflow above the monsoon's rain in "
          f"{len(imp)} gauge-seasons at {imp.gauge.nunique()} gauges (a faulty record or a wrong area)")


if __name__ == "__main__":
    main()
