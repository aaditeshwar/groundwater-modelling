"""Point covariates at each pilot well from downloaded rasters (data/raw/external, see docs/DOWNLOADS.md).

Why: the per-well amplification in script 53 needs physical predictors of how strongly a well swings, so that a
tehsil left out of the fit gets a sensible amplitude. Thin weathered zones (little storage) swing more for the
same recharge; thick sediments swing less.

Layers (Pelletier et al. 2016, 30 arcsec ~ 1 km):
  thick_avg_m      average soil + sedimentary deposit thickness (india_thickness_avg.tif, clipped by the user)
  regolith_m       upland hill-slope regolith thickness
  sediment_m       upland valley-bottom and lowland sedimentary deposit thickness
Values are read at the well and as the mean of the 3 x 3 cells around it (~3 km), because the wells sit at a
point but the layers are coarse. Nodata / negative values -> missing.

Output: data/interim/wells_point_covariates.csv (source, station_id, thick_avg_m, regolith_m, sediment_m, *_3x3)
Usage : python scripts/09g_well_point_covariates.py [repo_root]
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import rasterio

ROOT = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parents[1]
X = ROOT / "data" / "raw" / "external" / "pelletier_thickness"
LAYERS = {"thick_avg_m": X / "india_thickness_avg.tif",
          "regolith_m": X / "Global_Soil_Regolith_Sediment_1304/data/upland_hill-slope_regolith_thickness.tif",
          "sediment_m": X / "Global_Soil_Regolith_Sediment_1304/data/"
                            "upland_valley-bottom_and_lowland_sedimentary_deposit_thickness.tif"}


def sample(path, lon, lat):
    with rasterio.open(path) as r:
        rows, cols = rasterio.transform.rowcol(r.transform, lon, lat)
        rows, cols = np.asarray(rows), np.asarray(cols)
        r0, r1 = max(rows.min() - 1, 0), min(rows.max() + 2, r.height)
        c0, c1 = max(cols.min() - 1, 0), min(cols.max() + 2, r.width)
        win = rasterio.windows.Window(c0, r0, c1 - c0, r1 - r0)
        a = r.read(1, window=win).astype(float)
        if r.nodata is not None:
            a[a == r.nodata] = np.nan
    a[a < 0] = np.nan
    rr, cc = rows - r0, cols - c0
    pt = a[rr, cc]
    nb = np.array([np.nanmean(a[max(i - 1, 0):i + 2, max(j - 1, 0):j + 2]) for i, j in zip(rr, cc)])
    return pt, nb


def main():
    w = pd.read_csv(ROOT / "data/interim/wells_mws_pilots.csv", dtype={"station_id": str, "uid": str})
    w = w.drop_duplicates(["source", "station_id"]).reset_index(drop=True)
    out = w[["source", "station_id"]].copy()
    for k, p in LAYERS.items():
        out[k], out[k + "_3x3"] = sample(p, w.lon.values, w.lat.values)
    out.to_csv(ROOT / "data/interim/wells_point_covariates.csv", index=False)
    print(out.describe().round(1).to_string())


if __name__ == "__main__":
    main()
