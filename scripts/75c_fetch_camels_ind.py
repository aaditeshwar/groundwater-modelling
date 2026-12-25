"""CAMELS-IND (Mangukiya et al. 2025, ESSD 17, 461-491; CC BY 4.0) from Zenodo record 14999580 (version 2.2).

Why (plan A13, 25 Dec 2026): after the closed-station zeros were found in the CWC series, KRU has no dry-season
streamflow target and stage 1 trains on 15 Krishna gauges. CAMELS-IND holds daily observed flow 1980-2020 for 242
peninsular catchments (same CWC source, via India-WRIS, so the same closed-station check applies) with catchment
attributes: more hard-rock gauges for stage 1, and records before 2015 at the KRU stations, to see whether they ever
observed through the dry season.

    python scripts/75c_fetch_camels_ind.py            # the streamflow-sufficient set (178 MB) and the description
    python scripts/75c_fetch_camels_ind.py --all      # also CAMELS_IND_All_Catchments.zip (351 MB)
    python scripts/75c_fetch_camels_ind.py --list     # print the archives' contents only

File names, sizes and checksums are read from the Zenodo API for the record; each download is checked against its
md5 and unpacked into its own folder (members with absolute paths or '..' are refused).
Output: data/raw/streamflow/camels_ind/<file>, data/raw/streamflow/camels_ind/<zip stem>/...
"""
import hashlib
import sys
import zipfile
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "raw" / "streamflow" / "camels_ind"
API = "https://zenodo.org/api/records/14999580"
WANT = ["00_CAMELS_IND_Data_Description.pdf", "CAMELS_IND_Catchments_Streamflow_Sufficient.zip"]
if "--all" in sys.argv:
    WANT.append("CAMELS_IND_All_Catchments.zip")


def md5(f):
    h = hashlib.md5()
    with open(f, "rb") as fh:
        for blk in iter(lambda: fh.read(1 << 20), b""):
            h.update(blk)
    return h.hexdigest()


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    rec = requests.get(API, timeout=60)
    rec.raise_for_status()
    files = {f["key"]: f for f in rec.json()["files"]}
    print("record files: " + "; ".join(f"{k} {v['size'] / 1e6:.1f} MB" for k, v in files.items()), flush=True)
    for name in WANT:
        if name not in files:
            print(f"not in the record: {name}")
            continue
        meta, dst = files[name], OUT / name
        want = meta["checksum"].split(":")[-1]
        if not (dst.exists() and md5(dst) == want) and "--list" not in sys.argv:
            url = meta["links"]["self"]
            if not url.startswith("https://zenodo.org/"):
                raise SystemExit(f"unexpected download host: {url}")
            with requests.get(url, stream=True, timeout=120) as r:
                r.raise_for_status()
                with open(dst, "wb") as fh:
                    for blk in r.iter_content(1 << 20):
                        fh.write(blk)
            got = md5(dst)
            print(f"{name}: {dst.stat().st_size / 1e6:.1f} MB, md5 {'ok' if got == want else 'MISMATCH'}", flush=True)
            if got != want:
                raise SystemExit("checksum mismatch; file kept for inspection, not unpacked")
        if dst.suffix == ".zip" and dst.exists():
            with zipfile.ZipFile(dst) as z:
                names = z.namelist()
                bad = [n for n in names if n.startswith(("/", "\\")) or ".." in Path(n).parts]
                if bad:
                    raise SystemExit(f"refusing archive with unsafe paths: {bad[:3]}")
                print(f"{name}: {len(names)} members, e.g. " + "; ".join(names[:12]), flush=True)
                if "--list" not in sys.argv:
                    z.extractall(OUT / dst.stem)
                    print(f"unpacked to {OUT / dst.stem}", flush=True)


if __name__ == "__main__":
    main()
