"""Locator maps for a community: where its micro-watershed sits in the sub-basin, the river basin and the country.

Why: every use-case picture is for one micro-watershed (MWS). People first ask "where is this?". Three maps answer it,
from large to small: India with the river basin; the basin with the modelled sub-basin; the sub-basin with the MWS.

    python scripts/fig_locator.py [mws=18_44157] [basin=04] [sub=KRU] [basin_name=Krishna_basin] [sub_name=Upper_Krishna]
Inputs (CoRE base layers on the NFS mount, read only):
  base_layers/SOGE/gwra_2024.fgb                     CGWB assessment blocks of India (dissolved to the country outline)
  base_layers/Microwatershed_v2_with_details.fgb     MWS polygons
  data/interim/mws_fortnight_basin<basin>.csv.gz     the uids of the river basin
  data/interim/mws_centroids_pilots.csv              the uids of the sub-basin
Outputs: docs/figures/locator_<mws>_{india,basin,sub}.png (transparent background, no text baked in beyond a scale
         bar), docs/figures/locator_<mws>.json (bounds, areas, the MWS centroid) and the dissolved outlines in
         data/interim/locator_<sub>.gpkg so that a second MWS is quick.
The country outline is the union of CGWB's assessment blocks, not a boundary file of our own.
"""
import settings  # .env: paths to the NFS mount
import json
import sys
import time
from pathlib import Path

import geopandas as gpd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402
import pyogrio  # noqa: E402

import gisutil  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
ARGS = dict(a.split("=", 1) for a in sys.argv[1:] if "=" in a)
MWS, BASIN, SUB = ARGS.get("mws", "18_44157"), ARGS.get("basin", "04"), ARGS.get("sub", "KRU")
I, FIG = ROOT / "data/interim", ROOT / "docs/figures"
LAND, EDGE, BAS, SUBC, FOCUS = "#e9eef0", "#8a9aa2", "#9cc9e6", "#17618f", "#d9480f"


def log(m):
    print(time.strftime("%H:%M:%S"), m, flush=True)


def outlines():
    f = I / f"locator_{SUB}.gpkg"
    if f.exists():
        return {k: gpd.read_file(f, layer=k) for k in ("india", "basin", "sub")}
    base = Path(settings.ACT4D_ROOT) / "base_layers"
    log("reading the blocks of India")
    b = pyogrio.read_dataframe(base / "SOGE" / "gwra_2024.fgb", columns=[])
    b["geometry"] = b.geometry.buffer(0)
    india = gpd.GeoDataFrame(geometry=[b.geometry.union_all() if hasattr(b.geometry, "union_all")
                                       else b.geometry.unary_union], crs=b.crs).to_crs(4326)
    india["geometry"] = india.geometry.simplify(0.01)
    mf = base / "Microwatershed_v2_with_details.fgb"
    out = {"india": india}
    for key, uids in (("basin", pd.read_csv(ARGS.get("basin_fortnight", I / f"mws_fortnight_basin{BASIN}.csv.gz"), usecols=["uid"],
                                            dtype=str).uid.unique()),
                      ("sub", pd.read_csv(I / "mws_centroids_pilots.csv", usecols=["uid"], dtype=str).uid.unique())):
        log(f"reading {len(uids)} MWS polygons for the {key}")
        # read_in asks the country-wide file once per 400 uids, and each ask scans it: 164 scans for the Ganga. Where the
        # basin's MWS centres are known, one read by bounding box (the file has a spatial index) and a filter by uid
        # give the same polygons much faster.
        cen = I / f"mws_centres_basin{BASIN}.csv"
        m = None
        if key == "basin" and cen.exists() and len(uids) > 5000:
            try:
                c = pd.read_csv(cen, dtype={"uid": str})
                box = (c.lon.min() - 0.3, c.lat.min() - 0.3, c.lon.max() + 0.3, c.lat.max() + 0.3)
                m = gpd.read_file(mf, bbox=box, columns=["uid"])
                m = m[m.uid.astype(str).isin(set(uids))].to_crs(4326)
                log(f"  one read by bounding box: {len(m)} of {len(uids)} polygons")
                if len(m) < 0.98 * len(uids):
                    m = None
            except Exception as e:  # noqa: BLE001
                log(f"  bounding-box read failed ({type(e).__name__}: {e}); reading by uid")
                m = None
        if m is None:
            m = gisutil.read_in(mf, uids, columns=["uid"]).to_crs(4326)
        m["geometry"] = m.geometry.buffer(0)
        # MWS polygons tile the basin without overlap, so the coverage union (edges shared by two polygons are dropped)
        # gives the outline faster than the general union; slivers and small overlaps are closed by the buffer step
        # below either way
        try:
            import shapely
            u = shapely.coverage_union_all(m.geometry.values)
            if u.is_empty or not u.is_valid:
                u = u.buffer(0)
            log(f"  coverage union used for the {key}")
        except Exception as e:  # noqa: BLE001  (older shapely, or polygons that do not form a coverage)
            log(f"  coverage union failed ({type(e).__name__}); general union instead")
            u = m.geometry.union_all() if hasattr(m.geometry, "union_all") else m.geometry.unary_union
        g = gpd.GeoDataFrame(geometry=[u], crs=4326)
        # closes slivers between MWS. The outline is simplified first (0.001 deg, about 100 m): on the Ganga's 65,436
        # polygons the buffer of the unsimplified outline ran for over 30 minutes (31 Dec 2026); read and union took 10.
        g["geometry"] = g.geometry.simplify(0.001).buffer(0.004).buffer(-0.004).simplify(0.004)
        out[key] = g
    for k, g in out.items():
        g.to_file(f, layer=k, driver="GPKG")
    return out


def frame(ax, g, pad=0.04):
    x0, y0, x1, y1 = g.total_bounds
    dx, dy = (x1 - x0) * pad, (y1 - y0) * pad
    ax.set_xlim(x0 - dx, x1 + dx)
    ax.set_ylim(y0 - dy, y1 + dy)
    ax.set_aspect(1 / abs(__import__("math").cos(__import__("math").radians((y0 + y1) / 2))))
    ax.axis("off")


def save(fig, name):
    fig.savefig(FIG / name, dpi=200, transparent=True, bbox_inches="tight", pad_inches=0.02)
    plt.close(fig)
    log(f"written {name}")


def main():
    o = outlines()
    base = Path(settings.ACT4D_ROOT) / "base_layers"
    m = pyogrio.read_dataframe(base / "Microwatershed_v2_with_details.fgb", where=gisutil.where_in([MWS]),
                               columns=["uid"]).to_crs(4326)
    if m.empty:
        sys.exit(f"MWS {MWS} not found")
    c = m.geometry.iloc[0].centroid
    # 1. India with the basin and the sub-basin
    fig, ax = plt.subplots(figsize=(3.2, 3.6))
    o["india"].plot(ax=ax, color=LAND, edgecolor=EDGE, linewidth=0.5)
    o["basin"].plot(ax=ax, color=BAS, edgecolor="none")
    o["sub"].plot(ax=ax, color=SUBC, edgecolor="none")
    ax.plot(c.x, c.y, "o", ms=4, color=FOCUS, mec="white", mew=0.6)
    frame(ax, o["india"], 0.02)
    save(fig, f"locator_{MWS}_india.png")
    # 2. the basin with the sub-basin
    fig, ax = plt.subplots(figsize=(3.2, 2.4))
    o["india"].plot(ax=ax, color=LAND, edgecolor="none")
    o["basin"].plot(ax=ax, color=BAS, edgecolor=EDGE, linewidth=0.4)
    o["sub"].plot(ax=ax, color=SUBC, edgecolor="none")
    ax.plot(c.x, c.y, "o", ms=5, color=FOCUS, mec="white", mew=0.7)
    frame(ax, o["basin"])
    save(fig, f"locator_{MWS}_basin.png")
    # 3. the sub-basin with the MWS
    fig, ax = plt.subplots(figsize=(3.2, 2.8))
    o["sub"].plot(ax=ax, color=BAS, edgecolor=SUBC, linewidth=0.6)
    m.plot(ax=ax, color=FOCUS, edgecolor=FOCUS, linewidth=1.2)
    ax.plot(c.x, c.y, "o", ms=9, mfc="none", mec=FOCUS, mew=1.2)
    frame(ax, o["sub"])
    save(fig, f"locator_{MWS}_sub.png")
    # 4. the MWS itself
    fig, ax = plt.subplots(figsize=(3.2, 2.6))
    m.plot(ax=ax, color="#fbe3d6", edgecolor=FOCUS, linewidth=1.4)
    frame(ax, m, 0.08)
    x0, y0, x1, y1 = m.total_bounds
    km = 1 / (111.32 * abs(__import__("math").cos(__import__("math").radians(c.y))))  # degrees of longitude per km
    ax.plot([x0, x0 + 2 * km], [y0 - (y1 - y0) * 0.05] * 2, color="#16242b", lw=2)
    ax.text(x0 + km, y0 - (y1 - y0) * 0.07, "2 km", ha="center", va="top", fontsize=8, color="#16242b")
    save(fig, f"locator_{MWS}_mws.png")
    # 5. the MWS with the MWS below it on the drainage graph (down=<query_..._downstream.csv>: columns k, uid)
    if "down" in ARGS:
        dn = pd.read_csv(ARGS["down"], dtype={"uid": str}).drop_duplicates("uid").sort_values("k")
        g = pyogrio.read_dataframe(base / "Microwatershed_v2_with_details.fgb", where=gisutil.where_in(list(dn.uid)),
                                   columns=["uid"]).to_crs(4326).merge(dn[["uid", "k"]], on="uid").sort_values("k")
        both = pd.concat([m, g])
        fig, ax = plt.subplots(figsize=(4.2, 3.4))
        g.plot(ax=ax, column="k", cmap="Blues_r", vmin=-4, vmax=len(g) + 6, edgecolor="white", linewidth=0.5)
        m.plot(ax=ax, color=FOCUS, edgecolor=FOCUS, linewidth=1.0)
        pts = [c] + [q.representative_point() for q in g.geometry]
        ax.plot([q.x for q in pts], [q.y for q in pts], "-", color="#16242b", lw=0.8)
        for q, k in zip(pts[1:], g.k):
            ax.text(q.x, q.y, str(int(k)), ha="center", va="center", fontsize=6.5, color="#16242b",
                    bbox=dict(boxstyle="circle,pad=0.15", fc="white", ec="none", alpha=0.85))
        frame(ax, both, 0.06)
        x0, y0, x1, y1 = both.total_bounds
        kmd = 1 / (111.32 * abs(__import__("math").cos(__import__("math").radians(c.y))))
        ax.plot([x0, x0 + 10 * kmd], [y0 - (y1 - y0) * 0.04] * 2, color="#16242b", lw=2)
        ax.text(x0 + 5 * kmd, y0 - (y1 - y0) * 0.06, "10 km", ha="center", va="top", fontsize=8, color="#16242b")
        save(fig, f"locator_{MWS}_down.png")
        ea_ = g.to_crs("EPSG:6933")
        print("downstream chain: " + ", ".join(f"{int(k)}:{u_} {a_ / 1e6:.1f} km2" for k, u_, a_ in zip(g.k, g.uid, ea_.area)))
    # 6. everyone a change at the MWS can reach (near=<query_..._near.csv>: uid, ring, k_down): the neighbours through
    # the ground in rings 1 to 3 (greens, darker = nearer) and the MWS below on the stream (blue, numbered)
    if "near" in ARGS:
        nr = pd.read_csv(ARGS["near"], dtype={"uid": str})
        g = pyogrio.read_dataframe(base / "Microwatershed_v2_with_details.fgb", where=gisutil.where_in(list(nr.uid)),
                                   columns=["uid"]).to_crs(4326).merge(nr[["uid", "ring", "k_down"]], on="uid")
        fig, ax = plt.subplots(figsize=(4.6, 3.8))
        for r, col in [(3, "#e3f1dc"), (2, "#b5dba5"), (1, "#6fb26a")]:
            q = g[(g.ring == r) & g.k_down.isna()]
            if len(q):
                q.plot(ax=ax, color=col, edgecolor="white", linewidth=0.5)
        dn = g[g.k_down.notna()].sort_values("k_down")
        if len(dn):
            dn.plot(ax=ax, color="#5b9ecf", edgecolor="white", linewidth=0.5)
            r1d = dn[dn.ring.isin([1, 2, 3])]
            if len(r1d):
                r1d.boundary.plot(ax=ax, color="#2f7d32", linewidth=1.1)  # below on the stream and a near neighbour
        g[g.ring == 0].plot(ax=ax, color=FOCUS, edgecolor=FOCUS, linewidth=1.0)
        pts = [c] + [q.representative_point() for q in dn.geometry]
        ax.plot([q.x for q in pts], [q.y for q in pts], "-", color="#16242b", lw=0.8)
        for q, k in zip(pts[1:], dn.k_down):
            ax.text(q.x, q.y, str(int(k)), ha="center", va="center", fontsize=6.5, color="#16242b",
                    bbox=dict(boxstyle="circle,pad=0.15", fc="white", ec="none", alpha=0.85))
        frame(ax, g, 0.06)
        x0, y0, x1, y1 = g.total_bounds
        kmd = 1 / (111.32 * abs(__import__("math").cos(__import__("math").radians(c.y))))
        ax.plot([x0, x0 + 10 * kmd], [y0 - (y1 - y0) * 0.04] * 2, color="#16242b", lw=2)
        ax.text(x0 + 5 * kmd, y0 - (y1 - y0) * 0.06, "10 km", ha="center", va="top", fontsize=8, color="#16242b")
        save(fig, f"locator_{MWS}_near.png")
        print("near: " + ", ".join(f"ring {int(r)}: {n} MWS" for r, n in g[g.ring > 0].groupby("ring").size().items())
              + f"; downstream {len(dn)}")
    ea = "EPSG:6933"
    meta = dict(mws=MWS, lon=round(c.x, 4), lat=round(c.y, 4),
                mws_km2=round(float(m.to_crs(ea).area.iloc[0]) / 1e6, 1),
                sub_km2=round(float(o["sub"].to_crs(ea).area.iloc[0]) / 1e6),
                basin_km2=round(float(o["basin"].to_crs(ea).area.iloc[0]) / 1e6),
                india_bounds=[round(v, 2) for v in o["india"].total_bounds])
    (FIG / f"locator_{MWS}.json").write_text(json.dumps(meta, indent=1))
    print(json.dumps(meta))


if __name__ == "__main__":
    main()
