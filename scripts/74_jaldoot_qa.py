"""Quality checks on the Jaldoot well levels (from 73_fetch_jaldoot.py) and a comparison with the CGWB / India-WRIS /
ABY wells in the pilot micro-watersheds (MWS).

Flags per reading (thresholds are choices, not standards):
  no level; level <= 0 or > 60 m (dug wells); whole-metre level; no or out-of-India coordinates;
  >= 5 wells of a season on one 10 m point (uploaded from an office, not at the well); > 40 km from its block's median point.
Pairs: pre-monsoon (May) and post-monsoon (October) reading of the same Well ID in the same year;
  rise = pre - post (+ = the water table rose). A pair is clean if both levels pass, the point passes, the well did
  not move > 1 km between the two readings, and the rise is within -1 .. +20 m (a post-monsoon level more than 1 m
  deeper than the pre-monsoon one is taken as an error).
Placement: nearest pilot MWS centroid, kept if within 1.5 x the radius of a circle of that MWS's area (approximate;
  run point-in-polygon on the NFS machine for an exact assignment).
Outputs: data/interim/jaldoot_pairs_pilots.csv (one row per well and year, with flags, uid, tehsil, region)
         data/processed/jaldoot_vs_reference_tehsil.csv, jaldoot_vs_reference_region.csv
"""
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.spatial import cKDTree

ROOT = Path(__file__).resolve().parents[1]
I, PR = ROOT / "data" / "interim", ROOT / "data" / "processed"


def main():
    J = pd.read_csv(I / "jaldoot_levels_pilots.csv", dtype=str)
    for c in ("state", "district", "block"):
        J[c] = J[c].str.upper().str.strip()
    J = J.drop_duplicates(["season", "well_id"])
    for c in ("diameter_m", "dtw_m", "lat", "lon"):
        J[c] = pd.to_numeric(J[c], errors="coerce")
    J["phase"] = J.season.str.extract(r"^(pre|post)")[0]
    J["year"] = J.season.str[-4:].astype(int)
    J["f_nolevel"] = J.dtw_m.isna()
    J["f_badlevel"] = (J.dtw_m <= 0) | (J.dtw_m > 60)
    J["f_integer"] = J.dtw_m.notna() & (J.dtw_m % 1 == 0)
    J["f_nocoord"] = J.lat.isna() | J.lon.isna() | ~J.lat.between(6, 37) | ~J.lon.between(68, 98)
    key = J.lat.round(4).astype(str) + "," + J.lon.round(4).astype(str)
    J["f_sharedcoord"] = key.map(key[~J.f_nocoord].groupby([J.season, key]).size().groupby(level=1).max()).fillna(0) >= 5
    med = J[~J.f_nocoord].groupby(["state", "district", "block"])[["lat", "lon"]].median()
    m = J.join(med, on=["state", "district", "block"], rsuffix="_b")
    J["f_farblock"] = np.hypot((m.lat - m.lat_b) * 111, (m.lon - m.lon_b) * 111 * np.cos(np.radians(m.lat_b))) > 40
    J["ok_level"] = ~(J.f_nolevel | J.f_badlevel)
    J["ok_point"] = ~(J.f_nocoord | J.f_sharedcoord | J.f_farblock)
    print(J.groupby("season")[[c for c in J if c.startswith("f_")]].mean().mul(100).round(1).to_string())

    pre = J[J.phase == "pre"].set_index(["well_id", "year"])
    post = J[J.phase == "post"].set_index(["well_id", "year"])
    P = pre[["state", "district", "block", "village", "dtw_m", "lat", "lon", "ok_level", "ok_point", "f_integer"]].join(
        post[["dtw_m", "ok_level", "lat", "lon"]], rsuffix="_post", how="inner").reset_index()
    P["rise_m"] = P.dtw_m - P.dtw_m_post
    P["both"] = P.ok_level & P.ok_level_post
    P["f_wrongsign"] = P.both & (P.rise_m < -1.0)
    P["f_bigswing"] = P.both & (P.rise_m.abs() > 20)
    P["f_moved"] = np.hypot((P.lat - P.lat_post) * 111, (P.lon - P.lon_post) * 111 * np.cos(np.radians(P.lat))) > 1
    P["clean"] = P.both & P.ok_point & ~P.f_wrongsign & ~P.f_bigswing & ~P.f_moved

    cen = pd.read_csv(I / "mws_centroids_pilots.csv")
    teh = pd.read_csv(PR / "balance_pilots_mws.csv.gz", usecols=["uid", "tehsil"]).drop_duplicates("uid")
    cen = cen.merge(teh, on="uid", how="left").merge(pd.read_csv(I / "mws_regions_pilots.csv")[["uid", "region"]], on="uid", how="left")
    xy = lambda d: np.c_[d.lon * 111 * np.cos(np.radians(d.lat)), d.lat * 111]
    ok = P.lat.notna() & P.lon.notna()
    d, i = cKDTree(xy(cen)).query(xy(P[ok]))
    P.loc[ok, "uid"] = np.where(d <= 1.5 * np.sqrt(cen.area_ha.values[i] / 100 / np.pi), cen.uid.values[i], None)
    P = P.merge(cen[["uid", "tehsil", "region"]], on="uid", how="left")
    P.to_csv(I / "jaldoot_pairs_pilots.csv", index=False)
    print(f"pairs {len(P)}, clean {P.clean.sum()}, clean in a pilot MWS {(P.clean & P.uid.notna()).sum()}")

    lv = pd.read_csv(I / "wells_levels_pilots.csv.gz", dtype={"station_id": str})
    wm = pd.read_csv(I / "wells_mws_pilots.csv", dtype={"station_id": str})
    wm = wm[wm.in_pilot == True][["source", "station_id", "uid"]]
    lv = lv[lv.season.isin(["season2", "season4"]) & lv.year.between(2015, 2025)]
    w = lv.pivot_table(index=["source", "station_id", "year"], columns="season", values="dtw_m").dropna().reset_index()
    w["rise_m"] = w.season2 - w.season4
    w = w.merge(wm, on=["source", "station_id"]).merge(cen[["uid", "tehsil", "region"]], on="uid")
    w = w[w.rise_m.abs() <= 20]
    c = P[P.clean & P.uid.notna()]
    T = c.groupby("tehsil").agg(jal_n=("rise_m", "size"), jal_med=("rise_m", "median")).join(
        w.groupby("tehsil").agg(ref_n=("rise_m", "size"), ref_med=("rise_m", "median")), how="inner")
    T[(T.jal_n >= 20) & (T.ref_n >= 10)].round(2).to_csv(PR / "jaldoot_vs_reference_tehsil.csv")
    c.groupby("region").rise_m.agg(["size", "median"]).join(w.groupby("region").rise_m.agg(["size", "median"]),
        lsuffix="_jal", rsuffix="_ref").round(2).to_csv(PR / "jaldoot_vs_reference_region.csv")


if __name__ == "__main__":
    main()
