"""Mock test for 43_mi6_to_core_villages.py: fake CoRE villages built from census villages of one block
(names perturbed, areas jittered, a few decoys), random MWS overlaps. Checks that matches recover the
source village and that MWS sums equal the matched villages' census totals.

Usage: python scripts/tests/test_43_mock.py <repo_root> <tmp_dir>
"""
import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT, TMP = Path(sys.argv[1]), Path(sys.argv[2])
rng = np.random.default_rng(1)
u = pd.read_csv(ROOT / "data/processed/mi6_village_irrigation.csv.gz", low_memory=False)
c = u[(u.st == "JH") & (u.district == "GODDA") & (u.block_tehsil == "GODDA") & (u.in_schedule == 1)].head(60)


def perturb(s):
    s = s.title()
    return s.replace("a", "aa", 1) if rng.random() < 0.3 else s


cv = pd.DataFrame({"vill_id": [str(357000 + i) for i in range(len(c))], "vill_name": [perturb(x) for x in c.village],
                   "area_ha": c.geo_ha.to_numpy() * rng.uniform(0.8, 1.25, len(c)), "lon": 87.2, "lat": 24.8})
dec = pd.DataFrame({"vill_id": ["0", "0"], "vill_name": ["Zzqx Decoy", "Qwerty Pur"], "area_ha": [100, 200],
                    "lon": 87.2, "lat": 24.8})
cv = pd.concat([cv, dec], ignore_index=True)
ov = []
for vid in cv.vill_id[:len(c)]:
    for m in rng.choice(5, 2, replace=False):
        ov.append([f"12_{m}", 1000.0, vid, rng.uniform(10, 100)])
ov = pd.DataFrame(ov, columns=["mws_uid", "mws_area_ha", "vill_id", "area_intersect_ha"])
d = TMP / "data/raw/core_stack/villages/Jharkhand/Godda__Godda"
d.mkdir(parents=True, exist_ok=True)
cv.to_csv(d / "villages.csv", index=False)
ov.to_csv(d / "mws_villages.csv", index=False)
(d / "_names.json").write_text(json.dumps({"state": "Jharkhand", "district": "Godda", "tehsil": "Godda",
                                           "pilot_district": "Godda"}))
(TMP / "data/processed").mkdir(parents=True, exist_ok=True)
for f in ["mi6_village_irrigation.csv.gz"]:
    p = TMP / "data/processed" / f
    if not p.exists():
        p.symlink_to(ROOT / "data/processed" / f)
r = subprocess.run([sys.executable, str(ROOT / "scripts/43_mi6_to_core_villages.py"), str(TMP)], capture_output=True, text=True)
print(r.stdout, r.stderr[-2000:])
x = pd.read_csv(TMP / "data/processed/mi6_core_village_xwalk.csv", dtype={"vill_id": str})
x = x[x.vill_id != "0"].reset_index(drop=True)
truth = c.village.to_numpy()
ok = (x.census_village.to_numpy() == truth[: len(x)])
print(f"correct matches: {ok.sum()} of {len(x)}; decoys matched: "
      f"{pd.read_csv(TMP / 'data/processed/mi6_core_village_xwalk.csv').query('vill_id == 0').census_village.notna().sum()}")
m = pd.read_csv(TMP / "data/processed/mi6_mws_pilots.csv")
got = m.gia_ha.sum()
want = c.set_index("village").loc[x.census_village.dropna(), "gia_ha"].sum()
print(f"MWS gia sum {got:.1f} vs matched villages {want:.1f}")
assert ok.mean() > 0.9 and abs(got - want) < 1e-6 * max(want, 1)
print("PASS")
