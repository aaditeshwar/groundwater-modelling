"""Inventory of one river basin for a basin-scale run: its sub-basins, their micro-watersheds (MWS), which pilot
tehsils fall in each, and the CWC stations listed for the basin. Read only.

Reads the basin tables on the NFS mount (base_layers/basins/pan_india_basins.gpkg, opened with sqlite3) and
config/pilot_tehsils.csv, config/cwc_stations.csv. Prints every table's columns first (so a column guess that misses
can be fixed), then the counts.

    python scripts/79_basin_inventory.py --basin 04 [--name Krishna]
Output: data/interim/basin_<code>_inventory.csv (sub-basin x tehsil: MWS count, pilot yes/no)
"""
import argparse
import re
import sqlite3
from pathlib import Path

import pandas as pd

import settings

ROOT = Path(__file__).resolve().parents[1]


def norm(s):
    return re.sub(r"[^a-z]", "", str(s).lower())


def pick(cols, *pats):
    for p in pats:
        for c in cols:
            if re.search(p, c, re.I):
                return c
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--basin", required=True)
    ap.add_argument("--name", default="Krishna", help="basin name as in config/cwc_stations.csv")
    ap.add_argument("--gpkg", default=str(Path(settings.ACT4D_ROOT) / "base_layers/basins/pan_india_basins.gpkg"))
    a = ap.parse_args()
    con = sqlite3.connect(f"file:{a.gpkg}?mode=ro", uri=True)
    tabs = [r[0] for r in con.execute("select name from sqlite_master where type='table'") if not r[0].startswith(("gpkg", "rtree", "sqlite"))]
    for t in tabs:
        cols = [r[1] for r in con.execute(f'pragma table_info("{t}")')]
        n = con.execute(f'select count(*) from "{t}"').fetchone()[0]
        print(f"table {t}: {n} rows; columns {cols}")
    t = next((t for t in tabs if "mws" in t.lower() and "sub" in t.lower()), None)
    if t is None:
        print("no sub-basin x MWS table found; stop")
        return
    df = pd.read_sql(f'select * from "{t}"', con)
    con.close()
    cols = list(df.columns)
    c_ba = pick(cols, r"^bacode$", r"ba_?code", r"basin_?code")
    c_sb = pick(cols, r"^sbcode$", r"sub.*code", r"sub.*id")
    c_sbn = pick(cols, r"sub.*name", r"^sbname$")
    c_uid = pick(cols, r"^uid$", r"mws.*(id|uid)")
    c_te = pick(cols, r"tehsil.*(slug|name)?$", r"block")
    c_di = pick(cols, r"district")
    c_st = pick(cols, r"^state")
    print("columns used:", dict(basin=c_ba, subbasin=c_sb, subbasin_name=c_sbn, uid=c_uid, tehsil=c_te, district=c_di, state=c_st))
    b = df[df[c_ba].astype(str) == a.basin] if c_ba else df
    print(f"basin {a.basin}: {b[c_uid].nunique() if c_uid else len(b)} MWS")
    keys = [k for k in (c_sb, c_sbn) if k]
    sub = b.groupby(keys)[c_uid].nunique().rename("mws").reset_index() if c_uid else b.groupby(keys).size().rename("mws").reset_index()
    pil = pd.read_csv(ROOT / "config" / "pilot_tehsils.csv")
    pil_n = {norm(x) for x in pil.tehsil}
    b = b.assign(pilot=b[c_te].map(lambda x: norm(x) in pil_n) if c_te else False)
    inv = b.groupby(keys + [k for k in (c_st, c_di, c_te) if k]).agg(mws=(c_uid, "nunique"), pilot=("pilot", "max")).reset_index()
    out = ROOT / "data" / "interim" / f"basin_{a.basin}_inventory.csv"
    inv.to_csv(out, index=False)
    pilots = inv[inv.pilot].groupby(keys).agg(pilot_tehsils=(c_te, lambda x: ", ".join(sorted(set(x)))), pilot_mws=("mws", "sum"))
    print(sub.set_index(keys).join(pilots).fillna("").to_string())
    st = pd.read_csv(ROOT / "config" / "cwc_stations.csv")
    st = st[st.basin.str.lower() == a.name.lower()]
    print(f"\nCWC stations listed for {a.name}: {len(st)}; by river (top 15):")
    print(st.river.value_counts().head(15).to_string())
    print("written", out)


if __name__ == "__main__":
    main()
