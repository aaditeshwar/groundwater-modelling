#!/usr/bin/env python
"""Water Bodies Census: what its area, capacity and depth columns hold, before an area-to-volume relation is fitted.

WHY (2026-12-27, plan T3.5): the model's surface store is only a water-spread share; ponds and tanks have no volume,
so evaporation and seepage are drawn without a check that the water is there, and all runoff is passed to streams.
The light pond store needs volume from detected water area. The census gives, per water body, a water-spread area,
a storage capacity (original, present) and a maximum depth, but states no units and its values look mixed
(Karnataka: capacity median 5, maximum 6 million). This script only looks: per state and per type it prints the
spread of each column and of the two ratios that show whether the units agree,
    mean depth if capacity is in 1000 m3 and area in ha  = capacity * 1000 / (area * 10000)  (m)
    shape = that mean depth / maximum depth           (a pond's volume is 0.3 to 0.7 of area x greatest depth)
so that a units screen can be written from what is seen, not guessed. Nothing is fitted here.

Usage: python scripts/80_waterbody_census_look.py [file=<census .fgb>] [states=KARNATAKA,MAHARASHTRA,...]
       [out=data/processed/waterbody_census_look.csv]
Default file: /mnt/act4d/core_stack_data/base_layers/Waterbodies_census_pan_india.fgb (read only).
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pyogrio

ROOT = Path(__file__).resolve().parents[1]
ARGS = dict(a.split("=", 1) for a in sys.argv[1:] if "=" in a)
F = ARGS.get("file", "/mnt/act4d/core_stack_data/base_layers/Waterbodies_census_pan_india.fgb")
OUT = Path(ARGS.get("out", ROOT / "data" / "processed" / "waterbody_census_look.csv"))
COLS = ["State Name", "District Name", "ref_water_body_type_id_name", "water_body_nature_name", "nature_of_storage",
        "water_spread_area_of_water_body", "storage_capacity_water_body_original",
        "storage_capacity_water_body_present", "max_depth_water_body_fully_filled", "filled_up_storage_name"]
SHORT = {"State Name": "state", "District Name": "district", "ref_water_body_type_id_name": "type",
         "water_body_nature_name": "nature", "nature_of_storage": "storage_nature",
         "water_spread_area_of_water_body": "area", "storage_capacity_water_body_original": "cap0",
         "storage_capacity_water_body_present": "cap", "max_depth_water_body_fully_filled": "depth",
         "filled_up_storage_name": "filled"}
Q = [0.01, 0.1, 0.25, 0.5, 0.75, 0.9, 0.99]


def qline(v):
    v = pd.to_numeric(v, errors="coerce")
    v = v[np.isfinite(v)]
    if not len(v):
        return "none"
    return f"n {len(v):7d} | zero {100 * (v == 0).mean():4.1f}% | " + " ".join(f"{x:10.3g}" for x in v.quantile(Q)) + f" | max {v.max():.3g}"


def main():
    d = pyogrio.read_dataframe(F, columns=COLS, read_geometry=False).rename(columns=SHORT)
    d["state"] = d.state.astype(str).str.upper().str.strip()
    print(f"{len(d)} rows; states: {d.state.nunique()}")
    states = [s.strip().upper() for s in ARGS.get("states", "KARNATAKA,MAHARASHTRA,TELANGANA,ANDHRA PRADESH,TAMIL NADU,MADHYA PRADESH").split(",")]
    for c in ("area", "cap0", "cap", "depth"):
        d[c] = pd.to_numeric(d[c], errors="coerce")
    d["mean_depth"] = d.cap0 * 1000 / (d.area * 10000)
    d["shape"] = d.mean_depth / d.depth
    print("quantiles shown:", Q)
    rows = []
    for s in states:
        x = d[d.state == s]
        if not len(x):
            print(f"\n{s}: no rows (state names present: {sorted(d.state.unique())[:40]})")
            continue
        print(f"\n== {s}: {len(x)} rows; area filled {100 * x.area.notna().mean():.0f}%, capacity {100 * x.cap0.notna().mean():.0f}%, "
              f"depth {100 * x.depth.notna().mean():.0f}%, all three > 0: {int(((x.area > 0) & (x.cap0 > 0) & (x.depth > 0)).sum())}")
        for c in ("area", "cap0", "cap", "depth", "mean_depth", "shape"):
            print(f"  {c:11s} {qline(x[c])}")
        print("  by type (rows; median area, capacity, depth, mean depth, shape; share with shape 0.2-1):")
        for t, g in x.groupby("type", dropna=False):
            ok = g[(g.area > 0) & (g.cap0 > 0) & (g.depth > 0)]
            sh = ok["shape"]
            rows.append(dict(state=s, type=t, rows=len(g), with_all_three=len(ok), area_med=g.area.median(),
                             cap_med=g.cap0.median(), depth_med=g.depth.median(), mean_depth_med=ok.mean_depth.median(),
                             shape_med=sh.median(), shape_ok_share=((sh >= 0.2) & (sh <= 1)).mean() if len(sh) else np.nan))
            r = rows[-1]
            print(f"    {str(t)[:48]:48s} {r['rows']:7d} {r['with_all_three']:7d} | {r['area_med']:8.3g} {r['cap_med']:8.3g} {r['depth_med']:6.3g} "
                  f"{r['mean_depth_med']:8.3g} {r['shape_med']:8.3g} | {100 * (r['shape_ok_share'] if r['shape_ok_share'] == r['shape_ok_share'] else 0):4.0f}%")
        ok = x[(x.area > 0) & (x.cap0 > 0) & (x.depth > 0)]
        if len(ok) >= 50:
            la, lc = np.log10(ok.area), np.log10(ok.cap0)
            print(f"  log10 capacity on log10 area, all rows with the three: slope {np.polyfit(la, lc, 1)[0]:.2f}, correlation {np.corrcoef(la, lc)[0, 1]:.2f}")
            h = np.histogram(np.log10(ok["shape"].clip(1e-6, 1e6)), bins=np.arange(-6, 6.5, 1))[0]
            print("  log10(shape) counts in decades from 1e-6 to 1e6:", h.tolist())
        top = x.district.value_counts()
        print("  districts with fewest rows:", top.tail(6).to_dict())
    OUT.parent.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(rows).to_csv(OUT, index=False)
    print("\nwrote", OUT)


if __name__ == "__main__":
    main()
