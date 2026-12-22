"""Reset the model to observed levels each season, keep what it cannot explain as a residual, and test what explains it.

Why (discussion 2026-12-21): the balance runs freely from 2017, so an error in one monsoon carries into the next dry
season. Resetting each MWS to its wells' observed level at the start of every monsoon (May) and dry season (November)
stops that. What is left between the storage change the wells show and the change the model gives over each span is
an "unexplained draw (−) or inflow (+)" per MWS and span. It holds unmodelled uses (industry, unrecorded irrigation)
but also errors in specific yield, recharge, seepage and the well-versus-MWS factor, so it is not booked to industry
directly: it is regressed on what should explain each candidate, and only the part a candidate explains, with the
expected sign and size, is credited to it.

Steps
 1. Final fit as in 53 (same switches from the environment; the fitted parameters are loaded from
    jointw_zfinal.npy when the run saved them, otherwise refitted, about 5 minutes).
 2. Reset levels: per MWS and start date, median depth of its shallow wells (and deep wells for the deep store in
    hard rock). Simulate with resets.
 3. Observed MWS storage change per span = -(median over the MWS's shallow wells of change / well factor A) x Sy x 1000;
    residual = observed - modelled (dS1 over the span). Same for the deep store (deep wells, Sy2) in hard rock.
 4. Attribution, dry season (Nov-May, when pumping and industry act), MWS-year residuals (shallow, plus deep in hard
    rock), ordinary least squares with tehsil-clustered bootstrap intervals (200 draws) on:
      industry mm (CGWB, spread by built-up share; a real, under-counted industrial draw gives a coefficient near -1),
      homes and animals mm, irrigation pumping mm (W, the model's), kharif rain ratio, paddy share, canal flag,
      aquifer class, well depth (log), stage of extraction. Shallow store only (the deep store's residuals mainly
      show that the model does not reproduce deep-well swings).
Outputs: data/processed/reset_residuals_mws.csv (uid, year, span, store, n_wells, ds_obs, ds_mod, ds_mod_free, residual),
         data/processed/reset_attribution.csv (coefficients with 90% intervals), printed summary.
Usage  : <same switches as the run> python scripts/69_reset_residuals.py <run_dir>
"""
import importlib.util
import sys
from pathlib import Path

import numpy as np
import pandas as pd

RUN = Path(sys.argv[1])
spec = importlib.util.spec_from_file_location("j53", RUN / "scripts" / "53_joint_wells.py")
sys.argv = [sys.argv[0], str(RUN)]
j53 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(j53)
b49, j52 = j53.b49, j53.j52
P = b49.P


def levels(D):
    o = D.lev_obs
    yi = {y: i for i, y in enumerate(b49.YEARS)}
    ny = len(b49.YEARS)
    r1, r2 = np.full((D.n, ny, 2), np.nan), np.full((D.n, ny, 2), np.nan)
    med = o.groupby(["uid", "deep", "year_end", "after"]).dtw_m.median()
    for (u, deep, ye, af), v in med.items():
        if u not in D.ix:
            continue
        i = D.ix[u]
        # start of monsoon of year y = May (after Z) of year_end y-1; start of dry season of y = Nov (after K) of y
        y, s = (ye + 1, 0) if af == "Z" else (ye, 1)
        if y in yi:
            (r2 if deep else r1)[i, yi[y], s] = v
    return r1, r2


def main():
    D = j53.setup_kcov(j52.setup(b49.load()))
    ob = D.ob.reset_index(drop=True)
    W = j53.well_covariates(D)
    if getattr(j53, "DEEP_TREND", False):
        j53.deep_targets(D, quiet=True)
    zf_path = P / "jointw_zfinal.npy"
    if zf_path.exists():
        zf = np.load(zf_path)
        amp = pd.read_csv(P / "jointw_amplification.csv", index_col=0).A
    else:
        print("refitting the final model (no saved parameters)", flush=True)
        zf, gf, cf, _ = j53.alternate(D, W, ob, D.z0_all)
        np.save(zf_path, zf)
        amp = pd.Series(j53.amp_values(W, gf, cf, ob.well.unique()))
    zp, zl, zk = j53.split(D, zf)
    j52.apply_withdrawal(D, zl)
    p = j53.params(D, zp, zk)
    _, _, free = b49.simulate(D, p, keep=True)
    D.reset1, D.reset2 = levels(D)
    D.use_reset = True
    _, _, rs = b49.simulate(D, p, keep=True)
    D.use_reset = False
    T = pd.concat(rs).reset_index(drop=True)
    F = pd.concat(free).reset_index(drop=True)
    T["span"] = np.where(T.season == "K", 0, 1)
    T["dS1_free"], T["dS2_free"] = F.dS1.values, F.dS2.values
    mod = T.groupby(["uid", "year", "span"]).agg(ds1=("dS1", "sum"), ds2=("dS2", "sum"), ds1f=("dS1_free", "sum"),
                                                 ds2f=("dS2_free", "sum"), W=("W1", "sum"), W2=("W2", "sum"),
                                                 ind=("industry", "sum"), ha=("homes_animals", "sum"),
                                                 sy1=("sy1", "first")).reset_index()
    mod["W"] = mod.W + mod.W2
    sy2 = pd.Series(p["sy2"], index=D.uids)
    o = ob.copy()
    o["A"] = o.well.map(amp).fillna(1.0).clip(lower=0.1)
    o["dh"] = o.ddtw / o.A
    g = o.groupby(["uid", "year", "span", "deep"]).agg(dh=("dh", "median"), n=("well", "nunique")).reset_index()
    rows = []
    for deep, gg in g.groupby("deep"):
        x = gg.merge(mod, on=["uid", "year", "span"])
        hr = x.uid.map(pd.Series(D.cls, index=D.uids)) == "hard_rock"
        if deep:
            x = x[hr.values]
            x["ds_obs"] = -x.dh * x.uid.map(sy2) * 1000
            x["ds_mod"], x["ds_mod_free"] = x.ds2, x.ds2f
        else:
            x["ds_obs"] = -x.dh * x.sy1 * 1000
            x["ds_mod"], x["ds_mod_free"] = x.ds1, x.ds1f
        x["store"] = "deep" if deep else "shallow"
        rows.append(x)
    R = pd.concat(rows)
    R["residual"] = R.ds_obs - R.ds_mod
    R["residual_free"] = R.ds_obs - R.ds_mod_free
    R.rename(columns={"n": "n_wells"})[["uid", "year", "span", "store", "n_wells", "ds_obs", "ds_mod", "ds_mod_free",
                                       "residual", "residual_free", "W", "ind", "ha", "sy1"]].round(2) \
        .to_csv(P / "reset_residuals_mws.csv", index=False)
    print("residual (mm), median |residual| free run vs reset, by store and span:")
    print(R.groupby(["store", "span"]).agg(n=("residual", "size"), free=("residual_free", lambda v: v.abs().median()),
                                           reset=("residual", lambda v: v.abs().median()),
                                           med_reset=("residual", "median")).round(1).to_string())

    # level forecasts at wells: free run vs reset (one season ahead) vs persistence vs climatology
    lev = D.lev_obs.copy()
    lev["well"] = lev.source + ":" + lev.station_id
    lev["A"] = lev.well.map(amp).fillna(1.0).clip(lower=0.1)
    # model depth at season end: K end = Nov of year y (after K, year_end y); Z end = May of y+1 (after Z, year_end y)
    key = {"K": "K", "Z": "Z"}
    def depth_table(Tb):
        x = Tb[Tb.season.isin(["K", "Z"])][["uid", "year", "season", "dtw1", "dtw2"]].copy()
        x["after"] = x.season
        x["year_end"] = x.year
        return x.set_index(["uid", "year_end", "after"])
    Fd, Rd = depth_table(F), depth_table(T)
    lev = lev.join(Fd[["dtw1", "dtw2"]].rename(columns={"dtw1": "f1", "dtw2": "f2"}), on=["uid", "year_end", "after"])
    lev = lev.join(Rd[["dtw1", "dtw2"]].rename(columns={"dtw1": "r1", "dtw2": "r2"}), on=["uid", "year_end", "after"])
    lev["fm"] = np.where(lev.deep, lev.f2, lev.f1)
    lev["rm"] = np.where(lev.deep, lev.r2, lev.r1)
    lev = lev.dropna(subset=["fm"]).sort_values(["well", "year_end", "after"])
    lev["t"] = lev.year_end + np.where(lev.after == "K", 0.45, 0.95)
    lev = lev.sort_values(["well", "t"])
    g = lev.groupby("well")
    first = g.head(1).set_index("well")
    lev["obs0"], lev["fm0"] = lev.well.map(first.dtw_m), lev.well.map(first.fm)
    lev["free"] = lev.obs0 + lev.A * (lev.fm - lev.fm0)
    lev["prev_obs"] = g.dtw_m.shift(1)
    lev["prev_t"] = g.t.shift(1)
    # reset forecast: start from the previous observed level, add the reset run's change in depth over the span
    sy2s = pd.Series(p["sy2"], index=D.uids)
    hrs = pd.Series(D.cls == "hard_rock", index=D.uids)
    tt = T.copy()
    tt["span"] = np.where(tt.season == "K", 0, 1)
    tt["dd1"] = -tt.dS1 / (1000 * tt.sy1)
    tt["dd2"] = np.where(tt.uid.map(hrs), -tt.dS2 / (1000 * tt.uid.map(sy2s)), tt.dd1)
    ch = tt.groupby(["uid", "year", "span"])[["dd1", "dd2"]].sum()
    lev["span"] = np.where(lev.after == "K", 0, 1)
    lev = lev.join(ch, on=["uid", "year_end", "span"])
    lev["dch"] = np.where(lev.deep, lev.dd2, lev.dd1)
    lev["reset"] = lev.prev_obs + lev.A * lev.dch
    lev["persist"] = lev.prev_obs
    lev["clim"] = lev.groupby(["well", "after"]).dtw_m.transform(lambda v: (v.sum() - v) / max(len(v) - 1, 1))
    ok = lev.prev_obs.notna() & ((lev.t - lev.prev_t) < 0.6)
    L_ = lev[ok]
    rm_ = lambda e: float(np.sqrt(np.nanmean(np.square(e))))
    out_l = pd.DataFrame([dict(forecast=n, rmse_m=rm_(L_[c] - L_.dtw_m), median_abs_m=float(np.nanmedian(np.abs(L_[c] - L_.dtw_m))))
                          for n, c in [("free run from 2017", "free"), ("reset each season (one season ahead)", "reset"),
                                       ("persistence (last observed level)", "persist"),
                                       ("climatology (well's mean level that season, other years)", "clim")]])
    out_l["n"] = len(L_)
    out_l.round(3).to_csv(P / "level_forecasts.csv", index=False)
    print("level forecasts at wells (depth to water, m):")
    print(out_l.round(2).to_string())

    # attribution, dry season
    # shallow store only: the deep store's residuals (median |r| about 400 mm) mainly show that the model does not
    # reproduce deep-well swings, and would swamp the attribution
    X = R[(R.span == 1) & (R.store == "shallow")].copy()
    O = pd.read_csv(Path(__file__).resolve().parents[1] / "data" / "processed" / "ml_observations.csv.gz", dtype={"uid": str}, low_memory=False)
    st = O.groupby("uid")[["paddy", "canal", "soge_pct", "log_depth"]].mean()
    X = X.join(st, on="uid")
    X["hard_rock"] = (X.uid.map(pd.Series(D.cls, index=D.uids)) == "hard_rock").astype(float)
    X["deep_store"] = (X.store == "deep").astype(float)
    X["rain_ratio"] = [D.kratio[D.ix[u], b49.YEARS.index(y)] for u, y in zip(X.uid, X.year)]
    X["tehsil"] = X.uid.map(pd.Series(D.tehsil, index=D.uids))
    cols = ["ind", "ha", "W", "rain_ratio", "paddy", "canal", "hard_rock", "log_depth", "soge_pct"]
    X = X.dropna(subset=cols + ["residual"])
    X = X[X.residual.abs() < X.residual.abs().quantile(0.99)]

    def fit(d):
        A_ = np.column_stack([np.ones(len(d))] + [d[c].values for c in cols])
        return np.linalg.lstsq(A_, d.residual.values, rcond=None)[0]
    b = fit(X)
    rng = np.random.default_rng(0)
    te = X.tehsil.unique()
    boot = []
    for _ in range(200):
        pick = rng.choice(te, len(te), replace=True)
        boot.append(fit(pd.concat([X[X.tehsil == t] for t in pick])))
    boot = np.array(boot)
    out = pd.DataFrame({"term": ["intercept"] + cols, "coef": b, "lo90": np.percentile(boot, 5, axis=0),
                        "hi90": np.percentile(boot, 95, axis=0)})
    out["mean_x"] = [1.0] + [X[c].mean() for c in cols]
    out.round(3).to_csv(P / "reset_attribution.csv", index=False)
    print(f"dry-season residual attribution, {len(X)} MWS-years in {X.tehsil.nunique()} tehsils "
          f"(residual mm; - = wells lost more water than the model: a missing draw):")
    print(out.round(3).to_string())
    hi = X[X.ind > X.ind.quantile(0.9)]
    print(f"MWS-years with the top 10% industrial draw (>{X.ind.quantile(0.9):.1f} mm): median residual "
          f"{hi.residual.median():.1f} mm vs {X.residual.median():.1f} mm overall (n={len(hi)})")


if __name__ == "__main__":
    main()
