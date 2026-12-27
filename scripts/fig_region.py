#!/usr/bin/env python
"""The region behind the use-case cards: rain year by year with drought years marked, and two maps of the sub-basin.

Usage: python scripts/fig_region.py rain=<region_rain.csv> mws_table=<region.csv> mws=<uid> [lon= lat=] [outdir=docs/figures] [tag=kru]
  region_rain.csv  scope (the MWS uid or <SUB>_area_mean), period (season | year | month), water_year, season, rain_mm
  region.csv       uid, lon, lat, aquifer_type, rain_mm_2018_24 (one row per MWS)

WHY: every card speaks of good and poor monsoons and of rock types. One picture of the rain of each year, with the
drought years marked, and two small maps (rock type, usual rain) let all cards refer to the same facts.
A drought year here is a meteorological drought in the India Meteorological Department's sense: monsoon (June to
October) rain more than 25% below the average; the average is of the complete years on record (the series starts in
July 2017, so 2017 is drawn but not used).
Outputs: fig_region_rain_<tag>.png, fig_region_maps_<tag>.png
"""
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402
from matplotlib.patches import Patch  # noqa: E402

ARGS = dict(a.split("=", 1) for a in sys.argv[1:] if "=" in a)
OUT = Path(ARGS.get("outdir", Path(__file__).resolve().parents[1] / "docs" / "figures"))
TAG, MWS = ARGS.get("tag", "kru"), ARGS["mws"]
LAST = int(ARGS.get("last", 2024))
plt.rcParams.update({"font.size": 10, "axes.titlesize": 10, "legend.fontsize": 9, "xtick.labelsize": 9,
                     "ytick.labelsize": 9, "axes.spines.top": False, "axes.spines.right": False,
                     "legend.frameon": False})
r = pd.read_csv(ARGS["rain"])
s = r[(r.period == "season") & (r.water_year <= LAST)]
w = s[s.scope == MWS].pivot_table(index="water_year", columns="season", values="rain_mm").fillna(0)
b = s[s.scope != MWS].pivot_table(index="water_year", columns="season", values="rain_mm").fillna(0)
full = w.index[w.index > w.index.min()]  # the first year lacks June
avg, bavg = w.loc[full, "K"].mean(), b.loc[full, "K"].mean()
dry = [y for y in full if w.loc[y, "K"] < 0.75 * avg]
bdry = [y for y in full if b.loc[y, "K"] < 0.75 * bavg]
fig, ax = plt.subplots(figsize=(8.2, 3.6))
x = np.arange(len(w))
rest = w.get("R", 0) + w.get("Z", 0)
ax.bar(x, w.K, 0.62, color=["#c0622b" if y in dry else "#2171b5" for y in w.index], label="_")
ax.bar(x, rest, 0.62, bottom=w.K, color="#c9d6dd")
ax.bar(x[0], w.K.iloc[0] + rest.iloc[0], 0.62, fill=False, hatch="///", edgecolor="white", lw=0)
ax.axhline(avg, color="#16242b", lw=0.9, ls="--")
ax.axhline(0.75 * avg, color="#c0622b", lw=0.9, ls=":")
ax.text(len(w) - 0.42, avg, " average monsoon", va="center", fontsize=8.5)
ax.text(len(w) - 0.42, 0.75 * avg, " drought line", va="center", fontsize=8.5, color="#c0622b")
for xi, y in zip(x, w.index):
    ax.text(xi, w.K[y] + rest[y] + 12, f"{w.K[y] + rest[y]:.0f}", ha="center", fontsize=8.5, color="#51626b")
    if y in dry:
        ax.text(xi, w.K[y] / 2, "drought", ha="center", va="center", rotation=90, color="white", fontsize=9, fontweight="bold")
ax.set_xticks(x, [f"{y}–{str(y + 1)[2:]}" for y in w.index])
ax.set_xlim(-0.6, len(w) + 1.15)
ax.set_ylabel("Rain in the year, mm")
ax.set_title("Rain of each year (June to May) in this micro-watershed", loc="left")
ax.legend(handles=[Patch(color="#2171b5", label="Monsoon, June to October"), Patch(color="#c0622b", label="Monsoon of a drought year"),
                   Patch(color="#c9d6dd", label="Rest of the year")], loc="upper left", ncols=3, bbox_to_anchor=(0, -0.14))
fig.tight_layout()
fig.savefig(OUT / f"fig_region_rain_{TAG}.png", dpi=220, bbox_inches="tight")
print(f"MWS monsoon rain by year: {w.K.round(0).to_dict()}; average of complete years {avg:.0f} mm; drought years (below "
      f"{0.75 * avg:.0f}): {dry}; basin monsoon average {bavg:.0f}, basin drought years {bdry}; yearly totals "
      f"{(w.K + rest).round(0).to_dict()}")

g = pd.read_csv(ARGS["mws_table"], dtype={"uid": str})
me = g[g.uid == MWS].iloc[0]
kx = np.cos(np.radians(g.lat.mean()))
fig, (a1, a2) = plt.subplots(1, 2, figsize=(9.6, 3.9))
ROCK = [("basalt", "Basalt (lava rock)", "#7b6aa8"), ("granite_gneiss", "Granite and gneiss", "#d98f5c"),
        ("schist_quartzite", "Schist and quartzite", "#5a9e8f"), ("sedimentary", "Sandstone, limestone, shale", "#d6c15a"),
        ("alluvium", "River sand and silt", "#6fa8dc")]
for k, lab, c in ROCK:
    q = g[g.aquifer_type == k]
    if len(q):
        a1.scatter(q.lon, q.lat, s=2.2, color=c, linewidths=0)
a1.legend(handles=[Line2D([], [], marker="o", ls="", color=c, label=f"{lab}") for k, lab, c in ROCK
                   if (g.aquifer_type == k).sum() > 10], loc="lower left", bbox_to_anchor=(0, -0.3), ncols=2, handletextpad=0.2)
a1.set_title("The rock that holds the groundwater", loc="left")
col = "rain_mm_2018_24"
BINS = [(0, 650, "under 650 mm", "#f1e3b1"), (650, 750, "650 to 750 mm", "#b9d7a8"), (750, 1000, "750 to 1,000 mm", "#5aa7b5"),
        (1000, 1e5, "over 1,000 mm", "#1f4f8f")]
for lo, hi, lab, c in BINS:
    q = g[(g[col] >= lo) & (g[col] < hi)]
    a2.scatter(q.lon, q.lat, s=2.2, color=c, linewidths=0)
a2.legend(handles=[Line2D([], [], marker="o", ls="", color=c, label=lab) for lo, hi, lab, c in BINS], loc="lower left",
          bbox_to_anchor=(0, -0.3), ncols=2, handletextpad=0.2)
a2.set_title("Rain in a usual year", loc="left")
for a in (a1, a2):
    a.plot(me.lon, me.lat, "o", ms=9, mfc="none", mec="#d9480f", mew=1.8)
    a.set_aspect(1 / kx)
    a.axis("off")
fig.tight_layout()
fig.savefig(OUT / f"fig_region_maps_{TAG}.png", dpi=220, bbox_inches="tight")
print("MWS by rock:", g.aquifer_type.value_counts().to_dict(), "| by rain class:",
      {lab: int(((g[col] >= lo) & (g[col] < hi)).sum()) for lo, hi, lab, c in BINS}, "| this MWS:", me.aquifer_type, round(me[col]))
