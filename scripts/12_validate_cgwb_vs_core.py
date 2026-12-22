"""Check parsed CGWB block rows against the CoRE Stack soge_vector layer.

soge_vector gives every micro-watershed the values of the CGWB block it lies in, so the distinct
value sets in a tehsil are the blocks that overlap it. Each CoRE block (a distinct pair of stage of
extraction and total extraction for a year) is matched to a parsed row of the same assessment year by
value, first in the same state, then in any state (border tehsils pick up neighbouring states' blocks).

Inputs : data/processed/cgwb_block_resources.csv
         data/raw/core_stack/sample/soge_vector_distinct_block_values.csv   (small sample, in the repo)
         data/raw/core_stack/soge_vector_mws/<State>/*.json                (full pull, from 05_fetch_core_stack.py)
Outputs: data/processed/qa/cgwb_vs_core_matches.csv   one row per CoRE block x year, with the matched
                                                      parsed row and differences
         data/processed/qa/cgwb_vs_core_summary.csv   per state and year: blocks, share matched, and
                                                      differences in extraction (mean, median, MAD,
                                                      share within 1%)
Units: both sides are ham (CoRE labels the fields _in_bcm, but the values are ham).
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parents[1]
PROC = ROOT / "data" / "processed"
CORE = ROOT / "data" / "raw" / "core_stack"
TOL_SOGE = 0.06    # % points (CoRE rounds to 2 decimals, reports to 1 or 2)
TOL_EXT = 0.001    # relative, with a floor of 0.6 ham


def core_blocks():
    parts = []
    s = CORE / "sample" / "soge_vector_distinct_block_values.csv"
    if s.exists():
        x = pd.read_csv(s).rename(columns={"core_year": "year"})
        x["origin"] = "sample"
        parts.append(x[["state", "district", "tehsil", "year", "soge_dev", "total_extraction", "origin"]])
    for f in (CORE / "soge_vector_mws").glob("*/*.json"):
        if f.name.startswith("_"):
            continue
        body = json.loads(f.read_text())
        data = body.get("data", {})
        rows = data.get("tehsil_data", {}).get("soge_vector", [])
        years = data.get("tehsil_time", {}).get("soge_vector", [])
        state = f.parent.name.replace("_", " ")
        district, tehsil = f.stem.split("__", 1)
        for r in rows:
            a = r.get("annual", {})
            for i, y in enumerate(years):
                sd = a.get("soge_dev", [None] * len(years))[i]
                te = a.get("total_extraction_in_bcm", [None] * len(years))[i]
                if sd is None or te is None or sd == -9999 or te == -9999:
                    continue
                parts.append(pd.DataFrame([dict(state=state, district=district, tehsil=tehsil, year=int(y),
                                                 soge_dev=sd, total_extraction=te, origin="full")]))
    c = pd.concat(parts, ignore_index=True)
    return c.drop_duplicates(["state", "year", "soge_dev", "total_extraction"])


def match(c, d):
    out = []
    for r in c.itertuples():
        cand = d[(d["year"] == r.year)]
        ok = ((cand["soge_pct"] - r.soge_dev).abs() <= TOL_SOGE) | \
             ((cand["soge_pct_calc"] - r.soge_dev).abs() <= TOL_SOGE)
        ok &= (cand["extraction_total"] - r.total_extraction).abs() <= np.maximum(0.6, TOL_EXT * r.total_extraction)
        hits = cand[ok]
        same = hits[hits["state"].str.lower().str.startswith(r.state.lower()[:6])]
        h = same if len(same) else hits
        rec = r._asdict()
        rec.pop("Index")
        rec["n_hits"] = len(h)
        if len(h):
            b = h.iloc[0]
            rec.update(matched_state=b["state"], matched_district=b["district"], matched_unit=b["unit"],
                       parsed_soge=b["soge_pct"], parsed_extraction=b["extraction_total"],
                       same_state=bool(len(same)))
        out.append(rec)
    return pd.DataFrame(out)


def main():
    d = pd.read_csv(PROC / "cgwb_block_resources.csv", low_memory=False)
    c = core_blocks()
    m = match(c, d)
    m["matched"] = m["n_hits"] > 0
    m["ext_diff"] = m.get("parsed_extraction") - m["total_extraction"]
    m["ext_rel_diff"] = m["ext_diff"] / m["total_extraction"]
    (PROC / "qa").mkdir(parents=True, exist_ok=True)
    m.to_csv(PROC / "qa" / "cgwb_vs_core_matches.csv", index=False)
    g = m.groupby(["state", "year"])
    summ = pd.DataFrame({
        "core_blocks": g.size(),
        "matched_share": g["matched"].mean(),
        "ambiguous_share": g["n_hits"].apply(lambda s: (s > 1).mean()),
        "ext_diff_mean": g["ext_diff"].mean(),
        "ext_diff_median": g["ext_diff"].median(),
        "ext_rel_diff_mad": g["ext_rel_diff"].apply(lambda s: (s - s.median()).abs().median()),
        "within_1pct": g["ext_rel_diff"].apply(lambda s: (s.abs() <= 0.01).mean() if s.notna().any() else np.nan),
    }).reset_index()
    summ.to_csv(PROC / "qa" / "cgwb_vs_core_summary.csv", index=False)
    print(summ.round(3).to_string(index=False))
    print("overall matched", round(m["matched"].mean(), 3), "of", len(m))


if __name__ == "__main__":
    main()
