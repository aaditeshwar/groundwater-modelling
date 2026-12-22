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
