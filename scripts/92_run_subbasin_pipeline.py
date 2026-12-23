"""Build every model input for one sub-basin, in a basin clone of this repo (scripts/setup_basin_clone.sh).

Runs the same steps as batches 1-4 (fetch -> extract -> derive), over the clone's tehsil list (PILOTS_FILE) and only the
sub-basin's MWS (SUBBASIN_UIDS), with two changes for basin scale: runoff routing uses the raster-walk graph (91)
instead of the CoRE connectivity layer, and deep-well trends come from 93. Each step leaves
data/interim/_sub_<step>.done; a re-run resumes after the last finished step; the run stops at the first failure.
API keys are read by the fetch scripts themselves from the file .env names (never by this script).

    python3 scripts/92_run_subbasin_pipeline.py --basin 04 --sub KRU [--from STEP] [--only STEP,STEP]
Start it in the background with: sh scripts/run_bg.sh <name> '.venv/bin/python scripts/92_run_subbasin_pipeline.py --basin 04 --sub KRU'
"""
import argparse
import os
import subprocess
import sys
import time
from pathlib import Path

import settings

ROOT = Path(__file__).resolve().parents[1]
I = ROOT / "data" / "interim"


def steps(a):
    py = sys.executable
    src = settings.ACT4D_ROOT
    S = [("90", [py, "scripts/90_subbasin_config.py", "--basin", a.basin, "--sub", a.sub]),
         ("07", [py, "scripts/07_fetch_mws_fortnight.py"]),
         ("07c", [py, "scripts/07_fetch_mws_fortnight.py", "--combine-only"]),
         ("08", [py, "scripts/08_fetch_core_villages.py"])]
    for d in ["aquifer_vector", "canal", "dem", "drainage_density", "livestock", "social_economic_indicator",
              "soil_type", "stream_order", "terrain"]:
        S.append((f"08b_{d}", [py, "scripts/08b_fetch_static_layers.py", "--data", d]))
    S += [("08c", [py, "scripts/08c_fetch_district_lulc.py"]),
          ("09c", [py, "scripts/09c_extract_act4d_pilots.py", "--src", src, "--only", "hydrology,et"],
           {"ET_WORKERS": os.environ.get("ET_WORKERS", "10")}),
          ("91", [py, "scripts/91_links_to_connectivity.py", ".", "--basin", a.basin]),
          ("09d", [py, "scripts/09d_soge_blocks_to_mws.py", "--root", src]),
          ("09h", [py, "scripts/09h_paddy_to_mws.py", "--src", src]),
          ("09k", [py, "scripts/09k_sugarcane_to_mws.py", "--src", src]),
          ("09e", [py, "scripts/09e_wells_and_adjacency_pilots.py", "--root", src, "--tol", "25"]),
          ("09l", [py, "scripts/09l_dem_point_covariates.py", ".", "--fetch-tiles"])]
    for s in ["09f", "09j", "09g", "09i", "43", "46", "45", "47", "48", "51", "61", "62", "67", "68"]:
        f = next((ROOT / "scripts").glob(f"{s}_*.py"))
        S.append((s, [py, f"scripts/{f.name}", "."]))
    S += [("62rs25", [py, "scripts/62_et_by_cover.py", "."], {"ROOT_SCALE": "2.5"}),
          ("93", [py, "scripts/93_deep_trends_basin.py", "."])]
    return S


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--basin", default="04")
    ap.add_argument("--sub", default="KRU")
    ap.add_argument("--from", dest="start", default="")
    ap.add_argument("--only", default="")
    a = ap.parse_args()
    if not os.environ.get("PILOTS_FILE") or not os.environ.get("SUBBASIN_UIDS"):
        sys.exit("PILOTS_FILE and SUBBASIN_UIDS must be set in .env (this must run in a basin clone)")
    only = set(x for x in a.only.split(",") if x)
    started = not a.start
    t0 = time.time()
    for st in steps(a):
        sid, cmd = st[0], st[1]
        env = dict(os.environ, **(st[2] if len(st) > 2 else {}))
        if not started:
            started = sid == a.start
            if not started:
                continue
        if only and sid not in only:
            continue
        mark = I / f"_sub_{sid}.done"
        if mark.exists() and not only:
            print(f"== {sid} already done", flush=True)
            continue
        print(f"== {sid}: {' '.join(cmd[1:])}  ({time.time() - t0:.0f}s)", flush=True)
        r = subprocess.run(cmd, cwd=ROOT, env=env)
        if r.returncode != 0:
            print(f"== {sid} FAILED (exit {r.returncode}); fix and re-run with --from {sid}", flush=True)
            sys.exit(r.returncode)
        I.mkdir(parents=True, exist_ok=True)
        mark.write_text(time.strftime("%F %T"))
    print(f"== all steps done ({time.time() - t0:.0f}s)", flush=True)


if __name__ == "__main__":
    main()
