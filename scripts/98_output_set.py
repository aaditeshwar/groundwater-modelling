#!/usr/bin/env python
"""The output set of a fit: every query, map and figure job behind the use-case cards, in one place (2026-12-29).

Usage: python scripts/98_output_set.py <run dir, e.g. gw-var/E23c3> alt=<second start, e.g. gw-var/E23c1>
           mws=<uid> lane=<1|2|3|facts|all> [tehsil=Ramdurg] [suffix=_kru] [dry=<year> normal=<year>] [later_rmse=<m>]
           [bore=<card_facts json>] [family=<json,json,..>] [family_maps=<dir,dir,..>] [centres=<csv>] [print=1]

WHY: until now the jobs were typed as chained commands on the NFS machine and recorded nowhere, so a change that
touches many of them (the drought year of the example MWS, 29 December) could not be made in one place. This script
holds the list. lane=1..3 are independent and can run side by side; lane=facts (81, 82) runs after all three.
print=1 lists the commands without running them.

The drought and the normal year are the MWS's own driest and most normal kharif: dry= and normal=, or, when they are
not given, the drought_year and normal_year of this MWS in <run>/data/processed/map_drought.csv (97, layer=drought,
which lane 1 writes first; lanes 2 and 3 need it or the two arguments).

Rebuilt on 29 December from the logs and the saved query arguments of the E23c3 output set. Not certain, because no
log kept them: the arguments of 57c, fig_perf_regions and fig_wells, mws= on 97, NOWCAST=2025 on the nowcast query
and DEEP_LAT=1 on the four reach queries with lateral flow. Check these against the files they write at first use.
"""
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ARGS = dict(a.split("=", 1) for a in sys.argv[2:] if "=" in a)
RUN, ALT, MWS, LANE = sys.argv[1].rstrip("/"), ARGS["alt"].rstrip("/"), ARGS["mws"], ARGS.get("lane", "all")
TEHSIL = ARGS.get("tehsil", "Ramdurg")
SUFFIX = ARGS.get("suffix", "_kru")  # of the two performance figures; another sub-basin: suffix=_bhu
q, qa = Path(RUN).name.lower(), Path(ALT).name.lower()
PY = sys.executable
INDUSTRIES = ["textile_unit", "dairy", "tannery", "sugar_mill", "data_centre", "bottling_kaladera"]


def years():
    if "dry" in ARGS and "normal" in ARGS:
        return int(ARGS["dry"]), int(ARGS["normal"])
    import pandas as pd
    m = pd.read_csv(ROOT / RUN / "data" / "processed" / "map_drought.csv", dtype={"uid": str})
    r = m[m.uid == MWS].iloc[0]
    return int(r.drought_year), int(r.normal_year)


def Q(run, *a):
    return [PY, "scripts/96_query.py", run, *a]


def lane1():
    P = f"{RUN}/data/processed"
    J = [[PY, "scripts/97_maps.py", RUN, f"layer={l}", f"mws={MWS}"] for l in ("drought", "headroom", "retain", "depth")]
    J += [[PY, "scripts/57_village_balance.py", TEHSIL, P], [PY, "scripts/57c_village_mws_view.py", TEHSIL, P, f"mws={MWS}"],
          [PY, "scripts/fig_perf_regions.py", RUN, f"suffix={SUFFIX}"], [PY, "scripts/fig_wells.py", RUN, f"suffix={SUFFIX}"],
          Q(RUN, "usecase=U1", f"mws={MWS}", f"out={q}_u1"), Q(RUN, "usecase=U2", f"mws={MWS}", f"out={q}_u2"),
          Q(RUN, "usecase=U3", f"mws={MWS}", "sets=40", f"out={q}_u3"),
          Q(RUN, "usecase=NOW", f"mws={MWS}", "start=now", "years=2025", "sets=40", f"out={q}_now", "NOWCAST=2025")]
    J += [Q(RUN, "usecase=U4", f"mws={MWS}", f"industry={i}", "sets=40", f"out={q}_u4_{i}") for i in INDUSTRIES]
    J += [Q(RUN, "usecase=U6", f"mws={MWS}", "ponds=20", "check_dams=2", "sets=40", f"out={q}_u6_works"),
          Q(RUN, "usecase=U6", f"mws={MWS}", "crop=jowar:sugarcane:20", "sets=40", f"out={q}_u6_cane"),
          Q(RUN, "usecase=U6", f"mws={MWS}", "crop=jowar:sugarcane:20", "ponds=20", "check_dams=2", "sets=40", f"out={q}_u6_both")]
    return J


CHANGES = {"tex": ["usecase=U4", "industry=textile_unit"],
           "bore": ["usecase=U4", "draw_m3_yr=120000", "days_K=0", "days_R=60", "days_Z=60"],
           "cane": ["usecase=U6", "crop=jowar:sugarcane:20"], "works": ["usecase=U6", "ponds=20", "check_dams=2"]}


def dq(keys):
    """droughts and a change together: 2017-20 as they were, three years normal or drought, one normal year"""
    d, n = years()
    J = []
    for k in keys:
        for i in range(4):
            seq = [2017, 2018, 2019, 2020] + [n] * (3 - i) + [d] * i + [n]
            J.append(Q(RUN, *CHANGES[k], f"mws={MWS}", "years=" + ",".join(map(str, seq)), f"out={q}_dq_{k}_{i}"))
    return J


def lane2():
    d, n = years()
    c = lambda *y: "years=" + ",".join(map(str, y))  # noqa: E731
    J = [Q(RUN, "usecase=U4", f"mws={MWS}", "industry=textile_unit", c(*[n] * 8), "sets=40", f"out={q}_u4_textile_norm"),
         Q(RUN, "usecase=U4", f"mws={MWS}", "industry=textile_unit", c(d, d, d, n, n, n, n, n), "sets=40", f"out={q}_u4_textile_dr3"),
         Q(RUN, "usecase=U6", f"mws={MWS}", "crop=jowar:sugarcane:20", c(*[n] * 8), "sets=40", f"out={q}_u6_cane_norm"),
         Q(RUN, "usecase=U6", f"mws={MWS}", "crop=jowar:sugarcane:20", c(d, d, d, n, n, n, n, n), "sets=40", f"out={q}_u6_cane_dr3")]
    # reach: neighbours and downstream, with and without lateral flow in the deep store
    reach = {"u4tex": ["usecase=U4", "industry=textile_unit"], "u5": ["usecase=U5", "bores=find", "cycles=2"],
             "u6cane": ["usecase=U6", "crop=jowar:sugarcane:20"], "u6works": ["usecase=U6", "ponds=20", "check_dams=2"]}
    for k, a in reach.items():
        J.append(Q(RUN, *a, f"mws={MWS}", f"out={q}_nr_{k}"))
        a2 = ["usecase=U5", "bores=40", "cycles=2"] if k == "u5" else a
        J.append(Q(RUN, *a2, f"mws={MWS}", f"out={q}_nr_{k}dl", "DEEP_LAT=1"))
    for i in (1, 2, 3):
        J.append(Q(RUN, "usecase=U3", f"mws={MWS}", "drought_years=" + ",".join([str(d)] * i),
                   "before=" + ",".join(map(str, [2017, 2018, 2019, 2020] + [n] * (3 - i))), f"after={n}", f"out={q}_dq_u3_{i}"))
    return J + dq(["tex", "bore"])


def lane3():
    J = [Q(RUN, "usecase=U5", f"mws={MWS}", "bores=find", "cycles=2", "sets=40", f"out={q}_u5")] + dq(["cane", "works"])
    J += [[PY, "scripts/97_maps.py", ALT, f"layer={l}", f"mws={MWS}"] for l in ("drought", "headroom", "retain", "depth")]
    J += [Q(ALT, "usecase=U4", f"mws={MWS}", f"industry={i}", "sets=40", f"out={qa}_u4_{i}") for i in INDUSTRIES]
    return J + [Q(ALT, "usecase=U5", f"mws={MWS}", "bores=find", "cycles=2", "sets=40", f"out={qa}_u5")]


def facts():
    P = f"{RUN}/data/processed"
    a = [f"alt={ALT}/data/processed"] + [f"{k}={ARGS[k]}" for k in ("later_rmse", "bore", "family", "family_maps") if k in ARGS]
    c = [f"centres={ARGS['centres']}"] if "centres" in ARGS else []  # 81: MWS centres of another sub-basin
    return [[PY, "scripts/81_sanity_rules.py", P, f"mws={MWS}", f"query={q}", *c],
            [PY, "scripts/82_card_facts.py", P, f"mws={MWS}", f"query={q}", *a]]


LANES = {"1": lane1, "2": lane2, "3": lane3, "facts": facts}
for name in (["1", "2", "3", "facts"] if LANE == "all" else [LANE]):
    for job in LANES[name]():
        print("lane", name, "|", " ".join(job[1:]), flush=True)
        if ARGS.get("print") != "1":
            r = subprocess.run(job, cwd=ROOT)
            if r.returncode:
                sys.exit(f"failed ({r.returncode}): {' '.join(job[1:])}")
