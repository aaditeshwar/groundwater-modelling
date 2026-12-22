# SEFT irrigation-source estimates against the MI Census 2017-18

> **Where this fits.** This checks one supporting tool, SEFT, against the MI Census 2017-18 and proposes changes to SEFT's rules (PROCESS_FLOW §7). Throughout, "census" means the MI Census 2017-18. The overall flow, the dataset names used here, and the other documents are in [PROCESS_FLOW.md](PROCESS_FLOW.md). "MI Census 2017-18" always means the 6th Minor Irrigation Census (Ministry of Jal Shakti, reference year 2017-18), in two parts: the *scheme files* (one row per well or surface scheme) and the *village schedules* (one row per village). The Population Census 2011 is not used as data.

Updated 18 Dec 2026 with the census village schedules and all 61 districts in the SEFT cache (250 tehsils, 221 matched to a census block). The first version covered 7 tehsils in Pune and Godda.

Scripts: `41_mi6_village_schedule.py` (census), `50_seft_vs_mi6.py` (comparison). Data: `data/processed/seft_vs_mi6_tehsil.csv`, `seft_vs_mi6_state.csv`, `mi6_village_qa.csv`.

## Main findings

1. **Census areas can't be trusted everywhere.** State totals of the village schedules were set against Land Use Statistics 2017-18. Net irrigated area agrees within ±50% in 13 states: AR, CG, HP, HR, JK, KL, MG, MP, OD, PJ, RJ, SK, UK. Elsewhere it is far off: Maharashtra 3.7×, Jharkhand 3.9×, Karnataka 1.9×, West Bengal 0.34×, Gujarat 0.47×.
   - In Maharashtra 55% of villages report the same figure for net sown, net irrigated and gross irrigated area.
   - In 43% of Maharashtra villages, minor-irrigation IPU exceeds gross irrigated area by more than 20%. That can't happen if both are right.
   - Area comparisons in these "doubtful" states say more about the census than about SEFT.
   - The census is still the reference for **irrigation source and well counts**, as planned.
2. **Groundwater area: SEFT is about 1.9× the census per hectare.** The two units don't cover the same land: a SEFT tehsil (MWS by main tehsil) is a median 1.46× the census block's geographical area. So ratios are compared per hectare of each side's own area.
   - All 218 tehsils: SEFT groundwater rabi area per ha is a median 1.89× the census dug + tube-well rabi IPU per ha.
   - In the "usable" states the median is 1.81× (MP 1.30, RJ 1.62, CG 2.19, OD 20.2 on 6 tehsils).
   - Without the area correction the median is 2.62×, close to the 2.5× of the first version, which had no area correction.
3. **Groundwater share among minor irrigation: SEFT is lower than the census, not higher.** Over 221 tehsils, SEFT's `gw_w / (gw_w + tank_w)` is a median 0.15 below the census share of wells in minor-irrigation rabi IPU (MAD 0.12). It is 0.10 below in the usable states. SEFT gives tanks too much of the minor-irrigation area, as the first version found in Daund.
4. **Canals.** The census canal proxy is rabi gross irrigated area minus minor-irrigation rabi IPU, floored at 0 per tehsil. SEFT's canal area per ha is a median 0.90× of it (122 tehsils with a non-zero proxy). The spread is wide: MP 0.47, UP 0.30, RJ 4.8, AP 3.4. The proxy is weakest where the schedules are doubtful; in 44% of Maharashtra's 110 tehsils it is zero because the schedule's rabi irrigated area is below the minor-irrigation IPU.
5. **Non-kharif area.** SEFT's non-kharif cropped area (`f_crop × irr_share`) per ha is a median 2.8× the census rabi gross irrigated area (2.1× in usable states). The two measures differ: SEFT's includes residual-moisture cropping (`resid_w`), so this ratio is expected to be above 1.

## Pilot tehsils

| Tehsil | Census block | SEFT/census area | SEFT non-kharif (ha) | Census rabi GIA (ha) | SEFT gw (ha) | Census wells rabi IPU (ha) | gw ratio per ha | SEFT canal (ha) | Census canal proxy (ha) | SEFT gw share | Census gw share | Census areas |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Baramati | BARAMATI | 1.53 | 68,131 | 3,744 | 34,547 | 59,061 | 0.38 | 20,390 | 0 | 0.86 | 0.87 | doubtful |
| Daund | DAUND | 1.64 | 75,038 | 3,634 | 36,358 | 7,228 | 3.07 | 22,506 | 0 | 0.70 | 1.00 | doubtful |
| Warud | WARUD | 1.44 | 29,769 | 7,006 | 21,451 | 12,438 | 1.20 | 970 | 0 | 0.77 | 0.94 | doubtful |
| Asnawar | ASNAWAR | 6.23 | 72,331 | 10,440 | 48,816 | 9,882 | 0.79 | 2,624 | 0 | 0.72 | 0.96 | usable |
| Karera (Bhilwara) | KRERA | 1.93 | 18,064 | 5,223 | 13,816 | 5,132 | 1.40 | 832 | 91 | 0.80 | 1.00 | usable |
| Mulbagal | MULBAGAL | 1.17 | 49,830 | 3,194 | 34,213 | 1,535 | 19.1 | 1,997 | 1,659 | 0.76 | 1.00 | doubtful |
| Balangir | BALANGIR | 5.73 | 158,771 | 1,430 | 85,813 | 1,217 | 12.3 | 19,156 | 76 | 0.82 | 0.98 | usable |
| Karwi | KARVI | 4.90 | 142,216 | 27,891 | 96,469 | 10,502 | 1.88 | 24,466 | 16,880 | 0.93 | 1.00 | doubtful |
| Gaurihar | GAURIHAR | 1.32 | 77,258 | 10,843 | 28,027 | 2,397 | 8.87 | 9,569 | 8,446 | 0.94 | 1.00 | usable |
| Godda | GODDA | 2.36 | 20,660 | 474 | 1,462 | 193 | 3.21 | 3,895 | 16 | 0.87 | 0.49 | doubtful |
| Mahagama | MAHAGAMA | 1.01 | 12,962 | 1,207 | 664 | 674 | 0.97 | 4,701 | 0 | 0.85 | 0.66 | doubtful |

Ballia (UP) did not match a census block by name. Baramati shows the Maharashtra problem: the schedule's rabi irrigated area (3,744 ha over 116 villages) is far below the scheme IPU (59,061 ha).

## By state (medians over tehsils)

| State | Tehsils | Census NIA / LUS | Census areas | SEFT/census area | Non-kharif per ha | gw per ha | Canal per ha | gw share, SEFT − census |
|---|---|---|---|---|---|---|---|---|
| Andhra Pradesh | 30 | 1.10 | doubtful | 1.54 | 7.94 | 3.12 | 3.36 | −0.18 |
| Chhattisgarh | 1 | 0.71 | usable | 2.83 | 5.69 | 2.19 | – | −0.36 |
| Gujarat | 4 | 0.47 | doubtful | 1.27 | 4.12 | 1.46 | 19.0 | −0.23 |
| Jharkhand | 29 | 3.93 | doubtful | 1.48 | 15.6 | 5.68 | 9.41 | +0.11 |
| Karnataka | 2 | 1.90 | doubtful | 1.44 | 13.1 | 11.2 | 1.03 | −0.18 |
| Madhya Pradesh | 15 | 0.88 | usable | 2.19 | 1.48 | 1.30 | 0.47 | −0.10 |
| Maharashtra | 110 | 3.73 | doubtful | 1.34 | 2.04 | 1.33 | 0.57 | −0.23 |
| Odisha | 6 | 1.29 | usable | 6.01 | 17.1 | 20.2 | 1.80 | +0.16 |
| Rajasthan | 14 | 1.04 | usable | 1.36 | 1.91 | 1.62 | 4.76 | −0.11 |
| Tamil Nadu | 2 | 1.55 | doubtful | 2.22 | 4.26 | 0.24 | – | −0.41 |
| Uttar Pradesh | 7 | 1.00 | doubtful | 2.34 | 2.21 | 1.00 | 0.30 | −0.07 |
| West Bengal | 1 | 0.34 | doubtful | 18.6 | 8.11 | 374 | – | +0.67 |

Andhra Pradesh, Telangana and Uttar Pradesh pass the Land Use Statistics check but are marked doubtful because 21–39% of their villages report minor-irrigation IPU above gross irrigated area.

## What this changes in the suggested rules

| Helper | First version (7 tehsils) | Now (221 tehsils) |
|---|---|---|
| `gw_w` / `gw_plaus` | gw share too high; source share from census | gw share is **too low** among minor irrigation (median −0.15); take the well share of minor irrigation from the census, not from the stage-of-extraction ramp |
| `tank_irrigable` | exclude reservoirs and rivers | still holds: tanks take too much of minor irrigation almost everywhere |
| total groundwater area | SEFT 2.5× census | 1.9× per hectare; part of the earlier gap was area mismatch. Still too high: scale with well density (wells in use per 100 ha of non-kharif area, in `seft_vs_mi6_tehsil.csv`) |
| `canal_w` | set from village schedules | the schedule-based canal proxy is usable only in the 13 "usable" states; there SEFT's canal area per ha is a median 0.90× the proxy, with a wide spread |

## Still to do

- Village-level comparison in the pilot tehsils, once CoRE village names and MWS overlaps are fetched (`08_fetch_core_villages.py` on your computer, then `43_mi6_to_core_villages.py`). That removes the tehsil-versus-block area mismatch.
- For the doubtful states, use the scheme files (IPU, well counts) and drop the schedule's area figures.
