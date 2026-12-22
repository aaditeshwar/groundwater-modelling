"""Compare the process model (53) with machine-learning models of seasonal water-level change, by leaving
one tehsil out (as for unseen MWS, U1) and by a temporal split (fit 2017-21, test 2022-24, as for U2/U3).

Inputs: the leave-one-tehsil-out predictions of 53 (data/processed/jointw_predictions_spatial.csv.gz), the
fortnightly hydrology, withdrawals (48), ET-based groundwater use (45), regions (09f), MWS covariates (09i),
paddy (09h), CGWB block figures (46), well covariates (09g) and well levels (09j).

Features (per well x year x season):
  drivers  span (0 = June-Oct, 1 = Nov-May), P, runoff Q, ET, surplus S = P - Q - ET, P and S anomalies from the
           MWS normal, this and last year's monsoon rain, CGWB-based and ET-based withdrawals
  static   rainfall normal, aquifer sub-type, paddy share, CGWB stage of extraction, irrigation extraction and
           recharge, drainage density, valley and ridge/slope shares, share draining to order >= 4, canal,
           forest share, log Pelletier thickness, dug well, log well depth, deep-store well
  state    dtw_start: the well's depth to water at the start of the season (known for a monitored well; for an
           unmonitored MWS it has to come from the model's previous season)
  physics  pred_mws, A, pred from 53 (hybrid models)
Models: HistGradientBoosting (300 trees, depth by 15 leaves, >= 40 samples a leaf, l2 1.0); ridge with cubic
splines on drivers. Outputs: data/processed/ml_compare_loo.csv, ml_compare_temporal.csv, ml_tehsil_errors.csv
Usage: python scripts/55_ml_compare.py [repo_root]
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.impute import SimpleImputer
from sklearn.linear_model import RidgeCV
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import SplineTransformer, StandardScaler

ROOT = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parents[1]
I, P = ROOT / "data" / "interim", ROOT / "data" / "processed"
DRIVERS = ["span", "P", "Q", "ET", "S", "P_anom", "S_anom", "P_mon", "P_mon_prev", "W_cgwb", "W_et"]
STATIC = ["precip_mm", "sub_code", "paddy", "soge_pct", "irr_mm", "recharge_mm", "drain_density", "valley",
          "ridge_slope", "hi_order_share", "canal", "forest_share", "log_thick", "dug", "log_depth", "deepf"]


def gbm():
    return HistGradientBoostingRegressor(max_iter=300, learning_rate=0.05, max_leaf_nodes=15, min_samples_leaf=40,
                                         l2_regularization=1.0, random_state=0)


def ridge_splines():
    n1, n2 = len(DRIVERS), len(STATIC)
    ct = ColumnTransformer([("sp", make_pipeline(StandardScaler(), SplineTransformer(n_knots=5, degree=3)),
                             list(range(n1))), ("lin", StandardScaler(), list(range(n1, n1 + n2)))])
    return make_pipeline(SimpleImputer(strategy="median"), ct, RidgeCV(alphas=np.logspace(-2, 3, 12)))


def build():
    sp = pd.read_csv(P / "jointw_predictions_spatial.csv.gz", dtype={"uid": str, "station_id": str})
    f = pd.read_csv(I / "mws_fortnight_pilots.csv.gz", dtype={"uid": str})
    f["d"] = pd.to_datetime(f.date)
    m, y = f.d.dt.month, f.d.dt.year
    f["span"] = np.where(m.between(6, 10), 0, 1)
    f["year"] = np.where(m >= 11, y, np.where(m <= 5, y - 1, y))
    f["surplus"] = f.precip_mm - f.runoff_mm - f.et_mm
    c = f.groupby(["uid", "year", "span"]).agg(P=("precip_mm", "sum"), Q=("runoff_mm", "sum"), ET=("et_mm", "sum"),
                                               S=("surplus", "sum")).reset_index()
    nm = c.groupby(["uid", "span"])[["P", "S"]].transform("mean")
    c["P_anom"], c["S_anom"] = c.P - nm.P, c.S - nm.S
    pm = c[c.span == 0][["uid", "year", "P"]].rename(columns={"P": "P_mon"})
    c = c.merge(pm, on=["uid", "year"], how="left")
    pm2 = pm.assign(year=pm.year + 1).rename(columns={"P_mon": "P_mon_prev"})
    c = c.merge(pm2, on=["uid", "year"], how="left")
    w = pd.read_csv(P / "gw_withdrawals_pilots.csv.gz", dtype={"uid": str})
    w["span"] = np.where(w.season == "kharif", 0, 1)
    wd = w.rename(columns={"wyear": "year"}).groupby(["uid", "year", "span"]).gw_mm.sum().rename("W_cgwb").reset_index()
    b = pd.read_csv(P / "blue_water_pilots_mws.csv.gz", dtype={"uid": str})
    b["span"] = np.where(b.season == "kharif", 0, 1)
    bw = b.assign(x=b.shallow_mm + b.deep_mm).groupby(["uid", "wyear", "span"]).x.sum().rename("W_et").reset_index() \
        .rename(columns={"wyear": "year"})
    reg = pd.read_csv(I / "mws_regions_pilots.csv", dtype={"uid": str})
    mc = pd.read_csv(I / "mws_covariates_pilots.csv", dtype={"uid": str})
    pad = pd.read_csv(I / "paddy_mws_pilots.csv", dtype={"uid": str}).pivot_table(
        index="uid", columns="paddy_year", values="f_paddy").mean(axis=1).rename("paddy").reset_index()
    cg = pd.read_csv(P / "cgwb_mws_pilots.csv.gz", dtype={"uid": str})
    cg = cg[cg.year.between(2022, 2024)].groupby("uid")[["irr_mm", "recharge_mm", "soge_pct"]].median().reset_index()
    pc = pd.read_csv(I / "wells_point_covariates.csv", dtype={"station_id": str})
    wm = pd.read_csv(I / "wells_mws_pilots.csv", dtype={"station_id": str, "uid": str}).drop_duplicates(
        ["source", "station_id"])
    lv = pd.read_csv(I / "wells_levels_pilots.csv.gz", dtype={"station_id": str}, low_memory=False)
    lv = lv[lv.season.isin(["season2", "season4"])]
    st = lv.groupby(["source", "station_id", "year", "season"]).dtw_m.median().reset_index()
    st["span"] = np.where(st.season == "season2", 0, 1)
    st = st.rename(columns={"dtw_m": "dtw_start"})[["source", "station_id", "year", "span", "dtw_start"]]
    D = sp.merge(c, on=["uid", "year", "span"], how="left").merge(wd, on=["uid", "year", "span"], how="left") \
        .merge(bw, on=["uid", "year", "span"], how="left")
    D = D.merge(reg[["uid", "subtype", "precip_mm"]], on="uid", how="left").merge(mc, on="uid", how="left") \
        .merge(pad, on="uid", how="left").merge(cg, on="uid", how="left")
    D = D.merge(wm[["source", "station_id", "well_type", "well_depth_m"]], on=["source", "station_id"], how="left")
    D = D.merge(pc[["source", "station_id", "thick_avg_m_3x3"]], on=["source", "station_id"], how="left")
    D = D.merge(st, on=["source", "station_id", "year", "span"], how="left")
    D["dug"] = D.well_type.fillna("").str.lower().str.contains("dug").astype(float)
    D["log_depth"] = np.log(D.well_depth_m.clip(lower=2))
    D["sub_code"] = D.subtype.astype("category").cat.codes
    D["ridge_slope"] = D.ridge + D.slope
    D["log_thick"] = np.log(D.thick_avg_m_3x3.clip(lower=0.5))
    D["deepf"] = D.deep.astype(float)
    return D


def summarise(D, p):
    d = pd.DataFrame({"o": D.ddtw.values, "p": p, "t": D.tehsil.values, "deep": D.deep.values, "w": D.well.values,
                      "span": D.span.values, "year": D.year.values})
    s = d[~d.deep].copy()
    for c in ["o", "p"]:
        s[c + "a"] = s[c] - s.groupby(["w", "span"])[c].transform("mean")
    ty = s.groupby(["t", "year", "span"]).agg(oa=("oa", "mean"), pa=("pa", "mean"), n=("oa", "size"))
    ty = ty[ty.n >= 3]
    rm, rd = ty.xs(0, level="span"), ty.xs(1, level="span")
    dd = d[d.deep]
    return pd.Series({"shallow pooled RMSE": np.sqrt(((s.p - s.o) ** 2).mean()),
                      "shallow median tehsil RMSE": s.groupby("t").apply(
                          lambda g: np.sqrt(((g.p - g.o) ** 2).mean()), include_groups=False).median(),
                      "deep pooled RMSE": np.sqrt(((dd.p - dd.o) ** 2).mean()),
                      "monsoon tehsil-yr anomaly r": np.corrcoef(rm.oa, rm.pa)[0, 1],
                      "dry tehsil-yr anomaly r": np.corrcoef(rd.oa, rd.pa)[0, 1]})


def main():
    D = build()
    y, grp = D.ddtw.values, D.tehsil.values
    sets = {"GBM drivers+static": DRIVERS + STATIC, "GBM +dtw_start": DRIVERS + STATIC + ["dtw_start"],
            "Hybrid +dtw_start": DRIVERS + STATIC + ["pred_mws", "pred", "A", "dtw_start"]}

    def loo(fn, cols):
        p = np.full(len(D), np.nan)
        for t in np.unique(grp):
            tr, te = grp != t, grp == t
            p[te] = fn().fit(D.loc[tr, cols], y[tr]).predict(D.loc[te, cols])
        return p
    preds = {"Physics (53)": D.pred.values}
    for k, c in sets.items():
        preds[k] = loo(gbm, c)
    preds["Ridge, splines on drivers"] = loo(ridge_splines, DRIVERS + STATIC)
    res = pd.DataFrame({k: summarise(D, v) for k, v in preds.items()}).T
    res.round(3).to_csv(P / "ml_compare_loo.csv")
    print(res.round(2).to_string())
    L = pd.DataFrame(preds).assign(t=grp, o=y, deep=D.deep.values)
    s = L[~L.deep]
    pt = s.groupby("t").apply(lambda g: pd.Series({k: np.sqrt(((g[k] - g.o) ** 2).mean()) for k in preds}),
                              include_groups=False)
    pt.round(3).to_csv(P / "ml_tehsil_errors.csv")

    tr = (D.year <= 2021).values
    te = ~tr
    d = D.loc[te, ["well", "span", "deep"]].copy()
    d["o"] = y[te]
    clim = D[tr].groupby(["well", "span"]).ddtw.mean()
    d["clim"] = pd.Series(list(zip(d.well, d.span))).map(clim).values
    for k, c in sets.items():
        d[k] = gbm().fit(D.loc[tr, c], y[tr]).predict(D.loc[te, c])
    s = d[~d.deep & d.clim.notna()]
    rows = [dict(model=c, n=len(s), rmse=np.sqrt(((s[c] - s.o) ** 2).mean()),
                 anomaly_r=np.corrcoef(s.o - s.clim, s[c] - s.clim)[0, 1] if c != "clim" else np.nan)
            for c in ["clim"] + list(sets)]
    tt = pd.DataFrame(rows)
    tt.round(3).to_csv(P / "ml_compare_temporal.csv", index=False)
    print(tt.round(2).to_string(index=False))


if __name__ == "__main__":
    main()
