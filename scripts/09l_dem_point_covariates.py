"""Terrain position at each pilot well and over each pilot MWS from a 30 m DEM (Copernicus GLO-30 tiles).

Why: depth to water follows terrain position. Water tables sit deep under ridges and upper slopes and shallow in
valleys and near drains. The CoRE layers give only MWS averages; a well's height relative to its surroundings is
the classic predictor of its depth to water and of how much it swings (wells in local lows get converging
recharge). These covariates feed the depth band and starting-depth estimate (U1) and the well factor (53).

Inputs : data/raw/external/dem/Copernicus_DSM_COG_10_*_DEM.tif  (list in config/dem_tiles_pilots.txt)
         data/interim/wells_mws_pilots.csv, data/interim/mws_centroids_pilots.csv
Outputs: data/interim/wells_dem_covariates.csv   one row per (source, station_id)
         data/interim/mws_dem_covariates.csv     one row per MWS uid

Per well (window around the point; elevations in m, distances in m):
  elev        mean of the 3 x 3 pixels at the well
  tpi_300 / tpi_1k / tpi_3k   elev minus the mean elevation within 300 m / 1 km / 3 km (topographic position:
                              negative = valley, positive = ridge)
  hal_500 / hal_1k / hal_3k   elev minus the lowest elevation within 500 m / 1 km / 3 km (height above the local
                              low point, a stand-in for height above drainage)
  pct_1k      share of pixels within 1 km lower than the well (0 = lowest, 1 = highest)
  slope_deg   slope at the well from the 3 x 3 neighbourhood
Per MWS (square window of the MWS's area around its centroid, capped at 6 km):
  elev_mean, relief (p95 - p5), slope_mean_deg, and the distribution of pixel height above the lowest point within
  1 km (hal1k_p10, hal1k_p50, hal1k_p90): how much of the MWS is valley floor vs upland.

Usage (WSL, from the repository root): python scripts/09l_dem_point_covariates.py [repo_root] [--fetch-tiles]
--fetch-tiles first downloads the missing Copernicus GLO-30 tiles for the pilot and neighbour MWS from the public
AWS bucket (copernicus-dem-30m) and rewrites config/dem_tiles_pilots.txt. Also writes
data/interim/mws_dem_covariates_neighbours.csv for the neighbours outside the pilot set (09e).
Needs rasterio and numpy; builds data/raw/external/dem/dem_pilots.vrt with gdalbuildvrt if it is missing.
"""
import shutil
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
import rasterio
from rasterio.windows import from_bounds

ARGS = [x for x in sys.argv[1:] if not x.startswith("--")]
ROOT = Path(ARGS[0]) if ARGS else Path(__file__).resolve().parents[1]
DEM = ROOT / "data" / "raw" / "external" / "dem"
VRT = DEM / "dem_pilots.vrt"
INT = ROOT / "data" / "interim"
M_PER_DEG = 111_320.0


def build_vrt():
    """Mosaic the tiles as a VRT; returns False if gdalbuildvrt is not installed."""
    tiles = sorted(str(p) for p in DEM.glob("Copernicus_DSM_COG_10_*_DEM.tif"))
    if not tiles:
        sys.exit(f"no DEM tiles in {DEM}")
    if shutil.which("gdalbuildvrt") is None:
        return False
    print(f"{len(tiles)} tiles -> {VRT.name}")
    subprocess.run(["gdalbuildvrt", "-q", str(VRT)] + tiles, check=True)
    return True


def read_box(ds, lon, lat, half_m):
    """Elevation array of a square of half-width half_m around (lon, lat), with pixel sizes in metres."""
    dlat = half_m / M_PER_DEG
    dlon = half_m / (M_PER_DEG * np.cos(np.radians(lat)))
    win = from_bounds(lon - dlon, lat - dlat, lon + dlon, lat + dlat, ds.transform).round_offsets().round_lengths()
    a = ds.read(1, window=win, boundless=True, fill_value=np.nan, masked=False).astype("float64")
    nod = ds.nodata
    if nod is not None:
        a[a == nod] = np.nan
    a[a < -100] = np.nan
    t = ds.window_transform(win)
    px = abs(t.a) * M_PER_DEG * np.cos(np.radians(lat))
    py = abs(t.e) * M_PER_DEG
    # row/col of the centre point
    r, c = ~t * (lon, lat)
    return a, px, py, int(np.floor(c)), int(np.floor(r))


def disc(a, px, py, r0, c0, rad_m):
    yy, xx = np.indices(a.shape)
    d = np.hypot((xx - c0) * px, (yy - r0) * py)
    return a[(d <= rad_m) & np.isfinite(a)]


def well_terrain(ds, lon, lat):
    a, px, py, c0, r0 = read_box(ds, lon, lat, 3_100)
    out = {}
    if not (0 < r0 < a.shape[0] - 1 and 0 < c0 < a.shape[1] - 1) or np.isnan(a[r0, c0]):
        return out
    nb = a[r0 - 1:r0 + 2, c0 - 1:c0 + 2]
    e = float(np.nanmean(nb))
    out["elev"] = e
    gy, gx = np.gradient(nb, py, px)
    out["slope_deg"] = float(np.degrees(np.arctan(np.hypot(np.nanmean(gx), np.nanmean(gy)))))
    for lab, rad in (("300", 300), ("1k", 1_000), ("3k", 3_000)):
        v = disc(a, px, py, r0, c0, rad)
        if v.size:
            out[f"tpi_{lab}"] = e - float(v.mean())
    for lab, rad in (("500", 500), ("1k", 1_000), ("3k", 3_000)):
        v = disc(a, px, py, r0, c0, rad)
        if v.size:
            out[f"hal_{lab}"] = e - float(v.min())
    v = disc(a, px, py, r0, c0, 1_000)
    if v.size:
        out["pct_1k"] = float((v < e).mean())
    return out


def local_min(a, px, rad_m):
    """Minimum within a square of half-width rad_m (separable running minimum)."""
    k = max(1, int(round(rad_m / px)))
    b = np.where(np.isfinite(a), a, np.inf)
    from numpy.lib.stride_tricks import sliding_window_view as sw
    pad = np.pad(b, k, constant_values=np.inf)
    m = sw(pad, 2 * k + 1, axis=0).min(axis=-1)
    m = sw(m, 2 * k + 1, axis=1).min(axis=-1)
    m[~np.isfinite(m)] = np.nan
    return m


def mws_terrain(ds, lon, lat, area_ha):
    half = min(0.5 * np.sqrt(area_ha * 1e4), 6_000)
    a, px, py, _, _ = read_box(ds, lon, lat, half + 1_000)
    if np.isfinite(a).sum() < 50:
        return {}
    k = int(round(1_000 / py))
    inner = a[k:-k, k:-k] if a.shape[0] > 2 * k + 5 and a.shape[1] > 2 * k + 5 else a
    hal = (a - local_min(a, py, 1_000))[k:-k, k:-k] if inner is not a else a - np.nanmin(a)
    gy, gx = np.gradient(inner, py, px)
    v = inner[np.isfinite(inner)]
    h = hal[np.isfinite(hal)]
    return {"elev_mean": float(v.mean()), "relief": float(np.percentile(v, 95) - np.percentile(v, 5)),
            "slope_mean_deg": float(np.nanmean(np.degrees(np.arctan(np.hypot(gx, gy))))),
            "hal1k_p10": float(np.percentile(h, 10)), "hal1k_p50": float(np.percentile(h, 50)),
            "hal1k_p90": float(np.percentile(h, 90))}


TILE_URL = "https://copernicus-dem-30m.s3.amazonaws.com/{t}/{t}.tif"  # public bucket, no key


def tile_name(lat, lon):
    la, lo = int(np.floor(lat)), int(np.floor(lon))
    return f"Copernicus_DSM_COG_10_{'N' if la >= 0 else 'S'}{abs(la):02d}_00_{'E' if lo >= 0 else 'W'}{abs(lo):03d}_00_DEM"


def download_tile(requests, url, dest, deadline_s=1800, tries=3):
    """Stream one tile to dest via a .part file, with (connect, read) timeouts and an overall deadline per try:
    a proxy that holds a connection open without sending data would otherwise block for ever. 30 minutes per try:
    through the NFS machine's proxy a 50 MB tile comes at about 70 kB/s (12 minutes)."""
    part = dest.with_suffix(".part")
    for k in range(tries):
        t0 = time.time()
        try:
            with requests.get(url, stream=True, timeout=(30, 60)) as r:
                if r.status_code != 200:
                    return r.status_code
                with open(part, "wb") as fh:
                    for chunk in r.iter_content(1 << 20):
                        fh.write(chunk)
                        if time.time() - t0 > deadline_s:
                            raise TimeoutError(f"over {deadline_s} s")
            part.replace(dest)
            mb = dest.stat().st_size / 1e6
            print(f"  {dest.name}: {mb:.0f} MB in {time.time() - t0:.0f} s ({mb / max(time.time() - t0, 1) * 1000:.0f} kB/s)",
                  flush=True)
            return 200
        except (requests.RequestException, TimeoutError) as e:
            print(f"  {dest.name}: try {k + 1} failed ({type(e).__name__}: {e})", flush=True)
            time.sleep(10 * (k + 1))
    part.unlink(missing_ok=True)
    return "failed after retries"


def fetch_tiles():
    """Download the GLO-30 tiles that the pilot and neighbour MWS (and a 0.1 degree margin) need; True if any new."""
    import requests
    pts = pd.concat([pd.read_csv(INT / f, usecols=["lon", "lat"]) for f in
                     ["mws_centroids_pilots.csv", "mws_centroids_neighbours.csv"] if (INT / f).exists()])
    need = sorted({tile_name(la + dy, lo + dx) for la, lo in zip(pts.lat, pts.lon)
                   for dy in (-0.1, 0, 0.1) for dx in (-0.1, 0, 0.1)})
    DEM.mkdir(parents=True, exist_ok=True)
    (ROOT / "config" / "dem_tiles_pilots.txt").write_text("\n".join(need) + "\n")
    new = 0
    for t in need:
        f = DEM / f"{t}.tif"
        if f.exists():
            continue
        status = download_tile(requests, TILE_URL.format(t=t), f)
        if status == 200:
            new += 1
            print("downloaded", t, flush=True)
        else:
            print(f"{t}: {status if isinstance(status, str) else f'HTTP {status} (sea or no tile)'}", flush=True)
    print(f"{len(need)} tiles needed, {new} downloaded")
    return new > 0


def main():
    if "--fetch-tiles" in sys.argv and fetch_tiles() and VRT.exists():
        VRT.unlink()
    if not VRT.exists() and not build_vrt():
        sys.exit("gdalbuildvrt not found: install GDAL (sudo apt install gdal-bin) or build the VRT elsewhere")
    wells = (pd.read_csv(INT / "wells_mws_pilots.csv", dtype={"station_id": str, "uid": str})
             .drop_duplicates(["source", "station_id"]).dropna(subset=["lat", "lon"]))
    mws = pd.read_csv(INT / "mws_centroids_pilots.csv", dtype={"uid": str}).drop_duplicates("uid")
    t0 = time.time()
    with rasterio.open(VRT) as ds:
        rows = []
        for i, w in enumerate(wells.itertuples(index=False)):
            rows.append({"source": w.source, "station_id": w.station_id, **well_terrain(ds, w.lon, w.lat)})
            if i % 200 == 0:
                print(f"wells {i}/{len(wells)}  {time.time() - t0:.0f}s", flush=True)
        W = pd.DataFrame(rows)
        W.to_csv(INT / "wells_dem_covariates.csv", index=False)
        print(f"wells: {W.elev.notna().sum()} of {len(W)} with elevation")
        rows = []
        for i, m in enumerate(mws.itertuples(index=False)):
            rows.append({"uid": m.uid, **mws_terrain(ds, m.lon, m.lat, m.area_ha)})
            if i % 500 == 0:
                print(f"mws {i}/{len(mws)}  {time.time() - t0:.0f}s", flush=True)
        M = pd.DataFrame(rows)
        M.to_csv(INT / "mws_dem_covariates.csv", index=False)
        nb = INT / "mws_centroids_neighbours.csv"
        if nb.exists():  # neighbours outside the pilot set: their elevation sets their head for lateral flow
            e = pd.read_csv(nb, dtype={"uid": str}).drop_duplicates("uid")
            E = pd.DataFrame([{"uid": m.uid, **mws_terrain(ds, m.lon, m.lat, m.area_ha)}
                              for m in e.itertuples(index=False)])
            E.to_csv(INT / "mws_dem_covariates_neighbours.csv", index=False)
            print(f"neighbour mws: {E.elev_mean.notna().sum()} of {len(E)} with elevation")
        print(f"mws: {M.elev_mean.notna().sum()} of {len(M)} with elevation; total {time.time() - t0:.0f}s")
        print(W.describe().round(1).to_string())


if __name__ == "__main__":
    main()
