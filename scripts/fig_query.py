#!/usr/bin/env python
"""A community figure from any use-case query (plan A3).

Usage: python scripts/fig_query.py <query name>[,<name2>,...] [dir=data/processed] [out=<png path>]
                                   [titles=<panel title 1>|<panel title 2>|...] [cols=3]
       <query name> is what 96_query.py wrote: query_<name>.csv and query_<name>.json (default name q_<uc>_<mws>)
       Several U4 or U6 queries, separated by commas, are drawn as one panel each on a common scale (one scenario
       per panel: an industry each, or works / a crop change / both).

WHY: each query answers one community's question; the figure has to come from that answer, not from a separate
script that redoes the scenario. One figure per use-case, for a Gram Sabha or a facilitator: plain titles, metres,
years and hectares, the range from the 40 parameter sets where the query has one.
  U1  depth to water in November and May, open wells (shallow) and borewells (deep), with ranges; readings the
      model is unsure of (a dry-season rise) drawn open
  U2  water the monsoon added to the ground each year, and the wheat area it could irrigate
  U3  borewell (or open-well) level in May through the drought sequence against normal years
  U4, U6  change of the May level, year by year after the change starts (the rain of 2017-24 is replayed several
      times over to see the long run, so the axis counts years from the start and marks where the rain repeats)
  U5  extra May depth and lasting decline against the number of new borewells, with the limits and the answer
"""
import json
import sys
import textwrap
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
NAMES = sys.argv[1].split(",")
NAME = NAMES[0]
ARGS = dict(a.split("=", 1) for a in sys.argv[2:] if "=" in a)
DIR = Path(ARGS.get("dir", ROOT / "data" / "processed"))
t = pd.read_csv(DIR / f"query_{NAME}.csv")
meta = json.loads((DIR / f"query_{NAME}.json").read_text())
# bore=0 (31 Dec 2026): draw open wells only; for places where the borewell answers failed their test, the page shows
# this picture by default and the full one behind a switch
NOBORE = dict(x.split("=", 1) for x in sys.argv[1:] if "=" in x).get("bore") == "0"
HR_ORIG = bool(meta["hard_rock"])
ONLYBORE = dict(x.split("=", 1) for x in sys.argv[1:] if "=" in x).get("bore") == "only"  # borewell series alone
if NOBORE:
    meta["hard_rock"] = False
UC = meta["usecase"]
OUT = Path(ARGS.get("out", ROOT / "docs" / "figures" / f"fig_query_{NAME}.png"))
MULTI = UC in ("U4", "U6") and len(NAMES) >= 1
SH, DP, GREY = "#2171b5", "#b2182b", "#6B6B6B"
plt.rcParams.update({"font.size": 10, "axes.titlesize": 10, "legend.fontsize": 9, "xtick.labelsize": 9,
                     "ytick.labelsize": 9, "axes.spines.top": False, "axes.spines.right": False,
                     "legend.frameon": False})
where = f"MWS {meta['mws']}, {meta['tehsil']} tehsil ({meta['area_ha']:.0f} ha)"
NCOL = min(int(ARGS.get("cols", 3)), len(NAMES)) if MULTI else 1
NROW = int(np.ceil(len(NAMES) / NCOL)) if MULTI else 1
if MULTI and len(NAMES) > 1:
    fig, axs = plt.subplots(NROW, NCOL, figsize=(7.2, 0.6 + 2.3 * NROW), layout="constrained", sharex=True,
                            sharey=True, squeeze=False)
    ax = axs[0, 0]
else:
    fig, ax = plt.subplots(figsize=(6.5, 3.9), layout="constrained")
    axs = np.array([[ax]])


def wrap(txt, width):
    return "\n".join(textwrap.wrap(str(txt), width)) if txt else ""


def scenario_title(m):
    """a plain name for the scenario of a U4/U6 query, from its label"""
    lab = str(m.get("label") or "")
    if lab.startswith("industry: "):
        sec = lab.split(": ", 1)[1]
        f = ROOT / "config" / "industry_draws.csv"
        if f.exists():
            d = pd.read_csv(f).set_index("sector")
            if sec in d.index:
                fac = str(d.at[sec, "facility"]).split(",")[0].split(" (")[0]
                return f"{fac[0].upper()}{fac[1:]} ({d.at[sec, 'annual_m3'] / 1000:,.0f} thousand m³ a year)"
        return sec.replace("_", " ").capitalize()
    return lab[0].upper() + lab[1:] if lab else ""


def depth_axis(ax_):
    ax_.invert_yaxis()
    ax_.set_ylabel("depth to water (m below ground)")


if UC == "U1":
    x = np.arange(len(t))
    for col, c, lab in (("dtw1", SH, "open wells (shallow)"), ("dtw2", DP, "borewells (deep)")):
        if (col == "dtw2" and not meta["hard_rock"]) or (col == "dtw1" and ONLYBORE):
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
elif UC == "NOW":
    # this year's November and next May beside the last three years (from the U1 query of the same run and MWS)
    u1 = pd.read_csv(DIR / f"query_{ARGS.get('u1', 'e8t_u1')}.csv")
    fig.clf()
    axs_ = fig.subplots(1, 2, sharey=True)
    for a_, mon in zip(axs_, ("November", "May")):
        past = u1[u1.month.str.startswith(mon)].tail(3)
        cur = t[t.month.str.startswith(mon)]
        both = pd.concat([past, cur], ignore_index=True)
        x = np.arange(len(both))
        for col, c, lab, dx in (("dtw1", SH, "open wells (shallow)", -0.08), ("dtw2", DP, "borewells (deep)", 0.08)):
            if (col == "dtw2" and not meta["hard_rock"]) or (col == "dtw1" and ONLYBORE):
                continue
            mid = both[f"{col}_p50"] if f"{col}_p50" in both else both[col]
            if f"{col}_p10" in both:
                a_.vlines(x + dx, both[f"{col}_p10"], both[f"{col}_p90"], color=c, lw=5, alpha=0.25)
            a_.plot(x[:-1] + dx, mid[:-1], "o", color=c, ms=6, mfc="white", mew=1.5, label=f"{lab}, past years")
            a_.plot(x[-1:] + dx, mid[-1:], "o", color=c, ms=9, label=f"{lab}, this year")
        a_.axvspan(len(both) - 1.5, len(both) - 0.5, color="#f0e0c0", alpha=0.6, linewidth=0, zorder=0)
        a_.set_xticks(x, [m.replace("November ", "Nov ") for m in both.month])
        a_.set_xlim(-0.5, len(both) - 0.5)
        a_.set_title(f"{mon}", loc="left", fontsize=10)
        a_.grid(axis="y", color="#dddddd", lw=0.5)
        a_.set_axisbelow(True)
    axs_[0].invert_yaxis()
    axs_[0].set_ylabel("depth of water below the ground (m)")
    ax = axs_[0]
    fig.set_size_inches(8.6, 3.9)
    fig.legend(*axs_[0].get_legend_handles_labels(), loc="outside right upper", ncols=1, fontsize=8)
    title = "This year's water level beside the last three years"
    note = ("Open circles: past years; filled: this year (shaded). Bars: range of 40 equally good model settings. "
            "This year's pumping is taken as last year's.")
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
        # the query's gap percentiles are for its own column (borewells in hard rock): with bore=0 in hard rock the
        # open-well line is the best fit's difference, without a band
        own = not (NOBORE and HR_ORIG)
        if "gap_p10" in t and own:
            g = t[t.case == dr].set_index("step")
            ax.fill_between(g.index + 1, g.gap_p10, g.gap_p90, color=shades[min(k, 2)], alpha=0.18, linewidth=0)
        # the line is the middle of the settings where the query has them (as in U1): the best fit can sit at one
        # edge of a lopsided range and would read as the best case
        yv = t[t.case == dr].set_index("step").gap_p50.reindex(w.index) if ("gap_p50" in t and own) else w[dr] - w[nm]
        ax.plot(w.index + 1, yv, "-o", ms=3, lw=1.5, color=shades[min(k, 2)],
                label=f"{n} drought year{'s' if n > 1 else ''} in a row")
    ax.axhline(0, color=GREY, lw=0.8)
    ax.set_xlabel("year of the replay")
    ax.set_ylabel("May level deeper than with normal\nmonsoons (m)")
    title = f"How much lower the {'borewell' if meta['hard_rock'] else 'open-well'} level is in May after droughts"
    dyr = pairs[0][0].replace("droughts ", "").split(",")[0] if pairs else ""
    note = (f"Drought: the kharif of {dyr}, repeated; compared with the same years with a normal monsoon instead."
            + (f" Line: middle of {meta.get('sets', 40)} equally good model settings; shaded: their range "
               f"(10th-90th percentile)." if ("gap_p10" in t and not (NOBORE and HR_ORIG)) else
               " Best estimate only." if (NOBORE and HR_ORIG) else ""))
elif UC in ("U4", "U6"):
    # One panel per scenario, the same scale in all. The level is drawn as a change (down = the water level falls),
    # against years counted from the start of the change: the rain of 2017-24 is replayed several times over to see
    # the long run, and an axis of repeating water years read as if the years themselves repeated.
    # titles=<t1>;<t2>;... (or | between them); "_" stands for a space, so the argument needs no quoting
    ptitles = [x.replace("_", " ") for x in ARGS["titles"].replace("|", ";").split(";")] if "titles" in ARGS else None
    banded = False
    SEQ_ANY = False
    DRY_YEAR = int(ARGS.get("dry_year", 2023))
    for k, nm in enumerate(NAMES):
        a = axs[k // NCOL, k % NCOL]
        tk = pd.read_csv(DIR / f"query_{nm}.csv")
        mk = json.loads((DIR / f"query_{nm}.json").read_text())
        if NOBORE:
            mk["hard_rock"] = False
        tk = tk[tk["where"] == "MWS"] if "where" in tk else tk
        yr = np.arange(1, len(tk) + 1)
        # years=...: a chosen sequence of water years (a drought run, say), not the record replayed; then the years
        # of the driest kharif on record are shaded and nothing is marked as a repeat
        seq = "years" in mk.get("args", {})
        ncyc = 1 if seq else (int((tk.water_year == tk.water_year.iloc[0]).sum()) if "water_year" in tk else 1)
        per = len(tk) // max(ncyc, 1)
        for c in range(1, ncyc):
            a.axvline(c * per + 0.5, color=GREY, lw=0.5, ls=":")
        if seq and "water_year" in tk:
            SEQ_ANY = True
            for i in np.where(tk.water_year.values == DRY_YEAR)[0]:
                a.axvspan(i + 0.5, i + 1.5, color="#f0e0c0", alpha=0.6, linewidth=0, zorder=0)
        a.axhline(0, color=GREY, lw=0.8)
        if "dtw1_p10" in tk:
            if not ONLYBORE:
                a.fill_between(yr, -tk.dtw1_p90.values, -tk.dtw1_p10.values, color=SH, alpha=0.18, linewidth=0)
            if mk["hard_rock"]:
                a.fill_between(yr, -tk.dtw2_p90.values, -tk.dtw2_p10.values, color=DP, alpha=0.18, linewidth=0)
            banded = True
        y1 = tk.dtw1_p50.values if "dtw1_p50" in tk else tk.dtw1.values  # the middle of the settings, as in U1
        y2 = tk.dtw2_p50.values if "dtw2_p50" in tk else tk.dtw2.values
        if not ONLYBORE:
            a.plot(yr, -y1, "-o", ms=2.5, lw=1.4, color=SH, label="open wells" if k == 0 else None)
        if mk["hard_rock"]:
            a.plot(yr, -y2, "-s", ms=2.5, lw=1.4, color=DP, label="borewells" if k == 0 else None)
        a.set_title(wrap(ptitles[k] if ptitles and k < len(ptitles) else scenario_title(mk),
                         34 if len(NAMES) > 1 else 70), loc="left", fontsize=9 if len(NAMES) > 1 else 10)
        a.set_xticks(list(range(1, len(tk) + 1, max(1, len(tk) // 8))) if seq
                     else [1] + list(range(per, len(tk) + 1, per)))
        if not seq and "water_year" in tk and ncyc > 1:
            # 31 Dec 2026 (user): the effect follows the real year whose weather stands at each position (the record
            # is replayed), so the ticks name that year under the position
            tks = [1] + list(range(per, len(tk) + 1, per))
            a.set_xticks(tks, [f"{i}\n({int(tk.water_year.iloc[i - 1])})" if i < len(tk) else str(i) for i in tks])
            REAL_YEARS = True
        if k // NCOL == NROW - 1:
            a.set_xlabel("years after it starts (in brackets: the real year whose weather is used there)" if (not seq and "water_year" in tk and ncyc > 1) and NCOL == 1
                         else "years after it starts")
        if k % NCOL == 0:
            a.set_ylabel("change of the water level\nin May (m; down = lower)")
    for k in range(len(NAMES), NROW * NCOL):
        axs[k // NCOL, k % NCOL].set_visible(False)
    title = ARGS["title"].replace("_", " ") if "title" in ARGS else (
        "What a new industry would do to the water level" if UC == "U4"
        else "What works and crop changes would do to the water level")
    note = (("Each panel is one scenario, compared" if len(NAMES) > 1 else "Compared") +
            " with the same years without it." +
            (f" Shaded years: a monsoon like {DRY_YEAR}'s, the driest on record; the others like a normal one."
             if SEQ_ANY else
             f" The rain of the {per} years on record is used {ncyc} times over (dotted lines) to see the long run;"
             " the year in brackets is the real year at that position, and the effect rises and falls with it.")
            + (" Line: middle of 40 equally good model settings; shaded: their range (10th-90th percentile)."
               if banded else ""))
elif UC == "U5":
    b = t.bores.values
    if "extra_may_depth_m_p10" in t:
        ax.fill_between(b, t.extra_may_depth_m_p10, t.extra_may_depth_m_p90, color=DP, alpha=0.18, linewidth=0)
        ax.fill_between(b, t.extra_decline_m_yr_p10 * 10, t.extra_decline_m_yr_p90 * 10, color=GREY, alpha=0.15,
                        linewidth=0)
    ymd = t.extra_may_depth_m_p50 if "extra_may_depth_m_p50" in t else t.extra_may_depth_m
    ydc = t.extra_decline_m_yr_p50 if "extra_decline_m_yr_p50" in t else t.extra_decline_m_yr
    ax.plot(b, ymd, "-o", color=DP, ms=4, label="extra May depth, last cycle (m)")
    ax.plot(b, ydc * 10, "--s", color=GREY, ms=3, label="lasting decline (m per 10 years)")
    ax.axhline(meta["depth_limit"], color=DP, lw=0.8, ls=":")
    ax.text(b[0], meta["depth_limit"], f" limit {meta['depth_limit']:g} m", va="bottom", fontsize=8, color=DP)
    ax.axhline(meta["limit"] * 10, color=GREY, lw=0.8, ls=":")
    if meta.get("headroom_a") is not None:
        ax.axvline(meta["headroom_a"], color="#08519c", lw=1.2)
        rng_ = (f" ({meta['headroom_a_p10']}-{meta['headroom_a_p90']} over the model settings)"
                if meta.get("headroom_a_p10") is not None and meta["headroom_a_p10"] != meta.get("headroom_a_p90") else "")
        # left of the line and below the top, clear of the curves and their bands, which rise to the right
        ax.text(meta["headroom_a"], ax.get_ylim()[1] * 0.62, f"up to {meta['headroom_a']} new borewells \n{rng_.strip()} ",
                color="#08519c", va="top", ha="right", fontsize=9)
    ax.set_xscale("log")
    ax.set_xticks(b, [str(v) for v in b])
    ax.minorticks_off()
    ax.set_xlabel("new borewells (25 m³/day, 60 rabi + 60 summer days)")
    ax.set_ylabel("metres")
    title = "How many more borewells"
    note = ("Answer: the most bores before the level falls for good or ends more than the limit deeper."
            + (" Unmet pumping and hectares lost are in the query table." if "unmet_m3_yr" in t else "")
            + (" Lines: middle of 40 equally good model settings; shaded: their range (10th-90th percentile)."
               if "extra_may_depth_m_p10" in t else ""))
else:
    sys.exit(f"no figure for {UC}")
multi = MULTI and len(NAMES) > 1
if multi or UC == "NOW":
    fig.suptitle(f"{wrap(title, 80)}\n{where}", x=0.01, ha="left", fontsize=10)
elif UC in ("U4", "U6"):
    scen = axs[0, 0].get_title(loc="left").replace("\n", " ")
    ax.set_title(f"{wrap(title + ': ' + scen[:1].lower() + scen[1:], 70)}\n{where}", loc="left")
else:
    ax.set_title(f"{wrap(title, 70)}\n{where}", loc="left")
# the legend goes above the plot, outside the data, and the note under it; both are inside the saved picture
if UC != "NOW" and ax.get_legend_handles_labels()[0]:
    try:
        fig.legend(loc="outside upper right", ncols=3)
    except ValueError:  # matplotlib before 3.7
        ax.legend(loc="best")
if note:
    fig.supxlabel(wrap(note, 110), x=0.01, ha="left", fontsize=8, color=GREY)
OUT.parent.mkdir(parents=True, exist_ok=True)
fig.savefig(OUT, dpi=220, bbox_inches="tight")
print(f"figure written: {OUT}")
