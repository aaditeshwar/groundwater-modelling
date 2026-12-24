"""CoRE terrain (landform) classes at each well and as shares of each MWS, read from the terrain raster on the mount,
and checked against the terrain shares the CoRE API gives per MWS (plan A2b).

Why: within an MWS, ridges drain fast and valleys slowly (WELL Labs, Jalna 2024-25); the observation wells sit in one
position, not at the MWS average, so the swing they see differs from the MWS's. Each well's class (grouped into
valley / slope / ridge) can then scale the predicted change, and each MWS's shares can enter k and d0.

The raster's class codes are not documented in the file. The API's per-MWS shares (plain_area, valley_area,
ridge_area, hill_slope_area, slopy_area; data/raw/core_stack/static/terrain.csv, from 08b) are computed from the same
classification, so regressing each API share on the raster's class shares (non-negative least squares) tells which
codes make up which API group. That is the check of the mount layer against the API, and it gives the grouping.

Inputs : <ACT4D_ROOT>/base_layers/terrain_raster_fabdam_pan_india.tif (uint8, 30 m, EPSG:4326, codes 0-11; 0 taken
         as no data), base_layers/Microwatershed_v2_with_details.fgb, data/interim/wells_mws_pilots.csv,
         data/interim/mws_fortnight_pilots.csv.gz, data/raw/core_stack/static/terrain.csv
Outputs: data/interim/mws_terrain_classes.csv   uid, share_1 .. share_11 (of classified cells), n_cells
         data/interim/wells_terrain_class.csv   source, station_id, uid, class (mode of the 3 x 3 cells), class_1cell
         data/interim/terrain_class_vs_api.csv  NNLS weight of each raster code in each API group, and the fit (R2)
Usage  : python scripts/09t_terrain_classes.py [repo_root] [--raster PATH]
"""
import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import rasterio
import rasterio.mask
from scipy.optimize import nnls

sys.path.insert(0, str(Path(__file__).resolve().parent))
import settings  # noqa: E402
import gisutil  # noqa: E402

NCL = 11


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("root", nargs="?", default=str(Path(__file__).resolve().parents[1]))
    ap.add_argument("--raster", default=str(Path(settings.ACT4D_ROOT) / "base_layers" / "terrain_raster_fabdam_pan_india.tif"))
    a = ap.parse_args()
    root = Path(a.root)
    I = root / "data" / "interim"
    uids = pd.read_csv(I / "mws_fortnight_pilots.csv.gz", usecols=["uid"], dtype={"uid": str}).uid.unique()
    mws = gisutil.read_in(Path(settings.ACT4D_ROOT) / "base_layers" / "Microwatershed_v2_with_details.fgb", uids)
    mws["uid"] = mws.uid.astype(str)
    rows = []
    with rasterio.open(a.raster) as r:
        mws = mws.to_crs(r.crs)
        for u, geom in zip(mws.uid, mws.geometry):
            try:
                arr, _ = rasterio.mask.mask(r, [geom], crop=True, filled=True, nodata=0)
            except ValueError:
                continue
            v = arr[0].ravel()
            v = v[(v >= 1) & (v <= NCL)]
            cnt = np.bincount(v, minlength=NCL + 1)[1:]
            rows.append(dict(uid=u, n_cells=int(cnt.sum()), **{f"share_{k + 1}": c / max(cnt.sum(), 1)
                                                                 for k, c in enumerate(cnt)}))
        sh = pd.DataFrame(rows).drop_duplicates("uid")
        sh.round(4).to_csv(I / "mws_terrain_classes.csv", index=False)
        print(f"MWS class shares: {len(sh)} of {len(uids)} MWS")
        w = pd.read_csv(I / "wells_mws_pilots.csv", dtype={"station_id": str, "uid": str})
        w = w.drop_duplicates(["source", "station_id"]).reset_index(drop=True)
        w = w[w.uid.isin(set(uids))].reset_index(drop=True)
        rr, cc = rasterio.transform.rowcol(r.transform, w.lon.values, w.lat.values)
        cl, c1 = [], []
        for i, j in zip(rr, cc):
            blk = r.read(1, window=rasterio.windows.Window(j - 1, i - 1, 3, 3))
            v = blk.ravel()
            v = v[(v >= 1) & (v <= NCL)]
            cl.append(int(np.bincount(v).argmax()) if len(v) else 0)
            c1.append(int(blk[1, 1]) if blk.shape == (3, 3) else 0)
        w["class"], w["class_1cell"] = cl, c1
        w[["source", "station_id", "uid", "class", "class_1cell"]].to_csv(I / "wells_terrain_class.csv", index=False)
        print("wells by class:", w["class"].value_counts().sort_index().to_dict())
    # check against the API's groups
    te = pd.read_csv(root / "data/raw/core_stack/static/terrain.csv", dtype={"uid": str}).drop_duplicates("uid")
    te = te.set_index("uid")
    groups = {"plain": te.plain_area, "valley": te.valley_area, "ridge": te.ridge_area,
              "slope": te.hill_slope_area.fillna(0) + te.slopy_area.fillna(0)}
    X = sh.set_index("uid")[[f"share_{k + 1}" for k in range(NCL)]]
    out = []
    for gname, y in groups.items():
        yy = (y.reindex(X.index) / 100.0).dropna()
        Xm = X.loc[yy.index].values
        coef, _ = nnls(Xm, yy.values)
        pred = Xm @ coef
        r2 = 1 - np.sum((yy.values - pred) ** 2) / max(np.sum((yy.values - yy.mean()) ** 2), 1e-12)
        out.append(dict(group=gname, r2=round(r2, 3), n=len(yy), **{f"code_{k + 1}": round(c, 3) for k, c in enumerate(coef)}))
    cmp_ = pd.DataFrame(out)
    cmp_.to_csv(I / "terrain_class_vs_api.csv", index=False)
    print(cmp_.to_string(index=False))


if __name__ == "__main__":
    main()
