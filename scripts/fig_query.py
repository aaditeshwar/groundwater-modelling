#!/usr/bin/env python
"""A community figure from any use-case query (plan A3).

Usage: python scripts/fig_query.py <query name> [dir=data/processed] [out=<png path>]
       <query name> is what 96_query.py wrote: query_<name>.csv and query_<name>.json (default name q_<uc>_<mws>)

WHY: each query answers one community's question; the figure has to come from that answer, not from a separate
script that redoes the scenario. One figure per use-case, for a Gram Sabha or a facilitator: plain titles, metres,
years and hectares, the range from the 40 parameter sets where the query has one.
  U1  depth to water in November and May, open wells (shallow) and borewells (deep), with ranges; readings the
      model is unsure of (a dry-season rise) drawn open
  U2  water the monsoon added to the ground each year, and the wheat area it could irrigate
  U3  borewell (or open-well) level in May through the drought sequence against normal years
  U4, U6  extra fall (or rise) of the May level each year of the replay
  U5  extra May depth and lasting decline against the number of new borewells, with the limits and the answer
"""
import json
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
NAME = sys.argv[1]
ARGS = dict(a.split("=", 1) for a in sys.argv[2:] if "=" in a)
DIR = Path(ARGS.get("dir", ROOT / "data" / "processed"))
t = pd.read_csv(DIR / f"query_{NAME}.csv")
meta = json.loads((DIR / f"query_{NAME}.json").read_text())
UC = meta["usecase"]
OUT = Path(ARGS.get("out", ROOT / "docs" / "figures" / f"fig_query_{NAME}.png"))
SH, DP, GREY = "#2171b5", "#b2182b", "#6B6B6B"
plt.rcParams.update({"font.size": 10, "axes.titlesize": 10, "legend.fontsize": 9, "xtick.labelsize": 9,
                     "ytick.labelsize": 9, "axes.spines.top": False, "axes.spines.right": False,
                     "legend.frameon": False})
where = f"MWS {meta['mws']}, {meta['tehsil']} tehsil ({meta['area_ha']:.0f} ha)"
fig, ax = plt.subplots(figsize=(6.5, 3.9), layout="constrained")


def depth_axis(ax_):
    ax_.invert_yaxis()
    ax_.set_ylabel("depth to water (m below ground)")


if UC == "U1":
    x = np.arange(len(t))
    for col, c, lab in (("dtw1", SH, "open wells (shallow)"), ("dtw2", DP, "borewells (deep)")):
        if col == "dtw2" and not meta["hard_rock"]:
            continue
        if f"{col}_p10" in t:
            ax.fill_between(x, t[f"{col}_p10"], t[f"{col}_p90"], color=c, alpha=0.15, linewidth=0)
        # the line is the median of the 40 settings where the query has it: the best fit can sit at one edge of a
        # lopsided range and would read as the best case
        yv = t[f"{col}_p50"] if f"{col}_p50" in t else t[col]
        ax.plot(x, yv, color=c, lw=1.5, label=lab)
        unsure = (t.get("note", pd.Series([""] * len(t))).fillna("") != "").values if col == "dtw1" else \
            np.zeros(len(t), bool)
        ax.plot(x[~unsure], yv[~unsure], "o", color=c, ms=4)
        if unsure.any():
            ax.plot(x[unsure], yv[unsure], "o", mfc="white", mec=c, ms=5, label="model unsure (dry-season rise)")
    ax.set_xticks(x[::2], [m.replace("November", "Nov").replace("May", "May") for m in t.month[::2]], rotation=45,
                  ha="right")
    depth_axis(ax)
    title = "Water level in November and May"
    note = ("Line: middle of 40 equally good model settings; shaded: their range (10th-90th percentile)."
            if "dtw1_p50" in t else "Shaded: range from 40 equally good model settings." if "dtw1_p10" in t else "")
elif UC == "U2":
    y = t.water_year.values
    g = t.gain_m3.values / 1e3
    err = None
    if "gain_m3_p10" in t:
        err = np.vstack([g - t.gain_m3_p10.values / 1e3, t.gain_m3_p90.values / 1e3 - g]).clip(min=0)
    ax.bar(y, g, color=SH, width=0.7, yerr=err, ecolor=GREY, capsize=3)
    for yy, gg, ha in zip(y, g, t.wheat_ha.values):
        ax.text(yy, max(gg, 0) * 1.02 + 0.5, f"{ha:.0f} ha", ha="center", va="bottom", fontsize=8, color=GREY)
    ax.axhline(0, color=GREY, lw=0.8)
    ax.set_ylabel("water added to the ground (thousand m³)")
    ax.set_xticks(y, [f"{v}" for v in y])
    title = "Water the monsoon added to the ground, and the wheat it could irrigate"
    note = "Labels: wheat area that water could irrigate in rabi." + (" Bars: range from 40 model settings."
                                                                       if err is not None else "")
elif UC == "U3":
    # the drought's effect is the gap to the same years with normal monsoons: drawn as that difference, since both
    # sequences can rise or fall together for other reasons (the level rising through a replay would read as
    # "droughts raise the water")
    col = "dtw2" if meta["hard_rock"] else "dtw1"
    w = t.pivot_table(index="step", columns="case", values=col, sort=False)
    cases = list(dict.fromkeys(t.case))
    pairs = [(a, b) for a, b in zip(cases[::2], cases[1::2])]
    shades = ["#fc9272", "#ef3b2c", "#99000d"]
    for k, (dr, nm) in enumerate(pairs):
        n = dr.count(",") + 1
        ax.plot(w.index + 1, w[dr] - w[nm], "-o", ms=3, lw=1.5, color=shades[min(k, 2)],
                label=f"{n} drought year{'s' if n > 1 else ''} in a row")
    ax.axhline(0, color=GREY, lw=0.8)
    ax.set_xlabel("year of the replay")
    ax.set_ylabel("May level deeper than with normal\nmonsoons (m)")
    title = f"How much lower the {'borewell' if meta['hard_rock'] else 'open-well'} level is in May after droughts"
    dyr = pairs[0][0].replace("droughts ", "").split(",")[0] if pairs else ""
    note = f"Drought: the kharif of {dyr}, repeated; compared with the same years with a normal monsoon instead."
elif UC in ("U4", "U6"):
    x = np.arange(len(t))
    wdt = 0.38
    ax.bar(x - wdt / 2, t.dtw1, wdt, color=SH, label="open wells (shallow)")
    if meta["hard_rock"]:
        ax.bar(x + wdt / 2, t.dtw2, wdt, color=DP, label="borewells (deep)")
    ax.axhline(0, color=GREY, lw=0.8)
    ax.set_xticks(x, [str(v) for v in t.water_year], rotation=45 if len(t) > 10 else 0)
    ax.set_xlabel("water year of the replay")
    ax.set_ylabel("extra depth in May (m; below 0 = higher)")
    title = ("A new draw: " if UC == "U4" else "Works and crops: ") + str(meta.get("label") or "")
    note = "Change against the same years without it."
elif UC == "U5":
    b = t.bores.values
    ax.plot(b, t.extra_may_depth_m, "-o", color=DP, ms=4, label="extra May depth, last cycle (m)")
    ax.plot(b, t.extra_decline_m_yr * 10, "--s", color=GREY, ms=3, label="lasting decline (m per 10 years)")
    ax.axhline(meta["depth_limit"], color=DP, lw=0.8, ls=":")
    ax.text(b[0], meta["depth_limit"], f" limit {meta['depth_limit']:g} m", va="bottom", fontsize=8, color=DP)
    ax.axhline(meta["limit"] * 10, color=GREY, lw=0.8, ls=":")
    if meta.get("headroom_a") is not None:
        ax.axvline(meta["headroom_a"], color="#08519c", lw=1.2)
        ax.text(meta["headroom_a"], ax.get_ylim()[1] * 0.95, f" up to {meta['headroom_a']} new borewells",
                color="#08519c", va="top", fontsize=9)
    ax.set_xscale("log")
    ax.set_xticks(b, [str(v) for v in b])
    ax.minorticks_off()
    ax.set_xlabel("new borewells (25 m³/day, 60 rabi + 60 summer days)")
    ax.set_ylabel("metres")
    title = "How many more borewells"
    note = ("Answer: the most bores before the level falls for good or ends more than the limit deeper."
            + (" Unmet pumping and hectares lost are in the query table." if "unmet_m3_yr" in t else ""))
else:
    sys.exit(f"no figure for {UC}")
ax.set_title(f"{title}\n{where}", loc="left")
if ax.get_legend_handles_labels()[0]:
    ax.legend(loc="best")
if note:
    fig.text(0.01, -0.02, note, ha="left", va="top", fontsize=8, color=GREY)
OUT.parent.mkdir(parents=True, exist_ok=True)
fig.savefig(OUT, dpi=220, bbox_inches="tight")
print(f"figure written: {OUT}")
