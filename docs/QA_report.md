# QA report

> **Where this fits.** This lists the checks run on each dataset and what failed. The cross-checks here decide which source is trusted for what (PROCESS_FLOW §5). The overall flow, the dataset names used here, and the other documents are in [PROCESS_FLOW.md](PROCESS_FLOW.md). "MI Census 2017-18" always means the 6th Minor Irrigation Census (Ministry of Jal Shakti, reference year 2017-18), in two parts: the *scheme files* (one row per well or surface scheme) and the *village schedules* (one row per village). The Population Census 2011 is not used as data.

Checks run by `scripts/60_qa_report.py` on the processed datasets. Flagged records are in `data/processed/qa/`.

## CGWB block tables

19,058 unit rows from 71 of 91 reports (70 state-years). Reports with no parsed units: GWRA2023_Chandigarh_1303, GWRA2023_Lakshadweep_1282, GWRA2023_Mizoram_1285, GWRA2024_Chandigarh_1528, GWRA2024_Goa_1612, GWRA2024_Kerala_1622, GWRA2024_Meghalaya_1536, GWRA2024_Mizoram_1537, GWRA2024_Puducherry_1539, GWRA2025_Arunachal_Pradesh_2097, GWRA2025_Chandigarh_2100, GWRA2025_Dadra_Nagar_Haveli_2102, GWRA2025_Goa_2104, GWRA2025_Himachal_Pradesh_2107, GWRA2025_Jharkhand_2108, GWRA2025_Lakshadweep_2112, GWRA2025_Mizoram_2117, GWRA2025_Telangana_2123, GWRA2025_Uttarakhand_2126, GWRA2025_West_Bengal_2127.

| state | year | units | with_stage | with_extraction | stage_ok | recharge_ok | uses_ok | district_known |
|---|---|---|---|---|---|---|---|---|
| Andaman Nicobar | 2023 | 9 | 9 | 9 | 1.0 | 1.0 | 1.0 | 1.0 |
| Andaman Nicobar | 2024 | 45 | 9 | 0 |  |  |  | 0.22 |
| Andaman Nicobar | 2025 | 16 | 15 | 15 | 1.0 |  | 1.0 | 1.0 |
| Andhra Pradesh | 2024 | 679 | 645 | 679 | 1.0 | 1.0 | 1.0 | 1.0 |
| Andhra Pradesh | 2025 | 679 | 640 | 679 | 1.0 | 1.0 | 1.0 | 1.0 |
| Arunachal Pradesh | 2023 | 42 | 42 | 42 | 1.0 |  | 1.0 | 1.0 |
| Arunachal Pradesh | 2024 | 38 | 38 | 38 | 1.0 | 1.0 | 1.0 | 1.0 |
| Assam | 2023 | 49 | 0 | 49 |  |  | 1.0 | 1.0 |
| Assam | 2024 | 237 | 237 | 23 | 1.0 |  | 1.0 | 1.0 |
| Assam | 2025 | 245 | 245 | 245 | 1.0 |  | 1.0 | 1.0 |
| Bihar | 2024 | 726 | 532 | 532 | 0.9943609022556391 | 1.0 | 1.0 | 0.9 |
| Bihar | 2025 | 780 | 532 | 532 | 0.9960629921259843 | 1.0 | 1.0 | 0.9 |
| Chhattisgarh | 2024 | 292 | 292 | 292 | 1.0 | 1.0 | 1.0 | 1.0 |
| Chhattisgarh | 2025 | 286 | 286 | 286 | 1.0 | 1.0 | 1.0 | 1.0 |
| Dadra Nagar Haveli Daman Diu | 2024 | 3 | 3 | 3 | 1.0 | 1.0 | 1.0 | 0.0 |
| Delhi | 2023 | 34 | 34 | 34 | 1.0 |  | 1.0 | 1.0 |
| Delhi | 2024 | 34 | 34 | 34 | 1.0 |  | 1.0 | 1.0 |
| Delhi | 2025 | 34 | 34 | 0 |  |  |  | 1.0 |
| Gujarat | 2023 | 252 | 240 | 240 | 1.0 | 1.0 | 1.0 | 1.0 |
| Gujarat | 2024 | 248 | 235 | 237 | 1.0 |  |  | 1.0 |
| Gujarat | 2025 | 252 | 240 | 252 | 1.0 | 1.0 | 1.0 | 1.0 |
| Haryana | 2024 | 122 | 121 | 121 | 0.9917355371900827 |  | 1.0 | 1.0 |
| Haryana | 2025 | 144 | 144 | 144 | 1.0 | 1.0 | 1.0 | 1.0 |
| Himachal Pradesh | 2023 | 34 | 18 | 28 | 0.2 |  | 0.0 | 0.0 |
| Jammu Kashmir | 2024 | 149 | 149 | 149 | 1.0 | 1.0 | 1.0 | 1.0 |
| Jammu Kashmir | 2025 | 149 | 149 | 149 | 1.0 | 1.0 | 1.0 | 1.0 |
| Jharkhand | 2024 | 264 | 264 | 264 | 1.0 | 1.0 | 1.0 | 1.0 |
| Karnataka | 2024 | 263 | 237 | 237 | 1.0 | 1.0 | 1.0 | 1.0 |
| Karnataka | 2025 | 240 | 237 | 237 | 1.0 | 1.0 | 1.0 | 1.0 |
| Kerala | 2023 | 173 | 162 | 162 | 1.0 | 1.0 | 0.37748344370860926 | 0.88 |
| Kerala | 2025 | 155 | 12 | 12 | 1.0 | 1.0 | 1.0 | 1.0 |
| Ladakh | 2024 | 36 | 18 | 0 |  | 1.0 |  | 0.75 |
| Ladakh | 2025 | 18 | 18 | 18 | 1.0 | 1.0 | 1.0 | 1.0 |
| Lakshadweep | 2024 | 5 | 5 | 5 | 1.0 |  |  | 0.0 |
| Madhya Pradesh | 2023 | 322 | 311 | 311 | 1.0 | 1.0 | 1.0 | 0.0 |
| Madhya Pradesh | 2024 | 322 | 313 | 313 | 1.0 | 1.0 | 1.0 | 0.0 |
| Madhya Pradesh | 2025 | 344 | 313 | 313 | 0.9931740614334471 | 1.0 | 1.0 | 0.0 |
| Maharashtra | 2024 | 1878 | 358 | 1878 | 1.0 | 1.0 | 1.0 | 1.0 |
| Maharashtra | 2025 | 1877 | 358 | 1877 | 1.0 | 1.0 | 1.0 | 1.0 |
| Manipur | 2023 | 18 | 9 | 9 | 1.0 | 1.0 | 1.0 | 0.94 |
| Manipur | 2024 | 9 | 9 | 9 | 1.0 | 1.0 | 1.0 | 1.0 |
| Manipur | 2025 | 9 | 9 | 9 | 1.0 | 1.0 | 1.0 | 1.0 |
| Meghalaya | 2023 | 39 | 39 | 39 | 1.0 |  | 1.0 | 1.0 |
| Meghalaya | 2025 | 9 | 9 | 9 | 1.0 | 1.0 | 1.0 | 1.0 |
| Nagaland | 2023 | 52 | 49 | 52 | 0.4489795918367347 | 0.8846153846153846 | 0.9615384615384616 | 1.0 |
| Nagaland | 2024 | 50 | 50 | 50 | 1.0 | 1.0 | 1.0 | 1.0 |
| Nagaland | 2025 | 51 | 51 | 51 | 1.0 | 1.0 | 1.0 | 1.0 |
| Odisha | 2023 | 331 | 9 | 29 | 1.0 | 1.0 | 1.0 | 0.06 |
| Odisha | 2024 | 331 | 9 | 51 | 1.0 | 1.0 | 1.0 | 0.06 |
| Odisha | 2025 | 10 | 10 | 10 | 1.0 |  | 1.0 | 1.0 |
| Puducherry | 2025 | 8 | 7 | 8 | 1.0 | 1.0 | 1.0 | 1.0 |
| Punjab | 2024 | 60 | 60 | 60 | 0.11666666666666667 |  |  | 1.0 |
| Rajasthan | 2023 | 303 | 300 | 303 | 1.0 | 1.0 | 1.0 | 1.0 |
| Rajasthan | 2025 | 293 | 290 | 293 | 1.0 | 1.0 | 1.0 | 1.0 |
| Sikkim | 2023 | 45 | 45 | 45 | 1.0 | 1.0 | 1.0 | 0.87 |
| Sikkim | 2024 | 41 | 40 | 41 | 1.0 | 1.0 | 1.0 | 1.0 |
| Sikkim | 2025 | 40 | 0 | 40 |  | 1.0 | 1.0 | 1.0 |
| Tamil Nadu | 2024 | 1202 | 1177 | 1202 | 1.0 | 1.0 | 1.0 | 1.0 |
| Tamil Nadu | 2025 | 1202 | 1170 | 1202 | 1.0 | 1.0 | 1.0 | 1.0 |
| Telangana | 2024 | 22 | 22 | 22 | 1.0 |  | 1.0 | 1.0 |
| Tripura | 2023 | 59 | 59 | 59 | 1.0 | 1.0 | 1.0 | 1.0 |
| Tripura | 2024 | 63 | 57 | 58 | 0.0 | 0.12280701754385964 | 1.0 | 1.0 |
| Tripura | 2025 | 23 | 0 | 23 |  | 0.08695652173913043 | 1.0 | 1.0 |
| Tripura state compilation | 2024 | 63 | 57 | 58 | 0.0 | 0.12280701754385964 | 1.0 | 1.0 |
| Uttar Pradesh | 2023 | 837 | 836 | 836 | 1.0 |  | 1.0 | 1.0 |
| Uttar Pradesh | 2024 | 837 | 836 | 836 | 1.0 |  | 1.0 | 1.0 |
| Uttar Pradesh | 2025 | 836 | 836 | 836 | 1.0 | 1.0 | 1.0 | 1.0 |
| Uttarakhand | 2023 | 50 | 36 | 36 | 1.0 | 0.72 | 1.0 | 1.0 |
| West Bengal | 2023 | 345 | 0 | 345 |  | 1.0 | 1.0 | 1.0 |
| West Bengal | 2024 | 345 | 0 | 345 |  | 1.0 | 1.0 | 1.0 |

Checks: `stage_ok` = printed stage of extraction within 1 point (or 2%) of extraction / extractable; `recharge_ok` = four recharge components add up to total recharge; `uses_ok` = irrigation + industry + domestic = total extraction. Shares are over rows where the check can be made.

Rows failing any check: 347 (`qa/cgwb_failed_checks.csv`).

Ranges:
| variable | count | min | 1% | 50% | 99% | max |
|---|---|---|---|---|---|---|
| soge_pct | 13610.0 | 0.0 | 0.6 | 58.8 | 330.9 | 4499.3 |
| total_recharge | 14609.0 | 0.0 | 0.0 | 5020.5 | 27306.9 | 148833.2 |
| extraction_total | 17405.0 | 0.0 | 0.0 | 1633.2 | 15964.2 | 79228.0 |

Negative recharge, extractable resource or extraction: 0 rows.
Same unit twice in a report (different tables disagreeing or watershed/taluka name clash): 942 rows.

**Against CoRE `soge_vector`** (values matched block by block; see `qa/cgwb_vs_core_matches.csv`):

| state | year | core_blocks | matched_share | ambiguous_share | ext_diff_mean | ext_diff_median | ext_rel_diff_mad | within_1pct |
|---|---|---|---|---|---|---|---|---|
| Jharkhand | 2024 | 7 | 1.0 | 0.0 | 0.0 | 0.0 | 0.0 | 1.0 |
| Maharashtra | 2024 | 10 | 1.0 | 0.0 | -0.015 | -0.02 | 0.0 | 1.0 |
| Rajasthan | 2023 | 6 | 1.0 | 0.0 | 0.005 | 0.005 | 0.0 | 1.0 |

CoRE year Y = CGWB assessment as on Y; CoRE `_in_bcm` fields are in ham. Blocks from a neighbouring state appear in border tehsils (Godda picks up three Bihar blocks).

## Wells

Stations: aby 5,037, cgwb_dugwell 19,006, indiawris 55,662. Campaign readings: aby 55,124, cgwb_dugwell 983,741, indiawris 2,437,899. Telemetric: 362,029 station-months from 11,572 stations.

| flag | records |
|---|---|
| spike > 5 m from station-month median | 172279 |
| telemetric dtw outside [-5.0, 250.0] m | 29765 |
| duplicate reading | 546 |
| dtw outside [-5.0, 250.0] m | 75 |

Stations with at least one campaign reading, by year:
| year | aby | cgwb_dugwell | indiawris |
|---|---|---|---|
| 2010 | 0 | 8680 | 15197 |
| 2011 | 0 | 8860 | 20703 |
| 2012 | 0 | 10530 | 23215 |
| 2013 | 0 | 13047 | 26945 |
| 2014 | 0 | 14321 | 28419 |
| 2015 | 3196 | 14935 | 29670 |
| 2016 | 3266 | 15799 | 30369 |
| 2017 | 3295 | 15886 | 30027 |
| 2018 | 3388 | 16436 | 30589 |
| 2019 | 3312 | 15493 | 30182 |
| 2020 | 3327 | 14733 | 27528 |
| 2021 | 3714 | 14682 | 25737 |
| 2022 | 4909 | 15590 | 27566 |
| 2023 | 0 | 15189 | 28911 |
| 2024 | 0 | 0 | 13499 |
| 2025 | 0 | 0 | 1642 |

CGWB dug-well readings by year and season (gaps: no pre-monsoon 2020–21, season3 2012 nearly empty, season4 2023 missing):
| year | season1 | season2 | season3 | season4 |
|---|---|---|---|---|
| 2010 | 7888 | 7378 | 7651 | 7813 |
| 2011 | 7978 | 7613 | 7844 | 8020 |
| 2012 | 7891 | 7639 | 101 | 9681 |
| 2013 | 10140 | 10897 | 10579 | 11766 |
| 2014 | 12026 | 12500 | 12395 | 11694 |
| 2015 | 12950 | 13702 | 12659 | 13404 |
| 2016 | 6267 | 11889 | 13259 | 13885 |
| 2017 | 13870 | 13122 | 13208 | 14318 |
| 2018 | 14429 | 14174 | 13239 | 9080 |
| 2019 | 13942 | 12960 | 13513 | 13471 |
| 2020 | 13396 | 0 | 6874 | 11681 |
| 2021 | 12818 | 0 | 12833 | 13023 |
| 2022 | 12873 | 12903 | 12916 | 12427 |
| 2023 | 12740 | 11963 | 5101 | 0 |

Same station, year and season in the CGWB file and India-WRIS: 978,207 pairs; difference median 0.00 m, within 0.1 m 99.6%, within 1 m 99.9%.
Pairs more than 1 m apart: `qa/wells_twin_disagreements.csv` (857).

Depth to water, m bgl: campaign median 5.5, 99th percentile 63.1; telemetric monthly median 10.0, 99th percentile 106.7.
Stations without usable coordinates or outside India's bounding box were dropped from the station table: 0 remain without coordinates.

## DES crop statistics

222,597 rows, 746 districts, years 2010-2011 to 2022-2023. Flags: 372 rows where yield ≠ production / area by more than 5% (`qa/des_flags.csv`); no negative areas or duplicate keys.
| year_start | districts | area_mha |
|---|---|---|
| 2010 | 621 | 183.0 |
| 2011 | 632 | 177.6 |
| 2012 | 637 | 181.3 |
| 2013 | 644 | 182.5 |
| 2014 | 656 | 177.2 |
| 2015 | 658 | 178.1 |
| 2016 | 683 | 183.5 |
| 2017 | 683 | 185.1 |
| 2018 | 688 | 184.0 |
| 2019 | 704 | 194.3 |
| 2020 | 703 | 195.9 |
| 2021 | 709 | 197.7 |
| 2022 | 733 | 199.8 |

District names follow DES and change with district splits; joining to CoRE districts needs a name crosswalk.

## MI Census 2017-18 scheme files (village aggregates)

127 files. Groundwater schemes: 21,931,924; by type: DGW 8,278,425, STW 5,585,106, MTW 4,318,146, DTW 3,750,247. Surface-water files exist on mowr.nic.in only for some states (AP, GJ, JH, KR, MH, MP, OD, TL, TN, UK, UP).
Check: Andhra Pradesh shallow tube wells 198,162 schemes and 269,209 ha IPU, as in the MoWR state report.

Files where under half the schemes are in use: MI6_GW_MTW_AR, MI6_GW_MTW_MZ, MI6_GW_MTW_NL, MI6_GW_STW_AR, MI6_GW_STW_MZ.
Files with blank village names: MI6_GW_STW_UP, MI6_SW_SL_UP.

## MI Census 2017-18 village schedules

644,271 schedule rows from 33 states/UTs (`mi6_village_schedule.csv.gz`); 99.9% of the village keys in the scheme files find a schedule row (`mi6_village_qa.csv`).
- Area outliers blanked: values above 100,000 ha, or above 5,000 ha and 50× the block median (mostly Madhya Pradesh, e.g. a village of 10.7 million ha in Morena).
- State totals vs Land Use Statistics 2017-18: net irrigated area within 0.67–1.5× in 13 states (AR, CG, HP, HR, JK, KL, MG, MP, OD, PJ, RJ, SK, UK). Far off in Maharashtra (3.73×), Jharkhand (3.93×), Karnataka (1.90×), Bihar (1.59×), Tamil Nadu (1.55×), Gujarat (0.47×), Assam (0.45×), West Bengal (0.34×).
- Internal consistency: villages with minor-irrigation IPU above 1.2 × gross irrigated area + 5 ha: Maharashtra 43%, Uttar Pradesh 39%, Telangana and Tamil Nadu 29%. Villages with NSA = NIA = GIA: Maharashtra 55%, Tamil Nadu 44%.
- These give `area_reliability`: 13 states usable, 18 doubtful, 2 with no reference.
- Groundwater levels (`42_mi6_gwl_vs_wells.py`, 481 districts with ≥5 India-WRIS wells): census pre-monsoon depth is a median 1.72× the wells' (Spearman ρ 0.46); post-monsoon 2.20× (ρ 0.47). Close in UP (0.90×), Telangana (0.98×), Kerala (1.08×) and Punjab (1.20×); far deeper in Karnataka (9.0×), Himachal (9.5×) and Jammu & Kashmir (5.7×). The census figure seems to report the level in the village's pumping wells (deep bores in hard rock) rather than the water table measured in observation wells.

## CoRE Stack layers

- `soge_vector`: values are in ham although fields are labelled `_in_bcm`; no block, district or state name, no area or length fields; `-9999` marks missing. In Bhilwara district: natural discharge missing for 2013, 2023 and 2025, recharge for 2023, extraction by use for 2025; 2011 natural discharge is 0.03–0.05 ham in every tehsil, which looks like a unit or field error.
- `soge_vector` year Y matches the CGWB assessment as on Y (23 of 23 sample blocks match to the rounding).
- `hydrological_seasonal` deltaG = P − Q − ET with FLDAS ET, which has no irrigation; in Mandalgarh MWS 12_53417 (178% stage of extraction) rabi deltaG is +5 to +25 mm and rabi ET 3–15 mm despite about 600 ha double/triple cropped. Not used for groundwater use.
- FLDAS: the backend uses FLDAS Central Asia daily 0.01° inside its domain (30–100°E, 21–56°N) and the global monthly Noah 0.1° product elsewhere, so south of 21°N fortnightly ET repeats in pairs (monthly values split in two).
- `soil_type.available_water_capacity_in_mm_per_m` present (150 in Mandalgarh).
- MOD16A2 AET/PET (30 m, monthly) not yet in this repository: awaiting the all-India raster.
