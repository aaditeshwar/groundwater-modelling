"""Specific yield of the shallow store per micro-watershed (MWS) from the GEC-2015 norms and the MWS's principal aquifers.

Why (BALANCE_PROCESS_FLOW open item 1, 2026-12-21): the model used one specific yield per aquifer sub-type
(alluvium 0.12, basalt 0.02, granite and schist 0.015, sedimentary 0.025). The CGWB state reports do not publish
specific yield per assessment unit; they publish the GEC-2015 norms (state reports, "Norms Recommended for Specific
Yield", e.g. Rajasthan 2025 Table 2.1) by major aquifer, with recommended, minimum and maximum values. CoRE's
aquifer_vector gives each MWS's area share of the principal aquifers, so the norms are area-weighted per MWS.

Where a principal aquifer has several major aquifers (weathered or massive; gneiss GN01-GN03; granite GR01-GR02), the
weathered/jointed values are taken (the shallow store is the weathered zone); the value is the mean of the major
aquifers' recommended values, the range their overall min and max. Alluvium spans 4% (older alluvium) to 20% (gravel,
aeolian, valley fill), recommended 10% (younger alluvium); the principal-aquifer share cannot tell these apart, so
alluvium's value is fitted per region in 49 within 4-20% (SY_NORMS=1), and this table gives its prior and range.

Output: data/processed/sy_norms_mws.csv  uid, sy_rec, sy_min, sy_max, alluvium_share
Usage : python scripts/68_sy_norms.py [repo_root]
"""
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parents[1]
# principal aquifer: (recommended, min, max), %; GEC-2015 weathered / jointed major aquifers
NORMS = {"alluvium": (10, 4, 20),               # AL01 10 (8-12), AL02/04/06/07 16 (12-20), AL03 6 (4-8)
         "laterite": (2.5, 2, 3),               # LT01
         "basalt": (2, 1, 3),                   # BS01, BS02 weathered
         "sandstone": (3, 1, 5),                # ST01-ST06
         "shale": (1.5, 1, 2),                  # SH01-SH06
         "limestone": (2, 1, 3),                # LS01-LS05 non-karstic (karstic 10, 5-15)
         "granite": (2.25, 1, 4),               # GR01 1.5 (1-2), GR02 3 (2-4)
         "schist": (1.5, 1, 2),                 # SC01-SC03
         "quartzite": (1.5, 1, 2),              # QZ01, QZ02
         "charnockite": (3, 2, 4),              # CK01
         "khondalite": (1.5, 1, 2),             # KH01
         "banded_gneissic_complex": (1.5, 1, 2),  # BG01
         "gneiss": (2, 1, 4),                   # GN01 1.5, GN02 3, GN03 1.5
         "intrusive": (2, 1, 3)}                # IN01, IN02


def main():
    a = pd.read_csv(ROOT / "data/raw/core_stack/static/aquifer_vector.csv").drop_duplicates("uid")
    w = a[[f"pct_{k}" for k in NORMS]].fillna(0)
    tot = w.sum(axis=1)
    out = pd.DataFrame({"uid": a.uid})
    for j, nm in enumerate(["sy_rec", "sy_min", "sy_max"]):
        v = sum(w[f"pct_{k}"] * NORMS[k][j] for k in NORMS)
        out[nm] = (v / tot.where(tot > 0)).fillna({"sy_rec": 2, "sy_min": 1, "sy_max": 3}[nm]) / 100
    out["alluvium_share"] = (w.pct_alluvium / tot.where(tot > 0)).fillna(0)
    out.round(4).to_csv(ROOT / "data/processed/sy_norms_mws.csv", index=False)
    reg = pd.read_csv(ROOT / "data/interim/mws_regions_pilots.csv", dtype={"uid": str})[["uid", "subtype"]]
    x = out.merge(reg, on="uid")
    print(x.groupby("subtype")[["sy_rec", "sy_min", "sy_max"]].median().round(4).to_string())


if __name__ == "__main__":
    main()
