"""Telemetric deep wells as borewell observations (2026-12-29).

Why: the fit's hard-rock borewell record is about 50 wells; India-WRIS telemetric stations (bore wells and
piezometers, mostly 2022 onwards) are on disk as station x month medians but never reached the fit, because the
fit's well table is built from the manual seasonal readings only.

Reads   data/processed/wells_levels_telemetric_monthly.csv.gz  (20_wells.py: station_id, month, n_days, dtw_median_m)
        data/processed/wells_stations.csv                      (source indiawris: lat, lon, well_type, well_depth_m)
        <root>/base_layers/Microwatershed_v2_with_details.fgb  (MWS polygons; read only)
        data/interim/mws_fortnight_pilots.csv.gz               (the basin's uids)
Writes  data/interim/wells_tele_deep_pilots.csv.gz: source (indiawris_tele), station_id, uid, well_type,
        well_depth_m, lat, lon, year, season (season2 = May, season4 = November), dtw_m, n_days

Kept: stations that are not dug wells and are a bore well, tube well or piezometer or deeper than 30 m; months with
at least MIN_DAYS days of data. 49_balance_pilots.py reads the table with TELE_DEEP=1.
"""
import argparse
from pathlib import Path

import geopandas as gpd
import pandas as pd
import pyogrio

ROOT = Path(__file__).resolve().parents[1]
I, P = ROOT / "data" / "interim", ROOT / "data" / "processed"
MIN_DAYS = 5


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default="/mnt/act4d/core_stack_data")
    a = ap.parse_args()
    uids = set(pd.read_csv(I / "mws_fortnight_pilots.csv.gz", usecols=["uid"], dtype=str).uid)
    t = pd.read_csv(P / "wells_levels_telemetric_monthly.csv.gz", dtype={"station_id": str})
    t = t[t.n_days >= MIN_DAYS]
    t["year"], t["mon"] = t.month.str[:4].astype(int), t.month.str[5:7].astype(int)
    t = t[t.mon.isin([5, 11])]
    t["season"] = t.mon.map({5: "season2", 11: "season4"})
    st = pd.read_csv(P / "wells_stations.csv", dtype={"station_id": str}, low_memory=False)
    st = st[(st.source == "indiawris") & st.station_id.isin(t.station_id) & st.lat.notna() & st.lon.notna()]
    st = st.drop_duplicates("station_id")
    wt = st.well_type.fillna("").str.lower()
    st = st[~wt.str.contains("dug") & (wt.str.contains("tube|bore|piezo") | (st.well_depth_m > 30))]
    g = gpd.GeoDataFrame(st, geometry=gpd.points_from_xy(st.lon, st.lat), crs=4326)
    x0, y0, x1, y1 = g.total_bounds
    mws = pyogrio.read_dataframe(Path(a.root) / "base_layers" / "Microwatershed_v2_with_details.fgb", columns=["uid"],
                                 bbox=(x0 - 0.1, y0 - 0.1, x1 + 0.1, y1 + 0.1))
    mws["uid"] = mws.uid.astype(str)
    mws = mws[mws.uid.isin(uids)]
    j = gpd.sjoin(g.to_crs(mws.crs), mws[["uid", "geometry"]], how="inner", predicate="within")
    j = j.drop_duplicates("station_id")[["station_id", "uid", "well_type", "well_depth_m", "lat", "lon"]]
    o = t.merge(j, on="station_id").assign(source="indiawris_tele").rename(columns={"dtw_median_m": "dtw_m"})
    o = o[["source", "station_id", "uid", "well_type", "well_depth_m", "lat", "lon", "year", "season", "dtw_m",
           "n_days"]]
    o.to_csv(I / "wells_tele_deep_pilots.csv.gz", index=False, compression="gzip")
    print(f"{len(o)} May/November station-months from {o.station_id.nunique()} telemetric deep stations in "
          f"{o.uid.nunique()} MWS; by year: {o.groupby('year').station_id.nunique().to_dict()}")


if __name__ == "__main__":
    main()
