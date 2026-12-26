"""Probe: which river reaches of a sub-basin does SWOT observe, how often, and how well in the dry season?

Why (26 Dec 2026, methodology 12.9 issue 4): after the closed-station screen the upper-Krishna model has no
streamflow target inside the basin. SWOT (launched Dec 2022; 21-day orbit from Aug 2023) measures the water surface
elevation and width of rivers wider than about 100 m, per reach of about 10 km. If it sees the reaches at the seasonal
CWC stations through the dry season, it can show whether the river kept flowing and how fast its level fell.

Source: NASA Earthdata GIS feature service of the SWOT river reach product, version D (public, no key):
  https://gis.earthdata.nasa.gov/image/rest/services/C3233944997_POCLOUD/SWOT_L2_HR_RiverSP_reach_vD_BASIC/FeatureServer/1
Every row is one overpass of one reach. The position of a reach comes from NASA's Hydrocron service
(soto.podaac.earthdatacloud.nasa.gov, public). Only these two hosts are contacted; no key is read or sent.

    python scripts/77d_probe_swot_rivers.py [repo_root] [--sub KRU] [--pad 0.05]
Input : data/interim/mws_centroids_pilots.csv (uid, lon, lat) for the bounding box
Output: data/raw/swot/<sub>_reach_obs.csv (rows as served, chosen fields), data/raw/swot/<sub>_reach_summary.csv,
        printed summary
"""
import argparse
import functools
import time
from pathlib import Path

import numpy as np
import pandas as pd
import requests

HOST = "https://gis.earthdata.nasa.gov/"
# the service has moved between these addresses; the first that answers is used
CANDIDATES = [HOST + f"{root}/rest/services/C3233944997_POCLOUD/SWOT_L2_HR_RiverSP_reach_vD{name}/FeatureServer/1"
              for root in ("portal", "image") for name in ("_Attributes", "_BASIC", "")]
WISH = ["reach_id", "river_name", "time_str", "date_time", "p_lon", "p_lat", "wse", "wse_u", "width", "width_u",
        "slope", "reach_q", "reach_q_b", "xovr_cal_q", "ice_clim_f", "dark_frac", "obs_frac_n", "partial_f",
        "p_width", "p_length", "cycle_id", "pass_id", "crid"]
print = functools.partial(print, flush=True)  # the log of a background job shows progress
FILL = -1e11  # SWOT fill values are about -1e12
S = requests.Session()
S.headers["User-Agent"] = "python-requests (research)"


def get(url, params, tries=5, soft=False):
    for k in range(tries):
        try:
            r = S.get(url, params=params, timeout=120)
            if r.status_code == 200:
                j = r.json()
                if "error" not in j:
                    return j
                print("  service error:", str(j["error"])[:300])
            else:
                print("  http", r.status_code)
                if soft and r.status_code in (400, 403, 404):
                    return None
        except Exception as e:  # noqa: BLE001
            print("  ", type(e).__name__, str(e)[:200])
        time.sleep(5 * (k + 1))
    if soft:
        return None
    raise SystemExit("the service did not answer")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("root", nargs="?", default=str(Path(__file__).resolve().parents[1]))
    ap.add_argument("--sub", default="KRU")
    ap.add_argument("--pad", type=float, default=0.05)
    ap.add_argument("--refetch", action="store_true", help="download the rows again even if they are saved")
    ap.add_argument("--min-good", type=int, default=5, help="place only reaches with this many good heights")
    a = ap.parse_args()
    root = Path(a.root)
    c = pd.read_csv(root / "data/interim/mws_centroids_pilots.csv", dtype={"uid": str}).drop_duplicates("uid")
    w, s, e, n = c.lon.min() - a.pad, c.lat.min() - a.pad, c.lon.max() + a.pad, c.lat.max() + a.pad
    print(f"{a.sub}: {len(c)} MWS, box W {w:.2f} S {s:.2f} E {e:.2f} N {n:.2f}")
    out = root / "data/raw/swot"
    out.mkdir(parents=True, exist_ok=True)
    f_obs = out / f"{a.sub}_reach_obs.csv"
    if f_obs.exists() and not a.refetch:
        d = pd.read_csv(f_obs, dtype={"reach_id": str})
        print(f"reusing {f_obs.name}: {len(d)} rows")
    else:
        URL = meta = None
        for u in CANDIDATES:
            print("trying", u)
            meta = get(u, {"f": "json"}, tries=2, soft=True)
            if meta and meta.get("fields"):
                URL = u
                break
        if URL is None:
            raise SystemExit("none of the known addresses of the service answered")
        have = [f["name"] for f in meta.get("fields", [])]
        print("fields served:", ", ".join(have))
        fields = [f for f in WISH if f in have]
        base = {"f": "json", "where": "1=1", "geometry": f"{w},{s},{e},{n}", "geometryType": "esriGeometryEnvelope",
                "inSR": 4326, "spatialRel": "esriSpatialRelIntersects", "outFields": ",".join(fields),
                "returnGeometry": "false", "orderByFields": "reach_id,date_time" if "date_time" in have else "reach_id"}
        cnt = get(URL + "/query", {**base, "returnCountOnly": "true"}, tries=1, soft=True)  # only for the log
        print("rows in the box:", cnt.get("count") if cnt else "count not answered")
        rows, off, step = [], 0, int(meta.get("maxRecordCount", 2000))
        while True:
            j = get(URL + "/query", {**base, "resultOffset": off, "resultRecordCount": step}, tries=8)
            ft = j.get("features", [])
            rows += [f["attributes"] for f in ft]
            print(f"  {len(rows)} rows")
            if len(ft) < step and not j.get("exceededTransferLimit"):
                break
            off += len(ft)
            if not ft:
                break
        d = pd.DataFrame(rows)
        d.to_csv(f_obs, index=False)  # saved before anything else is asked of the servers
        print(f"saved {f_obs.name}: {len(d)} rows")
    d["reach_id"] = d.reach_id.astype(str)
    if d.empty:
        raise SystemExit("no rows")
    t = pd.to_datetime(d.date_time, unit="ms") if "date_time" in d else pd.to_datetime(d.time_str, errors="coerce")
    d["t"] = t
    d["ok"] = d.wse > FILL if "wse" in d else False
    if "reach_q" in d:
        d["good"] = d.ok & (d.reach_q <= 1)  # 0 good, 1 suspect, 2 degraded, 3 bad
    else:
        d["good"] = d.ok
    d["dry"] = d.t.dt.month.isin([1, 2, 3, 4, 5])
    ngood = d.groupby("reach_id").good.sum()
    print(f"reaches {d.reach_id.nunique()}; with {a.min_good}+ good heights {int((ngood >= a.min_good).sum())}; "
          f"rows with a height {int(d.ok.sum())}, good {int(d.good.sum())}")
    pos = place(out / f"{a.sub}_reach_pos.csv", list(ngood[ngood >= a.min_good].index))
    for k_ in ("p_lon", "p_lat", "p_width"):
        d[k_] = d.reach_id.map(pos[k_].astype(float)) if len(pos) else np.nan
    g = d.groupby("reach_id")
    sm = pd.DataFrame(dict(
        river=g.river_name.first() if "river_name" in d else "",
        lon=g.p_lon.first() if "p_lon" in d else np.nan, lat=g.p_lat.first() if "p_lat" in d else np.nan,
        prior_width_m=g.p_width.first() if "p_width" in d else np.nan,
        passes=g.size(), with_height=g.ok.sum(), good=g.good.sum(),
        dry_passes=g.dry.sum(), dry_good=g.apply(lambda x: int((x.good & x.dry).sum())),
        first=g.t.min().dt.date, last=g.t.max().dt.date,
        width_med_m=g.apply(lambda x: x.loc[x.good & (x.width > FILL), "width"].median() if "width" in x else np.nan),
        wse_range_m=g.apply(lambda x: (x.loc[x.good, "wse"].quantile(.95) - x.loc[x.good, "wse"].quantile(.05))
                            if x.good.sum() >= 5 else np.nan),
        dry_fall_m=g.apply(lambda x: dry_fall(x)))).reset_index()
    # inside the sub-basin: within about 3 km of an MWS centroid
    if sm.lon.notna().any():
        sm[["lon", "lat"]] = sm[["lon", "lat"]].astype(float)
        dd = np.hypot((sm.lon.values[:, None] - c.lon.values[None, :]) * np.cos(np.radians(16.5)),
                      sm.lat.values[:, None] - c.lat.values[None, :]).min(axis=1) * 111
        sm["km_to_mws"] = dd.round(1)
        sm["inside"] = dd < 3
    sm.round(2).to_csv(out / f"{a.sub}_reach_summary.csv", index=False)
    ins = sm[sm.inside] if "inside" in sm else sm
    print(f"\nreaches in the box {len(sm)}, inside the sub-basin {len(ins)}; rows {len(d)}, "
          f"{d.t.min().date()} to {d.t.max().date()}")
    print(f"inside: passes per reach median {ins.passes.median():.0f}; with a good height median {ins.good.median():.0f}; "
          f"reaches with 10+ good heights {int((ins.good >= 10).sum())}; with 5+ good dry-season heights "
          f"{int((ins.dry_good >= 5).sum())}")
    if "river" in ins:
        by = ins.groupby("river").agg(reaches=("reach_id", "size"), good=("good", "median"),
                                      dry_good=("dry_good", "median"), width=("width_med_m", "median"),
                                      wse_range=("wse_range_m", "median"), dry_fall=("dry_fall_m", "median"))
        print("\nby river (medians over its reaches):")
        print(by.sort_values("reaches", ascending=False).round(2).to_string())
    print("\nall reaches inside:")
    pd.set_option("display.width", 250)
    print(ins.drop(columns=[x for x in ["inside"] if x in ins]).round(2).to_string(index=False))


HYDROCRON = "https://soto.podaac.earthdatacloud.nasa.gov/hydrocron/v1/timeseries"


def place(f_pos, reaches):
    """Middle point and prior width of each reach, from Hydrocron (public NASA service, no key): one small request per
    reach, saved as it goes so that a rerun only asks for what is missing; stops after 15 failures in a row."""
    import io
    pos = pd.read_csv(f_pos, dtype={"reach_id": str}).set_index("reach_id") if f_pos.exists() else \
        pd.DataFrame(columns=["p_lon", "p_lat", "p_width"], index=pd.Index([], name="reach_id"))
    todo = [r for r in reaches if r not in pos.index]
    print(f"placing reaches: {len(pos)} saved, {len(todo)} to ask")
    bad = 0
    for n_, rid in enumerate(todo):
        try:
            r = S.get(HYDROCRON, params={"feature": "Reach", "feature_id": rid, "start_time": "2024-01-01T00:00:00Z",
                                         "end_time": "2024-12-31T00:00:00Z", "output": "csv",
                                         "fields": "reach_id,time_str,p_lon,p_lat,p_width"},
                      headers={"Accept": "text/csv"}, timeout=40)
            if r.status_code == 200 and "p_lon" in r.text[:200]:
                q = pd.read_csv(io.StringIO(r.text))
                pos.loc[rid] = [float(q.p_lon.iloc[0]), float(q.p_lat.iloc[0]), float(q.p_width.iloc[0])]
                bad = 0
            else:
                bad += 1
                if bad <= 3:
                    print(f"  {rid}: http {r.status_code} {r.text[:120]!r}")
        except Exception as e:  # noqa: BLE001
            bad += 1
            print(f"  {rid}: {type(e).__name__}")
        if bad >= 15:
            print("  15 failures in a row: stopping the placing step")
            break
        if (n_ + 1) % 50 == 0:
            pos.to_csv(f_pos)
            print(f"  {n_ + 1} of {len(todo)} asked, {len(pos)} placed")
        time.sleep(0.2)
    pos.to_csv(f_pos)
    print(f"placed {len(pos)} reaches")
    return pos


def dry_fall(x):
    """Median over dry seasons of (height in April-May) minus (height in December-January): negative = falling."""
    x = x[x.good]
    if len(x) < 6:
        return np.nan
    wy = np.where(x.t.dt.month >= 6, x.t.dt.year, x.t.dt.year - 1)
    out = []
    for y in np.unique(wy):
        k = x[wy == y]
        a_ = k[k.t.dt.month.isin([12, 1])].wse
        b_ = k[k.t.dt.month.isin([4, 5])].wse
        if len(a_) and len(b_):
            out.append(b_.median() - a_.median())
    return float(np.median(out)) if out else np.nan


if __name__ == "__main__":
    main()
