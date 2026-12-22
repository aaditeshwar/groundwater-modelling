"""Merge a batch's CoRE API files (08b static layers, 08c district land use, written with --suffix) into the main files.

    python scripts/76_merge_batch.py --suffix _batch4

For every data/raw/core_stack/{static,district_lulc}/<name><suffix>.csv, appends its rows to <name>.csv and drops exact
duplicate rows, so running it twice changes nothing. The main file's previous version is kept once as
<name>.csv.before<suffix>. The batch file itself is left in place.
"""
import argparse
import shutil
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--suffix", required=True)
    a = ap.parse_args()
    for sub in ("static", "district_lulc"):
        d = ROOT / "data" / "raw" / "core_stack" / sub
        for b in sorted(d.glob(f"*{a.suffix}.csv")):
            main_f = d / (b.name[: -len(a.suffix) - 4] + ".csv")
            new = pd.read_csv(b, dtype=str, keep_default_na=False)
            if main_f.exists():
                old = pd.read_csv(main_f, dtype=str, keep_default_na=False)
                bak = d / (main_f.name + f".before{a.suffix}")
                if not bak.exists():
                    shutil.copy2(main_f, bak)
            else:
                old = new.iloc[:0]
            cols = list(old.columns) + [c for c in new.columns if c not in old.columns]
            out = pd.concat([old.reindex(columns=cols), new.reindex(columns=cols)], ignore_index=True)
            n0 = len(out)
            out = out.fillna("").drop_duplicates()
            out.to_csv(main_f, index=False)
            print(f"{sub}/{main_f.name}: {len(old)} + {len(new)} rows -> {len(out)} ({n0 - len(out)} duplicates dropped)")


if __name__ == "__main__":
    main()
