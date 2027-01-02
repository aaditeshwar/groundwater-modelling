#!/usr/bin/env python
"""IMD gridded rain per micro-watershed (MWS), on the dates of CoRE's fortnightly series, and a comparison with it.

Why (2026-12-27): CoRE's fortnightly rain is JAXA's satellite product. In the Western Ghats of the upper Krishna it
gives about 1,000 mm a year where rain gauges record several thousand. IMD's daily 0.25 degree grid is built from rain
gauges. This script puts IMD's rain on the same MWS and dates, so that the two can be compared and, if decided, IMD's
rain used in place of CoRE's (runoff stays CoRE's, which was computed on JAXA rain).

Usage: python scripts/79_imd_rain.py <imd dir with ind<year>_rfp25.grd> [fortnight=data/interim/mws_fortnight_pilots.csv.gz]
                                     [mws=data/processed/region_kru.csv] [tag=KRU]
                                     [method=nearest] [mask=12.75:76.5,12.75:76.75] [dates=mws]
Method: each MWS takes IMD's rain at its centre by bilinear interpolation between the four surrounding grid points
  (missing points left out); daily values are summed over each CoRE fortnight (from its date to the day before the
  next date; the last one 14 days).
Outputs: data/interim/imd_rain_<tag>_mws_fortnight.csv.gz  uid, date, imd_mm  (same uid and date as CoRE's table)
         data/processed/imd_vs_core_rain_<tag>.csv          per MWS: mean yearly rain of both over the common water years
         and a printed table by water year and season of the area-weighted means.
"""
import calendar
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
ARGS = dict(a.split("=", 1) for a in sys.argv[2:] if "=" in a)
IMD = Path(sys.argv[1])
TAG = ARGS.get("tag", "KRU")
NLAT, NLON, LAT0, LON0, D = 129, 135, 6.5, 66.5, 0.25
# method=nearest (30 Dec 2026): next to the Western Ghats the bilinear weights carry one very wet grid point's rain up
# to 0.25 degrees east; the nearest point does not. mask=lat:lon,lat:lon names grid points treated as missing (two
# points near Mysuru are wetter than all their neighbours in every year). Use another tag so that files are kept apart.
METHOD = ARGS.get("method", "bilinear")
MASK = [(int(round((float(x.split(":")[0]) - LAT0) / D)), int(round((float(x.split(":")[1]) - LON0) / D)))
        for x in ARGS.get("mask", "").split(",") if x]


def main():
    g = pd.read_csv(ARGS.get("mws", ROOT / "data/processed/region_kru.csv"), dtype={"uid": str})
    f = pd.read_csv(ARGS.get("fortnight", ROOT / "data/interim/mws_fortnight_pilots.csv.gz"), dtype={"uid": str},
                    usecols=["uid", "date", "precip_mm"]).drop_duplicates(["uid", "date"])
    f = f[f.uid.isin(g.uid)]
    if ARGS.get("dates", "all") == "mws":
        # rows without CoRE rain are leftovers of a merge of two fetches (basin 03: 388 MWS carry 130 empty rows on the
        # usual dates beside their own): they are not fortnights of that MWS and would cut its real ones in two
        n0 = len(f); f = f[f.precip_mm.notna()]
        print(f"dates=mws: {n0 - len(f)} rows without CoRE rain left out", flush=True)
    f["date"] = pd.to_datetime(f.date)
    dates = np.sort(f.date.unique())
    ends = np.append(dates[1:], dates[-1] + np.timedelta64(14, "D"))
    fi, fj = (g.lat.values - LAT0) / D, (g.lon.values - LON0) / D
    i0, j0 = np.floor(fi).astype(int), np.floor(fj).astype(int)
    wi, wj = fi - i0, fj - j0
    days, vals = [], []
    for y in range(pd.Timestamp(dates[0]).year, pd.Timestamp(ends[-1]).year + 1):
        p = IMD / f"ind{y}_rfp25.grd"
        if not p.exists():
            print(f"{y}: no IMD file; fortnights of that year are left out", flush=True)
            continue
        n = 366 if calendar.isleap(y) else 365
        a = np.fromfile(p, dtype="<f4").reshape(n, NLAT, NLON)
        a = np.where(a < -100, np.nan, a)
        for mi, mj in MASK:  # grid points judged faulty: treated as missing
            a[:, mi, mj] = np.nan
        corners = [(0, 0, (1 - wi) * (1 - wj)), (1, 0, wi * (1 - wj)), (0, 1, (1 - wi) * wj), (1, 1, wi * wj)]
        if METHOD == "nearest":
            # the nearest grid point that has a value (the bilinear weight is largest at the nearest corner)
            W = np.array([w for _, _, w in corners])                       # 4 x MWS
            V = np.stack([a[:, i0 + di, j0 + dj] for di, dj, _ in corners])  # 4 x days x MWS
            order = np.argsort(-W, axis=0)
            res = np.full(V.shape[1:], np.nan)
            for k in range(4):
                vk = np.take_along_axis(V, order[k][None, None, :], axis=0)[0]
                res = np.where(np.isnan(res), vk, res)
            vals.append(res)
        else:
            num, den = np.zeros((n, len(g))), np.zeros((n, len(g)))
            for di, dj, w in corners:
                v = a[:, i0 + di, j0 + dj]
                ok = np.isfinite(v)
                num += np.where(ok, v, 0) * w
                den += ok * w
            vals.append(num / np.where(den > 0, den, np.nan))
        days.append(pd.date_range(f"{y}-01-01", periods=n))
    day, val = np.concatenate(days), np.vstack(vals)
    out = []
    if ARGS.get("dates", "all") == "mws":
        # dates=mws (2 Jan 2027): a fortnight runs to the next date OF THE SAME MWS. In basin 03, 512 MWS were fetched
        # on other dates than the rest; with one date list for all, most fortnights would be cut to 1-6 days.
        sig = f.sort_values("date").groupby("uid").date.agg(lambda q: tuple(q.values.astype("int64")))
        col = pd.Series(np.arange(len(g)), index=g.uid.values)
        for n_g, (key, uids) in enumerate(sig.groupby(sig).groups.items()):
            dts = np.array(key, dtype="datetime64[ns]")
            end = np.append(dts[1:], dts[-1] + np.timedelta64(14, "D"))
            cc = col[list(uids)].values
            for d0, d1 in zip(dts, end):
                m = (day >= d0) & (day < d1)
                if m.sum() == (d1 - d0) / np.timedelta64(1, "D"):
                    out.append(pd.DataFrame(dict(uid=g.uid.values[cc], date=d0, imd_mm=np.round(val[m][:, cc].sum(axis=0), 2))))
            print(f"date set {n_g + 1}: {len(cc)} MWS, {len(dts)} dates", flush=True)
    else:
        for d0, d1 in zip(dates, ends):
            m = (day >= d0) & (day < d1)
            if m.sum() == (d1 - d0) / np.timedelta64(1, "D"):
                out.append(pd.DataFrame(dict(uid=g.uid.values, date=d0, imd_mm=np.round(val[m].sum(axis=0), 2))))
    o = pd.concat(out)
    o.to_csv(ROOT / "data/interim" / f"imd_rain_{TAG}_mws_fortnight.csv.gz", index=False)
    x = f.merge(o, on=["uid", "date"])
    mth = x.date.dt.month
    x["season"] = np.select([mth.between(6, 10), (mth >= 11) | (mth <= 2)], ["K", "R"], "Z")
    x["wy"] = np.where(mth >= 6, x.date.dt.year, x.date.dt.year - 1)
    area = g.set_index("uid").area_ha if "area_ha" in g else pd.Series(1.0, index=g.uid)
    x["w"] = x.uid.map(area).fillna(1.0).values
    t = x.groupby(["wy", "season"]).apply(lambda q: pd.Series(dict(core=np.average(q.precip_mm, weights=q.w) * q.date.nunique(),
                                                                 imd=np.average(q.imd_mm, weights=q.w) * q.date.nunique())))
    print("mean over MWS, mm, by water year and season (core = CoRE's series, imd = IMD grid):")
    print(t.unstack().round(0).to_string())
    full = x.groupby("wy").date.nunique()
    full = full[full >= 25].index
    per = x[x.wy.isin(full)].groupby(["uid", "wy"])[["precip_mm", "imd_mm"]].sum().groupby("uid").mean().round(1)
    per = per.rename(columns={"precip_mm": "core_mm_yr", "imd_mm": "imd_mm_yr"}).join(g.set_index("uid")[[c for c in ("lon", "lat", "aquifer_type") if c in g.columns]])
    per.to_csv(ROOT / "data/processed" / f"imd_vs_core_rain_{TAG}.csv")
    r = per.imd_mm_yr / per.core_mm_yr
    print(f"complete water years {list(full)}; per MWS mean yearly rain: CoRE median {per.core_mm_yr.median():.0f} "
          f"(max {per.core_mm_yr.max():.0f}), IMD median {per.imd_mm_yr.median():.0f} (max {per.imd_mm_yr.max():.0f}); "
          f"ratio IMD/CoRE median {r.median():.2f}, 10th-90th percentile {r.quantile(0.1):.2f}-{r.quantile(0.9):.2f}; "
          f"MWS over 1,000 mm: CoRE {(per.core_mm_yr > 1000).sum()}, IMD {(per.imd_mm_yr > 1000).sum()}; over 2,000 mm: "
          f"IMD {(per.imd_mm_yr > 2000).sum()}; correlation of yearly MWS totals "
          f"{x.groupby(['uid', 'wy'])[['precip_mm', 'imd_mm']].sum().corr().iloc[0, 1]:.2f}")


if __name__ == "__main__":
    main()
