# Issues found in CoRE Stack data and SEFT while building the groundwater model

**Where this fits:** a running list of data problems found while using CoRE Stack APIs, the act4d base
layers and SEFT (social-ecological functional types) for the groundwater work (see `PROCESS_FLOW.md`).
Each item says where it was seen, how it was checked, and whether it is a CoRE Stack (API/layer) issue or
a SEFT pipeline issue. Items meant for the CoRE Stack team are marked **[CoRE]**.

## 1. Aquifer class missing for pilot MWS (checked 2026-12-19)

- **Symptom.** `scripts/45_blue_water_pilots.py` found no aquifer class for 539 of 2,255 pilot MWS.
- **Cause: SEFT coverage, not the API.** The CoRE API `get_tehsil_data(data=aquifer_vector)` returns an
  aquifer class for these MWS (checked for Pehowa, all 78 MWS; Mandalgarh, all 110 MWS, including the
  uids SEFT lacks, e.g. 12_100174, 12_101214, 12_101307). The gaps are in SEFT v2-reconciled:
  - Four pilot districts are not computed in SEFT at all: Kurukshetra (Pehowa), Mahesana (Visnagar),
    Chitradurga (Challakere), Baghpat (Baghpat).
  - SEFT `rajasthan/bhilwara` holds only Karera tehsil (85 MWS); Mandalgarh is not computed.
  - The other 45 flagged MWS (Asnawar, Balangir, Ballia, Karwi, Warud, Gaurihar, Bankura) *are* in SEFT
    with an aquifer class. They were flagged by a bug in our script: they have no matched MI Census
    village, and the aquifer label was carried only on MI rows. Fixed in script 45 (these MWS now get
    tehsil-mean source shares and their own aquifer class). Not a CoRE or SEFT issue.
  - After the fix: 1,705 pilot MWS have an aquifer class from SEFT; 539 are defaulted by state
    (Challakere 235, Mandalgarh 91, Pehowa 78, Baghpat 71, Visnagar 64).
- **Action.** Aquifer for the model is now fetched from the API (`scripts/08b_fetch_static_layers.py`).
  SEFT: compute the four missing districts and Mandalgarh.

## 2. **[CoRE]** `aquifer_vector` percentages often do not add up to 100

- Mandalgarh (Bhilwara, Rajasthan), all 110 MWS: about 30 MWS have class percentages summing to less
  than 90%. Three sum to (almost) zero although `aquifer_class` is given:
  12_82699 (0%), 12_95827 (0%), 12_108057 (0.27%). Others, e.g. 12_101654 (46.8%), 12_107514 (24.2%),
  12_108208 (24.2%), 12_82338 (25.1%), 12_65523 (47.0%).
- The `none` class is 0 in these rows, so the missing share is not reported as "no aquifer".
- Many low-sum MWS carry shale or sandstone; possibly polygons of the source aquifer layer whose
  principal aquifer is not one of the 15 listed classes, or gaps in that layer.
- **Ask:** check the MWS × aquifer intersection for these uids; report the unassigned share explicitly
  (e.g. in `none` or a new `other` class).
- Full pilot check (all 17 tehsils, `scripts/08b_fetch_static_layers.py`, `pct_sum` column): the problem
  is confined to three tehsils. Share of MWS with percentages summing below 90% (below 10%):
  Bankura 163 of 266 (102), Asnawar 74 of 143 (18), Mandalgarh 28 of 110 (3). All other 14 pilot
  tehsils sum to 100 for every MWS. The aquifer *class* is filled for every pilot MWS.

## 2a. **[CoRE]** `aquifer_vector` lists some MWS under two tehsils

- 2,272 rows for 2,255 unique pilot uids: 17 MWS come back for two neighbouring tehsils. Harmless if
  expected (a MWS can straddle tehsils), but worth documenting in the API description.

## 2b. **[CoRE]** `base_layers/SOGE/gwra_2025.fgb` has no extraction-by-use values

- `agwd_irr` and `agwd_dom_i` are empty for every block in the 2025 layer (2022–2024 are filled), and
  `code` changes from a number to a string code (e.g. OD150700). Total extraction, recharge, extractable
  resource and stage of extraction are present.
- 2022–2024 layer values equal the tables parsed from the GWRA PDFs for every block matched by name
  (e.g. 2024: 141 blocks, irrigation extraction identical), so the layer is trustworthy where filled.
  `scripts/46_cgwb_blocks_to_mws.py` fills the 2025 gaps from the parsed tables.

## 3. **[CoRE]** `soge_vector` lacks block identity

- (Reported by the CoRE team itself, noted here for completeness.) The SOGE attributes were copied onto
  MWS by spatial intersection with `base_layers/SOGE/gwra_<year>.fgb`, without the block's state,
  district, block name or area, so a MWS value cannot be traced back to its CGWB assessment unit.
  `scripts/09d_soge_blocks_to_mws.py` redoes the overlay.

## 4. **[CoRE]** `hydrology_v3` runoff differs from the API

- `base_layers/hydrology/fortnightly/hydrology_v3` runoff is 37% higher in sum than the API and the
  newer `.gpkg` layer (which match the API exactly), and stops at June 2025. Suggest marking v3 as
  superseded. (`scripts/44_act4d_checks.py`, PROCESS_FLOW §5 item 7.)

## 5. **[CoRE]** `mws_connectivity` chains break and miss links (checked 2026-12-23)

- **Symptom.** Following `downstream` in `original/pan_india/hydrological_boundaries/mws_connectivity_vector.geojson`,
  chains inside the Krishna (basin `04`, 21,007 MWS, 259,112 km²) stop at 658 MWS: 440 with a blank `downstream`,
  218 pointing outside the basin; many lie mid-river (`data/interim/basin_04_sinks.csv`, `scripts/82`). The largest
  area accumulated along the layer is 3,900 km², against about 252,000 km² at the delta. Pan-India, 2,479 small loops
  (A → B → A) hold 4,982 MWS.
- **Wrong links too.** Where the layer has a downstream inside the basin, it agrees with the downstream found by
  walking the single-flow catchment raster for 81.8% of MWS (`scripts/86`).
- **Replacement built here** (methodology Appendix A): each MWS's outlet is its cell of largest single-flow catchment
  value; its downstream is the first MWS met along the D8 path whose own outlet carries more water. No loops by
  construction; 94% of Krishna MWS with more than 1,000 km² upstream are within ±25% of the raster's own value.
  Output per basin: `data/interim/basin_<code>_mws_links_rw.csv`.
- **Ask:** adopt the raster-walk graph (or rebuild the layer from the catchment raster) and serve, per MWS,
  `downstream`, outlet point and drainage area; an upstream-set query would serve any routing use. The API's
  `mws_connectivity` should be checked for the same breaks.

## 6. **[CoRE]** Five multiple-flow catchment-area tiles are truncated on the mount

- `original/pan_india/drainage_layers/catchment_area_mutiflow_maps_raster_catchment_area_multiflow/`: tiles
  `-0000032768-0000000000`, `-0000032768-0000032768`, `-0000032768-0000065536`, `-0000065536-0000000000`,
  `-0000065536-0000032768` are shorter than their TIFF headers require (between 7,455 and 12,614 tiles' data lie past
  the end of each file); reading them fails with `TIFFReadEncodedTile() failed`. They cover much of peninsular India.
  The single-flow version (16 tiles) is complete. **Ask:** copy the five files again from their source.
- The catchment rasters carry no unit; from MWS headwaters the single-flow values are **hectares** (median outlet
  value ÷ own area = 99.7 per km²). **Ask:** state the unit in the layer description.

## 6a. **[CoRE]** The single-flow catchment raster stops accumulating at big Ganga-plain confluences (checked 2026-12-24)

**What.** In the all-India MWS graph (useful-water-datasets, `derived/mws_connectivity`), the Ganga basin's flow
paths end in pits at the big confluences on the plain. Below each of them, the main stem carries less drainage area
on the raster than the tributary just above it, so there is no "cell carrying more water" to continue to, even 9 km
away:

| Place | lon, lat | Raster drainage at the pit |
|---|---|---|
| Chambal before the Yamuna | 78.99, 26.68 | 134,400 km² |
| Yamuna | 79.24, 26.48 | 97,000 km² |
| Ganga at Prayagraj | 81.85, 25.43 | 95,700 km² |
| Near Patna (Ghaghra / Gandak confluence) | 84.92, 25.69 | 83,600 km² |
| Near Farakka | 88.03, 24.65 | 89,500 km² |

The largest drainage anywhere on the Ganga raster is 134,400 km², against about 790,000 km² of MWS in the basin.
CoRE's connectivity layer links only 55 of the 3,125 pits across India, and none of these five.

**Effect.** For any MWS below these points, drainage area and upstream sums from the raster are far too small. The
rest of India is not affected (93% of large MWS within ±25% of the raster; Godavari and Krishna whole).

**Suggested fix.** Recompute flow accumulation over the Ganga plain with conditioned elevation: burn in the river
network and fill sinks. The breaks look like flats or sinks where the DEM does not resolve the river course.

## 7. **[CoRE]** Drainage lines fall in gaps between MWS polygons

- `base_layers/drainage_lines_pan_india.gpkg` (layer `drainage_density`, 17.1 M lines) is a clean directed tree
  (`start_node` → `end_node`, split at confluences, no node starting two lines). But 0.8% of its nodes in the Krishna
  lie in no MWS polygon (slivers and gaps between MWS, often along large rivers), and large rivers often form the
  boundary between two MWS, so a river line crosses back and forth. MWS connectivity cannot be read off the lines
  alone (178 loops in the Krishna; `scripts/85`). **Ask:** check the MWS tiling for gaps along major rivers.
- **What CoRE could adopt** (useful-water-datasets `derived/drainage_lines`, 25 December 2026): the lines repaired to
  agree with the MWS graph built from CoRE's own catchment raster: lines split at each MWS outlet and assigned to the
  MWS whose outlet they reach first (settles the gaps and boundary zig-zags), connectors where lines end in a pit, a
  raster walk where lines and graph disagree (rivers above order 6 kept as drawn), Strahler and Shreve recomputed so
  order grows through bridged pits. Krishna: 16,321 of 19,789 outlets now reach the graph's next MWS, with no rings; Ganga test box:
  the main stem carries through the pits within 1% of the graph's drainage. Per MWS it adds line length, drainage
  density, highest and outlet order, main-stem length (`dline`). **Ask:** publish these lines and stats beside (or
  in place of) `drainage_lines_pan_india`; and, for the stream-order and distance rasters, recompute flow
  directions from a DEM with the lines burned in and pits breached, since the catchment raster alone leaves flats.

## 8. **[CoRE]** Smaller items found in the basin work

- `base_layers/basins/pan_india_basins.gpkg`, table `tehsil_subbasin_mws`: an MWS that touches several tehsils is
  repeated with its whole `area_in_ha` on every row (Krishna: 32,393 rows for 21,007 MWS; 419,503 km² summed over rows
  against 259,112 km² once per MWS). Worth a note in the table description, or a `tehsil_share` column.
- The API returns 404 for every dataset of the tehsil "Balangir" (Odisha); probably expects the spelling "Bolangir".
  A spelling-tolerant lookup, or the list of accepted names, would help.
- The mount holds parquet test outputs alongside the base layers; they could be moved out so that the layers are not
  mistaken for them.

## 9. Datasets suggested for CoRE Stack (from the groundwater and streamflow work)

For each: the **raw dataset**, processed to a standard format and uploaded as a GEE asset; and its form in the
**CoRE data structure**, summarised per MWS (or tehsil / gauge) and served through the API.

| # | Dataset | Raw (GEE asset) | In the CoRE data structure |
|---|---|---|---|
| 1 | MWS drainage graph (built from CoRE's own single-flow catchment raster) | nothing new; fix and document the catchment rasters (§6) | replacement for `mws_connectivity`: per MWS `downstream` (always one), outlet point, drainage area (raster and over the graph), end flag (`mws` / `outside basin` / `pit`); an upstream-set query |
| 2 | CWC river discharge (India-WRIS; peninsular basins only, none for Ganga, Brahmaputra, Indus) | gauges as points (code, river, basin, coordinates snapped to the river); daily discharge as a table (gauge × day, m³/s, CWC datatype), refreshed periodically | per gauge: MWS, catchment area, upstream MWS list, regulation; daily flow and baseflow, yearly baseflow index and dry-season baseflow. Per MWS: nearest gauge downstream and the share of that gauge's catchment it makes up |
| 3 | Dams (Global Dam Watch v1.0, CC BY 4.0; 7,097 in India) | barriers as points at river-snapped coordinates, with capacity, catchment, year, use | per MWS: dams in it, whether any lie upstream. Per gauge or MWS: dams and storage upstream, share of catchment above dams, storage over mean flow (the regulation flag streamflow users need) |
| 4 | GRRR reanalysis (Google flood forecasting, CC-BY-4.0) | outlets as points with HydroBASINS ids and upstream area; daily flow 1980–2026 as a table or zarr (India only, about 50,000 outlets) | per MWS: matched outlet with mean, monthly and dry-season modelled flow; flow for ungauged rivers, flagged where reservoirs make it unreliable |
| 5 | Chuphal & Mishra 2023 river flow (Zenodo 15637826) | daily and monthly flow at Indian gauges to 2021, as a table | as item 2, a long-record check |
| 6 | Jaldoot wells (MoRD) | May and October well depths per village as points, with witness and owner names, phone numbers and images removed | per MWS and village: median depth and seasonal change, with a quality flag |
| 7 | Well networks: CGWB dug wells (19,006), Atal Bhujal, India-WRIS telemetric (56,780 stations) | the first two exist as GEE assets; add the India-WRIS stations and series | per MWS: wells in it and a depth series per season, with a shallow / deep class |
| 8 | Soil and regolith thickness (Pelletier et al., ORNL DAAC 1304); GloFAS v4 groundwater parameters | 1 km and 0.05° rasters | per MWS means (thickness helped as a well covariate; GloFAS tested, not adopted) |
| 9 | Paddy extent 2015 and 2024 (Zenodo 21349862); sugarcane (Zenodo 10871164) | the published rasters | paddy and sugarcane area per MWS and year, for irrigation demand |
| 10 | 6th Minor Irrigation Census (2017-18) | scheme files and village schedules as tables (names only, no LGD codes) | per village and MWS: wells and surface schemes by type, irrigated area, pump energy (crosswalk of `scripts/41`-`43`) |
| 11 | CGWB assessment-unit tables 2017–2025; aquifer properties from the state reports | parsed unit tables per year; a small table of transmissivity and specific-yield ranges by aquifer | extend `soge_vector` beyond stage and class: recharge by source, extraction by use, command / non-command; aquifer-property priors per MWS |
