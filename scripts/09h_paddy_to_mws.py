"""Paddy rice share of each pilot micro-watershed (MWS), overall and within the LULC crop classes, from the 30 m
paddy maps of Zhao et al. 2026 (ESSD 18, 5583; values 1/2/3 = single/double/triple rice; clipped to India by the
user into data/raw/external/paddy_ssea/india_paddy_<year>.tif).

Why: irrigated kharif paddy has about the same ET as rain-fed kharif crops, so "ET above single-kharif pixels"
(script 45) sees almost no kharif irrigation where paddy dominates (Pehowa: 38 mm/yr against CGWB 343 mm). The
paddy share tells script 45 where to add the paddy irrigation requirement explicitly.

Run in WSL from the groundwater-modelling folder (same environment as 09c):
    python3 scripts/09h_paddy_to_mws.py --src /mnt/act4d/core_stack_data

Pairs each paddy map with the LULC v4 year nearest to it (2015 map -> LULC 2017-18, 2024 map -> LULC 2024-25).
LULC (10 m) is taken to the 30 m paddy grid by the most common class.
Output: data/interim/paddy_mws_pilots.csv
  uid, paddy_year, lulc_year, n_px (30 m pixels in the MWS), f_paddy (share of MWS pixels that are rice),
  f_paddy2 (share with 2 or 3 rice crops), and for c in single_kharif, double, triple: n_<c> (pixels of the
  class) and f_paddy_<c> (share of those pixels that are rice)
"""
import settings  # .env: paths to the NFS mount, key files, SEFT
import argparse
import time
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
PADDY = ROOT / "data" / "raw" / "external" / "paddy_ssea"
PAIRS = {2015: 2017, 2024: 2024}
CLASSES = {8: "single_kharif", 10: "double", 11: "triple"}


def log(msg):
    print(time.strftime("[%H:%M:%S]"), msg, flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", default=settings.ACT4D_ROOT)
    a = ap.parse_args()
    src = Path(a.src)
    uids = sorted(pd.read_csv(INTERIM / "mws_fortnight_pilots.csv.gz", usecols=["uid"]).uid.astype(str).unique())
    log(f"reading {len(uids)} MWS polygons")
    where = "uid IN (" + ",".join("'" + u + "'" for u in uids) + ")"
    mws = pyogrio.read_dataframe(src / "base_layers" / "Microwatershed_v2_with_details.fgb", where=where)
    rows = []
    for py, ly in PAIRS.items():
        pp = PADDY / f"india_paddy_{py}.tif"
        lp = src / "base_layers" / "lulc" / f"lulc_v4_{ly}_{ly + 1}.tif"
        with rasterio.open(pp) as pr, rasterio.open(lp) as lr:
            g4326 = mws.to_crs(pr.crs)
            for i, (u, g) in enumerate(zip(g4326.uid, g4326.geometry)):
                minx, miny, maxx, maxy = g.bounds
                w = from_bounds(minx, miny, maxx, maxy, pr.transform).round_offsets().round_lengths()
                a_ = pr.read(1, window=w, boundless=True, fill_value=255)
                tr = pr.window_transform(w)
                inside = ~geometry_mask([g], out_shape=a_.shape, transform=tr, all_touched=False)
                valid = inside & (a_ != 255)
                n = int(valid.sum())
                if n == 0:
                    continue
                rice = valid & (a_ >= 1) & (a_ <= 3)
                cls = np.zeros(a_.shape, dtype="uint8")
                gl = mws.geometry.iloc[i] if lr.crs == mws.crs else mws.to_crs(lr.crs).geometry.iloc[i]
                lx0, ly0, lx1, ly1 = gl.bounds
                lw = from_bounds(lx0, ly0, lx1, ly1, lr.transform).round_offsets().round_lengths()
                la = lr.read(1, window=lw, boundless=True, fill_value=0)
                reproject(la, cls, src_transform=lr.window_transform(lw), src_crs=lr.crs, dst_transform=tr,
                          dst_crs=pr.crs, resampling=Resampling.mode, src_nodata=0, dst_nodata=0)
                r = {"uid": u, "paddy_year": py, "lulc_year": ly, "n_px": n,
                     "f_paddy": rice.sum() / n, "f_paddy2": (valid & (a_ >= 2) & (a_ <= 3)).sum() / n}
                for c, name in CLASSES.items():
                    m = valid & (cls == c)
                    r[f"n_{name}"] = int(m.sum())
                    r[f"f_paddy_{name}"] = (rice & m).sum() / m.sum() if m.sum() else np.nan
                rows.append(r)
                if i % 200 == 0:
                    log(f"paddy {py}: {i + 1} of {len(mws)} MWS")
    out = pd.DataFrame(rows)
    out.round(4).to_csv(INTERIM / "paddy_mws_pilots.csv", index=False)
    log(f"paddy_mws_pilots.csv written: {len(out)} rows")
    print(out.groupby("paddy_year")[["f_paddy", "f_paddy2", "f_paddy_single_kharif", "f_paddy_double"]]
          .describe().T.round(3).to_string())


if __name__ == "__main__":
    main()
