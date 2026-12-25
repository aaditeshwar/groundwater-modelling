"""Check that two approved downloads can be made from this machine, and fetch the small one (plan A13, 25 Dec 2026).

  A. India-WRIS reservoir data: which dataset name the API serves reservoir level / storage under. Reads the API's own
     description if it publishes one, then tries a few names for one district and month and prints what comes back.
  B. HydroBASINS (Lehner & Grill 2013), Asia: sizes of the candidate files on data.hydrosheds.org (HEAD only); with
     --get, downloads the first that exists if it is under 500 MB, to data/raw/hydrobasins/, and lists its members.
     Needed for the upstream area (UP_AREA) of each GRRR outlet, to pair outlets with gauges (methodology 12.5).

    python scripts/77b_probe_reservoir_hydrobasins.py [--get]
"""
import importlib.util
import json
import sys
import zipfile
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("w77", ROOT / "scripts" / "77_fetch_wris_discharge.py")
w77 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(w77)
S = w77.S
S.headers["User-Agent"] = requests.utils.default_user_agent()  # generic: the probe names no project or institution
BASE = "https://indiawris.gov.in"


def wris():
    w77.check_tls(False)
    print("A. India-WRIS", flush=True)
    for path in ("/v3/api-docs", "/v2/api-docs", "/swagger/v1/swagger.json", "/api-docs"):
        try:
            r = S.get(BASE + path, timeout=60)
            print(f"  GET {path}: HTTP {r.status_code}, {len(r.content)} bytes", flush=True)
            if r.status_code == 200 and r.text.lstrip().startswith("{"):
                paths = list(json.loads(r.text).get("paths", {}))
                print(f"    {len(paths)} paths; all: " + "; ".join(paths), flush=True)
                break
        except (requests.RequestException, ValueError) as e:
            print(f"  GET {path}: {type(e).__name__}", flush=True)
    base = dict(stateName="Maharashtra", districtName="Satara", agencyName="CWC", startdate="2020-08-01",
                enddate="2020-08-31", download="false", page=0, size=10)
    for name in ("Reservoir", "Reservoir Level", "Reservoir Water Level", "Reservoir Storage", "Reservoirs",
                 "Reservoir Data", "River Water Level"):
        for extra in ({}, {"agencyName": "State"}):
            try:
                r = S.post(f"{BASE}/Dataset/{name}", params={**base, **extra}, timeout=60)
                txt = r.text[:300].replace("\n", " ")
                try:
                    b = r.json()
                    d = b.get("data") or []
                    txt = f"statusCode {b.get('statusCode')}, message {str(b.get('message'))[:80]}, rows {len(d)}" + \
                          (f", first row {json.dumps(d[0])[:400]}" if d else "")
                except ValueError:
                    pass
                print(f"  POST Dataset/{name} agency {extra.get('agencyName', 'CWC')}: HTTP {r.status_code}; {txt}",
                      flush=True)
            except requests.RequestException as e:
                print(f"  POST Dataset/{name}: {type(e).__name__}", flush=True)


def hydrobasins():
    print("B. HydroBASINS", flush=True)
    out = ROOT / "data" / "raw" / "hydrobasins"
    cands = ["https://data.hydrosheds.org/file/hydrobasins/standard/hybas_as_lev12_v1c.zip",
             "https://data.hydrosheds.org/file/hydrobasins/standard/hybas_as_lev01-12_v1c.zip",
             "https://data.hydrosheds.org/file/HydroBASINS/standard/hybas_as_lev01-12_v1c.zip"]
    ok = None
    for u in cands:
        try:
            r = requests.head(u, timeout=60, allow_redirects=False)
            size = int(r.headers.get("Content-Length", 0))
            print(f"  HEAD {u}: HTTP {r.status_code}, {size / 1e6:.1f} MB, {r.headers.get('Content-Type')}", flush=True)
            if r.status_code == 200 and ok is None:
                ok = (u, size)
        except requests.RequestException as e:
            print(f"  HEAD {u}: {type(e).__name__}", flush=True)
    if ok is None or "--get" not in sys.argv:
        return
    u, size = ok
    if not 0 < size < 500e6:
        print(f"  not downloading: size {size / 1e6:.0f} MB is unknown or over the 500 MB limit agreed")
        return
    out.mkdir(parents=True, exist_ok=True)
    dst = out / u.rsplit("/", 1)[1]
    if not (dst.exists() and dst.stat().st_size == size):
        with requests.get(u, stream=True, timeout=120) as r:
            r.raise_for_status()
            with open(dst, "wb") as fh:
                for blk in r.iter_content(1 << 20):
                    fh.write(blk)
    with zipfile.ZipFile(dst) as z:
        names = z.namelist()
        bad = [n for n in names if n.startswith(("/", "\\")) or ".." in Path(n).parts]
        if bad:
            raise SystemExit(f"refusing archive with unsafe paths: {bad[:3]}")
        keep = [n for n in names if "lev12" in n]
        z.extractall(out / dst.stem, members=keep)
        print(f"  downloaded {dst.name} ({dst.stat().st_size / 1e6:.1f} MB), {len(names)} members; unpacked the "
              f"level-12 files: " + "; ".join(keep), flush=True)


if __name__ == "__main__":
    for step in (wris, hydrobasins):
        try:
            step()
        except Exception as e:  # one source failing must not hide the other's result
            print(f"  FAILED: {type(e).__name__}: {e}", flush=True)
