"""Write data/MANIFEST.csv: one row per raw file with source, size and SHA-256.

Usage: python scripts/00_manifest.py [repo_root]
"""
import csv
import hashlib
import os
import sys
from pathlib import Path

ROOT = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"

# Where each raw folder came from (download date 2026-12-17 unless noted).
SOURCES = {
    "cgwb/national": "CGWB, https://cgwb.gov.in/ground-water-resource-assessment-0 (national compilations, GEC-2015)",
    "cgwb/state_reports": "CGWB publications repository, Resource Assessment category, state Dynamic Ground Water Resources reports 2023-2025",
    "mi6/scheme_csv": "6th Minor Irrigation Census (2017-18) scheme files, https://mowr.nic.in/irrigationcensus/ogd/",
    "mi6/village_schedule": "6th Minor Irrigation Census village schedules, data.gov.in catalog 35a18274-b04c-4db6-b732-b23ff68a359b",
    "wells/cgwb_dugwells_GWL.geojson": "CoRE stack GEE asset projects/ext-datasets/assets/datasets/GWL_in_dugwells (CGWB dug wells, 4 rounds/yr)",
    "wells/aby_points_GWL.geojson": "CoRE stack GEE asset projects/ext-datasets/assets/datasets/GWL_in_borewells (Atal Bhujal Yojana points)",
    "wells/indiawris": "Collaborator (Avinash, Avataar) export of India-WRIS groundwater station metadata and timeseries",
    "des": "DES Area-Production-Yield reports, https://data.desagri.gov.in/website/crops-apy-report-web (all states, 2010-11 to 2022-23)",
    "core_stack": "CoRE stack public API (get_tehsil_data) / SEFT cache",
}


def source_for(rel):
    best = ""
    for key in SOURCES:
        if rel.startswith(key) and len(key) > len(best):
            best = key
    return SOURCES.get(best, "")


def sha256(path, buf=1 << 20):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while chunk := f.read(buf):
            h.update(chunk)
    return h.hexdigest()


def main():
    rows = []
    for dirpath, _, files in os.walk(RAW):
        for name in sorted(files):
            p = Path(dirpath) / name
            rel = p.relative_to(RAW).as_posix()
            rows.append({"path": rel, "bytes": p.stat().st_size, "sha256": sha256(p), "source": source_for(rel)})
    rows.sort(key=lambda r: r["path"])
    out = ROOT / "data" / "MANIFEST.csv"
    with open(out, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["path", "bytes", "sha256", "source"])
        w.writeheader()
        w.writerows(rows)
    print(f"{len(rows)} files, {sum(r['bytes'] for r in rows)/1e9:.2f} GB -> {out}")


if __name__ == "__main__":
    main()
