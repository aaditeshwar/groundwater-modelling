# Pilot tehsils for fortnightly modelling

> **Where this fits.** The model is first built and calibrated on these 17 tehsils before it is scaled to all MWS (PROCESS_FLOW §6, steps S1–S7). The overall flow, the dataset names used here, and the other documents are in [PROCESS_FLOW.md](PROCESS_FLOW.md). "MI Census 2017-18" always means the 6th Minor Irrigation Census (Ministry of Jal Shakti, reference year 2017-18), in two parts: the *scheme files* (one row per well or surface scheme) and the *village schedules* (one row per village). The Population Census 2011 is not used as data.

The pilot list is in `config/pilot_tehsils.csv`. It has 17 tehsils: 12 already in the SEFT cache and 5 to add.

## How they were chosen

1. All 250 tehsils in the SEFT cache (`v2-reconciled/data/computed/*/*/mws.parquet`, 21,003 MWS) were profiled. Each MWS record (`ind`) supplies the aquifer class, basalt and alluvium share, mean annual rainfall and its CV, CGWB stage of extraction, irrigated and double-cropped share, canal count, and the SEFT `canal_w` and `tank_w` helpers. These were area-weighted to the tehsil.
2. Each tehsil was put in one of four aquifer groups:
   - alluvium: alluvium ≥ 60 %
   - basalt: basalt ≥ 60 %
   - mixed: either one ≥ 20 %
   - crystalline: the rest
3. Each tehsil was also put in one of four rainfall bands: < 600 mm, 600–800 mm, 800–1,100 mm and > 1,100 mm.
4. Well stations from `wells_stations.csv` were counted inside each tehsil's MWS polygons. The polygons come from SEFT `geo/geometry_raw.json`, and each station's twins are counted once. The counts are split by source (CGWB dug wells, ABY, India-WRIS) and also given as the number of deep and telemetric wells.
5. Within each aquifer × rainfall cell, the pick favoured tehsils with many wells, a SEFT ground-truth or pool tehsil, and a mix of irrigation modes (groundwater, canal, tank).
6. The cache has no Indo-Gangetic over-exploited alluvium, no North Gujarat deep alluvium and no arid granite with ABY wells. For each of these gaps, the tehsil with the most ABY wells and an over-exploited or semi-critical CGWB 2023–25 block was added. Mandalgarh was also added because it is the CoRE–CGWB validation block.

## The pilots

Columns: source, state, district, tehsil, n_mws, aqc, P, Pcv, soge, irr, irr_mode, w_cgwb, w_aby, w_wris, w_tele, why. See the CSV for values.

| Group | Tehsil | Contrast it gives |
|---|---|---|
| Basalt, semi-arid | Baramati, Daund (Pune) | Canal + wells. Baramati has 61 telemetric wells. Daund tests the Ujani backwater tank artefact |
| Basalt / alluvium fringe, sub-humid | Warud (Amravati) | Orchards on deep groundwater, over-exploited, ABY wells |
| Basalt, sub-humid | Asnawar (Jhalawar) | Tank-fed, over-exploited |
| Crystalline, arid / semi-arid | Karera, Mandalgarh* (Bhilwara), Challakere* (Chitradurga) | Granite, over-exploited, ABY in Challakere |
| Crystalline, sub-humid | Mulbagal (Kolar) | Deep borewells, stage of extraction 177 % |
| Crystalline, humid | Balangir | Low extraction, many dug wells |
| Mixed (Bundelkhand) | Karwi (Chitrakoot) | 67 ABY wells |
| Alluvium, central | Gaurihar (Chhatarpur) | ABY + telemetric wells |
| Alluvium, Indo-Gangetic | Pehowa* (Kurukshetra), Baghpat* | Rice–wheat tubewells, over-exploited. Baghpat also has canals |
| Alluvium, east / humid | Ballia, Bankura, Godda | Shallow water table, safe, rainfed. Godda was in the first MI Census 2017-18 comparison |
| Deep confined alluvium | Visnagar* (Mahesana) | North Gujarat, very deep water levels |

\* not yet in the SEFT cache.

Not included: west Rajasthan desert (Jaisalmer has about 2,000 MWS, so a subset would be needed), the coastal aquifers, and Punjab (no ABY wells).

## Fortnightly data

`scripts/07_fetch_mws_fortnight.py` makes one `get_mws_data` call per MWS. Each reply holds fortnightly ET, runoff and precipitation from July 2017 onwards, about 6 KB per MWS. The MWS list comes from the API and covers every MWS that overlaps the tehsil, so the totals can be larger than the SEFT counts. For example, Godda has 53 MWS in the API and 31 in SEFT.

The expected volume is about 2,200–2,900 calls, roughly 15–25 MB, which takes 20–40 minutes at a 0.3 s pause. The script resumes where it left off and then writes `data/interim/mws_fortnight_pilots.csv.gz`.
