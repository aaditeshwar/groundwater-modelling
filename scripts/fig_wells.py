"""Paper figures from a model run: (1) measured vs modelled depth to water at sample wells; (2) measured vs predicted
summary ("static") quantities per well and per tehsil.

Usage: python scripts/fig_wells.py <run_dir> [label]   (writes docs/figures/fig_well_timeseries.png, fig_scatter.png)

Well series: measured = every campaign reading (Jan, May, Aug, Nov). Modelled = the final fit's MWS depth to water at
the end of each season (Nov, Feb, May), carried to the well as  d_well(t) = d_well(t0) + A_w (d_MWS(t) - d_MWS(t0)),
with t0 the well's first May reading in 2017-24 and A_w its fitted well factor; and, from the test with the well's tehsil
left out, the predicted seasonal changes added up from the same start. Sample wells: in each aquifer group, the well
with at least 12 seasonal changes whose tehsil-left-out error is closest to that group's median (not the best wells),
for each aquifer type (rows) and store (shallow and deep columns).
"""
import sys
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
# suffix=_kru (an argument) or FIG_SUFFIX is added to the figure file names, so a basin run does not overwrite the
# pilot figures
SUFFIX = next((a[7:] for a in sys.argv if a.startswith("suffix=")), __import__("os").environ.get("FIG_SUFFIX", ""))
sys.argv = [a for a in sys.argv if not a.startswith("suffix=")]
RUN = Path(sys.argv[1])
P = RUN / "data" / "processed"
try:  # the unit left out in the spatial test (tehsil in the pilots, district in the basin runs)
    LEFT = __import__("json").loads((RUN / "switches.json").read_text()).get("LOO_GROUP", "tehsil")
except Exception:
    LEFT = "tehsil"
FIG = ROOT / "docs" / "figures"
try:
    apply_figure_style(sizes=(9, 8, 7))  # noqa: F821
except NameError:
    plt.rcParams.update({"font.size": 9, "axes.spines.top": False, "axes.spines.right": False})

SEASON_DATE = {"season1": (1, 15), "season2": (5, 15), "season3": (8, 25), "season4": (11, 10)}
lv = pd.read_csv(ROOT / "data/interim/wells_levels_pilots.csv.gz", dtype={"station_id": str}, low_memory=False)
lv = lv[lv.season.isin(list(SEASON_DATE)) & lv.year.notna() & lv.dtw_m.notna()].copy()
lv["well"] = lv.source + ":" + lv.station_id
lv["t"] = pd.to_datetime(dict(year=lv.year, month=lv.season.map(lambda s: SEASON_DATE[s][0]),
                              day=lv.season.map(lambda s: SEASON_DATE[s][1])))
lv = lv[(lv.t >= "2017-05-01") & (lv.t <= "2025-06-30")]
sp = pd.read_csv(P / "jointw_predictions_spatial.csv.gz", dtype={"uid": str, "station_id": str})
amp = pd.read_csv(P / "jointw_amplification.csv", index_col=0)
J = pd.read_csv(P / "jointw_pilots_mws.csv.gz", dtype={"uid": str})
reg = pd.read_csv(ROOT / "data/interim/mws_regions_pilots.csv", dtype={"uid": str}).set_index("uid").subtype
END = {"K": (0, 11, 10), "R": (1, 2, 28), "Z": (1, 5, 15)}  # season end: (year offset, month, day)
J["t"] = pd.to_datetime(dict(year=J.year + J.season.map(lambda s: END[s][0]), month=J.season.map(lambda s: END[s][1]),
                             day=J.season.map(lambda s: END[s][2])))

# pick sample wells
e = sp.assign(e2=(sp.pred - sp.ddtw) ** 2).groupby(["well", "uid", "deep"]).agg(n=("e2", "size"), rmse=("e2", "mean"))
e["rmse"] = np.sqrt(e.rmse)
e = e.reset_index()
NAMES = {"alluvium": "alluvium", "basalt": "basalt", "granite_gneiss": "granite-gneiss",
         "schist_quartzite": "schist-quartzite", "sedimentary": "sedimentary"}
e["sub"] = e.uid.map(reg)
e["store"] = np.where(e.deep, "deep", "shallow")
picks = []
for sub in NAMES:
    for store in ["shallow", "deep"]:
        x = e[(e["sub"] == sub) & (e.store == store)]
        x = x[x.n >= 12] if (x.n >= 12).any() else x[x.n >= 6]
        if len(x):
            r = x.iloc[(x.rmse - x.rmse.median()).abs().argsort().iloc[0]].copy()
            r["group"] = f"{NAMES[sub]}, {'deep store (bore, tube)' if store == 'deep' else 'shallow store (dug, shallow)'}"
            r["slot"] = (list(NAMES).index(sub), 0 if store == "shallow" else 1)
            picks.append(r)
picks = pd.DataFrame(picks).reset_index(drop=True)
print(picks[["group", "well", "n", "rmse"]].round(2).to_string())

# only the aquifer types that have a sample well get a row (a basin may have none in alluvium)
SUBS = [s_ for s_ in NAMES if (picks.slot.map(lambda q: q[0]) == list(NAMES).index(s_)).any()]
ROW = {list(NAMES).index(s_): i for i, s_ in enumerate(SUBS)}
fig, axs = plt.subplots(len(SUBS), 2, figsize=(7.2, 2.1 * len(SUBS) + 0.8), sharex=True, squeeze=False)
for _, r in picks.iterrows():
    ax = axs[ROW[r.slot[0]], r.slot[1]]
    o = lv[lv.well == r.well].sort_values("t")
    j = J[J.uid == r.uid].sort_values("t")
    col = "dtw2" if r.deep else "dtw1"
    A = amp.A.get(r.well, 1.0)
    t0 = o[o.season == "season2"].t.min()
    d0 = o[(o.t == t0)].dtw_m.median()
    m0 = j[(j.season == "Z") & (j.t <= t0 + pd.Timedelta(days=5))]
    m_start = m0[col].iloc[-1] if len(m0) else j[col].iloc[0]
    jj = j[j.t >= t0]
    mod = d0 + A * (jj[col] - m_start)
    # both model lines are shifted so that their median equals the median reading: a single odd first reading
    # then no longer moves the whole line (the model predicts changes; the level of a well is not fitted)
    mod = mod + (o.dtw_m.median() - mod.median())
    ax.plot(jj.t, mod, color="#2171b5", lw=1.3, label="model, final fit")
    if (mod < 0).any():  # the well factor can carry the MWS level above the ground at the well: show the ground
        ax.axhline(0, color="#6B6B6B", lw=0.6, ls=":")
        ax.annotate("ground", xy=(0.01, 0), xycoords=("axes fraction", "data"), fontsize=6, color="#6B6B6B",
                    va="bottom")
    s = sp[sp.well == r.well].sort_values(["year", "span"])
    tt, dd, cur = [t0], [d0], d0
    for _, q in s.iterrows():
        t_end = pd.Timestamp(year=int(q.year), month=11, day=10) if q.span == 0 else \
            pd.Timestamp(year=int(q.year) + 1, month=5, day=15)
        if t_end <= t0:
            continue
        cur = cur + q.pred
        tt.append(t_end)
        dd.append(cur)
    dd = list(np.array(dd) + (o.dtw_m.median() - np.median(dd)))
    ax.plot(tt, dd, color="#e6550d", lw=1.0, ls="--", marker="s", ms=2.5, label=f"model, {LEFT} left out")
    ax.plot(o.t, o.dtw_m, "o", color="black", ms=3, label="measured")
    ax.invert_yaxis()
    ax.set_title(f"{sp[sp.well == r.well].tehsil.iloc[0]} (error {r.rmse:.1f} m)", loc="left", fontsize=8)
    ax.margins(x=0.02, y=0.08)
for i, sub in enumerate(SUBS):
    axs[i, 0].set_ylabel(f"{NAMES[sub][0].upper() + NAMES[sub][1:]}\ndepth to water (m)")
axs[0, 0].annotate("Shallow store (dug wells)", xy=(0.5, 1.22), xycoords="axes fraction", ha="center",
                   fontsize=9, fontweight="bold", annotation_clip=False)
axs[0, 1].annotate("Deep store (bore and tube wells)", xy=(0.5, 1.22), xycoords="axes fraction", ha="center",
                   fontsize=9, fontweight="bold")
used = {(ROW[q[0]], q[1]) for q in picks.slot}
for i in range(len(SUBS)):
    for k in range(2):
        if (i, k) not in used:
            axs[i, k].axis("off")
h, l = next(a for a in axs.flat if a.lines).get_legend_handles_labels()
fig.tight_layout(rect=(0, 0.03, 1, 0.98))
fig.legend(h, l, loc="lower center", ncol=3, fontsize=7, frameon=False)
# Shows: Measured depth to water (dots) and modelled depth (final fit, solid; tehsil left out, dashed) at one typical well per aquifer type (rows) and store (shallow left, deep right), 2017-24; depth axis inverted.
# Methods:
# 1. Measured: every campaign reading of the well (CGWB, India-WRIS, ABY), 2017-25.
# 2. Final fit: the closed-balance model's MWS depth at each season end, scaled by the well's fitted factor A.
# 3. Left out: the seasonal changes predicted with the well's tehsil (district in basin runs) excluded from the fit, added up.
# 5. Both model lines are shifted so that their median equals the median reading (changes are modelled, not a well's level).
# 4. Wells: per aquifer type and store, the well with 12+ seasonal changes (6+ where none has 12) whose tehsil-left-out error is closest to that group's median.
fig.savefig(FIG / f"fig_well_timeseries{SUFFIX}.png")
FIG_TS = fig

# ---- scatter of summary quantities
sp["obs_m"], sp["pred_m"] = sp.ddtw, sp.pred
w = sp.groupby(["well", "span", "deep"]).agg(o=("ddtw", "mean"), p=("pred", "mean"), n=("ddtw", "size")).reset_index()
w = w[w.n >= 3]
dt = pd.read_csv(ROOT / "data/processed/deep_well_trends.csv", dtype={"uid": str, "station_id": str})
dt = dt[dt.trend_pre.notna()]
z = J[J.season == "Z"].sort_values("year")
sl = z.groupby("uid").apply(lambda g: np.polyfit(g.year, g.dtw2, 1)[0] if len(g) > 2 else np.nan, include_groups=False)
dt["m"] = dt.uid.map(sl)
tt_ = dt.groupby("tehsil").agg(o=("trend_pre", "median"), m=("m", "median"), n=("uid", "size")).dropna()
tt_ = tt_[tt_.n >= 3]
# net change over the record per well (sum of changes, only wells with every span 2017-24 present)
NMIN = 12 if (sp.groupby("well").size() >= 12).sum() >= 30 else 6  # basin wells have shorter records
full = sp.groupby("well").filter(lambda g: len(g) >= NMIN and g.span.nunique() == 2)
net = full.groupby("well").agg(o=("ddtw", "sum"), p=("pred", "sum"), yrs=("year", "nunique"))
net = net.assign(o=net.o / net.yrs, p=net.p / net.yrs)

fig2, ax2 = plt.subplots(2, 2, figsize=(7.2, 6.6))


def sc(ax, x, y, title, xl, yl, c="#2171b5"):
    ax.scatter(x, y, s=6, alpha=0.45, color=c, lw=0)
    lo, hi = np.nanpercentile(np.r_[x, y], [0.5, 99.5])
    pad = 0.04 * (hi - lo)
    lo, hi = lo - pad, hi + pad
    out = int(np.sum((x < lo) | (x > hi) | (y < lo) | (y > hi)))
    ax.plot([lo, hi], [lo, hi], color="#6B6B6B", lw=0.8)
    r = np.corrcoef(x, y)[0, 1]
    rm = np.sqrt(np.mean((np.asarray(y) - np.asarray(x)) ** 2))
    ax.text(0.97, 0.03, f"r = {r:.2f}, RMSE = {rm:.2f}\nn = {len(x)}" + (f" ({out} off axes)" if out else ""),
            transform=ax.transAxes, va="bottom", ha="right", fontsize=7,
            bbox=dict(boxstyle="round,pad=0.2", fc="white", ec="none", alpha=0.85))
    ax.set_title(title, loc="left")
    ax.set_xlabel(xl)
    ax.set_ylabel(yl)
    ax.set_xlim(lo, hi)
    ax.set_ylim(lo, hi)


k = w[(w.span == 0)]
sc(ax2[0, 0], k.o.values, k.p.values, "Mean monsoon change per well", "measured (m)", f"predicted, {LEFT} left out (m)")
k = w[(w.span == 1)]
sc(ax2[0, 1], k.o.values, k.p.values, "Mean dry-season change per well", "measured (m)", f"predicted, {LEFT} left out (m)",
   c="#b2182b")
sc(ax2[1, 0], net.o.values, net.p.values, f"Net yearly change per well ({NMIN}+ changes)", "measured (m/yr)",
   f"predicted, {LEFT} left out (m/yr)", c="#4d7f3a")
sc(ax2[1, 1], tt_.o.values, tt_.m.values, "Deep-store trend per tehsil", "deep wells, 2010-24 (m/yr)",
   "model, 2017-24 (m/yr)", c="#6a51a3")
for a, l in zip(ax2.flat, "abcd"):
    try:
        panel_letter(a, l)  # noqa: F821
    except NameError:
        pass
fig2.tight_layout()
# Shows: Measured vs predicted summaries: (a) mean May-Nov change per well, (b) mean Nov-May change per well, (c) net yearly change per well, (d) deep-store trend per tehsil; 1:1 lines, r and RMSE in each panel.
# Methods:
# 1. Seasonal changes per well from the campaign wells (May, Nov), 2017-24; predictions from the joint fit with each well's tehsil left out.
# 2. (a, b) means over each well's years (wells with 3+ changes in that span); (c) sum of changes / years, wells with 12+ changes (6+ where fewer than 30 wells have 12).
# 3. (d) Theil-Sen pre-monsoon trends of deep wells 2010-24 (56), median per tehsil (3+ wells), against the slope of the model's May deep-store depth 2017-24.
fig2.savefig(FIG / f"fig_scatter{SUFFIX}.png")
FIG_SC = fig2
