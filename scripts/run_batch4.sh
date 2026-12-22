#!/usr/bin/env bash
# Batch 4: extra tehsils for the thin parameter regions (methodology §13) and the rebuilt MWS adjacency (§12).
# Run in WSL from the groundwater-modelling folder, in the venv used for 09c/09d/09e:
#   . ~/venv-gw/bin/activate && pip install -q requests
#   bash scripts/run_batch4.sh 2>&1 | tee data/interim/_batch4.log
# The CoRE key is read from the file named by CORE_API_KEY_FILE in .env (default core-stack-key.txt) by the
# scripts themselves, at each request (never printed).
# Each step skips what it already has, so the script can be re-run after an interruption.
# Progress markers: data/interim/_batch4_step_<n>.done ; the last one is _batch4_done.txt.
set -euo pipefail
[ -f .env ] && { set -a; . ./.env; set +a; }  # ACT4D_ROOT, CORE_API_KEY_FILE ... (see .env.example)
KEY=${CORE_API_KEY_FILE:-core-stack-key.txt}
SRC=${ACT4D_ROOT:-/mnt/act4d/core_stack_data}
M=data/interim
mark() { date "+%F %T" > "$M/_batch4_step_$1.done"; echo "== step $1 done"; }

# 1. choose the tehsils (wells -> tehsil, rain, aquifer sub-type) and append them to config/pilot_tehsils.csv
if [ ! -f "$M/_batch4_step_1.done" ]; then
  python3 scripts/71_candidate_tehsils.py --key-file "$KEY" --apply
  mark 1
fi
ONLY=$(cat config/batch4_only.txt)
echo "batch 4 tehsils: $ONLY"

# 2. CoRE API: fortnightly hydrology, villages, static layers, district land use (new tehsils only)
if [ ! -f "$M/_batch4_step_2.done" ]; then
  python3 scripts/07_fetch_mws_fortnight.py --key-file "$KEY" --only "$ONLY"
  python3 scripts/07_fetch_mws_fortnight.py --combine-only
  python3 scripts/08_fetch_core_villages.py --key-file "$KEY" --only "$ONLY"
  for d in aquifer_vector canal dem drainage_density livestock social_economic_indicator soil_type stream_order terrain; do
    python3 scripts/08b_fetch_static_layers.py --key-file "$KEY" --only "$ONLY" --data $d --suffix _batch4
  done
  python3 scripts/08c_fetch_district_lulc.py --key-file "$KEY" --only "$ONLY" --suffix _batch4
  mark 2
fi

# 3. NFS mount: hydrology / connectivity / ET for the new MWS, CGWB blocks, paddy, sugarcane
if [ ! -f "$M/_batch4_step_3.done" ]; then
  python3 scripts/09c_extract_act4d_pilots.py --src "$SRC" --only hydrology,connectivity,et --append
  python3 scripts/09d_soge_blocks_to_mws.py --root "$SRC"
  python3 scripts/09h_paddy_to_mws.py --src "$SRC"
  python3 scripts/09k_sugarcane_to_mws.py --src "$SRC"
  mark 3
fi

# 4. wells in the pilot MWS and the new adjacency (25 m tolerance; neighbours outside the pilot set listed)
if [ ! -f "$M/_batch4_step_4.done" ]; then
  python3 scripts/09e_wells_and_adjacency_pilots.py --root "$SRC" --tol 25
  mark 4
fi

# 5. DEM: fetch missing Copernicus tiles (public bucket), then terrain at wells, pilot MWS and neighbours
if [ ! -f "$M/_batch4_step_5.done" ]; then
  python3 scripts/09l_dem_point_covariates.py . --fetch-tiles
  mark 5
fi
date "+%F %T" > "$M/_batch4_done.txt"
echo "batch 4 local steps finished"
