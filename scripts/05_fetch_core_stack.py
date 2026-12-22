"""Download CoRE Stack tehsil rollups for every state, for large-scale runs on your own computer.

Run locally (not in the cloud workspace): your API key is read from a file you name, and is sent
only to the CoRE Stack API host in the X-API-Key header. It is never printed or saved.

    python scripts/05_fetch_core_stack.py --key-file C:/path/to/core_key.txt \
        --datasets soge_vector,croppingintensity_annual,hydrological_annual --states all

    python scripts/05_fetch_core_stack.py --key-file C:/path/to/core_key.txt --tehsil-soge --states Rajasthan

Output: data/raw/core_stack/state_summary/<dataset>/<State>.json  (one file per state and dataset)
        with --tehsil-soge: data/raw/core_stack/soge_vector_mws/<State>/<District>__<Tehsil>.json, the
        soge_vector rows of every micro-watershed (each carries the values of its CGWB block); used by
        12_validate_cgwb_vs_core.py to check every parsed block.
Existing files are skipped, so the script can be re-run after an interruption.
"""
import settings  # .env: paths to the NFS mount, key files, SEFT
import argparse
import json
import time
from pathlib import Path
from urllib.parse import urlencode, urlsplit

import requests

HOST = "geoserver.core-stack.org"
BASE = f"https://{HOST}/api/v2"
ROOT = Path(__file__).resolve().parents[1]

STATES = ["Andhra Pradesh", "Arunachal Pradesh", "Assam", "Bihar", "Chhattisgarh", "Goa", "Gujarat", "Haryana",
          "Himachal Pradesh", "Jharkhand", "Karnataka", "Kerala", "Madhya Pradesh", "Maharashtra", "Manipur",
          "Meghalaya", "Mizoram", "Nagaland", "Odisha", "Punjab", "Rajasthan", "Sikkim", "Tamil Nadu", "Telangana",
          "Tripura", "Uttar Pradesh", "Uttarakhand", "West Bengal", "Jammu and Kashmir", "Ladakh", "Delhi"]


def get(route, params, key_file):
    url = f"{BASE}/{route}/?{urlencode(params)}"
    assert urlsplit(url).hostname == HOST
    key = Path(key_file).read_text().strip()
    try:
        r = requests.get(url, headers={"X-API-Key": key}, timeout=300, allow_redirects=False)
    except requests.RequestException as e:
        return None, type(e).__name__
    finally:
        del key
    if r.status_code != 200:
        return None, f"HTTP {r.status_code}"
    return r.json(), None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--key-file", default=settings.CORE_API_KEY_FILE)
    ap.add_argument("--datasets", default="soge_vector")
    ap.add_argument("--states", default="all")
    ap.add_argument("--tehsil-soge", action="store_true")
    a = ap.parse_args()
    states = STATES if a.states == "all" else [s.strip() for s in a.states.split(",")]
    if a.tehsil_soge:
        fields = ("soge_dev,total_extraction_in_bcm,groundwater_recharge_in_bcm,groundwater_availability_in_bcm,"
                  "extraction_for_irrigation_in_bcm,natural_discharge_in_bcm,class_name")
        for st in states:
            out = ROOT / "data" / "raw" / "core_stack" / "soge_vector_mws" / st.replace(" ", "_")
            out.mkdir(parents=True, exist_ok=True)
            lst, err = get("list_tehsils", {"state": st, "dataset": "soge_vector"}, a.key_file)
            if err:
                print(st, "list_tehsils", err)
                continue
            (out / "_tehsils.json").write_text(json.dumps(lst))
            teh = lst.get("data", {}).get("tehsils", []) if isinstance(lst, dict) else []
            for t in teh:
                d, n = t.get("district"), t.get("tehsil")
                f = out / f"{d}__{n}.json".replace("/", "-")
                if f.exists() or not d or not n:
                    continue
                body, err = get("get_tehsil_data", {"state": st, "district": d, "tehsil": n, "data": "soge_vector",
                                                    "fields": fields, "compact": "true", "limit": 5000}, a.key_file)
                if err:
                    print(st, d, n, err)
                    continue
                f.write_text(json.dumps(body))
                time.sleep(0.5)
            print(st, "done", len(teh), "tehsils")
        return
    for ds in a.datasets.split(","):
        out = ROOT / "data" / "raw" / "core_stack" / "state_summary" / ds
        out.mkdir(parents=True, exist_ok=True)
        for st in states:
            f = out / f"{st.replace(' ', '_')}.json"
            if f.exists():
                continue
            body, err = get("get_state_summary", {"state": st, "dataset": ds}, a.key_file)
            if err:
                print(f"{ds} {st}: {err}")
                continue
            f.write_text(json.dumps(body))
            print(f"{ds} {st}: ok")
            time.sleep(1)


if __name__ == "__main__":
    main()
