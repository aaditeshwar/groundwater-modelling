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
    ap.add_argument("--links", default=None, help="links csv (uid, downstream, source); default: basin_<code>_mws_links.csv from 83 if present")
    ap.add_argument("--links-mode", choices=["add", "replace"], default="add",
                    help="add: add the file's raster links to the connectivity layer; replace: use only the file's links")
    a = ap.parse_args()
    R, I = Path(a.root), ROOT / "data" / "interim"

    con = sqlite3.connect(f"file:{R / 'base_layers/basins/pan_india_basins.gpkg'}?mode=ro", uri=True)
    b = pd.read_sql("select mws_uid as uid, sbcode, area_in_ha from tehsil_subbasin_mws where bacode = ?", con, params=(a.basin,))
    con.close()
    b["uid"] = b.uid.astype(str)
    b = b.groupby(["uid", "sbcode"], as_index=False).area_in_ha.max()  # rows repeat the whole MWS for every tehsil it touches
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
    # drainage graph: edges v -> u from both the downstream field and the upstream lists (the two can disagree)
    import ast
    down = dict(zip(cv.uid, cv.downstream.astype(str)))
    nodes = set(cv.uid)
    succ = defaultdict(set)
    n_down = n_up = 0
    for u, d in down.items():
        if d in nodes and d != u:
            succ[u].add(d)
            n_down += 1
    for u, s_up in zip(cv.uid, cv.upstream):
        try:
            vs = ast.literal_eval(s_up) if isinstance(s_up, str) and s_up.startswith("[") else []
        except (ValueError, SyntaxError):
            vs = []
        for v in vs:
            v = str(v)
            if v in nodes and v != u:
                n_up += (u not in succ[v])
                succ[v].add(u)
    lf = Path(a.links) if a.links else ROOT / "data" / "interim" / f"basin_{a.basin}_mws_links.csv"
    if lf.exists():  # mended links: script 83 (raster, mode add) or 85 (drainage lines, mode replace)
        lk = pd.read_csv(lf, dtype=str).fillna("")
        lk = lk[lk.downstream != ""]
        if a.links_mode == "replace":
            succ = defaultdict(set)
            nodes |= set(lk.uid) | set(lk.downstream)
        else:
            lk = lk[lk.source == "raster"]
        for u, d in zip(lk.uid, lk.downstream):
            if d != u:
                succ[u].add(d)
        print(f"links from {lf.name} ({a.links_mode}): {len(lk)}", flush=True)
    multi = sum(len(x) > 1 for x in succ.values())
    print(f"graph: {n_down} downstream links, {n_up} more from upstream lists; {multi} MWS with more than one downstream", flush=True)
    # strongly connected components (iterative Tarjan), so loops are merged instead of dropped
    index, low, onst, comp, st, cnt = {}, {}, set(), {}, [], [0]
    for root in nodes:
        if root in index:
            continue
        work = [(root, iter(succ.get(root, ())))]
        index[root] = low[root] = cnt[0]; cnt[0] += 1; st.append(root); onst.add(root)
        while work:
            v, it = work[-1]
            for w in it:
                if w not in index:
                    index[w] = low[w] = cnt[0]; cnt[0] += 1; st.append(w); onst.add(w)
                    work.append((w, iter(succ.get(w, ()))))
                    break
                if w in onst:
                    low[v] = min(low[v], index[w])
            else:
                work.pop()
                if work:
                    low[work[-1][0]] = min(low[work[-1][0]], low[v])
                if low[v] == index[v]:
                    while True:
                        w = st.pop(); onst.discard(w); comp[w] = v
                        if w == v:
                            break
    csize = pd.Series(comp).value_counts()
    print(f"components: {len(csize)}; loops (components of >1 MWS): {(csize > 1).sum()}, holding {csize[csize > 1].sum()} MWS; largest {csize.max()}", flush=True)
    carea = defaultdict(float)
    for u in nodes:
        carea[comp[u]] += area.get(u, 0)
    csucc = defaultdict(set)
    for v, ws in succ.items():
        for w in ws:
            if comp[v] != comp[w]:
                csucc[comp[v]].add(comp[w])
    # a component draining to several: split its area equally among them (rare; reported above)
    indeg = defaultdict(int)
    for c, ws in csucc.items():
        for w in ws:
            indeg[w] += 1
    cacc = dict(carea)
    q = [c for c in carea if indeg[c] == 0]
    while q:
        c = q.pop()
        ws = csucc.get(c, ())
        for w in ws:
            cacc[w] += cacc[c] / len(ws)
            indeg[w] -= 1
            if indeg[w] == 0:
                q.append(w)
    acc = {u: cacc[comp[u]] for u in nodes}
    drain = pd.DataFrame({"uid": sorted(uids)})
    drain["sbcode"] = drain.uid.map(sb)
    drain["area_ha"] = drain.uid.map(area)
    drain["drainage_km2"] = drain.uid.map(acc) / 100
    drain["downstream"] = drain.uid.map(down)
    drain.to_csv(I / f"basin_{a.basin}_mws_drainage.csv", index=False)
    print("drainage area of the basin's largest MWS (km2):", round(drain.drainage_km2.max()),
          "| basin area, each MWS once (km2):", round(b.drop_duplicates("uid").area_in_ha.sum() / 100), flush=True)
    print(drain.sort_values("drainage_km2").tail(5).to_string(index=False), flush=True)

    # polygons of the basin (the whole layer is read once without attributes, then cut to the basin)
    gb = pyogrio.read_dataframe(fgb, columns=["uid"])
    gb["uid"] = gb.uid.astype(str)
    gb = gb[gb.uid.isin(uids)].to_crs("EPSG:32643")
    gb = gb.merge(drain[["uid", "drainage_km2"]], on="uid")
    # where script 83 has run, match on the catchment raster's drainage area at each MWS outlet (independent of
    # any graph) and read each gauge's and dam's catchment straight off the raster
    of = ROOT / "data" / "interim" / f"basin_{a.basin}_mws_outlets.csv"
    sample = None
    if of.exists():
        import importlib.util
        sp_ = importlib.util.spec_from_file_location("m83", ROOT / "scripts" / "83_raster_outlets.py")
        m83 = importlib.util.module_from_spec(sp_)
        sp_.loader.exec_module(m83)
        ol = pd.read_csv(of, dtype={"uid": str})
        rd = dict(zip(ol.uid, ol.raster_drainage_km2))
        gb["graph_drainage_km2"] = gb.drainage_km2
        gb["drainage_km2"] = gb.uid.map(rd).fillna(gb.drainage_km2)
        scale = float(np.nanmedian(ol.outlet_value / ol.raster_drainage_km2))
        M = m83.Mosaic(sorted((Path(a.root) / m83.CA_DIR).glob("*.tif")))
        print(f"matching on raster drainage at MWS outlets ({of.name}); raster scale {scale:.4g} per km2", flush=True)

        def sample(lon, lat, radii=(300,), min_km2=0.0):
            """Largest catchment area (km2) near each point: the river cell beside a gauge or dam. The search widens
            through `radii` (m) while the value stays below min_km2 (a gauge placed off its river). Returns values and
            the radius used."""
            vals, used, cell = [], [], []
            for x, y in zip(lon, lat):
                r, c = M.rc(x, y)
                v, rad, xy = np.nan, radii[0], (np.nan, np.nan)
                for rad in radii:
                    k = max(1, int(round(rad / 30)))
                    arr, _ = M.read_rc(r - k, r + k + 1, c - k, c + k + 1)
                    if np.isfinite(arr).any():
                        i, j = np.unravel_index(np.nanargmax(arr), arr.shape)
                        v, xy = arr[i, j] / scale, M.xy(r - k + i, c - k + j)
                    if np.isfinite(v) and v >= min_km2:
                        break
                vals.append(v)
                used.append(rad)
                cell.append(xy)
            sample.last_cells = cell
            return np.array(vals), np.array(used)
    import geopandas as gpd

    def match(pts, area_km2, label):
        pts = pts.to_crs(gb.crs)
        rows = []
        for i, p in pts.iterrows():
            d = gb.distance(p.geometry)
            near = gb.assign(dist_km=d / 1000)[d <= a.radius_km * 1000]
            if "graph_drainage_km2" in near:  # only MWS on the routing chain: an MWS that merely clips the river has
                # the river's value at its outlet but little of the river's area upstream of it in the graph
                near = near[near.graph_drainage_km2 >= 0.5 * near.drainage_km2]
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
    if sample is not None:
        gp["raster_catch_km2"], _ = sample(gp.LONG_RIV.values, gp.LAT_RIV.values)
    md = match(gp, gp.CATCH_SKM.fillna(gp.get("raster_catch_km2", gp.CATCH_SKM)).to_dict(), "gdw_row")
    dams = gp[["GDW_ID", "DAM_NAME", "RIVER", "YEAR_DAM", "CAP_MCM", "CATCH_SKM", "LAT_RIV", "LONG_RIV"]
              + (["raster_catch_km2"] if "raster_catch_km2" in gp else [])].join(md)
    dams.to_csv(I / f"basin_{a.basin}_dams_mws.csv", index=False)
    print(f"dams in the basin: {len(dams)} (capacity {dams.CAP_MCM.sum():.0f} MCM); match flags {dams.flag.value_counts().to_dict()}", flush=True)

    # gauges (Krishna stations by the station list's basin column)
    st = pd.read_csv(a.stations)
    meta = pd.read_csv(ROOT / "config" / "cwc_stations.csv")
    st = st.merge(meta[["code", "river", "basin"]], left_on="stationCode", right_on="code", how="left")
    st = st[st.basin.astype(str).str.lower() == a.basin_name.lower()].reset_index(drop=True)
    nopos = st.longitude.isna() | st.latitude.isna()
    if nopos.any():  # a station without a position cannot be placed on a river (GUARDIAN: Akkihebbal, 30 Dec 2026)
        print(f"left out, no coordinates: {', '.join(st.stationCode[nopos].astype(str))}", flush=True)
        st = st[~nopos].reset_index(drop=True)
    sp = gpd.GeoDataFrame(st, geometry=gpd.points_from_xy(st.longitude, st.latitude), crs="EPSG:4326")
    area_col = next((c for c in st.columns if "catch" in c.lower()), None)
    if sample is not None:
        # CWC gauges sit on rivers of 100 km2 or more: widen the search if the point is off its river
        st["raster_catch_km2"], st["catch_search_m"] = sample(st.longitude.values, st.latitude.values,
                                                              radii=(300, 1000, 2500), min_km2=100)
        st["river_lon"], st["river_lat"] = zip(*sample.last_cells)
        area_col = area_col or "raster_catch_km2"
    mg = match(sp, (st[area_col] if area_col else pd.Series(np.nan, index=st.index)).to_dict(), "row")
    gauges = st.drop(columns="geometry", errors="ignore").join(mg)
    gauges["method"] = "drainage match"
    if sample is not None:
        # a gauge on a tributary just above its mouth: no MWS outlet carries the tributary's area (the lowest MWS's
        # outlet lies on the main river), so take the MWS that holds the gauge's river cell
        bad = gauges.flag.isin(["poor", "check"]) & gauges.river_lon.notna()
        if bad.any():
            pts = gpd.GeoDataFrame(gauges[bad], geometry=gpd.points_from_xy(gauges.river_lon[bad], gauges.river_lat[bad]),
                                   crs="EPSG:4326").to_crs(gb.crs)
            hit = gpd.sjoin(pts, gb[["uid", "geometry", "drainage_km2", "graph_drainage_km2"]].rename(
                columns={"uid": "cell_uid", "drainage_km2": "cell_raster_km2", "graph_drainage_km2": "cell_graph_km2"}),
                predicate="within", how="left")
            hit = hit[~hit.index.duplicated()]
            ok = hit.cell_uid.notna()
            for i in hit.index[ok]:
                gauges.loc[i, ["uid", "drainage_km2"]] = [hit.at[i, "cell_uid"], round(hit.at[i, "cell_graph_km2"])]
                gauges.loc[i, "ratio"] = hit.at[i, "cell_graph_km2"] / gauges.at[i, "raster_catch_km2"]
                gauges.loc[i, "flag"] = "MWS holding the river cell"
                gauges.loc[i, "method"] = "river cell"
            print(f"gauges moved to the MWS holding their river cell: {int(ok.sum())}", flush=True)
    # upstream sets and regulation
    ups = defaultdict(list)
    for v, ws in succ.items():
        for w in ws:
            ups[w].append(v)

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
        reg.append((len(dd), round(share, 3), round(dd.CAP_MCM.sum(), 1), ", ".join(str(x) for x in dd.sort_values("CAP_MCM", ascending=False).DAM_NAME.fillna("unnamed").head(5))))
    gauges[["dams_upstream", "share_above_dams", "storage_upstream_mcm", "largest_dams"]] = pd.DataFrame(reg, index=gauges.index)
    gauges.to_csv(I / f"basin_{a.basin}_gauges_mws.csv", index=False)
    print(f"gauges: {len(gauges)}; match flags {gauges.flag.value_counts().to_dict()}", flush=True)
    print(gauges[["stationCode", "stationName", "river", "uid", "dist_km", "drainage_km2"]
                 + [c for c in ["raster_catch_km2", "catch_search_m", "ratio", "flag"] if c in gauges] + ["dams_upstream",
                  "share_above_dams", "storage_upstream_mcm"]].sort_values("drainage_km2").to_string(index=False))


if __name__ == "__main__":
    main()
