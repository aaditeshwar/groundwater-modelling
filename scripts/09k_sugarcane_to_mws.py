"""Sugarcane share of each pilot micro-watershed (MWS), overall and within the LULC triple / perennial class,
import settings  # .env: paths to the NFS mount, key files, SEFT
from the 10 m global sugarcane map of Di Tommaso et al. 2024 (ESSD 16, 4931; India file india_GEDIS2_v1.zip,
21 GeoTIFF tiles exported from Earth Engine, 2019-2022).

Why: LULC "triple" is mostly perennial green cover, and script 45 currently decides per district (from DES)
which share of it is irrigated in rabi. Sugarcane pixels are irrigated in every season, so their share of the
triple class gives that number per MWS from pixels instead of district statistics.

Run in WSL from the groundwater-modelling folder (same environment as 09c / 09h). The zip does not need
unpacking: the tiles are read in place through GDAL's /vsizip/.
    python3 scripts/09k_sugarcane_to_mws.py --src /mnt/act4d/core_stack_data

The script first prints the bands, data type, nodata and value counts of one tile, so the coding can be checked
(the authors' map is binary: sugarcane = 1). If a tile has several bands, every band is summarised separately.
LULC v4 2020-21 (10 m, same grid size) is reprojected to the sugarcane grid by nearest neighbour.

Output: data/interim/sugarcane_mws_pilots.csv
  uid, band, n_px, f_cane (share of the MWS that is sugarcane), n_triple, f_cane_triple (share of LULC triple
  pixels that are sugarcane), n_double, f_cane_double
"""
import argparse
import time
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd
import pyogrio
import rasterio
from rasterio.features import geometry_mask
from rasterio.warp import Resampling, reproject
from rasterio.windows import from_bounds

ROOT = Path(__file__).resolve().parents[1]
INTERIM = ROOT / "data" / "interim"
ZIP = ROOT / "data" / "raw" / "external" / "sugarcane_gedi" / "india_GEDIS2_v1.zip"
LULC_YEAR = 2020


def log(msg):
    print(time.strftime("[%H:%M:%S]"), msg, flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", default=settings.ACT4D_ROOT)
    a = ap.parse_args()
    src = Path(a.src)
    names = [n for n in zipfile.ZipFile(ZIP).namelist() if n.endswith(".tif")]
    tiles = [f"/vsizip/{ZIP}/{n}" for n in names]
    bounds = {}
    for t in tiles:
        with rasterio.open(t) as r:
            bounds[t] = r.bounds
    with rasterio.open(min(tiles, key=lambda t: (bounds[t].right - bounds[t].left))) as r:
        log(f"tile check: {r.count} band(s) {r.descriptions}, dtype {r.dtypes}, nodata {r.nodata}, crs {r.crs}, "
            f"res {r.res}")
        s = r.read(1, window=rasterio.windows.Window(0, 0, min(r.width, 4000), min(r.height, 4000)))
        v, c = np.unique(s, return_counts=True)
        log("values in a 4000 x 4000 corner of band 1: " + ", ".join(f"{x}:{y}" for x, y in zip(v[:12], c[:12])))
        crs, nb, nod = r.crs, r.count, r.nodata

    uids = sorted(pd.read_csv(INTERIM / "mws_fortnight_pilots.csv.gz", usecols=["uid"]).uid.astype(str).unique())
    where = "uid IN (" + ",".join("'" + u + "'" for u in uids) + ")"
    mws = pyogrio.read_dataframe(src / "base_layers" / "Microwatershed_v2_with_details.fgb", where=where)
    g4 = mws.to_crs(crs)
    lp = src / "base_layers" / "lulc" / f"lulc_v4_{LULC_YEAR}_{LULC_YEAR + 1}.tif"
    lr = rasterio.open(lp)
    gl = mws.to_crs(lr.crs)
    rows = []
    for i, (u, g, gll) in enumerate(zip(g4.uid, g4.geometry, gl.geometry)):
        minx, miny, maxx, maxy = g.bounds
        hits = [t for t in tiles if bounds[t].left < maxx and bounds[t].right > minx and bounds[t].bottom < maxy
                and bounds[t].top > miny]
        if not hits:
            continue
        with rasterio.open(hits[0]) as r0:
            res = r0.res
            tr = rasterio.transform.from_origin(minx, maxy, res[0], res[1])
        w_, h_ = int(np.ceil((maxx - minx) / res[0])), int(np.ceil((maxy - miny) / res[1]))
        arr = np.full((nb, h_, w_), 0, dtype="float32")
        got = np.zeros((h_, w_), bool)
        for t in hits:
            with rasterio.open(t) as r:
                win = from_bounds(minx, miny, maxx, maxy, r.transform).round_offsets().round_lengths()
                d = r.read(window=win, boundless=True, fill_value=nod if nod is not None else 0,
                           out_shape=(nb, h_, w_)).astype("float32")
                ok = np.ones((h_, w_), bool) if nod is None else (d[0] != nod)
                arr[:, ok] = d[:, ok]
                got |= ok
        inside = ~geometry_mask([g], out_shape=(h_, w_), transform=tr, all_touched=False) & got
        n = int(inside.sum())
        if n == 0:
            continue
        cls = np.zeros((h_, w_), dtype="uint8")
        lx0, ly0, lx1, ly1 = gll.bounds
        lw = from_bounds(lx0, ly0, lx1, ly1, lr.transform).round_offsets().round_lengths()
        la = lr.read(1, window=lw, boundless=True, fill_value=0)
        reproject(la, cls, src_transform=lr.window_transform(lw), src_crs=lr.crs, dst_transform=tr, dst_crs=crs,
                  resampling=Resampling.nearest, src_nodata=0, dst_nodata=0)
        for b in range(nb):
            cane = inside & (arr[b] > 0)
            r_ = {"uid": u, "band": b + 1, "n_px": n, "f_cane": cane.sum() / n}
            for c, name in [(11, "triple"), (10, "double")]:
                m = inside & (cls == c)
                r_[f"n_{name}"] = int(m.sum())
                r_[f"f_cane_{name}"] = (cane & m).sum() / m.sum() if m.sum() else np.nan
            rows.append(r_)
        if i % 200 == 0:
            log(f"sugarcane: {i + 1} of {len(mws)} MWS")
    out = pd.DataFrame(rows)
    out.round(4).to_csv(INTERIM / "sugarcane_mws_pilots.csv", index=False)
    log(f"sugarcane_mws_pilots.csv written: {len(out)} rows")
    print(out.groupby("band")[["f_cane", "f_cane_triple", "f_cane_double"]].describe().T.round(3).to_string())


if __name__ == "__main__":
    main()
