"""Download static per-MWS CoRE Stack layers for the pilot tehsils straight from the API (not via SEFT).

Why: SEFT v2-reconciled has no record for 539 of the 2,255 pilot MWS (four pilot districts are not in
SEFT at all, and in Bhilwara only Karera tehsil was computed), while the CoRE API returns aquifer_vector
for them (checked 2026-12-19 for Pehowa and Mandalgarh). The groundwater model needs the aquifer class
of every MWS to decide whether shallow tube wells draw on the shallow or the deep store.

Run locally; the CoRE API key is read from the file you name and sent only to the CoRE API host:
    python scripts/08b_fetch_static_layers.py --key-file C:/path/to/core_key.txt [--data aquifer_vector]

Output: data/raw/core_stack/static/<data>.csv  (state, district, tehsil, uid, the layer's scalar fields,
        and for aquifer_vector one column per aquifer class pct_<class> plus pct_sum)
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


def fetch(st, di, te, data, key_file):
    rows, off = [], 0
    while True:
        body, err = f07.get("get_tehsil_data", {"state": st, "district": di, "tehsil": te, "data": data,
                                                "compact": "true", "limit": 500, "offset": off}, key_file)
        if err:
            return None, err
        dd = body["data"]
        rows += dd["tehsil_data"].get(data, [])
        pg = dd.get("pagination", {})
        if not pg.get("has_more"):
            return rows, None
        off = pg["next_offset"]


def flatten(r):
    out = {}
    classes, pcts = r.get("aquifer_classes"), r.get("aquifer_percentages")
    for k, v in r.items():
        if k in ("aquifer_classes", "aquifer_percentages"):
            continue
        out[k] = json.dumps(v) if isinstance(v, (list, dict)) else v
    if classes and pcts:
        for c, p in zip(classes, pcts):
            out["pct_" + c.replace(" ", "_")] = p
        out["pct_sum"] = round(sum(float(p or 0) for p in pcts), 2)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--key-file", default=settings.CORE_API_KEY_FILE)
    ap.add_argument("--only", default="", help="comma-separated pilot tehsil names; output gets the suffix _batch")
    ap.add_argument("--suffix", default="_batch", help="suffix of the output file when --only is given")
    ap.add_argument("--data", default="aquifer_vector")
    a = ap.parse_args()
    out = ROOT / "data" / "raw" / "core_stack" / "static"
    out.mkdir(parents=True, exist_ok=True)
    with open(f07.PILOTS, newline="") as fh:
        pilots = list(csv.DictReader(fh))
    only = {x.strip().lower() for x in a.only.split(",") if x.strip()}
    if only:
        pilots = [p for p in pilots if p["tehsil"].strip().lower() in only]
    allrows = []
    for p in pilots:
        names, err = f07.resolve(p["state"], p["district"], p["tehsil"], a.key_file)
        if err:
            print(p["tehsil"], "resolve:", err)
            continue
        st, di, te = names
        rows, err = fetch(st, di, te, a.data, a.key_file)
        if err:
            print(f"{st}/{di}/{te}: {err}")
            continue
        for r in rows:
            allrows.append({"state": st, "district": di, "tehsil": te, **flatten(r)})
        print(f"{st}/{di}/{te}: {len(rows)} MWS")
    cols = list(dict.fromkeys(k for r in allrows for k in r))
    with open(out / f"{a.data}{a.suffix if only else ''}.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=cols)
        w.writeheader()
        w.writerows(allrows)
    print("saved", out / f"{a.data}{a.suffix if only else ''}.csv", len(allrows), "rows")


if __name__ == "__main__":
    main()
