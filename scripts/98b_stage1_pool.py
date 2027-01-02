#!/usr/bin/env python
"""Stage 1 of the drainage prior on the gauges of several basins together, scored leaving a whole basin out.

Why (design note docs/STAGE1_ALL_GAUGES_DESIGN.md, 2 Jan 2027): the prior is trained on Krishna gauges and used in
eight other sub-basins. Its quoted error (leave one gauge out, inside the Krishna) says how well it interpolates among
neighbours, not how well it carries to another river. This script pools the training tables that 98_stage1.py writes
per basin (--train-table), optionally adds catchment features (rock shares, slope), and answers three questions:
  1. pooled model, leave one BASIN out: the error to quote for a prior used in a basin it was not trained in;
  2. pooled model, leave one gauge out: comparable with today's number;
  3. reference models scored on the same rows: trained on one basin only (ref=04) and applied to the others (what is
     done today), and each basin's own gauges leaving one gauge out.
The model is 98_stage1.py's: ridge regression on standardised features, alpha chosen by the left-out score.

Usage : python scripts/98b_stage1_pool.py tables=<a.csv,b.csv,...> [extra=<csv with gauge + feature columns>]
            [add=<extra columns to use, comma separated>] [feats=<table columns in place of the usual features>] [drop=<base features to leave out>] [ref=04]
            [kind=whole] [max_dams=0.8] [exclude=<basin:gauge,...>] [only=<basin:gauge,...>] [cap=<extra column>:<max>,...]
            [out=<csv of per-row predictions>]
Input : training tables (gauge, kind, wy, s, y, wb0, wb1, wb2, p0, log_area, dams, [ddens], s_K, s_R, s_Z, basin).
Output: printed scores; with out=, every gauge-season with its left-out predictions (lobo, logo, ref).
"""
import sys

import numpy as np
import pandas as pd

A = dict(a.split("=", 1) for a in sys.argv[1:] if "=" in a)
ALPHAS = [0.1, 1.0, 3.0, 10.0, 30.0, 100.0, 300.0, 1000.0]
BASE = ["wb0", "wb1", "wb2", "p0", "log_area", "dams", "ddens", "s_R", "s_Z"]


def ridge_fit(X, y, alpha):
    mu, sd = X.mean(0), X.std(0) + 1e-9
    Z1 = np.column_stack([np.ones(len(X)), (X - mu) / sd])
    R = np.eye(Z1.shape[1]) * alpha
    R[0, 0] = 0
    b = np.linalg.solve(Z1.T @ Z1 + R, Z1.T @ y)
    return lambda Xn: np.column_stack([np.ones(len(Xn)), (Xn - mu) / sd]) @ b


def left_out(X, y, groups):
    """predictions with each group left out in turn; alpha by the pooled left-out error"""
    best = None
    for alpha in ALPHAS:
        pred = np.full(len(y), np.nan)
        for g in np.unique(groups):
            m = groups == g
            if (~m).sum() > X.shape[1] + 1:
                pred[m] = ridge_fit(X[~m], y[~m], alpha)(X[m])
        r = np.sqrt(np.nanmean((pred - y) ** 2))
        if best is None or r < best[0]:
            best = (r, alpha, pred)
    return best[2], best[1]


def score(T, pred, label, by="basin"):
    """RMSE, correlation and skill against the seasonal mean of the gauges of the OTHER groups (of `by`)"""
    ok = np.isfinite(pred)
    y, s, g = T.y.values, T.s.values, T[by].values
    clim = np.full(len(y), np.nan)
    for gg in np.unique(g):
        for k in range(3):
            m, o = (g == gg) & (s == k), (g != gg) & (s == k)
            if m.any() and o.any():
                clim[m] = y[o].mean()
    rows = []
    for name, m in [("all", ok)] + [(b, ok & (T.basin.values == b)) for b in sorted(T.basin.unique())]:
        m = m & np.isfinite(clim)
        if m.sum() < 3:
            continue
        e = pred[m] - y[m]
        rows.append(dict(model=label, rows_of=name, gauges=T.gauge[m].nunique(), n=int(m.sum()), rmse=np.sqrt(np.mean(e ** 2)),
                         bias=e.mean(), r=np.corrcoef(pred[m], y[m])[0, 1] if m.sum() > 2 else np.nan,
                         skill=1 - np.sum(e ** 2) / np.sum((clim[m] - y[m]) ** 2)))
    return rows


def main():
    T = pd.concat([pd.read_csv(f, dtype={"basin": str}) for f in A["tables"].split(",")], ignore_index=True)
    T = T[T.kind == A.get("kind", "whole")].copy()
    if "dams" in T and T.dams.notna().any():      # tables from 106 (CAMELS-IND) carry no dam share; use cap=dam_mm:<mm> there
        T = T[T.dams <= float(A.get("max_dams", "0.8"))].copy()
    T["gauge"] = T.basin + ":" + T.gauge.astype(str)
    # exclude=<basin:gauge,...> leaves gauges out; only=<basin:gauge,...> keeps just those gauges in the basins it
    # names (other basins stay whole). Why: the GUARDIAN discharges (rating curve on telemetry level; basins 03, 05,
    # 08, 13) are grossly wrong at some stations (all three Tapi gauges: several times the rain), 2 Jan 2027.
    ex = set(x for x in A.get("exclude", "").split(",") if x)
    on = set(x for x in A.get("only", "").split(",") if x)
    onb = {x.split(":")[0] for x in on}
    keep = ~T.gauge.isin(ex) & (~T.basin.isin(onb) | T.gauge.isin(on))
    print(f"gauges left out by exclude=/only=: {sorted(set(T.gauge[~keep]))}")
    T = T[keep].copy()
    base = [c for c in A["feats"].split(",") if c] if A.get("feats") else BASE     # feats=<columns of the tables> replaces the usual list
    feats = [c for c in base if c in T and T[c].notna().all() and c not in A.get("drop", "").split(",")]
    if A.get("extra"):
        E = pd.read_csv(A["extra"])
        add = [c for c in A.get("add", "").split(",") if c] or [c for c in E.columns if c != "gauge"]
        T = T.merge(E[["gauge"] + add], on="gauge", how="left")
        miss = T[add].isna().any(axis=1)
        print(f"extra features {add}: {T.gauge[miss].nunique()} gauges without them are left out")
        T = T[~miss].copy()
        feats += add
        for c in [x for x in A.get("cap", "").split(",") if x]:      # cap=<column>:<value>: keep gauges at or below it
            col, val = c.split(":")
            n0 = T.gauge.nunique()
            T = T[E.set_index("gauge")[col].reindex(T.gauge).values <= float(val)].copy()
            print(f"cap {col} <= {val}: {n0 - T.gauge.nunique()} gauges left out")
    T = T.reset_index(drop=True)
    print(f"features: {feats}")
    agg = dict(gauges=("gauge", "nunique"), gauge_seasons=("y", "size"), median_log_bf=("y", "median"), median_rain_mm_day=("p0", "median"))
    if "dams" in T:
        agg["median_dams"] = ("dams", "median")
    print(T.groupby("basin").agg(**agg).round(2).to_string())
    X, y = T[feats].values, T.y.values
    rows = []
    T["lobo"], a1 = left_out(X, y, T.basin.values)
    rows += score(T, T.lobo.values, f"pooled, leave one basin out (alpha {a1})")
    T["logo"], a2 = left_out(X, y, T.gauge.values)
    rows += score(T, T.logo.values, f"pooled, leave one gauge out (alpha {a2})")
    ref = A.get("ref", "04")
    if (T.basin == ref).any():
        m = (T.basin == ref).values
        _, a3 = left_out(X[m], y[m], T.gauge.values[m])
        p = np.full(len(y), np.nan)
        p[~m] = ridge_fit(X[m], y[m], a3)(X[~m])
        T["ref"] = p
        rows += score(T, p, f"trained on basin {ref} only, applied to the others (alpha {a3})")
    own = np.full(len(y), np.nan)
    for b in T.basin.unique():
        m = (T.basin == b).values
        if T.gauge[m].nunique() >= 4:
            own[m], _ = left_out(X[m], y[m], T.gauge.values[m])
    T["own"] = own
    rows += score(T, own, "own basin only, leave one gauge out")
    S = pd.DataFrame(rows)
    pd.set_option("display.width", 250)
    print(S.round(2).to_string(index=False))
    fit = ridge_fit(X, y, a1)
    mu, sd = X.mean(0), X.std(0) + 1e-9
    Z1 = np.column_stack([np.ones(len(X)), (X - mu) / sd])
    R = np.eye(Z1.shape[1]) * a1
    R[0, 0] = 0
    b = np.linalg.solve(Z1.T @ Z1 + R, Z1.T @ y)
    print("standardised coefficients of the pooled model: " + ", ".join(f"{c} {v:+.2f}" for c, v in zip(feats, b[1:])))
    if A.get("out"):
        T.to_csv(A["out"], index=False)
        S.to_csv(A["out"].replace(".csv", "_scores.csv"), index=False)
    return fit


if __name__ == "__main__":
    main()
