"""Joint model (script 52) plus a per-well amplification: how much a well's seasonal swing exceeds the average
swing of its micro-watershed (MWS).

Why (PROCESS_FLOW §5 item 14): in scripts 49 and 52 the rain-recharge factor sits at 1.4-5x the CGWB value, and the
wells fall far more in the dry season than any pumping estimate explains. A likely reason is that observation wells
are not average points of their MWS: dug wells sit in valleys and near drainage lines, where the water table is
shallow, rises fast in the monsoon and drains fast after it, and village wells sit where pumping is dense. So the
model is asked to predict the MWS-average change (what U1 needs), and a separate factor A_w maps it to the well:

    observed change at well w  ~  A_w x (model change of its MWS store)
    log A_w = b[class] . x_w + u_w
      x_w : 1, dug well (0/1), log well depth (missing -> class median), position in the MWS
            (distance to the MWS edge / sqrt(MWS area)), log(1 + number of MWS upstream)
      u_w : the well's own deviation, shrunk towards b . x_w by n_w / (n_w + 6) (n_w = its observed changes)

Fitting alternates (3 rounds): fit the balance and source weights with A fixed; then, from the fitted changes,
take each well's least-squares scale s_w = sum(p o) / sum(p p) (clipped 0.2-5), regress log s_w on x_w per class
(weighted by n_w), and set A_w from the shrunk deviation.
Tests as in 52: temporal (fit 2017-21, test 2022-24; A_w from the training years) and leave one tehsil out
(wells of the left-out tehsil get the covariate part b . x_w only, with b fitted without them).
Point elevation and distance to drainage at each well would be better covariates; they are not served by the
CoRE API at points, so they are left for later.

Outputs: data/processed/jointw_validation.csv, jointw_weights.csv, jointw_params.csv, jointw_amplification.csv,
         jointw_amp_coefs.csv, jointw_pilots_mws.csv.gz, jointw_predictions_spatial.csv.gz
Anchor : with ANCHOR=recharge (default) the rain-recharge factor is fixed at 1 (CGWB block estimate) and A_w is
         allowed 0.1-10; ANCHOR=none fits it (bounds 0.2-5) as in the first run.
Usage  : [ANCHOR=recharge|none] python scripts/53_joint_wells.py [repo_root] [--quick]
"""
import ast
import importlib.util
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.optimize import least_squares

ROOT = Path(sys.argv[1]) if len(sys.argv) > 1 and not sys.argv[1].startswith("--") else \
    Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("j52", ROOT / "scripts" / "52_joint_model.py")
j52 = importlib.util.module_from_spec(spec)
argv = list(sys.argv)
spec.loader.exec_module(j52)
sys.argv = argv
b49 = j52.b49
P, I = b49.P, b49.I
ROUNDS = 2 if b49.QUICK else 3
# ANCHOR=recharge (environment; agreed 2026-12-20): MWS rain recharge held at the CGWB block estimate (factor a = 1,
# not fitted), so the wells' extra swing goes into the well amplification A_w. ANCHOR=none fits a as in 52.
ANCHOR = __import__("os").environ.get("ANCHOR", "recharge")
A_MIN, A_MAX = (0.1, 10.0) if ANCHOR == "recharge" else (0.2, 5.0)
if ANCHOR == "recharge":
    for _c in b49.USED:
        if "a" in b49.USED[_c]:
            b49.USED[_c].remove("a")
K_SHRINK = float(__import__("os").environ.get("K_SHRINK", "6") or 6)  # 2026-12-24: smaller = less shrinkage of A_w
COV = ["dug", "log_depth", "edge_pos", "log_upstream"]
# 2026-12-20 (Karera left out failed at 13 m): AMP_REGION=1 gives log A a region intercept, shrunk to the class
# intercept (ridge 2), so a tehsil left out inherits the typical amplitude of the other tehsils in its region;
# AMP_EXTRA=thickness adds log Pelletier soil + sediment thickness (3 x 3 cells, ~3 km) at the well (09g).
AMP_REGION = __import__("os").environ.get("AMP_REGION", "1") == "1"
# AMP_FIT=cycle (2026-12-27): how a well's own factor A is estimated. Default "ls": the least-squares slope through
# the origin of observed on modelled changes, all years. WHY another: with districts left out the model's mean
# seasonal change is 40-63% of the observed one at MWS level and A (median 0.6) shrinks it again, so the model loses
# to "the mean change of the season" (99d benchmark). A least-squares slope is pulled toward zero when the predictor
# is noisy from year to year (its anomalies correlate 0.2 with the observed ones). "cycle" takes the slope on the
# well's MEAN change per season instead (kharif, rabi + summer): the seasonal cycle is far less noisy than single
# years, so the factor is the ratio of observed to modelled swing and not a noise-shrunk one.
AMP_FIT = __import__("os").environ.get("AMP_FIT", "ls")
AMP_EXTRA = __import__("os").environ.get("AMP_EXTRA", "thickness")
EXTRA = set(AMP_EXTRA.split(","))
if "thickness" in EXTRA:
    COV = COV + ["log_thick"]
# AMP_EXTRA=...,landscape adds MWS covariates from 09i (log drainage density, valley, ridge + slope shares,
# share draining to stream order >= 4, forest share, canal) to the well factor.
LAND = ["log_drain", "valley", "ridge_slope", "hi_order", "forest", "canal"]
if "landscape" in EXTRA:
    COV = COV + LAND
# AMP_EXTRA=...,terrain (2026-12-25, plan A2b): the well's own CoRE terrain class (09t, mode of the 3 x 3 cells) as a
# plain / not-plain indicator on the well factor: wells on ridges, slopes and valleys see a different swing from the
# MWS average (WELL Labs, Jalna). 87% of KRU's wells are on plains, so one indicator, not one per group.
if "terrain" in EXTRA:
    COV = COV + ["non_plain"]
# K_COV=terrain (2026-12-25, plan A2b): same, with the MWS's ridge + slope share from the CoRE terrain raster (09t).
# K_COV=uztc (2026-12-21): same, with -log GloFAS v4 UZTC (mws_glofas_pilots.csv) as the covariate.
# K_COV=drainage (2026-12-20): natural-discharge rate k varies within a region with drainage density,
# k = k_region x exp(b[class] x z(log drainage density)), b fitted with prior N(0, 0.5), capped at k's bound.
K_COV = __import__("os").environ.get("K_COV", "none")


def upstream_counts(uids):
    c = pd.read_csv(I / "mws_connectivity.csv.gz", dtype={"uid": str})
    up = {}
    for u, s in zip(c.uid, c.upstream):
        try:
            up[u] = [str(x) for x in ast.literal_eval(s)] if isinstance(s, str) else []
        except (ValueError, SyntaxError):
            up[u] = []
    memo = {}

    def anc(u, depth=0):
        if u in memo:
            return memo[u]
        if depth > 2000:
            return set()
        out = set()
        for v in up.get(u, []):
            if v != u:
                out.add(v)
                out |= anc(v, depth + 1)
        memo[u] = out
        return out
    sys.setrecursionlimit(10000)
    return pd.Series({u: len(anc(u)) if u in up else np.nan for u in uids})


def well_covariates(D):
    w = pd.read_csv(I / "wells_mws_pilots.csv", dtype={"station_id": str, "uid": str})
    w["well"] = w.source + ":" + w.station_id
    jw = D.ob[D.ob.source == "jaldoot"].drop_duplicates("well")
    if len(jw):  # Jaldoot wells are open dug wells; depth and position in the MWS unknown (filled below)
        w = pd.concat([w, pd.DataFrame(dict(source="jaldoot", station_id=jw.station_id.values, uid=jw.uid.values,
                                            well_type="Dug Well", well=jw.well.values))], ignore_index=True)
    if b49.TELE_DEEP:  # telemetric deep wells (09m): type and depth known; position and thickness filled below
        tw = pd.read_csv(I / "wells_tele_deep_pilots.csv.gz", dtype={"station_id": str, "uid": str}) \
            .drop_duplicates("station_id")
        tw["well"] = tw.source + ":" + tw.station_id
        tw["well_type"] = tw.well_type.fillna("Bore Well")
        w = pd.concat([w, tw[["source", "station_id", "uid", "well_type", "well_depth_m", "well"]]], ignore_index=True)
    w = w[w.well.isin(D.ob.well)].drop_duplicates("well").set_index("well")
    w["dug"] = w.well_type.fillna("").str.lower().str.contains("dug").astype(float)
    w["log_depth"] = np.log(w.well_depth_m.clip(lower=2))
    area = pd.Series(D.area, index=D.uids)
    w["edge_pos"] = w.dist_to_edge_m / np.sqrt(w.uid.map(area) * 1e4)
    upc = upstream_counts(D.uids)
    w["log_upstream"] = np.log1p(w.uid.map(upc))
    w["cls"] = w.uid.map(pd.Series(D.cls, index=D.uids))
    w["region"] = w.uid.map(pd.Series(D.region, index=D.uids))
    if "landscape" in EXTRA:
        mc = pd.read_csv(I / "mws_covariates_pilots.csv", dtype={"uid": str}).set_index("uid")
        mm = mc.reindex(w.uid)
        w["log_drain"] = np.log(mm.drain_density.clip(lower=0.1)).values
        w["valley"] = mm.valley.values
        w["ridge_slope"] = (mm.ridge.fillna(0) + mm.slope.fillna(0)).values
        w["hi_order"] = mm.hi_order_share.values
        w["forest"] = mm.forest_share.values
        w["canal"] = mm.canal.values
    if "thickness" in EXTRA:
        pc = pd.read_csv(I / "wells_point_covariates.csv", dtype={"station_id": str})
        pc["well"] = pc.source + ":" + pc.station_id
        th = pd.Series(w.index.map(pc.drop_duplicates("well").set_index("well").thick_avg_m_3x3), index=w.index)
        w["log_thick"] = np.log(th.astype(float).clip(lower=0.5))
    if "terrain" in EXTRA:
        tc = pd.read_csv(I / "wells_terrain_class.csv", dtype={"station_id": str})
        tc["well"] = tc.source + ":" + tc.station_id
        cl = pd.Series(w.index.map(tc.drop_duplicates("well").set_index("well")["class"]), index=w.index)
        w["non_plain"] = np.where(cl.isna() | (cl == 0), np.nan, (cl != 5).astype(float))
    for c in COV:
        w[c] = w[c].fillna(w.groupby("cls")[c].transform("median")).fillna(w[c].median())
    ref = w[~w.source.isin(["jaldoot", "indiawris_tele"])]
    stats = {c: (ref[c].mean(), ref[c].std() or 1.0) for c in COV}
    for c in COV:
        w[c + "_z"] = (w[c] - stats[c][0]) / stats[c][1]
    print("upstream counts known for %.0f%% of pilot MWS" % (100 * upc.notna().mean()))
    return w


def setup_kcov(D):
    D.n_lam = len(D.lab)
    D.zdd = np.zeros(D.n)
    if K_COV == "drainage":
        mc = pd.read_csv(I / "mws_covariates_pilots.csv", dtype={"uid": str}).set_index("uid")
        v = np.log(mc.drain_density.reindex(D.uids).clip(lower=0.1)).values
        D.zdd = np.nan_to_num((v - np.nanmean(v)) / np.nanstd(v))
        D.z0_all = np.concatenate([D.z0_all, [0.0, 0.0]])
    elif K_COV == "terrain":
        # share of the MWS on ridges and slopes (CoRE terrain, 09t/09i): ridges drain faster (WELL Labs, Jalna)
        tt = pd.read_csv(I / "mws_terrain_classes.csv", dtype={"uid": str}).set_index("uid")
        rs = [f"share_{c}" for c in (3, 7, 10, 11, 6, 8)]
        v = tt.reindex(D.uids)[rs].sum(axis=1).values
        D.zdd = np.nan_to_num((v - np.nanmean(v)) / np.nanstd(v))
        D.z0_all = np.concatenate([D.z0_all, [0.0, 0.0]])
    elif K_COV == "uztc":
        # GloFAS v4 upper-zone time constant (days) at the MWS centroid: a shorter time constant, faster drainage
        g = pd.read_csv(I / "mws_glofas_pilots.csv", dtype={"uid": str}).set_index("uid")
        v = -np.log(g.UZTC.reindex(D.uids).clip(lower=0.5)).values
        D.zdd = np.nan_to_num((v - np.nanmean(v)) / np.nanstd(v))
        D.z0_all = np.concatenate([D.z0_all, [0.0, 0.0]])
    return D


# K_RE=tehsil|gauge (2026-12-24, methodology §12.6): the drainage coefficient k varies around its regional value by
# group, k_i = k_region x exp(u_g), with a prior u_g ~ N(0, K_RE_SD) (default 0.5, about x/÷1.65). In the KRU runs the
# wells and the gauges pulled the regional drainage terms apart (E2 vs E2w3): one value per region cannot match both.
#   tehsil: one u per tehsil with wells; MWS in tehsils without wells keep the regional k. A tehsil left out in the
#           spatial test has its u reset to 0 before the refit, so its own wells never inform it.
#   gauge:  one u per incremental gauge catchment (each MWS goes to the smallest catchment of a target gauge that holds
#           it); MWS above no target gauge keep the regional k. These u are set by the gauges with the wells.
K_RE = _os_re = __import__("os").environ.get("K_RE", "none")
K_RE_SD = float(__import__("os").environ.get("K_RE_SD", "0.5"))


def setup_kre(D):
    D.n_kc = len(D.z0_all) - D.n_phys - D.n_lam  # covariate coefficients on k (K_COV), 0 or 2
    D.kgrp, D.kre_names = np.full(D.n, -1), []
    if K_RE == "tehsil":
        tw = sorted(set(D.ob.tehsil[D.ob.source != "jaldoot"]))
        pos = {t: j for j, t in enumerate(tw)}
        D.kgrp = np.array([pos.get(t, -1) for t in D.tehsil])
        D.kre_names = tw
    elif K_RE == "gauge":
        gs = [(A, name, idx) for name, idx, A, _ in getattr(D, "sf", [])
              if len(getattr(D, "sf_obs", [])) and (D.sf_obs.gauge == name).any()]
        best = np.full(D.n, np.inf)
        for j, (A, name, idx) in enumerate(sorted(gs)):
            D.kre_names.append(name)
            take = idx[A < best[idx]]
            D.kgrp[take], best[take] = j, A
    elif K_RE != "none":
        raise SystemExit(f"K_RE={K_RE}: use tehsil, gauge or none")
    D.z0_all = np.concatenate([D.z0_all, np.zeros(len(D.kre_names))])
    if D.kre_names:
        n = np.bincount(D.kgrp[D.kgrp >= 0], minlength=len(D.kre_names))
        print(f"k group effects ({K_RE}, prior sd {K_RE_SD}): {len(D.kre_names)} groups, MWS per group "
              f"{n.min()}-{n.max()}, {np.mean(D.kgrp >= 0):.0%} of MWS in a group", flush=True)
    return D


def kre_reset(D, z, tehsils):
    """zero the k effects of left-out tehsils (K_RE=tehsil) so the spatial refit starts without their wells' fit"""
    if K_RE != "tehsil":
        return z
    z = z.copy()
    for t in tehsils:
        if t in D.kre_names:
            z[D.n_phys + D.n_lam + D.n_kc + D.kre_names.index(t)] = 0.0
    return z


def split(D, z):
    return z[:D.n_phys], z[D.n_phys:D.n_phys + D.n_lam], z[D.n_phys + D.n_lam:]


def params(D, zp, zk):
    p = b49.params_per_mws(D, zp)
    nkc = getattr(D, "n_kc", len(zk))
    hi = b49.BOUNDS["hard_rock"]["k"][1]
    if nkc:
        p["k"] = np.clip(p["k"] * np.exp(np.where(D.cls == "hard_rock", zk[1], zk[0]) * D.zdd), 0, hi)
    u = np.asarray(zk[nkc:])
    if len(u):
        g = getattr(D, "kgrp", None)
        p["k"] = np.clip(p["k"] * np.exp(np.where(g >= 0, u[np.maximum(g, 0)], 0.0)), 0, hi)
    return p


def run(D, z):
    zp, zl, zk = split(D, z)
    j52.apply_withdrawal(D, zl)
    return b49.simulate(D, params(D, zp, zk))


# DEEP_TREND=1 (2026-12-21, BALANCE_PROCESS_FLOW open item 3): the deep wells' long-term trend constrains the model's
# deep store. Per region, the model's mean yearly change in deep-store depth (median over MWS with deep wells) is held
# to the median pre-monsoon trend of the deep wells (56, Theil-Sen, 2010-24), with a standard error of
# 0.5 m/yr / sqrt(number of wells). Before this, leakage was free and the deep store gained 13 mm a year while the deep
# wells declined.
DEEP_TREND = __import__("os").environ.get("DEEP_TREND", "0") == "1"
# DEEP_TREND_W=<x> (30 Dec 2026, upper Mahanadi): multiplies the weight of the deep-trend target. With weight 1 the fit
# overrode it there (measured trend flat over 258 wells of sedimentary rock, modelled deep level rising 0.65 m a year,
# about 20 standard errors off) because the term is small beside the well residuals. Default 1.
DEEP_TREND_W = float(__import__("os").environ.get("DEEP_TREND_W", "1"))


def deep_targets(D, exclude=None, quiet=False):
    """exclude: a tehsil left out, whose deep wells must not inform its own test"""
    t = pd.read_csv(P / "deep_well_trends.csv", dtype={"uid": str, "station_id": str})
    ex = set([exclude] if isinstance(exclude, str) else (exclude or []))
    t = t[t.trend_pre.notna() & t.uid.isin(D.ix) & ~t.tehsil.isin(ex)]
    t["r"] = t.uid.map(lambda u: D.region[D.ix[u]])
    g = t.groupby("r").agg(obs=("trend_pre", "median"), n=("trend_pre", "size"),
                           idx=("uid", lambda u: sorted(set(D.ix[x] for x in u))))
    g = g[g.n >= 5]
    D.deep_t = [(r, row.obs, DEEP_TREND_W * np.sqrt(row.n) / 0.5, np.array(row.idx)) for r, row in g.iterrows()]
    if not quiet:
        print("deep-trend targets (m/yr, + = deepening):",
              {r: (round(o, 2), int(g.loc[r, "n"])) for r, o, _, _ in D.deep_t})


# SHALLOW_TREND=1 (2026-12-25, plan A5): as DEEP_TREND, for the shallow store: per region, the model's mean yearly
# change in shallow-store depth (median over the MWS with shallow wells) is held to the median trend of those wells'
# May (pre-monsoon) depths over the fit years (Theil-Sen, wells with at least 5 Mays), standard error 0.5 m/yr /
# sqrt(wells). Why: the wells are fitted as seasonal changes reset each May and November, so a steady drift in storage
# costs them nothing; the model gained 70-160 mm a year of storage where GRACE shows 34 (E5scr, E7b-E7g).
SHALLOW_TREND = __import__("os").environ.get("SHALLOW_TREND", "0") == "1"


def shallow_targets(D, exclude=None, quiet=False):
    from scipy.stats import theilslopes
    o = D.lev_obs
    o = o[(o.after == "Z") & (~o.deep.astype(bool)) & o.uid.isin(D.ix) & o.year_end.isin(b49.YEARS)]
    ex = set([exclude] if isinstance(exclude, str) else (exclude or []))
    rows = []
    for (src, sid, u), x in o.groupby(["source", "station_id", "uid"]):
        x = x.dropna(subset=["dtw_m"]).drop_duplicates("year_end")
        if len(x) >= 5 and D.tehsil[D.ix[u]] not in ex:
            rows.append(dict(uid=u, trend=theilslopes(x.dtw_m.values, x.year_end.values)[0]))
    t = pd.DataFrame(rows)
    D.shallow_t = []
    if not len(t):
        return
    t["r"] = t.uid.map(lambda u: D.region[D.ix[u]])
    g = t.groupby("r").agg(obs=("trend", "median"), n=("trend", "size"),
                           idx=("uid", lambda u: sorted(set(D.ix[x] for x in u))))
    g = g[g.n >= 5]
    D.shallow_t = [(r, row.obs, np.sqrt(row.n) / 0.5, np.array(row.idx)) for r, row in g.iterrows()]
    if not quiet:
        print("shallow-trend targets (m/yr, + = deepening):",
              {r: (round(o_, 2), int(g.loc[r, "n"])) for r, o_, _, _ in D.shallow_t})


# STREAMFLOW=<w> (2026-12-24, methodology §12.3): river baseflow at CWC gauges as a second target. For each gauge with
# at most GAUGE_MAX_DAMS of its catchment above dams (81), the modelled baseflow in a season is the area-weighted mean
# drainage D of the model MWS upstream of it (86 graph, gauge MWS included); the observed one is the Lyne-Hollick
# baseflow (87) summed over the season, as mm over the gauge's catchment, where at least 90% of the season's days are
# measured. Residual w x (log(model + 1 mm) - log(obs + 1 mm)), seasons SF_SEASONS (default R,Z: dry season, little
# runoff, little reservoir release). With STREAMFLOW unset or 0 the gauges are still scored, not fitted.
_os = __import__("os")
SF_W = float(_os.environ.get("STREAMFLOW", "0") or 0)
SF_SEASONS = [ "KRZ".index(x) for x in _os.environ.get("SF_SEASONS", "R,Z").split(",")]
GAUGE_MAX_DAMS = float(_os.environ.get("GAUGE_MAX_DAMS", "0.31"))
BASIN = _os.environ.get("BASIN", "04")
SF_EPS = 1.0
# GAUGE_SCREEN=1 (2026-12-24, Figure 8 review): CWC series at some gauges switch between exactly 0 and large flows in
# the monsoon (001/002-UKDPUNE: 0 on 28% of August days, otherwise >= 59 m3/s), the mark of regulated releases or
# low flows booked as 0, not of a river drying. A gauge is dropped as regulated when more than 10% of its measured
# Jul-Sep days are 0 and the 5th percentile of its non-zero Jul-Sep flows is above a tenth of their median (no low
# flows between 0 and the releases). At the gauges kept, runs of 3 or more zero days in Jul-Sep count as missing.
# GAUGE_SCREEN=2 (2026-12-25, plan A11): as 1, and zeros of a closed station count as missing in every month. CWC
# "seasonal" stations (003 Samdoli, 007 Sadalga, also 040 Targaon) stop observing after the monsoon and the record
# holds 0 from then to the next June: the flow goes from tens of m3/s to exactly 0 overnight, often on a month end,
# with no low flows between. A run of 3 or more zero days whose last flow before it was at or above 5% of the gauge's
# median positive flow (no recession into the zero), or that opens the record, is set to missing; a river that dries
# passes through low flows first and is kept as 0. (A first rule on the gauge's 10th percentile missed most cases:
# at stations that record only the monsoon that percentile is 9-21 m3/s.)
GAUGE_SCREEN_LVL = int(_os.environ.get("GAUGE_SCREEN", "0") or 0)
GAUGE_SCREEN = GAUGE_SCREEN_LVL >= 1


def closed_zero(b):
    """mask (aligned to b, sorted by gauge and date) of zero days in runs that start without a recession"""
    z = b.q_m3s == 0
    run_id = ((z != z.shift()) | (b.gauge != b.gauge.shift())).cumsum()
    run_len = z.groupby(run_id).transform("sum")
    last_pos = b.q_m3s.where(b.q_m3s > 0).groupby(b.gauge).ffill()
    med = b.q_m3s.where(b.q_m3s > 0).groupby(b.gauge).transform("median")
    return z & (run_len >= 3) & (last_pos.isna() | (last_pos >= 0.05 * med))


def screen_gauges(b):
    """returns (set of regulated gauges, b with monsoon zero runs set to missing)"""
    reg = set()
    mon = b.date.dt.month.between(7, 9) & b.q_m3s.notna()
    for gname, x in b[mon].groupby("gauge"):
        nz = x.q_m3s[x.q_m3s > 0]
        if len(x) >= 30 and (x.q_m3s == 0).mean() > 0.10 and len(nz) >= 10 and \
                nz.quantile(0.05) > 0.1 * nz.median():
            reg.add(gname)
    b = b.sort_values(["gauge", "date"]).copy()
    z = (b.q_m3s == 0) & b.date.dt.month.between(7, 9)
    run_id = (z != z.shift()).cumsum()
    run_len = z.groupby([b.gauge, run_id]).transform("sum")
    b.loc[z & (run_len >= 3), "bf_lh"] = np.nan
    if GAUGE_SCREEN_LVL >= 2:
        cz = closed_zero(b)
        b.loc[cz, "bf_lh"] = np.nan
        print(f"gauge screen 2: {int(cz.sum())} closed-station zero days set to missing "
              f"({cz.sum() / max((b.q_m3s == 0).sum(), 1):.0%} of all zero days)", flush=True)
    return reg, b


def setup_streamflow(D):
    """D.sf: list of (gauge, upstream MWS index array, catchment km2); D.sf_obs: DataFrame gauge, gi, yi, s, obs_mm"""
    D.sf, D.dis_store = [], None
    fg, fl, fb = (I / f"basin_{BASIN}_gauges_mws.csv", I / f"basin_{BASIN}_mws_links_rw.csv",
                  I / f"basin_{BASIN}_baseflow_daily.csv.gz")
    if not (fg.exists() and fl.exists() and fb.exists()):
        return D
    g = pd.read_csv(fg, dtype={"uid": str})
    g = g[(g.share_above_dams <= GAUGE_MAX_DAMS) & (g.flag == "ok")].reset_index(drop=True)
    lk = pd.read_csv(fl, dtype=str).fillna("")
    fc = I / "mws_connectivity.csv.gz"  # 2026-12-24 (plan A1): the graph the model routes with (91 --dataset)
    if fc.exists():
        lk = pd.read_csv(fc, dtype=str, usecols=["uid", "downstream"]).fillna("")
    ups = lk[lk.downstream != ""].groupby("downstream").uid.apply(list).to_dict()

    def upset(u):
        out, st = {u}, [u]
        while st:
            for v in ups.get(st.pop(), []):
                if v not in out:
                    out.add(v)
                    st.append(v)
        return out
    b = pd.read_csv(fb, parse_dates=["date"])
    if GAUGE_SCREEN and "q_m3s" in b:
        reg, b = screen_gauges(b)
        g = g[~g.stationCode.isin(reg)].reset_index(drop=True)
        print(f"gauge screen: dropped as regulated {sorted(reg)}", flush=True)
    b["wy"] = np.where(b.date.dt.month >= 6, b.date.dt.year, b.date.dt.year - 1)
    m = b.date.dt.month
    b["s"] = np.where(m.between(6, 10), 0, np.where((m >= 11) | (m <= 2), 1, 2))
    rows = []
    for r in g.itertuples():
        U = upset(r.uid)
        idx = np.array(sorted(D.ix[u] for u in U if u in D.ix))
        A = r.raster_catch_km2 if np.isfinite(r.raster_catch_km2) else r.drainage_km2
        cov = D.area[idx].sum() / 100 / A if len(idx) else 0.0
        if cov < 0.5:  # gauge mostly outside the model's MWS (another sub-basin, or mostly built-up)
            continue
        gi = len(D.sf)
        D.sf.append((r.stationCode, idx, A, cov))
        bb = b[b.gauge == r.stationCode]
        for (wy, s), x in bb.groupby(["wy", "s"]):
            if wy not in b49.YEARS or s not in SF_SEASONS:
                continue
            ok = x.bf_lh.notna()
            if ok.sum() < 0.9 * b49.DAYS[s]:
                continue
            rows.append(dict(gauge=r.stationCode, gi=gi, yi=b49.YEARS.index(wy), s=s,
                             obs_mm=x.bf_lh[ok].mean() * b49.DAYS[s] * 86.4 / A))
    D.sf_obs = pd.DataFrame(rows)
    D.dis_store = np.zeros((D.n, len(b49.YEARS), 3))
    print(f"streamflow: {len(D.sf)} gauges (<= {GAUGE_MAX_DAMS:.0%} above dams), {len(D.sf_obs)} gauge-seasons; "
          f"weight {SF_W}; model MWS cover of each catchment: " +
          ", ".join(f"{gname} {cov:.0%}" for gname, _, _, cov in D.sf), flush=True)
    return D


def sf_model(D):
    """modelled baseflow (mm over the gauge catchment) for each row of D.sf_obs, from D.dis_store"""
    if not len(getattr(D, "sf_obs", [])):
        return np.array([])
    out = np.empty(len(D.sf_obs))
    for gi, (_, idx, _, _) in enumerate(D.sf):
        sel = (D.sf_obs.gi == gi).values
        if not sel.any():
            continue
        a = D.area[idx]
        v = (D.dis_store[idx] * a[:, None, None]).sum(axis=0) / a.sum()  # years x seasons, mm
        out[sel] = v[D.sf_obs.yi.values[sel], D.sf_obs.s.values[sel]]
    return out


# STAGE1=<file> (2026-12-25, plan A5, stage 2): a soft prior on the modelled drainage above large nodes, from the
# stage-1 model (98_stage1.py, trained on the screened Krishna gauges outside the stage-2 set): one residual per node
# and season, (log(modelled drainage above the node, mm/day + 0.01) - stage-1 mean) / sigma, times sqrt(STAGE1_W).
# STAGE1_SIGMA overrides the file's sigma (the stage-1 errors at the KRU gauges were larger than its own leave-one-
# gauge-out errors, 1.9 against 1.0-1.3, so 1.9 is the honest spread). STAGE1_SEASONS: default R,Z as the gauges.
STAGE1 = _os.environ.get("STAGE1", "")
STAGE1_W = float(_os.environ.get("STAGE1_W", "1") or 1)
STAGE1_SIGMA = float(_os.environ.get("STAGE1_SIGMA", "0") or 0)
STAGE1_SEASONS = ["KRZ".index(x) for x in _os.environ.get("STAGE1_SEASONS", "R,Z").split(",")]


def setup_stage1(D):
    D.s1 = None
    if not STAGE1:
        return D
    f1 = Path(STAGE1) if Path(STAGE1).is_absolute() else I / STAGE1  # a bare name is read from data/interim
    pr = pd.read_csv(f1, dtype={"uid": str})
    pr = pr[pr.uid.isin(D.ix) & pr.year.isin(b49.YEARS)]
    pr["s"] = pr.season.map({"K": 0, "R": 1, "Z": 2})
    pr = pr[pr.s.isin(STAGE1_SEASONS)]
    lk = pd.read_csv(I / "mws_connectivity.csv.gz", dtype=str, usecols=["uid", "downstream"]).fillna("")
    ups = lk[lk.downstream != ""].groupby("downstream").uid.apply(list).to_dict()

    def upset(u):
        out, st = {u}, [u]
        while st:
            for v in ups.get(st.pop(), []):
                if v not in out:
                    out.add(v)
                    st.append(v)
        return out
    nodes = {}
    for u in pr.uid.unique():
        idx = np.array(sorted(D.ix[v] for v in upset(u) if v in D.ix))
        nodes[u] = idx
    sig = np.full(len(pr), STAGE1_SIGMA) if STAGE1_SIGMA > 0 else pr.sigma_log.values
    D.s1 = dict(idx=[nodes[u] for u in pr.uid], yi=pr.year.map(b49.YEARS.index).values, s=pr.s.values,
                mean=pr.mean_log.values, sig=sig)
    if getattr(D, "dis_store", None) is None:
        D.dis_store = np.zeros((D.n, len(b49.YEARS), 3))
    print(f"stage-1 prior: {pr.uid.nunique()} nodes, {len(pr)} node-seasons, sigma {np.median(sig):.2f}, "
          f"weight {STAGE1_W}", flush=True)
    return D


# GRACE=<file> (2026-12-25, plan A5): the sub-basin's yearly change in total water storage from GRACE (99, May to
# May, mm) as a soft constraint on the model's net yearly groundwater change, area-weighted over all MWS:
# (model - GRACE) / GRACE_SIGMA x sqrt(GRACE_W). GRACE also holds the large reservoirs and soil moisture differences
# between Mays, so GRACE_SIGMA is wide (default 40 mm).
GRACE = _os.environ.get("GRACE", "")
GRACE_SIGMA = float(_os.environ.get("GRACE_SIGMA", "40") or 40)
GRACE_W = float(_os.environ.get("GRACE_W", "1") or 1)


def setup_grace(D):
    D.grace = None
    if not GRACE:
        return D
    f1 = Path(GRACE) if Path(GRACE).is_absolute() else I / GRACE
    g = pd.read_csv(f1)
    g = g[g.year.isin(b49.YEARS)]
    if _os.environ.get("GRACE_DROP", ""):  # GRACE_DROP=2021[,..] (2026-12-29): robustness, the target without these years
        g = g[~g.year.isin([int(y) for y in _os.environ["GRACE_DROP"].split(",")])]
    D.grace = dict(yi=g.year.map(b49.YEARS.index).values, obs=g.dtws_mm.values)
    print(f"GRACE: {len(g)} water years, sigma {GRACE_SIGMA} mm, weight {GRACE_W}", flush=True)
    return D


def grace_resid(D, p, dd1, dd2):
    if getattr(D, "grace", None) is None:
        return np.array([])
    hr = getattr(D, "two", D.cls == "hard_rock")   # two stores (ALLUVIUM_TWO takes in alluvium)
    rock = D.cls == "hard_rock"                    # the top zone belongs to weathered rock only
    sy2 = p["sd2"] if b49.DUAL_S2 else p["sy2"]
    dS1 = -dd1.sum(axis=2) * p["sy1"][:, None] * 1000
    if b49.SY_TOP > 0:
        # SY_TOP: the top metres of the hard-rock shallow store hold SY_TOP_MULT times the yield, so the storage
        # change of a year follows from the levels at its two ends, not from the change in level alone
        n = dd1.shape[0]
        end = (D.d1_0[:, None] + np.cumsum(dd1.reshape(n, -1), axis=1)).reshape(dd1.shape)[:, :, -1]
        start = np.concatenate([D.d1_0[:, None], end[:, :-1]], axis=1)
        mt = np.where(rock | getattr(D, "single", np.zeros(len(hr), bool)), b49.SY_TOP_MULT, 1.0)[:, None]

        def missing(z):  # water missing below the surface down to depth z, mm
            return b49.top_deficit(z, p["sy1"][:, None] * 1000, mt)
        dS1 = -(missing(end) - missing(start))
    dS = dS1 - np.where(hr[:, None], dd2.sum(axis=2) * sy2[:, None], 0.0) * 1000
    w = D.area / D.area.sum()
    mod = (dS * w[:, None]).sum(axis=0)  # mm per water year over the sub-basin
    return (mod[D.grace["yi"]] - D.grace["obs"]) / GRACE_SIGMA * np.sqrt(GRACE_W)


def s1_resid(D):
    if getattr(D, "s1", None) is None:
        return np.array([])
    s1, out = D.s1, []
    for idx, yi, s, mu, sg in zip(s1["idx"], s1["yi"], s1["s"], s1["mean"], s1["sig"]):
        a = D.area[idx]
        v = (D.dis_store[idx, yi, s] * a).sum() / a.sum() / b49.DAYS[s]  # mm/day over the node's catchment
        out.append((np.log(max(v, 0.0) + 0.01) - mu) / sg * np.sqrt(STAGE1_W))
    return np.array(out)


def sf_resid(D):
    if SF_W <= 0 or not len(getattr(D, "sf_obs", [])):
        return np.array([])
    return SF_W * (np.log(np.maximum(sf_model(D), 0) + SF_EPS) - np.log(D.sf_obs.obs_mm.values + SF_EPS))


# LEVEL_W=<w> (2026-12-27): the absolute depth to water of the shallow store, per region, season end and year. The
# wells enter the fit as seasonal changes, so a store that stands a constant 3 m too shallow costs nothing: in E20f2
# the model's November level at the open-well MWS had a median of 0 m (at the surface in 52% of well MWS-years)
# against 3.3 m measured, with rain recharge at twice the CGWB figure in every hard-rock region. Term: for each
# region, water year and season end (November = end of K, May = end of Z) with at least LEVEL_MIN well MWS, the
# median modelled depth over those MWS minus the median measured depth (per MWS the median of its open wells),
# divided by LEVEL_SIGMA (default 1 m; single wells differ from the MWS mean by more, the regional median by less),
# times sqrt(LEVEL_W). Off (0) by default.
LEVEL_W = float(_os.environ.get("LEVEL_W", "0") or 0)
LEVEL_SIGMA = float(_os.environ.get("LEVEL_SIGMA", "1") or 1)
LEVEL_MIN = int(_os.environ.get("LEVEL_MIN", "5") or 5)


def level_targets(D, exclude=None, quiet=False, last_year=None):
    """last_year: only levels up to that water year (the temporal test fits 2017-21 and must not see later levels)"""
    o = D.lev_obs
    if last_year is not None:
        o = o[o.year_end <= last_year]
    yi = {y: k for k, y in enumerate(b49.YEARS)}
    o = o[o.after.isin(["K", "Z"]) & (~o.deep.astype(bool)) & o.uid.isin(D.ix) & o.year_end.isin(b49.YEARS)]
    ex = set([exclude] if isinstance(exclude, str) else (exclude or []))
    o = o[~o.uid.map(lambda u: D.tehsil[D.ix[u]]).isin(ex)].dropna(subset=["dtw_m"])
    D.level_t = []
    if not len(o):
        return
    m = o.groupby(["uid", "year_end", "after"]).dtw_m.median().reset_index()
    m["r"] = m.uid.map(lambda u: D.region[D.ix[u]])
    w = np.sqrt(LEVEL_W) / LEVEL_SIGMA
    for (r, y, af), g in m.groupby(["r", "year_end", "after"]):
        if len(g) >= LEVEL_MIN:
            D.level_t.append((r, yi[y], 0 if af == "K" else 2, float(g.dtw_m.median()), w,
                              np.array([D.ix[u] for u in g.uid])))
    if not quiet:
        print(f"LEVEL: {len(D.level_t)} region-season levels (at least {LEVEL_MIN} well MWS each), sigma "
              f"{LEVEL_SIGMA} m, weight {LEVEL_W}; measured median {np.median([t[3] for t in D.level_t]):.2f} m",
              flush=True)


def level_resid(D, dd1):
    if LEVEL_W <= 0 or not len(getattr(D, "level_t", [])):
        return np.array([])
    n = dd1.shape[0]
    lev = D.d1_0[:, None] + np.cumsum(dd1.reshape(n, -1), axis=1)
    lev = lev.reshape(dd1.shape)
    return np.array([(np.median(lev[ix, y, s_]) - obs) * w for _, y, s_, obs, w, ix in D.level_t])


def resid(z, D, ob, A):
    zp, zl, zk = split(D, z)
    j52.apply_withdrawal(D, zl)
    p = params(D, zp, zk)
    dd1, dd2, _ = b49.simulate(D, p)
    r = (b49.predict_obs(D, ob, dd1, dd2) * A - ob.ddtw.values) * np.where(ob.deep.values, np.sqrt(b49.DEEP_WEIGHT), 1.0) * np.sqrt(ob.wt.values)
    pen = list((zp - D.zprior) / D.zsig)
    lam = j52.LMAX / (1 + np.exp(-zl))
    pen2 = [(l - j52.PRIOR_L[k]) / j52.sd_l(k) for (k, _), l in zip(D.lab, lam)]
    nkc = getattr(D, "n_kc", len(zk))
    pen3 = list(np.asarray(zk[:nkc]) / 0.5) + list(np.asarray(zk[nkc:]) / K_RE_SD)
    pen4 = []
    if DEEP_TREND:
        _sg = getattr(D, "single", None)  # one-store MWS (SINGLE_STORE): the deep wells' trend is held against the one store
        _d = dd2 if _sg is None or not _sg.any() else np.where(_sg[:, None, None], dd1, dd2)
        yr = _d.sum(axis=2).mean(axis=1)
        pen4 = [(np.median(yr[ix]) - obs) * w for _, obs, w, ix in D.deep_t]
    if SHALLOW_TREND:
        yr1 = dd1.sum(axis=2).mean(axis=1)
        pen4 = list(pen4) + [(np.median(yr1[ix]) - obs) * w for _, obs, w, ix in getattr(D, "shallow_t", [])]
    return np.concatenate([r, np.array(pen), np.array(pen2), np.array(pen3), np.array(pen4), sf_resid(D),
                           s1_resid(D), grace_resid(D, p, dd1, dd2), level_resid(D, dd1)])


# START_SEED=<n> (2026-12-26, plan A12): the first fit starts from the usual start plus normal noise (sd START_SD,
# default 0.3, in the fitted z units), to see how far the scores and parameters depend on the start: E8l, E8n and E8o
# (GRACE weight 100, 200, 300) gave median b of 1.08, 1.80, 1.05 and k of .36 and .03, so the fits do not settle on
# one solution. MAX_NFEV=<n> overrides the cap of 50 function evaluations per fit (the fits may stop at the cap).
START_SEED = _os.environ.get("START_SEED", "")
START_SD = float(_os.environ.get("START_SD", "0.3") or 0.3)
MAX_NFEV = int(_os.environ.get("MAX_NFEV", "0") or 0)
DRAW_CAP = _os.environ.get("DRAW_CAP", "") not in ("", "0")  # no parameter drawn wider than its prior; pumping weights on their own scale
DRAW_CHECK = float(_os.environ.get("DRAW_CHECK", "0") or 0)  # 0.95: parameter draws are kept only if they fit within the noise allowance (intervals())


def fit_phys(D, ob, A, z0):
    res = least_squares(resid, z0, args=(D, ob, A), method="trf", diff_step=1e-2,
                        max_nfev=MAX_NFEV or (15 if b49.QUICK else 50))
    print(f"    fit: status {res.status} ({'stopped at the evaluation cap' if res.status == 0 else 'converged'}), "
          f"{res.nfev} evaluations, cost {res.cost:.1f}, optimality {res.optimality:.3g}", flush=True)
    return res.x


def predict(D, z, ob):
    dd1, dd2, _ = run(D, z)
    return b49.predict_obs(D, ob, dd1, dd2)


def fit_amp(W, ob, pred):
    """per-well scale -> covariate model per class -> shrunk log A per well"""
    d = pd.DataFrame({"well": ob.well.values, "o": ob.ddtw.values, "p": pred})
    d = d[ob.source.values != "jaldoot"]  # Jaldoot wells take A from the covariates only (one change each)
    if AMP_FIT == "cycle":
        d["span"] = ob.span.values[ob.source.values != "jaldoot"]
        m = d.groupby(["well", "span"]).agg(o=("o", "mean"), p=("p", "mean"), n=("o", "size")).reset_index()
        d = pd.DataFrame({"well": m.well.values, "o": m.o.values * np.sqrt(m.n.values),
                          "p": m.p.values * np.sqrt(m.n.values)})  # weighted by the readings behind each mean
        nobs = m.groupby("well").n.sum()
    g = d.groupby("well").apply(lambda x: pd.Series({"po": (x.p * x.o).sum(), "pp": (x.p ** 2).sum(), "n": len(x)}),
                                include_groups=False)
    if AMP_FIT == "cycle":
        g["n"] = nobs.reindex(g.index).values  # shrinkage and weights by the number of readings, as before
    g["s"] = (g.po / g.pp.where(g.pp > 1e-6)).clip(A_MIN, A_MAX)
    g = g.join(W[["cls", "region"] + [c + "_z" for c in COV]])
    g = g[g.s.notna()]
    g["ls"] = np.log(g.s)
    coefs = {}
    for cls, gg in g.groupby("cls"):
        regs = sorted(gg.region.dropna().unique()) if AMP_REGION else []
        X = np.column_stack([np.ones(len(gg))] + [gg[c + "_z"].values for c in COV] +
                            [(gg.region == r).astype(float).values for r in regs])
        wt = np.sqrt(gg.n.values)
        # ridge on slopes (not intercept), lambda 2; region intercepts shrunk to the class intercept, lambda 2
        R = np.diag([0.0] + [2.0] * len(COV) + [2.0] * len(regs))
        b = np.linalg.solve((X * wt[:, None] ** 2).T @ X + R, (X * wt[:, None] ** 2).T @ gg.ls.values)
        coefs[cls] = (b[:1 + len(COV)], dict(zip(regs, b[1 + len(COV):])))
    return g, coefs


def amp_values(W, g, coefs, wells, use_own=True):
    out = {}
    for w in wells:
        if w not in W.index:
            out[w] = 1.0
            continue
        x = np.r_[1.0, [W.at[w, c + "_z"] for c in COV]]
        cb = coefs.get(W.at[w, "cls"])
        base = float(x @ cb[0]) + cb[1].get(W.at[w, "region"], 0.0) if cb is not None else 0.0
        if use_own and w in g.index:
            n = g.at[w, "n"]
            base = base + n / (n + K_SHRINK) * (g.at[w, "ls"] - base)
        out[w] = float(np.exp(np.clip(base, np.log(A_MIN), np.log(A_MAX))))
    return out


def alternate(D, W, ob, z0):
    A = np.ones(len(ob))
    z = z0
    for k in range(ROUNDS):
        z = fit_phys(D, ob, A, z)
        pr = predict(D, z, ob)
        g, coefs = fit_amp(W, ob, pr)
        am = amp_values(W, g, coefs, ob.well.unique())
        A = ob.well.map(am).values
        rm = np.sqrt(np.mean((pr * A - ob.ddtw.values) ** 2))
        print(f"    round {k + 1}: rmse {rm:.2f} m, median A {np.median(A):.2f}", flush=True)
    return z, g, coefs, A


def intervals(D, z, ob, A, n_draw=40, seed=1):
    """Intervals for each unknown per MWS x year x season (CLOSED=1, plan step 6): Gauss-Newton covariance of the
    fitted parameters (Jacobian of the residuals, including the prior terms, at the final fit; error scale from the
    well residuals), n_draw parameter sets drawn from it, each simulated; 10th/50th/90th percentiles kept.
    What the intervals hold: uncertainty from the fitted parameters given the data, not from the fixed inputs
    (rain, ET, CGWB recharge, the pumping sources)."""
    f0 = resid(z, D, ob, A)
    nobs = len(ob)
    J = np.zeros((len(f0), len(z)))
    for j in range(len(z)):
        dz = np.zeros_like(z); dz[j] = 1e-2
        J[:, j] = (resid(z + dz, D, ob, A) - f0) / 1e-2
    s2 = float(np.sum(f0[:nobs] ** 2) / max(nobs - len(z), 1))
    cov = np.linalg.pinv(J.T @ J) * s2
    rng = np.random.default_rng(seed)
    shape = lambda d: d
    if DRAW_CAP:
        # DRAW_CAP=1 (2027-01-02, default off; meant to go with DRAW_CHECK). The check alone had to narrow the whole
        # proposal until enough draws passed (KRU_F1_3: to 3% of its width), which also squeezed the parameters the
        # wells do constrain. The fault sits in a few coordinates only, so those are mended instead:
        # (1) no parameter is drawn wider than its prior (a posterior cannot be wider than its prior in the linear
        #     picture; a wider spread is the flat-transform artefact): rows and columns of the covariance are scaled;
        # (2) a pumping weight is drawn on its own scale, not the logit scale: the draw's standardised deviate times
        #     the smaller of its linear spread and its prior spread, added to the fitted weight.
        sd0 = np.sqrt(np.clip(np.diag(cov), 1e-300, None))
        nkc = getattr(D, "n_kc", 0)
        nk = len(z) - D.n_phys - D.n_lam
        cap = np.concatenate([np.asarray(D.zsig, float), np.full(D.n_lam, np.inf), np.full(min(nkc, nk), 0.5),
                              np.full(max(nk - nkc, 0), K_RE_SD)])
        f = np.minimum(1.0, cap / sd0)
        cov = cov * f[:, None] * f[None, :]
        sd1 = sd0 * f
        il = np.arange(D.n_phys, D.n_phys + D.n_lam)
        lam_fit = j52.LMAX / (1 + np.exp(-z[il]))
        sd_nat = np.minimum(sd1[il] * lam_fit * (1 - lam_fit / j52.LMAX), np.array([j52.sd_l(k) for k, _ in D.lab]))
        print(f"draw cap: {int((f < 1).sum())} of {len(z)} parameters drawn no wider than their prior; pumping weights "
              f"drawn on their own scale (spread {sd_nat.min():.3f} to {sd_nat.max():.3f})", flush=True)

        def shape(d):
            d = np.array(d, float)
            u = (d[:, il] - z[il]) / np.maximum(sd1[il], 1e-12)
            q = np.clip((lam_fit + u * sd_nat) / j52.LMAX, 1e-6, 1 - 1e-6)
            d[:, il] = np.log(q / (1 - q))
            return d
    draws = shape(rng.multivariate_normal(z, cov, size=n_draw, check_valid="ignore"))
    if DRAW_CHECK > 0:
        # DRAW_CHECK=0.95 (2027-01-02, default off). The normal above is the linear picture of the fit. Where a
        # parameter sits on the flat end of its transform (a pumping weight fitted at ~0 on the logit scale) the
        # linear picture gives it a huge spread, and a draw lands at the other end of its range (weight 3, pumping
        # five times the fit; UGO_F4_1: 15 of 40 draws) although such a set fits the wells far worse. So each draw
        # is now held against the data: it is kept only if its own sum of squares (wells and priors, as fitted)
        # is within the noise allowance of the fit's, SSE(fit) + s2 x chi-square quantile (DRAW_CHECK, number of
        # parameters) - what a draw from the linear picture would satisfy with that probability. If few pass, the
        # proposal is narrowed (its scale halved, printed); the kept sets are still all inside the allowance.
        from scipy.stats import chi2
        lim = float(np.sum(f0 ** 2)) + s2 * float(chi2.ppf(DRAW_CHECK, len(z)))
        kept, tried, scale = [], 0, 1.0
        pool = draws
        while len(kept) < n_draw and tried < 60 * n_draw:
            ok0 = len(kept)
            for zd in pool:
                tried += 1
                if float(np.sum(resid(zd, D, ob, A) ** 2)) <= lim:
                    kept.append(zd)
                    if len(kept) == n_draw:
                        break
            if len(kept) < n_draw:
                if len(kept) - ok0 < max(len(pool) // 4, 1):
                    scale *= 0.5
                pool = shape(rng.multivariate_normal(z, cov * scale ** 2, size=n_draw, check_valid="ignore"))
        print(f"draw check {DRAW_CHECK}: {len(kept)} of {tried} draws kept (allowance {lim - float(np.sum(f0 ** 2)):.1f} "
              f"on a sum of squares of {float(np.sum(f0 ** 2)):.1f}); proposal scale {scale:g}", flush=True)
        if len(kept) < n_draw:  # the queries expect n_draw sets: the fit itself fills what is missing (no spread added)
            print(f"draw check: only {len(kept)} sets passed; the rest are the fit itself", flush=True)
            kept += [z.copy() for _ in range(n_draw - len(kept))]
        draws = np.array(kept)
    # plan A2/A3 (2026-12-24): keep the fitted vector and the draws, so queries can rerun each parameter set
    np.save(P / "closed_param_draws.npy", np.vstack([z[None, :], draws]))  # row 0 = the fit
    cols = ["recharge", "seepage", "discharge", "lateral", "leakage", "W1", "W2", "dS1", "dS2", "dtw1", "dtw2"]
    if b49.WELL_LIMIT:
        cols += ["shortfall1", "shortfall2"]
    if b49.DEEP_LAT:
        cols += ["lateral2"]
    if b49.SHALLOW_BOTTOM or b49.SY_LAYERS:
        cols += ["room1"]
    stack = []
    for zd in draws:
        zp, zl, zk = split(D, zd)
        j52.apply_withdrawal(D, zl)
        _, _, t = b49.simulate(D, params(D, zp, zk), keep=True)
        stack.append(pd.concat(t)[cols].values)
    stack = np.stack(stack)
    zp, zl, zk = split(D, z)
    j52.apply_withdrawal(D, zl)
    _, _, t = b49.simulate(D, params(D, zp, zk), keep=True)
    base = pd.concat(t)[["uid", "year", "season"]].reset_index(drop=True)
    for k, c in enumerate(cols):
        q = np.percentile(stack[:, :, k], [10, 50, 90], axis=0)
        base[c + "_p10"], base[c + "_p50"], base[c + "_p90"] = q[0], q[1], q[2]
    base.round(3).to_csv(P / "closed_balance_intervals.csv.gz", index=False)
    sd = np.sqrt(np.diag(cov))
    pd.DataFrame([dict(kind=k, group=c, name=nm, z=v, sd_z=e) for (k, c, nm), v, e in
                  zip(D.layout, z[:D.n_phys], sd[:D.n_phys])]).round(3).to_csv(P / "closed_param_sd.csv", index=False)
    print(f"intervals: {n_draw} draws, residual scale {np.sqrt(s2):.2f} m; written closed_balance_intervals.csv.gz")


def transfer(D, W, ob, src):
    """TRANSFER_FROM=<processed folder of a finished run> (2026-12-24): no fitting; the parameters, pumping weights and
    well-factor coefficients of that run (e.g. B4, fitted on the pilot tehsils) are applied to this run's MWS and wells,
    and every well and gauge here is scored. Regions absent from the source run take their class value; wells get the
    covariate part of the well factor only (no own deviation), as a left-out tehsil does. The covariates are
    standardised on this run's wells, not the source run's (not saved), so the well factor is approximate."""
    src = Path(src)
    ps = pd.read_csv(src / "closed_param_sd.csv")
    zmap = {(k, g, n): v for k, g, n, v in zip(ps.kind, ps.group, ps.name, ps.z)}
    zp = np.array([zmap.get((k, c, nm), z0) for (k, c, nm), z0 in zip(D.layout, D.zprior)])
    wt = pd.read_csv(src / "jointw_weights.csv")
    wmap = {(a, b): v for a, b, v in zip(wt.source, wt.group, wt.weight)}
    q = np.clip(np.array([wmap.get(lab, j52.PRIOR_L[lab[0]]) for lab in D.lab]) / j52.LMAX, 1e-3, 1 - 1e-3)
    zl = np.log(q / (1 - q))
    z = np.concatenate([zp, zl, np.zeros(len(D.z0_all) - len(zp) - len(zl))])
    cf = pd.read_csv(src / "jointw_amp_coefs.csv")
    coefs = {}
    for cls, cc in cf.groupby("cls"):
        b = np.array([cc.set_index("term").coef.get(t, 0.0) for t in ["intercept"] + COV])
        rg = {t[7:]: v for t, v in zip(cc.term, cc.coef) if t.startswith("region:")}
        coefs[cls] = (b, rg)
    am = amp_values(W, pd.DataFrame(columns=["n", "ls"]), coefs, ob.well.unique(), use_own=False)
    x = ob[(ob.source != "jaldoot") & (ob.span <= 1)].copy()  # span 2 (JAN_TARGET) is fitted to, not scored
    x["pred_mws"] = predict(D, z, x)
    x["A"] = x.well.map(am).values
    x["pred"] = x.pred_mws * x.A
    x["obs_anom"] = b49.anomalies(x, "ddtw")
    x["pred_anom"] = b49.anomalies(x, "pred")
    rows = []
    for deep, gg in [(None, x)] + list(x.groupby("deep")):
        sub = "all wells" if deep is None else ("deep-store wells" if deep else "shallow-store wells")
        for m in ["pred", "pred_mws"]:
            rows.append(dict(test=f"transfer from {src.parent.parent.name}", subset=sub, target="seasonal change",
                             method=m, **b49.metrics(gg.ddtw, gg[m])))
        rows.append(dict(test=f"transfer from {src.parent.parent.name}", subset=sub, target="anomaly", method="pred",
                         **b49.metrics(gg.obs_anom, gg.pred_anom)))
    if len(getattr(D, "sf_obs", [])):
        run(D, z)
        sf = D.sf_obs.copy()
        sf["model_mm"] = sf_model(D)
        sf["fit"] = "transfer"
        sf.round(4).to_csv(P / "jointw_streamflow.csv", index=False)
        rows.append(dict(test=f"transfer from {src.parent.parent.name}", subset="gauges",
                         target="baseflow, log(mm+1) per season", method="pred",
                         **b49.metrics(np.log(sf.obs_mm + SF_EPS), np.log(np.maximum(sf.model_mm, 0) + SF_EPS))))
    val = pd.DataFrame(rows)
    val.round(3).to_csv(P / "jointw_validation.csv", index=False)
    x.round(3).to_csv(P / "jointw_predictions_spatial.csv.gz", index=False)
    print(val.round(2).to_string(index=False))


def main():
    t0 = time.time()
    D = setup_kre(setup_grace(setup_stage1(setup_streamflow(setup_kcov(j52.setup(b49.load()))))))
    ob = D.ob
    if DEEP_TREND:
        deep_targets(D)
    if SHALLOW_TREND:
        shallow_targets(D)
    if LEVEL_W > 0:
        level_targets(D, last_year=2021)  # for the temporal fit, which comes first; reset to all years after it
    print(f"switches: CLOSED {b49.CLOSED}, PUMP_YEAR {b49.PUMP_YEAR}, HOMES {b49.HOMES}, DEEP_TREND {DEEP_TREND}")
    W = well_covariates(D)
    print(f"amplification: region intercepts {AMP_REGION}, extra covariates {AMP_EXTRA}; k covariate {K_COV}")
    print(f"anchor: {ANCHOR}; triple share in rabi: {__import__('os').environ.get('TRIPLE_RABI', 'district')} (from 45)")
    print(f"{D.n} MWS, {ob.well.nunique()} wells, {len(ob)} changes, {ob.tehsil.nunique()} tehsils with wells")
    if _os.environ.get("TRANSFER_FROM"):
        return transfer(D, W, ob, _os.environ["TRANSFER_FROM"])
    if _os.environ.get("REDRAW"):
        # REDRAW=1 (2027-01-02): no fitting. The saved final fit (jointw_zfinal.npy, the well factors of
        # jointw_amplification.csv) is read back and only the parameter draws and the intervals are remade
        # (closed_param_draws.npy, closed_balance_intervals.csv.gz, closed_param_sd.csv); run with the fit's own switches.
        if LEVEL_W > 0:
            level_targets(D, quiet=True)
        zf = np.load(P / "jointw_zfinal.npy")
        amp = pd.read_csv(P / "jointw_amplification.csv", index_col=0).A
        o2 = ob.reset_index(drop=True)
        Af = o2.well.map(amp)
        if Af.isna().any():
            print(f"redraw: {int(Af.isna().sum())} changes at wells without a saved factor take 1", flush=True)
        return intervals(D, zf, o2, Af.fillna(1.0).values)
    rows = []

    # temporal
    tr = ob[ob.year <= 2021].reset_index(drop=True)
    z_start = D.z0_all
    if START_SEED:
        z_start = D.z0_all + np.random.default_rng(int(START_SEED)).normal(0, START_SD, len(D.z0_all))
        print(f"start jittered: seed {START_SEED}, sd {START_SD}", flush=True)
    z, g, coefs, _ = alternate(D, W, tr, z_start)
    am = amp_values(W, g, coefs, ob.well.unique())
    allp = ob.copy()
    allp["pred_mws"] = predict(D, z, ob)
    allp["A"] = allp.well.map(am)
    allp["pred"] = allp.pred_mws * allp.A
    if "ddtw_raw" in allp:  # HARM_TARGET: fitted to smoothed levels, scored on the raw readings
        allp["ddtw"] = allp.ddtw_raw
    allp = allp[(allp.source != "jaldoot") & (allp.span <= 1)]  # Jaldoot and January rows: fitted to, never scored
    trp, tep = allp[allp.year <= 2021], allp[allp.year >= 2022].copy()
    clim = trp.groupby(["well", "span"]).ddtw.mean()
    tep["clim"] = pd.Series(list(zip(tep.well, tep.span))).map(clim).values
    mo = trp.groupby(["well", "span"]).pred.mean()
    tep["hybrid"] = tep.pred - pd.Series(list(zip(tep.well, tep.span))).map(mo).values + tep.clim
    for deep, gg in [(None, tep)] + list(tep.groupby("deep")):
        sub = "all wells" if deep is None else ("deep-store wells" if deep else "shallow-store wells")
        for m in ["pred", "pred_mws", "clim", "hybrid"]:
            rows.append(dict(test="temporal", subset=sub, target="seasonal change", method=m,
                             **b49.metrics(gg.ddtw, gg[m])))
        rows.append(dict(test="temporal", subset=sub, target="anomaly", method="pred",
                         **b49.metrics(gg.ddtw - gg.clim, gg.hybrid - gg.clim)))
    tep.round(3).to_csv(P / "jointw_predictions_temporal.csv.gz", index=False)  # per change, for scores by year
    print(f"temporal done ({time.time() - t0:.0f}s)", flush=True)
    if LEVEL_W > 0:
        level_targets(D, quiet=True)

    sf_rows = []

    def sf_score(label, zz):
        if not len(getattr(D, "sf_obs", [])):
            return
        run(D, zz)
        x = D.sf_obs.copy()
        x["model_mm"] = sf_model(D)
        x["fit"] = label
        sf_rows.append(x)
        for test, xx in [(label, x)]:
            lo, lm = np.log(xx.obs_mm + SF_EPS), np.log(np.maximum(xx.model_mm, 0) + SF_EPS)
            rows.append(dict(test=test, subset="gauges", target="baseflow, log(mm+1) per season", method="pred",
                             **b49.metrics(lo, lm)))
    sf_score("streamflow: temporal fit (2017-21)", z)

    # spatial, leave one tehsil out (or LOO_FOLDS groups of tehsils); A for the left-out wells from covariates only
    preds = []
    tehs = ob[ob.source != "jaldoot"].groupby("tehsil").size().sort_values(ascending=False)
    k_f = int(_os.environ.get("LOO_FOLDS", "0") or 0)
    # LOO_GROUP=district (2026-12-24, basin runs): leave out a whole district at a time. In a contiguous basin a
    # tehsil left out still has its neighbours in the fit, which the scattered pilots did not; a district block is
    # the fairer test of an unmonitored area (and needs fewer refits).
    if _os.environ.get("LOO_GROUP", "tehsil") == "district":
        fd = pd.read_csv(I / "mws_fortnight_pilots.csv.gz", dtype={"uid": str}, usecols=["district", "tehsil"])
        dist = fd.drop_duplicates("tehsil").set_index("tehsil").district
        by = pd.Series({t: dist.get(t, t) for t in tehs.index})
        groups = [sorted(g.index) for _, g in by.groupby(by)]
        print(f"spatial test: {len(groups)} districts left out in turn", flush=True)
    elif k_f > 0:
        fold = {t: i % k_f for i, t in enumerate(tehs.index)}
        groups = [sorted(t for t in tehs.index if fold[t] == f) for f in range(k_f)]
    else:
        groups = [[t] for t in sorted(tehs.index)]
    fold_z = []
    for grp in groups:
        t = grp[0] if len(grp) == 1 else grp
        trn, tst = ob[~ob.tehsil.isin(grp)].reset_index(drop=True), ob[ob.tehsil.isin(grp)].copy()
        Atr = trn.well.map(am).values
        if DEEP_TREND:
            deep_targets(D, exclude=grp, quiet=True)
        if SHALLOW_TREND:
            shallow_targets(D, exclude=grp, quiet=True)
        if LEVEL_W > 0:
            level_targets(D, exclude=grp, quiet=True)
        if b49.DEEP_SHRINK > 0:
            b49.set_deep_shrink(D, exclude=grp, quiet=True)
        zt = fit_phys(D, trn, Atr, kre_reset(D, z, grp))
        # each left-out fold's parameters (z) are kept, so a case like Khanapur's flip can be traced
        fold_z.append((t if isinstance(t, str) else "|".join(t), zt))
        g2, c2 = fit_amp(W, trn, predict(D, zt, trn))
        a2 = amp_values(W, g2, c2, tst.well.unique(), use_own=False)
        tst = tst[(tst.source != "jaldoot") & (tst.span <= 1)].copy()
        tst["pred_mws"] = predict(D, zt, tst)
        tst["A"] = tst.well.map(a2).values
        tst["pred"] = tst.pred_mws * tst.A
        preds.append(tst)
        print(f"  left out {t if isinstance(t, str) else f'fold of {len(t)} tehsils'} ({time.time() - t0:.0f}s)", flush=True)
    if DEEP_TREND:
        deep_targets(D, quiet=True)
    if SHALLOW_TREND:
        shallow_targets(D, quiet=True)
    if LEVEL_W > 0:
        level_targets(D, quiet=True)
    if b49.DEEP_SHRINK > 0:
        b49.set_deep_shrink(D, quiet=True)
    pd.DataFrame([dict(fold=f, kind=k, group=c, name=nm, z=v) for f, zz in fold_z
                  for (k, c, nm), v in zip(D.layout, zz[:len(D.layout)])]) \
        .to_csv(P / "closed_fold_params.csv.gz", index=False)
    sp = pd.concat(preds)
    if "ddtw_raw" in sp:
        sp["ddtw"] = sp.ddtw_raw
    sp["obs_anom"] = b49.anomalies(sp, "ddtw")
    sp["pred_anom"] = b49.anomalies(sp, "pred")
    for deep, gg in [(None, sp)] + list(sp.groupby("deep")):
        sub = "all wells" if deep is None else ("deep-store wells" if deep else "shallow-store wells")
        for m in ["pred", "pred_mws"]:
            rows.append(dict(test="spatial", subset=sub, target="seasonal change", method=m,
                             **b49.metrics(gg.ddtw, gg[m])))
        rows.append(dict(test="spatial", subset=sub, target="anomaly", method="pred",
                         **b49.metrics(gg.obs_anom, gg.pred_anom)))
        for span, g3 in gg.groupby("span"):
            tm = g3.groupby(["tehsil", "year"]).agg(o=("obs_anom", "mean"), p=("pred_anom", "mean"),
                                                    n=("obs_anom", "size"))
            tm = tm[tm.n >= 3]
            rows.append(dict(test="spatial", subset=sub,
                             target=f"anomaly, tehsil-year mean, {'May-Nov' if span == 0 else 'Nov-May'}",
                             method="pred", **b49.metrics(tm.o, tm.p)))
    val = pd.DataFrame(rows)
    val.round(3).to_csv(P / "jointw_validation.csv", index=False)
    sp.round(3).to_csv(P / "jointw_predictions_spatial.csv.gz", index=False)

    # final fit on all years
    zf, gf, cf, _ = alternate(D, W, ob.reset_index(drop=True), z)
    np.save(P / "jointw_zfinal.npy", zf)
    sf_score("streamflow: final fit (all years)", zf)
    if sf_rows:
        pd.concat(sf_rows).round(4).to_csv(P / "jointw_streamflow.csv", index=False)
        pd.DataFrame(rows).round(3).to_csv(P / "jointw_validation.csv", index=False)
    amf = amp_values(W, gf, cf, ob.well.unique())
    zfp, zfl, zfk = split(D, zf)
    lam = j52.lambdas(D, zfl)[0]
    if D.n_kc:
        print("drainage-density effect on k (alluvium, hard rock):", np.round(zfk[:D.n_kc], 3).tolist())
    if D.kre_names:
        u = np.asarray(zfk[D.n_kc:])
        ke = pd.DataFrame(dict(kind=K_RE, group=D.kre_names, u=u, k_multiplier=np.exp(u),
                               n_mws=np.bincount(D.kgrp[D.kgrp >= 0], minlength=len(u))))
        ke.round(4).to_csv(P / "jointw_k_effects.csv", index=False)
        print(f"k group effects: multiplier median {np.exp(np.median(u)):.2f}, range {np.exp(u.min()):.2f}-"
              f"{np.exp(u.max()):.2f}; written jointw_k_effects.csv")
    pd.DataFrame([dict(source=k, group=c, weight=v) for (k, c), v in zip(D.lab, lam)]).round(3).to_csv(
        P / "jointw_weights.csv", index=False)
    pd.DataFrame([dict(cls=c, term=n, coef=v) for c, (b, rg) in cf.items()
                  for n, v in list(zip(["intercept"] + COV, b)) + [("region:" + k, v) for k, v in rg.items()]]).round(
        3).to_csv(P / "jointw_amp_coefs.csv", index=False)
    amp = W[["uid", "cls", "well_type", "well_depth_m"] + COV].copy()
    amp["A"] = amp.index.map(amf)
    amp["s_raw"] = gf.s.reindex(amp.index)
    amp["n_changes"] = gf.n.reindex(amp.index)
    amp["tehsil"] = amp.uid.map(pd.Series(D.tehsil, index=D.uids))
    amp.round(3).to_csv(P / "jointw_amplification.csv")
    p = params(D, zfp, zfk)
    pr = []
    for ri, r in enumerate(D.regions):
        i = np.where(D.reg_idx == ri)[0][0]
        pr.append(dict(region=r, n_changes=int(D.nobs.get(r, 0)), **{nm: p[nm][i] for nm in b49.NAMES}))
    pr = pd.DataFrame(pr)
    pr["T_m2_per_day"] = np.exp(pr.logT)
    pr.drop(columns="logT").round(4).to_csv(P / "jointw_params.csv", index=False)
    _, _, terms = b49.simulate(D, p, keep=True)
    pd.concat(terms).round(3).to_csv(P / "jointw_pilots_mws.csv.gz", index=False)
    if b49.CLOSED:
        intervals(D, zf, ob.reset_index(drop=True), ob.well.map(amf).values)
    pd.set_option("display.width", 220)
    print("final weights:", {f"{k}:{c}": round(v, 2) for (k, c), v in zip(D.lab, lam)})
    print("amplification coefficients:", {c: np.round(b, 2).tolist() for c, (b, rg) in cf.items()}, "order",
          ["int"] + COV)
    print("region intercepts:", {c: {k: round(v, 2) for k, v in rg.items()} for c, (b, rg) in cf.items()})
    print("A by class and well type:\n", amp.groupby(["cls", "well_type"]).A.describe()[["count", "25%", "50%", "75%"]].round(2))
    print(pr.drop(columns="logT").round(3).to_string(index=False))
    print(val.round(2).to_string(index=False))
    print(f"total {time.time() - t0:.0f}s")


if __name__ == "__main__":
    main()
