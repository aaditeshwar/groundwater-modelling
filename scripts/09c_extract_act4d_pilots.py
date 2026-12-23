"""Extract, for the micro-watersheds (MWS) of the 17 pilot tehsils, what the model needs from the CoRE Stack
data on the NFS mount, as small tables. Run in WSL from the groundwater-modelling folder:

    python3 -m venv ~/venv-gw && . ~/venv-gw/bin/activate && pip install rasterio pyogrio geopandas pandas numpy
    python3 scripts/09c_extract_act4d_pilots.py --src /mnt/act4d/core_stack_data [--only hydrology,connectivity,et]

Pilot MWS uids come from data/interim/mws_fortnight_pilots.csv.gz (07_fetch_mws_fortnight.py).
Outputs (data/interim/):
  act4d_hydrology_pilots.csv.gz  version (hydrology | hydrology_v3), uid, date, value: the raw fortnightly cell of
                                 the pan-India hydrology GeoPackages, every year, for checking against the API
  mws_connectivity.csv.gz        all-India uid, downstream, upstream, direction (from
                                 original/pan_india/hydrological_boundaries/mws_connectivity_vector.geojson)
  act4d_et_pilots.csv.gz         uid, var (AET | PET), wyear (2017 = July 2017 - June 2018), month (1 = July ... 12 = June),
                                 lulc (all | crop_any | single_kharif | single_nonkharif | double | triple | trees | other),
                                 mm_day (mean over pixels), n_px
Rasters: AET_Rasters/AET_AEZ_<z>/AET_<z>_<year>_cog.tif and PET_Rasters/PET_AEZ_<z>/merge_PET_<z>_<year>_cog.tif,
13 bands: 1-12 = mean daily ET in mm/day for July ... June of the water year starting in <year>, 13 = annual
total in mm (checked at one Godda pixel: sum of daily means x days, July-start, equals band 13 to 0.1 mm).
The raster of the AEZ that holds the MWS centroid (AEZ_GeoJSON.geojson, ae_regcode) is used first; a raster
counts as covering the MWS only if its annual band has a positive mean there.
LULC v4 (10 m, classes as LULC v3: 5 crops, 6 trees, 8 single kharif, 9 single non-kharif, 10 double,
11 triple/annual/perennial; v4 adds 13 orchards and plantations) is taken to the 30 m ET grid by the most common class (mode) per ET pixel.
Each step skips outputs that exist; progress is printed.
"""
import settings  # .env: paths to the NFS mount, key files, SEFT
import argparse
import os
import gzip
import time
from pathlib import Path

import numpy as np
import pandas as pd
import pyogrio

import gisutil
import rasterio
from rasterio.features import geometry_mask
from rasterio.warp import Resampling, reproject
from rasterio.windows import from_bounds

ROOT = Path(__file__).resolve().parents[1]
INTERIM = ROOT / "data" / "interim"
GROUPS = {8: "single_kharif", 9: "single_nonkharif", 10: "double", 11: "triple", 6: "trees", 13: "orchards"}
CROP = (5, 8, 9, 10, 11)


def log(msg):
    print(time.strftime("[%H:%M:%S]"), msg, flush=True)


def pilot_uids():
    d = pd.read_csv(INTERIM / "mws_fortnight_pilots.csv.gz", usecols=["uid"])
    return sorted(d.uid.astype(str).unique())


def where_in(uids):
    return "uid IN (" + ",".join("'" + u.replace("'", "") + "'" for u in uids) + ")"



def hydrology(src, uids, append=False):
    out = INTERIM / "act4d_hydrology_pilots.csv.gz"
    old = None
    if out.exists():
        if not append:
            return log(f"{out.name} exists, skipped")
        old = pd.read_csv(out, dtype={"uid": str})
        uids = sorted(set(uids) - set(old.uid))
        if not uids:
            return log(f"{out.name}: no new MWS")
        log(f"{out.name}: adding {len(uids)} new MWS")
    rows = [] if old is None else [old]
    # hydrology_v3 was read only to decide which version matches the API (it does not: PROCESS_FLOW §5 item 7);
    # it is superseded, so only the current layer is read
    for v in ["hydrology"]:
        for f in sorted((src / "base_layers" / v / "fortnightly").glob("hydrology_fortnightly_*.gpkg")):
            log(f"{v}/{f.name}")
            d = gisutil.read_in(f, uids, read_geometry=False)
            dates = [c for c in d.columns if c[:2] == "20" and c[4] == "-"]
            m = d.melt(id_vars=["uid"], value_vars=dates, var_name="date", value_name="value")
            m.insert(0, "version", v)
            rows.append(m)
    pd.concat(rows).to_csv(out, index=False, compression="gzip")
    log(f"{out.name}: {sum(len(r) for r in rows)} rows")


def connectivity(src):
    out = INTERIM / "mws_connectivity.csv.gz"
    if out.exists():
        return log(f"{out.name} exists, skipped")
    f = src / "original" / "pan_india" / "hydrological_boundaries" / "mws_connectivity_vector.geojson"
    log(f"reading {f.name} (attributes only)")
    d = pyogrio.read_dataframe(f, read_geometry=False)
    d.to_csv(out, index=False, compression="gzip")
    log(f"{out.name}: {len(d)} rows, columns {list(d.columns)}")


def et(src, uids, append=False):
    out = INTERIM / "act4d_et_pilots.csv.gz"
    part = INTERIM / "act4d_et_pilots.partial.csv"
    if out.exists():
        if not append:
            return log(f"{out.name} exists, skipped")
        # resume from the finished table: copy it into the partial file, so only new MWS are extracted
        if not part.exists():
            pd.read_csv(out, dtype={"uid": str}).to_csv(part, index=False)
        out.rename(out.with_name("act4d_et_pilots.before_append.csv.gz"))
        log("appending: existing rows copied to the partial file; previous table kept as "
            "act4d_et_pilots.before_append.csv.gz")
    log("reading pilot MWS polygons")
    mws = gisutil.read_in(src / "base_layers" / "Microwatershed_v2_with_details.fgb", uids)
    # ET_WORKERS (2026-12-24, basin builds): MWS are split over that many processes, each writing its own partial
    # file (act4d_et_pilots.partial.<k>.csv); the step resumes from all partial files and merges them at the end
    nw = max(int(os.environ.get("ET_WORKERS", "1") or 1), 1)
    parts = [part] + sorted(INTERIM.glob("act4d_et_pilots.partial.*.csv"))
    done = set()
    for pf in parts:
        if pf.exists() and pf.stat().st_size > 0:
            done |= set(pd.read_csv(pf, usecols=["uid", "var", "wyear"], dtype=str).agg("|".join, axis=1))
    rasters = {}
    for var, folder, pat in [("AET", "AET_Rasters", "AET_AEZ_*/AET_*_{y}_cog.tif"),
                             ("PET", "PET_Rasters", "PET_AEZ_*/merge_PET_*_{y}_cog.tif")]:
        for y in range(2017, 2026):
            rasters[(var, y)] = sorted((src / folder).glob(pat.format(y=y)))
    bounds = {p: rasterio.open(p).bounds for ps in rasters.values() for p in ps}
    # AEZ whose polygon holds each MWS centroid: its raster is tried first (outside its own AEZ a raster
    # may hold zeros rather than nodata)
    aez_file = src / "base_layers" / "AEZ_GeoJSON.geojson"
    home = {}
    if aez_file.exists():
        aez = pyogrio.read_dataframe(aez_file)[["ae_regcode", "geometry"]].to_crs(mws.crs)
        cent = mws.set_index("uid").geometry.representative_point()
        for u, pt in cent.items():
            hit = aez[aez.contains(pt)]
            if len(hit):
                home[u] = f"_AEZ_{int(hit.ae_regcode.iloc[0])}/"
    lulc = {y: src / "base_layers" / "lulc" / f"lulc_v4_{y}_{y + 1}.tif" for y in range(2017, 2026)}
    ctx = dict(rasters=rasters, bounds=bounds, home=home, lulc=lulc, done=done)
    rows = list(mws.itertuples())
    if nw == 1:
        _et_shard(rows, part, ctx, 0, 1)
    else:
        import multiprocessing as mp
        ctx["rows"] = rows  # workers are forked and read their rows from _CTX (itertuples rows do not pickle)
        shards = [(INTERIM / f"act4d_et_pilots.partial.{k}.csv", k, nw) for k in range(nw)]
        global _CTX
        _CTX = ctx
        with mp.get_context("fork").Pool(nw) as pool:
            pool.starmap(_et_worker, shards)
    frames = [pd.read_csv(pf, dtype={"uid": str}) for pf in [part] + sorted(INTERIM.glob("act4d_et_pilots.partial.*.csv"))
              if pf.exists() and pf.stat().st_size > 0]
    pd.concat(frames).drop_duplicates(["uid", "var", "wyear", "month", "lulc"]).to_csv(out, index=False,
                                                                                      compression="gzip")
    for pf in [part] + sorted(INTERIM.glob("act4d_et_pilots.partial.*.csv")):
        if pf.exists():
            pf.unlink()
    log(f"{out.name} written")


_CTX = None


def _et_worker(pf, k, nw):
    _et_shard(_CTX["rows"][k::nw], pf, _CTX, k, nw)


def _et_shard(rows, pf, ctx, k, nw):
    rasters, bounds, home, lulc, done = ctx["rasters"], ctx["bounds"], ctx["home"], ctx["lulc"], ctx["done"]
    new = not (pf.exists() and pf.stat().st_size > 0)
    fh = open(pf, "a")
    if new:
        fh.write("uid,var,wyear,month,lulc,mm_day,n_px\n")
    for i, r in enumerate(rows):
        g = r.geometry
        minx, miny, maxx, maxy = g.bounds
        for (var, y), paths in rasters.items():
            if f"{r.uid}|{var}|{y}" in done:
                continue
            cands = [p for p in paths if bounds[p].left <= minx and bounds[p].right >= maxx
                     and bounds[p].bottom <= miny and bounds[p].top >= maxy]
            cands += [p for p in paths if p not in cands and bounds[p].left < maxx and bounds[p].right > minx
                      and bounds[p].bottom < maxy and bounds[p].top > miny]
            cands.sort(key=lambda p: home.get(r.uid, "?") not in str(p))
            res = None
            for p in cands:  # AEZ rasters overlap at their edges: take the first with data inside the MWS
                with rasterio.open(p) as ds:
                    w = from_bounds(minx, miny, maxx, maxy, ds.transform).round_offsets().round_lengths()
                    a = ds.read(window=w, boundless=True, fill_value=np.nan).astype("float64")
                    tr = ds.window_transform(w)
                    inside = ~geometry_mask([g], out_shape=a.shape[1:], transform=tr, all_touched=False)
                    a[:, ~inside] = np.nan
                    a[:12][(a[:12] < 0) | (a[:12] > 30)] = np.nan  # nodata (-9999) and impossible daily values
                    a[12][a[12] < 0] = np.nan
                    if np.isfinite(a[:12]).any() and np.nanmean(a[12]) > 0 if a.shape[0] > 12 else False:
                        res = (a, tr, inside)
                        break
            if res is None:
                continue
            a, tr, inside = res
            cls = np.zeros(a.shape[1:], dtype="uint8")
            lp = lulc.get(y)
            if lp and lp.exists():
                with rasterio.open(lp) as ls:
                    lw = from_bounds(minx, miny, maxx, maxy, ls.transform).round_offsets().round_lengths()
                    la = ls.read(1, window=lw, boundless=True, fill_value=0)
                    reproject(la, cls, src_transform=ls.window_transform(lw), src_crs=ls.crs, dst_transform=tr,
                              dst_crs=ls.crs, resampling=Resampling.mode, src_nodata=0, dst_nodata=0)
            masks = {"all": inside, "crop_any": inside & np.isin(cls, CROP)}
            for c, name in GROUPS.items():
                masks[name] = inside & (cls == c)
            masks["other"] = inside & (cls > 0) & ~np.isin(cls, CROP + (6, 13))
            lines = []
            for name, m in masks.items():
                n = int(m.sum())
                if n == 0:
                    continue
                for b in range(12):
                    v = a[b][m]
                    v = v[np.isfinite(v)]
                    if len(v):
                        lines.append(f"{r.uid},{var},{y},{b + 1},{name},{v.mean():.4f},{len(v)}\n")
            fh.writelines(lines)
            fh.flush()
        if i % 20 == 0:
            log(f"ET{'' if nw == 1 else f' worker {k}'}: {i + 1} of {len(rows)} MWS")
    fh.close()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", default=settings.ACT4D_ROOT)
    ap.add_argument("--only", default="hydrology,connectivity,et")
    ap.add_argument("--append", action="store_true",
                    help="add MWS of newly added pilot tehsils to existing hydrology and ET tables")
    a = ap.parse_args()
    src = Path(a.src)
    steps = a.only.split(",")
    uids = pilot_uids()
    log(f"{len(uids)} pilot MWS")
    if "hydrology" in steps:
        hydrology(src, uids, a.append)
    if "connectivity" in steps:
        connectivity(src)
    if "et" in steps:
        et(src, uids, a.append)


if __name__ == "__main__":
    main()
