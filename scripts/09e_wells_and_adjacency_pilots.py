"""Two geometric inputs for the groundwater balance of the pilot micro-watersheds (MWS), from the MWS
polygons on the act4d NFS mount (base_layers/Microwatershed_v2_with_details.fgb):

1. Which MWS each observation well lies in, and how far it is from the MWS edge. The model is calibrated
   and tested against these wells (CGWB dug wells, ABY piezometers, India-WRIS stations).
2. Which MWS border each other (within --tol metres, default 25: the polygons are not snapped to each other), the
   length of their shared boundary and the distance between their centroids.
   Lateral groundwater flow between neighbours is computed by Darcy's law, Q = T x (h1 - h2) / d x boundary
   length, so it needs exactly these (the connectivity graph only has the surface-drainage neighbours).

Run in WSL from the groundwater-modelling folder, in the venv used for 09c/09d:
    python scripts/09e_wells_and_adjacency_pilots.py [--root /mnt/act4d/core_stack_data]

Inputs : data/interim/wells_active_all.csv (all active stations in India, readings 2017-2025; falls back
         on wells_near_pilots_active.csv),
         data/interim/mws_fortnight_pilots.csv.gz (pilot uids)
Outputs: data/interim/wells_mws_pilots.csv     wells inside pilot MWS: source, station_id, uid, dist_to_edge_m,
                                               lat, lon, well_type, well_depth_m
         data/interim/mws_adjacency_pilots.csv uid_a, uid_b, shared_m, centroid_dist_m (each pair once;
                                               neighbours outside the pilot set included, flagged)
         data/interim/mws_centroids_pilots.csv uid, lon, lat, area_ha, perimeter_m
         data/interim/mws_centroids_neighbours.csv  the same for neighbours outside the pilot set (their heads are
                                               set from the DEM, 09l)
"""
import settings  # .env: paths to the NFS mount, key files, SEFT
import argparse
import time
from pathlib import Path

import geopandas as gpd
import pandas as pd
import pyogrio

REPO = Path(__file__).resolve().parents[1]
OUT = REPO / "data" / "interim"
METRIC = "EPSG:7755"  # India LCC, metres


def log(m):
    print(time.strftime("%H:%M:%S"), m, flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=settings.ACT4D_ROOT)
    ap.add_argument("--tol", type=float, default=25.0, help="boundary tolerance in metres for neighbours")
    a = ap.parse_args()
    fgb = Path(a.root) / "base_layers" / "Microwatershed_v2_with_details.fgb"
    uids = set(pd.read_csv(OUT / "mws_fortnight_pilots.csv.gz", usecols=["uid"], dtype=str).uid)
    # all active stations in India (readings in 2017-2025); only those inside the pilot extent are kept
    wf = OUT / "wells_active_all.csv"
    if not wf.exists():
        wf = OUT / "wells_near_pilots_active.csv"
    wells = pd.read_csv(wf, dtype={"station_id": str})
    gw = gpd.GeoDataFrame(wells, geometry=gpd.points_from_xy(wells.lon, wells.lat), crs="EPSG:4326")

    log("reading MWS polygons around the pilots")
    where = "uid IN (%s)" % ",".join("'%s'" % u for u in uids)
    pil = pyogrio.read_dataframe(fgb, columns=["uid"], where=where)
    x0, y0, x1, y1 = pil.total_bounds
    pad = 0.1
    mws = pyogrio.read_dataframe(fgb, columns=["uid"], bbox=(x0 - pad, y0 - pad, x1 + pad, y1 + pad))
    mws["uid"] = mws.uid.astype(str)
    mws = mws.to_crs(METRIC)
    mws["geometry"] = mws.geometry.make_valid()
    log(f"{len(mws)} MWS in the pilot extent ({len(pil)} pilot MWS)")

    log("wells -> MWS")
    gw = gw.cx[x0 - pad:x1 + pad, y0 - pad:y1 + pad]
    j = gpd.sjoin(gw.to_crs(METRIC), mws[["uid", "geometry"]], how="inner", predicate="within")
    j = j[j.uid.isin(uids)]
    edge = mws.set_index("uid").geometry.boundary
    j["dist_to_edge_m"] = [p.distance(edge[u]) if isinstance(u, str) else None for p, u in zip(j.geometry, j.uid)]
    j["in_pilot"] = j.uid.isin(uids)
    j[["source", "station_id", "uid", "in_pilot", "dist_to_edge_m", "lat", "lon", "well_type", "well_depth_m"]] \
        .round(5).to_csv(
        OUT / "wells_mws_pilots.csv", index=False)
    log(f"{len(j)} active wells inside {j.uid.nunique()} pilot MWS")

    log(f"MWS adjacency (boundary tolerance {a.tol} m)")
    # 2026-12-22: the earlier version joined with predicate="touches" and measured the shared length as the
    # intersection of the two boundaries. MWS polygons are not snapped to each other (they overlap slightly or leave
    # slivers), so most neighbours were missed: a median of 2 neighbours per pilot MWS and 36% of its perimeter.
    # Now a neighbour is any MWS within a.tol metres, and the shared length is the part of the pilot MWS's own
    # boundary that lies within a.tol metres of the neighbour.
    p = mws[mws.uid.isin(uids)]
    pb = p[["uid", "geometry"]].copy()
    pb["geometry"] = pb.geometry.buffer(a.tol)
    pairs = gpd.sjoin(pb, mws[["uid", "geometry"]], how="inner", predicate="intersects", lsuffix="a", rsuffix="b")
    pairs = pairs[pairs.uid_a != pairs.uid_b]
    g = mws.set_index("uid").geometry
    g = g[~g.index.duplicated()]
    cen = g.centroid
    bnd = {u: g[u].boundary for u in p.uid}
    rows = []
    for ua, ub in zip(pairs.uid_a, pairs.uid_b):
        shared = bnd[ua].intersection(g[ub].buffer(a.tol)).length
        if shared >= 4 * a.tol:  # a corner contact (up to about 2 x tol) is not a shared boundary
            rows.append((ua, ub, round(shared, 1), round(cen[ua].distance(cen[ub]), 1), ub in uids))
    adj = pd.DataFrame(rows, columns=["uid_a", "uid_b", "shared_m", "centroid_dist_m", "b_in_pilot"])
    # pilot-pilot pairs once (mean of the two directions)
    pp = adj[adj.b_in_pilot].copy()
    pp["k1"], pp["k2"] = pp[["uid_a", "uid_b"]].min(axis=1), pp[["uid_a", "uid_b"]].max(axis=1)
    pp = pp.groupby(["k1", "k2"]).agg(shared_m=("shared_m", "mean"), centroid_dist_m=("centroid_dist_m", "first"))
    pp = pp.reset_index().rename(columns={"k1": "uid_a", "k2": "uid_b"}).assign(b_in_pilot=True)
    adj = pd.concat([pp, adj[~adj.b_in_pilot]], ignore_index=True)
    adj["shared_m"] = adj.shared_m.round(1)
    adj.to_csv(OUT / "mws_adjacency_pilots.csv", index=False)
    both = pd.concat([adj[["uid_a", "shared_m"]].rename(columns={"uid_a": "u"}),
                      adj[adj.b_in_pilot][["uid_b", "shared_m"]].rename(columns={"uid_b": "u"})])
    per = p.set_index("uid").geometry.length
    cover = both.groupby("u").shared_m.sum() / per.reindex(both.u.unique())
    nn = both.groupby("u").size()
    log(f"neighbours per pilot MWS: median {nn.median():.0f} (IQR {nn.quantile(.25):.0f}-{nn.quantile(.75):.0f}); "
        f"shared boundary / perimeter: median {cover.median():.2f}; pairs outside the pilot set "
        f"{(~adj.b_in_pilot).mean():.0%}")
    ext = sorted(set(adj.uid_b[~adj.b_in_pilot]))
    e = mws[mws.uid.isin(ext)].drop_duplicates("uid")
    ll = e.geometry.centroid.to_crs("EPSG:4326")
    pd.DataFrame({"uid": e.uid, "lon": ll.x.round(5), "lat": ll.y.round(5), "area_ha": (e.area / 1e4).round(2),
                  "perimeter_m": e.length.round(1)}).to_csv(OUT / "mws_centroids_neighbours.csv", index=False)
    log(f"{len(e)} neighbour MWS outside the pilot set written to mws_centroids_neighbours.csv")
    c = p.copy()
    ll = c.geometry.centroid.to_crs("EPSG:4326")
    pd.DataFrame({"uid": c.uid, "lon": ll.x.round(5), "lat": ll.y.round(5),
                  "area_ha": (c.area / 1e4).round(2), "perimeter_m": c.length.round(1)}).to_csv(
        OUT / "mws_centroids_pilots.csv", index=False)
    log(f"{len(adj)} neighbour pairs written; done")


if __name__ == "__main__":
    main()
