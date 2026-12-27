#!/usr/bin/env python
"""What a change in one micro-watershed does to the micro-watersheds below it on the stream (use-cases U4, U5, U6).

Usage: python scripts/fig_downstream.py <query name>[,<name2>,...] labels=<label 1>|<label 2>|... [dir=data/processed]
                                        [out=<png path>]
       <query name> is what 96_query.py wrote: query_<name>_downstream.csv (one row per MWS below, k = 1 the next one)
       and query_<name>.csv (the MWS itself, for the comparison in panel b).

WHY: a community asks what its own new draw or its own works do to its wells; the villages below ask what it does to
theirs. In the model a change reaches the MWS below through the stream (less or more water arriving, and with it the
seepage from the channel), and hardly at all through the ground. Two panels say this: (a) the change of the water the
stream brings to each MWS below, a year; (b) the change of the May level in open wells there, beside the change at the
MWS itself.
"""
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
NAMES = sys.argv[1].split(",")
ARGS = dict(a.split("=", 1) for a in sys.argv[2:] if "=" in a)
DIR = Path(ARGS.get("dir", ROOT / "data" / "processed"))
LABELS = ARGS.get("labels", "|".join(NAMES)).split("|")
OUT = Path(ARGS.get("out", ROOT / "docs" / "figures" / f"fig_downstream_{NAMES[0]}.png"))
COL = ["#b2182b", "#d9730d", "#2171b5", "#3a7d44", "#6B6B6B"]
MK = ["o", "s", "^", "D", "v"]
plt.rcParams.update({"font.size": 10, "axes.titlesize": 10, "legend.fontsize": 9, "xtick.labelsize": 9,
                     "ytick.labelsize": 9, "axes.spines.top": False, "axes.spines.right": False,
                     "legend.frameon": False})
fig, (a, b) = plt.subplots(1, 2, figsize=(9.6, 3.9))
for n, (name, lab) in enumerate(zip(NAMES, LABELS)):
    d = pd.read_csv(DIR / f"query_{name}_downstream.csv").sort_values("k")
    own = pd.read_csv(DIR / f"query_{name}.csv")
    own = own[own.step >= own.step.max() - 7].dtw1.mean() if "dtw1" in own else float("nan")  # last cycle, as below
    a.plot(d.k, d.inflow_change_m3_yr / 1000, marker=MK[n], ms=4, color=COL[n], label=lab)
    xs, ys = [0] + list(d.k), [own * 100] + list(d.dtw1_may * 100)
    b.plot(xs, ys, marker=MK[n], ms=4, color=COL[n], label=lab)
    print(f"{lab}: stream water arriving at the next MWS {d.inflow_change_m3_yr.iloc[0]:,.0f} m3/yr, at MWS "
          f"{int(d.k.iloc[-1])} below {d.inflow_change_m3_yr.iloc[-1]:,.0f}; May level open wells: own MWS "
          f"{own * 100:+.1f} cm, next {d.dtw1_may.iloc[0] * 100:+.2f} cm, largest below {d.dtw1_may.abs().max() * 100:.2f} cm")
for ax in (a, b):
    ax.axhline(0, color="#6B6B6B", lw=0.8)
    ax.grid(axis="y", color="#e6e6e6", lw=0.6)
    ax.set_axisbelow(True)
a.set_xlabel("Micro-watersheds below, along the stream (1 = the next one)")
a.set_ylabel("Thousand m³ a year (below 0 = less water)")
a.set_title("Water the stream brings to each micro-watershed below", loc="left")
a.set_xticks(range(1, 13))
b.set_xlabel("0 = the micro-watershed itself; 1, 2, … = those below it")
b.set_ylabel("Centimetres (above 0 = water deeper)")
b.set_title("Water level in open wells in May", loc="left")
b.set_xticks(range(0, 13))
b.legend(loc="center right")
fig.suptitle(ARGS.get("title", "What does a change here do to the villages downstream?"), x=0.01, ha="left", fontsize=11.5)
fig.tight_layout()
OUT.parent.mkdir(parents=True, exist_ok=True)
fig.savefig(OUT, dpi=220, bbox_inches="tight")
print(OUT)
