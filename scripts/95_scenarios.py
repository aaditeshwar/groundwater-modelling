"""What-if scenarios on a fitted model (methodology §13): replay past years, with or without a change, and compare.

Usage: python scripts/95_scenarios.py <run_dir> [mws=<uid>|auto] [cycles=3] [tag=kru]
       (writes data/processed/scenario_<tag>_*.csv and docs/figures/fig_scenarios_<tag>.png)

The fitted parameters, pumping weights and drainage effects of a finished run (53) are loaded from <run_dir>; nothing
is refitted. A *year sequence* is a list of past water years (2017-24) to replay in order: every input that changes from
year to year (rain-driven recharge, pumping, kharif-rain ratio, channel inflow, water spread, tree uptake, homes and
animals) is taken from the year named. The model runs free from the first year's start (no resets to wells), so what
differs between two runs is only the change itself; each scenario is reported as scenario minus baseline on the same
sequence, which cancels the model's own drift.

A *change* is an extra flux per MWS and season, in mm over the MWS:
  - a draw from the shallow or deep store (industry, new borewells, a crop that needs more water), or
  - extra recharge into the shallow store (farm ponds, check dams, desilted tanks, trenches and bunds).
Pumping does not fall when a store runs low (the model has no well failure), so a large draw shows as a falling water
table, not as a shortfall: read a deepening as the water that users would have to give up or chase deeper.

Scenarios run here (all at one MWS, `mws`, picked automatically as the basalt < 750 mm MWS with the most wells):
  A. baseline: 2017-24 replayed `cycles` times.
  B. drought sequences: the driest-kharif year of the basin inserted 1, 2 or 3 times in a row after 2017-20.
  C. industry: a steady draw of 500, 2,000 and 5,000 m3/day from the deep store (shallow in alluvium), on A.
     The per-industry draws (from the industrial water-use analysis) plug in as m3/day.
  D. new borewells: N bores x 25 m3/day x 120 days (rabi and summer) from the deep store; the largest N whose extra
     decline over the last cycle stays under 0.1 m/yr is reported as the number the MWS can sustain.
  E. crops: 20 ha moved from rabi jowar (about 150 mm irrigation) to sugarcane (about 1,500 mm a year), and the reverse.
  F. supply-side works: 20 farm ponds of 300 m3 and 2 check dams of 5,000 m3, each filled twice a monsoon with half
     the stored water recharging the shallow store; and the same with desilting that adds 10,000 m3 to tanks.
The crop and structure numbers are illustrative defaults (editable below), not survey values.
"""
import importlib.util
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
ARGS = dict(a.split("=", 1) for a in sys.argv[2:] if "=" in a)
RUN = Path(sys.argv[1])
TAG = ARGS.get("tag", "kru")
CYCLES = int(ARGS.get("cycles", "3"))


def _load(name, file):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / file)
    m = importlib.util.module_from_spec(spec)
    sys.modules[name] = m
    spec.loader.exec_module(m)
    return m


# the model's switches: the defaults of 94_run_variant (CLOSED5), then VAR=value arguments (e.g. K_RE=gauge for a run
# fitted with it); the variant's own fitting switches (LOO_GROUP, STREAMFLOW) do not change the simulation
import os  # noqa: E402
for k, v in _load("v94", "94_run_variant.py").DEFAULTS.items():
    os.environ.setdefault(k, v)
for k, v in ARGS.items():
    if k.isupper():
        os.environ[k] = v
sys.argv = [sys.argv[0], str(RUN)]
j53 = _load("j53", "53_joint_wells.py")
b49, j52 = j53.b49, j53.j52
YEARS0 = list(b49.YEARS)
DAYS = b49.DAYS
P_OUT = ROOT / "data" / "processed"
FIG = ROOT / "docs" / "figures"

# illustrative defaults for the change scenarios
BORE_M3_DAY, BORE_DAYS = 25.0, {1: 60, 2: 60}  # per bore; rabi (Nov-Feb) and summer (Mar-May) pumping days
CROP_HA, CANE_MM, JOWAR_MM = 20.0, 1500.0, 150.0  # irrigation per year, mm over the cropped area
PONDS, POND_M3, DAMS, DAM_M3, FILLS, INFIL = 20, 300.0, 2, 5000.0, 2, 0.5
DESILT_M3 = 10000.0


def setup():
    D = j53.setup_kre(j53.setup_streamflow(j53.setup_kcov(j52.setup(b49.load()))))
    P = RUN / "data" / "processed"
    ps = pd.read_csv(P / "closed_param_sd.csv")
    zmap = {(k, g, n): v for k, g, n, v in zip(ps.kind, ps.group, ps.name, ps.z)}
    zp = np.array([zmap.get((k, c, nm), z0) for (k, c, nm), z0 in zip(D.layout, D.zprior)])
    wt = pd.read_csv(P / "jointw_weights.csv")
    wmap = {(a, b): v for a, b, v in zip(wt.source, wt.group, wt.weight)}
    q = np.clip(np.array([wmap.get(lab, j52.PRIOR_L[lab[0]]) for lab in D.lab]) / j52.LMAX, 1e-3, 1 - 1e-3)
    zl = np.log(q / (1 - q))
    zk = np.zeros(len(D.z0_all) - len(zp) - len(zl))
    ke = P / "jointw_k_effects.csv"
    if ke.exists() and D.kre_names:
        u = pd.read_csv(ke).set_index("group").u
        zk[D.n_kc:] = [u.get(g, 0.0) for g in D.kre_names]
    zf_ = P / "jointw_zfinal.npy"
    if zf_.exists():
        # full precision where the run saved it (the CSV files above are rounded to 3 decimals, which moved
        # thresholds such as channel seepage at d0 and put a replay up to 2-3 m off at a few MWS; 93, 25 Dec)
        zf = np.load(zf_)
        if len(zf) == len(zp) + len(zl) + len(zk):
            zp, zl, zk = zf[:len(zp)], zf[len(zp):len(zp) + len(zl)], zf[len(zp) + len(zl):]
    j52.apply_withdrawal(D, zl)
    D.use_reset = False
    return D, j53.params(D, zp, zk)


def year_arrays(D):
    ny = len(YEARS0)
    return {k: v for k, v in vars(D).items()
            if isinstance(v, np.ndarray) and v.ndim >= 2 and v.shape[0] == D.n and v.shape[1] == ny}


def base_arrays(D, base, nsteps):
    """the base run's drainage and channel seepage as (n, steps, 3) arrays, for routing a scenario's changes"""
    out = {}
    ix = pd.Series(range(D.n), index=D.uids)
    si = base.season.map({"K": 0, "R": 1, "Z": 2}).values
    for col in ("discharge", "channel"):
        a = np.zeros((D.n, nsteps, 3))
        a[ix.reindex(base.uid).values, base.step.values, si] = base[col].values
        out[col] = a
    return out


def simulate_seq(D, p, seq, extra1=None, extra2=None, base=None, cap=None):
    """replay the years in seq (list of indices into YEARS0); extra1/extra2: (n, 3) mm per season drawn from the
    shallow / deep store every year (negative = recharge). With base (the same sequence without the change), the
    change in what each MWS sends to its stream is routed downstream (49: D.route_base), cap: (n, 3) mm of runoff
    caught by works each season. Returns terms (DataFrame) with step = position in seq."""
    keep = {k: v for k, v in year_arrays(D).items()}
    saved_years = b49.YEARS
    if base is not None:
        D.route_base = base_arrays(D, base, len(seq))
        D.route_cap = cap
    try:
        for k, v in keep.items():
            setattr(D, k, v[:, seq])
        if extra1 is not None:
            D.pa1 = D.pa1 + extra1[:, None, :]
        if extra2 is not None:
            D.pa2 = D.pa2 + extra2[:, None, :]
        b49.YEARS = list(range(len(seq)))
        dis = getattr(D, "dis_store", None)
        D.dis_store = None
        _, _, t = b49.simulate(D, p, keep=True)
        D.dis_store = dis
    finally:
        for k, v in keep.items():
            setattr(D, k, v)
        b49.YEARS = saved_years
        D.route_base, D.route_cap = None, None
    t = pd.concat(t, ignore_index=True).rename(columns={"year": "step"})
    t["water_year"] = t.step.map(lambda i: YEARS0[seq[i]])
    return t


def m3day_to_mm(D, i, m3_day, days):
    """a draw of m3_day over `days` days at MWS i, as mm over the MWS (area in ha)"""
    return m3_day * days / (D.area[i] * 1e4) * 1000


def pick_mws(D):
    if ARGS.get("mws", "auto") != "auto":
        return D.ix[ARGS["mws"]]
    ob = D.ob[D.ob.source != "jaldoot"]
    nw = ob.groupby("uid").well.nunique()
    cand = [u for u in nw.index if D.region[D.ix[u]] == "basalt|P<750"]
    u = max(cand or list(nw.index), key=lambda x: nw[x])
    return D.ix[u]


def mi_well_depths(D, i):
    """depth distribution of the in-use groundwater schemes of the MWS's tehsil (6th MI Census): dug wells and tube
    wells (shallow, medium, deep), each village's median and 75th percentile as a lognormal, weighted by wells in use.
    Returns {"dug": {...}, "tube": {...}} with arrays mu, sigma, w (None where the tehsil has none)."""
    import glob
    teh = str(D.tehsil[i]).lower()
    out = {"dug": [], "tube": []}
    for fpath in glob.glob(str(ROOT / "data" / "processed" / "mi6_village" / "MI6_GW_*_village.csv.gz")):
        typ = Path(fpath).name.split("_")[2]
        kind = "dug" if typ == "DGW" else "tube" if typ in ("STW", "MTW", "DTW") else None
        if kind is None:
            continue
        x = pd.read_csv(fpath, usecols=lambda c: c in ("block_tehsil", "block_tehsil_name", "n_in_use", "depth_median_m",
                                                       "depth_p75_m"))
        tcol = "block_tehsil" if "block_tehsil" in x else "block_tehsil_name"
        x = x[x[tcol].astype(str).str.lower().str.strip() == teh]
        x = x[(x.depth_median_m > 0) & (x.n_in_use > 0)]
        if len(x):
            out[kind].append(x)
    res = {}
    for k, xs in out.items():
        if not xs:
            res[k] = None
            continue
        x = pd.concat(xs)
        mu = np.log(x.depth_median_m.values)
        sig = np.clip((np.log(np.maximum(x.depth_p75_m.values, x.depth_median_m.values)) - mu) / 0.6745, 0.05, None)
        res[k] = dict(mu=mu, sigma=sig, w=x.n_in_use.values.astype(float), n=x.n_in_use.sum(),
                      median=float(np.exp(np.average(mu, weights=x.n_in_use.values))))
    return res


def dry_share(wells, kind, depth):
    """share of the existing wells of a kind whose depth is less than the water-table depth (they run dry)"""
    from scipy.stats import norm
    w = wells.get(kind)
    if not w or not np.isfinite(depth) or depth <= 0:
        return None
    p = norm.cdf((np.log(depth) - w["mu"]) / w["sigma"])
    return round(float(np.average(p, weights=w["w"])), 4)


def rings(D, i):
    """neighbours of MWS i: ring 1 (sharing a boundary) and ring 2"""
    nb = {}
    for a, b in zip(D.ia, D.ib):
        nb.setdefault(a, set()).add(b)
        nb.setdefault(b, set()).add(a)
    r1 = nb.get(i, set())
    r2 = set().union(*[nb.get(j, set()) for j in r1]) - r1 - {i} if r1 else set()
    return sorted(r1), sorted(r2)


def summary(base, scen, ids, label):
    """per step (year in the sequence): May (end of summer) depth change, scenario minus baseline, mean over ids"""
    b = base[(base.season == "Z")].set_index(["uid", "step"])
    s = scen[(scen.season == "Z")].set_index(["uid", "step"])
    d = (s[["dtw1", "dtw2"]] - b[["dtw1", "dtw2"]]).reset_index()
    d = d[d.uid.isin(ids)].groupby("step")[["dtw1", "dtw2"]].mean().reset_index()
    d["case"] = label
    return d


def sources(D, base, scen, i, ids_all):
    """where an extra draw at MWS i comes from, summed over the MWS and its neighbours, over the whole sequence (m3):
    less storage, less drainage to rivers, more lateral inflow from outside the group, less leakage, less transpiration"""
    a = pd.Series(D.area * 1e4, index=D.uids)
    sel = lambda t: t[t.uid.isin(ids_all)]  # noqa: E731
    out = {}
    for col, sign in [("dS1", -1), ("dS2", -1), ("discharge", -1), ("lateral", 1), ("lateral2", 1), ("tree_gw", -1)]:
        if col not in base:
            out[col] = 0.0
            continue
        bb = sel(base).assign(v=lambda x: x[col] * x.uid.map(a) / 1000).v.sum()
        ss = sel(scen).assign(v=lambda x: x[col] * x.uid.map(a) / 1000).v.sum()
        out[col] = sign * (ss - bb)
    return out


def main():
    D, p = setup()
    i = pick_mws(D)
    u = D.uids[i]
    r1, r2 = rings(D, i)
    hr = bool(getattr(D, "two", D.cls == "hard_rock")[i])  # two stores (hard rock; alluvium too under ALLUVIUM_TWO): borewells read and draw from the deeper one
    print(f"scenario MWS {u}: {D.region[i]}, {D.area[i]:.0f} ha, tehsil {D.tehsil[i]}, {len(r1)} neighbours "
          f"(+{len(r2)} in ring 2); draws from the {'deep' if hr else 'single'} store", flush=True)
    base_seq = list(range(len(YEARS0))) * CYCLES
    base = simulate_seq(D, p, base_seq)
    rows, src_rows = [], []

    def run_change(label, e1=None, e2=None, seq=None, cap=None):
        seq = seq or base_seq
        b = base if seq is base_seq else simulate_seq(D, p, seq)
        s = simulate_seq(D, p, seq, e1, e2, base=b, cap=cap)
        for ids, where in [([u], "MWS"), ([D.uids[j] for j in r1], "ring 1"), ([D.uids[j] for j in r2], "ring 2")]:
            if ids:
                d = summary(b, s, ids, label)
                d["where"] = where
                rows.append(d)
        src = sources(D, b, s, i, [u] + [D.uids[j] for j in r1 + r2])
        src_rows.append(dict(case=label, **{k: round(v) for k, v in src.items()}))
        return b, s

    def draw(mm_by_season, deep=True):
        e = np.zeros((D.n, 3))
        e[i] = mm_by_season
        return (None, e) if (deep and hr) else (e, None)

    # C. industry: the Tier 1-2 groundwater users of config/industry_draws.csv, each in the seasons it runs
    ind = pd.read_csv(ROOT / "config" / "industry_draws.csv")
    for r in ind.itertuples():
        days = np.array([r.days_K, r.days_R, r.days_Z], dtype=float)
        mm = r.annual_m3 * days / days.sum() / (D.area[i] * 1e4) * 1000
        e1, e2 = draw(list(mm))
        run_change(f"industry: {r.sector}", e1, e2)
    pd.DataFrame(base[base.uid == u]).assign(area_ha=D.area[i], region=D.region[i], tehsil=D.tehsil[i]).to_csv(
        P_OUT / f"scenario_{TAG}_base_mws.csv", index=False)
    # D. borewells: extra decline over the last cycle, per N
    bores = []
    wells = mi_well_depths(D, i)
    col = "dtw2" if hr else "dtw1"
    last = list(range(len(base_seq) - len(YEARS0), len(base_seq)))
    bmay = base[(base.uid == u) & (base.season == "Z")].set_index("step")
    dry0 = {t: dry_share(wells, t, bmay.loc[last, "dtw1" if t == "dug" else col].max()) for t in ("dug", "tube")}
    print(f"MI Census wells in tehsil {D.tehsil[i]}: " + ", ".join(
        f"{t} {w['n']:.0f} wells, median depth {w['median']:.1f} m" for t, w in wells.items() if w) +
          f"; dry in the driest May of the last cycle, no new bores: {dry0}", flush=True)
    for nb in [5, 10, 20, 40, 80, 160, 320, 640]:
        e1, e2 = draw([0.0] + [m3day_to_mm(D, i, nb * BORE_M3_DAY, BORE_DAYS[s]) for s in (1, 2)])
        b, s = run_change(f"{nb} new bores", e1, e2)
        col = "dtw2" if hr else "dtw1"
        last = list(range(len(base_seq) - len(YEARS0), len(base_seq)))
        z = s[(s.uid == u) & (s.season == "Z")].set_index("step")[col] - b[(b.uid == u) & (b.season == "Z")].set_index("step")[col]
        trend = np.polyfit(last, z.loc[last].values, 1)[0]
        smay = s[(s.uid == u) & (s.season == "Z")].set_index("step")
        dry = {t: dry_share(wells, t, smay.loc[last, "dtw1" if t == "dug" else col].max()) for t in ("dug", "tube")}
        bores.append(dict(bores=nb, extra_m3_year=nb * BORE_M3_DAY * sum(BORE_DAYS.values()),
                          extra_decline_last_cycle_m_yr=round(trend, 3), extra_depth_end_m=round(z.iloc[-1], 2),
                          deepest_may_m=round(smay.loc[last, col].max(), 2),
                          dry_share_tube=dry["tube"], dry_share_dug=dry["dug"],
                          extra_dry_tube=None if dry["tube"] is None else round(dry["tube"] - dry0["tube"], 3),
                          extra_dry_dug=None if dry["dug"] is None else round(dry["dug"] - dry0["dug"], 3)))
    bores = pd.DataFrame(bores)
    ok = bores[bores.extra_decline_last_cycle_m_yr <= 0.1]
    print("borewells:\n" + bores.to_string(index=False))
    print(f"(A) new bores with extra decline <= 0.1 m/yr over the last cycle: "
          f"{int(ok.bores.max()) if len(ok) else 0} (of those tried)")
    ed = "extra_dry_tube" if hr else "extra_dry_dug"
    okb = bores[bores[ed].fillna(1) <= 0.05]
    print(f"(B) new bores that leave at most 5% more of the existing MI wells dry in the driest May: "
          f"{int(okb.bores.max()) if len(okb) else 0} (of those tried)")
    # E. crops: 20 ha jowar -> sugarcane; split over seasons by days (cane is irrigated all year)
    dmm = CROP_HA * 1e4 * (CANE_MM - JOWAR_MM) / 1000 / (D.area[i] * 1e4) * 1000
    shares = DAYS / DAYS.sum()
    e_s = np.zeros((D.n, 3)); e_s[i] = dmm * shares
    w1share = float(np.nan_to_num(D.W1[i].sum() / max(D.W[i].sum(), 1e-9), nan=0.5))
    run_change(f"{CROP_HA:.0f} ha jowar to sugarcane", e_s * w1share, e_s * (1 - w1share))
    run_change(f"{CROP_HA:.0f} ha sugarcane to jowar", -e_s * w1share, -e_s * (1 - w1share))
    # F. supply side: recharge in the monsoon season into the shallow store
    rech = (PONDS * POND_M3 + DAMS * DAM_M3) * FILLS * INFIL
    e = np.zeros((D.n, 3)); e[i, 0] = -rech / (D.area[i] * 1e4) * 1000
    run_change("20 ponds + 2 check dams", e, None)
    e = np.zeros((D.n, 3)); e[i, 0] = -(rech + DESILT_M3 * FILLS * INFIL) / (D.area[i] * 1e4) * 1000
    run_change("+ tank desilting", e, None)
    # B. drought sequences (no change, compared with the plain replay of the same number of years)
    kr = np.nanmedian(D.kratio, axis=0)
    dry = int(np.argmin(kr))
    mid = int(np.argmin(np.abs(kr - 1.0)))
    print(f"driest kharif in the basin: {YEARS0[dry]} (median ratio to mean {kr[dry]:.2f}); "
          f"most normal: {YEARS0[mid]} ({kr[mid]:.2f})")
    drought = []
    for nd in [1, 2, 3]:
        seq = [0, 1, 2, 3] + [dry] * nd + [4, 5, 6, 7]
        ref = [0, 1, 2, 3] + [mid] * nd + [4, 5, 6, 7]
        s = simulate_seq(D, p, seq)
        r = simulate_seq(D, p, ref)
        for t, case in [(s, f"{nd} drought year(s) in a row"), (r, f"{nd} normal year(s) instead")]:
            x = t[t.season == "Z"]
            drought.append(pd.DataFrame(dict(case=case, step=x[x.uid == u].step.values,
                                             dtw1=x[x.uid == u].dtw1.values, dtw2=x[x.uid == u].dtw2.values,
                                             basin_dtw2_median=x.groupby("step").dtw2.median().values)))
    drought = pd.concat(drought)
    out = pd.concat(rows)
    out.round(3).to_csv(P_OUT / f"scenario_{TAG}_changes.csv", index=False)
    pd.DataFrame(src_rows).to_csv(P_OUT / f"scenario_{TAG}_sources.csv", index=False)
    bores.to_csv(P_OUT / f"scenario_{TAG}_bores.csv", index=False)
    drought.round(3).to_csv(P_OUT / f"scenario_{TAG}_drought.csv", index=False)
    print(pd.DataFrame(src_rows).to_string(index=False))
    figure(out, bores, drought, u, D, i, hr)


def figure(out, bores, drought, u, D, i, hr):
    import matplotlib.pyplot as plt
    plt.rcParams.update({"font.size": 8, "axes.spines.top": False, "axes.spines.right": False})
    col = "dtw2" if hr else "dtw1"
    fig, ax = plt.subplots(2, 2, figsize=(7.2, 6.0))
    C = ["#2171b5", "#6a51a3", "#b2182b", "#238b45", "#e08214", "#6B6B6B"]
    a = ax[0, 0]
    for k, case in enumerate([c for c in out.case.unique() if c.startswith("industry")]):
        for where, ls in [("MWS", "-"), ("ring 1", "--"), ("ring 2", ":")]:
            x = out[(out.case == case) & (out["where"] == where)]
            a.plot(x.step + 1, x[col], color=C[k % len(C)], ls=ls, lw=1, label=f"{case}" if where == "MWS" else None)
    a.invert_yaxis()
    a.set_xlabel("year of replay (2017-24 repeated)")
    a.set_ylabel("extra depth to water in May (m)")
    a.set_title("(a) Industry: MWS (solid), neighbours (dashed, dotted)", loc="left", fontsize=8)
    a.legend(frameon=False, fontsize=7)
    a = ax[0, 1]
    a.plot(bores.bores, bores.extra_decline_last_cycle_m_yr, "o-", color="#b2182b")
    a.axhline(0.1, color="#6B6B6B", lw=0.6, ls="--")
    a.set_xscale("log")
    a.set_xlabel(f"new bores ({BORE_M3_DAY:.0f} m3/day, {sum(BORE_DAYS.values())} days a year)")
    a.set_ylabel("extra decline, last cycle (m/yr)")
    a.set_title("(b) How many more borewells", loc="left", fontsize=8)
    a = ax[1, 0]
    for k, case in enumerate([c for c in out.case.unique() if not c.startswith(("industry",)) and "bores" not in c]):
        x = out[(out.case == case) & (out["where"] == "MWS")]
        a.plot(x.step + 1, x[col] if "pond" not in case and "desilt" not in case else x.dtw1, color=C[k % len(C)], lw=1,
               label=case)
    a.axhline(0, color="#6B6B6B", lw=0.5)
    a.invert_yaxis()
    a.set_xlabel("year of replay")
    a.set_ylabel("change in May depth to water (m)")
    a.set_title("(c) Crops and supply-side works at the MWS", loc="left", fontsize=8)
    a.legend(frameon=False, fontsize=7)
    a = ax[1, 1]
    for k, nd in enumerate([1, 2, 3]):
        x = drought[drought.case == f"{nd} drought year(s) in a row"]
        r = drought[drought.case == f"{nd} normal year(s) instead"]
        a.plot(x.step + 1, x[col], color=C[k], lw=1, label=f"{nd} drought year(s)")
        a.plot(r.step + 1, r[col], color=C[k], lw=0.8, ls=":")
    a.invert_yaxis()
    a.set_xlabel("year of sequence")
    a.set_ylabel("May depth to water (m)")
    a.set_title("(d) Consecutive droughts (dotted: normal years)", loc="left", fontsize=8)
    a.legend(frameon=False, fontsize=7)
    fig.suptitle(f"What-if scenarios at MWS {u} ({D.region[i].replace('|', ', ')}, {D.area[i]:.0f} ha, {D.tehsil[i]})",
                 fontsize=8, x=0.01, ha="left")
    fig.tight_layout()
    fig.savefig(FIG / f"fig_scenarios_{TAG}.png", dpi=250)
    print("written", FIG / f"fig_scenarios_{TAG}.png")


if __name__ == "__main__":
    main()
