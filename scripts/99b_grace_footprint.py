"""Two checks on the GRACE storage target of a sub-basin (methodology 12.9, issue 1).

Why (26 Dec 2026): the fit matches GRACE's yearly storage change only with the deep store's storage at its upper
bound. Reservoirs are ruled out as the cause (77g: 0.7 mm a year). Two candidates remain.
 A. Footprint. GRACE's native resolution is a 3-degree mascon (about 100,000 km2 at this latitude); the sub-basin
    (54,533 km2 for KRU) is smaller than one. The value read at the basin's cells is the average over mascons that
    reach beyond it. This part lists the mascons under the basin, how much of the basin each holds, their yearly
    changes and the neighbours' changes: if neighbours differ much, the basin's own change is uncertain by that much.
    It also shows which months hold the yearly minimum, and the yearly change computed from other windows.
 B. Water balance. CoRE's rain minus runoff minus evapotranspiration, summed over the same April-May to April-May
    year and over the basin, is an estimate of the change of ALL stored water (soil, ground, surface) less what
    leaves as baseflow and plus imports. If it agrees with GRACE year by year, the storage changes are real and the
    question is which store holds them; if not, the target itself is in doubt.

    python scripts/99b_grace_footprint.py [repo_root] --grace PATH [--sub KRU]
Inputs : GRACE JPL mascon file (as 99); data/interim/mws_centroids_pilots.csv; data/interim/mws_fortnight_pilots.csv.gz
Output : data/processed/grace_footprint_<sub>.csv (mascon, share of basin, yearly change),
         data/processed/grace_balance_<sub>.csv (year, GRACE, P, runoff, ET, P-runoff-ET), printed tables
"""
import argparse
import functools
from pathlib import Path

import numpy as np
import pandas as pd

print = functools.partial(print, flush=True)


def yearly(ts, months=(4, 5)):
    """ts: monthly series indexed by (y, m), mm. Change from the mean of `months` in Y to the same in Y+1."""
    out = {}
    ys = sorted({y for y, _ in ts.index})
    for y in ys:
        a = [ts.get((y, m)) for m in months if (y, m) in ts.index]
        b = [ts.get((y + 1, m)) for m in months if (y + 1, m) in ts.index]
        if a and b:
            out[y] = float(np.mean(b) - np.mean(a))
    return pd.Series(out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("root", nargs="?", default=str(Path(__file__).resolve().parents[1]))
    ap.add_argument("--grace", required=True)
    ap.add_argument("--sub", default="KRU")
    a = ap.parse_args()
    import xarray as xr
    root = Path(a.root)
    I, P = root / "data/interim", root / "data/processed"
    c = pd.read_csv(I / "mws_centroids_pilots.csv", dtype={"uid": str}).drop_duplicates("uid")
    ds = xr.open_dataset(a.grace, decode_times=True)
    v = ds["lwe_thickness"]
    t = pd.to_datetime(ds["time"].values)
    lon0 = ds["lon"].values
    shift = lon0.max() > 180
    box = v.sel(lat=slice(c.lat.min() - 4.5, c.lat.max() + 4.5),
                lon=slice((c.lon.min() - 4.5) % 360 if shift else c.lon.min() - 4.5,
                          (c.lon.max() + 4.5) % 360 if shift else c.lon.max() + 4.5))
    la, lo = box["lat"].values, box["lon"].values
    arr = box.values * 10.0  # cm -> mm; (time, lat, lon)
    # cells of one mascon carry the same series: label them by the series itself
    flat = arr.reshape(arr.shape[0], -1)
    ok = np.isfinite(flat).all(axis=0)
    key = np.round(flat[[0, len(t) // 2, -1]], 3)
    _, lab = np.unique(key.T, axis=0, return_inverse=True)
    lab = lab.reshape(len(la), len(lo))
    print(f"GRACE file: {t.min().date()} to {t.max().date()}, {len(t)} months; variables: {list(ds.data_vars)}")
    # the basin's cells
    ci = np.abs(la[:, None] - c.lat.values[None, :]).argmin(axis=0)
    cj = np.abs(lo[:, None] - (c.lon.values % 360 if shift else c.lon.values)[None, :]).argmin(axis=0)
    w = c.area_ha.values / c.area_ha.sum()
    mlab = lab[ci, cj]
    share = pd.Series(w).groupby(mlab).sum().sort_values(ascending=False)

    def series(mask):
        s = pd.Series(np.nanmean(flat[:, mask.ravel() & ok], axis=1), index=t)
        s = s.groupby([s.index.year, s.index.month]).mean()
        s.index = pd.MultiIndex.from_tuples(s.index, names=["y", "m"])
        return s

    basin = pd.Series((arr[:, ci, cj] * w[None, :]).sum(axis=1), index=t)
    basin = basin.groupby([basin.index.year, basin.index.month]).mean()
    basin.index = pd.MultiIndex.from_tuples(basin.index, names=["y", "m"])
    rows = []
    for k, sh in share.items():
        m = lab == k
        ii, jj = np.where(m)
        yy = yearly(series(m))
        rows.append(dict(mascon=int(k), share_of_basin=round(float(sh), 3), lat=round(float(la[ii].mean()), 2),
                         lon=round(float(lo[jj].mean()), 2), cells=int(m.sum()),
                         **{f"d{y}": round(v_, 1) for y, v_ in yy.items() if 2018 <= y <= 2025}))
    under = {r["mascon"] for r in rows}
    # neighbours: every other mascon in the box
    for k in np.unique(lab):
        if int(k) in under:
            continue
        m = lab == k
        if not (m.ravel() & ok).any():
            continue
        ii, jj = np.where(m)
        yy = yearly(series(m))
        rows.append(dict(mascon=int(k), share_of_basin=0.0, lat=round(float(la[ii].mean()), 2),
                         lon=round(float(lo[jj].mean()), 2), cells=int(m.sum()),
                         **{f"d{y}": round(v_, 1) for y, v_ in yy.items() if 2018 <= y <= 2025}))
    F = pd.DataFrame(rows)
    F.to_csv(P / f"grace_footprint_{a.sub}.csv", index=False)
    pd.set_option("display.width", 250)
    yc = [c_ for c_ in F if c_.startswith("d2")]
    print(f"\nA. mascons under the basin (share of the basin's area) and their April-May to April-May change (mm):")
    print(F[F.share_of_basin > 0].to_string(index=False))
    nb = F[(F.share_of_basin == 0) & (F.cells >= 20)]
    print(f"\nneighbouring mascons in a box 4.5 degrees around ({len(nb)}):")
    print(nb.sort_values(["lat", "lon"], ascending=[False, True]).to_string(index=False))
    b_y = yearly(basin)
    print("\nbasin value (as 99) against the spread over all mascons in the box:")
    print(pd.DataFrame({"basin": b_y.reindex(range(2019, 2025)).round(1),
                        "mascons_min": F[yc].min().rename(lambda s_: int(s_[1:])).reindex(range(2019, 2025)),
                        "mascons_max": F[yc].max().rename(lambda s_: int(s_[1:])).reindex(range(2019, 2025)),
                        "sd_over_mascons": F[yc].std().rename(lambda s_: int(s_[1:])).reindex(range(2019, 2025)).round(1)
                        }).to_string())
    clim = basin.groupby(level="m").mean()
    print("\nmean by calendar month over the basin (mm; the lowest months are the dry state):")
    print((clim - clim.mean()).round(0).to_string())
    alt = pd.DataFrame({"apr_may": b_y, "may_jun": yearly(basin, (5, 6)), "may": yearly(basin, (5,)),
                        "mar_apr_may": yearly(basin, (3, 4, 5))}).reindex(range(2019, 2025)).round(1)
    print("\nyearly change with other windows (mm):")
    print(alt.to_string())
    print("mean:", alt.mean().round(1).to_dict())
    if "uncertainty" in ds:
        u = ds["uncertainty"].sel(lat=xr.DataArray(c.lat.values, dims="m"),
                                  lon=xr.DataArray(c.lon.values % 360 if shift else c.lon.values, dims="m"),
                                  method="nearest").values * 10
        print(f"\nJPL's stated uncertainty of a monthly value at the basin's cells: median {np.nanmedian(u):.0f} mm "
              f"(a yearly difference of two 2-month means: about {np.nanmedian(u):.0f} mm)")

    # B. water balance from CoRE
    f = pd.read_csv(I / "mws_fortnight_pilots.csv.gz", dtype={"uid": str},
                    usecols=["uid", "area_ha", "date", "et_mm", "runoff_mm", "precip_mm"], parse_dates=["date"])
    f = f[f.uid.isin(set(c.uid))].drop_duplicates(["uid", "date"])  # an MWS that straddles tehsils is listed under each of them (found 27 Dec 2026): one row per MWS and date
    wa = f.area_ha / c.area_ha.sum()
    f[["p", "ro", "et"]] = f[["precip_mm", "runoff_mm", "et_mm"]].multiply(wa, axis=0)
    # year Y: from 1 May Y to 30 April Y+1 (the middle of the April-May windows is about 1 May)
    f["wy"] = np.where(f.date.dt.month >= 5, f.date.dt.year, f.date.dt.year - 1)
    B = f.groupby("wy")[["p", "ro", "et"]].sum()
    n = f.groupby("wy").date.nunique()
    B = B[n >= n.max() - 1]
    B["p_ro_et"] = B.p - B.ro - B.et
    B["grace"] = b_y.reindex(B.index)
    g = I / f"grace_{a.sub}_yearly_nores.csv"
    if g.exists():
        B["grace_no_reservoirs"] = pd.read_csv(g).set_index("year").dtws_mm.reindex(B.index)
    B.round(1).to_csv(P / f"grace_balance_{a.sub}.csv")
    print("\nB. CoRE's water balance over the basin, May to April (mm), against GRACE:")
    print(B.round(0).to_string())
    k = B.dropna(subset=["grace"])
    if len(k) >= 4:
        r = np.corrcoef(k.p_ro_et, k.grace)[0, 1]
        sl = np.polyfit(k.p_ro_et - k.p_ro_et.mean(), k.grace - k.grace.mean(), 1)[0]
        print(f"years with both: {len(k)}; correlation of P-runoff-ET with GRACE {r:.2f}; GRACE changes by {sl:.2f} mm "
              f"per mm of P-runoff-ET; mean P-runoff-ET {k.p_ro_et.mean():.0f} mm, mean GRACE {k.grace.mean():.0f} mm "
              f"(the difference is what leaves as baseflow, less imports, plus errors)")


if __name__ == "__main__":
    main()
