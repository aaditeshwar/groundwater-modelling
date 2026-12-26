"""Reservoir levels from SWOT, and a rough May-to-May volume change (methodology 12.9, issue 1).

Why: the GRACE target is the April-May to April-May change of all water stored; if the big reservoirs changed much
between one May and the next, that part is not groundwater. SWOT heights of the SWORD reaches flagged as reservoirs
(last digit of the reach id = 3), fetched by 77e, give the levels from August 2023.

    python scripts/fig_swot_reservoirs.py [repo_root] [--sub KRU] [--area-km2 54533]
Input : data/raw/swot/sword_reaches_<sub>.csv, data/raw/swot/<sub>_hydrocron/<reach>.csv (77e)
Output: docs/figures/fig_swot_reservoirs_<sub>.png, data/processed/swot_reservoir_reaches_<sub>.csv, printed volumes
Volume = level change x (SWORD width x reach length): a rough figure, since the water area changes with the level.
"""
import argparse
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.dates as mdates  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

PICK = [("45366900123", "Koyna"), ("45366700603", "Warna"), ("45366701463", "Dudhganga"),
        ("45366600633", "Hidkal (Ghataprabha)"), ("45366500053", "Almatti (Krishna)"), ("45366400443", "Malaprabha")]


def load(f):
    d = pd.read_csv(f)
    d["wse"] = pd.to_numeric(d.wse, errors="coerce")
    d["t"] = pd.to_datetime(d.time_str, errors="coerce", utc=True, format="ISO8601").dt.tz_localize(None)
    d = d[d.t.notna() & (d.wse > -1e11)].sort_values("t")
    res = d.wse - d.wse.rolling(5, center=True, min_periods=2).median()  # outliers: 5 scaled MADs from a running median
    return d[np.abs(res) < 5 * (1.4826 * np.nanmedian(np.abs(res)) + 0.05)]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("root", nargs="?", default=str(Path(__file__).resolve().parents[1]))
    ap.add_argument("--sub", default="KRU")
    ap.add_argument("--area-km2", type=float, default=54533.0)
    a = ap.parse_args()
    root = Path(a.root)
    B = root / "data/raw/swot"
    sw = pd.read_csv(B / f"sword_reaches_{a.sub}.csv", dtype={"reach_id": str}).set_index("reach_id")
    S, rows = {}, []
    for rid in sw.index[sw.index.str[-1] == "3"]:
        f = B / f"{a.sub}_hydrocron/{rid}.csv"
        if not f.exists() or f.stat().st_size == 0:
            continue
        d = S[rid] = load(f)
        am, oc = d[d.t.dt.month.isin([4, 5])], d[d.t.dt.month.isin([9, 10])]
        lv = am.groupby(am.t.dt.year).wse.mean()
        rows.append(dict(reach=rid, river=sw.river_name[rid], area_km2=sw.reach_len[rid] * sw.width[rid] / 1e6,
                         full=oc.wse.mean(), **{f"am{y}": lv.get(y, np.nan) for y in sorted(lv.index)}))
    T = pd.DataFrame(rows)
    T.round(3).to_csv(root / f"data/processed/swot_reservoir_reaches_{a.sub}.csv", index=False)
    mm = lambda bcm: bcm * 1e9 / (a.area_km2 * 1e6) * 1000  # noqa: E731
    print(f"{len(T)} reservoir reaches, {T.area_km2.sum():.0f} km2")
    ys = sorted(int(c[2:]) for c in T if c.startswith("am"))
    for y0, y1 in zip(ys[:-1], ys[1:]):
        dh = T[f"am{y1}"] - T[f"am{y0}"]
        dv = (dh * T.area_km2).sum() / 1000
        print(f"April-May {y0} to {y1}: median level change {dh.median():+.2f} m; volume {dv:+.2f} BCM = {mm(dv):+.1f} mm")
    fall = T.full - T[[f"am{y}" for y in ys]].mean(axis=1)
    dv = (fall * T.area_km2).sum() / 1000
    print(f"within a year (Sep-Oct to April-May): median fall {fall.median():.1f} m; volume {dv:.2f} BCM = {mm(dv):.0f} mm")
    plt.rcParams.update({"font.size": 8, "axes.spines.top": False, "axes.spines.right": False})
    fig, axs = plt.subplots(2, 3, figsize=(7.2, 4.0), sharex=True, layout="constrained")
    for ax, (rid, nm) in zip(axs.flat, PICK):
        if rid not in S:
            ax.set_visible(False)
            continue
        d = S[rid]
        for y in sorted(d.t.dt.year.unique()):
            ax.axvspan(pd.Timestamp(y, 4, 1), pd.Timestamp(y, 6, 1), color="#f0e0c0", lw=0, zorder=0)
        ax.plot(d.t, d.wse, "-", lw=0.6, color="#9ecae1")
        ax.plot(d.t, d.wse, "o", ms=2, color="#2171b5")
        ax.set_title(nm, loc="left", fontsize=9)
        ax.set_xlim(d.t.min() - pd.Timedelta(days=30), d.t.max() + pd.Timedelta(days=30))
        ax.xaxis.set_major_locator(mdates.YearLocator())
        ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y"))
    for ax in axs[:, 0]:
        ax.set_ylabel("water level (m)")
    fig.savefig(root / f"docs/figures/fig_swot_reservoirs_{a.sub.lower()}.png", dpi=400)


if __name__ == "__main__":
    main()
