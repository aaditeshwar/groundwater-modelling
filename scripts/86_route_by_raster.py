"""Route every MWS of a basin to its downstream MWS by walking the single-flow catchment raster (D8).

Why: the connectivity layer agrees with the raster's downstream step for only ~81% of MWS and breaks chains; the
drainage lines fall into gaps between MWS polygons and zig-zag along rivers that form MWS boundaries (T14).
Rule: from the MWS's outlet cell (largest catchment value inside it, script 83) step to the neighbouring cell with
the largest value above the current one (search 3x3, then 5x5, 7x7 at flats or pits), cell by cell, across gaps,
until the path stands in a cell of another MWS v whose own outlet value exceeds the start MWS's outlet value.
Because downstream must carry strictly more water, the graph cannot loop. A path that reaches a cell in an MWS
outside the basin ends there ("outside"); one that finds no higher cell ends as a pit (sea, closed basin, reservoir
artefact). Then drainage area is accumulated over the graph and compared with the raster's.

    python3 scripts/86_route_by_raster.py --root /mnt/act4d/core_stack_data --basin 04
Needs data/interim/basin_<code>_mws_outlets.csv (83) and basin_<code>_mws_drainage.csv (81).
Output: data/interim/basin_<code>_mws_links_rw.csv  (uid, downstream, source, steps, gap_cells, end)
        data/interim/basin_<code>_rw_summary.txt
Then:   python3 scripts/81_match_points_to_mws.py ... --links data/interim/basin_<code>_mws_links_rw.csv --links-mode replace
"""
import argparse
import importlib.util
from collections import defaultdict
from pathlib import Path

import numpy as np
import pandas as pd
import pyogrio
import shapely

import settings

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("m83", ROOT / "scripts" / "83_raster_outlets.py")
m83 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m83)
B = 256  # raster block size for the cache
JUMP = 30  # cells (~800 m) searched at a pit for the continuation of the flow path
jumps = [0]


class Grid:
    """Cached cell values of the mosaic, by global row and column."""

    def __init__(self, M):
        self.M, self.cache = M, {}

    def val(self, r, c):
        k = (r // B, c // B)
        if k not in self.cache:
            if len(self.cache) > 4000:
                self.cache.clear()
            self.cache[k] = self.M.read_rc(k[0] * B, k[0] * B + B, k[1] * B, k[1] * B + B)[0]
        return self.cache[k][r - k[0] * B, c - k[1] * B]


def walk(G, M, r, c, start_val, u, who, outlet_val, inb, max_steps=20000):
    """Follow the flow path from cell (r, c); returns (downstream, end, steps, gap_cells)."""
    cur, gaps = start_val, 0
    for step in range(1, max_steps + 1):
        best, br, bc = cur, None, None
        for rad in (1, 2, 3):
            for dr in range(-rad, rad + 1):
                for dc in range(-rad, rad + 1):
                    if max(abs(dr), abs(dc)) != rad:
                        continue
                    v = G.val(r + dr, c + dc)
                    if v > best:  # NaN compares False
                        best, br, bc = v, r + dr, c + dc
            if br is not None:
                break
        if br is None:  # pit or flat: look further (up to JUMP cells) for the nearest cell carrying more water
            win = np.array([[G.val(r + dr, c + dc) for dc in range(-JUMP, JUMP + 1)] for dr in range(-JUMP, JUMP + 1)])
            ok = np.where(np.isfinite(win) & (win > cur))
            if not len(ok[0]):
                return "", "pit", step, gaps
            d2 = (ok[0] - JUMP) ** 2 + (ok[1] - JUMP) ** 2
            k = int(np.argmin(d2))
            br, bc, best = r + ok[0][k] - JUMP, c + ok[1][k] - JUMP, win[ok[0][k], ok[1][k]]
            jumps[0] += 1
        r, c, cur = br, bc, best
        m = who(r, c)
        if m == "":
            gaps += 1
            continue
        if m == u:
            continue
        if m not in inb:
            return "", f"outside:{m}", step, gaps
        if outlet_val.get(m, -1) > outlet_val[u]:
            return m, "mws", step, gaps
        # an MWS whose outlet is lower than ours (path clips its edge): keep walking
    return "", "max_steps", max_steps, gaps


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=settings.ACT4D_ROOT)
    ap.add_argument("--basin", default="04")
    a = ap.parse_args()
    R, I = Path(a.root), ROOT / "data" / "interim"
    tag = f"basin_{a.basin}"

    M = m83.Mosaic(sorted((R / m83.CA_DIR).glob("*.tif")))
    G = Grid(M)
    o = pd.read_csv(I / f"{tag}_mws_outlets.csv", dtype={"uid": str})
    dr = pd.read_csv(I / f"{tag}_mws_drainage.csv", dtype={"uid": str, "downstream": str})
    inb = set(dr.uid)
    outlet_val = dict(zip(o.uid, o.outlet_value))
    scale = float(np.nanmedian(o.outlet_value / o.raster_drainage_km2))

    g = pyogrio.read_dataframe(R / "base_layers" / "Microwatershed_v2_with_details.fgb", columns=["uid"])
    g["uid"] = g.uid.astype(str)
    g = g.to_crs(M.crs)
    x0, y0, x1, y1 = g[g.uid.isin(inb)].total_bounds
    g = g.cx[x0 - 0.1:x1 + 0.1, y0 - 0.1:y1 + 0.1].dissolve("uid", as_index=False)
    tree, uids = shapely.STRtree(g.geometry.values), g.uid.values
    print(f"MWS polygons in the basin box: {len(g)}; scale {scale:.4g} raster units per km2", flush=True)
    memo = {}

    def who(r, c):
        k = (r, c)
        if k not in memo:
            if len(memo) > 5_000_000:
                memo.clear()
            x, y = M.xy(r, c)
            hit = tree.query(shapely.Point(x, y), predicate="within")
            memo[k] = uids[hit[0]] if len(hit) else ""
        return memo[k]

    rows = []
    for k, rr in enumerate(o.itertuples()):
        if k % 2000 == 0:
            print(f"  {k}/{len(o)}", flush=True)
        if not np.isfinite(rr.outlet_value):
            rows.append(dict(uid=rr.uid, downstream="", end="no raster", steps=0, gap_cells=0))
            continue
        r, c = M.rc(rr.outlet_lon, rr.outlet_lat)
        d, end, steps, gaps = walk(G, M, r, c, G.val(r, c), rr.uid, who, outlet_val, inb)
        rows.append(dict(uid=rr.uid, downstream=d, end=end, steps=steps, gap_cells=gaps))
    L = pd.DataFrame(rows)
    L["source"] = "raster_walk"
    L["conn_downstream"] = L.uid.map(dict(zip(dr.uid, dr.downstream.fillna(""))))
    for f, col in ((I / f"{tag}_mws_links_dl.csv", "dl_downstream"),):
        if f.exists():
            x = pd.read_csv(f, dtype=str).fillna("")
            L[col] = L.uid.map(dict(zip(x.uid, x.downstream)))
    L["raster_drainage_km2"] = L.uid.map(dict(zip(o.uid, o.raster_drainage_km2)))

    # accumulate (strictly increasing outlet values -> no loops)
    area = dict(zip(dr.uid, dr.area_ha / 100))
    down = dict(zip(L.uid, L.downstream))
    indeg = defaultdict(int)
    for u, v in down.items():
        if v:
            indeg[v] += 1
    acc, q, done = dict(area), [u for u in down if indeg[u] == 0], 0
    while q:
        u = q.pop()
        done += 1
        v = down[u]
        if v:
            acc[v] += acc[u]
            indeg[v] -= 1
            if indeg[v] == 0:
                q.append(v)
    L["drainage_km2"] = L.uid.map(acc)
    L.to_csv(I / f"{tag}_mws_links_rw.csv", index=False)

    big = L[L.raster_drainage_km2 > 1000]
    ratio = big.drainage_km2 / big.raster_drainage_km2
    hasc = L.conn_downstream.isin(inb) & (L.downstream != "")
    S = [f"{tag}: {len(L)} MWS routed by the raster walk; accumulation reached {done} (a shortfall means a loop)",
         f"ends: {L.end.str.split(':').str[0].value_counts().to_dict()}",
         f"steps: median {L.steps.median():.0f}, 99th pct {L.steps.quantile(.99):.0f}; walks through gaps: "
         f"{(L.gap_cells > 0).mean():.3f}; jumps over pits {jumps[0]}; damaged raster blocks {M.failed}",
         f"agreement with the connectivity layer: {(L.downstream[hasc] == L.conn_downstream[hasc]).mean():.3f} of {hasc.sum()}"]
    if "dl_downstream" in L:
        hd = L.dl_downstream.isin(inb) & (L.downstream != "")
        S.append(f"agreement with the drainage-line links (85): {(L.downstream[hd] == L.dl_downstream[hd]).mean():.3f} of {hd.sum()}")
    S += [f"largest drainage: graph {L.drainage_km2.max():.0f} km2, raster {L.raster_drainage_km2.max():.0f} km2, "
          f"basin {sum(area.values()):.0f} km2",
          f"MWS with raster drainage > 1000 km2: {len(big)}; graph/raster median {ratio.median():.2f}, "
          f"share within 0.8-1.25 {ratio.between(0.8, 1.25).mean():.2f}, below 0.5 {(ratio < 0.5).mean():.2f}",
          "", "largest by graph drainage:",
          L.sort_values("drainage_km2", ascending=False).head(12)[["uid", "drainage_km2", "raster_drainage_km2", "downstream", "end", "steps"]].round(0).to_string(index=False),
          "", "chain ends (no downstream in the basin) with the largest raster drainage:",
          L[L.downstream == ""].sort_values("raster_drainage_km2", ascending=False).head(15)[["uid", "raster_drainage_km2", "drainage_km2", "end", "steps", "gap_cells"]].round(0).to_string(index=False),
          "", "largest shortfalls (graph much below raster):",
          big.assign(ratio=ratio).sort_values("ratio").head(15)[["uid", "raster_drainage_km2", "drainage_km2", "downstream", "end"]].round(2).to_string(index=False)]
    (I / f"{tag}_rw_summary.txt").write_text("\n".join(S))
    print("\n".join(S), flush=True)


if __name__ == "__main__":
    main()
