"""Use-case queries on a fitted basin run (methodology §13): one question, one MWS, inputs on the command line.

A basin is first built and calibrated (92_run_subbasin_pipeline.py, then 94_run_variant.py, which leaves a run folder
with the fitted parameters). This script answers one use-case for one MWS on that run; nothing is refitted. It reuses
the replay engine of 95_scenarios.py: past water years are replayed in a chosen order, a change is added as an extra
draw or recharge (mm per season over the MWS), and the answer is the scenario minus the same replay without it.

Usage: python scripts/96_query.py <run_dir> usecase=<U1|U2|U3|U4|U5|U6> mws=<uid> [options] [K_RE=gauge ...]
  common     cycles=3 (how many times 2017-24 is replayed, for U4-U6); out=<name> (default q_<usecase>_<mws>)
             years=2023,2023,2019 (replay these water years in this order instead; cycles= repeats them, default 1)
             start=now (begin from the saved run's state in May 2025, not May 2017)
  U1         depth to water in May and November, each year, both stores, with the region's typical error
  U2         water added to the ground by each monsoon (m3) and the wheat / gram area it could irrigate
  U3         drought_years=2023,2023 (water years replayed in a row; default: the basin's driest kharif, 1-3 times)
             before=2017,2018,2019,2020 after=2021,2022,2023,2024 (years around the droughts)
  U4         industry=<sector in config/industry_draws.csv> | draw_m3_yr=<m3 a year> [days_K= days_R= days_Z=]
  U5         bores=<N> | bores=find [m3_day=25 days_R=60 days_Z=60 limit=0.1 dry_limit=0.05]
  U6         crop=<from>:<to>:<ha>[+<from>:<to>:<ha>...]  (seasonal irrigation per crop: config/crop_water.csv)
             drip=<crop>:<ha>:<share saved>[+...]
             ponds=<n> pond_m3=300 | ponds=<v1,v2,...>; check_dams=<n> dam_m3=5000 | check_dams=<v1,v2,...>;
             desilt_m3=0 fills=2 infil=0.5 [works_at=<uid>]   (a crop may be a rotation: cotton/wheat)
             WELL_LIMIT=1 (wells stop when dry; unmet pumping printed, also as area_crop= hectares, default wheat),
             DEEPEN=1 with it (unmet shallow demand moves to the deep store, as wells are deepened)
             with SHALLOW_BOTTOM=1 the works' recharge is capped by the room left in the weathered zone at the end of
             the monsoon (baseline median); the rest is rejected and flows on
             (counts default to 0; works_at puts the works at another MWS, e.g. upstream)
  ranges     sets=40 (U3-U6, NOW): the answer is computed again for that many of the run's saved parameter sets
             (closed_param_draws.npy, the 40 "equally good" settings behind U1's band) and the 10th, 50th and 90th
             percentiles are added to the table (<column>_p10/_p50/_p90; for U3 of the gap to normal years; for U5
             also of the number of bores). WHY: a what-if answer from the best fit alone looks exact; the sets show
             how far it depends on parameters the data leave open.
  Switches of the run (e.g. K_RE=gauge) are passed as for 95_scenarios.py.
Writes data/processed/query_<out>.csv (and _sources.csv for draws) and prints the answer in plain words.
U1.1 (a village's water balance) is 57_village_balance.py.
"""
import importlib.util
import sys
import time

T0 = time.time()
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
ARGS = dict(a.split("=", 1) for a in sys.argv[2:] if "=" in a)
RUN = Path(sys.argv[1])
UC = ARGS.get("usecase", "U1").upper()
if "mws" not in ARGS:
    sys.exit("give mws=<uid>")
# the run's own switches (94 writes switches.json; for older runs pass them, e.g. K_RE=gauge GAUGE_SCREEN=1)
import json  # noqa: E402
_sw = RUN / "switches.json"
if _sw.exists():
    for k, v in json.loads(_sw.read_text()).items():
        ARGS.setdefault(k, v)
else:
    print(f"note: {_sw} not found; the run's switches must be given on the command line", flush=True)
# 95_scenarios reads its own arguments from sys.argv: pass the run, the MWS and the model switches only
sys.argv = [sys.argv[0], str(RUN), f"mws={ARGS['mws']}", f"cycles={ARGS.get('cycles', '3')}"] + \
    [f"{k}={v}" for k, v in ARGS.items() if k.isupper()]
spec = importlib.util.spec_from_file_location("s95", ROOT / "scripts" / "95_scenarios.py")
s95 = importlib.util.module_from_spec(spec)
sys.modules["s95"] = s95
spec.loader.exec_module(s95)

YEARS0 = s95.YEARS0
OUT = ARGS.get("out", f"q_{UC.lower()}_{ARGS['mws']}")
P_OUT = ROOT / "data" / "processed"
CROP_MM = {"jowar": 150, "sugarcane": 1500, "wheat": 400, "gram": 150, "cotton": 500, "groundnut": 350}


def num(k, d):
    return float(ARGS.get(k, d))


def years(spec_):
    return [YEARS0.index(int(y)) for y in spec_.split(",") if y.strip()]


_CACHE = {}
DRAW = False  # True while the answer is recomputed for a parameter set (sets=): no files written, nothing printed


def main(p_over=None):
    if "setup" not in _CACHE:
        _CACHE["setup"] = s95.setup()
    D, p = _CACHE["setup"]
    if p_over is not None:
        p = p_over
    t_setup = time.time() - T0
    i = s95.pick_mws(D)
    u = D.uids[i]
    hr = bool(getattr(D, "two", D.cls == "hard_rock")[i])  # two stores (hard rock; alluvium too under ALLUVIUM_TWO): borewells read and draw from the deeper one
    area_m2 = D.area[i] * 1e4
    mm = lambda m3: m3 / area_m2 * 1000  # noqa: E731  m3 over the MWS as mm
    print(f"MWS {u}: {D.region[i]}, {D.area[i]:.0f} ha, tehsil {D.tehsil[i]}; "
          f"{('hard rock' if D.cls[i] == 'hard_rock' else 'alluvium with two stores') + ': draws come from the deep store' if hr else ('rock run with one store: open wells and borewells share it' if getattr(D, 'single', np.zeros(len(D.uids), bool))[i] else 'alluvium: single store')}", flush=True)
    once = list(range(len(YEARS0)))
    cyc = once * int(ARGS.get("cycles", "3"))
    if "years" in ARGS:
        # years=2023,2023,2019,...: the water years to replay, in that order (U3-U6), e.g. a drought run or a guess
        # at the coming years from past ones
        cyc = years(ARGS["years"]) * int(ARGS.get("cycles", "1"))
    if ARGS.get("start", "2017") == "now":
        # start from the saved run's state at the end of its last water year (May 2025) instead of May 2017
        f_fit = RUN / "data" / "processed" / "jointw_pilots_mws.csv.gz"
        if not f_fit.exists():
            sys.exit(f"start=now needs {f_fit}")
        e = pd.read_csv(f_fit, dtype={"uid": str}, usecols=["uid", "year", "season", "dtw1", "dtw2"])
        e = e[(e.year == e.year.max()) & (e.season == "Z")].set_index("uid")
        D.d1_0 = np.where(np.isfinite(e.dtw1.reindex(D.uids).values), e.dtw1.reindex(D.uids).values, D.d1_0)
        D.d2_0 = np.where(np.isfinite(e.dtw2.reindex(D.uids).values), e.dtw2.reindex(D.uids).values, D.d2_0)
        print(f"starting from the state of May {int(e.year.max()) + 1} (saved run)", flush=True)

    def store(e):
        x = np.zeros((D.n, 3))
        x[i] = e
        return (None, x) if hr else (x, None)

    def near(b, s, last, label, chain, depth=3):
        """every MWS the change can reach by either path (2026-12-27): the rings of neighbours through the ground
        (ring 1 shares a boundary with the MWS, ring 2 with ring 1, ring 3 with ring 2) and the chain below it on
        the stream. One row per MWS: change of the May level in both stores, mean over the last cycle. WHY: a draw
        spreads sideways through the ground to all neighbours and down the stream to those below only; a map of who
        is affected needs both sets, and the size of the change in each."""
        nb = {}
        for a_, b_ in zip(D.ia, D.ib):
            nb.setdefault(a_, set()).add(b_)
            nb.setdefault(b_, set()).add(a_)
        ring, front = {i: 0}, {i}
        for r in range(1, depth + 1):
            front = set().union(*[nb.get(j, set()) for j in front]) - set(ring) if front else set()
            ring.update({j: r for j in front})
        kd = {j: k for k, j in enumerate(chain, 1)}
        ids = sorted(set(ring) | set(kd))
        us = [D.uids[j] for j in ids]
        z = lambda t_: (t_[(t_.season == "Z") & t_.step.isin(last) & t_.uid.isin(us)]  # noqa: E731
                        .groupby("uid")[["dtw1", "dtw2"]].mean())
        dz = (z(s) - z(b)).reindex(us)
        out = pd.DataFrame(dict(case=label, uid=us, ring=[ring.get(j) for j in ids], k_down=[kd.get(j) for j in ids],
                                area_ha=[D.area[j] for j in ids], dtw1_may=dz.dtw1.values, dtw2_may=dz.dtw2.values))
        out.to_csv(P_OUT / f"query_{OUT}_near.csv", index=False)
        g = out.groupby("ring")[["dtw1_may", "dtw2_may"]].agg(["mean", "max"]).round(4)
        print("neighbours through the ground, by ring (0 = this MWS): change of the May level, m, mean and largest:")
        print(g.to_string())

    def downstream(b, s, seq, label, nmax=12):
        """the MWS below on the graph: change of the May water level (mean over the last cycle) and of the stream
        flow coming in from upstream (m3 a year, mean over the last cycle)"""
        chain, j = [], i
        while j in D.down_of and len(chain) < nmax:
            j = D.down_of[j]
            chain.append(j)
        if not chain:
            return None
        last = set(range(max(len(seq) - len(YEARS0), 0), len(seq)))
        rows = []
        # baseline stream flow into each MWS = upstream runoff (D.qin) + the groundwater drainage of the MWS above,
        # less what seeps from their channels, carried down the graph as the scenario's change is (dqin); without
        # the drainage part the base is too small and the share too large (NFS agent, 31 Dec 2026)
        routed = None
        try:
            bl = b[b.step.isin(last)]
            pv = bl.assign(net=bl.discharge - bl.channel).pivot_table(index="uid", columns=["step", "season"], values="net").reindex(D.uids)
            if not pv.isna().any().any():
                routed = sum(D.route_M @ D.route_lu.solve(pv[c_].values) for c_ in pv.columns) / len(last)
        except Exception as e_:  # noqa: BLE001
            print("baseline drainage not routed:", e_)
        for k, j in enumerate(chain, 1):
            uj = D.uids[j]
            bb, ss = b[(b.uid == uj) & b.step.isin(last)], s[(s.uid == uj) & s.step.isin(last)]
            bz, sz = bb[bb.season == "Z"].set_index("step"), ss[ss.season == "Z"].set_index("step")
            dflow = (ss.dqin.sum() / len(last)) * D.area[j] * 10  # mm over the MWS -> m3 (ha x 10)
            by_s = {f"inflow_{se}_m3": ss[ss.season == se].dqin.sum() / len(last) * D.area[j] * 10 for se in "KRZ"}
            by_c = {f"seepage_{se}_m3": (ss[ss.season == se].channel.sum() - bb[bb.season == se].channel.sum())
                    / len(last) * D.area[j] * 10 for se in "KRZ"}
            # the stream flow that comes into this MWS from upstream without the change (m3 a year, mean over the
            # years of the last cycle), so that the loss can be read as a share of it (31 Dec 2026)
            base_in = (float(np.mean([D.qin[j, seq[t_], :].sum() for t_ in last])) +
                       (float(routed[j]) if routed is not None else 0.0)) * D.area[j] * 10
            rows.append(dict(case=label, k=k, uid=uj, region=D.region[j], inflow_base_m3_yr=base_in,
                             inflow_base_kind="runoff and drainage" if routed is not None else "runoff only",
                             inflow_change_pct=(100 * dflow / base_in if base_in > 0 else np.nan), **by_s, **by_c,
                             dtw1_may=(sz.dtw1 - bz.dtw1).mean(),
                             dtw2_may=(sz.dtw2 - bz.dtw2).mean(), inflow_change_m3_yr=dflow,
                             channel_seepage_change_m3_yr=(ss.channel.sum() - bb.channel.sum()) / len(last) * D.area[j] * 10))
        t = pd.DataFrame(rows)
        if DRAW:
            return t
        t.to_csv(P_OUT / f"query_{OUT}_downstream.csv", index=False)
        near(b, s, last, label, chain)
        print("downstream on the graph (mean over the last cycle): change of the stream flow coming in (m3/yr), of the "
              "seepage from it, and of the May water level (m, + = deeper):")
        print(t[["k", "uid", "inflow_change_m3_yr", "inflow_K_m3", "inflow_R_m3", "inflow_Z_m3",
                 "channel_seepage_change_m3_yr", "seepage_K_m3", "seepage_R_m3", "seepage_Z_m3", "dtw1_may", "dtw2_may"]]
              .round(0 if False else 2).to_string(index=False))
        return t

    def compare(e1, e2, seq, label, cap=None):
        b = s95.simulate_seq(D, p, seq)
        s = s95.simulate_seq(D, p, seq, e1, e2, base=b, cap=cap)
        downstream(b, s, seq, label)
        last = set(range(max(len(seq) - len(YEARS0), 0), len(seq)))
        own = s[(s.uid == u) & s.step.isin(last)]
        print("stream flow coming into this MWS from upstream, change (m3, mean over the last cycle): " + ", ".join(
            f"{se} {own[own.season == se].dqin.sum() / len(last) * D.area[i] * 10:,.0f}" for se in "KRZ"))
        if "shortfall1" in s:
            # pumping the wells could not deliver (WELL_LIMIT / SHALLOW_BOTTOM): the change over the last cycle, m3/yr
            sl = lambda t_: t_[(t_.uid == u) & t_.step.isin(last)]  # noqa: E731
            dsf = {c: (sl(s)[c].sum() - sl(b)[c].sum()) / len(last) * D.area[i] * 10 for c in ("shortfall1", "shortfall2")}
            print(f"pumping the wells can no longer deliver (unmet, m3/yr, last cycle): dug/shallow "
                  f"{dsf['shortfall1']:,.0f}, bore/deep {dsf['shortfall2']:,.0f}", flush=True)
            # as irrigated area lost: unmet water / irrigation per hectare of a dry-season crop (area_crop=, default
            # wheat; rabi + summer water from config/crop_water.csv)
            cw_ = pd.read_csv(ROOT / "config" / "crop_water.csv").set_index("crop")
            cr_ = ARGS.get("area_crop", "wheat")
            if cr_ in cw_.index:
                per_ha = float(cw_.loc[cr_, "R_mm"] + cw_.loc[cr_, "Z_mm"]) * 10  # m3/ha
                if per_ha > 0:
                    print(f"  as {cr_} area that can no longer be irrigated: "
                          f"{(dsf['shortfall1'] + dsf['shortfall2']) / per_ha:,.1f} ha", flush=True)
        d = s95.summary(b, s, [u], label)
        d["water_year"] = [YEARS0[seq[k]] for k in d.step]
        r1, r2 = s95.rings(D, i)
        for ids, where in [([D.uids[j] for j in r1], "ring1"), ([D.uids[j] for j in r2], "ring2")]:
            if ids:
                n = s95.summary(b, s, ids, label)
                d[f"dtw1_{where}"], d[f"dtw2_{where}"] = n.dtw1.values, n.dtw2.values
        src = s95.sources(D, b, s, i, [u] + [D.uids[j] for j in r1 + r2])
        if not DRAW:
            pd.DataFrame([dict(case=label, **{k: round(v) for k, v in src.items()})]).to_csv(
                P_OUT / f"query_{OUT}_sources.csv", index=False)
        return d, b, s, src

    if UC in ("U1", "U2"):
        # past years are read from the saved run (plan A3): its final fit per MWS and season, and the 10th-90th
        # percentile ranges from its 40 parameter draws (53 intervals); replay=1 re-simulates instead
        f_fit = RUN / "data" / "processed" / "jointw_pilots_mws.csv.gz"
        f_int = RUN / "data" / "processed" / "closed_balance_intervals.csv.gz"
        if f_fit.exists() and ARGS.get("replay", "0") != "1":
            x = pd.read_csv(f_fit, dtype={"uid": str})
            x = x[x.uid == u].copy()
            x["water_year"] = x.year
            if f_int.exists():
                iv = pd.read_csv(f_int, dtype={"uid": str})
                iv = iv[iv.uid == u]
                keep50 = {"dtw1_p50", "dtw2_p50"}  # the medians of the depths are kept for the U1 figure
                x = x.merge(iv.drop(columns=[c for c in iv.columns if c.endswith("_p50") and c not in keep50]),
                            on=["uid", "year", "season"], how="left")
            rng_ = f_int.exists() and ("dtw1_p10" in x if UC == "U1" else "dS1_p10" in x)
            print(f"read from the saved run ({RUN.name}): final fit"
                  + (" with 10th-90th percentile ranges from its 40 parameter sets" if rng_ else
                     " (no ranges saved for this; rerun the variant to get them)"))
        else:
            b = s95.simulate_seq(D, p, once)
            x = b[b.uid == u].copy()
        if UC == "U1":
            cols = ["water_year", "season", "dtw1", "dtw2"] + [c for c in ("dtw1_p10", "dtw1_p50", "dtw1_p90", "dtw2_p10",
                                                                           "dtw2_p50", "dtw2_p90") if c in x]
            t = x[x.season.isin(["K", "Z"])][cols]
            # the date of the reading: November of the water year, May of the next calendar year
            t["month"] = np.where(t.season == "K", "November " + t.water_year.astype(str),
                                  "May " + (t.water_year + 1).astype(str))
            # a shallow table that rises by more than 1 m from November to May is mostly the soil bucket's
            # pre-monsoon recharge, which the wells rarely show (methodology §12.7): marked, not hidden
            nov = t[t.season == "K"].set_index("water_year").dtw1
            t["note"] = ""
            z = t.season == "Z"
            rise = nov.reindex(t.loc[z, "water_year"]).values - t.loc[z, "dtw1"].values
            t.loc[z, "note"] = np.where(rise > 1.0, "uncertain: dry-season rise", "")
            t = t.drop(columns="season")
            print("depth to water (m below ground): open wells = shallow store, borewells = deep store")
            print(t.round(2).to_string(index=False))
        else:
            k = x[x.season == "K"].copy()
            k["gain_m3"] = (k.dS1 + k.dS2) / 1000 * area_m2
            if "dS1_p10" in k and "dS2_p10" in k:
                k["gain_m3_p10"] = (k.dS1_p10 + k.dS2_p10) / 1000 * area_m2
                k["gain_m3_p90"] = (k.dS1_p90 + k.dS2_p90) / 1000 * area_m2
            k["wheat_ha"] = k.gain_m3.clip(lower=0) / (CROP_MM["wheat"] / 1000 * 1e4)
            k["gram_ha"] = k.gain_m3.clip(lower=0) / (CROP_MM["gram"] / 1000 * 1e4)
            t = k[["water_year", "gain_m3"] + [c for c in ("gain_m3_p10", "gain_m3_p90") if c in k]
                  + ["wheat_ha", "gram_ha"]]
            print("water added to the ground by each monsoon, and the rabi area it could irrigate")
            print(t.round(0).to_string(index=False))
    elif UC == "U3":
        # skip_years=2017 (31 Dec 2026, default off): as in 97, a year whose kharif inputs are incomplete (2017 lacks
        # June) cannot be chosen as the drought or the normal year
        SKIP = [YEARS0.index(int(y)) for y in ARGS.get("skip_years", "").split(",") if y.strip() and int(y) in YEARS0]
        KP = np.array(D.kratio, dtype=float)   # a copy used only to choose the years: D.kratio also sets each year's pumping
        KP[:, SKIP] = np.nan
        kr = np.nanmedian(KP, axis=0)
        # local=1 (default, 2026-12-29): the drought and the normal year are this MWS's own driest and most normal
        # kharif, as on the drought map (97); local=0 gives the basin's (2023 and 2024 in the upper Krishna)
        kru = KP[i]
        if ARGS.get("local", "1") != "0" and np.isfinite(kru).sum() >= 3:
            kr = np.where(np.isfinite(kru), kru, np.nan)
        dry = int(np.nanargmin(kr))
        before = years(ARGS.get("before", "2017,2018,2019,2020"))
        after = years(ARGS.get("after", "2021,2022,2023,2024"))
        rows = []
        dyears = [years(ARGS["drought_years"])] if "drought_years" in ARGS else [[dry] * n for n in (1, 2, 3)]
        mid = int(np.nanargmin(np.abs(kr - 1.0)))
        for dseq in dyears:
            seq, ref = before + dseq + after, before + [mid] * len(dseq) + after
            for tt, case in [(s95.simulate_seq(D, p, seq), f"droughts {','.join(str(YEARS0[j]) for j in dseq)}"),
                             (s95.simulate_seq(D, p, ref), f"normal year {YEARS0[mid]} x{len(dseq)} instead")]:
                z = tt[(tt.uid == u) & (tt.season == "Z")]
                rows.append(pd.DataFrame(dict(case=case, step=z.step.values, dtw1=z.dtw1.values, dtw2=z.dtw2.values)))
        t = pd.concat(rows)
        col = "dtw2" if hr else "dtw1"
        w = t.pivot_table(index="step", columns="case", values=col)
        print(f"borewell level in May ({col}, m below ground), drought sequence against normal years:")
        print(w.round(2).to_string())
    elif UC == "U4":
        if "industry" in ARGS:
            ind = pd.read_csv(ROOT / "config" / "industry_draws.csv").set_index("sector")
            r = ind.loc[ARGS["industry"]]
            m3, days = float(r.annual_m3), np.array([r.days_K, r.days_R, r.days_Z], dtype=float)
            label = f"industry: {ARGS['industry']}"
        else:
            m3 = num("draw_m3_yr", 0)
            days = np.array([num("days_K", s95.DAYS[0]), num("days_R", s95.DAYS[1]), num("days_Z", s95.DAYS[2])])
            label = f"draw {m3:,.0f} m3/yr"
        e1, e2 = store(mm(m3) * days / days.sum())
        t, _, _, src = compare(e1, e2, cyc, label)
        tot = sum(src.values())
        print(f"{label}: extra drop of the water level in May, m (dtw2 = borewells), by year of the replay:")
        print(t[["step", "water_year", "dtw1", "dtw2"]].round(2).to_string(index=False))
        if tot:
            print(f"where the water comes from: storage {(src['dS1'] + src['dS2']) / tot:.0%}, "
                  f"drainage to the stream {src['discharge'] / tot:.0%}, inflow from around "
                  f"{(src['lateral'] + src.get('lateral2', 0.0)) / tot:.0%} (deep {src.get('lateral2', 0.0) / tot:.0%})")
    elif UC == "U5":
        m3d = num("m3_day", 25)
        dR, dZ = num("days_R", 60), num("days_Z", 60)
        wells = s95.mi_well_depths(D, i)
        col = "dtw2" if hr else "dtw1"
        last = list(range(max(len(cyc) - len(YEARS0), 0), len(cyc)))
        base = s95.simulate_seq(D, p, cyc)
        bmay = base[(base.uid == u) & (base.season == "Z")].set_index("step")
        dry0 = {k: s95.dry_share(wells, k, bmay.loc[last, "dtw1" if k == "dug" else col].max()) for k in ("dug", "tube")}
        tries = [int(ARGS["bores"])] if ARGS.get("bores", "find") != "find" else [5, 10, 20, 40, 80, 160, 320, 640]
        rows = []
        sims = {}  # the replay of each bore count, kept for the downstream table of the answer
        for nb in tries:
            e1, e2 = store([0.0, mm(nb * m3d * dR), mm(nb * m3d * dZ)])
            s = s95.simulate_seq(D, p, cyc, e1, e2, base=base)
            sims[nb] = s
            smay = s[(s.uid == u) & (s.season == "Z")].set_index("step")
            z = smay[col] - bmay[col]
            dry = {k: s95.dry_share(wells, k, smay.loc[last, "dtw1" if k == "dug" else col].max()) for k in ("dug", "tube")}
            un = {}
            if "shortfall1" in s:
                # WELL_LIMIT: pumping of the existing wells (and the new bores) that the aquifer can no longer deliver
                sl = lambda t_: t_[(t_.uid == u) & t_.step.isin(last)]  # noqa: E731
                d_un = sum(sl(s)[c].sum() - sl(base)[c].sum() for c in ("shortfall1", "shortfall2")) / len(last)
                dem = (sl(base)[["W1", "W2", "shortfall1", "shortfall2"]].sum().sum()) / len(last)
                un = dict(unmet_m3_yr=round(d_un * D.area[i] * 10), unmet_share=round(d_un / max(dem, 1e-9), 3))
            rows.append(dict(bores=nb, extra_m3_year=nb * m3d * (dR + dZ), **un,
                             extra_decline_m_yr=round(np.polyfit(last, z.loc[last].values, 1)[0], 3),
                             extra_may_depth_m=round(float(z.loc[last].mean()), 2),
                             deepest_may_m=round(smay.loc[last, col].max(), 2),
                             **{f"extra_dry_{k}": (None if dry[k] is None or dry0[k] is None else round(dry[k] - dry0[k], 3))
                                for k in ("dug", "tube")}))
        t = pd.DataFrame(rows)
        print(t.to_string(index=False))
        lim, dl, dlim = num("limit", 0.1), num("dry_limit", 0.05), num("depth_limit", 1.0)
        # (A) as 97_maps headroom: the most bores before the first count with a lasting extra decline above limit or a
        # May level more than depth_limit deeper on average over the last cycle
        bad = (t.extra_decline_m_yr > lim) | (t.extra_may_depth_m > dlim)
        a_n = int(t.bores[: bad.values.argmax()].max()) if bad.any() and bad.values.argmax() > 0 else \
            (0 if bad.any() else int(t.bores.max()))
        print(f"(A) no lasting decline (<= {lim} m/yr) and May level at most {dlim:g} m deeper: up to {a_n} bores "
              f"of those tried")
        # what the answer's bores do below this MWS (2026-12-27): the same downstream table as U4 and U6 write, for the
        # largest bore count within the limits (the smallest tried if none is). WHY: a community is shown what its own
        # new bores do to the stream and the wells of the MWS below it, not only to its own wells.
        n_dn = a_n if a_n in sims else min(sims)
        downstream(base, sims[n_dn], cyc, f"{n_dn} new borewells")
        if "unmet_share" in t:
            # with WELL_LIMIT, B is the share of pumping that goes unmet (anchored depths, MI Census well depths)
            b_ok = t[t.unmet_share <= dl]
            print(f"(B) at most {dl:.0%} of the MWS's pumping unmet (WELL_LIMIT, November-anchored depths): up to "
                  f"{int(b_ok.bores.max()) if len(b_ok) else 0} bores of those tried")
            cw_ = pd.read_csv(ROOT / "config" / "crop_water.csv").set_index("crop")
            cr_ = ARGS.get("area_crop", "wheat")
            if cr_ in cw_.index:
                per_ha = float(cw_.loc[cr_, "R_mm"] + cw_.loc[cr_, "Z_mm"]) * 10
                t[f"{cr_}_ha_lost"] = (t.unmet_m3_yr / per_ha).round(1)
                print(t[["bores", "unmet_m3_yr", "unmet_share", f"{cr_}_ha_lost"]].to_string(index=False))
        else:
            ed = "extra_dry_tube" if hr else "extra_dry_dug"
            b_ok = t[t[ed].fillna(1) <= dl]
            print(f"(B) at most {dl:.0%} more existing wells dry: up to {int(b_ok.bores.max()) if len(b_ok) else 0} "
                  f"bores; B rests on the model's absolute depths and is not yet reliable (§13.6); add WELL_LIMIT=1")
    elif UC == "U6":
        cw = pd.read_csv(ROOT / "config" / "crop_water.csv").set_index("crop")[["K_mm", "R_mm", "Z_mm"]]
        x1 = np.zeros((D.n, 3))
        x2 = np.zeros((D.n, 3))
        cap = None
        parts = []
        w1 = float(np.nan_to_num(D.W1[i].sum() / max(D.W[i].sum(), 1e-9), nan=0.5))

        def irrigation_mm(crop_):
            """a crop, or a rotation on the same land written kharif/rabi/summer (e.g. cotton/wheat, fallow/gram):
            the seasonal irrigation of each crop in it, added up"""
            tot = np.zeros(3)
            for c1 in crop_.split("/"):
                if c1 not in cw.index:
                    sys.exit(f"crop {c1} not in config/crop_water.csv (add it there)")
                tot += cw.loc[c1].values.astype(float)
            return tot
        # crop changes: crop=from:to:ha, several joined by '+'; drawn in the seasons each crop is irrigated, from the
        # stores in the MWS's current shares of pumping
        for c_ in filter(None, ARGS.get("crop", "").split("+")):
            a_, b_, ha = c_.split(":")
            d_ = (irrigation_mm(b_) - irrigation_mm(a_)) * float(ha) * 1e4 / 1000  # m3 per season
            x1[i] += mm(d_) * w1
            x2[i] += mm(d_) * (1 - w1)
            parts.append(f"{ha} ha {a_} to {b_}")
        # drip or sprinkler: drip=crop:ha:share saved, several joined by '+'
        for c_ in filter(None, ARGS.get("drip", "").split("+")):
            cr, ha, sh = c_.split(":")
            d_ = -irrigation_mm(cr) * float(ha) * 1e4 / 1000 * float(sh)
            x1[i] += mm(d_) * w1
            x2[i] += mm(d_) * (1 - w1)
            parts.append(f"drip on {ha} ha of {cr} saving {float(sh):.0%}")
        def volume(count_key, size_key, size_default):
            """ponds=20 pond_m3=300 (20 of 300 m3), or ponds=300,450,600 (one pond of each volume, m3)"""
            v_ = ARGS.get(count_key, "0")
            if "," in v_:
                return sum(float(x) for x in v_.split(",") if x)
            return float(v_) * num(size_key, size_default)
        caught = (volume("ponds", "pond_m3", 300) + volume("check_dams", "dam_m3", 5000) +
                  num("desilt_m3", 0)) * num("fills", 2)
        if caught:
            # works at works_at (default: the queried MWS) catch monsoon runoff, at most that MWS's mean monsoon
            # runoff; a share infiltrates to its shallow store, the rest evaporates; what they catch no longer flows
            # downstream (routed, so works upstream reach the queried MWS through its stream)
            jw = D.ix[ARGS["works_at"]] if "works_at" in ARGS else i
            a_w = D.area[jw] * 1e4
            c_mm = min(caught / a_w * 1000, float(np.mean(D.q[jw, :, 0])))
            rech = c_mm * num("infil", 0.5)
            rejected, note_ = 0.0, ""
            if ARGS.get("SHALLOW_BOTTOM") == "1" and D.cls[jw] == "hard_rock":
                # room cap (plan A2b; WELL Labs, Jalna): the works can add no more recharge in the monsoon than the
                # room left in the weathered zone at its end in the baseline (median over the years); the rest is
                # rejected: it stays in the stream and flows on
                b0 = s95.simulate_seq(D, p, once)
                rk = b0[(b0.uid == D.uids[jw]) & (b0.season == "K")]
                if "room1" in rk and rk.room1.notna().any():
                    room = float(rk.room1.median())
                    full = float((rk.room1 < 10).mean())
                    rejected = max(rech - room, 0.0)
                    note_ = (f"; room left after the monsoon (baseline median) {room:.0f} mm, full (< 10 mm) in "
                             f"{full:.0%} of years")
                    if full >= 0.5:
                        note_ += ": the aquifer fills in most years, so recharge works add little; demand-side first"
            rech -= rejected
            x1[jw, 0] -= rech
            cap = np.zeros((D.n, 3))
            cap[jw, 0] = c_mm - rejected
            where_ = "" if jw == i else f" at {D.uids[jw]}"
            parts.append(f"works{where_} catching {c_mm / 1000 * a_w:,.0f} m3 of monsoon runoff a year, "
                         f"{rech / 1000 * a_w:,.0f} m3 of it recharging"
                         + (f", {rejected / 1000 * a_w:,.0f} m3 rejected (aquifer full)" if rejected > 0 else ""))
            if note_:
                print(f"works{where_}{note_}", flush=True)
        label = " + ".join(parts) or "no change"
        t, _, s_, _ = compare(x1, x2 if x2.any() else None, cyc, label, cap=cap)
        print(f"{label}: change of the water level in May, m (negative = water higher):")
        print(t[["step", "water_year", "dtw1", "dtw2"]].round(2).to_string(index=False))
    elif UC == "NOW":
        # nowcast (plan A3): the saved run stepped forward from its last state (start=now) through new water years
        # (years=2025 with NOWCAST=2025 so the inputs hold them); the levels of November and May, against the same
        # seasons of the run's last fitted year. The test of this mode is the later-years test (fitted on 2017-21,
        # scored on 2022-23): stepping through a fitted year only reproduces the fit
        if ARGS.get("start") != "now" or "years" not in ARGS:
            sys.exit("usecase=NOW needs start=now years=<new water years> (and NOWCAST=<last of them>)")
        b = s95.simulate_seq(D, p, cyc)
        x = b[(b.uid == u) & b.season.isin(["K", "Z"])][["water_year", "season", "dtw1", "dtw2"]].copy()
        f_fit = RUN / "data" / "processed" / "jointw_pilots_mws.csv.gz"
        e = pd.read_csv(f_fit, dtype={"uid": str}, usecols=["uid", "year", "season", "dtw1", "dtw2"])
        e = e[(e.uid == u) & (e.year == e.year.max())].set_index("season")
        x["dtw1_last_fitted"] = x.season.map(e.dtw1)
        x["dtw2_last_fitted"] = x.season.map(e.dtw2)
        x["month"] = np.where(x.season == "K", "November " + x.water_year.astype(str),
                              "May " + (x.water_year + 1).astype(str))
        end = pd.Timestamp(D.data_end.get(u)) if hasattr(D, "data_end") and u in D.data_end else None
        x["note"] = np.where((end is not None) & (pd.to_datetime((x.water_year + 1).astype(str) + "-05-15") > end),
                             f"no CoRE data after {end.date() if end is not None else '?'}: not a forecast", "")
        t = x.drop(columns="season")
        if (t.note != "").any():
            print(f"warning: CoRE's inputs for this MWS end {end.date()}; the years after are not covered", flush=True)
        print(f"nowcast: depth to water (m below ground), against the same season of {int(e.year.max())} (last fitted "
              f"year); pumping and ET by cover carried from 2024 where their tables end")
        print(t.round(2).to_string(index=False))
    else:
        sys.exit(f"unknown usecase {UC}")
    lv = locals()
    if p_over is not None:
        return t, lv.get("a_n")
    extra_meta = {}
    nsets = int(ARGS.get("sets", "0"))
    if nsets > 0 and UC in ("U3", "U4", "U5", "U6", "NOW"):
        t, extra_meta = with_sets(D, t, nsets, lv.get("a_n"), hr)
    t.to_csv(P_OUT / f"query_{OUT}.csv", index=False)
    # what fig_query.py needs to draw a community figure from this query alone
    meta = dict(usecase=UC, mws=u, region=str(D.region[i]), tehsil=str(D.tehsil[i]), area_ha=float(D.area[i]),
                hard_rock=bool(hr), run=RUN.name, args={k: v for k, v in ARGS.items() if not k.isupper()},
                label=lv.get("label"), headroom_a=lv.get("a_n"), depth_limit=num("depth_limit", 1.0),
                limit=num("limit", 0.1), **extra_meta)
    (P_OUT / f"query_{OUT}.json").write_text(json.dumps(meta, indent=1, default=str))
    print(f"written data/processed/query_{OUT}.csv; time: setup {t_setup:.1f} s, query {time.time() - T0 - t_setup:.1f} s")


def u3_gap(t, col):
    """U3: the drought sequence minus the normal one, on the rows of each drought case (NaN on the normal rows)"""
    cases = list(dict.fromkeys(t.case))
    gap = np.full(len(t), np.nan)
    for dr, nm in zip(cases[::2], cases[1::2]):
        a, b = (t.case == dr).values, (t.case == nm).values
        gap[a] = t[col].values[a] - t[col].values[b]
    return gap


def with_sets(D, t, nsets, a_best, hr):
    """the query again for nsets of the run's saved parameter sets; percentiles added to the table"""
    import contextlib
    import io
    global DRAW
    f = RUN / "data" / "processed" / "closed_param_draws.npy"
    if not f.exists():
        print(f"sets={nsets}: {f} not found (the run saved no parameter sets); no ranges", flush=True)
        return t, {}
    Z = np.load(f)
    j52, j53 = s95.j52, s95.j53
    nzp, nzl = len(D.zprior), len(D.lab)
    if Z.shape[1] != len(D.z0_all):
        print(f"sets={nsets}: the saved sets have {Z.shape[1]} values, the model {len(D.z0_all)}; no ranges", flush=True)
        return t, {}
    cols = {"U3": ["gap"], "U4": ["dtw1", "dtw2"], "U6": ["dtw1", "dtw2"], "NOW": ["dtw1", "dtw2"],
            "U5": ["extra_decline_m_yr", "extra_may_depth_m"]}[UC]
    gcol = "dtw2" if hr else "dtw1"
    if UC == "U3":
        t = t.reset_index(drop=True)
        t["gap"] = u3_gap(t, gcol)
    stack, heads = {c: [] for c in cols}, []
    t0 = time.time()
    DRAW = True
    try:
        for z in Z[1:1 + nsets]:
            j52.apply_withdrawal(D, z[nzp:nzp + nzl])
            pd_ = j53.params(D, z[:nzp], z[nzp + nzl:])
            with contextlib.redirect_stdout(io.StringIO()):
                td, an = main(p_over=pd_)
            td = td.reset_index(drop=True)
            if UC == "U3":
                td["gap"] = u3_gap(td, gcol)
            if len(td) != len(t):
                continue
            for c in cols:
                stack[c].append(td[c].values.astype(float))
            heads.append(an)
    finally:
        DRAW = False
        j52.apply_withdrawal(D, Z[0][nzp:nzp + nzl])  # back to the fit's split of pumping
    n = len(stack[cols[0]])
    if n == 0:
        return t, {}
    for c in cols:
        a = np.vstack(stack[c])
        for q in (10, 50, 90):
            t[f"{c}_p{q}"] = np.nanpercentile(a, q, axis=0).round(4)
    meta = dict(sets=n)
    hv = [h for h in heads if h is not None]
    if UC == "U5" and hv:
        # only the counts tried exist (5, 10, 20, 40, ...): percentiles take a tried count, never a value between
        meta.update(headroom_a_p10=int(np.percentile(hv, 10, method="lower")),
                    headroom_a_p50=int(np.percentile(hv, 50, method="nearest")),
                    headroom_a_p90=int(np.percentile(hv, 90, method="higher")),
                    headroom_a_share_at_least_best=float(np.mean(np.array(hv) >= (a_best or 0))))
        print(f"number of bores within the limits over {n} parameter sets: 10th-90th percentile "
              f"{meta['headroom_a_p10']}-{meta['headroom_a_p90']}, middle {meta['headroom_a_p50']} (best fit {a_best})")
    print(f"ranges from {n} parameter sets added ({time.time() - t0:.0f} s): " + ", ".join(
        f"{c}_p10/_p50/_p90" for c in cols), flush=True)
    return t, meta


if __name__ == "__main__":
    main()
