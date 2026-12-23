"""Deep-well trends for the MWS of the current pilot list, as data/processed/deep_well_trends.csv (the columns the joint
fit's deep-trend constraint reads: source, station_id, uid, deep, trend_pre, trend_post, n_pre, tehsil).

Same trend as script 56 (Theil-Sen of the May median depth per year, 2010 on, at least 6 years spanning 7), without
56's driver analysis, which needs the ML observation table. Used in basin clones.

    python3 scripts/93_deep_trends_basin.py [repo_root]
"""
import importlib.util
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("s56", ROOT / "scripts" / "56_deep_store.py")
s56 = importlib.util.module_from_spec(spec)
argv = sys.argv
sys.argv = [argv[0], str(ROOT)]
spec.loader.exec_module(s56)
sys.argv = argv
lv = s56.load_levels()
rows = []
for k, g in lv.groupby(["source", "station_id", "uid", "deep"]):
    d = s56.per_well(g)
    d.update(dict(zip(["source", "station_id", "uid", "deep"], k)))
    rows.append(d)
W = pd.DataFrame(rows)
f = pd.read_csv(ROOT / "data" / "interim" / "mws_fortnight_pilots.csv.gz", dtype={"uid": str},
                usecols=["uid", "tehsil"]).drop_duplicates("uid")
W["tehsil"] = W.uid.map(f.set_index("uid").tehsil)
W = W[W.tehsil.notna()]
W.to_csv(ROOT / "data" / "processed" / "deep_well_trends.csv", index=False)
print(f"deep_well_trends.csv: {len(W)} wells, {int((W.deep & W.trend_pre.notna()).sum())} deep wells with a trend")
