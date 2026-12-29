#!/usr/bin/env python
"""The years replayed in the drought question (U3): which year's rain stands at each position of the replay.

Usage: python scripts/fig_u3_years.py rain=<region_rain.csv> mws=<uid> [before=2017,2018,2019,2020] [drought=2023]
                                      [after=2021,2022,2023,2024] [normal=2024] [out=<png>]
WHY: the drought picture counts years 1, 2, 3, ... of a replay, not calendar years. This strip shows, for one, two
and three drought years in a row, the monsoon rain that stands at each position and the real year it is taken from,
so that the level picture above it can be read: the same positions, the same order.
"""
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402

ARGS = dict(a.split("=", 1) for a in sys.argv[1:] if "=" in a)
yrs = lambda k, d: [int(v) for v in ARGS.get(k, d).split(",")]  # noqa: E731
BEFORE, AFTER = yrs("before", "2017,2018,2019,2020"), yrs("after", "2021,2022,2023,2024")
DRY, MWS = int(ARGS.get("drought", 2023)), ARGS["mws"]
OUT = Path(ARGS.get("out", Path(__file__).resolve().parents[1] / "docs" / "figures" / "fig_uc_u3_years.png"))
r = pd.read_csv(ARGS["rain"])
k = r[(r.scope == MWS) & (r.period == "season") & (r.season == "K")].set_index("water_year").rain_mm
avg = k[k.index > k.index.min()].loc[:2024].mean()
plt.rcParams.update({"font.size": 10, "axes.titlesize": 10, "xtick.labelsize": 9, "ytick.labelsize": 9,
                     "axes.spines.top": False, "axes.spines.right": False})
fig, axs = plt.subplots(3, 1, figsize=(8.4, 5.6), sharex=True, sharey=True)
for n, ax in zip((1, 2, 3), axs):
    seq = BEFORE + [DRY] * n + AFTER
    kind = ["b"] * len(BEFORE) + ["d"] * n + ["a"] * len(AFTER)
    x = range(1, len(seq) + 1)
    ax.bar(x, [k[y] for y in seq], 0.66, color=["#c0622b" if t == "d" else "#2171b5" for t in kind])
    ax.axhline(avg, color="#16242b", lw=0.8, ls="--")
    for xi, y in zip(x, seq):
        ax.text(xi, -0.06, str(y), transform=ax.get_xaxis_transform(), ha="center", va="top", fontsize=8.5,
                color="#c0622b" if (xi > len(BEFORE) and xi <= len(BEFORE) + n) else "#51626b")
    ax.set_title(f"{n} drought year{'s' if n > 1 else ''} in a row" + (f" (orange: the monsoon of {DRY}, put in again)" if n == 1 else ""),
                 loc="left")
    ax.set_ylabel("Monsoon rain, mm")
    ax.set_xlim(0.3, len(BEFORE) + 3 + len(AFTER) + 0.7)
    ax.tick_params(axis="x", length=0, labelbottom=False)
    for xi in x:
        ax.text(xi, -0.2, f"year {xi}", transform=ax.get_xaxis_transform(), ha="center", va="top", fontsize=8.5)
axs[0].text(len(BEFORE) + 3 + len(AFTER) + 0.6, avg, "average ", ha="right", va="bottom", fontsize=8.5)
fig.suptitle("The years replayed, in order: position in the replay, and the real year whose rain is used", x=0.01,
             ha="left", fontsize=11.5)
fig.tight_layout(h_pad=2.2)
fig.savefig(OUT, dpi=220, bbox_inches="tight")
print("monsoon rain used:", {y: round(k[y]) for y in sorted(set(BEFORE + AFTER + [DRY]))}, "average", round(avg), OUT)
