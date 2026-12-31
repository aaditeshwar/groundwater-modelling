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
Usage  : python scripts/98s_surface_clip.py <root> uid=18_44157 year=2023 [pad=0.004]
"""
import sys
from pathlib import Path

import numpy as np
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
    cols, rows = np.meshgrid(np.arange(dem.shape[1]) + 0.5, np.arange(dem.shape[0]) + 0.5)
    xs, ys = rasterio.transform.xy(tr, rows - 0.5, cols - 0.5, offset="center")
    lon, lat = rasterio.warp.transform(crs, "EPSG:4326", np.ravel(xs), np.ravel(ys))
    out = root / "data" / "interim" / f"surface_{uid}.npz"
    np.savez_compressed(out, dem=dem, lulc=lulc, inside=inside, lon=np.reshape(lon, dem.shape).astype("float32"),
                        lat=np.reshape(lat, dem.shape).astype("float32"), outline=np.array(geom.exterior.coords if geom.geom_type == "Polygon"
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
