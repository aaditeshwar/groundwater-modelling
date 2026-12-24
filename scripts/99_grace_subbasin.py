"""GRACE/GRACE-FO total water storage change over the modelled sub-basin, by water year (plan A5, the storage term).

Why: the micro-watershed model's net yearly change in groundwater storage, summed over the sub-basin, is free to drift
when the recharge factor is fitted (S2scr). GRACE measures the change in all water stored (groundwater, soil
moisture, surface water, snow) over large areas. Over a water year (May to May) the soil and the small surface stores
mostly return to their dry-season state, so the year's change in total storage is mostly groundwater plus the large
reservoirs; it constrains the model's net yearly groundwater change, which the wells see only point by point.

Data: JPL mascons RL06.3 CRI (0.5 deg grid of 3 deg equal-area mascons), lwe_thickness in cm, monthly; the land
scale factors are not applied (they are for sub-mascon leakage; the sub-basin spans several mascons). Each MWS takes
the value of the grid cell holding its centroid; the sub-basin value is the area-weighted mean.
Water year Y = May Y to May Y+1: dTWS = mean(April-May of Y+1) - mean(April-May of Y), mm. GRACE has a gap
(July 2017 - May 2018) between the two missions: years whose ends fall in it are left out.

Inputs : DATA (useful-water-datasets raw/external/grace_jpl_mascon/GRCTellus.JPL.*.nc), --grace PATH;
         data/interim/mws_centroids_pilots.csv (uid, lon, lat, area_ha)
Output : data/interim/grace_<sub>_yearly.csv (year, dtws_mm, n_months), printed table
Usage  : python scripts/99_grace_subbasin.py [repo_root] --grace PATH [--sub KRU]
"""
import argparse
from pathlib import Path

import numpy as np
import pandas as pd


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("root", nargs="?", default=str(Path(__file__).resolve().parents[1]))
    ap.add_argument("--grace", required=True)
    ap.add_argument("--sub", default="KRU")
    a = ap.parse_args()
    import xarray as xr
    I = Path(a.root) / "data" / "interim"
    c = pd.read_csv(I / "mws_centroids_pilots.csv", dtype={"uid": str}).drop_duplicates("uid")
    ds = xr.open_dataset(a.grace, decode_times=True)
    v = ds["lwe_thickness"]
    lon = ds["lon"].values
    lon_q = np.where(c.lon.values < 0, c.lon.values + 360, c.lon.values) if lon.max() > 180 else c.lon.values
    pts = v.sel(lat=xr.DataArray(c.lat.values, dims="m"), lon=xr.DataArray(lon_q, dims="m"), method="nearest")
    w = c.area_ha.values / c.area_ha.values.sum()
    ts = pd.Series((pts.values * w[None, :]).sum(axis=1) * 10.0, index=pd.to_datetime(ds["time"].values))  # cm -> mm
    ts = ts.groupby([ts.index.year, ts.index.month]).mean()
    ts.index = pd.MultiIndex.from_tuples(ts.index, names=["y", "m"])
    rows = []
    for Y in range(2016, 2025):
        a0 = [ts.get((Y, mth)) for mth in (4, 5)]
        a1 = [ts.get((Y + 1, mth)) for mth in (4, 5)]
        a0, a1 = [x for x in a0 if x is not None], [x for x in a1 if x is not None]
        if a0 and a1:
            rows.append(dict(year=Y, dtws_mm=round(float(np.mean(a1) - np.mean(a0)), 1), n_months=len(a0) + len(a1)))
    out = pd.DataFrame(rows)
    out.to_csv(I / f"grace_{a.sub}_yearly.csv", index=False)
    print(f"GRACE over {a.sub}: {len(c)} MWS, {pts.shape[1]} points; cells used {len(set(zip(pts.lat.values, pts.lon.values)))}")
    print(out.to_string(index=False))


if __name__ == "__main__":
    main()
