"""Land use (LULC v4 class areas by year) for every tehsil of the pilot districts, from the CoRE Stack API,
for checking LULC cropping classes against district crop statistics.

Where this fits (PROCESS_FLOW §5, LULC bias check): blue water and pumping estimates lean on the single-kharif,
single non-kharif, double, triple/perennial and orchard classes. The IndiaSAT v3 paper validated cropping
intensity only in Raichur (single kharif vs double, 88 fields; no single non-kharif or triple/perennial
labels), so their biases elsewhere are unknown. Summed over a whole district, LULC areas can be compared with
DES district crop areas by season (kharif, rabi, whole-year crops). That needs all tehsils of each district,
not just the pilot tehsils, which is what this script fetches. Rows are per MWS and year, because MWS on a
tehsil boundary are served for both tehsils and must be counted once (deduplicate on uid, year).

Run locally; the CoRE API key is read from the file you name and sent only to the CoRE API host:
    python scripts/08c_fetch_district_lulc.py --key-file C:/path/to/core_key.txt [--data lulc_vector]

Output: data/raw/core_stack/district_lulc/<data>.csv  state, district, tehsil, uid, year, and one column
        per class area (ha), e.g. single_kharif_cropped_area, doubly_cropped_area, triply_cropped_area,
        single_non_kharif_cropped_area, plantation_area
"""
import settings  # .env: paths to the NFS mount, key files, SEFT
import argparse
import csv
import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("f07", ROOT / "scripts" / "07_fetch_mws_fortnight.py")
f07 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(f07)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--key-file", default=settings.CORE_API_KEY_FILE)
    ap.add_argument("--only", default="", help="comma-separated pilot tehsil names; output gets the suffix _batch")
    ap.add_argument("--suffix", default="_batch", help="suffix of the output file when --only is given")
    ap.add_argument("--data", default="lulc_vector")
    a = ap.parse_args()
    out = ROOT / "data" / "raw" / "core_stack" / "district_lulc"
    out.mkdir(parents=True, exist_ok=True)
    with open(f07.PILOTS, newline="") as fh:
        pilots = list(csv.DictReader(fh))
    only = {x.strip().lower() for x in a.only.split(",") if x.strip()}
    if only:
        pilots = [p for p in pilots if p["tehsil"].strip().lower() in only]
    seen, rows = set(), []
    for p in pilots:
        names, err = f07.resolve(p["state"], p["district"], p["tehsil"], a.key_file)
        if err:
            print(p["tehsil"], "resolve:", err)
            continue
        st, di, _ = names
        if (st, di) in seen:
            continue
        seen.add((st, di))
        body, err = f07.get("list_tehsils", {"state": st, "district": di, "dataset": a.data}, a.key_file)
        if err:
            print(f"{st}/{di}: list_tehsils: {err}")
            continue
        tl = body["data"]["tehsils"]
        n_ok = 0
        for t in tl:
            if not t.get("datasets", {}).get(a.data, True):
                continue
            off = 0
            while True:  # per-MWS rows, so that MWS shared by two tehsils can be counted once
                b, err = f07.get("get_tehsil_data", {"state": st, "district": di, "tehsil": t["tehsil"],
                                                     "data": a.data, "compact": "false", "limit": 200,
                                                     "offset": off}, a.key_file)
                if err:
                    print(f"  {t['tehsil']}: {err}")
                    break
                d = b["data"]
                for rec in d["tehsil_data"].get(a.data, []):
                    ann = rec.get("annual", {})
                    years = ann.get("time", [])
                    for i, y in enumerate(years):
                        row = {"state": st, "district": di, "tehsil": t["tehsil"], "uid": rec.get("uid") or rec.get("metadata", {}).get("uid"),
                               "year": y}
                        for k, v in ann.items():
                            if k != "time" and isinstance(v, list) and i < len(v):
                                row[k] = v[i]
                        rows.append(row)
                pg = d.get("pagination", {})
                if not pg.get("has_more"):
                    break
                off = pg["next_offset"]
            n_ok += 1
        print(f"{st}/{di}: {n_ok} of {len(tl)} tehsils")
    cols = list(dict.fromkeys(k for r in rows for k in r))
    with open(out / f"{a.data}{a.suffix if only else ''}.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=cols)
        w.writeheader()
        w.writerows(rows)
    print("saved", out / f"{a.data}{a.suffix if only else ''}.csv", len(rows), "rows")


if __name__ == "__main__":
    main()
