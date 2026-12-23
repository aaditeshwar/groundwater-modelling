# Closed water balance: process flow

Version 2, 2026-12-21. The full sequence from raw data to the four use-cases: each step's purpose, inputs, method,
outputs, switches, run command and run time, and the choices made at that step with the evidence for them.
Method and notation: `BALANCE_METHODOLOGY.md`. Audits and run-by-run results: `WATER_BALANCE.md`. Data acquisition
in detail (downloads, QA of each source): `PROCESS_FLOW.md` §3-5 and `DATA_DICTIONARY.md`. Flowchart:
`docs/figures/fig_flowchart.png`. All paths are relative to the repo root (`groundwater-modelling/`).

---

## A. Data acquisition (built before this flow; `PROCESS_FLOW.md`)

| Data | Script | Output | Choice made and why |
|---|---|---|---|
| CoRE land use per MWS and year (30 m) | 08c | `data/raw/core_stack/district_lulc/lulc_vector*.csv` | blank class areas count as 0 (CoRE leaves plantation blank in Bhilwara) |
| CoRE rain, runoff, ET per MWS, fortnightly | 07 | `data/interim/mws_fortnight_pilots.csv.gz` | IMD-based rain; CoRE runoff (SCS-CN) |
| MOD16 ET (30 m) by land-use class, monthly | 09c | `data/interim/act4d_et_pilots.csv.gz` | calibrated offset 0.65 − 0.47 cos(2πm/12) mm/day against FLDAS (44) |
| Villages, population, livestock | 08 | `data/raw/core_stack/villages/...` | Census 2011; Livestock Census 2019 |
| MI Census 6th round | 06, 40-43, 47, 51 | `data/processed/mi6_*` | village schedules only in states that passed QA (42); pump energy per MWS |
| CGWB assessments 2017-25 | 10, 11, 46 | `cgwb_block_resources.csv`, `gwra_blocks_*` | block polygons 2024; values interpolated between assessments |
| Wells (CGWB dug wells, India-WRIS, ABY), campaigns | 09e, 09j, 20 | `data/interim/wells_levels_pilots.csv.gz` | May and Nov readings; dry and spike readings dropped (49 QA) |
| Telemetric wells, monthly | 09j | `data/processed/wells_levels_telemetric_monthly.csv.gz` | dry-season recession rate per aquifer type |
| Aquifers, thickness, DEM | 08b, 09f, 09g, 09l | `mws_regions_pilots.csv`, `aquifer_vector.csv` | 15 regions = 5 aquifer types × 3 rainfall bands |
| Sugarcane, paddy | 09h, 09k | `sugarcane_mws_pilots.csv`, paddy share | cane is triple-season cropping (45 TRIPLE_RABI=cane) |
| Deep-well trends | 56 | `data/processed/deep_well_trends.csv` | Theil-Sen, pre-monsoon, 2010-24 |

## B. Building the balance terms

### B1. Rural MWS and villages — `61_rural_mws.py`
- **Purpose:** restrict the balance to farm and forest land; link people and animals.
- **Method:** keep MWS with crop + tree + shrub ≥ 60% and built-up ≤ 15% (2017-24 mean); attach villages by overlap;
  town if > 50 people/ha or > 100,000 people.
- **Out:** `rural_mws.csv`, `mws_village_links.csv`. **Run:** `python scripts/61_rural_mws.py .` (seconds).
- **Choice:** thresholds keep 4,018 of 4,248 MWS; lower thresholds would admit peri-urban MWS whose water does not
  follow the rural uses. CGWB volumes are not rescaled for dropped MWS (they carry 4.7% of volume, 3.7% of cropped area).

### B2. Irrigation pumping estimates — `45_blue_water_pilots.py`, `48_withdrawals_pilots.py`, `51_mi6_pumping_volume.py`
- **Purpose:** three independent estimates of W (methodology §5).
- **Method:** ET-based (double/triple-cropped ET above single-kharif neighbours; `TRIPLE_RABI=cane`); CGWB block
  extraction shared by area × demand index; MI pump energy ÷ lift. Split by MI source and well-type shares.
- **Out:** `blue_water_pilots_mws.csv.gz`, `gw_withdrawals_pilots.csv.gz`, `mi6_pumping_volume_mws.csv`.
- **Choice:** keep all three and let the wells weight them, because they disagree by 2-3× and none is clearly right;
  priors favour CGWB, whose volumes are an official assessment.

### B3. ET by cover and the soil — `62_et_by_cover.py`
- **Purpose:** water used by each cover; what the soil holds and spills.
- **Method:** monthly bucket per cover; capacity AWC × root depth × ROOT_SCALE; trees take a shortfall from S₁ where
  d₁ ≤ 6 m; open-water evaporation (1.05 PET − ET_other) × water spread.
- **Switch:** `ROOT_SCALE` (1 default; 2.5 used). **Out:** `et_by_cover_mws[_rs2.5].csv.gz`.
- **Run:** `ROOT_SCALE=2.5 python scripts/62_et_by_cover.py . <model_processed_dir>` (about 5 minutes).
- **Choices:** MOD16 over FLDAS (FLDAS over-stated rain-fed ET); root scale 2.5 (dry-season gap 67 → 9 mm); open
  water added (MOD16 gives 0.2 × PET over water).

### B4. Homes and animals — `67_people_animals_mws.py`
- **Method:** norms × attribution rules of `config/village_balance_params.csv`, carried from villages to MWS.
- **Out:** `people_animals_gw_mws.csv`, `people_animals_vs_cgwb_dom.csv`. **Run:** seconds.
- **Choice:** norms rather than CGWB domestic extraction (which includes towns; 3× ours at the median block).

### B5. Specific yield — `68_sy_norms.py`
- **Method:** GEC-2015 norms (state reports Table 2.1) area-weighted by CoRE principal-aquifer shares.
- **Out:** `sy_norms_mws.csv`. **Choice:** hard rock fixed; alluvium fitted within 4-20% because the principal
  aquifer cannot distinguish older from younger alluvium.

### B6. Industry — inside `49_balance_pilots.py` (`industrial_mm`)
- CGWB block industrial extraction × built-up share; S₂ in hard rock. **Choice:** the CGWA NOC register would locate
  large users but not give totals, and the portal could not be reached; the residual analysis (D3) found no sign of
  an under-counted industrial draw.

## C. Checking before fitting

### C1. Balance identity — `docs/WATER_BALANCE.md`
Four stores, the equations, every term classed known / bounded / unknown.

### C2. Closure audit — `63_closure_audit.py`
- Soil gaps and spill; shallow-store residual where wells exist (storage change from wells minus known terms), flagged
  against the drainage bound ± 20 mm lateral; CGWB volume in dropped MWS.
- **Out:** `closure_audit_mws.csv.gz`, `closure_audit_blocks.csv`. **Finding:** monsoon rises beyond known inflows
  (48% of MWS-seasons) and dry-season falls beyond pumping + drainage (50%) — both pointed to specific yield.

### C3. Identifiability — `64_identifiability.py`
- What each data source constrains and how tightly. **Out:** `identifiability.csv`. **Finding:** dry-season
  pumping and drainage only as a sum; Sy₁ and the well factor only as a ratio; leakage only through deep wells.

## D. Fitting and testing

### D1. The process model and joint fit — `49_balance_pilots.py` (simulate), `52_joint_model.py`, `53_joint_wells.py`
- **Method:** seasonal recurrence of two stores 2017-24 (methodology §3.3); trust-region nonlinear least squares on
  well changes with Gaussian priors and partial pooling over 15 regions; well factor by ridge regression alternated
  with the physics; tehsil-left-out and temporal validation; Gauss-Newton intervals.
- **Switches** (environment; all on in the current run unless noted):

| Switch | Effect | Added in | Evidence for keeping it |
|---|---|---|---|
| `DEEP_RULE=thick` | shallow/deep well assignment by aquifer thickness | combined setup | pooled error 5.19 vs 5.21-5.59 m |
| `WEIGHTS=cgwb` | pumping weight priors favour CGWB | combined setup | tehsil-left-out 4.51 vs 4.54 m |
| `CLOSED=1` | seepage term, tree uptake, industry, recharge timing by spill, drainage cap | closed balance | closes the soil and every store; U1 unchanged |
| `ROOT_SCALE=2.5` | which soil run to read | closed balance | soil gap 67 → 9 mm |
| `HOMES=1` | homes and animals as known withdrawals | closed 2 | consistency (5 mm a year) |
| `PUMP_YEAR=1` | dry-season pumping responds to kharif rain | closed 2 | no gain; kept (fit sets it near 0 where it does not help) |
| `DEEP_TREND=1` | deep-well trend constraint per region | closed 2 | deep-trend bias +0.22 → +0.02 m/yr |
| `SY_NORMS=1` | Sy₁ from GEC norms, alluvium fitted | closed 3 | best U1 error; seepage off its bound |
| `SEEP_MAX=10` | seepage cap 10 mm/day | closed 3 | at 30 it absorbed the Sy error |
| `RECESSION=1` | drainage ∝ height^β, cap doubled | closed 4 | residual grows after wet monsoons (−29 mm per unit rain ratio) |
| `SEMI=1` | semi-confined deep store (Sy₂ ≥ 0.0003), share f of shallow pumping to deep, deep wells full weight | closed 4 | deep wells swing ±2.4 m, model ±0.3-0.6 m |

- **Run:** make a run directory (copy of `data/processed` with `rural_mws.csv`, `et_by_cover_mws_rs2.5.csv.gz`,
  `people_animals_gw_mws.csv`, `sy_norms_mws.csv`, `deep_well_trends.csv`; link `scripts`, `config`, `data/interim`,
  `data/raw`), then
  `CLOSED=1 PUMP_YEAR=1 HOMES=1 DEEP_TREND=1 SY_NORMS=1 SEEP_MAX=10 RECESSION=1 SEMI=1 ROOT_SCALE=2.5 DEEP_RULE=thick WEIGHTS=cgwb python scripts/53_joint_wells.py <run_dir>`
  (45-90 minutes on two cores).
- **Out (run directory):** `jointw_pilots_mws.csv.gz` (every term per MWS, year, season), `jointw_predictions_spatial.csv.gz`,
  `jointw_validation.csv`, `jointw_params.csv`, `jointw_weights.csv`, `jointw_amplification.csv`,
  `closed_balance_intervals.csv.gz`, `closed_param_sd.csv`, `jointw_zfinal.npy`.

### D2. Use-case evaluation — `66_usecase_eval.py`
- U1 (process and hybrid errors, tehsil left out), U1.1 (MWS storage change against wells), U2 (rabi area anomaly
  against modelled post-monsoon gain, kharif rain and observed rise), U3 (dry-season anomaly; after dry monsoons; deep
  trend by tehsil). **Run:** `EVAL_OUT=<file> python scripts/66_usecase_eval.py <gw-var dir> RUN1 RUN2 ...`
  (about 8 minutes per run). **Out:** `usecase_eval*.csv`.

### D3. Reset, residual, level forecasts — `69_reset_residuals.py`
- Re-runs the fit reset to observed levels each season; residual per MWS and span; attribution by OLS with tehsil
  bootstrap; level forecasts at wells (free run, reset one season ahead, persistence, climatology).
- **Out:** `reset_residuals_mws.csv`, `reset_attribution.csv`, `level_forecasts.csv` (run directory).
- **Run:** same switches as D1, `python scripts/69_reset_residuals.py <run_dir>` (minutes with saved parameters).
- **Findings (closed 3):** depth forecast RMSE: free 9.2 m, reset 5.7 m, persistence 6.9 m, climatology 6.8 m;
  dry-season residual not explained by industry; larger in alluvium and after wet monsoons.

### D4. Corrections on top
- Hybrid U1 engine (`55_ml_compare.py`, `58_u1_engine.py`): gradient boosting on drivers + process outputs.
- Deep-store decline flag (`56_deep_store.py`): Theil-Sen trends, classifier (AUC 0.75).

## E. Products

- **Village sheets** — `57_village_balance.py` (v3), per tehsil: `python scripts/57_village_balance.py <tehsil> <run_dir>/data/processed`
  → `village_balance_<tehsil>.csv`; all tehsils in `village_balance_all.csv.gz`, `village_balance_tehsil_summary.csv`.
  Homes and animals: where the model already took them out (`HOMES=1`), the MWS amount is swapped for the village's own.
- **Figures** — `scripts/fig_cross_section.py`, `docs/figures/fig_flowchart.dot` (render with `dot -Tpng`),
  `scripts/fig_wells.py <run_dir>` (well series and scatter), gains figure from `usecase_eval_ladder.csv`.

## F. Runs kept for comparison (`gw-var/<name>`)

| Run | Setup | Purpose |
|---|---|---|
| V1 | earlier default process model | starting point |
| DR_thick | + thickness rule for shallow/deep | aquifer split |
| WF_cgwb | + CGWB-favoured pumping weights | pumping prior |
| COMB | thickness + CGWB weights + cane | best "wells-first" setup |
| CLOSED | + closed balance (seepage, trees, industry, spill timing, cap) | closure |
| CLOSED2 | + homes and animals, year-varying pumping, deep trend | known withdrawals, deep bias |
| CLOSED3 | + Sy from GEC norms, seepage cap 10 | specific yield |
| CLOSED4 | + faster recession, semi-confined deep store | recession and deep swings |
| KD | CLOSED4 + `K_COV=drainage` | covariate on k: no change (5.11 m), not adopted |
| KU | CLOSED4 + `K_COV=uztc` (GloFAS v4 upper-zone time constant, `data/interim/mws_glofas_pilots.csv`) | no change (5.09 m), not adopted |
| H1 | CLOSED4 + `HARM_TARGET=1` (targets from `70_harmonic_targets.py`, one cosine) | worse (5.37 m): smoothing shrinks the swing; not adopted |
| H2 | H1 + `K_COV=drainage` | same as H1 |
| DS | CLOSED4 + `DUAL_S2=1` (elastic and drained deep storage) | best U1 so far 5.02 m; deep-trend bias +0.23; candidate default |
| FR | CLOSED4 + `REGIONS=finer` (`72_finer_regions.py`) | worse 5.15 m; not adopted |
| TP | CLOSED4 + `T_PRIORS=pdf` (CGWB report transmissivity) | 5.08 m; alluvium T stays at its lower bound |
| CR | CLOSED4 + `CANAL_RO=3` (other recharge weighted to canal MWS) | 5.08 m; deep-trend bias +0.20 |
| **CLOSED5** | CLOSED4 + `DUAL_S2=1 T_PRIORS=pdf CANAL_RO=3` | **new default**: 5.01 m; deep-trend bias +0.17 (rank 0.27); median tehsil 3.63 |

## G. Open items

1. ~~Harmonic targets~~: tested 2026-12-21 (H1, H2), not adopted (methodology §8). Anchoring to observed levels
   (resets, `69`) stays the way to use well levels for monitored MWS.
2. Rebuild the MWS adjacency with a 25 m buffer (`09e` uses `touches`, which finds a median of 2 neighbours and 36% of
   the perimeter), and let neighbours outside the pilot set exchange water at a head from their DEM elevation and the
   regional depth (methodology §12). Needs the MWS polygons on the user's computer.
3. NAQUIM transmissivity ranges by aquifer as priors on T.
4. Finer regions or within-region covariates where tehsils of one region differ (granite-gneiss, dry alluvium;
   methodology §13); more tehsils where a region has 1-3.
5. CGWB command / non-command sub-units; recharge by source outside Punjab and Madhya Pradesh; in-storage resources.
6. CGWA NOC register for locating large industrial users, from a browser in India.
7. U2 and U3 year-to-year skill remains low; the dry-season fall follows the monsoon rise, not the rain.

## H. Basin scale (from December 2026; methodology §14 and Appendix A)

Run on the NFS machine (mount `/mnt/act4d/core_stack_data`), in this order; `<code>` is the basin (`04` Krishna).

| Step | Script | Does | Output (`data/interim/`) |
|---|---|---|---|
| H1 | `79_basin_inventory.py --basin <code>` | sub-basins, MWS, pilot tehsils, CWC stations | `basin_<code>_inventory.csv` |
| H2 | `80_check_layers_vs_api.py` | mount layers against the CoRE API for sample tehsils | `layer_check_vs_api.*` |
| H3 | `77_fetch_wris_discharge.py --basin <code> --districts-from-stations <Name>` | CWC discharge from India-WRIS | `raw/streamflow/wris/basin_<code>/` |
| H4 | `81_match_points_to_mws.py` (first run) | basin MWS list and areas (graph from the connectivity layer) | `basin_<code>_mws_drainage.csv` |
| H5 | `83_raster_outlets.py` | MWS outlets and raster drainage from the single-flow catchment raster | `basin_<code>_mws_outlets.csv` |
| H6 | `86_route_by_raster.py` | the drainage graph (raster walk) | `basin_<code>_mws_links_rw.csv`, `_rw_summary.txt` |
| H7 | `81_match_points_to_mws.py --links ..._mws_links_rw.csv --links-mode replace` | gauges and dams on the graph, regulation | `basin_<code>_gauges_mws.csv`, `_dams_mws.csv` |
| H8 | `87_baseflow_cwc.py` | baseflow separation per gauge and water year | `basin_<code>_baseflow_*` |
| H9 | `88_match_grrr.py` | GRRR outlets on the graph; GRRR against CWC | `basin_<code>_grrr_*` |

`82_diagnose_sinks.py`, `84_inspect_drainage_lines.py` and `85_connectivity_from_drainage_lines.py` are diagnostics
and the alternative graph compared in Appendix A. Through the chat's bridge, H4-H9 are started with
`sh scripts/run_bg.sh <name> '<step> && <step>'` (`RUNNING.md` §5.1). Next: the sub-basin balance (BHU first) with the
baseflow block in the joint fit.
