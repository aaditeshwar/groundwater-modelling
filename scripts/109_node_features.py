#!/usr/bin/env python
"""Features of the model's river nodes for the pan-India drainage prior (plan P7/P8 preparation, 3 Jan 2027).

Why: the pan-India prior (106b, 108; methodology 5.3) predicts seasonal baseflow from the season's rain, the rain of
the two seasons before, the catchment's mean rain, its area, and per-MWS attributes of the store. To write it at the
nodes where the fits already carry the Krishna prior, the same features are needed for each node's catchment. The
nodes and their seasons are taken from the existing prior file, so the two priors can be compared row by row.

Usage : python scripts/109_node_features.py prior=<stage1_prior_SUB_....csv> links=<connectivity csv.gz> rain=<imd_rain_basinXX_mws_fortnight.csv.gz>
            areas=<a table with uid and area_ha, e.g. mws_fortnight_basinXX.csv.gz> store=<store root> out=<csv>
Method: upstream MWS of each node from the links (uid, downstream); rain per MWS summed by season (June-October,
  November-February, March-May; a fortnight belongs to the season of its date) and divided by the season's days,
  area-weighted over the catchment; store attributes area-weighted as in 108_catchment_mws_attrs.py.
Output: one row per node and season of the prior file: uid, year, season, p0, p1, p2, p_clim, pK_clim, log_area,
  m_* attributes, cover_rain (share of the catchment's area with rain), n_mws; the old prior's mean_log beside it.
"""
import glob
import sys
from pathlib import Path

import numpy as np
import pandas as pd

A = dict(a.split("=", 1) for a in sys.argv[1:] if "=" in a)
DAYS = np.array([153.0, 120.0, 92.0])
SEAS = ["K", "R", "Z"]
MEAN = ["thick__average_m", "thick__regolith_m", "thick__soil_m", "thick__sediment_m", "dline__drainage_density_km_km2", "cane__share"]

P = pd.read_csv(A["prior"], dtype={"uid": str})
links = pd.read_csv(A["links"], dtype=str, usecols=["uid", "downstream"]).fillna("")
ups = links[links.downstream != ""].groupby("downstream").uid.apply(list).to_dict()


def upstream(u):
    out, st = {u}, [u]
    while st:
        for v in ups.get(st.pop(), []):
            if v not in out:
                out.add(v)
                st.append(v)
    return out


ar = pd.read_csv(A["areas"], dtype={"uid": str}, usecols=["uid", "area_ha"]).drop_duplicates("uid").set_index("uid").area_ha
r = pd.read_csv(A["rain"], dtype={"uid": str})
d = pd.to_datetime(r.date)
m = d.dt.month
r["s"] = np.where(m.between(6, 10), 0, np.where((m >= 11) | (m <= 2), 1, 2))
r["wy"] = np.where(m >= 6, d.dt.year, d.dt.year - 1)
R = r.groupby(["uid", "wy", "s"], as_index=False).agg(mm=("imd_mm", "sum"), n=("imd_mm", "size"))
full = R.n >= np.array([9, 8, 6])[R.s.values]
R = R[full]
parts = []
for fp in glob.glob(str(Path(A["store"]) / "mws" / "static" / "state=*" / "district=*" / "*.parquet")):
    x = pd.read_parquet(fp)
    parts.append(x[["mws_id"] + [c for c in MEAN if c in x.columns]])
S = pd.concat(parts).drop_duplicates("mws_id").rename(columns={"mws_id": "uid"})
S["uid"] = S.uid.astype(str)
S = S.set_index("uid")
rows = []
for u in P.uid.unique():
    U = sorted(upstream(u))
    a = ar.reindex(U).fillna(0.0)
    rr = R[R.uid.isin(U)].copy()
    rr["a"] = rr.uid.map(a)
    rr["w"] = rr.mm * rr.a
    g = rr.groupby(["wy", "s"]).agg(w=("w", "sum"), a=("a", "sum")).reset_index()
    g["p"] = g.w / g.a / DAYS[g.s.values]
    g["cover"] = g.a / a.sum()
    g = g[g.cover >= 0.95]
    g["t"] = g.wy * 3 + g.s
    p = g.set_index("t").p
    att = {}
    s_ = S.reindex(U)
    for c in MEAN:
        v = s_[c].values.astype(float)
        ok = np.isfinite(v)
        att["m_" + c.replace("__", "_")] = float((v[ok] * a.values[ok]).sum() / a.values[ok].sum()) if ok.any() and a.values[ok].sum() > 0 else np.nan
    pc, pk = float(g.p.mean()), float(g.p[g.s == 0].mean())
    for q in P[P.uid == u].itertuples():
        t = q.year * 3 + SEAS.index(q.season)
        rows.append(dict(uid=u, year=q.year, season=q.season, area_km2=q.area_km2, mws_km2=a.sum() / 100.0, n_mws=len(U),
                         p0=p.get(t, np.nan), p1=p.get(t - 1, np.nan), p2=p.get(t - 2, np.nan), p_clim=pc, pK_clim=pk,
                         log_area=np.log(max(q.area_km2, 1.0)), **att, old_mean_log=q.mean_log, old_sigma_log=q.sigma_log))
T = pd.DataFrame(rows)
T.to_csv(A["out"], index=False)
print(f"{T.uid.nunique()} nodes, {len(T)} node-seasons written to {A['out']}; without rain for the season or the two before: "
      f"{int(T[['p0', 'p1', 'p2']].isna().any(axis=1).sum())}; area from MWS / area in the prior file, median {np.median(T.mws_km2 / T.area_km2):.2f}")
print(T.drop(columns=["uid", "season"]).describe().T[["min", "50%", "max"]].round(3).to_string())
