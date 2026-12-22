"""U1 engine: the hybrid model (gradient boosting on drivers + process-model outputs + starting depth) run season by
season, carrying its own predicted depth forward, tested leaving each tehsil out.

Why (STRATEGY_REVIEW 6.1): the starting depth is the single most useful input (state dependence of drainage and
pumping), but an MWS without a well has no observed depth. The engine starts such an MWS from the estimated depth
(GBM on setting + kriging, 55/56 cache column dtw_estA) and then feeds its own predicted end-of-season depth in as the
next season's start. Three modes are scored against each well's record:
  monitored  : re-anchored to the observed depth every season (a well exists)
  unmonitored: starts from the estimated depth and never sees the well (state carried)
  no state   : the hybrid without the starting depth, accumulated from the estimated depth
  fixed      : the estimated depth held constant (baseline)
Monotone constraints (MONO=1, default): more rain or surplus never deepens the water table, more withdrawal or a
deeper process-model change never raises it (ddtw > 0 = deepening).

Inputs : data/processed/ml_observations.csv.gz (55 observation table with dtw_estA)
Outputs: data/processed/u1_engine_loo.csv (per well-season: observed and predicted end depths by mode),
         data/processed/u1_engine_skill.csv
Usage  : [MONO=0|1] python scripts/58_u1_engine.py [repo_root]
"""
import os
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.metrics import roc_auc_score

ROOT = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parents[1]
P = ROOT / "data" / "processed"
MONO = os.environ.get("MONO", "1") != "0"
DRIVERS = ["span", "P", "Q", "ET", "S", "P_anom", "S_anom", "P_mon", "P_mon_prev", "W_cgwb", "W_et"]
STATIC = ["precip_mm", "sub_code", "paddy", "soge_pct", "irr_mm", "recharge_mm", "drain_density", "valley",
          "ridge_slope", "hi_order_share", "canal", "forest_share", "log_thick", "dug", "log_depth", "deepf"]
HYB = DRIVERS + STATIC + ["pred_mws", "pred", "A"]
NEG, POS = {"P", "S", "P_anom", "S_anom", "P_mon"}, {"W_cgwb", "W_et", "pred", "pred_mws"}
BANDS = [5, 10, 20, 40]


def gbm(cols):
    mono = [-1 if c in NEG else (1 if c in POS else 0) for c in cols] if MONO else None
    return HistGradientBoostingRegressor(max_iter=300, learning_rate=0.05, max_leaf_nodes=15, min_samples_leaf=40,
                                         l2_regularization=1.0, random_state=0, monotonic_cst=mono)


def main():
    O = pd.read_csv(P / "ml_observations.csv.gz", dtype={"uid": str, "station_id": str}, low_memory=False)
    O["ridge_slope"], O["deepf"] = O.ridge + O.slope, O.deep.astype(float)
    O = O[O.dtw_start.notna()].copy()
    O["t"] = O.year * 2 + O.span
    O = O.sort_values(["well", "t"]).reset_index(drop=True)
    O["run"] = (O.groupby("well").t.diff() != 1).cumsum()  # runs of consecutive seasons
    O["step"] = O.groupby("run").cumcount()
    out = []
    for te in O.tehsil.unique():
        tr = O.tehsil != te
        mA = gbm(HYB + ["dtw_start"]).fit(O.loc[tr, HYB + ["dtw_start"]], O.ddtw[tr])
        mB = gbm(HYB).fit(O.loc[tr, HYB], O.ddtw[tr])
        T = O[~tr].copy()
        T["mon"] = T.dtw_start + mA.predict(T[HYB + ["dtw_start"]])
        T["pB"] = mB.predict(T[HYB])
        T["unmonA"] = np.nan
        T["unmonB"] = np.nan
        state = T.groupby("run").dtw_estA.first()
        stateB = state.copy()
        for s in range(int(T.step.max()) + 1):
            m = T.step == s
            X = T.loc[m, HYB + ["dtw_start"]].copy()
            X["dtw_start"] = T.loc[m, "run"].map(state).values
            endA = X.dtw_start.values + mA.predict(X)
            endB = T.loc[m, "run"].map(stateB).values + T.loc[m, "pB"].values
            T.loc[m, "unmonA"], T.loc[m, "unmonB"] = endA, endB
            state = pd.Series(np.maximum(endA, 0), index=T.loc[m, "run"].values).combine_first(state)
            stateB = pd.Series(np.maximum(endB, 0), index=T.loc[m, "run"].values).combine_first(stateB)
        T["fixed"] = T.run.map(T.groupby("run").dtw_estA.first())
        T["obs_end"] = T.dtw_start + T.ddtw
        out.append(T[["tehsil", "well", "deep", "dug", "log_depth", "year", "span", "step", "obs_end", "mon",
                      "unmonA", "unmonB", "fixed"]])
    E = pd.concat(out)
    E.to_csv(P / "u1_engine_loo.csv", index=False)
    rows = []
    for lab, e in (("shallow", E[~E.deep]), ("deep", E[E.deep])):
        for c in ("mon", "unmonA", "unmonB", "fixed"):
            x = e[e[c].notna() & e.obs_end.notna()]
            err = x[c] - x.obs_end
            bp, bo = np.digitize(x[c], BANDS), np.digitize(x.obs_end, BANDS)
            rows.append({"wells": lab, "mode": c, "rmse_m": np.sqrt((err ** 2).mean()),
                         "median_abs_m": np.median(np.abs(err)), "band_right": (bp == bo).mean(),
                         "band_within_one": (np.abs(bp - bo) <= 1).mean(), "n": len(x)})
    d = E[(E.dug == 1) & (E.span == 1) & E.log_depth.notna() & ~E.deep].copy()
    wd = np.exp(d.log_depth)
    nd = (d.obs_end >= 0.85 * wd).astype(int)
    for c in ("mon", "unmonA", "unmonB", "fixed"):
        ok = d[c].notna()
        rows.append({"wells": "dug, May", "mode": c, "metric": "near-dry AUC",
                     "value": roc_auc_score(nd[ok], (d[c] / wd)[ok])})
    S = pd.DataFrame(rows)
    S.to_csv(P / "u1_engine_skill.csv", index=False)
    print(S.round(3).to_string(index=False))


if __name__ == "__main__":
    main()
