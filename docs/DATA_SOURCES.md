# Which data source serves which purpose, by sub-basin

Kept up to date with every adoption (last change: 30 December 2026). The same tables are printed in Appendix B of the methodology report. The aim is one source per purpose in every
sub-basin. Where a sub-basin differs, the cell says so and why. KRU = upper Krishna, BHU = upper Bhima, TUU = upper
Tungabhadra. "Target" = something the fit is asked to match; "check" = compared afterwards, not fitted.

## Rain: the order of choices, and what each sub-basin uses

Rule (30 December 2026). For any sub-basin the rain source is tried in this order, and the first that holds up is used for every use of rain in that sub-basin (the model's rain, the soil and plant-water run, the rainfall classes of the regions, the drainage prior, and the scaling of runoff):

1. IMD gridded rain (0.25°), read at each MWS centre by interpolating between the four surrounding grid points.
2. Other ways of reading the same IMD grid: the nearest grid point instead of interpolating, and grid points judged faulty left out (script 79, `method=nearest`, `mask=`).
3. CoRE Stack rain (JAXA satellite product).

Why an order is needed: IMD's grid is built from rain gauges and is right in the Western Ghats, where CoRE rain is two to three times too low. But east of the Ghats in southern Karnataka the IMD grid is too wet: at Channarayapatna it gives 1,265 mm a year over 2018 to 2024 against a normal of 693 mm (CGWB taluk report) and 813 mm from CoRE, and the grid points nearest Hassan and Channarayapatna are wet in IMD's product itself, so choice 2 does not remove it.

| Sub-basin | Choice in use | Tried and why it was or was not kept |
|---|---|---|
| Upper Krishna (KRU) | 1, IMD interpolated | IMD and CoRE agree east of 75°E (ratio 0.9 to 1.06); IMD far higher only in the Ghats belt, as gauges show. Choice 2 changes little outside the crest. |
| Upper Bhima (BHU) | 1, IMD interpolated | No Ghats belt of weight; IMD and CoRE close. |
| Upper Tungabhadra (TUU) | 1, IMD interpolated (**under check**) | IMD is 1.2 to 1.35 times CoRE around Davangere, well east of the Ghats; not yet checked against measured taluk rain. Choice 2 leaves this unchanged. |
| Upper Tapi (TAU) | 1, IMD interpolated | Median yearly rain 875 mm (IMD) against 839 (CoRE); no steep gradient. |
| Upper Cauvery (CAU) | **3, CoRE rain (test running)** | Choice 1: IMD 1.4 to 1.8 times CoRE across the plateau, a wet island at 12.75°N 76.5–76.75°E. Choice 2 (nearest point, those two points left out) fixes the eastern edge (ratio 1.81 to 1.15) but Hassan and Channarayapatna get wetter (1,731 and 1,310 mm). With CoRE rain the runoff is not scaled and the Krishna prior trained on CoRE rain is loaded. Known cost: CoRE rain is too low in the Ghats part. |
| Upper Mahanadi (MAU) | 1, IMD interpolated (to be checked when its setup ends) | |

## Upper Tapi (first sub-basin outside the Krishna)

| Purpose | Upper Tapi (TAU) |
|---|---|
| Rain, runoff, ET, regions | as the rule: IMD rain (choice 1), CoRE runoff scaled, CoRE ET, regions on IMD rain |
| CGWB recharge and extraction | block volumes; the table has no area for Madhya Pradesh blocks, so the block area of the assessment-unit layer is used there (`AREA_FILL=1`; 14 of 52 blocks) |
| Wells (target) | 168 open wells; none read in November 2023 or 2024 |
| River baseflow | GUARDIAN, 7 stations matched; **none usable** (two impossible flows; Burhanpur 98% above dams); no gauge fitted |
| Drainage prior | the Krishna model (18 gauges, IMD rain, scaled runoff) loaded; all 682 node-seasons inside its training range |
| Yearly storage change | GRACE less soil water (GLDAS): +4.0 mm/yr (ERA5 −4.3); no reservoir taken out (Hatnur lies outside); limit an absolute band, target ± 15 mm/yr |
| Borewell test set | 11 telemetric stations, 32 changes; no skill, cards withheld |
| November open-well median, share under 1 m | 5.8 m, 4.7% |

## Forcing and structure

| Purpose | Source (rule for every sub-basin) | KRU | BHU | TUU |
|---|---|---|---|---|
| Rain that drives the model | IMD gridded rain (0.25°), per MWS and fortnight | IMD | IMD | IMD |
| Rain in the soil and plant-water run (script 62) | same as the model's rain | IMD | IMD | IMD |
| Runoff | CoRE Stack fortnightly runoff (computed from satellite rain) | CoRE | CoRE | CoRE |
| Runoff scaled to IMD rain (`RO_SCALE`) | runoff × IMD rain ÷ CoRE rain, per MWS and water year, between 0.5 and 4 (adopted 30 Dec) | yes (E34a3, adopted 30 Dec; outputs and page being redone) | yes (B10) | yes (T10) |
| Evapotranspiration | CoRE Stack fortnightly ET | CoRE | CoRE | CoRE |
| Rainfall class of the regions (rock × rain) | IMD rain (rule from 30 Dec) | IMD (E34a3; page being redone from E30a3) | IMD (B10) | IMD (T10) |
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
| Drainage prior at large nodes | regression on Krishna-basin gauges, IMD rain, scaled runoff; **all 18 gauges** in the final model (split sets only while choices are settled) | all gauges (E34a3) | all gauges (B10_3) | all gauges (T10_1) |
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
