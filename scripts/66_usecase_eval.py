"""Score model runs on the four use-cases, side by side (water-balance plan step 7 and the follow-on check, 2026-12-21).

Why: the closed balance (CLOSED=1) changes the MWS storage terms; whether that helps has to be judged per use-case,
since U1 is judged at wells, U1.1 by closure, U2 by the rabi response and U3 by the dry-season and drought response.

Per run directory (gw-var/<name>), all leaving each tehsil out where a model is fitted:
  U1   process model at wells (all, dug, bore/tube/piezometer; RMSE, median tehsil RMSE) and the hybrid
       (gradient boosting on drivers + process outputs; with the observed starting depth = monitored well, and
       without it = unmonitored MWS), on the observation table of 55 with the run's own pred_mws / pred / A.
  U1.1 closure of the shallow store where wells exist: residual = storage change from wells (dh / A x Sy) minus the
       run's own modelled storage change, per MWS and span (median absolute, mm), and share within 20 mm + bound.
  U2   rabi response: tehsil x year anomaly of rabi cropped area (LULC: single non-kharif + double + triple, share of
       land) against the anomaly of (a) kharif rain, (b) the run's modelled kharif storage gain dS1 (K), and
       (c) the observed May-Nov well rise (the benchmark the model tries to reproduce). Spearman over tehsil-years.
  U3   (a) dry-season (Nov-May) tehsil-year anomaly correlation, observed vs predicted, shallow wells;
       (b) the same in drought years only (kharif rain below 80% of the MWS normal);
       (c) modelled two-year storage after successive dry years against observed (where two dry years occur).
Output: data/processed/usecase_eval.csv and a printed table.
Usage : python scripts/66_usecase_eval.py <gw-var dir> COMB CLOSED ...
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import spearmanr
from sklearn.ensemble import HistGradientBoostingRegressor

ROOT = Path(__file__).resolve().parents[1]
P, I = ROOT / "data" / "processed", ROOT / "data" / "interim"
VAR = Path(sys.argv[1])
NAMES = sys.argv[2:]
SY1 = {"alluvium": 0.12, "basalt": 0.02, "granite_gneiss": 0.015, "sedimentary": 0.025, "schist_quartzite": 0.015}
DRIVERS = ["span", "P", "Q", "ET", "S", "P_anom", "S_anom", "P_mon", "P_mon_prev", "W_cgwb", "W_et"]
STATIC = ["precip_mm", "sub_code", "paddy", "soge_pct", "irr_mm", "recharge_mm", "drain_density", "valley",
          "ridge", "slope", "hi_order_share", "canal", "forest_share", "log_thick", "dug", "log_depth"]
HYB = DRIVERS + STATIC + ["pred_mws", "pred", "A"]


def gbm():
    return HistGradientBoostingRegressor(max_iter=300, learning_rate=0.05, max_leaf_nodes=15, min_samples_leaf=40,
                                         l2_regularization=1.0, random_state=0)


def rmse(e):
    return float(np.sqrt(np.mean(np.square(e))))


def med_tehsil(df, col):
    return float(df.assign(e2=(df[col] - df.ddtw) ** 2).groupby("tehsil").e2.mean().pow(0.5).median())


def anom(df, col, by):
    return df[col] - df.groupby(by)[col].transform("mean")


def rabi_area():
    lu = pd.concat([pd.read_csv(x, dtype={"uid": str}) for x in
                    [ROOT / "data/raw/core_stack/district_lulc/lulc_vector.csv",
                     ROOT / "data/raw/core_stack/district_lulc/lulc_vector_batch.csv"] if x.exists()])
    lu = lu.drop_duplicates(["uid", "year"])
    a = [c for c in lu.columns if c.endswith("_area")]
    lu[a] = lu[a].fillna(0)
    lu["rabi_ha"] = lu.single_non_kharif_cropped_area + lu.doubly_cropped_area + lu.triply_cropped_area
    lu["land_ha"] = lu[a].sum(axis=1)
    return lu[["uid", "year", "rabi_ha", "land_ha"]]


def main():
    S = pd.read_csv(P / "rural_mws.csv", dtype={"uid": str})
    kept = set(S.uid[S.kept.astype(bool)])
    reg = pd.read_csv(I / "mws_regions_pilots.csv", dtype={"uid": str}).set_index("uid").subtype
    O0 = pd.read_csv(P / "ml_observations.csv.gz", dtype={"uid": str, "station_id": str}, low_memory=False)
    O0 = O0.drop(columns=["pred_mws", "pred", "A"])
    wm = (pd.read_csv(I / "wells_mws_pilots.csv", dtype={"station_id": str})
          .drop_duplicates(["source", "station_id"])[["source", "station_id", "well_type"]])
    f = pd.read_csv(I / "mws_fortnight_pilots.csv.gz", dtype={"uid": str}, usecols=["uid", "date", "precip_mm", "tehsil"])
    d = pd.to_datetime(f.date)
    f = f[d.dt.month.between(6, 10)].assign(year=d.dt.year)
    kr = f.groupby(["uid", "year", "tehsil"]).precip_mm.sum().reset_index()
    kr["ratio"] = kr.precip_mm / kr.groupby("uid").precip_mm.transform("mean")
    RA = rabi_area()
    rows = []
    for v in NAMES:
        R = VAR / v / "data" / "processed"
        sp = pd.read_csv(R / "jointw_predictions_spatial.csv.gz", dtype={"uid": str, "station_id": str})
        sp = sp.merge(wm, on=["source", "station_id"], how="left")
        wt = sp.well_type.fillna("").str.lower()
        # U1 process
        for g, m in {"all wells": np.ones(len(sp), bool), "dug wells": wt.str.contains("dug").values,
                     "bore, tube, piezometer": wt.str.contains("bore|tube|piezo").values}.items():
            s = sp[m]
            rows.append(dict(run=v, use="U1", measure=f"process RMSE, {g}", value=rmse(s.pred - s.ddtw)))
            rows.append(dict(run=v, use="U1", measure=f"process median tehsil RMSE, {g}", value=med_tehsil(s, "pred")))
        # U1 hybrid
        O = O0.merge(sp[["well", "year", "span", "pred_mws", "pred", "A"]], on=["well", "year", "span"], how="inner")
        O = O[O.dtw_start.notna()].reset_index(drop=True)
        hA, hB = np.full(len(O), np.nan), np.full(len(O), np.nan)
        for te in O.tehsil.unique():
            tr = (O.tehsil != te).values
            hA[~tr] = gbm().fit(O.loc[tr, HYB + ["dtw_start"]], O.ddtw[tr]).predict(O.loc[~tr, HYB + ["dtw_start"]])
            hB[~tr] = gbm().fit(O.loc[tr, HYB], O.ddtw[tr]).predict(O.loc[~tr, HYB])
        O["hA"], O["hB"] = hA, hB
        rows.append(dict(run=v, use="U1", measure="hybrid RMSE, monitored (start depth known)", value=rmse(O.hA - O.ddtw)))
        rows.append(dict(run=v, use="U1", measure="hybrid RMSE, unmonitored", value=rmse(O.hB - O.ddtw)))
        rows.append(dict(run=v, use="U1", measure="hybrid median tehsil RMSE, unmonitored", value=med_tehsil(O, "hB")))
        # U1.1 closure where wells exist: observed MWS storage change vs modelled (shallow wells, rural MWS)
        J = pd.read_csv(R / "jointw_pilots_mws.csv.gz", dtype={"uid": str})
        J["span"] = np.where(J.season == "K", 0, 1)
        mod = J.groupby(["uid", "year", "span"]).dS1.sum().rename("ds_mod").reset_index()
        w = sp[(~sp.deep) & sp.uid.isin(kept)].copy()
        w["dh"] = w.ddtw / w.A.clip(lower=0.1)
        ob = w.groupby(["uid", "year", "span"]).dh.median().reset_index()
        ob["sy"] = ob.uid.map(reg).map(SY1).fillna(0.015)
        ob["ds_obs"] = -ob.dh * ob.sy * 1000
        c = ob.merge(mod, on=["uid", "year", "span"])
        c["res"] = c.ds_obs - c.ds_mod
        for span, cc in c.groupby("span"):
            nm = "May-Nov" if span == 0 else "Nov-May"
            rows.append(dict(run=v, use="U1.1", measure=f"closure |residual| median mm, {nm}", value=cc.res.abs().median()))
            rows.append(dict(run=v, use="U1.1", measure=f"closure within 20 mm share, {nm}", value=(cc.res.abs() <= 20).mean()))
        # U2: tehsil-year anomalies of rabi area vs kharif rain vs modelled K storage gain vs observed well rise
        K = J[J.season == "K"][["uid", "year", "dS1"]].merge(RA, on=["uid", "year"]).merge(
            kr[["uid", "year", "tehsil", "precip_mm"]], on=["uid", "year"])
        K = K[K.uid.isin(kept)]
        T = K.groupby(["tehsil", "year"]).agg(rabi=("rabi_ha", "sum"), land=("land_ha", "sum"), rain=("precip_mm", "mean"),
                                              ds=("dS1", "mean")).reset_index()
        T["rabi_share"] = T.rabi / T.land
        rise = sp[(sp.span == 0) & (~sp.deep)].groupby(["tehsil", "year"]).ddtw.median().rename("rise").reset_index()
        T = T.merge(rise, on=["tehsil", "year"], how="left")
        for col in ["rabi_share", "rain", "ds", "rise"]:
            T[col + "_a"] = anom(T, col, "tehsil")
        for col, nm in [("rain_a", "kharif rain"), ("ds_a", "modelled kharif storage gain"),
                        ("rise_a", "observed well rise (benchmark, sign flipped)")]:
            x = T.dropna(subset=[col, "rabi_share_a"])
            r = spearmanr(x[col] * (-1 if col == "rise_a" else 1), x.rabi_share_a).correlation
            rows.append(dict(run=v, use="U2", measure=f"rabi area anomaly vs {nm}, Spearman", value=r))
        # U3: dry-season tehsil-year anomaly, all years and drought years (shallow wells)
        s = sp[(~sp.deep) & (sp.span == 1)].copy()
        s["oa"], s["pa"] = anom(s, "ddtw", ["well"]), anom(s, "pred", ["well"])
        s = s.merge(kr[["uid", "year", "ratio"]], on=["uid", "year"], how="left")
        tm = s.groupby(["tehsil", "year"]).agg(o=("oa", "mean"), p=("pa", "mean"), n=("oa", "size"),
                                                ratio=("ratio", "mean")).reset_index()
        tm = tm[tm.n >= 3]
        rows.append(dict(run=v, use="U3", measure="dry-season anomaly r, tehsil-year", value=np.corrcoef(tm.o, tm.p)[0, 1]))
        dr = tm[tm.ratio < 0.8]
        rows.append(dict(run=v, use="U3", measure=f"dry-season fall after a dry monsoon: anomaly r (n={len(dr)})",
                         value=np.corrcoef(dr.o, dr.p)[0, 1] if len(dr) > 4 else np.nan))
        rows.append(dict(run=v, use="U3", measure="dry-season fall after a dry monsoon: predicted / observed anomaly size",
                         value=dr.p.mean() / dr.o.mean() if len(dr) > 4 and dr.o.mean() != 0 else np.nan))
        # U3 (d): deep-store trend, model vs deep wells, by tehsil (pre-monsoon depth slope; + = deepening)
        dt = pd.read_csv(P / "deep_well_trends.csv", dtype={"uid": str, "station_id": str})
        dt = dt[dt.trend_pre.notna()]
        z = J[J.season == "Z"].sort_values("year")
        sl = z.groupby("uid").apply(lambda g: np.polyfit(g.year, g.dtw2, 1)[0] if len(g) > 2 else np.nan,
                                    include_groups=False)
        dt["mod"] = dt.uid.map(sl)
        tt = dt.groupby("tehsil").agg(o=("trend_pre", "median"), m=("mod", "median"), n=("uid", "size")).dropna()
        tt = tt[tt.n >= 3]
        rows.append(dict(run=v, use="U3", measure=f"deep-store trend by tehsil, Spearman (n={len(tt)})",
                         value=spearmanr(tt.o, tt.m).correlation))
        rows.append(dict(run=v, use="U3", measure="deep-store trend, median model minus wells (m/yr)",
                         value=float((tt.m - tt.o).median())))
        print(v, "done", flush=True)
    T = pd.DataFrame(rows)
    T.to_csv(P / __import__("os").environ.get("EVAL_OUT", "usecase_eval.csv"), index=False)
    pd.set_option("display.width", 220)
    print(T.pivot_table(index=["use", "measure"], columns="run", values="value", sort=False).round(3).to_string())


if __name__ == "__main__":
    main()
