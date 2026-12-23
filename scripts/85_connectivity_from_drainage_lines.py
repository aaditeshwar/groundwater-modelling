"""Build MWS connectivity for one basin from the pan-India drainage-lines layer.

The layer (base_layers/drainage_lines_pan_india.gpkg, layer drainage_density, 17.1 M lines) is a directed stream
network: every line runs from start_node to end_node (node = "lon, lat" text), lines are split at confluences, and
no node starts more than one line, so each node has a single way downstream (script 84, T13). ORDER is the Strahler
order; network is the id of the connected network.

Method:
  1. Read the lines whose extent meets the basin (attributes only) and place every node in an MWS (point in polygon,
     over all MWS polygons in the basin's box, so that flow leaving the basin is seen).
  2. A line whose start node lies in MWS A and end node in MWS B (A != B) is a crossing A -> B, weighted by its ORDER.
  3. The downstream of A is the B of its highest-order crossing (ties: the B taking most crossings). Other exits are
     kept in the output as minor exits (braids, divergences, digitising noise).
  4. MWS with no crossing out (no lines, or lines that end inside): fall back to the raster link (script 83, if run),
     then to the connectivity layer. Any link that would close a loop is dropped and counted.
  5. Compare with the connectivity layer and the raster links; accumulate drainage area over the new graph.
A line that jumps over a whole MWS (both nodes outside it) skips that MWS; the summary counts lines longer than 2 km.

    python3 scripts/85_connectivity_from_drainage_lines.py --root /mnt/act4d/core_stack_data --basin 04
Needs data/interim/basin_<code>_mws_drainage.csv (script 81); uses basin_<code>_mws_outlets.csv (83) if present.
Output: data/interim/basin_<code>_mws_links_dl.csv   (uid, downstream, source, order, n_cross, minor_exits)
        data/interim/basin_<code>_dl_summary.txt
Then:   python3 scripts/81_match_points_to_mws.py ... --links data/interim/basin_<code>_mws_links_dl.csv --links-mode replace
"""
import argparse
from collections import Counter, defaultdict
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import pyogrio

import settings

ROOT = Path(__file__).resolve().parents[1]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=settings.ACT4D_ROOT)
    ap.add_argument("--basin", default="04")
    ap.add_argument("--lines", default="base_layers/drainage_lines_pan_india.gpkg")
    a = ap.parse_args()
    R, I = Path(a.root), ROOT / "data" / "interim"
    tag = f"basin_{a.basin}"

    dr = pd.read_csv(I / f"{tag}_mws_drainage.csv", dtype={"uid": str, "downstream": str})
    dr["downstream"] = dr.downstream.fillna("")
    inb = set(dr.uid)
    fgb = R / "base_layers" / "Microwatershed_v2_with_details.fgb"
    gall = pyogrio.read_dataframe(fgb, columns=["uid"])
    gall["uid"] = gall.uid.astype(str)
    gall = gall.to_crs("EPSG:4326")
    x0, y0, x1, y1 = gall[gall.uid.isin(inb)].total_bounds
    box = (x0 - 0.05, y0 - 0.05, x1 + 0.05, y1 + 0.05)
    g = gall.cx[box[0]:box[2], box[1]:box[3]]
    g = g.dissolve("uid", as_index=False)
    print(f"MWS polygons in the basin box: {len(g)} ({len(inb)} in the basin)", flush=True)
    del gall

    L = pyogrio.read_dataframe(R / a.lines, layer="drainage_density", bbox=box, read_geometry=True,
                               columns=["ORDER", "start_node", "end_node", "network"])
    lengths = L.geometry.to_crs("EPSG:32643").length.values
    L = pd.DataFrame(L.drop(columns="geometry"))
    print(f"drainage lines in the box: {len(L)}", flush=True)

    # nodes -> MWS
    nodes = pd.Index(pd.unique(np.concatenate([L.start_node.values, L.end_node.values])))
    xy = nodes.str.split(",", expand=True)
    pts = gpd.GeoDataFrame({"node": nodes}, geometry=gpd.points_from_xy(xy.get_level_values(0).astype(float),
                                                                        xy.get_level_values(1).astype(float)), crs="EPSG:4326")
    j = gpd.sjoin(pts, g[["uid", "geometry"]], predicate="within", how="left")
    j = j[~j.index.duplicated()]
    n2u = dict(zip(j.node, j.uid.fillna("")))
    print(f"nodes: {len(nodes)}, in no MWS polygon: {(j.uid.isna()).mean():.3f}", flush=True)
    L["a"] = L.start_node.map(n2u)
    L["b"] = L.end_node.map(n2u)

    # topology checks
    starts = Counter(L.start_node)
    has_out = set(L.start_node)
    terminal = ~L.end_node.isin(has_out)
    nets = L[L.a.isin(inb)].network.value_counts()

    # crossings
    c = L[(L.a != L.b) & L.a.isin(inb) & (L.a != "")]
    cross = c.groupby(["a", "b"]).agg(order=("ORDER", "max"), n=("ORDER", "size")).reset_index()
    cross = cross.sort_values(["a", "order", "n"], ascending=[True, False, False])
    main = cross.drop_duplicates("a").set_index("a")
    minor = cross[cross.duplicated("a")].groupby("a").apply(lambda d: ";".join(f"{b}:{o}" for b, o in zip(d.b, d.order)))

    down, src = {}, {}
    for u in inb:
        if u in main.index:
            b = main.at[u, "b"]
            down[u], src[u] = (b, "drainage_lines") if b in inb else ("", "drainage_lines: leaves basin" if b else "drainage_lines: leaves mapped MWS")
        else:
            down[u], src[u] = "", "none"
    # fallbacks
    rl = {}
    of = I / f"{tag}_mws_outlets.csv"
    if of.exists():
        o = pd.read_csv(of, dtype={"uid": str, "raster_down": str})
        rl = dict(zip(o.uid, o.raster_down))
    cl = dict(zip(dr.uid, dr.downstream))

    def reaches(x, target):
        seen = set()
        while x and x not in seen:
            if x == target:
                return True
            seen.add(x)
            x = down.get(x, "")
        return False
    n_loop = 0
    for u in sorted(inb):
        if src[u] != "none":
            continue
        for cand, s in ((rl.get(u, ""), "raster"), (cl.get(u, ""), "connectivity")):
            if cand in inb and cand != u:
                if reaches(cand, u):
                    n_loop += 1
                    continue
                down[u], src[u] = cand, s
                break
    # loops among drainage-line links themselves (should be none in a tree)
    n_dl_loop = 0
    for u in sorted(inb):
        if src[u] == "drainage_lines" and reaches(down[u], u):
            down[u], src[u] = "", "drainage_lines: loop dropped"
            n_dl_loop += 1

    out = pd.DataFrame({"uid": sorted(inb)})
    out["downstream"] = out.uid.map(down)
    out["source"] = out.uid.map(src)
    out["order"] = out.uid.map(main["order"])
    out["n_cross"] = out.uid.map(main["n"])
    out["minor_exits"] = out.uid.map(minor).fillna("")
    out["conn_downstream"] = out.uid.map(cl)
    out["raster_downstream"] = out.uid.map(rl) if rl else ""
    out.to_csv(I / f"{tag}_mws_links_dl.csv", index=False)

    # accumulate
    area = dict(zip(dr.uid, dr.area_ha / 100))
    indeg = defaultdict(int)
    for u, v in down.items():
        if v:
            indeg[v] += 1
    acc, q = dict(area), [u for u in inb if indeg[u] == 0]
    while q:
        u = q.pop()
        v = down[u]
        if v:
            acc[v] += acc[u]
            indeg[v] -= 1
            if indeg[v] == 0:
                q.append(v)
    out["drainage_km2"] = out.uid.map(acc)
    dl = out.source == "drainage_lines"
    both = dl & out.conn_downstream.isin(inb)
    lines = [f"{tag}: {len(inb)} MWS; drainage lines in box {len(L)}, length m median {np.median(lengths):.0f}, "
             f"lines > 2 km {(lengths > 2000).mean():.4f}",
             f"topology: nodes starting >1 line {sum(v > 1 for v in starts.values())}; terminal lines (end node starts "
             f"nothing) {terminal.sum()}; networks touching the basin {len(nets)} (largest 5: {nets.head().to_dict()})",
             f"crossings out of basin MWS: {len(c)} lines, {len(cross)} distinct MWS pairs; MWS with >1 exit {cross.a.duplicated().sum()}",
             f"links by source: {out.source.value_counts().to_dict()}",
             f"loops: {n_loop} fallback links skipped, {n_dl_loop} drainage-line links dropped",
             f"agreement with the connectivity layer (both in basin): {(out.downstream[both] == out.conn_downstream[both]).mean():.3f} of {both.sum()}"]
    if rl:
        br = dl & out.raster_downstream.isin(inb)
        lines.append(f"agreement with the raster links (83): {(out.downstream[br] == out.raster_downstream[br]).mean():.3f} of {br.sum()}")
    ends = out[out.downstream == ""]
    lines += [f"chain ends: {len(ends)} (sources {ends.source.value_counts().to_dict()})",
              f"largest drainage: {out.drainage_km2.max():.0f} km2 (basin {sum(area.values()):.0f} km2)",
              "", "largest drainage areas:",
              out.sort_values("drainage_km2", ascending=False).head(10)[["uid", "drainage_km2", "downstream", "source", "order"]].round(0).to_string(index=False),
              "", "chain ends with the largest drainage:",
              ends.sort_values("drainage_km2", ascending=False).head(15)[["uid", "drainage_km2", "source", "order", "conn_downstream", "raster_downstream"]].round(0).to_string(index=False)]
    (I / f"{tag}_dl_summary.txt").write_text("\n".join(lines))
    print("\n".join(lines), flush=True)


if __name__ == "__main__":
    main()
