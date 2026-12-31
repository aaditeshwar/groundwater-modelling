"""Download fortnightly ET, runoff and precipitation for every micro-watershed of the pilot tehsils.

Run locally (not in the cloud workspace). Your CoRE Stack API key is read from a file you name and is sent
only to the CoRE Stack API host in the X-API-Key header. It is never printed or saved.

    python scripts/07_fetch_mws_fortnight.py --key-file C:/path/to/core_key.txt
    python scripts/07_fetch_mws_fortnight.py --key-file ... --only Baramati,Pehowa     # a subset
    python scripts/07_fetch_mws_fortnight.py --combine-only                          # just rebuild the table
    # a whole basin (plan A5 stage-1 inputs), kept apart from the model's own table (2026-12-24):
    python scripts/07_fetch_mws_fortnight.py --key-file ... --pilots config/local/ALL_tehsils.csv \
        --uids config/local/ALL_uids.txt --out-dir data/raw/core_stack/mws_fortnight_basin04 \
        --combine-out data/interim/mws_fortnight_basin04.csv.gz --reuse-from data/raw/core_stack/mws_fortnight

Steps, per row of config/pilot_tehsils.csv:
  1. resolve the exact SOI state/district/tehsil names with list_tehsils (case and spelling tolerant);
  2. list the tehsil's micro-watersheds with get_tehsil_data(data=terrain, compact) -- every MWS that
     overlaps the tehsil, so counts can exceed the SEFT cache, which assigns each MWS to one tehsil;
  3. call get_mws_data once per MWS and save the raw reply.
Output:
  data/raw/core_stack/mws_fortnight/<State>/<District>__<Tehsil>/_mws.json     MWS list (uid, area ha)
  data/raw/core_stack/mws_fortnight/<State>/<District>__<Tehsil>/<uid>.json    one reply per MWS
  data/interim/mws_fortnight_pilots.csv.gz   long table: state, district, tehsil, uid, area_ha, date,
                                             et_mm, runoff_mm, precip_mm  (mm per 14-day fortnight)
  data/raw/core_stack/mws_fortnight/_log.csv one line per failed call
Existing files are skipped, so the script can be re-run after an interruption.
"""
import settings  # .env: paths to the NFS mount, key files, SEFT
import argparse
import csv
import gzip
import json
import re
import time
from pathlib import Path
from urllib.parse import urlencode, urlsplit

import requests

HOST = "geoserver.core-stack.org"
BASE = f"https://{HOST}/api/v2"
ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "raw" / "core_stack" / "mws_fortnight"
# PILOTS_FILE (.env) points a basin clone at its own tehsil list (scripts/90_subbasin_config.py)
PILOTS = Path(settings._path("PILOTS_FILE", str(ROOT / "config" / "pilot_tehsils.csv")))
# SUBBASIN_UIDS (.env): a file with one MWS uid per line; only these MWS are fetched (a tehsil's other MWS skipped)
_UF = settings._path("SUBBASIN_UIDS", "")
KEEP_UIDS = set(Path(_UF).read_text().split()) if _UF and Path(_UF).exists() else set()


GOOD = {}  # (district, tehsil) as listed -> the spelling get_mws_data accepted


def tehsil_variants(te):
    """the name as listed, then for names with brackets: with a space before the bracket, without brackets, the
    part before the bracket"""
    out = [te]
    if "(" in te:
        b = te.replace("(", " (").replace("  ", " ")
        nb = re.sub(r"[()]", " ", te)
        nb = re.sub(r"\s+", " ", nb).strip()
        out += [b, nb, te.split("(")[0].strip()]
    out += hyphen_variants(te)
    return list(dict.fromkeys(out))


def hyphen_variants(name):
    """spellings of a name with a spaced hyphen (30 Dec 2026): 'Janjgir - Champa' and 'Katghora -1' are listed by the
    API and their MWS lists come, but get_mws_data answered 404 for every MWS under them, while 'Katghora-2' works"""
    if not re.search(r"\s-|-\s", name):
        return []
    tight = re.sub(r"\s*-\s*", "-", name)
    return [tight, re.sub(r"\s*-\s*", " ", name), tight.replace("-", "_")]


def get(route, params, key_file, tries=4):
    url = f"{BASE}/{route}/?{urlencode(params)}"
    assert urlsplit(url).hostname == HOST
    for i in range(tries):
        key = Path(key_file).read_text().strip()
        try:
            r = requests.get(url, headers={"X-API-Key": key}, timeout=120, allow_redirects=False)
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


def norm(s):
    return re.sub(r"[^a-z]", "", str(s).lower())


def resolve(state, district, tehsil, key_file):
    body, err = get("list_tehsils", {"state": state, "district": district}, key_file)
    if err or not body.get("data", {}).get("tehsils"):  # district spelling may differ: list the whole state
        body, err = get("list_tehsils", {"state": state}, key_file)
    if err:
        return None, err
    rows = body["data"]["tehsils"]
    # exact name first (case-insensitive), so that names differing only in digits (Jalandhar-1, -2) resolve
    exact = [t for t in rows if str(t["tehsil"]).strip().lower() == str(tehsil).strip().lower() and
             norm(t["district"])[:4] == norm(district)[:4]]
    if len(exact) == 1:
        return (body["data"]["state"], exact[0]["district"], exact[0]["tehsil"]), None
    hit = [t for t in rows if norm(t["tehsil"]) == norm(tehsil) and
           (norm(t["district"]) == norm(district) or norm(district)[:4] == norm(t["district"])[:4])]
    if not hit:  # district spelt differently (Balangir/Bolangir): accept a tehsil name unique in the list
        hit = [t for t in rows if norm(t["tehsil"]) == norm(tehsil)]
    if len(hit) != 1:
        cand = sorted({f'{t["district"]}/{t["tehsil"]}' for t in rows if norm(t["tehsil"])[:4] == norm(tehsil)[:4]})
        return None, f"no unique match; candidates: {cand[:10]}"
    return (body["data"]["state"], hit[0]["district"], hit[0]["tehsil"]), None


def list_mws(st, di, te, key_file):
    rows, off = [], 0
    while True:
        body, err = get("get_tehsil_data", {"state": st, "district": di, "tehsil": te, "data": "terrain",
                                            "fields": "uid,area", "compact": "true", "limit": 1000,
                                            "offset": off}, key_file)
        if err:
            return None, err
        d = body["data"]
        rows += [{"uid": r["uid"], "area_ha": r.get("area")} for r in d["tehsil_data"]["terrain"]]
        pg = d.get("pagination", {})
        if not pg.get("has_more"):
            return rows, None
        off = pg["next_offset"]


COMBINE_OUT = ROOT / "data" / "interim" / "mws_fortnight_pilots.csv.gz"
REUSE = None


def has_series(x):
    """True if a reply (a path or a parsed body) holds at least one date. The API can answer "success" with an empty
    series (found 31 Dec 2026, Pratapgarh tehsil, UP: all 106 replies empty while the same MWS asked under the
    neighbouring tehsils had data); such a reply is not data: it is not saved, not reused, and not combined."""
    try:
        b = json.loads(Path(x).read_text()) if not isinstance(x, dict) else x
        return len(b["data"]["fortnight"]["time"]) > 0
    except (KeyError, TypeError, ValueError, OSError):
        return False


def combine():
    out = COMBINE_OUT
    out.parent.mkdir(parents=True, exist_ok=True)
    n = 0
    seen = set()  # an MWS that straddles tehsils is listed under each of them (found 27 Dec 2026): one row per MWS and date; the first tehsil (by folder name) keeps it
    with gzip.open(out, "wt", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["state", "district", "tehsil", "uid", "area_ha", "date", "et_mm", "runoff_mm", "precip_mm"])
        for d in sorted(OUT.glob("*/*__*")):
            meta = json.loads((d / "_mws.json").read_text()) if (d / "_mws.json").exists() else {}
            area = {m["uid"]: m["area_ha"] for m in meta.get("mws", [])}
            st, di, te = meta.get("state"), meta.get("district"), meta.get("tehsil")
            for f in sorted(d.glob("*.json")):
                if f.name.startswith("_"):
                    continue
                if f.stem in seen or not has_series(f):   # an empty reply must not hide a good one from another tehsil
                    continue
                seen.add(f.stem)
                fn = json.loads(f.read_text())["data"]["fortnight"]
                for i, t in enumerate(fn["time"]):
                    w.writerow([st, di, te, f.stem, area.get(f.stem), t, fn["et"][i], fn["runoff"][i],
                                fn["precipitation"][i]])
                    n += 1
    print(f"{out.relative_to(ROOT)}: {n} rows")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--key-file", default=settings.CORE_API_KEY_FILE)
    ap.add_argument("--only", default="", help="comma-separated tehsil names from the pilot list")
    ap.add_argument("--sleep", type=float, default=0.3)
    ap.add_argument("--combine-only", action="store_true")
    ap.add_argument("--pilots", help="tehsil list (overrides PILOTS_FILE)")
    ap.add_argument("--uids", help="file of MWS uids to fetch (overrides SUBBASIN_UIDS)")
    ap.add_argument("--fields", default="et,runoff,precipitation",
                    help="fields asked of get_mws_data; the v2 API serves only et, runoff and precipitation there (other "
                         "names answer HTTP 400; NDVI is a get_tehsil_data dataset held for few tehsils)")
    ap.add_argument("--out-dir", help="raw reply folder (default data/raw/core_stack/mws_fortnight)")
    ap.add_argument("--combine-out", help="combined table (default data/interim/mws_fortnight_pilots.csv.gz)")
    ap.add_argument("--reuse-from", help="another raw reply folder: a reply already there is copied, not fetched")
    a = ap.parse_args()
    global PILOTS, KEEP_UIDS, OUT, COMBINE_OUT, REUSE
    if a.pilots:
        PILOTS = Path(a.pilots)
    if a.uids:
        KEEP_UIDS = set(Path(a.uids).read_text().split())
    if a.out_dir:
        OUT = ROOT / a.out_dir if not Path(a.out_dir).is_absolute() else Path(a.out_dir)
    if a.combine_out:
        COMBINE_OUT = ROOT / a.combine_out if not Path(a.combine_out).is_absolute() else Path(a.combine_out)
    if a.reuse_from:
        # an MWS overlapping several tehsils is fetched once: replies already in --reuse-from or in this run's own
        # folder (another tehsil) are copied
        REUSE = {f.name: f for src in (ROOT / a.reuse_from, OUT) for f in src.glob("*/*__*/*.json")
                 if not f.name.startswith("_") and has_series(f)}
        print(f"reusable replies: {len(REUSE)}")
    if a.combine_only:
        return combine()
    if not a.key_file:
        ap.error("--key-file is required unless --combine-only")
    only = {norm(x) for x in a.only.split(",") if x.strip()}
    OUT.mkdir(parents=True, exist_ok=True)
    log = open(OUT / "_log.csv", "a", newline="")
    lw = csv.writer(log)
    with open(PILOTS, newline="") as fh:
        pilots = list(csv.DictReader(fh))
    for p in pilots:
        if only and norm(p["tehsil"]) not in only:
            continue
        names, err = resolve(p["state"], p["district"], p["tehsil"], a.key_file)
        if err:
            print(p["tehsil"], "resolve:", err)
            lw.writerow([p["state"], p["district"], p["tehsil"], "", "resolve", err])
            continue
        st, di, te = names
        d = OUT / st.replace(" ", "_") / f"{di}__{te}".replace("/", "-").replace(" ", "_")
        d.mkdir(parents=True, exist_ok=True)
        mf = d / "_mws.json"
        if mf.exists():
            mws = json.loads(mf.read_text())["mws"]
        else:
            mws, err = list_mws(st, di, te, a.key_file)
            if err:
                print(te, "list_mws:", err)
                lw.writerow([st, di, te, "", "list_mws", err])
                continue
            mf.write_text(json.dumps({"state": st, "district": di, "tehsil": te, "mws": mws}))
        done = fail = 0
        for m in mws:
            if KEEP_UIDS and str(m["uid"]) not in KEEP_UIDS:
                continue
            f = d / f"{m['uid']}.json"
            if f.exists() and has_series(f):
                done += 1
                continue
            if REUSE and f.name in REUSE:
                f.write_bytes(REUSE[f.name].read_bytes())
                done += 1
                continue
            body, err = None, None
            # some names answer 404 as listed (brackets: Atmakur(S); spaced hyphens: Janjgir - Champa): try the usual
            # variants of the tehsil, and for a spaced hyphen in the district those of the district too; a spelling
            # that worked for this tehsil is tried first for its next MWS
            pairs = [(di, te_) for te_ in tehsil_variants(te)] + [(di_, te_) for di_ in hyphen_variants(di)
                                                                 for te_ in tehsil_variants(te)]
            if GOOD.get((di, te)) in pairs:
                pairs = [GOOD[(di, te)]] + [x for x in pairs if x != GOOD[(di, te)]]
            for di_, te_ in pairs:
                body, err = get("get_mws_data", {"state": st, "district": di_, "tehsil": te_, "mws_id": m["uid"],
                                                 "fields": a.fields}, a.key_file)
                if err != "HTTP 404":
                    if not err:
                        GOOD[(di, te)] = (di_, te_)
                    break
            if not err and body.get("status") == "success" and not has_series(body):
                err = "success with an empty series"
            if err or body.get("status") != "success":
                fail += 1
                lw.writerow([st, di, te, m["uid"], "get_mws_data", err or body.get("error_message")])
                log.flush()
                continue
            f.write_text(json.dumps(body))
            if REUSE is not None:
                REUSE[f.name] = f
            done += 1
            time.sleep(a.sleep)
        print(f"{st}/{di}/{te}: {done} of {len(mws)} MWS saved, {fail} failed")
    log.close()
    combine()


if __name__ == "__main__":
    main()
