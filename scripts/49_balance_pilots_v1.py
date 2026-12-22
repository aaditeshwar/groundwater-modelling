"""Seasonal groundwater balance per micro-watershed (MWS) for the pilots, calibrated and tested against
observation wells.

Where this fits (PROCESS_FLOW §6, strategy S4): this is the f4 groundwater model. It turns the inputs built so
far (rain surplus from CoRE hydrology, routed runoff, withdrawals scaled to CGWB, return flow, lateral flow)
into storage and water-table change per MWS and season, which is what the use-cases need (how much water is
in the ground after the monsoon, how much rabi and summer pumping takes out, how stores run down over dry
years). Wells are used to calibrate a few parameters per aquifer class and to test the model on wells and
years it has not seen.

Seasons (aligned with the CGWB campaign months, so that model and wells are compared over the same span):
  K = June-October (closes with the November campaign), R = November-February, Z = March-May (closes with
  the pre-monsoon May campaign). Balance year Y = June Y to May Y+1. Withdrawals from script 48 are mapped
  kharif -> K, rabi -> R, zaid -> Z (their zaid includes June; the shift is small).

Stores
  Alluvium: one unconfined store. Hard rock: weathered zone (store 1, dug wells) over fractured zone
  (store 2, tube/bore wells), exchanging leakage.
Per MWS and season (mm of water over the MWS):
  store 1: dS1 = a * SP + b * Qin + r * W - W1 - D - L + Lat
  store 2: dS2 = L - W2                                   (hard rock only)
  SP   rain surplus: sum over fortnights of max(P - runoff - ET, 0), CoRE hydrology (FLDAS ET is rain-fed)
  Qin  runoff entering from upstream MWS along the connectivity graph (pilot MWS only; inflow from MWS
       outside the pilot set is missing and flagged), a fraction b recharges in the channels
  W, W1, W2  groundwater withdrawal (total, store 1, store 2), script 48; r = return-flow fraction
  D    natural discharge (baseflow, evaporation from shallow water tables) = k * Sy1 * max(d0 - dtw1, 0)
  L    leakage = c * (dtw2 - dtw1) (mm/season per m of head difference), hard rock
  Lat  lateral inflow from neighbours (Darcy): sum over neighbours T * (h_nb - h) / dist * shared_len
       * days / area; h = mean elevation - dtw1. Used when data/interim/mws_adjacency_pilots.csv and
       data/raw/core_stack/static/dem.csv exist.
  dtw change = -dS / Sy for each store.
Parameters calibrated per aquifer class (alluvium, hard rock), pooled over training wells:
  a (recharge fraction of surplus), Sy1, k, d0, and for hard rock Sy2, c; T if lateral flow is on.
  Fixed: b = 0.05, r = 0.30 in K and 0.20 in R and Z (GEC-2015 return-flow norms are 0.2-0.45).
  Priors from comparing surplus with CGWB rainfall recharge: a about 0.65 on alluvium, 0.25 on hard rock.
Observations: CGWB dug wells, India-WRIS and ABY campaign levels (data/interim/wells_levels_pilots.csv.gz),
  median per MWS and campaign; seasonal changes May->Nov (K) and Nov->next May (R+Z). Hard-rock wells deeper
  than 30 m (or ABY piezometers / tube wells) are compared with store 2, others with store 1.
Tests: spatial holdout (leave one tehsil out: fit on the other 16, predict its wells), temporal holdout (fit
  2017-2021, test 2022-2024). Metrics: RMSE, bias, KGE and correlation of seasonal dtw change.
  Baselines: (i) each well's mean seasonal change from the training years (climatology), (ii) vertical-only
  CoRE delta-G / Sy (P - runoff - ET, no pumping), the logic of CoRE's change_in_well_depth layer.

Inputs : data/interim/mws_fortnight_pilots.csv.gz, mws_connectivity.csv.gz, wells_levels_pilots.csv.gz,
         wells_mws_pilots.csv (09e) or, failing that, an approximate mapping by nearest MWS (flagged);
         data/processed/gw_withdrawals_pilots.csv.gz; data/raw/core_stack/static/aquifer_vector.csv
Outputs: data/processed/balance_pilots_mws.csv.gz   uid, year, season, terms (mm), dtw1, dtw2
         data/processed/balance_params.csv            fitted parameters per class (all data)
         data/processed/balance_validation.csv        metrics by test and method
Usage  : python scripts/49_balance_pilots.py [repo_root]
"""
import ast
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.optimize import least_squares

ROOT = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parents[1]
I, P = ROOT / "data" / "interim", ROOT / "data" / "processed"
SEAS = ["K", "R", "Z"]
DAYS = {"K": 153, "R": 120, "Z": 92}
B_CHANNEL, RET = 0.05, {"K": 0.30, "R": 0.20, "Z": 0.20}
YEARS = list(range(2017, 2025))
# parameter vectors: names, priors, bounds
PAR = {
    "alluvium": (["a", "sy1", "k", "d0", "logT"], [0.65, 0.12, 0.10, 4.0, np.log(300)],
                 ([0.05, 0.03, 0.0, 0.5, np.log(10)], [2.0, 0.25, 0.8, 15.0, np.log(5000)])),
    "hard_rock": (["a", "sy1", "k", "d0", "sy2", "c", "logT"], [0.25, 0.03, 0.10, 4.0, 0.01, 2.0, np.log(20)],
                  ([0.02, 0.005, 0.0, 0.5, 0.001, 0.0, np.log(0.5)], [1.0, 0.08, 0.8, 20.0, 0.05, 50.0,
                                                                      np.log(500)])),
}


def season_of(d):
    m = d.dt.month
    s = np.select([m.between(6, 10), (m >= 11) | (m <= 2)], ["K", "R"], "Z")
    y = np.where(m >= 6, d.dt.year, d.dt.year - 1)
    return s, y


def load_inputs():
    f = pd.read_csv(I / "mws_fortnight_pilots.csv.gz", dtype={"uid": str})
    f["d"] = pd.to_datetime(f.date)
    f["season"], f["year"] = season_of(f.d)
    f["sp"] = (f.precip_mm - f.runoff_mm - f.et_mm).clip(lower=0)
    f["dg"] = f.precip_mm - f.runoff_mm - f.et_mm
    h = f.groupby(["uid", "year", "season"]).agg(sp=("sp", "sum"), dg=("dg", "sum"), q=("runoff_mm", "sum"))
    area = f.drop_duplicates("uid").set_index("uid").area_ha
    tehsil = f.drop_duplicates("uid").set_index("uid").tehsil

    w = pd.read_csv(P / "gw_withdrawals_pilots.csv.gz", dtype={"uid": str})
    w["season"] = w.season.map({"kharif": "K", "rabi": "R", "zaid": "Z"})
    w = w.rename(columns={"wyear": "year"}).set_index(["uid", "year", "season"])[["gw_mm", "shallow_mm", "deep_mm"]]
    x = h.join(w, how="left").fillna({"gw_mm": 0, "shallow_mm": 0, "deep_mm": 0})

    # routing: runoff entering from upstream pilot MWS (accumulated downstream)
    con = pd.read_csv(I / "mws_connectivity.csv.gz", dtype={"uid": str, "downstream": str})
    con = con[con.uid.isin(area.index)]
    up = {u: [v for v in ast.literal_eval(s) if v in area.index] if isinstance(s, str) and s.startswith("[") else []
          for u, s in zip(con.uid, con.upstream)}
    order, seen = [], set()

    def visit(u):
        if u in seen:
            return
        seen.add(u)
        for v in up.get(u, []):
            visit(v)
        order.append(u)
    sys.setrecursionlimit(100000)
    for u in area.index:
        visit(u)
    q = x.q.unstack(["year", "season"]).reindex(area.index).fillna(0)
    qin = pd.DataFrame(0.0, index=q.index, columns=q.columns)
    qout = pd.DataFrame(0.0, index=q.index, columns=q.columns)
    for u in order:
        inflow = sum(qout.loc[v] * area[v] for v in up.get(u, [])) / area[u] if up.get(u) else 0.0
        qin.loc[u] = inflow
        qout.loc[u] = q.loc[u] + (1 - B_CHANNEL) * inflow
    x = x.join(qin.stack(["year", "season"]).rename("qin"))
    aq = pd.read_csv(ROOT / "data" / "raw" / "core_stack" / "static" / "aquifer_vector.csv",
                     dtype={"uid": str}).drop_duplicates("uid").set_index("uid")
    cls = np.where(aq.aquifer_class.reindex(area.index).str.contains("lluv", na=False), "alluvium", "hard_rock")
    return x, area, tehsil, pd.Series(cls, index=area.index)


def load_lateral(area):
    adj_f, dem_f = I / "mws_adjacency_pilots.csv", ROOT / "data" / "raw" / "core_stack" / "static" / "dem.csv"
    if not (adj_f.exists() and dem_f.exists()):
        return None
    adj = pd.read_csv(adj_f, dtype={"uid_a": str, "uid_b": str})
    adj = adj[adj.uid_a.isin(area.index) & adj.uid_b.isin(area.index)]
    dem = pd.read_csv(dem_f, dtype={"uid": str}).drop_duplicates("uid").set_index("uid").mean_elevation
    adj = adj[adj.uid_a.isin(dem.index) & adj.uid_b.isin(dem.index)]
    return adj, dem


def load_obs(area):
    lv = pd.read_csv(I / "wells_levels_pilots.csv.gz", dtype={"station_id": str}, low_memory=False)
    lv = lv[lv.season.isin(["season2", "season4"])]
    mp_f = I / "wells_mws_pilots.csv"
    if mp_f.exists():
        mp = pd.read_csv(mp_f, dtype={"station_id": str, "uid": str})
        mp = mp[mp.uid.isin(area.index)]
        mapping = "exact (09e)"
    else:  # stop-gap until 09e has run: nearest MWS centroid estimated from its villages (flagged)
        mp = pd.read_csv(I / "wells_mws_pilots_approx.csv", dtype={"station_id": str, "uid": str})
        mp = mp[mp.uid.isin(area.index)]
        mapping = "APPROXIMATE (nearest village-weighted MWS centroid; replace by 09e)"
    st = pd.read_csv(I / "wells_near_pilots_active.csv", dtype={"station_id": str})
    lv = lv.merge(mp[["source", "station_id", "uid"]], on=["source", "station_id"]).merge(
        st[["source", "station_id", "well_type", "well_depth_m"]], on=["source", "station_id"], how="left")
    wt = lv.well_type.fillna("").str.lower()
    lv["deep"] = (lv.source == "aby") | wt.str.contains("tube|bore|piezo") | (lv.well_depth_m > 30)
    # campaign -> end of model season: season4 (Nov) of year Y closes K of Y; season2 (May) of year Y closes Z of Y-1
    lv["year_end"] = np.where(lv.season == "season4", lv.year, lv.year - 1)
    lv["after"] = np.where(lv.season == "season4", "K", "Z")
    o = lv.groupby(["source", "station_id", "uid", "deep", "year_end", "after"]).dtw_m.median().reset_index()
    p = o.pivot_table(index=["source", "station_id", "uid", "deep"], columns=["year_end", "after"], values="dtw_m")
    rows = []
    for (src, sid, u, deep), r in p.iterrows():
        for y in YEARS:
            a, b, c2 = r.get((y - 1, "Z")), r.get((y, "K")), r.get((y, "Z"))
            if pd.notna(a) and pd.notna(b):
                rows.append((src, sid, u, deep, y, "K", b - a))
            if pd.notna(b) and pd.notna(c2):
                rows.append((src, sid, u, deep, y, "RZ", c2 - b))
    ob = pd.DataFrame(rows, columns=["source", "station_id", "uid", "deep", "year", "span", "ddtw"])
    ob = ob[ob.ddtw.abs() < 30]  # drop impossible jumps
    # initial depths per MWS: median May level in 2017 (or the earliest May), by store
    first = o[o.after == "Z"].sort_values("year_end").groupby(["uid", "deep"]).dtw_m.first()
    return ob, first, mapping


def simulate(par, cls, x, uids, area, init, lateral=None):
    """Run the balance for MWS `uids` of one class. Returns DataFrame of seasonal dtw changes and terms."""
    names = PAR[cls][0]
    p = dict(zip(names, par))
    T = np.exp(p["logT"])
    hr = cls == "hard_rock"
    n = len(uids)
    idx = {u: i for i, u in enumerate(uids)}
    d1 = np.array([init.get((u, False), np.nan) for u in uids], float)
    d1 = np.where(np.isnan(d1), 6.0, d1)
    d2 = np.array([init.get((u, True), np.nan) for u in uids], float)
    d2 = np.where(np.isnan(d2), d1 + 10.0, d2)
    nb = []
    if lateral is not None:
        adj, dem = lateral
        a = adj[adj.uid_a.isin(idx) & adj.uid_b.isin(idx)]
        nb = [(idx[u], idx[v], s, max(dd, 100.0)) for u, v, s, dd in zip(a.uid_a, a.uid_b, a.shared_m,
                                                                           a.centroid_dist_m)]
        elev = np.array([dem.get(u, np.nan) for u in uids], float)
    A = area.reindex(uids).values * 1e4  # m2
    out = []
    X = x.loc[x.index.get_level_values(0).isin(uids)]
    for y in YEARS:
        for s in SEAS:
            try:
                v = X.xs((y, s), level=("year", "season")).reindex(uids)
            except KeyError:
                continue
            sp, qin = v.sp.fillna(0).values, v.qin.fillna(0).values
            W = v.gw_mm.fillna(0).values
            W1 = (v.shallow_mm.fillna(0) if hr else v.gw_mm.fillna(0)).values
            W2 = v.deep_mm.fillna(0).values if hr else np.zeros(n)
            lat = np.zeros(n)
            if nb:
                h = elev - d1
                for i, j, sh, dd in nb:
                    if np.isnan(h[i]) or np.isnan(h[j]):
                        continue
                    qv = T * (h[j] - h[i]) / dd * sh * DAYS[s]  # m3 into i
                    lat[i] += qv / A[i] * 1000
                    lat[j] -= qv / A[j] * 1000
            D = p["k"] * p["sy1"] * 1000 * np.maximum(p["d0"] - d1, 0)
            L = p["c"] * (d2 - d1) if hr else np.zeros(n)
            dS1 = p["a"] * sp + B_CHANNEL * qin + RET[s] * W - W1 - D - L + lat
            dS2 = L - W2
            dd1 = -dS1 / (p["sy1"] * 1000)
            dd2 = -dS2 / (p["sy2"] * 1000) if hr else dd1
            d1 = np.clip(d1 + dd1, 0.0, 200.0)
            d2 = np.clip(d2 + dd2, 0.0, 300.0) if hr else d1
            out.append(pd.DataFrame({"uid": uids, "year": y, "season": s, "sp": sp, "qin": qin, "W": W, "W1": W1,
                                     "W2": W2, "ret": RET[s] * W, "D": D, "L": L, "lat": lat, "dS1": dS1,
                                     "dS2": dS2, "dd1": dd1, "dd2": dd2, "dtw1": d1, "dtw2": d2}))
    return pd.concat(out)


def model_spans(sim):
    k = sim[sim.season == "K"][["uid", "year", "dd1", "dd2"]].assign(span="K")
    rz = sim[sim.season != "K"].groupby(["uid", "year"])[["dd1", "dd2"]].sum().reset_index().assign(span="RZ")
    return pd.concat([k, rz])


def residuals(par, cls, x, uids, area, init, ob, lateral):
    sim = model_spans(simulate(par, cls, x, uids, area, init, lateral))
    m = ob.merge(sim, on=["uid", "year", "span"])
    pred = np.where(m.deep & (cls == "hard_rock"), m.dd2, m.dd1)
    r = pred - m.ddtw.values
    prior = (np.asarray(par) - np.asarray(PAR[cls][1])) / (np.asarray(PAR[cls][2][1]) - np.asarray(PAR[cls][2][0]))
    return np.concatenate([r, 0.5 * prior])  # weak pull towards priors


def fit(cls, x, uids, area, init, ob, lateral):
    names, p0, bounds = PAR[cls]
    o = ob[ob.uid.isin(uids)]
    if len(o) < 10:
        return np.array(p0), 0
    res = least_squares(residuals, p0, bounds=bounds, args=(cls, x, uids, area, init, o, lateral),
                        diff_step=1e-3, max_nfev=200)
    return res.x, len(o)


def metrics(obs, pred):
    obs, pred = np.asarray(obs), np.asarray(pred)
    ok = ~(np.isnan(obs) | np.isnan(pred))
    o, p = obs[ok], pred[ok]
    if len(o) < 3:
        return dict(n=len(o))
    r = np.corrcoef(o, p)[0, 1]
    kge = 1 - np.sqrt((r - 1) ** 2 + (p.std() / o.std() - 1) ** 2 + (p.mean() / o.mean() - 1) ** 2) \
        if o.mean() != 0 else np.nan
    return dict(n=len(o), rmse=np.sqrt(np.mean((p - o) ** 2)), bias=np.mean(p - o), r=r, kge=kge)


def predict(params, cls_of, x, area, init, ob, lateral, uids):
    rows = []
    for cls in ["alluvium", "hard_rock"]:
        u = [v for v in uids if cls_of[v] == cls]
        if not u:
            continue
        sim = model_spans(simulate(params[cls], cls, x, u, area, init, lateral))
        m = ob[ob.uid.isin(u)].merge(sim, on=["uid", "year", "span"])
        m["pred"] = np.where(m.deep & (cls == "hard_rock"), m.dd2, m.dd1)
        rows.append(m)
    return pd.concat(rows) if rows else pd.DataFrame()


def main():
    x, area, tehsil, cls_of = load_inputs()
    lateral = load_lateral(area)
    ob, init, mapping = load_obs(area)
    ob["tehsil"] = ob.uid.map(tehsil)
    print(f"wells mapping: {mapping}; lateral flow: {'on' if lateral is not None else 'off'}; "
          f"{ob.station_id.nunique()} wells, {len(ob)} seasonal changes in {ob.uid.nunique()} MWS")
    init = init.to_dict()
    uids_all = list(area.index)

    # baselines
    dg = x.dg.unstack("season")
    base_v = pd.DataFrame({"K": dg["K"], "RZ": dg["R"] + dg["Z"]}).stack().rename("dg").reset_index()
    base_v.columns = ["uid", "year", "span", "dg"]

    def evaluate(train_mask, test_mask, label):
        tr, te = ob[train_mask], ob[test_mask]
        params, nfit = {}, {}
        for cls in ["alluvium", "hard_rock"]:
            u = [v for v in uids_all if cls_of[v] == cls]
            params[cls], nfit[cls] = fit(cls, x, u, area, init, tr, lateral)
        pr = predict(params, cls_of, x, area, init, te, lateral, uids_all)
        out = [dict(test=label, method="model", **metrics(pr.ddtw, pr.pred))]
        clim = tr.groupby(["source", "station_id", "span"]).ddtw.mean().rename("clim")
        c = te.join(clim, on=["source", "station_id", "span"])
        out.append(dict(test=label, method="climatology", **metrics(c.ddtw, c.clim)))
        v = te.merge(base_v, on=["uid", "year", "span"])
        sy = np.where(v.uid.map(cls_of) == "alluvium", PAR["alluvium"][1][1], PAR["hard_rock"][1][1])
        out.append(dict(test=label, method="vertical_dG_over_Sy", **metrics(v.ddtw, -v.dg / (sy * 1000))))
        return out, params, pr

    rows = []
    # temporal holdout
    r, _, _ = evaluate(ob.year <= 2021, ob.year >= 2022, "temporal (fit 2017-21, test 2022-24)")
    rows += r
    # spatial holdout, leave one tehsil out
    preds = []
    for t in sorted(ob.tehsil.dropna().unique()):
        r, _, pr = evaluate(ob.tehsil != t, ob.tehsil == t, f"spatial: {t}")
        rows += r
        preds.append(pr)
    allp = pd.concat(preds)
    rows.append(dict(test="spatial: all tehsils pooled", method="model", **metrics(allp.ddtw, allp.pred)))
    val = pd.DataFrame(rows)
    val.round(3).to_csv(P / "balance_validation.csv", index=False)

    # final fit on everything, full run
    params = {}
    for cls in ["alluvium", "hard_rock"]:
        u = [v for v in uids_all if cls_of[v] == cls]
        params[cls], n = fit(cls, x, u, area, init, ob, lateral)
        print(cls, n, "changes;", dict(zip(PAR[cls][0], np.round(params[cls], 3))))
    pd.DataFrame([dict(aquifer=c, **dict(zip(PAR[c][0], params[c]))) for c in params]).round(4).to_csv(
        P / "balance_params.csv", index=False)
    sims = []
    for cls in ["alluvium", "hard_rock"]:
        u = [v for v in uids_all if cls_of[v] == cls]
        if u:
            sims.append(simulate(params[cls], cls, x, u, area, init, lateral).assign(aquifer=cls))
    sim = pd.concat(sims)
    sim["tehsil"] = sim.uid.map(tehsil)
    sim.round(3).to_csv(P / "balance_pilots_mws.csv.gz", index=False)
    pd.set_option("display.width", 200)
    print(val[val.test.str.startswith(("temporal", "spatial: all"))].round(2).to_string(index=False))
    sp = val[val.test.str.startswith("spatial: ") & ~val.test.str.contains("all")]
    print(sp.pivot_table(index="test", columns="method", values="rmse").round(2).to_string())


if __name__ == "__main__":
    main()
