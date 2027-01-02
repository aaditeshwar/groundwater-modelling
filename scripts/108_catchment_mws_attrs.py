#!/usr/bin/env python
"""Catchment attributes from layers that exist for every micro-watershed (MWS) of India.

Why (plan P5, 3 Jan 2027): a drainage prior trained on CAMELS-IND's own catchment attributes (rock, soil, slope)
cannot be written at the model's nodes, because those attributes exist only for the 234 CAMELS-IND catchments. This
script computes, for any set of catchments given as (catchment, uid, area_ha) rows, area-weighted attributes from the
useful-water-datasets store (mws/static): thickness of soil, regolith and sediment; GloFAS groundwater parameters;
drainage density; dam capacity inside the catchment. The same script serves the training catchments (106's
_catch.csv.gz) and, later, the catchments of the model's nodes.

Usage : python scripts/108_catchment_mws_attrs.py <store root> <membership csv(.gz)> <out csv> [gauges=<106 gauges csv>]
            [more=<csv with uid + numeric columns to average as well, e.g. slope or aquifer shares per MWS>]
Output: one row per catchment: gauge (as "<basin>:<id>" when gauges= names the basin), n_mws, area_km2, cover (share of
        the catchment's area with store values), and the attributes (prefix m_).
"""
import glob
import sys
from pathlib import Path

import numpy as np
import pandas as pd

store, memb, out = sys.argv[1], sys.argv[2], sys.argv[3]
A = dict(a.split("=", 1) for a in sys.argv[4:] if "=" in a)
MEAN = ["thick__average_m", "thick__regolith_m", "thick__soil_m", "thick__sediment_m", "glofas__gwloss_mm_day", "glofas__gwperc_mm_day",
        "glofas__lztc_days", "glofas__uztc_days", "glofas__lzthreshold_mm", "dline__drainage_density_km_km2", "cane__share"]
SUM = ["gdw__dams_cap_mcm", "gdw__dams_n"]
parts = []
for fp in glob.glob(str(Path(store) / "mws" / "static" / "state=*" / "district=*" / "*.parquet")):
    x = pd.read_parquet(fp)
    parts.append(x[["mws_id"] + [c for c in MEAN + SUM if c in x.columns]])
S = pd.concat(parts).drop_duplicates("mws_id").rename(columns={"mws_id": "uid"})
S["uid"] = S.uid.astype(str)
print(f"store: {len(S)} MWS, columns {[c for c in S.columns if c != 'uid']}", flush=True)
if A.get("more"):
    M = pd.read_csv(A["more"], dtype={"uid": str})
    extra = [c for c in M.columns if c != "uid"]
    S = S.merge(M, on="uid", how="outer")
    MEAN += extra
J = pd.read_csv(memb, dtype={"uid": str})
J = J.merge(S, on="uid", how="left")
rows = []
for g, d in J.groupby("gauge"):
    a = d.area_ha.values
    r = dict(gauge=g, n_mws=len(d), area_km2=a.sum() / 100.0)
    have = np.zeros(len(d), bool)
    for c in [c for c in MEAN if c in d]:
        v = d[c].values.astype(float)
        ok = np.isfinite(v)
        have |= ok
        r["m_" + c.replace("__", "_")] = float((v[ok] * a[ok]).sum() / a[ok].sum()) if ok.any() else np.nan
    for c in [c for c in SUM if c in d]:
        r["m_" + c.replace("__", "_")] = float(np.nansum(d[c].values.astype(float)))
    r["cover"] = float(a[have].sum() / a.sum())
    if "m_gdw_dams_cap_mcm" in r:
        r["m_dam_mm"] = r["m_gdw_dams_cap_mcm"] / max(r["area_km2"], 1e-9) * 1000.0      # MCM per km2 = m; in mm
    rows.append(r)
T = pd.DataFrame(rows)
if A.get("gauges"):
    G = pd.read_csv(A["gauges"])
    b = G.set_index("gauge_id").river_basin.astype(str).str.replace(r"[^A-Za-z]+", "_", regex=True).str.strip("_")
    T["gauge"] = T.gauge.map(lambda g: f"{b.get(int(g), 'x')}:{int(g)}")
T.to_csv(out, index=False)
print(f"{len(T)} catchments written to {out}; median cover {T.cover.median():.2f}; catchments with cover under 0.9: {(T.cover < 0.9).sum()}")
print(T.drop(columns=["gauge"]).describe().T[["min", "50%", "max"]].round(3).to_string())
