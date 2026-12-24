"""Paper figure (methodology §12.5): observed and modelled streamflow at the baseflow gauges, as time series.

Usage: python scripts/fig_streamflow.py <run_dir> [<run_dir> ...] [suffix=_kru] [basin=04]
       (writes docs/figures/fig_streamflow<suffix>.png)

For each gauge used as a baseflow target (at most 31% of its catchment above dams): observed daily discharge (grey),
its Lyne-Hollick baseflow daily (light blue), as fortnightly means (black) and as means over the model's seasons
(dashed black), in mm/day over the gauge's catchment; and each run's modelled drainage D of all
MWS upstream of the gauge (final fit, area-weighted), as a mean mm/day over each season (steps: Jun-Oct, Nov-Feb,
Mar-May). The model gives seasonal totals only, so it is compared with the observed baseflow's seasonal mean, not
with daily peaks. Log scale, values below 0.001 mm/day drawn at 0.001.
"""
import sys
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
ARGS = dict(a.split("=", 1) for a in sys.argv[1:] if "=" in a)
RUNS = [Path(a) for a in sys.argv[1:] if "=" not in a]
SUFFIX, BASIN = ARGS.get("suffix", ""), ARGS.get("basin", "04")
I = ROOT / "data" / "interim"
plt.rcParams.update({"font.size": 8, "axes.spines.top": False, "axes.spines.right": False})
FLOOR = 1e-3
SEAS = {"K": (6, 0, 153), "R": (11, 0, 120), "Z": (3, 1, 92)}  # start month, year offset, days
COL = ["#2171b5", "#b2182b", "#238b45", "#e08214"]

g = pd.read_csv(I / f"basin_{BASIN}_gauges_mws.csv", dtype={"uid": str})
g = g[(g.share_above_dams <= 0.31) & (g.flag == "ok")]
lk = pd.read_csv(I / f"basin_{BASIN}_mws_links_rw.csv", dtype=str).fillna("")
ups = lk[lk.downstream != ""].groupby("downstream").uid.apply(list).to_dict()
b = pd.read_csv(I / f"basin_{BASIN}_baseflow_daily.csv.gz", parse_dates=["date"])
qcol = next((c for c in ["q", "discharge", "Q", "flow", "q_m3s", "discharge_m3s", "value"] if c in b.columns), None)
print("baseflow file columns:", list(b.columns), "; discharge column:", qcol)
b = b[(b.date >= "2017-06-01") & (b.date <= "2025-05-31")]
ncol = next((c for c in g.columns if c.lower() in ("stationname", "station", "name")), "stationCode")
# the same screen as 53 (GAUGE_SCREEN): on/off monsoon flows mark a regulated gauge
REG = set()
if qcol:
    mon = b.date.dt.month.between(7, 9) & b[qcol].notna()
    for gname_, x in b[mon].groupby("gauge"):
        nz = x[qcol][x[qcol] > 0]
        if len(x) >= 30 and (x[qcol] == 0).mean() > 0.10 and len(nz) >= 10 and nz.quantile(0.05) > 0.1 * nz.median():
            REG.add(gname_)


def upset(u):
    out, st = {u}, [u]
    while st:
        for v in ups.get(st.pop(), []):
            if v not in out:
                out.add(v)
                st.append(v)
    return out


J = {}
for run in RUNS:
    t = pd.read_csv(run / "data/processed/jointw_pilots_mws.csv.gz", dtype={"uid": str},
                    usecols=lambda c: c in ("uid", "year", "season", "discharge"))
    J[run.name] = t
area = pd.read_csv(I / "mws_regions_pilots.csv", dtype={"uid": str})
acol = next((c for c in ["area_ha", "area_in_ha", "area"] if c in area.columns), None)

model_uids = set().union(*[set(t.uid) for t in J.values()])
gauges = [r for r in g.itertuples()
          if (b.gauge == r.stationCode).sum() >= 100 and len(upset(r.uid) & model_uids) >= 0.5 * len(upset(r.uid))]
nr = int(np.ceil(len(gauges) / 2))
fig, ax = plt.subplots(nr, 2, figsize=(7.2, 2.1 * nr), sharex=True)
ax = np.atleast_2d(ax)
for k, r in enumerate(gauges):
    a = ax[k // 2, k % 2]
    A = r.raster_catch_km2 if np.isfinite(r.raster_catch_km2) else r.drainage_km2
    bb = b[b.gauge == r.stationCode].sort_values("date")
    if qcol:
        a.plot(bb.date, np.maximum(bb[qcol] * 86.4 / A, FLOOR), color="#bbbbbb", lw=0.5, label="discharge")
    # observed baseflow as fortnightly means (1st-15th, 16th-end of each month), the time step of the CoRE inputs
    fn = bb.assign(f0=[pd.Timestamp(year=d.year, month=d.month, day=1 if d.day <= 15 else 16) for d in bb.date])
    fm = fn.groupby("f0").agg(bf=("bf_lh", "mean"), n=("bf_lh", "count"))
    fm = fm[fm.n >= 10]
    fx, fy = [], []
    for t0, v in fm.bf.items():
        t1 = t0 + pd.Timedelta(days=15) if t0.day == 1 else (t0 + pd.offsets.MonthBegin(1))
        fx += [t0, t1]
        fy += [max(v * 86.4 / A, FLOOR)] * 2
    a.plot(bb.date, np.maximum(bb.bf_lh * 86.4 / A, FLOOR), color="#7a9cc6", lw=0.4, alpha=0.8,
           label="baseflow, observed (daily)")
    a.plot(fx, fy, color="black", lw=0.8, label="baseflow, observed (fortnightly mean)")
    # observed baseflow averaged over the model's own seasons: the like-for-like comparison with the model steps
    sx, sy = [], []
    for wy in range(2017, 2025):
        for sname, (mo, off, days) in SEAS.items():
            t0 = pd.Timestamp(year=wy + off, month=mo, day=1)
            t1 = t0 + pd.Timedelta(days=days)
            x = bb[(bb.date >= t0) & (bb.date < t1)].bf_lh
            if x.notna().sum() >= 0.9 * days:
                sx += [t0, t1, t1]
                sy += [max(x.mean() * 86.4 / A, FLOOR)] * 2 + [np.nan]
    a.plot(sx, sy, color="black", lw=1.6, ls=(0, (2, 1)), label="baseflow, observed (seasonal mean)")
    U = upset(r.uid)
    for j, (name, t) in enumerate(J.items()):
        x = t[t.uid.isin(U)]
        if acol:
            w = x.uid.map(area.set_index("uid")[acol]).fillna(0)
        else:
            w = pd.Series(1.0, index=x.index)
        m = (x.discharge * w).groupby([x.year, x.season]).sum() / w.groupby([x.year, x.season]).sum()
        xs, ys = [], []
        for (y, s), v in m.items():
            mo, off, days = SEAS[s]
            t0 = pd.Timestamp(year=int(y) + off, month=mo, day=1)
            xs += [t0, t0 + pd.Timedelta(days=days)]
            ys += [max(v / days, FLOOR)] * 2
        order = np.argsort(np.array(xs, dtype="datetime64[ns]"), kind="stable")
        a.plot(np.array(xs)[order], np.array(ys)[order], color=COL[j % 4], lw=1.1, label=f"model, {name}")
    a.set_yscale("log")
    a.set_ylim(FLOOR * 0.8, None)
    lab = str(getattr(r, ncol)).split("(")[0].strip()
    tag = "; regulated, not fitted" if r.stationCode in REG else ""
    a.set_title(f"{lab} ({A:,.0f} km², {r.share_above_dams:.0%} above dams{tag})", loc="left", fontsize=8)
    if k % 2 == 0:
        a.set_ylabel("mm/day")
for k in range(len(gauges), nr * 2):
    ax[k // 2, k % 2].axis("off")
h, l = ax[0, 0].get_legend_handles_labels()
fig.legend(h, l, loc="lower center", ncols=3, frameon=False, bbox_to_anchor=(0.5, 0.0), fontsize=7)
fig.tight_layout(rect=(0, 0.07, 1, 1))
fig.savefig(ROOT / f"docs/figures/fig_streamflow{SUFFIX}.png", dpi=250)
print("written", f"docs/figures/fig_streamflow{SUFFIX}.png")
