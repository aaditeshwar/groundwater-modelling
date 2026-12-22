"""Streamflow for the baseflow / streamflow checks of the balance model (methodology §12, sub-basin plan).

Sources (all public; run on a machine with internet, e.g. the NFS machine):
  1. (only with --hydroswift; use 77_fetch_wris_discharge.py instead) CWC gauges through India-WRIS with HydroSwift:
     data/raw/streamflow/wris/<basin>/...  (observed; the calibration target)
  2. Chuphal & Mishra 2023 (Sci. Data 10:717), H08 + mizuRoute reconstruction, daily and monthly, 1951-2021,
     9,579 reaches (Zenodo record 15637826, v2):  data/raw/streamflow/chuphal_mishra/  (model; check only)
Google's GRRR reanalysis (1980-2023) and the IIT Delhi ILDAS / India Water Model runs are not fetched here
(GRRR via its Cloud Storage bucket / Colab; IWM on request from its authors).

    python scripts/75_fetch_streamflow.py [--basins Krishna,Ganga] [--start 2015-01-01] [--end 2024-12-31] [--skip-zenodo]
Re-running skips files already present.
"""
import argparse
import hashlib
import json
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "raw" / "streamflow"
ZENODO = "https://zenodo.org/api/records/15637826"


def zenodo():
    d = OUT / "chuphal_mishra"
    d.mkdir(parents=True, exist_ok=True)
    rec = requests.get(ZENODO, timeout=60).json()
    (d / "record.json").write_text(json.dumps(rec, indent=1))
    for f in rec.get("files", []):
        name, url = f["key"], f["links"]["self"]
        target = d / name
        if target.exists() and target.stat().st_size == f.get("size"):
            print("have", name)
            continue
        print("downloading", name, round(f.get("size", 0) / 1e6), "MB", flush=True)
        h = hashlib.md5()
        with requests.get(url, stream=True, timeout=600) as r, open(target, "wb") as fo:
            r.raise_for_status()
            for chunk in r.iter_content(1 << 20):
                fo.write(chunk)
                h.update(chunk)
        ok = f.get("checksum", "md5:").split(":", 1)[1] == h.hexdigest()
        print(name, "checksum", "ok" if ok else "MISMATCH", flush=True)


def wris(basins, start, end):
    import hydroswift  # pip install hydroswift
    for b in basins:
        d = OUT / "wris" / b.lower()
        if any(d.glob("*")):
            print("have WRIS", b)
            continue
        d.mkdir(parents=True, exist_ok=True)
        print("India-WRIS discharge:", b, start, end, flush=True)
        try:
            hydroswift.wris.download(basin=b, variable="discharge", start_date=start, end_date=end,
                                     output_dir=str(d), format="csv", overwrite=False, merge=True, plot=False,
                                     quiet=False)
        except Exception as e:  # report and go on with the next basin
            print(f"  WRIS {b} failed: {type(e).__name__}: {e}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--basins", default="Krishna,Ganga")
    ap.add_argument("--start", default="2015-01-01")
    ap.add_argument("--end", default="2024-12-31")
    ap.add_argument("--skip-zenodo", action="store_true")
    ap.add_argument("--hydroswift", action="store_true", help="also fetch India-WRIS with HydroSwift (if installed)")
    a = ap.parse_args()
    if not a.skip_zenodo:
        zenodo()
    if a.hydroswift:  # HydroSwift is not on PyPI; 77_fetch_wris_discharge.py does the same without it
        wris(a.basins.split(","), a.start, a.end)
    for p in sorted(OUT.rglob("*")):
        if p.is_file():
            print(p.relative_to(ROOT), round(p.stat().st_size / 1e6, 1), "MB")


if __name__ == "__main__":
    main()
