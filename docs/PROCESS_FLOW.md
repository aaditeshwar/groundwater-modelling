# Process flow: from raw data to the groundwater use-cases

**Start here.** This page explains what the `gw-deep` work is for, which datasets it uses and why, how they flow into the groundwater model, and where each step stands. The other documents go into detail on one part each; they are linked at the bottom and from each step.

Status as of 18 Dec 2026.

## 1. What we are trying to answer

The aim is to estimate, for every micro-watershed (MWS, about 1,000–1,500 ha, as defined by CoRE Stack) in India, how much groundwater is used in each season, how much storage is left in the shallow and deep aquifer, and how much the aquifer can still hold, and then to use these estimates in a predictive "what-if" model. This model is the groundwater part (f4) of the socio-hydrological framework in the AAAI 2027 paper, which has four parts: f1 surface water, f2 cropping, f3 crop evapotranspiration (ET), and f4 groundwater stock.

The use-cases it has to serve (from [METHODOLOGY.md §1](METHODOLOGY.md)):

| # | Use-case | What the model must produce |
|---|---|---|
| U1 | **Inform villages** | Groundwater use against recharge for their MWS, by season, with ranges, for a facilitator to discuss |
| U2 | **Rabi crop choice from kharif rainfall** | Given this kharif's rain and the storage left in October, how much rabi area of which crops the aquifer can carry |
| U3 | **Drought and consecutive droughts** | Water available after one dry year and after two dry years in a row |

## 2. Dataset names used in all documents

Several datasets are called "census" or "assessment", so the documents use these names. Where a document says only "the census", it means the MI Census 2017-18 below.

| Name used | What it is | Who publishes it | Year(s) | Unit of a row |
|---|---|---|---|---|
| **MI Census 2017-18 – scheme files** | 6th Minor Irrigation Census: one row per minor-irrigation scheme (dug well, shallow/medium/deep tube well, surface-flow scheme, surface-lift scheme) with depth, pump hours, horsepower and irrigation potential utilised (IPU) by season | Ministry of Jal Shakti (mowr.nic.in; surface-water files for the other states from data.gov.in) | reference year 2017-18 | scheme |
| **MI Census 2017-18 – village schedules** | The same census's village form: geographical, cultivable, net sown and irrigated area (all sources, including canals) and an average groundwater level per village | data.gov.in | 2017-18 | village |
| **Population Census 2011** | The decennial census | Registrar General of India | 2011 | — |
| **LUS 2017-18** | Land Use Statistics: state net and gross irrigated area | Ministry of Agriculture, via the RBI Handbook of Statistics on Indian States | 2017-18 | state |
| **CGWB GWRA block tables** | Dynamic Ground Water Resource Assessments: recharge, extraction by use and stage of extraction per block | Central Ground Water Board | national reports 2017–2025; block tables parsed from the 2023–2025 state reports | block × year |
| **GEC-2015** | Ground Water Estimation Committee methodology: norms for infiltration, specific yield, return flow, tank seepage | CGWB | 2015 | — |
| **CGWB dug wells / ABY points / India-WRIS stations** | Observation wells with depth to water: CGWB's dug-well network, Atal Bhujal Yojana monitoring points, and India-WRIS stations (manual and telemetric) | CGWB, Ministry of Jal Shakti | 1994 onwards | station × reading |
| **DES APY** | District crop area, production and yield by season | Directorate of Economics and Statistics | 2010-11 to 2022-23 | district × year × season × crop |
| **CoRE Stack layers** | Per-MWS layers from the CoRE Stack API: fortnightly precipitation, runoff and FLDAS ET; soil available water capacity; cropping intensity; land use; aquifer type (`aquifer_vector`); block groundwater values (`soge_vector`, a copy of the CGWB GWRA); surface water bodies; village polygons and village × MWS overlaps | CoRE Stack (IIT Delhi) | 2017 onwards | MWS, village |
| **CoRE MOD16 AET/PET** | 30 m monthly actual and potential ET (MODIS MOD16 downscaled), which sees irrigation | CoRE Stack team | received; on your NFS mount `/mnt/act4d` | pixel × month |
| **SEFT cache** | Our social-ecological functional types library (`social-ecological-functional-types`, `v2-reconciled`): archetypes and stresses per MWS, including the split of non-kharif cropping into canal, tank, groundwater and residual moisture | this project | — | MWS |

The Population Census 2011 is **not used as data**, as agreed. It appears only because CoRE village polygons carry Census 2011 village codes (`vill_id`), which we use as identifiers.

## 3. The flow

```mermaid
flowchart TD
  subgraph A["1. Acquire (data/raw)"]
    A1[CGWB GWRA state reports + GEC-2015]
    A2[MI Census 2017-18 scheme files]
    A3[MI Census 2017-18 village schedules]
    A4[Wells: CGWB dug wells, ABY, India-WRIS]
    A5[DES APY crops]
    A6[CoRE Stack: fortnightly P/Q/ET, soge, villages, MWS overlaps]
    A7[SEFT cache]
    A8[CoRE MOD16 AET/PET - received, not yet examined]
  end
  subgraph B["2. Standardise (data/processed)"]
    B1[cgwb_block_resources]
    B2[MI scheme totals per village and type]
    B3[mi6_village_schedule / mi6_village_irrigation]
    B4[wells_stations + levels]
    B5[des_crop_apy + dominant crops]
    B6[mws_fortnight_pilots]
  end
  subgraph C["3. Cross-check: decide which source to trust for what"]
    C1[CGWB tables = CoRE soge_vector]
    C2[MI village schedules vs LUS 2017-18]
    C3[MI levels vs observation wells]
    C4[SEFT shares vs MI Census]
    C5[MI villages matched to CoRE villages]
  end
  subgraph D["4. Per-MWS inputs, pilot tehsils first"]
    D1[Green/blue ET per season]
    D2[Withdrawal by source and store]
    D3[Recharge, tank seepage, discharge priors]
    D4[Well levels and specific yield]
  end
  subgraph E["5. Model"]
    E1[f4 two-store groundwater balance, calibrated per MWS]
    E2[What-if: f1-f3 + f4]
  end
  A1-->B1-->C1-->D3
  A2-->B2-->C2
  A3-->B3-->C2
  B2-->C4
  B3-->C3
  A4-->B4-->C3
  B4-->D4
  A5-->B5-->D1
  A6-->B6-->D1
  A6-->C5
  B3-->C5-->D2
  A7-->C4-->F[Changes to SEFT rules]
  A8-.->D1
  C2-->D2
  D1-->D2-->E1
  D3-->E1
  D4-->E1
  E1-->E2-->U[U1 inform villages / U2 rabi choice / U3 drought]
```

## 4. Each dataset: why it is used and where it stands

| Dataset | Used for (model term) | Script → output | Status | Detail |
|---|---|---|---|---|
| CGWB GWRA block tables | The **seasonal** split that CoRE `soge_vector` lacks: recharge from rainfall and from other sources (canal seepage, return flow, tanks) for the monsoon and non-monsoon seasons, natural discharge, and extraction by use (irrigation, industry, domestic). These give seasonal recharge priors (D3) and block irrigation extraction to calibrate MWS withdrawal | `10`, `11` → `cgwb_block_resources.csv` | Done: 19,058 block rows from 71 of 91 state reports (2023–2025) | [QA_report §CGWB](QA_report.md), [DATA_DICTIONARY](DATA_DICTIONARY.md) |
| CoRE `soge_vector` | Annual block values (stage of extraction, total extraction) already on each MWS; used to check the PDF parsing and to link blocks to MWS | `05`, `12` | Done: matches the GWRA tables exactly (23 of 23 blocks); units are ham, not bcm | [METHODOLOGY §5.1](METHODOLOGY.md) |
| CoRE fortnightly P, runoff, FLDAS ET | Rain and runoff inputs; seasons from monsoon onset; ET *without* irrigation (D1) | `07` → `data/interim/mws_fortnight_pilots.csv.gz` | Done for the 17 pilot tehsils, July 2017–June 2026 | [PILOTS](PILOTS.md) |
| CoRE MOD16 AET/PET | Observed ET *with* irrigation; blue water = AET − green ET (D1) | — | **Available** on your WSL NFS mount `/mnt/act4d`; to be clipped to the pilot tehsils and examined | [METHODOLOGY §5.2](METHODOLOGY.md) |
| Observation wells (CGWB dug wells, ABY, India-WRIS) | Storage change ΔS = Sy × Δh for the shallow store (dug wells) and deep store (piezometers, bores) (D4) | `20` → `wells_*` | Done: 79,705 stations, 3.48 M campaign readings, 362,029 telemetric station-months | [QA_report §Wells](QA_report.md) |
| DES APY | Dominant crops per season for crop coefficients (D1) | `30` → `des_*` | Done: 746 districts | [DATA_DICTIONARY](DATA_DICTIONARY.md) |
| MI Census 2017-18 – scheme files | **Source split** of withdrawal: dug well vs tube wells vs surface schemes; pump hours × HP to split use between shallow and deep stores; well depths for aquifer capacity (D2, capacity) | `40`, `41` → `mi6_village/MI6_*_village.csv.gz` | Done: all states, groundwater and surface water | [DATA_DICTIONARY](DATA_DICTIONARY.md) |
| MI Census 2017-18 – village schedules | Canal-irrigated area as gross irrigated minus minor-irrigation IPU (D2); census groundwater level | `41` → `mi6_village_schedule`, `mi6_village_irrigation` | Done, but **area figures are only usable in 13 states** (see §5) | [QA_report §village schedules](QA_report.md) |
| LUS 2017-18 | Reference for checking the village schedules' state totals | config file | Done | [QA_report](QA_report.md) |
| CoRE villages + village × MWS overlaps | Bring the MI Census (by village name) onto MWS | `08` → `data/raw/core_stack/villages/`; `43` → `mi6_core_village_xwalk.csv`, `mi6_mws_pilots.csv` | Done for the 17 pilots: 81% of matches have identical names, 82% have areas within 2× | [DATA_DICTIONARY](DATA_DICTIONARY.md) |
| SEFT cache | Archetypes and stresses for the what-if responses; its irrigation-source split is checked against the MI Census | `50` → `seft_vs_mi6_*` | Compared on 221 tehsils | [seft_census_comparison](seft_census_comparison.md) |

## 5. What the cross-checks decided

These results changed how each source is used:

1. **CoRE `deltaG` is not used.** It is P − runoff − FLDAS ET, and FLDAS ET has no irrigation, so it misses pumping (rabi deltaG is positive in over-exploited Mandalgarh). Pumping has to come from MOD16 AET (blue water) and from the CGWB block totals.
2. **CGWB GWRA tables and CoRE `soge_vector` agree where they overlap, but only the tables have the seasons.** `soge_vector` carries annual stage of extraction and total extraction; the state-report tables also split recharge into monsoon and non-monsoon, rainfall and other sources. That split is why the PDFs were parsed.
   - All four seasonal recharge terms parsed for 11,822 block rows in 28 states. In these, the monsoon season supplies a median 79% of annual recharge (interquartile range 71–87%).
   - CGWB's seasons are monsoon / non-monsoon, not kharif / rabi / summer. They are used as priors on recharge per season, not as the model's seasons.
   - CoRE year *Y* is the assessment "as on *Y*", in ham.
3. **MI Census village schedule areas are trusted only where they pass two checks:** state net irrigated area within 0.67–1.5× LUS 2017-18, and fewer than 20% of villages with minor-irrigation IPU above gross irrigated area. 13 states pass (AR, CG, HP, HR, JK, KL, MG, MP, OD, PJ, RJ, SK, UK).
   - Elsewhere they are far off: Maharashtra 3.7× LUS, with 55% of villages reporting one number for net sown, net and gross irrigated area.
   - There the canal estimate from the schedules is not used. Only the **scheme files** are used: source shares, well counts, depths, pump hours. This follows the earlier decision that the census is authoritative for irrigation source and well counts, not areas.
   - Replacements for the doubtful states' area figures are in §6a.
4. **MI Census groundwater levels are not the water table.** Across 481 districts they are a median 1.7× deeper than observation-well readings, and 9× deeper in Karnataka's hard rock. They seem to report the pumping level in the village's wells.
   - They are not used for ΔS.
   - They may help as an indicator of deep-store depth, alongside MI well depths.
5. **SEFT overstates groundwater-irrigated area and gives tanks too large a share of minor irrigation.** Per hectare, SEFT's groundwater rabi area is a median 1.9× the MI Census well IPU over 218 tehsils, and its groundwater share of minor irrigation is 0.15 lower. See §7.
6. **Village matching works well enough to bring the MI Census onto MWS** in the pilots: 73–100% of MWS village area found a census match. Area agreement is weakest where the schedules are doubtful (Godda, Baramati, Daund).
7. **Checks on the act4d NFS extraction for the 2,255 pilot MWS** (`scripts/44_act4d_checks.py`; outputs `data/processed/act4d_*.csv`):
   - **Use `hydrology/fortnightly/hydrology_fortnightly_*.gpkg`, not `hydrology_v3`.** The gpkg matches the CoRE API to 0.01 mm in every fortnight for precipitation, runoff and ET, and runs to June 2026. `hydrology_v3` has the same P and ET but older runoff (37% higher in sum) and stops at June 2025.
   - **The connectivity layer is usable as is.** It covers all 259,435 MWS. The `downstream` field is given for 95.6% and always agrees with the inverse of the `upstream` lists. 61 MWS appear upstream of two MWS. All pilot MWS are in the graph, and 342 of their 2,357 upstream links come from outside the pilot set, so routing needs those neighbours' runoff too.
   - **MOD16 AET (uncalibrated) is lower than FLDAS ET**: a median 0.73× over MWS-years, i.e. AET/P 0.62 against FLDAS ET/P 0.85. The gap is largest in Balangir, Karera and Mulbagal (about 350 mm/yr). That level difference is a reason to apply the ET calibration before scaling up.
   - **The blue-water proxy behaves as intended.** Double-cropped pixels use more water than single-kharif pixels of the same MWS mostly in January–March (median +0.18, +0.42 and +0.22 mm/day). Across the 17 pilot tehsils, the November–March excess ranks in the same order as MI Census rabi irrigated area per hectare (Spearman 0.55; Pehowa highest at 82 mm). Baramati is the clear outlier: highest census share and a small excess, which may be sugarcane on "triple/perennial" pixels rather than the "double" class.
   - Single non-kharif pixels show *less* ET than single-kharif ones in July–November and almost none extra in rabi, so they are not used as an irrigated class on their own.
8. **Irrigation (blue) water by season and store, pilots** (`scripts/45_blue_water_pilots.py`; calibration rules in `config/et_calibration_rules.csv`; outputs `data/processed/blue_water_pilots_{mws,tehsil}.csv*`):
   - The crop calibration is applied only in the seasons a class carries a crop (agreed 2026-12-19). Applied every month, it adds about 93, 32 and 113 mm in kharif, rabi and zaid to any one-unit difference in cropping intensity, which would show fallow double-cropped land as irrigated in zaid.
   - Triple/perennial (sugarcane included) is irrigated in all three seasons. Single non-kharif is rain-fed.
   - Source split uses the MI Census 2017-18 rabi irrigated area by scheme type; shallow tube wells go to the shallow store only where the aquifer is alluvial. SEFT has no aquifer class for 539 of 2,255 pilot MWS; those in alluvial states are defaulted to alluvial and flagged.
   - **Blue water from ET is well below CGWB irrigation extraction**: 0.11–0.44× in 8 of 10 matched blocks (Daund 0.78, Godda 2.25). Reasons, in likely order: kharif irrigation is invisible when the single-kharif reference is itself irrigated (Pehowa paddy: 1.6 mm kharif blue against 341 mm/yr CGWB extraction); CGWB reports gross draft, part of which returns as recharge; MOD16 underestimates irrigated ET even after calibration; and ET-based blue water counts only double/triple pixel area. FLDAS ET was tested as a rain-fed reference instead and does not work: it sits 30–110 mm above calibrated single-kharif AET in kharif.
   - **Orchards added (2026-12-19, after 09c was re-run with LULC v4 class 13 split out).** Orchards and plantations are calibrated with the fallback agroforestry rule in every month and counted as irrigated only in rabi and zaid (their ET above single-kharif pixels). They cover 25% of pilot pixels in Mulbagal, 20% in Challakere, 17% in Warud, 12% in Daund and 8% in Baramati. With them, ET-based groundwater irrigation against CGWB (2022–2024 median, block values spread onto MWS by polygon overlap, script 46): median ratio 0.50 over 17 tehsils, Challakere 0.20→0.83, Mulbagal 0.15→0.31, Warud 0.13→0.22, Baramati 0.17→0.28. Rank agreement with CGWB: Spearman 0.69 across tehsils (0.78 without Pehowa, where kharif paddy irrigation is still invisible) and 0.53 across 2,242 MWS.
   - **Consequence for the design:** ET-based blue water is used for the *pattern* (which MWS, which season, which store), and CGWB block irrigation extraction for the *volume* (each block's annual total is distributed over its MWS and seasons in proportion to ET-based blue water, with kharif irrigation added from the paddy and MI kharif area). The CGWB year-format caution (§8 notes) applies.

9. **Groundwater withdrawals scaled to CGWB** (`scripts/47_mi6_season_energy_to_mws.py`, `scripts/48_withdrawals_pilots.py`; output `data/processed/gw_withdrawals_pilots.csv.gz`, per MWS, water year 2017–2024 and season, shallow and deep store, mm):
   - **Volume:** CGWB block irrigation extraction; assessment year Y is taken as water year Y−1. Other water years take the nearest assessment scaled by the block's ET-based groundwater irrigation that year (clipped 0.5–2×). Volume is conserved within each block, counting the block area outside the pilot MWS at the block-average rate.
   - **Where within a block:** overlap area × demand index, the mean of ET-based groundwater irrigation and MI Census pump energy per ha, each scaled to a block mean of 1. The two indices agree only moderately across MWS (Spearman 0.35), so this choice matters at MWS scale.
   - **When:** the kharif share comes from MI Census pump energy (HP × hours) by season, plus a third of perennial; it is 70% in Pehowa (paddy), 72% in Godda, under 10% in Asnawar, Gaurihar and Mandalgarh. The rest is split between rabi and zaid by that year's ET-based irrigation.
   - **Which store:** MI irrigated area by well type in the season. Alluvial MWS have a single unconfined store (agreed 2026-12-19); on hard rock, dug wells draw on the weathered zone and tube wells (shallow ones included) on the fractured zone.
   - **Kharif share checked for Godda** (72%): in absolute terms it is 7.5 mm/yr over the MWS, from 312 in-use wells (285 dug wells) irrigating 363 ha in kharif and 182 ha in rabi across 33,000 ha; i.e. supplemental irrigation of kharif rice. The MI Census records this directly, so it is kept. A district cross-check from DES crop areas and the UPAG crop calendar is planned; note that DES season labels are not reliable for timing (Godda reports most rice under "Rabi" in 2022, which is winter-harvested aman rice).
   - Result (median MWS, water years 2017–2024): from 1 mm/yr in Bankura to 354 mm/yr in Pehowa, with year-to-year ranges such as Mandalgarh 55–89 and Pehowa 296–477 mm.

10. **Seasonal groundwater balance, first calibrated version** (`scripts/49_balance_pilots.py`, version 2, 2026-12-19; v1 kept as `49_balance_pilots_v1.py`; outputs `data/processed/balance_*`). A process-based bucket model per MWS (one store on alluvium, weathered + fractured on hard rock), seasons June–Oct / Nov–Feb / Mar–May to match the CGWB campaigns, with routing, return flow, CGWB-scaled withdrawals, lateral Darcy flow between neighbours (09e adjacency, CoRE DEM), and rain recharge = factor × CGWB block rainfall recharge spread by the year's rain surplus. Parameters per region (aquifer sub-type × rainfall band, 15 regions; agro-ecological zone not served by the API), partially pooled within alluvium and hard rock, fitted on 5,201 seasonal level changes of 650 wells.
   - **Seasonal change (May→Nov, Nov→May):** beats the vertical-only ΔG/Sy baseline (CoRE change_in_well_depth logic) in both tests (temporal RMSE 5.3 vs 7.3 m, r 0.56 vs 0.08; leave-one-tehsil-out 5.6 vs 6.5 m, r 0.46 vs 0.22), but not each well's own mean change (temporal RMSE 4.05 m, r 0.79).
   - **Year-to-year anomalies (the drought question): no skill yet** (r 0.08 temporal, 0.12 spatial). The observed kharif-rise anomalies do follow monsoon rain (per-well median r −0.47; India-WRIS wells −0.42, ABY piezometers only −0.15), and the model's anomalies point the right way but are about half the observed size (s.d. 1.6 vs 3.5 m) and correlate weakly with the observed ones (0.29 on India-WRIS wells, −0.08 on ABY).
   - **Parameters:** the recharge factor reaches its upper bound (3× CGWB rainfall recharge) in 12 of 15 regions, with low specific yields (0.005–0.035 in hard rock). Recharge factor and specific yield trade off (a level rise is recharge ÷ Sy), so they are not separately identified from level changes alone; the large factor says the wells rise far more in the monsoon than block-average CGWB recharge over a block-average specific yield implies.

11. **Balance version 3 and the anomaly correction** (`scripts/49_balance_pilots.py` v3, `scripts/50_anomaly_correction.py`; outputs `balance_*`, `anomaly_*`; 2026-12-19).
   - Store-1 specific yield fixed by aquifer sub-type (alluvium 0.12, basalt 0.02, granite–gneiss 0.015, sedimentary 0.025, schist–quartzite 0.015); deep-store wells weighted 0.5. The recharge factor still goes to 4–5× CGWB block rainfall recharge in 7 of 15 regions: observed monsoon rises are much larger than block-average recharge over these specific yields implies (wells sit where recharge concentrates, or CGWB recharge is low, or both).
   - **Shallow-store wells** (CGWB dug wells, India-WRIS): seasonal change predicted out of tehsil with r 0.69, RMSE 4.5 m (vertical baseline r 0.14, 8.6 m); in the temporal test 4.3 m against 3.7 m for each well's own mean. **Deep-store wells** (mainly ABY piezometers): no skill (r 0.12).
   - **Year-to-year anomalies:** monsoon (May→Nov) anomalies of shallow wells are captured and improve with averaging: r 0.33 per well, 0.61 for the tehsil-year mean (60 tehsil-years). Dry-season (Nov→May) anomalies and deep-store anomalies are not captured at any level (r near 0), by the balance or by learned corrections.
   - **Inflation covariates** (drainage position, terrain, aquifer sub-type, cropping, district crop mix, well density) in a ridge interaction model and gradient boosting: no out-of-sample gain over the balance anomaly with one scale (skill against "zero anomaly" −0.40 to +0.04 leaving tehsils out; +0.03 in the temporal test). The largest terms are plausible (granite–gneiss amplifies the monsoon response; rice and pulse districts the dry-season response) but not robust with 17 tehsils. Not adopted; to revisit with more pilots.
   - **Consequence for the use-cases:** U2 (rabi planning from kharif rain) can rest on the modelled post-monsoon shallow storage, reported at tehsil or MWS-cluster level rather than per well. U3 (dry-season and multi-year drawdown) needs a better year-varying pumping signal and a model of the deep store; neither the CGWB-scaled withdrawals nor the covariates explain dry-season anomalies yet.

12. **Extraction from the MI Census itself, and U1 check** (`scripts/51_mi6_pumping_volume.py`; 2026-12-19).
   - MI volume = efficiency (0.35) × HP × hours × 273.6 / (lift + 5 m), lift from the MI village schedule levels capped at the median well depth. Per tehsil it ranges from 1 mm/yr (Godda) to 1,909 mm/yr (Baramati). Maharashtra (Baramati 1,909, Daund 822) and Visnagar (509) are implausibly high against CGWB (120, 84, 124) and against ET (34, 91, 82): the Maharashtra schedules already failed the area QA, and in Visnagar the schedule levels are far shallower than the deep tube-well lifts. Pehowa is low (55 against CGWB 342).
   - **None of the extraction estimates ranks tehsils like the wells' dry-season fall × Sy** (Spearman −0.29 MI dry season, −0.48 CGWB, −0.37 ET; 16 tehsils). The largest falls (Gaurihar 630 mm, Godda 276, Ballia 258, Bankura 212 mm) are in low-pumping places with shallow water tables, so the November→May fall there is mostly natural drainage (baseflow, evaporation from the water table), not pumping. Dry-season falls identify pumping only once natural discharge is modelled as a function of depth to water; the joint model has to carry that term explicitly.
   - **U1 (water-table depth per MWS), in sample, starting from observed 2017 levels:** shallow store RMSE 7.9 m (November) and 7.0 m (May), r 0.72 and 0.67; 53% in the right depth class (<5, 5–10, 10–20, 20–40, >40 m) and 91% within one class; the median error drifts to −2.7 m by 2024. Deep store RMSE about 24 m. Without a nearby well to set the starting level, depth is not yet supported.
   - **LULC (IndiaSAT v3/v4 papers):** cropping intensity is unsupervised NDVI clustering, validated only in Raichur on single-kharif vs double fields (double precision 0.81, recall 0.79; no single non-kharif or triple/perennial labels; 9% of clusters discarded as ambiguous). v4 improves farm/scrub separation (farm recall 72–82% on public sets) and adds plantations (no per-class accuracy given). So the single non-kharif, triple/perennial and orchard classes carry unknown bias. `scripts/08c_fetch_district_lulc.py` fetches per-MWS class areas for whole pilot districts, to compare with DES crop areas by season (kharif, rabi, whole-year crops).
   - **Ten tehsils added** to `config/pilot_tehsils.csv` (batch2) to fill gaps in aquifer type, rainfall and cropping, each at the densest cluster of active wells in its district: Patan (Durg), Peesangan (Ajmer), Tonk, Yavatmal, Aland (Kalaburagi), Medikonduru (Guntur), Chittur (Palakkad), Jalandhar-1, Haidargarh (Barabanki), Bihar Sharif (Nalanda). Jammu was dropped: its point lies outside the CoRE (SOI) boundary.

13. **Joint model, first run** (`scripts/52_joint_model.py`; outputs `joint_*`; 17 tehsils, 2026-12-19). Withdrawal = l_cgwb × CGWB-based (per aquifer class) + l_et × ET-based (per class) + l_mi × MI volume (per state), weights bounded 0–3 with priors 1.0 / 0.2 / 0.2, fitted with the balance to the wells.
   - **Fitted weights:** hard rock: CGWB 0.0, ET 0.75; alluvium: CGWB 0.82, ET 1.51. MI per state: Haryana 0.82, Madhya Pradesh 0.38, Gujarat 0.28, Rajasthan 0.18, Jharkhand 0.16, West Bengal 0.04; Maharashtra, Karnataka, Odisha and Uttar Pradesh 0. The wells prefer the ET-based pattern of pumping to the CGWB block spread in hard rock, and reject the MI volumes of the states whose village data failed earlier checks (Maharashtra, Uttar Pradesh). The weights trade off against the recharge factor, which still reaches its 5× bound in 4 regions, so they are indicative, not settled.
   - **Accuracy against version 3:** temporal test, shallow-store wells: RMSE 4.10 m (v3 4.26), r 0.74 (0.71); the hybrid (model anomaly + well's own mean) 3.95 m against 3.70 m for the well's own mean. Leave-one-tehsil-out, shallow-store wells: RMSE 4.79 m (v3 4.51), r 0.68 (0.69): no gain on unseen tehsils. Monsoon anomalies averaged per tehsil-year: r 0.57 out of sample (65 tehsil-years, shallow wells). Dry-season and deep-store anomalies: still no skill.
   - **The recharge factor stays high (1.4–5× CGWB block rainfall recharge).** Observation wells swing more than a MWS-average store with these specific yields would. Wells sit where water converges (valleys, near tanks and drains), so a well is not a sample of the MWS average. A model of how a well relates to its MWS (position, distance to drainage, nearby pumping) is needed before well amplitudes can calibrate MWS storage; until then MWS storage change is reported with that caveat.

14. **Inputs rebuilt for 27 tehsils** (3,307 MWS; 2026-12-20).
   - New script `09f_regions_pilots.py` makes the parameter regions (aquifer sub-type from CoRE `aquifer_vector`, rainfall band from the mean water-year rain of the fortnightly table); on the 2,255 MWS of the earlier file it agrees on sub-type for 98.8% and on band for 85.8% (the band now uses complete water years only). 123 MWS have no aquifer share and take the state default.
   - Well levels: the earlier table and the levels of the 993 stations in `wells_mws_pilots.csv` (09e, all-India well list) are combined (1,810 stations, 28,256 readings); every pilot well has levels.
   - `43`: Kalaburagi and Bara Banki are named Gulbarga and Barabanki in the MI Census (aliases added; Aland matched 137 of 161 villages). **Jalandhar-1: none of its CoRE villages carries a census code (vill_id 0), so no village–MWS overlap and no MI match.** Script 45 now falls back to census-district shares for such a tehsil, and 48 to the median kharif share of tehsils on the same aquifer type. Chittur (Kerala) matched only 13 of 88 villages (49% of MWS area): Kerala census villages are large revenue villages.
   - Blue water (45) vs CGWB irrigation extraction across 27 tehsils: Spearman 0.68, median ratio 0.41. Medikonduru is the outlier (ET-based 54 mm, CGWB 4 mm): Guntur's canal command, where the MI shares give groundwater too large a share of blue water.

15. **LULC classes vs DES and census, by district** (`scripts/54_lulc_vs_des.py`; outputs `lulc_vs_des_*`, `lulc_vs_census_area.csv`; 25 districts, 2017–2022).
   - Summed MWS area is 1.14× the census area of the district (median), because boundary MWS are counted whole; ratios below are divided by it.
   - **Net cropped area (2017) matches the census net sown area** (median 1.02 area-adjusted), except Bankura 2.98, Pune 2.16, Godda 1.99, Balangir 1.90 (over) and Palakkad 0.54 (under).
   - **Kharif** cropped area is 1.30× DES kharif area (median; DES omits most vegetables, fruit and fodder, so 1.1–1.3 is expected). Far above in Pune 3.8, Kolar 3.4, Balangir 3.2, Nalanda 2.5, Chitrakoot 2.3: likely scrub or fallow mapped as crop. Year-to-year correlation with DES: median 0.52; LULC kharif varies less from year to year (CV 0.04) than DES (0.07).
   - **Rabi** (single non-kharif + double + triple) is 1.46× DES rabi (median), correlation 0.39: good in Rajasthan, Chhatarpur, Yavatmal, Chitradurga, Kurukshetra (0.68–0.96); negative in Bankura, Godda, Kalaburagi, Guntur. Very high in Balangir (32×), Kolar (25×), Bankura (5.8×): the double-crop class there is mostly not a rabi crop in DES. Palakkad (392×) is partly a mapping problem on our side: Kerala's DES "Winter" rice is the second rice crop, and the script counts it as kharif.
   - **Triple and plantation do not match DES.** Triple is 11× DES summer area (median) with no year correlation; triple + plantation vs DES whole-year crops: 3.2× median, ranging 0.5–870×. So triple is not "a third crop": it is mostly perennial green cover (orchards, sugarcane, irrigated vegetables, tree rows). For blue water this supports counting triple pixels as irrigated all year only where sugarcane or orchards are known, and treating the rest as uncertain.
   - Consequences: U2 (rabi area response to kharif rain) can use LULC rabi area only in districts where it tracks DES; elsewhere DES district rabi area is the better target. For the ET-based withdrawals, the zaid share from triple pixels is the least reliable part.

16. **Joint model with a per-well amplification** (`scripts/53_joint_wells.py`; outputs `jointw_*`; 27 tehsils, 1,000+ wells; quick run, 2026-12-20). Observed change at a well = A_w × model change of its MWS store; log A_w = class coefficients × (dug well, log depth, position in the MWS, log number of MWS upstream) + the well's own shrunk deviation. Fitted by alternating with the balance; wells of a left-out tehsil get the covariate part only.
   - **Leave-one-tehsil-out, shallow-store wells: RMSE 4.44 m with A, 5.18 m without (MWS change alone), r 0.62.** Temporal test, shallow wells: 4.03 m (well climatology 3.41 m). Monsoon anomalies averaged per tehsil-year, out of sample: r 0.43 (112 tehsil-years). Dry-season and deep-store anomalies: still no skill.
   - Covariates: in alluvium, dug wells swing more (+0.30 in log A per SD); in both classes, wells in MWS with more MWS upstream swing less (−0.16 to −0.17); depth and position in the MWS matter little.
   - **The recharge factor still reaches its bound (≈5×) in 5 regions, and the median A came out at 0.75, not above 1.** From wells alone the overall size of the swing cannot be split between MWS recharge (a / Sy) and the well's amplification: only their product is seen. The relative effects (dug vs bore, upstream position) are identified; the absolute level needs an anchor: either keep MWS recharge near the CGWB estimate and let A take up the excess, or require wells to represent their MWS on average (mean log A = 0). The two give different MWS storage changes, so this is a modelling decision.
   - Withdrawal weights moved with the new tehsils: ET in alluvium at its upper bound (3.0) and CGWB 1.39; hard rock CGWB 0, ET 1.16. The MI weight is 0 for Andhra Pradesh, Karnataka, Maharashtra, Odisha, Uttar Pradesh and West Bengal. The weights trade off against the recharge factor, so they are not yet interpretable on their own.
   - Point elevation and distance to drainage at each well would be the natural covariates; the CoRE API does not serve them at points.

17. **Anchor chosen: MWS recharge held at the CGWB block estimate** (factor a = 1, `ANCHOR=recharge` in 53; decided 2026-12-20), with two readings of the triple-cropped class (full runs; outputs `jointw_A_*`, `jointw_B_*`):
   - A: triple = kharif + rabi + zaid crops (as before); B: triple = kharif + zaid only (`TRIPLE_RABI=0` in 45, then 48). B lowers ET-based groundwater use by 1-15% per tehsil (Visnagar 82 → 70 mm, Daund 91 → 76 mm); Spearman with CGWB irrigation extraction 0.68 (A) vs 0.70 (B).
   - **The two are indistinguishable against the wells.** Temporal test, shallow wells: RMSE 4.23 m (A) and 4.22 m (B). Leave-one-tehsil-out, per tehsil: B is lower by 0.0-0.45 m in 19 of 26 tehsils, higher by at most 0.06 m in 6, and fails in one fold (Karera 15.3 m against 7.1 m, an optimiser failure in that fold, not a property of B); pooled shallow RMSE 4.91 m (A), 6.53 m (B, inflated by Karera).
   - With a = 1 the well factor A_w carries the extra swing: alluvial dug wells median 1.7, tube wells 0.6; hard-rock dug wells 0.8, bore wells 0.4. Dug wells swing more than bore and tube wells (+0.3 to +0.4 in log A per SD), wells with more MWS upstream swing less (−0.23 to −0.29).
   - Cost of the anchor: shallow-well errors are higher than in the unanchored quick run (temporal 4.23 vs 4.03 m; leave-one-tehsil-out 4.91 vs 4.44 m), and the natural discharge terms (k, d0) move to take up what a did. The well's own mean (climatology, 3.41 m) is still better than any model version for seasonal change at a known well.
   - (see item 18 for the next version)
   - Withdrawal weights under the anchor: ET 3.0 (upper bound) in alluvium, 1.5 in hard rock; CGWB 0.7 in alluvium, 0 in hard rock; MI per state 0 for AP, Bihar (A), Karnataka, Maharashtra, Odisha, UP, WB, and at the upper bound 3.0 for Chhattisgarh (and Kerala in A), each a single tehsil. With one tehsil per state these MI weights are not reliable.

## 6. From here to the use-cases: the strategy

The cross-checks settle what each source can be trusted for. The steps that remain:

| Step | What | Uses | Status |
|---|---|---|---|
| S1 | Seasons per MWS from the fortnightly rain (monsoon-onset rule) | CoRE fortnightly P | ready to run on the pilots |
| S2 | Green ET from a soil bucket (AWC × rooting depth); blue ET = MOD16 AET − green ET | CoRE soil, DES crops, CoRE MOD16 | needs MOD16; interim: CGWB block irrigation extraction spread over MWS by rabi cropped area |
| S3 | Withdrawal by source and store: MI scheme IPU shares by village → MWS (`mi6_mws_pilots.csv`); canal share from the schedules in usable states, elsewhere from §6a; deep vs shallow by pump hours × HP | MI Census scheme files, village match, district LUS | inputs ready for the pilots except district LUS |
| S4 | Two-store balance per MWS and season; calibrate Sy and leakage against dug-well (shallow) and piezometer (deep) level changes, and against CGWB block extraction | wells, CGWB, GEC-2015 | next |
| S5 | Capacity = Sy × saturated thickness down to the depth of the deepest working wells (MI well-depth quartiles) | MI scheme files, `aquifer_vector` | next |
| S6 | What-if: couple f1–f3 (from the AAAI framework) with f4; rabi crop choice (U2), 1-in-5 and 1-in-10 dry years once and twice (U3), village statement (U1) | all above, SEFT archetypes for responses | after S4 |
| S7 | Scale from 17 pilots to all MWS: rules that need only national layers, with confidence tiers A/B/C ([METHODOLOGY §5.6](METHODOLOGY.md)) | | after S6 |

## 6a. Alternatives to the MI Census village schedules in the 18 doubtful states

What the schedules were to supply, per village: irrigated area from all sources, and from it the canal (non-minor-irrigation) area. Options, best first:

1. **District Land Use Statistics, source-wise (DES).** The Department of Agriculture compiles district-level data every year on land use, irrigated area by source (canals, tanks, tube wells, other wells, other sources; net and gross) and by crop. That gives canal, tank and well irrigated area per district for any year, including 2017-18 and the years the model runs on.
   - Use: district canal area to bound the MWS canal share; district totals to check the scheme-file well IPU.
   - Needs: download the district tables (state statistical handbooks or the DES portal); we have only the state totals now.
2. **Satellite irrigated area from CoRE layers.** Rabi and summer cropped area (CoRE cropping intensity) and blue-water ET (CoRE MOD16, now on your NFS mount) identify irrigated land per MWS directly, without any census area. Canal command polygons (CoRE canal layer) then separate canal from well irrigation. This is the method's main route anyway (METHODOLOGY §5.2); the schedules were a check on it.
3. **MI Census scheme files alone for the split.** Keep the scheme files' shares of dug well, tube wells and surface schemes per village, apply them to the satellite irrigated area from option 2 minus the canal area from option 1. This avoids the schedules' area figures entirely.
4. **Rescale the schedules to the district totals of option 1**, in states where only the scale is off (e.g. Karnataka 1.9×, Bihar 1.6×). Not in Maharashtra, where 55% of villages repeat one number in three fields, so the pattern itself is unreliable.
5. Other inventories (Agricultural Census input survey, earlier MI Census rounds) give similar source splits at district or tehsil level. They are to be checked if options 1–3 leave gaps.

Proposed: options 2 + 3 everywhere, option 1 as the district check, and the schedules only in the 13 usable states.

## 7. Changes needed in supporting tools

**Where inputs come from (decided 2026-12-19):** CoRE Stack APIs are the default source of every input, because the API serves the right version of each layer, whereas base-layer file names on the act4d mount can mislead (the `hydrology_v3` case, §5 item 7). Base layers are read directly only where the API lacks what is needed; so far only the SOGE block polygons (`scripts/09d`), whose block names and areas the API does not keep. SEFT is not used as a source of inputs (it lacks 4 pilot districts and most of Mandalgarh, see [core_stack_issues](core_stack_issues.md)); its archetypes and stresses are consumers of the model's outputs. How to fetch inputs for the pan-India run (API per tehsil vs base layers) is to be decided then.

**SEFT** (detail in [seft_census_comparison](seft_census_comparison.md)):
- Take the groundwater share of minor irrigation from the MI Census scheme files, not from the stage-of-extraction ramp `gw_plaus`.
- Exclude reservoirs and rivers from `tank_irrigable`.
- Scale total groundwater area by well density.
- Set `canal_w` from the MI village schedules only in the 13 usable states.
- Use the village → MWS crosswalk (`43`) so that census values reach MWS directly.

**CoRE Stack** (for the CoRE team):
- Release the all-India MOD16 AET/PET raster.
- Fix the `_in_bcm` label on `soge_vector` (the values are ham).
- Add block, district and state names to `soge_vector`.
- `deltaG` should not be presented as groundwater change while its ET lacks irrigation.
- Many village polygons have `vill_id` 0 and so cannot be joined to MWS: 0–313 per pilot tehsil, worst in Ballia (313 of 906) and Balangir (230 of 761).

## 8. Outputs to be computed (per MWS, all India once scaled)

Time step: season (kharif from monsoon onset, rabi, summer), built from fortnights, 2017-18 onwards. Every quantity carries a range, and every MWS a confidence tier (A/B/C).

**A. Water balance per MWS and season (mm and ham)**
1. Precipitation; runoff generated; runoff received from upstream MWS and passed downstream (routed on the connectivity graph).
2. AET (calibrated, below) and PET; green ET; blue ET (irrigation consumption), each by land-use class (single kharif, single non-kharif, double, triple, trees, other).
3. Irrigation withdrawal by source: shallow groundwater (dug wells), deep groundwater (tube and bore wells), tanks, canals, river lift; return flow.
4. Recharge by source: rainfall, tank seepage, canal seepage, irrigation return flow.
5. Natural discharge to streams; lateral groundwater inflow and outflow across MWS boundaries; leakage from the shallow to the deep store.
6. Storage change and depth to water of the shallow store (S1) and the deep store (S2).
7. Tank and pond storage, use, evaporation and seepage.

**B. Aquifer parameter maps (calibrated against wells, with priors from GEC-2015 and aquifer type)**
1. Specific yield of the shallow and the deep store.
2. Transmissivity (hydraulic conductivity × saturated thickness), for lateral flow.
3. Shallow-to-deep leakage coefficient.
4. Natural-discharge (baseflow) coefficient.
5. Rainfall infiltration (recharge) factor.
6. Depth of the weathered zone or upper aquifer, and depth of the deepest working wells (MI Census 2017-18 well-depth quartiles).
7. ET correction and irrigation efficiency factor, per agro-ecological zone.

**C. Groundwater state and capacity indicators**
1. MWS stage of extraction (withdrawal / recharge), by season and year: an MWS-scale counterpart to the CGWB block figure.
2. Aquifer capacity: water still available above the depth of the deepest working wells, per store.
3. Rabi carrying capacity: rabi irrigated area, by crop mix, that the storage left in October can support without a net fall over the year, as a function of kharif rainfall (U2).
4. Drought availability: storage and deliverable irrigation after a 1-in-5 and a 1-in-10 dry year, once and twice in a row (U3); years to depletion at current use.
5. Village statements: the above aggregated from MWS to villages by area overlap (U1).

**D. Imputed water levels:** shallow and deep depth to water per MWS by season, 2017-18 onwards, from the calibrated model plus a learned correction on MWS covariates (MI Census 2017-18 well densities, pump hours × HP, depths; aquifer; elevation, slope, catchment area, distance to drainage; ET; cropping).

**E. Input layers that are themselves new maps**
1. Irrigation source mix per MWS from the MI Census 2017-18 scheme files: counts, IPU, pump hours × HP and depth quartiles by scheme type.
2. Canal-irrigated area per MWS (village schedules where usable; otherwise district LUS + land use + canal commands).
3. Irrigated area by season and year from LULC v4.
4. Calibrated monthly AET per MWS and land-use class.

**F. Validation:** RMSE, bias and KGE per well; NSE of seasonal level change; block totals against CGWB; each under spatial holdout (whole tehsils, AEZs or 50 km blocks left out) and temporal holdout (train to 2022, test 2023-25, dry years held out); against baselines (station climatology, kriging / nearest well, CoRE `change_in_well_depth`).

**G. Supporting tools:** revised SEFT rules and parameter tables; notes for the CoRE team.

**Notes on inputs, from the CoRE team (19 Dec 2026)**
- AET from the 30 m rasters is *not calibrated*. Calibration (CoRE note "Pixel level calibration of downscaled ET"): ET_cal = ET + x·(β0 + a1 sin θ + b1 cos θ), θ = 2π·m/12 with m the calendar month. x = cropping intensity for crop pixels, 1 for tree pixels. Coefficients differ by crop and by forest type. Because the correction is additive and the same for every pixel of a class in a month, it can be applied to the class means of `act4d_et_pilots.csv.gz` afterwards. It is skipped for the pilot tests. Note that raster band 1 is July (m = 7).
- LULC v4 adds class 13, orchards and plantations, treated as trees for ET.
- CGWB block assessments differ in format between years, and not every year reports every variable; each year is checked before use.

## 9. Document map

| Document | Read it for |
|---|---|
| [README](../README.md) | Folder layout and the order to run the scripts |
| [METHODOLOGY](METHODOLOGY.md) | The model in detail: seasons, green/blue ET, two-store balance, capacity, calibration, confidence tiers, parameters |
| [DATA_DICTIONARY](DATA_DICTIONARY.md) | Every dataset and column, with units and source |
| [QA_report](QA_report.md) | Every check run on each dataset, and what failed |
| [PILOTS](PILOTS.md) | Which 17 tehsils are modelled first, and why |
| [seft_census_comparison](seft_census_comparison.md) | SEFT irrigation-source estimates against the MI Census 2017-18; suggested SEFT changes |
| [data/raw/mi6/README](../data/raw/mi6/README.md) | Where the MI Census 2017-18 files came from |
| [NOVELTY](NOVELTY.md) | How the approach differs from SWAT, MODFLOW and GRACE-based mapping of the Ganga basin |
| [core_stack_issues](core_stack_issues.md) | Data problems found in CoRE Stack APIs/layers and SEFT, with what was checked; items for the CoRE team marked [CoRE] |

18. **Well QA, recharge from other sources, triple share from DES** (2026-12-20; `49` load and simulate, `45` `TRIPLE_RABI=district`; full anchored runs, outputs `jointw_*` = blend, `gw-var/A` = triple in rabi).
   - **Well QA (in 49 `load`).** 102 stations were listed under two or three sources (India-WRIS, CGWB dug wells, ABY with a `W` prefix) and counted as separate wells with slightly different readings. They are now merged through `same_as` (median reading per season): 1,045 → 865 physical wells, 8,371 → 7,114 seasonal changes. 228 of 10,925 readings deeper than the well (+2 m) dropped as dry-well readings; 4 isolated spikes dropped. The large swings of the Rajasthan India-WRIS wells (15-25 m between May and November in Mandalgarh, Asnawar, Karera) are consistent from year to year and are kept: they are real, not errors.
   - **Recharge from other sources** (CGWB "other sources": canals, tanks, conservation structures, irrigation return), minus 0.25 × CGWB irrigation extraction to avoid counting groundwater return flow twice; monsoon part in kharif, the rest in rabi and zaid by days. Median over pilot MWS: 4 / 3.5 / 2.7 mm in K / R / Z, against 65 mm/yr rain recharge; large in canal commands (Baramati 150 mm/yr, Chittur 108, Pehowa 117 before the deduction).
   - **Triple-cropped share in rabi from DES:** f = DES perennial-crop area (Whole Year season + sugarcane) / LULC triple area, capped at 1: 1.0 in Ajmer, Baghpat, Chitradurga, Jhalawar, Kalaburagi, Palakkad; 0.5-0.8 in Pune, Yavatmal, Durg, Kurukshetra; ≤0.03 in Amaravati, Bankura, Balangir, Godda, Guntur, Kolar, Nalanda, Chitrakoot.
   - **Results.** Temporal test, shallow wells: model 4.09 m (was 4.23), the well's own mean 3.22 m (was 3.41: cleaner data), hybrid 3.36 m. Leave-one-tehsil-out: median tehsil RMSE 3.13 m (was 3.27); pooled 6.20 m, but 4.50 m without Karera. **Karera now fails when left out (13.1 m, was 7.1 m)**: its region (granite_gneiss, rain < 750 mm) is fitted with discharge almost off (k 0.03, d0 23 m), which does not fit Karera's wells; a fold-stability problem to fix (e.g. pooling regions more tightly). Tehsil-year anomalies out of sample, shallow wells: monsoon r 0.39 (was 0.37), **dry season r 0.32 (was 0.16)**.
   - Triple share A (all in rabi) vs DES blend: again indistinguishable against the wells (per-tehsil differences ≤0.3 m); the blend is kept as default on crop evidence.
   - **GloFAS v4 parameter maps at the pilots carry little information:** GwLoss and GwPercValue sit at their upper bounds (1 and 2 mm/day) almost everywhere, and LZTC / LZthreshold / UZTC take one identical set of values (490 d, 28.8 mm, 17.2 d) across Rajasthan, MP, UP, Bihar and Jharkhand: one regionalised donor catchment. Only Peninsular tehsils differ (UZTC 0.01-3 d in Baramati, Daund, Challakere, Mulbagal, Balangir). Use limited to UZTC / LZTC as weak covariates, if at all.

19. **Karera fix: region level in the well factor, plus regolith thickness** (`53`: `AMP_REGION=1`, `AMP_EXTRA=thickness`, both now default; `09g_well_point_covariates.py` samples Pelletier et al. 2016 thickness, 3 × 3 cells ≈ 3 km, at each well; 2026-12-20).
   - Diagnosis: with recharge held at CGWB's value, Karera's MWS can rise only about 2 m (29 mm/yr recharge, Sy 0.015) while its wells swing 6.9 m on average; Mandalgarh (40 mm, 8.9 m) and Peesangan (5.4 m) are similar. In the fit each well's own factor absorbs this, but a left-out tehsil got only the covariate part (about 0.8×). Karera is also 542 of the 1,179 changes of its region, so pooling the physical parameters more tightly would not have helped.
   - Change: log A gets a region intercept, shrunk towards the class intercept (ridge 2), so a left-out tehsil inherits the typical amplitude of its region; and log thickness of soil + sediment is a covariate (alluvium: −0.65 per SD, thicker sediment swings less; hard rock −0.20).
   - **Result (shallow wells, leave-one-tehsil-out): pooled RMSE 6.20 → 4.73 m; Karera 13.0 → 6.3 m; Asnawar 5.9 → 4.7 m; monsoon tehsil-year anomaly r 0.39 → 0.51; dry season 0.32 → 0.33.** Temporal test 4.09 → 3.99 m (well climatology 3.22 m). Region level alone gives nearly the same (pooled 4.71 m); thickness adds a little (median tehsil 3.29 → 3.07 m) and is kept because it gives the amplitude a physical basis.
   - Worse: Yavatmal 3.1 → 5.0 m and Chittur 5.4 → 6.8 m, whose regions are dominated by other tehsils with different swings (basalt 750-1000 mm: Warud, Baramati, Daund; Chittur's sedimentary/laterite). More tehsils per region, or a covariate that separates them, is the remedy.
   - Paddy rasters (Zhao et al. 2026, clipped to India, 2015 and 2024) and the full Pelletier layers are in `data/raw/external`; GloFAS parameters not used (item 18).

20. **40 tehsils, paddy, landscape covariates** (2026-12-20; batch3 tehsils in `config/pilot_tehsils.csv`; `09h` paddy share per MWS from Zhao et al. 2026; `09i` CoRE drainage density, terrain, stream order, canal, forest; `rebuild_pilots.sh` rebuilds all inputs; 4,248 MWS, 1,084 wells after merging twins, 8,970 seasonal changes).
   - **Paddy in the ET-based withdrawals (45):** kharif paddy requirement IR = max(ET_kharif + 300 − 0.7 P_kharif, 0) on the paddy share (median 216 mm on paddy, 48 mm over MWS with > 10% paddy). Rank agreement with CGWB irrigation extraction: 0.69 → 0.78 on the 27 earlier tehsils, 0.79 on all 40. Pehowa 38 → 143 mm/yr (CGWB 343), Jalandhar-1 85 → 305 (604); Ballia 201 and Bihar Sharif 189 now above CGWB (140, 113): part of their paddy is canal-fed or needs less. The paddy map shows almost no rice in Chittur and Tirur (Kerala): no correction there.
   - **More tehsils per region fixed Yavatmal and Chittur** (leave-one-tehsil-out, shallow wells): Yavatmal 5.0 → 2.95 m, Chittur 6.8 → 4.9 m. Pooled RMSE 4.54 m (27 tehsils: 4.73); the median tehsil rose (3.07 → 3.59 m) because several new tehsils are hard: Mohol 7.2, Sanwer 7.2, Ghatiya 5.4, Bargaon 5.1 m. Monsoon tehsil-year anomaly r 0.48, dry season 0.31. Temporal test 4.08 m (well climatology 3.30 m).
   - **Landscape covariates in the well factor (V2): worse** (pooled 4.79 m; Yavatmal 3.8, Bargaon 6.4, Bankura 3.2 m) — with 40 tehsils they fit noise. Not used.
   - **Drainage density in the discharge rate k (V3):** pooled 4.56 m (same), but **dry-season tehsil-year anomaly r 0.31 → 0.38**, the season it acts on; Mohol 7.2 → 5.8 m, but Daund 2.4 → 4.7 and Baramati 3.7 → 4.7 m. Effect +0.31 per SD in alluvium (denser drainage, faster drainage), −0.11 in hard rock. Kept as an option (`K_COV=drainage`), not the default.
   - Withdrawal weights moved with the paddy correction: in alluvium the wells now give the ET-based source weight 0 and CGWB 1.8 (before: ET 3.0, CGWB 0.7); hard rock ET 1.0, CGWB 0. The paddy-augmented ET pattern and CGWB are close in alluvium, and the wells prefer the CGWB spread; the weights remain poorly identified.

21. **Review of methods and first ML models** (`scripts/55_ml_compare.py`, `docs/STRATEGY_REVIEW.md`; outputs `ml_compare_loo.csv`, `ml_compare_temporal.csv`, `ml_tehsil_errors.csv`). Gradient boosting on the same drivers beats the process model when a tehsil is left out (shallow RMSE 4.54 → 3.48 m; with the well's starting depth 3.04 m; hybrid with the process outputs 3.03 m, dry-season r 0.44), and with the starting depth is the first model to beat the well's own climatology in the temporal test (2.78-2.81 m against 3.30 m). It is worse in tehsils with few wells unlike the rest (Visnagar, Baramati, Pehowa, Sanwer), where the process model generalises better. Strategy in STRATEGY_REVIEW.md.

22. **Swing, starting depth and deep wells** (2026-12-20; experiments on the 55 observation table; assessment in STRATEGY_REVIEW.md).
   - Pumping-linked factor on the predicted swing (CGWB, ET, MI, CGWB irrigation; ridge, season-specific): LOO 4.81-4.99 m against 4.54 m for V1, no gain. An added seasonal swing set by setting and pumping, plus the process change: 3.72 m, swing ratio 0.58 → 0.95; pumping terms move the median tehsil only 3.16 → 3.04 m.
   - Starting depth for unmonitored MWS (GBM on CoRE DEM elevation, relative elevation within 10 km, terrain, drainage, thickness, setting; plus inverse-distance kriging of residuals): shallow wells median error 2.0-2.1 m, RMSE 5.6 m, depth band right in 56-57%; neighbouring wells add little. As a hybrid input it adds nothing (3.49 vs 3.47 m without; 3.03 m with the observed depth).
   - Deep wells (451, LOO): hybrid 5.25 m (process model 6.80); adding the predicted shallow change 5.28 m, the observed shallow change nearby 5.20 m (anomaly r 0.16 → 0.22). Shallow and deep changes share the seasonal cycle (r 0.65) but not year-to-year variation (0.2 within season).
   - DEM tile list for a 30 m DEM over the pilots: `config/dem_tiles_pilots.txt` (77 Copernicus GLO-30 tiles).

23. **DEM covariates, deep-store trends, near-dry flag** (2026-12-20).
   - `09l_dem_point_covariates.py` (run in WSL on the 77 Copernicus GLO-30 tiles): at each well, elevation, slope, topographic position at 300 m / 1 km / 3 km, height above the lowest point within 500 m / 1 km / 3 km, and percentile within 1 km; per MWS, mean elevation, relief, slope and the distribution of height above the local low. Outputs `wells_dem_covariates.csv`, `mws_dem_covariates.csv`.
   - `56_deep_store.py`: deep-well pre-monsoon trends 2010-2024 (329 wells, 33 tehsils, 35% deepening > 0.25 m/yr); out of tehsil, a "declining" flag from MI tube-well pumping, irrigation, stage of extraction, thickness and setting has AUC 0.75 (aquifer-type rate 0.54); the trend's size is not predicted better than a median. Outputs `deep_well_trends.csv`, `deep_store_skill.csv`. Reads the 55 observation table, saved as `data/processed/ml_observations.csv.gz`.
   - Dug-well drying: no source carries "dry" codes, and missing May readings do not track drying. Near-dry (May depth ≥ 85% of well depth) in 18% of dug-well dry seasons; out of tehsil AUC 0.60 from drivers, 0.77 with the November depth (`dugwell_near_dry_loo.csv`).
   - **DEM covariates tested (leave one tehsil out): no gain anywhere.** Starting depth 5.65 → 5.73 m (band right 0.57 → 0.56; within one band 0.96); near-dry AUC 0.60 → 0.57 (with November depth 0.77 → 0.75); hybrid change 3.47 → 3.49 m (with starting depth 3.03 → 3.08 m). Within tehsils, height above the local low and topographic position correlate 0.0-0.05 with depth to water and with swing. Well coordinates are not on coarse grids. Kept for MWS-level relief only.

24. **Unattended round of variations, U1 engine, U1.1 village balance** (2026-12-20 afternoon).
   - **Shallow/deep rule** (`DEEP_RULE` in 49; never varied before): `default` (all ABY points, tube/bore/piezometer, or > 30 m: 612 deep of 1,429 wells), `aby_type` (ABY points by their own type: 131 ABY dug wells become shallow; 492 deep), `d20` (604), `d50` (468), `thick` (deep only below the Pelletier soil + sediment thickness + 5 m; 379). Full 53 runs leaving tehsils out in `gw-var/DR_*`, scored on common well groups (`59_compare_variants.py`, `variant_comparison*.csv`). **Process model** (RMSE / median tehsil RMSE, m): all wells default 5.39 / 4.15, `aby_type` 5.29 / 3.69, `d50` 5.21 / 3.68; ABY dug wells 5.51 / 5.36 → 4.56 / 4.06 (`aby_type`) and 4.45 / 3.98 (`d50`); bore, tube and piezometer wells slightly worse by median tehsil (4.42 → 4.63-4.68). **Hybrid** (monotone): unchanged by the rule (all wells 4.04-4.06; median tehsil 2.97-3.04), because it already takes well type and depth as inputs. So the rule matters for the MWS storage terms that U1.1 and U3 use, not for U1's well-level skill: ABY dug wells belong to the shallow store. All five (pooled RMSE, all wells / ABY dug wells / dug wells / bore-tube-piezometer): default 5.39 / 5.51 / 4.93 / 6.37; `aby_type` 5.29 / 4.56 / 4.79 / 6.35; `d20` 5.59 / 4.76 / 5.20 / 6.44; `d50` 5.21 / 4.45 / 4.68 / 6.32; **`thick` 5.19 / 4.34 / 4.65 / 6.30**. Median tehsil RMSE, all wells: 4.15 / 3.69 / 3.62 / 3.68 / 3.64. **Recommended: `thick`** (a well observes the deep store only if it goes below the weathered zone; physically grounded and best or joint best pooled in every group); `d50` is a close second; `d20` hurts dug wells.
   - **U1 engine** (`58_u1_engine.py`, monotone constraints): hybrid run season by season along each well's record, tehsils left out. Shallow wells, depth at the end of each season: monitored (re-anchored) median error 1.64 m, RMSE 3.03 m, band right 0.67; **unmonitored, carrying its own state from the estimated start: median 2.07 m, RMSE 5.57 m, band right 0.58, within one band 0.97**; without state 2.54 m; estimate held fixed 3.04 m. The unmonitored error grows slowly with seasons (median 1.9 m in season 1, 2.8 m after 11-15 seasons; fixed estimate 4.5 m). Deep wells unmonitored: median 4.3 m, RMSE 20.6 m (the start estimate is poor for deep wells).
   - **Monotone constraints** in the hybrid: 3.47 → 3.45 m; adopted. **Domain-of-applicability fallback** (process model for tehsils far from the others in setting): no gain (3.51-3.55 m); distance does not predict where the hybrid loses (Spearman −0.07). Dropped.
   - **Added seasonal swing with region intercepts:** 3.72 → 3.67 m (median tehsil 3.16 → 2.95); pumping terms still add little. Fallback form only.
   - **Near-dry flag where no well:** engine May depth as a share of the well depth AUC 0.55; as the share of the MWS's MI Census dug wells near dry (lognormal from MI median and p75 depths, `mi6_dugwell_depth_mws.csv`, 2,737 MWS) against observed tehsil-year shares Spearman 0.13. **The flag needs a measured November level.** MI dug-well depths match the observation dug wells in level (median 14.9 vs 12.8 m; Spearman 0.46).
   - **Telemetric wells:** only 51 stations in the pilots (988 dry-season month steps). In granite-gneiss the dry-season fall rises with depth to 10-15 m (0.18 → 0.60 m/month) instead of slowing as natural drainage would: pumping-driven.
   - **Canal-fed paddy:** the CoRE canal flag barely covers Ballia and Bihar Sharif, so assigning paddy on canal MWS to surface water changes nothing there (Spearman with CGWB 0.80 → 0.79). **Capping irrigated paddy at the MI kharif irrigated share:** Ballia 196 → 156 mm (CGWB 140) but Pehowa 142 → 77 mm (CGWB 343); rank agreement 0.80 → 0.76. Not adopted; DES irrigated rice area by district is the data needed.
   - **Withdrawal weights fixed** (`WEIGHTS=cgwb|et` in 52): runs queued in `gw-var/WF_*` after the rule variants.
   - **U1.1 village balance** (`57_village_balance.py`): MWS terms to villages by overlap area, plus homes (Census 2011 population × 55 L/day + 20% losses) and animals (CoRE livestock × 67 / 22 / 7 L/day), norms from NITI Aayog *Water Budgeting* (2025). Groundwater terms close to 0.00003 million m³. Prototype for Konheri (Mohol): 2017-24 average rain 15.6, rain used from the soil 13.8, groundwater pumped for irrigation 1.36, homes 0.09, animals 0.05 million m³ per year. Figure `docs/figures/village_water_balance_konheri.png`. Population and livestock for the 40 tehsils: `08b_fetch_static_layers.py --data social_economic_indicator` and `--data livestock`.
   - Note: `data/processed/jointw_pilots_mws.csv.gz` in the main folder is the 27-tehsil version; the 40-tehsil V1 outputs are in `gw-var/V1/data/processed` (copied to the main folder with the next rebuild).

25. **Village balances for 39 tehsils, sugarcane well test** (2026-12-20 evening).
   - Population (`social_economic_indicator`, Census 2011) and livestock (`livestock`) fetched for all pilots with 08b. Population covers every CoRE village with a census code (none in Jalandhar-1). Livestock is matched for 14-100% of villages per tehsil. **Unmatched villages get the tehsil's animals per person** (`livestock_filled`; 0-61% of villages, Chittur 61%, Chandur 47%, Tirur 39%).
   - **Fixes in 57:** the CoRE village table repeats some villages (Bhilai Nagar 140 times in Patan) and the population/livestock tables repeat some villages (Asnawar, Chittur, Tonk), which multiplied the volumes; duplicates now dropped. **Towns** (more than 50 people per hectare of the CoRE polygon, or over 100,000 people; e.g. Bhilai Nagar, 3.7 million) are reported separately at 150 L/person/day (`domestic_urban`) and not counted as groundwater pumping. 52 units are flagged in Ballia, where village polygons are small; the density threshold needs checking there.
   - **Result** (`village_balance_all.csv.gz`, `village_balance_tehsil_summary.csv`; joint model with the thickness rule): homes and animals take 2% (Pehowa) to 57% (Tirur) of groundwater pumping, mostly 5-15%; over 20% in Bargaon, Aland, Wardha, Kanke, Yavatmal, Godda and Tirur, where irrigation pumping is small.
   - **Sugarcane map in the joint model** (`gw-var/SC_d50` against `DR_d50`): no change against wells (all wells 5.21 vs 5.23 m; bore wells median tehsil 4.63 vs 4.89). The fitted MI weights per state swing between the two runs (Jharkhand 0.04 → 2.74, Kerala 3.0 → 0), more evidence that they are not identified. The cane map is kept as the source of the triple share, on crop-accounting grounds.
   - **Withdrawal weights fixed instead of fitted** (`WEIGHTS` in 52; default well rule, against V1 with fitted weights). Shallow wells, tehsil left out: fitted 4.54 m, **fixed at CGWB volumes spread by the ET/MI pattern 4.51 m**, fixed at ET + paddy accounting 4.52 m. Temporal test: 4.08 / **3.95** / 4.11 m. Common groups, median tehsil RMSE, all wells: 4.15 / 3.99 / 3.92; dug wells 4.05 / 3.76 / 3.80; bore, tube and piezometer wells worse (4.42 / 4.94 / 4.97). **Fixing the weights costs nothing on shallow wells and removes ~20 poorly identified parameters**: adopt `WEIGHTS=cgwb` (volumes from CGWB, pattern from crop-water accounting), with the deep store handled by its own drivers (56).

26. **Combined setup, drainage cap, village balance v2** (2026-12-20 night).
   - **Combined** (`gw-var/COMB`: `DEEP_RULE=thick`, `WEIGHTS=cgwb`, cane-map withdrawals): best so far on common groups. Pooled RMSE all wells 5.16 m (V1 5.39), dug wells 4.57, median tehsil all wells 3.60 (V1 4.15), dug wells 3.45; bore/tube/piezometer median tehsil 4.93 (V1 4.42). Shallow wells (own rule's set): leave-one-tehsil-out 4.53 m, temporal 4.22 m.
   - **Drainage capped by the telemetric recession** (`DIS_CAP=1` in 49; dry-season drainage ≤ shallow-depth recession × Sy) with the CGWB weight free per class (`WEIGHTS=cgwb_free`; `gw-var/CAP`): all wells 5.26 m, median tehsil 3.72. The wells then raise alluvium pumping to 2.36× CGWB but keep hard rock at 0.84×. The cap costs about 0.1 m.
   - **The thickness rule already changes the drainage/pumping split:** for Konheri, drainage to streams falls from 1.18 (V1) to 0.23 million m³/yr and modelled pumping rises from 1.36 to 2.04. The drainage-heavy rabi picture came largely from treating ABY dug wells as deep.
   - **Village balance v2** (`57_village_balance.py`, `config/village_balance_params.csv`): demand first; rain split into runoff, recharge and soil; needs attributed to sources by editable rules (homes: piped 80% from borewells, rest hand pumps/borewells 75%, open wells 20%, ponds 5%; animals: ponds while LULC water persists, rest wells; +30% summer). Needs equal sources by construction; the groundwater account closes to a few m³. The FLDAS ET over the village exceeds rain held in the soil by 1.2 million m³/yr in Konheri: a closure gap to resolve.
