"""Paper figure: leave-one-tehsil-out performance by parameter region and store, from a model run.

Usage: python scripts/fig_perf_regions.py <run_dir>     (writes docs/figures/fig_perf_regions.png and
       data/processed/<run>_perf_by_region.csv, <run>_perf_by_aquifer.csv)
Panel (a): RMSE of predicted seasonal changes (May-Nov and Nov-May) per region and store, against the RMSE of
predicting no change. Panel (b): mean seasonal swing (dry-season fall minus monsoon rise), observed against predicted.
Region x store groups with fewer than 5 wells are left out of the figure (kept in the tables).
"""
import sys
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
# suffix=_kru (an argument) or FIG_SUFFIX is added to the figure file names, so a basin run does not overwrite the
# pilot figures
SUFFIX = next((a[7:] for a in sys.argv if a.startswith("suffix=")), __import__("os").environ.get("FIG_SUFFIX", ""))
sys.argv = [a for a in sys.argv if not a.startswith("suffix=")]
RUN = Path(sys.argv[1])
try:
    apply_figure_style(sizes=(9, 8, 7))  # noqa: F821
except NameError:
    plt.rcParams.update({"font.size": 8, "axes.spines.top": False, "axes.spines.right": False})
try:  # the regions the run was fitted with (30 Dec 2026)
    import json as _json
    _rf = _json.loads((RUN / "switches.json").read_text()).get("REGIONS_FILE") or "mws_regions_pilots.csv"
except Exception:  # noqa: BLE001
    _rf = "mws_regions_pilots.csv"
reg = pd.read_csv(ROOT / "data/interim" / _rf, dtype={"uid": str})[["uid", "region", "subtype"]]
sp = pd.read_csv(RUN / "data/processed/jointw_predictions_spatial.csv.gz", dtype={"uid": str, "station_id": str})
sp = sp.merge(reg, on="uid", how="left")
sp["store"] = np.where(sp.deep, "deep", "shallow")


def summ(g):
    e = g.pred - g.ddtw
    tr = g.groupby("tehsil").apply(lambda x: np.sqrt(np.mean((x.pred - x.ddtw) ** 2)), include_groups=False)
    ok = g.obs_anom.notna() & g.pred_anom.notna()
    # span 0 = May-Nov (monsoon), span 1 = Nov-May (dry season); depth change, positive = falling water table
    return pd.Series(dict(
        wells=g.well.nunique(), tehsils=g.tehsil.nunique(), changes=len(g),
        rmse=np.sqrt(np.mean(e ** 2)), rmse_zero=np.sqrt(np.mean(g.ddtw ** 2)), median_tehsil_rmse=tr.median(),
        r_change=np.corrcoef(g.pred, g.ddtw)[0, 1],
        anomaly_r=np.corrcoef(g.obs_anom[ok], g.pred_anom[ok])[0, 1] if ok.sum() > 10 else np.nan,
        swing_obs=g[g.span == 1].ddtw.mean() - g[g.span == 0].ddtw.mean(),
        swing_pred=g[g.span == 1].pred.mean() - g[g.span == 0].pred.mean()))


tag = RUN.name.lower()
out = ROOT / "data/processed"
for key, fn in [(["subtype", "store"], "aquifer"), (["region", "store"], "region")]:
    t = sp.groupby(key).apply(summ, include_groups=False)
    t["skill"] = 1 - t.rmse / t.rmse_zero
    t.round(3).to_csv(out / f"{tag}_perf_by_{fn}.csv")
    if fn == "region":
        T = t.reset_index()
print(T.round(2).to_string())
T = T[T.wells >= 5].copy()
NAMES = {"alluvium": "alluvium", "basalt": "basalt", "granite_gneiss": "granite-gneiss",
         "schist_quartzite": "schist-quartzite", "sedimentary": "sedimentary"}
T["label"] = [f"{NAMES[r.split('|')[0]]}, {r.split('|')[1].replace('P', '')} mm" for r in T.region]
order = sorted(T.label.unique(), key=lambda s: (list(NAMES.values()).index(s.split(',')[0]), s), reverse=True)
y = {l: i for i, l in enumerate(order)}
SWING_ONLY = "swing_only" in sys.argv  # basin runs: the error panel is in fig_basin_runs_regions
if SWING_ONLY:
    fig, a1 = plt.subplots(1, 1, figsize=(5.6, 4.2))
    ax = [None, a1]
else:
    fig, ax = plt.subplots(1, 2, figsize=(7.2, 4.2), sharey=True)
STY = {"shallow": dict(color="#2171b5", marker="o", dy=0.15), "deep": dict(color="#b2182b", marker="^", dy=-0.15)}
for st, s in STY.items():
    x = T[T.store == st]
    yy = np.array([y[l] for l in x.label]) + s["dy"]
    if not SWING_ONLY:
        ax[0].hlines(yy, x.rmse, x.rmse_zero, color=s["color"], lw=0.8, alpha=0.6)
        ax[0].scatter(x.rmse_zero, yy, facecolor="white", edgecolor=s["color"], marker=s["marker"], s=22, lw=1)
        ax[0].scatter(x.rmse, yy, color=s["color"], marker=s["marker"], s=22, label=f"{st} store, model")
    ax[1].hlines(yy, x.swing_pred, x.swing_obs, color=s["color"], lw=0.8, alpha=0.6)
    ax[1].scatter(x.swing_obs, yy, facecolor="white", edgecolor=s["color"], marker=s["marker"], s=22, lw=1)
    ax[1].scatter(x.swing_pred, yy, color=s["color"], marker=s["marker"], s=22, label=f"{st} store, model")
if SWING_ONLY:
    ax[1].set_yticks(range(len(order)), order)
else:
    ax[0].set_yticks(range(len(order)), order)
    ax[0].set_xlabel("RMSE of seasonal change (m)")
    ax[0].set_title("Error: model (filled), no change (open)", loc="left", fontsize=8)
ax[1].set_xlabel("Mean seasonal swing (m)")
ax[1].set_title("Swing: model (filled), wells (open)", loc="left", fontsize=8)
ax[1].axvline(0, color="#6B6B6B", lw=0.6)
h, l = ax[1 if SWING_ONLY else 0].get_legend_handles_labels()
for a, l in zip([x for x in ax if x is not None], "b" if SWING_ONLY else "ab"):
    if SWING_ONLY:
        break
    try:
        panel_letter(a, l)  # noqa: F821
    except NameError:
        a.text(-0.02, 1.05, l, transform=a.transAxes, fontweight="bold", ha="right")
fig.tight_layout(rect=(0, 0.06, 1, 1))
fig.legend(h, ["shallow store (dug wells)", "deep store (bore, tube wells)"], loc="lower center", ncol=2, frameon=False, fontsize=7)
# Shows: Per region (aquifer type x rainfall band) and store, (a) leave-one-tehsil-out RMSE of seasonal water-level change against predicting no change, (b) mean seasonal swing predicted vs observed; groups with 5+ wells.
# Methods:
# 1. Seasonal depth changes (May-Nov, Nov-May) at campaign wells 2017-24, predicted by the joint fit with each well's tehsil left out.
# 2. RMSE over all changes in the group; "no change" = RMSE of the observed changes themselves.
# 3. Swing = mean Nov-May change minus mean May-Nov change (positive: deeper in May than in November).
fig.savefig(ROOT / f"docs/figures/fig_perf_regions{SUFFIX}.png", dpi=300)
