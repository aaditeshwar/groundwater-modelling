#!/usr/bin/env python
"""Machine-learning benchmark of well-level changes (27 Dec 2026).

WHY: the balance model is one way of turning its inputs (rain surplus, runoff, pumping, CGWB recharge, aquifer and
terrain classes) into well-level changes. A boosted-tree regression on the SAME inputs, scored in the SAME two tests
(districts left out in turn; fitted to 2017-21 and scored on 2022-23), shows how much of the changes those inputs can
explain when the method is free of the model's structure, and so how much of the model's error is structure and
how much is data. It is a yardstick only: it cannot answer what-if questions, which is what the balance is for.

  python scripts/99d_ml_benchmark.py <run>      (after: python scripts/94_diagnostics.py features <run>)
needs lightgbm (not in the NFS venv: run where it is installed); reads <run>/data/processed/{ml_features.csv.gz, ml_folds.csv,
jointw_predictions_spatial.csv.gz, jointw_predictions_temporal.csv.gz} and data/interim/{mws_covariates_pilots.csv,
wells_mws_pilots.csv}; writes <run>/data/processed/ml_benchmark.csv and ml_benchmark_predictions.csv.

Rows of the table: the regression with the inputs only; with the first May depth of the MWS as well (the balance uses
it too); the balance itself; no change; the mean change by season and store taken from the other districts (or the
earlier years); the balance after a straight-line recalibration per season and store on the other districts.
"""
import sys
import warnings
from pathlib import Path

import lightgbm as lgb
import numpy as np
import pandas as pd

warnings.filterwarnings("ignore")
ROOT = Path(__file__).resolve().parents[1]
R = Path(sys.argv[1]) / "data" / "processed"
I = ROOT / "data" / "interim"
DYN = ["surplus_mm", "p_minus_q_minus_et_mm", "runoff_mm", "pump_mm", "pump_shallow_mm", "pump_deep_mm",
       "recharge_shape", "homes_animals_mm", "other_recharge_mm", "industry_mm"]


def rm(e):
    return float(np.sqrt(np.mean(np.square(e))))


def mk():
    return lgb.LGBMRegressor(n_estimators=300, learning_rate=0.03, num_leaves=8, min_child_samples=30, subsample=0.8,
                             subsample_freq=1, colsample_bytree=0.7, reg_lambda=5, verbose=-1, random_state=1)


def main():
    ft = pd.read_csv(R / "ml_features.csv.gz", dtype={"uid": str})
    fo = pd.read_csv(R / "ml_folds.csv").drop_duplicates("tehsil").set_index("tehsil").district
    sp = pd.read_csv(R / "jointw_predictions_spatial.csv.gz", dtype={"uid": str, "station_id": str})
    te = pd.read_csv(R / "jointw_predictions_temporal.csv.gz", dtype={"uid": str, "station_id": str})
    cv = pd.read_csv(I / "mws_covariates_pilots.csv", dtype={"uid": str})
    wm = pd.read_csv(I / "wells_mws_pilots.csv", dtype={"uid": str, "station_id": str})
    w = ft.pivot_table(index=["uid", "year"], columns="s", values=DYN)
    w.columns = [f"{a}_s{b}" for a, b in w.columns]
    w = w.reset_index()
    prev = w.copy()
    prev["year"] += 1
    prev = prev.rename(columns={c: c + "_prev" for c in w.columns if c not in ("uid", "year")})
    sta = ["cgwb_rain_recharge_mm", "area_ha", "elev_m", "sy_norm", "depth1_start_m", "depth2_start_m"]
    st = ft.drop_duplicates("uid")[["uid", "region", "subtype"] + sta]

    def build(o):
        x = o.merge(w, on=["uid", "year"], how="left").merge(prev, on=["uid", "year"], how="left") \
            .merge(st, on="uid", how="left").merge(cv, on="uid", how="left")
        x = x.merge(wm[["source", "station_id", "well_depth_m"]].drop_duplicates(["source", "station_id"]),
                    on=["source", "station_id"], how="left")
        x["district"] = x.tehsil.map(fo)
        for c in ("region", "subtype"):
            x[c + "_c"] = x[c].astype("category").cat.codes
        x["deep_i"] = x.deep.astype(int)
        return x
    X, T = build(sp), build(te)
    base = [c for c in X.columns if c.endswith(("_s0", "_s1", "_s2", "_prev"))] + [c for c in cv.columns if c != "uid"] \
        + ["cgwb_rain_recharge_mm", "area_ha", "elev_m", "sy_norm", "region_c", "subtype_c", "deep_i", "span",
           "well_depth_m"]
    sets = {"regression, inputs only": base,
            "regression, inputs + first May depth": base + ["depth1_start_m", "depth2_start_m"]}
    tr = X[X.year <= 2021]
    preds, rows = {}, []

    def row(name, p, pt):
        r = dict(method=name)
        for lab, o, pp in (("left out", X, p), ("later", T, pt)):
            e = o.ddtw.values - pp
            r[lab + " all"], r[lab + " shallow"], r[lab + " deep"] = rm(e), rm(e[~o.deep.values]), rm(e[o.deep.values])
        s = ~X.deep.values
        r["shallow slope"] = np.polyfit(X.ddtw.values[s], p[s], 1)[0] if np.std(p[s]) > 0 else 0.0
        df = X.assign(pp=p)
        oa = df.ddtw - df.groupby(["well", "span"]).ddtw.transform("mean")
        pa = df.pp - df.groupby(["well", "span"]).pp.transform("mean")
        r["anomaly corr"] = np.corrcoef(oa, pa)[0, 1] if pa.std() > 0 else 0.0
        rows.append(r)
        preds[name] = p
    for nm, cols in sets.items():
        p = np.zeros(len(X))
        for d in X.district.unique():
            m = (X.district == d).values
            p[m] = mk().fit(X.loc[~m, cols], X.loc[~m, "ddtw"]).predict(X.loc[m, cols])
        row(nm, p, mk().fit(tr[cols], tr.ddtw).predict(T[cols]))
    row("balance model", X.pred.values, T.pred.values)
    row("no change", np.zeros(len(X)), np.zeros(len(T)))
    p, pc = np.zeros(len(X)), np.zeros(len(X))
    for d in X.district.unique():
        m = (X.district == d).values
        g = X[~m].groupby(["span", "deep"]).ddtw.mean()
        p[m] = [g.get((a, b), 0) for a, b in zip(X.span[m], X.deep[m])]
        for (dp, s_), t_ in X[~m].groupby(["deep", "span"]):
            k = m & (X.deep.values == dp) & (X.span.values == s_)
            pc[k] = np.polyval(np.polyfit(t_.pred, t_.ddtw, 1), X.pred.values[k])
    g = tr.groupby(["span", "deep"]).ddtw.mean()
    pt = np.array([g.get((a, b), 0) for a, b in zip(T.span, T.deep)])
    ptc = np.zeros(len(T))
    trp = T.iloc[0:0]  # the later-years file holds no fitted-period predictions: recalibration is scored left-out only
    row("mean change by season and store", p, pt)
    row("balance, recalibrated by season and store", pc, np.where(len(trp) > 0, ptc, T.pred.values))
    res = pd.DataFrame(rows).round(2)
    print(res.to_string(index=False))
    res.to_csv(R / "ml_benchmark.csv", index=False)
    print(X.groupby(["deep", "span"]).agg(n=("ddtw", "size"), observed=("ddtw", "mean"), balance=("pred", "mean"),
                                         balance_mws=("pred_mws", "mean"), well_factor=("A", "median")).round(2))
    out = X[["well", "year", "span", "deep", "district"]].assign(obs=X.ddtw, **{k.replace(" ", "_").replace(",", ""): v
                                                                              for k, v in preds.items()})
    out.round(3).to_csv(R / "ml_benchmark_predictions.csv", index=False)


if __name__ == "__main__":
    main()
