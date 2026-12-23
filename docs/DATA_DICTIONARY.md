# Data dictionary

> **Where this fits.** This is the reference for every table: what a row is, what each column means, units and source. The overall flow, the dataset names used here, and the other documents are in [PROCESS_FLOW.md](PROCESS_FLOW.md). "MI Census 2017-18" always means the 6th Minor Irrigation Census (Ministry of Jal Shakti, reference year 2017-18), in two parts: the *scheme files* (one row per well or surface scheme) and the *village schedules* (one row per village). The Population Census 2011 is not used as data.

Every dataset in `data/`, what one row is, and what each column means. Raw files are kept unchanged in `data/raw/`; scripts in `scripts/` write `data/processed/`. `data/MANIFEST.csv` lists every raw file with size, SHA-256 and source.

Conventions used throughout:

- **ham** = hectare-metre = 10,000 m³. 1 ham over 1 ha = 1 m = 1000 mm. CGWB tables and the CoRE `soge_vector` layer are in ham, although CoRE labels the fields `_in_bcm`.
- **dtw_m** = depth to water below ground level, metres, positive downwards. Negative = water above ground (artesian or flooded well).
- **CGWB campaign seasons**: season1 = January; season2 = pre-monsoon (March in the north-east states, April in Odisha, West Bengal and Kerala, May elsewhere); season3 = August; season4 = November (post-monsoon).
- Missing values are empty cells. CoRE's `-9999` is read as missing.

## Contents

| Dataset | Path | One row is | Script |
|---|---|---|---|
| CGWB block resources | `data/processed/cgwb_block_resources.csv` | report × assessment unit | `10_cgwb_tables_raw.py`, `11_cgwb_tables_normalise.py` |
| CGWB block resources, long | `data/processed/cgwb_block_resources_long.csv.gz` | report × unit × variable | same |
| CGWB parse log | `data/processed/qa/cgwb_parse_log.csv` | report | same |
| Well stations | `data/processed/wells_stations.csv` | source × station | `20_wells.py` |
| Campaign water levels | `data/processed/wells_levels_campaign_<source>.csv.gz` | source × station × reading | `20_wells.py` |
| Telemetric water levels | `data/processed/wells_levels_telemetric_monthly.csv.gz` | station × month | `20_wells.py` |
| DES crops | `data/processed/des_crop_apy.csv.gz` | district × year × season × crop | `30_des_crops.py` |
| Dominant crops | `data/processed/des_dominant_crops.csv` | district × season × crop | `30_des_crops.py` |
| MI census by village | `data/processed/mi6_village/MI6_*_village.csv.gz` | village × scheme type | `40_mi6_village.py`, `41_mi6_village_schedule.py` |
| MI census village schedules | `data/processed/mi6_village_schedule.csv.gz`, `mi6_village_irrigation.csv.gz`, `mi6_village_qa.csv` | village | `41_mi6_village_schedule.py` |
| Census vs wells, SEFT, CoRE | `mi6_gwl_vs_wells_*.csv`, `seft_vs_mi6_*.csv`, `mi6_core_village_xwalk.csv`, `mi6_mws_pilots.csv` | district, tehsil, village, MWS | `42`, `50`, `43` |
| CoRE SOGE sample | `data/raw/core_stack/sample/soge_vector_distinct_block_values.csv` | tehsil × distinct block value | by hand from the CoRE API |
| QA flags | `data/processed/qa/*_flags.csv*` | flagged record | each script |
| Basin MWS drainage (graph) | `data/interim/basin_<code>_mws_drainage.csv` | MWS of the basin | `81` |
| MWS outlets (raster) | `data/interim/basin_<code>_mws_outlets.csv` | MWS | `83` |
| MWS links, raster walk (adopted) | `data/interim/basin_<code>_mws_links_rw.csv` | MWS | `86` |
| MWS links, drainage lines (compared) | `data/interim/basin_<code>_mws_links_dl.csv` | MWS | `85` |
| Gauges on the graph | `data/interim/basin_<code>_gauges_mws.csv` | CWC gauge | `81` |
| Dams on the graph | `data/interim/basin_<code>_dams_mws.csv` | GDW barrier in the basin | `81` |
| Daily discharge and baseflow | `data/interim/basin_<code>_baseflow_daily.csv.gz` | gauge × day | `87` |
| Baseflow by water year | `data/interim/basin_<code>_baseflow_years.csv` | gauge × water year | `87` |
| GRRR outlets on the graph | `data/interim/basin_<code>_grrr_mws.csv` | GRRR outlet | `88` |
| GRRR against CWC | `data/interim/basin_<code>_grrr_vs_cwc.csv` | CWC gauge paired with an outlet | `88` |

## Raw sources

| Folder | Source | Notes |
|---|---|---|
| `raw/cgwb/national/` | cgwb.gov.in: national GWRA reports 2017, 2020, 2022–2025, their annexures, GEC-2015 report and guidelines, 2025 fact sheet | PDFs |
| `raw/cgwb/state_reports/{2023,2024,2025}/` | cgwb.gov.in: state GWRA reports, renamed `GWRA<year>_<State>_<id>.pdf` | 93 PDFs; block (assessment-unit) tables are in their annexures |
| `raw/mi6/scheme_csv/` | mowr.nic.in, 6th Minor Irrigation Census (2017-18), scheme files | 127 CSVs, one row per scheme; no LGD or census codes, names only |
| `raw/mi6/data_gov_in/` | data.gov.in, same census: village schedules (33 states/UTs) and surface-flow/lift files for states mowr.nic.in lacks | 77 CSVs (33 village schedules, 22 surface-flow, 22 surface-lift), saved by hand from data.gov.in on 18 Dec 2026; columns under `mi6_village_schedule.csv.gz` below |
| `raw/wells/cgwb_dugwells_GWL.geojson` | CGWB dug-well network (GEE asset export) | 19,006 stations, 1994–2023, 4 seasons a year |
| `raw/wells/aby_points_GWL.geojson` | Atal Bhujal Yojana points (GEE asset export) | 5,490 points in 7 states, pre/post-monsoon 2015–2022 |
| `raw/wells/indiawris/` | India-WRIS stations and observations (collaborator pull, Dec 2025) | 56,780 stations; time series split in 9 parts |
| `raw/des/` | data.desagri.gov.in, district-wise crop area, production and yield | 2010-11 to 2022-23 |
| `raw/core_stack/` | CoRE Stack public API | sample now; `05_fetch_core_stack.py` pulls full state rollups on your computer |
| `raw/core_stack/mws_fortnight/` | CoRE Stack `get_mws_data`, one JSON per MWS of the 17 pilot tehsils | fortnightly precipitation, runoff, FLDAS ET (mm per 14 days), July 2017 – June 2026; `07_fetch_mws_fortnight.py`; combined in `data/interim/mws_fortnight_pilots.csv.gz` |
| `raw/core_stack/villages/<State>/<District>__<Tehsil>/` | CoRE Stack `get_village_geometries` and `get_tehsil_data(data=mws_intersect_villages)` | `villages.csv` (vill_id = Population Census 2011 village code, used only as an identifier; 0 where missing), `mws_villages.csv` (village × MWS overlap areas), raw JSON; `08_fetch_core_villages.py` |
| `raw/streamflow/wris/basin_<code>/` | India-WRIS API, `River Water Discharge`, agency CWC (`77`) | one CSV per district (`<state>__<district>.csv`, rows: station, datatype `QOB`/`QCO`/`HQ0`, value in m3/sec, time) and `stations.csv`; districts with no data are not saved. Krishna: 59 gauges, 2015-2024 |
| `raw/streamflow/grrr/` | Google flood forecasting reanalysis (gs://flood-forecasting/hydrologic_predictions/distributed_model_2026_11/, CC-BY-4.0; `78`) | `outlets_box.csv` (gauge_id, lat, lon: HydroBASINS level-12 outlets in India's box) and `reanalysis_2015_2026_partNNN.parquet` (time, gauge_id, streamflow m3/s) |
| `raw/streamflow/chuphal_mishra/` | Chuphal & Mishra 2023, Zenodo 15637826 (`75`) | `Data_daily.zip`, `Data_monthly.zip`, to 2021 |
| `raw/external/gdw/GDW_v1_0_shp.zip` | Global Dam Watch v1.0 (Lehner et al. 2024, figshare 25988293, CC BY 4.0) | barriers table `GDW_barriers_v1_0.txt`: `GDW_ID`, `DAM_NAME`, `RIVER`, `YEAR_DAM`, `CAP_MCM`, `CATCH_SKM`, `LAT_RIV`, `LONG_RIV` (dam coordinates are blank in v1.0) |
| `config/cwc_stations.csv` | HydroSwift `cwc_meta.csv` (MIT) | every CWC station with code, name, river, basin, district as India-WRIS spells it |
| mount `/mnt/act4d/core_stack_data` | CoRE Stack base layers (read only) | MWS polygons `base_layers/Microwatershed_v2_with_details.fgb`; basin tables `base_layers/basins/pan_india_basins.gpkg`; connectivity `original/pan_india/hydrological_boundaries/mws_connectivity_vector.geojson`; single-flow catchment area `original/pan_india/drainage_layers/catchment_area_single_flow_maps_raster_catchment_area_singleflow/*.tif` (30 m, hectares); drainage lines `base_layers/drainage_lines_pan_india.gpkg` (layer `drainage_density`: `ORDER`, `start_node`, `end_node`, `network`). Checked against the API by `80` |

## cgwb_block_resources.csv

Block-level (assessment-unit) dynamic groundwater resources, parsed from the annexure tables of the state GWRA reports. One row per report and unit. A report year is the assessment year: the 2023 report gives resources "as on 2023". Values are as printed; checks below show whether a row adds up.

| Column | Unit | Meaning |
|---|---|---|
| year | | report (assessment) year: 2023, 2024 or 2025 |
| state | | state, from the report file name |
| district | | district as printed (heading row or column); filled from another year's report when missing |
| district_source | | `report`, `other_year` or empty |
| unit | | assessment unit as printed: block, mandal, taluk, firka, watershed (Maharashtra also has watershed tables) or valley |
| file, page_first | | source PDF and first page the unit appears on |
| parse_method | | `token`: numbers matched to header variables in order; `column`: matched by column position |
| total_area_ha | ha | total geographical area of the unit |
| recharge_worthy_area_ha | ha | area where recharge is assessed (excludes hilly area, slope > 20%) |
| hilly_area_ha | ha | hilly area |
| rech_rain_monsoon, rech_rain_nonmonsoon | ham | recharge from rainfall by season |
| rech_other_monsoon, rech_other_nonmonsoon | ham | recharge from other sources (canal seepage, irrigation return flow, tanks and ponds, conservation structures) by season |
| total_recharge | ham | total annual groundwater recharge |
| natural_discharge | ham | allowance for natural discharge (baseflow, evaporation) |
| extractable | ham | annual extractable groundwater resource = total_recharge − natural_discharge |
| extraction_irr, extraction_ind, extraction_dom | ham/yr | groundwater extraction for irrigation, industry, domestic use |
| extraction_total | ham/yr | total extraction |
| alloc_dom | ham/yr | allocation for domestic use (projection) |
| net_avail_future | ham | net groundwater availability for future use |
| soge_pct | % | stage of extraction = extraction_total / extractable × 100 |
| category | | `safe`, `semi_critical`, `critical`, `over_exploited`, `saline` |
| soge_pct_calc | % | stage of extraction recomputed from the row |
| soge_check_ok | bool | printed and recomputed stage agree within 1 point or 2% |
| recharge_sum_ok | bool | four recharge components add up to total_recharge within 1 ham or 1% |
| extraction_sum_ok | bool | three uses add up to extraction_total within 1 ham or 1% |

Checks are empty where an input is missing. `cgwb_block_resources_long.csv.gz` holds the same numbers as `(year, state, district, unit, file, page_first, variable, value)`.

**Parse log** (`qa/cgwb_parse_log.csv`): per report, the tables seen and used, units parsed and variables found. A report with zero units has no machine-readable block table (scanned pages or a layout the parser does not read).

## wells_stations.csv

| Column | Meaning |
|---|---|
| source | `cgwb_dugwell`, `aby`, `indiawris` |
| station_id | id within the source (CGWB 15-digit code; ABY `Well_ID`; India-WRIS `station_code`) |
| station_name, lat, lon | as given (WGS84) |
| well_type | Dug Well, Bore Well, Tube Well, Piezometer, … |
| well_depth_m | well depth, m (ABY, India-WRIS) |
| aquifer | aquifer or confinement type as given |
| state, district, tehsil, block, village | as given (ABY admin names have their LGD suffix removed; `block_lgd` keeps the block's LGD code) |
| agency_name | data agency (CGWB, state groundwater departments) |
| data_acquisition_mode | India-WRIS: Manual or Telemetric |
| station_status, data_available_from, data_available_till, num_observations | India-WRIS register fields |
| same_as | `source:id` of the same well in another source, by exact id (CGWB code = India-WRIS code; ABY id without leading W) or position within 100 m; `;`-separated |

## wells_levels_campaign_<source>.csv.gz (cgwb_dugwell, aby, indiawris)

Manual readings: all CGWB dug-well and ABY readings, and India-WRIS readings with data type code HGZ (manual).

| Column | Meaning |
|---|---|
| source, station_id | join to `wells_stations.csv` |
| date | reading date (India-WRIS only; CGWB and ABY give only year and season) |
| year | calendar year of the reading |
| season | season1–season4 (see conventions); for India-WRIS assigned from the month, empty if the month is none of the four campaign months |
| dtw_m | depth to water, m bgl |

Removed (listed in `qa/wells_flags.csv.gz`): readings outside −5 to 250 m (includes the 999 fill value) and exact duplicates.

## wells_levels_telemetric_monthly.csv.gz

India-WRIS telemetric series (codes GGZ, GGD), reduced to daily medians, then to months.

| Column | Meaning |
|---|---|
| station_id | India-WRIS station code |
| month | YYYY-MM |
| n_days | days with a reading |
| dtw_median_m, dtw_min_m, dtw_max_m | daily depths in the month, m bgl |
| n_opposite_sign | days whose stored value had the opposite sign to the station's usual one |

Telemetric depths are stored mostly as negative numbers, but some stations switch sign convention, so depth = |value|. Removed before aggregation (in the flags file): values outside −5 to 250 m and days more than 5 m from the station's median for that month.

## des_crop_apy.csv.gz and des_dominant_crops.csv

| Column | Meaning |
|---|---|
| state, district | as in DES |
| year, year_start | agricultural year `2017-2018`, and its first year |
| season | Kharif, Rabi, Summer, Autumn, Winter, Whole Year (as in DES) |
| crop | DES crop name |
| water_class | irrigation demand class of the crop: high (> 600 mm season), medium (400–600), low (< 400); grouping by me from FAO-56 crop water requirements, to refine with Kc |
| area_ha, production_t, yield_t_per_ha | as reported (cotton in bales, coconut in nuts in some rows; yield checks skip these) |

`des_dominant_crops.csv`: mean area over 2017-18 to 2022-23 per district, season and crop (`mean_area_ha`, `n_years` = years with any data in the district), `season_share` = share of that season's area, `rank` within the season.

## mi6_village/MI6_{GW|SW}_{type}_{ST}_village.csv.gz

MI Census 2017-18 scheme files, summed to villages.

**What a "scheme" is.** The MI Census counts every *minor irrigation scheme*: one irrigation source and its lifting device, serving under 2,000 ha of culturable command area. A scheme is one of six types:

| Code | Type | What it is |
|---|---|---|
| DGW | dug well | open well, usually under 30 m, tapping the shallow weathered zone or upper alluvium |
| STW | shallow tube well | bore or tube well up to about 35 m |
| MTW | medium tube well | about 35–70 m |
| DTW | deep tube well | deeper than about 70 m (in hard rock: borewells) |
| SF | surface-flow scheme | water from a tank, pond, check dam or diversion, flowing to the fields by gravity |
| SL | surface-lift scheme | a pump lifting water from a stream, river, canal or tank |

Depth classes are as the census defines them for each state. The raw files (`data/raw/mi6/scheme_csv/MI6_{GW|SW}_{type}_{ST}.csv`) have **one row per scheme**. A deep tube well, for example, gives its owner, depth, diameter, pump type and horsepower, energy source, operating days and hours per day in each season, culturable command area, irrigation potential created (IPC) and utilised (IPU) by season, and whether it lies in a major/medium canal command.

The processed files here have **one row per village for one scheme type**. Each file holds one type for one state (file `MI6_GW_DTW_RJ_village.csv.gz` = deep tube wells in Rajasthan), so a village appears once in each file where it has schemes of that type, and not at all where it has none. The `scheme_type` column is the census's own label ("Dug well", "Tube well", "Surface Flow Scheme", "Surface Lift Scheme"); for tube wells the depth class comes from the file name. `ST` = state code.

| Column | Unit | Meaning |
|---|---|---|
| state, district, block_tehsil, village, scheme_type | | names as in the census |
| n_schemes, n_in_use | count | all schemes; schemes in use |
| hp_sum_in_use | HP | lifting-device horsepower of in-use schemes |
| pump_hours_{kharif,rabi,perennial,other} | h | operating days × average hours/day, in-use schemes |
| hp_x_hours_{kharif,rabi} | HP·h | proportional to pumping energy |
| ipu_{kharif,rabi,perennial,other}_ha, ipu_total_ha | ha | irrigation potential utilised |
| ipc_total_ha | ha | irrigation potential created |
| cca_ha | ha | culturable command area (SW only) |
| n_in_major_medium_command | count | schemes inside a major or medium canal command |
| n_electric, n_diesel, n_solar | count | energy source |
| depth_p25_m, depth_median_m, depth_p75_m | m | scheme depth quartiles (GW only) |
| n_on_tanks_ponds, n_on_streams_rivers | count | SW sub-type |
| designed_storage | as printed | designed storage of SW schemes |

**Example: village Amartiya, block Mandal Garh, Bhilwara, Rajasthan.** Two rows, one from `MI6_GW_DGW_RJ_village.csv.gz` and one from `MI6_GW_DTW_RJ_village.csv.gz`:

| Column | Dug wells (DGW) | Deep tube wells (DTW) |
|---|---|---|
| scheme_type | Dug well | Tube well |
| n_schemes, n_in_use | 47, 47 | 5, 5 |
| hp_sum_in_use | 263 | 42.5 |
| pump_hours_kharif, pump_hours_rabi | 215, 17,655 | –, 1,600 |
| hp_x_hours_rabi | 97,187.5 | 13,750 |
| ipu_kharif_ha, ipu_rabi_ha, ipu_total_ha | 3.2, 101.6, 104.8 | 0, 11.5, 11.5 |
| ipc_total_ha, cca_ha | 143.1, 141.0 | 16.8, 16.8 |
| n_in_major_medium_command | 47 | 5 |
| n_electric, n_diesel, n_solar | 45, 2, 0 | 5, 0, 0 |
| depth_p25_m, depth_median_m, depth_p75_m | 24, 25, 26 | 110, 120, 120 |

One of the five raw deep-tube-well rows behind the DTW column (`MI6_GW_DTW_RJ.csv`, abridged):

| Field | Value |
|---|---|
| s_no_of_scheme | 9 |
| tubewell_type | Deep Tube well |
| scheme_owner_name | Owned by Group of farmers |
| commissioning_period_display | Up to 2013-2014 |
| scheme_depth, scheme_diameter | 110 m, 162 mm |
| lifting_device_type_name, energy source, horse_power | Submersible pump, Electric, 10 |
| pump_operating_days_rabi_season, avg_pumping_per_day_rabi_season | 80 days, 5 h |
| ipc_rabi_season, ipu_rabi_season | 3.5 ha, 3 ha |
| ref_selection_id_located_in_major_medium_scheme_name | Yes |

Surface-water files for the states that mowr.nic.in lacks come from data.gov.in (`raw/mi6/data_gov_in/`) and are aggregated the same way by `41_mi6_village_schedule.py`; those files have no scheme-type column, so `scheme_type` is set to "Surface Flow Scheme" or "Surface Lift Scheme" from the file name.

## mi6_village_schedule.csv.gz

6th MI Census village schedules (reference year 2017-18), all 33 states/UTs, one row per schedule record (644,271). Script `41_mi6_village_schedule.py`.

| Column | Unit | Meaning |
|---|---|---|
| st | | state code (as in the scheme files: KR Karnataka, PJ Punjab, PD Puducherry, AR Arunachal) |
| state, district, block_tehsil, village | | names as printed; no census or LGD codes exist |
| village_type | | Tribal / Non-Tribal |
| in_major_medium_command, major_medium_scheme_name | | village lies in a major/medium canal command (Yes/No), and its name |
| wua_exists | | water users' association: Yes / No / Not Known |
| geo_ha, cultivable_ha, nsa_ha | ha | geographical, cultivable and net sown area |
| gia_{kharif,rabi,perennial,other}_ha, gia_ha | ha | gross irrigated area by season and total, all sources |
| nia_ha | ha | net irrigated area, all sources |
| gwl_pre_m, gwl_post_m | m below ground | village average depth to water, pre- and post-monsoon, as reported by the enumerator |
| flag_outlier, outlier_fields | 0/1, list | area values blanked: above 100,000 ha, or above 5,000 ha and 50 × the block median of that field |
| flag_area | 0/1 | NSA > geographical, NIA > NSA, or GIA < NIA |
| flag_gwl | 0/1 | a level of 0 or above 200 m |
| flag_dupkey | 0/1 | the state/district/block/village name occurs more than once |

**Example: the same village, Amartiya.** One row from `mi6_village_schedule.csv.gz`: geo_ha 294, cultivable_ha 198, nsa_ha 161, gia_kharif_ha 3, gia_rabi_ha 158, gia_ha 161, nia_ha 158, gwl_pre_m 15, gwl_post_m 11, in_major_medium_command No, wua_exists Not Known, all flags 0.

In this village the two parts of the MI Census 2017-18 agree on scale: 158 ha of rabi irrigation in the schedule, against 113 ha of rabi IPU from wells in the scheme files. They disagree on the canal command: the schedule says "No", while every scheme says it lies in a major/medium command. Such mismatches are common, which is why the schedules' area figures are checked state by state (`mi6_village_qa.csv`).

## mi6_village_irrigation.csv.gz

One row per village name key (state code, district, block, village; upper-case, punctuation removed): the village schedule (duplicate keys summed; levels as medians) joined to the scheme aggregates of all six types. `in_schedule`, `in_schemes` say which side the key came from (99.9% of scheme keys find a schedule).

| Column | Unit | Meaning |
|---|---|---|
| geo_ha … nia_ha, gwl_pre_m, gwl_post_m | as above | from the schedule |
| ipu_{dgw,stw,mtw,dtw,sf,sl}_ha, ipu_<type>_rabi_ha | ha | IPU, total and rabi, by scheme type |
| n_in_use_<type> | count | schemes in use |
| ipu_gw_ha, ipu_sw_ha, ipu_mi_ha | ha | groundwater, surface-water and all minor-irrigation IPU |
| gia_minus_mi_ha | ha | gross irrigated area minus MI IPU (can be negative) |
| non_mi_irrigated_ha | ha | the same floored at 0: irrigation the MI census does not count, mostly major/medium canals |
| canal_share, gw_share | 0–1 | non_mi_irrigated_ha / gia_ha; min(ipu_gw_ha, gia_ha) / gia_ha |

## mi6_village_qa.csv

Per state: villages, area totals, median levels, flag rates, scheme-key match rate, state totals against Land Use Statistics 2017-18 (`config/lus_2017_18_irrigated.csv`, thousand ha, from the RBI Handbook of Statistics on Indian States), `share_ipu_gt_gia` (villages whose MI IPU exceeds 1.2 × GIA + 5 ha), `share_nsa_nia_gia_equal` (villages with NSA = NIA = GIA), and `area_reliability`: "usable" when census NIA is within 0.67–1.5 × LUS and fewer than 20% of villages have IPU above GIA, else "doubtful".

## mi6_gwl_vs_wells_district.csv, mi6_gwl_vs_wells_state.csv

Census village depth to water (district median over villages with `flag_gwl` = 0) against India-WRIS wells (district median of station medians; pre-monsoon April–June, post-monsoon October–December, 2017 and 2018). Script `42_mi6_gwl_vs_wells.py`.

## seft_vs_mi6_tehsil.csv, seft_vs_mi6_state.csv

SEFT irrigation-source areas against the census for every tehsil in the SEFT cache (61 districts). Script `50_seft_vs_mi6.py`; columns are described in its header. See `docs/seft_census_comparison.md`.

## mi6_core_village_xwalk.csv, mi6_mws_pilots.csv (after 08 and 43 are run)

CoRE village ↔ census village crosswalk for the pilot tehsils (`score`, `name_score`, areas on both sides) and census areas and IPU summed to MWS by village–MWS intersect area (`share_area_matched` = share of the MWS's village area that found a census match). Scripts `08_fetch_core_villages.py` (on your computer) and `43_mi6_to_core_villages.py`.

## CoRE SOGE sample

`raw/core_stack/sample/soge_vector_distinct_block_values.csv`: the distinct (soge_dev, total_extraction) pairs found across the micro-watersheds of three tehsils (Mandalgarh 2023, Godda 2024, Haveli 2024). Each pair is one CGWB block, since `soge_vector` assigns each micro-watershed the values of the block it lies in. All 23 pairs match a parsed block row exactly (see QA report).

## Basin tables (scripts 81-88)

All in `data/interim/`, one set per basin code (`04` = Krishna). Areas in km2; `uid` is the CoRE MWS id.

- **`basin_<code>_mws_outlets.csv`** (`83`): `outlet_value` (largest single-flow catchment value in the MWS, raster
  units = hectares), `outlet_lon`, `outlet_lat`, `n_cells`; `next_value`, `next_lon`, `next_lat`, `raster_down` (the
  MWS two cells downstream of the outlet, or `pit` / `outside basin`); `area_ha`; `downstream` (connectivity layer);
  `raster_drainage_km2` (= outlet value / 100); `agree`.
- **`basin_<code>_mws_links_rw.csv`** (`86`, adopted graph): `downstream` (empty at a chain end), `end` (`mws`, `pit`,
  `outside:<uid>`, `max_steps`), `steps`, `gap_cells` (cells in no MWS crossed), `conn_downstream`, `dl_downstream`,
  `raster_drainage_km2`, `drainage_km2` (area accumulated over this graph).
- **`basin_<code>_mws_links_dl.csv`** (`85`): `downstream`, `source` (`drainage_lines`, fallbacks, `loop dropped`),
  `order` (Strahler order of the main exit), `n_cross`, `minor_exits` (`uid:order;...`), `drainage_km2`.
- **`basin_<code>_mws_drainage.csv`** (`81`): `uid`, `sbcode`, `area_ha`, `drainage_km2`, `downstream` over the graph 81
  was given (`--links`).
- **`basin_<code>_gauges_mws.csv`** (`81`): station list columns; `raster_catch_km2` (catchment read at the gauge),
  `catch_search_m` (300, 1000 or 2500), `river_lon`, `river_lat` (the river cell); `uid`, `dist_km`, `drainage_km2`,
  `ratio`, `flag`, `method` (`drainage match` / `river cell`); `dams_upstream`, `share_above_dams`,
  `storage_upstream_mcm`, `largest_dams`.
- **`basin_<code>_dams_mws.csv`** (`81`): GDW columns above, `raster_catch_km2`, matched `uid`, `dist_km`,
  `drainage_km2`, `ratio`, `flag`.
- **`basin_<code>_baseflow_daily.csv.gz`** (`87`): `gauge`, `date`, `q_m3s` (daily mean of the day's readings, gaps up
  to 5 days interpolated), `filled`, `bf_lh` (Lyne-Hollick baseflow, m3/s), `bf_eck` (Eckhardt).
- **`basin_<code>_baseflow_years.csv`** (`87`): per gauge and water year (June-May): `days_measured`, `coverage`,
  `coverage_dry`, `q_mm`, `bf_mm`, `bfi`, `bf_eck_mm`, `dry_bf_mm_day` (Jan-May), `postmonsoon_bf_mm` (Oct-Dec),
  `q7min_mm_day`, `recession_k`; depths over `A` (the gauge's raster catchment).
- **`basin_<code>_grrr_mws.csv`** and **`basin_<code>_grrr_vs_cwc.csv`** (`88`): GRRR outlets with raster catchment,
  matched MWS, mean and Jan-May mean flow; pairs with CWC gauges with mean, dry-season and log-correlation comparisons.
