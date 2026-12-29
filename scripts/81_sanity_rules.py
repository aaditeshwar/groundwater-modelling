#!/usr/bin/env python
"""Sanity rules for one micro-watershed (MWS): does the model's answer for this place look odd?

WHY (2026-12-27): each use-case card carries a reliability label (ready to discuss / use with care / not ready) that
is set from the model as a whole. That label cannot see that one MWS is a reservoir, has no well for 30 km, sits at
the surface every November, or gives an answer of the wrong sign. The same kind of check that caught errors in the
data and decided which fits to adopt is written here as rules that run on the outputs for any MWS. Each rule that
fires takes points off a score of 100 and adds a note in plain words; each rule names the use-cases it bears on, so
a card gets its own score. Once the page asks for results for any MWS through an API, these rules run on what is
returned, before it is shown.

Three groups of rules:
  S  state and balance of the MWS in the fitted run (from the per-MWS, per-season table of the run)
  E  evidence: wells here, wells nearby, wells in the region, coefficients at their bounds
  Q  the answer itself: wrong sign, not monotone, range wider than the answer, shares that do not add up
     (from the basin maps of the run, and from the query files of one MWS when given)

Score per use-case = 100 - points of the rules that fired and bear on it (not below 0).
  85 or more   keep the card's basin label
  under 85     one step more cautious than the basin label (the pattern still reads; the numbers less)
A rule of kind "fail" (an impossible answer) sets "do not show numbers" for its use-cases; nothing else does
(2026-12-27, relaxed: a low score alone no longer withholds a card, because a picture can carry the right
intuition where its numbers are off; only an answer that cannot be right is withheld).

Usage: python scripts/81_sanity_rules.py <run processed dir> [mws=<uid>] [query=<name>] [dir=data/processed]
         [regions=data/interim/mws_regions_pilots.csv] [centres=data/processed/region_kru.csv] [out=<csv>]
  <run processed dir>  e.g. gw-var/E20f2/data/processed (jointw_pilots_mws.csv.gz, jointw_params.csv,
                       jointw_predictions_spatial.csv.gz, map_*.csv where made)
  mws=<uid>            also print and write the notes for this MWS (sanity_<run>_<uid>.json)
  query=<name>         with mws: read the 96_query files query_<name>_u4_*.csv, _u5.csv, _u6_*.csv of that MWS in dir
Outputs: <dir>/sanity_<run>.csv   one row per MWS: score (all rules), a score per use-case, the rules that fired
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RUN = Path(sys.argv[1])
ARGS = dict(a.split("=", 1) for a in sys.argv[2:] if "=" in a)
DIR = Path(ARGS.get("dir", ROOT / "data" / "processed"))
RUNNAME = RUN.parents[1].name if RUN.name == "processed" else RUN.name

UC = ["U1", "U1.1", "U1.2", "U2", "U3", "U4", "U5", "U6", "U6.1"]
ALL = UC
# thresholds, in one place
T = dict(surface_m=0.05, surface_share=0.5, nov_deeper_m=2.0, nov_deeper_years=2, spill_share=0.5,
         seep_cap_mm=0.5 * 365, seep_share=0.9, drift_mm=100.0, trend2_m_yr=1.0, d1_max=25.0, d2_max=80.0,
         head_above_m=2.0, switch_m=0.3, switch_seasons=2, rech_one_year=0.5, rech_dry=0.05, rech_dry_years=3, pump_mm=300.0, pump_ratio=2.0, far_km=15.0,
         thin_changes=50, sd2_bound=0.076, a_bound=1.95, misfit_ratio=2.0, misfit_min=4, wrong_sign_m=0.05,
         wide_ratio=2.0, share_sum=0.05, rejected=0.8)
POINTS = dict(fail=40, warn=15, note=5)

# id: (kind, use-cases, what it means for a reader)
RULES = {
    "S1_surface_november": ("warn", ["U1", "U1.2", "U2", "U6.1"],
                            "In the calculation the water table of open wells stands at the ground surface in most Novembers. Measured November levels in the basin are about 3 m. Depths in wet years, the water added by the monsoon and the share of recharge that 'cannot enter' are not reliable here."),
    "S2_november_deeper_than_may": ("warn", ["U1", "U2"],
                                    "In two or more years the calculation has open wells deeper in November than in the following May by over 2 m, the reverse of what wells show."),
    "S3_spill_share": ("warn", ["U2", "U6", "U6.1"],
                       "Over half of the water reaching the ground here is turned away because the ground is counted as full. The answers on recharge works depend on that."),
    "S4_water_body_unit": ("warn", ALL,
                           "Much of this micro-watershed is a reservoir, tank or river. The calculation treats it like land with a pond; treat every number here with extra care."),
    "S5_neighbours": ("warn", ["U1.1", "U4", "U5", "U6"],
                      "More water moves through the ground from or to neighbouring micro-watersheds than rain adds here. What happens next door matters as much as what happens here."),
    "S6_storage_drift": ("warn", ["U1", "U3", "U4", "U5"],
                         "In the calculation the ground here gains or loses a lot of water year after year (over 100 mm a year, or borewells moving by over a metre a year). Long-run answers build on that drift."),
    "S7_level_range": ("warn", ["U1", "U1.2", "U3"],
                       "The calculated depths are outside the usual range (open wells over 25 m, borewells over 80 m, or the deep water standing well above the shallow water in most years)."),
    "S8_near_switch": ("note", ["U4", "U5", "U6"],
                       "The open-well level here sits close to the depth at which seepage from the stream is switched on or off in the calculation. A small change can flip it, so open-well answers to a change can jump."),
    "S9_pumping": ("warn", ["U1.1", "U2", "U5"],
                   "Pumping assigned to this micro-watershed is very large (over 300 mm a year, or over twice what enters the ground). Pumping is shared out from block totals and may be wrong for this place."),
    "S10_leakage_up": ("note", ["U1.1", "U4", "U5"],
                       "On average the deep rock feeds the shallow zone here, the reverse of most places."),
    "S11_recharge_all_or_nothing": ("note", ["U1", "U1.2", "U2"],
                                    "In the calculation, rain recharge here comes in one or two years and is close to nothing in three or more of the eight. Year-to-year levels then follow the calculation's timing more than the rain."),
    "E1_no_well_here": ("note", ALL, "No observation well in this micro-watershed was used. The result rests on wells elsewhere in the same rock and rainfall class."),
    "E1_no_well_near": ("warn", ALL, "The nearest observation well used is over 15 km away."),
    "E2_thin_region": ("warn", ALL, "Few well readings (under 50) exist for this rock and rainfall class in the basin."),
    "E2_region_without_wells": ("warn", ALL, "No well readings exist for this rock and rainfall class in the basin. Its coefficients are borrowed from other classes."),
    "E3_at_bound": ("note", ["U1", "U3", "U4", "U5", "U6.1"],
                    "A coefficient of this rock and rainfall class sits at the limit we allowed (deep storage or the recharge factor). The data could not pin it down."),
    "E4_well_misfit_here": ("warn", ["U1", "U1.2", "U2", "U3"],
                            "At the wells in this micro-watershed the calculation, made without them, is off by over twice the usual error."),
    "Q1_wrong_sign_U4": ("fail", ["U4"],
                         "The calculation shows wells shallower with the factory's draw than without it in some years. That cannot be right; do not use the number."),
    "Q1_wrong_sign_U6": ("fail", ["U6"],
                         "The calculation shows wells shallower with the thirstier crop than without it, or deeper with recharge works, in some years. That cannot be right; do not use the number."),
    "Q1_not_monotone": ("fail", ["U5"], "More borewells give a smaller fall than fewer borewells. That cannot be right."),
    "Q2_wide_range": ("warn", ["U3", "U4", "U5", "U6"], "Equally good model settings give answers that differ by more than twice the answer itself."),
    "Q3_shares": ("fail", ["U6.1"], "The shares of added recharge (stays, drains, cannot enter) do not add up."),
    "Q3_ground_full": ("note", ["U6", "U6.1"], "The calculation turns away over 80% of added recharge because the ground is counted as full. See the note on November levels."),
    "Q4_drought_shallower": ("fail", ["U3"], "The calculation shows wells shallower after droughts than after normal years."),
    "Q5_headroom_edge": ("note", ["U5"], "The number of borewells is at the lowest or highest value tested; the true answer may lie outside."),
}


def load():
    J = pd.read_csv(RUN / "jointw_pilots_mws.csv.gz", dtype={"uid": str})
    P = pd.read_csv(RUN / "jointw_params.csv").set_index("region")
    # the regions the run was fitted with (REGIONS_FILE in its switches.json) unless regions= is given (30 Dec 2026)
    try:
        _rf = json.loads((RUN.parents[1] / "switches.json").read_text()).get("REGIONS_FILE") or "mws_regions_pilots.csv"
    except Exception:  # noqa: BLE001
        _rf = "mws_regions_pilots.csv"
    rg = pd.read_csv(Path(ARGS.get("regions", ROOT / "data" / "interim" / _rf)),
                     dtype={"uid": str}).drop_duplicates("uid").set_index("uid").region
    f = RUN / "jointw_predictions_spatial.csv.gz"
    S = pd.read_csv(f, dtype={"uid": str}) if f.exists() else pd.DataFrame(columns=["uid", "ddtw", "pred", "well"])
    maps = {}
    for m in ("depth", "drought", "headroom", "retain"):
        f = RUN / f"map_{m}.csv"
        if f.exists():
            maps[m] = pd.read_csv(f, dtype={"uid": str}).drop_duplicates("uid").set_index("uid")
    cf = Path(ARGS.get("centres", DIR / "region_kru.csv"))
    C = pd.read_csv(cf, dtype={"uid": str}).drop_duplicates("uid").set_index("uid")[["lon", "lat"]] if cf.exists() else None
    return J, P, rg, S, maps, C


def state_rules(J, P, rg):
    """S rules for every MWS: a dict rule -> boolean Series indexed by uid"""
    J = J.sort_values(["uid", "year", "season"])
    yr = J.groupby(["uid", "year"])[["recharge", "other_recharge", "channel", "return", "seepage", "lateral", "W1",
                                     "W2", "discharge", "leakage", "spill", "dS1", "dS2"]].sum()
    m = yr.groupby("uid").mean()
    nov = J[J.season == "K"].set_index(["uid", "year"]).dtw1.unstack()
    may = J[J.season == "Z"].set_index(["uid", "year"])
    may1, may2 = may.dtw1.unstack(), may.dtw2.unstack()
    out = {}
    out["S1_surface_november"] = (nov <= T["surface_m"]).mean(axis=1) >= T["surface_share"]
    out["S2_november_deeper_than_may"] = ((nov - may1) > T["nov_deeper_m"]).sum(axis=1) >= T["nov_deeper_years"]
    inflow = m.recharge + m.other_recharge + m.channel + m.seepage + m["return"] + m.lateral.clip(lower=0)
    out["S3_spill_share"] = m.spill > T["spill_share"] * inflow.clip(lower=1e-6)
    out["S4_water_body_unit"] = m.seepage >= T["seep_share"] * T["seep_cap_mm"]
    out["S5_neighbours"] = m.lateral.abs() > m.recharge
    years = np.array(may2.columns, dtype=float)
    slope2 = may2.apply(lambda r: np.polyfit(years, r.values, 1)[0] if r.notna().all() else np.nan, axis=1)
    out["S6_storage_drift"] = ((m.dS1 + m.dS2).abs() > T["drift_mm"]) | (slope2.abs() > T["trend2_m_yr"])
    hr = ~rg.reindex(m.index).fillna("").str.startswith("alluvium")
    out["S7_level_range"] = (may1.max(axis=1) > T["d1_max"]) | (may2.max(axis=1) > T["d2_max"]) | \
        (hr & (((may1 - may2) > T["head_above_m"]).mean(axis=1) >= 0.5))
    d0 = rg.reindex(J.uid).map(P.d0).values
    start = J.groupby("uid").dtw1.shift(1)  # level at the start of the season = end of the one before
    near = ((start - d0).abs() < T["switch_m"]).groupby(J.uid.values).sum()
    out["S8_near_switch"] = near.reindex(m.index).fillna(0) >= T["switch_seasons"]
    sw = RUN.parents[1] / "switches.json"
    if sw.exists() and float(json.loads(sw.read_text()).get("CHANNEL_RAMP", 0) or 0) > 0:
        # the run phases channel seepage in below the threshold (CHANNEL_RAMP): there is no on/off rule to sit near
        out["S8_near_switch"] = pd.Series(False, index=m.index)
    pump = m.W1 + m.W2
    out["S9_pumping"] = (pump > T["pump_mm"]) | (pump > T["pump_ratio"] * (m.recharge + m.other_recharge + m.seepage + m.channel))
    out["S10_leakage_up"] = m.leakage < 0
    ry = yr.recharge.unstack()
    out["S11_recharge_all_or_nothing"] = (ry.max(axis=1) > T["rech_one_year"] * ry.sum(axis=1).clip(lower=1e-9)) | \
        (ry.lt(T["rech_dry"] * ry.mean(axis=1), axis=0).sum(axis=1) >= T["rech_dry_years"])
    return out, m.index


def evidence_rules(uids, P, rg, S, C):
    out = {}
    wells = set(S.uid.unique())
    has = pd.Series([u in wells for u in uids], index=uids)
    out["E1_no_well_here"] = ~has
    far = pd.Series(False, index=uids)
    if C is not None and len(wells):
        c = C.reindex(uids)
        w = C.reindex(sorted(wells)).dropna()
        lat0 = np.radians(c.lat.mean())
        x, y = c.lon.values * 111.32 * np.cos(lat0), c.lat.values * 110.57
        wx, wy = w.lon.values * 111.32 * np.cos(lat0), w.lat.values * 110.57
        d = np.full(len(uids), np.nan)
        for i in range(0, len(uids), 500):
            d[i:i + 500] = np.sqrt((x[i:i + 500, None] - wx[None]) ** 2 + (y[i:i + 500, None] - wy[None]) ** 2).min(axis=1)
        far = pd.Series(d > T["far_km"], index=uids)
        out["_nearest_well_km"] = pd.Series(d, index=uids)
    out["E1_no_well_near"] = far
    r = rg.reindex(uids)
    nch = r.map(P.n_changes)
    out["E2_region_without_wells"] = nch.fillna(0) == 0
    out["E2_thin_region"] = (nch.fillna(0) > 0) & (nch < T["thin_changes"])
    hr = ~r.fillna("").str.startswith("alluvium")
    out["E3_at_bound"] = hr & ((r.map(P.sd2) >= T["sd2_bound"]) | (r.map(P.a) >= T["a_bound"]))
    mis = pd.Series(False, index=uids)
    if len(S):
        S = S.dropna(subset=["ddtw", "pred"])
        basin = np.sqrt(((S.pred - S.ddtw) ** 2).mean())
        g = S.groupby("uid").apply(lambda x: pd.Series(dict(n=len(x), rmse=np.sqrt(((x.pred - x.ddtw) ** 2).mean()))))
        bad = g[(g.n >= T["misfit_min"]) & (g.rmse > T["misfit_ratio"] * basin)].index
        mis.loc[mis.index.isin(bad)] = True
    out["E4_well_misfit_here"] = mis
    return out


def map_rules(uids, maps):
    out = {}
    if "retain" in maps:
        r = maps["retain"].reindex(uids)
        tot = r.share_retained + r.share_to_stream + r.share_rejected
        out["Q3_shares"] = ((tot - 1).abs() > T["share_sum"]).fillna(False)
        out["Q3_ground_full"] = (r.share_rejected > T["rejected"]).fillna(False)
    if "drought" in maps:
        d = maps["drought"].reindex(uids)
        out["Q4_drought_shallower"] = ((d.extra_drop_shallow_m < -T["wrong_sign_m"]) | (d.extra_drop_deep_m < -T["wrong_sign_m"])).fillna(False)
    if "headroom" in maps:
        h = maps["headroom"].reindex(uids)
        out["Q5_headroom_edge"] = ((h.headroom_bores <= 5) | (h.headroom_bores >= 640)).fillna(False)
        cols = [c for c in h.columns if c.startswith("extra_may_depth_")]
        cols = sorted(cols, key=lambda c: int(c.rsplit("_", 1)[1]))
        v = h[cols].values
        out["Q1_not_monotone"] = pd.Series((np.diff(v, axis=1) < -T["wrong_sign_m"]).any(axis=1), index=uids)
    return out


def query_rules(mws, name):
    """Q rules from the 96_query files of one MWS; returns {rule: detail text}"""
    fired = {}
    def rd(n):
        f = DIR / f"query_{name}_{n}.csv"
        return pd.read_csv(f) if f.exists() else None
    draws = ["u4_dairy", "u4_sugar_mill", "u4_textile_unit", "u4_tannery", "u4_data_centre", "u4_bottling_kaladera", "u6_cane"]
    for n in draws + ["u6_works"]:
        t = rd(n)
        if t is None:
            continue
        sgn = -1 if n == "u6_works" else 1
        for col, lab in (("dtw1", "open wells"), ("dtw2", "borewells")):
            bad = t[sgn * t[col] < -T["wrong_sign_m"]]
            if len(bad):
                fired.setdefault("Q1_wrong_sign_" + ("U4" if n.startswith("u4") else "U6"), []).append(f"{n}, {lab}: {len(bad)} of {len(t)} years, largest {abs(bad[col]).max():.2f} m")
        last = t.iloc[-1]
        if "dtw2_p90" in t and abs(last.dtw2_p50) > 0.05 and (last.dtw2_p90 - last.dtw2_p10) > T["wide_ratio"] * abs(last.dtw2_p50):
            fired.setdefault("Q2_wide_range", []).append(f"{n}, borewells: {last.dtw2_p10:.2f} to {last.dtw2_p90:.2f} m around {last.dtw2_p50:.2f}")
        if "dtw1_p90" in t and abs(last.dtw1_p50) > 0.05 and (last.dtw1_p90 - last.dtw1_p10) > T["wide_ratio"] * abs(last.dtw1_p50):
            fired.setdefault("Q2_wide_range", []).append(f"{n}, open wells: {last.dtw1_p10:.2f} to {last.dtw1_p90:.2f} m around {last.dtw1_p50:.2f}")
    t = rd("u5")
    if t is not None and "extra_may_depth_m_p50" in t:
        v = t.sort_values("bores").extra_may_depth_m_p50.values
        if (np.diff(v) < -T["wrong_sign_m"]).any():
            fired.setdefault("Q1_not_monotone", []).append("U5 query")
    return fired


def score(fired_ids):
    per = {u: 100 for u in UC}
    stop = {u: False for u in UC}
    tot = 100
    for r in fired_ids:
        kind, ucs, _ = RULES[r]
        tot -= POINTS[kind]
        for u in ucs:
            per[u] -= POINTS[kind]
            stop[u] = stop[u] or kind == "fail"
    per = {u: max(v, 0) for u, v in per.items()}
    grade = {u: ("do not show numbers" if stop[u] else "one step more cautious" if per[u] < 85 else "keep the basin label") for u in UC}
    return max(tot, 0), per, grade


def main():
    J, P, rg, S, maps, C = load()
    st, uids = state_rules(J, P, rg)
    ev = evidence_rules(uids, P, rg, S, C)
    mp = map_rules(uids, maps)
    flags = pd.DataFrame({k: v.reindex(uids).fillna(False).astype(bool) for k, v in {**st, **ev, **mp}.items() if not k.startswith("_")})
    rows = []
    for u, r in flags.iterrows():
        f = [k for k in flags.columns if r[k]]
        tot, per, grade = score(f)
        rows.append(dict(uid=u, region=rg.get(u, ""), score=tot, **{f"score_{k}": v for k, v in per.items()},
                         worst=min(per.values()), rules="|".join(f)))
    out = pd.DataFrame(rows)
    if "_nearest_well_km" in ev:
        out["nearest_well_km"] = ev["_nearest_well_km"].reindex(out.uid).round(1).values
    of = Path(ARGS.get("out", DIR / f"sanity_{RUNNAME}.csv"))
    out.to_csv(of, index=False)
    n = len(out)
    print(f"{RUNNAME}: {n} MWS; rules that fire (MWS, %):")
    for k in flags.columns:
        print(f"  {k:30s} {RULES[k][0]:5s} {int(flags[k].sum()):5d} {100 * flags[k].mean():5.1f}")
    print("score (all rules): median", out.score.median(), "| 85+:", int((out.score >= 85).sum()), "| 60-84:",
          int(((out.score >= 60) & (out.score < 85)).sum()), "| under 60:", int((out.score < 60).sum()))
    for u in UC:
        c = out[f"score_{u}"]
        fails = [k for k in flags.columns if RULES[k][0] == "fail" and u in RULES[k][1]]
        stop = flags[fails].any(axis=1).values if fails else np.zeros(n, bool)
        print(f"  {u:5s} keep label {int(((c >= 85) & ~stop).sum()):5d} | one step more cautious {int(((c < 85) & ~stop).sum()):5d} | do not show numbers {int(stop.sum()):5d}")
    print("wrote", of)
    mws = ARGS.get("mws")
    if mws:
        f = [k for k in flags.columns if flags.loc[mws, k]]
        det = {}
        if ARGS.get("query"):
            det = query_rules(mws, ARGS["query"])
            f += [k for k in det if k not in f]
        tot, per, grade = score(f)
        rep = dict(mws=mws, run=RUNNAME, region=rg.get(mws, ""), score=tot, per_use_case={u: dict(score=per[u], verdict=grade[u]) for u in UC},
                   notes=[dict(rule=k, kind=RULES[k][0], use_cases=RULES[k][1], note=RULES[k][2], detail=det.get(k, [])) for k in f])
        jf = DIR / f"sanity_{RUNNAME}_{mws}.json"
        jf.write_text(json.dumps(rep, indent=1))
        print(f"\nMWS {mws} ({rep['region']}): score {tot}")
        for u in UC:
            print(f"  {u:5s} {per[u]:3d}  {grade[u]}")
        for x in rep["notes"]:
            print(f"  [{x['kind']}] {x['rule']} ({', '.join(x['use_cases']) if len(x['use_cases']) < len(UC) else 'all cards'}): {x['note']}" + ("".join("\n      - " + d for d in x["detail"])))
        print("wrote", jf)


if __name__ == "__main__":
    main()
