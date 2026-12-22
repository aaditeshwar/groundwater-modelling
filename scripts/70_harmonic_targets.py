"""Harmonic level-and-amplitude description of each well, and smoothed May and November levels as fitting targets.

Idea (BALANCE_METHODOLOGY §8): well levels follow a stable annual cycle (on telemetric wells an annual harmonic
explains half the variance; a level and amplitude per water year, 91%). Fit each well's whole record as

    d(t) = L_y + A_y · g_w(t),   y = water year of t (June-May), t in years,

with one cycle shape g_w per well, scaled to a half-swing of 1 (HARMONICS=1: a plain cosine; HARMONICS=2, default:
annual + semi-annual, which allows the asymmetric cycle of a fast monsoon rise and a slow dry-season fall). This gives
per well-year a level L_y and half-swing A_y, and a smoothed depth in May and November that uses every reading. With
49's HARM_TARGET=1 these replace the raw readings as fitting targets; the raw readings are kept for scoring.

Result (2026-12-21, gw-var/H1, H2; METHODOLOGY §8): NOT ADOPTED. Most campaign wells have 2-4 readings a year at
fixed dates, so the May and November readings are themselves the information, and any smoothing curve pulls them
towards its own shape. With one cosine the deepest level fell in April and the mean May-to-November swing shrank from
3.98 to 2.13 m; the joint fit then learned small swings (well factor median 0.64 → 0.28) and the leave-one-tehsil-out
error rose (shallow wells 4.41 → 4.93 m, all wells 5.09 → 5.37 m). Two harmonics reduce the shrinkage (swing slope
0.75, r 0.84 against raw) but can be fitted for only 1,045 wells, since campaign wells with two readings a year do not
determine five coefficients. Kept as a description (climatology baseline, telemetric wells), not as a target.

Method, per well (after 49's QA: twins merged, dry readings and spikes dropped):
  1. dates: the reading date where given, else the campaign's mid-date (Jan 15, May 15, Aug 25, Nov 10); readings with
     a date but no campaign label (monthly India-WRIS records) are used too; dry-well readings dropped (deeper than
     the well + 2 m, or the well's maximum repeated 3+ times);
  2. shape: OLS of depth on water-year dummies + the harmonics, over water years with 2+ readings (refitted once
     without readings more than max(5 m, 4 MAD) off); wells with 3+ water years and 8+ readings; the cycle's
     half-range is the mean half-swing a_w, its maximum the month of the deepest level;
  3. per water year with 2+ readings: least squares for (L_y, A_y) on g_w(t), with a ridge pulling A_y towards a_w
     with the weight of one reading; years with one reading: A_y = a_w, L_y from that reading;
  4. smoothed depth at May 15 (end of water year y−1's curve) and Nov 10 (water year y's curve).
Outputs: data/processed/harmonic_wells.csv (well, month of deepest level as a year fraction, mean half-swing, n),
harmonic_well_years.csv (well, water year, L, A, n readings, RMS misfit), harmonic_targets.csv (source, station_id,
year, season2/season4, dtw_h), harmonic_vs_raw.csv.
Usage  : [HARMONICS=1|2] python scripts/70_harmonic_targets.py [repo_root]
"""
import os
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parents[1]
I, P = ROOT / "data" / "interim", ROOT / "data" / "processed"
MID = {"season1": (1, 15), "season2": (5, 15), "season3": (8, 25), "season4": (11, 10)}


NH = int(os.environ.get("HARMONICS", "2"))  # 1 = annual only; 2 = annual + semi-annual (asymmetric cycle)


def basis(t):
    t = np.atleast_1d(np.asarray(t, float))
    return np.column_stack([f(2 * np.pi * h * t) for h in range(1, NH + 1) for f in (np.cos, np.sin)])


def dec_year(ts):
    return ts.dt.year + (ts.dt.dayofyear - 1) / 365.25


def main():
    lv = pd.read_csv(I / "wells_levels_pilots.csv.gz", dtype={"station_id": str}, low_memory=False)
    lv = lv[lv.dtw_m.notna() & lv.year.notna()].copy()
    lv["year"] = lv.year.astype(int)
    d = pd.to_datetime(lv.date, errors="coerce")
    has_s = lv.season.isin(MID)
    lv = lv[has_s | d.notna()].copy()
    d, has_s = d[lv.index], has_s[lv.index]
    mid = pd.to_datetime(dict(year=lv.year, month=lv.season.map(lambda s: MID.get(s, (6, 1))[0]),
                              day=lv.season.map(lambda s: MID.get(s, (6, 1))[1])))
    ok = d.notna() & (~has_s | ((d - mid).abs() < pd.Timedelta(days=75)))
    lv["t"] = dec_year(d.where(ok, mid))
    lv["season"] = lv.season.where(has_s, "dated")
    # dry-well readings: deeper than the well (+2 m, as in 49), or a value repeated 3+ times at the well's maximum
    mp = pd.read_csv(I / "wells_mws_pilots.csv", dtype={"station_id": str})
    if "well_depth_m" in mp.columns:
        lv = lv.merge(mp[["source", "station_id", "well_depth_m"]].drop_duplicates(["source", "station_id"]),
                      on=["source", "station_id"], how="left")
        lv = lv[~(lv.well_depth_m.notna() & (lv.dtw_m > lv.well_depth_m + 2))]
    mx = lv.groupby(["source", "station_id"]).dtw_m.transform("max")
    rep = lv.groupby(["source", "station_id", "dtw_m"]).dtw_m.transform("size")
    lv = lv[~((lv.dtw_m == mx) & (rep >= 3))]
    lv["wy"] = np.where(lv.t % 1 >= 151 / 365.25, np.floor(lv.t), np.floor(lv.t) - 1).astype(int)
    # same QA as 49 for spikes and dry readings is applied there to the targets; here: drop |depth| > 200 m
    lv = lv[(lv.dtw_m >= -5) & (lv.dtw_m < 200)]
    lv = lv.groupby(["source", "station_id", "year", "season"]).agg(dtw_m=("dtw_m", "median"), t=("t", "mean"),
                                                                     wy=("wy", "first")).reset_index()
    wells, wyrs, targ = [], [], []
    for (src, sid), w in lv.groupby(["source", "station_id"]):
        if w.wy.nunique() < 3 or len(w) < 8:
            continue
        def phase_fit(w):
            # years with 2+ readings carry the cycle; one-reading years only set their own level
            m2 = w.groupby("wy").wy.transform("size") >= 2
            v = w[m2]
            if v.wy.nunique() < 2 or len(v) < 5:
                return None
            Y = pd.get_dummies(v.wy).values.astype(float)
            X = np.column_stack([Y, basis(v.t.values)])
            if np.linalg.cond(X) > 1e6:
                return None
            b = np.linalg.lstsq(X, v.dtw_m.values, rcond=None)[0]
            return v, X, b
        fit = phase_fit(w)
        if fit is None:
            continue
        v, X, b = fit
        e = v.dtw_m.values - X @ b
        mad = np.median(np.abs(e - np.median(e))) * 1.4826
        bad = set(v.index[np.abs(e) > max(5.0, 4 * mad)])
        if bad:
            w = w.drop(index=list(bad))
            fit = phase_fit(w)
            if fit is None or w.wy.nunique() < 3:
                continue
            v, X, b = fit
        y = v.dtw_m.values
        bh = b[-2 * NH:]
        grid = np.linspace(0, 1, 366)[:-1]
        cyc = basis(grid) @ bh
        half = 0.5 * (cyc.max() - cyc.min())
        if half <= 0.05:
            continue
        phi = float(grid[cyc.argmax()])  # time of year of the deepest level
        shape = lambda tt, bh=bh, half=half: (basis(np.asarray(tt, float)) @ bh) / half  # unit half-swing
        lo, hi = np.percentile(w.dtw_m, [5, 95])
        aw = float(min(half, 0.5 * (hi - lo) + 0.5))
        resid = y - X @ b
        wells.append((src, sid, phi, aw, len(w), w.wy.nunique(), float(np.sqrt(np.mean(resid ** 2)))))
        LA = {}
        for wy, g in w.groupby("wy"):
            u = shape(g.t.values)
            if len(g) >= 2:
                A_ = np.column_stack([np.ones(len(g)), u])
                # ridge on A towards aw with the weight of one reading
                M = A_.T @ A_ + np.diag([0.0, 1.0])
                v = A_.T @ g.dtw_m.values + np.array([0.0, aw])
                L, A = np.linalg.solve(M, v)
            else:
                A = aw
                L = g.dtw_m.values[0] - A * u[0]
            rms = float(np.sqrt(np.mean((g.dtw_m.values - (L + A * u)) ** 2)))
            LA[wy] = (L, A)
            wyrs.append((src, sid, wy, L, A, len(g), rms))
        for cy in range(int(w.year.min()), int(w.year.max()) + 1):
            for season, (mo, dd) in [("season2", (5, 15)), ("season4", (11, 10))]:
                tt = cy + (pd.Timestamp(year=cy, month=mo, day=dd).dayofyear - 1) / 365.25
                wy = cy - 1 if season == "season2" else cy
                if wy in LA:
                    L, A = LA[wy]
                    targ.append((src, sid, cy, season, L + A * float(shape(np.array([tt]))[0])))
    W = pd.DataFrame(wells, columns=["source", "station_id", "phase_yr", "half_swing_m", "n", "n_years", "rms_m"])
    W.round(4).to_csv(P / "harmonic_wells.csv", index=False)
    WY = pd.DataFrame(wyrs, columns=["source", "station_id", "water_year", "level_m", "half_swing_m", "n", "rms_m"])
    WY.round(3).to_csv(P / "harmonic_well_years.csv", index=False)
    T = pd.DataFrame(targ, columns=["source", "station_id", "year", "season", "dtw_h"])
    T.round(3).to_csv(P / "harmonic_targets.csv", index=False)
    deepest = (W.phase_yr % 1 * 12)
    print(f"{len(W)} wells, {len(WY)} well-years; median half-swing {W.half_swing_m.median():.2f} m, "
          f"median misfit of the per-year fit {WY[WY.n >= 3].rms_m.median():.2f} m (3+ readings)")
    print(f"month of deepest level (phase), quartiles: {np.percentile(deepest, [25, 50, 75]).round(1)}")
    # how different are the smoothed targets from the raw May / Nov readings
    raw = lv[lv.season.isin(["season2", "season4"])].merge(T, on=["source", "station_id", "year", "season"])
    raw.to_csv(P / "harmonic_vs_raw.csv", index=False)
    print(f"smoothed vs raw May/Nov readings: median |difference| {np.median(np.abs(raw.dtw_h - raw.dtw_m)):.2f} m, "
          f"90th pct {np.percentile(np.abs(raw.dtw_h - raw.dtw_m), 90):.2f} m (n={len(raw)})")


if __name__ == "__main__":
    main()
