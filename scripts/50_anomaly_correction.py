"""Learned correction of the balance model's year-to-year anomalies, with covariates that may set how strongly
a micro-watershed's wells respond to rainfall anomalies ("inflation factors").

Where this fits (PROCESS_FLOW §5 item 10, strategy S5): the balance (script 49) gets the direction of the
year-to-year swings in well levels right but not their size, and local effects matter. This step learns,
from wells, how the response to a rain anomaly is amplified or damped by position and setting, and is
tested with the same splits as the balance (leave one tehsil out; fit 2017-21, test 2022-24).

Target: observed anomaly of a well's seasonal level change (its change minus its own mean change, for
  May->Nov "K" and Nov->May "RZ"). Positive = deeper than usual.
Drivers (vary by year): balance-model anomaly (out of tehsil, from script 49), rain anomaly of the season
  (K: June-October rain; RZ: that monsoon's rain and the November-May rain), rain-surplus anomaly,
  groundwater withdrawal anomaly (script 48).
Covariates (fixed per MWS), each used as a multiplier on the drivers:
  - position in the drainage graph: number of MWS upstream (all India graph), log upstream area;
  - terrain: relief (max - min elevation, CoRE dem), elevation relative to neighbouring MWS (low = valley);
  - aquifer sub-type, rainfall band, deep-store well or not;
  - cropping: share of double, triple/perennial and orchard pixels (LULC v4); district crop mix from DES
    (share of rice, wheat, sugarcane and pulses in gross cropped area, 2015-2019);
  - pumping intensity: MI Census wells in use per km2 (dug, tube) and pump energy per ha.
Models compared on the same out-of-sample rows:
  zero (a well's own mean change, i.e. anomaly 0); balance anomaly as is; balance anomaly x fitted scale;
  "inflation" linear model: anomaly = sum_d driver_d x (b_d + sum_j c_dj x covariate_j) (ridge);
  gradient boosting on drivers and covariates (scikit-learn HistGradientBoostingRegressor).
Outputs: data/processed/anomaly_validation.csv, anomaly_inflation_coefs.csv, anomaly_features.csv.gz
Usage  : python scripts/50_anomaly_correction.py [repo_root]
"""
import ast
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.linear_model import RidgeCV
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

ROOT = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parents[1]
I, P = ROOT / "data" / "interim", ROOT / "data" / "processed"


def upstream_counts(uids):
    con = pd.read_csv(I / "mws_connectivity.csv.gz", dtype={"uid": str})
    up = {u: ast.literal_eval(s) if isinstance(s, str) and s.startswith("[") else []
          for u, s in zip(con.uid, con.upstream)}
    memo = {}

    def count(u):  # iterative DFS over the upstream tree
        if u in memo:
            return memo[u]
        stack, order, seen = [u], [], set()
        while stack:
            v = stack.pop()
            if v in seen:
                continue
            seen.add(v)
            order.append(v)
            stack.extend(w for w in up.get(v, []) if w not in memo)
        for v in reversed(order):
            if v not in memo:
                memo[v] = sum(1 + memo.get(w, 0) for w in up.get(v, []))
        return memo[u]
    return pd.Series({u: count(u) for u in uids})


def static_covariates(uids, tehsil_of, district_of):
    c = pd.DataFrame(index=pd.Index(uids, name="uid"))
    c["n_upstream"] = np.log1p(upstream_counts(uids))
    dem = pd.read_csv(ROOT / "data" / "raw" / "core_stack" / "static" / "dem.csv", dtype={"uid": str}) \
        .drop_duplicates("uid").set_index("uid")
    c["relief_m"] = (dem.max_elevation - dem.min_elevation).reindex(uids)
    adj = pd.read_csv(I / "mws_adjacency_pilots.csv", dtype={"uid_a": str, "uid_b": str})
    e = dem.mean_elevation
    pairs = pd.concat([adj[["uid_a", "uid_b"]], adj.rename(columns={"uid_a": "uid_b", "uid_b": "uid_a"})[
        ["uid_a", "uid_b"]]])
    pairs["eb"] = pairs.uid_b.map(e)
    c["rel_elev_m"] = (e.reindex(uids) - pairs.groupby("uid_a").eb.mean().reindex(uids))
    reg = pd.read_csv(I / "mws_regions_pilots.csv", dtype={"uid": str}).set_index("uid")
    for t in ["alluvium", "basalt", "granite_gneiss", "sedimentary", "schist_quartzite"]:
        c[f"aq_{t}"] = (reg.subtype.reindex(uids) == t).astype(float)
    c["rain_band"] = reg.band.reindex(uids).map({"P<750": 0, "P750-1000": 1, "P>1000": 2}).astype(float)
    bw = pd.read_csv(P / "blue_water_pilots_mws.csv.gz", dtype={"uid": str})
    f = bw.groupby("uid")[["f_double", "f_triple", "f_orchards"]].median()
    c = c.join(f)
    mi = pd.read_csv(P / "mi6_mws_season_energy_pilots.csv", dtype={"uid": str}).groupby("uid").sum(numeric_only=True)
    km2 = mi.area_intersect_ha / 100
    c["dug_wells_km2"] = (mi.n_in_use_dgw / km2).reindex(uids)
    c["tube_wells_km2"] = ((mi.n_in_use_stw + mi.n_in_use_mtw + mi.n_in_use_dtw) / km2).reindex(uids)
    e_cols = [x for x in mi.columns if x.startswith("e_")]
    c["pump_energy_ha"] = np.log1p((mi[e_cols].sum(axis=1) / mi.area_intersect_ha).reindex(uids))
    # district crop mix (DES)
    des = pd.read_csv(P / "des_crop_apy.csv.gz", low_memory=False)
    des = des[des.year_start.between(2015, 2019)]
    des["d"] = des.district.str.lower().str.strip()
    tot = des.groupby("d").area_ha.sum()
    for name, pat in [("rice", "rice"), ("wheat", "wheat"), ("sugarcane", "sugarcane"),
                      ("pulses", "gram|arhar|tur|moong|urad|masoor|lentil|pulse")]:
        sh = des[des.crop.str.lower().str.contains(pat, na=False)].groupby("d").area_ha.sum() / tot
        dmap = {k: sh.get(k, 0.0) for k in tot.index}
        c[f"dist_{name}"] = [dmap.get(str(district_of[u]).lower().split(" (")[0].strip(), np.nan) for u in uids]
    return c


def drivers(sp, f, w):
    """year-varying drivers per (uid, year, span)."""
    d = pd.to_datetime(f.date)
    f = f.assign(y=np.where(d.dt.month >= 6, d.dt.year, d.dt.year - 1), K=d.dt.month.between(6, 10),
                 sp=(f.precip_mm - f.runoff_mm - f.et_mm).clip(lower=0))
    k = f[f.K].groupby(["uid", "y"])[["precip_mm", "sp"]].sum()
    dry = f[~f.K].groupby(["uid", "y"])[["precip_mm", "sp"]].sum()
    w = w.copy()
    w["span"] = np.where(w.season == "kharif", 0, 1)
    wa = w.groupby(["uid", "wyear", "span"]).gw_mm.sum()
    x = sp[["uid", "year", "span"]].copy()
    key = list(zip(x.uid, x.year))
    x["rain_K"] = pd.Series(key).map(k.precip_mm).values
    x["sp_K"] = pd.Series(key).map(k.sp).values
    x["rain_dry"] = np.where(x.span == 1, pd.Series(key).map(dry.precip_mm).values, 0.0)
    x["sp_dry"] = np.where(x.span == 1, pd.Series(key).map(dry.sp).values, 0.0)
    x["pump"] = pd.Series(list(zip(x.uid, x.year, x.span))).map(wa).values
    return x


def anom(df, col, by=("well", "span")):
    return df[col] - df.groupby(list(by))[col].transform("mean")


def metrics(o, p):
    o, p = np.asarray(o, float), np.asarray(p, float)
    ok = np.isfinite(o) & np.isfinite(p)
    o, p = o[ok], p[ok]
    r = np.corrcoef(o, p)[0, 1] if p.std() > 0 else np.nan
    return dict(n=len(o), rmse=np.sqrt(np.mean((p - o) ** 2)), r=r, skill_vs_zero=1 - np.mean((p - o) ** 2) / np.mean(o ** 2))


def main():
    sp = pd.read_csv(P / "balance_predictions_spatial.csv.gz", dtype={"uid": str, "station_id": str})
    f = pd.read_csv(I / "mws_fortnight_pilots.csv.gz", dtype={"uid": str})
    info = f.drop_duplicates("uid").set_index("uid")
    w = pd.read_csv(P / "gw_withdrawals_pilots.csv.gz", dtype={"uid": str})
    uids = sorted(sp.uid.unique())
    cov = static_covariates(uids, info.tehsil, info.district)
    x = drivers(sp, f, w)
    df = pd.concat([sp.reset_index(drop=True), x.drop(columns=["uid", "year", "span"]).reset_index(drop=True)], axis=1)
    df = df.join(cov, on="uid")
    df["deep_f"] = df.deep.astype(float)
    df["is_aby"] = (df.source == "aby").astype(float)
    df["n_well"] = df.groupby("well").ddtw.transform("size")
    df = df[df.n_well >= 4].copy()
    # drivers as anomalies within each well and span
    drv = ["model_anom", "rain_K_a", "sp_K_a", "rain_dry_a", "sp_dry_a", "pump_a"]
    df["model_anom"] = df.pred_anom
    for c in ["rain_K", "sp_K", "rain_dry", "sp_dry", "pump"]:
        df[c + "_a"] = anom(df, c)
    df["y"] = df.obs_anom
    covs = [c for c in cov.columns] + ["deep_f", "is_aby"]
    for c in covs:
        df[c] = df[c].fillna(df[c].median())
    # inflation design: driver x (1, standardised covariates)
    Z = (df[covs] - df[covs].mean()) / df[covs].std().replace(0, 1)
    cols = {}
    for d_ in drv:
        cols[d_] = df[d_].values
        for c in covs:
            cols[f"{d_}*{c}"] = df[d_].values * Z[c].values
    Xinf = pd.DataFrame(cols, index=df.index).fillna(0)
    Xgb = df[drv + covs].copy()
    df.round(4).to_csv(P / "anomaly_features.csv.gz", index=False)

    splits = []
    for t in sorted(df.tehsil.unique()):
        splits.append((f"spatial: leave out {t}", df.tehsil != t, df.tehsil == t))
    temporal = ("temporal: fit 2017-21, test 2022-24", df.year <= 2021, df.year >= 2022)

    def run(split_list):
        preds = defaultdict(lambda: pd.Series(np.nan, index=df.index))
        for _, tr, te in split_list:
            ytr = df.y[tr]
            preds["zero"][te] = 0.0
            preds["balance anomaly"][te] = df.model_anom[te]
            s = np.sum(df.model_anom[tr] * ytr) / np.sum(df.model_anom[tr] ** 2)
            preds["balance anomaly x scale"][te] = s * df.model_anom[te]
            m = make_pipeline(StandardScaler(), RidgeCV(alphas=np.logspace(-1, 4, 20))).fit(Xinf[tr], ytr)
            preds["inflation (ridge)"][te] = m.predict(Xinf[te])
            g = HistGradientBoostingRegressor(max_iter=300, learning_rate=0.05, max_leaf_nodes=15,
                                              min_samples_leaf=40, l2_regularization=1.0, random_state=0)
            preds["gradient boosting"][te] = g.fit(Xgb[tr], ytr).predict(Xgb[te])
        return preds

    rows = []
    sp_pred = run(splits)
    for m, p in sp_pred.items():
        rows.append(dict(test="spatial: leave one tehsil out", subset="all wells", method=m, **metrics(df.y, p)))
        for deep, idx in df.groupby("deep").groups.items():
            rows.append(dict(test="spatial: leave one tehsil out",
                             subset="deep-store wells" if deep else "shallow-store wells", method=m,
                             **metrics(df.y[idx], p[idx])))
        for sp_, idx in df.groupby("span").groups.items():
            rows.append(dict(test="spatial: leave one tehsil out", subset="May-Nov (K)" if sp_ == 0 else "Nov-May (RZ)",
                             method=m, **metrics(df.y[idx], p[idx])))
    tp = run([temporal])
    te = df.year >= 2022
    for m, p in tp.items():
        rows.append(dict(test=temporal[0], subset="all wells", method=m, **metrics(df.y[te], p[te])))
    val = pd.DataFrame(rows)
    val.round(3).to_csv(P / "anomaly_validation.csv", index=False)

    # coefficients of the inflation model on all data (standardised)
    m = make_pipeline(StandardScaler(), RidgeCV(alphas=np.logspace(-1, 4, 20))).fit(Xinf, df.y)
    coef = pd.Series(m[-1].coef_, index=Xinf.columns)
    coef = coef.reindex(coef.abs().sort_values(ascending=False).index)
    coef.round(4).to_csv(P / "anomaly_inflation_coefs.csv", header=["coef_std"])
    pd.set_option("display.width", 200)
    print(f"{df.well.nunique()} wells, {len(df)} anomalies")
    print(val.pivot_table(index=["test", "subset"], columns="method", values="r").round(2).to_string())
    print(val.pivot_table(index=["test", "subset"], columns="method", values="skill_vs_zero").round(2).to_string())
    print("largest inflation terms (standardised):")
    print(coef.head(15).round(3).to_string())


if __name__ == "__main__":
    main()
