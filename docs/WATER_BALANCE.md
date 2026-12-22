# The micro-watershed water balance: identity, terms and what the data can say (2026-12-20)

This document starts the work from the balance itself, as agreed on 2026-12-20. Each micro-watershed (MWS) has
a supply side and a demand side. Some terms are known from data, some only bounded, and some unknown. The task
is to estimate the unknowns while obeying conservation of mass and physical limits, and to split supply and
demand between the water stores. The earlier work (PROCESS_FLOW items 1-26) is reused here as evidence on
individual terms, not as separate models.

Scope: rural MWS only, where crops + trees + shrubs are at least 60% of land and built-up at most 15%
(`61_rural_mws.py`). That keeps 3,980 of the 4,248 pilot MWS.

## 1. Stores and the time step

Four stores per MWS, in mm over the MWS area. The time step is three seasons per water year, matching the
CGWB/India-WRIS campaigns: K = Jun-Oct, R = Nov-Feb, Z = Mar-May.

| Store | Symbol | What it holds | Capacity |
|---|---|---|---|
| Soil moisture | Θ | water in the root zone | available water capacity (CoRE `soil_type`) × root depth by cover |
| Surface water bodies | V | ponds, tanks, check dams, reservoirs within the MWS | not measured; water-spread area by season from LULC water classes |
| Shallow aquifer | S1 | weathered zone (hard rock) or upper alluvium; tapped by dug wells | Sy1 × weathered/upper thickness (Pelletier) |
| Deep aquifer | S2 | fractured rock (hard rock); in alluvium one store with S1 | Sy2 × depth to the deepest working wells (MI Census) |

## 2. The identity, per MWS and season

Land surface:

    P = Qr + I                                                     (rain becomes runoff or infiltration)

Soil:

    ΔΘ = I + Airr − ETcrop,soil − ETtree,soil − ETshrub − Rrain − Rret

Surface water bodies:

    ΔV = Cin − Eopen − Rswb − Aswb − Spill
    Cin = share of (Qr + Qin) captured; Aswb = abstraction for irrigation and animals

Shallow aquifer:

    ΔS1 = Rrain + Rret + Rswb + Rcanal + Rchannel − W1 − ETtree,gw − D − L + Lat1

Deep aquifer (hard rock):

    ΔS2 = L − W2 + Lat2

Streams leaving the MWS:

    Qout = Qr + Qin − Cin − Rchannel + D + Spill

Withdrawals by store and use:

    W1 + W2 + Aswb + Acanal = irrigation applied (Airr) + homes + animals + industry
    W1 = W1,irr + W1,homes + W1,animals + W1,ind     (likewise W2)

Plants consume blue water from irrigation: ETcrop = ETcrop,green + ETcrop,blue, with ETcrop,blue drawn from
Airr. The rest of Airr either returns to the aquifer (Rret) or adds to soil storage.

**Physical limits.**
- Every store stays between empty and its capacity.
- Θ ≤ AWC × root depth.
- S1 cannot fall below the base of the weathered zone. Wells then dry; this is what the near-dry flag reports.
- 0 ≤ D ≤ (shallow-depth recession × Sy). The bound comes from the telemetric wells, whose recession also
  contains pumping.
- ETtree,gw > 0 only when Θ is near wilting and the water table is within root reach.
- Every flow is non-negative except lateral flows (Lat) and leakage (L).

## 3. Every term: status, source and how it can be bounded

**Known**: measured or estimated directly, with an error range.

| Term | Source | Error / caveat | Script |
|---|---|---|---|
| P rain | CoRE fortnightly precipitation per MWS | gauge-satellite merge; a few % | 07 |
| Qin inflow from upstream MWS | CoRE runoff routed on the MWS connectivity graph | inherits runoff error | 49 (`qin`) |
| ET by land cover (crops by class, trees, orchards, other) | CoRE 30 m MOD16 AET, monthly, by LULC class (`act4d_et_pilots`) | MOD16 under-states irrigated ET; seasonal calibration (45) | 09c, 45 |
| Land cover and cropping per year, water-spread by season | CoRE LULC v4 `lulc_vector` | triple class ≠ third crop (54); cane map (09k) | 08c, 54 |
| Homes (rural) | Census 2011 population × 55 L/day + 20% | 2011 counts; town units separated | 61, 57 |
| Animals | CoRE livestock by village × NITI/ICAR norms | 14-100% of villages matched; rest filled per person | 61, 57 |
| Soil capacity | CoRE `soil_type` available water capacity (mm/m) | coarse soil map | 08b |
| Well levels | CGWB, ABY, India-WRIS campaigns; 51 telemetric stations | wells are not MWS averages (well factor A) | 49, 53 |

**Bounded**: a prior and physical limits, not a measurement.

| Term | Prior | Limits | Evidence so far |
|---|---|---|---|
| Qr runoff | CoRE runoff | 0 ≤ Qr ≤ P | not checked against gauges yet |
| Rrain rain recharge | CGWB block rainfall recharge spread by surplus | 0 ≤ Rrain ≤ P − Qr − ETsoil | wells alone cannot split recharge from Sy (item 16); anchored at CGWB |
| Airr irrigation applied, by source | CGWB irrigation extraction; MI Census source shares; ET-based consumption | consumption ≤ applied | ET-based is 0.4-0.5× CGWB; ranks agree 0.80 (items 8, 20); fixed weights cost nothing (item 24) |
| Rret return flow | GEC-2015 fraction of applied | 0.1-0.4 of applied | fixed by season (49) |
| Rswb, Rcanal tank and canal seepage | CGWB "other sources" recharge | ≥ 0 | small except canal commands (item 18) |
| Industry | CGWB total minus irrigation minus domestic extraction, by block | ≥ 0; small in rural MWS | not yet used |
| D drainage to streams | function of depth to water (k, d0) | ≤ recession × Sy (telemetric) | the split of the dry-season fall depends on the well rule (item 26) |
| ETtree,gw | 0 | ≤ tree ET; only when soil is dry and the water table is shallow | not modelled yet |
| ΔΘ soil storage | soil bucket | 0 ≤ Θ ≤ AWC × root depth | FLDAS ET over Konheri exceeds rain held in soil by 1.2 million m³/yr: a closure gap |

**Unknown**: estimated from the balance, with an interval.

| Term | What constrains it |
|---|---|
| Lat1, Lat2 lateral aquifer flow | Darcy with head differences (DEM − depth to water) and transmissivity; T is unknown (prior by aquifer type) |
| L leakage shallow ↔ deep | head difference between stores; deep wells where present |
| ΔS1, ΔS2 where no wells | the balance itself; neighbouring wells via the U1 engine |
| Sy1, Sy2 | prior by aquifer sub-type (GEC-2015); not separable from recharge using wells alone |
| ΔV, Cin, Spill surface water bodies | LULC water-spread area by season gives where water persists, not the volume |
| Pumping beyond the priors | wells, once drainage is bounded (the CAP run raised alluvium pumping to 2.4× CGWB) |

## 4. What the next steps do

1. **Split ET by cover** and assign each part to a store (soil, shallow aquifer, irrigation sources, open water).
2. **Audit:** compute the residual of the soil and groundwater identities per MWS-season with the known and prior
   terms only, before any fitting. Flag where they cannot close within the stated errors.
3. **Identifiability:** for each unknown, list which data bound it and how tightly.
4. **Solve** the balance as a constrained estimation, with intervals; then test closure and skill leaving tehsils
   out; then rebuild the village sheets from the closed terms.

## Evaporation by cover (step 3, `scripts/62_et_by_cover.py`)

Median over the 4,248 pilot MWS, mm a year over the MWS: crops 430, orchards 5, trees 41, other 49 (total 589);
rain 778, runoff 109, CGWB-based rain recharge 50. Trees took nothing from groundwater under the 6 m reach rule.

Open water. MOD16 does not model it: its "other" class gives about 0.2 x PET whatever its water share
(0.19 where water is under 5% of the class, 0.20 where over 40%), where open water would give about PET.
So open-water evaporation is added: E_open = (1.05 x PET - AET_other) x water-spread share, by season
(kharif: k + kr + krz water classes, rabi: kr + krz, summer: krz). Median 5.9 mm a year, 90th percentile 52 mm.
It is drawn from the surface water bodies. Nothing is counted twice, because MOD16 gave those pixels land-like AET.

## Closure audit (step 4, `scripts/63_closure_audit.py`)

Outputs: `data/processed/closure_audit_mws.csv.gz` (per MWS, year and well span, with flag_gw),
`closure_audit_blocks.csv`. Numbers below are for the rural MWS, combined setup (3,980 at first; 4,018 after the Bhilwara fix below).

**Soil.** Median ET 670 mm a year; 73 mm of it (11%) cannot be met from soil plus estimated irrigation (the gap),
while 150 mm infiltrates beyond the soil's capacity (spill) against a CGWB-based recharge of 63 mm.
The gap exceeds 10% of ET in 56% of MWS and spill exceeds the recharge prior in 75%.
Spill falls in the monsoon and the gap in the dry seasons, so the root-zone store (AWC x root depth) is too small
to carry monsoon water into rabi, or dry-season ET comes from a source the bucket lacks (groundwater by roots,
unrecorded irrigation). Hard rock and sedimentary terrain show it most (spill 135-314 mm vs recharge 52-63 mm);
alluvium least (spill 117 vs recharge 140).
Meaning: in hard rock, CGWB recharge is probably low relative to what leaves the root zone, or runoff is under-stated.

**Shallow groundwater, 574 MWS with wells (4,906 MWS-spans).** Residual = storage change from wells minus known
inflows and outflows; it must equal lateral flow minus drainage minus leakage.
- Monsoon (May to Nov): closes in 52%; in 48% wells rise more than known inflows allow (median +67 mm in alluvium,
  +8 to +18 mm in hard rock): canal or tank seepage, or recharge, is missing or under-stated.
- Dry seasons (Nov to May): closes in 38%; in 50% wells fall faster than pumping plus the maximum drainage allows
  (median -180 mm alluvium, -46 to -88 mm hard rock and sedimentary): pumping under-stated (as wells already said,
  2.4x CGWB in alluvium) or specific yield too high; 12% the other way.

**CGWB irrigation volume in dropped MWS.** Over all blocks, dropped MWS hold 4.7% of the CGWB-based volume and
3.7% of the cropped area, so the share-out already removes about their cropped share (kept MWS would gain about 1%
if rescaled; left as is). Block level (138 blocks with dropped MWS): median 7.8% of volume vs 8.3% of cropped area.

**Bhilwara fix.** CoRE `lulc_vector` leaves plantation_area blank (not 0) for a third of Bhilwara's MWS in every
year (no other district). Summing the classes made the land total blank, so 38 MWS in Kotri, Asind, Mandalgarh,
Mandal and Badnor were dropped as having no land use. Blanks now count as 0 (61); all 38 are kept (4,018 in all).

## What the data can pin down (step 5, `scripts/64_identifiability.py`, `data/processed/identifiability.csv`)

The wells give one number per MWS and span: the change in shallow storage, dS1 = -dh x Sy. In each span several
unknowns enter that one number, so the data pin a **combination**; a part is separable only where a prior or a
physical bound does the splitting.

| Unknown | What constrains it | How tightly (median, mm per span or factor) | Identifiable as |
|---|---|---|---|
| Storage change S1 | wells (584 rural MWS; 81% have one well only) | sampling error 10-100 mm (granite 20, basalt 34, alluvium 100) plus Sy error of similar size; the change itself is 25-190 mm | measured where wells exist, with error about half its size; elsewhere only from the model |
| Pumping W | CGWB share-out, MI Census, ET-based demand | the two independent estimates (MI vs CGWB) differ by a factor of 2.1-3.1 (IQR half-width); MI higher in basalt and schist, lower in alluvium, granite, sedimentary | not separable from drainage in the dry season; the sum W + D - lateral is what wells give |
| Drainage D | telemetric recession x Sy (upper bound), wells | 0 to 20-30 mm (hard rock) or 0 to 68-144 mm (basalt, alluvium) per dry season | bounded; within the bound, only through the pumping prior |
| Rain recharge | CGWB block value; soil spill below the root zone | spill / CGWB: 0.9 in alluvium, 2.3-5.6 in hard rock and sedimentary (IQR factor 1.4-2.0) | anchored at CGWB; the extra spill is either more recharge or interflow to streams, which wells alone cannot tell apart (needs stream gauges) |
| Seepage from tanks and canals | monsoon well rise beyond known inflows; LULC water spread | missing inflow median 67 mm (alluvium), 8-20 mm (basalt, granite); positive in 43-61% of MWS-years | identifiable in the monsoon where wells exist, as the monsoon residual; spread to MWS without wells by water spread |
| Lateral flow | DEM gradient x transmissivity | not separable from drainage or seepage; expected small (a few mm in the fitted model) | only through the transmissivity prior |
| Leakage to the deep store | deep wells (221 rural MWS) | deep-well changes | weakly, where deep wells exist |
| Industry | CGWB industrial extraction | 2.0% of extraction in the 129 pilot blocks; above 5% in 8 blocks (Kashipur 50%, Thanesar 29%, Indore Urban 18%, Kamtee 17%) | taken as known from CGWB; negligible outside a few blocks |
| Soil storage, root depth | MOD16 ET against rain held in the soil | root depth x 1: dry-season gap 67 mm, spill 140 mm; x 1.5: 35, 109; x 2.5: 9, 85 | the dry-season ET is met only with about 2.5x the assumed root depth (or an equivalent store under the root zone) |

Consequences for step 6: (i) report pumping and drainage as a sum with an interval, the split following the pumping
prior; (ii) fit seepage per region from the monsoon residual, bounded by physical seepage rates; (iii) keep recharge
at CGWB and report the extra spill as "recharge or interflow"; (iv) root depth 2.5x, so the soil closes.

## Closed-balance fit (step 6, `CLOSED=1` in 49/53, run `gw-var/CLOSED`)

Setup: the combined setup (thickness rule, CGWB weights, cane map) plus, in the shallow store,
- seepage from tanks and canals = s x water-spread share x days, s fitted per region, bounded 0-30 mm/day;
- tree uptake from groundwater (62; zero almost everywhere with the 6 m reach);
- industrial pumping from CGWB (2% of extraction; median 0 mm, 90th percentile 0.6 mm a year), deep store in hard rock;
- recharge timing from soil spill with root depth x 2.5; amount anchored at CGWB;
- drainage capped by the telemetric recession.
Intervals: 40 parameter draws from the fit's Gauss-Newton covariance (`closed_balance_intervals.csv.gz`,
p10/p50/p90 per MWS x year x season). They cover parameter uncertainty only, not the fixed inputs.

Rural MWS, median mm a year (combined setup → closed):
pumping W1 39 → 47, drainage 53 → 32, seepage 0 → 14, leakage to the deep store 20 → 41, deep-store change 0 → +13.

What the fit says:
- **Seepage runs to its bound (24-29 mm/day) in the three driest regions** (alluvium, granite, sedimentary, P < 750
  mm). Monsoon well rises there exceed what tank and canal seepage can plausibly supply over the mapped water spread.
  Either the water spread misses canals and field channels, or the wells sit near recharge points (a well effect, not
  an MWS one).
- **MI weights went to 0** in every state but Rajasthan (0.13) and Gujarat (0.02); ET-based 0.01 (alluvium) and 0.18
  (hard rock); CGWB 1.05 and 1.17. With the balance closed, the wells prefer CGWB-shaped pumping, about 1.1x CGWB.
- **Leakage doubles and the deep store gains 13 mm a year in hard rock**, which contradicts the deep wells (35% decline
  faster than 0.25 m a year). Leakage is not identified by the shallow wells; it needs the deep wells weighted
  fully, or the deep-store trend as a constraint.
- Intervals are usable in hard rock (pumping ±6 mm, drainage ±11 mm, seepage ±2 mm a year, p10-p90 half-widths) but
  not in alluvium, where transmissivity draws make lateral flow and storage intervals hundreds of mm wide.

## Use-case evaluation, combined setup vs closed balance (step 7, `scripts/66_usecase_eval.py`, `usecase_eval.csv`)

Each tehsil left out where a model is fitted.

| Use | Measure | Combined | Closed |
|---|---|---|---|
| U1 | process model, all wells, RMSE / median tehsil (m) | 5.16 / 3.60 | 5.22 / 3.92 |
| U1 | process model, dug wells | 4.57 / 3.45 | 4.68 / 3.53 |
| U1 | process model, bore, tube, piezometer | 6.35 / 4.93 | 6.33 / 4.89 |
| U1 | hybrid, monitored well (start depth known), RMSE | 3.82 | 3.79 |
| U1 | hybrid, unmonitored MWS, RMSE / median tehsil | 4.05 / 3.04 | 4.06 / 3.04 |
| U1.1 | MWS storage change vs wells, median abs. residual (mm), May-Nov / Nov-May | 58 / 50 | 91 / 73 |
| U1.1 | Konheri: rain-fed ET vs rain held in the soil (million m³ a year) | 13.8 vs 12.6 (does not close) | 10.7 vs 12.3 (closes) |
| U2 | rabi area anomaly vs kharif rain (Spearman, tehsil-years) | 0.30 | 0.30 |
| U2 | rabi area anomaly vs modelled kharif storage gain | 0.17 | 0.20 |
| U2 | rabi area anomaly vs observed well rise (benchmark) | 0.31 | 0.31 |
| U3 | dry-season tehsil-year anomaly r, shallow wells | 0.15 | 0.08 |
| U3 | dry-season fall after a dry monsoon (27 tehsil-years), anomaly r | -0.41 | -0.31 |

**Reading.** Closing the balance fixes the accounting (soil closes, every term has a source and a bound, volumes per
store are physically consistent) but does not improve prediction at wells or of year-to-year change:
- U1: the hybrid is unchanged (it learns the well-level response from the drivers either way); the process model is
  slightly worse by median tehsil.
- U1.1: the closed run's storage changes agree less with the wells, because seepage and leakage now carry part of
  the swing that the per-well factor carried before.
- U2: modelled storage gain ranks rabi response a little better than before, but still worse than kharif rain alone;
  the observed well rise is barely better than rain (0.31 vs 0.30). Rabi area responds to rain about as much as to
  groundwater.
- U3: neither run gets the year-to-year dry-season fall; after a dry monsoon both point the wrong way. The missing
  piece is year-varying pumping (farmers pump more after a poor monsoon), which no current input carries: CGWB and MI
  are fixed in time, and ET-based demand follows the crop area, which shrinks in dry years.

## Village sheets on the closed balance (step 8)

`57_village_balance.py` v3 reads the closed run: crops, trees and shrubs on rain from the MOD16 soil buckets, trees
topping up from groundwater, ponds evaporation, tank and canal seepage into the aquifer, industry out of it.
Konheri (Mohol), 2017-24 average, million m³ a year: rain 15.1 → runoff 1.5, recharge 1.2, soil 12.3; crops use 9.0,
trees 0.16, shrubs and grass 1.5; 1.6 passes below the roots. Groundwater: pumping 2.4 (was 2.0), drainage 0.01
(was 0.23), seepage from tanks 0.09. Figure: `docs/figures/konheri_closed_balance.png`.

## Second closed run: homes and animals, year-varying pumping, deep trend (2026-12-21, run `gw-var/CLOSED2`)

Switches on top of `CLOSED=1`: `HOMES=1` (67: groundwater for homes and animals per MWS as a known withdrawal),
`PUMP_YEAR=1` (dry-season pumping × exp(-e × (kharif rain ratio - 1)), e fitted per region), `DEEP_TREND=1` (each
region's modelled deep-store trend held to its deep wells' median 2010-24 pre-monsoon trend; the left-out tehsil's
deep wells are excluded in its test).

Homes and animals (67): median 3.6 mm a year for homes and 1.5 for animals over the MWS, 4.6 from groundwater (90th
percentile 15). Against CGWB block domestic extraction (which includes towns and rural supply schemes) ours is 0.31
of it at the median block (IQR 0.11-0.72); the norms are kept, CGWB's figure as an upper check.

Rural MWS, median mm a year (CLOSED → CLOSED2): seepage 14 → 9, drainage 32 → 39, leakage 41 → 37, homes and
animals 0 → 5, deep-store change +13 → +3. Pumping response e: near 0 in wetter regions (0.05-0.25), 1.6-2.0 (the
bound) in the semi-arid hard-rock and sedimentary regions.

| Use | Measure | Combined | Closed | Closed 2 |
|---|---|---|---|---|
| U1 | process model, all wells, RMSE / median tehsil (m) | 5.16 / 3.60 | 5.22 / 3.92 | 5.20 / 3.86 |
| U1 | hybrid, unmonitored MWS, RMSE / median tehsil | 4.05 / 3.04 | 4.06 / 3.04 | 4.07 / 3.07 |
| U1 | hybrid, monitored well | 3.82 | 3.79 | 3.80 |
| U1.1 | MWS storage change vs wells, median abs. residual (mm), May-Nov / Nov-May | 58 / 50 | 91 / 73 | 90 / 71 |
| U2 | rabi area anomaly vs modelled kharif storage gain | 0.17 | 0.20 | 0.19 |
| U3 | dry-season tehsil-year anomaly r | 0.15 | 0.08 | 0.05 |
| U3 | dry-season fall after a dry monsoon, anomaly r (27 tehsil-years) | -0.41 | -0.31 | -0.49 |
| U3 | deep-store trend by tehsil, Spearman (39 tehsils) | 0.41 | 0.47 | 0.51 |
| U3 | deep-store trend, median model minus wells (m/yr) | +0.22 | -0.11 | +0.02 |

**Deep trend: fixed.** The constraint removes the bias (+0.02 m a year) and gives the best tehsil ranking (0.51),
with no loss elsewhere.

**Year-varying pumping: does not help, and the wells say why.** Over shallow wells (anomalies within each well):
- the dry-season fall is almost unrelated to that year's kharif rain (Spearman 0.06);
- it is strongly related to the monsoon rise just before it (-0.43): the higher the water table came up, the more
  it falls back. The dry-season fall is mostly recession from the post-monsoon level (drainage, spreading), not a
  pumping response to the monsoon.
- The combined setup had the dry-season fall following rain (+0.29), the wrong way; the year-varying pumping brings
  that to -0.07, closer to the wells, but the anomaly itself still is not reproduced.
So for U3 what matters is getting the monsoon rise right (monsoon tehsil-year anomaly r 0.45 for shallow wells) and
the recession that follows from it; for monitored wells the observed post-monsoon level carries most of it.

## Seepage at its bound (open item 5)

Where the fit put seepage at 24-29 mm/day (alluvium, granite and sedimentary with under 750 mm rain), the unexplained
monsoon well rise (closure audit, median 31 mm against 9 elsewhere) sits in a few tehsils: Tonk (298 mm), Mandalgarh
(214, 127), Peesangan (181), Jalandhar-1 (154), Haidargarh (126); Karera, Bargaon and the granite parts are near 0-40.
Within those regions it does not follow the LULC water spread (Spearman 0.08), the canal flag (-0.08) or CGWB other
recharge (0.06); it follows paddy share weakly (0.21). The water spread is no smaller there (0.7% of the MWS, as
elsewhere), and CGWB's own other recharge (canals, tanks, return flow) there is 0.5 mm a year against 4.6 elsewhere.

Reading: the term labelled seepage is absorbing (a) a specific yield of 0.12 that is likely too high for the older,
semi-arid alluvium of Tonk and Ajmer (GEC-2015 gives 0.06-0.16 for alluvium by texture; at 0.06 the required inflow
halves), (b) canal and paddy-field seepage in canal commands (Jalandhar, Haidargarh) that CGWB's block figures do not
show, and (c) wells in these semi-arid tehsils that swing as much as their MWS (well factor 0.97 against 0.67).
CGWB's canal and tank recharge already enters the model through "other recharge"; the fitted seepage is on top of it.
Next: take Sy per assessment unit from the GWRA annexures where states publish it, and let Sy1 vary within the GEC
range by region in alluvium; keep seepage bounded at 10 mm/day once that is done.

## Third closed run: specific yield from CGWB norms, seepage capped (2026-12-21, run `gw-var/CLOSED3`)

**What the CGWB PDFs we have give** (state reports 2023-25, national reports and appendices, 17 pilot states):
- Specific yield: not per assessment unit. Every state report carries the GEC-2015 norms table by major aquifer
  (recommended, minimum, maximum; e.g. Rajasthan 2025 Table 2.1). Alluvium: younger 10% (8-12), gravel/aeolian/valley
  fill 16% (12-20), older 6% (4-8); hard rock weathered zones 1.5-3%. CoRE's aquifer_vector gives each MWS's share of
  the 14 principal aquifers but not the major aquifer, so `68_sy_norms.py` area-weights the norms for hard rock, and
  alluvium's value is fitted per region within 4-20% (`SY_NORMS=1`).
- Recharge by source (canals, surface-water irrigation, groundwater irrigation, tanks and ponds, conservation
  structures): per unit only for Punjab 2024 (block), Madhya Pradesh (district) and Maharashtra 2025 (by watershed,
  which does not map to our blocks without watershed boundaries).
- Command and non-command sub-units: tables in Bihar 2025, Gujarat 2024, Madhya Pradesh, Odisha, Kerala (not yet used).
- In-storage resources: method only, no per-unit numbers, in both state and national reports (needs IN-GRES or NAQUIM).

**Check against CGWB's recharge by source.** Where it is given, our non-rain inflows (CGWB other recharge net of
groundwater-irrigation return + fitted seepage + channel seepage) exceed CGWB's canals + tanks + conservation
structures: Indore 68 vs 8 mm a year, Ujjain 90 vs 9, Adampur (Punjab) 73 vs 32; Chhatarpur 41 vs 45 agrees. The extra
inflow the model needed was not canal or tank seepage as CGWB counts it, which pointed to specific yield.

**Fitted alluvium specific yield** (effective, i.e. specific yield over the well factor, which the wells cannot
separate): 0.041 in the drier alluvium (P < 750 mm; CGWB older alluvium 4-8%), 0.063 at 750-1000 mm, 0.101 above
1000 mm (younger alluvium 10%). With it, seepage in dry alluvium falls from 11.5 to 3.1 mm/day of water spread (cap
10); rural MWS medians (CLOSED2 → CLOSED3): seepage 9 → 7 mm a year, drainage 39 → 29, pumping 51 → 48.

| Use | Measure | Combined | Closed 2 | Closed 3 |
|---|---|---|---|---|
| U1 | process model, all wells, RMSE / median tehsil (m) | 5.16 / 3.60 | 5.20 / 3.86 | **5.13** / 3.82 |
| U1 | process, bore/tube/piezometer, median tehsil | 4.93 | 4.89 | **4.68** |
| U1 | hybrid, unmonitored MWS, RMSE / median tehsil | 4.05 / 3.04 | 4.07 / 3.07 | **4.03 / 3.02** |
| U1.1 | MWS storage change vs wells, median abs. residual (mm), May-Nov / Nov-May | 58 / 50 | 90 / 71 | 85 / 66 |
| U2 | rabi area anomaly vs modelled kharif storage gain | 0.17 | 0.19 | 0.17 |
| U3 | dry-season tehsil-year anomaly r | 0.15 | 0.05 | 0.12 |
| U3 | deep-store trend by tehsil, Spearman / median bias (m/yr) | 0.41 / +0.22 | 0.51 / +0.02 | 0.49 / -0.03 |

The first run where the closed balance is at least as good as the combined setup on U1 (best pooled process error and
best hybrid), with the deep-trend gain kept. U2 and U3 year-to-year skill remain low.

## Reset to observed levels and the unexplained residual (`69_reset_residuals.py`)

The fitted model is re-run with each MWS reset to its wells' median level at the start of every monsoon (May) and
dry season (November). Residual = storage change the wells show (change / well factor × Sy) minus the modelled change;
`reset_residuals_mws.csv` per MWS, year, span and store.

- Resetting barely changes the shallow residual (median |residual| 62 → 64 mm May-Nov, 48 → 46 mm Nov-May): the
  errors are not drift carried from year to year, they recur each season.
- Deep store: residuals around 400 mm in both spans: the model does not reproduce deep-well swings (deep wells swing
  metres where the fitted deep store, Sy2 near its 0.05 bound, moves little). Left out of the attribution.
- Shallow, dry season: median residual -11 mm (wells lose about 11 mm more than the model each dry season).

Attribution of the dry-season shallow residual (2,475 MWS-years, 37 tehsils; OLS, 90% tehsil-bootstrap intervals;
negative = a missing draw):

| Term | Coefficient | 90% interval | Reading |
|---|---|---|---|
| industry (mm) | +0.59 | -0.60 to +2.74 | no sign of an under-counted industrial draw (that would give about -1); MWS with the most industry have a *smaller* missing draw (-6 vs -11 mm) |
| homes and animals (mm) | +0.29 | -0.83 to +1.11 | none |
| modelled irrigation pumping (mm) | +0.16 | +0.04 to +0.29 | where the model pumps most, wells fall about 16% less than it says: pumping (or its return flow) slightly over-stated there |
| kharif rain ratio | -29 | -49 to -4 | after a wetter monsoon the wells fall more than the model: recession from a higher level is under-modelled (as in the anomaly analysis) |
| hard rock (vs alluvium) | +23 | +2 to +44 | the missing draw is in alluvium |
| paddy, canal, well depth, stage of extraction | small | span 0 | none |

So the unexplained dry-season loss is mostly an alluvium recession problem (bigger after wet monsoons), not industry.
Industry stays as CGWB's block figure; the residual is kept as a reported "unexplained" term per MWS.

## Fourth closed run: recession and semi-confined deep store (2026-12-21, run `gw-var/CLOSED4`)

Switches added: `RECESSION=1` (drainage ∝ (d₀ − d₁)^β, β fitted 1-3; dry-season cap doubled) and `SEMI=1` (deep
storage coefficient down to 0.0003, prior 0.003; a share f of shallow-assigned pumping drawn from the deep store in
hard rock; deep wells at full weight). Why: the reset residual grew after wet monsoons (recession under-modelled), and
deep wells swing ±2.4 m a season where the model's deep store moved ±0.3-0.6 m.

Fitted: β 1.02-1.52; deep storage coefficient 0.001-0.003 in six of 12 hard-rock regions; f 0.4-0.99 in basalt.
Rural MWS medians (CLOSED3 → CLOSED4), mm a year: pumping from S₁ 44 → 9, from S₂ 4 → 27, drainage 29 → 54,
leakage 35 → 44, seepage 7 → 9.

Results: best U1 of all runs (5.09 m pooled, 3.56 m median tehsil, dug wells 4.45 m; temporal 4.62 m); deep-store
residual 400 → 30-48 mm; the rain effect in the dry-season residual gone (−29 → −5 mm per unit rain ratio, interval
spans 0); level forecast reset one season ahead 5.58 m (free 9.60, persistence 6.85, climatology 6.84). Lost: the
deep-trend bias returns to +0.29 m/yr (rank 0.34), since a small storage coefficient for the seasonal swing also
amplifies the long-term trend. U2, U3 year-to-year unchanged (low). Full ladder: `BALANCE_METHODOLOGY.md` §10.

## Harmonic description of well series (2026-12-21)

2,990 telemetric wells with 3+ years of monthly data (median s.d. of depth 3.2 m): median share of variance explained
by a linear trend 0.13; + annual harmonic 0.48; + semi-annual 0.52; with a separate level and annual amplitude per
water year 0.91. Campaign wells (8,324 well-spans with 3+ years): RMSE of seasonal change, zero change 5.98 m; the
well's own mean change in other years (climatology) 3.96 m; process model with the tehsil left out 5.15 m; year-to-year
anomaly s.d. 3.97 m, predicted by the process model with r = 0.13. Reading in `BALANCE_METHODOLOGY.md` §8.


## Harmonic targets and covariates on k: tested, not adopted (2026-12-21, runs `gw-var/H1`, `H2`, `KD`, `KU`)

All single changes on CLOSED4, scored with each tehsil left out against the raw May/November readings (`66`,
`usecase_eval_kcov.csv`):

| Run | All wells / median tehsil (m) | Dug wells | Hybrid, unmonitored | Closure Nov-May (mm) | Dry-season anomaly r | Deep-trend bias / rank |
|---|---|---|---|---|---|---|
| CLOSED4 | 5.09 / 3.56 | 4.45 | 4.03 | 65 | 0.09 | +0.29 / 0.34 |
| KD (k × drainage density) | 5.11 / 3.57 | 4.46 | 4.04 | 63 | 0.07 | +0.22 / 0.38 |
| KU (k × GloFAS UZTC) | 5.09 / 3.58 | 4.46 | 4.02 | 64 | 0.09 | +0.23 / 0.30 |
| H1 (harmonic targets) | 5.37 / 3.74 | 4.99 | 4.03 | 177 | 0.09 | +0.09 / 0.38 |

- Harmonic targets (`70`, one cosine per well, a level and half-swing per water year): the fitted May and November
  depths shrink the mean May-to-November swing from 3.98 to 2.13 m, because the cosine puts the deepest level in
  April; the joint fit then learns small swings (well factor median 0.64 → 0.28). Two harmonics fit only 1,045 wells.
- Covariates on k: the largest change in any tehsil 0.25 m; Mohol 4.63 / 4.73 / 4.65 m.
- Per-region leave-one-tehsil-out (`closed4_region_loo.csv`): skill against zero change does not rise with tehsils or
  wells per region (Spearman −0.33 for both).
- Adjacency (`09e`): median 2 neighbours per pilot MWS, shared boundaries a median 36% of the perimeter; lateral flow
  median 3.5 mm a year.


## Deep storage, finer regions, transmissivity priors, canal-weighted recharge (2026-12-22, runs DS, FR, TP, CR)

Single changes on CLOSED4, tehsil left out (`usecase_eval_dsfr.csv`, `usecase_eval_tpcr.csv`):

| Run | All wells / median tehsil (m) | Bore, tube, piezometer | Closure May-Nov / Nov-May (mm) | Dry-season anomaly r | Deep-trend bias / rank |
|---|---|---|---|---|---|
| CLOSED4 | 5.09 / 3.56 | 6.38 | 84 / 65 | 0.09 | +0.29 / 0.34 |
| DS elastic + drained deep storage | **5.02** / 3.56 | **6.20** | **81** / 64 | 0.12 | +0.23 / 0.21 |
| FR regions split by thickness (23) | 5.15 / 3.59 | 6.55 | 84 / 65 | **0.14** | +0.31 / 0.34 |
| TP transmissivity priors (CGWB reports) | 5.08 / 3.57 | 6.35 | 82 / **63** | 0.09 | +0.22 / 0.34 |
| CR other recharge to canal MWS (×4) | 5.08 / 3.58 | 6.32 | 83 / 64 | 0.09 | **+0.20 / 0.36** |

DS drained storage coefficient sd2 exceeds the elastic sy2 in 10 of 12 hard-rock regions (often 0.05-0.08).
| CLOSED5 = DS + TP + CR (new default) | **5.01** / 3.63 | 6.20 | 83 / 65 | 0.11 | **+0.17** / 0.27 |
