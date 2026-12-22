# Groundwater toolkit: assessment of the whole effort and the direction from here (2026-12-20)

Scope: U1 (seasonal water-table state per MWS) and the withdrawal estimates behind U2 and U3, on 40 pilot
tehsils (4,248 MWS; 1,084 wells after merging duplicates; 8,970 seasonal changes, 2017-2024). Errors are RMSE in
metres for the seasonal change in depth to water of shallow-store wells unless stated.

- **Leave-one-tehsil-out (LOO)** stands in for an MWS with no well.
- **Temporal** (fit 2017-21, test 2022-24) stands in for forecasting at a monitored well.

Numbers come from scripts 44-55 and the experiments of 2026-12-20, listed in `PROCESS_FLOW.md` items 7-22.

## 0. The short version

1. **Data sources disagree with each other more than the models do.** CGWB, the MI Census, ET-based blue water,
   SEFT and land-use classes each describe pumping differently, and none of them ranks tehsils the way the wells'
   dry-season falls do. Volumes should therefore come from a crop-water account checked against CGWB, not be
   fitted from wells (section 1).
2. **Wells are not MWS averages.**
   - Wells swing 2-5× what a block-average recharge over a block-average specific yield allows.
   - From wells alone only the product (recharge ÷ Sy) × well amplification is identified, not its parts.
   - We anchor recharge at CGWB and let a per-well factor take the rest (section 3).
3. **Machine learning on the physics beats the physics alone.**
   - A gradient-boosted model fed the process model's outputs (the hybrid) cuts the LOO error from 4.54 to
     3.0-3.5 m.
   - It is the first model to beat a well's own climatology at a monitored well (temporal 2.78 against 3.30 m).
   - It is the U1 engine (section 4).
4. **Some things matter and some don't.**
   - Matter: the starting depth (state dependence), the region's typical amplitude, thickness of the regolith,
     drainage density in the dry season, and paddy.
   - Don't (so far): landscape covariates in the well factor, GloFAS parameters, a pumping-based multiplier on the
     swing, estimated starting depth for unmonitored MWS, reservoir levels.
5. **What we can and cannot promise.**
   - At a monitored well: the seasonal change within about 2.8 m.
   - At an unmonitored MWS: the change within about 3.5 m, the starting depth within about 2 m (median), and a
     depth band right in 56% of cases.
   - Shown well: the monsoon response. Shown poorly: the year-to-year dry-season fall and the deep store.
   - U1 should therefore report changes, bands and flags with a confidence grade, not single depths (section 6).
6. **Next data, in order of expected value:**
   - India-WRIS telemetric wells (monthly), for the dry-season recession.
   - More tehsils of the failing types: semi-arid hard rock with heavy pumping, and deep tube-well alluvium.
   - The sugarcane map (running) and canal-fed paddy.
   - A 30 m DEM, for relative elevation at wells and depth bands.

## 1. The data sources: what agrees, what does not, and what we do about it

### 1.1 Pumping (withdrawals)

| Comparison | Finding | Consequence |
|---|---|---|
| ET-based blue water vs CGWB irrigation extraction (block) | ET is 0.11-0.44× CGWB in most blocks (median ratio 0.41-0.50). Ranks agree: Spearman 0.69 → 0.79 after the paddy requirement was added. | ET gives the **pattern** (where, which season); CGWB gives the **volume**. |
| Paddy | ET cannot see irrigated kharif paddy when the single-kharif reference is itself irrigated (Pehowa 1.6 mm kharif blue against 341 mm/yr CGWB). With the Zhao et al. paddy map: Pehowa 38 → 143, Jalandhar-1 85 → 305 mm. | Paddy requirement kept. It now overshoots CGWB in Ballia (201 vs 140) and Bihar Sharif (189 vs 113), where part of the paddy is canal-fed. Kerala paddy is missing from the map. |
| MI Census pump energy (HP × hours) vs ET demand across MWS | Spearman 0.35 | The within-block spread uses the mean of both. This choice matters at MWS scale. |
| MI Census volume vs CGWB | Implausible in Maharashtra (Baramati 1,909 vs CGWB 120 mm/yr; Daund 822 vs 84) and Visnagar (509 vs 124); low in Pehowa (55 vs 342). | MI is not used for volume. The joint model gives MI a weight of 0 in AP, Karnataka, Maharashtra, Odisha, UP and WB. Weights per state are unreliable with one tehsil per state. |
| MI village schedules (areas) | Pass QA in only 13 states. In Maharashtra 55% of villages repeat one number in three fields. | Schedules are used only in those 13 states. Elsewhere, DES land-use statistics plus satellite areas. |
| MI Census groundwater levels vs observation wells | A median 1.7× deeper (9× in Karnataka hard rock): pumping levels, not the water table. | Not used as the water table. A possible index of deep-store depth. |
| SEFT vs MI Census | SEFT's groundwater rabi area is 1.9× MI well IPU; its tank share of minor irrigation is too high. | SEFT source shares are not used. |
| Any extraction estimate vs the wells' dry-season fall × Sy (16 tehsils) | Spearman −0.29 (MI), −0.48 (CGWB), −0.37 (ET). The largest falls are in low-pumping, shallow-water-table places (Gaurihar, Godda, Ballia). | The dry-season fall there is mostly **natural drainage**, which depends on depth to water. Pumping can be identified only once discharge is modelled, as it now is. |
| Fitted withdrawal weights (joint model) | Unstable between runs: alluvium ET 3.0 / CGWB 0.7 before paddy, ET 0 / CGWB 1.8 after; hard rock ET 1.0-1.5, CGWB 0. They trade off against recharge and discharge. | **Not identified from wells.** Fix withdrawals from crop-water accounting and check against CGWB, rather than fitting them. |
| Pumping as a multiplier on the predicted swing (2026-12-20) | No gain (LOO 4.81-4.99 vs 4.54 m). As an added seasonal swing, pumping terms move the median tehsil only from 3.16 to 3.04 m. | Block- and village-level pumping mostly repeats what the setting already says. Pumping data improves volumes and U2/U3 accounting more than it improves level prediction. |

**Assessment.** The three pumping sources measure different things:
- CGWB: an assessed gross draft per block.
- ET-based blue water: consumptive use on mapped irrigated pixels.
- MI Census: installed capacity × reported hours in 2017-18.

They should not be expected to agree in level, and only partly in rank. The defensible chain is:
1. Crop-water requirement from maps of paddy, sugarcane and other irrigated classes, plus ET.
2. Split by source with the MI scheme shares.
3. Totals checked against CGWB at block level.
4. The wells check the result, but do not set it.

### 1.2 Recharge

- **Wells rise far more than CGWB recharge allows.** CGWB block rainfall recharge over the GEC specific yields
  cannot produce the observed monsoon rises. Unanchored fits push the recharge factor to its bound (3-5×) in most
  regions.
- **The cause is mostly well siting, not a wrong CGWB.** Wells sit where water converges and in the most
  responsive part of the aquifer. With recharge anchored at CGWB (a = 1), the per-well factor carries the excess:
  - alluvial dug wells median 1.7, tube wells 0.6;
  - hard-rock dug wells 0.8, bore wells 0.4;
  - Karera, Mandalgarh and Peesangan wells swing 5-9 m where their MWS can rise about 2 m.
- **CGWB other-source recharge** (canals, tanks, return flow) is small in most MWS (median 3-4 mm per season),
  but large in canal commands (Baramati 150, Pehowa 117, Chittur 108 mm/yr). It is included, net of 0.25 ×
  groundwater irrigation, to avoid counting return flow twice.
- **CoRE deltaG cannot be used.** It is P − runoff − FLDAS ET and misses pumping: rabi deltaG is positive in
  over-exploited Mandalgarh.

### 1.3 Land use and crops

- **LULC net cropped area matches the census net sown area** (median 1.02).
- **Kharif area is 1.3× DES; rabi is 1.46× DES, with a year-to-year correlation of only 0.39.** Rabi is good in
  Rajasthan and Haryana and negative in Bankura, Godda, Kalaburagi and Guntur. The double class there is often not
  a DES rabi crop.
- **The triple class is mostly perennial cover, not a third crop.** It is 11× DES summer area, with no year
  correlation. Three treatments of it in rabi were tested: all in rabi (A), none (B), or a DES-based share. They
  give identical well errors, so the choice is made on crop evidence (DES share by district). The pixel-level
  sugarcane map (running) will replace the district share.
- **Consequence for U2:** the rabi area response to kharif rain should be learned against DES rabi area in
  districts where LULC rabi does not track DES.

### 1.4 Physical parameter products

- **GloFAS v4 LISFLOOD parameters carry no information here.** Groundwater-loss and percolation parameters sit at
  their bounds; one donor parameter set covers Rajasthan to Jharkhand. Not used.
- **Pelletier et al. (2016) regolith/sediment thickness is useful.** Thicker sediment means a smaller swing:
  −0.65 per SD in alluvium, −0.20 in hard rock. It gives the well factor a physical basis and improved the median
  tehsil error (3.29 → 3.07 m).
- **No usable national product gives specific yield or conductivity at MWS scale.** Specific yield stays fixed by
  aquifer sub-type (GEC-2015).

### 1.5 Landscape: drainage density, stream order, terrain, canals, reservoirs

- **Drainage density** (CoRE, already weighted by stream order) acts where physics expects it: in the
  dry-season drainage.
  - As a covariate of the discharge rate (V3), it raised the dry-season tehsil-year anomaly correlation from 0.31
    to 0.38 with no change in overall error.
  - Effect: +0.31 per SD in alluvium (denser drainage, faster drainage of the store), −0.11 in hard rock.
  - It helps Mohol (7.2 → 5.8 m) but hurts Daund and Baramati (2.4 → 4.7, 3.7 → 4.7 m). There, canal seepage and
    sugarcane pumping, not drains, control the dry season.
  - Keep it as an option, together with a canal flag.
- **Number of MWS upstream:** wells in MWS with more upstream area swing less (−0.16 to −0.29 in log A per SD).
  This is the convergence effect.
- **Terrain, stream-order share, forest and canal in the well factor (V2): worse** (4.79 vs 4.54 m). With 40
  tehsils they fit noise. In the gradient-boosted model they rank low in importance, and the canal flag adds
  nothing.
- **CWC reservoir levels: low priority.** A reservoir affects wells through canal releases and seepage, which
  matter in canal commands (Pehowa, Jalandhar, Baramati, Medikonduru). Our largest errors are in hard rock away
  from canals. If used, it should be a yearly canal-release index for MWS with a canal, tested on those tehsils.

### 1.6 Wells

- **Data quality matters as much as model form.**
  - 102 stations were listed under two or three sources and counted as separate wells: 1,045 → 865 physical
    wells in the 27-tehsil set.
  - Dry readings (deeper than the well) and isolated spikes were removed.
  - Together these lowered the well-climatology error 3.41 → 3.22 m and raised the dry-season anomaly correlation
    from 0.16 to 0.32.
- **Rajasthan India-WRIS wells swing 15-25 m between May and November, consistently every year.** They are real,
  and they are why the semi-arid hard-rock tehsils are hardest.
- **Two campaign readings a year say little about the dry-season recession.** The telemetric wells (monthly) are
  the missing data.

## 2. The models: what each step bought

| Step | What it fixed | Evidence |
|---|---|---|
| Season-aware ET calibration, orchards (45) | spurious zaid irrigation | ET-based vs CGWB rank r 0.69 |
| Paddy requirement (45, 09h) | invisible kharif paddy | rank r 0.69 → 0.78 |
| Triple share from DES (45) | triple ≠ third crop | no change against wells; better crop accounting |
| Recharge at CGWB + per-well factor A (53) | wells swing 2-5× the MWS | MWS storage tied to an independent estimate |
| Well QA (49) | wells counted twice, dry readings | climatology 3.41 → 3.22; dry r 0.16 → 0.32 |
| Region level + thickness in A (53, 09g) | a left-out tehsil got no amplitude | Karera 13.0 → 6.3 m; pooled 6.20 → 4.73 m |
| 13 more tehsils | regions dominated by one tehsil | Yavatmal 5.0 → 2.95, Chittur 6.8 → 4.9 m |
| Landscape covariates in A (V2) | — | worse (4.79 m), dropped |
| Drainage density in discharge (V3) | dry-season drainage | dry r 0.31 → 0.38; pooled unchanged |
| Pumping multiplier on the swing | under-predicted amplitude | no gain (4.81-4.99 m) |
| Added seasonal swing (harmonic form) | under-predicted amplitude | LOO 4.54 → 3.72 m; swing ratio 0.58 → 0.95 |
| **Gradient boosting, drivers + process outputs (hybrid)** | nonlinear, interacting effects | LOO 3.47 m; with the observed starting depth 3.03 m; temporal 2.78 m |
| Starting depth estimated for unmonitored MWS | starting depth unknown | estimate within 2.0-2.1 m (median); adds nothing to the hybrid (3.49 vs 3.47 m) |

## 3. What can and cannot be identified

1. **Recharge, specific yield and well amplification.** A level change is recharge ÷ Sy × the well's
   amplification. Wells identify the product and the relative effects (dug vs bore, upstream area, thickness,
   region), not the split. We fix recharge at CGWB, so MWS storage changes are CGWB-consistent and the well factor
   is a siting effect. That is a decision, documented, not a finding.
2. **Withdrawal weights.** These are not identified from wells; they trade off against recharge and discharge.
   Hence crop-water accounting.
3. **Pumping vs natural drainage in the dry season.** These are separable only through state dependence:
   drainage falls as the water table deepens. That is why the starting depth is the single most useful input,
   and why the dry-season anomaly remains weak where the starting depth is unknown.
4. **A well's own idiosyncrasy.** It is the largest single component. Observed starting depth lowers the hybrid
   error from 3.47 to 3.03 m, but terrain and setting cannot predict it (estimated starting depth: 3.49 m). Each
   well carries information that only a measurement gives.

## 4. Where methods work, and why

LOO error of the process model per tehsil rises with how much its wells swing: Spearman 0.78 with the mean
seasonal change, 0.58 with stage of extraction, 0.58 with starting depth.

| Setting | Examples | Process model | Hybrid | Why |
|---|---|---|---|---|
| Humid, shallow water table, moderate pumping | Medikonduru, Balangir, Visnagar, Bihar Sharif, Haidargarh, Ballia, Kanke, Bankura | ≤ 2.5 m | similar or slightly worse | small swings, recharge-driven; physics suffices |
| Vidarbha / Chhattisgarh basalt and basins, UP-MP alluvium | Wardha, Kalmeshwar, Yavatmal, Patan, Arang | 2.5-4 m | 0.5-1 m better | moderate swings; ML fixes amplitude |
| Paddy alluvium, deep tube wells | Pehowa, Jalandhar-1, Visnagar, Baramati | 3-4 m | **worse** (+1 to +2 m) | few wells, long declines, no analogue in training; process model generalises better |
| Semi-arid hard rock with heavy pumping | Mandalgarh, Karera, Peesangan, Asnawar, Bargaon, Sanwer, Ghatiya, Mohol, Challakere | > 5 m | 1-2.4 m better, still 4-6 m | very large swings, local pumping clusters; amplitude learned per region |
| Laterite coast | Chittur, Tirur | 5-7 m | 2 m better | thin aquifers, large swings, paddy not mapped |

Across all settings:
- the model's swing is too small;
- the monsoon response is captured better than the dry-season fall;
- the year-to-year dry-season anomaly is the weakest part.

## 5. Deep wells (2026-12-20)

There are 451 deep-store wells (mostly ABY piezometers) in 34 tehsils, with 2,435 seasonal changes that have a
shallow well in the same tehsil and season.

| Model (LOO tehsil) | RMSE | r | Anomaly r |
|---|---|---|---|
| Process model V1 | 6.80 | 0.17 | −0.04 |
| Hybrid trained on deep wells | 5.25 | 0.63 | 0.16 |
| + predicted shallow change | 5.28 | 0.63 | 0.14 |
| + observed shallow change nearby | 5.20 | 0.64 | 0.22 |
| + observed shallow change + deep starting depth | 5.10 | 0.67 | 0.34 |
| (each deep well's own seasonal mean, in-sample) | 3.70 | — | 0 |

**Feeding the shallow-well output into the deep model does not help much.**
- The predicted shallow change adds nothing: it is built from the same inputs.
- An observed shallow change nearby adds a little to the year-to-year signal (anomaly r 0.16 → 0.22).
- Shallow and deep changes correlate at 0.65 overall, but only 0.2 within a season. They share the seasonal
  cycle, not the year-to-year variation.
- Deep heads respond to pumping from the fractured zone and to regional flow, which the shallow store does not
  show.
- Only 13% of deep readings have a shallow well in the same MWS.

The deep store needs its own drivers:
- tube-well density and pump energy from the MI Census;
- the long-term trend at each deep well (telemetric records);
- leakage tied to the head difference between stores.

For U3 the deep store should be reported as a multi-year trend and an aquifer-capacity margin (depth of the
deepest working wells from MI, less the current depth), not as a seasonal swing.

**First deep-store model on its own drivers** (`56_deep_store.py`, 2026-12-20).
- Data: 329 deep wells in 33 tehsils with a pre-monsoon trend (Theil-Sen, 2010-2024, at least 6 years).
- 35% are declining faster than 0.25 m/yr: 52% in alluvium, 39% in granite-gneiss, 7% in basalt.
- Drivers, correlation with the trend at each well:
  - irrigation demand 0.42;
  - aquifer thickness 0.40 (deep alluvium);
  - CGWB stage of extraction 0.35;
  - share of medium and deep tube wells (MI) 0.28;
  - tube-well pump energy 0.21;
  - dug-well density −0.44 (shallow-water-table areas are not declining).
- Leaving each tehsil out:
  - The trend's rank is predicted (Spearman 0.46), but its size is no better than a median (RMSE 1.28 m/yr),
    because a few wells fall very fast.
  - A **"deep store declining" flag** works: AUC 0.75, against 0.54 for the aquifer-type rate. At p ≥ 0.5 it flags
    a third of wells, and 61% of those are declining.
  - The share of declining wells per tehsil is ranked at Spearman 0.43. Pehowa, Jalandhar-1, Mulbagal, Baghpat
    and Visnagar are correctly high.
  - Missed: Sanwer, Perundurai and Gaurihar (1-4 deep wells each).
- Next for the deep store:
  - India-WRIS monthly records for trends at the deep wells with short campaign records;
  - MI well-depth quartiles for the capacity margin;
  - the head difference to the shallow store for leakage.

## 6. Direction

### 6.1 U1 engine and its outputs

1. **The hybrid is the engine; the process model sits inside it.** The process model supplies MWS storage,
   withdrawals by source and the dry-season state dependence. The gradient-boosted model maps these plus the
   drivers to the observed change. It runs season by season, carrying its own predicted depth forward. Where a
   well exists, the engine starts from (and is re-anchored to) its observations.
2. **Report what is reliable:**
   - **Seasonal change** with a confidence grade (monitored / analogue in training / outside the domain).
   - **Depth band** (< 5, 5-10, 10-20, 20-40, > 40 m), right in 56-57% of cases for unmonitored MWS. It should
     improve with a DEM (relative elevation).
   - **Flags**, informative even where absolute values are uncertain: "typical dug well dry by May", using the
     predicted May depth against the MWS's MI Census dug-well depth (median and quartiles); "post-monsoon
     recovery incomplete" (November depth deeper than last November); "dry-season fall above the region's 80th
     percentile". Each is tested by LOO as a classification (hit rate, false alarms).
   - **Domain of applicability:** distance of the MWS's covariates from the training wells. Outside the domain,
     fall back to the process model (paddy and deep tube-well alluvium, canal commands).
3. **Monotone constraints** where physics fixes the sign: more rain or surplus means a rise; more withdrawal
   means a fall.
4. **Drying flag** (first test, 2026-12-20).
   - **No source carries a "dry" code:** CGWB and India-WRIS leave the reading blank, and ABY writes "NA".
   - **Missing readings are not a sign of drying.** 16% of May readings are missing after a November reading,
     whatever the well's depth (the rate is flat at 11-21% across bins of how close the well comes to its bottom).
   - **Near-dry is observed directly instead:** "May water level within 15% of the well bottom" happens in 18% of
     dug-well dry seasons (2,824 seasons, 696 wells, 36 tehsils).
   - **Leaving each tehsil out:**
     - from setting and season drivers alone: AUC 0.60, and almost no wells flagged;
     - adding the previous November's depth as a share of well depth: AUC 0.77, hit rate 52% at p ≥ 0.5.
   - **So the flag needs the November state.** For an unmonitored MWS that means the engine's own estimate. It also
     needs a better sense of where a dug well sits in the terrain (the DEM covariates, 09l) and the MI dug-well
     depths of the MWS as the well bottom.

**DEM result (2026-12-20, `09l`):**
- Terrain position at the well has almost no relation to depth to water or swing within tehsils. Median
  within-tehsil Spearman with depth: height above the local low 0.03-0.05, topographic position −0.03 to 0.00.
- It adds nothing to any model, leaving each tehsil out:
  - starting depth: 5.65 → 5.73 m; band right 0.57 → 0.56;
  - near-dry flag: AUC 0.60 → 0.57, and 0.77 → 0.75 with the November depth;
  - hybrid change model: 3.47 → 3.49 m, and 3.03 → 3.08 m with the starting depth.
- The coordinates are not coarsely rounded (91-100% finer than a 1-minute grid), but they may still be
  village-level positions.
- More likely, at these scales well depth and swing are set by pumping and well construction, not by 30 m
  terrain.
- The depth band is right in 57% of cases and **within one band in 96%**.

### 6.2 Withdrawals (U2, U3)

5. **Crop-water accounting**, not fitted weights: ET + paddy (canal-fed share removed via the CoRE canal layer) +
   pixel-level sugarcane + orchards, split by source with MI scheme shares, checked against CGWB at block level.
   MI volumes are used only where the village data pass QA.
6. **U2** uses the hybrid's November state and the DES rabi area response (LULC rabi only where it tracks DES).
7. **U3** uses the process model for multi-year storage, the deep-store trend, and the aquifer-capacity margin.

### 6.3 Data, by expected value

| Data | Why | Cost |
|---|---|---|
| India-WRIS telemetric wells (monthly) | dry-season recession; deep-store trends | already downloaded (362k station-months) |
| 2-3 more tehsils each: semi-arid hard rock with heavy pumping (Telangana, Marathwada, north Karnataka); deep tube-well alluvium (Punjab, Haryana, north Gujarat) | the failing types; ML needs analogues | fetch commands as before |
| Sugarcane map at pixel level (09k) | Maharashtra and UP pumping; triple class | running |
| Canal-fed paddy (canal layer × paddy) | overshoot in Ballia and Bihar Sharif | none |
| ~~Copernicus DEM GLO-30 (77 tiles)~~ | tested 2026-12-20: terrain position at wells explains neither depth nor swing (below) | done; kept for MWS relief only |
| ~~Campaign "dry" codes for dug wells~~ | none exist; near-dry (within 15% of bottom) used instead | done |
| CWC reservoir levels | canal-command MWS only | defer |

### 6.4 Stop, or keep only as options

- Landscape covariates in the per-well factor.
- Withdrawal weights per state from MI.
- Multiplicative pumping factors on the swing.
- GloFAS parameters.
- Estimated starting depth as a model input (keep it for the depth band).
- Drainage density in discharge: an option (`K_COV=drainage`) until the canal flag is added.

### 6.5 U1.1: village water balance for communities (version 2, demand first, 2026-12-20)

**Purpose.** A village sees four things, by water year and season:
1. **Rain:** how much fell, how much ran off, how much recharged the aquifer, and how much was held in the soil.
2. **Needs (water consumed):** crops on rain, other vegetation on rain, irrigation consumed by crops, homes and
   animals; plus irrigation water applied but not consumed, which returns to the aquifer or evaporates.
3. **Sources:** rain held in the soil, shallow groundwater (open wells), deep groundwater (borewells, tube wells,
   most piped schemes), and surface water (ponds, tanks, streams, canals). Every need is attributed by rules in an
   editable table.
4. **Groundwater account:** into the aquifer (rain recharge; canals, tanks, return flow, stream seepage), out of it
   (pumping for irrigation; pumping for homes and animals; drainage to streams), and the change in storage.

**Attribution rules** (`config/village_balance_params.csv`, per-village overrides in `config/village_overrides.csv`):

| Need | Sources and default rule | Basis |
|---|---|---|
| Crops and other plants on rain | Rain held in the soil (FLDAS ET, split by the LULC cropped share) | — |
| Irrigation | MI Census source shares of each MWS (dug wells → shallow, tube/bore wells → deep, surface schemes and canals → surface). Groundwater as pumped in the model (CGWB-anchored); consumption from ET (45); the rest is "not consumed". Surface applied = consumption ÷ 0.6 | MI Census 2017-18 |
| Homes | 55 L/person/day + 20% losses. 80% from the piped scheme, pumped from borewells by default. The rest: hand pumps and borewells 75%, open wells 20%, ponds 5%. In Mar-May half of the open-well share moves to borewells | Jal Jeevan Mission coverage (81% of rural households, Oct 2025) and source (about 74% groundwater); NSS 76th round (hand pumps the main rural source) |
| Animals | Cattle and buffalo 67, pigs 22, sheep and goats 7 L/day; +30% in Mar-May. From ponds, tanks and streams: 80% in kharif, 60% in rabi, 40% in summer, each scaled by the water area still present (LULC water classes) and by whether the MWS has enough water area (0.2% of land for the full share). The rest from open wells and borewells, half each | NITI Aayog / ICAR norms; Punjab dairy study (summer +20-40%); pond dependence in dry villages |
| Towns | Over 50 people per ha or 100,000 people: 150 L/day, shown separately, not counted as groundwater pumping | NITI Aayog urban norm |

**Checks** (Konheri, Mohol, thickness-rule run):
- Needs equal sources by construction (16.0 million m³ in an average year).
- The groundwater account closes to a few m³.
- Rain held in the soil (12.6) is less than what plants use from the soil (13.8). The 1.2 million m³ gap is soil
  moisture carried over between seasons plus the difference between FLDAS ET and the CoRE rain, runoff and
  recharge. It is shown as such.

**Caveats**
- The piped scheme's source and the household and livestock shares are assumptions until a CSO replaces them for
  a village.
- Village-level Jal Jeevan Mission data (tap coverage, but not scheme source) is on the JJM dashboard; a
  per-village piped share can be loaded as an override.
- Livestock counts are matched for 14-100% of villages per tehsil; the rest are filled per person and flagged.

## 7. Variations tested on 2026-12-20 (afternoon), and decisions

Every test leaves whole tehsils out unless stated. Details and numbers: PROCESS_FLOW item 24.

| Variation | Result | Decision |
|---|---|---|
| Shallow/deep rule (never varied before). The original rule put all 131 ABY dug wells in the deep store | Process model, all wells: 5.39 → 5.19 m (thickness rule), 5.21 (50 m), 5.29 (ABY by type); 5.59 (20 m). ABY dug wells 5.51 → 4.34 m. The hybrid is unchanged (4.04-4.06 m): it takes well type and depth as inputs | **Adopt the thickness rule**: deep only below the weathered zone. It matters for MWS storage terms (U1.1, U3), not for well-level U1 skill |
| Season-by-season U1 engine carrying its own state | Unmonitored shallow wells: median depth error 2.07 m, band within one 97%; drifts only from 1.9 m to 2.8 m over 15 seasons. A fixed estimate drifts to 4.5 m | **Adopt as the U1 engine** (`58_u1_engine.py`) |
| Monotone constraints in the hybrid | 3.47 → 3.45 m | **Adopt** |
| Fall back to the process model outside the training domain | No gain (3.51-3.55 m); distance from other tehsils does not predict where the hybrid loses | Drop |
| Added seasonal swing, with region intercepts | 3.72 → 3.67 m; pumping terms add little | Fallback form only |
| Near-dry flag without a well | AUC 0.55 at a well; tehsil-year share Spearman 0.13 using MI dug-well depths | **Issue only with a measured November level** (AUC 0.77) |
| DEM terrain position at wells | No gain anywhere | Display only |
| Shallow-well change as input to the deep model | Little (anomaly r 0.16 → 0.22) | Deep store on its own drivers: "declining" flag AUC 0.75 |
| Telemetric wells | 51 stations. In granite the dry-season fall grows with depth: pumping-driven, not drainage | Use as evidence against too-large natural drainage in rabi (see the U1.1 seasonal figure) |
| Canal-fed paddy (CoRE canal flag) | The flag barely covers Ballia and Bihar Sharif; no change | Needs DES irrigated rice area |
| Cap paddy at the MI kharif irrigated share | Ballia closer to CGWB, Pehowa halved; ranks 0.80 → 0.76 | Not adopted |
| Sugarcane map (triple class share in rabi) | Tehsil shares vs DES district shares Spearman 0.66; groundwater use vs CGWB unchanged (0.80); cane on double pixels is already counted through its ET | Adopted as the triple-share source (`TRIPLE_RABI=cane`); well test in `gw-var/SC_d50` |
| Sugarcane map in the joint model | No change against wells (5.21 vs 5.23 m); MI state weights swing between near-identical runs | Keep (crop accounting) |
| Withdrawal weights fixed by accounting (`WEIGHTS=cgwb` or `et`) | Shallow wells: fitted 4.54, fixed CGWB 4.51, fixed ET 4.52 m; temporal 4.08 / 3.95 / 4.11 m; bore wells worse by median tehsil | **Adopt `WEIGHTS=cgwb`**: no loss, ~20 fewer unidentified parameters |
| Village balances, 39 tehsils | Homes and animals 2-57% of groundwater pumping (mostly 5-15%); towns separated; livestock gaps filled per person | Ready for review with CSOs; check the town threshold in Ballia |

**What the U1 engine can promise now** (shallow store, tehsil left out):
- **Monitored MWS:** seasonal depth within about 1.6 m (median); depth band right 67%.
- **Unmonitored MWS:** within about 2.1 m (median), band right 58% and within one band 97%, for at least 15 seasons.
- **Deep store without a well:** a decline flag only.
- **Near-dry dug wells:** only where a November level is measured.

**Village balances (U1.1)** rest on the MWS storage terms of the process model. These should use the thickness
rule from the next rebuild.

**A caveat on the seasonal village view.** The model attributes most of the rabi drawdown to natural drainage to
streams (Konheri: 0.65 against 0.51 million m³ pumped in an average year). The telemetric wells suggest that
pumping drives more of it in hard rock. Before village sheets go to communities, the discharge term should be
checked against the telemetric recession.

**Recommended configuration for the next rebuild:**
- `DEEP_RULE=thick`;
- `WEIGHTS=cgwb`;
- `TRIPLE_RABI=cane`;
- recharge anchored at CGWB with the region-level well factor;
- the hybrid with monotone constraints as the U1 engine (`58`);
- `56` for the deep-store decline flag;
- `57` for village balances.

The thickness rule and the fixed weights were tested separately, not together. One combined run (about 45 minutes)
confirms they add up.
