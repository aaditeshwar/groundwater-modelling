"""Paper figure for a basin (methodology §12.5): several runs side by side.

Usage: python scripts/fig_basin_runs.py <run_dir> [<run_dir> ...] [suffix=_kru]
       (writes docs/figures/fig_basin_runs_regions<suffix>.png (a), fig_basin_runs_baseflow<suffix>.png (b, c) and
       data/processed/basin_runs_by_region<suffix>.csv)

(a) Spatial (left-out) RMSE of seasonal well changes per region and store, one marker per run, against predicting no
    change (open circle). Region x store groups with fewer than 5 wells are left out of the panel (kept in the table).
(b) Dry-season baseflow (Nov-Feb and Mar-May summed, mm over the catchment) per gauge and water year: observed (black)
    and each run's final fit.
(c) Observed against modelled baseflow for every gauge-season, log(mm + 1), each run.
"""
import sys
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
SUFFIX = next((a[7:] for a in sys.argv if a.startswith("suffix=")), "")
RUNS = [Path(a) for a in sys.argv[1:] if not a.startswith("suffix=")]
if not RUNS:
    sys.exit(__doc__)
try:
    apply_figure_style(sizes=(9, 8, 7))  # noqa: F821
except NameError:
    plt.rcParams.update({"font.size": 8, "axes.spines.top": False, "axes.spines.right": False})
YEARS = list(range(2017, 2025))
NAMES = {"alluvium": "alluvium", "basalt": "basalt", "granite_gneiss": "granite-gneiss",
         "schist_quartzite": "schist-quartzite", "sedimentary": "sedimentary"}
COL = ["#6B6B6B", "#2171b5", "#b2182b", "#238b45", "#e08214", "#6a51a3"]
MRK = ["s", "o", "^", "D", "v", "P"]

reg = pd.read_csv(ROOT / "data/interim/mws_regions_pilots.csv", dtype={"uid": str})[["uid", "region"]]
rows, sfs = [], []
for run in RUNS:
    P = run / "data" / "processed"
    sp = pd.read_csv(P / "jointw_predictions_spatial.csv.gz", dtype={"uid": str, "station_id": str})
    sp = sp.merge(reg, on="uid", how="left")
    sp["store"] = np.where(sp.deep, "deep", "shallow")
    for (r, st), g in sp.groupby(["region", "store"]):
        rows.append(dict(run=run.name, region=r, store=st, wells=g.well.nunique(), changes=len(g),
                         rmse=np.sqrt(np.mean((g.pred - g.ddtw) ** 2)), rmse_zero=np.sqrt(np.mean(g.ddtw ** 2)),
                         r=np.corrcoef(g.pred, g.ddtw)[0, 1] if len(g) > 2 else np.nan))
    f = P / "jointw_streamflow.csv"
    if f.exists():
        s = pd.read_csv(f)
        fits = s.fit.unique()
        s = s[s.fit == next((x for x in fits if "final" in x), fits[-1])].copy()
        s["run"] = run.name
        sfs.append(s)
T = pd.DataFrame(rows)
T["skill"] = 1 - T.rmse / T.rmse_zero
T.round(3).to_csv(ROOT / f"data/processed/basin_runs_by_region{SUFFIX}.csv", index=False)
print(T.pivot_table(index=["region", "store"], columns="run", values="rmse").round(2).to_string())

fig = plt.figure(figsize=(7.2, 4.6))
ax = fig.add_subplot(111)
Tf = T[T.wells >= 5].copy()
Tf["label"] = [f"{NAMES[r.split('|')[0]]}, {r.split('|')[1].replace('P', '')} mm, {st}"
               for r, st in zip(Tf.region, Tf.store)]
order = sorted(Tf.label.unique(), key=lambda s: (list(NAMES.values()).index(s.split(',')[0]), s), reverse=True)
y = {l: i for i, l in enumerate(order)}
nr = len(RUNS)
for k, run in enumerate(RUNS):
    x = Tf[Tf.run == run.name]
    yy = np.array([y[l] for l in x.label]) + (k - (nr - 1) / 2) * 0.16
    ax.scatter(x.rmse, yy, color=COL[k % 6], marker=MRK[k % 6], s=18, label=run.name, zorder=3)
z = Tf.drop_duplicates("label")
ax.scatter(z.rmse_zero, [y[l] for l in z.label], facecolor="white", edgecolor="black", s=26, lw=0.8,
           label="no change", zorder=2)
for l in order:
    ax.axhline(y[l], color="#dddddd", lw=0.5, zorder=0)
ax.set_yticks(range(len(order)), order)
ax.set_xlabel("RMSE of seasonal change, districts left out (m)")
ax.legend(loc="lower center", bbox_to_anchor=(0.5, 1.0), frameon=False, ncols=nr + 1)
fig.savefig(ROOT / f"docs/figures/fig_basin_runs_regions{SUFFIX}.png", dpi=250, bbox_inches="tight")
print("written", f"docs/figures/fig_basin_runs_regions{SUFFIX}.png")
plt.close(fig)
fig = plt.figure(figsize=(7.2, 3.6))
gs = fig.add_gridspec(1, 2, width_ratios=[1.5, 1], wspace=0.32)

if sfs:
    S = pd.concat(sfs)
    S["year"] = [YEARS[int(i)] for i in S.yi]
    dry = S.groupby(["run", "gauge", "year"], as_index=False)[["obs_mm", "model_mm"]].sum()
    gauges = sorted(dry.gauge.unique())
    gpath = ROOT / "data/interim/basin_04_gauges_mws.csv"
    gname = {}
    if gpath.exists():
        gm = pd.read_csv(gpath, dtype=str)
        ncol = next((c for c in gm.columns if c.lower() in ("stationname", "station", "name")), None)
        if ncol:
            gname = dict(zip(gm.stationCode, gm[ncol].str.replace(r"\s*\(.*\)", "", regex=True)))
    sub = gs[0, 0].subgridspec(2, int(np.ceil(len(gauges) / 2)), hspace=0.55, wspace=0.35)
    for j, gg in enumerate(gauges):
        a = fig.add_subplot(sub[j % 2, j // 2])
        ob = dry[(dry.gauge == gg) & (dry.run == RUNS[0].name)]
        a.plot(ob.year, ob.obs_mm + 1, "k.-", lw=0.8, ms=4)
        for k, run in enumerate(RUNS):
            m = dry[(dry.gauge == gg) & (dry.run == run.name)]
            a.plot(m.year, np.maximum(m.model_mm, 0) + 1, color=COL[k % 6], lw=0.9)
        a.set_yscale("log")
        a.yaxis.set_minor_formatter(plt.NullFormatter())
        a.yaxis.set_major_formatter(plt.FuncFormatter(lambda v, _: f"{v:g}"))
        a.set_title(gname.get(gg, gg), fontsize=7, loc="left")
        a.tick_params(labelsize=6)
        a.set_xticks([2018, 2022], ["2018", "2022"])
        if j == 0:
            a.text(-0.45, 1.25, "a", transform=a.transAxes, fontweight="bold", ha="right", fontsize=9)
    fig.text(0.0, 0.5, "dry-season baseflow + 1 (mm, log)", rotation=90, va="center", fontsize=7)
    a = fig.add_subplot(gs[0, 1])
    for k, run in enumerate(RUNS):
        x = S[S.run == run.name]
        a.scatter(np.log(x.obs_mm + 1), np.log(np.maximum(x.model_mm, 0) + 1), s=8, color=COL[k % 6],
                  marker=MRK[k % 6], alpha=0.7, label=run.name)
    lim = [0, max(a.get_xlim()[1], a.get_ylim()[1])]
    a.plot(lim, lim, color="#6B6B6B", lw=0.6)
    a.set_xlim(lim), a.set_ylim(lim)
    a.set_xlabel("observed, log(mm + 1)")
    a.set_ylabel("modelled, log(mm + 1)")
    a.set_title("baseflow per gauge-season", fontsize=7, loc="left")
    a.text(-0.2, 1.02, "b", transform=a.transAxes, fontweight="bold", ha="right")
    a.legend(frameon=False, fontsize=6)
fig.savefig(ROOT / f"docs/figures/fig_basin_runs_baseflow{SUFFIX}.png", dpi=250, bbox_inches="tight")
print("written", f"docs/figures/fig_basin_runs_baseflow{SUFFIX}.png")
