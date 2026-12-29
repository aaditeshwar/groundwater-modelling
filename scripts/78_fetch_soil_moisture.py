#!/usr/bin/env python
"""Soil moisture from three independent products over the upper Krishna, to check the soil bucket and to take the
soil-water part out of the GRACE target (27 Dec 2026).

WHY: GRACE's April-May to April-May change is of ALL water: groundwater, soil water, reservoirs. Reservoirs were
shown to be small (CWC bulletins). Soil water is the other part: if the soil is wetter one May than the last, GRACE
counts it and the model, which compares groundwater alone, would fit it as groundwater. Three products are taken
because each is a model with its own rain and its own soil, and none sees irrigation well:
  era5   ERA5 (ECMWF reanalysis, 0.25 deg, 4 layers to 2.89 m), anonymous, Google's public copy (ARCO-ERA5)
  gldas  GLDAS-2.1 Noah monthly (NASA, 0.25 deg, 4 layers to 2 m), NASA Harmony subsetter, Earthdata token
  smap   SMAP Level 4 (SPL4SMGP v8: satellite L-band assimilated into the Catchment model, 9 km, root zone 0-1 m and
         whole profile), NASA Harmony subsetter, Earthdata token

  python scripts/78_fetch_soil_moisture.py era5  <root> [from=2016 to=2026]
  python scripts/78_fetch_soil_moisture.py gldas <root> --key-file <file> [from=2016 to=2026]
  python scripts/78_fetch_soil_moisture.py smap  <root> --key-file <file> [from=2016 to=2026 probe=1]
  python scripts/78_fetch_soil_moisture.py summary <root>

Sampling (era5, smap): days 1, 6, 11, 16, 21, 26 of each month, 00 UTC. Soil water below the surface changes slowly
in the dry season, and April-May means over twelve samples are what the GRACE comparison needs.
Outputs: <root>/data/raw/soil_moisture/<product>/..., and <root>/data/processed/soil_moisture_KRU.csv (summary).

The token: read from the key file inside the one function that sends it, sent as a Bearer header, only to the host
harmony.earthdata.nasa.gov (both NASA products are cut there), over https, never printed. Harmony hands results out
as signed links on a storage host: those are fetched WITHOUT the token.
"""
import json
import sys
import time
from pathlib import Path
from urllib.parse import quote, urlsplit

import numpy as np
import pandas as pd

MODE = sys.argv[1]
ROOT = Path(sys.argv[2])
ARGS = dict(a.split("=", 1) for a in sys.argv[3:] if "=" in a)
KEY = sys.argv[sys.argv.index("--key-file") + 1] if "--key-file" in sys.argv else None
if KEY is None:
    # the key's usual place beside the project folders (27 Dec 2026, at the user's request, so that a stopped fetch can
    # be restarted without naming the file on the command line). Only its existence is checked here; it is read in get().
    _k = ROOT.resolve().parents[2] / "useful-water-datasets" / "earthdata-key.txt"
    KEY = str(_k) if _k.exists() else None
Y0, Y1 = int(ARGS.get("from", 2016)), int(ARGS.get("to", 2026))
BOX = dict(lat0=14.75, lat1=19.5, lon0=73.0, lon1=78.5)  # around the upper Krishna; the basin mask is applied later
if "box" in ARGS:  # box=lat0,lat1,lon0,lon1 for another sub-basin (2026-12-29)
    BOX = dict(zip(("lat0", "lat1", "lon0", "lon1"), map(float, ARGS["box"].split(","))))
RAW = ROOT / "data" / "raw" / "soil_moisture"
DAYS = (1, 6, 11, 16, 21, 26)
TOKEN_HOSTS = {"harmony.earthdata.nasa.gov"}


def get(url, host, stream=False, timeout=300):
    """GET with the Earthdata token, to `host` only. Returns (status, content or None, location or None)."""
    import requests
    u = urlsplit(url)
    if u.scheme != "https" or u.hostname != host or host not in TOKEN_HOSTS or u.username:
        return -1, None, None
    if KEY is None:
        return -5, b"no key file found: pass --key-file", None
    try:
        tok = Path(KEY).read_text().strip().split()[-1]
        r = requests.get(url, headers={"Authorization": "Bearer " + tok}, allow_redirects=False, timeout=timeout)
        del tok
        return r.status_code, r.content, r.headers.get("Location")
    except Exception as e:  # only the type: an exception's text can hold the request
        return -2, type(e).__name__.encode(), None


def get_open(url):
    """A result link that Harmony hands out on a storage host (a signed, time-limited address): fetched with NO
    token. WHY: the token belongs to NASA's login only; a signed link carries its own permission."""
    import requests
    h = urlsplit(url).hostname or ""
    if urlsplit(url).scheme != "https" or not h.endswith((".cloudfront.net", ".amazonaws.com", ".earthdatacloud.nasa.gov")):
        return -4, f"result link on an unexpected host ({h}): not fetched".encode()
    try:
        r = requests.get(url, timeout=600)
        return r.status_code, r.content
    except Exception as e:
        return -2, type(e).__name__.encode()


def follow(url, host, hops=6):
    """Follow redirects by hand while they stay on `host`."""
    for _ in range(hops):
        st, body, loc = get(url, host)
        if st in (301, 302, 303, 307, 308) and loc:
            if urlsplit(loc).hostname != host:
                return get_open(loc)
            url = loc
            continue
        return st, body
    return -3, b"too many redirects"


def sample_days():
    return [pd.Timestamp(y, m, d) for y in range(Y0, Y1 + 1) for m in range(1, 13) for d in DAYS
            if pd.Timestamp(y, m, d) < pd.Timestamp.utcnow().tz_localize(None) - pd.Timedelta(days=10)]


def era5():
    import xarray as xr
    out = RAW / "era5"
    out.mkdir(parents=True, exist_ok=True)
    # plain https with `requests`, IPv4 only: on this machine both gcsfs and fsspec's https client stalled (they try
    # IPv6 first and there is no IPv6 route). zarr reads from any mapping of key -> bytes, so a small one is enough.
    import socket
    from collections.abc import MutableMapping
    import requests
    import urllib3.util.connection as _uc
    _uc.allowed_gai_family = lambda: socket.AF_INET
    base = "https://storage.googleapis.com/gcp-public-data-arco-era5/ar/full_37-1h-0p25deg-chunk-1.zarr-v3"
    ses = requests.Session()

    class Store(MutableMapping):
        def __getitem__(self, k):
            for _ in range(4):
                try:
                    r = ses.get(f"{base}/{k}", timeout=120)
                except requests.RequestException:
                    time.sleep(3)
                    continue
                if r.status_code == 200:
                    return r.content
                if r.status_code == 404:
                    raise KeyError(k)  # truly absent: zarr asks for optional keys
                time.sleep(3)
            # NOT KeyError: zarr would take a failed read for a missing chunk and fill it with blanks, silently
            raise RuntimeError(f"could not read {k} after 4 tries")

        def __contains__(self, k):
            try:
                self[k]
                return True
            except KeyError:
                return False

        def __setitem__(self, k, v):
            raise PermissionError("read-only")

        def __delitem__(self, k):
            raise PermissionError("read-only")

        def __iter__(self):
            return iter(())

        def __len__(self):
            return 0
    print("opening the ERA5 store (index file)...", flush=True)
    ds = xr.open_zarr(Store(), chunks=None, consolidated=True)
    vs = [f"volumetric_soil_water_layer_{k}" for k in (1, 2, 3, 4)]
    last = pd.Timestamp(ds.attrs.get("valid_time_stop", str(ds.time.values[-1])))
    print(f"ERA5 (ARCO) open; valid to {last.date()}; variables present: {[v for v in vs if v in ds]}", flush=True)
    lat = ds.latitude.values
    sl = dict(latitude=slice(BOX["lat1"], BOX["lat0"]) if lat[0] > lat[-1] else slice(BOX["lat0"], BOX["lat1"]),
              longitude=slice(BOX["lon0"], BOX["lon1"]))
    n = 0
    for y in range(Y0, Y1 + 1):
        f = out / f"era5_swvl_{y}.nc"
        days = [t for t in sample_days() if t.year == y and t <= last]
        if f.exists() or not days:
            continue
        x = ds[vs].sel(time=days).sel(**sl).load()
        blank = [v for v in vs if bool(x[v].isnull().all(("latitude", "longitude")).any())]
        if blank:
            sys.exit(f"  {y}: blank fields in {blank}: not saved, run again")
        x.to_netcdf(f)
        n += len(days)
        print(f"  {y}: {len(days)} dates, grid {x.sizes['latitude']} x {x.sizes['longitude']} -> {f.name}", flush=True)
    print(f"ERA5: {n} dates written")


def harmony(short, version, out, dates, window, tag):
    """One subset request per date to NASA's Harmony service: the granule that starts in `window` of that date, cut
    to the box. Used for SMAP L4 (3-hourly files: the 00 UTC one) and GLDAS Noah (monthly files)."""
    out.mkdir(parents=True, exist_ok=True)
    host = "harmony.earthdata.nasa.gov"
    import requests
    c = requests.get("https://cmr.earthdata.nasa.gov/search/collections.json",
                     params=dict(short_name=short, version=version), timeout=60).json()["feed"]["entry"]
    if not c:
        print(f"{short} v{version}: no such collection in CMR")
        return
    cid = c[0]["id"]
    print(f"{short} v{version} collection {cid}; {len(dates)} dates", flush=True)
    vs = ARGS.get("vars", "all")
    if ARGS.get("probe"):
        dates = dates[-1:]
    ok = bad = run_bad = 0
    for t in dates:
        f = out / f"{tag}_{t:%Y%m%d}.nc4"
        if f.exists():
            continue
        t1 = t + window
        q = (f"subset=lat({BOX['lat0']}:{BOX['lat1']})&subset=lon({BOX['lon0']}:{BOX['lon1']})"
             f"&subset=time(%22{t:%Y-%m-%dT%H:%M:%S}Z%22:%22{t1:%Y-%m-%dT%H:%M:%S}Z%22)&maxResults=1"
             f"&format=application%2Fx-netcdf4&skipPreview=true")
        url = f"https://{host}/{cid}/ogc-api-coverages/1.0.0/collections/{quote(vs, safe=',')}/coverage/rangeset?{q}"
        st, body = follow(url, host)
        data = None
        if st == 200 and body[:4] in (b"\x89HDF", b"CDF\x01", b"CDF\x02"):
            data = body
        elif st == 200 and body[:1] == b"{":  # an asynchronous job: poll it, then take its data link
            job = json.loads(body)
            jid = job.get("jobID")
            for _ in range(120):
                if job.get("status") in ("successful", "failed", "canceled", "complete_with_errors"):
                    break
                time.sleep(5)
                s2, b2 = follow(f"https://{host}/jobs/{jid}", host)
                job = json.loads(b2) if s2 == 200 and b2[:1] == b"{" else job
            links = [l["href"] for l in job.get("links", []) if l.get("rel") == "data"]
            if ARGS.get("probe") or not links:
                print("  job:", job.get("status"), str(job.get("message"))[:200], [urlsplit(h).hostname for h in links],
                      flush=True)
            if links:
                s3, b3 = follow(links[0], host) if urlsplit(links[0]).hostname == host else get_open(links[0])
                data = b3 if s3 == 200 and b3[:4] in (b"\x89HDF", b"CDF\x01", b"CDF\x02") else None
        if data:
            f.write_bytes(data)
            ok += 1
            run_bad = 0
        else:
            bad += 1
            run_bad += 1
            if bad <= 3 or run_bad in (1, 10):
                print(f"  {t.date()}: status {st}; {body[:300] if body else b''}", flush=True)
            if st in (401, 403) or (bad >= 6 and ok == 0):
                print("  stopping: not authorised or nothing works")
                break
            # a network outage fails every date after it in seconds (27 Dec: 540 dates lost to one proxy error), so
            # failures in a row are waited out, and the run stops instead of burning through its list
            if run_bad >= 30:
                print(f"  stopping at {t.date()}: 30 dates failed in a row; run again later (files on disk are kept)")
                break
            time.sleep(60 if run_bad < 5 else 300)
        if ARGS.get("probe") and data:
            import netCDF4
            d = netCDF4.Dataset(str(f))
            print(f"  {f.name}: {len(data)} bytes")

            def walk(g, pre=""):
                for k, v in g.variables.items():
                    print(f"    {pre}{k} {v.shape} {getattr(v, 'units', '')}")
                for k, gg in g.groups.items():
                    walk(gg, pre + k + "/")
            walk(d)
    print(f"{short}: {ok} dates written, {bad} failed")


def gldas():
    # the old address (hydro1 OPeNDAP) answers 410 Gone: GES DISC moved its services to the Earthdata Cloud, so the
    # monthly files are cut by Harmony like SMAP's
    now = pd.Timestamp.utcnow().tz_localize(None)
    dates = [pd.Timestamp(y, m, 1) for y in range(Y0, Y1 + 1) for m in range(1, 13)
             if pd.Timestamp(y, m, 1) < now - pd.Timedelta(days=75)]
    harmony("GLDAS_NOAH025_M", "2.1", RAW / "gldas", dates, pd.Timedelta(days=27), "gldas_noah025")


def smap():
    days = [t for t in sample_days() if t >= pd.Timestamp(2015, 4, 1)]
    harmony("SPL4SMGP", "008", RAW / "smap", days, pd.Timedelta(hours=2, minutes=59, seconds=59), "smap_l4")


def summary():
    """Box means per date for each product (the basin mask comes in 99e, which has the MWS outlines)."""
    import xarray as xr
    rows = []
    for f in sorted((RAW / "era5").glob("*.nc")):
        x = xr.open_dataset(f)
        mm = (x.volumetric_soil_water_layer_1 * 70 + x.volumetric_soil_water_layer_2 * 210
              + x.volumetric_soil_water_layer_3 * 720)
        m4 = x.volumetric_soil_water_layer_4 * 1890
        for t, a, b in zip(x.time.values, mm.mean(("latitude", "longitude")).values,
                           m4.mean(("latitude", "longitude")).values):
            rows.append(dict(product="era5", date=pd.Timestamp(t).date(), top1m_mm=float(a), below_mm=float(b)))
    for f in sorted((RAW / "gldas").glob("*.nc4")):
        x = xr.open_dataset(f)
        a = float((x.SoilMoi0_10cm_inst + x.SoilMoi10_40cm_inst + x.SoilMoi40_100cm_inst).mean())
        rows.append(dict(product="gldas", date=(pd.Timestamp(f.stem[-8:]) + pd.Timedelta(days=14)).date(), top1m_mm=a,
                         below_mm=float(x.SoilMoi100_200cm_inst.mean())))
    import netCDF4
    for f in sorted((RAW / "smap").glob("*.nc4")):  # root zone = top 1 m; the profile's depth varies by cell (to
        g = netCDF4.Dataset(str(f))["Geophysical_Data"]  # bedrock), so it is kept as a volume fraction
        rz, pr = np.ma.filled(g["sm_rootzone"][:].astype(float), np.nan), np.ma.filled(g["sm_profile"][:].astype(float), np.nan)
        rz[rz < 0], pr[pr < 0] = np.nan, np.nan
        rows.append(dict(product="smap", date=pd.Timestamp(f.stem[-8:]).date(), top1m_mm=float(np.nanmean(rz)) * 1000,
                         below_mm=np.nan, profile_m3m3=float(np.nanmean(pr)),
                         water_table_m=float(np.nanmean(np.ma.filled(g["depth_to_water_table_from_surface"][:].astype(float), np.nan)))))
    out = pd.DataFrame(rows)
    out.round(3).to_csv(ROOT / "data" / "processed" / "soil_moisture_KRU.csv", index=False)
    if len(out):
        out["date"] = pd.to_datetime(out.date)
        am = out[out.date.dt.month.isin([4, 5])].assign(year=lambda d: d.date.dt.year, tot=lambda d: d.top1m_mm + d.below_mm.fillna(0))
        g = am.groupby(["product", "year"])[["top1m_mm", "tot"]].mean().round(1)
        g["d_top1m"] = g.groupby("product").top1m_mm.diff().round(1)
        g["d_tot"] = g.groupby("product").tot.diff().round(1)
        print("April-May mean soil water (mm) and its change from the April-May before, box mean:")
        print(g.to_string())


if __name__ == "__main__":
    {"era5": era5, "gldas": gldas, "smap": smap, "summary": summary}[MODE]()
