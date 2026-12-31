#!/usr/bin/env python
"""Borewell ceiling: how well does one deep station's seasonal change predict its neighbour's? (2026-12-31)

WHY: every fit gets the size of the seasonal change at unseen borewell stations badly (a fifth to a half of the
observed swing) and cannot rank stations (r near 0). Before changing the model, find out how much of a station's
change is shared with stations nearby at all. If two stations 5 km apart barely agree, no model that gives one value
per micro-watershed can rank them, and the fair target is the average over a block or district; if they agree well,
the model is missing something it could capture.

Usage: python scripts/54c_borewell_ceiling.py [out=data/processed/borewell_ceiling.csv] [block=<mws table with block>]

Reads   data/interim/wells_tele_deep_pilots.csv.gz   (09m: station_id, uid, lat, lon, year, season2 = May,
        season4 = November, dtw_m, well_depth_m), with the same screens as 54b (stations that are also in the manual
        record are left out; readings deeper than the well are dropped)
Writes  the table printed: for each span (May-November, November-May) and distance bin, the number of station pairs
        and pair-years, the correlation of the two stations' changes pooled over pairs and years, the RMSE of their
        difference, that RMSE / sqrt(2) (the error of one station against the shared signal, if the two errors are
        independent), the RMSE one would get by assuming no change, and the same after taking out each year's median
        change (so that a wet or dry year common to the whole sub-basin does not count as agreement).
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
ARGS = dict(a.split("=", 1) for a in sys.argv[1:] if "=" in a)
I = ROOT / "data" / "interim"
OUT = Path(ARGS.get("out", ROOT / "data" / "processed" / "borewell_ceiling.csv"))
BINS = [(0, 0.001, "same place"), (0.001, 5, "0-5 km"), (5, 10, "5-10 km"), (10, 20, "10-20 km"), (20, 50, "20-50 km")]


def km(lat1, lon1, lat2, lon2):
    p = np.pi / 180
    a = np.sin((lat2 - lat1) * p / 2) ** 2 + np.cos(lat1 * p) * np.cos(lat2 * p) * np.sin((lon2 - lon1) * p / 2) ** 2
    return 6371.0 * 2 * np.arcsin(np.sqrt(a))


def main():
    t = pd.read_csv(I / "wells_tele_deep_pilots.csv.gz", dtype={"station_id": str, "uid": str})
    man = pd.read_csv(I / "wells_mws_pilots.csv", dtype=str)
    have = set(man.station_id) | set(man.station_id.str.replace(r"^(W|KAGW)", "", regex=True))
    twin = t.station_id.isin(have) | t.station_id.str.replace(r"^KAGW", "", regex=True).isin(have)
    t = t[~twin]
    t = t[~(t.well_depth_m.notna() & (t.dtw_m > t.well_depth_m + 2))]
    st = t.drop_duplicates("station_id").set_index("station_id")[["lat", "lon", "uid"]]
    p = t.pivot_table(index=["station_id", "year"], columns="season", values="dtw_m")
    may = p["season2"] if "season2" in p else pd.Series(dtype=float)
    nov = p["season4"] if "season4" in p else pd.Series(dtype=float)
    ch = {"May-November": (nov - may).dropna()}
    nxt = may.copy()
    nxt.index = pd.MultiIndex.from_arrays([nxt.index.get_level_values(0), nxt.index.get_level_values(1) - 1],
                                          names=["station_id", "year"])
    ch["November-May"] = (nxt - nov).dropna()
    rows = []
    for span, c in ch.items():
        w = c.unstack("year")  # station x year
        w0 = w - w.median(axis=0)  # the year's median change over all stations taken out
        ids = [s for s in w.index if s in st.index and np.isfinite(st.lat[s]) and np.isfinite(st.lon[s])]
        la, lo = st.lat[ids].values.astype(float), st.lon[ids].values.astype(float)
        d = km(la[:, None], lo[:, None], la[None, :], lo[None, :])
        iu, ju = np.triu_indices(len(ids), 1)
        v, v0 = w.loc[ids].values, w0.loc[ids].values
        print(f"{span}: {len(ids)} stations, {int(np.isfinite(v).sum())} changes, years {list(w.columns)}; "
              f"median |change| {np.nanmedian(np.abs(v)):.2f} m; RMS change {np.sqrt(np.nanmean(v ** 2)):.2f} m")
        for lo_, hi_, name in BINS:
            sel = (d[iu, ju] >= lo_) & (d[iu, ju] < hi_)
            a, b = v[iu[sel]], v[ju[sel]]
            a0, b0 = v0[iu[sel]], v0[ju[sel]]
            ok = np.isfinite(a) & np.isfinite(b)
            if ok.sum() < 5:
                rows.append(dict(span=span, distance=name, pairs=int(sel.sum()), pair_years=int(ok.sum())))
                continue
            x, y, x0, y0 = a[ok], b[ok], a0[ok], b0[ok]
            rows.append(dict(span=span, distance=name, pairs=int((ok.sum(axis=1) > 0).sum()), pair_years=int(ok.sum()),
                             r=np.corrcoef(x, y)[0, 1], rmse_pair=np.sqrt(np.mean((x - y) ** 2)),
                             rmse_one=np.sqrt(np.mean((x - y) ** 2) / 2),
                             rmse_no_change=np.sqrt(np.mean(np.r_[x, y] ** 2)),
                             r_year_out=np.corrcoef(x0, y0)[0, 1],
                             rmse_one_year_out=np.sqrt(np.mean((x0 - y0) ** 2) / 2),
                             rmse_no_change_year_out=np.sqrt(np.mean(np.r_[x0, y0] ** 2))))
        # the same within a micro-watershed: the model gives all stations of one MWS the same change
        g = c.reset_index(name="chg").join(st.uid, on="station_id")
        n_mws = g.groupby(["uid", "year"]).chg.agg(["count", "std"])
        n_mws = n_mws[n_mws["count"] >= 2]
        if len(n_mws):
            rows.append(dict(span=span, distance="same MWS (SD within MWS-year)", pairs=int(len(n_mws)),
                             pair_years=int(n_mws["count"].sum()), rmse_one=float(np.sqrt((n_mws["std"] ** 2).mean()))))
    out = pd.DataFrame(rows).round(3)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    out.to_csv(OUT, index=False)
    print(out.to_string(index=False))
    print(OUT)


if __name__ == "__main__":
    main()
