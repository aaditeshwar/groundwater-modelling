"""Mock test for 09c_extract_act4d_pilots.py: builds a tiny fake act4d tree (two AEZ rasters, LULC v4,
MWS polygons, two hydrology versions, connectivity) and a fake pilot list, runs 09c into a scratch repo,
and checks the zonal means against values set by construction.

Usage: python scripts/tests/test_09c_mock.py <repo_root> <scratch_dir>
"""
import shutil
import subprocess
import sys
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import rasterio
from rasterio.transform import from_origin
from shapely.geometry import box

ROOT, TMP = Path(sys.argv[1]), Path(sys.argv[2])
SRC = TMP / "act4d"
REPO = TMP / "repo"
for d in [SRC / "AET_Rasters/AET_AEZ_1", SRC / "AET_Rasters/AET_AEZ_2", SRC / "PET_Rasters/PET_AEZ_1",
          SRC / "PET_Rasters/PET_AEZ_2", SRC / "base_layers/lulc", SRC / "base_layers/hydrology/fortnightly",
          SRC / "base_layers/hydrology_v3/fortnightly", SRC / "original/pan_india/hydrological_boundaries",
          REPO / "scripts", REPO / "data/interim"]:
    d.mkdir(parents=True, exist_ok=True)
shutil.copy(ROOT / "scripts/09c_extract_act4d_pilots.py", REPO / "scripts/")
px = 0.000269494585236
# AEZ 1 covers lon 80.0-80.1, AEZ 2 covers 80.1-80.2 (lat 20.0-20.1); band b holds value b in AEZ 1, 10+b in AEZ 2
for z, x0 in [(1, 80.0), (2, 80.1)]:
    n = int(round(0.1 / px))
    tr = from_origin(x0, 20.1, px, px)
    for var, name in [("AET", f"AET_Rasters/AET_AEZ_{z}/AET_{z}_2017_cog.tif"),
                      ("PET", f"PET_Rasters/PET_AEZ_{z}/merge_PET_{z}_2017_cog.tif")]:
        a = np.stack([np.full((n, n), (b + 1) * 0.1 + (1.0 if z == 2 else 0) + (5 if var == "PET" else 0),
                              "float32") for b in range(12)] + [np.full((n, n), 999, "float32")])
        with rasterio.open(SRC / name, "w", driver="GTiff", height=n, width=n, count=13, dtype="float32",
                           crs="EPSG:4326", transform=tr, nodata=-9999 if var == "PET" else None) as ds:
            ds.write(a)
# LULC v4 at 10 m: left half (lon < 80.05) double cropping (10), right half trees (6)
p10 = 0.000089831528412
n = int(round(0.2 / p10)); m = int(round(0.1 / p10))
l = np.full((m, n), 6, "uint8"); l[:, : int(round(0.05 / p10))] = 10
with rasterio.open(SRC / "base_layers/lulc/lulc_v4_2017_2018.tif", "w", driver="GTiff", height=m, width=n, count=1,
                   dtype="uint8", crs="EPSG:4326", transform=from_origin(80.0, 20.1, p10, p10), nodata=0) as ds:
    ds.write(l, 1)
# MWS: A inside AEZ 1 straddling the LULC split; B inside AEZ 2; C not a pilot
g = gpd.GeoDataFrame({"uid": ["A", "B", "C"], "area_in_ha": [1, 1, 1]},
                     geometry=[box(80.02, 20.02, 80.08, 20.08), box(80.12, 20.02, 80.18, 20.08), box(80.0, 20.0, 80.01, 20.01)],
                     crs="EPSG:4326")
g.to_file(SRC / "base_layers/Microwatershed_v2_with_details.fgb", driver="FlatGeobuf")
gpd.GeoDataFrame({"ae_regcode": [1, 2]}, geometry=[box(80.0, 20.0, 80.1, 20.1), box(80.1, 20.0, 80.2, 20.1)],
                 crs="EPSG:4326").to_file(SRC / "base_layers/AEZ_GeoJSON.geojson", driver="GeoJSON")
for v in ["hydrology", "hydrology_v3"]:
    h = g.copy(); h["2017-07-01"] = ["{P:1}", "{P:2}", "{P:3}"]; h["2017-07-15"] = "x"
    h.to_file(SRC / f"base_layers/{v}/fortnightly/hydrology_fortnightly_2017_2018.gpkg", driver="GPKG")
c = g.copy(); c["upstream"] = ["[]", "['A']", "[]"]; c["downstream"] = ["B", "", ""]; c["direction"] = [3, 0, 0]
c.drop(columns="area_in_ha").to_file(SRC / "original/pan_india/hydrological_boundaries/mws_connectivity_vector.geojson",
                                     driver="GeoJSON")
pd.DataFrame({"uid": ["A", "B"]}).to_csv(REPO / "data/interim/mws_fortnight_pilots.csv.gz", index=False)
r = subprocess.run([sys.executable, str(REPO / "scripts/09c_extract_act4d_pilots.py"), "--src", str(SRC)],
                   capture_output=True, text=True)
print(r.stdout[-1500:], r.stderr[-3000:])
h = pd.read_csv(REPO / "data/interim/act4d_hydrology_pilots.csv.gz")
assert set(h.uid) == {"A", "B"} and set(h.version) == {"hydrology", "hydrology_v3"} and len(h) == 8, h
cn = pd.read_csv(REPO / "data/interim/mws_connectivity.csv.gz")
assert len(cn) == 3 and {"upstream", "downstream", "direction"} <= set(cn.columns)
e = pd.read_csv(REPO / "data/interim/act4d_et_pilots.csv.gz")
a = e[(e.uid == "A") & (e["var"] == "AET") & (e.lulc == "all")].set_index("month").mm_day
b = e[(e.uid == "B") & (e["var"] == "AET") & (e.lulc == "all")].set_index("month").mm_day
assert np.allclose(a.values, [0.1 * (k + 1) for k in range(12)]), a
assert np.allclose(b.values, [1 + 0.1 * (k + 1) for k in range(12)]), b
fa = e[(e.uid == "A") & (e["var"] == "AET") & (e.month == 1)].set_index("lulc").n_px
print(fa.to_dict())
assert abs(fa["double"] - fa["trees"]) / fa["all"] < 0.1 and abs(fa["double"] + fa["trees"] - fa["all"]) <= 2
assert e[(e.uid == "A") & (e["var"] == "PET")].mm_day.min() > 5
print("PASS")
