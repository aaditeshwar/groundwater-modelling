"""Why do drainage chains in the connectivity layer stop short? Diagnose the 'sinks' of one basin (read-only).

A sink is a basin MWS whose downstream is blank or outside the basin. A large basin should have one real sink (its
outlet) plus a few internal (closed) ones; script 81 found hundreds in the Krishna, each with at most ~3,900 km2
upstream. This script describes them so that a rule for joining the chains can be chosen:
  * watershed codes (basin table) and wsconc (MWS layer) of each sink, and how many sinks each watershed has;
  * the MWS touching each sink that are not upstream of it, with their drainage area and codes;
  * a listing of the mount's base layers (to find a DEM, stream-order or drainage-line layer);
  * a map of drainage area with the sinks marked.

    python3 scripts/82_diagnose_sinks.py --root /mnt/act4d/core_stack_data --basin 04
Needs data/interim/basin_<code>_mws_drainage.csv from script 81.
Output: data/interim/basin_<code>_sinks.csv, basin_<code>_sinks_summary.txt, basin_<code>_sinks_map.png,
        basin_<code>_mount_listing.txt
"""
import argparse
import os
import sqlite3
from collections import defaultdict
from pathlib import Path

import geopandas as gpd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import pyogrio

import settings

ROOT = Path(__file__).resolve().parents[1]


def listing(R, out):
    """Two levels of base_layers/ and original/ with file sizes; names only, nothing is opened."""
    lines = []
    for top in ["base_layers", "original"]:
        for dp, dn, fn in os.walk(R / top):
            depth = len(Path(dp).relative_to(R).parts)
            if depth > 4:
                dn[:] = []
                continue
            lines.append(f"{Path(dp).relative_to(R)}/")
            for f in sorted(fn)[:40]:
                try:
                    sz = (Path(dp) / f).stat().st_size / 1e6
                except OSError:
                    sz = float("nan")
                lines.append(f"    {f}  {sz:,.1f} MB")
            if len(fn) > 40:
                lines.append(f"    ... {len(fn) - 40} more files")
    out.write_text("\n".join(lines))
    print(f"mount listing: {len(lines)} lines -> {out}", flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=settings.ACT4D_ROOT)
    ap.add_argument("--basin", default="04")
    a = ap.parse_args()
    R, I = Path(a.root), ROOT / "data" / "interim"
    tag = f"basin_{a.basin}"
    listing(R, I / f"{tag}_mount_listing.txt")

    dr = pd.read_csv(I / f"{tag}_mws_drainage.csv", dtype={"uid": str, "downstream": str})
    dr["downstream"] = dr.downstream.fillna("")
    inb = set(dr.uid)
    con = sqlite3.connect(f"file:{R / 'base_layers/basins/pan_india_basins.gpkg'}?mode=ro", uri=True)
    wc = pd.read_sql("select mws_uid as uid, watershed_code from tehsil_subbasin_mws where bacode = ?", con, params=(a.basin,))
    con.close()
    wc["uid"] = wc.uid.astype(str)
    wc = wc.groupby("uid").watershed_code.agg(lambda s: ";".join(sorted(set(map(str, s)))))
    dr["watershed_code"] = dr.uid.map(wc)

    fgb = R / "base_layers" / "Microwatershed_v2_with_details.fgb"
    g = pyogrio.read_dataframe(fgb, columns=["uid", "wsconc"])
    g["uid"] = g.uid.astype(str)
    g = g[g.uid.isin(inb)].dissolve("uid", as_index=False, aggfunc="first").to_crs("EPSG:32643")
    print(f"polygons: {len(g)} of {len(inb)} basin MWS", flush=True)
    dr = dr.merge(g[["uid", "wsconc"]], on="uid", how="left")

    # upstream sets (within the basin), to exclude upstream neighbours
    ups = defaultdict(list)
    for u, v in zip(dr.uid, dr.downstream):
        ups[v].append(u)

    def upstream_set(u):
        s, st = set(), [u]
        while st:
            x = st.pop()
            for y in ups.get(x, ()):
                if y not in s:
                    s.add(y)
                    st.append(y)
        return s

    sinks = dr[~dr.downstream.isin(inb)].copy()
    sinks["kind"] = np.where(sinks.downstream == "", "blank", "outside basin")
    gi = g.set_index("uid")
    gb = g.copy()
    gb["geometry"] = gb.buffer(30)  # 30 m: polygons that share an edge
    nb = gpd.sjoin(gb[gb.uid.isin(sinks.uid)][["uid", "geometry"]], g[["uid", "geometry"]].rename(columns={"uid": "nb"}),
                   predicate="intersects")
    nb = nb[nb.uid != nb.nb]
    dmap = dr.set_index("uid")
    rows = []
    for u, grp in nb.groupby("uid"):
        upset = upstream_set(u)
        cand = [n for n in grp.nb if n not in upset]
        c = dmap.loc[cand].sort_values("drainage_km2", ascending=False) if cand else None
        cen = gi.loc[u].geometry.centroid
        rows.append(dict(uid=u, n_touching=len(grp), n_not_upstream=len(cand),
                         top_nb=",".join(c.index[:3]) if cand else "",
                         top_nb_drainage=",".join(f"{x:.0f}" for x in c.drainage_km2[:3]) if cand else "",
                         top_nb_watershed=",".join(map(str, c.watershed_code[:3])) if cand else "",
                         x=cen.x, y=cen.y))
    sinks = sinks.merge(pd.DataFrame(rows), on="uid", how="left")
    pt = gpd.GeoSeries(gpd.points_from_xy(sinks.x, sinks.y), crs="EPSG:32643").to_crs("EPSG:4326")
    sinks["lon"], sinks["lat"] = pt.x.round(4), pt.y.round(4)
    sinks = sinks.drop(columns=["x", "y"]).sort_values("drainage_km2", ascending=False)
    sinks.to_csv(I / f"{tag}_sinks.csv", index=False)

    # how sinks sit within watersheds
    ws = dr.groupby("watershed_code").agg(n_mws=("uid", "size"), km2=("area_ha", lambda s: s.sum() / 100))
    ws["n_sinks"] = sinks.groupby("watershed_code").size().reindex(ws.index).fillna(0).astype(int)
    top_in_ws = dr.loc[dr.groupby("watershed_code").drainage_km2.idxmax(), "uid"]
    lines = [f"{tag}: {len(dr)} MWS, {len(sinks)} sinks ({(sinks.kind == 'blank').sum()} blank downstream, "
             f"{(sinks.kind != 'blank').sum()} downstream outside the basin)",
             f"watershed codes: {len(ws)}; with 0 sinks {(ws.n_sinks == 0).sum()}, 1 sink {(ws.n_sinks == 1).sum()}, "
             f">1 sink {(ws.n_sinks > 1).sum()}",
             f"watershed area km2: median {ws.km2.median():.0f}, max {ws.km2.max():.0f}",
             f"sinks that are the largest-drainage MWS of their watershed: {sinks.uid.isin(set(top_in_ws)).sum()}",
             f"sink drainage km2: median {sinks.drainage_km2.median():.0f}, max {sinks.drainage_km2.max():.0f}",
             f"sinks with no touching MWS outside their own upstream set: {(sinks.n_not_upstream == 0).sum()}",
             f"wsconc examples: {dr.wsconc.dropna().astype(str).head(5).tolist()}",
             f"watershed_code examples: {dr.watershed_code.dropna().head(5).tolist()}",
             "", "largest sinks:", sinks.head(25).to_string(index=False)]
    (I / f"{tag}_sinks_summary.txt").write_text("\n".join(lines))
    print("\n".join(lines[:9]), flush=True)

    g = g.merge(dr[["uid", "drainage_km2"]], on="uid")
    fig, ax = plt.subplots(figsize=(9, 9))
    g.plot(column=np.log10(g.drainage_km2), cmap="Blues", ax=ax, linewidth=0)
    gs = g[g.uid.isin(sinks.uid)]
    gs.centroid.plot(ax=ax, color="crimson", markersize=6)
    ax.set_title(f"{tag}: drainage area (log10 km2, darker = larger); red = chain ends ({len(sinks)})", loc="left")
    ax.set_axis_off()
    fig.savefig(I / f"{tag}_sinks_map.png", dpi=150, bbox_inches="tight")
    print(f"written: {tag}_sinks.csv, _sinks_summary.txt, _sinks_map.png", flush=True)


if __name__ == "__main__":
    main()
