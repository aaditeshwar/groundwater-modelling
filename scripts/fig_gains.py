"""Figure: incremental gains across model runs (the ladder from the earlier default to the current closed balance).

Reads data/processed/usecase_eval_ladder.csv (66, EVAL_OUT) and writes docs/figures/fig_gains.png and a wide table
data/processed/usecase_gains_table.csv. Each panel is one measure, runs in the order they were built.
"""
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
try:
    apply_figure_style(sizes=(9, 8, 7))  # noqa: F821
except NameError:
    plt.rcParams.update({"font.size": 9, "axes.spines.top": False, "axes.spines.right": False})

T = pd.read_csv(ROOT / "data/processed/usecase_eval_ladder.csv")
ORDER = ["V1", "DR_thick", "WF_cgwb", "COMB", "CLOSED", "CLOSED2", "CLOSED3", "CLOSED4"]
LAB = {"V1": "start", "DR_thick": "+ shallow/deep\nby thickness", "WF_cgwb": "+ CGWB\npumping prior",
       "COMB": "+ cane\n(wells-first)", "CLOSED": "+ closed\nbalance", "CLOSED2": "+ homes, deep\ntrend",
       "CLOSED3": "+ Sy from\nCGWB norms", "CLOSED4": "+ recession,\nsemi-confined"}
runs = [r for r in ORDER if r in T.run.unique()]
W = T.pivot_table(index=["use", "measure"], columns="run", values="value", sort=False)[runs]
W.round(3).to_csv(ROOT / "data/processed/usecase_gains_table.csv")

PANELS = [("U1", "process RMSE, all wells", "U1: process model, all wells\nRMSE (m), tehsil left out", False),
          ("U1", "process median tehsil RMSE, all wells", "U1: process model\nmedian tehsil RMSE (m)", False),
          ("U1", "hybrid RMSE, unmonitored", "U1: hybrid, unmonitored MWS\nRMSE (m)", False),
          ("U1.1", "closure |residual| median mm, Nov-May", "U1.1: storage change vs wells,\nNov-May, median |residual| (mm)", False),
          ("U3", "dry-season anomaly r, tehsil-year", "U3: dry-season anomaly\ncorrelation", True),
          ("U3", "deep-store trend, median model minus wells (m/yr)", "U3: deep-store trend bias\n(m/yr, 0 is best)", None)]
fig, axs = plt.subplots(3, 2, figsize=(7.2, 7.6), sharex=True)
x = np.arange(len(runs))
for ax, (u, m, title, higher) in zip(axs.flat, PANELS):
    v = W.loc[(u, m)].values.astype(float)
    best = np.nanargmin(np.abs(v)) if higher is None else (np.nanargmax(v) if higher else np.nanargmin(v))
    ax.plot(x, v, "-o", color="#6baed6", ms=4, lw=1)
    ax.plot([x[best]], [v[best]], "o", color="#08519c", ms=7, zorder=5)
    for xi, vi in zip(x, v):
        ax.annotate(f"{vi:.2f}" if abs(vi) < 10 else f"{vi:.0f}", (xi, vi), xytext=(0, 5), textcoords="offset points",
                    ha="center", fontsize=7)
    if higher is None:
        ax.axhline(0, color="#6B6B6B", lw=0.6, ls=":")
    lo, hi = np.nanmin(v), np.nanmax(v)
    pad = 0.12 * (hi - lo + 1e-9)
    ax.set_ylim(lo - pad, hi + 2.2 * pad)
    ax.set_title(title, loc="left", fontsize=8)
for ax in axs[-1]:
    ax.set_xticks(x)
    ax.set_xticklabels([LAB[r] for r in runs], rotation=90, fontsize=7)
fig.tight_layout()
# Shows: Six evaluation measures across the model runs in the order they were built (start → wells-first → closed balance → CGWB norms → recession and semi-confined deep store); dark point = best.
# Methods:
# 1. Each run is the joint fit (53) with the switches listed in BALANCE_PROCESS_FLOW §F; scores from 66, each tehsil left out where fitted.
# 2. RMSE of seasonal well changes (m); closure = median |storage change from wells - modelled| (mm); anomaly r over tehsil-years; deep-trend bias = median over tehsils of model minus deep-well trend.
fig.savefig(ROOT / "docs/figures/fig_gains.png")
FIG_G = fig
