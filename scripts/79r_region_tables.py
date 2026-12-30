#!/usr/bin/env python
"""Region tables of a sub-basin for the community page: where each MWS is, its rock and usual rain, and the rain of
the sub-basin and of one example MWS by season, year and month (2026-12-29).

WHY: the page's tab "The area" draws the rain of the example micro-watershed year by year and two maps of rock and
rain (fig_region.py), and the drought card draws the replayed years (fig_u3_years.py). These read four small tables.
For the upper Krishna they were made by hand; for the upper Bhima the same recipe was run as inline code. This script
is that recipe (it reproduces every value of both sub-basins' files).

    python scripts/79r_region_tables.py <root> sub=BHU mws=18_68343 [out=data/processed]
Reads  data/interim/mws_centroids_pilots.csv (uid, lon, lat, area_ha), mws_fortnight_pilots.csv.gz (CoRE rain),
       imd_rain_<SUB>_mws_fortnight.csv.gz (79_imd_rain.py), mws_regions_pilots.csv (rock type)
Writes region_<sub>.csv, region_<sub>_rain.csv (CoRE rain) and region_<sub>_imd.csv, region_<sub>_rain_imd.csv (IMD).
Rules: season and water year (June to May) by the fortnight's start date; a season or year is written only if all its
fortnights are present (IMD); monthly rows, for the example MWS only, spread each fortnight's rain evenly over its days
and keep complete months; the area mean is weighted by MWS area (IMD: over the MWS with rain on the date; CoRE: over
the whole area, so an MWS without CoRE rain counts as zero, as in the upper Krishna file).
"""
import calendar
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(sys.argv[1])
ARGS = dict(a.split("=", 1) for a in sys.argv[2:] if "=" in a)
SUB, MWS = ARGS["sub"], ARGS["mws"]
OUT = ROOT / ARGS.get("out", "data/processed")
I = ROOT / "data" / "interim"
nan = np.nan


def seas(m):
    return np.select([m.between(6, 10), (m >= 11) | (m <= 2)], ["K", "R"], "Z")


def tables(imd):
    c = pd.read_csv(I / "mws_centroids_pilots.csv", dtype={"uid": str}).drop_duplicates("uid")
    f = pd.read_csv(I / "mws_fortnight_pilots.csv.gz", dtype={"uid": str},
                    usecols=["uid", "date", "precip_mm"]).drop_duplicates(["uid", "date"])
    f = f[f.uid.isin(c.uid)].rename(columns={"precip_mm": "rain"})
    cd = pd.DataFrame({"d": pd.to_datetime(f.date.astype(str).str[:10].unique())}).sort_values("d")
    end = dict(zip(cd.d, cd.d.shift(-1).fillna(cd.d + pd.Timedelta(days=14))))
    if imd:
        # rain_file=<path>: another reading of the IMD grid (nearest point), under the same output names
        f = pd.read_csv(ROOT / ARGS["rain_file"] if "rain_file" in ARGS else I / f"imd_rain_{SUB}_mws_fortnight.csv.gz", dtype={"uid": str}).rename(columns={"imd_mm": "rain"})
    f["d"] = pd.to_datetime(f.date.astype(str).str[:10])
    mm = f.d.dt.month
    f["wy"] = np.where(mm >= 6, f.d.dt.year, f.d.dt.year - 1)
    f["s"] = seas(mm)
    cd["have"] = cd.d.isin(f.d.unique()) if imd else True
    cd["wy"] = np.where(cd.d.dt.month >= 6, cd.d.dt.year, cd.d.dt.year - 1)
    cd["s"] = seas(cd.d.dt.month)
    fs, fy = cd.groupby(["wy", "s"]).have.all(), cd.groupby("wy").have.all()
    f = f[f.wy.between(2017, 2025)]
    rows = []

    def add(scope, x):
        for (y, s), v in x.groupby(["wy", "s"]).rain.sum().items():
            if fs.get((y, s), True):
                rows.append((scope, "season", y, s, nan, nan, v))
        for y, v in x.groupby("wy").rain.sum().items():
            if fy.get(y, True):
                rows.append((scope, "year", y, "all", nan, nan, v))
    W = c.set_index("uid").area_ha
    if imd:
        a = f.assign(w=f.uid.map(W)).dropna(subset=["rain"])
        a["rw"] = a.rain * a.w
        q = a.groupby(["d", "wy", "s"])[["rw", "w"]].sum().reset_index()
        q["rain"] = q.rw / q.w
    else:
        q = f.assign(rain=f.rain * f.uid.map(W) / W.sum())
    one = f[f.uid == MWS]
    add(SUB + "_area_mean", q)
    add(MWS, one)
    day = []
    for x in one.itertuples():
        n = (end[x.d] - x.d).days
        day += [(x.d + pd.Timedelta(days=k), x.rain / n) for k in range(n)]
    dy = pd.DataFrame(day, columns=["t", "v"])
    for (y, m), v in dy.groupby([dy.t.dt.year.rename("y"), dy.t.dt.month.rename("m")]).v:
        if len(v) == calendar.monthrange(y, m)[1]:
            rows.append((MWS, "month", y if m >= 6 else y - 1, "K" if 6 <= m <= 10 else "R" if m >= 11 or m <= 2 else "Z",
                         y, m, v.sum()))
    rt = pd.DataFrame(rows, columns=["scope", "period", "water_year", "season", "calendar_year", "calendar_month",
                                     "rain_mm"]).round(1)
    y = f.groupby(["uid", "wy"]).rain.sum().unstack()
    t = pd.read_csv(I / "mws_regions_pilots.csv", dtype={"uid": str}).drop_duplicates("uid").set_index("uid").subtype
    g = c[["uid", "lon", "lat"]].assign(
        aquifer_type=c.uid.map(t),
        rain_mm_2017_24=c.uid.map(y[list(range(2017, 2025))].mean(axis=1)).round(1),
        rain_mm_2018_24=c.uid.map(y[list(range(2018, 2025))].mean(axis=1)).round(1))
    return g, rt


for imd in (False, True):
    s = "_imd" if imd else ""
    g, rt = tables(imd)
    g.to_csv(OUT / f"region_{SUB.lower()}{s}.csv", index=False)
    rt.to_csv(OUT / f"region_{SUB.lower()}_rain{s}.csv", index=False)
    print(f"region_{SUB.lower()}{s}.csv {g.shape}, region_{SUB.lower()}_rain{s}.csv {rt.shape}; yearly rain:")
    print(rt[rt.period == "year"].pivot(index="water_year", columns="scope", values="rain_mm").to_string(), flush=True)
