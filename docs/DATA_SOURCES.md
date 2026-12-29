# Which data source serves which purpose, by sub-basin

Kept up to date with every adoption (last change: 29 December 2026). The aim is one source per purpose in every
sub-basin. Where a sub-basin differs, the cell says so and why. KRU = upper Krishna, BHU = upper Bhima, TUU = upper
Tungabhadra. "Target" = something the fit is asked to match; "check" = compared afterwards, not fitted.

## Forcing and structure

| Purpose | Source (rule for every sub-basin) | KRU | BHU | TUU |
|---|---|---|---|---|
| Rain that drives the model | IMD gridded rain (0.25°), per MWS and fortnight | IMD | IMD | IMD |
| Rain in the soil and plant-water run (script 62) | same as the model's rain | IMD | IMD | IMD |
| Runoff | CoRE Stack fortnightly runoff (computed from satellite rain) | CoRE | CoRE | CoRE |
| Runoff scaled to IMD rain (`RO_SCALE`) | under test: runoff × IMD rain ÷ CoRE rain, per MWS and water year | not yet | not yet | not yet |
| Evapotranspiration | CoRE Stack fortnightly ET | CoRE | CoRE | CoRE |
| Rainfall class of the regions (rock × rain) | IMD rain (proposed rule) | **satellite rain** (test E31a on IMD: gain 35.7–37.4, limit 35) | **IMD** from B7 (29 Dec); was satellite rain | IMD |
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
| River baseflow at gauges | CWC daily discharge (India-WRIS), Lyne–Hollick baseflow, dam screen | 2–4 gauges | none usable (all ≥47% dammed) | 3 Tunga gauges (T4) or none (T6) |
| Drainage prior at large nodes | regression on Krishna-basin gauges, IMD rain | trained without KRU's fit gauges | same prior training as KRU | **differs by test**: without the Tunga gauges (T4) or with them (T6) |
| Prior training set, final model | under test: all gauges of the basin, once choices are settled | `_allg` built | `_allg` built | `_allg` built |
| Yearly storage change | GRACE mascons, less reservoirs (CWC bulletins) and soil water (GLDAS) | 21.8 mm/yr | 20.9 | 38.0 (27.7 with ERA5 soil) |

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

| Source | What | Period | Tapi | Cauvery | Mahanadi |
|---|---|---|---|---|---|
| India-WRIS / CWC | measured daily discharge | to date | not fetched | not fetched | not fetched |
| CAMELS-IND v2.2 (held) | measured daily discharge | 1980–2020 | 1 gauge with a year or more since June 2017 | 13 | 23 |
| GUARDIAN (figshare 10.6084/m9.figshare.27004282) | discharge from CWC telemetry levels by rating curve, about 210 stations | 2020 onward | to be checked | to be checked | to be checked |
| GRRR, Chuphal–Mishra (held) | modelled | 2015–2026; 1951–2021 | yes | yes | yes |
