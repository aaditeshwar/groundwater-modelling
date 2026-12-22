"""Daily river discharge at CWC gauges from the India-WRIS API, for every district of a river basin.

India-WRIS (indiawris.gov.in) serves CWC gauge data through its public API: a POST to
  https://indiawris.gov.in/Dataset/River Water Discharge
with stateName, districtName, agencyName=CWC, startdate, enddate (YYYY-MM-DD), download=false, page, size (<= 1000).
The reply is JSON {statusCode, message, data: [rows]}; rows carry stationCode, station name, coordinates, dataTime and
dataValue (m3/s). "No data" comes back as statusCode 500 with an empty list. The API's paging repeats and drops rows,
so each request asks for few enough days to fit in one reply (the window is halved when a reply is full), and repeats
are removed. (Endpoint and its quirks as documented by the HydroSwift package, github.com/carbform/HydroSwift.)

Districts come from the basin table on the NFS mount (base_layers/basins/pan_india_basins.gpkg, read with sqlite3:
table tehsil_basin_summary, by basin code, e.g. 04 = Krishna, 02 = Ganga). India-WRIS spells some districts
differently; districts with no rows are listed at the end.

    python scripts/77_fetch_wris_discharge.py --basin 04 [--start 2015-01-01] [--end 2024-12-31]
Output: data/raw/streamflow/wris/basin_<code>/<state>__<district>.csv (all rows as served, repeats removed),
        data/raw/streamflow/wris/basin_<code>/stations.csv (station code, name, lat, lon, rows, first, last day)
Re-running skips districts already saved. Run where indiawris.gov.in is reachable.
"""
import argparse
import sqlite3
import time
from datetime import date, timedelta
from pathlib import Path

import pandas as pd
import requests

import settings

ROOT = Path(__file__).resolve().parents[1]
URL = "https://indiawris.gov.in/Dataset/River Water Discharge"
SIZE = 1000
S = requests.Session()
S.headers.update({"Accept": "application/json", "User-Agent": "groundwater-modelling (IIT Delhi research)"})


def post(params, tries=3):
    for i in range(tries):
        try:
            r = S.post(URL, params=params, timeout=60)
            if r.status_code == 200:
                b = r.json()
                data = b.get("data") or []
                if data or b.get("statusCode", 200) == 200 or "no data" in str(b.get("message", "")).lower():
                    return data
            err = f"HTTP {r.status_code}: {r.text[:120]}"
        except (requests.RequestException, ValueError) as e:
            err = type(e).__name__
        time.sleep(2 * (i + 1))
    raise RuntimeError(err)


def district_rows(state, district, start, end):
    rows, day, width = [], start, 60
    while day <= end:
        stop = min(day + timedelta(days=width - 1), end)
        p = dict(stateName=state, districtName=district, agencyName="CWC", startdate=day.isoformat(),
                 enddate=stop.isoformat(), download="false", page=0, size=SIZE)
        batch = post(p)
        if not batch:  # an empty reply is sometimes wrong: ask once more before believing it
            time.sleep(1)
            batch = post(p)
        if len(batch) >= SIZE and width > 1:
            width = max(1, width // 3)
            continue
        rows.extend(batch)
        day = stop + timedelta(days=1)
        time.sleep(0.5)
        if batch and len(batch) < SIZE // 3:
            width = min(366, width * 2)
    return pd.DataFrame(rows).drop_duplicates() if rows else pd.DataFrame()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--basin", required=True, help="basin code in pan_india_basins.gpkg, e.g. 04 (Krishna)")
    ap.add_argument("--start", default="2015-01-01")
    ap.add_argument("--end", default="2024-12-31")
    ap.add_argument("--gpkg", default=str(Path(settings.ACT4D_ROOT) / "base_layers/basins/pan_india_basins.gpkg"))
    a = ap.parse_args()
    con = sqlite3.connect(f"file:{a.gpkg}?mode=ro", uri=True)
    dist = pd.read_sql("select distinct state_slug, district_slug from tehsil_basin_summary where bacode = ?", con,
                       params=(a.basin,))
    con.close()
    out = ROOT / "data" / "raw" / "streamflow" / "wris" / f"basin_{a.basin}"
    out.mkdir(parents=True, exist_ok=True)
    start, end = date.fromisoformat(a.start), date.fromisoformat(a.end)
    empty, failed = [], []
    for st, di in dist.itertuples(index=False):
        state, district = st.replace("_", " ").title(), di.replace("_", " ").title()
        f = out / f"{st}__{di}.csv"
        if f.exists():
            continue
        try:
            df = district_rows(state, district, start, end)
        except RuntimeError as e:
            failed.append((state, district, str(e)))
            print(f"{state}/{district}: failed ({e})", flush=True)
            continue
        df.to_csv(f, index=False)
        n_st = df.stationCode.nunique() if "stationCode" in df else 0
        print(f"{state}/{district}: {len(df)} rows, {n_st} stations", flush=True)
        if df.empty:
            empty.append((state, district))
    parts = [pd.read_csv(p, dtype=str) for p in sorted(out.glob("*__*.csv")) if p.stat().st_size > 5]
    if parts:
        allr = pd.concat(parts, ignore_index=True).drop_duplicates()
        lat = next((c for c in allr.columns if c.lower() == "latitude"), None)
        lon = next((c for c in allr.columns if c.lower() == "longitude"), None)
        name = next((c for c in allr.columns if c.lower() in ("stationname", "station_name")), None)
        g = allr.groupby("stationCode")
        st = pd.DataFrame({"rows": g.size(), "first": g.dataTime.min(), "last": g.dataTime.max()})
        for c in (name, lat, lon):
            if c:
                st[c] = g[c].first()
        st.to_csv(out / "stations.csv")
        print(f"{len(st)} stations, {len(allr)} rows in all -> {out / 'stations.csv'}")
    if empty:
        print("districts with no discharge rows (no CWC gauge, or WRIS spells the name differently):",
              "; ".join("/".join(x) for x in empty))
    if failed:
        print("districts that failed (re-run to retry):", "; ".join(f"{s}/{d}" for s, d, _ in failed))


if __name__ == "__main__":
    main()
