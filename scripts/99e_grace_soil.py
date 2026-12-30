#!/usr/bin/env python
"""The soil-water part of GRACE's yearly change over the sub-basin, and the GRACE target without it (27 Dec 2026).

WHY: GRACE sees all water. The model's side of the GRACE term is groundwater only, so whatever the soil holds more
(or less) one April-May than the last is fitted as groundwater unless it is taken out first. The standard practice
(GRACE minus a land model's soil moisture) is followed with two land models, because they disagree and the
disagreement is the uncertainty of the correction; SMAP Level 4 (root zone only) is shown beside them as a check.

  python scripts/99e_grace_soil.py <root> [sub=KRU]
reads   data/raw/soil_moisture/{gldas,era5,smap} (78), data/interim/locator_<sub>.gpkg (sub-basin outline),
        data/interim/grace_<sub>_yearly_nores.csv (GRACE yearly change less reservoirs, 77g)
writes  data/processed/soil_water_<sub>_yearly.csv   April-May soil water per product and year, basin mean
        data/interim/grace_<sub>_yearly_nores_nosoil_<product>.csv   the target with that product's soil change out
Water year y = April-May of y to April-May of y+1, as in the GRACE file.
"""
import sys
from pathlib import Path

import geopandas as gpd
import netCDF4
import numpy as np
import pandas as pd
import xarray as xr
from shapely import contains_xy

ROOT = Path(sys.argv[1])
ARGS = dict(a.split("=", 1) for a in sys.argv[2:] if "=" in a)
SUB = ARGS.get("sub", "KRU")
# raw=<folder>: the soil-moisture grids of another clone (they cover a box, so one download serves neighbours)
RAW, I, P = Path(ARGS["raw"]) if "raw" in ARGS else ROOT / "data/raw/soil_moisture", ROOT / "data/interim", ROOT / "data/processed"
poly = gpd.read_file(I / f"locator_{SUB}.gpkg", layer="sub").to_crs(4326).union_all()


def inside(lon2, lat2):
    return contains_xy(poly, lon2, lat2)


def bmean(a, m):
    a = np.where(m, a, np.nan)
    return float(np.nanmean(a))


rows = []
for f in sorted((RAW / "era5").glob("*.nc")):
    x = xr.open_dataset(f)
    lon2, lat2 = np.meshgrid(x.longitude.values, x.latitude.values)
    m = inside(lon2, lat2)
    top = x.volumetric_soil_water_layer_1 * 70 + x.volumetric_soil_water_layer_2 * 210 + x.volumetric_soil_water_layer_3 * 720
    low = x.volumetric_soil_water_layer_4 * 1890
    for k, t in enumerate(x.time.values):
        rows.append(dict(product="era5", date=pd.Timestamp(t), top1m_mm=bmean(top.values[k], m), below_mm=bmean(low.values[k], m),
                         cells=int(m.sum())))
for f in sorted((RAW / "gldas").glob("*.nc4")):
    x = xr.open_dataset(f)
    lon2, lat2 = np.meshgrid(x.lon.values, x.lat.values)
    m = inside(lon2, lat2)
    top = (x.SoilMoi0_10cm_inst + x.SoilMoi10_40cm_inst + x.SoilMoi40_100cm_inst).values[0]
    rows.append(dict(product="gldas", date=pd.Timestamp(f.stem[-8:]) + pd.Timedelta(days=14), top1m_mm=bmean(top, m),
                     below_mm=bmean(x.SoilMoi100_200cm_inst.values[0], m), cells=int(m.sum())))
for f in sorted((RAW / "smap").glob("*.nc4")):
    d = netCDF4.Dataset(str(f))
    m = inside(np.ma.filled(d["cell_lon"][:], np.nan), np.ma.filled(d["cell_lat"][:], np.nan))
    rz = np.ma.filled(d["Geophysical_Data"]["sm_rootzone"][:].astype(float), np.nan)
    rz[rz < 0] = np.nan
    rows.append(dict(product="smap", date=pd.Timestamp(f.stem[-8:]), top1m_mm=bmean(rz, m) * 1000, below_mm=np.nan,
                     cells=int(m.sum())))
S = pd.DataFrame(rows)
print("grid cells inside the sub-basin:", S.groupby("product").cells.first().to_dict())
S["total_mm"] = S.top1m_mm + S.below_mm.fillna(0)
am = S[S.date.dt.month.isin([4, 5])].assign(year=lambda d: d.date.dt.year, month=lambda d: d.date.dt.month)
# a year's value = mean of the April mean and the May mean (as for the reservoirs), both months required
mon = am.groupby(["product", "year", "month"])[["top1m_mm", "total_mm"]].mean().unstack("month")
ok = mon.notna().all(axis=1)
Y = pd.DataFrame({"top1m_mm": mon["top1m_mm"].mean(axis=1), "total_mm": mon["total_mm"].mean(axis=1)})[ok].reset_index()
Y["n_dates"] = [int(((am["product"] == p_) & (am.year == y_)).sum()) for p_, y_ in zip(Y["product"], Y.year)]
Y = Y.sort_values(["product", "year"])
for c in ("top1m_mm", "total_mm"):
    nxt = Y.groupby("product")[c].shift(-1)
    gap = Y.groupby("product").year.shift(-1) - Y.year
    Y["d_" + c] = (nxt - Y[c]).where(gap == 1)  # change over water year y: April-May y+1 less April-May y
Y = Y.rename(columns={"year": "water_year"})
Y.round(1).to_csv(P / f"soil_water_{SUB}_yearly.csv", index=False)
print("\nApril-May soil water (mm, basin mean) and its change over the water year that starts then:")
print(Y.round(1).to_string(index=False))
# seasonal swing, for the comparison with the soil bucket
S["month"] = S.date.dt.month
print("\nmean by month, top 1 m (mm):")
print(S.pivot_table(index="product", columns="month", values="top1m_mm").round(0).to_string())

# grace=grace_<sub>_yearly.csv for a sub-basin with no bulletin reservoir inside it (upper Tapi, 30 Dec 2026): the GRACE
# change is then used as it is, and the output keeps its usual name so that the fit finds it
g = I / ARGS.get("grace", f"grace_{SUB}_yearly_nores.csv")
if g.exists():
    G = pd.read_csv(g)
    tab = G[["year", "dtws_mm"]].rename(columns={"dtws_mm": "grace_less_reservoirs"})
    for prod in ("gldas", "era5"):
        d = Y[Y["product"] == prod].set_index("water_year").d_total_mm
        H = G.copy()
        H["soil_mm"] = H.year.map(d)
        H = H[H.soil_mm.notna()]  # a year without the soil change is left out, not passed through uncorrected
        H["dtws_nores_mm"] = H.dtws_mm
        H["dtws_mm"] = (H.dtws_nores_mm - H.soil_mm).round(1)
        H.round(2).to_csv(I / f"grace_{SUB}_yearly_nores_nosoil_{prod}.csv", index=False)
        tab["soil_" + prod] = tab.year.map(d)
        tab["target_" + prod] = tab.year.map(H.set_index("year").dtws_mm)
    tab["soil_top1m_smap"] = tab.year.map(Y[Y["product"] == "smap"].set_index("water_year").d_top1m_mm)
    print("\nGRACE yearly change (mm): less reservoirs; soil change by product; target with the soil out:")
    print(tab.round(1).to_string(index=False))
    both = tab.dropna(subset=["target_gldas", "target_era5"])
    print(f"\nmeans: GRACE less reservoirs {tab.grace_less_reservoirs.mean():.1f} ({len(tab)} years); with GLDAS soil out "
          f"{tab.target_gldas.mean():.1f} ({tab.target_gldas.notna().sum()} years); with ERA5 soil out "
          f"{tab.target_era5.mean():.1f} ({tab.target_era5.notna().sum()} years); on the {len(both)} years both have: "
          f"{both.grace_less_reservoirs.mean():.1f} / {both.target_gldas.mean():.1f} / {both.target_era5.mean():.1f}")
