"""Joint model: the seasonal groundwater balance (script 49) with withdrawal taken as a bounded mixture of three
imperfect sources, the weights learned from the wells.

Where this fits (PROCESS_FLOW §5 item 13): every source of pumping has errors (CGWB block assessments and their
assumptions, ET from MOD16 downscaled and calibrated with LULC class errors, MI Census pump hours and levels).
The wells are the most solid data. Here each source enters with a weight within set bounds, and the balance
(recharge, return flow, natural discharge that grows as the water table rises, leakage, lateral flow) is fitted
to the wells together with the weights, so the wells decide how much each source is trusted.

Withdrawal per MWS, year, season and store:
    W = l_cgwb[class] * W_cgwb  +  l_et[class] * W_et  +  l_mi[state] * W_mi
  W_cgwb  CGWB block irrigation extraction spread over MWS, seasons and stores (script 48)
  W_et    ET-based groundwater irrigation (script 45: calibrated AET above single-kharif pixels x MI shares)
  W_mi    MI Census pump energy / lift (script 51, efficiency 0.35), 2017-18, same every year; kharif -> K,
          rabi -> R, other -> Z, perennial split equally over K, R, Z
  class = alluvium / hard rock; l_mi has one weight per state, because MI reporting quality differs by state.
  Weights are bounded to [0, 3]; weak priors l_cgwb 1.0, l_et 0.2, l_mi 0.2 (penalty sd 0.5), so with no
  signal from the wells the model stays at the CGWB-based withdrawals of script 49.
Everything else (seasons, stores, regions, partial pooling, specific yield by sub-type, tests and baselines) is
as in script 49 version 3, whose functions are reused.

Outputs: data/processed/joint_validation.csv, joint_weights.csv, joint_params.csv, joint_pilots_mws.csv.gz
Usage  : python scripts/52_joint_model.py [repo_root] [--quick]
"""
import importlib.util
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.optimize import least_squares

ROOT = Path(sys.argv[1]) if len(sys.argv) > 1 and not sys.argv[1].startswith("--") else \
    Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("b49", ROOT / "scripts" / "49_balance_pilots.py")
b49 = importlib.util.module_from_spec(spec)
sys.argv = [sys.argv[0], str(ROOT)] + [a for a in sys.argv[1:] if a.startswith("--")]
spec.loader.exec_module(b49)
P, I = b49.P, b49.I
LMAX = 3.0
PRIOR_L = {"cgwb": 1.0, "et": 0.2, "mi": 0.2}
SD_L = 0.5
# WEIGHTS (2026-12-20): "fit" (default) fits the source weights; "cgwb" fixes withdrawal at the CGWB-scaled volumes
# spread by the ET and MI pattern (weights 1 / 0 / 0); "et" fixes it at ET-based crop-water accounting incl. paddy
# (0 / 1 / 0). The weights are not identified from wells (STRATEGY_REVIEW section 3), so fixing them is tested.
import os as _os
WEIGHTS = _os.environ.get("WEIGHTS", "fit")
if WEIGHTS == "cgwb":
    PRIOR_L, SD_L = {"cgwb": 1.0, "et": 0.0, "mi": 0.0}, 0.01
elif WEIGHTS == "et":
    PRIOR_L, SD_L = {"cgwb": 0.0, "et": 1.0, "mi": 0.0}, 0.01
elif WEIGHTS == "cgwb_free":
    # CGWB volumes, but the CGWB weight per aquifer class may move (prior 1, SD 0.5) so that wells can push pumping
    # up where CGWB under-states it once natural drainage is capped (DIS_CAP in 49); ET and MI held at 0
    PRIOR_L, SD_L = {"cgwb": 1.0, "et": 0.0, "mi": 0.0}, {"cgwb": 0.5, "et": 0.01, "mi": 0.01}


def sd_l(k):
    return SD_L[k] if isinstance(SD_L, dict) else SD_L


def source_arrays(D):
    ny = len(b49.YEARS)
    yi = {y: i for i, y in enumerate(b49.YEARS)}
    hr = D.cls == "hard_rock"
    S = {"cgwb": (D.W1.copy(), D.W2.copy())}
    bw = pd.read_csv(P / "blue_water_pilots_mws.csv.gz", dtype={"uid": str})
    bw = bw[bw.wyear.isin(b49.YEARS) & bw.uid.isin(D.ix)]
    s = bw.season.map({"kharif": 0, "rabi": 1, "zaid": 2}).values
    e1, e2 = np.zeros((D.n, ny, 3)), np.zeros((D.n, ny, 3))
    ii, yy = bw.uid.map(D.ix).values, bw.wyear.map(yi).values
    e1[ii, yy, s] = bw.shallow_mm.fillna(0).values
    e2[ii, yy, s] = bw.deep_mm.fillna(0).values
    S["et"] = (np.where(hr[:, None, None], e1, e1 + e2), np.where(hr[:, None, None], e2, 0.0))
    # ALLUVIUM_TWO (1 Jan 2027): in two-store alluvium the ET and MI sources were still wholly on the shallow store
    # (found on YAM_B1: deep share 43%, not 47%). ET source: split by ALLU_DEEP_SHARE like the CGWB volume; MI source:
    # the census's own shallow/deep volumes per MWS. No effect when ALLUVIUM_TWO is off.
    al = getattr(D, "two", hr) & ~hr
    if al.any():
        sh = getattr(D, "allu_share", np.full(len(hr), b49.ALLU_DEEP_SHARE))[:, None, None]  # per tehsil with ALLU_SHARE_TEHSIL=1
        S["et"] = (np.where(al[:, None, None], (1 - sh) * (e1 + e2), S["et"][0]),
                   np.where(al[:, None, None], sh * (e1 + e2), S["et"][1]))
    mv = pd.read_csv(P / "mi6_pumping_volume_mws.csv", dtype={"uid": str})
    mv = mv[mv.uid.isin(D.ix)]
    m1, m2 = np.zeros((D.n, 3)), np.zeros((D.n, 3))
    for season, w in [("kharif", {0: 1}), ("rabi", {1: 1}), ("other", {2: 1}), ("perennial", {0: 1 / 3, 1: 1 / 3, 2: 1 / 3})]:
        g = mv[mv.season == season].groupby(["uid", "store"]).mm.sum()
        for (u, st), v in g.items():
            for k, f in w.items():
                (m1 if st == "shallow" else m2)[D.ix[u], k] += v * f
    mt = m1 + m2
    m1 = np.where(hr[:, None], m1, mt)
    m2 = np.where(hr[:, None], m2, 0.0)
    if al.any():  # the census volume file has no deep volume in alluvium (YAM_B3): split by ALLU_DEEP_SHARE as well
        sh2 = getattr(D, "allu_share", np.full(len(hr), b49.ALLU_DEEP_SHARE))[:, None]
        m1 = np.where(al[:, None], (1 - sh2) * mt, m1)
        m2 = np.where(al[:, None], sh2 * mt, m2)
    S["mi"] = (np.repeat(m1[:, None, :], ny, axis=1), np.repeat(m2[:, None, :], ny, axis=1))
    return S


def setup(D):
    D.S = source_arrays(D)
    pil = pd.read_csv(I / "mws_fortnight_pilots.csv.gz", usecols=["uid", "state"], dtype={"uid": str}) \
        .drop_duplicates("uid").set_index("uid").state
    D.state = pil.reindex(D.uids).values
    D.states = sorted(set(D.state))
    D.state_idx = np.array([D.states.index(s) for s in D.state])
    D.cls_idx = (D.cls == "hard_rock").astype(int)
    # extra parameters: l_cgwb[2 classes], l_et[2 classes], l_mi[states]
    D.lab = [("cgwb", c) for c in ["alluvium", "hard_rock"]] + [("et", c) for c in ["alluvium", "hard_rock"]] + \
            [("mi", s) for s in D.states]
    D.n_phys = len(D.layout)

    def to_z(lam):
        q = np.clip(lam / LMAX, 1e-3, 1 - 1e-3)
        return np.log(q / (1 - q))
    D.zl0 = np.array([to_z(PRIOR_L[k]) for k, _ in D.lab])
    D.z0_all = np.concatenate([D.z0, D.zl0])
    return D


def lambdas(D, zl):
    lam = LMAX / (1 + np.exp(-zl))
    out = {}
    for (k, c), v in zip(D.lab, lam):
        out[(k, c)] = v
    lc = np.array([out[("cgwb", "alluvium")], out[("cgwb", "hard_rock")]])[D.cls_idx]
    le = np.array([out[("et", "alluvium")], out[("et", "hard_rock")]])[D.cls_idx]
    lm = np.array([out[("mi", s)] for s in D.states])[D.state_idx]
    return lam, lc, le, lm


def apply_withdrawal(D, zl):
    _, lc, le, lm = lambdas(D, zl)
    W1 = lc[:, None, None] * D.S["cgwb"][0] + le[:, None, None] * D.S["et"][0] + lm[:, None, None] * D.S["mi"][0]
    W2 = lc[:, None, None] * D.S["cgwb"][1] + le[:, None, None] * D.S["et"][1] + lm[:, None, None] * D.S["mi"][1]
    D.W1, D.W2 = W1, W2
    D.W = W1 + W2  # return flow applies to all pumped water


def resid(z, D, ob):
    zp, zl = z[:D.n_phys], z[D.n_phys:]
    apply_withdrawal(D, zl)
    r = b49.resid(zp, D, ob)
    lam = LMAX / (1 + np.exp(-zl))
    pen = np.array([(l - PRIOR_L[k]) / sd_l(k) for (k, _), l in zip(D.lab, lam)])
    return np.concatenate([r, pen])


def fit(D, ob, z0=None):
    z0 = D.z0_all if z0 is None else z0
    res = least_squares(resid, z0, args=(D, ob), method="trf", diff_step=1e-2, max_nfev=15 if b49.QUICK else 60)
    return res.x


def run(D, z):
    apply_withdrawal(D, z[D.n_phys:])
    return b49.simulate(D, b49.params_per_mws(D, z[:D.n_phys]))


def main():
    t0 = time.time()
    D = setup(b49.load())
    ob = D.ob
    print(f"{D.n} MWS, {len(D.layout)} physical + {len(D.lab)} source weights; {ob.well.nunique()} wells, {len(ob)} changes")
    tot = {k: [float(np.nanmedian((v[0] + v[1]).sum(axis=2).mean(axis=1))) for _ in [0]][0] for k, v in D.S.items()}
    print("median MWS withdrawal by source (mm/yr):", {k: round(v, 1) for k, v in tot.items()})
    rows = []

    # temporal
    tr = ob[ob.year <= 2021]
    z = fit(D, tr)
    dd1, dd2, _ = run(D, z)
    allp = ob.copy()
    allp["pred"] = b49.predict_obs(D, ob, dd1, dd2)
    trp, tep = allp[allp.year <= 2021], allp[allp.year >= 2022].copy()
    clim = trp.groupby(["well", "span"]).ddtw.mean()
    tep["clim"] = pd.Series(list(zip(tep.well, tep.span))).map(clim).values
    mo = trp.groupby(["well", "span"]).pred.mean()
    tep["hybrid"] = tep.pred - pd.Series(list(zip(tep.well, tep.span))).map(mo).values + tep.clim
    for deep, g in [(None, tep)] + list(tep.groupby("deep")):
        sub = "all wells" if deep is None else ("deep-store wells" if deep else "shallow-store wells")
        for m in ["pred", "clim", "hybrid"]:
            rows.append(dict(test="temporal", subset=sub, target="seasonal change", method=m, **b49.metrics(g.ddtw, g[m])))
        rows.append(dict(test="temporal", subset=sub, target="anomaly", method="pred",
                         **b49.metrics(g.ddtw - g.clim, g.hybrid - g.clim)))
    lam_t = lambdas(D, z[D.n_phys:])[0]
    print(f"temporal done ({time.time() - t0:.0f}s); weights:",
          {f"{k}:{c}": round(v, 2) for (k, c), v in zip(D.lab, lam_t)}, flush=True)

    # spatial, leave one tehsil out
    preds = []
    for t in sorted(ob.tehsil.unique()):
        trn, tst = ob[ob.tehsil != t], ob[ob.tehsil == t].copy()
        zt = fit(D, trn, z0=z)
        dd1, dd2, _ = run(D, zt)
        tst["pred"] = b49.predict_obs(D, tst, dd1, dd2)
        preds.append(tst)
        print(f"  left out {t} ({time.time() - t0:.0f}s)", flush=True)
    sp = pd.concat(preds)
    sp["obs_anom"] = b49.anomalies(sp, "ddtw")
    sp["pred_anom"] = b49.anomalies(sp, "pred")
    for deep, g in [(None, sp)] + list(sp.groupby("deep")):
        sub = "all wells" if deep is None else ("deep-store wells" if deep else "shallow-store wells")
        rows.append(dict(test="spatial", subset=sub, target="seasonal change", method="pred", **b49.metrics(g.ddtw, g.pred)))
        rows.append(dict(test="spatial", subset=sub, target="anomaly", method="pred", **b49.metrics(g.obs_anom, g.pred_anom)))
        for span, gg in g.groupby("span"):
            tm = gg.groupby(["tehsil", "year"]).agg(o=("obs_anom", "mean"), p=("pred_anom", "mean"), n=("obs_anom", "size"))
            tm = tm[tm.n >= 3]
            rows.append(dict(test="spatial", subset=sub, target=f"anomaly, tehsil-year mean, {'May-Nov' if span == 0 else 'Nov-May'}",
                             method="pred", **b49.metrics(tm.o, tm.p)))
    val = pd.DataFrame(rows)
    val.round(3).to_csv(P / "joint_validation.csv", index=False)
    sp.round(3).to_csv(P / "joint_predictions_spatial.csv.gz", index=False)

    # final fit
    zf = fit(D, ob, z0=z)
    lam = lambdas(D, zf[D.n_phys:])[0]
    pd.DataFrame([dict(source=k, group=c, weight=v) for (k, c), v in zip(D.lab, lam)]).round(3).to_csv(
        P / "joint_weights.csv", index=False)
    p = b49.params_per_mws(D, zf[:D.n_phys])
    pr = []
    for ri, r in enumerate(D.regions):
        i = np.where(D.reg_idx == ri)[0][0]
        pr.append(dict(region=r, n_changes=int(D.nobs.get(r, 0)), **{nm: p[nm][i] for nm in b49.NAMES}))
    pr = pd.DataFrame(pr)
    pr["T_m2_per_day"] = np.exp(pr.logT)
    pr.drop(columns="logT").round(4).to_csv(P / "joint_params.csv", index=False)
    _, _, terms = b49.simulate(D, p, keep=True)
    sim = pd.concat(terms)
    sim.round(3).to_csv(P / "joint_pilots_mws.csv.gz", index=False)
    pd.set_option("display.width", 220)
    print("final weights:", {f"{k}:{c}": round(v, 2) for (k, c), v in zip(D.lab, lam)})
    print(pr.drop(columns="logT").round(3).to_string(index=False))
    print(val.round(2).to_string(index=False))
    print(f"total {time.time() - t0:.0f}s")


if __name__ == "__main__":
    main()
