"""Stage 1 of the two-stage prior (plan A5): seasonal baseflow at catchment scale from coarse inputs, trained on the
screened gauges of the whole Krishna basin, scored leaving one gauge out, predicted at large nodes of a sub-basin.

Why: the micro-watershed model (stage 2, 53) has only a few clean gauges inside KRU (4 after the screen, 37
gauge-seasons), too few to pin down drainage and recharge. Gauges across the whole basin carry information on how
much baseflow a catchment of a given climate, geology, size and regulation gives in each season. A coarse model of
that, fitted on all of them and scored on gauges it has not seen, gives a mean and a spread (sigma) at nodes inside
KRU: a soft prior on the modelled drainage above each node, weighted 1/sigma^2 in stage 2. If its skill on unseen
gauges is weak, sigma is large and the prior pulls little.

Target: log(seasonal mean baseflow, mm/day over the catchment + 0.01), Lyne-Hollick baseflow (87), seasons with at
least 90% of days measured, water years 2017-24, gauges kept by the regulation screen (as 53 GAUGE_SCREEN=1), with a
matching flag of ok and at most --max-dams of the catchment above dams.
Features per gauge catchment and season (MWS of the catchment from the graph in mws_connectivity.csv.gz):
  wb0, wb1, wb2   season's P - runoff - ET (mm/day, CoRE fortnightly, area-weighted) and the two seasons before
  p0              season's rain (mm/day)
  log_area        log catchment area (km2)
  dams            share of the catchment above dams
  ddens           drainage density (km/km2, useful-water-datasets dline store; --store), when given
  season          K, R, Z (indicators)
Model: ridge regression on standardised features (alpha by leave-one-gauge-out) plus a gauge effect shrunk to 0
(n_g / (n_g + 5)); the left-out gauge gets no effect. sigma = leave-one-gauge-out RMSE per season.
Outputs: data/interim/stage1_scores.csv (per gauge LOGO error), data/interim/stage1_prior_<sub>.csv (node uid, year,
         season, mean_log, sigma_log, mm_day), printed summary.
Increments (--increments, plan A8, agreed 25 Dec): a gauge with gauges upstream is trained on what its own
catchment between them adds: its seasonal baseflow less the baseflow measured at its nearest upstream gauges
(regulated ones included: what they release is what the river below starts with), as mm/day over the intervening
area, with the features of that area. Its dam share is that of the intervening area (gauge-table shares by area,
clipped to 0-1), so a regulated gauge downstream of a dam can still be a clean target if no dam lies between. Seasons
where the increment is not positive are dropped and counted (losses to canals, reservoir evaporation, or error).
Headwater gauges stay as before.
Usage  : python scripts/98_stage1.py [repo_root] [--basin 04] [--sub KRU] [--node-km2 500] [--store PATH]
         [--increments]
"""
import argparse
import glob
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

SEAS = ["K", "R", "Z"]
DAYS = np.array([153.0, 120.0, 92.0])
YEARS = list(range(2017, 2025))
EPS = 0.01
SFX = ""


def season(d):
    m = d.dt.month
    s = np.where(m.between(6, 10), 0, np.where((m >= 11) | (m <= 2), 1, 2))
    wy = np.where(m >= 6, d.dt.year, d.dt.year - 1)
    return s, wy


CLOSED = "--closed" in sys.argv


def screen(b):
    reg = set()
    mon = b.date.dt.month.between(7, 9) & b.q_m3s.notna()
    for g, x in b[mon].groupby("gauge"):
        nz = x.q_m3s[x.q_m3s > 0]
        if len(x) >= 30 and (x.q_m3s == 0).mean() > 0.10 and len(nz) >= 10 and nz.quantile(0.05) > 0.1 * nz.median():
            reg.add(g)
    b = b.sort_values(["gauge", "date"]).copy()
    z = (b.q_m3s == 0) & b.date.dt.month.between(7, 9)
    rid = (z != z.shift()).cumsum()
    rl = z.groupby([b.gauge, rid]).transform("sum")
    b.loc[z & (rl >= 3), "bf_lh"] = np.nan
    if CLOSED:  # 2026-12-25 (plan A11): zeros of a closed (seasonal) station are missing, not dry; rule as 53 GAUGE_SCREEN=2
        z = b.q_m3s == 0
        rid = ((z != z.shift()) | (b.gauge != b.gauge.shift())).cumsum()
        rl = z.groupby(rid).transform("sum")
        last = b.q_m3s.where(b.q_m3s > 0).groupby(b.gauge).ffill()
        med = b.q_m3s.where(b.q_m3s > 0).groupby(b.gauge).transform("median")
        cz = z & (rl >= 3) & (last.isna() | (last >= 0.05 * med))
        b.loc[cz, "bf_lh"] = np.nan
        print(f"closed-station zeros set to missing: {int(cz.sum())} days, {cz.sum() / max(z.sum(), 1):.0%} of zero days")
    return reg, b


def upsets(links):
    ups = links[links.downstream != ""].groupby("downstream").uid.apply(list).to_dict()
    memo = {}

    def up(u):
        if u in memo:
            return memo[u]
        out, st = {u}, [u]
        while st:
            for v in ups.get(st.pop(), []):
                if v not in out:
                    out.add(v)
                    st.append(v)
        memo[u] = out
        return out
    return up


SPREAD = None  # (fr_net, fr_canal): per (wy, s) x uid, waterbody spread as a share of the MWS area (A8 --losses)
EOPEN = np.array([4.0, 3.5, 6.0])  # open-water evaporation, mm/day, kharif / rabi / summer (Deccan pan, about 0.8 x)


def features(U, wb, p, area, dams, dd):
    """per (year, season) for a catchment U (set of uids): area-weighted wb and rain, and static terms"""
    a = area.reindex(list(U)).fillna(0)
    A = a.sum()
    w = (wb.reindex(columns=a.index).fillna(0) * a.values).sum(axis=1) / max(A, 1e-9)
    pr = (p.reindex(columns=a.index).fillna(0) * a.values).sum(axis=1) / max(A, 1e-9)
    f = pd.DataFrame({"wb0": w, "p0": pr})
    f["wb1"], f["wb2"] = f.wb0.shift(1), f.wb0.shift(2)
    f["log_area"] = np.log(max(A / 100.0, 1.0))  # ha -> km2
    f["dams"] = dams
    if dd is not None:
        f["ddens"] = float(np.nansum(dd.reindex(a.index).values * a.values) / max(A, 1e-9))
    if SPREAD is not None:
        # surface water on the river network and in canals over the catchment (share of its area), the change of the
        # network's water since the season before (storage filled or drawn down), and open-water evaporation (mm/day)
        fn, fc = SPREAD
        f["fr_net"] = (fn.reindex(columns=a.index).fillna(0) * a.values).sum(axis=1).reindex(f.index).fillna(0) / max(A, 1e-9)
        f["fr_canal"] = (fc.reindex(columns=a.index).fillna(0) * a.values).sum(axis=1).reindex(f.index).fillna(0) / max(A, 1e-9)
        f["dfr_net"] = f.fr_net.diff()
        f["evap"] = f.fr_net * EOPEN[[k[1] for k in f.index]]
    return f


def ridge_fit(X, y, alpha):
    mu, sd = X.mean(0), X.std(0) + 1e-9
    Z = (X - mu) / sd
    Z1 = np.column_stack([np.ones(len(Z)), Z])
    R = np.eye(Z1.shape[1]) * alpha
    R[0, 0] = 0
    b = np.linalg.solve(Z1.T @ Z1 + R, Z1.T @ y)
    return lambda Xn: np.column_stack([np.ones(len(Xn)), (Xn - mu) / sd]) @ b


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("root", nargs="?", default=str(Path(__file__).resolve().parents[1]))
    ap.add_argument("--basin", default="04")
    ap.add_argument("--sub", default="KRU")
    ap.add_argument("--node-km2", type=float, default=500.0)
    ap.add_argument("--max-dams", type=float, default=0.8,
                    help="gauges with more of their catchment above dams are left out (the dam share is a feature)")
    ap.add_argument("--closed", action="store_true", help="zeros of a closed station count as missing (53 GAUGE_SCREEN=2)")
    ap.add_argument("--exclude", default="", help="gauges left out of training (e.g. the stage-2 gauges, so their "
                    "data are not used twice)")
    ap.add_argument("--store", default="", help="useful-water-datasets store root (for dline drainage density)")
    ap.add_argument("--losses", action="store_true", help="with --increments: keep losing seasons (target asinh, so "
                    "negatives are allowed) and add surface-water loss features from the waterbody spread (A8)")
    ap.add_argument("--spread", default="", help="waterbody spread per MWS (08b); default data/interim/"
                    "waterbody_spread_mws.csv.gz")
    ap.add_argument("--basin-fortnight", default="", help="the basin's fortnight table when it lies in another clone "
                    "(default data/interim/mws_fortnight_basin<basin>.csv.gz)")
    ap.add_argument("--rain-file", default="", help="IMD rain per MWS and fortnight for the whole basin (79, uid, date, "
                    "imd_mm): used in place of CoRE's satellite rain; outputs get the suffix _imd (2026-12-29, robustness)")
    ap.add_argument("--ro-scale", action="store_true", help="with --rain-file: runoff x IMD rain / CoRE rain per MWS and "
                    "water year (rainsrc.RO_SCALE); outputs get the suffix _imd_ros")
    ap.add_argument("--save-model", default="", help="write the fitted prior model (json) for use in another basin")
    ap.add_argument("--load-model", default="", help="a model written by --save-model in a basin with gauges: no "
                    "training here, the prior is predicted at this sub-basin's nodes (a basin without usable gauges)")
    ap.add_argument("--suffix", default="", help="added to the prior's file name (e.g. _allg for all gauges in training)")
    ap.add_argument("--no-write", action="store_true", help="print the in-range count and the nodes outside the "
                    "training range; write no prior file (a check on an adopted sub-basin)")
    ap.add_argument("--in-range", action="store_true", help="write the prior only for node-seasons whose water-balance "
                    "and rain features lie inside the range of the training gauges (2026-12-29). WHY: the model is "
                    "log-linear, and at Western Ghats nodes of the upper Tungabhadra (IMD rain 2,000-3,400 mm) it "
                    "extrapolated to over 1,000 mm of baseflow a season, more than the rain; such values are not a prior")
    ap.add_argument("--increments", action="store_true", help="gauges with gauges upstream: fit what the catchment "
                    "between them adds (plan A8)")
    ap.add_argument("--links", default="", help="the connectivity table to use (default <root>/data/interim/"
                    "mws_connectivity.csv.gz); 2 Jan 2027: the main repo's copy is older than the clones' and cuts "
                    "Krishna gauge catchments to a tenth of their area")
    ap.add_argument("--train-table", default="", help="write the training table (one row per gauge-season: target, "
                    "features, catchment area, dam share, basin) to this csv, and beside it <name>_catch.csv.gz with "
                    "the MWS of each training catchment (2 Jan 2027: for pooling basins and adding catchment features "
                    "such as rock shares in 98b_stage1_pool.py). Changes nothing else")
    a = ap.parse_args()
    global SFX, SPREAD
    SFX = (("_incloss" if a.losses else "_inc") if a.increments else "") + ("_closed" if a.closed else "")  # beside the outputs earlier runs used
    I = Path(a.root) / "data" / "interim"
    tag = f"basin_{a.basin}"
    # inputs: fortnightly hydrology for every MWS of the basin, seasonal mm/day
    f = pd.read_csv(a.basin_fortnight or (I / f"mws_fortnight_basin{a.basin}.csv.gz"), dtype={"uid": str},
                    usecols=["uid", "area_ha", "date", "et_mm", "runoff_mm", "precip_mm"])
    f = f.drop_duplicates(["uid", "date"])
    if a.rain_file:
        r = pd.read_csv(a.rain_file, dtype={"uid": str})
        r["_d"], f["_d"] = r.date.astype(str).str[:10], f.date.astype(str).str[:10]
        f = f.merge(r[["uid", "_d", "imd_mm"]], on=["uid", "_d"], how="left")
        print(f"rain: IMD for {f.imd_mm.notna().mean():.0%} of MWS-fortnights; mean per fortnight CoRE "
              f"{f.precip_mm.mean():.1f} mm, IMD {f.imd_mm.mean():.1f} mm", flush=True)
        if a.ro_scale:
            import rainsrc
            f = rainsrc.scale_runoff(f)
        f["precip_mm"] = f.imd_mm.where(f.imd_mm.notna(), f.precip_mm)
        f = f.drop(columns=["_d", "imd_mm"])
        SFX += "_imd" + ("_ros" if a.ro_scale else "")
    f["d"] = pd.to_datetime(f.date)
    f["s"], f["wy"] = season(f.d)
    f = f[f.wy.isin([YEARS[0] - 1] + YEARS)]
    f["wb"] = f.precip_mm - f.runoff_mm - f.et_mm
    g_ = f.groupby(["uid", "wy", "s"])[["wb", "precip_mm"]].sum().reset_index()
    g_["days"] = DAYS[g_.s.values]
    g_["wb"], g_["p"] = g_.wb / g_.days, g_.precip_mm / g_.days
    g_["key"] = list(zip(g_.wy, g_.s))
    wb = g_.pivot_table(index="key", columns="uid", values="wb")
    p = g_.pivot_table(index="key", columns="uid", values="p")
    wb, p = wb.sort_index(), p.sort_index()
    area = f.drop_duplicates("uid").set_index("uid").area_ha
    print(f"hydrology: {wb.shape[1]} MWS, {len(wb)} seasons", flush=True)
    if a.losses:
        sp = pd.read_csv(a.spread or (I / "waterbody_spread_mws.csv.gz"), dtype={"uid": str})
        sp["s"] = sp.season.map({"K": 0, "R": 1, "Z": 2})
        sp["key"] = list(zip(sp.water_year, sp.s))
        sp["frac"] = sp.spread_ha / sp.uid.map(area).values
        fn = sp[sp.cls.isin(["river", "drainage"])].pivot_table(index="key", columns="uid", values="frac", aggfunc="sum")
        fc = sp[sp.cls == "canal"].pivot_table(index="key", columns="uid", values="frac", aggfunc="sum")
        SPREAD = (fn.reindex(wb.index).fillna(0), fc.reindex(wb.index).fillna(0))
        print(f"waterbody spread for {sp.uid.nunique()} MWS (median network share in kharif "
              f"{np.nanmedian(fn.values):.4f})", flush=True)
    dd = None
    if a.store:
        parts = []
        for fp in glob.glob(str(Path(a.store) / "mws" / "static" / "state=*" / "district=*" / "*.parquet")):
            x = pd.read_parquet(fp)
            if "dline__drainage_density_km_km2" in x:
                parts.append(x[["mws_id", "dline__drainage_density_km_km2"]])
        if parts:
            dd = pd.concat(parts).drop_duplicates("mws_id").set_index("mws_id").iloc[:, 0]
            print(f"drainage density for {len(dd)} MWS", flush=True)
    links = pd.read_csv(a.links or (I / "mws_connectivity.csv.gz"), dtype=str, usecols=["uid", "downstream"]).fillna("")
    up = upsets(links)
    if not a.load_model:
        # targets
        g_all = pd.read_csv(I / f"{tag}_gauges_mws.csv", dtype={"uid": str})
        g_all = g_all[(g_all.flag == "ok") & g_all.uid.notna()].drop_duplicates("stationCode")
        b = pd.read_csv(I / f"{tag}_baseflow_daily.csv.gz", parse_dates=["date"])
        reg, b = screen(b)
        b["s"], b["wy"] = season(b.date)
        # seasonal mean baseflow per gauge (m3/s), seasons with >= 90% of days measured
        sb = {}
        for (gname, wy, s), x in b.groupby(["gauge", "wy", "s"]):
            ok = x.bf_lh.notna()
            if wy in YEARS and ok.sum() >= 0.9 * DAYS[s]:
                sb[(gname, wy, s)] = x.bf_lh[ok].mean()
        gA = {r.stationCode: (r.raster_catch_km2 if np.isfinite(r.raster_catch_km2) else r.drainage_km2)
              for r in g_all.itertuples()}
        gU = {r.stationCode: up(r.uid) for r in g_all.itertuples()}
        gD = dict(zip(g_all.stationCode, g_all.share_above_dams))

        def nearest_up(gname):
            cand = [h for h in gU if h != gname and gU[h] < gU[gname]]
            return [h for h in cand if not any(gU[h] < gU[k] for k in cand if k != h)]
        excl = [x for x in a.exclude.split(",") if x]
        rows, n_neg, n_inc = [], 0, 0
        catch = {}
        for r in g_all.itertuples():
            gname = r.stationCode
            if gname in reg or gname in excl:
                continue
            ups_g = nearest_up(gname) if a.increments else []
            if ups_g:
                U = gU[gname] - set().union(*[gU[h] for h in ups_g])
                A = gA[gname] - sum(gA[h] for h in ups_g)
                dams = float(np.clip((gD[gname] * gA[gname] - sum(gD[h] * gA[h] for h in ups_g)) / max(A, 1e-9), 0, 1))
            else:
                U, A, dams = gU[gname], gA[gname], gD[gname]
            if not np.isfinite(A) or (ups_g and A < 50) or dams > a.max_dams or not U:
                continue
            F = features(U, wb, p, area, dams, dd)
            catch[gname] = (U, A)
            for (gg, wy, s), q in sb.items():
                if gg != gname or (wy, s) not in F.index:
                    continue
                if ups_g:
                    qu = [sb.get((h, wy, s)) for h in ups_g]
                    if any(v is None for v in qu):
                        continue
                    q = q - sum(qu)
                    n_inc += 1
                    if q <= 0:
                        n_neg += 1
                        if not a.losses:
                            continue
                mmd = q * 86.4 / A
                # with --losses an increment is kept in mm/day (it can be negative) for the reach-loss model below; the
                # baseflow model itself is fitted on the whole-catchment gauges in log space, as without it
                yv = np.log(max(mmd, 0.0) + EPS)
                rows.append(dict(gauge=gname, kind="increment" if ups_g else "whole", wy=wy, s=s, y=yv, inc_mm=mmd,
                                 **F.loc[[(wy, s)]].iloc[0].to_dict()))
        T = pd.DataFrame(rows)
        T = T.dropna(subset=[c for c in T.columns if c not in ("dfr_net",)])
        T["dfr_net"] = T.dfr_net.fillna(0) if "dfr_net" in T else 0.0
        TI = None
        if a.losses:
            TI, T = T[T.kind == "increment"].copy(), T[T.kind == "whole"].copy()
        if a.increments:
            print(f"increments: {T[T.kind == 'increment'].gauge.nunique()} gauges trained on what their own catchment adds "
                  f"({(T.kind == 'increment').sum()} seasons); {n_neg} of {n_inc} gauge-seasons with an increment <= 0 "
                  f"{'kept (asinh target)' if a.losses else 'dropped'}", flush=True)
        for k in range(3):
            T[f"s_{SEAS[k]}"] = (T.s == k).astype(float)
        if a.train_table:
            T.assign(basin=a.basin, area_km2=T.gauge.map(lambda g: catch[g][1]),
                     mws_km2=T.gauge.map(lambda g: area.reindex(list(catch[g][0])).fillna(0).sum() / 100.0)).to_csv(a.train_table, index=False)
            pd.DataFrame([(g, u) for g in sorted(set(T.gauge)) for u in sorted(catch[g][0])], columns=["gauge", "uid"]).assign(
                area_ha=lambda d: d.uid.map(area).values).to_csv(a.train_table.replace(".csv", "_catch.csv.gz"), index=False)
            print(f"training table written: {a.train_table}", flush=True)
        feats = [c for c in ["wb0", "wb1", "wb2", "p0", "log_area", "dams", "ddens", "s_R", "s_Z"] if c in T]
        print(f"targets: {T.gauge.nunique()} gauges (dropped as regulated: {len(reg)}), {len(T)} gauge-seasons", flush=True)
        X, y, gs = T[feats].values, T.y.values, T.gauge.values
        # range of the water-balance and rain features over the training gauge-seasons (10% of the span allowed beyond)
        RNG = {c: (T[c].min() - 0.1 * (T[c].max() - T[c].min()), T[c].max() + 0.1 * (T[c].max() - T[c].min()))
               for c in ("wb0", "wb1", "wb2", "p0") if c in T}
        # leave one gauge out, choosing alpha
        best = None
        for alpha in [0.1, 1.0, 3.0, 10.0, 30.0, 100.0]:
            pred = np.empty(len(y))
            for gname in np.unique(gs):
                m = gs == gname
                pred[m] = ridge_fit(X[~m], y[~m], alpha)(X[m])
            rmse = np.sqrt(np.mean((pred - y) ** 2))
            if best is None or rmse < best[0]:
                best = (rmse, alpha, pred.copy())
        rmse, alpha, pred = best
        clim = np.empty(len(y))  # baseline: each season's mean over the other gauges
        for gname in np.unique(gs):
            m = gs == gname
            for k in range(3):
                mk = m & (T.s.values == k)
                clim[mk] = y[~m & (T.s.values == k)].mean()
        T["pred_logo"] = pred
        sig = {k: float(np.sqrt(np.mean((pred - y)[T.s.values == k] ** 2))) for k in range(3) if (T.s.values == k).any()}
        r = np.corrcoef(pred, y)[0, 1]
        skill = 1 - np.sum((pred - y) ** 2) / np.sum((clim - y) ** 2)
        print(f"leave one gauge out: RMSE {rmse:.2f} (log), r {r:.2f}, skill against the seasonal mean of the other "
              f"gauges {skill:.2f}; alpha {alpha}; sigma by season " + ", ".join(f"{SEAS[k]} {v:.2f}" for k, v in sig.items()))
        T.groupby("gauge").apply(lambda x: pd.Series({"n": len(x), "rmse": np.sqrt(np.mean((x.pred_logo - x.y) ** 2)),
                                                       "bias": (x.pred_logo - x.y).mean()})).round(3).to_csv(
            I / f"stage1_scores{SFX}.csv")
        # fit on all and predict at the nodes of the sub-basin
        fit = ridge_fit(X, y, alpha)
        if a.losses and TI is not None and len(TI):
            # reach losses (A8): what a reach adds = natural gain of its own catchment (the baseflow model above, trained
            # on whole catchments, applied to the area between the gauges) - losses (open-water evaporation from the
            # network's water spread, its filling or drawing down, canal off-takes, dams). The loss part is a linear model
            # in mm/day of the residual, scored leaving one gauge out; it tells how much of the losing reaches the
            # waterbody data explain
            for k in range(3):
                TI[f"s_{SEAS[k]}"] = (TI.s == k).astype(float)
            gain = np.exp(fit(TI[feats].values)) - EPS
            res = TI.inc_mm.values - gain
            lf = [c for c in ["evap", "dfr_net", "fr_canal", "dams"] if c in TI]
            XL = np.column_stack([TI[lf].values, np.ones(len(TI))])
            gi = TI.gauge.values
            pl = np.empty(len(TI))
            for gname in np.unique(gi):
                m = gi == gname
                b_, *_ = np.linalg.lstsq(XL[~m], res[~m], rcond=None)
                pl[m] = XL[m] @ b_
            bA, *_ = np.linalg.lstsq(XL, res, rcond=None)
            obs = TI.inc_mm.values
            r0 = np.corrcoef(gain, obs)[0, 1]
            r1 = np.corrcoef(gain + pl, obs)[0, 1]
            rm0, rm1 = np.sqrt(np.mean((gain - obs) ** 2)), np.sqrt(np.mean((gain + pl - obs) ** 2))
            neg = obs < 0
            print(f"reach losses: {TI.gauge.nunique()} gauges, {len(TI)} seasons ({neg.sum()} losing); increment from the "
                  f"natural gain alone: r {r0:.2f}, RMSE {rm0:.3f} mm/day; with the loss model (left-out gauge): r {r1:.2f}, "
                  f"RMSE {rm1:.3f} mm/day, losing seasons predicted losing {np.mean((gain + pl)[neg] < 0) if neg.any() else 0:.2f}; "
                  f"coefficients (all gauges, residual mm/day per unit): "
                  + ", ".join(f"{c} {v:.3f}" for c, v in zip(lf + ["const"], bA)), flush=True)
            TI.assign(gain_mm=gain, loss_pred_mm=-pl).to_csv(I / f"stage1_reach_losses{SFX}.csv", index=False)
        if a.save_model:
            # the fitted prior, so that a basin without usable gauges can use it (--load-model): standardising
            # means and spreads, coefficients, season sigmas and the training range of the features
            _mu, _sd = X.mean(0), X.std(0) + 1e-9
            _Z1 = np.column_stack([np.ones(len(X)), (X - _mu) / _sd])
            _R = np.eye(_Z1.shape[1]) * alpha
            _R[0, 0] = 0
            _b = np.linalg.solve(_Z1.T @ _Z1 + _R, _Z1.T @ y)
            json.dump(dict(feats=feats, mu=_mu.tolist(), sd=_sd.tolist(), b=_b.tolist(), alpha=alpha, rmse=float(rmse),
                           sig={str(k): v for k, v in sig.items()}, rng={c: list(v) for c, v in RNG.items()},
                           basin=a.basin, gauges=int(T.gauge.nunique()), gauge_seasons=int(len(T)), sfx=SFX + a.suffix),
                      open(a.save_model, 'w'), indent=1)
            print(f'model written: {a.save_model}', flush=True)
    else:
        M = json.load(open(a.load_model))
        feats, rmse = M['feats'], M['rmse']
        sig = {int(k): v for k, v in M['sig'].items()}
        RNG = {c: tuple(v) for c, v in M['rng'].items()}
        _mu, _sd, _b = np.array(M['mu']), np.array(M['sd']), np.array(M['b'])
        fit = lambda Xn: np.column_stack([np.ones(len(Xn)), (Xn - _mu) / _sd]) @ _b  # noqa: E731
        if 'ddens' in feats and dd is None:
            raise SystemExit('the loaded model uses drainage density: pass --store')
        print(f"prior model loaded from {a.load_model}: trained in basin {M['basin']} on {M['gauges']} gauges, "
              f"{M['gauge_seasons']} gauge-seasons ({M['sfx']}); no gauges of basin {a.basin} are used", flush=True)
    uids_sub = set(pd.read_csv(I / "mws_fortnight_pilots.csv.gz", usecols=["uid"], dtype={"uid": str}).uid)
    nodes = []
    for u in uids_sub:
        U = up(u)
        A = area.reindex(list(U)).fillna(0).sum() / 100.0
        if A >= a.node_km2:
            nodes.append((u, U, A))
    # keep only nodes whose upstream lies inside the sub-basin (stage 2 models only those MWS)
    nodes = [(u, U, A) for u, U, A in nodes if len(U - uids_sub) / len(U) < 0.05]
    # thin the nodes along each river, which would otherwise count the same water many times: keep an MWS only where
    # its drainage enters a new doubling class (500, 1,000, 2,000 ... km2) compared with its largest upstream neighbour
    dra = {u: A for u, _, A in nodes}
    allA = {}
    ups1 = links[links.downstream != ""].groupby("downstream").uid.apply(list).to_dict()

    def drain(v):
        if v not in allA:
            allA[v] = area.reindex(list(up(v))).fillna(0).sum() / 100.0
        return allA[v]
    cls_ = lambda x: int(np.floor(np.log2(max(x, 1) / a.node_km2)))  # noqa: E731
    keep = []
    for u, U, A in nodes:
        kids = ups1.get(u, [])
        big = max((drain(v) for v in kids), default=0.0)
        if big < a.node_km2 or cls_(big) < cls_(A):
            keep.append((u, U, A))
    print(f"nodes: {len(nodes)} MWS of {a.sub} drain >= {a.node_km2:.0f} km2; kept {len(keep)} where a new doubling "
          f"class begins", flush=True)
    nodes = keep
    out = []
    for u, U, A in nodes:
        F = features(U, wb, p, area, 0.0, dd)
        F = F[F.index.map(lambda k: k[0] in YEARS)].dropna()
        for (wy, s), row in F.iterrows():
            x = row.to_dict()
            x.update({f"s_{SEAS[k]}": float(s == k) for k in range(3)})
            mu = float(fit(np.array([[x[c] for c in feats]]))[0])
            inr = all(RNG[c][0] <= x[c] <= RNG[c][1] for c in RNG)

            out.append(dict(uid=u, area_km2=round(A), year=wy, season=SEAS[s], mean_log=round(mu, 3),
                            sigma_log=round(sig.get(s, rmse), 3), mm_day=round(max(np.exp(mu) - EPS, 0.0), 4),
                            in_range=int(inr)))
    P = pd.DataFrame(out)
    print(f"node-seasons inside the training range of {sorted(RNG)}: {int(P.in_range.sum())} of {len(P)}; nodes wholly "
          f"inside: {int((P.groupby('uid').in_range.min() == 1).sum())} of {P.uid.nunique()}; training ranges "
          + "; ".join(f"{c} {v[0]:.0f} to {v[1]:.0f}" for c, v in RNG.items()), flush=True)
    if a.no_write:
        print(P[P.in_range == 0].groupby("uid").agg(area_km2=("area_km2", "first"), seasons_out=("in_range", "size"),
                                                    max_mm_day=("mm_day", "max")).to_string(), flush=True)
        return
    if a.in_range:
        P.to_csv(I / f"stage1_prior_{a.sub}{SFX}{a.suffix}_all.csv", index=False)
        P = P[P.in_range == 1]
    P.to_csv(I / f"stage1_prior_{a.sub}{SFX}{a.suffix}.csv", index=False)
    print(f"prior at {P.uid.nunique()} nodes of {a.sub} (>= {a.node_km2:.0f} km2, upstream inside {a.sub}); "
          f"note: dam share set to 0 at nodes (natural baseflow); written stage1_prior_{a.sub}{SFX}{a.suffix}.csv")


if __name__ == "__main__":
    main()
