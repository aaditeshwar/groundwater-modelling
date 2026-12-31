"""Cut the elevation and land-use rasters to one micro-watershed (or a village's MWS), for a 3D picture of the
ground surface above the village block diagram (community page, U1.1).

Why: the block diagram shows the stores and flows below ground as a drawing; the surface above it can be the real
one, built from the elevation model with the land use draped over it, so that people recognise their own place
(streams in the valley, fields, trees, the settlement).

Inputs : <ACT4D_ROOT>/base_layers/dem/dem.tif (about 30 m),
         <ACT4D_ROOT>/base_layers/lulc/lulc_v4_<year>_<year+1>.tif (about 10 m; the layer 09h already reads),
         <ACT4D_ROOT>/base_layers/Microwatershed_v2_with_details.fgb
Outputs: data/interim/surface_<uid>.npz  dem (m), lulc (codes, on the elevation grid by nearest cell), inside
         (cells in the MWS), lon and lat of the cell centres, outline (lon, lat of the MWS boundary)
         and, printed, the share of each land-use code inside the MWS, to hold against the CoRE API's land-use areas.
         With basin=<code> also: pour (lon, lat of the MWS's pour point, the cell of largest catchment area inside it,
         from data/interim/basin_<code>_mws_outlets.csv) and entries (lon, lat, catchment km2 of the pour points of the
         MWS that drain straight into this one, from basin_<code>_mws_links_rw.csv), so that the picture can be turned
         with the pour point towards the viewer and the largest entry point on the far side (user, 31 Dec 2026).
Usage  : python scripts/98s_surface_clip.py <root> uid=18_44157 year=2023 [pad=0.004] [basin=04]
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import rasterio
import rasterio.features
import rasterio.warp
import rasterio.windows

sys.path.insert(0, str(Path(__file__).resolve().parent))
import settings  # noqa: E402
import gisutil  # noqa: E402


def main():
    root = Path(sys.argv[1]).resolve()
    kw = dict(a.split("=", 1) for a in sys.argv[2:])
    uid, year, pad = kw["uid"], int(kw.get("year", 2023)), float(kw.get("pad", 0.004))
    src = Path(settings.ACT4D_ROOT)
    mws = gisutil.read_in(src / "base_layers" / "Microwatershed_v2_with_details.fgb", [uid]).to_crs(4326)
    geom = mws.geometry.iloc[0]
    x0, y0, x1, y1 = geom.bounds
    with rasterio.open(src / "base_layers" / "dem" / "dem.tif") as d:
        g = mws.to_crs(d.crs).geometry.iloc[0]
        b = g.bounds
        win = rasterio.windows.from_bounds(b[0] - pad, b[1] - pad, b[2] + pad, b[3] + pad, d.transform).round_offsets().round_lengths()
        dem = d.read(1, window=win).astype("float32")
        tr = d.window_transform(win)
        crs = d.crs
        if d.nodata is not None:
            dem[dem == d.nodata] = np.nan
    inside = rasterio.features.rasterize([(g, 1)], out_shape=dem.shape, transform=tr, fill=0, dtype="uint8").astype(bool)
    lulc = np.zeros(dem.shape, dtype="uint8")
    with rasterio.open(src / "base_layers" / "lulc" / f"lulc_v4_{year}_{year + 1}.tif") as l:
        rasterio.warp.reproject(rasterio.band(l, 1), lulc, dst_transform=tr, dst_crs=crs, resampling=rasterio.warp.Resampling.nearest)
        gl = mws.to_crs(l.crs).geometry.iloc[0]
        wl = rasterio.windows.from_bounds(*gl.bounds, l.transform).round_offsets().round_lengths()
        full = l.read(1, window=wl)
        m = rasterio.features.rasterize([(gl, 1)], out_shape=full.shape, transform=l.window_transform(wl), fill=0, dtype="uint8").astype(bool)
        px = abs(l.transform.a * l.transform.e)
        unit = "deg2" if l.crs.is_geographic else "m2"
    # catchment area of every cell (the raster the pour points come from), on the elevation grid, to draw the drainage
    # lines on the surface: the largest value of the source cells that fall in each elevation cell
    ca = np.zeros(dem.shape, dtype="float32")
    CA_DIR = "original/pan_india/drainage_layers/catchment_area_single_flow_maps_raster_catchment_area_singleflow"
    bw, bs, be, bn = rasterio.warp.transform_bounds(crs, "EPSG:4326", *rasterio.transform.array_bounds(dem.shape[0], dem.shape[1], tr))
    for f in sorted((src / CA_DIR).glob("*.tif")):
        with rasterio.open(f) as c:
            cb = rasterio.warp.transform_bounds(c.crs, "EPSG:4326", *c.bounds)
            if cb[2] < bw or cb[0] > be or cb[3] < bs or cb[1] > bn:
                continue
            part = np.zeros(dem.shape, dtype="float32")
            rasterio.warp.reproject(rasterio.band(c, 1), part, dst_transform=tr, dst_crs=crs, resampling=rasterio.warp.Resampling.max,
                                    src_nodata=c.nodata, dst_nodata=0)
            ca = np.maximum(ca, np.nan_to_num(part, nan=0))
            print(f"catchment-area raster {f.name}: cell {abs(c.transform.a):.3g} {'deg' if c.crs.is_geographic else 'm'}, largest value inside the MWS {float(ca[inside].max()):.4g}")
    cols, rows = np.meshgrid(np.arange(dem.shape[1]) + 0.5, np.arange(dem.shape[0]) + 0.5)
    xs, ys = rasterio.transform.xy(tr, rows - 0.5, cols - 0.5, offset="center")
    lon, lat = rasterio.warp.transform(crs, "EPSG:4326", np.ravel(xs), np.ravel(ys))
    out = root / "data" / "interim" / f"surface_{uid}.npz"
    pour, entries = np.zeros((0,)), np.zeros((0, 3))
    if "basin" in kw:
        I = root / "data" / "interim"
        o = pd.read_csv(I / f"basin_{kw['basin']}_mws_outlets.csv", dtype={"uid": str}).set_index("uid")
        l = pd.read_csv(I / f"basin_{kw['basin']}_mws_links_rw.csv", dtype={"uid": str, "downstream": str})
        if uid in o.index:
            pour = o.loc[uid, ["outlet_lon", "outlet_lat"]].to_numpy(float)
        up = [u for u in l.loc[l.downstream == uid, "uid"] if u in o.index]
        entries = o.loc[up, ["outlet_lon", "outlet_lat", "raster_drainage_km2"]].to_numpy(float).reshape(-1, 3)
        print(f"pour point {pour.round(5).tolist()}, catchment {o.loc[uid, 'raster_drainage_km2'] if uid in o.index else float('nan'):.1f} km2; "
              f"{len(up)} MWS drain straight into it: {dict(zip(up, entries[:, 2].round(1)))}")
    np.savez_compressed(out, dem=dem, lulc=lulc, inside=inside, lon=np.reshape(lon, dem.shape).astype("float32"),
                        lat=np.reshape(lat, dem.shape).astype("float32"), pour=pour, entries=entries, ca=ca, outline=np.array(geom.exterior.coords if geom.geom_type == "Polygon"
                                                                                           else max(geom.geoms, key=lambda q: q.area).exterior.coords))
    v = full[m]
    n = np.bincount(v, minlength=14)
    print(f"{uid}: elevation grid {dem.shape}, {int(inside.sum())} cells inside, {np.nanmin(dem[inside]):.0f} to {np.nanmax(dem[inside]):.0f} m")
    print(f"land use {year}-{year + 1}: {len(v)} cells of {px:.3g} {unit} inside the MWS; share by code:")
    for k, c in enumerate(n):
        if c:
            print(f"  code {k}: {c / len(v):.4f}")
    print("wrote", out, f"{out.stat().st_size / 1e3:.0f} kB")


if __name__ == "__main__":
    main()
