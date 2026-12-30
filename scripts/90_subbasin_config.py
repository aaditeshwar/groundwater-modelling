"""Write the tehsil list and MWS list of one sub-basin, for a basin clone of this repo (read only on the mount).

The data pipeline (07, 08, 08b, 08c, then 09-68) works per tehsil from a pilot list. For a sub-basin the list is every
tehsil with at least one MWS in it, and the fetch is limited to the sub-basin's own MWS (07 reads SUBBASIN_UIDS), so the
model's MWS are exactly the sub-basin's.

    python3 scripts/90_subbasin_config.py --basin 04 --sub KRU
    python3 scripts/90_subbasin_config.py --basin 04 --sub ALL     # every sub-basin of the basin
Output (config/local/, not in git):
  <SUB>_tehsils.csv   columns as config/pilot_tehsils.csv (state, district, tehsil as title-cased slugs; n_mws = MWS of
                      the sub-basin in the tehsil); point PILOTS_FILE in .env at it
  <SUB>_uids.txt      the sub-basin's MWS uids, one per line; point SUBBASIN_UIDS in .env at it
  <SUB>_meta.json     basin, sub-basin, counts
"""
import argparse
import json
import sqlite3
from pathlib import Path

import pandas as pd

import settings

ROOT = Path(__file__).resolve().parents[1]


def title(s):
    return " ".join(w.capitalize() for w in str(s).replace("_", " ").split())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=settings.ACT4D_ROOT)
    ap.add_argument("--basin", default="04")
    ap.add_argument("--sub", default="KRU")
    a = ap.parse_args()
    con = sqlite3.connect(f"file:{Path(a.root) / 'base_layers/basins/pan_india_basins.gpkg'}?mode=ro", uri=True)
    if a.sub == "ALL":  # the whole basin (plan A5 stage-1 inputs)
        t = pd.read_sql("select state_slug, district_slug, tehsil_slug, mws_uid from tehsil_subbasin_mws "
                        "where bacode = ?", con, params=(a.basin,))
    else:
        t = pd.read_sql("select state_slug, district_slug, tehsil_slug, mws_uid from tehsil_subbasin_mws "
                        "where bacode = ? and sbcode = ?", con, params=(a.basin, a.sub))
    con.close()
    t["mws_uid"] = t.mws_uid.astype(str)
    # the names in this table were not part of the check against the API (80 compares ids and basin codes): rows whose
    # state, district or tehsil is not a plain name are dropped and printed (30 Dec 2026: three Simdega tehsils also
    # listed under a state "Sweety@act4dws2"; the API lists them under Jharkhand only). 07 then resolves every name
    # with the API's own list.
    bad = ~t[["state_slug", "district_slug", "tehsil_slug"]].apply(
        lambda c: c.astype(str).str.fullmatch(r"[A-Za-z0-9_ .()&'-]+")).all(axis=1)
    if bad.any():
        print(f"dropped {int(bad.sum())} rows with a name that is not a place name:")
        print(t[bad].groupby(["state_slug", "district_slug", "tehsil_slug"]).mws_uid.nunique().to_string())
        lost = set(t[bad].mws_uid) - set(t[~bad].mws_uid)
        print(f"micro-watersheds listed only in dropped rows: {len(lost)}")
        t = t[~bad]
    out = ROOT / "config" / "local"
    out.mkdir(parents=True, exist_ok=True)
    g = t.groupby(["state_slug", "district_slug", "tehsil_slug"]).mws_uid.nunique().reset_index(name="n_mws")
    p = pd.DataFrame({"source": f"subbasin_{a.basin}_{a.sub}", "state": g.state_slug.map(title),
                      "district": g.district_slug.map(title), "tehsil": g.tehsil_slug.map(title), "n_mws": g.n_mws})
    for c in ["aqc", "P", "Pcv", "soge", "irr", "irr_mode", "w_cgwb", "w_aby", "w_wris", "w_tele", "why"]:
        p[c] = ""
    p = p.sort_values("n_mws", ascending=False)
    p.to_csv(out / f"{a.sub}_tehsils.csv", index=False)
    uids = sorted(t.mws_uid.unique())
    (out / f"{a.sub}_uids.txt").write_text("\n".join(uids) + "\n")
    meta = dict(basin=a.basin, sub=a.sub, tehsils=len(p), mws=len(uids))
    (out / f"{a.sub}_meta.json").write_text(json.dumps(meta))
    print(meta)
    print(f"wrote config/local/{a.sub}_tehsils.csv and {a.sub}_uids.txt")


if __name__ == "__main__":
    main()
