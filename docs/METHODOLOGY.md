# Deep groundwater use and aquifer capacity for every micro-watershed: methodology

> **Where this fits.** This is the model specification: how groundwater use, storage and capacity are estimated per micro-watershed (step 4–5 of the flow) and how they feed the what-if model for the use-cases. The overall flow, the dataset names used here, and the other documents are in [PROCESS_FLOW.md](PROCESS_FLOW.md). "MI Census 2017-18" always means the 6th Minor Irrigation Census (Ministry of Jal Shakti, reference year 2017-18), in two parts: the *scheme files* (one row per well or surface scheme) and the *village schedules* (one row per village). The Population Census 2011 is not used as data.

This document sets out how season-by-season groundwater use, shallow and deep storage, and aquifer capacity are estimated for every micro-watershed (MWS, about 1,000–1,500 ha) in India from CoRE Stack layers and public data, and how the estimates feed a predictive what-if model. It covers goals, data, processing and the model, and lists what is still open. All configurable parameters are gathered in the last section but one.

## 1. Goals

The estimates must answer four questions for a village or MWS:

1. **Use.** How much groundwater did farms and households draw in each season of the last few years, and from which store: the shallow weathered zone (dug wells) or the deeper fractured or alluvial aquifer (bore and tube wells)?
2. **Rabi choice.** Given this year's kharif rainfall and the water left in storage by October, how much rabi area of which crops can the aquifer carry without a net fall over the year?
3. **Drought.** How much water would be available in a drought year, and after two drought years in a row?
4. **Awareness.** A village-facing statement of use against recharge, with ranges, that a facilitator can discuss.

Design principles: solve the dominant case (hard rock and alluvium with well irrigation) carefully and flag the rest (canal-dominated, river-lift, coastal saline, hill) rather than force it; give ranges, not points; never silently reconcile two sources that disagree; outputs start conversations and are not authoritative.

## 2. What is measured and what is inferred

No national dataset measures pumping. Three independent signals bound it:

| Signal | What it measures | Scale | Where it is weak |
|---|---|---|---|
| Blue water ET | Evapotranspiration beyond what rain and soil moisture can supply: irrigation consumption | 30 m (MOD16 downscaled), monthly | Low MODIS bias over irrigated crops; cannot tell groundwater from canal or tank water |
| Water-level change | Storage change in wells, times specific yield | Point (wells), 2–4 readings a year | Sparse (about one CGWB well per 235 km²); specific yield uncertain by a factor of 2 |
| CGWB block assessment | Recharge, extraction by use, stage of extraction | Block, assessment years 2011–2025 | Uses norms (unit draft, return flow factors), not measurement |

The MI Census 2017-18 adds, for every village, scheme counts, depths, pump hours and irrigation potential utilised by source (scheme files), and irrigated area from all sources including canals (village schedules). These constrain how use is split between dug wells, tube wells, surface schemes and canals.

## 3. Data

All datasets, their columns and units are in `docs/DATA_DICTIONARY.md`. In brief:

| Data | Role |
|---|---|
| CoRE `hydrological_seasonal/annual` (precipitation, runoff, FLDAS ET; fortnightly per MWS) | Rain, runoff and model ET without irrigation. CoRE's `deltaG` is not used: it is P − Q − ET with FLDAS ET, which has no irrigation, so it misses pumping (rabi deltaG is positive in over-exploited Mandalgarh) |
| CoRE 30 m MOD16A2 AET and PET (monthly, farm units; all-India raster from the CoRE team) | Observed ET including irrigation |
| CoRE `soil_type` (available water capacity, mm/m) | Root-zone bucket for green water |
| CoRE `croppingIntensity_annual`, LULC | Cropped area by season, single/double/triple cropping |
| CoRE `aquifer_vector` | Hard rock vs alluvium; principal aquifer, for specific yield and depth priors |
| CoRE `soge_vector` and the parsed CGWB block tables | Block recharge, natural discharge, extraction by use, stage of extraction, by year |
| CoRE `surfaceWaterBodies_annual` | Tank and pond water spread by season |
| CGWB dug-well network, ABY points, India-WRIS stations | Shallow and deep water levels |
| DES district crop statistics | Dominant crops per season, for crop coefficients |
| MI Census 2017-18 scheme files, summed to villages | Wells by type and depth, pump hours, IPU by source and season: the source split of withdrawal |
| MI Census 2017-18 village schedules | Gross and net irrigated area from all sources: canal area as the remainder after minor irrigation, only in the 13 states where the schedules pass the LUS 2017-18 check (see QA report) |
| CoRE villages and village × MWS overlaps | Carry the MI Census (matched by village name) onto MWS |
| LUS 2017-18 (state irrigated area) | Reference to check the village schedules |

ERA5 and other extra climate series are not used, to keep one consistent ET source.

## 4. Seasons

Seasons are built from fortnightly data, not CoRE's fixed seasonal splits. The kharif season starts in the fortnight of monsoon onset (first fortnight from 1 June with at least 40 mm rain followed by a fortnight of at least 20 mm, per MWS, with the IMD normal onset date as fallback) and ends on 31 October. Rabi is 1 November to 28 February; summer (zaid) is 1 March to the fortnight before onset. Water-level campaigns are matched to these seasons: season4 (November) closes kharif, season1 (January) is mid-rabi, season2 (March, April or May by state) closes summer, season3 (August) is mid-kharif.

## 5. Processing

### 5.1 Data preparation (scripts in `scripts/`)

| Step | Script | Output |
|---|---|---|
| Raw manifest | `00_manifest.py` | `data/MANIFEST.csv` with SHA-256 of every raw file |
| CoRE pulls (run locally with your key) | `05_fetch_core_stack.py` | state rollups; per-tehsil `soge_vector` rows |
| CGWB tables from PDFs | `10_cgwb_tables_raw.py`, `11_cgwb_tables_normalise.py` | `cgwb_block_resources.csv` |
| Check against CoRE | `12_validate_cgwb_vs_core.py` | `qa/cgwb_vs_core_*.csv` |
| Wells | `20_wells.py` | station table, campaign readings, telemetric monthly series |
| Crops | `30_des_crops.py` | cleaned DES table, dominant crops with water-demand class |
| Fortnightly P, runoff, ET per MWS, pilots (run locally) | `07_fetch_mws_fortnight.py` | `data/interim/mws_fortnight_pilots.csv.gz` |
| CoRE villages and village × MWS overlaps, pilots (run locally) | `08_fetch_core_villages.py` | `data/raw/core_stack/villages/` |
| MI Census 2017-18 scheme files | `40_mi6_village.py` | village aggregates by scheme type |
| MI Census 2017-18 village schedules and data.gov.in surface-water files | `41_mi6_village_schedule.py` | `mi6_village_schedule`, `mi6_village_irrigation`, `mi6_village_qa` |
| MI Census levels against observation wells | `42_mi6_gwl_vs_wells.py` | `mi6_gwl_vs_wells_*` |
| MI Census villages → CoRE villages → MWS | `43_mi6_to_core_villages.py` | `mi6_core_village_xwalk.csv`, `mi6_mws_pilots.csv` |
| SEFT against the MI Census | `50_seft_vs_mi6.py` | `seft_vs_mi6_*` |

The CGWB tables are parsed by mapping each column header to a standard variable by keywords and assigning numbers in order. Each row is checked three ways: stage of extraction recomputed from extraction and extractable resource, the four recharge components against total recharge, and the three uses against total extraction. Parsed rows are then matched to CoRE `soge_vector` by value: each MWS in that layer carries its block's numbers, so the distinct value pairs in a tehsil are the blocks around it. This confirmed that CoRE year *Y* is the CGWB assessment "as on *Y*", and that CoRE's `_in_bcm` fields are in ham.

### 5.2 Green and blue water per MWS and month

1. **Green ET** (rain-fed). A daily-to-monthly soil bucket per cropland fraction: capacity = AWC × rooting depth (crop-specific, 0.6–1.2 m); inputs = rain − runoff (CoRE); loss = K* × PET, limited by soil moisture. K* is the empirical ratio AET/PET observed on rain-fed farm units of the same MWS and month (double-cropped units excluded), so MOD16's own PET scale cancels.
2. **Blue ET** = max(AET − green ET, 0) on cropland, by month, summed by season. In rabi and summer on well-irrigated land this is mostly groundwater; in kharif it is small except for paddy and supplemental irrigation in dry spells.
3. **Withdrawal** = blue ET / η, with field application efficiency η by irrigation type (0.6–0.75 surface, 0.85 drip). η and the low MOD16 bias over irrigated crops are absorbed into one factor, calibrated per agro-climatic zone so that summed MWS withdrawal for irrigation matches the CGWB block irrigation extraction in assessment years (block totals from the parsed tables, area-weighted to MWS).
4. **Source split.** Blue ET on land commanded by canals (CoRE canal layer; the MI Census 2017-18 village schedule's major/medium command flag; and, in the 13 states where the schedules are usable, gross irrigated area minus minor-irrigation IPU) and tanks is attributed first to surface water, up to a supply estimate; the rest is groundwater. The MI Census 2017-18 scheme files' rabi IPU by scheme type (dug well, shallow, medium and deep tube well, surface flow, surface lift) sets the split per village, carried to MWS through the village match (`mi6_mws_pilots.csv`) and scaled to the satellite-observed rabi area.

### 5.3 Two-store groundwater balance

Each MWS has a shallow store S1 (weathered zone or upper alluvium, tapped by dug wells) and a deep store S2 (fractured rock or deeper alluvium, tapped by bore and tube wells). Per season:

- S1: ΔS1 = R_rain + R_tank + R_return − W_dug − D − L
- S2: ΔS2 = L − W_bore

where R_rain is rainfall recharge (GEC-2015 infiltration factor × rain, or the water-table-fluctuation estimate where wells exist; the CGWB GWRA block tables' monsoon and non-monsoon rainfall recharge, area-weighted to MWS, give the prior for each season — the reason the state-report PDFs were parsed, since CoRE `soge_vector` is annual only), R_tank is seepage from tanks and ponds, R_return is return flow from irrigation, W are withdrawals by store (split by MI Census pump hours × HP by well type), D = k (h1 − h_drain) is natural discharge to streams (baseflow and evaporation from shallow water tables), with a prior from the CGWB natural-discharge allowance (5–10% of recharge), and L is leakage from the shallow to the deep store.

- **Tanks.** Tank use = fall in water spread × depth–area relation − open-water evaporation (PET × 1.1) − seepage. Seepage uses the GEC-2015 norm for tanks (to verify: about 1.4 mm/day of water spread during the filled period) and is added to S1. An error in the evaporation/seepage split moves water between "tank use" and "recharge", but it cancels in the net change of S1 + tank storage.
- **Leakage L** is not observed: it is the residual that closes the deep store against observed deep-well level changes (ABY and India-WRIS piezometers and bore wells), times a specific yield prior for the deep aquifer. Where no deep wells exist, L is bounded from the block balance and flagged.
- **Water-level calibration.** ΔS = Sy × Δh per store, with Sy from aquifer type (GEC-2015 table, e.g. 1.5–3% for weathered granite, 8–16% for alluvium), updated where well fluctuations and balance terms both exist.
- **Stream abstraction** (lift from rivers and streams) cannot be estimated by flow routing here; MI Census surface-lift schemes give its area, and MWS where it dominates are flagged.

### 5.4 Capacity

Aquifer capacity per MWS = Sy × saturated thickness of each store between the current level and the depth of the deepest working wells (MI Census depth quartiles by type; CGWB weathered-zone thickness from `aquifer_vector`). This gives the water that can still be drawn before wells fail, with ranges from Sy and thickness.

### 5.5 Calibration and checks

- Block totals of withdrawal against CGWB irrigation extraction, by assessment year.
- MWS shallow storage change against dug-well level change where a well lies within or next to the MWS (season4 → season2).
- Deep storage change against piezometer and bore-well levels.
- Irrigated area by source against the MI Census, village by village (after name matching).
- Disagreements are reported, not averaged away.

### 5.6 Confidence tiers

| Tier | Condition |
|---|---|
| A | Hard rock or alluvium, well-irrigated, a CGWB or ABY well within 5 km, block parsed and matched to CoRE |
| B | As A but no well within 5 km; levels inferred from the block balance |
| C | Canal command, river lift, tank-dominated, coastal or saline, or hilly: estimate shown with a flag and wider range |

## 6. Predictive what-if model

The data-driven framework of the companion paper (surface water f1, zone-wise cropping f2, crop ET f3) is joined to the deterministic groundwater stock model f4 above:

- **Rabi crop choice from kharif rainfall**: given kharif rain and the October storage implied by it (f4), predict the rabi area each crop mix would draw and the end-of-summer storage; flag mixes that leave S1 + S2 below the level of the deepest working wells.
- **Drought and consecutive droughts**: run f4 with recharge from the 1-in-5 and 1-in-10 dry kharif rain of the MWS rainfall record, once and twice in a row, with the current crop mix and with farmers' typical drought response (rabi area cut observed in past dry years, from CoRE cropping intensity).
- **Socio-hydrological extensions**: well-deepening and new borewell investment as a response to falling levels (from MI Census commissioning periods and depths), tank desilting and recharge structures (via R_tank and R_rain), and SEFT archetypes and stresses to choose which responses apply in a landscape.

## 7. Using SEFT archetypes and the MI Census 2017-18

SEFT splits non-kharif cropping into canal, tank, groundwater and residual-moisture shares with helper weights (`canal_w` 0.5/0.7 by canals crossing the MWS, `tank_w` from five times the rabi water spread capped at 0.6, `gw_plaus` ramping from stage of extraction 20% to 70%). The MI Census 2017-18 scheme files measure the minor-irrigation shares directly, and its village schedules give canal area where they are usable. Where these values exist, they replace the SEFT estimate. `docs/seft_census_comparison.md` records the differences over 221 tehsils and the rule changes they suggest. The MI Census is the reference for irrigation source and well counts, not for areas. Its village groundwater levels run a median 1.7× deeper than observation wells, so they are not used for storage change.

## 8. Parameters

| Parameter | Value | Source |
|---|---|---|
| Monsoon onset rule | first fortnight from 1 June with ≥ 40 mm, next fortnight ≥ 20 mm | my pick; IMD normal onset as fallback |
| Rooting depth | 0.6 m pulses, 0.9 m wheat and mustard, 1.2 m sugarcane and cotton | FAO-56 |
| Application efficiency η | 0.6–0.75 surface, 0.85 drip/sprinkler | GEC-2015, CWC |
| Natural discharge prior | 5–10% of annual recharge | GEC-2015 |
| Tank seepage | to verify (about 1.4 mm/day of water spread) | GEC-2015 |
| Specific yield | by aquifer type, GEC-2015 table | GEC-2015 |
| Water-level plausible range | −5 to 250 m bgl | my pick |
| Telemetric spike filter | 5 m from station-month median | my pick |
| Value match to CoRE | stage within 0.06 points, extraction within 0.1% or 0.6 ham | my pick |

## 9. Open issues

- All-India MOD16 AET/PET raster: received (NFS mount `/mnt/act4d` on your computer); not yet examined.
- MI Census 2017-18 village schedule areas are doubtful in 18 states; alternatives in PROCESS_FLOW §6a.
- CoRE `soge_vector` lacks block, district and state names and area/length fields; values are in ham despite the `_in_bcm` label (to be fixed by the CoRE team).
- Block tables could not be parsed from some reports (Rajasthan 2025, Jharkhand 2025, Haryana partly, Punjab, Telangana 2025, West Bengal stage of extraction): see the parse log. Rajasthan 2024 report not in the archive.
- MI Census 2017-18 village schedules: downloaded and processed; area figures usable in 13 states only (QA report).
- MI Census villages carry names only; they are matched to CoRE villages by name within the district, with an area check. In the 17 pilots, 73–100% of MWS village area is matched; 18% of matches differ in area by more than 2×.
- Canal releases (CWC reservoir bulletins), river gauges and GRACE storage checks are deferred.
