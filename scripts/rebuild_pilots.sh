#!/usr/bin/env bash
# Rebuild every model input for the pilot tehsils after new raw data arrive (run from the repo root).
# Order matters: regions and wells first, then census crosswalk, blue water, CGWB, MI, withdrawals.
set -euo pipefail
R=${1:-.}
python3 scripts/09f_regions_pilots.py "$R"          # parameter regions (aquifer sub-type x rainfall band)
python3 scripts/09j_well_levels_pilots.py "$R"      # levels of the wells inside the pilot MWS
python3 scripts/09g_well_point_covariates.py "$R"   # Pelletier thickness at each well
python3 scripts/09i_mws_covariates.py "$R"          # drainage density, terrain, stream order, canal, forest
python3 scripts/43_mi6_to_core_villages.py "$R"     # MI Census villages -> CoRE villages -> MWS
python3 scripts/46_cgwb_blocks_to_mws.py "$R"       # CGWB block figures onto MWS
python3 scripts/45_blue_water_pilots.py "$R" "${SEFT:-$R/../social-ecological-functional-types/v2-reconciled}"
python3 scripts/47_mi6_season_energy_to_mws.py "$R" # MI pump energy by season
python3 scripts/48_withdrawals_pilots.py "$R"       # CGWB-based withdrawals by MWS, season, store
python3 scripts/51_mi6_pumping_volume.py "$R"       # MI-based pumping volume
python3 scripts/54_lulc_vs_des.py "$R"              # LULC classes vs DES and census, by district
