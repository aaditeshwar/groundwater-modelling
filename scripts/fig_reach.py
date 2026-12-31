#!/usr/bin/env python
"""Who else a change in one micro-watershed reaches: its neighbours through the ground, and those below on the stream.

Usage: python scripts/fig_reach.py <name>[,<name2>...] labels=<label 1>|<label 2> [dir=data/processed] [out=<png>]
       [title=<text>]
       <name> is a 96_query.py output name; the files read are query_<name>_near.csv and query_<name>_downstream.csv,
       and the same with "dl" added to the name (the same query run with DEEP_LAT=1), if present.

WHY: a draw or a recharge work changes the water of others by two paths. Through the ground it reaches the
neighbours on all sides, ring by ring; through the stream it reaches only those below. A community picture has to
show both, for the same change, beside the change at home. The model's default has no sideways flow in the deep
rock, which under-states the first path; the DEEP_LAT=1 run (deep transmissivity at its prior) over-states nothing
we know of and is drawn as the other end of the range. One row of panels per scenario:
  left   change of the May water level, borewells and open wells: here, next door (ring 1), two away, three away;
         the bar is the larger of the two runs and the label gives both
  right  change of the stream water arriving, a year, at each of the micro-watersheds below (line: default; band to
         the DEEP_LAT run)
"""
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
NAMES = sys.argv[1].split(",")
ARGS = dict(a.split("=", 1) for a in sys.argv[2:] if "=" in a)


def KINDS(g0, g1):
    """kinds of well drawn: both; open wells only with bore=0 (borewell answers failed their test there); one bar
    called 'wells' where the place has one store, so that the two levels are the same series (31 Dec 2026)"""
    if ARGS.get("bore") == "0":
        return [("dtw1_may", SH, "open wells")]
    if ARGS.get("bore") == "only":
        return [("dtw2_may", DP, "borewells")]
    same = np.allclose(g0.dtw1_may.values, g0.dtw2_may.values, atol=1e-9) and \
        np.allclose(np.nan_to_num(g1.dtw1_may.values), np.nan_to_num(g1.dtw2_may.values), atol=1e-9)
    return [("dtw1_may", SH, "wells")] if same else [("dtw2_may", DP, "borewells"), ("dtw1_may", SH, "open wells")]

DIR = Path(ARGS.get("dir", ROOT / "data" / "processed"))
LABELS = ARGS.get("labels", "|".join(NAMES)).split("|")
OUT = Path(ARGS.get("out", ROOT / "docs" / "figures" / f"fig_reach_{NAMES[0]}.png"))
SH, DP, GREY = "#2171b5", "#b2182b", "#6B6B6B"
plt.rcParams.update({"font.size": 10, "axes.titlesize": 10, "legend.fontsize": 9, "xtick.labelsize": 9,
                     "ytick.labelsize": 9, "axes.spines.top": False, "axes.spines.right": False,
                     "legend.frameon": False})
WHERE = ["Here", "Next door", "Two away", "Three away"]


def rd(name, kind):
    f = DIR / f"query_{name}_{kind}.csv"
    return pd.read_csv(f) if f.exists() else None


def one(v):
    """a change of level as text: metres from 1 m, else centimetres"""
    if abs(v) >= 0.995:
        return f"{v:.1f} m"
    if abs(v) < 0.0005:
        return "under 0.1 cm"
    return f"{v * 100:.0f} cm" if abs(v) >= 0.095 else f"{v * 100:.1f} cm"


def fmt(a, b):
    """both runs' values as text"""
    if np.isnan(b):
        return one(a)
    lo, hi = sorted([a, b], key=abs)
    return one(hi) if one(lo) == one(hi) else f"{one(lo)} to {one(hi)}"


fig, axs = plt.subplots(len(NAMES), 2, figsize=(10.2, 3.7 * len(NAMES)), squeeze=False,
                        gridspec_kw=dict(width_ratios=[1.25, 1]))
for row, (name, lab) in enumerate(zip(NAMES, LABELS)):
    a, b = axs[row]
    n0, n1 = rd(name, "near"), rd(name + "dl", "near")
    g0 = n0[n0.ring.notna()].groupby("ring")[["dtw1_may", "dtw2_may"]].mean()
    g1 = n1[n1.ring.notna()].groupby("ring")[["dtw1_may", "dtw2_may"]].mean() if n1 is not None else g0 * np.nan
    # one horizontal bar per place and kind of well, so that every bar has room for its label
    ypos, ylab = [], []
    top = 0.0
    for r_i, r in enumerate(g0.index):
        for k, (col, c, nm) in enumerate(KINDS(g0, g1)):
            p0 = g0.loc[r, col]
            p1 = g1[col].reindex(g0.index).loc[r]
            big = p1 if abs(np.nan_to_num(p1)) > abs(p0) else p0
            y = r_i * 2.6 + k
            a.barh(y, big, 0.82, color=c)
            ypos.append(y)
            ylab.append(f"{WHERE[int(r)]}: {nm}")
            top = max(top, abs(big))
            a.text(big, y, ("  " if big >= 0 else "") + fmt(p0, p1) + ("" if big >= 0 else "  "), va="center",
                   ha="left" if big >= 0 else "right", fontsize=8.5, color=c)
            print(f"{lab} | {WHERE[int(r)]} {nm}: {p0 * 100:+.2f} / {p1 * 100:+.2f} cm (default / deep sideways flow)")
    a.axvline(0, color=GREY, lw=0.8)
    a.set_yticks(ypos, ylab)
    a.invert_yaxis()
    sign = -1 if g0.values[0].sum() < 0 else 1
    a.set_xlim((0, top * 1.5) if sign > 0 else (-top * 1.5, 0))
    a.set_xlabel("Metres deeper in May" if sign > 0 else "Metres higher in May (shown below 0)")
    a.set_title(f"{lab}\nWater level in wells, here and in the micro-watersheds around", loc="left")
    d0, d1 = rd(name, "downstream"), rd(name + "dl", "downstream")
    b.plot(d0.k, d0.inflow_change_m3_yr / 1000, marker="o", ms=4, color="#16242b")
    if d1 is not None:
        b.fill_between(d0.k, d0.inflow_change_m3_yr / 1000, d1.inflow_change_m3_yr.values / 1000, color="#16242b", alpha=0.18, lw=0)
    b.axhline(0, color=GREY, lw=0.8)
    b.grid(axis="y", color="#e6e6e6", lw=0.6)
    b.set_axisbelow(True)
    b.set_xticks(range(1, len(d0) + 1))
    b.set_xlabel("Micro-watersheds below, along the stream (1 = the next one)")
    b.set_ylabel("Thousand m³ a year (below 0 = less)")
    b.set_title("\nWater the stream brings to those below", loc="left")
    if "inflow_change_pct" in d0 and d0.inflow_change_pct.notna().any():
        # the loss as a share of what the stream brings to that micro-watershed in a year (31 Dec 2026)
        for k_, v_, p_ in zip(d0.k, d0.inflow_change_m3_yr / 1000, d0.inflow_change_pct):
            if np.isfinite(p_) and (k_ in (1, int(d0.k.iloc[-1])) or k_ % 3 == 0):
                b.annotate(f"{p_:+.2f}%" if abs(p_) < 0.095 else f"{p_:+.1f}%" if abs(p_) < 10 else f"{p_:+.0f}%", (k_, v_), xytext=(0, 7 if v_ <= 0 else -12),
                           textcoords="offset points", ha="center", fontsize=8.5, color="#16242b")
        b.set_title("\nWater the stream brings to those below\n(labels: share of its yearly inflow)", loc="left")
        print(f"{lab} | share of yearly inflow: next MWS {d0.inflow_change_pct.iloc[0]:+.2f}% of {d0.inflow_base_m3_yr.iloc[0]:,.0f} m3; "
              f"MWS {int(d0.k.iloc[-1])} below {d0.inflow_change_pct.iloc[-1]:+.2f}% of {d0.inflow_base_m3_yr.iloc[-1]:,.0f} m3")
    lo = min(d0.inflow_change_m3_yr.min(), 0) / 1000
    hi = max(d0.inflow_change_m3_yr.max(), 0) / 1000
    b.set_ylim(lo * 1.15 - 1e-9, hi * 1.15 + abs(lo) * 0.08 + 1e-9)
    print(f"{lab} | stream water at the next MWS {d0.inflow_change_m3_yr.iloc[0]:,.0f} m3/yr"
          + (f" (deep sideways flow {d1.inflow_change_m3_yr.iloc[0]:,.0f})" if d1 is not None else "")
          + f", at MWS {int(d0.k.iloc[-1])} below {d0.inflow_change_m3_yr.iloc[-1]:,.0f}; open wells below, largest "
          f"{d0.dtw1_may.abs().max() * 100:.2f} cm; rings: " + ", ".join(f"{int(r)}: {c_}" for r, c_ in n0.groupby('ring').size().items()))
if "title" in ARGS:
    fig.suptitle(ARGS["title"], x=0.01, ha="left", fontsize=11.5)
fig.tight_layout()
OUT.parent.mkdir(parents=True, exist_ok=True)
fig.savefig(OUT, dpi=220, bbox_inches="tight")
print(OUT)
