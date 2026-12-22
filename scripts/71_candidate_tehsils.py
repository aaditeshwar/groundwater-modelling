"""Pick extra pilot tehsils for the parameter regions that have too few tehsils with wells.

Why (BALANCE_METHODOLOGY §13, 2026-12-21): the leave-one-tehsil-out error does not fall with more data inside the
well-covered regions, but six regions rest on 1-3 tehsils with wells (schist-quartzite >750 mm, sedimentary <1000
mm, dry basalt, wet alluvium). A left-out tehsil there inherits parameters fitted on one or two others. This script
finds tehsils with many active wells whose aquifer sub-type and rainfall band fall in those regions.

Run locally. The CoRE Stack API key is read from the file you name and sent only to the CoRE API host (same rules as
07: X-API-Key header, never printed or saved).

    python scripts/71_candidate_tehsils.py --key-file C:/path/to/core-stack-key.txt            # all steps
    python scripts/71_candidate_tehsils.py --key-file ... --apply                              # also append to
                                                                                               # config/pilot_tehsils.csv
Steps (each cached under data/raw/core_stack/candidates/, so a re-run resumes):
  1. wells -> tehsil: every active well of data/interim/wells_active_all.csv with 10+ readings is resolved to its
     SOI state / district / tehsil with get_admin_details_by_latlon (batches of 500 points);
  2. tehsils not yet in config/pilot_tehsils.csv with --min-wells or more such wells are kept; for each, mean yearly
     rain 2017-2023 (get_state_summary, hydrological_annual, one call per district) and the aquifer sub-type
     (get_tehsil_data aquifer_vector, the sub-type with the largest area-weighted share, groups as in 09f);
  3. region = sub-type x rainfall band (09f). For each target region, tehsils are added in order of well count
     (at most one per district per region, at most --per-region per region) until the region has --target tehsils
     with wells, counting the present pilots (wells_mws_pilots x mws_regions_pilots, 3+ wells in the region).
Outputs: data/interim/candidate_tehsils.csv (every candidate with its region and well counts)
         config/pilot_tehsils_batch4.csv     (the chosen rows, columns as config/pilot_tehsils.csv, source=batch4)
"""
import settings  # .env: paths to the NFS mount, key files, SEFT
import argparse
import csv
import importlib.util
import json
import time
from pathlib import Path
from urllib.parse import urlsplit

import numpy as np
import pandas as pd
import requests

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("f07", ROOT / "scripts" / "07_fetch_mws_fortnight.py")
f07 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(f07)
CACHE = ROOT / "data" / "raw" / "core_stack" / "candidates"
I = ROOT / "data" / "interim"
GROUPS = {
    "alluvium": ["alluvium"],
    "basalt": ["basalt"],
    "granite_gneiss": ["banded_gneissic_complex", "charnockite", "gneiss", "granite", "intrusive", "khondalite"],
    "sedimentary": ["laterite", "limestone", "sandstone", "shale"],
    "schist_quartzite": ["schist", "quartzite"],
}
TARGETS = ["schist_quartzite|P>1000", "schist_quartzite|P750-1000", "sedimentary|P<750",
           "sedimentary|P750-1000", "basalt|P<750", "alluvium|P>1000"]


def post_points(points, key_file, tries=4):
    url = f"{f07.BASE}/get_admin_details_by_latlon/"
    assert urlsplit(url).hostname == f07.HOST
    err = None
    for i in range(tries):
        key = Path(key_file).read_text().strip()
        try:
            r = requests.post(url, json={"points": points}, headers={"X-API-Key": key}, timeout=300,
                              allow_redirects=False)
        except requests.RequestException as e:
            err = type(e).__name__
        else:
            if r.status_code == 200:
                return r.json(), None
            err = f"HTTP {r.status_code}"
            if r.status_code not in (429, 500, 502, 503, 504):
                return None, err
        finally:
            del key
        time.sleep(5 * (i + 1))
    return None, err


def band(p):
    return "P<750" if p < 750 else ("P750-1000" if p <= 1000 else "P>1000")


def step_wells(key_file):
    out = CACHE / "wells_admin.csv"
    w = pd.read_csv(I / "wells_active_all.csv", dtype={"station_id": str})
    w = w[w.n >= 10].reset_index(drop=True)
    done = pd.read_csv(out, dtype={"station_id": str}) if out.exists() else pd.DataFrame(columns=["source", "station_id"])
    have = set(zip(done.source, done.station_id))
    todo = w[[k not in have for k in zip(w.source, w.station_id)]]
    print(f"wells with 10+ readings: {len(w)}; to resolve: {len(todo)}", flush=True)
    new = not out.exists()
    for s in range(0, len(todo), 500):
        b = todo.iloc[s:s + 500]
        pts = [{"id": str(j), "latitude": round(float(la), 6), "longitude": round(float(lo), 6)}
               for j, la, lo in zip(b.index, b.lat, b.lon)]
        body, err = post_points(pts, key_file)
        if err:
            print(f"  batch {s // 500}: {err}", flush=True)
            continue
        rows = []
        for r in body["data"]["results"]:
            ad = r.get("admin_details") or {}
            j = int(r["id"])
            rows.append([w.source[j], w.station_id[j], ad.get("State"), ad.get("District"), ad.get("Tehsil")])
        with open(out, "a", newline="", encoding="utf-8") as fh:
            cw = csv.writer(fh)
            if new:
                cw.writerow(["source", "station_id", "state", "district", "tehsil"])
                new = False
            cw.writerows(rows)
        print(f"  batch {s // 500 + 1} of {(len(todo) + 499) // 500}", flush=True)


def tehsil_aquifer(st, di, te, key_file):
    f = CACHE / "aquifer" / f"{st}__{di}__{te}.json".replace("/", "_")
    if f.exists():
        return json.loads(f.read_text())
    rows, off = [], 0
    while True:
        body, err = f07.get("get_tehsil_data", {"state": st, "district": di, "tehsil": te, "data": "aquifer_vector",
                                                "compact": "true", "limit": 500, "offset": off}, key_file)
        if err:
            print(f"  {te}: {err}", flush=True)
            return None
        d = body["data"]
        rows += d["tehsil_data"].get("aquifer_vector", [])
        pg = d.get("pagination", {})
        if not pg.get("has_more"):
            break
        off = pg["next_offset"]
    share = {k: 0.0 for k in GROUPS}
    tot = 0.0
    for r in rows:
        a = float(r.get("area") or 0)
        for c, p in zip(r.get("aquifer_classes") or [], r.get("aquifer_percentages") or []):
            c = c.replace(" ", "_").lower()
            for g, members in GROUPS.items():
                if c in members:
                    share[g] += a * float(p or 0) / 100
        tot += a
    res = {"n_mws": len(rows), "area_ha": tot, **{g: v / tot if tot else 0 for g, v in share.items()}}
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(res))
    return res


def district_rain(st, di, key_file):
    f = CACHE / "rain" / f"{st}__{di}.json".replace("/", "_")
    if f.exists():
        return json.loads(f.read_text())
    body, err = f07.get("get_state_summary", {"state": st, "district": di, "dataset": "hydrological_annual",
                                              "fields": "precipitation", "years": "2017-2023"}, key_file)
    if err:
        print(f"  rain {di}: {err}", flush=True)
        return {}
    res = {t["tehsil"]: float(np.mean([x for x in t["annual"]["precipitation"] if x is not None]))
           for t in body["data"]["tehsils"] if t.get("annual")}
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(res))
    return res


def present_counts():
    w = pd.read_csv(I / "wells_mws_pilots.csv", dtype={"uid": str, "station_id": str})
    reg = pd.read_csv(I / "mws_regions_pilots.csv", dtype={"uid": str})[["uid", "region"]]
    te = pd.read_csv(I / "mws_fortnight_pilots.csv.gz", usecols=["uid", "tehsil"], dtype=str).drop_duplicates("uid")
    x = w.merge(reg, on="uid").merge(te, on="uid")
    n = x.groupby(["region", "tehsil"]).size()
    return n[n >= 3].groupby("region").size()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--key-file", default=settings.CORE_API_KEY_FILE)
    ap.add_argument("--min-wells", type=int, default=10)
    ap.add_argument("--max-candidates", type=int, default=300)
    ap.add_argument("--target", type=int, default=5)
    ap.add_argument("--per-region", type=int, default=4)
    ap.add_argument("--apply", action="store_true")
    a = ap.parse_args()
    CACHE.mkdir(parents=True, exist_ok=True)

    step_wells(a.key_file)
    wa = pd.read_csv(CACHE / "wells_admin.csv", dtype={"station_id": str}).dropna(subset=["tehsil"])
    pil = pd.read_csv(ROOT / "config" / "pilot_tehsils.csv")
    pilot_keys = {(f07.norm(d)[:4], f07.norm(t)) for d, t in zip(pil.district, pil.tehsil)}
    c = wa.groupby(["state", "district", "tehsil"]).agg(
        n_wells=("station_id", "size"),
        w_cgwb=("source", lambda s: int((s == "cgwb_dugwell").sum())),
        w_aby=("source", lambda s: int((s == "aby").sum())),
        w_wris=("source", lambda s: int((s == "indiawris").sum()))).reset_index()
    c = c[[(f07.norm(d)[:4], f07.norm(t)) not in pilot_keys for d, t in zip(c.district, c.tehsil)]]
    c = c[c.n_wells >= a.min_wells].sort_values("n_wells", ascending=False).head(a.max_candidates)
    print(f"{len(c)} candidate tehsils with {a.min_wells}+ wells (not pilots)", flush=True)

    rows = []
    for k, r in enumerate(c.itertuples(index=False)):
        # the well lookup returns upper-case names, the district summary title case: match on normalised names
        rain = {f07.norm(k): v for k, v in district_rain(r.state, r.district, a.key_file).items()}.get(f07.norm(r.tehsil))
        aq = tehsil_aquifer(r.state, r.district, r.tehsil, a.key_file)
        if aq is None or rain is None:
            continue
        sub = max(GROUPS, key=lambda g: aq[g])
        rows.append({**r._asdict(), "P": round(rain), "subtype": sub, "subtype_share": round(aq[sub], 2),
                     "region": f"{sub}|{band(rain)}", "n_mws": aq["n_mws"]})
        if (k + 1) % 25 == 0:
            print(f"  {k + 1} of {len(c)} candidates classified", flush=True)
    C = pd.DataFrame(rows)
    C.to_csv(I / "candidate_tehsils.csv", index=False)

    have = present_counts()
    pick = []
    for reg in TARGETS:
        n0 = int(have.get(reg, 0))
        need = min(a.per_region, max(a.target - n0, 0))
        cand = C[(C.region == reg) & (C.subtype_share >= 0.5)].sort_values("n_wells", ascending=False)
        cand = cand.drop_duplicates("district").head(need)
        print(f"{reg}: {n0} tehsils with wells now; adding {len(cand)}: "
              f"{', '.join(f'{t} ({d}, {n} wells)' for t, d, n in zip(cand.tehsil, cand.district, cand.n_wells))}")
        pick.append(cand)
    P = pd.concat(pick)
    out = pd.DataFrame({c: np.nan for c in pil.columns}, index=range(len(P)))
    out["source"], out["state"], out["district"], out["tehsil"] = "batch4", P.state.values, P.district.values, P.tehsil.values
    out["n_mws"], out["aqc"], out["P"] = P.n_mws.values, P.subtype.values, P.P.values
    out["w_cgwb"], out["w_aby"], out["w_wris"], out["w_tele"] = P.w_cgwb.values, P.w_aby.values, P.w_wris.values, 0
    out["why"] = [f"{r} (thin region, §13), {n} wells" for r, n in zip(P.region, P.n_wells)]
    out.to_csv(ROOT / "config" / "pilot_tehsils_batch4.csv", index=False)
    print(f"wrote config/pilot_tehsils_batch4.csv ({len(out)} tehsils)")
    (ROOT / "config" / "batch4_only.txt").write_text(",".join(out.tehsil))
    print("--only list in config/batch4_only.txt:", ",".join(out.tehsil))
    print(f"{len(C)} of {len(c)} candidates classified; by region:\n{C.region.value_counts().to_string()}")
    if a.apply:
        pd.concat([pil, out]).to_csv(ROOT / "config" / "pilot_tehsils.csv", index=False)
        print("appended to config/pilot_tehsils.csv")


if __name__ == "__main__":
    main()
