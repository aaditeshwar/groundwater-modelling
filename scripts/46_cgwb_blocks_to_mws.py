"""CGWB block groundwater figures spread onto micro-watersheds (MWS), from the block polygons overlaid in
scripts/09d_soge_blocks_to_mws.py.

Where this fits (PROCESS_FLOW §5 item 8): CGWB block irrigation extraction sets the annual withdrawal
volume; ET-based irrigation (scripts/45) spreads it over MWS, seasons and stores. This script gives the
first half: for each MWS and assessment year, the block figures as depth over the MWS (mm), area-weighted
where a MWS straddles blocks. It also checks the layer against the tables parsed from the GWRA PDFs.

Findings (pilots, 2026-12-19): layer values equal the parsed tables for every block matched by name
(163 of 183 in 2024); the 2025 layer has no irrigation or domestic extraction values (all empty), so 2025
comes from the parsed tables only.

Inputs : data/interim/gwra_blocks_<y>.csv.gz, mws_gwra_blocks_<y>.csv.gz (from 09d),
         data/processed/cgwb_block_resources.csv (parsed GWRA tables)
Output : data/processed/cgwb_mws_pilots.csv.gz  uid, year, block(s), irr_extraction_mm, tot_extraction_mm,
         recharge_mm, extractable_mm, soge_pct (area-weighted), n_blocks
Usage  : python scripts/46_cgwb_blocks_to_mws.py [repo_root]
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parents[1]
I, P = ROOT / "data" / "interim", ROOT / "data" / "processed"
NUM = {"agwd_irr": "irr", "agwd_tot": "tot", "ar_gwr_tot": "recharge", "na_gwa": "extractable"}


def main():
    parsed = pd.read_csv(P / "cgwb_block_resources.csv")
    parsed["u"] = parsed.unit.str.lower().str.strip()
    out, checks = [], []
    for y in [2022, 2023, 2024, 2025]:
        fb, fm = I / f"gwra_blocks_{y}.csv.gz", I / f"mws_gwra_blocks_{y}.csv.gz"
        if not fb.exists():
            continue
        b = pd.read_csv(fb)
        for c in list(NUM) + ["sgw_dev_pe"]:
            b[c] = pd.to_numeric(b[c], errors="coerce")
        # fill from parsed tables where the layer is empty (2025), matching on block name
        pt = parsed[parsed.year == y].drop_duplicates("u").set_index("u")
        u = b.block.str.lower().str.strip()
        for col, pcol in [("agwd_irr", "extraction_irr"), ("agwd_tot", "extraction_total"),
                          ("ar_gwr_tot", "total_recharge"), ("na_gwa", "extractable"), ("sgw_dev_pe", "soge_pct")]:
            fromtab = u.map(pt[pcol]) if pcol in pt else np.nan
            if b[col].notna().any() and len(pt):
                both = b[col].notna() & pd.notna(fromtab)
                if both.any():
                    checks.append((y, col, int(both.sum()), float((b[col][both] / fromtab[both] - 1).abs().median())))
            b[col] = b[col].fillna(fromtab)
        m = pd.read_csv(fm, dtype={"uid": str}).merge(b, on="block_idx")
        for c, n in NUM.items():
            m[f"{n}_mm"] = m[c] / m.block_area_ha * 1000  # ham per ha -> mm, even over the block
        w = m.intersect_ha
        g = m.assign(**{k: m[k] * w for k in ["irr_mm", "tot_mm", "recharge_mm", "extractable_mm", "sgw_dev_pe"]})
        agg = g.groupby("uid")[["irr_mm", "tot_mm", "recharge_mm", "extractable_mm", "sgw_dev_pe"]].sum(min_count=1)
        agg = agg.div(m.groupby("uid").intersect_ha.sum(), axis=0).rename(columns={"sgw_dev_pe": "soge_pct"})
        agg["blocks"] = m.sort_values("intersect_ha", ascending=False).groupby("uid").block.agg(
            lambda s: "; ".join(dict.fromkeys(s)))
        agg["n_blocks"] = m.groupby("uid").block_idx.nunique()
        agg["year"] = y
        out.append(agg.reset_index())
    res = pd.concat(out)
    res.round(3).to_csv(P / "cgwb_mws_pilots.csv.gz", index=False)
    print(pd.DataFrame(checks, columns=["year", "field", "n_matched", "median_abs_rel_diff"]).to_string(index=False))
    print(res.groupby("year")[["irr_mm"]].describe().round(1))


if __name__ == "__main__":
    main()
