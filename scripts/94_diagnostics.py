#!/usr/bin/env python
"""Diagnostics on saved runs, no refit (plan A11, 25 Dec 2026).

  python scripts/94_diagnostics.py boot <run A> <run B> [n=2000]
      are the score differences between two runs larger than noise? Paired bootstrap over districts (wells) and
      gauge-years (baseflow) of the saved left-out predictions.
  python scripts/94_diagnostics.py flux <run> [SWITCH=value ...]
      where the drainage goes: hard-rock terms by season, and drainage against observed baseflow above each gauge
      (pass SF_SEASONS=K,R,Z to see the kharif as well).
  python scripts/94_diagnostics.py grid <run> [SWITCH=value ...]
      can the structure fit the dry-season baseflow at all? The run's parameters replayed with the hard-rock drainage
      coefficient scaled and the exponent set, over a grid; baseflow at the gauges, drainage and well error for each.
  python scripts/94_diagnostics.py d0grid <run> [SWITCH=value ...]
      the same with the drainage threshold depth d0 shifted (hard rock), for the fitted exponent and 2.5.
  python scripts/94_diagnostics.py features <run> [SWITCH=value ...]
      the model's INPUTS (no fitted quantity) per MWS with wells, year and season, for the machine-learning benchmark
      of well changes (99d): what a method with no physics can get out of the same inputs.
  python scripts/94_diagnostics.py close <run> [SWITCH=value ...]
      does the storage balance close over a year? Sum of the stores' net terms against the change in depth, the
      share of MWS at the surface by season, basin-wide and above the gauges, and the kharif share of pumping.
"""
import importlib.util
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
MODE = sys.argv[1]


def rmse(e):
    return float(np.sqrt(np.nanmean(np.asarray(e) ** 2)))


def boot():
    A, B = Path(sys.argv[2]), Path(sys.argv[3])
    n = int(dict(a.split("=", 1) for a in sys.argv[4:] if "=" in a).get("n", 2000))
    rng = np.random.default_rng(1)
    print(f"paired bootstrap, {B.name} minus {A.name} (negative = {B.name} better), {n} resamples")
    for test, f in (("districts left out", "jointw_predictions_spatial.csv.gz"),
                    ("later years", "jointw_predictions_temporal.csv.gz")):
        a = pd.read_csv(A / "data" / "processed" / f, low_memory=False)
        b = pd.read_csv(B / "data" / "processed" / f, low_memory=False)
        keys = [c for c in ("well", "year", "span", "season") if c in a and c in b]
        m = a.merge(b, on=keys, suffixes=("_a", "_b"))
        obs = m["ddtw_a"] if "ddtw_a" in m else m["ddtw"]
        m["ea"], m["eb"] = (m.pred_a - obs) ** 2, (m.pred_b - obs) ** 2
        deep = (m["deep_a"] if "deep_a" in m else m["deep"]).astype(bool)
        cl = next((c for c in ("district", "district_a", "tehsil", "tehsil_a", "well") if c in m), "well")
        for sub, sel in (("all", np.ones(len(m), bool)), ("shallow", ~deep.values), ("deep", deep.values)):
            x = m[sel]
            g = x.groupby(cl)[["ea", "eb"]].agg(["sum", "count"])
            sa, sb, cnt = g[("ea", "sum")].values, g[("eb", "sum")].values, g[("ea", "count")].values
            d0 = np.sqrt(sb.sum() / cnt.sum()) - np.sqrt(sa.sum() / cnt.sum())
            ix = rng.integers(0, len(g), (n, len(g)))
            d = np.sqrt(sb[ix].sum(1) / cnt[ix].sum(1)) - np.sqrt(sa[ix].sum(1) / cnt[ix].sum(1))
            lo, hi = np.percentile(d, [5, 95])
            print(f"  {test:19s} {sub:8s} RMSE {np.sqrt(sa.sum() / cnt.sum()):.2f} -> "
                  f"{np.sqrt(sb.sum() / cnt.sum()):.2f} m, diff {d0:+.2f} (90% {lo:+.2f} to {hi:+.2f}), "
                  f"share of resamples with B better {np.mean(d < 0):.0%}; {len(g)} clusters by {cl}, {len(x)} rows")
    fa, fb = A / "data" / "processed" / "jointw_streamflow.csv", B / "data" / "processed" / "jointw_streamflow.csv"
    if fa.exists() and fb.exists():
        a, b = pd.read_csv(fa), pd.read_csv(fb)
        for lab in [x for x in a.fit.unique() if x in set(b.fit)]:
            m = a[a.fit == lab].merge(b[b.fit == lab], on=["gauge", "yi", "s"], suffixes=("_a", "_b"))
            lo_ = np.log(m.obs_mm_a + 1)
            la, lb = np.log(m.model_mm_a.clip(lower=0) + 1), np.log(m.model_mm_b.clip(lower=0) + 1)
            cid = (m.gauge.astype(str) + "_" + m.yi.astype(str)).values
            cu = np.unique(cid)
            rows = [np.where(cid == c)[0] for c in cu]

            def sc(ii):
                o, x, y = lo_.values[ii], la.values[ii], lb.values[ii]
                return rmse(y - o) - rmse(x - o), np.corrcoef(y, o)[0, 1] - np.corrcoef(x, o)[0, 1]
            d0 = sc(np.arange(len(m)))
            ds = np.array([sc(np.concatenate([rows[j] for j in rng.integers(0, len(cu), len(cu))]))
                           for _ in range(n)])
            print(f"  baseflow [{lab}] log RMSE diff {d0[0]:+.2f} (90% {np.nanpercentile(ds[:, 0], 5):+.2f} to "
                  f"{np.nanpercentile(ds[:, 0], 95):+.2f}); r diff {d0[1]:+.2f} (90% "
                  f"{np.nanpercentile(ds[:, 1], 5):+.2f} to {np.nanpercentile(ds[:, 1], 95):+.2f}); "
                  f"{len(cu)} gauge-years, {len(m)} gauge-seasons, {m.gauge.nunique()} gauges")


def load_run():
    run = Path(sys.argv[2])
    args = dict(a.split("=", 1) for a in sys.argv[3:] if "=" in a)
    sw = json.loads((run / "switches.json").read_text()) if (run / "switches.json").exists() else {}
    sw.update({k: v for k, v in args.items() if k.isupper()})
    sys.argv = [sys.argv[0], str(run), "mws=auto", "cycles=1"] + [f"{k}={v}" for k, v in sw.items()]
    spec = importlib.util.spec_from_file_location("s95", ROOT / "scripts" / "95_scenarios.py")
    s95 = importlib.util.module_from_spec(spec)
    sys.modules["s95"] = s95
    spec.loader.exec_module(s95)
    D, p = s95.setup()
    return run, s95, D, p


def gauge_table(D, j53, extra=None):
    x = D.sf_obs.copy()
    x["model_mm"] = j53.sf_model(D)
    x["season"] = x.s.map({0: "K", 1: "R", 2: "Z"})
    return x


def flux():
    run, s95, D, p = load_run()
    b49, j53 = s95.b49, s95.j53
    dd1, dd2, terms = b49.simulate(D, p, keep=True)
    t = pd.concat(terms, ignore_index=True)
    hr = D.cls == "hard_rock"
    h = t[t.uid.isin(set(np.array(D.uids)[hr]))]
    cols = [c for c in ("recharge", "recharge2", "other_recharge", "channel", "return", "W1", "W2", "shortfall1",
                        "shortfall2", "discharge", "spill", "seepage", "tree_gw", "leakage", "lateral", "dS1", "dS2")
            if c in h]
    g = h.groupby("season")[cols].mean().reindex(["K", "R", "Z"])
    g.loc["year"] = g.sum()
    print(f"{run.name}: hard-rock MWS, mean mm per season (simple mean over {hr.sum()} MWS and the years)")
    print(g.round(1).T.to_string())
    if len(getattr(D, "sf_obs", [])):
        x = gauge_table(D, j53)
        print("\ngauges scored (code, catchment km2, model cover): " +
              "; ".join(f"{c} {A:.0f} km2 {cov:.0%}" for c, _, A, cov in D.sf))
        print("baseflow above each gauge, mean mm per season: observed (Lyne-Hollick) and modelled drainage")
        print(x.groupby(["gauge", "season"])[["obs_mm", "model_mm"]].agg(["mean", "count"]).round(2).to_string())
        print("by water year (all gauges):")
        x["wy"] = [b49.YEARS[i] for i in x.yi]
        print(x.pivot_table(index="wy", columns="season", values=["obs_mm", "model_mm"]).round(2).to_string())
        fg = j53.I / f"basin_{j53.BASIN}_gauges_mws.csv"
        if fg.exists():
            gm = pd.read_csv(fg)
            keep = [c for c in ("stationCode", "stationName", "river", "share_above_dams", "drainage_km2",
                                "raster_catch_km2", "flag") if c in gm]
            print(gm[gm.stationCode.isin([c for c, *_ in D.sf])][keep].to_string(index=False))


def grid():
    run, s95, D, p0 = load_run()
    b49, j53 = s95.b49, s95.j53
    hr = D.cls == "hard_rock"
    hi = b49.BOUNDS["hard_rock"]["k"][1]
    ob = D.ob[D.ob.source != "jaldoot"] if "source" in D.ob else D.ob
    deep = ob.deep.values
    rows = []
    for b in (None, 1.5, 2.0, 2.5, 3.0):
        for ks in (0.25, 0.5, 1.0, 2.0, 4.0):
            p = dict(p0)
            p["k"] = np.where(hr, np.clip(p0["k"] * ks, 0, hi), p0["k"])
            if b is not None:
                p["b"] = np.where(hr, b, p0["b"])
            dd1, dd2, terms = b49.simulate(D, p, keep=True)
            t = pd.concat(terms, ignore_index=True)
            h = t[t.uid.isin(set(np.array(D.uids)[hr]))]
            err = b49.predict_obs(D, ob, dd1, dd2) - ob.ddtw.values
            x = gauge_table(D, j53)
            m = x.groupby("season")[["obs_mm", "model_mm"]].mean()
            lr = rmse(np.log(x.model_mm.clip(lower=0) + 1) - np.log(x.obs_mm + 1))
            ny = h.year.nunique()
            hk = h[h.season == "K"]
            rows.append(dict(b="fit" if b is None else b, k_scale=ks,
                             **{f"model_{s}": round(m.model_mm.get(s, np.nan), 2) for s in m.index},
                             bf_logrmse=round(lr, 2),
                             drain_mm_yr=round(h.discharge.sum() / ny / hr.sum(), 1),
                             kharif_gain_mm=round((hk.dS1 + hk.dS2).mean(), 0),
                             wells_all=round(rmse(err), 2), wells_shallow=round(rmse(err[~deep]), 2),
                             wells_deep=round(rmse(err[deep]), 2)))
            print(rows[-1], flush=True)
    x = gauge_table(D, j53)
    print("observed baseflow, mean mm per season: " +
          ", ".join(f"{s} {v:.2f}" for s, v in x.groupby("season").obs_mm.mean().items()))
    out = run / "data" / "processed" / "diag_grid.csv"
    pd.DataFrame(rows).to_csv(out, index=False)
    print(f"written {out}")


def sfscore():
    """baseflow score of a saved run against the gauge targets built with the switches given (e.g. GAUGE_SCREEN=2)"""
    run, s95, D, p = load_run()
    b49, j53 = s95.b49, s95.j53
    b49.simulate(D, p)
    if not len(getattr(D, "sf_obs", [])):
        print(f"{run.name}: no gauge-seasons pass with these switches")
        return
    x = gauge_table(D, j53)
    lo, lm = np.log(x.obs_mm + 1), np.log(x.model_mm.clip(lower=0) + 1)
    print(f"{run.name}: {len(x)} gauge-seasons at {x.gauge.nunique()} gauges; log(mm+1) " +
          str({k: round(float(v), 2) for k, v in b49.metrics(lo, lm).items() if np.isscalar(v)}))
    print(x.groupby(["gauge", "season"])[["obs_mm", "model_mm"]].agg(["mean", "count"]).round(2).to_string())


def blockjoin():
    """how much the CGWB figures per MWS change when blocks are joined by state and name instead of name alone"""
    run, s95, D, p = load_run()
    b49 = s95.b49
    uids = list(D.uids)
    res = {}
    for mode in ("name", "state"):
        b49.BLOCK_JOIN = mode
        o = b49.cgwb_other_recharge(uids)
        o = o.reindex(uids) if hasattr(o, "reindex") else o
        res[mode] = pd.DataFrame({"rain": b49.cgwb_rain_recharge(uids).values,
                                  "other": np.asarray(o).reshape(len(uids), -1).sum(1)}, index=uids)
    a, b = res["name"], res["state"]
    for k in ("rain", "other"):
        d = (b[k] - a[k])
        ch = d.abs() > 0.5
        print(f"{k} recharge, mm/yr: {int(ch.sum())} of {len(a)} MWS change by more than 0.5 mm "
              f"({int((a[k].notna() & b[k].isna()).sum())} lose their figure); among those the median change is "
              f"{d[ch].median():+.1f} mm, 5-95% {d[ch].quantile(.05):+.1f} to {d[ch].quantile(.95):+.1f}; "
              f"basin mean {a[k].mean():.1f} -> {b[k].mean():.1f}")
    out = a.join(b, lsuffix="_name", rsuffix="_state")
    out.to_csv(run / "data" / "processed" / "diag_blockjoin.csv")


def d0grid():
    run, s95, D, p0 = load_run()
    b49, j53 = s95.b49, s95.j53
    hr = D.cls == "hard_rock"
    lo, hi = b49.BOUNDS["hard_rock"]["d0"]
    ob = D.ob[D.ob.source != "jaldoot"] if "source" in D.ob else D.ob
    deep = ob.deep.values
    print(f"fitted hard-rock d0: median {np.median(p0['d0'][hr]):.2f} m, 5-95% "
          f"{np.percentile(p0['d0'][hr], 5):.2f}-{np.percentile(p0['d0'][hr], 95):.2f}")
    rows = []
    for b in (None, 2.5):
        for sh in (-3.0, -2.0, -1.0, 0.0, 1.0, 2.0, 4.0):
            p = dict(p0)
            p["d0"] = np.where(hr, np.clip(p0["d0"] + sh, lo, hi), p0["d0"])
            if b is not None:
                p["b"] = np.where(hr, b, p0["b"])
            dd1, dd2, terms = b49.simulate(D, p, keep=True)
            t = pd.concat(terms, ignore_index=True)
            h = t[t.uid.isin(set(np.array(D.uids)[hr]))]
            err = b49.predict_obs(D, ob, dd1, dd2) - ob.ddtw.values
            x = gauge_table(D, j53)
            m = x.groupby("season")[["obs_mm", "model_mm"]].mean()
            xr = x[x.season == "R"]
            rows.append(dict(b="fit" if b is None else b, d0_shift=sh,
                             **{f"model_{s_}": round(m.model_mm.get(s_, np.nan), 2) for s_ in m.index},
                             bf_logrmse=round(rmse(np.log(x.model_mm.clip(lower=0) + 1) - np.log(x.obs_mm + 1)), 2),
                             r_rabi_years=round(float(np.corrcoef(xr.obs_mm, xr.model_mm)[0, 1]), 2),
                             drain_mm_yr=round(h.discharge.sum() / h.year.nunique() / hr.sum(), 1),
                             wells_all=round(rmse(err), 2), wells_shallow=round(rmse(err[~deep]), 2),
                             wells_deep=round(rmse(err[deep]), 2)))
            print(rows[-1], flush=True)
    pd.DataFrame(rows).to_csv(run / "data" / "processed" / "diag_d0grid.csv", index=False)


def features():
    """Inputs of the balance per MWS, year and season, as the model sees them (after the run's switches), with no
    fitted parameter or simulated state in it. WHY: the benchmark asks how much of the well changes the INPUTS can
    explain when the method is free of the model's structure; anything fitted to wells would leak the answer."""
    run, s95, D, p = load_run()
    b49 = s95.b49
    yrs = list(b49.YEARS)
    uu = sorted(set(D.ob.uid)) if "uid" in D.ob else [D.uids[i] for i in sorted(set(D.ob.i))]
    ii = [D.ix[u] for u in uu]
    rows = []
    cube = {"surplus_mm": D.sp, "p_minus_q_minus_et_mm": D.dg, "runoff_mm": D.q, "pump_mm": D.W,
            "pump_shallow_mm": D.W1, "pump_deep_mm": D.W2, "recharge_shape": D.rshape, "tree_gw_mm": D.treegw,
            "homes_animals_mm": D.pa1 + D.pa2}
    seas = {"other_recharge_mm": D.ro, "industry_mm": D.ind1 + D.ind2}
    stat = {"cgwb_rain_recharge_mm": D.rr, "area_ha": D.area, "elev_m": D.elev, "sy_norm": D.sy_norm,
            "depth1_start_m": D.d1_0, "depth2_start_m": D.d2_0}
    for u, i in zip(uu, ii):
        for yk, y in enumerate(yrs):
            for s in range(3):
                r = dict(uid=u, year=y, s=s, region=D.region[i], subtype=D.subtype[i], tehsil=D.tehsil[i])
                for k, a in cube.items():
                    a = np.asarray(a)
                    r[k] = float(a[i, yk, s]) if a.ndim == 3 and yk < a.shape[1] else np.nan
                for k, a in seas.items():
                    a = np.asarray(a)
                    r[k] = float(a[i, s]) if a.ndim == 2 else np.nan
                for k, a in stat.items():
                    a = np.asarray(a, dtype=float)
                    r[k] = float(a[i]) if a.ndim == 1 and len(a) == D.n else np.nan
                rows.append(r)
    out = pd.DataFrame(rows)
    f = run / "data" / "processed" / "ml_features.csv.gz"
    out.round(4).to_csv(f, index=False)
    # the folds of the districts-left-out test, as 53 forms them: a tehsil's first district in the fortnight table
    fd = pd.read_csv(ROOT / "data" / "interim" / "mws_fortnight_pilots.csv.gz", usecols=["district", "tehsil"])
    fd = fd.drop_duplicates("tehsil")
    fd.to_csv(run / "data" / "processed" / "ml_folds.csv", index=False)
    print(f"{len(out)} rows, {len(uu)} MWS with wells, {len(yrs)} years -> {f}; {len(fd)} tehsils in ml_folds.csv")


def close():
    run, s95, D, p = load_run()
    b49, j53 = s95.b49, s95.j53
    dd1, dd2, terms = b49.simulate(D, p, keep=True)
    t = pd.concat(terms, ignore_index=True)
    ix = pd.Series(range(D.n), index=D.uids)
    t["hr"] = (D.cls == "hard_rock")[ix.reindex(t.uid).values]
    t["sy2"], t["sd2"] = p["sy2"][ix.reindex(t.uid).values], p["sd2"][ix.reindex(t.uid).values]
    gset = set()
    for _, idx, _, _ in getattr(D, "sf", []):
        gset |= set(np.array(D.uids)[idx])
    t["above_gauge"] = t.uid.isin(gset)
    for lab, h in (("hard rock, all", t[t.hr]), ("hard rock above the scored gauges", t[t.hr & t.above_gauge])):
        if not len(h):
            continue
        print(f"\n{lab}: {h.uid.nunique()} MWS")
        z = h[h.season == "Z"].sort_values(["uid", "year"])
        y = h.groupby(["uid", "year"])[["dS1", "dS2"]].sum().reset_index().merge(
            z[["uid", "year", "dtw1", "dtw2", "sy1", "sy2", "sd2"]], on=["uid", "year"]).sort_values(["uid", "year"])
        y["d1prev"], y["d2prev"] = y.groupby("uid").dtw1.shift(), y.groupby("uid").dtw2.shift()
        y = y.dropna(subset=["d1prev"])
        y["imp1"] = -(y.dtw1 - y.d1prev) * y.sy1 * 1000
        y["imp2_sy2"], y["imp2_sd2"] = -(y.dtw2 - y.d2prev) * y.sy2 * 1000, -(y.dtw2 - y.d2prev) * y.sd2 * 1000
        print(f"  shallow store, mean per year: net terms dS1 {y.dS1.mean():+.1f} mm; change in May depth "
              f"{(y.dtw1 - y.d1prev).mean():+.2f} m = {y.imp1.mean():+.1f} mm at sy1; not in the depth "
              f"{(y.dS1 - y.imp1).mean():+.1f} mm")
        print(f"  deep store, mean per year: net terms dS2 {y.dS2.mean():+.1f} mm; change in May depth "
              f"{(y.dtw2 - y.d2prev).mean():+.2f} m = {y.imp2_sy2.mean():+.1f} mm at sy2, {y.imp2_sd2.mean():+.1f} at sd2")
        print("  by year: " + "; ".join(f"{yr} dS1 {a:+.0f} dS2 {b_:+.0f}" for yr, a, b_ in
                                        y.groupby("year")[["dS1", "dS2"]].mean().itertuples()))
        for sn in ("K", "R", "Z"):
            x = h[h.season == sn]
            print(f"  end of {sn}: shallow depth median {x.dtw1.median():.2f} m, at the surface (< 0.05 m) "
                  f"{(x.dtw1 < 0.05).mean():.0%}, above 1 m {(x.dtw1 < 1).mean():.0%}; deep depth median "
                  f"{x.dtw2.median():.2f} m, at the surface {(x.dtw2 < 0.05).mean():.0%}")
        w = h.groupby("season")[["W1", "W2"]].mean().sum(axis=1)
        print(f"  pumping share by season K/R/Z: " + "/".join(f"{w[s_] / w.sum():.0%}" for s_ in ("K", "R", "Z")))
        print(f"  mean d0 {p['d0'][ix.reindex(h.uid.unique()).values].mean():.2f} m, k "
              f"{p['k'][ix.reindex(h.uid.unique()).values].mean():.3f}, a (recharge factor) "
              f"{p['a'][ix.reindex(h.uid.unique()).values].mean():.2f}")


if __name__ == "__main__":
    {"boot": boot, "flux": flux, "grid": grid, "d0grid": d0grid, "close": close, "sfscore": sfscore, "blockjoin": blockjoin,
     "features": features}[MODE]()
