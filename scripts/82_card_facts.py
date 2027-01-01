#!/usr/bin/env python
"""Facts, phrases, labels and map checks for the community cards of one micro-watershed (MWS), as one JSON.

WHY (2026-12-27): the page of use-case cards had its numbers, its wording ("about half", "a few centimetres",
"about 40, possibly 20") and its reliability labels typed by hand after each run. When the page asks an API for the
results of any MWS, nothing can be typed by hand. So everything on a card that depends on a number is produced here
by written rules, from the same files the figures are drawn from:
  facts     the numbers a card quotes (area, depths, falls, shares, counts)
  phrases   the words that stand for a number, chosen by fixed thresholds (PHRASES below)
  labels    the reliability label of each card: a basin label from three questions about the kind of answer
            (LABEL RULES below), lowered for this MWS by the sanity rules (81_sanity_rules.py)
  maps      checks on each basin map as a whole (MAP RULES below), with a label for the map
The page holds only templates: text with {keys}. It fills them from this JSON.

LABEL RULES (basin label of a card). Start at "Ready to discuss" and go one step down for each yes:
  L1  the card states an absolute level, volume or count (not a share, a ranking or a difference from a control run)
  L2  the answer rests on a coefficient the data do not pin down (the drained storage of the deep store)
  L3  the sanity rules lower the card in half or more of the MWS of the basin, or find an impossible answer in
      10% or more of them
Steps: Ready to discuss -> Use with care -> Read the pattern, not the numbers. A card whose answer is a comparison
of scenarios and is below "Ready to discuss" is worded "For comparison only".
For one MWS the label goes one further step down if the sanity verdict is "one step more cautious", and to
"Not shown for this place" only if a rule found an answer that cannot be right.
(2026-12-27, relaxed at the user's request: the lowest step was "Not ready", and it was reached by many cards.
A picture whose numbers are uncertain can still carry the right intuition: which year, place or option is better
or worse. So the lowest step now says how to read the card; only impossible answers are withheld.)

MAP RULES (a basin map as a whole):
  M1  impossible values (wrong sign, shares that do not add up) in over 2% of the MWS         -> one step down,
      those MWS hatched; in over 10% of the MWS -> the map is not shown
  M2  the card lowered by the sanity rules in half or more of the MWS                          -> one step down
  M3  over 60% of the MWS in one class of the map, or at the lowest or highest value tested    -> one step down
      (the map does not tell places apart)
  M4  over 80% of the variation between MWS is between regions (rock and rainfall class)       -> note: the map
      shows the regional coefficients more than the place
  M5  over 10% of the MWS with no observation well within 15 km or in a region without wells   -> note
  M6  classes differ between the default fit and the second fit in over 30% of the MWS         -> one step down
      (needs the map of the second fit; reported as not computed when that is missing)
MWS whose numbers are withheld are to be drawn hatched on the map.

Usage: python scripts/82_card_facts.py <run processed dir> mws=<uid> query=<name> [dir=data/processed]
         [later_rmse=<m>] [alt=<processed dir of the second fit>] [bore=<card_facts json of the borewell fit>] [family=<card_facts json,...>] [family_tol=0.20] [family_maps=<processed dir,...>] [out=<json>]
  needs in dir: query_<name>_*.csv/json (96), query_<name>_nr_*.csv, query_<name>_dq_*.csv, sanity_<RUN>.csv and
  sanity_<RUN>_<uid>.json (81); in the run dir: map_*.csv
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
MWS, Q = ARGS["mws"], ARGS["query"]
RUNNAME = RUN.parents[1].name if RUN.name == "processed" else RUN.name

LEVELS = ["Ready to discuss", "Use with care", "Read the pattern, not the numbers"]
FAMILY_MAP_SAME = 0.75  # M7
# card: (L1 absolute quantity, L2 rests on the deep storage coefficient, compares scenarios, sanity column)
CARDS = {"U1": (True, False, False, "U1"), "U1.1": (True, False, False, "U1.1"), "U2": (True, False, False, "U2"),
         "U1.2": (True, False, False, "U1.2"), "U3": (False, True, False, "U3"), "U3.1": (False, True, False, "U3"),
         "U4": (False, True, True, "U4"), "U5": (True, True, False, "U5"), "U5.1": (True, True, False, "U5"),
         "U6": (False, True, True, "U6"), "U6.1": (False, False, False, "U6.1"), "U6.1map": (False, False, False, "U6.1")}
WITHHELD_SHARE = 0.10
LOWERED_SHARE = 0.50
MAP_T = dict(impossible=0.02, impossible_stop=0.10, withheld=0.50, one_class=0.60, between=0.80, thin=0.10, unstable=0.30)


# ---- PHRASES: words for numbers, by fixed thresholds -------------------------------------------------------------
def length(m):
    """a change of level in words; m in metres (sign dropped)"""
    c = abs(m) * 100
    if c < 0.5:
        return "not measurably"
    if c < 1:
        return "by under one centimetre"
    if c < 3:
        return "by a centimetre or two"
    if c < 8:
        return "by a few centimetres"
    if c < 15:
        return "by about a hand's width"
    if c < 75:
        return f"by about {round(c / 10) * 10:.0f} centimetres"
    h = round(abs(m) * 2) / 2
    words = {1.0: "about a metre", 1.5: "about a metre and a half", 2.0: "about two metres", 2.5: "about two and a half metres",
             3.0: "about three metres"}
    return "by " + words.get(h, f"about {h:g} metres")


def share(x):
    """a share between 0 and 1 in words"""
    if x < 0.15:
        return "little"
    if x < 0.30:
        return "about a quarter"
    if x < 0.40:
        return "about a third"
    if x < 0.60:
        return "about half"
    if x < 0.72:
        return "about two-thirds"
    return "most"


def offset(rise, fall):
    """do recharge works make up for a draw? rise, fall in metres (both positive)"""
    r = rise / fall if fall > 0 else np.inf
    return ("do not make up for" if r < 0.25 else "make up for part of" if r < 0.75 else "about make up for")


def same_in_drought(v):
    """v: what a change adds after 0, 1, 2, 3 drought years"""
    v = np.asarray(v, float)
    if (v < -0.05).any() != (v > 0.05).any() and abs(v).max() > 0.05 and (np.sign(v[abs(v) > 0.05]) != np.sign(v[np.argmax(abs(v))])).any():
        return "unsteady"
    spread = (v.max() - v.min()) / max(abs(v).max(), 1e-9)
    if (v < -0.05).any() and (v > 0.05).any():
        return "unsteady"
    return "the same" if spread < 0.15 else ("more" if abs(v[-1]) > abs(v[0]) else "less")


THING = {"tex": "A factory", "bore": "New borewells", "cane": "The thirstier crop", "works": "The works"}


def drought_sentence(key, bore, open_, one=False):
    """the sentence on a change together with droughts, from the two words of same_in_drought; one=True where the
    MWS has one store, so there is one water level and one finding, not one for each kind of well"""
    t = THING[key]
    verb = "raise" if key == "works" else "lower"
    v = verb if t.endswith("s") else verb + "s"
    if one:
        return "With droughts (third picture): " + {
            "the same": f"{t} {v} the water level by the same amount in drought years as in normal ones.",
            "more": f"{t} {v} the water level more in drought years than in normal ones.",
            "less": f"{t} {v} the water level less in drought years than in normal ones.",
            "unsteady": "The calculation gives no steady answer here."}[open_]
    b = {"the same": f"{t} {v} the borewell level by the same amount in drought years as in normal ones.",
         "more": f"{t} {v} the borewell level more in drought years than in normal ones.",
         "less": f"{t} {v} the borewell level less in drought years than in normal ones.",
         "unsteady": "For borewells the calculation gives no steady answer here."}[bore]
    o = {"the same": " Open wells respond in the same way.",
         "more": " For open wells the effect is larger in drought years.",
         "less": " For open wells the effect is smaller in drought years.",
         "unsteady": " For open wells the picture is not steady: in some years the calculation even shows the opposite of what is expected. That is a weakness of the calculation, not an effect of the change."}[open_]
    return "With droughts (third picture): " + b + o


def rd(n):
    f = DIR / f"query_{Q}_{n}.csv"
    return pd.read_csv(f) if f.exists() else None


def facts():
    F, P = {}, {}
    j = json.loads((DIR / f"query_{Q}_u1.json").read_text())
    F["mws"], F["tehsil"], F["region"], F["run"] = MWS, j.get("tehsil"), j.get("region"), RUNNAME
    F["area_ha"] = round(j["area_ha"])
    # rock run with one store (SINGLE_STORE): open wells and borewells read one water table in this MWS, so the
    # borewell answers below repeat the open-well ones; the page must say so instead of showing two findings
    try:
        _sw = json.loads(((RUN.parents[1] if RUN.name == "processed" else RUN) / "switches.json").read_text())
        _ss = [x for x in str(_sw.get("SINGLE_STORE") or "").split(",") if x]
    except Exception:  # noqa: BLE001
        _ss = []
    F["one_store"] = bool(_ss) and str(F.get("region") or "").split("|")[0] in _ss
    if F["one_store"]:
        P["one_store"] = ("In this kind of rock the model keeps one body of groundwater, so open wells and borewells "
                          "are given the same water level and the same answers.")
    P["area"] = f"about {round(j['area_ha'], -2):,.0f} hectares"
    if ARGS.get("later_rmse"):
        F["later_rmse_m"] = float(ARGS["later_rmse"])
        P["later_error"] = f"about {round(F['later_rmse_m']):.0f} metres"
    # U1
    t = rd("u1")
    if t is not None:
        nov, may = t[t.month.str.startswith("November")], t[t.month.str.startswith("May")]
        F["u1"] = dict(nov_open_min=round(nov.dtw1.min(), 1), nov_open_max=round(nov.dtw1.max(), 1),
                       may_open_min=round(may.dtw1.min(), 1), may_open_max=round(may.dtw1.max(), 1),
                       may_bore_min=round(may.dtw2.min(), 1), may_bore_max=round(may.dtw2.max(), 1),
                       novembers_at_surface=int((nov.dtw1 <= 0.05).sum()), years=len(nov))
    # U2
    t = rd("u2")
    if t is not None:
        F["u2"] = dict(years_without_gain=[int(y) for y in t[t.gain_m3 <= 0].water_year],
                       best_gain_m3=round(t.gain_m3.max(), -4), best_year=int(t.loc[t.gain_m3.idxmax(), "water_year"]))
        n0 = len(F["u2"]["years_without_gain"])
        P["u2_no_gain"] = ("In every year the monsoon added water" if n0 == 0 else
                           f"In {n0} of {len(t)} years ({', '.join(str(y) for y in F['u2']['years_without_gain'])}) the ground gained nothing over the monsoon")
    # U3
    t = rd("u3")
    if t is not None and "gap_p50" in t:
        g = t[t.gap.notna() & (t.gap != 0)].groupby("case").gap_p50.max()
        F["u3"] = {k: round(v, 2) for k, v in g.items()}
        js = json.loads((DIR / f"query_{Q}_u3.json").read_text())
        k3 = [k for k in F["u3"] if k.startswith("droughts") and k.count(",") == 2]
        F["u3_drought_year"] = int(k3[0].split()[1].split(",")[0]) if k3 else 2023
        if k3:
            F["u3"]["three_droughts"] = F["u3"][k3[0]]
    # U4
    inds = ["dairy", "sugar_mill", "textile_unit", "tannery", "data_centre", "bottling_kaladera"]
    u4 = {}
    for i in inds:
        t = rd(f"u4_{i}")
        if t is None:
            continue
        last = t.iloc[-1]
        src = rd(f"u4_{i}_sources")
        st = None
        if src is not None:
            x = src.iloc[0]
            st = float(x.discharge / (x.dS1 + x.dS2 + x.discharge))
        u4[i] = dict(bore_m=round(last.dtw2_p50, 2), bore_p10=round(last.dtw2_p10, 2), bore_p90=round(last.dtw2_p90, 2),
                     open_m=round(last.dtw1_p50, 2), years=int(last.step) + 1, stream_share=None if st is None else round(st, 2),
                     open_wrong_sign_years=int((t.dtw1 < -0.05).sum()))
    if u4:
        F["u4"] = u4
        if "textile_unit" in u4 and u4["textile_unit"]["stream_share"] is not None:
            P["u4_stream_share"] = share(u4["textile_unit"]["stream_share"])
        big = np.mean([u4[k]["bore_m"] for k in ("textile_unit", "data_centre") if k in u4])
        small = np.mean([u4[k]["bore_m"] for k in ("dairy", "tannery") if k in u4])
        F["u4_big_over_small"] = round(big / small, 1) if small > 0 else None
        P["u4_ratio"] = ("several times as much as" if big / small >= 2.5 else "about twice as much as" if big / small >= 1.6 else "somewhat more than") if small > 0 else ""
    # reach (rings) for U4 textile, U5, U6
    for key, nm in (("u4tex", "u4"), ("u5", "u5"), ("u6cane", "u6cane"), ("u6works", "u6works")):
        n = rd(f"nr_{key}_near")
        if n is None:
            continue
        n = n[n.ring.notna()]
        g = n.groupby("ring")[["dtw1_may", "dtw2_may"]].mean()
        r1 = max(abs(g.loc[1.0]).max(), 0) if 1.0 in g.index else 0.0
        r2 = max(abs(g.loc[2.0]).max(), 0) if 2.0 in g.index else 0.0
        dl = rd(f"nr_{key}dl_near")
        if dl is not None:
            gd = dl[dl.ring.notna()].groupby("ring")[["dtw1_may", "dtw2_may"]].mean()
            r1 = max(r1, abs(gd.loc[1.0]).max() if 1.0 in gd.index else 0)
            r2 = max(r2, abs(gd.loc[2.0]).max() if 2.0 in gd.index else 0)
        dn = rd(f"nr_{key}_downstream")
        F[f"reach_{nm}"] = dict(ring1_m=round(float(r1), 4), ring2_m=round(float(r2), 4),
                                stream_next_m3=None if dn is None else round(float(dn.sort_values("k").inflow_change_m3_yr.iloc[0])))
        P[f"reach_{nm}_ring1"], P[f"reach_{nm}_ring2"] = length(r1), length(r2)
    # U5
    f5 = DIR / f"query_{Q}_u5.json"
    if f5.exists():
        j5 = json.loads(f5.read_text())
        t = rd("u5")
        F["u5"] = dict(headroom=j5.get("headroom_a"), headroom_p10=j5.get("headroom_a_p10"), headroom_p90=j5.get("headroom_a_p90"),
                       tested=[int(b) for b in t.bores] if t is not None else None, limit_m=j5.get("depth_limit"))
        h, lo = F["u5"]["headroom"], F["u5"]["headroom_p10"]
        P["u5_answer"] = f"about {h}" + (f", possibly {lo}" if lo is not None and lo != h else "")
        if t is not None:
            P["u5_tested"] = ", ".join(str(int(b)) for b in t.bores[:5])
    # U6
    w, c = rd("u6_works"), rd("u6_cane")
    if w is not None and c is not None:
        rise = max(-w.dtw1_p50.min(), -w.dtw2_p50.min(), 0)
        fall = c.iloc[-1].dtw2_p50
        F["u6"] = dict(works_rise_m=round(float(rise), 3), cane_bore_fall_m=round(float(fall), 2))
        P["u6_works"], P["u6_cane"], P["u6_offset"] = length(rise), length(fall), offset(rise, fall)
    # droughts with a change
    alone = None
    try:
        alone = [0.0]
        for n in (1, 2, 3):
            t = pd.read_csv(DIR / f"query_{Q}_dq_u3_{n}.csv")
            t = t[t.step == 6]
            d, r = t[t.case.str.startswith("droughts")].iloc[0], t[t.case.str.startswith("normal")].iloc[0]
            alone.append(float(d.dtw2 - r.dtw2))
        F["drought_alone_bore_m"] = [round(x, 2) for x in alone]
    except FileNotFoundError:
        pass
    for key in ("tex", "bore", "cane", "works"):
        try:
            add = [pd.read_csv(DIR / f"query_{Q}_dq_{key}_{n}.csv").set_index("step").loc[6] for n in range(4)]
        except FileNotFoundError:
            continue
        b, o = [float(a.dtw2) for a in add], [float(a.dtw1) for a in add]
        F[f"drought_{key}"] = dict(bore_m=[round(x, 2) for x in b], open_m=[round(x, 2) for x in o])
        P[f"drought_{key}_bore"], P[f"drought_{key}_open"] = same_in_drought(b), same_in_drought(o)
        P[f"drought_{key}_sentence"] = drought_sentence(key, P[f"drought_{key}_bore"], P[f"drought_{key}_open"], F.get("one_store", False))
        if key == "works":
            P["drought_works_rise"] = length(max(-min(o), -min(b), 0))
    # U6.1
    return F, P


def basin(F):
    """labels of the cards and checks of the maps"""
    out = {}
    sf = DIR / f"sanity_{RUNNAME}.csv"
    S = pd.read_csv(sf, dtype={"uid": str}) if sf.exists() else None
    one = DIR / f"sanity_{RUNNAME}_{MWS}.json"
    V = json.loads(one.read_text())["per_use_case"] if one.exists() else {}
    notes = json.loads(one.read_text())["notes"] if one.exists() else []
    withheld, lowered = {}, {}
    if S is not None:
        fails = {"U3": ["Q4_drought_shallower"], "U5": ["Q1_not_monotone"], "U6.1": ["Q3_shares"]}
        for u in ["U1", "U1.1", "U1.2", "U2", "U3", "U4", "U5", "U6", "U6.1"]:
            stop = S.rules.fillna("").apply(lambda r: any(k in r.split("|") for k in fails.get(u, [])))
            withheld[u] = float(stop.mean())
            lowered[u] = float(((S[f"score_{u}"] < 85) | stop).mean())
    labels = {}
    for card, (l1, l2, cmp_, su) in CARDS.items():
        l3 = (withheld.get(su, 0.0) >= WITHHELD_SHARE) or (lowered.get(su, 0.0) >= LOWERED_SHARE)
        step = int(l1) + int(l2) + int(l3)
        lvl = min(step, 2)
        name = LEVELS[lvl]
        if lvl >= 1 and cmp_:
            name = "For comparison only"
        here, hv = name, V.get(su, {}).get("verdict", "keep the basin label")
        if card in ("U3.1", "U5.1", "U6.1map"):
            hv = "keep the basin label"  # a basin map: its own checks below
        if hv == "do not show numbers":
            here = "Not shown for this place"
        elif hv == "one step more cautious":
            here = "For comparison only" if cmp_ else LEVELS[min(lvl + 1, 2)]
        labels[card] = dict(basin=name, here=here, why=dict(absolute_quantity=l1, rests_on_deep_storage=l2,
                            withheld_share=round(withheld.get(su, 0.0), 3), lowered_share=round(lowered.get(su, 0.0), 3), l3=l3),
                            sanity=V.get(su, {}), notes=[n["note"] for n in notes if su in n["use_cases"]])
    out["labels"] = labels
    # maps
    maps = {}
    spec = {"U3.1": ("drought", "extra_drop_shallow_m", "class_shallow", "U3", lambda d: (d.extra_drop_shallow_m < -0.05) | (d.extra_drop_deep_m < -0.05)),
            "U5.1": ("headroom", "headroom_bores", "headroom_bores", "U5", lambda d: pd.Series(False, index=d.index)),
            "U6.1": ("retain", "share_retained", "class", "U6.1", lambda d: ((d.share_retained + d.share_to_stream + d.share_rejected) - 1).abs() > 0.05),
            "U1": ("depth", "may_depth_open_wells_m", "class_open", "U1", lambda d: pd.Series(False, index=d.index))}
    for card, (m, val, cls, su, bad) in spec.items():
        f = RUN / f"map_{m}.csv"
        if not f.exists():
            continue
        d = pd.read_csv(f, dtype={"uid": str}).drop_duplicates("uid")
        r = {}
        r["M1_impossible_share"] = round(float(bad(d).mean()), 3)
        r["M2_withheld_share"] = round(lowered.get(su, np.nan), 3)
        vc = d[cls].value_counts(normalize=True)
        r["M3_largest_class"], r["M3_largest_class_share"] = str(vc.index[0]), round(float(vc.iloc[0]), 3)
        v = pd.to_numeric(d[val], errors="coerce")
        ok = v.notna()
        tot = ((v[ok] - v[ok].mean()) ** 2).sum()
        btw = (d[ok].groupby("region")[val].transform("mean") - v[ok].mean()).pow(2).sum()
        r["M4_between_region_share"] = round(float(btw / tot), 3) if tot > 0 else None
        if S is not None:
            thin = S.rules.fillna("").apply(lambda x: ("E1_no_well_near" in x) or ("E2_region_without_wells" in x))
            r["M5_thin_evidence_share"] = round(float(thin.mean()), 3)
        r["M6_class_change_with_second_fit"] = "not computed (needs the map of the second fit: alt=<its processed dir>)"
        m6 = 0
        fa = Path(ARGS["alt"]) / f"map_{m}.csv" if ARGS.get("alt") else None
        if fa is not None and fa.exists():
            d2 = pd.read_csv(fa, dtype={"uid": str}).drop_duplicates("uid").set_index("uid")[cls]
            diff = float((d.set_index("uid")[cls].astype(str) != d2.reindex(d.uid).astype(str).values).mean())
            r["M6_class_change_with_second_fit"] = round(diff, 3)
            m6 = int(diff > MAP_T["unstable"])
        # M7 (rule L4 for maps, 2026-12-28): the share of MWS that every member of the family puts in the same class
        # (family_maps=<processed dirs of the other members>). Under FAMILY_MAP_SAME (0.75: a class map is of use if
        # three quarters of the places keep their class whichever fit is taken) the map is read one step more
        # cautiously.
        m7 = 0
        if ARGS.get("family_maps"):
            cl = [d.set_index("uid")[cls].astype(str)]
            for x in ARGS["family_maps"].split(","):
                fx = Path(x) / f"map_{m}.csv"
                if fx.exists():
                    cl.append(pd.read_csv(fx, dtype={"uid": str}).drop_duplicates("uid").set_index("uid")[cls].astype(str).reindex(cl[0].index))
            if len(cl) > 1:
                same = float((pd.concat(cl, axis=1).nunique(axis=1) == 1).mean())
                r["M7_same_class_in_family"], r["M7_members"] = round(same, 3), len(cl)
                m7 = int(same < FAMILY_MAP_SAME)
        down = m7 + int(r["M1_impossible_share"] > MAP_T["impossible"]) + int(r["M2_withheld_share"] >= MAP_T["withheld"]) + int(r["M3_largest_class_share"] > MAP_T["one_class"]) + m6
        l1, l2, _, _ = CARDS[card if card != "U6.1" else "U6.1map"]
        lvl = min(int(l1) + int(l2) + down, 2)
        r["label"] = "Not shown" if r["M1_impossible_share"] > MAP_T["impossible_stop"] else LEVELS[lvl]
        r["notes"] = []
        if r["M1_impossible_share"] > 0:
            r["notes"].append(f"{100 * r['M1_impossible_share']:.1f}% of the micro-watersheds have an impossible value and are to be hatched.")
        if r["M3_largest_class_share"] > MAP_T["one_class"]:
            r["notes"].append("Most of the basin falls in one class: the map does not tell places apart well.")
        if m7:
            r["notes"].append(f"In {100 * (1 - r['M7_same_class_in_family']):.0f}% of the micro-watersheds the {r['M7_members']} versions of the model put the place in different classes.")
        if r["M4_between_region_share"] is not None and r["M4_between_region_share"] > MAP_T["between"]:
            r["notes"].append("Most of the pattern follows the rock and rainfall classes, not the place itself.")
        if r.get("M5_thin_evidence_share", 0) > MAP_T["thin"]:
            r["notes"].append("In over a tenth of the basin there is no observation well within 15 km or in the same class.")
        maps[card] = r
    # the card of a map follows its map when the map is read more cautiously (U6.1: where recharge stays)
    for mc, cards in (("U6.1", ("U6.1", "U6.1map")),):
        ml = maps.get(mc, {}).get("label")
        if ml in LEVELS:
            for c in cards:
                for k in ("basin", "here"):
                    if labels[c][k] in LEVELS and LEVELS.index(ml) > LEVELS.index(labels[c][k]):
                        labels[c][k] = ml
                        if k == "here":
                            labels[c]["notes"] = labels[c].get("notes", []) + [n for n in maps[mc]["notes"] if "versions of the model" in n]
    out["maps"] = maps
    return out


def main():
    F, P = facts()
    B = basin(F)
    # Borewell questions are answered from two fits (bore=<card_facts json of the borewell fit>): both values are kept and
    # the sentence quotes the pair. Rule: if the two agree in words, say so; else give both.
    if ARGS.get("bore"):
        O = json.loads(Path(ARGS["bore"]).read_text()); OF = O["facts"]
        two = dict(run=O.get("run"))
        def pair(a, b, word=length):
            wa, wb = word(a), word(b)
            if wa != wb and abs(a - b) <= 0.10 * (abs(a) + abs(b)) / 2:
                wa = wb = word((a + b) / 2)  # within 10%: the two words differ only by rounding
            return (wa, True) if wa == wb else (f"{wa} in one and {wb} in the other", False)
        if "u4" in F and "u4" in OF:
            a_, b_ = F["u4"]["textile_unit"]["bore_m"], OF["u4"]["textile_unit"]["bore_m"]
            two["u4_textile_bore_m"] = [a_, b_]; w, same = pair(a_, b_)
            P["two_u4"] = ("Two versions of the model were run for borewells. " +
                           (f"Both say the textile unit lowers the borewell level {w} after 24 years." if same else f"After 24 years the textile unit lowers the borewell level {w}."))
        if "u5" in F and "u5" in OF:
            a_, b_ = F["u5"]["headroom"], OF["u5"]["headroom"]
            two["u5_headroom"] = [a_, b_]
            P["two_u5"] = ("Two versions of the model were run for borewells. " +
                           (f"Both give about {a_}." if a_ == b_ else f"They give about {min(a_, b_)} and about {max(a_, b_)}; use the smaller."))
        if "u6" in F and "u6" in OF:
            a_, b_ = F["u6"]["cane_bore_fall_m"], OF["u6"]["cane_bore_fall_m"]
            two["u6_cane_bore_m"] = [a_, b_]; w, same = pair(a_, b_)
            P["two_u6"] = ("Two versions of the model were run for borewells. " +
                           (f"Both say the sugarcane lowers the borewell level {w}." if same else f"The sugarcane lowers the borewell level {w}."))
        F["borewell_fit"] = two
    # Rule L4 (2026-12-28): a family of fits that pass the adoption rule (family=<card_facts json of the other members>,
    # comma separated; this run is a member). Per output: if the members agree within FAMILY_TOL (range over mean), one
    # number is quoted; else the range is quoted and the card is read one step more cautiously.
    if ARGS.get("family"):
        tol = float(ARGS.get("family_tol", 0.20))   # 20% since 1 Jan 2027 (user; it was 10%)
        mem = [dict(run=RUNNAME, facts=F)] + [json.loads(Path(x).read_text()) for x in ARGS["family"].split(",") if x]
        def spread(get):
            v = [float(get(m["facts"])) for m in mem]
            mean = sum(abs(x) for x in v) / len(v)
            return min(v), max(v), ((max(v) - min(v)) / mean if mean > 0 else 0.0)
        mid = lambda a, b: (lambda u: (u[a] + u[b]) / 2)
        outs = {"U1": ("May open-well level", lambda x: mid("may_open_min", "may_open_max")(x["u1"]), "m"),
                "U1.2": ("November open-well level", lambda x: mid("nov_open_min", "nov_open_max")(x["u1"]), "m"),
                "U2": ("best monsoon gain", lambda x: x["u2"]["best_gain_m3"] / 1e6, "million cubic metres"),
                "U3": ("fall after three droughts", lambda x: x["u3"].get("three_droughts", x["u3"].get("droughts 2023,2023,2023")), "m"),
                "U4": ("textile unit, borewells", lambda x: x["u4"]["textile_unit"]["bore_m"], "m"),
                "U5": ("borewell headroom", lambda x: x["u5"]["headroom"], "borewells"),
                "U6": ("sugarcane, borewells", lambda x: x["u6"]["cane_bore_fall_m"], "m")}
        fam = dict(members=[m.get("run") for m in mem], tol=tol, outputs={})
        for card, (what, get, unit) in outs.items():
            try:
                lo, hi, sp = spread(get)
            except (KeyError, TypeError):
                continue
            ok = sp <= tol
            fam["outputs"][card] = dict(what=what, min=round(lo, 2), max=round(hi, 2), spread=round(sp, 3), agree=ok)
            if not ok:
                lab = B["labels"][card]
                if lab["here"] in LEVELS and LEVELS.index(lab["here"]) < len(LEVELS) - 1:
                    lab["here"] = LEVELS[LEVELS.index(lab["here"]) + 1]
                lab.setdefault("notes", []).append(f"Versions of the model that fit the wells equally well differ on this ({what}: {lo:g} to {hi:g} {unit}).")
        o = fam["outputs"]
        n = len(mem)
        if "U1" in o:
            a1, b1 = min(m["facts"]["u1"]["may_open_min"] for m in mem), max(m["facts"]["u1"]["may_open_max"] for m in mem)
            a2, b2 = min(m["facts"]["u1"]["nov_open_min"] for m in mem), max(m["facts"]["u1"]["nov_open_max"] for m in mem)
            P["fam_u1"] = (f"{n} versions of the model fit the wells equally well. Across them the open-well level here is {a2:.0f} to {b2:.0f} metres "
                           f"in November and {a1:.0f} to {b1:.0f} metres in May. The picture shows one of them.")
        if "U2" in o:
            P["fam_u2"] = (f"Across {n} versions of the model that fit the wells equally well, the best monsoon adds {o['U2']['min']:.1f} to {o['U2']['max']:.1f} million cubic metres.")
        F["family"] = fam
    names = {"U1": "well depths", "U1.1": "the village account", "U1.2": "this year's levels", "U2": "rabi water", "U3": "droughts",
             "U4": "a new factory", "U5": "more borewells", "U6": "works against a crop change", "U6.1": "where recharge stays"}
    grp = {}
    for k, nm in names.items():
        lab = B["labels"][k]
        key = "keep" if lab["here"] == lab["basin"] else lab["here"]
        grp.setdefault(key, []).append(nm)
    parts = []
    if grp.get("keep"):
        parts.append("the cards on " + ", ".join(grp["keep"]) + " keep their labels")
    for key in ("Use with care", "For comparison only", "Read the pattern, not the numbers"):
        if grp.get(key):
            parts.append("the cards on " + ", ".join(grp[key]) + f" go down to '{key}'")
    if grp.get("Not shown for this place"):
        parts.append("the numbers on " + ", ".join(grp["Not shown for this place"]) + " should not be shown")
    P["example_verdict"] = "For the example micro-watershed today: " + "; ".join(parts) + "."
    rep = dict(mws=MWS, run=RUNNAME, facts=F, phrases=P, **B)
    of = Path(ARGS.get("out", DIR / f"card_facts_{RUNNAME}_{MWS}.json"))
    of.write_text(json.dumps(rep, indent=1, default=lambda o: o.item() if hasattr(o, "item") else str(o)))
    print("phrases:")
    for k, v in P.items():
        print(f"  {k:24s} {v}")
    print("labels (basin -> here):")
    for k, v in B["labels"].items():
        print(f"  {k:8s} {v['basin']:24s} -> {v['here']:34s} lowered {100 * v['why']['lowered_share']:.0f}% impossible {100 * v['why']['withheld_share']:.1f}%")
    print("maps:")
    for k, v in B["maps"].items():
        print(f"  {k:5s} {v['label']:22s} impossible {v['M1_impossible_share']:.3f} withheld {v['M2_withheld_share']:.3f} largest class {v['M3_largest_class']} {v['M3_largest_class_share']:.2f} between-region {v['M4_between_region_share']} | {' '.join(v['notes'])}")
    print("wrote", of)


if __name__ == "__main__":
    main()
