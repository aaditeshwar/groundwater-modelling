"""Seasonal groundwater balance per micro-watershed (MWS) for the pilots, with region-wise parameters
(partial pooling), calibrated and tested against observation wells. Version 3 (2026-12-19): as version 2
(below) but with store-1 specific yield fixed by aquifer sub-type (SY1), deep-store wells weighted 0.5 in
the fit, metrics reported separately for shallow- and deep-store wells, and temporal-test predictions saved.

Where this fits (PROCESS_FLOW §6, strategy S4): this is the f4 groundwater model. It turns the inputs built so
far into storage and water-table change per MWS and season, which the use-cases need: how much water is in
the ground after the monsoon (U2), and how stores run down over one or more dry years (U3).

What kind of model: a process-based ("bucket") water balance. The structure is fixed physics; inputs come
from data; a few physical parameters (specific yield, recharge factor, discharge, leakage, transmissivity)
are calibrated by nonlinear least squares against well-level changes. It is not a regression or ML model;
a learned correction is a later, separate step.

Changes from version 1 (scripts/49_balance_pilots_v1.py):
 - wells placed in MWS by polygon (scripts/09e) instead of nearest centre;
 - lateral flow between neighbouring MWS on (Darcy; neighbours and shared boundaries from 09e, head =
   mean elevation (CoRE dem) - water-table depth);
 - rain recharge tied to CGWB: long-term rain recharge of the block (monsoon + non-monsoon, mm/yr, parsed
   GWRA tables, 2023-2025 median, mapped by block polygons) times a factor a, spread over seasons and years
   in proportion to the rain surplus (sum over fortnights of max(P - runoff - ET, 0), CoRE hydrology);
 - parameters by region = aquifer sub-type (alluvium, basalt, granite-gneiss, sedimentary,
   schist-quartzite; dominant class of CoRE aquifer_vector) x rainfall band (<750, 750-1000, >1000 mm),
   partially pooled: each region's parameter = its class value + a regional deviation that is penalised,
   so regions with few wells stay near the class value and regions with many follow their own data
   (classes: alluvium, hard rock). Parameters are fitted in logit space within physical bounds.
   (Agro-ecological zone was the first choice for the climate axis; the CoRE API does not serve it for
   these tehsils, so the rainfall band stands in.)
 - evaluation adds year-to-year anomalies (each well's change minus its own mean change), which is what
   drought questions need, and a hybrid (model anomaly + the well's own mean) for wells with a record.

Seasons: K = June-October, R = November-February, Z = March-May (closing with the CGWB November and May
campaigns). Balance year Y = June Y to May Y+1. Withdrawals (script 48) kharif -> K, rabi -> R, zaid -> Z.
Store 1 (alluvium: the only store; hard rock: weathered zone), store 2 (hard rock: fractured zone):
  dS1 = R + b*Qin + r*W - W1 - D - L + Lat,  dS2 = L - W2,  d(dtw) = -dS / Sy
  R = a * RR_cgwb * SP_season / mean annual SP;  D = k * Sy1 * max(d0 - dtw1, 0);  L = c * (dtw2 - dtw1)
  Lat = T * (h_nb - h) / dist * shared length * days / area;  b = 0.05, r = 0.30 (K), 0.20 (R, Z) fixed.
Observations: May->November (K) and November->next May (R+Z) changes of CGWB dug wells, India-WRIS and ABY
  levels; hard-rock tube wells, piezometers and wells deeper than 30 m are compared with store 2.
Tests: temporal (fit 2017-2021, test 2022-2024) and spatial (leave one tehsil out). Baselines: each
  well's mean change (climatology, temporal test only) and vertical-only delta-G / Sy (no pumping, no
  lateral flow; the logic of CoRE's change_in_well_depth layer).

Outputs: data/processed/balance_pilots_mws.csv.gz, balance_params.csv (per region),
         balance_validation.csv, balance_predictions_spatial.csv.gz
Usage  : python scripts/49_balance_pilots.py [repo_root] [--quick]
"""
import ast
import os
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.optimize import least_squares

ROOT = Path(sys.argv[1]) if len(sys.argv) > 1 and not sys.argv[1].startswith("--") else \
    Path(__file__).resolve().parents[1]
QUICK = "--quick" in sys.argv
I, P = ROOT / "data" / "interim", ROOT / "data" / "processed"
SEAS = ["K", "R", "Z"]
DAYS = np.array([153.0, 120.0, 92.0])
B_CHANNEL = 0.05
RET = np.array([0.30, 0.20, 0.20])
YEARS = list(range(2017, 2025))
# NOWCAST=<water year> (2026-12-25, plan A3): add water years up to that one to the inputs, for queries that step a
# saved run forward (96_query.py start=now years=2025); never for fitting. CoRE's fortnightly rain, runoff and ET
# reach June 2026; inputs that end in 2024 (pumping, ET by cover, homes and animals) are carried forward from 2024,
# and the recharge timing of the new years is 2024's scaled by the season's rain surplus against 2024's
NOWCAST = int(os.environ.get("NOWCAST", "0") or 0)
NFIT = len(YEARS)
if NOWCAST > YEARS[-1]:
    YEARS = list(range(2017, NOWCAST + 1))
NAMES = ["a", "sy1", "k", "d0", "logT", "sy2", "c", "s", "e", "b", "f", "sd2", "logT2", "sym", "r2"]
# bounds and priors per class (hard-rock-only parameters unused on alluvium)
BOUNDS = {"alluvium": dict(a=(0.2, 5.0), sy1=(0.03, 0.25), k=(0.0, 0.8), d0=(0.5, 20.0), logT=(np.log(10), np.log(5000)),
                           sy2=(0.001, 0.05), c=(0.0, 50.0), s=(0.0, 30.0), e=(0.0, 2.0), b=(1.0, 3.0), f=(0.0, 1.0),
                           sd2=(0.002, 0.08), logT2=(np.log(0.5), np.log(500)), sym=(0.2, 1.0), r2=(0.0, 0.9)),
          "hard_rock": dict(a=(0.2, 5.0), sy1=(0.005, 0.08), k=(0.0, 0.8), d0=(0.5, 25.0), logT=(np.log(0.5), np.log(500)),
                            sy2=(0.001, 0.05), c=(0.0, 50.0), s=(0.0, 30.0), e=(0.0, 2.0), b=(1.0, 3.0), f=(0.0, 1.0),
                            sd2=(0.002, 0.08), logT2=(np.log(0.5), np.log(500)), sym=(0.2, 1.0), r2=(0.0, 0.9))}
if os.environ.get("SD2_MAX"):
    # SD2_MAX=<v> (2026-12-25): a higher upper bound for the deep store's drained storage sd2, which sat at 0.08 in every
    # hard-rock region in E8a, E9a and E9c (a fitted value at its bound is not identified by the data)
    for _c in BOUNDS:
        BOUNDS[_c]["sd2"] = (BOUNDS[_c]["sd2"][0], float(os.environ["SD2_MAX"]))
PRIOR = {"alluvium": dict(a=1.0, sy1=0.12, k=0.10, d0=4.0, logT=np.log(300), sy2=0.01, c=1.0, s=2.0, e=0.3, b=1.0, f=0.0, sd2=0.015, logT2=np.log(20), sym=1.0, r2=0.0),
         "hard_rock": dict(a=1.0, sy1=0.03, k=0.10, d0=4.0, logT=np.log(20), sy2=0.01, c=2.0, s=2.0, e=0.3, b=1.0, f=0.0, sd2=0.015, logT2=np.log(20), sym=0.5, r2=0.0)}
# SD2_PRIOR=<v> (2026-12-27): the prior value of the deep store's drained storage in hard rock (default 0.015). WHY: the
# wells do not identify it (0.024 to 0.079 between starts with the same well scores), so it has to be held by a
# narrow prior (CLASS_SIG / REGION_SIG sd2) at a value from outside: this switch sets that value.
if os.environ.get("SD2_PRIOR"):
    PRIOR["hard_rock"]["sd2"] = float(os.environ["SD2_PRIOR"])
USED = {"alluvium": ["a", "k", "d0", "logT"], "hard_rock": ["a", "k", "d0", "logT", "sy2", "c"]}
# A_MAX (2026-12-25, plan A5): upper bound of the rain-recharge factor a (default 5). With a freed (ANCHOR=none) the
# wells pushed a to 3-4.5 in basalt and the model stored the extra water, against GRACE (E7b-E7f).
if "A_MAX" in os.environ:
    for _c in BOUNDS:
        BOUNDS[_c]["a"] = (BOUNDS[_c]["a"][0], float(os.environ["A_MAX"]))
if os.environ.get("CLOSED", "0") == "1":
    USED["alluvium"].append("s")
    USED["hard_rock"].append("s")
# PUMP_YEAR=1 (2026-12-21, BALANCE_PROCESS_FLOW open item 2): dry-season pumping (rabi, summer) responds to the monsoon:
#   W x exp(-e x (kharif rain / the MWS's mean kharif rain - 1)), clipped to 0.5-2; e fitted per region (0-2,
#   prior 0.3). Farmers pump more after a poor monsoon; none of the pumping sources carry that year to year.
PUMP_YEAR = os.environ.get("PUMP_YEAR", "0") == "1"
if PUMP_YEAR:
    USED["alluvium"].append("e")
    USED["hard_rock"].append("e")
# SY_NORMS=1 (2026-12-21): shallow specific yield from the GEC-2015 norms (68, sy_norms_mws.csv): hard rock fixed per
# MWS by its principal aquifers; alluvium (4% older to 20% gravel/aeolian) fitted per region within 4-20%, prior 10%.
SY_NORMS = os.environ.get("SY_NORMS", "0") == "1"
if SY_NORMS:
    USED["alluvium"].append("sy1")
    BOUNDS["alluvium"]["sy1"] = (0.04, 0.20)
    PRIOR["alluvium"]["sy1"] = 0.10
# SY_FIT=1 (2026-12-27, swing shortfall, methodology v2 §9.2 test 1): in hard rock the shallow specific yield is the
# GEC norm times a factor fitted per region (0.4-1.6, prior 1), instead of the norm itself. WHY: the norm was fixed in
# the pilots because nothing held the storage and seepage absorbed any Sy error; with GRACE and the drainage prior in
# the fit a lower Sy (larger swing for the same water) can be tested. Needs SY_NORMS=1. Here "sy1" of a hard-rock
# region is the factor, not the yield.
SY_FIT = os.environ.get("SY_FIT", "0") == "1"
if SY_FIT and SY_NORMS:
    USED["hard_rock"].append("sy1")
    # SY_FIT_LO / SY_FIT_HI (2026-12-27): bounds of the factor; 0.5-1.5 keeps the yield inside the GEC minimum and
    # maximum of the weathered zone (basalt 1-3% around 2%), since at 0.4 three regions sat at the bound, below it
    BOUNDS["hard_rock"]["sy1"] = (float(os.environ.get("SY_FIT_LO", "0.4")), float(os.environ.get("SY_FIT_HI", "1.6")))
    PRIOR["hard_rock"]["sy1"] = 1.0
# RECESSION=1 (2026-12-21): drainage rises faster than linearly with the height of the water table above d0,
#   Dis = k x Sy1 x 1000 x (d0 - d1)^b, b fitted per region (1-3, prior 1.5), and the dry-season cap (telemetric
#   median recession) is doubled, since recession after wet monsoons exceeds the median (69 residual analysis).
RECESSION = os.environ.get("RECESSION", "0") == "1"
HARM_TARGET = os.environ.get("HARM_TARGET", "0") == "1"  # fit to harmonic-smoothed May/Nov levels (70)
if RECESSION:
    USED["alluvium"].append("b")
    USED["hard_rock"].append("b")
    PRIOR["alluvium"]["b"] = PRIOR["hard_rock"]["b"] = 1.5
# SEMI=1 (2026-12-21): the deep store in hard rock as semi-confined: storage coefficient down to 0.0003 (prior 0.003),
#   recovered by leakage; a fraction f of shallow-assigned pumping actually drawn from the deep store (fitted, 0-1,
#   prior 0.3), since the MI split of tube wells by depth is uncertain; deep wells weighted as shallow ones.
SEMI = os.environ.get("SEMI", "0") == "1"
if SEMI:
    BOUNDS["hard_rock"]["sy2"] = (0.0003, 0.05)
    PRIOR["hard_rock"]["sy2"] = 0.003
    PRIOR["hard_rock"]["f"] = 0.3
    USED["hard_rock"].append("f")
    # F_MAX=<0-1> (2026-12-29; default: no cap): upper bound of f. WHY: in the upper Bhima f ran to 0.99-1.0, so all
    # pumping came from the deep store; monsoon deep pumping then exceeds leakage in a third of the MWS and the deep
    # store falls over the monsoon, against 126 telemetric stations that rise 2.5 m (methodology 11.1).
    if "F_MAX" in os.environ:
        BOUNDS["hard_rock"]["f"] = (BOUNDS["hard_rock"].get("f", (0.0, 1.0))[0], float(os.environ["F_MAX"]))
# SEEP_CAP=<mm/day over the MWS> (2026-12-27; default 0 = no cap): seepage from water bodies is the rate s times the
# water-spread share of the MWS. WHY a cap: in E14a3 10% of the MWS carry 83% of this seepage and a few reach over
# 3,000 mm a year: MWS that are largely a reservoir or a river reach. A tank-bed rate applied to a deep reservoir
# over a full aquifer is not seepage the ground can take, and CGWB's other-source recharge already counts tanks and
# structures. The cap is per MWS and season, like CHANNEL_CAP for channels.
SEEP_CAP = float(os.environ.get("SEEP_CAP", "0"))
# SEEP_MAX (mm/day of water-spread area): upper bound of the seepage rate s (default 30)
if "SEEP_MAX" in os.environ:
    for _c in BOUNDS:
        BOUNDS[_c]["s"] = (0.0, float(os.environ["SEEP_MAX"]))
# HOMES=1 (open item 1): groundwater for homes and animals (67, people_animals_gw_mws.csv) is a known withdrawal.
HOMES = os.environ.get("HOMES", "0") == "1"
# Specific yield of store 1 fixed by aquifer sub-type (version 3): GEC-2015 norms (alluvium 0.08-0.16,
# weathered basalt 0.01-0.03, weathered granite/gneiss 0.01-0.03, sandstone 0.01-0.08 (shale lower),
# schist/quartzite 0.01-0.03); mid values taken. Fitting it with the recharge factor made both run to
# their bounds (a rise is recharge / Sy, so the two are not separable from levels alone).
SY1 = {"alluvium": 0.12, "basalt": 0.02, "granite_gneiss": 0.015, "sedimentary": 0.025, "schist_quartzite": 0.015}
# DUAL_S2=1 (2026-12-22, methodology §11): the hard-rock deep store gets two storage coefficients: the seasonal
#   (elastic) one sy2 for the swing within a water year, and a drained one sd2 for the net change over the year,
#   which sets the long-term trend. Within the year d2 = d2(June) - cumulative dS2 / (1000 sy2); at the end of the
#   summer season it is set to d2(June) - net yearly dS2 / (1000 sd2). sd2 fitted per region (0.2-8%, prior 1.5%).
DUAL_S2 = os.environ.get("DUAL_S2", "0") == "1"
TELE_DEEP = os.environ.get("TELE_DEEP", "0") == "1"  # telemetric deep wells as borewell observations (load())
# DUAL_ADD=1 (2026-12-25): with DUAL_S2, the deep head is a slow drained level (sd2) moved every season, plus an
#   elastic swing (sy2) for the season's departure from the usual seasonal path (the running mean of past years' net
#   change, spread by days), which is zero in May. Before, November and February used sy2 for the whole change since
#   June and May used sd2: a kharif deficit dropped November by several metres and May all but undid it with no water
#   coming in (381 hard-rock MWS, 27% of basalt < 750 mm, November > 2 m deeper than May in E7t)
DUAL_ADD = os.environ.get("DUAL_ADD", "0") == "1"
LEAK_MID = os.environ.get("LEAK_MID", "0") == "1"
NSUB = int(os.environ.get("SUBSTEPS", "1") or 1)
SUB_SHAPE = os.environ.get("SUB_SHAPE", "0") == "1"  # A7a part 2: substep shares from CoRE's fortnights (see load)  # A7a: substeps per season (8-10 = about fortnightly)  # leakage from mid-season heads (see simulate)
FRAC_YEAR = np.cumsum(np.array([153.0, 120.0, 92.0])) / 365.0
CANAL_RO = float(os.environ.get("CANAL_RO", "0"))
# CANAL_MULT=<x> (31 Dec 2026; default 1 = off): CGWB's other-source recharge is multiplied by x in the MWS crossed by a
# canal, block totals NOT kept. WHY: in the Gomti (alluvium, 15% of MWS crossed by canals) the fit raised rain recharge
# to 1.9 times CGWB's figure when allowed to, everywhere; if the water that is missing is canal seepage, it belongs
# along the canals and in the canal-running seasons, not in the rain recharge of every MWS. A trial value, not an
# estimate: the canal layer has no discharge or command area for Uttar Pradesh.
CANAL_MULT = float(os.environ.get("CANAL_MULT", "1") or 1)
# CANAL_DIST_MM=<M> (1 Jan 2027; default 0 = off): M mm a year of extra other-source recharge as the mean over all MWS
# that have a district figure, spread in proportion to the surface-water share of each MWS's district (FAO AQUASTAT
# district table, about 2001; useful-water-datasets static/fao_gmia, `to_core.py --csv`; file CANAL_DIST_FILE).
# WHY: with rain recharge held at the official figure the Ganga-plain fits lose storage faster than GRACE allows, and
# extra recharge placed along the canal LINES (CANAL_MULT up to 6) did not help: it flooded those MWS and drained away.
# Canal water is applied over the whole command, so its seepage and return belong where surface water irrigates.
# A trial amount, not an estimate: the table gives areas, not volumes. Split between monsoon and the rest of the year
# as the basin's existing other-source recharge is.
# RO_NM_BLANK=skip (1 Jan 2027; default "zero" = as before): what to do with a block-year whose NON-MONSOON
# other-source recharge is blank in our CGWB table. Until now a blank counted as zero. For every Uttar Pradesh block
# the 2023 and 2024 rows are blank there and only 2025 has a figure, so the three-year mean the model uses held about
# a fifth of the 2025 figure (Gomti 30 against 144 mm a year, middle Ganga 25 against 150, Yamuna 19 against 62).
# With "skip" a block-year with a blank non-monsoon figure is left out of the mean, so the years that have both
# figures decide. WHY a switch: the published fits were made with the old reading and must stay reproducible.
RO_NM_BLANK = os.environ.get("RO_NM_BLANK", "zero")
# CGWB_SPLIT=merge (2 Jan 2027; default "" = as before). In the parsed tables of Chhattisgarh (2024, 2025) and of 26
# Karnataka blocks (2024) a block sits on two rows, recharge on one and extraction on the other. The return flow from
# groundwater irrigation (RET_GW_CGWB x irrigation extraction) was then not taken off the row that carries the
# other-source recharge, which is too high by about 20 mm a year in the upper Mahanadi (98 against 78). With "merge"
# the blank extraction of a row is filled from the block's other row of the same state and year.
CGWB_SPLIT = os.environ.get("CGWB_SPLIT", "")
CANAL_DIST_MM = float(os.environ.get("CANAL_DIST_MM", "0") or 0)
CANAL_DIST_FILE = os.environ.get("CANAL_DIST_FILE", "") or str(I / "gmia_sw_share_mws.csv")
# JALDOOT=w: add clean Jaldoot May->Oct changes (74) as extra observations, each counting w (0 = off); only states
# where < 20 % of both-level pairs fall over the monsoon by > 1 m; never scored in validation
JALDOOT = float(os.environ.get("JALDOOT", "0"))
# JAN_TARGET=w (plan A7b, 26 Dec 2026): the January campaign reading of the observation wells as an extra target.
# WHY: the fit sees only May and November, so the dry-season fall (November to May) is one number and the model is
# free to place it early (rabi) or late (summer); how fast the level falls just after the monsoon is what the
# drainage rate does, and nothing in the wells pins it. The November-to-January change (span 2) is predicted as
# JAN_FRAC of the modelled rabi-season change (rabi runs 10 November - 28 February; the January campaign is in
# the first ten days of January: about 0.55 of the season) and enters the fit with weight w. These rows are fitted
# to, not scored: the tests keep to the May-November and November-May changes so that runs stay comparable.
# August (within the monsoon) is not used: the rise is not even through the season. 0 (default) = off.
JAN_TARGET = float(os.environ.get("JAN_TARGET", "0"))
JAN_FRAC = float(os.environ.get("JAN_FRAC", "0.55"))
# DROP_TEHSILS=a,b,...: leave these tehsils out of the run entirely (e.g. to fit the old pilot set on new inputs)
DROP_TEHSILS = [t.strip() for t in os.environ.get("DROP_TEHSILS", "").split(",") if t.strip()]
# T_PRIORS=pdf (2026-12-22, methodology §12): prior transmissivity per aquifer sub-type from the hydrogeology chapters
#   of the CGWB state GWRA reports (exploratory drilling ranges, typical middle values, m2/day): alluvium 500
#   (80-6,700), basalt 30 (1-369, mostly <250), granite-gneiss 20 (<1-630, mostly 5-80), schist-quartzite 15
#   (0.9-186), sedimentary 50 (5-600); region logT prior centred there with a tighter width (SIG_T).
T_PRIORS = os.environ.get("T_PRIORS", "") == "pdf"
T_SUB = {"alluvium": 500.0, "basalt": 30.0, "granite_gneiss": 20.0, "schist_quartzite": 15.0, "sedimentary": 50.0}
SIG_T = 0.5
if DUAL_S2:
    USED["hard_rock"].append("sd2")
# DEEP_LAT=1 (2026-12-24, plan A2): Darcy flow between neighbouring hard-rock deep stores (fractured zone), as the
#   shallow stores have, with its own transmissivity T2 per region (0.5-500 m2/day; prior the sub-type's CGWB
#   exploratory-drilling T under T_PRIORS, which comes from borewells into the fractured zone, else 20). Heads are
#   elevation - d2; pairs with an alluvium MWS on either side carry none (alluvium has no deep store). A deep draw
#   (industry, borewells) then draws water from its neighbours' deep stores, not from its own alone.
DEEP_LAT = os.environ.get("DEEP_LAT", "0") == "1"
# WELL_LIMIT=1 (2026-12-24, plan A2): pumping stops where the wells run dry. Each MWS gets the depth distribution of its
#   tehsil's in-use wells from the 6th MI Census (village medians and 75th percentiles as lognormals, spread at least
#   15%, weighted by water pumped (HP x hours) or else by wells in use; dug wells for the shallow store, medium and
#   deep tube wells for the deep, shallow tube wells with whichever they resemble in the tehsil (median within 1.5 x
#   the dug wells' 75th percentile: shallow); in alluvium all for the single store). Each
#   season the share of wells shallower than the water table cannot pump: pumping = demand x (1 - dry share), and the
#   unmet part is reported as shortfall1/shortfall2 (lost to water users, not drawn from the aquifer). Return flow
#   falls with it. The depth compared is anchored: the measured November depth of the MWS's own wells (else the
#   median of its tehsil's MWS of the same class that year) plus the model's change since; where no measurement
#   exists in or before that year the model's own depth is used (flag well_anchor = model).
WELL_LIMIT = os.environ.get("WELL_LIMIT", "0") == "1"
# SHALLOW_BOTTOM=1 (2026-12-25, plan A2b): a bottom to the hard-rock shallow store (weathered zone) at the 75th
#   percentile of the depths of its tehsil's dug and shallow tube wells (MI Census; these wells are dug or bored down to
#   the base of the weathered zone). The anchored water table (November-reset, as under WELL_LIMIT) cannot fall below
#   it through pumping: pumping that would take it lower is unmet (shortfall1); other outflows (leakage, lateral)
#   still act, so the balance stays closed. Where a November reset puts the table below the bottom, the bottom there
#   only stops further pumping. Writes the room left above d0 and the whole
#   bucket (room1, bucket1, mm), which decide whether recharge works can add storage.
# SY_LAYERS=1 (plan A2b): specific yield of the hard-rock shallow store falls with depth: sy1 down to the split depth
#   (halfway between d0 and the bottom), sy1 x m below it, m fitted per class (0.2-1, prior 0.5). Needs a bottom.
SHALLOW_BOTTOM = os.environ.get("SHALLOW_BOTTOM", "0") == "1"
# DEEPEN=1 (2026-12-25, for what-if queries with WELL_LIMIT): unmet dry-season demand on the shallow store moves to the
#   deep store (wells deepened, new bores) in the share of deep wells still working; the rest stays unmet.
DEEPEN = os.environ.get("DEEPEN", "0") == "1"
# LAT_CAP=1 (2026-12-25): lateral flow between a pair of MWS in a season at most half the volume that would level
#   their water tables (no overshoot when T is high; see the cap in simulate)
LAT_CAP = os.environ.get("LAT_CAP", "0") == "1"
# CHANNEL_RAMP=<m> (2026-12-25): channel seepage rises linearly over the first <m> metres below d0 and is capped at the
#   water that refills the table to d0, instead of switching on fully at d0 (a 1 cm crossing gave 18 mm, about 0.9 m
#   of rise, in a U4 query)
CHANNEL_RAMP = float(os.environ.get("CHANNEL_RAMP", "0") or 0)
SY_LAYERS = os.environ.get("SY_LAYERS", "0") == "1"
# SY_TOP=<m> with SY_TOP_MULT=<x> (2026-12-27): in hard rock the top <m> metres below the ground hold x times the
#   specific yield of the weathered rock below (soil and saprolite drain more water per metre than the rock under
#   them). Why: with one low yield (0.008-0.017) for the whole column, a good monsoon filled the shallow store to the
#   surface in half of the MWS (E20f2: modelled November median 0 m at the open wells, measured 3.3 m; quick spill
#   72 mm a year), because the fit is on seasonal changes and nothing held the level itself. Only the conversion
#   between storage and depth changes (and the spill at the surface with it); the rate laws keep sy1. Off (0) by
#   default; not to be combined with SHALLOW_BOTTOM or SY_LAYERS.
SY_TOP = float(os.environ.get("SY_TOP", "0") or 0)
RECH_MIX = float(os.environ.get("RECH_MIX", "0") or 0)  # see load(): recharge timing between soil spill and rain
SY_TOP_MULT = float(os.environ.get("SY_TOP_MULT", "4") or 4)
# SY_TOP_GRADE=<m> (2026-12-31; default 0 = the step): the yield falls from SY_TOP_MULT x sy1 to sy1 linearly over
#   <m> metres centred on SY_TOP, in place of a step at SY_TOP. WHY: with a step, the same draw lowers the level
#   SY_TOP_MULT times more once the May level is below SY_TOP than above it, so a what-if effect jumps between years
#   whose levels sit on either side of the line (Mahanadi example: a textile unit lowers the level 0.7 m in years
#   with a May level of 4.0-4.4 m and 2.6 m in years at 6.5-6.8 m). Weathered rock grades into fresh rock; the total
#   water held down to the bottom of the graded zone is the same as with the step.
SY_TOP_GRADE = float(os.environ.get("SY_TOP_GRADE", "0") or 0)


def top_deficit(z, syv, mt):
    """water missing (mm) between the surface and depth z (m) with the top zone; syv = sy1 x 1000 (mm per m)"""
    if SY_TOP_GRADE <= 0:
        return syv * (mt * np.minimum(z, SY_TOP) + np.maximum(z - SY_TOP, 0.0))
    g = SY_TOP_GRADE
    z0 = max(SY_TOP - g / 2, 0.0)
    x = np.clip(z - z0, 0.0, g)
    return syv * (mt * np.minimum(z, z0) + mt * x - (mt - 1) * x * x / (2 * g) + np.maximum(z - z0 - g, 0.0))


def top_depth(deficit, syv, mt):
    """inverse of top_deficit: the depth (m) at which that much water (mm) is missing; negative above the surface"""
    c = deficit / syv
    if SY_TOP_GRADE <= 0:
        return np.where(c <= mt * SY_TOP, c / mt, SY_TOP + c - mt * SY_TOP)
    g = SY_TOP_GRADE
    z0 = max(SY_TOP - g / 2, 0.0)
    c1 = mt * z0
    c2 = c1 + g * (mt + 1) / 2
    k = np.maximum(mt - 1, 1e-9) / g
    x = np.where(mt > 1, (mt - np.sqrt(np.maximum(mt * mt - 2 * k * np.clip(c - c1, 0.0, c2 - c1), 0.0))) / k, np.clip(c - c1, 0.0, None))
    return np.where(c <= c1, c / mt, np.where(c <= c2, z0 + x, z0 + g + (c - c2)))
# POND_STORE=1 (2026-12-28; default off): ponds and tanks get a volume. WHY: the surface store was only a water-spread
# share; seepage from water bodies was drawn from it without a check that the water was there, and all runoff went to
# streams although part of it fills ponds. With the switch, in MWS that hold no reservoir or river polygon: (a) the
# monsoon rise of the pond volume is taken off the runoff passed to streams; (b) seepage from water bodies is limited
# to the water the ponds can supply: in the monsoon the local runoff left after the rise, in winter and summer the fall
# of the detected pond volume over the season. Volumes: data/interim/pond_store_<BASIN>_mws.csv.gz (script 83: 0.5 x
# detected water area x typical depth). MWS with a reservoir or river polygon are left as before (their water does
# not come from local runoff). NOT in this version: open-water evaporation is not taken from the pond (the fall of the
# volume is all given to seepage, an upper bound); monsoon seepage is not taken off the stream.
POND_STORE = int(os.environ.get("POND_STORE", "0") or 0)
RO_CAP = float(os.environ.get("RO_CAP", "0") or 0)  # see load(): cap on CGWB other-source recharge per MWS
# RO_ROOM=<m> (2026-12-28; default 0 = off): CGWB's other-source recharge (canal and tank seepage, return flow) enters
# in full where the shallow water table is deeper than <m> metres and tapers linearly to nothing as the table reaches
# the ground. WHY: seepage from a canal or tank bed is driven by the head between it and the water table and stops
# when the table stands at the bed; the block figure assumes it always enters. A fixed cap (RO_CAP) mended the MWS that
# stand at the surface in November but also cut recharge where the ground has room, and with it the drainage the
# gauges ask for. The part that does not enter stays surface water and is not counted in the groundwater balance.
RO_ROOM = float(os.environ.get("RO_ROOM", "0") or 0)
WL_GRID = np.arange(0, 401.0)  # depth grid for the dry-share tables, m
if DEEP_LAT:
    USED["hard_rock"].append("logT2")
if os.environ.get("SY_LAYERS", "0") == "1":
    USED["hard_rock"].append("sym")
# DEEP_RECH=1 (2026-12-25, approved): a share r2 of the rain recharge in hard rock goes straight to the deep
#   (fractured) store, through fractures and borewell shafts, instead of reaching it only by leakage from the weathered
#   zone (fitted per class and region, 0-0.9, prior 0.25). Why: the deep store gained little or lost water in the
#   monsoon and filled in the rabi (kharif borewell pumping against small leakage), while deep wells rise in the
#   monsoon; this made November borewell levels deeper than May at 381 MWS (E7t) and defeated DUAL_ADD (E7x)
DEEP_RECH = os.environ.get("DEEP_RECH", "0") == "1"
if DEEP_RECH:
    USED["hard_rock"].append("r2")
    PRIOR["hard_rock"]["r2"] = 0.25
# REGIONS=finer (2026-12-22, methodology §13): read regions from mws_regions_pilots_finer.csv (regions split by
#   regolith thickness, 72_finer_regions.py) instead of mws_regions_pilots.csv.
import rainsrc  # noqa: E402
REGION_FILE = "mws_regions_pilots_finer.csv" if os.environ.get("REGIONS", "") == "finer" else f"mws_regions_pilots{rainsrc.TAG}.csv"
# REGIONS_FILE=<name in data/interim> (2026-12-27): the regions table by name, e.g. the CoRE-rain regions with RAIN=imd,
# to tell apart what the changed rain does and what the changed grouping of MWS into regions does
REGION_FILE = os.environ.get("REGIONS_FILE", REGION_FILE)
DEEP_WEIGHT = 1.0 if os.environ.get("SEMI", "0") == "1" else 0.5  # deep-store observations count half, unless SEMI=1
DEEP_SHRINK = float(os.environ.get("DEEP_SHRINK", "0"))  # see setup: deep-store prior width by deep wells per region
SIG_CLASS, SIG_REGION = 1.5, 0.7   # prior widths in logit units: class around prior, region around class


def logit(p):
    return np.log(p / (1 - p))


# SINGLE_STORE=sedimentary[,schist_quartzite] (30 Dec 2026, upper Mahanadi): the named rock types get one store, as
# alluvium does: no deep store, no leakage, all pumping from the one store, deep wells read against it. WHY: in the
# consolidated sedimentary rock of the upper Mahanadi the deep store, which only pumping drains, gained 43 mm a year
# while 258 wells show no trend; the census puts 93% of pumping in deep wells there, so the two stores are in practice
# one body of water tapped at two depths. The one-store class then takes the hard-rock ranges for transmissivity and
# for the specific-yield factor (the yield stays the GEC norm of each MWS times that factor), not alluvium's. Not for a
# basin that also has true alluvium (the two would share class values): the load stops there.
# ALLUVIUM_TWO=1 (1 Jan 2027; default off; user: "worth trying the shallow and deep stores in Yamuna Middle"): alluvium
# gets two stores as hard rock has: a shallow one read by dug wells over a deeper one read by tube wells, with leakage
# between them. WHY: in the Yamuna Middle 236 deep wells in alluvium stand at a November median of 30.0 m against 10.2 m
# at 351 open wells, and the single store gives about 13 m for both; all alluvium pumping sat on the one store although
# the Minor Irrigation Census assigns 27% of it to deep tube wells and 20% to medium ones. With the switch:
#   * structure: D.two marks every MWS with two stores (hard rock, and alluvium); alluvium keeps its own class for
#     priors, bounds and class values (its shallow yield, transmissivity, recharge), and gains the deep-store
#     parameters with hard rock's ranges; it gets NO top zone (that belongs to weathered rock);
#   * pumping: the withdrawal table has no deep share in alluvium, so ALLU_DEEP_SHARE of each MWS's pumping is drawn
#     from the deeper store (default 0.47 = deep + medium tube wells' share of census volumes in the Yamuna Middle);
#   * wells: deep wells in alluvium become targets of the deeper store.
ALLUVIUM_TWO = os.environ.get("ALLUVIUM_TWO", "0") == "1"
ALLU_DEEP_SHARE = float(os.environ.get("ALLU_DEEP_SHARE", "0.47") or 0.47)
if ALLUVIUM_TWO:
    for _nm in USED["hard_rock"]:
        if _nm == "sy1" or _nm in USED["alluvium"]:
            continue
        USED["alluvium"].append(_nm)
        BOUNDS["alluvium"].setdefault(_nm, BOUNDS["hard_rock"][_nm])
        PRIOR["alluvium"].setdefault(_nm, PRIOR["hard_rock"][_nm])
SINGLE_STORE = [x for x in os.environ.get("SINGLE_STORE", "").split(",") if x]
if SINGLE_STORE:
    for _nm in ("logT", "sy1"):
        BOUNDS["alluvium"][_nm] = BOUNDS["hard_rock"][_nm]
        PRIOR["alluvium"][_nm] = PRIOR["hard_rock"][_nm]
    if "sy1" in USED["hard_rock"] and "sy1" not in USED["alluvium"]:
        USED["alluvium"].append("sy1")
    if "sy1" not in USED["hard_rock"] and "sy1" in USED["alluvium"]:
        USED["alluvium"].remove("sy1")


def to_unit(cls, name, v):
    lo, hi = BOUNDS[cls][name]
    return np.clip((v - lo) / (hi - lo), 1e-4, 1 - 1e-4)


def from_logit(cls, name, z):
    lo, hi = BOUNDS[cls][name]
    return lo + (hi - lo) / (1 + np.exp(-z))


# ---------------------------------------------------------------------------------------------- inputs
def season_of(d):
    m = d.dt.month
    s = np.select([m.between(6, 10), (m >= 11) | (m <= 2)], [0, 1], 2)
    y = np.where(m >= 6, d.dt.year, d.dt.year - 1)
    return s, y


# BLOCK_JOIN=state (2026-12-26): how the block polygons (SOGE layer, overlaid on MWS by area in 09d) are joined to
# the figures parsed from the CGWB reports, which the layer does not carry (rain and other-source recharge). Until
# now the join was by block name alone; 193 names occur under more than one state in the national table, so a block
# could take another state's figure. With BLOCK_JOIN=state the join is by state and block name, and by name alone
# only where that name occurs in a single state. Default "name" keeps earlier runs reproducible.
BLOCK_JOIN = os.environ.get("BLOCK_JOIN", "name")


def _nm(x):
    return (x.astype(str).str.lower().str.replace(" state compilation", "", regex=False)
            .str.replace(r"[^a-z0-9]", "", regex=True))


# the SOGE layer names states by code (KA, MH, GA), the CGWB reports by name
STATE_CODES = {"AP": "andhra pradesh", "AR": "arunachal pradesh", "AS": "assam", "BR": "bihar", "CG": "chhattisgarh",
               "CT": "chhattisgarh", "GA": "goa", "GJ": "gujarat", "HR": "haryana", "HP": "himachal pradesh",
               "JH": "jharkhand", "KA": "karnataka", "KL": "kerala", "MP": "madhya pradesh", "MH": "maharashtra",
               "MN": "manipur", "ML": "meghalaya", "MZ": "mizoram", "NL": "nagaland", "OD": "odisha", "OR": "odisha",
               "PB": "punjab", "RJ": "rajasthan", "SK": "sikkim", "TN": "tamil nadu", "TG": "telangana",
               "TS": "telangana", "TR": "tripura", "UP": "uttar pradesh", "UK": "uttarakhand", "UT": "uttarakhand",
               "WB": "west bengal", "AN": "andaman and nicobar islands", "CH": "chandigarh", "DL": "delhi",
               "DN": "dadra and nagar haveli and daman and diu", "DD": "dadra and nagar haveli and daman and diu",
               "JK": "jammu and kashmir", "LA": "ladakh", "LD": "lakshadweep", "PY": "puducherry"}


def _st(x):
    x = x.astype(str).str.strip()
    return _nm(x.str.upper().map(STATE_CODES).fillna(x)).str.replace("and", "", regex=False)


def block_join(c, b, cols):
    """per block of the layer b (state, block): median of c[cols] over the rows of the parsed table c for that block"""
    c = c.copy()
    c["u"] = c.unit.str.lower().str.strip()
    by_name = c.groupby("u")[cols].median()
    out = by_name.reindex(b.block.str.lower().str.strip()).set_axis(b.index)
    if BLOCK_JOIN != "state" or "state" not in b or "state" not in c:
        return out
    c["su"] = _st(c.state) + "|" + _nm(c.unit)
    by_state = c.groupby("su")[cols].median()
    n_states = c.groupby(_nm(c.unit)).state.agg(lambda v: _st(v).nunique())
    key = _st(b.state) + "|" + _nm(b.block)
    st = by_state.reindex(key).set_axis(b.index)
    uniq = (n_states.reindex(_nm(b.block)).set_axis(b.index) == 1)
    new = st.where(st[cols[0]].notna(), out.where(uniq, np.nan))
    hit, fb = st[cols[0]].notna(), st[cols[0]].isna() & uniq & out[cols[0]].notna()
    changed = (out[cols[0]].notna() & ((new[cols[0]] - out[cols[0]]).abs() > 1e-6 * out[cols[0]].abs().clip(lower=1))) \
        | (out[cols[0]].notna() & new[cols[0]].isna())
    print(f"block join by state: {int(hit.sum())} of {len(b)} blocks by state and name, {int(fb.sum())} by a name "
          f"found in one state only, {int(new[cols[0]].isna().sum())} without a figure; {int(changed.sum())} differ "
          f"from the join by name alone ({cols[0]})", flush=True)
    return new


# AREA_FILL=1 (30 Dec 2026, upper Tapi): the CGWB table has the volumes but no area for some states' blocks (every
# Madhya Pradesh block in 2023-25), so their mm came out empty and their MWS took the median of the rock class. With
# the switch the block's area in the assessment-unit layer is used where the table has none. It is the whole block,
# hills included, so the mm come out somewhat low where CGWB leaves hilly land out. Off by default.
AREA_FILL = os.environ.get("AREA_FILL", "0") == "1"


def table_area(c, worthy=True):
    """area (ha) per row of the CGWB table c: recharge-worthy, else total, else (AREA_FILL) the layer's block area"""
    area = c.recharge_worthy_area_ha.fillna(c.total_area_ha) if worthy else c.total_area_ha.copy()
    if not AREA_FILL:
        return area
    b = pd.read_csv(I / "gwra_blocks_2024.csv.gz")
    if "state" in b and "state" in c:
        kb, kc = _st(b.state) + "|" + _nm(b.block), _st(c.state) + "|" + _nm(c.unit)
    else:
        kb, kc = _nm(b.block), _nm(c.unit)
    la = b.assign(k=kb.values).drop_duplicates("k").set_index("k").block_area_ha
    fill = pd.Series(la.reindex(kc.values).values, index=c.index)
    n = int((area.isna() & fill.notna()).sum())
    if n:
        print(f"AREA_FILL: layer block area used for {n} table rows without an area", flush=True)
    return area.fillna(fill)


def cgwb_rain_recharge(uids):
    c = pd.read_csv(P / "cgwb_block_resources.csv")
    c["u"] = c.unit.str.lower().str.strip()
    area = table_area(c)
    c["rr_mm"] = (c.rech_rain_monsoon.fillna(0) + c.rech_rain_nonmonsoon.fillna(0)) / area * 1000
    c.loc[c.rech_rain_monsoon.isna(), "rr_mm"] = np.nan
    b = pd.read_csv(I / "gwra_blocks_2024.csv.gz")
    b["rr"] = block_join(c[c.year.isin([2023, 2024, 2025])], b, ["rr_mm"]).rr_mm.values
    m = pd.read_csv(I / "mws_gwra_blocks_2024.csv.gz", dtype={"uid": str}).merge(b[["block_idx", "block", "rr"]],
                                                                                  on="block_idx")
    m = m.dropna(subset=["rr"])
    v = (m.rr * m.intersect_ha).groupby(m.uid).sum() / m.groupby("uid").intersect_ha.sum()
    return v.reindex(uids)


# Recharge from sources other than rain (canal seepage, tanks and ponds, water conservation structures and
# return flow of irrigation, CGWB GWRA "other sources"), added 2026-12-20. CGWB lumps return flow from
# groundwater irrigation into the same figure, and the model already returns RET x pumping, so that part is
# removed: other_nonGW = max(other - 0.25 x CGWB irrigation extraction, 0). Monsoon part goes to kharif, the
# non-monsoon part to rabi and zaid by days. OTHER_RECHARGE=0 (environment) switches it off.
OTHER_RECHARGE = os.environ.get("OTHER_RECHARGE", "1") != "0"
# Which wells observe the deep store (fractured zone / deeper alluvium). Variants (2026-12-20):
#   default : every ABY point, tube/bore/piezometer types, or deeper than 30 m (the original rule)
#   aby_type: as default, but ABY points go by their own type (ABY dug wells are shallow)
#   d20, d50: as aby_type with the depth threshold at 20 m or 50 m
#   thick   : as aby_type, but a well of known depth is deep when it goes below the soil + sediment thickness at the
#             well (Pelletier, 3 x 3 cells) + 5 m, i.e. below the weathered zone; dug wells stay shallow
DEEP_RULE = os.environ.get("DEEP_RULE", "default")
# DIS_CAP=1 (2026-12-20): natural drainage of the shallow store in the dry seasons (rabi, zaid) may not exceed the
# recession that India-WRIS telemetric wells show at shallow depth (0-6 m below ground, Nov-Apr month-to-month fall,
# 51 stations in the pilots), times the store's specific yield. That fall also contains pumping, so it is an upper
# bound on drainage. Median falls: granite-gneiss 0.185 m/month (287 steps), basalt 0.48 (28), sedimentary 0.16 (36),
# alluvium 0.17 (12, few); schist-quartzite takes granite's. Cap in mm/day = fall x Sy1 x 1000 / 30.
DIS_CAP = os.environ.get("DIS_CAP", "0") == "1"
CLASS_SIG = {kv.split(":")[0]: float(kv.split(":")[1]) for kv in os.environ.get("CLASS_SIG", "").split(",") if ":" in kv}
REGION_SIG = {kv.split(":")[0]: float(kv.split(":")[1]) for kv in os.environ.get("REGION_SIG", "").split(",") if ":" in kv}
DIS_D0 = os.environ.get("DIS_D0", "0") == "1"  # drainage never takes the table below d0 within a season
# CLOSED=1 (environment; water-balance plan step 6, 2026-12-20): the shallow store gets the terms the closure audit
# (63) found missing or unaccounted, each from data or with a physical bound:
#   seepage from water bodies and canals = s x water-spread share of the MWS in that season (LULC water classes:
#     kharif k+kr+krz, rabi kr+krz, summer krz) x days; s in mm/day of the water-spread area, fitted per region,
#     bounded 0-30 mm/day (tank and canal-bed seepage rates), weak prior 2 mm/day;
#   tree uptake from groundwater (62);
#   industrial pumping: CGWB block industrial extraction spread over the MWS by built-up share, to the deep store in
#     hard rock; no return flow.
#   Recharge timing follows soil spill below the root zone from 62 run with ROOT_SCALE (default 2), the deeper root
#   zone the audit pointed to; the recharge amount stays at the CGWB block value.
#   Drainage is capped by the telemetric recession (DIS_CAP is switched on with CLOSED).
# DIS_CAP_WET=<x> (2026-12-29; default 1: no change): the drainage cap is multiplied by x in the regions of the
# wettest rainfall band (P>1000). WHY: the cap comes from the winter fall of shallow wells on the Deccan plateau. At
# the three undammed Tunga gauges (Western Ghats, IMD rain 2,000-3,400 mm) measured baseflow is 290-380 mm in
# November-February, about 2.5-3 mm/day, against a cap of 0.27-0.55 mm/day: there the cap, not the data, set the
# drainage (97% of MWS-seasons at the cap), and the model drained an eighth of what the gauges measure.
DIS_CAP_WET = float(os.environ.get("DIS_CAP_WET", "1"))
CLOSED = os.environ.get("CLOSED", "0") == "1"
ROOT_SCALE = os.environ.get("ROOT_SCALE", "2")
if CLOSED:
    DIS_CAP = True
FALL_M_MONTH = {"granite_gneiss": 0.185, "schist_quartzite": 0.185, "basalt": 0.48, "sedimentary": 0.16,
                "alluvium": 0.17}
RET_GW_CGWB = 0.25


def industrial_mm(uids):
    """CGWB industrial extraction per block (latest assessment, ham) spread over its MWS by built-up share:
    mm/yr = block industrial extraction / block area x (MWS built-up share / mean built-up share of the block's
    pilot MWS). factory_csr is not used yet (point data not fetched)."""
    c = pd.read_csv(P / "cgwb_block_resources.csv")
    c = c[c.year.isin([2023, 2024, 2025])].sort_values("year").drop_duplicates("unit", keep="last")
    c["u"] = c.unit.str.lower().str.strip()
    ind_mm = (c.extraction_ind.fillna(0) / table_area(c, worthy=False) * 1000).groupby(c.u).first()
    b = pd.read_csv(I / "gwra_blocks_2024.csv.gz")
    m = pd.read_csv(I / "mws_gwra_blocks_2024.csv.gz", dtype={"uid": str}).merge(b[["block_idx", "block"]],
                                                                                  on="block_idx")
    m["u"] = m.block.str.lower().str.strip()
    lu = pd.read_csv(P / "rural_mws.csv", dtype={"uid": str}).set_index("uid").built
    m["built"] = m.uid.map(lu)
    m = m.dropna(subset=["built"])
    mb = (m.built * m.intersect_ha).groupby(m.u).sum() / m.groupby("u").intersect_ha.sum()
    m["v"] = m.u.map(ind_mm).fillna(0) * m.built / m.u.map(mb).replace(0, np.nan)
    v = (m.v.fillna(0) * m.intersect_ha).groupby(m.uid).sum() / m.groupby("uid").intersect_ha.sum()
    return np.nan_to_num(np.array(v.reindex(uids).values, dtype=float))


def cgwb_other_recharge(uids):
    c = pd.read_csv(P / "cgwb_block_resources.csv", low_memory=False)
    c["u"] = c.unit.str.lower().str.strip()
    area = table_area(c)
    om = c.rech_other_monsoon / area * 1000
    on = c.rech_other_nonmonsoon.fillna(0) / area * 1000
    ir = c.extraction_irr
    if CGWB_SPLIT == "merge":
        keys = ([c.state.astype(str).str.lower().str.strip()] if "state" in c else []) + [c.u, c.year]
        fill = ir.groupby(keys).transform("max")
        n = int((ir.isna() & fill.notna() & c.rech_other_monsoon.notna() & c.year.isin([2023, 2024, 2025])).sum())
        ir = ir.where(ir.notna(), fill)
        print(f"CGWB_SPLIT=merge: irrigation extraction taken from the block's other row of the same year for {n} "
              f"block-years that carry recharge on one row and extraction on another")
    irr = ir.fillna(0) / area * 1000
    tot = (om + on)
    keep = (tot - RET_GW_CGWB * irr).clip(lower=0)
    frac = (keep / tot.where(tot > 0)).fillna(0)
    c["om"], c["on"] = om * frac, on * frac
    if RO_NM_BLANK == "skip":
        blank = c.rech_other_nonmonsoon.isna() & c.year.isin([2023, 2024, 2025]) & c.om.notna()
        c.loc[blank, ["om", "on"]] = np.nan
        print(f"RO_NM_BLANK=skip: {int(blank.sum())} block-years with a blank non-monsoon other-source figure left out "
              f"(by year: {c[blank].year.value_counts().sort_index().to_dict()})")
    c = c[c.year.isin([2023, 2024, 2025]) & c.om.notna()]
    b = pd.read_csv(I / "gwra_blocks_2024.csv.gz")
    b[["om", "on"]] = block_join(c, b, ["om", "on"]).values
    m = pd.read_csv(I / "mws_gwra_blocks_2024.csv.gz", dtype={"uid": str}).merge(
        b[["block_idx", "block", "om", "on"]], on="block_idx")
    m = m.dropna(subset=["om"])
    out = pd.DataFrame({k: (m[k] * m.intersect_ha).groupby(m.uid).sum() / m.groupby("uid").intersect_ha.sum()
                        for k in ["om", "on"]})
    if CANAL_RO > 0:
        # CANAL_RO=g (2026-12-22): inside each block, MWS crossed by a canal get (1 + g) times the share of the
        # block's other-source recharge (mostly canal seepage) of MWS without one; block totals are kept
        cv = pd.read_csv(I / "mws_covariates_pilots.csv", dtype={"uid": str}).set_index("uid").canal
        blk = m.sort_values("intersect_ha").groupby("uid").block.last()
        area = m.groupby("uid").intersect_ha.sum()
        w = 1 + CANAL_RO * cv.reindex(out.index).fillna(0)
        b = blk.reindex(out.index)
        wm = (w * area.reindex(out.index)).groupby(b).transform("sum") / area.reindex(out.index).groupby(b).transform("sum")
        out = out.mul(w / wm, axis=0)
        print(f"CANAL_RO={CANAL_RO}: {int(cv.reindex(out.index).fillna(0).sum())} canal MWS weighted")
    if CANAL_MULT != 1:
        cv = pd.read_csv(I / "mws_covariates_pilots.csv", dtype={"uid": str}).set_index("uid").canal
        cm = cv.reindex(out.index).fillna(0) > 0
        before = float(out.sum(axis=1).mean())
        out = out.mul(np.where(cm, CANAL_MULT, 1.0), axis=0)
        print(f"CANAL_MULT={CANAL_MULT}: {int(cm.sum())} canal MWS; mean other-source recharge {before:.0f} -> "
              f"{float(out.sum(axis=1).mean()):.0f} mm a year over all MWS, {float(out[cm].sum(axis=1).mean()):.0f} in canal MWS")
    out = out.reindex(uids)
    if CANAL_DIST_MM > 0:
        g = pd.read_csv(CANAL_DIST_FILE, dtype={"mws_id": str}).drop_duplicates("mws_id").set_index("mws_id").sw_share
        w = g.reindex(out.index)
        have = w.notna()
        if have.sum() < 0.5 * len(out) or not float(w[have].mean()) > 0:
            raise SystemExit(f"CANAL_DIST_MM: only {int(have.sum())} of {len(out)} MWS have a district surface-water "
                             f"share in {CANAL_DIST_FILE}")
        add = CANAL_DIST_MM * (w / float(w[have].mean())).fillna(0.0)          # mean over MWS with a figure = M
        tot = out.fillna(0).sum(axis=0)
        fm = float(tot["om"] / tot.sum()) if float(tot.sum()) > 0 else 0.5     # the basin's own monsoon share
        before = float(out.fillna(0).sum(axis=1).mean())
        out = out.fillna(0)
        out["om"] += add * fm
        out["on"] += add * (1 - fm)
        print(f"CANAL_DIST_MM={CANAL_DIST_MM:g}: {int(have.sum())} of {len(out)} MWS with a district share "
              f"(median {float(w[have].median()):.2f}, 10th-90th pct {float(w[have].quantile(0.1)):.2f}-"
              f"{float(w[have].quantile(0.9)):.2f}); mean other-source recharge {before:.0f} -> "
              f"{float(out.sum(axis=1).mean()):.0f} mm a year, largest added {float(add.max()):.0f}; "
              f"{fm:.0%} of it in the monsoon")
    return out


def same_station_map():
    """canonical well id for stations listed under two sources (wells_stations.csv same_as)"""
    st = pd.read_csv(P / "wells_stations.csv", dtype=str, usecols=["source", "station_id", "same_as"])
    st = st[st.same_as.notna()]
    parent = {}

    def find(x):
        while parent.get(x, x) != x:
            x = parent[x]
        return x
    for a, bs in zip(st.source + ":" + st.station_id, st.same_as):
        for b in str(bs).split(";"):
            b = b.strip()
            if b:
                ra, rb = find(a), find(b)
                if ra != rb:
                    parent[max(ra, rb)] = min(ra, rb)
    return {k: find(k) for k in list(parent)}


class Data:
    pass


def deep_rule(lv):
    wt = lv.well_type.fillna("").str.lower()
    bore = wt.str.contains("tube|bore|piezo")
    dug = wt.str.contains("dug")
    dep = lv.well_depth_m
    if DEEP_RULE == "default":
        return (lv.source == "aby") | bore | (dep > 30)
    if DEEP_RULE in ("aby_type", "d20", "d50"):
        thr = {"aby_type": 30, "d20": 20, "d50": 50}[DEEP_RULE]
        return (bore | (dep > thr)) & ~(dug & ~(dep > thr))
    if DEEP_RULE == "thick":
        pc = pd.read_csv(I / "wells_point_covariates.csv", dtype={"station_id": str})
        th = lv.merge(pc[["source", "station_id", "thick_avg_m_3x3"]], on=["source", "station_id"],
                      how="left").thick_avg_m_3x3.values
        below = dep.values > (np.nan_to_num(th, nan=25.0) + 5)
        return pd.Series(np.where(dep.notna().values, below & ~dug.values, bore.values), index=lv.index)
    raise ValueError(DEEP_RULE)


def load():
    D = Data()
    f = pd.read_csv(I / "mws_fortnight_pilots.csv.gz", dtype={"uid": str})
    n0 = len(f)
    f = f.drop_duplicates(["uid", "date"])  # an MWS that straddles tehsils is listed under each of them (found 27 Dec 2026): one row per MWS and date
    f = rainsrc.swap(f, I)  # RAIN=imd: IMD's rain in place of CoRE's satellite rain (rainsrc.py)
    if len(f) < n0:
        print(f"fortnight table: {n0 - len(f)} repeated rows dropped", flush=True)
    if DROP_TEHSILS:
        f = f[~f.tehsil.isin(DROP_TEHSILS)]
        print(f"DROP_TEHSILS: {len(DROP_TEHSILS)} tehsils left out")
    f["d"] = pd.to_datetime(f.date)
    f["s"], f["y"] = season_of(f.d)
    f = f[f.y.isin(YEARS)]
    D.data_end = f.groupby("uid").d.max()  # last fortnight with CoRE data per MWS (nowcast: years not covered)
    f["sp"] = (f.precip_mm - f.runoff_mm - f.et_mm).clip(lower=0)
    f["dg"] = f.precip_mm - f.runoff_mm - f.et_mm
    info = f.drop_duplicates("uid").set_index("uid")
    reg = pd.read_csv(I / REGION_FILE, dtype={"uid": str}).set_index("uid")
    uids = [u for u in info.index if u in reg.index]
    D.uids, D.n = uids, len(uids)
    D.ix = {u: i for i, u in enumerate(uids)}
    _a = info.area_ha.reindex(uids)
    if _a.isna().any() and (I / "mws_centroids_pilots.csv").exists():
        # MWS whose fortnight rows carry no area (17 in Janjgir - Champa, upper Mahanadi, 30 Dec 2026): area from the
        # MWS outlines table, without which the lateral-flow system has no solution
        _c = pd.read_csv(I / "mws_centroids_pilots.csv", dtype={"uid": str})
        if "area_ha" in _c:
            _n = int(_a.isna().sum())
            _a = _a.fillna(_c.drop_duplicates("uid").set_index("uid").area_ha.reindex(uids))
            print(f"area: {_n} MWS without an area in the fortnight table, {_n - int(_a.isna().sum())} filled from the "
                  f"outlines table", flush=True)
    D.area = _a.values
    D.tehsil = info.tehsil.reindex(uids).values
    D.state = info.state.reindex(uids).values if "state" in info else np.array([""] * len(uids), dtype=object)
    D.subtype = reg.subtype.reindex(uids).values
    D.region = reg.region.reindex(uids).values
    D.wet_band = np.array([str(r).endswith("P>1000") for r in D.region])
    D.single = np.isin(D.subtype, SINGLE_STORE)
    if SINGLE_STORE:
        if (D.subtype == "alluvium").any():
            raise SystemExit("SINGLE_STORE is not for a sub-basin that also has alluvium MWS")
        print(f"SINGLE_STORE: {int(D.single.sum())} of {len(D.subtype)} MWS ({', '.join(SINGLE_STORE)}) run with one store", flush=True)
    D.cls = np.where((D.subtype == "alluvium") | D.single, "alluvium", "hard_rock")
    D.two = (D.cls == "hard_rock") | ((D.subtype == "alluvium") & ALLUVIUM_TWO)   # MWS with two stores (structure)
    if ALLUVIUM_TWO:
        print(f"ALLUVIUM_TWO: {int(((D.subtype == 'alluvium')).sum())} alluvium MWS run with two stores; "
              f"{ALLU_DEEP_SHARE:.0%} of their pumping from the deeper one", flush=True)
    ny, ns = len(YEARS), 3
    yi = {y: i for i, y in enumerate(YEARS)}

    def cube(col, df=f):
        a = np.zeros((D.n, ny, ns))
        g = df.groupby(["uid", "y", "s"])[col].sum()
        for (u, y, s), v in g.items():
            if u in D.ix:
                a[D.ix[u], yi[y], s] = v
        return a
    D.sp, D.dg, D.q = cube("sp"), cube("dg"), cube("runoff_mm")
    D.seep_lim = None
    if POND_STORE:
        tag = os.environ.get("POND_TAG", "KRU")
        pv = pd.read_csv(I / f"pond_store_{tag}_mws.csv.gz", dtype={"uid": str})
        pc = pd.read_csv(P / f"pond_store_{tag}_classes.csv", dtype={"uid": str}).set_index("uid")
        vol = np.zeros((D.n, ny, ns))
        smap = {"K": 0, "R": 1, "Z": 2}
        for u, y, se, v in zip(pv.uid, pv.year, pv.season, pv.pond_volume_mm):
            if u in D.ix and y in yi:
                vol[D.ix[u], yi[y], smap[se]] = v
        big = np.zeros(D.n, bool)  # reservoir or river in the MWS: not limited, nothing captured
        for u in pc.index[(pc.reservoir.fillna(0) > 0) | (pc.river.fillna(0) > 0)]:
            if u in D.ix:
                big[D.ix[u]] = True
        prevZ = np.concatenate([vol[:, :1, 2], vol[:, :-1, 2]], axis=1)  # end of the summer before each monsoon
        rise = np.clip(vol[:, :, 0] - prevZ, 0, None)
        rise = np.where(big[:, None], 0.0, np.minimum(rise, D.q[:, :, 0]))
        lim = np.zeros((D.n, ny, ns))
        lim[:, :, 0] = D.q[:, :, 0] - rise
        lim[:, :, 1] = np.clip(vol[:, :, 0] - vol[:, :, 1], 0, None)
        lim[:, :, 2] = np.clip(vol[:, :, 1] - vol[:, :, 2], 0, None)
        lim[big] = np.inf
        D.q[:, :, 0] -= rise
        D.seep_lim, D.pond_rise = lim, rise
        fin = ~big
        print(f"POND_STORE: {int(fin.sum())} MWS limited by pond water ({int(big.sum())} hold a reservoir or river and are left "
              f"as before); monsoon rise taken off runoff, mean {rise[fin].mean():.2f} mm a year; seepage limit, median "
              f"mm by season K/R/Z {np.median(lim[fin, :, 0]):.1f} / {np.median(lim[fin, :, 1]):.2f} / {np.median(lim[fin, :, 2]):.2f}")
    if NSUB > 1 and SUB_SHAPE:
        # SUB_SHAPE=1 (2026-12-25, plan A7a part 2): how a season's inputs are spread over its substeps, from CoRE's
        # fortnights instead of evenly: recharge by the rain surplus (P - runoff - ET), channel inflow by runoff,
        # pumping by the irrigation deficit (ET - P + runoff, at least 0), each as a share of the season's total
        # (even where the season's total is zero). A fortnight goes to the substep holding its date.
        start = pd.to_datetime(np.select([f.s == 0, f.s == 1], [f.y.astype(str) + "-06-01", f.y.astype(str) + "-11-01"],
                                         (f.y + 1).astype(str) + "-03-01"))
        off = (f.d - start).dt.days.values
        f["k"] = np.clip((off / (DAYS[f.s.values] / NSUB)).astype(int), 0, NSUB - 1)
        f["defi"] = (f.et_mm - f.precip_mm + f.runoff_mm).clip(lower=0)

        def shape(col):
            a = np.zeros((D.n, ny, ns, NSUB))
            g = f.groupby(["uid", "y", "s", "k"])[col].sum()
            for (u, y, s_, k), v in g.items():
                if u in D.ix:
                    a[D.ix[u], yi[y], s_, k] = v
            tot = a.sum(axis=3, keepdims=True)
            return np.where(tot > 0, a / np.where(tot > 0, tot, 1.0), 1.0 / NSUB)
        D.wR, D.wQ, D.wW = shape("sp"), shape("runoff_mm"), shape("defi")
        print(f"SUB_SHAPE: inputs spread over {NSUB} substeps by fortnight (kharif recharge share in the first half "
              f"{np.median(D.wR[:, :, 0, :NSUB // 2].sum(axis=2)):.2f})", flush=True)
    mean_sp = D.sp[:, :NFIT].sum(axis=2).mean(axis=1)  # NFIT: years the runs are fitted on (NOWCAST adds years)
    rr = np.array(cgwb_rain_recharge(uids).values, dtype=float)
    for c in ["alluvium", "hard_rock"]:
        m = D.cls == c
        rr[m & np.isnan(rr)] = np.nanmedian(rr[m])
    D.rr = rr
    D.ro = np.zeros((D.n, 3))
    if OTHER_RECHARGE:
        o = cgwb_other_recharge(uids)
        for c in ["alluvium", "hard_rock"]:
            m = D.cls == c
            for k in ["om", "on"]:
                v = np.array(o[k].values, dtype=float)
                v[m & np.isnan(v)] = np.nanmedian(v[m]) if np.isfinite(v[m]).any() else 0.0
                o[k] = v
        D.ro[:, 0] = o.om.values
        D.ro[:, 1] = o.on.values * DAYS[1] / (DAYS[1] + DAYS[2])
        D.ro[:, 2] = o.on.values * DAYS[2] / (DAYS[1] + DAYS[2])
        D.ro = np.nan_to_num(D.ro)
        if RO_CAP > 0:
            # RO_CAP=<mm a year> (2026-12-28; default 0 = off): CGWB's other-source recharge (canal seepage, tanks,
            # return flow) is capped per MWS, its split over seasons kept. WHY: the MWS that stand at the surface in
            # November get 103 mm a year of it against 23 elsewhere, while their measured November level is 2.8 m
            # (3.4 m elsewhere): the block figure, spread to MWS, puts more water in than the ground there shows.
            tot = D.ro.sum(axis=1)
            D.ro *= np.where(tot > RO_CAP, RO_CAP / np.maximum(tot, 1e-9), 1.0)[:, None]
            print(f"RO_CAP={RO_CAP:g}: other-source recharge capped in {int((tot > RO_CAP).sum())} of {D.n} MWS; "
                  f"basin mean {tot.mean():.1f} -> {D.ro.sum(axis=1).mean():.1f} mm a year")
    D.rshape = D.sp / np.where(mean_sp > 0, mean_sp, np.nan)[:, None, None]
    D.rshape = np.nan_to_num(D.rshape)
    D.wshare, D.treegw = np.zeros((D.n, ny, ns)), np.zeros((D.n, ny, ns))
    D.ind1, D.ind2 = np.zeros((D.n, ns)), np.zeros((D.n, ns))
    pk = cube("precip_mm")[:, :, 0]
    pkm = pk[:, :NFIT].mean(axis=1)
    D.kratio = np.nan_to_num(pk / np.where(pkm > 0, pkm, np.nan)[:, None], nan=1.0)
    D.pa1, D.pa2 = np.zeros((D.n, ny, ns)), np.zeros((D.n, ny, ns))
    if SY_NORMS:
        sn = pd.read_csv(P / "sy_norms_mws.csv", dtype={"uid": str}).set_index("uid").sy_rec
        D.sy_norm = np.nan_to_num(np.array(sn.reindex(uids).values, dtype=float), nan=0.02)
        # SY_HR_SCALE (2026-12-24, swing fix): multiplies the hard-rock norm Sy; < 1 gives a larger seasonal swing
        D.sy_norm = D.sy_norm * float(os.environ.get("SY_HR_SCALE", "1") or 1)
    if HOMES:
        h = pd.read_csv(P / "people_animals_gw_mws.csv", dtype={"uid": str})
        h = h[h.uid.isin(D.ix) & h.year.isin(YEARS)]
        ii, yy, ss = h.uid.map(D.ix).values, h.year.map(yi).values, h.season.map({"K": 0, "R": 1, "Z": 2}).values
        D.pa1[ii, yy, ss], D.pa2[ii, yy, ss] = h.gw_shallow_mm.values, h.gw_deep_mm.values
        # MWS whose year has no ET row (2024) take the mean of their other years
        for A_ in (D.pa1, D.pa2):
            mrow = A_.sum(axis=2)
            fill = A_.sum(axis=1) / np.maximum((mrow > 0).sum(axis=1), 1)[:, None]
            A_[mrow == 0] = np.repeat(fill[:, None, :], ny, axis=1)[mrow == 0]
        print(f"homes and animals: median {np.median(D.pa1.sum(axis=2).mean(axis=1) + D.pa2.sum(axis=2).mean(axis=1)):.1f} mm/yr from groundwater")
    if D.single.any():
        # one-store MWS: the deep part of the homes and animals draw comes from the one store too
        D.pa1[D.single] += D.pa2[D.single]
        D.pa2[D.single] = 0.0
    if CLOSED:
        suf = "" if float(ROOT_SCALE) == 1 else "_rs%g" % float(ROOT_SCALE)
        suf += os.environ.get("ET_TAG", "")  # ET_TAG=_v2: the table rebuilt with all months and one blue-water row
        e = pd.read_csv(P / f"et_by_cover_mws{suf}.csv.gz", dtype={"uid": str})
        e = e[e.uid.isin(D.ix) & e.year.isin(YEARS)]
        ii, yy, ss = e.uid.map(D.ix).values, e.year.map(yi).values, e.season.map({"K": 0, "R": 1, "Z": 2}).values
        D.wshare[ii, yy, ss] = e.water_share.fillna(0).values
        D.treegw[ii, yy, ss] = e.tree_gw.fillna(0).values
        spill = np.zeros((D.n, ny, ns))
        spill[ii, yy, ss] = e.spill.fillna(0).values
        ms = spill[:, :NFIT].sum(axis=2).mean(axis=1)
        sh = np.nan_to_num(spill / np.where(ms > 0, ms, np.nan)[:, None, None])
        has = ms > 0
        D.rshape[has] = sh[has]
        D.spill_has, D.spill_years = has, set(int(y) for y in e.year.unique())
        ind = industrial_mm(uids)
        hr0 = D.two
        for k in range(ns):
            D.ind1[:, k] = np.where(hr0, 0.0, ind) * DAYS[k] / DAYS.sum()
            D.ind2[:, k] = np.where(hr0, ind, 0.0) * DAYS[k] / DAYS.sum()
        print(f"closed balance: recharge timing from spill (root scale {ROOT_SCALE}); seepage driver median "
              f"water share K {np.median(D.wshare[:, :, 0]):.4f}; industry median {np.median(ind):.2f} mm/yr, "
              f"90th pct {np.quantile(ind, 0.9):.2f}")
    if RECH_MIX > 0:
        # RECH_MIX=<m> (2026-12-28): the yearly totals of the recharge shape are pulled a share m of the way from the
        # soil-spill timing towards rain less runoff of the year (each scaled to mean 1 over the fit years); the split
        # of a year over its seasons stays that of the spill (a year without spill puts its recharge in the monsoon).
        # Why: the spill of a soil bucket of 2.5 x capacity is all-or-nothing. In E20h2 one year holds a median 32% of
        # eight years' recharge (2020: 2.5 times the mean year, about five times CGWB's yearly figure with a near 2),
        # 18% of the MWS get under 5% of their mean recharge in 2024 although the monsoon was above the drought line,
        # and the shallow store fills to the surface in the wet years (November median 0 m against 3.3 m measured).
        # CGWB's own estimate is rain times an infiltration factor, i.e. proportional to rain.
        inf_y = (cube("precip_mm") - cube("runoff_mm")).clip(min=0).sum(axis=2)
        m_inf = inf_y[:, :NFIT].mean(axis=1)
        r_y = np.nan_to_num(inf_y / np.where(m_inf > 0, m_inf, np.nan)[:, None])
        y_old = D.rshape.sum(axis=2)
        y_new = (1 - RECH_MIX) * y_old + RECH_MIX * r_y
        split = np.where(y_old[:, :, None] > 0, D.rshape / np.where(y_old > 0, y_old, 1.0)[:, :, None], np.array([1.0, 0.0, 0.0])[None, None, :])
        D.rshape = split * y_new[:, :, None]
        tot = y_new[:, :NFIT]
        print(f"RECH_MIX={RECH_MIX}: largest single-year share of recharge, median over MWS "
              f"{np.median(tot.max(axis=1) / np.maximum(tot.sum(axis=1), 1e-9)):.2f} (was "
              f"{np.median(y_old[:, :NFIT].max(axis=1) / np.maximum(y_old[:, :NFIT].sum(axis=1), 1e-9)):.2f})", flush=True)
    if os.environ.get("Z_RECH", "keep") != "keep":
        # Z_RECH=next|none|carry:<f> (2026-12-25): the soil bucket's March-May spill gave dry-season rises of the water table in
        # 10% of MWS-years (2017, 2021: up to 5 m) that the wells do not show (rises > 1 m in 9% of their Nov-May pairs,
        # the model's 24-34%). Dry soil and high ET in the hot season take most pre-monsoon rain, and CGWB's May
        # readings are made before the late-May storms. next: move that recharge to the following monsoon (same yearly
        # total); none: drop it.
        # carry:f: a share f moves to the next monsoon, the rest is lost to the hot season's ET
        zr = D.rshape[:, :, 2].copy()
        D.rshape[:, :, 2] = 0.0
        zmode = os.environ["Z_RECH"]
        fcar = 1.0 if zmode == "next" else float(zmode.split(":")[1]) if zmode.startswith("carry:") else 0.0
        if fcar > 0:
            D.rshape[:, 1:, 0] += fcar * zr[:, :-1]
        print(f"Z_RECH={os.environ['Z_RECH']}: March-May recharge share moved/dropped (median {np.median(zr):.2f})",
              flush=True)

    w = pd.read_csv(P / "gw_withdrawals_pilots.csv.gz", dtype={"uid": str})
    w["s"] = w.season.map({"kharif": 0, "rabi": 1, "zaid": 2})
    w = w[w.wyear.isin(YEARS) & w.uid.isin(D.ix)]
    D.W, D.W1, D.W2 = (np.zeros((D.n, ny, ns)) for _ in range(3))
    for col, arr in [("gw_mm", D.W), ("shallow_mm", D.W1), ("deep_mm", D.W2)]:
        arr[w.uid.map(D.ix).values, w.wyear.map(yi).values, w.s.values] = w[col].values
    hr = D.cls == "hard_rock"
    D.W1 = np.where(hr[:, None, None], D.W1, D.W)
    D.W2 = np.where(hr[:, None, None], D.W2, 0.0)
    D.allu_share = np.full(D.n, ALLU_DEEP_SHARE)
    if ALLUVIUM_TWO:
        if os.environ.get("ALLU_SHARE_TEHSIL", "0") == "1":
            # ALLU_SHARE_TEHSIL=1 (1 Jan 2027, approved): the deep share of alluvium pumping per tehsil from the MI census
            # (medium + deep tube wells' share of horsepower x hours, else of wells in use), not one share for the
            # basin. WHY: on YAM_B1/B3 the deep store balanced at the MWS that hold deep wells and lost water
            # everywhere else; one basin share puts deep pumping where there may be few deep tube wells.
            sh_t = _tehsil_deep_share()
            af_ = ROOT / "config" / "mi6_tehsil_alias.csv"
            alias = {}
            if af_.exists():
                a_ = pd.read_csv(af_, dtype=str)
                alias = {(_norm(r.state), _norm(r.tehsil)): r.mi6_block for r in a_.itertuples()}
            keys = [_mi6_key(st_, t_, alias) for st_, t_ in zip(D.state, D.tehsil)]
            got = np.array([sh_t.get(k, np.nan) for k in keys])
            D.allu_share = np.where(np.isfinite(got), got, ALLU_DEEP_SHARE)
            a_ = D.two & ~hr
            print(f"ALLU_SHARE_TEHSIL: deep share per tehsil for {int((np.isfinite(got) & a_).sum())} of {int(a_.sum())} "
                  f"two-store alluvium MWS (median {np.median(D.allu_share[a_]) if a_.any() else float('nan'):.2f}, "
                  f"10th-90th pct {np.percentile(D.allu_share[a_], 10) if a_.any() else float('nan'):.2f}-"
                  f"{np.percentile(D.allu_share[a_], 90) if a_.any() else float('nan'):.2f}); others {ALLU_DEEP_SHARE:.2f}",
                  flush=True)
        al = (D.two & ~hr)[:, None, None]
        shr = D.allu_share[:, None, None]
        D.W2 = np.where(al, shr * D.W, D.W2)
        D.W1 = np.where(al, (1 - shr) * D.W, D.W1)

    D.ret = np.tile(RET, (D.n, 1))
    if os.environ.get("RET_CROP", "0") == "1":
        # RET_CROP=1 (1 Jan 2027, approved): return flow of pumped irrigation by crop, not by season: RET_PADDY (0.45)
        # of the water pumped for rice and RET_OTHER (0.15) of the rest. WHY: Marechal et al. 2006 measured 40-51% under
        # rice and 10-18% under vegetables and flowers in a granite basin (Maheshwaram); the fixed 0.30 / 0.20 is near
        # neither. Rice's share of irrigation: kharif = rice pixels / cropped pixels, rabi and summer = pixels with two
        # or three rice crops / double- and triple-cropped pixels (paddy maps of script 09h, mean of the map years).
        rp, ro = float(os.environ.get("RET_PADDY", "0.45")), float(os.environ.get("RET_OTHER", "0.15"))
        pm = pd.read_csv(I / "paddy_mws_pilots.csv", dtype={"uid": str})
        pm = pm.groupby("uid")[["n_px", "f_paddy", "f_paddy2", "n_single_kharif", "n_double", "n_triple"]].mean()
        pm = pm.reindex(D.uids)
        crop_k = ((pm.n_single_kharif + pm.n_double + pm.n_triple) / pm.n_px).values
        crop_r = ((pm.n_double + pm.n_triple) / pm.n_px).values
        with np.errstate(divide="ignore", invalid="ignore"):
            wk = np.clip(np.nan_to_num(pm.f_paddy.values / crop_k, nan=0.0, posinf=1.0), 0.0, 1.0)
            wr = np.clip(np.nan_to_num(pm.f_paddy2.values / crop_r, nan=0.0, posinf=1.0), 0.0, 1.0)
        D.ret = np.column_stack([rp * wk + ro * (1 - wk)] + [rp * wr + ro * (1 - wr)] * (len(RET) - 1))
        print(f"RET_CROP: return flow {rp:.2f} under rice, {ro:.2f} otherwise; rice share of irrigation kharif median "
              f"{np.median(wk):.2f} (90th pct {np.percentile(wk, 90):.2f}), rabi/summer {np.median(wr):.2f}; return share "
              f"kharif median {np.median(D.ret[:, 0]):.2f}, rabi {np.median(D.ret[:, 1]):.2f} (was {RET[0]:.2f} / {RET[1]:.2f}); "
              f"{int(pm.f_paddy.isna().sum())} MWS without a paddy value take the non-rice share", flush=True)

    if NOWCAST:
        carry_forward(D)

    # routing of runoff from upstream pilot MWS
    con = pd.read_csv(I / "mws_connectivity.csv.gz", dtype={"uid": str})
    con = con[con.uid.isin(D.ix)]
    up = {u: [v for v in ast.literal_eval(s) if v in D.ix] if isinstance(s, str) and s.startswith("[") else []
          for u, s in zip(con.uid, con.upstream)}
    order, seen = [], set()
    sys.setrecursionlimit(100000)

    def visit(u):
        if u in seen:
            return
        seen.add(u)
        for v in up.get(u, []):
            visit(v)
        order.append(u)
    for u in uids:
        visit(u)
    qout = np.zeros_like(D.q)
    D.qin = np.zeros_like(D.q)
    for u in order:
        i = D.ix[u]
        if up.get(u):
            js = [D.ix[v] for v in up[u]]
            D.qin[i] = (qout[js] * D.area[js, None, None]).sum(axis=0) / D.area[i]
        qout[i] = D.q[i] + (1 - B_CHANNEL) * D.qin[i]
    # routing operator for scenario changes (2026-12-24): a change in what an MWS sends to its stream (drainage,
    # runoff caught by works, channel seepage) is carried down the graph as qin is: qout = x + (1-B) M qout, qin = M qout,
    # with M[i, j] = area_j / area_i for j draining into i. Used only when a scenario sets D.route_base (95, 96).
    import scipy.sparse as _sp
    from scipy.sparse.linalg import splu as _splu
    rows_, cols_, vals_ = [], [], []
    for u, vs in up.items():
        i = D.ix[u]
        for v in vs:
            rows_.append(i), cols_.append(D.ix[v]), vals_.append(D.area[D.ix[v]] / D.area[i])
    D.route_M = _sp.csr_matrix((vals_, (rows_, cols_)), shape=(D.n, D.n))
    D.route_lu = _splu((_sp.identity(D.n, format="csc") - (1 - B_CHANNEL) * D.route_M.tocsc()).tocsc())
    D.down_of = {D.ix[v]: D.ix[u] for u, vs in up.items() for v in vs}

    # lateral flow geometry
    adj = pd.read_csv(I / "mws_adjacency_pilots.csv", dtype={"uid_a": str, "uid_b": str})
    adj = adj[adj.uid_a.isin(D.ix) & adj.uid_b.isin(D.ix)]
    dem = pd.read_csv(ROOT / "data" / "raw" / "core_stack" / "static" / "dem.csv", dtype={"uid": str}) \
        .drop_duplicates("uid").set_index("uid").mean_elevation
    D.elev = dem.reindex(uids).values
    ok = ~np.isnan(D.elev[adj.uid_a.map(D.ix).values]) & ~np.isnan(D.elev[adj.uid_b.map(D.ix).values])
    adj = adj[ok]
    D.ia, D.ib = adj.uid_a.map(D.ix).values, adj.uid_b.map(D.ix).values
    D.cond = adj.shared_m.values / np.maximum(adj.centroid_dist_m.values, 100.0)  # shared length / distance

    # observations
    lv = pd.read_csv(I / "wells_levels_pilots.csv.gz", dtype={"station_id": str}, low_memory=False)
    lv = lv[lv.season.isin(["season2", "season4"] + (["season1"] if JAN_TARGET > 0 else []))].copy()
    # QA (2026-12-20): (i) one record per physical station: the same well listed under two sources (India-WRIS,
    # CGWB dug wells, ABY with a 'W' prefix) counted two or three times and with slightly different readings
    # -> merged under one id, median reading per season; (ii) readings deeper than the well (+2 m) are dry-well
    # readings, dropped; (iii) isolated spikes: a reading more than 15 m away from both the same-season readings
    # of the years before and after, which agree with each other within 5 m, dropped.
    n0 = len(lv)
    canon = same_station_map()
    key = lv.source + ":" + lv.station_id
    wid = "indiawris:" + lv.station_id.str.replace(r"^W", "", regex=True)
    alt = wid.where((lv.source == "aby") & lv.station_id.str.startswith("W"), key)
    lv["cwell"] = key.map(canon).fillna(alt.map(canon)).fillna(alt)
    mp = pd.read_csv(I / "wells_mws_pilots.csv", dtype={"station_id": str, "uid": str})
    mp = mp[mp.uid.isin(D.ix)]
    if "well_type" in mp.columns:  # 09e (version with all-India well list) carries type and depth
        st = mp[["source", "station_id", "well_type", "well_depth_m"]]
    else:
        st = pd.read_csv(I / "wells_near_pilots_active.csv", dtype={"station_id": str})
    lv = lv.merge(mp[["source", "station_id", "uid"]], on=["source", "station_id"]).merge(
        st[["source", "station_id", "well_type", "well_depth_m"]].drop_duplicates(["source", "station_id"]),
        on=["source", "station_id"], how="left")
    if TELE_DEEP:
        # TELE_DEEP=1 (2026-12-29): India-WRIS telemetric bore wells and piezometers (09m: May and November monthly
        # medians, mostly 2022 onwards) added as wells of their own. A station already in the manual record under
        # the same id (or its ABY twin) and not a dug well is left to the manual record, so the existing wells do
        # not change; one whose twin is a dug well keeps its own id, so the two are not averaged.
        tl = pd.read_csv(I / "wells_tele_deep_pilots.csv.gz", dtype={"station_id": str, "uid": str})
        tl = tl[tl.uid.isin(D.ix) & tl.season.isin(["season2", "season4"])].copy()
        tkey = "indiawris:" + tl.station_id
        tcw = tkey.map(canon).fillna(tkey)
        man = lv[~lv.well_type.fillna("").str.lower().str.contains("dug")]
        have = set(man.cwell) | set("indiawris:" + man.station_id.str.replace(r"^(W|KAGW)", "", regex=True))
        twin = tcw.isin(have) | tkey.isin(have) | ("indiawris:" + tl.station_id.str.replace(r"^KAGW", "", regex=True)).isin(have)
        nst = tl.station_id.nunique()
        tl = tl[~twin.values]
        tl["cwell"] = "tele:" + tl.station_id
        tl["date"] = np.nan
        lv = pd.concat([lv, tl[["station_id", "year", "season", "dtw_m", "source", "date", "cwell", "uid", "well_type",
                                "well_depth_m"]]], ignore_index=True)
        print(f"TELE_DEEP: {tl.station_id.nunique()} telemetric deep stations added ({nst - tl.station_id.nunique()} "
              f"already in the manual record), {len(tl)} May/November levels", flush=True)
    n0 = len(lv)
    lv = lv[~(lv.well_depth_m.notna() & (lv.dtw_m > lv.well_depth_m + 2))]
    n_dry = n0 - len(lv)
    # merge twins: prefer one row per (canonical well, year, season); keep the uid / type of the first source
    lv = lv.sort_values(["cwell", "source"])
    first = lv.drop_duplicates("cwell").set_index("cwell")[["source", "station_id", "uid", "well_type",
                                                             "well_depth_m"]]
    med = lv.groupby(["cwell", "year", "season"]).dtw_m.median().reset_index()
    lv = med.join(first, on="cwell")
    lv = lv.sort_values(["cwell", "season", "year"])
    g = lv.groupby(["cwell", "season"]).dtw_m
    prv, nxt = g.shift(1), g.shift(-1)
    spike = (prv.notna() & nxt.notna() & ((prv - nxt).abs() <= 5) & ((lv.dtw_m - prv).abs() > 15) &
             ((lv.dtw_m - nxt).abs() > 15))
    lv = lv[~spike]
    print(f"well QA: {n_dry} of {n0} readings dropped as deeper than the well; {len(first)} physical wells after merging twins; "
          f"{int(spike.sum())} isolated spikes dropped")
    lv["deep"] = deep_rule(lv)
    lv["year_end"] = np.where(lv.season == "season4", lv.year, lv.year - 1)
    lv["after"] = lv.season.map({"season4": "K", "season2": "Z", "season1": "J"})  # J: January of the next year
    o = lv.groupby(["source", "station_id", "uid", "deep", "year_end", "after"]).dtw_m.median().reset_index()
    if HARM_TARGET:
        # smoothed May / Nov depths from each well's level-and-amplitude harmonic fit (70); raw kept for scoring
        h = pd.read_csv(P / "harmonic_targets.csv", dtype={"station_id": str})
        h["year_end"] = np.where(h.season == "season4", h.year, h.year - 1)
        h["after"] = np.where(h.season == "season4", "K", "Z")
        oh = o.merge(h[["source", "station_id", "year_end", "after", "dtw_h"]],
                     on=["source", "station_id", "year_end", "after"], how="left")
        print(f"HARM_TARGET: harmonic level for {oh.dtw_h.notna().mean():.0%} of May/Nov readings")
        o_fit = oh.assign(dtw_m=oh.dtw_h.fillna(oh.dtw_m))
    else:
        o_fit = o
    pvs = [p_.pivot_table(index=["source", "station_id", "uid", "deep"], columns=["year_end", "after"], values="dtw_m")
           for p_ in (o_fit, o)]
    pv, pr = pvs[0], pvs[1].reindex(pvs[0].index)
    rows = []
    for (key, r), (_, rr) in zip(pv.iterrows(), pr.iterrows()):
        src, sid, u, deep = key
        for y in YEARS:
            a, b, c2 = r.get((y - 1, "Z")), r.get((y, "K")), r.get((y, "Z"))
            ra, rb, rc = rr.get((y - 1, "Z")), rr.get((y, "K")), rr.get((y, "Z"))
            if pd.notna(ra) and pd.notna(rb):
                rows.append((src, sid, u, deep, y, 0, b - a, rb - ra))
            if pd.notna(rb) and pd.notna(rc):
                rows.append((src, sid, u, deep, y, 1, c2 - b, rc - rb))
            if JAN_TARGET > 0:
                rj = rr.get((y, "J"))
                if pd.notna(rb) and pd.notna(rj):  # November to January: raw readings (no harmonic for January)
                    rows.append((src, sid, u, deep, y, 2, rj - rb, rj - rb))
    ob = pd.DataFrame(rows, columns=["source", "station_id", "uid", "deep", "year", "span", "ddtw", "ddtw_raw"])
    ob = ob[(ob.ddtw_raw.abs() < 30) & ob.ddtw.notna()].reset_index(drop=True)
    ob["wt"] = np.where(ob.span == 2, JAN_TARGET, 1.0)
    if JAN_TARGET > 0:
        print(f"JAN_TARGET: {int((ob.span == 2).sum())} November-January changes from "
              f"{ob[ob.span == 2].station_id.nunique()} wells, weight {JAN_TARGET}, {JAN_FRAC} of the rabi change")
    if JALDOOT > 0:
        jp = pd.read_csv(I / "jaldoot_pairs_pilots.csv", dtype={"well_id": str, "uid": str})
        ws = jp[jp.both].groupby("state").f_wrongsign.mean()
        jp = jp[jp.clean & jp.uid.isin(D.ix) & jp.state.isin(ws[ws < 0.2].index) & jp.year.isin(YEARS)]
        jo = pd.DataFrame(dict(source="jaldoot", station_id=jp.well_id.values, uid=jp.uid.values, deep=False,
                               year=jp.year.values, span=0, ddtw=-jp.rise_m.values, ddtw_raw=-jp.rise_m.values,
                               wt=JALDOOT))
        ob = pd.concat([ob, jo], ignore_index=True)
        print(f"JALDOOT: {len(jo)} May-Oct changes from {jo.station_id.nunique()} Jaldoot wells "
              f"({', '.join(ws[ws < 0.2].index)}), weight {JALDOOT}")
    ob = ob[ob.uid.isin(D.ix)].reset_index(drop=True)
    ob["i"], ob["yi"] = ob.uid.map(D.ix), ob.year.map(yi)
    ob["tehsil"] = D.tehsil[ob.i]
    ob["well"] = ob.source + ":" + ob.station_id
    D.ob = ob
    D.lev_obs = o  # per well: source, station_id, uid, deep, year_end, after (K = Nov, Z = May), dtw_m
    first = o[o.after == "Z"].sort_values("year_end").groupby(["uid", "deep"]).dtw_m.first()
    d1 = np.array([first.get((u, False), np.nan) for u in uids])
    d2 = np.array([first.get((u, True), np.nan) for u in uids])
    d1_meas = np.isfinite(d1)  # before the class median fills the gaps (used by D2_GAP=measured)
    for c in ["alluvium", "hard_rock"]:
        m = D.cls == c
        d1[m & np.isnan(d1)] = np.nanmedian(d1[m]) if np.isfinite(d1[m]).any() else 6.0
    # D2_GAP=measured (1 Jan 2027; default off): where a two-store alluvium MWS has no deep well, start the deeper
    # store at the shallow level plus the median gap measured where both are known, not plus 10 m. Why: on YAM_B1 92%
    # of alluvium MWS started from the assumed 10 m gap against a measured median of about 15 m, and leakage is
    # proportional to the gap, so those MWS got less inflow and carried the whole deep-store loss.
    gap = np.where(D.two, 10.0, 0.0)
    if os.environ.get("D2_GAP", "") == "measured":
        al2 = D.two & (D.cls != "hard_rock")
        deep_m = al2 & np.isfinite(d2)
        both = deep_m & d1_meas
        # (fixed 1 Jan 2027: "with both" used to count MWS whose shallow level was the class median, so the gap compared
        # deep wells with a basin-median shallow level: 29 of 188 truly had both in YAM, none of 21 in UGO.) With 10 or
        # more MWS where both are measured the gap is their median; else the difference of the two class medians, said
        # so in the log; with fewer than 5 deep-well MWS the switch does nothing.
        g, how = None, ""
        if both.sum() >= 10:
            g, how = float(np.median((d2 - d1)[both])), f"median of {int(both.sum())} MWS with both levels measured"
        elif deep_m.sum() >= 5 and (al2 & d1_meas).sum() >= 5:
            g = float(np.median(d2[deep_m]) - np.median(d1[al2 & d1_meas]))
            how = (f"median deep level of {int(deep_m.sum())} MWS minus median shallow level of "
                   f"{int((al2 & d1_meas).sum())} MWS (only {int(both.sum())} with both)")
        if g is not None and g > 0:
            gap = np.where(al2, g, gap)
            print(f"D2_GAP=measured: alluvium deep store starts {g:.1f} m below the shallow level where no deep well "
                  f"({int((al2 & np.isnan(d2)).sum())} MWS; {how})", flush=True)
    d2 = np.where(np.isnan(d2), d1 + gap, d2)
    d2 = np.where(D.single, d1, d2)  # one store: no separate deep level to start from
    D.d1_0, D.d2_0 = d1, d2

    # parameter layout: class base z (len NAMES each), then per region deltas (len USED[class])
    D.regions = sorted(set(D.region))
    D.reg_cls = {r: ("alluvium" if r.split("|")[0] in ["alluvium"] + SINGLE_STORE else "hard_rock") for r in D.regions}
    D.reg_idx = np.array([D.regions.index(r) for r in D.region])
    layout, k = [], 0
    for c in ["alluvium", "hard_rock"]:
        for nm in USED[c]:
            layout.append(("class", c, nm)); k += 1
    for r in D.regions:
        for nm in USED[D.reg_cls[r]]:
            layout.append(("region", r, nm)); k += 1
    D.layout = layout
    D.z0 = np.array([logit(to_unit(c, nm, PRIOR[c][nm])) if kind == "class" else 0.0
                     for kind, c, nm in layout])
    D.zprior = D.z0.copy()
    D.zsig = np.array([SIG_CLASS if kind == "class" else SIG_REGION for kind, _, _ in layout])
    if REGION_SIG:
        # REGION_SIG=b:0.2 (2026-12-25): narrower region priors for the named parameters (logit units), holding the
        # regions near their class value (the drainage exponent b fell from 1.46 to about 1 as the step changed, which
        # let drainage run on into the summer and cost the baseflow score)
        for j, (kind, c, nm) in enumerate(layout):
            if kind == "region" and nm in REGION_SIG:
                D.zsig[j] = REGION_SIG[nm]
    if CLASS_SIG:
        # CLASS_SIG=f:0.5,sd2:0.5 (2026-12-25): narrower class priors for the named parameters (logit units). With
        # DIS_D0 the fit ran the hard-rock deep share f to 1 and sd2 to its bound 0.08 in every region (E7u): with
        # less shallow drainage, the wells' falls were explained by pumping everything from a large deep store
        for j, (kind, c, nm) in enumerate(layout):
            if kind == "class" and nm in CLASS_SIG:
                D.zsig[j] = CLASS_SIG[nm]
    if T_PRIORS:
        zc = {(c, nm): v for (kind, c, nm), v in zip(layout, D.z0) if kind == "class"}
        for j, (kind, r, nm) in enumerate(layout):
            if kind == "region" and nm in ("logT", "logT2"):
                c = D.reg_cls[r]
                lo, hi = BOUNDS[c][nm]
                tv = np.clip(np.log(T_SUB[r.split("|")[0]]), lo + 0.05, hi - 0.05)
                D.zprior[j] = D.z0[j] = logit(to_unit(c, nm, tv)) - zc[(c, nm)]
                D.zsig[j] = SIG_T
    D.zsig0 = D.zsig.copy()
    if DEEP_SHRINK > 0:
        set_deep_shrink(D)
    D.nobs = ob.groupby(ob.i.map(lambda i: D.region[i])).size()
    if WELL_LIMIT or SHALLOW_BOTTOM or SY_LAYERS:
        setup_well_limit(D)
    return D


def carry_forward(D, last_fit=2024):
    """NOWCAST: fill the years after last_fit in the yearly input cubes that their tables lack (all zero) with
    last_fit's values, and scale the recharge timing by the rain surplus of each season against last_fit's"""
    j0 = YEARS.index(last_fit)
    from_fortnight = {"sp", "dg", "q", "kratio"}
    filled = []
    for name, v in list(vars(D).items()):
        if name in from_fortnight or not isinstance(v, np.ndarray) or v.ndim < 2 or v.shape[0] != D.n \
                or v.shape[1] != len(YEARS):
            continue
        for j in range(j0 + 1, len(YEARS)):
            # a year is carried only where its table lacks it altogether (the whole slice is zero), since a zero for
            # one MWS can be real (no pumping, no spill); the spill-timed recharge only for MWS timed by spill whose
            # table lacks that year
            if name == "rshape":
                if YEARS[j] in getattr(D, "spill_years", set()) or not hasattr(D, "spill_has"):
                    continue
                rows = D.spill_has.copy()
            elif np.any(v[:, j]):
                continue
            else:
                ax_ = tuple(range(1, v[:, j0].ndim))
                rows = np.any(v[:, j0] != 0, axis=ax_) if ax_ else v[:, j0] != 0
            if not rows.any():
                continue
            v[rows, j] = v[rows, j0]
            if name == "rshape":
                ratio = np.clip(np.nan_to_num(D.sp[:, j] / np.where(D.sp[:, j0] > 0, D.sp[:, j0], np.nan), nan=1.0),
                                0.0, 3.0)
                v[rows, j] = v[rows, j0] * ratio[rows]
            filled.append(f"{name} {YEARS[j]} ({rows.sum()} MWS)")
    print("NOWCAST: carried forward from " + str(last_fit) + ": " + (", ".join(filled) or "nothing"), flush=True)


def set_deep_shrink(D, exclude=None, quiet=False):
    """DEEP_SHRINK=<n0> (2026-12-25): a hard-rock region with few deep wells has its deep-store parameters (storage
    sy2/sd2, leakage c, deep share f) held closer to the hard-rock class value: the region's prior width is
    SIG_REGION x sqrt(n_deep / n0), at least a fifth of it, up to SIG_REGION; deep wells of the tehsils in `exclude`
    (a left-out group) are not counted. Why: with Belagavi district left out, the schist/quartzite 750-1000 mm region
    keeps no deep well, nothing holds its deep store, and the Khanapur borewell's predicted swing flipped sign (E7r);
    the class value is the best guess there."""
    D.zsig = D.zsig0.copy()
    lv = D.lev_obs[D.lev_obs.deep.astype(bool) & D.lev_obs.uid.isin(D.ix)].drop_duplicates(["source", "station_id"])
    if exclude is not None:
        lv = lv[~lv.uid.map(lambda u: D.tehsil[D.ix[u]]).isin(exclude)]
    nd = lv.uid.map(lambda u: D.region[D.ix[u]]).value_counts()
    for j, (kind, r, nm) in enumerate(D.layout):
        if kind == "region" and (D.reg_cls[r] == "hard_rock" or (ALLUVIUM_TWO and r.split("|")[0] == "alluvium")) and nm in ("sy2", "sd2", "c", "f"):
            # a width named in REGION_SIG is kept (2026-12-26): DEEP_SHRINK reset it, so REGION_SIG=sd2:0.05 did
            # not hold the regions' sd2 (E8z: regions still ran from 0.003 to 0.077)
            D.zsig[j] = min(SIG_REGION * float(np.clip(np.sqrt(nd.get(r, 0) / DEEP_SHRINK), 0.2, 1.0)),
                            REGION_SIG.get(nm, np.inf))
    if not quiet:
        print("DEEP_SHRINK: deep wells by hard-rock region " + ", ".join(
            f"{r} {int(nd.get(r, 0))}" for r in D.regions if D.reg_cls[r] == "hard_rock"), flush=True)


def _norm(v):
    import re
    return re.sub(r"[^a-z]", "", str(v).lower())


def _mi6_key(state, tehsil, alias):
    """(state, tehsil) of the model -> key of the MI6 tables; spelling and renamed-tehsil aliases from
    config/mi6_tehsil_alias.csv (matching by state too: the same name exists in several states)"""
    t = alias.get((_norm(state), _norm(tehsil)), tehsil)
    return _norm(state) + "|" + _norm(t)


def _tehsil_deep_share():
    """{MI6 key (state|tehsil): share of groundwater irrigation effort that is medium + deep tube wells} from the MI6
    village tables: horsepower x hours (kharif + rabi) where the census gives it for most rows of a file, else wells in
    use. Tehsils with fewer than 50 wells in use in all are left out (the caller falls back to ALLU_DEEP_SHARE)."""
    import glob
    files = sorted(glob.glob(str(ROOT / "data" / "processed" / "mi6_village" / "MI6_GW_*_village.csv.gz")))
    rows = []
    for fpath in files:
        typ = Path(fpath).name.split("_")[2]
        if typ not in ("DGW", "STW", "MTW", "DTW"):
            continue
        x = pd.read_csv(fpath, usecols=lambda c: c in ("state", "state_name", "block_tehsil", "block_tehsil_name",
                                                       "n_in_use", "hp_x_hours_kharif", "hp_x_hours_rabi"))
        tcol = "block_tehsil" if "block_tehsil" in x else "block_tehsil_name"
        scol = "state" if "state" in x else "state_name"
        x = x[x.n_in_use > 0]
        st = x[scol].astype(str) if scol in x else pd.Series("", index=x.index)
        hp = (x["hp_x_hours_kharif"].fillna(0) + x["hp_x_hours_rabi"].fillna(0)) if "hp_x_hours_kharif" in x \
            else pd.Series(0.0, index=x.index)
        rows.append(pd.DataFrame({"t": [_norm(a) + "|" + _norm(b) for a, b in zip(st, x[tcol].astype(str))],
                                  "deep": typ in ("MTW", "DTW"), "hp": hp.values, "n": x.n_in_use.astype(float).values}))
    if not rows:
        return {}
    x = pd.concat(rows)
    g = x.groupby(["t", "deep"])[["hp", "n"]].sum().unstack("deep").fillna(0.0)
    out = {}
    for t, r in g.iterrows():
        hp_s, hp_d = r.get(("hp", False), 0.0), r.get(("hp", True), 0.0)
        n_s, n_d = r.get(("n", False), 0.0), r.get(("n", True), 0.0)
        if n_s + n_d < 50:
            continue
        out[t] = float(hp_d / (hp_s + hp_d)) if hp_s + hp_d > 0 and min(hp_s, hp_d) >= 0 and (hp_s > 0 or n_s == 0) \
            else float(n_d / (n_s + n_d))
    return out


def _tehsil_dry_tables():
    """{tehsil (lower case): {"dug": share dry on WL_GRID, "tube": ...}} from the MI6 village tables (cached in
    data/interim/_mi6_dry_tables.pkl, rebuilt when an MI6 file or this rule changes)"""
    import glob
    import hashlib
    import pickle
    files = sorted(glob.glob(str(ROOT / "data" / "processed" / "mi6_village" / "MI6_GW_*_village.csv.gz")))
    key = hashlib.md5(("v3|" + "|".join(f"{f}:{os.path.getmtime(f)}" for f in files)).encode()).hexdigest()
    cache = I / "_mi6_dry_tables.pkl"
    if cache.exists():
        try:
            k_, out_ = pickle.loads(cache.read_bytes())
            if k_ == key:
                return out_
        except Exception:
            pass
    out_ = _tehsil_dry_tables_build(files)
    try:
        cache.write_bytes(pickle.dumps((key, out_)))
    except OSError:
        pass
    return out_


def _tehsil_dry_tables_build(files):
    from scipy.stats import norm
    parts = {"dug": [], "stw": [], "tube": []}
    for fpath in files:
        typ = Path(fpath).name.split("_")[2]
        # shallow tube wells (STW) are kept apart and assigned per tehsil below: in western Maharashtra they are
        # 5-12 m, like dug wells (shallow store); in north Karnataka about 35 m, into the fractured zone (deep store)
        kind = "dug" if typ == "DGW" else "stw" if typ == "STW" else "tube" if typ in ("MTW", "DTW") else None
        if kind is None:
            continue
        x = pd.read_csv(fpath, usecols=lambda c: c in ("state", "state_name", "block_tehsil", "block_tehsil_name",
                                                       "n_in_use", "hp_x_hours_kharif", "hp_x_hours_rabi",
                                                       "depth_median_m", "depth_p75_m"))
        tcol = "block_tehsil" if "block_tehsil" in x else "block_tehsil_name"
        scol = "state" if "state" in x else "state_name"
        x = x[(x.depth_median_m > 0) & (x.n_in_use > 0)]
        st = x[scol].astype(str) if scol in x else pd.Series("", index=x.index)
        # weight by the water pumped (horsepower x hours, kharif + rabi) where the census gives it, else by wells
        hp = x.get("hp_x_hours_kharif", 0).fillna(0) + x.get("hp_x_hours_rabi", 0).fillna(0) \
            if "hp_x_hours_kharif" in x else pd.Series(0.0, index=x.index)
        w = np.where(hp > 0, hp, 0.0) if (hp > 0).mean() > 0.5 else x.n_in_use.astype(float).values
        parts[kind].append(pd.DataFrame({"t": [_norm(a) + "|" + _norm(b) for a, b in zip(st, x[tcol].astype(str))],
                                         "med": x.depth_median_m.values,
                                         "p75": x.depth_p75_m.values, "w": np.asarray(w, dtype=float)}))
    lg = np.log(np.maximum(WL_GRID, 1e-3))
    out = {}
    for kind, xs in parts.items():
        if not xs:
            continue
        x = pd.concat(xs)
        for t, g in x.groupby("t"):
            mu = np.log(g.med.values)
            # many villages report one depth for all wells (p75 = median): at least 15% spread, so the share of
            # dry wells rises over a range of depths rather than switching at one
            sg = np.clip((np.log(np.maximum(g.p75.values, g.med.values)) - mu) / 0.6745, 0.15, None)
            cdf = norm.cdf((lg[:, None] - mu[None, :]) / sg[None, :])
            w = g.w.values if g.w.values.sum() > 0 else np.ones(len(g))  # no pump-hours in the tehsil: count wells
            out.setdefault(t, {})[kind] = (cdf @ w / w.sum(), w.sum())
    # STW with the dug wells where they are about as shallow (median within 1.5 x the dug wells' 75th percentile, or
    # under 15 m where a tehsil has no dug wells), else with the medium and deep tube wells
    for t, tt in out.items():
        stw = tt.pop("stw", None)
        if not stw:
            continue
        med_stw = WL_GRID[np.argmax(stw[0] >= 0.5)]
        dug = tt.get("dug")
        lim = 1.5 * WL_GRID[np.argmax(dug[0] >= 0.75)] if dug else 15.0
        k = "dug" if med_stw <= lim else "tube"
        if k in tt:
            a, b = tt[k], stw
            tt[k] = ((a[0] * a[1] + b[0] * b[1]) / (a[1] + b[1]), a[1] + b[1])
        else:
            tt[k] = stw
    return out


def setup_well_limit(D):
    tabs = _tehsil_dry_tables()
    af = ROOT / "config" / "mi6_tehsil_alias.csv"
    alias = {}
    if af.exists():
        a_ = pd.read_csv(af, dtype=str)
        alias = {(_norm(r.state), _norm(r.tehsil)): r.mi6_block for r in a_.itertuples()}
    n, ng = D.n, len(WL_GRID)
    D.dry1, D.dry2 = np.zeros((n, ng)), np.zeros((n, ng))
    D.wl_has = np.zeros(n, dtype=bool)
    hr = D.two
    for i in range(n):
        tt = tabs.get(_mi6_key(D.state[i], D.tehsil[i], alias))
        if not tt:
            continue
        D.wl_has[i] = True
        dug, tube = tt.get("dug"), tt.get("tube")
        if hr[i]:
            D.dry1[i] = dug[0] if dug else 0.0
            D.dry2[i] = tube[0] if tube else 0.0
        else:  # one store: all wells, weighted by number in use
            ws = [v for v in (dug, tube) if v]
            D.dry1[i] = sum(v[0] * v[1] for v in ws) / sum(v[1] for v in ws)
            D.dry2[i] = D.dry1[i]
    # anchors: measured November depth (after the monsoon of each year) per MWS and store
    o = D.lev_obs
    nov = o[o.after == "K"].groupby(["uid", "deep", "year_end"]).dtw_m.median()
    yi = {y: k for k, y in enumerate(YEARS)}
    D.anch1, D.anch2 = np.full((n, len(YEARS)), np.nan), np.full((n, len(YEARS)), np.nan)
    for (u, deep, y), v in nov.items():
        if u in D.ix and y in yi:
            (D.anch2 if deep else D.anch1)[D.ix[u], yi[y]] = v
    D.well_anchor = np.where(np.isfinite(D.anch1).any(axis=1), "own", "model").astype(object)
    key = pd.Series([f"{t}|{c}" for t, c in zip(D.tehsil, D.cls)])
    for A in (D.anch1, D.anch2):
        for k in range(len(YEARS)):
            med = pd.Series(A[:, k]).groupby(key).transform("median").values
            fill = ~np.isfinite(A[:, k]) & np.isfinite(med)
            A[fill, k] = med[fill]
    D.well_anchor[(D.well_anchor == "model") & np.isfinite(D.anch1).any(axis=1)] = "tehsil"
    D.anch2 = np.where(hr[:, None], D.anch2, D.anch1)
    miss = pd.Series(D.tehsil[~D.wl_has]).value_counts()
    if len(miss):
        print("WELL_LIMIT: no MI6 well depths for tehsils (MWS): " + ", ".join(f"{t} ({c})" for t, c in miss.items()))
    # bottom of the hard-rock shallow store: depth where 75% of the dug and shallow tube wells are shallower
    j75 = np.argmax(D.dry1 >= 0.75, axis=1)
    D.bottom1 = np.where(hr & D.wl_has & (D.dry1[:, -1] >= 0.75), WL_GRID[j75], np.inf)
    cap_ = float(os.environ.get("BOTTOM_CAP", "25") or 0)  # default 25 m (agreed 25 Dec); BOTTOM_CAP=0 for none
    if cap_ > 0:
        # BOTTOM_CAP=<m> (2026-12-25): the weathered zone is at most this deep, whatever the dug wells say (north
        # Karnataka's MI dug wells reach 38-56 m: wells dug into the fractured zone, not a deeper weathered zone)
        D.bottom1 = np.minimum(D.bottom1, cap_)
    if SHALLOW_BOTTOM or SY_LAYERS:
        b_ = D.bottom1[np.isfinite(D.bottom1)]
        print(f"SHALLOW_BOTTOM: {len(b_)} hard-rock MWS with a bottom; depth m p10/p50/p90 "
              f"{np.percentile(b_, 10):.1f}/{np.percentile(b_, 50):.1f}/{np.percentile(b_, 90):.1f}", flush=True)
    print(f"WELL_LIMIT: MI6 well depths for {D.wl_has.sum()} of {n} MWS; November anchors: "
          f"{pd.Series(D.well_anchor).value_counts().to_dict()}", flush=True)


def dry_at(tab, depth):
    """share of wells dry at the given depth, per MWS (row-wise lookup on WL_GRID)"""
    j = np.clip(np.rint(np.nan_to_num(depth)), 0, len(WL_GRID) - 1).astype(int)
    return tab[np.arange(len(j)), j]


# ------------------------------------------------------------------------------------------- model
def params_per_mws(D, z):
    zc = {}
    for (kind, c, nm), v in zip(D.layout, z):
        if kind == "class":
            zc[(c, nm)] = v
    zr = {}
    for (kind, r, nm), v in zip(D.layout, z):
        if kind == "region":
            zr[(r, nm)] = v
    out = {}
    for nm in NAMES:
        val = np.empty(D.n)
        for ri, r in enumerate(D.regions):
            c = D.reg_cls[r]
            m = D.reg_idx == ri
            if nm in USED[c]:
                val[m] = from_logit(c, nm, zc[(c, nm)] + zr[(r, nm)])
            else:
                val[m] = PRIOR[c][nm]
        out[nm] = val
    if SY_NORMS:
        out["sy1"] = np.where((D.cls == "hard_rock") | D.single, D.sy_norm * (out["sy1"] if SY_FIT else 1.0), out["sy1"])
    else:
        out["sy1"] = np.array([SY1[t] for t in D.subtype])
    return out


# SPILL=1 (2026-12-24, methodology §12.5): where the shallow store would rise above the surface, the excess leaves as
# rejected recharge and is counted as drainage D (so it reaches the streamflow target). Before, the depth was clipped
# at 0 and the excess was lost from the balance; in the KRU runs with small drainage coefficients many shallow stores
# sat at the surface, so recharge, ponds and lateral flow had no effect there.
SPILL = __import__("os").environ.get("SPILL", "0") == "1"
# SPILL_QUICK=1 (2026-12-25): the same water leaves as quick runoff (rejected recharge in the monsoon, saturation-
#   excess as in Jalna), booked as its own term `spill` so the balance closes, but not added to the drainage that the
#   gauges and the stage-1 prior compare with baseflow (SPILL=1 made the modelled baseflow three times too high, E7j).
SPILL_QUICK = __import__("os").environ.get("SPILL_QUICK", "0") == "1"
# CHANNEL_CAP=<mm/day> (2026-12-24, methodology §12.5): channel seepage B_CHANNEL x upstream runoff grows with the
# catchment, so in a basin an MWS on a main river got 100-300 mm a season and its shallow store filled to the surface.
# With a cap, seepage is at most CHANNEL_CAP mm/day over the MWS and only where the water table is below the drainage
# threshold d0 (a losing stream). 0 = off (pilot behaviour).
CHANNEL_CAP = float(__import__("os").environ.get("CHANNEL_CAP", "0") or 0)


def simulate(D, p, keep=False):
    n = D.n
    hr = D.two   # two stores; with ALLUVIUM_TWO this takes in alluvium
    T = np.exp(p["logT"])
    if DIS_CAP:
        D.dis_cap = np.array([FALL_M_MONTH.get(t, 0.185) for t in D.subtype]) * p["sy1"] * 1000 / 30.0
        if DIS_CAP_WET != 1.0:
            D.dis_cap = D.dis_cap * np.where(D.wet_band, DIS_CAP_WET, 1.0)
    d1, d2 = D.d1_0.copy(), D.d2_0.copy()
    d2y, cum2 = d2.copy(), np.zeros(n)  # DUAL_S2: deep head at the start of the water year, cumulative dS2
    ymean2 = np.zeros(n)  # DUAL_ADD: running mean of the deep store's net yearly change (mm)
    off1, off2 = np.zeros(n), np.zeros(n)  # WELL_LIMIT: measured minus modelled depth, set each November
    dd1 = np.zeros((n, len(YEARS), 3))
    dd2 = np.zeros_like(dd1)
    terms = [] if keep else None
    A = D.area * 1e4
    for yi in range(len(YEARS)):
        for s in range(3):
            if getattr(D, "use_reset", False) and s < 2:
                # reset to the observed level at the start of the monsoon (s=0, May) and dry season (s=1, Nov)
                r1, r2 = D.reset1[:, yi, s], D.reset2[:, yi, s]
                d1 = np.where(np.isfinite(r1), r1, d1)
                d2 = np.where(np.isfinite(r2), r2, np.where(hr, d2, d1))
                if DUAL_S2:
                    d2y, cum2 = np.where(np.isfinite(r2), d2, d2y), np.where(np.isfinite(r2), 0.0, cum2)
            R = p["a"] * D.rr * D.rshape[:, yi, s]
            R2 = np.where(hr, p["r2"] * R, 0.0) if DEEP_RECH else np.zeros(n)  # straight to the fractured zone
            R = R - R2
            W, W1, W2 = D.W[:, yi, s], D.W1[:, yi, s], D.W2[:, yi, s]
            if PUMP_YEAR and s > 0:
                fy = np.clip(np.exp(-p["e"] * (D.kratio[:, yi] - 1.0)), 0.5, 2.0)
                W, W1, W2 = W * fy, W1 * fy, W2 * fy
            mv = np.zeros(n)
            if SEMI:
                mv = np.where(hr, p["f"] * W1, 0.0)
                W1, W2 = W1 - mv, W2 + mv
            sf1, sf2 = np.zeros(n), np.zeros(n)
            if (WELL_LIMIT or SHALLOW_BOTTOM or SY_LAYERS) and s == 1:
                # November: re-anchor where a measured depth exists this year
                a1_, a2_ = D.anch1[:, yi], D.anch2[:, yi]
                off1 = np.where(np.isfinite(a1_), a1_ - d1, off1)
                off2 = np.where(np.isfinite(a2_), a2_ - d2, off2)
            # STEP=sub:<n> / SUBSTEPS=<n> (2026-12-25, plan A7a): the season is stepped in n parts, with the season's
            # inputs spread evenly over them and the levels updated after each, so leakage, drainage, channel seepage,
            # lateral flow and the well limit follow the moving water table (one step a season computed them all
            # from the start-of-season levels). n = 1 is the old scheme exactly.
            R_s, R2_s, W_s, W1_s, W2_s, mv_s = R, R2, W, W1, W2, mv
            d1s, d2s, acc = d1.copy(), d2.copy(), {}
            for ks in range(NSUB):
                fr, last = 1.0 / NSUB, ks == NSUB - 1
                R, R2, W, W1, W2, mv = R_s * fr, R2_s * fr, W_s * fr, W1_s * fr, W2_s * fr, mv_s * fr
                fq = fr
                if SUB_SHAPE and hasattr(D, "wR"):
                    wr_, ww_ = D.wR[:, yi, s, ks], D.wW[:, yi, s, ks]
                    R, R2 = R_s * wr_, R2_s * wr_
                    W, W1, W2, mv = W_s * ww_, W1_s * ww_, W2_s * ww_, mv_s * ww_
                    fq = D.wQ[:, yi, s, ks]
                sf1, sf2 = np.zeros(n), np.zeros(n)
                if WELL_LIMIT:
                    f1 = 1.0 - dry_at(D.dry1, d1 + off1)
                    f2 = 1.0 - np.where(hr, dry_at(D.dry2, d2 + off2), dry_at(D.dry1, d1 + off1))
                    tot0 = W1 + W2
                    # the share SEMI moved to the deep store is pumped by the shallow store's wells: it stops when they
                    # run dry, not when the tube wells do
                    sf1 = W1 * (1 - f1)
                    sf2 = (W2 - mv) * (1 - f2) + mv * (1 - f1)
                    W1, W2 = W1 - sf1, W2 - sf2
                    if DEEPEN and s > 0:
                        # what-ifs only: farmers deepen dug wells or drill: unmet shallow demand moves to the deep store,
                        # in the share of deep wells still working (hard rock; one store in alluvium)
                        dp = np.where(hr, sf1 * f2, 0.0)
                        sf1, W2 = sf1 - dp, W2 + dp
                    W = W * np.where(tot0 > 0, (W1 + W2) / np.maximum(tot0, 1e-9), 1.0)
                h = D.elev - d1
                dh = h[D.ib] - h[D.ia]
                tpair = np.sqrt(T[D.ia] * T[D.ib])  # geometric mean transmissivity
                qv = tpair * dh * D.cond * DAYS[s] * fr  # m3 into a
                if LAT_CAP:
                    # a season is one step: with a high T the pair's flow can overshoot and the two tables swap sides
                    # (Gokak alluvium, T 2,078 m2/day: +-56,000 mm a season). Cap the flow at half the volume that would
                    # level the two water tables (each MWS has several neighbours)
                    sya, syb = p["sy1"][D.ia] * A[D.ia], p["sy1"][D.ib] * A[D.ib]
                    qeq = np.abs(dh) / (1.0 / sya + 1.0 / syb)
                    qv = np.sign(qv) * np.minimum(np.abs(qv), 0.5 * qeq)
                lat = np.zeros(n)
                np.add.at(lat, D.ia, qv / A[D.ia] * 1000)
                np.add.at(lat, D.ib, -qv / A[D.ib] * 1000)
                lat = np.nan_to_num(lat)
                # lateral_in (31 Dec 2026, an output only): the sideways flow that comes in from neighbours standing
                # higher, shallow and deep together, so that pictures can show incoming - outgoing = net
                # (outgoing = lateral_in - lateral - lateral2)
                lin = np.zeros(n)
                np.add.at(lin, D.ia, np.maximum(qv, 0) / A[D.ia] * 1000)
                np.add.at(lin, D.ib, np.maximum(-qv, 0) / A[D.ib] * 1000)
                lat2 = np.zeros(n)
                if DEEP_LAT:
                    h2 = D.elev - d2
                    both = hr[D.ia] & hr[D.ib]
                    t2 = np.sqrt(np.exp(p["logT2"][D.ia]) * np.exp(p["logT2"][D.ib]))
                    qv2 = np.where(both, t2 * (h2[D.ib] - h2[D.ia]) * D.cond * DAYS[s] * fr, 0.0)
                    if LAT_CAP:
                        s2a, s2b = p["sy2"][D.ia] * A[D.ia], p["sy2"][D.ib] * A[D.ib]
                        q2eq = np.abs(h2[D.ib] - h2[D.ia]) / (1.0 / s2a + 1.0 / s2b)
                        qv2 = np.sign(qv2) * np.minimum(np.abs(qv2), 0.5 * q2eq)
                    np.add.at(lat2, D.ia, qv2 / A[D.ia] * 1000)
                    np.add.at(lat2, D.ib, -qv2 / A[D.ib] * 1000)
                    lat2 = np.nan_to_num(lat2)
                    np.add.at(lin, D.ia, np.maximum(qv2, 0) / A[D.ia] * 1000)
                    np.add.at(lin, D.ib, np.maximum(-qv2, 0) / A[D.ib] * 1000)
                lin = np.nan_to_num(lin)
                Dis = fr * p["k"] * p["sy1"] * 1000 * np.maximum(p["d0"] - d1, 0) ** p["b"]
                if DIS_CAP and s > 0:
                    Dis = np.minimum(Dis, D.dis_cap * DAYS[s] * fr * (2.0 if RECESSION else 1.0))
                L = np.where(hr, fr * p["c"] * (d2 - d1), 0.0)
                seep = p["s"] * D.wshare[:, yi, s] * DAYS[s] * fr
                if SEEP_CAP > 0:
                    seep = np.minimum(seep, SEEP_CAP * DAYS[s] * fr)
                if getattr(D, "seep_lim", None) is not None:
                    seep = np.minimum(seep, D.seep_lim[:, yi, s] * fr)
                tg = D.treegw[:, yi, s] * fr
                def chan_of(qin_):
                    c_ = B_CHANNEL * np.maximum(qin_, 0.0)
                    if CHANNEL_CAP > 0:
                        # losing streams only: no seepage where the water table is above the drainage threshold, and at
                        # most CHANNEL_CAP mm/day over the MWS (wetted channel area limits it, whatever the upstream flow)
                        c_ = np.where(d1 > p["d0"], np.minimum(c_, CHANNEL_CAP * DAYS[s] * fr), 0.0)
                        if CHANNEL_RAMP > 0:
                            # no on/off at d0: seepage grows over the first CHANNEL_RAMP m below it, and is never more
                            # than the water that would lift the table back to d0
                            gap = np.maximum(d1 - p["d0"], 0.0)
                            c_ = np.minimum(c_ * np.minimum(gap / CHANNEL_RAMP, 1.0), gap * p["sy1"] * 1000)
                    return c_
                ro_ = D.ro[:, s] * fr * (np.clip(d1 / RO_ROOM, 0.0, 1.0) if RO_ROOM > 0 else 1.0)
                chan = chan_of(D.qin[:, yi, s] * fq)
                if DIS_D0:
                    # DIS_D0=1 (2026-12-25): drainage in a season can take the table down to d0 but not below it. With one
                    # step a season, drainage from a table near the surface at the start (75 mm in a rabi from 52 mm
                    # stored above d0) overshot to well below d0, so a year that filled the aquifer ended its summer
                    # deeper than a drought year that did not (U3.1 map: 360 MWS shallower after the drought, E7t)
                    rest = R + ro_ + chan + D.ret[:, s] * W - W1 - L + lat + seep - tg - (D.ind1[:, s] + D.pa1[:, yi, s]) * fr
                    Dis = np.minimum(Dis, np.maximum(p["sy1"] * 1000 * np.maximum(p["d0"] - d1, 0.0) + rest, 0.0))
                dqin = np.zeros(n)
                rb = getattr(D, "route_base", None)
                if rb is not None:
                    # scenario: what the MWS sends downstream changes by its change in drainage, less runoff caught by
                    # works (D.route_cap, mm), less the change in its own channel seepage; carried down the graph, it
                    # changes the next MWS's channel inflow and seepage (two passes settle the seepage feedback)
                    cap_ = D.route_cap[:, s] * fr if getattr(D, "route_cap", None) is not None else 0.0
                    for _ in range(3):
                        x_ = (Dis - fr * rb["discharge"][:, yi, s]) - cap_ - (chan - fr * rb["channel"][:, yi, s])
                        dqin = D.route_M @ D.route_lu.solve(x_)
                        chan = chan_of(D.qin[:, yi, s] * fq + dqin)
                dS1 = R + ro_ + chan + D.ret[:, s] * W - W1 - Dis - L + lat + seep - tg - \
                    (D.ind1[:, s] + D.pa1[:, yi, s]) * fr
                dS2 = L - W2 - (D.ind2[:, s] + D.pa2[:, yi, s]) * fr + lat2 + R2
                if LEAK_MID:
                    # leakage from the mid-season head difference, not the start's: with one step a season, the monsoon
                    # rise of the shallow table drove leakage only from November, so the deep store filled in the rabi and
                    # summer while deep wells fall then (diagnostic 25 Dec: deep store +23 mm over the dry season against
                    # a 2.4 m fall in the wells). Solved exactly (implicit midpoint): with A1, A2 the season's other terms,
                    # L = c (d2 - d1 - (A2 + L) / (2000 sy2) + (A1 - L) / (2000 sy1)), stable for any c
                    A1, A2 = dS1 + L, dS2 - L
                    u1, u2 = 1.0 / (2000 * p["sy1"]), 1.0 / (2000 * p["sy2"])
                    Ln = np.where(hr, fr * p["c"] * (d2 - d1 - A2 * u2 + A1 * u1) / (1.0 + fr * p["c"] * (u1 + u2)), 0.0)
                    dS1, dS2, L = A1 - Ln, A2 + Ln, Ln
                a1 = -dS1 / (p["sy1"] * 1000)
                sy_surf = p["sy1"] * 1000  # yield at the surface, for the spill terms below
                if SY_TOP > 0:
                    # the top zone also acts in one-store rock (SINGLE_STORE), which is weathered at the top like other hard rock
                    syv, mt_ = p["sy1"] * 1000, np.where((D.cls == "hard_rock") | D.single, SY_TOP_MULT, 1.0)
                    sy_surf = syv * mt_
                    # water missing below the surface down to depth z (mm): top zone at syv x mt_, below at syv
                    def1 = top_deficit(d1, syv, mt_) - dS1
                    a1 = top_depth(def1, syv, mt_) - d1
                room1 = bucket1 = None
                if SHALLOW_BOTTOM or SY_LAYERS:
                    # layered storage in the hard-rock shallow store, in model depth (anchored depth = model + off1)
                    bm = np.where(hr, D.bottom1 - off1, np.inf)  # bottom in model depth
                    has = np.isfinite(bm)
                    zs = np.where(has, 0.5 * (p["d0"] + np.maximum(bm, p["d0"])), np.inf)
                    m_ = np.where(has & SY_LAYERS, p["sym"], 1.0)
                    sy = p["sy1"] * 1000

                    def stor(z):  # water above depth z, measured down from the surface, mm (up to an additive constant)
                        return -(sy * np.minimum(z, zs) + sy * m_ * np.maximum(z - zs, 0))

                    def depth(S_):
                        z_up = -S_ / sy
                        return np.where(z_up <= zs, z_up, zs + (-S_ - sy * zs) / (sy * m_))
                    tgt = stor(d1) + dS1
                    nz = depth(tgt)
                    if SHALLOW_BOTTOM:
                        # where the November reset put the water table below the bottom already, the bottom there is
                        # too shallow: it then only stops further pumping (never adds water)
                        bme = np.maximum(bm, d1)
                        over = has & (nz > bme)
                        lost = np.where(over, stor(bme) - tgt, 0.0)  # loss the store cannot supply above its bottom
                        cut = np.minimum(lost, W1)  # only pumping is cut; other outflows go on (mass stays balanced)
                        sf1, W1 = sf1 + cut, W1 - cut
                        dS1 = dS1 + cut * (1 - D.ret[:, s])  # less pumping, and less return flow from it
                        W = W - cut
                        nz = depth(tgt + cut * (1 - D.ret[:, s]))
                    a1 = np.where(hr, nz - d1, a1)
                    room1 = np.where(has, np.maximum(stor(p["d0"]) - stor(np.maximum(nz, p["d0"])), 0.0), np.nan)
                    bucket1 = np.where(has, stor(p["d0"]) - stor(np.maximum(bm, p["d0"])), np.nan)
                if SPILL:
                    # water that would raise the water table above the surface leaves as rejected recharge, to the stream:
                    # it is drainage, not storage (without this it vanished when the depth was clipped at 0)
                    sp = np.maximum(-(d1 + a1), 0.0) * sy_surf
                    Dis, dS1 = Dis + sp, dS1 - sp
                    a1 = (a1 + sp / sy_surf) if SY_TOP > 0 else -dS1 / (p["sy1"] * 1000)
                spq = np.zeros(n)
                if SPILL_QUICK:
                    spq = np.maximum(-(d1 + a1), 0.0) * sy_surf  # mm above the surface: quick runoff
                    dS1 = dS1 - spq
                    a1 = a1 + spq / sy_surf
                a2 = np.where(hr, -dS2 / (p["sy2"] * 1000), a1)
                nd1 = np.clip(d1 + a1, 0.0, 200.0)
                nd2 = np.where(hr, np.clip(d2 + a2, 0.0, 300.0), nd1)
                if DUAL_S2 and DUAL_ADD:
                    cum2 = cum2 + dS2
                    slow = d2y - cum2 / (p["sd2"] * 1000)
                    # no swing in the first year (no usual path yet) nor in May
                    swing = 0.0 if ((s == 2 and last) or yi == 0) else -(cum2 - FRAC_YEAR[s] * ymean2) / (p["sy2"] * 1000)
                    nd2 = np.where(hr, np.clip(slow + swing, 0.0, 300.0), nd1)
                    if s == 2 and last:
                        ymean2 = np.where(yi == 0, cum2, 0.5 * ymean2 + 0.5 * cum2)
                        d2y, cum2 = nd2.copy(), np.zeros(n)
                elif DUAL_S2:
                    cum2 = cum2 + dS2
                    sto = p["sy2"] if (s < 2 or not last) else p["sd2"]  # elastic within the year, drained for its net change
                    nd2 = np.where(hr, np.clip(d2y - cum2 / (sto * 1000), 0.0, 300.0), nd1)
                    if s == 2 and last:
                        d2y, cum2 = nd2.copy(), np.zeros(n)
                for k_, v_ in (("recharge", R), ("recharge2", R2), ("channel", chan), ("return", D.ret[:, s] * W), ("W1", W1),
                               ("W2", W2), ("discharge", Dis), ("leakage", L), ("lateral", lat), ("lateral2", lat2),
                               ("shortfall1", sf1), ("shortfall2", sf2), ("spill", spq), ("dS1", dS1), ("dS2", dS2),
                               ("seepage", seep), ("tree_gw", tg), ("dqin", dqin), ("other_recharge", ro_),
                               ("lateral_in", lin)):
                    acc[k_] = acc.get(k_, 0.0) + v_
                d1, d2 = nd1, nd2
            dd1[:, yi, s], dd2[:, yi, s] = d1 - d1s, d2 - d2s
            if getattr(D, "dis_store", None) is not None:  # drainage kept for the streamflow targets (53, STREAMFLOW)
                D.dis_store[:, yi, s] = acc["discharge"]
            if keep:
                terms.append(pd.DataFrame({"uid": D.uids, "year": YEARS[yi], "season": SEAS[s],
                                           **{k_: acc[k_] for k_ in ("recharge", "recharge2")},
                                           "other_recharge": acc["other_recharge"],
                                           **{k_: acc[k_] for k_ in ("channel", "return", "W1", "W2", "discharge",
                                                                      "leakage", "lateral", "lateral2", "shortfall1",
                                                                      "shortfall2", "spill", "dS1", "dS2")},
                                           "dtw1": d1, "dtw2": d2, "seepage": acc["seepage"], "tree_gw": acc["tree_gw"],
                                           "lateral_in": acc["lateral_in"],
                                           "industry": D.ind1[:, s] + D.ind2[:, s],
                                           "homes_animals": D.pa1[:, yi, s] + D.pa2[:, yi, s], "sy1": p["sy1"],
                                           "dqin": acc["dqin"],
                                           **({"room1": room1, "bucket1": bucket1} if room1 is not None else {})}))
    return dd1, dd2, terms


def predict_obs(D, ob, dd1, dd2):
    # span 0: May-November (kharif); 1: November-May (rabi + summer); 2: November-January (JAN_FRAC of rabi)
    sp_ = ob.span.values
    i_, y_ = ob.i.values, ob.yi.values
    v1 = np.where(sp_ == 0, dd1[i_, y_, 0], np.where(sp_ == 2, JAN_FRAC * dd1[i_, y_, 1],
                                                     dd1[i_, y_, 1] + dd1[i_, y_, 2]))
    v2 = np.where(sp_ == 0, dd2[i_, y_, 0], np.where(sp_ == 2, JAN_FRAC * dd2[i_, y_, 1],
                                                     dd2[i_, y_, 1] + dd2[i_, y_, 2]))
    use2 = ob.deep.values & D.two[ob.i.values]
    return np.where(use2, v2, v1)


def resid(z, D, ob):
    p = params_per_mws(D, z)
    dd1, dd2, _ = simulate(D, p)
    r = (predict_obs(D, ob, dd1, dd2) - ob.ddtw.values) * np.where(ob.deep.values, np.sqrt(DEEP_WEIGHT), 1.0) * np.sqrt(ob.wt.values)
    pen = []
    for (kind, c, nm), v, v0 in zip(D.layout, z, D.zprior):
        pen.append((v - v0) / (SIG_CLASS if kind == "class" else SIG_REGION))
    return np.concatenate([r, np.array(pen)])


def fit(D, ob, z0=None):
    z0 = D.z0 if z0 is None else z0
    res = least_squares(resid, z0, args=(D, ob), method="trf", x_scale=1.0, diff_step=1e-2,
                        max_nfev=15 if QUICK else 60)
    return res.x


# -------------------------------------------------------------------------------------- evaluation
def metrics(o, p):
    o, p = np.asarray(o, float), np.asarray(p, float)
    ok = np.isfinite(o) & np.isfinite(p)
    o, p = o[ok], p[ok]
    if len(o) < 5:
        return dict(n=len(o))
    r = np.corrcoef(o, p)[0, 1] if o.std() > 0 and p.std() > 0 else np.nan
    kge = 1 - np.sqrt((r - 1) ** 2 + (p.std() / o.std() - 1) ** 2 + (p.mean() / o.mean() - 1) ** 2) \
        if abs(o.mean()) > 1e-9 else np.nan
    return dict(n=len(o), rmse=np.sqrt(np.mean((p - o) ** 2)), bias=np.mean(p - o), r=r, kge=kge,
                skill_vs_zero=1 - np.mean((p - o) ** 2) / np.mean(o ** 2))


def vertical(D, ob):
    sy = np.array([SY1[t] for t in D.subtype])
    dg = D.dg[ob.i.values, ob.yi.values]
    v = np.where(ob.span.values == 0, dg[:, 0], np.where(ob.span.values == 2, JAN_FRAC * dg[:, 1],
                                                         dg[:, 1] + dg[:, 2]))
    return -v / (sy[ob.i.values] * 1000)


def anomalies(df, col, ref=None, by=("well", "span")):
    """value minus the mean of the same well and span (over `ref` rows if given, else over df itself)"""
    ref = df if ref is None else ref
    m = ref.groupby(list(by))[col].mean()
    return df[col] - pd.Series(list(zip(*[df[b] for b in by]))).map(m).values


def main():
    t0 = time.time()
    D = load()
    ob = D.ob
    print(f"{D.n} MWS, {len(D.regions)} regions, {len(D.layout)} parameters; {ob.well.nunique()} wells, "
          f"{len(ob)} seasonal changes in {ob.uid.nunique()} MWS; neighbour pairs {len(D.ia)}")
    print("changes per region:", D.nobs.to_dict())
    rows, spatial_preds = [], []

    # temporal holdout
    tr, te = ob[ob.year <= 2021], ob[ob.year >= 2022]
    z = fit(D, tr)
    dd1, dd2, _ = simulate(D, params_per_mws(D, z))
    for part, df in [("train", tr), ("test", te)]:
        pass
    allp = ob.copy()
    allp["pred"] = predict_obs(D, ob, dd1, dd2)
    allp["vert"] = vertical(D, ob)
    trp, tep = allp[allp.year <= 2021], allp[allp.year >= 2022].copy()
    clim = trp.groupby(["well", "span"]).ddtw.mean()
    tep["clim"] = pd.Series(list(zip(tep.well, tep.span))).map(clim).values
    mo = trp.groupby(["well", "span"]).pred.mean()
    tep["hybrid"] = tep.pred - pd.Series(list(zip(tep.well, tep.span))).map(mo).values + tep.clim
    lab = "temporal: fit 2017-21, test 2022-24"
    for m in ["pred", "clim", "hybrid", "vert"]:
        rows.append(dict(test=lab, target="seasonal change", method=m, **metrics(tep.ddtw, tep[m])))
    # anomalies relative to each well's training-years mean (obs) and model's own training mean (model)
    tep["obs_anom"] = tep.ddtw - tep.clim
    tep["pred_anom"] = tep.hybrid - tep.clim
    vm = trp.groupby(["well", "span"]).vert.mean()
    tep["vert_anom"] = tep.vert - pd.Series(list(zip(tep.well, tep.span))).map(vm).values
    for m in ["pred_anom", "vert_anom"]:
        rows.append(dict(test=lab, target="anomaly", method=m, **metrics(tep.obs_anom, tep[m])))
    print(f"temporal test done ({time.time() - t0:.0f}s)", flush=True)

    # spatial holdout, leave one tehsil out (warm start from the temporal fit)
    for t in sorted(ob.tehsil.unique()):
        trn, tst = ob[ob.tehsil != t], ob[ob.tehsil == t]
        zt = fit(D, trn, z0=z)
        dd1, dd2, _ = simulate(D, params_per_mws(D, zt))
        tp = tst.copy()
        tp["pred"] = predict_obs(D, tst, dd1, dd2)
        tp["vert"] = vertical(D, tst)
        spatial_preds.append(tp)
        print(f"  left out {t}: {len(tst)} changes ({time.time() - t0:.0f}s)", flush=True)
    sp = pd.concat(spatial_preds)
    sp["obs_anom"] = anomalies(sp, "ddtw")
    sp["pred_anom"] = anomalies(sp, "pred")
    sp["vert_anom"] = anomalies(sp, "vert")
    lab = "spatial: leave one tehsil out"
    for m in ["pred", "vert"]:
        rows.append(dict(test=lab, target="seasonal change", method=m, **metrics(sp.ddtw, sp[m])))
    for m in ["pred_anom", "vert_anom"]:
        rows.append(dict(test=lab, target="anomaly", method=m, **metrics(sp.obs_anom, sp[m])))
    for t, g in sp.groupby("tehsil"):
        for m in ["pred", "vert"]:
            rows.append(dict(test=f"spatial: {t}", target="seasonal change", method=m, **metrics(g.ddtw, g[m])))
        rows.append(dict(test=f"spatial: {t}", target="anomaly", method="pred_anom",
                         **metrics(g.obs_anom, g.pred_anom)))
    for deep, g in sp.groupby("deep"):
        lab2 = f"spatial: {'deep store wells' if deep else 'shallow store wells'}"
        for m in ["pred", "vert"]:
            rows.append(dict(test=lab2, target="seasonal change", method=m, **metrics(g.ddtw, g[m])))
        rows.append(dict(test=lab2, target="anomaly", method="pred_anom", **metrics(g.obs_anom, g.pred_anom)))
    for deep, g in tep.groupby("deep"):
        lab2 = f"temporal: {'deep store wells' if deep else 'shallow store wells'}"
        for m in ["pred", "clim", "hybrid"]:
            rows.append(dict(test=lab2, target="seasonal change", method=m, **metrics(g.ddtw, g[m])))
        rows.append(dict(test=lab2, target="anomaly", method="pred_anom", **metrics(g.obs_anom, g.pred_anom)))
    val = pd.DataFrame(rows)
    val.round(3).to_csv(P / "balance_validation.csv", index=False)
    tep.round(3).to_csv(P / "balance_predictions_temporal.csv.gz", index=False)
    sp.round(3).to_csv(P / "balance_predictions_spatial.csv.gz", index=False)

    # final fit on all wells and full run
    zf = fit(D, ob, z0=z)
    p = params_per_mws(D, zf)
    _, _, terms = simulate(D, p, keep=True)
    sim = pd.concat(terms)
    sim["tehsil"] = sim.uid.map(dict(zip(D.uids, D.tehsil)))
    sim["region"] = sim.uid.map(dict(zip(D.uids, D.region)))
    sim.round(3).to_csv(P / "balance_pilots_mws.csv.gz", index=False)
    pr = []
    for ri, r in enumerate(D.regions):
        i = np.where(D.reg_idx == ri)[0][0]
        pr.append(dict(region=r, n_changes=int(D.nobs.get(r, 0)), **{nm: p[nm][i] for nm in NAMES}))
    pr = pd.DataFrame(pr)
    pr["T_m2_per_day"] = np.exp(pr.logT)
    pr.drop(columns="logT").round(4).to_csv(P / "balance_params.csv", index=False)
    pd.set_option("display.width", 220)
    print(pr.drop(columns="logT").round(3).to_string(index=False))
    print(val[~val.test.str.startswith("spatial: ") | val.test.str.contains("leave|store")].round(2).to_string(index=False))
    print(f"total {time.time() - t0:.0f}s")


if __name__ == "__main__":
    main()
