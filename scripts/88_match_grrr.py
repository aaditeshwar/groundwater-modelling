"""Place Google's GRRR reanalysis outlets on the MWS graph of one basin, and compare GRRR with CWC at the gauges.

GRRR outlets (data/raw/streamflow/grrr/outlets_box.csv, from script 78) are HydroBASINS sub-basin outlets. For
each outlet inside the basin: the catchment area is read off the single-flow raster (largest value within 500 m),
and the outlet is matched to the MWS on the routing chain (script 86) within 5 km whose drainage area is closest in
log terms (flag ok / check / poor by the ratio, as in script 81). Then GRRR daily flow (parquet parts, 2015-2026) is
summarised per outlet: mean flow, Jan-May mean (dry season), and per water year. Where a CWC gauge (script 81/87)
and a GRRR outlet sit within 5 km and their catchments agree within 25%, the two records are compared on the days
both have: ratio of means, ratio of dry-season means, and correlation of log flows.

    python3 scripts/88_match_grrr.py --root /mnt/act4d/core_stack_data --basin 04
Needs basin_<code>_mws_outlets.csv (83), basin_<code>_mws_links_rw.csv (86), basin_<code>_gauges_mws.csv (81),
and basin_<code>_baseflow_daily.csv.gz (87) for the comparison.
Output: data/interim/basin_<code>_grrr_mws.csv, basin_<code>_grrr_vs_cwc.csv, basin_<code>_grrr_summary.txt
"""
import argparse
import importlib.util
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import pyarrow.parquet as pq
import pyogrio

import settings

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("m83", ROOT / "scripts" / "83_raster_outlets.py")
m83 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m83)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=settings.ACT4D_ROOT)
    ap.add_argument("--basin", default="04")
    ap.add_argument("--radius-km", type=float, default=5.0)
    # --hybas (2 Jan 2027): a HydroBASINS level-12 table (csv, or any file pyogrio reads) with HYBAS_ID and UP_AREA.
    # WHY: GRRR outlets are HydroBASINS outlets, and the raster reading at the point cannot tell a small side sub-basin
    # from the main river beside it (Krishna: outlets paired to gauges carried 0.001-0.004 of the river's flow). With
    # the table, the outlet's catchment is GRRR's own upstream area and the raster reading is kept only as a check.
    ap.add_argument("--hybas", default="")
    a = ap.parse_args()
    R, I = Path(a.root), ROOT / "data" / "interim"
    tag = f"basin_{a.basin}"
    G = ROOT / "data" / "raw" / "streamflow" / "grrr"

    lk = pd.read_csv(I / f"{tag}_mws_links_rw.csv", dtype={"uid": str})
    ol = pd.read_csv(I / f"{tag}_mws_outlets.csv", dtype={"uid": str})
    scale = float(np.nanmedian(ol.outlet_value / ol.raster_drainage_km2))
    M = m83.Mosaic(sorted((R / m83.CA_DIR).glob("*.tif")))
    g = pyogrio.read_dataframe(R / "base_layers" / "Microwatershed_v2_with_details.fgb", columns=["uid"])
    g["uid"] = g.uid.astype(str)
    g = g[g.uid.isin(set(lk.uid))].dissolve("uid", as_index=False).to_crs("EPSG:32643")
    g = g.merge(lk[["uid", "drainage_km2", "raster_drainage_km2"]], on="uid")
    chain = g[g.drainage_km2 >= 0.5 * g.raster_drainage_km2]

    o = pd.read_csv(G / "outlets_box.csv")
    lat = next(c for c in o.columns if c.lower().startswith("lat"))
    lon = next(c for c in o.columns if c.lower().startswith("lon"))
    gid = next(c for c in o.columns if "id" in c.lower())
    o = gpd.GeoDataFrame(o, geometry=gpd.points_from_xy(o[lon], o[lat]), crs="EPSG:4326").to_crs(g.crs)
    o = gpd.sjoin(o, g[["geometry"]], predicate="within", how="inner")
    o = o[~o.index.duplicated()].drop(columns="index_right")
    print(f"GRRR outlets in the basin: {len(o)}", flush=True)

    def catch(x, y, rad=500):
        r, c = M.rc(x, y)
        k = int(round(rad / 30))
        arr, _ = M.read_rc(r - k, r + k + 1, c - k, c + k + 1)
        return np.nanmax(arr) / scale if np.isfinite(arr).any() else np.nan
    o["raster_catch_km2"] = [catch(x, y) for x, y in zip(o[lon], o[lat])]
    if a.hybas:
        hb = pd.read_csv(a.hybas) if a.hybas.endswith(".csv") else pyogrio.read_dataframe(a.hybas, read_geometry=False)
        hb.columns = [c.upper() for c in hb.columns]
        up = hb.drop_duplicates("HYBAS_ID").set_index(hb.drop_duplicates("HYBAS_ID").HYBAS_ID.astype("int64")).UP_AREA
        key = pd.to_numeric(o[gid].astype(str).str.extract(r"(\d{6,})")[0], errors="coerce")
        o["raster_check_km2"] = o.raster_catch_km2
        o["up_area_km2"] = key.map(up).values
        print(f"--hybas: {int(o.up_area_km2.notna().sum())} of {len(o)} outlets with an upstream area; raster/upstream "
              f"ratio median {(o.raster_check_km2 / o.up_area_km2).median():.2f}, within 0.8-1.25 for "
              f"{int((o.raster_check_km2 / o.up_area_km2).between(0.8, 1.25).sum())}", flush=True)
        o["raster_catch_km2"] = o.up_area_km2.where(o.up_area_km2.notna(), o.raster_catch_km2)  # used for pairing below

    rows = []
    for i, p in o.iterrows():
        d = chain.distance(p.geometry)
        near = chain.assign(dist_km=d / 1000)[d <= a.radius_km * 1000]
        A = p.raster_catch_km2
        if near.empty or not np.isfinite(A) or A <= 0:
            rows.append({"gauge_id": p[gid], "uid": None, "flag": "no match"})
            continue
        near = near.assign(score=np.abs(np.log(near.raster_drainage_km2 / A)))
        b = near.sort_values(["score", "dist_km"]).iloc[0]
        ratio = b.raster_drainage_km2 / A
        rows.append({"gauge_id": p[gid], "uid": b.uid, "dist_km": round(b.dist_km, 2), "mws_drainage_km2": b.raster_drainage_km2,
                     "ratio": ratio, "flag": "ok" if 0.7 <= ratio <= 1.43 else ("check" if 0.5 <= ratio <= 2 else "poor")})
    mt = pd.DataFrame(rows)
    o = o.drop(columns="geometry").merge(mt, left_on=gid, right_on="gauge_id", how="left")

    # GRRR flows for the basin's outlets
    ids = set(o.gauge_id)
    parts = []
    for f in sorted(G.glob("reanalysis_*part*.parquet")):
        t = pq.read_table(f, filters=[("gauge_id", "in", list(ids))]).to_pandas()
        if len(t):
            parts.append(t)
    Q = pd.concat(parts, ignore_index=True)
    Q["month"] = Q.time.dt.month
    st = Q.groupby("gauge_id").agg(q_mean=("streamflow", "mean"), days=("streamflow", "size"))
    st["q_dry_mean"] = Q[Q.month.isin([1, 2, 3, 4, 5])].groupby("gauge_id").streamflow.mean()
    st["q_novmay_mean"] = Q[Q.month.isin([11, 12, 1, 2, 3, 4, 5])].groupby("gauge_id").streamflow.mean()
    o = o.merge(st, left_on="gauge_id", right_index=True, how="left")
    o["q_novmay_mm"] = o.q_novmay_mean * 86.4 * 212 / o.raster_catch_km2  # Nov-May (212 days), mm over the catchment
    o["q_mm_yr"] = o.q_mean * 86.4 * 365.25 / o.raster_catch_km2
    o.to_csv(I / f"{tag}_grrr_mws.csv", index=False)

    # CWC vs GRRR where both measure the same river
    L = [f"{tag}: GRRR outlets {len(o)}; match flags {o.flag.value_counts().to_dict()}",
         f"GRRR catchments (raster) km2: median {o.raster_catch_km2.median():.0f}, max {o.raster_catch_km2.max():.0f}; "
         f"mean runoff mm/yr median {o.q_mm_yr.median():.0f}"]
    cw = I / f"{tag}_baseflow_daily.csv.gz"
    gg = pd.read_csv(I / f"{tag}_gauges_mws.csv")
    if cw.exists():
        C = pd.read_csv(cw, parse_dates=["date"])
        gp = gpd.GeoDataFrame(gg, geometry=gpd.points_from_xy(gg.longitude, gg.latitude), crs="EPSG:4326").to_crs(g.crs)
        op = gpd.GeoDataFrame(o, geometry=gpd.points_from_xy(o[lon], o[lat]), crs="EPSG:4326").to_crs(g.crs)
        comp = []
        for _, s in gp.iterrows():
            Ac = s.get("raster_catch_km2", np.nan)
            d = op.distance(s.geometry)
            c = op.assign(dist_km=d / 1000)[(d <= a.radius_km * 1000)]
            if not np.isfinite(Ac) or c.empty:
                continue
            c = c.assign(r=c.raster_catch_km2 / Ac)
            c = c[c.r.between(0.8, 1.25)]
            if c.empty:
                continue
            b = c.assign(s_=np.abs(np.log(c.r))).sort_values(["s_", "dist_km"]).iloc[0]
            x = C[C.gauge == s.stationCode].set_index("date").q_m3s.dropna()
            y = Q[Q.gauge_id == b.gauge_id].set_index("time").streamflow
            j = pd.concat([x.rename("cwc"), y.rename("grrr")], axis=1, join="inner").dropna()
            if len(j) < 60:
                continue
            dry = j[j.index.month.isin([1, 2, 3, 4, 5])]
            pos = j[(j.cwc > 0) & (j.grrr > 0)]
            comp.append(dict(stationCode=s.stationCode, stationName=s.stationName, river=s.river, gauge_id=b.gauge_id,
                             dist_km=round(b.dist_km, 2), area_ratio=round(b.r, 3), share_above_dams=s.share_above_dams,
                             days=len(j), cwc_mean=j.cwc.mean(), grrr_mean=j.grrr.mean(), ratio_mean=j.grrr.mean() / j.cwc.mean(),
                             cwc_dry=dry.cwc.mean(), grrr_dry=dry.grrr.mean(),
                             ratio_dry=dry.grrr.mean() / dry.cwc.mean() if len(dry) and dry.cwc.mean() > 0 else np.nan,
                             r_log=np.corrcoef(np.log(pos.cwc), np.log(pos.grrr))[0, 1] if len(pos) > 30 else np.nan))
        V = pd.DataFrame(comp)
        V.to_csv(I / f"{tag}_grrr_vs_cwc.csv", index=False)
        if len(V):
            L += ["", f"CWC gauges paired with a GRRR outlet: {len(V)}",
                  f"GRRR/CWC mean flow: median {V.ratio_mean.median():.2f}; dry season: median {V.ratio_dry.median():.2f}; "
                  f"log-flow correlation median {V.r_log.median():.2f}",
                  V.sort_values("share_above_dams").round(3).to_string(index=False)]
    (I / f"{tag}_grrr_summary.txt").write_text("\n".join(L))
    print("\n".join(L))


if __name__ == "__main__":
    main()
