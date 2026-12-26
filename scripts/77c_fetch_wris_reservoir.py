"""Daily live storage of reservoirs from the India-WRIS API (dataset "Reservoir", agency CWC), for every district of
a river basin.

Why (plan A13, 26 Dec 2026): the GRACE target of the joint fit (99_grace_subbasin.py) is the May-to-May change of
*total* water storage; the model's side of it is groundwater only. A May-to-May change in the big reservoirs of the
upper Krishna (Koyna, Warna, Dudhganga, Almatti, ...) is then fitted as groundwater, which can push the deep store's
drained storativity up. With the reservoirs' live storage that part can be taken out of the target.

The endpoint and its quirks are those of 77_fetch_wris_discharge.py (same host, paging, certificate repair), whose
functions are reused; rows carry stateName, districtName, blockName, reservoirName, currentLiveStorage_BMC (billion
m3) and date. No coordinates are served, so reservoirs are placed by district and block.

    python scripts/77c_fetch_wris_reservoir.py --basin 04 [--start 2017-01-01] [--end 2025-06-30]
Output: data/raw/reservoirs/wris/basin_<code>/<state>__<district>.csv (rows as served, repeats removed)
        data/raw/reservoirs/wris/basin_<code>/reservoirs.csv (name, state, district, block, rows, first, last day,
        median and maximum live storage)
        data/raw/reservoirs/wris/basin_<code>/may_storage.csv (reservoir x year: mean live storage of April-May, BMC)
Re-running skips districts already saved.
"""
import argparse
import importlib.util
import sqlite3
from datetime import date
from pathlib import Path

import pandas as pd
import requests

import settings

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("w77", ROOT / "scripts" / "77_fetch_wris_discharge.py")
w77 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(w77)
w77.URL = "https://indiawris.gov.in/Dataset/Reservoir"
w77.S.headers["User-Agent"] = requests.utils.default_user_agent()  # generic: names no project or institution


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--basin", required=True)
    ap.add_argument("--start", default="2017-01-01")
    ap.add_argument("--end", default="2025-06-30")
    ap.add_argument("--gpkg", default=str(Path(settings.ACT4D_ROOT) / "base_layers/basins/pan_india_basins.gpkg"))
    a = ap.parse_args()
    for attempt in range(5):  # the first connection through the proxy is sometimes dropped; the check itself has no retry
        try:
            w77.check_tls(False)
            break
        except requests.exceptions.ConnectionError as e:
            print(f"connection check failed ({type(e).__name__}), try {attempt + 1} of 5", flush=True)
            if attempt == 4:
                raise
            import time
            time.sleep(10 * (attempt + 1))
    con = sqlite3.connect(f"file:{a.gpkg}?mode=ro", uri=True)
    dist = pd.read_sql("select distinct state_slug, district_slug from tehsil_basin_summary where bacode = ?", con,
                       params=(a.basin,))
    con.close()
    out = ROOT / "data" / "raw" / "reservoirs" / "wris" / f"basin_{a.basin}"
    out.mkdir(parents=True, exist_ok=True)
    start, end = date.fromisoformat(a.start), date.fromisoformat(a.end)
    for r in dist.itertuples(index=False):
        state, district = r.state_slug.replace("_", " ").title(), r.district_slug.replace("_", " ").title()
        f = out / f"{r.state_slug}__{r.district_slug}.csv"
        if f.exists():
            continue
        try:
            df = w77.district_rows(state, district, start, end)
        except RuntimeError as e:
            print(f"{state}/{district}: failed ({e})", flush=True)
            continue
        if df.empty:
            print(f"{state}/{district}: 0 rows", flush=True)
            continue
        df.to_csv(f, index=False)
        print(f"{state}/{district}: {len(df)} rows, {df.reservoirName.nunique()} reservoirs", flush=True)
    parts = [pd.read_csv(p) for p in sorted(out.glob("*__*.csv")) if p.stat().st_size > 5]
    if not parts:
        print("no rows saved")
        return
    x = pd.concat(parts, ignore_index=True).drop_duplicates()
    x["date"] = pd.to_datetime(x.date, errors="coerce")
    x["live"] = pd.to_numeric(x.currentLiveStorage_BMC, errors="coerce")
    x = x.dropna(subset=["date", "live"])
    key = ["reservoirName", "stateName", "districtName", "blockName"]
    g = x.groupby(key)
    res = pd.DataFrame({"rows": g.size(), "first": g.date.min().dt.date, "last": g.date.max().dt.date,
                        "median_BMC": g.live.median().round(4), "max_BMC": g.live.max().round(4)}).reset_index()
    res.sort_values("max_BMC", ascending=False).to_csv(out / "reservoirs.csv", index=False)
    m = x[x.date.dt.month.isin([4, 5])]
    may = m.groupby(key + [m.date.dt.year.rename("year")]).live.agg(["mean", "count"]).reset_index()
    may.rename(columns={"mean": "live_BMC_apr_may", "count": "days"}).round(4).to_csv(out / "may_storage.csv", index=False)
    print(f"{len(res)} reservoirs, {len(x)} rows; largest: " +
          "; ".join(f"{r.reservoirName} ({r.districtName}) {r.max_BMC:.2f} BMC" for r in
                    res.sort_values('max_BMC', ascending=False).head(12).itertuples()))
    tot = may.groupby("year")["mean"].sum()
    print("sum of April-May live storage over all reservoirs, BMC: " +
          ", ".join(f"{y} {v:.2f}" for y, v in tot.items()))


if __name__ == "__main__":
    main()
