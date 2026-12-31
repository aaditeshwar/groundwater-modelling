#!/usr/bin/env python
"""The whole set of community-page figures of one sub-basin, drawn from a staged pack (98p) with the figure scripts.

Why: until 31 Dec 2026 the set was drawn by hand, call by call, and the calls were not written down; when the working
copies were lost they had to be read back from the published pictures. This is that recipe, so that a new basin, or a
redo after a fix, is one command and gives the same pictures.

Usage : python scripts/fig_page_set.py final=<unpacked pack> run=<main run, e.g. WEI_A2_2> sub=wei mws=4_105500
                                       tehsil=Parasia vill=494834 dry=2018 normal=2024 out=<folder> [bore=1]
        bore=1 also draws the open-wells-only (_ow) and borewells-only (_bw) versions the page uses for its two
        pictures per card (default 1; one-store basins: bore=0 draws the single versions only).
Output: fig_uc_{now,u1,u2,u3,u4,u5,u6}_<run>.png, fig_uc_u{4,5,6}_{drought,reach}_<run>.png, fig_uc_u11_<run>.png,
        fig_uc_u61_<run>.png, fig_uc_u3_years_<sub>.png, fig_region_{rain,maps}_<sub>.png, map_*_<run>.png, and the
        pack's own locator, scatter, well and performance figures copied across. A step that fails is reported and the
        rest go on.
"""
import shutil
import subprocess
import sys
from pathlib import Path

A = dict(a.split("=", 1) for a in sys.argv[1:] if "=" in a)
S = Path(__file__).resolve().parent
F, RUN, SUB, MWS = Path(A["final"]), A["run"], A["sub"], A["mws"]
r, OUT, D = RUN.lower(), Path(A.get("out", ".")), "dir=" + str(Path(A["final"]) / "data" / "processed")
P = F / "data" / "processed"
OUT.mkdir(parents=True, exist_ok=True)
VAR = [("", [])] + ([("_ow", ["bore=0"]), ("_bw", ["bore=only"])] if A.get("bore", "1") == "1" else [])
bad = []


def run(script, *args):
    p = subprocess.run([sys.executable, str(S / script)] + list(args), capture_output=True, text=True)
    if p.returncode:
        bad.append((script, args[-1], (p.stderr or p.stdout)[-300:]))


for suf, x in VAR:
    o = lambda n: f"out={OUT}/fig_uc_{n}_{r}{suf}.png"
    run("fig_query.py", f"{r}_now", D, f"u1={r}_u1", *x, o("now"))   # the past years beside this year come from the U1 query
    run("fig_query.py", f"{r}_u1", D, *x, o("u1"))
    run("fig_query.py", f"{r}_u3", D, f"dry_year={A['dry']}", *x, o("u3"))
    run("fig_query.py", ",".join(f"{r}_u4_{k}" for k in ("dairy", "sugar_mill", "textile_unit", "tannery", "data_centre", "bottling_kaladera")), D, *x, o("u4"))
    run("fig_query.py", ",".join(f"{r}_u6_{k}" for k in ("works", "cane", "both")), D,
        "titles=New works: 20 farm ponds and 2 check dams;20 ha moved from jowar to sugarcane;Both together", *x, o("u6"))
    for u, ch, title in [("u4", "tex:A textile unit", "A factory and droughts together"), ("u5", "bore:40 new borewells", "New borewells and droughts together"),
                         ("u6", "cane:20 ha jowar to sugarcane|works:20 ponds, 2 check dams", "A crop change, new works and droughts together")]:
        run("fig_drought_change.py", f"run={r}", "changes=" + ch, D, "title=" + title, *x, o(f"{u}_drought"))
    run("fig_reach.py", f"{r}_nr_u4tex", "labels=A textile unit", D, "title=Who else a factory reaches", *x, o("u4_reach"))
    run("fig_reach.py", f"{r}_nr_u5", "labels=40 new borewells", D, "title=Who else new borewells reach", *x, o("u5_reach"))
    run("fig_reach.py", f"{r}_nr_u6cane,{r}_nr_u6works", "labels=20 ha jowar to sugarcane|20 ponds, 2 check dams", D,
        "title=Who else a crop change and new works reach", *x, o("u6_reach"))
run("fig_query.py", f"{r}_u2", D, f"out={OUT}/fig_uc_u2_{r}.png")
run("fig_query.py", f"{r}_u5", D, f"out={OUT}/fig_uc_u5_{r}.png")
run("fig_village_balance.py", str(P / f"village_balance_{A['tehsil']}.csv"), f"vill={A['vill']}", f"run={r}", f"out={OUT}/fig_uc_u11_{r}.png")
rain = P / f"region_{SUB}_rain_imd.csv"
rain = rain if rain.exists() else P / f"region_{SUB}_rain.csv"
tab = P / f"region_{SUB}_imd.csv"
tab = tab if tab.exists() else P / f"region_{SUB}.csv"
run("fig_u3_years.py", f"rain={rain}", f"mws={MWS}", f"drought={A['dry']}", f"normal={A['normal']}", f"out={OUT}/fig_uc_u3_years_{SUB}.png")
run("fig_region.py", f"rain={rain}", f"mws_table={tab}", f"mws={MWS}", f"tag={SUB}", f"outdir={OUT}")
G = F / "gw-var" / RUN / "figures"
for n in ("depth", "drought", "headroom", "retain"):
    if (G / f"map_{n}.png").exists():
        shutil.copy(G / f"map_{n}.png", OUT / f"map_{n}_{r}.png")
if (G / f"fig_retain_{MWS}.png").exists():
    shutil.copy(G / f"fig_retain_{MWS}.png", OUT / f"fig_uc_u61_{r}.png")
for f in (F / "docs" / "figures").glob("*"):
    if f.name.startswith(("locator_", "fig_scatter_", "fig_well_timeseries_", "fig_perf_regions_")) and f.suffix == ".png":
        shutil.copy(f, OUT / f.name)
print(f"{len(list(OUT.glob('*.png')))} pictures in {OUT}; failed steps: {len(bad)}")
for b in bad:
    print("FAILED", b)
