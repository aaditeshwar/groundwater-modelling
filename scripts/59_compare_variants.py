"""Compare joint-model variants (gw-var/<name>) on common well groups, leaving tehsils out.

Why: variants that change which wells count as deep (DEEP_RULE) change the "shallow-store wells" set itself, so
their own validation tables are not comparable. Here every variant is scored on the same groups, defined by well
type and source, not by the variant's rule: dug wells, ABY dug wells, bore/tube wells and piezometers, and all wells.

Inputs : gw-var/<variant>/data/processed/jointw_predictions_spatial.csv.gz (53, leave-one-tehsil-out predictions)
         data/interim/wells_mws_pilots.csv (well type)
Output : printed table; data/processed/variant_comparison.csv
Usage  : python scripts/59_compare_variants.py <gw-var dir> V1 DR_aby DR_d20 ...
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
VAR = Path(sys.argv[1])
NAMES = sys.argv[2:]


def main():
    wm = (pd.read_csv(ROOT / "data" / "interim" / "wells_mws_pilots.csv", dtype={"station_id": str})
          .drop_duplicates(["source", "station_id"])[["source", "station_id", "well_type"]])
    rows = []
    for v in NAMES:
        f = VAR / v / "data" / "processed" / "jointw_predictions_spatial.csv.gz"
        if not f.exists():
            print(v, "missing")
            continue
        sp = pd.read_csv(f, dtype={"station_id": str}).merge(wm, on=["source", "station_id"], how="left")
        wt = sp.well_type.fillna("").str.lower()
        groups = {"all wells": np.ones(len(sp), bool), "dug wells": wt.str.contains("dug").values,
                  "ABY dug wells": (wt.str.contains("dug") & (sp.source == "aby")).values,
                  "bore, tube, piezometer": wt.str.contains("bore|tube|piezo").values}
        for g, m in groups.items():
            s = sp[m]
            e = s.pred - s.ddtw
            te = s.assign(e2=e ** 2).groupby("tehsil").e2.mean() ** 0.5
            rows.append({"variant": v, "group": g, "n": len(s), "rmse_m": np.sqrt((e ** 2).mean()),
                         "median_tehsil_m": te.median(), "r": np.corrcoef(s.pred, s.ddtw)[0, 1]})
    T = pd.DataFrame(rows)
    T.to_csv(ROOT / "data" / "processed" / "variant_comparison.csv", index=False)
    print(T.pivot_table(index="group", columns="variant", values="rmse_m").round(3).to_string())
    print(T.pivot_table(index="group", columns="variant", values="median_tehsil_m").round(3).to_string())


if __name__ == "__main__":
    main()
