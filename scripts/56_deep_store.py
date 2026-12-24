"""Deep store, first step: long-term trend and seasonal amplitude of deep-store wells, and how far MI Census
tube-well pumping and the setting predict them in a tehsil left out.

Why: deep-store wells (ABY piezometers, tube and bore wells, wells deeper than 30 m) respond to pumping from the
fractured zone and to regional flow, not to the shallow store's seasonal cycle (shallow and deep changes share the
seasonal cycle, r 0.65, but not year-to-year variation, r 0.2; PROCESS_FLOW item 22). For U3 the deep store is
therefore described by its multi-year trend and a "declining" flag, driven by tube-well pumping, irrigation demand,
stage of extraction and aquifer thickness, rather than by a seasonal swing.

Inputs : data/processed/wells_levels_campaign_{aby,cgwb_dugwell,indiawris}.csv.gz, data/interim/wells_mws_pilots.csv,
         data/processed/mi6_mws_season_energy_pilots.csv, the 55 observation table (OBS, for MWS static drivers)
Outputs: data/processed/deep_well_trends.csv      per well: trends (Theil-Sen, m/yr, + = deepening), amplitude,
                                                  drivers, out-of-tehsil predictions
         data/processed/deep_store_skill.csv      skill of each predictor, leaving each tehsil out
Usage  : python scripts/56_deep_store.py [repo_root] [obs_table.csv.gz]
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import spearmanr, theilslopes

ROOT = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parents[1]
P, I = ROOT / "data" / "processed", ROOT / "data" / "interim"
OBS = Path(sys.argv[2]) if len(sys.argv) > 2 else P / "ml_observations.csv.gz"
Y0, Y1, TREND_FROM = 2005, 2024, 2010
DECLINE = 0.25  # m/yr of pre-monsoon deepening that counts as "declining"
FEAT = ["l_tw_per_km2", "l_tw_energy_per_ha", "deep_tw_share", "l_dug_per_km2", "soge_pct", "precip_mm",
        "recharge_mm", "irr_mm", "paddy", "sub_code", "drain_density", "valley", "canal", "log_thick"]


def load_levels():
    mp = (pd.read_csv(I / "wells_mws_pilots.csv", dtype={"station_id": str, "uid": str})
          .drop_duplicates(["source", "station_id"]))
    lv = pd.concat([pd.read_csv(P / f"wells_levels_campaign_{s}.csv.gz", dtype={"station_id": str},
                                usecols=["station_id", "year", "season", "dtw_m", "source"])
                    for s in ("aby", "cgwb_dugwell", "indiawris")])
    lv = lv.merge(mp[["source", "station_id", "uid", "lat", "lon", "well_type", "well_depth_m"]],
                  on=["source", "station_id"])
    lv = lv[lv.year.between(Y0, Y1) & lv.season.isin(["season2", "season4"]) & lv.dtw_m.between(0, 300)]
    lv = lv[~(lv.well_depth_m.notna() & (lv.dtw_m > lv.well_depth_m + 2))]  # dry-well readings
    wt = lv.well_type.fillna("").str.lower()
    lv["deep"] = (lv.source == "aby") | wt.str.contains("tube|bore|piezo") | (lv.well_depth_m > 30)
    # the same well listed by two sources: keep the source with most readings at each location (~100 m)
    lv["loc"] = lv.lat.round(3).astype(str) + "_" + lv.lon.round(3).astype(str)
    keep = (lv.groupby(["loc", "source", "station_id"]).size().rename("n").reset_index()
            .sort_values("n", ascending=False).drop_duplicates("loc"))
    return lv.merge(keep[["source", "station_id"]], on=["source", "station_id"])


def per_well(g):
    out = {}
    for s, lab in (("season2", "pre"), ("season4", "post")):  # May (pre-monsoon), November (post-monsoon)
        x = g[g.season == s].groupby("year").dtw_m.median()
        x = x[x.index >= TREND_FROM]
        if len(x) >= 6 and x.index.max() - x.index.min() >= 7:
            out[f"trend_{lab}"] = theilslopes(x.values, x.index.values)[0]
            out[f"n_{lab}"] = len(x)
    pv = g.pivot_table(index="year", columns="season", values="dtw_m")
    if {"season2", "season4"} <= set(pv.columns):
        a = (pv.season2 - pv.season4).dropna()
        if len(a) >= 3:
            out["amp"] = a.median()
    out["dtw_pre_med"] = g[g.season == "season2"].dtw_m.median()
    return out


def drivers():
    E = pd.read_csv(P / "mi6_mws_season_energy_pilots.csv", dtype={"uid": str})
    ar = E.matched_ha.where(E.matched_ha > 0)
    tw = ["stw", "mtw", "dtw"]
    n_tw = E[[f"n_in_use_{t}" for t in tw]].fillna(0).sum(axis=1)
    E["tw_per_km2"] = n_tw / ar * 100
    E["dug_per_km2"] = E.n_in_use_dgw.fillna(0) / ar * 100
    ecols = [c for c in E.columns if any(c.startswith(f"e_{t}_") for t in tw)]
    E["tw_energy_per_ha"] = E[ecols].fillna(0).sum(axis=1) / ar
    E["deep_tw_share"] = (E.n_in_use_dtw.fillna(0) + E.n_in_use_mtw.fillna(0)) / (n_tw + 1e-9)
    return E[["uid", "tehsil", "tw_per_km2", "dug_per_km2", "tw_energy_per_ha", "deep_tw_share"]].drop_duplicates("uid")


def main():
    # imported here, so that other scripts (93) can reuse load_levels / per_well without scikit-learn
    from sklearn.ensemble import HistGradientBoostingClassifier, HistGradientBoostingRegressor
    from sklearn.metrics import roc_auc_score
    lv = load_levels()
    rows = []
    for k, g in lv.groupby(["source", "station_id", "uid", "deep"]):
        d = per_well(g)
        d.update(dict(zip(["source", "station_id", "uid", "deep"], k)))
        rows.append(d)
    W = pd.DataFrame(rows)
    O = pd.read_csv(OBS, dtype={"uid": str, "station_id": str}, low_memory=False)
    st = ["soge_pct", "precip_mm", "recharge_mm", "irr_mm", "paddy", "sub_code", "drain_density", "valley", "canal",
          "subtype"]
    S = O.groupby("uid")[st].first().reset_index()
    th = O.groupby(["source", "station_id"]).log_thick.first().rename("log_thick").reset_index()
    X = (W.merge(drivers(), on="uid", how="left").merge(S, on="uid", how="left")
         .merge(th, on=["source", "station_id"], how="left"))
    X["tehsil"] = X.tehsil.fillna(X.uid.map(O.groupby("uid").tehsil.first()))
    X = X[X.tehsil.notna()].reset_index(drop=True)
    for c in ("tw_per_km2", "tw_energy_per_ha", "dug_per_km2"):
        X["l_" + c] = np.log1p(X[c])

    skill = []
    d = X[X.deep & X.trend_pre.notna()].copy()
    d["declining"] = (d.trend_pre > DECLINE).astype(int)
    p_reg, p_cls, p_type = (np.full(len(d), np.nan) for _ in range(3))
    for t in d.tehsil.unique():
        tr, te = (d.tehsil != t).values, (d.tehsil == t).values
        p_type[te] = d.loc[te, "subtype"].map(d[tr].groupby("subtype").declining.mean()).fillna(
            d.loc[tr, "declining"].mean()).values
        p_reg[te] = HistGradientBoostingRegressor(max_iter=200, learning_rate=0.05, max_leaf_nodes=6,
                                                  min_samples_leaf=15, l2_regularization=1.0, random_state=0
                                                  ).fit(d.loc[tr, FEAT], d.loc[tr, "trend_pre"]).predict(d.loc[te, FEAT])
        p_cls[te] = HistGradientBoostingClassifier(max_iter=150, learning_rate=0.05, max_leaf_nodes=6,
                                                   min_samples_leaf=15, l2_regularization=1.0, random_state=0
                                                   ).fit(d.loc[tr, FEAT], d.loc[tr, "declining"]
                                                         ).predict_proba(d.loc[te, FEAT])[:, 1]
    d["trend_pre_pred"], d["p_declining"] = p_reg, p_cls
    skill += [{"target": "deep pre-monsoon trend", "model": "GBM on drivers", "metric": "Spearman",
               "value": spearmanr(p_reg, d.trend_pre).statistic},
              {"target": "deep declining flag", "model": "aquifer-type rate", "metric": "AUC",
               "value": roc_auc_score(d.declining, p_type)},
              {"target": "deep declining flag", "model": "GBM on drivers", "metric": "AUC",
               "value": roc_auc_score(d.declining, p_cls)}]
    tm = d.groupby("tehsil").agg(obs=("declining", "mean"), pred=("p_declining", "mean"))
    skill.append({"target": "tehsil share of deep wells declining", "model": "GBM on drivers", "metric": "Spearman",
                  "value": spearmanr(tm.obs, tm.pred).statistic})
    X = X.merge(d[["source", "station_id", "trend_pre_pred", "p_declining"]], on=["source", "station_id"], how="left")
    X.to_csv(P / "deep_well_trends.csv", index=False)
    S = pd.DataFrame(skill)
    S.to_csv(P / "deep_store_skill.csv", index=False)
    print(f"deep wells with a trend: {len(d)} in {d.tehsil.nunique()} tehsils; share declining {d.declining.mean():.2f}")
    print(S.round(2).to_string(index=False))


if __name__ == "__main__":
    main()
