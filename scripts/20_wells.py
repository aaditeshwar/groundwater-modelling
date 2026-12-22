"""Build analysis-ready well tables from the three well sources.

Inputs (data/raw/wells/):
  cgwb_dugwells_GWL.geojson         CGWB dug-well network, depth to water (m bgl) per year x season1..4
  aby_points_GWL.geojson            Atal Bhujal Yojana points, pre/post-monsoon depth to water 2015-2022
  indiawris/station_metadata.csv    India-WRIS station register (collaborator pull, Dec 2025)
  indiawris/station_timeseries_part*.csv  India-WRIS observations

Outputs (data/processed/):
  wells_stations.csv              one row per (source, station_id); coordinates, type, depth, admin names,
                                  and `same_as` linking duplicates across sources
  wells_levels_campaign_<source>.csv.gz  manual / seasonal readings (one file per source): source, station_id, date, year, season, dtw_m
  wells_levels_telemetric_monthly.csv.gz  India-WRIS telemetric series reduced to station x month
                                  (n_days, dtw_median_m, dtw_min_m, dtw_max_m)
  qa/wells_flags.csv              readings removed or flagged, with reason

Conventions: dtw_m = depth to water below ground level in metres, positive downwards.
India-WRIS telemetric codes (GGZ, GGD) mostly store depth as a negative number, but some stations
switch convention between periods, so telemetric depth = |value|. Manual code HGZ is already positive.
999 and other values outside [-5, 250] m are treated as missing.
Season (CGWB campaign convention): season1 = January, season2 = pre-monsoon (March in the north-east,
April in Odisha/West Bengal/Kerala, May elsewhere), season3 = August, season4 = November.

Usage: python scripts/20_wells.py [repo_root]
"""
import json
import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.spatial import cKDTree

ROOT = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parents[1]
W = ROOT / "data" / "raw" / "wells"
PROC = ROOT / "data" / "processed"
QA = PROC / "qa"

NE = {"Arunachal Pradesh", "Assam", "Manipur", "Meghalaya", "Mizoram", "Nagaland", "Tripura", "Sikkim"}
APRIL = {"Odisha", "West Bengal", "Kerala"}
DTW_MIN, DTW_MAX = -5.0, 250.0   # plausible depth range (m bgl); negative = above ground (artesian)


def premonsoon_month(state):
    if state in NE:
        return 3
    if state in APRIL:
        return 4
    return 5


def season_of(month, state):
    """Map a calendar month to the CGWB campaign season it best represents (None if between)."""
    pm = premonsoon_month(state)
    if month == 1:
        return "season1"
    if month == pm:
        return "season2"
    if month == 8:
        return "season3"
    if month == 11:
        return "season4"
    return None


def cgwb_dugwells():
    feats = json.load(open(W / "cgwb_dugwells_GWL.geojson"))["features"]
    st, lv = [], []
    for f in feats:
        p = f["properties"]
        lon, lat = f["geometry"]["coordinates"][:2]
        sid = str(p["station_id"])
        st.append(dict(source="cgwb_dugwell", station_id=sid, station_name=p.get("station_name"),
                       lat=lat, lon=lon, well_type="Dug Well"))
        for k, v in p.items():
            m = re.match(r"(\d{4})_(season\d)", k)
            if m and v is not None:
                lv.append((sid, int(m.group(1)), m.group(2), float(v)))
    st = pd.DataFrame(st)
    lv = pd.DataFrame(lv, columns=["station_id", "year", "season", "dtw_m"])
    lv["source"] = "cgwb_dugwell"
    lv["date"] = pd.NaT
    return st, lv


def aby():
    feats = json.load(open(W / "aby_points_GWL.geojson"))["features"]
    st, lv = [], []
    for f in feats:
        p = f["properties"]
        sid = str(p["Well_ID"]) if p.get("Well_ID") else f"ABY_{p['Sr No']}"

        def strip(x):
            return re.sub(r"_\d+$", "", x) if isinstance(x, str) else x
        state = strip(p.get("State_Name_With_LGD_Code"))
        st.append(dict(source="aby", station_id=sid, station_name=p.get("Site_Name"), lat=p.get("Latitude"),
                       lon=p.get("Longitude"), well_type=p.get("TYPE"), well_depth_m=p.get("Well_Depth (meters)"),
                       aquifer=p.get("Aquifer"), state=state, district=strip(p.get("District_Name_With_LGD_Code")),
                       block=strip(p.get("Block_Name_With_LGD_Code")), village=p.get("Village"),
                       block_lgd=(re.findall(r"_(\d+)$", p.get("Block_Name_With_LGD_Code") or "") or [None])[0],
                       agency_name=p.get("SOURCE")))
        for k, v in p.items():
            m = re.match(r"(Pre|Post)-monsoon_(\d{4})", k)
            if m and v not in (None, ""):
                try:
                    v = float(v)
                except ValueError:
                    continue
                lv.append((sid, int(m.group(2)), "season2" if m.group(1) == "Pre" else "season4", v))
    st = pd.DataFrame(st)
    st = st.drop_duplicates(["station_id"])
    lv = pd.DataFrame(lv, columns=["station_id", "year", "season", "dtw_m"]).drop_duplicates()
    lv["source"] = "aby"
    lv["date"] = pd.NaT
    return st, lv


def indiawris():
    md = pd.read_csv(W / "indiawris" / "station_metadata.csv", low_memory=False)
    st = md.rename(columns={"station_code": "station_id", "latitude": "lat", "longitude": "lon",
                            "well_depth": "well_depth_m", "well_aquifer_type": "aquifer", "tehsil": "tehsil"})
    st["source"] = "indiawris"
    st = st[["source", "station_id", "station_name", "lat", "lon", "well_type", "well_depth_m", "aquifer", "state",
             "district", "tehsil", "block", "village", "agency_name", "data_acquisition_mode", "station_status",
             "data_available_from", "data_available_till", "num_observations"]]
    state_of = dict(zip(st.station_id, st.state))

    manual, tele = [], []
    for part in sorted((W / "indiawris").glob("station_timeseries_part*.csv")):
        for ch in pd.read_csv(part, usecols=["station_code", "observation_date", "gwl_value", "raw_json"],
                              chunksize=2_000_000):
            ch["code"] = ch["raw_json"].str.extract(r'"datatypeCode": "(\w+)"', expand=False)
            ch = ch.drop(columns="raw_json").rename(columns={"station_code": "station_id", "gwl_value": "v"})
            ch["date"] = pd.to_datetime(ch["observation_date"], errors="coerce")
            ch = ch.drop(columns="observation_date").dropna(subset=["date", "v"])
            manual.append(ch[ch["code"] == "HGZ"])
            t = ch[ch["code"] != "HGZ"]
            # daily values first (some stations report several times a day)
            t = t.groupby(["station_id", "code", t["date"].dt.normalize()]).v.median().reset_index()
            t["station_id"] = t["station_id"].astype("category")
            t["v"] = t["v"].astype("float32")
            tele.append(t)
        print("read", part.name, flush=True)
    manual = pd.concat(manual, ignore_index=True)
    tele = pd.concat(tele, ignore_index=True)
    tele["station_id"] = tele["station_id"].astype(str).astype("category")
    # a day split across two chunks appears twice: keep the median
    tele = tele.groupby(["station_id", "code", "date"], observed=True).v.median().reset_index()
    # sign per station: telemetric depth is stored negative at most stations
    sign = np.sign(tele.groupby("station_id").v.transform("median")).replace(0, 1)
    # stations switch sign convention between periods, so the magnitude is used; readings whose sign
    # differs from the station's usual sign are counted in n_opposite_sign
    tele["dtw_m"] = tele["v"].abs()
    tele["flag_opposite_sign"] = np.sign(tele["v"]) == -sign
    manual = manual.rename(columns={"v": "dtw_m"})
    manual["source"] = "indiawris"
    manual["state"] = manual["station_id"].map(state_of)
    tele["state"] = tele["station_id"].map(state_of)
    return st, manual, tele


def main():
    QA.mkdir(parents=True, exist_ok=True)
    flags = []

    s1, l1 = cgwb_dugwells()
    s2, l2 = aby()
    s3, manual, tele = indiawris()
    print("loaded", len(l1), len(l2), len(manual), len(tele), flush=True)

    # --- campaign table -------------------------------------------------------------------------
    manual["year"] = manual["date"].dt.year
    manual["season"] = [season_of(m, s) for m, s in zip(manual["date"].dt.month, manual["state"])]
    camp = pd.concat([l1, l2, manual[["source", "station_id", "date", "year", "season", "dtw_m"]]], ignore_index=True)
    bad = (camp["dtw_m"] < DTW_MIN) | (camp["dtw_m"] > DTW_MAX)
    flags.append(camp[bad].assign(flag=f"dtw outside [{DTW_MIN}, {DTW_MAX}] m"))
    camp = camp[~bad]
    dup = camp.duplicated(["source", "station_id", "date", "year", "season"], keep="first")
    flags.append(camp[dup].assign(flag="duplicate reading"))
    camp = camp[~dup]
    # one file per source keeps each file under 25 MB
    for src, part in camp.sort_values(["source", "station_id", "year", "season"]).groupby("source"):
        part.to_csv(PROC / f"wells_levels_campaign_{src}.csv.gz", index=False, compression="gzip")

    # --- telemetric monthly -----------------------------------------------------------------------
    bad = (tele["dtw_m"] < DTW_MIN) | (tele["dtw_m"] > DTW_MAX)
    flags.append(tele[bad].assign(flag=f"telemetric dtw outside [{DTW_MIN}, {DTW_MAX}] m")
                 [["station_id", "date", "dtw_m", "flag"]])
    tele = tele[~bad]
    # robust spike filter: more than 5 m from the station's median for that month
    tele["month"] = tele["date"].dt.to_period("M").astype(str).astype("category")
    med = tele.groupby(["station_id", "month"], observed=True)["dtw_m"].transform("median")
    spike = (tele["dtw_m"] - med).abs() > 5
    flags.append(tele[spike].assign(flag="spike > 5 m from station-month median")[["station_id", "date", "dtw_m", "flag"]])
    tele = tele[~spike]
    mon = tele.groupby(["station_id", "month"], observed=True).agg(n_days=("dtw_m", "size"), dtw_median_m=("dtw_m", "median"),
                                                    dtw_min_m=("dtw_m", "min"), dtw_max_m=("dtw_m", "max"),
                                                    n_opposite_sign=("flag_opposite_sign", "sum")).reset_index()
    mon.round(3).to_csv(PROC / "wells_levels_telemetric_monthly.csv.gz", index=False, compression="gzip")

    # --- station table and cross-source duplicates --------------------------------------------------
    st = pd.concat([s1, s2, s3], ignore_index=True)
    st = st.dropna(subset=["lat", "lon"])
    st = st[(st.lat.between(6, 38)) & (st.lon.between(67, 98))]
    xyz = np.c_[np.radians(st.lat), np.radians(st.lon) * np.cos(np.radians(st.lat))]
    tree = cKDTree(xyz)
    pairs = tree.query_pairs(r=100 / 6_371_000)  # within ~100 m
    same = {}
    idx = st.index.to_numpy()
    for i, j in pairs:
        a, b = st.iloc[i], st.iloc[j]
        if a.source == b.source:
            continue
        key_a, key_b = f"{a.source}:{a.station_id}", f"{b.source}:{b.station_id}"
        same.setdefault(key_a, set()).add(key_b)
        same.setdefault(key_b, set()).add(key_a)
    # exact id matches (CGWB dug-well id = India-WRIS station_code; ABY id has a leading "W")
    wr = set(s3.station_id)
    for sid in s1.station_id:
        if sid in wr:
            same.setdefault(f"cgwb_dugwell:{sid}", set()).add(f"indiawris:{sid}")
    for sid in s2.station_id:
        for cand in (sid, sid[1:] if sid.startswith("W") else None):
            if cand and cand in wr:
                same.setdefault(f"aby:{sid}", set()).add(f"indiawris:{cand}")
    st["same_as"] = [";".join(sorted(same.get(f"{s}:{i}", []))) for s, i in zip(st.source, st.station_id)]
    st.to_csv(PROC / "wells_stations.csv", index=False)

    pd.concat(flags, ignore_index=True).to_csv(QA / "wells_flags.csv.gz", index=False, compression="gzip")
    print("stations", st.groupby("source").size().to_dict())
    print("campaign readings", camp.groupby("source").size().to_dict())
    print("telemetric station-months", len(mon), "stations", mon.station_id.nunique())
    print("flags", pd.concat(flags).flag.value_counts().to_dict())
    print("stations with a cross-source twin", (st.same_as != "").groupby(st.source).sum().to_dict())


if __name__ == "__main__":
    main()
