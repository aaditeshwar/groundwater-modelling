# Which data source serves which purpose, by sub-basin

Kept up to date with every adoption (last change: 30 December 2026). The aim is one source per purpose in every
sub-basin. Where a sub-basin differs, the cell says so and why. KRU = upper Krishna, BHU = upper Bhima, TUU = upper
Tungabhadra. "Target" = something the fit is asked to match; "check" = compared afterwards, not fitted.

## Forcing and structure

| Purpose | Source (rule for every sub-basin) | KRU | BHU | TUU |
|---|---|---|---|---|
| Rain that drives the model | IMD gridded rain (0.25°), per MWS and fortnight | IMD | IMD | IMD |
| Rain in the soil and plant-water run (script 62) | same as the model's rain | IMD | IMD | IMD |
| Runoff | CoRE Stack fortnightly runoff (computed from satellite rain) | CoRE | CoRE | CoRE |
| Runoff scaled to IMD rain (`RO_SCALE`) | runoff × IMD rain ÷ CoRE rain, per MWS and water year, between 0.5 and 4 (adopted 30 Dec) | final fit running (E34a); public page still on step 19 without it | yes (B10) | yes (T10) |
| Evapotranspiration | CoRE Stack fortnightly ET | CoRE | CoRE | CoRE |
| Rainfall class of the regions (rock × rain) | IMD rain (rule from 30 Dec) | IMD in the final fit (E34a, running); **public page still on satellite-rain regions (E30a3)** | IMD (B10) | IMD (T10) |
| Rock type of the regions | CGWB aquifer map (CoRE base layers) | same | same | same |
| MWS outlines, drainage links | CoRE Stack base layers; raster routing (scripts 83, 86) | same | same | same |
| Water-body spread | CoRE Stack LULC water classes | same | same | same |

## Recharge, pumping and use

| Purpose | Source | KRU | BHU | TUU |
|---|---|---|---|---|
| Rain recharge and other-source recharge | CGWB block assessments, scaled by a fitted factor | same | same | same |
| Irrigation pumping | CGWB block extraction; Minor Irrigation Census for wells | same | same | same |
| Homes and animals | Census of India, Livestock Census, standard amounts | same | same | same |
| Industry | CGWB block industrial extraction by built-up share | same | same | same |

## Targets of the fit

| Purpose | Source | KRU | BHU | TUU |
|---|---|---|---|---|
| Open-well and borewell changes (May–Nov, Nov–May, Nov–Jan) | CGWB observation wells (manual), India-WRIS | 399 open, 50 deep | 342 open, 13 deep | 266 open, 40 deep |
| River baseflow at gauges | CWC daily discharge (India-WRIS), Lyne–Hollick baseflow, dam screen | 2–4 gauges, fitted | none usable (all ≥47% dammed) | **not fitted** in the main fit (T10): fitting the 3 Tunga gauges costs the open wells; a gauge-fitted fit (T9) is kept for river questions |
| Drainage prior at large nodes | regression on Krishna-basin gauges, IMD rain, scaled runoff; **all 18 gauges** in the final model (split sets only while choices are settled) | all gauges (E34a) | all gauges (B10) | all gauges (T10) |
| Yearly storage change | GRACE mascons, less reservoirs (CWC bulletins) and soil water (GLDAS); limit on the fit 0.4–1.75 × target | 21.8 mm/yr (limit 9–38) | 20.9 (8.4–36.6) | 38.0 (15.2–66.5); 27.7 with ERA5 soil |

## Checks, not fitted

| Purpose | Source | KRU | BHU | TUU |
|---|---|---|---|---|
| Borewell test set | India-WRIS telemetric deep stations not in the fit | 244–250 stations | 126 | 133–138 |
| November open-well median and share under 1 m | CGWB observation wells | 3.29 m, 9.6% | 3.50 m, 6.9% | 3.92 m, 9.3% |
| Later years (2022–23) | wells held out in time | yes | yes | yes |
| Reservoir storage | CWC weekly bulletins; BharatWater (Hugging Face) | yes | yes (12 reservoirs) | Tungabhadra, Bhadra |
| Soil moisture | GLDAS-2.1, ERA5, SMAP L4 | all three | from the KRU box | own box (GLDAS, ERA5) |
| Modelled river flow | GRRR (Google), CAMELS-IND LSTM | held | held | held |

## River discharge for new basins (India-WRIS has not answered since 29 December)

GUARDIAN was fetched on 30 December (203 stations with discharge, January 2020 to July 2024) and written as daily means per basin; the basin-wide fortnight tables of the Tapi and Cauvery are fetched.

| Source | What | Period | Tapi | Cauvery | Mahanadi |
|---|---|---|---|---|---|
| India-WRIS / CWC | measured daily discharge | to date | not fetched | not fetched | not fetched |
| CAMELS-IND v2.2 (held) | measured daily discharge | 1980–2020 | 1 gauge with a year or more since June 2017 | 13 | 23 |
| GUARDIAN (figshare 10.6084/m9.figshare.27004282; no licence stated) | discharge computed from CWC telemetry levels by rating curve | Jan 2020–Jul 2024 | 7 stations (8 with one the list files under Narmada) | 19 (20) | 22 |
| GRRR, Chuphal–Mishra (held) | modelled | 2015–2026; 1951–2021 | yes | yes | yes |
