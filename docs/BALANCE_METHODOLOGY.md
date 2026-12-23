# A closed seasonal water balance for rural micro-watersheds: methodology

Version 3, 2026-12-21. Full description of the method, with notation, equations, estimation at each step and the
reasons for each choice. How to run it: `BALANCE_PROCESS_FLOW.md`. Term tables, audits and run-by-run results:
`WATER_BALANCE.md`. Equations are written in LaTeX (`$…$`, `$$…$$`); the figures are embedded from `docs/figures/`.
A typeset copy is `BALANCE_METHODOLOGY.pdf` (pandoc + XeLaTeX).

---

## 1. Purpose and approach

Rural communities and the organisations that work with them (CSOs, gram panchayats) plan water use per micro-
watershed (MWS, typically 1,000-3,000 ha) and per village. They need four things (use-cases):

| | Use-case | What is estimated |
|---|---|---|
| U1 | Water table | depth to water in the shallow and deep aquifer, per MWS and season, where no well exists |
| U1.1 | Village water balance | where each village's water comes from and goes, by use and by store, per season |
| U2 | Rabi crop choice | groundwater available after the monsoon, as a guide to the rabi crop area it can carry |
| U3 | Drought | how the dry season and the deep store respond to a poor monsoon and to years of pumping |

The method is a **closed water balance**: every flow into and out of each store of an MWS is accounted for, each
season, subject to conservation of mass and physical limits. Terms are first classed as known (measured, with an
error), bounded (a prior and a physical limit) or unknown. The unknowns are then estimated only as far as the data
constrain them, by fitting a process model to well levels; what the data cannot separate is reported as a sum or an
interval. Machine learning is used only on top, to correct well-level predictions; it never estimates a balance term.

The method was arrived at in steps; each step and its measured gain is in §10 and `WATER_BALANCE.md`.

## 2. Units of analysis

**Rural MWS.** An MWS is kept if, on the 2017-24 mean of CoRE land use (30 m), cropland + trees + shrubs ≥ 60% of
land and built-up ≤ 15%. Of the 4,248 MWS in the 40 pilot tehsils, 4,018 are kept (200 dropped as built-up, 30 as not
vegetated). *Why:* the uses below are those of farm and forest land; towns have piped supply, sewage and imports that
need another account. CGWB block volumes are shared over all MWS of a block, kept or not, so dropped MWS take their
share with them (dropped MWS hold 4.7% of the block irrigation volume and 3.7% of the cropped area; no rescaling).

**Villages** are attached to MWS by overlap area. A village is a town if it has more than 50 people per hectare or more
than 100,000 people; towns are left out of rural demand.

**Time.** Water years $y = 2017,\dots,2024$ (June to May), each in three seasons $s \in \{K, R, Z\}$: kharif (Jun-Oct, 153
days), rabi (Nov-Feb, 120 days) and summer (Mar-May, 92 days). *Why:* the well campaigns are in May (pre-monsoon) and
November (post-monsoon), so a seasonal step matches the observations; a monthly step would need monthly pumping, which
no source gives.

## 3. Stores, flows and notation

Figure 1 shows the stores and flows. All flows are in mm over the MWS area per season (1 mm over 1 ha = 10 m³).
Index $i$ = MWS, $y$ = water year, $s$ = season; $\Delta t_s$ = days in season $s$.

![Stores (soil, surface water, shallow and deep aquifer) and flows of a rural MWS.](figures/fig_cross_section.png)

### 3.1 Stores

| Symbol | Store | State variable |
|---|---|---|
| $\theta$ | soil root zone | water held, mm; capacity $\theta_{\max} = \mathrm{AWC}\cdot z_{\mathrm{root}}\cdot r$ ($r = 2.5$, §4.2) |
| $V$ | tanks, ponds, rivers | water-spread share $\omega$ of the MWS, from land use |
| $S_1$ | shallow aquifer (weathered zone, dug wells) | depth to water $d_1$ (m); $\Delta S_1 = -1000\,S_{y1}\,\Delta d_1$ |
| $S_2$ | deep aquifer (fractured rock, bore and tube wells), hard rock only | head depth $d_2$ (m); $\Delta S_2 = -1000\,S_{y2}\,\Delta d_2$ |

In alluvium $S_1$ and $S_2$ are one unconfined store ($d_2 = d_1$).

### 3.2 Flows

| Symbol | Flow | Class | Source |
|---|---|---|---|
| $P$ | rain | known | CoRE (IMD-based), fortnightly |
| $Q$ | surface runoff | known | CoRE hydrology |
| $ET_c, ET_o, ET_t, ET_x$ | evapotranspiration of crops, orchards, trees, shrubs and other land | known | MOD16 at 30 m by land-use class (CoRE), calibrated |
| $E_w$ | open-water evaporation | bounded | $(1.05\,PET - ET_{\mathrm{other}})\,\omega$ |
| $I_c$ | irrigation applied to crops | bounded | the pumping and surface sources below |
| $R_r$ | rain recharge to $S_1$ | bounded | CGWB block rain recharge $\times a$; timing from soil spill |
| $R_o$ | recharge from other sources (canals, tanks, structures, surface-irrigation return) | bounded | CGWB block "other" recharge minus 0.25 × CGWB groundwater irrigation (that return is $R_{ret}$) |
| $R_{ch}$ | seepage from streams entering from upstream | bounded | $b_{ch}\,Q_{in}$, $b_{ch} = 0.05$ |
| $R_s$ | seepage from tanks and canals beyond $R_o$ | unknown (fitted) | $s\,\omega\,\Delta t_s$ |
| $R_{ret}$ | return flow of pumped irrigation | bounded | $\rho_s W$, $\rho = 0.30$ (K), 0.20 (R, Z) |
| $W_1, W_2$ | irrigation pumping from $S_1$, $S_2$ | bounded | three estimates, weighted (§5) |
| $W_{d1}, W_{d2}$ | homes and animals from $S_1$, $S_2$ | known (norms) | §4.4 |
| $W_{ind}$ | industrial pumping | bounded | CGWB block industrial extraction × built-up share |
| $U_t$ | tree uptake from $S_1$ | bounded | soil-bucket shortfall where $d_1 \le 6$ m |
| $D$ | drainage from $S_1$ to streams (baseflow) | unknown (fitted, bounded) | §3.3 |
| $L$ | leakage from $S_1$ to $S_2$ | unknown (fitted) | §3.3 |
| $F$ | lateral groundwater flow from neighbouring MWS | unknown (fitted) | §3.3 |

### 3.3 Equations

**Land surface and soil** (monthly, per cover $k \in$ {crops, orchards, trees, other}; $m$ = month). With
infiltration $I_m = P_m - Q_m$ and irrigation $Irr_{k,m}$:

$$\theta_{k,m+1} = \min\!\big(\theta_{k,m} + I_m + Irr_{k,m} - ET^{soil}_{k,m},\ \theta_{\max,k}\big),\qquad
ET^{soil}_{k,m} \le \theta_{k,m} + I_m + Irr_{k,m}$$

$$X_{k,m} = \max\!\big(\theta_{k,m} + I_m + Irr_{k,m} - ET^{soil}_{k,m} - \theta_{\max,k},\ 0\big)\quad\text{(spill below the roots)}$$

$$G_{k,m} = ET_{k,m} - ET^{soil}_{k,m} - Irr_{k,m}\quad\text{(gap; for trees met from } S_1 \text{ as } U_t \text{ where } d_1 \le 6\text{ m)}$$

**Shallow aquifer** (season $s$ of year $y$; all terms mm over the MWS):

$$\Delta S_1 = R_r + R_o + R_{ch} + R_s + R_{ret} - W_1 - W_{d1} - W_{ind,1} - U_t - D - L + F$$

**Deep aquifer** (hard rock):

$$\Delta S_2 = L - W_2 - W_{d2} - W_{ind,2}$$

**Year-on-year recurrence.** The state is carried from season to season and from year to year:

$$d_1(y, s{+}1) = d_1(y, s) - \frac{\Delta S_1(y, s)}{1000\,S_{y1}},\qquad
d_2(y, s{+}1) = d_2(y, s) - \frac{\Delta S_2(y, s)}{1000\,S_{y2}}$$

with $(y, Z){+}1 = (y{+}1, K)$; $d_1(2017, K) = d_2(2017, K)$ = the MWS's first observed May level (median of its wells;
class median where there is none), clipped to $0 \le d_1 \le 200$ m, $0 \le d_2 \le 300$ m.

The fluxes that depend on the state make this a nonlinear recurrence.

*Drainage (baseflow)*, with the cap applied in R and Z only:

$$D = \min\!\Big(k\,S_{y1}\,1000\,\max(d_0 - d_1, 0)^{\beta},\ \ \gamma\,v_{rec}\,S_{y1}\,1000\,\Delta t_s\Big)$$

*Leakage* (hard rock; mm per m of head difference per season):

$$L = c\,(d_2 - d_1)$$

*Lateral flow* (Darcy between neighbouring MWS $j$ of MWS $i$; head $H = z_{DEM} - d_1$):

$$F_i = \frac{1000}{A_i}\sum_{j \in \mathcal{N}(i)} \sqrt{T_i T_j}\;\kappa_{ij}\,(H_j - H_i)\,\Delta t_s,\qquad
\kappa_{ij} = \frac{\ell_{ij}}{\delta_{ij}}$$

where $\ell_{ij}$ is the length of the shared boundary and $\delta_{ij}$ the distance between centroids (both from the
MWS polygons, `09e`), $T$ the transmissivity (m²/day) of each MWS's region and $A_i$ the MWS area.

*Recharge and seepage:*

$$R_r = a\,R^{CGWB}_i\,\phi_{i,y,s},\qquad \phi = \frac{\text{soil spill } X \text{ in } (y,s)}{\text{mean yearly spill}},\qquad
R_s = s\,\omega_{i,y,s}\,\Delta t_s$$

with $\omega$ from the LULC water classes (K: k+kr+krz, R: kr+krz, Z: krz).

*Pumping:*

$$W = \big(\lambda_{CGWB} W^{CGWB} + \lambda_{ET} W^{ET} + \lambda_{MI} W^{MI}\big)\,f_y,\qquad
f_y = \exp\!\Big(-e\,\big(P_{K,y}/\bar P_K - 1\big)\Big)\ \text{in R and Z (clipped 0.5–2)}$$

split into $W_1, W_2$ by the MI well-type shares, then a share $f$ of $W_1$ moved to $W_2$ in hard rock.

Here $k$ (per season), $d_0$ (m), $\beta$, $c$, $T$, $a$, $s$, $e$, $\lambda$, $f$, $S_{y1}$ (alluvium) and $S_{y2}$ are
parameters (§6); $v_{rec}$ is the median dry-season recession rate of the telemetric wells in the aquifer type
(m/month; 0.16–0.48) and $\gamma = 1$ or 2 (§6).

**Which terms are constant and which are not.** No flow is a fitted constant. $D$, $L$ and $F$ are functions of the
state (depths, heads), so they change every season and every year with the water table; what is fixed per region is
only the coefficient that turns a head into a flow ($k, d_0, \beta$ for $D$; $c$ for $L$; $T$ for $F$). Within a region
$k$ can also vary with a covariate (drainage density, or GloFAS's upper-zone time constant; `K_COV`, §7).

**Observation equation.** A well sits at a point; the balance gives the MWS mean. The well's seasonal change is
modelled as the MWS change scaled by a well factor:

$$\Delta h_w(y, \text{span}) = A_w\,\Delta d_{i(w)}(y, \text{span}),\qquad \text{span} \in \{\text{May}\to\text{Nov},\ \text{Nov}\to\text{May}\},\qquad
\log A_w = \alpha_{region} + \boldsymbol{\beta}^{\top}\mathbf{x}_w$$

with $\mathbf{x}_w$ = well type (dug), log well depth, position in the MWS, log upstream area and aquifer thickness.
Deep wells (hard-rock tube wells, piezometers, wells deeper than 30 m) are compared with $d_2$, others with $d_1$.
With `HARM_TARGET=1` the observed $\Delta h_w$ is taken from the well's harmonic fit (§8), not from two raw readings.

## 4. Known and bounded terms: how each is obtained

### 4.1 Evapotranspiration by cover
MOD16 actual ET at 30 m per land-use class (CoRE), monthly, with a calibration offset 0.65 − 0.47 cos(2π m/12) mm/day
(from the earlier FLDAS comparison). Classes: crops (single kharif, single non-kharif, double, triple), orchards, trees,
other. *Why MOD16 and not FLDAS:* FLDAS ET is a land-surface model output at 10 km and gave plants more water than rain
left in the soil (Konheri: 1.2 million m³ a year too much); MOD16 is satellite-based and separates the covers.

### 4.2 The soil bucket and root depth
Capacity θ_max = AWC (CoRE soil) × root depth × r, root depths crops 1 m, orchards 1.5 m, trees 2 m, other 0.5 m. With
r = 1 the soil could not supply MOD16's dry-season ET (gap 67 mm a year) while spilling 140 mm below the roots in the
monsoon; r = 1.5 gave 35 and 109 mm, r = 2.5 gave 9 and 85 mm. *Choice:* r = 2.5, read as deep roots plus moisture held
below the root zone and drawn up in the dry season; it is a calibration of the soil store against MOD16, not a claim
about any crop's roots.

### 4.3 Open water
MOD16 does not model water pixels: its "other" class gives about 0.2 × PET whatever its water share (0.19 below 5%
water, 0.20 above 40%), where open water evaporates near PET. So $E_w = (1.05\,PET - ET_{other})\,\omega$, drawn from $V$.
Median 6 mm a year over the MWS, 90th percentile 52 mm.

### 4.4 Homes, animals, industry

- Homes: rural population (Census 2011, by village-MWS overlap) × 55 L per person per day (Jal Jeevan Mission norm)
  × 1.2 (conveyance loss). Sources: piped scheme 80% (all from borewells, S₂); non-piped 20%: borewells and hand pumps
  0.75 (S₂), dug wells 0.20 (S₁; half moves to borewells in summer), surface 0.05.
- Animals: Livestock Census counts × 67 L/day (cattle, buffalo), 22 (pigs), 7 (sheep, goats) (NITI Aayog, ICAR), × 1.3
  in summer. Ponds and streams supply 0.8 / 0.6 / 0.4 (K / R / Z), scaled down where little water spread remains; the
  rest from groundwater, half S₁, half S₂.
- In alluvium both go to the single store. Median 4.6 mm a year from groundwater. CGWB's block domestic extraction is
  about three times ours at the median block (it includes towns and rural supply schemes); kept as an upper check.
- Industry: CGWB block industrial extraction (latest assessment), spread over the block's MWS by built-up share; S₂ in
  hard rock. 2.0% of extraction in the pilot blocks.
- Every rule is a row in `config/village_balance_params.csv` with its basis, overridable per tehsil or village.

### 4.5 Specific yield
CGWB does not publish Sy per assessment unit; the state reports carry the GEC-2015 norms by major aquifer (recommended,
minimum, maximum). CoRE gives each MWS's share of the 14 principal aquifers. Hard rock: norms area-weighted by those
shares (weathered values, 1.5-3%), fixed. Alluvium: the principal aquifer cannot tell older (4-8%) from younger (8-12%)
or gravel/aeolian (12-20%) alluvium, so Sy₁ is fitted per region within 4-20%, prior 10%. Because the wells see only
A_w / Sy₁, the fitted value is an effective one.

## 5. Irrigation pumping: three estimates

1. **ET-based** (W^ET): calibrated ET of double- and triple-cropped pixels above that of nearby single-kharif pixels,
   in R and Z; sugarcane mapped from a district share and a cane map; split by the MI source shares.
2. **CGWB-based** (W^CGWB): the block's irrigation extraction (2017, 2020, 2022-25 assessments, interpolated), shared
   among its MWS by overlap area × a demand index (mean of the ET-based irrigation and MI pump energy per ha), and over
   seasons by the ET-based timing.
3. **MI-based** (W^MI): Minor Irrigation Census 6th round pump energy per MWS ÷ lift.

They disagree by a factor of 2-3 per MWS. The weights λ are fitted to the wells (§6), with priors favouring CGWB; the
fit gives CGWB about 1.05 (alluvium) and 1.17 (hard rock), ET 0.01-0.18, MI near 0. Surface versus groundwater and
shallow versus deep follow the MI Census scheme and well-type shares (dug wells → S₁; tube wells → S₂ on hard rock,
by thickness in alluvium).

## 6. Estimation

### 6.1 What the data can constrain (identifiability)
Before fitting, `64` measures what each data source can tell apart (`WATER_BALANCE.md`):

- Wells give the change of S₁ per span, with an error about half its size (81% of well MWS have one well).
- In the dry season they give W + D − F as a sum; the split comes from the pumping priors and the drainage cap.
- In the monsoon the rise beyond known inflows identifies R_s (or Sy₁).
- Only deep wells inform S₂ and L; their long-term trend is used as a constraint.
- Sy₁ and A_w enter the well change only as a ratio.

### 6.2 The joint fit
Parameters θ = {a, k, d₀, β, T, Sy₁ (alluvium), Sy₂, c, s, e, f} for each of 15 regions (aquifer type × rainfall band),
the pumping weights λ (by class and state) and the well-factor coefficients (α, β). The physical parameters are
transformed to the real line (logit within their bounds) and partially pooled: region value = class value + region
deviation, with Gaussian priors on both. The objective is

$$J(\boldsymbol{\theta}) = \sum_{o} w_o\big(A_w\,\widehat{\Delta d}_o - \Delta h_o\big)^2
+ \sum_{p}\Big(\frac{z_p - z_p^{prior}}{\sigma_p}\Big)^2
+ \sum_{\lambda}\Big(\frac{\lambda - \lambda^{prior}}{\sigma_\lambda}\Big)^2
+ \sum_{r}\frac{n_r}{0.5^2}\big(\tilde\tau^{model}_r - \tilde\tau^{wells}_r\big)^2$$

where $\tilde\tau_r$ is the median deep-store trend (m/yr) of region $r$ and $n_r$ its number of deep wells; $w_o = 1$ (shallow wells) and 0.5 or 1 (deep wells). It is minimised by trust-region nonlinear least squares
(scipy `least_squares`), alternating with a ridge regression for the well factor (slopes ridge 2, region intercepts
shrunk to the class intercept, ridge 2) until the error stops falling. *Why this and not a learned model:* the
parameters keep a physical meaning and bounds, so the balance stays closed and interpretable; the priors keep
regions with few wells near physical values.

### 6.3 Validation
![The computation: inputs, the soil and surface step, the joint fit of the process model and well factor, validation and outputs.](figures/fig_flowchart.png)

- **Spatial:** each of the 40 tehsils left out in turn; parameters refitted without it; its wells predicted. This is
  the test for unmonitored MWS (U1).
- **Temporal:** fitted on 2017-21, tested on 2022-24.
- Scores: RMSE of seasonal changes (pooled and median over tehsils), anomaly correlations (tehsil-year), deep-trend
  rank correlation and bias, and the closure of the MWS storage change against wells.

### 6.4 Intervals
Gauss-Newton covariance of θ at the fit (Jacobian of the residuals, including the priors), scaled by the well residual
variance; 40 parameter sets drawn from it and simulated; 10th/50th/90th percentiles of each term per MWS and season.
They carry parameter uncertainty only, not input errors.

### 6.5 Reset and residual
The fitted model is re-run with each MWS reset to its wells' median observed level at the start of each monsoon and
dry season (a one-season-ahead forecast). The residual (storage change from wells minus modelled) is kept per MWS and
span, and regressed (OLS, tehsil-bootstrap 90% intervals) on candidate explanations (industry, homes and animals,
modelled pumping, kharif rain ratio, paddy, canals, aquifer class, well depth, stage of extraction).

### 6.6 Corrections on top (not balance terms)

- **Hybrid U1:** gradient boosting (scikit-learn HistGradientBoosting) on drivers, static covariates and the process
  outputs, each tehsil left out; with the observed starting depth for monitored wells.
- **Deep-store decline flag:** Theil-Sen trends of deep wells (2010-24); a classifier on MI tube-well pumping,
  irrigation demand, stage of extraction and thickness (AUC 0.75).

## 7. Choices and why (summary)

| Choice | Alternatives tried | Reason (evidence) |
|---|---|---|
| Seasonal step, two stores | monthly; one store | matches May/Nov campaigns; deep wells behave differently from dug wells |
| Shallow/deep split by aquifer thickness | default, by well type, depth 20 m or 50 m | lowest pooled error (5.19 m vs 5.21-5.59) |
| CGWB-weighted pumping | free weights, ET-based | same or better error with fewer free weights (tehsil-left-out 4.51 vs 4.54) |
| MOD16 ET by cover | FLDAS | FLDAS over-states rain-fed ET (Konheri gap 1.2 million m³) |
| Root depth × 2.5 | × 1, × 1.5 | closes the soil (dry-season gap 9 mm vs 67) |
| Open water added | none | MOD16 omits it (0.2 × PET over water) |
| Recharge at CGWB, timing by spill | free recharge factor | free factor trades off with pumping; spill beyond CGWB reported as interflow |
| Specific yield from GEC norms, alluvium fitted | fixed 0.12 | seepage stopped running to its bound; best U1 error (§10) |
| Seepage capped 10 mm/day | 30 mm/day | at 30 it absorbed the Sy error |
| Drainage ∝ height^β, cap × 2 | linear drainage, median cap | dry-season residual grew after wet monsoons (−29 mm per unit rain ratio); after the change −5 (interval spans 0); best U1 |
| Semi-confined deep store, part of pumping to deep | unconfined deep store | deep-well swings ±2.4 m vs model ±0.3-0.6 m; deep residual 400 → 30-48 mm |
| Deep-trend constraint | none | removes +0.22 m/yr bias in the deep store |
| Year-varying pumping | fixed | no gain; kept switchable (dry-season fall follows the monsoon rise, not rain) |
| Homes, animals in the fit | only in village sheets | consistency; small (5 mm a year) |
| Industry from CGWB × built-up | residual-based | residual does not follow industry (coefficient +0.6, interval −0.6 to 2.7) |
| ML only as correction | ML for terms | keeps the balance closed and interpretable |
| Raw May/Nov readings as targets | harmonic level-and-amplitude targets | smoothing shrank the swing; U1 5.09 → 5.37 m (§8) |
| One $k$ per region and season | $k$ × drainage density; $k$ × GloFAS UZTC | no change once recession is state-dependent (§12) |
| Parameters per region, pooled | separate model per region | skill does not grow with data per region; spread is within regions (§13) |
| 15 regions | 23 regions split by regolith thickness | worse (5.15 m); fewer wells per region (§13) |
| One deep storage coefficient | elastic + drained (DUAL_S2) | best U1 (5.02 m), better closure; trend rank lower (§11); candidate default |

## 8. Harmonic description of well series

Well levels follow a strong annual cycle. On 2,990 telemetric wells with three or more years of monthly data, a linear
trend explains a median 13% of the variance of depth; an annual harmonic adds it to 48%, a semi-annual one to 52%; a
separate level and annual amplitude for each water year raises it to 91%. So the phase of the cycle is stable and the
year-to-year information is in two numbers per year: the level and the amplitude. On the campaign wells, a well's own
average seasonal change (other years) predicts a year's change with RMSE 3.96 m, against 5.15 m for the process model
with the tehsil left out and 3.82 m for the hybrid at a monitored well; the year-to-year anomaly (s.d. 4.0 m) is
predicted by the process model with r = 0.13.

**Harmonic targets: tested and not adopted.** We fitted each well's record (`70_harmonic_targets.py`) as

$$d_w(t) = L_{w,y} + A_{w,y}\,g_w(t),$$

with a level $L$ and half-swing $A$ per water year and one cycle shape $g_w$ per well (unit half-swing), and used the
fitted May and November depths in place of the two raw readings as the targets of the joint fit (`HARM_TARGET=1`),
scoring always against the raw readings. Two shapes were tried:

| Shape $g_w$ | Wells fitted | Mean May→Nov swing, raw / fitted (m) | Effect on the joint fit (raw readings, tehsil left out) |
|---|---|---|---|
| annual cosine | 1,798 | 3.98 / 2.13 | well factor median 0.64 → 0.28; all wells 5.09 → 5.37 m, shallow 4.41 → 4.93 m, temporal 4.62 → 5.28 m |
| annual + semi-annual | 1,045 | 3.03 / 2.28 (slope 0.75, r 0.84) | not run: too few wells |

*Why it fails here.* Most campaign wells have two to four readings a year at fixed dates, so the May and November
readings are themselves the information; a smooth curve through them can only reproduce them or pull them towards
its own shape. The single cosine puts the deepest level in April (the real cycle has a fast monsoon rise and a slow
fall), which halves the swing; the fit then learns small swings. A second harmonic reduces the bias but needs more
readings than most campaign wells have. Adding the drainage-density covariate on $k$ (`K_COV=drainage`) to the
harmonic run changed nothing (5.37 m).

*What the harmonic description is still used for:* (i) the well's climatology is the baseline any model must beat at
monitored wells (§10); (ii) on telemetric wells it gives the true seasonal extremes and the month of the deepest level
(median April with one cosine, May with two); (iii) it frames the task for U2 and U3 as predicting each year's level
and amplitude from the balance. Harmonics alone have no physics and cannot predict an MWS without wells or a year
unlike the past; they describe, the balance explains.

## 9. Village sheets (U1.1)

MWS terms per season are carried to villages by overlap area (mm × ha × 10 = m³), with homes and animals computed for
the village itself. Each sheet gives rain (runoff, recharge, held in soil), uses (crops, trees, shrubs on rain;
irrigation; homes; animals; ponds evaporation) and sources (soil, shallow and deep groundwater, surface, piped scheme),
and the groundwater account (in: rain, tanks and canals, other; out: irrigation, homes and animals, trees, industry,
drainage, lateral; change).

## 10. Results: gains step by step

Each row adds one change to the one above; scores with each tehsil left out (`usecase_eval_ladder.csv`,
`usecase_gains_table.csv`, Figure 3). Seasonal well changes in m; closure in mm. Columns: (a) U1 process RMSE, all
wells / median tehsil; (b) U1 dug wells; (c) U1 hybrid, unmonitored; (d) U1.1 closure Nov–May (mm); (e) U3
dry-season anomaly r; (f) U3 deep-trend bias (m/yr) / rank r.

![Scores of each run in the ladder, by use-case.](figures/fig_gains.png)

| Run | Change | (a) | (b) | (c) | (d) | (e) | (f) |
|----------|-----------------------------------|----------|-----|-----|----|-----|----------|
| V1 | starting process model | 5.39 / 4.15 | 4.93 | 4.05 | 65 | 0.31 | +0.79 / 0.39 |
| DR_thick | shallow/deep split by aquifer thickness | 5.19 / 3.64 | 4.65 | 4.04 | 58 | 0.19 | +0.50 / 0.36 |
| WF_cgwb | pumping weights favouring CGWB (alone) | 5.45 / 3.99 | 4.92 | 4.05 | 61 | **0.35** | +0.59 / −0.02 |
| COMB | thickness + CGWB weights + cane ("wells-first") | 5.16 / 3.60 | 4.57 | 4.04 | **50** | 0.15 | +0.22 / 0.41 |
| CLOSED | closed balance: ET by cover, soil × 2.5, open water, seepage, trees, industry, cap | 5.22 / 3.92 | 4.68 | 4.06 | 73 | 0.08 | −0.11 / 0.47 |
| CLOSED2 | + homes and animals, year-varying pumping, deep-trend constraint | 5.20 / 3.86 | 4.64 | 4.07 | 71 | 0.05 | **+0.02** / **0.51** |
| CLOSED3 | + Sy from GEC norms (alluvium fitted), seepage cap 10 | 5.13 / 3.82 | 4.54 | **4.03** | 66 | 0.12 | −0.03 / 0.49 |
| CLOSED4 | + faster recession (drainage ∝ height^β), semi-confined deep store | **5.09 / 3.56** | **4.45** | **4.03** | 65 | 0.09 | +0.29 / 0.34 |
| *KD* | *CLOSED4 + drainage density on k (not adopted)* | 5.11 / 3.57 | 4.46 | 4.04 | 63 | 0.07 | +0.22 / 0.38 |
| *KU* | *CLOSED4 + GloFAS UZTC on k (not adopted)* | 5.09 / 3.58 | 4.46 | 4.02 | 64 | 0.09 | +0.23 / 0.30 |
| *H1* | *CLOSED4 + harmonic targets (not adopted)* | 5.37 / 3.74 | 4.99 | 4.03 | 177 | 0.09 | +0.09 / 0.38 |
| *DS* | *CLOSED4 + elastic and drained deep storage (§11)* | 5.02 / 3.56 | 4.45 | 4.03 | 64 | 0.12 | +0.23 / 0.21 |
| *FR* | *CLOSED4 + regions split by regolith thickness (§13; not adopted)* | 5.15 / 3.59 | 4.44 | 4.04 | 65 | 0.14 | +0.31 / 0.34 |
| *TP* | *CLOSED4 + transmissivity priors from CGWB reports (§12)* | 5.08 / 3.57 | 4.45 | 4.04 | 63 | 0.09 | +0.22 / 0.34 |
| *CR* | *CLOSED4 + other-source recharge weighted to canal MWS (×4)* | 5.08 / 3.58 | 4.46 | 4.02 | 64 | 0.09 | +0.20 / 0.36 |
| CLOSED5 | CLOSED4 + DS + TP + CR (`DUAL_S2=1 T_PRIORS=pdf CANAL_RO=3`): new default | **5.01** / 3.63 | 4.43 | 4.03 | 65 | 0.11 | **+0.17** / 0.27 |
| *JD* | *CLOSED5 + Jaldoot May–Oct 2024 changes as extra targets, weight 0.25 (`JALDOOT=0.25`; not adopted)* | 5.04 / 3.62 | 4.41 | 4.06 | 64 | 0.11 | +0.09 / 0.27 |

**Batch 4: seven more tehsils and the rebuilt inputs (B4, B4old).** Batch 4 added Burdwan, Bishnupur, Rampurhat and
Kharagpur (alluvium, P > 1000 mm) and Sangamner, Sinnar and Saswad (basalt, P < 750 mm), and rebuilt every table,
including an adjacency that counts neighbours within 25 m. B4 fits all 47 tehsils; B4old fits the old 40 on the same
new inputs (`DROP_TEHSILS`). Leave-one-tehsil-out errors on the 40 common tehsils (all wells / median tehsil, m):
CLOSED5 5.01 / 3.63, B4old 5.02 / 3.51, B4 5.08 / 3.69; the 7 new tehsils alone 3.87 in B4. So the new inputs
change little overall (granite-gneiss 750-1000 mm shallow wells worse, 5.93 -> 6.78 m; schist < 750 mm better,
5.50 -> 4.84 m), while the new tehsils, well predicted themselves, pull their regions' shared parameters away from
the old tehsils there: wet alluvium shallow 2.28 -> 2.62 m, basalt < 750 mm shallow 3.80 -> 4.51 m (drainage
coefficient 0.45 -> 0.06). Within a region the tehsils differ more than one parameter set allows, and transmissivity
is not identified by the wells (fitted values move between 1 and 120 m2/day from run to run). Next: finer regions or
tehsil-level random effects for the drainage terms, and a tighter transmissivity prior until streamflow constrains it.

**Jaldoot (JD).** The Jaldoot portal (MoRD, from 2022) lists May and October depths of 2-3 dug wells per village.
In the pilot districts, after the checks of `74_jaldoot_qa.py` (shared or missing coordinates, levels outside 0-60 m,
wells that moved, May-Oct falls > 1 m or swings > 20 m), 57,858 of 109,801 May-Oct pairs (2024-26) are usable.
A fall over the monsoon is reported for 27 % of pairs, against 7 % in the CGWB / India-WRIS / ABY wells; only states
with < 20 % such pairs were used (Bihar, Odisha, Punjab, Rajasthan, Uttar Pradesh, West Bengal): 3,138 changes in
2024 (the model years end in 2024), 2,329 of them in Bankura. Fitted to, never scored, each counting a quarter of a
well change: validation is unchanged (all wells 5.04 vs 5.01 m; in the 12 tehsils with Jaldoot wells 5.21 vs 5.22 m)
and the modelled May-Nov swing there stays at 0.43 of the observed one. The fit moves the drainage of the wet
alluvium region (alluvium, P > 1000 mm: threshold depth d0 12.98 -> 2.81 m, Sy1 0.074 -> 0.040), driven by Bankura.
Jaldoot is therefore kept as a switch and as an independent check, not as a calibration target.

Temporal test (fit 2017-21, test 2022-24), all wells: 4.78 m (CLOSED3) → 4.62 m (CLOSED4); KD and KU 4.62, H1 5.28.
The rows in italics are single changes tested on CLOSED4 and not adopted (§8, §12). The harmonic targets do remove
most of the deep-trend bias, but only because the fit learns smaller swings everywhere, which costs U1 and the
closure.

**Level forecasts at wells** (depth to water, May and November readings, 8,155 forecasts; `level_forecasts.csv`):

| Forecast | CLOSED3 RMSE / median abs. (m) | CLOSED4 |
|---|---|---|
| free run from 2017 | 9.18 / 2.89 | 9.60 / 2.96 |
| reset to the observed level each season, one season ahead | 5.67 / 1.99 | **5.58 / 1.95** |
| persistence (last observed level) | 6.85 / 3.10 | 6.85 / 3.10 |
| climatology (the well's mean level in that season, other years) | 6.84 / **1.32** | 6.84 / 1.32 |

![Measured depth to water (points) and modelled depth at one typical well for each aquifer type (rows) and store (shallow store, dug wells, left; deep store, bore and tube wells, right), CLOSED5. Solid: final fit, carried to the well by its factor $A_w$ from its first May reading; dashed: seasonal changes predicted with the well's tehsil left out, added up from the same start. Each well is the one in its group whose leave-one-tehsil-out error is closest to the group's median; the error in each title is the RMSE of the well's seasonal changes.](figures/fig_well_timeseries.png)

![Measured against predicted, tehsil left out: mean monsoon and dry-season change per well, net yearly change per well, and deep-store trend per tehsil.](figures/fig_scatter.png)

**What the ladder shows.**

- The closed balance did not by itself improve prediction at wells (CLOSED vs COMB); it made every store close and
  every term traceable. Specific yield from CGWB norms, then faster recession and a semi-confined deep store,
  brought the closed balance past the wells-first setup on U1 (best pooled, median-tehsil and dug-well errors).
- The deep-trend constraint removes the deep-store bias (+0.22 → +0.02 m/yr); the semi-confined store, which fixes the
  deep store's seasonal swings (residual about 400 → 30-48 mm), brings part of it back (+0.29). The two goals pull
  against each other through the deep storage coefficient.
- The hybrid (ML on process outputs) is flat at 4.03-4.07 m across all runs: it learns the well-level response from
  the drivers whatever the process model gives it.
- U1.1 closure against wells is best in COMB (50 mm): the well factor there absorbs the swing that, in the closed
  balance, is carried by seepage, leakage and the deep store.
- U3 year-to-year dry-season skill was highest in the early runs (0.31-0.35) and is low in all closed runs
  (0.05-0.12); the rabi response (U2) is better ranked by kharif rain alone (0.30) than by any modelled storage gain
  (0.17-0.20).
- Resetting to observed levels is the single largest improvement in depth forecasts: one season ahead it beats
  persistence and climatology on RMSE (5.6 vs 6.9 and 6.8 m), though climatology has the smallest typical error.

**Fitted values (CLOSED4).** Semi-confined deep store: storage coefficient 0.001-0.003 in six of the 12 hard-rock
regions (0.015-0.05 in the others); share of shallow-assigned pumping actually drawn from the deep store f = 0.4-0.99 in basalt,
0.06-0.78 in granite. Recession exponent β = 1.02-1.52 (most near 1.1). Alluvium Sy₁ 0.06-0.12 (it was 0.04-0.10 in
CLOSED3; the value moves with the recession term, so it is not identified on its own). Rural MWS medians, mm a year:
pumping from S₁ 9, from S₂ 27, drainage 54, leakage 44, seepage 9, homes and animals 5.

### 10.1 Performance by aquifer type, store and region (CLOSED5)

All scores with each tehsil left out, on the seasonal changes (May→Nov and Nov→May) of the campaign wells, 2017-24
(`fig_perf_regions.py`; `all3_perf_by_aquifer.csv`, `all3_perf_by_region.csv`). *Skill* = 1 − RMSE / RMSE of
predicting no change; *r, anomaly* = correlation of the year-to-year departures from each well's mean seasonal change;
*swing* = mean Nov→May change minus mean May→Nov change (how much deeper the water is in May than in November).

| Aquifer type | Store | Wells / tehsils | RMSE (m) | No-change RMSE | Skill | Median tehsil RMSE | r, change | r, anomaly | Swing, wells / model (m) |
|--------------------|-------|--------|------|------|------|------|------|-------|---------|
| alluvium | deep | 132 / 9 | 3.88 | 4.20 | 0.08 | 2.78 | 0.40 | 0.17 | 3.2 / 1.4 |
| alluvium | shallow | 196 / 14 | 3.30 | 3.81 | 0.13 | 2.91 | 0.53 | 0.23 | 4.9 / 2.8 |
| basalt | deep | 24 / 8 | 8.29 | 9.35 | 0.11 | 6.87 | 0.48 | -0.12 | 13.8 / 4.4 |
| basalt | shallow | 223 / 12 | 4.24 | 5.75 | 0.26 | 4.16 | 0.67 | 0.06 | 9.0 / 6.3 |
| granite-gneiss | deep | 97 / 14 | 8.63 | 8.55 | -0.01 | 6.01 | 0.13 | -0.12 | 9.3 / 1.4 |
| granite-gneiss | shallow | 276 / 17 | 5.15 | 6.62 | 0.22 | 4.53 | 0.63 | 0.28 | 9.4 / 4.6 |
| schist-quartzite | deep | 7 / 4 | 4.29 | 5.36 | 0.20 | 3.16 | 0.62 | 0.02 | 8.2 / 4.2 |
| schist-quartzite | shallow | 26 / 7 | 4.77 | 6.20 | 0.23 | 4.79 | 0.64 | 0.13 | 8.9 / 5.6 |
| sedimentary | deep | 11 / 5 | 8.18 | 7.75 | -0.06 | 7.93 | 0.03 | 0.03 | 11.6 / -1.4 |
| sedimentary | shallow | 92 / 7 | 3.79 | 5.06 | 0.25 | 3.25 | 0.67 | 0.10 | 7.1 / 4.2 |

By region (aquifer type × rainfall band), groups with 5 or more wells:

| Region (aquifer, rain) | Store | Wells / tehsils | RMSE (m) | No-change RMSE | Skill | Median tehsil RMSE | r, change | r, anomaly | Swing, wells / model (m) |
|--------------------|-------|--------|------|------|------|------|------|-------|---------|
| alluvium, 750-1000 mm | shallow | 61 / 6 | 2.91 | 3.40 | 0.14 | 2.54 | 0.53 | 0.09 | 4.7 / 2.7 |
| alluvium, <750 mm | deep | 128 / 6 | 3.91 | 4.22 | 0.07 | 2.94 | 0.39 | 0.17 | 3.2 / 1.4 |
| alluvium, <750 mm | shallow | 80 / 9 | 3.88 | 4.41 | 0.12 | 3.46 | 0.52 | 0.27 | 5.5 / 3.2 |
| alluvium, >1000 mm | shallow | 55 / 2 | 2.18 | 2.68 | 0.19 | 1.91 | 0.58 | 0.15 | 4.0 / 2.1 |
| basalt, 750-1000 mm | deep | 19 / 4 | 8.59 | 9.86 | 0.13 | 9.21 | 0.51 | -0.12 | 15.0 / 5.4 |
| basalt, 750-1000 mm | shallow | 120 / 6 | 4.53 | 6.18 | 0.27 | 4.86 | 0.68 | 0.07 | 9.7 / 6.9 |
| basalt, <750 mm | shallow | 49 / 3 | 3.98 | 5.15 | 0.23 | 3.63 | 0.63 | -0.01 | 8.2 / 5.2 |
| basalt, >1000 mm | shallow | 54 / 5 | 3.39 | 4.78 | 0.29 | 3.25 | 0.71 | 0.14 | 7.5 / 5.1 |
| granite-gneiss, 750-1000 mm | deep | 7 / 4 | 12.89 | 12.88 | -0.00 | 8.37 | -0.18 | -0.21 | 12.1 / -0.1 |
| granite-gneiss, 750-1000 mm | shallow | 52 / 7 | 5.92 | 5.85 | -0.01 | 3.62 | 0.27 | 0.12 | 8.1 / 1.5 |
| granite-gneiss, <750 mm | deep | 48 / 6 | 8.28 | 8.27 | -0.00 | 7.66 | 0.21 | -0.05 | 11.0 / 2.5 |
| granite-gneiss, <750 mm | shallow | 108 / 6 | 5.73 | 8.04 | 0.29 | 5.56 | 0.71 | 0.33 | 12.7 / 7.0 |
| granite-gneiss, >1000 mm | deep | 42 / 6 | 8.45 | 8.25 | -0.03 | 5.17 | -0.25 | -0.39 | 6.1 / -0.3 |
| granite-gneiss, >1000 mm | shallow | 116 / 6 | 3.32 | 3.73 | 0.11 | 2.47 | 0.47 | 0.10 | 4.8 / 2.5 |
| schist-quartzite, 750-1000 mm | shallow | 9 / 1 | 3.50 | 3.54 | 0.01 | 3.50 | 0.54 | 0.06 | 3.5 / 5.7 |
| schist-quartzite, <750 mm | deep | 6 / 3 | 4.33 | 5.55 | 0.22 | 2.29 | 0.64 | 0.02 | 8.3 / 4.9 |
| schist-quartzite, <750 mm | shallow | 13 / 5 | 5.50 | 7.39 | 0.26 | 5.34 | 0.67 | 0.14 | 11.8 / 5.9 |
| sedimentary, 750-1000 mm | shallow | 16 / 3 | 5.13 | 7.10 | 0.28 | 5.47 | 0.69 | 0.05 | 10.6 / 7.0 |
| sedimentary, >1000 mm | deep | 5 / 3 | 3.89 | 3.79 | -0.03 | 3.05 | -0.46 | -0.60 | 5.4 / -0.3 |
| sedimentary, >1000 mm | shallow | 72 / 4 | 2.98 | 3.77 | 0.21 | 2.74 | 0.62 | 0.09 | 5.2 / 3.3 |

![Leave-one-tehsil-out performance by region and store, CLOSED5. (a) RMSE of seasonal change, model (filled) against predicting no change (open). (b) Mean seasonal swing, model (filled) against wells (open). Groups with 5 or more wells.](figures/fig_perf_regions.png)

**What this shows.**

- *Shallow store, all aquifer types:* the model beats no change in every aquifer type (skill 0.13–0.26; correlation with the
  observed change 0.53–0.67). Hard rock has the largest errors in metres (granite-gneiss 5.2 m, basalt 4.2 m) because
  its swings are large (9 m), but also the largest skill (0.22–0.26). Alluvium has the smallest errors (3.3 m) because
  its swings are small (4.9 m); its skill is lower (0.13). "Alluvium does well" is mostly "alluvium moves less".
- *Deep store, hard rock: no skill.* Granite-gneiss (97 wells) and sedimentary (11) deep wells are predicted no better
  than no change (skill −0.01, −0.06; r 0.13, 0.03); basalt (24) a little (0.11). The model's deep swing is 1–4 m
  against 9–14 m in the wells. With the deep store's small storage coefficient fitted to the long-term trend, the
  seasonal response the wells show is not reproduced; the deep wells' seasonal swing behaves more like the shallow
  store's than like a slow, confined store. Alluvial tube wells (132) are fitted better (skill 0.08, r 0.40) because
  alluvium is one store.
- *Swings are under-predicted in every group,* by a third to a half in the shallow store (alluvium 4.9 vs 2.8 m,
  basalt 9.0 vs 6.3 m, granite-gneiss 9.4 vs 4.6 m). This is the main remaining error. Since recharge and pumping are bounded by outside data, too small a swing points to too
  large a fitted specific yield, or to monsoon recharge and dry-season pumping both being too small. The well factor
  $A_w$ absorbs part of it at fitted wells, not at a left-out tehsil.
- *By region,* the worst are granite-gneiss 750–1000 mm (shallow skill −0.01: the model swing 1.5 m against 8.1 m)
  and the deep stores of all granite-gneiss and sedimentary regions; the best are basalt above 1000 mm (shallow skill
  0.29), granite-gneiss below 750 mm (0.29) and sedimentary 750–1000 mm (0.28).
- *Year-to-year (r, anomaly)* is low everywhere (−0.12 to 0.28); highest in granite-gneiss and alluvium shallow wells.

**Next steps these point to:** (i) let the deep store respond seasonally where deep wells swing (a deep share of
pumping drawn from storage near the well, or a seasonal storage coefficient fitted to the deep wells' swings, not
only to their trend); (ii) test larger recharge and pumping within their bounds, and smaller $S_{y1}$, against the
swings; (iii) granite-gneiss 750–1000 mm needs its own look (7 tehsils with near-zero modelled swing).

## 11. Limits and next steps

- The free-running model drifts at some wells by 1-2 m a year (fig_well_timeseries), because a small yearly imbalance
  (tens of mm) becomes metres where Sy is 1-3%; per-well net yearly change is predicted with r = 0.09. Anchoring to
  observed levels (resets) addresses this for monitored MWS; harmonic targets did not (§8).
- Seasonal swings are under-predicted (mean monsoon change near 1 m against up to 5-12 m measured); the well factor and
  Sy absorb part of this.
- The deep store: the semi-confined variant reproduces its seasonal swings but reintroduces a deep-trend bias
  (+0.29 m/yr). Separate elastic (within-year) and drained (net yearly) storage (`DUAL_S2=1`, run DS) gives the best
  pooled U1 error so far (5.02 m; deep wells 6.38 → 6.20 m) and better closure and dry-season anomaly r (0.12), with
  drained storage above elastic in 10 of 12 hard-rock regions (often near its 8% bound); but the deep-trend bias falls
  only to +0.23 m/yr and its rank correlation drops (0.34 → 0.21). Adopted in CLOSED5 together with the transmissivity priors and canal-weighted recharge: all wells 5.01 m, dug
  wells 4.43 m, deep-trend bias +0.17 m/yr (from +0.29), rank 0.27 (from 0.34), temporal test 4.66 m.
- Alluvium specific yield is not identified on its own (it moved from 0.04 to 0.12 in dry alluvium between runs).
- Year-to-year skill (U2, U3) is low; the dry-season fall follows the preceding monsoon rise (−0.43), not that year's
  rain (0.06).
- CGWB data not yet used: command / non-command sub-units; recharge by source outside Punjab and Madhya Pradesh;
  in-storage resources (IN-GRES, NAQUIM).

## 12. Drainage, leakage and lateral flow: what varies and where the parameters come from

**State-dependent, not constant.** $D$, $L$ and $F$ are recomputed every season from the simulated depths (§3.3), so
they vary across MWS, seasons and years. Only their coefficients are per region: $k, d_0, \beta$ (drainage), $c$
(leakage) and $T$ (transmissivity). Within a region, $k$ can vary further with a covariate (`K_COV`).

**GloFAS v4 (LISFLOOD) parameters.** Evaluated as priors or covariates for these coefficients (2026-12-19) and not
adopted: percolation (`GwPercValue`) and deep loss (`GwLoss`) sit at their upper bounds almost everywhere, and the
lower-zone time constant and threshold take one set of values from Rajasthan to Jharkhand (one regionalised donor
catchment). Only the upper-zone time constant (UZTC) differs, in peninsular tehsils (Baramati, Daund, Challakere,
Mulbagal, Balangir). The covariate on $k$ that did help some areas earlier was drainage density (Mohol 7.2 → 5.8 m;
it hurt Daund and Baramati). Both were re-tested on the CLOSED4 setup (`K_COV=drainage`, `K_COV=uztc`; §10, KD and
KU): neither changed anything. Tehsil left out, all wells 5.09 m (CLOSED4) against 5.11 (drainage density) and
5.09 (UZTC); median tehsil 3.56, 3.56, 3.58; the largest change in any tehsil was 0.25 m (Challakere, 10.8 → 10.6 m); Mohol 4.63, 4.73, 4.65.
Once recession was made state-dependent ($\beta$, §7), the covariate on $k$ had nothing left to explain. Both stay
available as switches; neither is the default.

**Lateral flow $F$.** $F$ is already Darcy flow driven by the modelled head difference between neighbouring MWS, with
$H = z_{DEM} - d_1$ and conductance $\sqrt{T_iT_j}\,\ell_{ij}/\delta_{ij}$. $T$ is fitted per region (CLOSED4: 1–98
m²/day; alluvium 11, basalt 1–62, granite-gneiss 9–98). CoRE's aquifer layer gives no conductivity, but
the hydrogeology chapters of the CGWB state reports give transmissivity ranges from exploratory drilling (e.g.
Rajasthan hard rock 3–30, Telangana granite-gneiss mostly 5–80, Karnataka basalt 1–369, Chhattisgarh granite 1–55,
Jharkhand schist 0.9–186, Bihar alluvium 1,127–3,820 m²/day). As priors (`T_PRIORS=pdf`, run TP: alluvium 500,
basalt 30, granite-gneiss 20, schist 15, sedimentary 50 m²/day) they change little (5.08 m); alluvium T stays at its
lower bound (≈11 m²/day) against reports of hundreds to thousands, so the wells resist lateral flow between alluvial
MWS as the heads are now set (MWS mean DEM elevation minus depth); the adjacency rebuild below should be tested first.
Lateral flow is small at present (median 3.5 mm a year, 90th percentile 36 mm; more than 10 mm in 30% of MWS), for two
reasons found in this review:

1. *Incomplete neighbours.* The adjacency (`09e`, polygon `touches`) finds a median of 2 neighbours per MWS
   (interquartile 1–3), and their shared boundaries add up to a median 36% of the MWS perimeter. MWS polygons that
   overlap slightly or leave slivers are not counted as touching. In a tiling of watersheds, an MWS that is not on the edge of the map should border most of its perimeter on other MWS.
2. *Only pairs inside the pilot set carry flow* (74% of the pairs found).

*Estimating boundary lengths from the neighbour count* (a regular polygon with as many sides as neighbours): on the
pairs we do have, the polygon edge matches the shared length on average (median ratio 0.90) but not pair by pair
(log correlation 0.10), and it needs the neighbour count, which is the incomplete part. Better: rebuild the adjacency
with a 25 m buffer (`intersects`), and where a neighbour lies outside the pilot set give it a head from its own DEM
elevation and the regional depth. Both need the MWS polygons, which are on the user's computer.

## 13. More tehsils per region, and separate models per region

The fit is already per region in its parameters (15 regions, partially pooled towards the class). Whether more
tehsils would help can be read from the CLOSED4 leave-one-tehsil-out errors by region (`closed4_region_loo.csv`):

| Region | Tehsils | Wells | RMSE (m) | Skill vs zero change |
|---|---|---|---|---|
| granite-gneiss, P<750 | 6 | 156 | 6.92 | 0.15 |
| granite-gneiss, P750–1000 | 7 | 59 | 6.88 | −0.02 |
| granite-gneiss, P>1000 | 8 | 158 | 5.29 | 0.02 |
| basalt, P750–1000 | 6 | 139 | 5.21 | 0.23 |
| basalt, P>1000 | 5 | 58 | 3.29 | 0.30 |
| alluvium, P<750 | 10 | 208 | 3.89 | 0.09 |
| alluvium, P750–1000 | 6 | 64 | 2.87 | 0.16 |

Skill does not rise with the number of tehsils or wells in a region (Spearman −0.33 for both, 15 regions): the
regions with most data, granite-gneiss and dry alluvium, are among the worst. The limit is the spread between
tehsils inside a region, not the amount of data. A left-out tehsil inherits its region's parameters, and in
granite-gneiss neighbouring tehsils behave differently. So:

- **Separate models per region** would lose the pooling that keeps thin regions near physical values, and would not
  address the spread within a region.
- **More tehsils** help most where a region has 1–3 tehsils (schist-quartzite, sedimentary), and help everywhere if
  they bring a covariate that explains why tehsils in one region differ (regolith thickness did this for the well
  factor; Karera 13.0 → 6.3 m). Candidates: drainage density and slope for $k$; NAQUIM weathered-zone thickness for
  $S_{y1}$; canal command for seepage.
- **Finer regions** (aquifer type × rainfall band × a third split, e.g. weathered-zone thickness) are the middle way.
  Tested on the present 40 tehsils (`72_finer_regions.py`, `REGIONS=finer`, run FR): 8 of 15 regions split at their
  median Pelletier thickness, 23 regions in all. Worse: 5.09 → 5.15 m (deep wells 6.38 → 6.55 m); dug wells and
  dry-season anomaly r a little better (4.44 m; 0.14). Halving the wells per region costs more than the split explains.
- **Command / non-command share** (to do when the NFS mount is back): a model of the command fraction of each
  assessment unit from CoRE canal crossings (and canal level from names; length needs the canal geometry), trained on
  the unit tables for Bihar 2025, Madhya Pradesh 2024–25 (state reports) and Gujarat 2024–25 (IN-GRES, archived,
  240 units with command area). Meanwhile a direct test, putting the block's other-source recharge 4× more into MWS
  crossed by a canal (`CANAL_RO=3`, run CR), changed U1 little (5.08 m) and lowered the deep-trend bias to +0.20.

Adding tehsils needs CoRE fetches on the user's computer with their key (scripts `08`–`09`).
