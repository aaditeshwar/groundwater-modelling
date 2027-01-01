#!/usr/bin/env python
"""Clip the repaired drainage lines (useful-water-datasets, out/assets/drainage_lines/basin_<code>/lines.parquet) to
the box of one micro-watershed's surface clip, for the 3D surface picture and the MWS network picture.

Why (user, 31 Dec 2026): the pictures drew drainage lines from CoRE's raw catchment-area raster; the lines to show are
the repaired ones, which agree with the MWS graph the model routes on.

Usage : python scripts/98l_lines_clip.py uid=<uid> lines=<.../basin_<code>/lines.parquet> [pad=0.02]
Input : data/interim/surface_<uid>.npz (98s: lon, lat of the clip), the repaired lines (read-only)
Output: data/interim/lines_<uid>.geojson (lines meeting the box grown by pad degrees, every attribute kept),
        printed: columns, number of lines, value counts of any order column
"""
import sys
from pathlib import Path

import geopandas as gpd
import numpy as np
from shapely.geometry import box

A = dict(a.split("=", 1) for a in sys.argv[1:] if "=" in a)
ROOT = Path(__file__).resolve().parents[1]
uid, pad = A["uid"], float(A.get("pad", "0.02"))
z = np.load(ROOT / "data" / "interim" / f"surface_{uid}.npz")
lon, lat = z["lon"], z["lat"]
b = (float(lon.min()) - pad, float(lat.min()) - pad, float(lon.max()) + pad, float(lat.max()) + pad)
try:
    g = gpd.read_parquet(A["lines"], bbox=b)
except Exception as e:  # noqa: BLE001  (no bbox metadata in the file: read all, then cut)
    print("bbox read not possible:", str(e)[:120])
    g = gpd.read_parquet(A["lines"])
if g.crs is not None and g.crs.to_epsg() != 4326:
    g = g.to_crs(4326)
g = g[g.intersects(box(*b))]
print("columns:", list(g.columns))
print("lines in the box:", len(g))
for c in g.columns:
    if any(k in c.lower() for k in ("order", "strahler", "shreve")):
        print(c, g[c].value_counts().sort_index().to_dict())
for c in g.columns:
    if c != "geometry" and g[c].dtype == object:
        g[c] = g[c].astype(str)
out = ROOT / "data" / "interim" / f"lines_{uid}.geojson"
g.to_file(out, driver="GeoJSON")
print("written", out, out.stat().st_size, "bytes")
