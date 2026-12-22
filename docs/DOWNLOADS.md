# External layers to download (model steps 5 and 6)

Put each download under `groundwater-modelling/data/raw/external/<folder>/` as named below, then tell Claude.
Sizes are as listed on the source pages (December 2026). Nothing here needs Earth Engine.

## 1. GloFAS v4 / LISFLOOD calibrated groundwater parameters (step 5) — about 0.5 GB

Folder: `data/raw/external/glofas_v4_params/`
Source: JRC open data, "LISFLOOD static and parameter maps for GloFAS", folder `GloFASv4.0_calibrated_parameters`
<https://jeodpp.jrc.ec.europa.eu/ftp/jrc-opendata/CEMS-GLOFAS/LISFLOOD_static_and_parameter_maps_for_GloFAS/GloFASv4.0_calibrated_parameters/>

Download these netCDF files (about 99 MB each, global, 3 arcmin ≈ 5 km):

| File | What it is | How we would use it |
|---|---|---|
| `GwPercValue_GloFASv40.nc` | maximum percolation, upper → lower groundwater zone (mm/day) | covariate for shallow → deep leakage (c) in hard rock |
| `GwLoss_GloFASv40.nc` | loss from the lower zone to deep groundwater (mm/day) | covariate for leakage / deep loss |
| `LZTC_GloFASv40.nc` | lower-zone time constant (days) | covariate for natural discharge rate (k) |
| `LZthreshold_GloFASv40.nc` | storage below which the lower zone stops feeding rivers (mm) | covariate for the drainage cut-off depth (d0) |
| the upper-zone time-constant file in the same folder (`UZTC...`) | upper-zone time constant (days) | covariate for fast drainage after the monsoon |

Optional, same site, folder `Catchments_morphology_and_river_network`: not needed now (CoRE has drainage).

## 2. Soil, regolith and sediment thickness (step 5) — size shown after sign-in, single zip

Folder: `data/raw/external/pelletier_thickness/`
Source: Pelletier et al. 2016, ORNL DAAC dataset 1304, 30 arcsec (≈ 1 km), global.
<https://daac.ornl.gov/cgi-bin/dsviewer.pl?ds_id=1304> — needs a free NASA Earthdata login.
Bundle: `Global_Soil_Regolith_Sediment_1304.zip`. We need
`average_soil_and_sedimentary-deposit_thickness.tif` (and, if separate, the upland/lowland thickness layers).
Use: thickness of the weathered zone in hard rock → storage capacity and drainage cut-off depth (d0); alluvial
sediment thickness.

## 3. Paddy rice extent and cropping intensity (step 6) — about 1.0 GB

Folder: `data/raw/external/paddy_ssea/`
Source: Zhao et al. 2026, ESSD 18, 5583–5599; Zenodo 10.5281/zenodo.21349862 (CC BY 4.0), 30 m, values
1/2/3 = single/double/triple rice.
<https://zenodo.org/records/21349862>

| File | Size |
|---|---|
| `South and Southeast Asia Paddy Rice 2024.tif` | 470.5 MB |
| `South and Southeast Asia Paddy Rice 2015.tif` | 521.3 MB |
| `India North 2024.tif` (check what it adds; small) | 53.0 MB |

Use: give paddy pixels their kharif irrigation demand in groundwater areas (Pehowa, Jalandhar, Visnagar,
eastern UP and Bihar), where ET above single-kharif pixels misses it. 2015 and 2024 bracket our years.

## 4. Sugarcane (step 6) — 8.7 GB (one zip)

Folder: `data/raw/external/sugarcane_gedi/`
Source: Di Tommaso et al. 2024, ESSD 16, 4931–4947; Zenodo 10.5281/zenodo.10871164, 10 m, 2019–2022.
<https://zenodo.org/records/10871164> → `india_GEDIS2_v1.zip` (8.7 GB).
Use: mark triple / perennial pixels that are sugarcane as irrigated in all seasons (replacing the district
DES share). The authors report over-prediction in Maharashtra, so we check it against DES first.
If 8.7 GB is too much, skip it: the district share from DES already covers most of the gain.

## Later (step 7, not now)

- CoRE terrain, stream-order and catchment-area rasters at each well (from the CoRE stack; Claude will write
  the script).
- A DEM (FABDEM or SRTM 30 m) for the pilot tiles, if CoRE's is not enough.
- GLHYMPS 2.0 permeability (Borealis dataverse, geodatabase): low priority; polygons average ~100 km².

## Total

About 1.5 GB for items 1–3, plus the Pelletier zip; 10 GB with the sugarcane map.
