#!/usr/bin/env python
"""Droughts and a change together: how much deeper the water is after 0, 1, 2 or 3 drought years, with and without
a change made in the micro-watershed (use-cases U3 with U4, U5, U6).

Usage: python scripts/fig_drought_change.py run=<prefix> changes=<key>:<label>|<key>:<label>... [dir=data/processed]
                                             [out=<png>] [step=6]
  Reads query_<prefix>_dq_u3_<n>.csv (n = 1, 2, 3: the control under n droughts and under normal years instead) and
  query_<prefix>_dq_<key>_<n>.csv (n = 0..3: the change minus its own control, under the same years).

WHY: the drought card (U3) shows droughts with nothing else changed; the factory, borewell and works cards show a
change under the years as they were. People ask what both do together. To keep the answer to one number per case, an
eight-year slice is replayed four times: four years as they were, then three years that are either normal or the
driest monsoon on record (none, the last one, the last two, or all three), then one normal year; the change starts in
the first year. The water level is read in May of the seventh year, so every case has had the change for the same
time. Each bar stacks what the droughts do alone (grey) and what the change adds on top under those same years.
"""
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
ARGS = dict(a.split("=", 1) for a in sys.argv[1:] if "=" in a)
DIR, RUN, STEP = Path(ARGS.get("dir", ROOT / "data" / "processed")), ARGS["run"], int(ARGS.get("step", 6))
CH = [c.split(":", 1) for c in ARGS["changes"].split("|")]
OUT = Path(ARGS.get("out", ROOT / "docs" / "figures" / f"fig_uc_drought_change_{RUN}.png"))
plt.rcParams.update({"font.size": 10, "axes.titlesize": 10, "legend.fontsize": 9, "xtick.labelsize": 9,
                     "ytick.labelsize": 9, "axes.spines.top": False, "axes.spines.right": False,
                     "legend.frameon": False})
alone = {0: dict(dtw1=0.0, dtw2=0.0)}
for n in (1, 2, 3):
    t = pd.read_csv(DIR / f"query_{RUN}_dq_u3_{n}.csv")
    t = t[t.step == STEP]
    d, r = t[t.case.str.startswith("droughts")].iloc[0], t[t.case.str.startswith("normal")].iloc[0]
    alone[n] = dict(dtw1=d.dtw1 - r.dtw1, dtw2=d.dtw2 - r.dtw2)
ROWS = [("dtw1", "Open wells", "#2171b5"), ("dtw2", "Borewells", "#b2182b")]
ADD = {key: {n: pd.read_csv(DIR / f"query_{RUN}_dq_{key}_{n}.csv").set_index("step").loc[STEP] for n in range(4)}
       for key, _ in CH}
# one store (alluvium, or rock run with SINGLE_STORE): the two levels are the same series, so one panel is drawn and
# it is called the water level, not open wells and borewells (31 Dec 2026)
ONE = all(abs(alone[n]["dtw1"] - alone[n]["dtw2"]) < 1e-6 for n in range(4)) and \
    all(abs(ADD[k][n]["dtw1"] - ADD[k][n]["dtw2"]) < 1e-6 for k in ADD for n in range(4))
if ONE:
    ROWS = [("dtw1", "Water level (open wells and borewells)", "#2171b5")]
NOBORE = ARGS.get("bore") == "0"  # open wells only (the borewell answers failed their test in this basin)
if NOBORE and not ONE:
    ROWS = ROWS[:1]
ONLYBORE = ARGS.get("bore") == "only"
if ONLYBORE and not ONE:
    ROWS = ROWS[1:]
# one row per change, open wells and borewells side by side (2026-12-27: wider than tall, type the size of the other
# figures of the cards)
fig, axs = plt.subplots(len(CH), len(ROWS), figsize=(8.6 if len(ROWS) == 2 else 5.0, 3.2 * len(CH) + 0.5), sharey="row", squeeze=False)
XL = ["no\ndrought", "1 drought\nyear", "2 in\na row", "3 in\na row"]
for j, (key, lab) in enumerate(CH):
    add = ADD[key]
    for i, (col, nm, c) in enumerate(ROWS):
        ax = axs[j, i]
        a = [alone[n][col] for n in range(4)]
        b = [add[n][col] for n in range(4)]
        ax.bar(range(4), a, 0.66, color="#b8c2c7")
        ax.bar(range(4), b, 0.66, bottom=a, color=c)
        for n in range(4):
            tot = a[n] + b[n]
            ax.text(n, max(tot, a[n]) + 0.02, f"{tot:.1f} m" if abs(tot) >= 0.095 else f"{tot * 100:.0f} cm", ha="center",
                    fontsize=9)
        ax.axhline(0, color="#6B6B6B", lw=0.8)
        ax.set_xticks(range(4), XL)
        ax.margins(y=0.16)
        ax.set_title(f"{lab}: {nm.lower()}", loc="left")
        if i == 0:
            ax.set_ylabel("Metres deeper in May")
        else:
            ax.tick_params(labelleft=True)
        print(f"{lab} | {nm}: droughts alone {[round(float(v), 2) for v in a]}; added by the change {[round(float(v), 2) for v in b]}")
fig.suptitle(ARGS.get("title", "Droughts and a change together: how much deeper is the water?"), x=0.01, ha="left",
             fontsize=11.5)
from matplotlib.patches import Patch  # noqa: E402
fig.tight_layout()
H = [Patch(color="#b8c2c7", label="the droughts alone")] + ([Patch(color="#b2182b", label="added by the change (borewells)")] if (ONLYBORE and not ONE) else
     [Patch(color="#2171b5", label="added by the change" + ("" if ONE else " (open wells)"))] if ONE or NOBORE else
     [Patch(color="#2171b5", label="added by the change (open wells)"), Patch(color="#b2182b", label="added by the change (borewells)")])
fig.legend(handles=H, loc="upper center", bbox_to_anchor=(0.5, 0.0), ncols=len(H), fontsize=9)
fig.savefig(OUT, dpi=220, bbox_inches="tight")
print(OUT)
