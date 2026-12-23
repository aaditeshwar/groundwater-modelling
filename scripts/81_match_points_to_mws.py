"""Place CWC gauges and dams (Global Dam Watch) on the micro-watersheds (MWS) of one river basin, by upstream area.

For every MWS of the basin (basin table on the mount) the drainage area is accumulated down the pan-India connectivity
layer (MWS area + all MWS upstream of it). A point is matched to the MWS, among those whose polygon lies within
--radius-km of it, whose accumulated area is closest (in log terms) to the point's reported catchment (GDW CATCH_SKM
for dams; India-WRIS / station list area when known, else the largest accumulated area nearby, i.e. the main river).
The match is flagged by the area ratio. For each gauge the dams upstream of it (their matched MWS in its upstream
set) give two regulation measures: the share of the gauge's drainage area above dams and the upstream storage.

    python3 scripts/81_match_points_to_mws.py --root /mnt/act4d/core_stack_data --basin 04 --basin-name Krishna \\
        --stations data/raw/streamflow/wris/basin_04/stations.csv --gdw data/raw/external/gdw/GDW_v1_0_shp.zip
Output: data/interim/basin_<code>_mws_drainage.csv  (uid, sbcode, area_ha, drainage_km2, downstream)
        data/interim/basin_<code>_gauges_mws.csv     (station, matched uid, distance, drainage area, ratio, flag,
                                                      dams upstream, share of area above dams, upstream storage MCM)
        data/interim/basin_<code>_dams_mws.csv       (GDW dam, matched uid, CATCH_SKM vs drainage area, flag)
"""
import argparse
import io
import sqlite3
import sys
import zipfile
from collections import defaultdict
from pathlib import Path

import numpy as np
import pandas as pd
import pyogrio

import settings

ROOT = Path(__file__).resolve().parents[1]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=settings.ACT4D_ROOT)
    ap.add_argument("--basin", default="04")
    ap.add_argument("--basin-name", default="Krishna")
    ap.add_argument("--stations", default=str(ROOT / "data/raw/streamflow/wris/basin_04/stations.csv"))
    ap.add_argument("--gdw", default=str(ROOT / "data/raw/external/gdw/GDW_v1_0_shp.zip"))
    ap.add_argument("--radius-km", type=float, default=5.0)
    a = ap.parse_args()
    R, I = Path(a.root), ROOT / "data" / "interim"

    con = sqlite3.connect(f"file:{R / 'base_layers/basins/pan_india_basins.gpkg'}?mode=ro", uri=True)
    b = pd.read_sql("select mws_uid as uid, sbcode, area_in_ha from tehsil_subbasin_mws where bacode = ?", con, params=(a.basin,))
    con.close()
    b["uid"] = b.uid.astype(str)
    b = b.groupby(["uid", "sbcode"], as_index=False).area_in_ha.sum()  # an MWS split over tehsils: add its parts
    sb = b.sort_values("area_in_ha").drop_duplicates("uid", keep="last").set_index("uid").sbcode
    uids = set(b.uid)
    print(f"basin {a.basin}: {len(uids)} MWS", flush=True)

    fgb = R / "base_layers" / "Microwatershed_v2_with_details.fgb"
    con_f = R / "original" / "pan_india" / "hydrological_boundaries" / "mws_connectivity_vector.geojson"
    cv = pyogrio.read_dataframe(con_f, columns=["uid", "downstream", "upstream"], read_geometry=False)
    cv["uid"] = cv.uid.astype(str)
    print(f"connectivity: {len(cv)} MWS (pan-India)", flush=True)
    m_all = pyogrio.read_dataframe(fgb, columns=["uid", "area_in_ha"], read_geometry=False)
    m_all["uid"] = m_all.uid.astype(str)
    area = m_all.groupby("uid").area_in_ha.sum()
    # accumulate drainage area downstream over the whole pan-India graph (so inflow from other basins counts)
    down = dict(zip(cv.uid, cv.downstream.astype(str)))
    acc = area.reindex(cv.uid).fillna(0).to_dict()
    indeg = defaultdict(int)
    for u, d in down.items():
        if d in acc:
            indeg[d] += 1
    stack = [u for u in acc if indeg[u] == 0]
    seen = 0
    while stack:
        u = stack.pop()
        seen += 1
        d = down.get(u)
        if d in acc:
            acc[d] += acc[u]
            indeg[d] -= 1
            if indeg[d] == 0:
                stack.append(d)
    if seen < len(acc):
        print(f"warning: {len(acc) - seen} MWS in loops of the connectivity graph were not accumulated", flush=True)
    drain = pd.DataFrame({"uid": sorted(uids)})
    drain["sbcode"] = drain.uid.map(sb)
    drain["area_ha"] = drain.uid.map(area)
    drain["drainage_km2"] = drain.uid.map(acc) / 100
    drain["downstream"] = drain.uid.map(down)
    drain.to_csv(I / f"basin_{a.basin}_mws_drainage.csv", index=False)
    print("drainage area of the basin's largest MWS (km2):", round(drain.drainage_km2.max()), flush=True)

    # polygons of the basin (the whole layer is read once without attributes, then cut to the basin)
    gb = pyogrio.read_dataframe(fgb, columns=["uid"])
    gb["uid"] = gb.uid.astype(str)
    gb = gb[gb.uid.isin(uids)].to_crs("EPSG:32643")
    gb = gb.merge(drain[["uid", "drainage_km2"]], on="uid")
    import geopandas as gpd

    def match(pts, area_km2, label):
        pts = pts.to_crs(gb.crs)
        rows = []
        for i, p in pts.iterrows():
            d = gb.distance(p.geometry)
            near = gb.assign(dist_km=d / 1000)[d <= a.radius_km * 1000]
            if near.empty:
                rows.append({label: i, "uid": None, "flag": "no MWS within radius"})
                continue
            A = area_km2.get(i, np.nan)
            if np.isfinite(A) and A > 0:
                near = near.assign(score=np.abs(np.log(near.drainage_km2 / A)))
                best = near.sort_values(["score", "dist_km"]).iloc[0]
                ratio = best.drainage_km2 / A
                flag = "ok" if 0.7 <= ratio <= 1.43 else ("check" if 0.5 <= ratio <= 2 else "poor")
            else:
                best = near.sort_values("drainage_km2").iloc[-1]
                ratio, flag = np.nan, "no reported area: largest drainage nearby"
            rows.append({label: i, "uid": best.uid, "dist_km": round(best.dist_km, 2),
                         "drainage_km2": round(best.drainage_km2), "reported_km2": A, "ratio": ratio, "flag": flag})
        return pd.DataFrame(rows).set_index(label)

    # dams
    z = zipfile.ZipFile(a.gdw)
    g = pd.read_csv(io.BytesIO(z.read("GDW_v1_0_shp/GDW_barriers_v1_0.txt")), sep=None, engine="python", encoding="latin-1")
    for c in ["CAP_MCM", "CATCH_SKM", "LAT_RIV", "LONG_RIV", "YEAR_DAM"]:
        g[c] = pd.to_numeric(g[c], errors="coerce").replace(-99, np.nan)
    x0, y0, x1, y1 = gb.to_crs("EPSG:4326").total_bounds
    g = g[g.COUNTRY.astype(str).str.contains("India") & g.LONG_RIV.between(x0, x1) & g.LAT_RIV.between(y0, y1)]
    gp = gpd.GeoDataFrame(g, geometry=gpd.points_from_xy(g.LONG_RIV, g.LAT_RIV), crs="EPSG:4326")
    inside = gpd.sjoin(gp, gb.to_crs("EPSG:4326")[["geometry"]], predicate="within", how="inner").index.unique()
    gp = gp.loc[inside]
    md = match(gp, gp.CATCH_SKM.to_dict(), "gdw_row")
    dams = gp[["GDW_ID", "DAM_NAME", "RIVER", "YEAR_DAM", "CAP_MCM", "CATCH_SKM", "LAT_RIV", "LONG_RIV"]].join(md)
    dams.to_csv(I / f"basin_{a.basin}_dams_mws.csv", index=False)
    print(f"dams in the basin: {len(dams)} (capacity {dams.CAP_MCM.sum():.0f} MCM); match flags {dams.flag.value_counts().to_dict()}", flush=True)

    # gauges (Krishna stations by the station list's basin column)
    st = pd.read_csv(a.stations)
    meta = pd.read_csv(ROOT / "config" / "cwc_stations.csv")
    st = st.merge(meta[["code", "river", "basin"]], left_on="stationCode", right_on="code", how="left")
    st = st[st.basin.astype(str).str.lower() == a.basin_name.lower()].reset_index(drop=True)
    sp = gpd.GeoDataFrame(st, geometry=gpd.points_from_xy(st.longitude, st.latitude), crs="EPSG:4326")
    area_col = next((c for c in st.columns if "catch" in c.lower()), None)
    mg = match(sp, (st[area_col] if area_col else pd.Series(np.nan, index=st.index)).to_dict(), "row")
    gauges = st.drop(columns="geometry", errors="ignore").join(mg)
    # upstream sets and regulation
    ups = defaultdict(list)
    for u, d in down.items():
        ups[d].append(u)

    def upstream(u):
        out, stack = set(), [u]
        while stack:
            v = stack.pop()
            if v in out:
                continue
            out.add(v)
            stack += ups.get(v, [])
        return out
    dam_u = dams.dropna(subset=["uid"])
    reg = []
    for r in gauges.itertuples():
        if not isinstance(r.uid, str):
            reg.append((0, np.nan, np.nan, ""))
            continue
        U = upstream(r.uid)
        dd = dam_u[dam_u.uid.isin(U)]
        above = set()
        for du in dd.uid:
            above |= upstream(du)
        share = sum(area.get(v, 0) for v in above) / max(sum(area.get(v, 0) for v in U), 1)
        reg.append((len(dd), round(share, 3), round(dd.CAP_MCM.sum(), 1), ", ".join(dd.sort_values("CAP_MCM", ascending=False).DAM_NAME.astype(str).head(5))))
    gauges[["dams_upstream", "share_above_dams", "storage_upstream_mcm", "largest_dams"]] = pd.DataFrame(reg, index=gauges.index)
    gauges.to_csv(I / f"basin_{a.basin}_gauges_mws.csv", index=False)
    print(f"gauges: {len(gauges)}; match flags {gauges.flag.value_counts().to_dict()}", flush=True)
    print(gauges[["stationCode", "stationName", "river", "uid", "dist_km", "drainage_km2", "dams_upstream",
                  "share_above_dams", "storage_upstream_mcm"]].sort_values("drainage_km2").to_string(index=False))


if __name__ == "__main__":
    main()
