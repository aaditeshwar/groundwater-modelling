"""Find each MWS's outlet and its downstream MWS from the pan-India catchment-area raster, and mend the drainage graph.

Script 82 showed that the connectivity layer's chains stop at 658 MWS inside the Krishna (often mid-river), so areas
accumulated over it are too small. The mount has a flow-accumulation raster (single-flow (D8) catchment area, pan-India
tiles). For each basin MWS this script:
  * takes the cell of largest catchment area inside the polygon: the MWS outlet, and its value = drainage area at the
    outlet, independent of the connectivity layer;
  * steps from the outlet to the largest-catchment cell just outside the polygon (within 2 cells); the MWS holding
    that cell is the downstream MWS by the raster (none if no outside cell has a larger value: a pit or the sea);
  * compares that with the connectivity layer's downstream where the latter exists (agreement = how far to trust it);
  * builds links: the connectivity layer's downstream where it is inside the basin, else the raster's (cycle-safe);
  * re-accumulates drainage area over the mended graph and compares it with the raster's.
The raster's unit is found from headwater MWS (no MWS upstream), whose outlet value should equal their own area.

    python3 scripts/83_raster_outlets.py --root /mnt/act4d/core_stack_data --basin 04
Needs data/interim/basin_<code>_mws_drainage.csv (script 81).
Output: data/interim/basin_<code>_mws_outlets.csv  (uid, outlet lon/lat, raster drainage km2, downstream by raster
                                                     and by connectivity, agreement)
        data/interim/basin_<code>_mws_links.csv    (uid, downstream, source) - read by script 81 when present
        data/interim/basin_<code>_outlets_summary.txt
"""
import argparse
import math
from collections import defaultdict
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import pyogrio
import rasterio
from affine import Affine
from rasterio.features import geometry_mask
from rasterio.windows import Window

import settings

ROOT = Path(__file__).resolve().parents[1]
# single-flow (D8) catchment area: complete on the mount (5 of the 16 multiple-flow tiles are truncated, T13)
CA_DIR = "original/pan_india/drainage_layers/catchment_area_single_flow_maps_raster_catchment_area_singleflow"


class Mosaic:
    """Reads a window from same-grid GeoTIFF tiles as one array (no VRT needed)."""

    def __init__(self, files):
        self.ds = [rasterio.open(f) for f in files]
        d0 = self.ds[0]
        self.crs, (self.rx, self.ry) = d0.crs, d0.res
        self.X0 = min(d.bounds.left for d in self.ds)
        self.Y0 = max(d.bounds.top for d in self.ds)
        self.tiles, self.failed = [], 0
        for d in self.ds:
            assert d.crs == self.crs and np.allclose(d.res, d0.res), "tiles differ in CRS or resolution"
            c = round((d.bounds.left - self.X0) / self.rx)
            r = round((self.Y0 - d.bounds.top) / self.ry)
            self.tiles.append((d, r, c, d.height, d.width))

    def read(self, xmin, ymin, xmax, ymax, pad=3):
        c0 = math.floor((xmin - self.X0) / self.rx) - pad
        c1 = math.ceil((xmax - self.X0) / self.rx) + pad
        r0 = math.floor((self.Y0 - ymax) / self.ry) - pad
        r1 = math.ceil((self.Y0 - ymin) / self.ry) + pad
        return self.read_rc(r0, r1, c0, c1)

    def rc(self, x, y):
        """Global row, column of the cell holding (x, y)."""
        return math.floor((self.Y0 - y) / self.ry), math.floor((x - self.X0) / self.rx)

    def xy(self, r, c):
        """Centre of global cell (r, c)."""
        return self.X0 + (c + 0.5) * self.rx, self.Y0 - (r + 0.5) * self.ry

    def read_rc(self, r0, r1, c0, c1):
        """Global rows r0..r1-1, columns c0..c1-1 as one array (NaN where no tile or a damaged block)."""
        out = np.full((r1 - r0, c1 - c0), np.nan, dtype="float64")
        for d, tr, tc, h, w in self.tiles:
            a0, a1 = max(r0, tr), min(r1, tr + h)
            b0, b1 = max(c0, tc), min(c1, tc + w)
            if a0 >= a1 or b0 >= b1:
                continue
            try:
                v = d.read(1, window=Window(b0 - tc, a0 - tr, b1 - b0, a1 - a0)).astype("float64")
            except rasterio.errors.RasterioIOError:  # a damaged block: leave it as missing, count it
                self.failed += 1
                continue
            if d.nodata is not None:
                v[v == d.nodata] = np.nan
            out[a0 - r0:a1 - r0, b0 - c0:b1 - c0] = v
        tf = Affine(self.rx, 0, self.X0 + c0 * self.rx, 0, -self.ry, self.Y0 - r0 * self.ry)
        return out, tf


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=settings.ACT4D_ROOT)
    ap.add_argument("--basin", default="04")
    a = ap.parse_args()
    R, I = Path(a.root), ROOT / "data" / "interim"
    tag = f"basin_{a.basin}"

    files = sorted((R / CA_DIR).glob("*.tif"))
    M = Mosaic(files)
    d0 = M.ds[0]
    print(f"catchment-area raster: {len(files)} tiles, crs {M.crs}, res {M.rx:.6g} x {M.ry:.6g}, dtype {d0.dtypes[0]}, "
          f"nodata {d0.nodata}, units tag {d0.units}, descriptions {d0.descriptions}", flush=True)

    dr = pd.read_csv(I / f"{tag}_mws_drainage.csv", dtype={"uid": str, "downstream": str})
    dr["downstream"] = dr.downstream.fillna("")
    inb = set(dr.uid)
    fgb = R / "base_layers" / "Microwatershed_v2_with_details.fgb"
    g = pyogrio.read_dataframe(fgb, columns=["uid"])
    g["uid"] = g.uid.astype(str)
    g = g[g.uid.isin(inb)].dissolve("uid", as_index=False).to_crs(M.crs)
    print(f"polygons: {len(g)} of {len(inb)}", flush=True)

    rows = []
    for k, (u, geom) in enumerate(zip(g.uid, g.geometry)):
        if k % 2000 == 0:
            print(f"  {k}/{len(g)}", flush=True)
        arr, tf = M.read(*geom.bounds)
        inside = geometry_mask([geom], out_shape=arr.shape, transform=tf, invert=True)
        vin = np.where(inside, arr, np.nan)
        if not np.isfinite(vin).any():
            rows.append(dict(uid=u, outlet_value=np.nan))
            continue
        i, j = np.unravel_index(np.nanargmax(vin), vin.shape)
        A = vin[i, j]
        i0, i1, j0, j1 = max(i - 2, 0), min(i + 3, arr.shape[0]), max(j - 2, 0), min(j + 3, arr.shape[1])
        nb = np.where(~inside[i0:i1, j0:j1], arr[i0:i1, j0:j1], np.nan)
        x, y = tf * (j + 0.5, i + 0.5)
        r = dict(uid=u, outlet_value=A, outlet_lon=x, outlet_lat=y, n_cells=int(inside.sum()))
        if np.isfinite(nb).any() and np.nanmax(nb) > A:
            ii, jj = np.unravel_index(np.nanargmax(nb), nb.shape)
            r["next_value"] = nb[ii, jj]
            r["next_lon"], r["next_lat"] = tf * (j0 + jj + 0.5, i0 + ii + 0.5)
        rows.append(r)
    o = pd.DataFrame(rows)

    # which MWS holds the next cell
    has = o.next_lon.notna()
    pts = gpd.GeoDataFrame(o.loc[has, ["uid"]], geometry=gpd.points_from_xy(o.next_lon[has], o.next_lat[has]), crs=M.crs)
    j = gpd.sjoin(pts, g.rename(columns={"uid": "raster_down"})[["raster_down", "geometry"]], predicate="within", how="left")
    j = j[~j.index.duplicated()]
    o.loc[has, "raster_down"] = j.raster_down.values
    o["raster_down"] = o.raster_down.where(o.raster_down.notna(), np.where(has, "outside basin", "pit"))
    o.loc[o.raster_down == o.uid, "raster_down"] = "same MWS"

    # unit from headwaters (no MWS upstream in the connectivity layer)
    o = o.merge(dr[["uid", "area_ha", "drainage_km2", "downstream"]], on="uid", how="left")
    has_up = set(dr.downstream)
    hw = o[~o.uid.isin(has_up) & o.outlet_value.gt(0)]
    scale = float(np.median(hw.outlet_value / (hw.area_ha / 100)))  # raster units per km2
    pix_km2 = (M.rx * 111.32 * math.cos(math.radians(o.outlet_lat.median()))) * (M.ry * 110.57) if M.crs.is_geographic \
        else M.rx * M.ry / 1e6
    o["raster_drainage_km2"] = o.outlet_value / scale
    o["agree"] = np.where(o.downstream.isin(inb), o.raster_down == o.downstream, np.nan)
    o.drop(columns=["drainage_km2"]).to_csv(I / f"{tag}_mws_outlets.csv", index=False)

    # mended links: connectivity inside the basin, else raster (skip any that would close a loop)
    down = {u: (d if d in inb and d != u else "") for u, d in zip(dr.uid, dr.downstream)}
    src = {u: ("connectivity" if down[u] else "none") for u in down}
    rd = dict(zip(o.uid, o.raster_down))

    def reaches(x, target):
        seen = set()
        while x and x not in seen:
            if x == target:
                return True
            seen.add(x)
            x = down.get(x, "")
        return False
    n_loop = 0
    for u in dr.uid:
        if down[u] == "" and rd.get(u, "") in inb:
            if reaches(rd[u], u):
                n_loop += 1
                continue
            down[u], src[u] = rd[u], "raster"
    links = pd.DataFrame({"uid": list(down), "downstream": list(down.values()), "source": [src[u] for u in down]})
    links.to_csv(I / f"{tag}_mws_links.csv", index=False)

    # accumulate over the mended graph
    area = dict(zip(dr.uid, dr.area_ha / 100))
    indeg = defaultdict(int)
    for u, v in down.items():
        if v:
            indeg[v] += 1
    acc, q = dict(area), [u for u in down if indeg[u] == 0]
    while q:
        u = q.pop()
        v = down[u]
        if v:
            acc[v] += acc[u]
            indeg[v] -= 1
            if indeg[v] == 0:
                q.append(v)
    o["mended_drainage_km2"] = o.uid.map(acc)
    big = o[o.raster_drainage_km2 > 1000]
    ratio = (big.mended_drainage_km2 / big.raster_drainage_km2)
    sinks_left = links[(links.downstream == "")]
    L = [f"{tag}: {len(o)} MWS; raster tiles {len(files)}, res {M.rx:.6g}, crs {M.crs}",
         f"raster unit: median outlet value / own area over {len(hw)} headwater MWS = {scale:.4g} per km2 "
         f"(one cell is about {pix_km2:.4g} km2, i.e. {1 / pix_km2:.4g} cells per km2)",
         f"  headwater ratio spread (10th-90th pct): {np.percentile(hw.outlet_value / (hw.area_ha / 100) / scale, [10, 90]).round(2).tolist()}",
         f"raster downstream: {o.raster_down.isin(inb).sum()} in basin, {(o.raster_down == 'outside basin').sum()} outside, "
         f"{(o.raster_down == 'pit').sum()} pits, {(o.raster_down == 'same MWS').sum()} same MWS, "
         f"{o.outlet_value.isna().sum()} no raster data; damaged raster blocks skipped: {M.failed}",
         f"agreement with the connectivity layer where it has an in-basin downstream: "
         f"{np.nanmean(o.agree.astype(float)):.3f} of {o.agree.notna().sum()}",
         f"links: {(links.source == 'connectivity').sum()} connectivity, {(links.source == 'raster').sum()} raster, "
         f"{len(sinks_left)} without downstream; {n_loop} raster links skipped (would close a loop)",
         f"largest drainage: mended graph {o.mended_drainage_km2.max():.0f} km2, raster {o.raster_drainage_km2.max():.0f} km2",
         f"MWS with raster drainage > 1000 km2: {len(big)}; mended/raster median {ratio.median():.2f}, "
         f"share within 0.8-1.25: {ratio.between(0.8, 1.25).mean():.2f}",
         "", "largest by raster drainage:",
         o.sort_values("raster_drainage_km2", ascending=False).head(15)[
             ["uid", "outlet_lon", "outlet_lat", "raster_drainage_km2", "mended_drainage_km2", "raster_down", "downstream"]
         ].round(3).to_string(index=False),
         "", "remaining chain ends with the largest drainage:",
         o[o.uid.isin(sinks_left.uid)].sort_values("mended_drainage_km2", ascending=False).head(15)[
             ["uid", "outlet_lon", "outlet_lat", "raster_drainage_km2", "mended_drainage_km2", "raster_down"]
         ].round(3).to_string(index=False)]
    (I / f"{tag}_outlets_summary.txt").write_text("\n".join(L))
    print("\n".join(L), flush=True)


if __name__ == "__main__":
    main()
