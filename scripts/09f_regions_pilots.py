"""Assign each pilot micro-watershed (MWS) to a parameter region: aquifer sub-type x rainfall band.

Why: the balance and joint models (49, 52) share parameters within a region and pool regions partially,
so similar MWS borrow strength from each other. The agro-ecological zone is not served by the API, so
the long-term rainfall band stands in for climate.

Aquifer sub-type = the group with the largest share in CoRE aquifer_vector (pct_* columns):
  alluvium          alluvium
  basalt            basalt
  granite_gneiss    banded gneissic complex, charnockite, gneiss, granite, intrusive, khondalite
  sedimentary       laterite, limestone, sandstone, shale
  schist_quartzite  schist, quartzite
MWS with no aquifer share (pct_sum < 10) get alluvium in the alluvial states, else granite_gneiss,
and are flagged (aquifer_source = state_default).
Rainfall band = mean water-year (June-May) precipitation from the fortnightly table: <750, 750-1000, >1000 mm.

Output: data/interim/mws_regions_pilots.csv (uid, subtype, band, region, aquifer_source, precip_mm)
Usage: python scripts/09f_regions_pilots.py [repo_root]
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

import rainsrc  # noqa: E402  (takes RAIN=imd off the arguments before ROOT is read)

ROOT = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parents[1]
GROUPS = {
    "alluvium": ["alluvium"],
    "basalt": ["basalt"],
    "granite_gneiss": ["banded_gneissic_complex", "charnockite", "gneiss", "granite", "intrusive", "khondalite"],
    "sedimentary": ["laterite", "limestone", "sandstone", "shale"],
    "schist_quartzite": ["schist", "quartzite"],
}
ALLUVIAL_STATES = {"haryana", "punjab", "uttar pradesh", "bihar", "west bengal", "gujarat"}


def main():
    aq = pd.read_csv(ROOT / "data/raw/core_stack/static/aquifer_vector.csv", dtype={"uid": str})
    aq = aq.drop_duplicates("uid").set_index("uid")
    g = pd.DataFrame({k: aq[[f"pct_{c}" for c in v if f"pct_{c}" in aq]].sum(axis=1) for k, v in GROUPS.items()})
    sub = g.idxmax(axis=1)
    low = g.sum(axis=1) < 10

    f = pd.read_csv(ROOT / "data/interim/mws_fortnight_pilots.csv.gz", dtype={"uid": str},
                    usecols=["state", "uid", "date", "precip_mm"])
    f = f.drop_duplicates(["uid", "date"])
    f = rainsrc.swap(f, ROOT / "data/interim")  # RAIN=imd: rainfall bands from IMD's rain (rainsrc.py)
    f["date"] = pd.to_datetime(f.date)
    f["wy"] = f.date.dt.year - (f.date.dt.month < 6)
    p = f.groupby(["uid", "wy"]).precip_mm.sum()
    nf = f.groupby(["uid", "wy"]).size()
    p = p[nf >= 20].groupby("uid").mean()          # complete water years only (24 fortnights)
    states = f.drop_duplicates("uid").set_index("uid").state

    out = pd.DataFrame({"uid": states.index})
    out["state"] = states.values
    out["subtype"] = out.uid.map(sub)
    out["aquifer_source"] = np.where(out.uid.map(low).fillna(True), "state_default", "aquifer_vector")
    dflt = np.where(out.state.str.lower().isin(ALLUVIAL_STATES), "alluvium", "granite_gneiss")
    out.loc[out.aquifer_source == "state_default", "subtype"] = dflt[out.aquifer_source == "state_default"]
    out["precip_mm"] = out.uid.map(p).round(0)
    out["band"] = pd.cut(out.precip_mm, [-np.inf, 750, 1000, np.inf], labels=["P<750", "P750-1000", "P>1000"]).astype(str)
    out["region"] = out.subtype + "|" + out.band
    out = out.drop(columns="state")
    # OUT=<file name> keeps the regions of another reading of the rain apart (30 Dec 2026: IMD nearest grid point)
    _out = next((x.split("=", 1)[1] for x in sys.argv[1:] if x.startswith("OUT=")), f"mws_regions_pilots{rainsrc.TAG}.csv")
    out.to_csv(ROOT / "data/interim" / _out, index=False)
    print(f"{len(out)} MWS; aquifer defaulted for {(out.aquifer_source == 'state_default').sum()}")
    print(out.region.value_counts().to_string())


if __name__ == "__main__":
    main()
