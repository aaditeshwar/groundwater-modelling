"""Check the census village groundwater levels against India-WRIS observation wells, by district.

The MI6 village schedule gives one average pre-monsoon and one post-monsoon depth to water (m below
ground) per village, as reported by the enumerator for the reference year 2017-18. India-WRIS wells give
measured depths. For each district:
  census: median over villages of gwl_pre_m / gwl_post_m (villages with flag_gwl = 0)
  wells : median over stations of each station's median reading, pre-monsoon = April-June and
          post-monsoon = October-December, in 2017 and 2018
District names are matched within each state (rapidfuzz ratio >= 85 on upper-case letters only).

Inputs : data/processed/mi6_village_schedule.csv.gz, wells_stations.csv, wells_levels_campaign_indiawris.csv.gz
Output : data/processed/mi6_gwl_vs_wells_district.csv, and a summary printed per state

Usage: python scripts/42_mi6_gwl_vs_wells.py [repo_root]
"""
import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from rapidfuzz import fuzz, process

ROOT = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parents[1]
P = ROOT / "data" / "processed"
STATE = {"ANDAMAN & NICOBAR ISLANDS": "Andaman & Nicobar", "CHHATISGARH": "Chhattisgarh",
         "TELENGANA": "Telangana", "JAMMU & KASHMIR": "Jammu & Kashmir", "DELHI": "Delhi"}


def k(s):
    return re.sub(r"[^A-Z]", "", str(s).upper())


def main():
    v = pd.read_csv(P / "mi6_village_schedule.csv.gz", usecols=["st", "state", "district", "gwl_pre_m",
                                                                 "gwl_post_m", "flag_gwl"])
    v = v[v.flag_gwl == 0]
    c = v.groupby(["st", "state", "district"]).agg(census_pre_m=("gwl_pre_m", "median"),
                                                   census_post_m=("gwl_post_m", "median"),
                                                   n_villages=("gwl_pre_m", "size")).reset_index()
    s = pd.read_csv(P / "wells_stations.csv", dtype=str)
    s = s[s.source == "indiawris"][["station_id", "state", "district"]]
    lv = pd.read_csv(P / "wells_levels_campaign_indiawris.csv.gz", dtype={"station_id": str})
    lv["m"] = pd.to_datetime(lv.date, errors="coerce").dt.month
    lv = lv[lv.year.isin([2017, 2018]) & lv.dtw_m.between(0, 200)]
    lv["season"] = np.where(lv.m.between(4, 6), "pre", np.where(lv.m.between(10, 12), "post", ""))
    st_med = lv[lv.season != ""].groupby(["station_id", "season"]).dtw_m.median().unstack()
    w = s.merge(st_med.reset_index(), on="station_id")
    wd = w.groupby(["state", "district"]).agg(wells_pre_m=("pre", "median"), wells_post_m=("post", "median"),
                                             n_wells=("station_id", "size")).reset_index()
    rows = []
    for (st, state), g in c.groupby(["st", "state"]):
        name = STATE.get(state, state.title())
        cand = wd[wd.state.str.upper() == name.upper()]
        keys = [k(x) for x in cand.district]
        for r in g.itertuples():
            hit = process.extractOne(k(r.district), keys, scorer=fuzz.ratio) if keys else None
            rec = r._asdict()
            rec.pop("Index")
            if hit and hit[1] >= 85:
                m = cand.iloc[hit[2]]
                rec.update(wells_district=m.district, match_score=hit[1], wells_pre_m=m.wells_pre_m,
                           wells_post_m=m.wells_post_m, n_wells=m.n_wells)
            rows.append(rec)
    t = pd.DataFrame(rows)
    t["pre_ratio_census_to_wells"] = t.census_pre_m / t.wells_pre_m
    t.to_csv(P / "mi6_gwl_vs_wells_district.csv", index=False)
    d = t.dropna(subset=["wells_pre_m"])
    d = d[d.n_wells >= 5]
    print(f"districts: {len(t)}, matched with >=5 wells: {len(d)}")
    print("pre-monsoon, Spearman rho census vs wells: %.2f; median ratio %.2f" % (
        d.census_pre_m.corr(d.wells_pre_m, method="spearman"), d.pre_ratio_census_to_wells.median()))
    e = d.dropna(subset=["wells_post_m"])
    print("post-monsoon, Spearman rho: %.2f; median ratio %.2f" % (
        e.census_post_m.corr(e.wells_post_m, method="spearman"), (e.census_post_m / e.wells_post_m).median()))
    by = d.groupby("st").apply(lambda x: pd.Series({
        "districts": len(x), "rho_pre": x.census_pre_m.corr(x.wells_pre_m, method="spearman"),
        "median_ratio_pre": x.pre_ratio_census_to_wells.median(),
        "census_pre_median_m": x.census_pre_m.median(), "wells_pre_median_m": x.wells_pre_m.median()}))
    print(by.round(2).to_string())
    by.to_csv(P / "mi6_gwl_vs_wells_state.csv")


if __name__ == "__main__":
    main()
