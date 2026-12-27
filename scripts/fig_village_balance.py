#!/usr/bin/env python
"""A village's water account as one picture (use-case U1.1), from the sheet of 57_village_balance.py.

  python scripts/fig_village_balance.py <sheet.csv> vill=598379 [out=docs/figures/fig_uc_u11_<run>.png] [run=e14a3]

WHY two panels: a Gram Sabha asks two different things. (a) Of the rain that falls on our land, where does it go:
that sets how much there is to share. (b) What enters and leaves the ground each year, and is the ground gaining or
losing: that shows which use or loss is large enough to be worth acting on. Amounts are in mm over the part of the
village inside the modelled area (1 mm over 100 ha = 1,000 m3), so villages of different size can be compared.
"""
import sys
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

ARGS = dict(a.split("=", 1) for a in sys.argv[2:] if "=" in a)
d = pd.read_csv(sys.argv[1])
v = d[d.vill_id == int(ARGS["vill"])]
RUN = ARGS.get("run", "e14a3")
OUT = Path(ARGS.get("out", f"docs/figures/fig_uc_u11_{RUN}.png"))
A = v.area_intersect_ha.iloc[0] * 10.0  # m3 per mm
y = v.groupby("year").sum(numeric_only=True) / A
name = v.vill_name.iloc[0]
plt.rcParams.update({"font.size": 9, "axes.titlesize": 9, "axes.labelsize": 9, "xtick.labelsize": 7.5,
                     "ytick.labelsize": 7.5, "legend.fontsize": 8, "axes.spines.top": False,
                     "axes.spines.right": False, "legend.frameon": False, "axes.titlelocation": "left",
                     "savefig.dpi": 300, "savefig.bbox": "tight"})
BLUE, GREEN, BROWN, GREY, RED, TEAL = "#2b6cb0", "#3f8f4f", "#9a6b2f", "#8a8f94", "#b5473c", "#2a9d8f"
fig, (a0, a1) = plt.subplots(1, 2, figsize=(7.2, 3.3), gridspec_kw=dict(width_ratios=[1, 1.55], wspace=0.32))

# (a) where a year's rain goes: mean of the years
m = y.mean()
rows = [("Stays in the soil:\nused by crops, trees\nand other plants", m.soil_held, GREEN),
        ("Soaks down to\nthe groundwater", m.recharge_rain, BLUE), ("Runs off to streams", m.runoff, GREY)]
a0.barh([r[0] for r in rows][::-1], [r[1] for r in rows][::-1], color=[r[2] for r in rows][::-1], height=0.6)
for k, r in enumerate(rows[::-1]):
    a0.text(r[1] + m.rain * 0.02, k, f"{r[1]:.0f} mm ({100 * r[1] / m.rain:.0f}%)", va="center", fontsize=8)
a0.set_xlim(0, m.rain * 1.3)
a0.set_xticks([0, 200, 400, 600])
a0.set_xlabel("mm a year")
a0.set_title(f"Of {m.rain:.0f} mm of rain in an average year")
a0.tick_params(axis="y", length=0)

# (b) the groundwater account by year
yrs = y.index.values
ins = [("Rain soaking down", y.gw_in_rain.values, BLUE), ("Streams, tanks, canals,\nirrigation returns", y.gw_in_other.values, TEAL)]
outs = [("Drains to streams", y.gw_out_drainage.values, GREY), ("Pumped for irrigation", y.gw_out_irrigation.values, RED),
        ("Homes, animals, industry", (y.gw_out_homes_animals + y.gw_out_industry + y.gw_out_trees + y.gw_out_lateral).values, BROWN)]
b = np.zeros(len(yrs))
for lab, val, c in ins:
    a1.bar(yrs, val, bottom=b, color=c, width=0.7, label=lab)
    b += val
b = np.zeros(len(yrs))
for lab, val, c in outs:
    a1.bar(yrs, -val, bottom=b, color=c, width=0.7, label=lab)
    b -= val
a1.plot(yrs, y.gw_change.values, "o-", color="black", ms=4, lw=1, label="Gain or loss in the ground")
a1.axhline(0, color="black", lw=0.6)
a1.set_ylabel("mm a year\n(in, up; out, down)")
a1.set_xticks(yrs)
a1.set_title("Water entering and leaving the ground, by year")
a1.legend(loc="upper left", bbox_to_anchor=(1.01, 1.0), handlelength=1.2)
a1.grid(axis="y", color="#dddddd", lw=0.5)
a1.set_axisbelow(True)
for ax, s in ((a0, "a"), (a1, "b")):
    ax.text(-0.02, 1.09, s, transform=ax.transAxes, fontweight="bold", fontsize=10, ha="right")
fig.suptitle(f"{name}: where the rain goes, and the groundwater account", x=0.01, ha="left", fontsize=10, y=1.04)
OUT.parent.mkdir(parents=True, exist_ok=True)
fig.savefig(OUT)
print("figure written:", OUT)
print("mean mm/yr:", {k: round(float(m[k]), 1) for k in ("rain", "soil_held", "recharge_rain", "runoff", "gw_in_rain", "gw_in_other",
                                                         "gw_out_drainage", "gw_out_irrigation", "gw_out_homes_animals", "gw_change")})
