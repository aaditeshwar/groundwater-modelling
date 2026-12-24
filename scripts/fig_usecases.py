"""Community-facing figures for the use-cases (methodology §13), from the scenario outputs of 95_scenarios.py.

Usage: python scripts/fig_usecases.py [tag=kru] [run=gw-var/E3g10c]
       (reads data/processed/scenario_<tag>_*.csv; writes docs/figures/fig_uc_<name>_<tag>.png)

One figure per use-case, for a Gram Sabha or a facilitator: plain titles, metres and years, no error statistics
(the typical error is drawn as a band where it matters). U1 water table; U2 water for the rabi crop; U3 droughts in a
row; U4 a new industry; U5 more borewells; U6 works and crops compared. U1.1 (village water balance) has its own
figure from 57_village_balance.py.
"""
import sys
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
ARGS = dict(a.split("=", 1) for a in sys.argv[1:] if "=" in a)
TAG = ARGS.get("tag", "kru")
RUN = Path(ARGS.get("run", "gw-var/E3g10c"))
P = ROOT / "data" / "processed"
FIG = ROOT / "docs" / "figures"
plt.rcParams.update({"font.size": 10, "axes.spines.top": False, "axes.spines.right": False})
YEARS = list(range(2017, 2025))
SHALLOW, DEEP, GREY = "#2171b5", "#b2182b", "#6B6B6B"

base = pd.read_csv(P / f"scenario_{TAG}_base_mws.csv")
chg = pd.read_csv(P / f"scenario_{TAG}_changes.csv")
src = pd.read_csv(P / f"scenario_{TAG}_sources.csv")
bores = pd.read_csv(P / f"scenario_{TAG}_bores.csv")
drought = pd.read_csv(P / f"scenario_{TAG}_drought.csv")
ind = pd.read_csv(ROOT / "config" / "industry_draws.csv").set_index("sector")
uid = base.uid.iloc[0]
area_ha = float(base.area_ha.iloc[0]) if "area_ha" in base else float(ARGS.get("area_ha", "nan"))
reg = pd.read_csv(ROOT / "data/interim/mws_regions_pilots.csv", dtype={"uid": str}).set_index("uid")
region = str(base.region.iloc[0]) if "region" in base else reg.region.get(uid, "")
if not np.isfinite(area_ha):
    for c in ("area_ha", "area_in_ha", "area"):
        if c in reg.columns:
            area_ha = float(reg[c].get(uid, np.nan))
            break
perf = RUN / "data" / "processed"
err = {}
pf = P / f"{RUN.name.lower()}_perf_by_region.csv"
if pf.exists():
    t = pd.read_csv(pf)
    for st in ("shallow", "deep"):
        x = t[(t.region == region) & (t.store == st)]
        if len(x):
            err[st] = float(x.rmse.iloc[0])
first = base[base.step < len(YEARS)].copy()
first["wy"] = [YEARS[s] for s in first.step]
title_mws = f"Micro-watershed {uid} ({region.replace('|', ', ').replace('P', 'rain ')})"


import textwrap

SHORT = {"dairy": "dairy / food unit", "sugar_mill": "sugar mill (Nov-Apr)", "textile_unit": "textile dyeing unit",
         "tannery": "tannery", "data_centre": "data centre", "bottling_kaladera": "bottling plant",
         "textile_cluster": "textile cluster (10 units)"}


def title(ax, text, width=70):
    ax.set_title("\n".join(textwrap.wrap(text, width)), loc="left", fontsize=9)


def save(fig, name):
    fig.tight_layout()
    fig.savefig(FIG / f"fig_uc_{name}_{TAG}.png", dpi=220)
    plt.close(fig)
    print("written", FIG / f"fig_uc_{name}_{TAG}.png")


# U1: water table, May (before the monsoon) and November (after), shallow and deep layers
fig, ax = plt.subplots(figsize=(7.2, 4.0))
for col, name, c in [("dtw1", "open wells (shallow layer)", SHALLOW), ("dtw2", "borewells (deep layer)", DEEP)]:
    t, d = [], []
    for r in first.sort_values(["step", "season"]).itertuples():
        if r.season in ("K", "Z"):
            t.append(pd.Timestamp(year=r.wy + (0 if r.season == "K" else 1), month=11 if r.season == "K" else 5, day=15))
            d.append(getattr(r, col))
    t, d = np.array(t), np.array(d)
    ax.plot(t, d, "o-", color=c, ms=4, label=name)
    e = err.get("shallow" if col == "dtw1" else "deep")
    if e:
        ax.fill_between(t, d - e / 2, d + e / 2, color=c, alpha=0.12, lw=0)
ax.invert_yaxis()
ax.set_ylabel("water below the ground (m)")
title(ax, f"U1. How deep is the water? {title_mws}. November (after the monsoon) and May (before it); "
      "shaded: typical error of the model")
ax.legend(frameon=False, fontsize=8)
save(fig, "u1")

# U2: water added to the ground in the monsoon, and the rabi crop it could water
k = first[first.season == "K"].copy()
k["gain_mm"] = k.dS1 + k.dS2
k["m3"] = k.gain_mm * area_ha * 10 if np.isfinite(area_ha) else np.nan
fig, ax = plt.subplots(figsize=(7.2, 3.8))
colors = [SHALLOW if g > 0 else DEEP for g in k.gain_mm]
ax.bar(k.wy, k.m3 / 1e6 if np.isfinite(area_ha) else k.gain_mm, color=colors)
for r in k.itertuples():
    if np.isfinite(area_ha) and r.m3 > 0:
        ax.text(r.wy, r.m3 / 1e6, f"{r.m3 / 4000:,.0f} ha wheat\nor {r.m3 / 1500:,.0f} ha gram", ha="center",
                va="bottom", fontsize=7)
ax.axhline(0, color=GREY, lw=0.6)
ax.set_ylabel("water added to the ground,\nmillion m³" if np.isfinite(area_ha) else "water added (mm)")
title(ax, f"U2. Water stored in the ground by the monsoon, for the rabi crop. {title_mws}. Wheat needs about "
      "400 mm of irrigation, gram (chickpea) about 150 mm")
save(fig, "u2")

# U3: droughts in a row
fig, ax = plt.subplots(figsize=(7.2, 4.0))
col = "dtw2"
C = ["#2171b5", "#6a51a3", "#b2182b"]
for j, nd in enumerate([1, 2, 3]):
    x = drought[drought.case == f"{nd} drought year(s) in a row"]
    r = drought[drought.case == f"{nd} normal year(s) instead"]
    ax.plot(x.step + 1, x[col], color=C[j], lw=1.6, label=f"{nd} drought year{'s' if nd > 1 else ''} in a row")
    if j == 2:
        ax.plot(r.step + 1, r[col], color=GREY, lw=1.0, ls="--", label="normal years instead")
    gap = (x.set_index("step")[col] - r.set_index("step")[col]).dropna()
    ax.annotate(f"{gap.max():.2f} m lower", (gap.idxmax() + 1, x.set_index('step')[col][gap.idxmax()]),
                textcoords="offset points", xytext=(6, 6), fontsize=7, color=C[j])
ax.axvspan(4.5, 7.5, color="#fdd49e", alpha=0.35, lw=0)
ax.invert_yaxis()
ax.set_xlabel("year")
ax.set_ylabel("water below the ground in May (m)")
title(ax, f"U3. What droughts in a row do to the borewell water. {title_mws}. Shaded: the drought years "
      "(the driest kharif of 2017-24, repeated)")
ax.legend(frameon=False, fontsize=8)
save(fig, "u3")

# U4: a new industry
cases = [c for c in chg.case.unique() if c.startswith("industry: ")]
rows = []
for c in cases:
    x = chg[(chg.case == c) & (chg["where"] == "MWS")].set_index("step")
    sec = c.split(": ", 1)[1]
    s = src[src.case == c].iloc[0]
    tot = s.dS1 + s.dS2 + s.discharge + s.lateral
    rows.append(dict(sector=sec, label=ind.facility.get(sec, sec), m3=ind.annual_m3.get(sec, np.nan),
                     y5=x.dtw2.get(4, np.nan), y10=x.dtw2.get(9, np.nan), y20=x.dtw2.get(19, np.nan),
                     stream=s.discharge / tot if tot else np.nan))
T = pd.DataFrame(rows).sort_values("m3")
big = T[T.sector == "textile_cluster"]
T = T[T.sector != "textile_cluster"]
fig, ax = plt.subplots(figsize=(7.2, 0.6 * len(T) + 1.9))
yy = np.arange(len(T))
for k_, (c_, lab) in enumerate([("y5", "after 5 years"), ("y10", "after 10 years"), ("y20", "after 20 years")]):
    ax.barh(yy + (k_ - 1) * 0.26, T[c_], height=0.25, color=["#fcbba1", "#fb6a4a", "#a50f15"][k_], label=lab)
for j, r in enumerate(T.itertuples()):
    ax.text(max(r.y20, 0) + 0.05, j + 0.26, f"{r.m3 / 1000:,.0f} thousand m³ a year; {r.stream:.0%} from the stream",
            va="center", fontsize=7, color=GREY)
ax.set_yticks(yy, [SHORT.get(sct, sct) for sct in T.sector])
ax.set_xlabel("extra drop of the borewell water level in May (m)")
note = ""
if len(big):
    b0 = big.iloc[0]
    note = (f" A textile cluster of 10 units ({b0.m3 / 1e6:.1f} million m³ a year) would lower it by {b0.y5:.0f} m in "
            f"5 years and {b0.y20:.0f} m in 20.")
title(ax, f"U4. If a new industry drew groundwater here. {title_mws}. The share \"from the stream\" is water that "
      "would have flowed out in the stream; the rest comes out of the ground store." + note, 80)
ax.legend(frameon=False, fontsize=8, loc="lower right")
ax.set_xlim(0, max(T.y20.max() * 2.6, 1))
save(fig, "u4")

# U5: more borewells, two ways of setting the limit
fig, ax = plt.subplots(1, 2, figsize=(7.2, 3.6))
ax[0].plot(bores.bores, bores.extra_decline_last_cycle_m_yr, "o-", color=DEEP)
ax[0].axhline(0.1, color=GREY, ls="--", lw=0.8)
ax[0].text(bores.bores.min(), 0.105, "limit: 10 cm a year", fontsize=7, color=GREY)
ax[0].set_xscale("log")
ax[0].set_xlabel("new borewells")
ax[0].set_ylabel("extra fall of the water level (m/yr)")
ax[0].set_title("(a) keeps falling, year after year?", loc="left", fontsize=9)
for col, lab, colr, mk in [("extra_dry_dug", "open (dug) wells", SHALLOW, "o-"),
                           ("extra_dry_tube", "borewells", DEEP, "s--")]:
    if col in bores and bores[col].notna().any():
        ax[1].plot(bores.bores, 100 * bores[col], mk, color=colr, label=lab)
ax[1].axhline(5, color=GREY, ls="--", lw=0.8)
ax[1].text(bores.bores.max(), 4.7, "limit: 5% more wells dry", fontsize=7, color=GREY, ha="right", va="top")
ax[1].set_ylim(-0.3, 6)
ax[1].legend(frameon=False, fontsize=7, loc="center left")
if "deepest_may_m" in bores:
    ax[1].text(0.02, 0.62, f"with {bores.bores.max():.0f} new bores the water is\nstill {bores.deepest_may_m.max():.0f} m down in the driest May;"
               "\nmost borewells here are far deeper", transform=ax[1].transAxes, fontsize=7, color=GREY)
ax[1].set_xscale("log")
ax[1].set_xlabel("new borewells")
ax[1].set_ylabel("existing wells that go dry\nin the driest May (extra %)")
ax[1].set_title("(b) existing wells run dry?", loc="left", fontsize=9)
fig.suptitle("\n".join(textwrap.wrap(f"U5. How many more borewells? {title_mws}. Each new bore: 25 m³ a day for "
                                     "120 days of rabi and summer", 95)), fontsize=9, x=0.01, ha="left")
save(fig, "u5")

# U6: works and crops compared, change in the May water level after 10 years
opts = [c for c in chg.case.unique() if ("ha " in c or "pond" in c or "desilt" in c)]
vals = []
for c in opts:
    x = chg[(chg.case == c) & (chg["where"] == "MWS")].set_index("step")
    vals.append((c, -x.dtw1.get(9, np.nan), -x.dtw2.get(9, np.nan)))
V = pd.DataFrame(vals, columns=["option", "open", "bore"])
fig, ax = plt.subplots(figsize=(7.2, 3.4))
yy = np.arange(len(V))
ax.barh(yy + 0.18, V.open, height=0.34, color=SHALLOW, label="open wells")
ax.barh(yy - 0.18, V.bore, height=0.34, color=DEEP, label="borewells")
ax.axvline(0, color=GREY, lw=0.6)
ax.set_yticks(yy, [o.replace("+ tank desilting", "ponds, check dams + tank desilting") for o in V.option])
ax.set_xlabel("m (+ = water higher)")
fig.suptitle("\n".join(textwrap.wrap(f"U6. Works and crops compared. {title_mws}. Change of the water level in "
                                     "May after 10 years", 95)), fontsize=9, x=0.01, ha="left")
ax.legend(frameon=False, fontsize=8)
save(fig, "u6")
