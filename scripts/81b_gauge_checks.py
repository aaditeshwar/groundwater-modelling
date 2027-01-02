#!/usr/bin/env python
"""Independent checks of a basin's river gauges against CAMELS-IND: catchment area and flow (plan P9, P10; 3 Jan 2027).

Why: (1) the match flag of 81_match_points_to_mws.py compares the catchment raster with itself wherever the station
file has no published area (all basins so far), so a gauge snapped to the wrong branch passes (Saradaput: 581 km2
against CWC's 3,047). (2) The daily flows outside the Krishna are GUARDIAN values (a rating curve on telemetered
level) and are grossly wrong at some stations (all three Tapi gauges: dry-season flow several times the rain).
CAMELS-IND gives CWC's published area and a long record of manually observed flow for 242 stations.

For every gauge of basin_<code>_gauges_mws.csv:
  match     : the nearest CAMELS-IND station within match_km (default 5) of the gauge or of its snapped river point
  area      : our catchment area / CWC's; passes within 0.8-1.25
  flow      : median January-May discharge of our record / that of CAMELS-IND's long record (both over days with a
              value); passes within 0.5-2; not judged when CAMELS-IND's median is zero or has under 200 days
  flat runs : share of days with flow whose value equals the day before (a rating curve on a ponded level repeats)
  verdict   : "ok" (matched, area and flow pass), "faulty" (area or flow fails, or flat share above flat_max = 0.5),
              "unverified" (no match, or nothing to judge the flow by)
Usage : python scripts/81b_gauge_checks.py <root> code=13 [camels=<CAMELS_IND_Catchments_Streamflow_Sufficient>]
            [all=<CAMELS_IND_All_Catchments, for areas of stations without sufficient flow>] [match_km=5] [flat_max=0.5]
Output: data/interim/basin_<code>_gauge_checks.csv; printed counts. Reads only.
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(sys.argv[1]).resolve()
A = dict(a.split("=", 1) for a in sys.argv[2:] if "=" in a)
code = A["code"]
I = ROOT / "data" / "interim"
CAM = Path(A.get("camels", ROOT / "data/raw/streamflow/camels_ind/CAMELS_IND_Catchments_Streamflow_Sufficient"))


def km(lat1, lon1, lat2, lon2):
    p = np.pi / 180
    a = np.sin((lat2 - lat1) * p / 2) ** 2 + np.cos(lat1 * p) * np.cos(lat2 * p) * np.sin((lon2 - lon1) * p / 2) ** 2
    return 12742 * np.arcsin(np.sqrt(a))


def main():
    g = pd.read_csv(I / f"basin_{code}_gauges_mws.csv")
    topo = pd.read_csv(CAM / "attributes_csv" / "camels_ind_topo.csv").merge(pd.read_csv(CAM / "attributes_csv" / "camels_ind_name.csv"), on="gauge_id")
    if A.get("all"):
        p = Path(A["all"]) / "attributes_csv"
        t2 = pd.read_csv(p / "camels_ind_topo.csv").merge(pd.read_csv(p / "camels_ind_name.csv"), on="gauge_id")
        topo = pd.concat([topo, t2[~t2.gauge_id.isin(topo.gauge_id)]], ignore_index=True)
    q = pd.read_csv(CAM / "streamflow_timeseries" / "streamflow_observed.csv")
    dry = q.month.between(1, 5)
    cq = {int(c): q.loc[dry, c].dropna() for c in q.columns if c not in ("year", "month", "day")}
    b = pd.read_csv(I / f"basin_{code}_baseflow_daily.csv.gz", parse_dates=["date"])
    rows = []
    mk, fm = float(A.get("match_km", "5")), float(A.get("flat_max", "0.5"))
    for r in g.itertuples():
        pts = [(r.latitude, r.longitude)]
        if hasattr(r, "river_lat") and np.isfinite(getattr(r, "river_lat", np.nan)):
            pts.append((r.river_lat, r.river_lon))
        d = np.min([km(la, lo, topo.cwc_lat.values, topo.cwc_lon.values) for la, lo in pts], axis=0)
        j = int(np.nanargmin(d))
        x = b[b.gauge == r.stationCode]
        v = x.q_m3s.dropna()
        pos = x.q_m3s[x.q_m3s > 0]
        flat = float((pos.values[1:] == pos.values[:-1]).mean()) if len(pos) > 30 else np.nan
        ours = x.q_m3s[x.date.dt.month.between(1, 5)].dropna()
        row = dict(stationCode=r.stationCode, our_km2=getattr(r, "raster_catch_km2", np.nan), days=len(v), flat_share=flat,
                   our_dry_median=float(ours.median()) if len(ours) else np.nan, camels_km=float(d[j]))
        if d[j] <= mk:
            c = topo.iloc[j]
            cm = cq.get(int(c.gauge_id), pd.Series(dtype=float))
            row.update(camels_id=int(c.gauge_id), camels_name=c.cwc_site_name, cwc_km2=c.cwc_area, area_ratio=row["our_km2"] / c.cwc_area,
                       camels_dry_median=float(cm.median()) if len(cm) >= 200 else np.nan, camels_dry_days=len(cm))
            fr = row["our_dry_median"] / row["camels_dry_median"] if row.get("camels_dry_median", 0) and row["camels_dry_median"] > 0 else np.nan
            row["flow_ratio"] = fr
            a_ok = 0.8 <= row["area_ratio"] <= 1.25
            f_ok = np.isfinite(fr) and 0.5 <= fr <= 2
            f_bad = np.isfinite(fr) and not f_ok
            row["verdict"] = "faulty" if (not a_ok or f_bad or (np.isfinite(flat) and flat > fm)) else ("ok" if f_ok else "unverified")
            row["why"] = "; ".join(w for w, t in [("area", not a_ok), ("flow", f_bad), ("flat runs", np.isfinite(flat) and flat > fm),
                                                   ("no long record to compare", not np.isfinite(fr))] if t)
        else:
            row["verdict"] = "faulty" if (np.isfinite(flat) and flat > fm) else "unverified"
            row["why"] = "flat runs" if row["verdict"] == "faulty" else "no CAMELS-IND station within %.0f km" % mk
        rows.append(row)
    T = pd.DataFrame(rows)
    T.to_csv(I / f"basin_{code}_gauge_checks.csv", index=False)
    print(f"basin {code}: {len(T)} gauges; verdicts {T.verdict.value_counts().to_dict()}; matched {T.camels_id.notna().sum() if 'camels_id' in T else 0}")
    cols = [c for c in ["stationCode", "camels_name", "area_ratio", "flow_ratio", "flat_share", "verdict", "why"] if c in T]
    print(T[cols].round(2).to_string(index=False))


if __name__ == "__main__":
    main()
