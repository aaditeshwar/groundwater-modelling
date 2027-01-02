#!/usr/bin/env python
"""Pan-India training table for stage 1 of the drainage prior, from CAMELS-IND gauges and CoRE's hydrology base layer.

Why (plan P1, P3, P4, P5; user, 2 Jan 2027): the prior is trained on 18 Krishna gauges. CAMELS-IND holds 242
catchments across India with observed daily flow (CWC, manual; 1980-2020), their boundaries and their attributes
(geology, soil, slope, dams). CoRE's fortnightly rain, runoff and ET exist for every micro-watershed (MWS) of India in
the base layer on the mount, on one regular grid (1 Jul 2017 + 14 k days); the API returns other dates and older
values for some MWS, so the base layer is read. The overlap of the two is water years 2017 to 2020.

Steps
  1. Catchments: every MWS whose inside point falls in a CAMELS-IND catchment polygon belongs to that catchment
     (catchments nest, so an MWS can belong to several). Check: summed MWS area against CWC's area (cwc_area);
     a gauge passes with a ratio within area_tol (default 0.8 to 1.25), the rest are listed for review.
  2. Hydrology: for each MWS in any catchment, seasonal sums of rain, runoff and ET from the yearly gpkg files
     (read through sqlite, attributes only; one process per file), then area-weighted over each catchment.
  3. Flow: Lyne-Hollick baseflow of each gauge's daily record (87's function), the closed-station screen of
     98_stage1.py (zeros of a station that has stopped observing are missing), seasonal means where 90% of the days
     were measured.
  4. Table: one row per gauge and season with the target y = log(baseflow mm/day + 0.01) and the features of
     98_stage1.py (wb0, wb1, wb2, p0, log_area, season), in the layout 98b_stage1_pool.py reads; and a table of
     catchment attributes (rock shares, soil, slope, dam storage in mm over the catchment) for its extra= argument.

Usage : python scripts/106_camels_stage1_table.py <root> [camels=data/raw/streamflow/camels_ind/CAMELS_IND_Catchments_Streamflow_Sufficient]
            [hydro=/mnt/act4d/core_stack_data/base_layers/hydrology/fortnightly] [out=data/interim/stage1_camels]
            [procs=9] [area_tol=0.8:1.25] [first_wy=2017]
Output: <out>_train.csv  (gauge, kind, wy, s, y, inc_mm, wb0, wb1, wb2, p0, log_area, s_K, s_R, s_Z, basin, area_km2, mws_km2)
        <out>_attrs.csv  (gauge = "<basin>:<id>", attributes; for 98b extra=)
        <out>_gauges.csv (every gauge: areas, ratio, accepted, seasons kept, reason if none)
        <out>_catch.csv.gz (gauge, uid, area_ha)
        <out>_mws_seasons.csv.gz (uid, wy, s, rain, runoff, et in mm: kept so that later steps need not read the gpkg again)
Reads only; writes only the files above.
"""
import importlib.util
import json
import sqlite3
import sys
from multiprocessing import Pool
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd

ROOT = Path(sys.argv[1]).resolve()
A = dict(a.split("=", 1) for a in sys.argv[2:] if "=" in a)
CAM = Path(A.get("camels", ROOT / "data/raw/streamflow/camels_ind/CAMELS_IND_Catchments_Streamflow_Sufficient"))
HYD = Path(A.get("hydro", "/mnt/act4d/core_stack_data/base_layers/hydrology/fortnightly"))
OUT = A.get("out", str(ROOT / "data/interim/stage1_camels"))
DAYS = np.array([153.0, 120.0, 92.0])
EPS = 0.01


def load(name):
    """a numbered script as a module (its main() is guarded, so only its functions are defined)"""
    spec = importlib.util.spec_from_file_location("m_" + name, Path(__file__).with_name(name + ".py"))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def season_of(d):
    m = d.month
    s = 0 if 6 <= m <= 10 else 1 if (m >= 11 or m <= 2) else 2
    return s, (d.year if m >= 6 else d.year - 1)


def read_year(arg):
    """seasonal sums per MWS from one yearly gpkg: (uid, wy, s) -> rain, runoff, et (mm) and the number of fortnights"""
    path, keep = arg
    con = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    layer = Path(path).stem
    cols = [r[1] for r in con.execute(f'PRAGMA table_info("{layer}")')]
    dates = [c for c in cols if len(c) == 10 and c[4] == "-" and c[7] == "-"]
    ss = [season_of(pd.Timestamp(c)) for c in dates]
    acc = {}
    q = 'SELECT uid, ' + ", ".join(f'"{c}"' for c in dates) + f' FROM "{layer}"'
    n = 0
    for row in con.execute(q):
        u = row[0]
        if u not in keep:
            continue
        n += 1
        for (s, wy), cell in zip(ss, row[1:]):
            if not cell:
                continue
            try:
                v = json.loads(cell)
            except ValueError:
                continue
            p, r, e = v.get("Precipitation"), v.get("RunOff"), v.get("ET")
            if p is None or r is None or e is None:
                continue
            a = acc.setdefault((u, wy, s), [0.0, 0.0, 0.0, 0])
            a[0] += p; a[1] += r; a[2] += e; a[3] += 1
    con.close()
    print(f"{Path(path).name}: {n} MWS read, {len(dates)} dates {dates[0]} to {dates[-1]}", flush=True)
    return [(u, wy, s, *v) for (u, wy, s), v in acc.items()]


def main():
    lo, hi = (float(x) for x in A.get("area_tol", "0.8:1.25").split(":"))
    first_wy = int(A.get("first_wy", "2017"))
    files = sorted(HYD.glob("hydrology_fortnightly_*.gpkg"))
    print(f"{len(files)} yearly hydrology files in {HYD}", flush=True)
    # 1. catchments
    cat = gpd.read_file(CAM / "shapefiles_catchment" / "catchments.shp").to_crs(4326)
    cat["gauge_id"] = cat.gauge_id.astype(int)
    m = gpd.read_file(files[1], columns=["uid", "area_in_ha"])
    m = m.drop_duplicates("uid")
    pts = gpd.GeoDataFrame(m[["uid", "area_in_ha"]], geometry=m.geometry.representative_point(), crs=m.crs).to_crs(4326)
    j = gpd.sjoin(pts, cat[["gauge_id", "geometry"]], predicate="within")[["gauge_id", "uid", "area_in_ha"]]
    print(f"MWS: {len(m)} in India, {j.uid.nunique()} inside a CAMELS-IND catchment, {len(j)} catchment-MWS pairs", flush=True)
    name = pd.read_csv(CAM / "attributes_csv" / "camels_ind_name.csv")
    topo = pd.read_csv(CAM / "attributes_csv" / "camels_ind_topo.csv")
    G = name.merge(topo, on="gauge_id")
    G["mws_km2"] = G.gauge_id.map(j.groupby("gauge_id").area_in_ha.sum() / 100.0)
    G["ratio"] = G.mws_km2 / G.cwc_area
    G["accepted"] = G.ratio.between(lo, hi)
    print(f"gauges {len(G)}: area ratio within {lo}-{hi}: {int(G.accepted.sum())}; without any MWS: {int(G.mws_km2.isna().sum())}; "
          f"median ratio {G.ratio.median():.2f}", flush=True)
    keep = set(j[j.gauge_id.isin(G.gauge_id[G.accepted])].uid)
    # 2. hydrology
    with Pool(int(A.get("procs", "9"))) as pool:
        parts = pool.map(read_year, [(str(f), keep) for f in files])
    H = pd.DataFrame([r for p in parts for r in p], columns=["uid", "wy", "s", "rain", "runoff", "et", "n"])
    H = H.groupby(["uid", "wy", "s"], as_index=False).sum()
    H.round(2).to_csv(OUT + "_mws_seasons.csv.gz", index=False)
    full = H.n >= np.array([9, 8, 6])[H.s.values]           # a season needs most of its fortnights (11, 8.6, 6.6 in full; monsoon 2017 has 9: the series starts on 1 July)
    print(f"MWS-seasons: {len(H)}, with most fortnights present: {int(full.sum())}", flush=True)
    H = H[full]
    jj = j[j.uid.isin(keep)].merge(H, on="uid")
    for c in ("rain", "runoff", "et"):
        jj[c] = jj[c] * jj.area_in_ha
    C = jj.groupby(["gauge_id", "wy", "s"]).agg(rain=("rain", "sum"), runoff=("runoff", "sum"), et=("et", "sum"), a=("area_in_ha", "sum")).reset_index()
    C["tot"] = C.gauge_id.map(j.groupby("gauge_id").area_in_ha.sum())
    C = C[C.a >= 0.95 * C.tot]                                # the season must cover the catchment
    d = DAYS[C.s.values]
    C["p0"] = C.rain / C.a / d
    C["wb0"] = (C.rain - C.runoff - C.et) / C.a / d
    C["t"] = C.wy * 3 + C.s
    C = C.sort_values(["gauge_id", "t"])
    for k in (1, 2):
        prev = C[["gauge_id", "t", "wb0"]].assign(t=C.t + k).rename(columns={"wb0": f"wb{k}"})
        C = C.merge(prev, on=["gauge_id", "t"], how="left")
    # 3. flow
    lyne = load("87_baseflow_cwc").lyne_hollick
    q = pd.read_csv(CAM / "streamflow_timeseries" / "streamflow_observed.csv")
    q.index = pd.to_datetime(dict(year=q.year, month=q.month, day=q.day))
    q = q.drop(columns=["year", "month", "day"])
    q = q[q.index >= f"{first_wy - 1}-01-01"]
    rows, why = [], {}
    for gid in G.gauge_id[G.accepted]:
        col = str(gid)
        if col not in q:
            why[gid] = "no flow column"; continue
        x = q[col]
        if x.notna().sum() < 200:
            why[gid] = "under 200 days of flow since %d" % (first_wy - 1); continue
        v = x.values.astype(float)
        bf = np.full(len(v), np.nan)
        ok = np.isfinite(v)
        # filter each run of measured days on its own (gaps of up to 5 days filled by interpolation first)
        xi = x.interpolate(limit=5, limit_area="inside").values
        run = np.isfinite(xi)
        i = 0
        while i < len(xi):
            if not run[i]:
                i += 1; continue
            k = i
            while k < len(xi) and run[k]:
                k += 1
            if k - i >= 30:
                bf[i:k] = lyne(xi[i:k])
            i = k
        bf[~ok] = np.nan
        # closed-station screen (98_stage1.py --closed): zeros in runs of 3 or more, after a flow that was not small
        z = (v == 0)
        s_ = pd.Series(z)
        rid = (s_ != s_.shift()).cumsum()
        rl = s_.groupby(rid).transform("sum").values
        last = pd.Series(np.where(v > 0, v, np.nan)).ffill().values
        med = np.nanmedian(np.where(v > 0, v, np.nan)) if (v > 0).any() else np.nan
        cz = z & (rl >= 3) & (np.isnan(last) | (last >= 0.05 * med))
        bf[cz] = np.nan
        b = pd.DataFrame({"bf": bf}, index=x.index)
        b["s"], b["wy"] = zip(*[season_of(t) for t in b.index])
        area = float(G.cwc_area[G.gauge_id == gid].iloc[0])
        n0 = len(rows)
        for (wy, s), y in b.groupby(["wy", "s"]).bf:
            if wy >= first_wy and y.notna().sum() >= 0.9 * DAYS[s]:
                rows.append(dict(gauge_id=gid, wy=wy, s=s, bf_m3s=y.mean(), inc_mm=y.mean() * 86.4 / area))
        if len(rows) == n0:
            why[gid] = "no season with 90% of days measured"
    T = pd.DataFrame(rows).merge(C[["gauge_id", "wy", "s", "p0", "wb0", "wb1", "wb2"]], on=["gauge_id", "wy", "s"], how="inner")
    T = T.dropna(subset=["wb0", "wb1", "wb2", "p0"])
    T = T.merge(G[["gauge_id", "river_basin", "cwc_area", "mws_km2"]], on="gauge_id")
    T["y"] = np.log(T.inc_mm.clip(lower=0) + EPS)
    T["log_area"] = np.log(T.cwc_area.clip(lower=1.0))
    for k, nm in enumerate("KRZ"):
        T[f"s_{nm}"] = (T.s == k).astype(float)
    T["basin"] = T.river_basin.str.replace(r"[^A-Za-z]+", "_", regex=True).str.strip("_")
    T["kind"] = "whole"
    T = T.rename(columns={"gauge_id": "gauge", "cwc_area": "area_km2"})
    T[["gauge", "kind", "wy", "s", "y", "inc_mm", "wb0", "wb1", "wb2", "p0", "log_area", "s_K", "s_R", "s_Z", "basin", "area_km2", "mws_km2"]].to_csv(OUT + "_train.csv", index=False)
    # 4. attributes and the gauge list
    at = G[["gauge_id", "river_basin", "slope_mean", "elev_mean"]].copy()
    for f in ("geol", "soil", "anth", "clim", "land"):
        p = CAM / "attributes_csv" / f"camels_ind_{f}.csv"
        if p.exists():
            x = pd.read_csv(p)
            at = at.merge(x, on="gauge_id", how="left", suffixes=("", f"_{f}"))
    if "geol_class_1st" in at:      # rock shares: first and second class with their fractions, one column per class
        cl = sorted(set(at.geol_class_1st.dropna()) | set(at.get("geol_class_2nd", pd.Series(dtype=str)).dropna()))
        for c in cl:
            nm = "rock_" + "".join(ch if ch.isalnum() else "_" for ch in c.lower())[:24]
            at[nm] = np.where(at.geol_class_1st == c, at.get("geol_class_1st_frac", 0), 0.0) + \
                np.where(at.get("geol_class_2nd") == c, at.get("geol_class_2nd_frac", 0), 0.0)
    if "total_storage" in at:
        at["dam_mm"] = at.total_storage.fillna(0) / (G.set_index("gauge_id").cwc_area.reindex(at.gauge_id).values * 1e6) * 1000.0
    at["basin"] = at.river_basin.str.replace(r"[^A-Za-z]+", "_", regex=True).str.strip("_")
    at.insert(0, "gauge", at.basin + ":" + at.gauge_id.astype(str))
    at.to_csv(OUT + "_attrs.csv", index=False)
    G["seasons"] = G.gauge_id.map(T.groupby("gauge").size()).fillna(0).astype(int)
    G["reason"] = [("" if s else ("area ratio outside the limits" if not a else why.get(g, "no overlap of flow and hydrology")))
                   for g, a, s in zip(G.gauge_id, G.accepted, G.seasons)]
    G.to_csv(OUT + "_gauges.csv", index=False)
    j.rename(columns={"gauge_id": "gauge", "area_in_ha": "area_ha"}).to_csv(OUT + "_catch.csv.gz", index=False)
    print(f"training table: {T.gauge.nunique()} gauges, {len(T)} gauge-seasons, water years {int(T.wy.min())}-{int(T.wy.max())}; "
          f"by season {T.s.value_counts().sort_index().to_dict()}", flush=True)
    print("by basin (gauges, gauge-seasons):")
    print(T.groupby("basin").agg(gauges=("gauge", "nunique"), n=("y", "size"), median_log_bf=("y", "median"), median_rain=("p0", "median")).round(2).to_string())
    print("gauges without a row, by reason:")
    print(G[G.seasons == 0].reason.value_counts().to_string())
    imp = T[(T.inc_mm > T.p0 * 1.0) & (T.s > 0)]
    print(f"check: dry-season baseflow above the season's rain in {len(imp)} gauge-seasons at {imp.gauge.nunique()} gauges "
          f"(possible where the monsoon's water drains later; large excess means a faulty record)")


if __name__ == "__main__":
    main()
