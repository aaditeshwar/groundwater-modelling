"""A drainage prior for stage 2 from a measured (or modelled) dry-season river flow, in place of the stage-1 model.

WHY (2 Jan 2027): the stage-1 model is trained on Krishna gauges (basalt, granite). Applied to the Ganga plain it asks
for 148 mm of drainage over November to May in the Gomti, while the one published record we have found for the Gomti's
outlet (Maighat, 30,437 km2, June 2009 to May 2012; doi 10.15406/ijh.2025.09.00398) gives about 60 mm for the same
months, and GRRR gives 8 mm. This script writes a prior of the same shape as 98_stage1.py's (uid, year, season,
mean_log, sigma_log, mm_day), on the same nodes and years as an existing prior file, with one flow per season given on
the command line in mm a day over the catchment. The spread should be wide: one gauge, other years, and the river's
flow is what is left of drainage after pumping from the river, evaporation, sewage and canal escapes.

    python scripts/98g_prior_from_flow.py in=stage1_prior_GOM.csv out=stage1_prior_GOM_maighat.csv r=0.42 z=0.125 sigma=1.0
in and out are names in data/interim; out is never overwritten. Seasons R (November to February) and Z (March to May).
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

I = Path(__file__).resolve().parents[1] / "data" / "interim"
a = dict(x.split("=", 1) for x in sys.argv[1:])
src, dst = I / a["in"], I / a["out"]
if dst.exists():
    sys.exit(f"{dst.name} exists; choose another name")
mm = {"R": float(a["r"]), "Z": float(a["z"])}
p = pd.read_csv(src, dtype={"uid": str})
p = p[p.season.isin(mm)].copy()
old = p.groupby("season").mm_day.median() if "mm_day" in p else None
p["mm_day"] = p.season.map(mm)
p["mean_log"] = np.log(p.mm_day + 0.01)  # as 53's residual: log(mm a day + 0.01)
p["sigma_log"] = float(a.get("sigma", "1.0"))
p[["uid", "year", "season", "mean_log", "sigma_log", "mm_day"]].to_csv(dst, index=False)
print(f"{dst.name}: {p.uid.nunique()} nodes, {len(p)} node-seasons; R {mm['R']} and Z {mm['Z']} mm a day "
      f"({mm['R'] * 120 + mm['Z'] * 92:.0f} mm over November to May), sigma {p.sigma_log.iloc[0]}"
      + (f"; the file it replaces had medians R {old.get('R', np.nan):.3f}, Z {old.get('Z', np.nan):.3f} mm a day" if old is not None else ""))
