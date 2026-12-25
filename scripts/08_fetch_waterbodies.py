"""Download CoRE Stack's remotely sensed waterbodies for every tehsil of a list, and summarise their seasonal water
spread per MWS (plan A8, loss terms between gauges).

Why (A8, 25 Dec): between two river gauges the river often loses water (half the gauge-season increments in the
Krishna are zero or negative): reservoirs and tanks on the river store it and evaporate it, and canals take it off.
CoRE's waterbody layer gives, for every waterbody, its type (river / canal / individual), whether it lies on a
drainage line and the stream order there, the MWS it touches, and each year's water spread with the share of it
still holding water in kharif (k), kharif + rabi (kr) and all three seasons (krz). Water spread on rivers and drainage
lines, by season, is the surface-water storage and evaporation surface along a reach; canal water spread marks
diversions. (The drainage-line intersections were computed on CoRE's original drainage lines.)

Run on the NFS machine, like 07; the CoRE key is read from the file named and sent only to the CoRE host.

    python scripts/08_fetch_waterbodies.py --key-file ... --pilots config/local/ALL_tehsils.csv
    python scripts/08_fetch_waterbodies.py --combine-only --uids config/local/ALL_uids.txt

Output:
  data/raw/core_stack/waterbodies/<State>/<District>__<Tehsil>.json      raw reply per tehsil
  data/interim/waterbodies_basin.csv.gz   one row per waterbody x year: wb_id, type, on_drainage_line,
                                          max_stream_order, max_catchment_ha, area_ored_ha, mws_uid_list, year,
                                          area_ha, k, kr, krz (%)
  data/interim/waterbody_spread_mws_api.csv.gz  per MWS x water year x season (K, R, Z) x class (river, drainage,
                                          canal, other): water spread ha (a waterbody touching several MWS is
                                          split equally among them)
Seasonal spread: K = area x k/100, R = area x kr/100, Z = area x krz/100 (water present through that season).
"""
import settings  # noqa: F401  .env: key file path
import argparse
import csv
import importlib.util
import json
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("f07", ROOT / "scripts" / "07_fetch_mws_fortnight.py")
f07 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(f07)
OUT = ROOT / "data" / "raw" / "core_stack" / "waterbodies"
TABLE = ROOT / "data" / "interim" / "waterbodies_basin.csv.gz"
SPREAD = ROOT / "data" / "interim" / "waterbody_spread_mws_api.csv.gz"  # 08b writes the main table


def fetch(pilots, key_file, sleep):
    import time
    OUT.mkdir(parents=True, exist_ok=True)
    log = open(OUT / "_log.csv", "a", newline="")
    lw = csv.writer(log)
    with open(pilots, newline="") as fh:
        rows = list(csv.DictReader(fh))
    for p in rows:
        names, err = f07.resolve(p["state"], p["district"], p["tehsil"], key_file)
        if err:
            lw.writerow([p["state"], p["district"], p["tehsil"], "resolve", err])
            continue
        st, di, te = names
        f = OUT / st / f"{di}__{te}.json"
        if f.exists():
            continue
        body, err = f07.get("get_waterbodies_data_by_admin", {"state": st, "district": di, "tehsil": te}, key_file)
        if err:
            lw.writerow([st, di, te, "waterbodies", err])
            continue
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps(body))
        print(f"{st}/{di}/{te}: {len(body.get('data', []))} waterbodies", flush=True)
        time.sleep(sleep)
    log.close()


def combine(uids_file):
    rows = []
    for f in OUT.glob("*/*.json"):
        body = json.loads(f.read_text())
        for w in body.get("data", []):
            m, an = w.get("metadata", {}), w.get("annual", {})
            for k, yr in enumerate(an.get("time", [])):
                rows.append(dict(wb_id=m.get("wb_id"), type=m.get("waterbody_type"),
                                 on_drainage_line=m.get("on_drainage_line"), max_stream_order=m.get("max_stream_order"),
                                 max_catchment_ha=m.get("max_catchment_area"), area_ored_ha=m.get("area_ored"),
                                 mws_uid_list=m.get("mws_uid_list"), year=int(yr), area_ha=an["area"][k],
                                 k=an["k"][k], kr=an["kr"][k], krz=an["krz"][k]))
    T = pd.DataFrame(rows).drop_duplicates(["wb_id", "year"])  # a waterbody listed by two tehsils counts once
    T.to_csv(TABLE, index=False)
    T["cls"] = "other"
    T.loc[T.on_drainage_line.fillna(0).astype(float) > 0, "cls"] = "drainage"
    T.loc[T.type == "river", "cls"] = "river"
    T.loc[T.type == "canal", "cls"] = "canal"
    T["uids"] = T.mws_uid_list.fillna("").str.split("|")
    T["n"] = T.uids.str.len().clip(lower=1)
    L = T.explode("uids").rename(columns={"uids": "uid"})
    keep = set(Path(uids_file).read_text().split()) if uids_file else None
    if keep:
        L = L[L.uid.isin(keep)]
    out = []
    for se, col in (("K", "k"), ("R", "kr"), ("Z", "krz")):
        x = L.assign(season=se, spread_ha=L.area_ha * L[col] / 100.0 / L.n)
        out.append(x.groupby(["uid", "year", "season", "cls"]).spread_ha.sum().reset_index())
    S = pd.concat(out).rename(columns={"year": "water_year"})
    S.to_csv(SPREAD, index=False)
    print(f"{T.wb_id.nunique()} waterbodies ({T.drop_duplicates('wb_id').cls.value_counts().to_dict()}); "
          f"spread per MWS written for {S.uid.nunique()} MWS: {SPREAD}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--key-file", default=settings.CORE_API_KEY_FILE)
    ap.add_argument("--pilots", default=str(ROOT / "config" / "pilot_tehsils.csv"))
    ap.add_argument("--uids", default="", help="MWS to keep in the per-MWS spread table")
    ap.add_argument("--sleep", type=float, default=0.3)
    ap.add_argument("--combine-only", action="store_true")
    a = ap.parse_args()
    if not a.combine_only:
        if not a.key_file:
            ap.error("--key-file is required unless --combine-only")
        fetch(a.pilots, a.key_file, a.sleep)
    combine(a.uids)


if __name__ == "__main__":
    main()
