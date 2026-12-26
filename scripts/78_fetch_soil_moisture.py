#!/usr/bin/env python
"""Soil moisture from three independent products over the upper Krishna, to check the soil bucket and to take the
soil-water part out of the GRACE target (27 Dec 2026).

WHY: GRACE's April-May to April-May change is of ALL water: groundwater, soil water, reservoirs. Reservoirs were
shown to be small (CWC bulletins). Soil water is the other part: if the soil is wetter one May than the last, GRACE
counts it and the model, which compares groundwater alone, would fit it as groundwater. Three products are taken
because each is a model with its own rain and its own soil, and none sees irrigation well:
  era5   ERA5 (ECMWF reanalysis, 0.25 deg, 4 layers to 2.89 m), anonymous, Google's public copy (ARCO-ERA5)
  gldas  GLDAS-2.1 Noah monthly (NASA, 0.25 deg, 4 layers to 2 m), NASA GES DISC, Earthdata token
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
of that product (harmony.earthdata.nasa.gov, hydro1.gesdisc.eosdis.nasa.gov), over https, never printed; a
redirect to any other host is not followed.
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
Y0, Y1 = int(ARGS.get("from", 2016)), int(ARGS.get("to", 2026))
BOX = dict(lat0=14.75, lat1=19.5, lon0=73.0, lon1=78.5)  # around the upper Krishna; the basin mask is applied later
RAW = ROOT / "data" / "raw" / "soil_moisture"
DAYS = (1, 6, 11, 16, 21, 26)
TOKEN_HOSTS = {"harmony.earthdata.nasa.gov", "hydro1.gesdisc.eosdis.nasa.gov"}


def get(url, host, stream=False, timeout=300):
    """GET with the Earthdata token, to `host` only. Returns (status, content or None, location or None)."""
    import requests
    u = urlsplit(url)
    if u.scheme != "https" or u.hostname != host or host not in TOKEN_HOSTS or u.username:
        return -1, None, None
    try:
        tok = Path(KEY).read_text().strip().split()[-1]
        r = requests.get(url, headers={"Authorization": "Bearer " + tok}, allow_redirects=False, timeout=timeout)
        del tok
        return r.status_code, r.content, r.headers.get("Location")
    except Exception as e:  # only the type: an exception's text can hold the request
        return -2, type(e).__name__.encode(), None


def follow(url, host, hops=6):
    """Follow redirects by hand while they stay on `host`."""
    for _ in range(hops):
        st, body, loc = get(url, host)
        if st in (301, 302, 303, 307, 308) and loc:
            if urlsplit(loc).hostname != host:
                return st, f"redirect to another host ({urlsplit(loc).hostname}): not followed".encode()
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
    ds = xr.open_zarr("gs://gcp-public-data-arco-era5/ar/full_37-1h-0p25deg-chunk-1.zarr-v3", chunks=None,
                      storage_options=dict(token="anon"))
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
        x.to_netcdf(f)
        n += len(days)
        print(f"  {y}: {len(days)} dates, grid {x.sizes['latitude']} x {x.sizes['longitude']} -> {f.name}", flush=True)
    print(f"ERA5: {n} dates written")


def gldas():
    import io
    import netCDF4
    out = RAW / "gldas"
    out.mkdir(parents=True, exist_ok=True)
    host = "hydro1.gesdisc.eosdis.nasa.gov"
    i0, i1 = int(round((BOX["lat0"] + 59.875) / 0.25)), int(round((BOX["lat1"] + 59.875) / 0.25))
    j0, j1 = int(round((BOX["lon0"] + 179.875) / 0.25)), int(round((BOX["lon1"] + 179.875) / 0.25))
    vs = ["SoilMoi0_10cm_inst", "SoilMoi10_40cm_inst", "SoilMoi40_100cm_inst", "SoilMoi100_200cm_inst",
          "RootMoist_inst", "CanopInt_inst", "Rainf_f_tavg", "Evap_tavg", "Qs_acc", "Qsb_acc"]
    ok = bad = 0
    for y in range(Y0, Y1 + 1):
        for m in range(1, 13):
            f = out / f"gldas_noah025_{y}{m:02d}.nc4"
            if f.exists():
                continue
            ce = ",".join(f"{v}[0:0][{i0}:{i1}][{j0}:{j1}]" for v in vs) + f",lat[{i0}:{i1}],lon[{j0}:{j1}]"
            url = (f"https://{host}/opendap/GLDAS/GLDAS_NOAH025_M.2.1/{y}/GLDAS_NOAH025_M.A{y}{m:02d}.021.nc4.nc4?"
                   + quote(ce, safe=",:"))
            st, body = follow(url, host)
            if st == 200 and body[:4] in (b"\x89HDF", b"CDF\x01", b"CDF\x02"):
                f.write_bytes(body)
                ok += 1
            else:
                bad += 1
                if bad <= 3:
                    print(f"  {y}-{m:02d}: status {st}; {body[:160] if body else b''}", flush=True)
                if st in (401, 403) or (bad >= 6 and ok == 0):
                    print("  stopping: not authorised or nothing works. If 401/403: the Earthdata account must "
                          "approve the application NASA GESDISC DATA ARCHIVE.")
                    return
            time.sleep(0.5)
    print(f"GLDAS: {ok} months written, {bad} failed")


def smap():
    out = RAW / "smap"
    out.mkdir(parents=True, exist_ok=True)
    host = "harmony.earthdata.nasa.gov"
    import requests
    c = requests.get("https://cmr.earthdata.nasa.gov/search/collections.json",
                     params=dict(short_name="SPL4SMGP", version="008"), timeout=60).json()["feed"]["entry"]
    cid = c[0]["id"]
    print(f"SPL4SMGP v008 collection {cid}", flush=True)
    vs = ARGS.get("vars", "all")
    days = sample_days()
    days = [t for t in days if t >= pd.Timestamp(2015, 4, 1)]
    if ARGS.get("probe"):
        days = days[-1:]
    ok = bad = 0
    for t in days:
        f = out / f"smap_l4_{t:%Y%m%d}.nc4"
        if f.exists():
            continue
        q = (f"subset=lat({BOX['lat0']}:{BOX['lat1']})&subset=lon({BOX['lon0']}:{BOX['lon1']})"
             f"&subset=time(%22{t:%Y-%m-%d}T00:00:00Z%22:%22{t:%Y-%m-%d}T02:59:59Z%22)&maxResults=1"
             f"&format=application%2Fx-netcdf4&skipPreview=true")
        url = f"https://{host}/{cid}/ogc-api-coverages/1.0.0/collections/{quote(vs, safe=',')}/coverage/rangeset?{q}"
        st, body = follow(url, host)
        data = None
        if st == 200 and body[:4] == b"\x89HDF":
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
            if ARGS.get("probe"):
                print("  job:", job.get("status"), job.get("message"), [urlsplit(h).hostname for h in links], flush=True)
            if links and urlsplit(links[0]).hostname == host:
                s3, b3 = follow(links[0], host)
                data = b3 if s3 == 200 and b3[:4] == b"\x89HDF" else None
            elif links:
                print(f"  data link on another host ({urlsplit(links[0]).hostname}): not fetched", flush=True)
        if data:
            f.write_bytes(data)
            ok += 1
        else:
            bad += 1
            if bad <= 3:
                print(f"  {t.date()}: status {st}; {body[:300] if body else b''}", flush=True)
            if st in (401, 403) or (bad >= 6 and ok == 0):
                print("  stopping: not authorised or nothing works")
                break
        if ARGS.get("probe") and data:
            import netCDF4
            d = netCDF4.Dataset(str(f))

            def walk(g, pre=""):
                for k, v in g.variables.items():
                    print(f"    {pre}{k} {v.shape} {getattr(v, 'units', '')}")
                for k, gg in g.groups.items():
                    walk(gg, pre + k + "/")
            walk(d)
    print(f"SMAP: {ok} dates written, {bad} failed")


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
        rows.append(dict(product="gldas", date=pd.Timestamp(f.stem[-6:] + "15").date(), top1m_mm=a,
                         below_mm=float(x.SoilMoi100_200cm_inst.mean())))
    out = pd.DataFrame(rows)
    out.round(1).to_csv(ROOT / "data" / "processed" / "soil_moisture_KRU.csv", index=False)
    if len(out):
        out["date"] = pd.to_datetime(out.date)
        am = out[out.date.dt.month.isin([4, 5])].assign(year=lambda d: d.date.dt.year, tot=lambda d: d.top1m_mm + d.below_mm)
        g = am.groupby(["product", "year"])[["top1m_mm", "tot"]].mean().round(1)
        g["d_top1m"] = g.groupby("product").top1m_mm.diff().round(1)
        g["d_tot"] = g.groupby("product").tot.diff().round(1)
        print("April-May mean soil water (mm) and its change from the April-May before, box mean:")
        print(g.to_string())


if __name__ == "__main__":
    {"era5": era5, "gldas": gldas, "smap": smap, "summary": summary}[MODE]()
