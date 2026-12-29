"""Separate baseflow in the CWC discharge records of one basin, per gauge and water year (June-May).

Input: India-WRIS downloads (script 77) data/raw/streamflow/wris/basin_<code>/<state>__<district>.csv, and the gauge
table from script 81 (data/interim/basin_<code>_gauges_mws.csv: matched MWS, catchment area, regulation).
Steps per gauge:
  * discharge rows only (unit m3/sec); one value per day (mean of that day's readings);
  * gaps of up to --max-gap days filled by linear interpolation; longer gaps stay missing (CWC series are partly
    weekly or seasonal, so coverage is reported for every year);
  * Lyne-Hollick digital filter, three passes (forward, backward, forward), alpha 0.925 (Nathan & McMahon 1990), on
    each unbroken run of at least 30 days; baseflow capped at total flow;
  * Eckhardt filter as a check, with the recession constant estimated from the gauge's own recessions (0.9
    quantile of Q[t+1]/Q[t] over runs of >= 5 falling days) and BFImax 0.25 (perennial streams on hard rock,
    Eckhardt 2005; most of the Krishna is basalt or granite-gneiss);
  * depths in mm over the gauge's catchment (raster catchment area at the gauge, else the matched MWS's).
Output: data/interim/basin_<code>_baseflow_daily.csv.gz (gauge, date, q_m3s, filled, bf_lh, bf_eck)
        data/interim/basin_<code>_baseflow_years.csv   (gauge x water year: coverage, Q mm, baseflow mm, BFI,
                                                        Jan-May baseflow mm/day, Oct-Dec baseflow mm, 7-day min)
        data/interim/basin_<code>_baseflow_summary.txt

    python3 scripts/87_baseflow_cwc.py --basin 04
"""
import argparse
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]


def lyne_hollick(q, alpha=0.925, passes=3):
    b = q.astype(float).copy()
    src = q.astype(float).copy()
    for p in range(passes):
        x = src if p % 2 == 0 else src[::-1]
        f = np.zeros_like(x)
        for t in range(1, len(x)):
            f[t] = alpha * f[t - 1] + (1 + alpha) / 2 * (x[t] - x[t - 1])
            f[t] = min(max(f[t], 0.0), x[t])
        out = x - f
        src = out if p % 2 == 0 else out[::-1]
    return np.minimum(src, q)


def eckhardt(q, a, bfimax=0.25):
    b = np.empty_like(q, dtype=float)
    b[0] = q[0] * bfimax
    for t in range(1, len(q)):
        b[t] = ((1 - bfimax) * a * b[t - 1] + (1 - a) * bfimax * q[t]) / (1 - a * bfimax)
        b[t] = min(b[t], q[t])
    return b


def recession_constant(q):
    r = []
    falling = 0
    for t in range(1, len(q)):
        if np.isfinite(q[t]) and np.isfinite(q[t - 1]) and 0 < q[t] < q[t - 1]:
            falling += 1
            if falling >= 5:
                r.append(q[t] / q[t - 1])
        else:
            falling = 0
    return float(np.quantile(r, 0.9)) if len(r) >= 20 else np.nan


def runs(mask):
    """Start/stop indices of True runs."""
    d = np.diff(np.r_[0, mask.astype(int), 0])
    return list(zip(np.where(d == 1)[0], np.where(d == -1)[0]))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--basin", default="04")
    ap.add_argument("--max-gap", type=int, default=5)
    ap.add_argument("--src", default="wris", help="folder under data/raw/streamflow holding <basin tag>/*.csv: wris "
                    "(India-WRIS, measured) or guardian (77i: computed from telemetry levels; kept apart, never mixed)")
    a = ap.parse_args()
    SRC = a.src
    I = ROOT / "data" / "interim"
    tag = f"basin_{a.basin}"
    files = [f for f in sorted((ROOT / "data/raw/streamflow" / SRC / tag).glob("*.csv")) if f.name != "stations.csv"]
    raw = pd.concat([pd.read_csv(f, usecols=["stationCode", "datatypeCode", "description", "dataValue", "dataTime", "unit"],
                                 dtype=str) for f in files], ignore_index=True)
    lines = [f"{tag}: {len(files)} files, {len(raw)} rows",
             f"datatypeCode x unit: {raw.groupby(['datatypeCode', 'unit']).size().to_dict()}"]
    raw = raw[raw.unit.str.lower().str.startswith("m3")].copy()
    raw["q"] = pd.to_numeric(raw.dataValue, errors="coerce")
    raw["date"] = pd.to_datetime(raw.dataTime, errors="coerce").dt.normalize()
    raw = raw.dropna(subset=["q", "date"])
    raw = raw[raw.q >= 0]

    g = pd.read_csv(I / f"{tag}_gauges_mws.csv")
    g["A"] = g.raster_catch_km2.where(g.raster_catch_km2 > 10, g.drainage_km2) if "raster_catch_km2" in g else g.drainage_km2
    keep = ["stationCode", "stationName", "river", "uid", "A", "share_above_dams", "storage_upstream_mcm", "dams_upstream"]
    g = g[[c for c in keep if c in g]].drop_duplicates("stationCode").set_index("stationCode")

    daily, years = [], []
    for code, d in raw.groupby("stationCode"):
        if code not in g.index or not np.isfinite(g.at[code, "A"]):
            continue
        A = float(g.at[code, "A"])
        s = d.groupby("date").q.mean()
        idx = pd.date_range(s.index.min(), s.index.max(), freq="D")
        s = s.reindex(idx)
        filled = s.isna() & s.interpolate(limit=a.max_gap, limit_area="inside").notna()
        s = s.interpolate(limit=a.max_gap, limit_area="inside")
        q = s.values
        k = recession_constant(q)
        bl, be = np.full(len(q), np.nan), np.full(len(q), np.nan)
        for i0, i1 in runs(np.isfinite(q)):
            if i1 - i0 >= 30:
                bl[i0:i1] = lyne_hollick(q[i0:i1])
                if np.isfinite(k):
                    be[i0:i1] = eckhardt(q[i0:i1], k)
        df = pd.DataFrame({"gauge": code, "date": idx, "q_m3s": q, "filled": filled.values, "bf_lh": bl, "bf_eck": be})
        daily.append(df)
        mm = 86.4 / A  # m3/s -> mm/day over the catchment
        df["wy"] = np.where(df.date.dt.month >= 6, df.date.dt.year, df.date.dt.year - 1)
        for wy, y in df.groupby("wy"):
            ok = y.bf_lh.notna()
            dry = y[y.date.dt.month.isin([1, 2, 3, 4, 5]) & ok]
            pm = y[y.date.dt.month.isin([10, 11, 12]) & ok]
            years.append(dict(
                gauge=code, water_year=f"{wy}-{(wy + 1) % 100:02d}", days_measured=int((y.q_m3s.notna() & ~y.filled).sum()),
                coverage=ok.mean() if len(y) else 0, coverage_dry=len(dry) / 151,
                q_mm=y.q_m3s[ok].sum() * mm, bf_mm=y.bf_lh[ok].sum() * mm,
                bfi=y.bf_lh[ok].sum() / y.q_m3s[ok].sum() if y.q_m3s[ok].sum() > 0 else np.nan,
                bf_eck_mm=y.bf_eck[y.bf_eck.notna()].sum() * mm,
                dry_bf_mm_day=dry.bf_lh.mean() * mm if len(dry) else np.nan,
                postmonsoon_bf_mm=pm.bf_lh.sum() * mm if len(pm) else np.nan,
                q7min_mm_day=y.q_m3s.rolling(7).mean().min() * mm,
                recession_k=k))
    D = pd.concat(daily, ignore_index=True)
    D.to_csv(I / f"{tag}_baseflow_daily.csv.gz", index=False)
    Y = pd.DataFrame(years).merge(g, left_on="gauge", right_index=True, how="left")
    Y.to_csv(I / f"{tag}_baseflow_years.csv", index=False)

    full = Y[Y.coverage >= 0.8]
    per = full.groupby(["gauge", "stationName", "river"]).agg(
        years=("water_year", "size"), A_km2=("A", "first"), share_above_dams=("share_above_dams", "first"),
        q_mm=("q_mm", "median"), bf_mm=("bf_mm", "median"), bfi=("bfi", "median"),
        dry_bf_mm_day=("dry_bf_mm_day", "median"), k=("recession_k", "first")).reset_index()
    lines += [f"gauges with discharge: {D.gauge.nunique()}; gauge-years: {len(Y)}, with coverage >= 0.8: {len(full)}",
              f"coverage of gauge-years: {np.percentile(Y.coverage, [10, 25, 50, 75, 90]).round(2).tolist()} (10/25/50/75/90th pct)",
              "", "per gauge, median over years with coverage >= 0.8 (mm over the catchment):",
              per.sort_values("share_above_dams").round(3).to_string(index=False)]
    (I / f"{tag}_baseflow_summary.txt").write_text("\n".join(map(str, lines)))
    print("\n".join(map(str, lines)))


if __name__ == "__main__":
    main()
