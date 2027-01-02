#!/usr/bin/env python
"""The national MWS connectivity table as the csv.gz the model scripts read (plan P2, 2 Jan 2027).

Why: data/interim/mws_connectivity.csv.gz of the main repository dates from 19 December; its downstream links agree
with the current ones for only 76 to 85% of MWS, which cut gauge catchments to a tenth of their area in a stage-1
run. The current table for all of India is useful-water-datasets/out/assets/mws_connectivity/mws_connectivity.parquet
(uid, downstream, upstream list, basin code, ...). This script writes it in the old layout (uid, downstream,
upstream, direction; direction is empty in every clone's file and is kept empty).

Usage : python scripts/107_connectivity_from_national.py <parquet> <out csv.gz> [compare=<an existing csv.gz>]
Output: the csv.gz; with compare=, the share of that file's MWS whose downstream link is the same. Never overwrites:
        stops if <out> exists.
"""
import sys
from pathlib import Path

import pandas as pd

src, out = sys.argv[1], Path(sys.argv[2])
A = dict(a.split("=", 1) for a in sys.argv[3:] if "=" in a)
if out.exists():
    raise SystemExit(f"{out} exists; choose another name")
t = pd.read_parquet(src, columns=["uid", "downstream", "upstream"])
t["uid"] = t.uid.astype(str)
t["downstream"] = t.downstream.fillna("").astype(str).replace({"None": "", "nan": ""})
t["upstream"] = [str([str(x) for x in (u if u is not None else [])]) for u in t.upstream]
t["direction"] = ""
t = t.drop_duplicates("uid")
t.to_csv(out, index=False)
print(f"{len(t)} MWS written to {out}; with a downstream link: {(t.downstream != '').sum()}")
if A.get("compare"):
    c = pd.read_csv(A["compare"], dtype=str, usecols=["uid", "downstream"]).fillna("")
    x = c.merge(t[["uid", "downstream"]], on="uid", how="left", suffixes=("_old", "_new"))
    print(f"compare {A['compare']}: {len(c)} MWS, {x.downstream_new.isna().sum()} missing from the national table, "
          f"same downstream link in {(x.downstream_old == x.downstream_new.fillna('?')).mean():.1%}")
