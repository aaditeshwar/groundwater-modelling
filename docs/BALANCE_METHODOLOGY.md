# A closed seasonal water balance for rural micro-watersheds: methodology

Version 6, 2026-12-24 (adds §13, all use-cases with methods and sample results, including the what-if use-cases
U4–U6; streamflow time series and the depth-clip finding in §12.5). Version 5 added §12.5, the first basin runs on the
upper Krishna. Version 4 (2026-12-23) added §12, basin scale and streamflow; Appendix A, the MWS drainage
graph and gauge matching; and Appendix B, all datasets. Full description of the method, with notation, equations, estimation at each step and the
reasons for each choice. How to run it: `BALANCE_PROCESS_FLOW.md`. Term tables, audits and run-by-run results:
`WATER_BALANCE.md`. Equations are written in LaTeX (`$…$`, `$$…$$`); the figures are embedded from `docs/figures/`.
A typeset copy is `BALANCE_METHODOLOGY.pdf` (pandoc + XeLaTeX; `sh build_pdf.sh` in `docs/`).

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
| U4 | A new industry | how a new groundwater draw changes the water table of the MWS and its neighbours, and how fast |
| U5 | More borewells | how many more bores an MWS can carry without a lasting decline |
| U6 | Works and crops | what new structures (ponds, check dams, desilting, trenches) or a change of crops would do |

U4–U6 are what-if questions: once the model is calibrated they are new simulations with changed inputs (§13).

The method is a **closed water balance**: every flow into and out of each store of an MWS is accounted for, each
season, subject to conservation of mass and physical limits. Terms are first classed as known (measured, with an
error), bounded (a prior and a physical limit) or unknown. The unknowns are then estimated only as far as the data
constrain them, by fitting a process model to well levels; what the data cannot separate is reported as a sum or an
interval. Machine learning is used only on top, to correct well-level predictions; it never estimates a balance term.

The method was arrived at in steps; each step and its measured gain is in §10 and `WATER_BALANCE.md`.

**From pilot tehsils to river basins.** Up to batch 4 the model was fitted on scattered pilot tehsils, with wells as
the only targets. From December 2026 it is set up one river sub-basin at a time, starting in the Krishna (upper
Bhima), so that every MWS has all its neighbours, flow can be routed down a complete drainage graph, and measured
river flow becomes a second calibration target beside the wells (§12, Appendix A).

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

![Stores (soil, surface water, shallow and deep aquifer) and flows of a rural MWS.](figures/fig_cross_section.png){width=85%}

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

$$\begin{aligned}
W &= \big(\lambda_{CGWB} W^{CGWB} + \lambda_{ET} W^{ET} + \lambda_{MI} W^{MI}\big)\,f_y,\\
f_y &= \exp\!\Big(-e\,\big(P_{K,y}/\bar P_K - 1\big)\Big)\ \text{in R and Z (clipped 0.5–2)}
\end{aligned}$$

split into $W_1, W_2$ by the MI well-type shares, then a share $f$ of $W_1$ moved to $W_2$ in hard rock.

Here $k$ (per season), $d_0$ (m), $\beta$, $c$, $T$, $a$, $s$, $e$, $\lambda$, $f$, $S_{y1}$ (alluvium) and $S_{y2}$ are
parameters (§6); $v_{rec}$ is the median dry-season recession rate of the telemetric wells in the aquifer type
(m/month; 0.16–0.48) and $\gamma = 1$ or 2 (§6).

**Which terms are constant and which are not.** No flow is a fitted constant. $D$, $L$ and $F$ are recomputed every
season from the simulated depths and heads, so they vary across MWS, seasons and years; only the coefficients that
turn a head into a flow are per region ($k, d_0, \beta$ for $D$; $c$ for $L$; $T$ for $F$). *Why $k$ does not vary
within a region:* a covariate on $k$ (`K_COV`) was tested twice: drainage density, which had helped some tehsils
while drainage was linear (Mohol 7.2 → 5.8 m, though Daund and Baramati got worse), and the upper-zone time constant
of GloFAS v4 (§4.6). On the final drainage form neither changed anything (tehsil left out, all wells 5.09 m without,
5.11 and 5.09 m with; median tehsil 3.56, 3.56, 3.58; the largest change in any tehsil 0.25 m, Challakere). Once
recession depends on the state through $\beta$, a covariate has nothing left to explain. Both stay as switches.

**Neighbours.** $F$ needs, for each MWS, its neighbours, the shared boundary lengths and the centroid distances. The
first adjacency (`09e`, polygon `touches`) found a median of 2 neighbours per MWS (interquartile 1–3), whose shared
boundaries made up a median 36% of the MWS perimeter: MWS polygons that overlap slightly or leave slivers do not
"touch". Only pairs with both MWS in the pilot set could carry flow (74% of the pairs found). Estimating the boundary
lengths from the neighbour count (a regular polygon with as many sides) matched on average (median ratio 0.90) but not
pair by pair (log correlation 0.10), and needs the count, which is the incomplete part. So the adjacency was rebuilt in
batch 4 with a 25 m tolerance (`intersects`), listing neighbours outside the pilot set as well. With the first
adjacency lateral flow was small (median 3.5 mm a year, 90th percentile 36 mm; more than 10 mm in 30% of MWS). At
basin scale every neighbour is in the model (§12).

**Observation equation.** A well sits at a point; the balance gives the MWS mean. The well's seasonal change is
modelled as the MWS change scaled by a well factor:

$$\begin{aligned}
\Delta h_w(y, \text{span}) &= A_w\,\Delta d_{i(w)}(y, \text{span}),\qquad \text{span} \in \{\text{May}\to\text{Nov},\ \text{Nov}\to\text{May}\},\\
\log A_w &= \alpha_{region} + \boldsymbol{\beta}^{\top}\mathbf{x}_w
\end{aligned}$$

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

### 4.6 Priors for the subsurface coefficients

*Transmissivity.* CoRE's aquifer layer gives no conductivity, but the hydrogeology chapters of the CGWB state reports
give transmissivity ranges from exploratory drilling (e.g. Rajasthan hard rock 3–30, Telangana granite-gneiss mostly
5–80, Karnataka basalt 1–369, Chhattisgarh granite 1–55, Jharkhand schist 0.9–186, Bihar alluvium 1,127–3,820
m²/day). These set the priors of $T$ per aquifer type (`T_PRIORS=pdf`: alluvium 500, basalt 30, granite-gneiss 20,
schist 15, sedimentary 50 m²/day). Alone they changed the error little (5.09 → 5.08 m, run TP) but they keep $T$ in a
physical range, so they are part of the default (CLOSED5). The wells still do not identify $T$: alluvium $T$ stays near
its lower bound (≈11 m²/day) against reported hundreds to thousands, and fitted values move between 1 and 120 m²/day
from run to run (batch 4, §10). Heads are MWS mean DEM elevation minus depth, so differences between neighbouring
alluvial MWS are small and the fit can make $T$ small at little cost. River baseflow, which sums drainage over whole
catchments, is the second target meant to pin it down (§12).

*GloFAS v4 (LISFLOOD) groundwater parameters: evaluated, not used.* Percolation (`GwPercValue`) and deep loss
(`GwLoss`) sit at their upper bounds almost everywhere in our tehsils, and the lower-zone time constant and threshold
take one set of values from Rajasthan to Jharkhand (one regionalised donor catchment); only the upper-zone time
constant (UZTC) differs, in peninsular tehsils (Baramati, Daund, Challakere, Mulbagal, Balangir). As a covariate on
$k$ it changed nothing (§3.3).

### 4.7 Recharge from canals

CGWB's "other" recharge (canals, tanks, structures, surface-irrigation return) is given per block; spread evenly, it
ignores that canal seepage is concentrated in the command area. With `CANAL_RO=3` the block's other-source recharge
is put 4× more into MWS crossed by a CoRE canal (relative weight 1 + 3). It changed U1 little (5.09 → 5.08 m, run CR)
and lowered the deep-trend bias from +0.22 to +0.20 m/yr, so it is in the default (CLOSED5). A better split would use
each assessment unit's command / non-command share, which CGWB tables give for Bihar 2025, Madhya Pradesh 2024–25 and
Gujarat 2024–25 (IN-GRES); a model of that share from canal crossings and canal level is a next step (§11).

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

$$\begin{aligned}
J(\boldsymbol{\theta}) ={}& \sum_{o} w_o\big(A_w\,\widehat{\Delta d}_o - \Delta h_o\big)^2
+ \sum_{p}\Big(\frac{z_p - z_p^{prior}}{\sigma_p}\Big)^2\\
&+ \sum_{\lambda}\Big(\frac{\lambda - \lambda^{prior}}{\sigma_\lambda}\Big)^2
+ \sum_{r}\frac{n_r}{0.5^2}\big(\tilde\tau^{model}_r - \tilde\tau^{wells}_r\big)^2
\end{aligned}$$

where $\tilde\tau_r$ is the median deep-store trend (m/yr) of region $r$ and $n_r$ its number of deep wells; $w_o = 1$ (shallow wells) and 0.5 or 1 (deep wells). It is minimised by trust-region nonlinear least squares
(scipy `least_squares`), alternating with a ridge regression for the well factor (slopes ridge 2, region intercepts
shrunk to the class intercept, ridge 2) until the error stops falling. *Why this and not a learned model:* the
parameters keep a physical meaning and bounds, so the balance stays closed and interpretable; the priors keep
regions with few wells near physical values.

**How parameters are shared: regions.** Parameters are per region and partially pooled towards the aquifer class.
Whether that is the right granularity was tested from the tehsil-left-out errors by region (CLOSED4,
`closed4_region_loo.csv`):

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
regions with most data, granite-gneiss and dry alluvium, are among the worst. The limit is the spread between tehsils
inside a region, not the amount of data. Hence:

- *Not separate models per region:* they lose the pooling that keeps thin regions near physical values and do not
  address the spread within a region.
- *Not finer regions:* splitting 8 of the 15 regions at their median regolith thickness (23 regions, `REGIONS=finer`,
  run FR) made the pooled error worse (5.09 → 5.15 m; deep wells 6.38 → 6.55 m), with dug wells and dry-season anomaly
  r a little better (4.44 m; 0.14): halving the wells per region costs more than the split explains.
- *More tehsils help only where a region has 1–3* (schist-quartzite, sedimentary). Batch 4 confirmed the other side:
  seven new, well-predicted tehsils pulled their regions' shared parameters away from the old tehsils there (§10).
- *What would help:* a covariate that explains why tehsils in one region differ (regolith thickness did this for the
  well factor; Karera 13.0 → 6.3 m), tehsil-level random effects for the drainage terms, and a second kind of target
  that constrains the regional coefficients directly (river baseflow, §12).

### 6.3 Validation
![The computation: inputs, the soil and surface step, the joint fit of the process model and well factor, validation and outputs.](figures/fig_flowchart.png){width=85%}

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
| One $k$ per region and season | $k$ × drainage density; $k$ × GloFAS UZTC | no change once recession is state-dependent (§3.3) |
| Parameters per region, pooled | separate model per region | skill does not grow with data per region; spread is within regions (§6.2) |
| 15 regions | 23 regions split by regolith thickness | worse (5.15 m); fewer wells per region (§6.2) |
| One deep storage coefficient | elastic + drained (DUAL_S2) | best U1 (5.02 m), better closure; trend rank lower (§11); candidate default |
| Transmissivity priors from CGWB state reports | flat priors | little change in error (5.08 m) but $T$ kept in a physical range (§4.6) |
| Other recharge 4× in canal-crossed MWS | spread evenly over the block | deep-trend bias +0.22 → +0.20 m/yr, U1 unchanged (§4.7) |
| Adjacency with 25 m tolerance | polygon `touches` | median 2 neighbours and 36% of perimeter found with `touches` (§3.3) |
| GloFAS v4 parameters not used | as priors or covariates | at their bounds or one regional value across tehsils (§4.6) |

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

![Scores of each run in the ladder, by use-case.](figures/fig_gains.png){width=85%}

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
| *FR* | *CLOSED4 + regions split by regolith thickness (§6.2; not adopted)* | 5.15 / 3.59 | 4.44 | 4.04 | 65 | 0.14 | +0.31 / 0.34 |
| *TP* | *CLOSED4 + transmissivity priors from CGWB reports (§4.6)* | 5.08 / 3.57 | 4.45 | 4.04 | 63 | 0.09 | +0.22 / 0.34 |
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
The rows in italics are single changes tested on CLOSED4 and not adopted (§3.3, §4.6, §6.2, §8). The harmonic targets do remove
most of the deep-trend bias, but only because the fit learns smaller swings everywhere, which costs U1 and the
closure.

**Level forecasts at wells** (depth to water, May and November readings, 8,155 forecasts; `level_forecasts.csv`):

| Forecast | CLOSED3 RMSE / median abs. (m) | CLOSED4 |
|---|---|---|
| free run from 2017 | 9.18 / 2.89 | 9.60 / 2.96 |
| reset to the observed level each season, one season ahead | 5.67 / 1.99 | **5.58 / 1.95** |
| persistence (last observed level) | 6.85 / 3.10 | 6.85 / 3.10 |
| climatology (the well's mean level in that season, other years) | 6.84 / **1.32** | 6.84 / 1.32 |

![Measured depth to water (points) and modelled depth at one typical well for each aquifer type (rows) and store (shallow store, dug wells, left; deep store, bore and tube wells, right), CLOSED5. Solid: final fit, carried to the well by its factor $A_w$ from its first May reading; dashed: seasonal changes predicted with the well's tehsil left out, added up from the same start. Each well is the one in its group whose leave-one-tehsil-out error is closest to the group's median; the error in each title is the RMSE of the well's seasonal changes.](figures/fig_well_timeseries.png){width=72%}

![Measured against predicted, tehsil left out: mean monsoon and dry-season change per well, net yearly change per well, and deep-store trend per tehsil.](figures/fig_scatter.png){width=85%}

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

![Leave-one-tehsil-out performance by region and store, CLOSED5. (a) RMSE of seasonal change, model (filled) against predicting no change (open). (b) Mean seasonal swing, model (filled) against wells (open). Groups with 5 or more wells.](figures/fig_perf_regions.png){width=85%}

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
- Transmissivity and the drainage coefficients are poorly identified by wells alone (§10, batch 4); river baseflow
  at gauges, which sums drainage over whole catchments, is the second target meant to constrain them (§12).
- CGWB data not yet used: command / non-command sub-units; recharge by source outside Punjab and Madhya Pradesh;
  in-storage resources (IN-GRES, NAQUIM).

## 12. Basin scale and calibration to streamflow

### 12.1 Why the change

Batch 4 (§10) showed the limits of fitting scattered tehsils to wells alone. Adding seven well-predicted tehsils made
the old tehsils in their regions worse, because the regions' shared drainage and transmissivity parameters moved
(basalt < 750 mm: drainage coefficient 0.45 → 0.06); transmissivity moved between 1 and 120 m²/day from run to run;
and lateral flow stayed small partly because neighbours outside the pilot set carried no flow (§3.3). Three things
follow from working on a whole river basin instead:

1. **Complete neighbours and closed boundaries.** Every MWS has all its neighbours in the model; flow leaves only
   through the basin outlet (and a few MWS that drain across the basin divide, Appendix A).
2. **A drainage graph.** Water drained from the aquifers ($D$, §3) reaches a stream and is carried downstream, MWS by
   MWS. The graph says which MWS lie upstream of any point.
3. **Streamflow as a second target.** River gauges measure the sum of what all upstream MWS release. In the dry
   season (January–May) that is almost all baseflow, the term the wells constrain least. Baseflow at a gauge sums
   drainage over hundreds to thousands of MWS, so it constrains the regional drainage coefficients ($k, d_0, \beta$)
   and, through the heads, transmissivity, where single wells cannot.

The well fit and its checkpoint (batch 4, commit `a0aea9f`) are kept; the basin set-up reuses every term of §3–§5.

### 12.2 Set-up

**Unit.** One sub-basin of the CoRE basin table at a time. The Krishna (basin `04`, 21,007 MWS, 259,112 km²) has seven
sub-basins. Upper Bhima (`BHU`, holding five pilot tehsils) was planned first; upper Krishna (`KRU`) was run first
instead, because six of its gauges have under 31% of their catchment above dams and can serve as baseflow targets
(§12.5).

| Sub-basin | MWS | Pilot tehsils (pilot MWS) |
|---|---|---|
| BHL lower Bhima | 1,969 | Aland (192) |
| BHU upper Bhima | 3,697 | Baramati, Daund, Mohol, Sangamner, Saswad-Purandhar (583) |
| KRL lower Krishna | 3,236 | Chandur, Medikonduru, Sangam (72) |
| KRM middle Krishna | 1,823 | – |
| KRU upper Krishna | 4,515 | Patan (139) |
| TUL lower Tungabhadra | 3,472 | Challakere (235) |
| TUU upper Tungabhadra | 2,295 | – |

**Data.** Layers are read from the CoRE base layers on the NFS mount, not from the API, cut to the sub-basin and kept
as partitioned files. Every layer read from the mount was checked against the API for sample tehsils (`80`): MWS
identifiers, areas, basin codes and the groundwater assessment classes agree for 100% of MWS; the API's own
connectivity agrees with the mount's upstream lists for 100% and downstream for 98.4% (the rest are MWS clipped to
tehsil edges).

**Boundaries.** An MWS whose downstream lies outside the sub-basin is an *outlet edge*: its outflow leaves the model
and, for a sub-basin, enters the next one. An MWS in the sub-basin that receives flow from outside it is an *inlet
edge*: the upstream sub-basin's outflow is a known inflow there, taken from that sub-basin's model once it is run, or
from the gauge at the boundary before that. Lateral groundwater flow ($F$, §3) across the sub-basin edge is set from
the neighbours' heads in the same way. Running sub-basins in drainage order (upper before lower) keeps every inflow
known.

**Graph.** Each MWS drains to exactly one downstream MWS, found by walking the 30 m single-flow catchment raster from
its outlet (Appendix A). The CoRE connectivity layer could not be used: its chains stop at 658 MWS inside the
Krishna, and the largest area accumulated along it is 3,900 km².

### 12.3 The streamflow term

For a gauge $g$ with upstream MWS set $\mathcal{U}(g)$ (from the graph), the modelled baseflow in season $s$ of year
$y$ is the drainage of all upstream MWS, as a depth over the gauge's catchment area $A_g$:

$$\hat B_{g,y,s} = \frac{1}{A_g}\sum_{i\in\mathcal{U}(g)} a_i\,\big(D_{1,i,y,s} + D_{2,i,y,s}\big)\;-\;\hat E_{g,y,s},$$

with $a_i$ the MWS area and $\hat E_{g,y,s}$ the abstraction from the channel upstream (lift irrigation and town
supply from the MI Census and CGWB tables; zero in the first version). At a seasonal step travel time is negligible.
The observed baseflow $B_{g,y,s}$ comes from separating the gauge's daily discharge (§12.4). The joint fit (§6.2) gets
one more block of residuals,

$$r^{Q}_{g,y,s} = w_Q\,\big(\log(\hat B_{g,y,s}+\epsilon) - \log(B_{g,y,s}+\epsilon)\big),$$

on the log scale because baseflow ranges over three orders of magnitude between the Western Ghats and the dry
interior. $\epsilon = 1$ mm per season, so seasons with almost no flow do not dominate (the score is on
$\log(\text{mm}+1)$); the weight $w_Q$ (`STREAMFLOW`) scales the gauge block against the wells, and 1, 3 and 10 were
tried (§12.5). Only gauges with at most 31% of their catchment above dams (`GAUGE_MAX_DAMS`), and only water years
with at least 80% daily coverage, enter the fit; at regulated gauges dry-season flow is mostly reservoir release. The other gauges
serve as checks on the flood season and on the annual water balance.

### 12.4 Streamflow and dam data, first results (Krishna)

**Gauges.** India-WRIS serves Central Water Commission (CWC) daily discharge for 59 Krishna gauges, 2015–2024
(199,804 rows; 59 gauges, 525 gauge-years, 408 with at least 80% daily coverage; `77`). Each gauge is placed on the
graph by its catchment area read off the raster (Appendix A): 56 of 59 match an MWS within 2% of that area.
Ganga, Brahmaputra and Indus discharge is not published on India-WRIS (101 Ganga districts tried, none with data).

**Regulation.** Global Dam Watch (GDW v1.0) lists 1,634 dams in the Krishna with 52,167 Mm³ of storage; 1,428 match
an MWS within 30% of their reported catchment. For each gauge the share of its catchment above any dam and the
storage upstream follow from the graph. 27 of the 59 gauges have more than 85% of their catchment above dams (all
the lower main stems, e.g. Vijayawada 97%, 51,664 Mm³); 10 have under 30%. The undammed ones are three Tunga gauges in
the Western Ghats (Mahishi, Hariharapura, Kalmane), Talikot on the Doni and Navalgund on the Bennehala.

**Baseflow.** Daily discharge separated with the Lyne–Hollick filter (three passes, α = 0.925), the Eckhardt filter as
a check (`87`). Median over years with good coverage:

| Gauge (river) | Catchment (km²) | Above dams | Flow (mm/yr) | Baseflow index | Dry-season baseflow (mm/day) |
|---|---|---|---|---|---|
| Hariharapura (Tunga) | 660 | 0% | 3,871 | 0.53 | 1.61 |
| Mahishi (Tunga) | 1,384 | 0% | 4,392 | 0.41 | 0.74 |
| Kalmane (Tunga) | 207 | 0% | 4,536 | 0.39 | 1.24 |
| Talikot (Doni) | 2,391 | 0% | 79 | 0.16 | 0.018 |
| Vijayawada (Krishna) | 251,602 | 97% | 74 | 0.07 | 0.000 |

The contrast is the point of the target: the wet basalt and granite of the Ghats keep rivers flowing through the dry
season, the semi-arid interior almost not at all. The median baseflow index is 0.22 at gauges with under 30% of their
catchment above dams and 0.20 at gauges above 85%; the filter does not separate release from baseflow, so the
regulated gauges are not used as baseflow targets.

**Google flood-forecasting reanalysis (GRRR).** Modelled daily flow (2015–2026) at 1,918 outlets in the Krishna; 1,854
match an MWS on the graph within 30% of their raster catchment (`88`). At 38 CWC gauges a GRRR outlet sits within 5 km
with a raster catchment within 25%: median ratio GRRR/CWC 0.88 for mean flow and 0.92 for the dry season, median
correlation of log daily flows 0.67. But at several gauges the paired outlet carries far less water than the river
(Melaganur 0.001, Arjunwad 0.002, Yadgir 0.004 of CWC): those outlets are small HydroBASINS sub-basins beside the main
river, and the raster check cannot tell them from the river itself. GRRR's own upstream area (HydroBASINS `UP_AREA`)
is needed to pair outlets reliably; until then GRRR is a check only. GRRR knows no reservoirs, so it is closest to CWC
at undammed gauges (Mahishi 0.97, Kalmane 0.82 for mean flow). Chuphal & Mishra's reconstruction (Zenodo 15637826, to
2021) is the second independent check.

**Data quality.** Daredu (Munneru) reports a mean of 1,263 m³/s from a 2,637 km² catchment, about 15 m of runoff a year;
its record is set aside until checked. Nandre (Yerala) matches no MWS: the raster gives 3,024 km² at the gauge, the
Yerala's area just above its mouth, while the lowest Yerala MWS has its outlet on the Krishna.

### 12.5 First basin runs: upper Krishna (KRU)

**Set-up.** All 4,515 MWS of KRU are simulated together, with every neighbour in the model and drainage routed down
the graph. The targets are 3,307 seasonal changes at 449 wells in 60 tehsils (2,894 at shallow-store wells, 413 at
deep-store wells), and 67 dry-season baseflow values at six gauges with at most 31% of their catchment above dams:
Karad (Krishna, 29%), Warunji (Koyna, 18%), Samdoli (Warna, 30%), Sadalga (Dudhganga, 12%), Targaon (Krishna, 20%) and
Talikot (Doni, 0%). A seventh, Navalgund, has no season with enough daily coverage. Each run starts from CLOSED5.

The spatial test is harsher than in §10: each of the 13 districts is left out in turn (`LOO_GROUP=district`), not one
tehsil, because neighbouring tehsils in a basin share flows and would leak information to each other. The temporal test
fits 2017–21 and predicts the later years. Baseflow is scored on the temporal fit at the gauges themselves (a gauge's
catchment spans several districts, so it has no spatial score). Errors in m (wells) and in $\log(\text{mm}+1)$ per
season (gauges); skill is against predicting no change.

| Run | Change | All wells, spatial: RMSE / r / skill | Shallow | Deep | All wells, temporal | Baseflow: RMSE / bias / r / KGE |
|-------|------------------|------------------|----------------|----------------|-----------|--------------------|
| E0 | B4 parameters transferred, no refit | 4.83 / 0.29 / −0.11 | 4.11 / 0.37 / 0.00 | 8.25 / 0.10 / −0.37 | – | 3.22 / +3.09 / 0.46 / −4.93 |
| E1 | refit on KRU wells, gauges scored only | 4.16 / 0.43 / 0.18 | **3.51** / **0.51** / **0.27** | 7.20 / 0.31 / −0.04 | **3.16** / 0.55 | 3.23 / +3.10 / 0.40 / −4.93 |
| E2 | + baseflow block, $w_Q = 1$ (`STREAMFLOW=1`) | **4.05** / **0.47** / **0.22** | 3.53 / 0.51 / 0.26 | **6.66** / **0.41** / **0.11** | 3.19 / 0.54 | 2.65 / +2.44 / 0.36 / −3.68 |
| E2w3 | + $w_Q = 3$ | 4.24 / 0.40 / 0.15 | 3.67 / 0.45 / 0.20 | 7.03 / 0.40 / 0.01 | 3.32 / 0.46 | 1.01 / +0.25 / 0.17 / −0.21 |
| E2w10 | + $w_Q = 10$ | 4.15 / 0.42 / 0.18 | 3.67 / 0.45 / 0.20 | 6.61 / 0.44 / 0.13 | 3.29 / 0.48 | **0.92** / **+0.06** / **0.45** / **0.03** |
| E1t | E1 with single tehsils left out | 4.30 / 0.38 / 0.12 | 3.49 / 0.53 / 0.28 | 7.93 / 0.17 / −0.26 | 3.16 / 0.55 | 3.23 / +3.10 / 0.40 / −4.93 |
| *E3g* | *E2 + $k$ per gauge catchment (`K_RE=gauge`)* | 4.29 / 0.39 / 0.12 | 3.59 / 0.48 / 0.24 | 7.54 / 0.26 / −0.14 | 3.19 / 0.54 | 2.18 / +1.84 / 0.22 / −2.58 |
| *E3t* | *E2 + $k$ per tehsil (`K_RE=tehsil`)* | 4.27 / 0.38 / 0.13 | 3.61 / 0.48 / 0.23 | 7.40 / 0.28 / −0.10 | 3.25 / 0.51 | 2.71 / +2.53 / 0.26 / −3.91 |
| E3g3 | $k$ per gauge catchment, $w_Q = 3$ | 4.10 / 0.45 / 0.20 | 3.66 / 0.45 / 0.21 | 6.36 / 0.48 / 0.19 | 3.30 / 0.49 | 0.96 / +0.34 / 0.44 / −0.12 |
| E3g10 | $k$ per gauge catchment, $w_Q = 10$ | **4.05** / **0.47** / **0.22** | 3.60 / 0.48 / 0.23 | 6.40 / 0.48 / 0.18 | 3.26 / 0.50 | 0.88 / +0.12 / 0.51 / 0.14 |
| E3g10c | E3g10 + channel seepage capped (`CHANNEL_CAP=0.2`): KRU default | 4.12 / 0.43 / 0.21 | 3.67 / 0.45 / 0.20 | 6.45 / 0.44 / 0.17 | 3.30 / 0.48 | **0.77** / **+0.07** / **0.64** / **0.36** |
| *E3g10cs* | *E3g10c + SPILL* | 4.24 / 0.38 / 0.15 | 3.74 / 0.41 / 0.17 | 6.77 / 0.29 / 0.08 | 3.32 / 0.47 | 1.38 / +0.75 / 0.26 / −0.61 |
| *E3g10csK* | *E3g10cs + monsoon in the gauge target (109 gauge-seasons)* | 4.49 / 0.31 / 0.04 | 4.09 / 0.31 / 0.01 | 6.63 / 0.35 / 0.12 | 3.37 / 0.45 | 1.80 / +0.19 / 0.68 / 0.40 |
| *E3t10* | *$k$ per tehsil, $w_Q = 10$* | 4.16 / 0.42 / 0.18 | 3.68 / 0.44 / 0.20 | 6.59 / 0.43 / 0.13 | 3.29 / 0.48 | 0.79 / +0.18 / 0.63 / 0.32 |
| *E1s* | *E1 + SPILL* | 4.14 / 0.44 / 0.18 | 3.52 / 0.51 / 0.27 | 7.10 / 0.32 / −0.01 | 3.19 / 0.54 | 3.63 / +3.49 / 0.18 / −5.69 |
| *E2w10s* | *E2w10 + SPILL* | 4.73 / 0.25 / −0.07 | 3.83 / 0.38 / 0.13 | 8.74 / 0.09 / −0.53 | 3.32 / 0.47 | 1.99 / +1.29 / −0.14 / −1.70 |
| *E3g3s* | *E3g3 + SPILL* | 4.15 / 0.44 / 0.18 | 3.67 / 0.45 / 0.20 | 6.57 / 0.43 / 0.14 | 3.30 / 0.50 | 2.47 / +2.01 / −0.21 / −3.00 |
| *E2w10sK* | *E2w10 + SPILL + monsoon in the gauge target (109 gauge-seasons)* | 4.32 / 0.35 / 0.11 | 3.69 / 0.43 / 0.19 | 7.34 / 0.22 / −0.08 | 3.29 / 0.48 | 1.74 / +0.54 / **0.72** / **0.49** |
| *S1syd* | *E3g10c, hard-rock specific yield halved (`SY_HR_SCALE=0.5`)* | 4.27 / 0.38 / 0.13 | 3.80 / 0.40 / 0.14 | 6.70 / 0.34 / 0.10 | – | 0.75 / +0.13 / 0.69 / 0.37 |
| *S2rchd* | *E3g10c, rain-recharge factor fitted (`ANCHOR=none`)* | **4.04** / **0.47** / **0.22** | **3.50** / **0.52** / **0.28** | 6.73 / 0.37 / 0.09 | – | 0.79 / +0.16 / 0.64 / 0.28 |
| *S3shrd* | *E3g10c, well factor shrunk less (`K_SHRINK=2`)* | 4.17 / 0.41 / 0.17 | 3.67 / 0.44 / 0.20 | 6.69 / 0.39 / 0.10 | – | 0.80 / +0.12 / 0.61 / 0.30 |
| *S4rchK* | *S2rchd + monsoon in the gauge target, $w_Q = 3$ (109 gauge-seasons)* | 4.21 / 0.42 / 0.15 | 3.53 / 0.51 / 0.26 | 7.41 / 0.31 / −0.10 | – | 2.51 / +0.36 / −0.12 / −0.37 |
| E5scr | E3g10c with regulated gauges screened out (`GAUGE_SCREEN=1`; 4 gauges, 37 gauge-seasons): new KRU default | 4.08 / 0.45 / 0.21 | 3.59 / 0.48 / 0.24 | 6.56 / 0.39 / 0.14 | – | 0.84 / +0.08 / 0.39 / −0.01 |
| *S2scr* | *E5scr, rain-recharge factor fitted* | 4.93 / 0.31 / −0.16 | 3.62 / 0.47 / 0.22 | 10.14 / 0.19 / −1.06 | – | 0.80 / +0.12 / 0.55 / 0.11 |
| E5scrA1 | E5scr on the dataset's MWS links (`91 --dataset`; plan A1) | 4.08 / 0.45 / 0.21 | 3.59 / 0.48 / 0.24 | 6.56 / 0.39 / 0.14 | 3.20 / 0.53 | 0.84 / +0.08 / 0.39 / −0.01 |
| *E6lat* | *E5scr + deep-store lateral flow (`DEEP_LAT=1`)* | 4.06 / 0.46 / 0.21 | 3.55 / 0.50 / 0.25 | 6.61 / 0.39 / 0.12 | 3.20 / 0.53 | 0.85 / +0.07 / 0.37 / −0.04 |
| *E6well* | *E5scr + pumping limited by well depth (`WELL_LIMIT=1`), MI6 matched by tehsil name only* | 4.05 / 0.46 / 0.22 | 3.60 / 0.48 / 0.23 | 6.35 / 0.44 / 0.19 | 3.25 / 0.51 | 0.85 / +0.07 / 0.34 / −0.04 |
| *E6* | *both, name-only matching* | 4.07 / 0.45 / 0.21 | 3.57 / 0.49 / 0.24 | 6.58 / 0.39 / 0.13 | 3.21 / 0.53 | 0.86 / +0.07 / 0.32 / −0.07 |
| *E6well2* | *E6well, MI6 matched by state and tehsil with spelling aliases* | 4.09 / 0.44 / 0.20 | 3.58 / 0.49 / 0.24 | 6.64 / 0.34 / 0.11 | 3.23 / 0.52 | 0.85 / +0.10 / 0.38 / −0.02 |
| *E62* | *both, corrected matching* | 4.38 / 0.35 / 0.09 | 3.85 / 0.39 / 0.12 | 7.05 / 0.26 / 0.00 | 3.26 / 0.51 | 0.86 / +0.08 / 0.34 / −0.05 |
| *E6well3* | *E6well2, shallow tube wells with the shallow store, wells weighted by water pumped, depth spread at least 15%* | 4.11 / 0.43 / 0.19 | 3.61 / 0.47 / 0.23 | 6.65 / 0.35 / 0.11 | 3.23 / 0.52 | 0.85 / +0.09 / 0.37 / −0.03 |
| *E6b1* | *E5scr + a bottom to the hard-rock shallow store (`SHALLOW_BOTTOM=1`)* | 4.09 / 0.45 / 0.20 | 3.59 / 0.48 / 0.24 | 6.61 / 0.39 / 0.12 | 3.22 / 0.52 | 0.84 / +0.08 / 0.41 / 0.01 |
| *E6b2* | *E6b1 + specific yield falling with depth (`SY_LAYERS=1`)* | 4.73 / 0.30 / −0.07 | 4.08 / 0.34 / 0.01 | 7.91 / 0.25 / −0.26 | 3.32 / 0.46 | 0.79 / +0.10 / 0.54 / 0.15 |
| *E6b1b* | *E6b1 on the current code (shallow tube wells assigned per tehsil by depth; return flow cut with pumping)* | 4.07 / 0.46 / 0.21 | 3.58 / 0.49 / 0.24 | 6.55 / 0.43 / 0.14 | 3.24 / 0.52 | 0.85 / +0.09 / 0.39 / −0.02 |
| *E7a* | *E5scr + stage-1 prior on node drainage (σ 1.9)* | 4.10 / 0.44 / 0.20 | 3.59 / 0.48 / 0.24 | 6.67 / 0.40 / 0.11 | 3.17 / 0.54 | 0.85 / +0.10 / 0.40 / −0.02 |
| *E7b* | *E7a + rain-recharge factor fitted (`ANCHOR=none`)* | **3.89** / **0.52** / **0.28** | **3.49** / **0.53** / **0.28** | **5.99** / **0.53** / **0.28** | 3.19 / 0.54 | 0.80 / +0.13 / 0.55 / 0.10 |
| *E7d* | *E7b + GRACE (weight 1)* | 3.92 / 0.51 / 0.27 | 3.48 / 0.53 / 0.28 | 6.16 / 0.48 / 0.24 | 3.17 / 0.55 | 0.80 / +0.15 / 0.56 / 0.09 |
| *E7f* | *E7b + GRACE (weight 100)* | 3.96 / 0.50 / 0.25 | 3.53 / 0.51 / 0.26 | 6.18 / 0.48 / 0.23 | 3.21 / 0.53 | 0.80 / +0.14 / 0.56 / 0.10 |
| E7g | E7f with the recharge factor capped at 2 (`A_MAX=2`) | 4.00 / 0.48 / 0.24 | 3.55 / 0.50 / 0.25 | 6.29 / 0.47 / 0.21 | 3.23 / 0.53 | 0.80 / +0.13 / 0.56 / 0.09 |
| *E7j* | *E7g + `SPILL=1` (water above the surface to the stream as drainage)* | 4.16 / 0.42 / 0.18 | 3.71 / 0.43 / 0.19 | 6.50 / 0.39 / 0.15 | 3.24 / 0.50 | 1.68 / +1.20 / 0.04 / −1.82 |
| E7k | E7g + lateral flow capped (`LAT_CAP=1`): new KRU default | **3.93** / **0.51** / **0.26** | **3.50** / **0.52** / **0.27** | 6.15 / 0.50 / 0.24 | 3.18 / 0.54 | 0.80 / +0.14 / 0.56 / 0.09 |
| *E7l* | *E7k + `SPILL_QUICK=1` (water above the surface booked as quick runoff)* | 3.96 / 0.50 / 0.25 | 3.51 / 0.52 / 0.27 | 6.28 / 0.48 / 0.21 | 3.20 / 0.54 | 0.80 / +0.14 / 0.57 / 0.09 |
| *E7m* | *E7k, March–May recharge moved to the next monsoon (`Z_RECH=next`)* | **3.85** / **0.54** / **0.29** | **3.39** / **0.56** / **0.32** | 6.20 / 0.50 / 0.23 | 3.54 / 0.53 | 0.80 / +0.15 / 0.57 / 0.09 |
| *E7n* | *E7k, March–May recharge dropped (`Z_RECH=none`)* | 4.01 / 0.49 / 0.23 | 3.54 / 0.51 / 0.26 | 6.42 / 0.44 / 0.17 | 3.96 / 0.48 | 0.81 / +0.12 / 0.55 / 0.07 |
| *E7o* | *E7k, half the March–May recharge carried to the next monsoon, half lost (`Z_RECH=carry:0.5`)* | 3.88 / 0.53 / 0.28 | 3.37 / 0.57 / 0.33 | 6.39 / 0.47 / 0.18 | 3.76 / 0.51 | 0.80 / +0.12 / 0.55 / 0.09 |
| *E7p* | *the same with a quarter carried (`carry:0.25`)* | 3.96 / 0.51 / 0.25 | 3.46 / 0.54 / 0.29 | 6.46 / 0.47 / 0.16 | 3.86 / 0.49 | 0.81 / +0.14 / 0.55 / 0.07 |
| *E7q* | *E7k, channel seepage ramped over 1.5 m below $d_0$ (`CHANNEL_RAMP=1.5`)* | 3.98 / 0.49 / 0.25 | 3.53 / 0.51 / 0.26 | 6.26 / 0.49 / 0.21 | 3.19 / 0.54 | 0.80 / +0.14 / 0.57 / 0.09 |
| *E7h* | *E5scr + shallow wells' May trends as a target (`SHALLOW_TREND=1`)* | 4.05 / 0.46 / 0.22 | 3.58 / 0.49 / 0.24 | 6.46 / 0.41 / 0.16 | 3.20 / 0.53 | 0.84 / +0.09 / 0.39 / −0.01 |
| *E7i* | *E7g + `SHALLOW_TREND=1`* | 4.28 / 0.40 / 0.13 | 3.54 / 0.51 / 0.26 | 7.67 / 0.28 / −0.18 | 3.25 / 0.52 | 0.80 / +0.13 / 0.56 / 0.09 |
| *E7c* | *E5scr + GRACE yearly storage (weight 1)* | 4.05 / 0.46 / 0.22 | 3.59 / 0.48 / 0.24 | 6.44 / 0.41 / 0.17 | 3.18 / 0.53 | 0.85 / +0.08 / 0.36 / −0.03 |
| *E7e* | *E5scr + GRACE (weight 100)* | 4.09 / 0.45 / 0.20 | 3.58 / 0.49 / 0.24 | 6.62 / 0.40 / 0.12 | 3.20 / 0.53 | 0.83 / +0.10 / 0.43 / 0.01 |
| *E6b3* | *E5scr + terrain: plain/non-plain indicator on the well factor (`AMP_EXTRA=thickness,terrain`) and ridge + slope share on $k$ (`K_COV=terrain`)* | 4.15 / 0.42 / 0.18 | 3.71 / 0.43 / 0.19 | 6.45 / 0.42 / 0.17 | 3.29 / 0.49 | 0.78 / +0.12 / 0.60 / 0.14 |

**What the runs show.**

- *B4's parameters do not carry over.* Transferred unchanged (E0), they predict the KRU wells worse than no change
  (skill −0.11; deep-store wells −0.37), and they put several times too much baseflow in the rivers: a bias of +3.1 in
  $\log(\text{mm}+1)$, so modelled (mm + 1) is about 22 times the observed. Parameters fitted on scattered tehsils in other
  basins describe those tehsils, not a region.
- *Refitting on the basin's own wells helps a lot (E1).* Spatial RMSE falls from 4.83 to 4.16 m and r rises from 0.29
  to 0.43, even with whole districts left out. But fitting wells alone leaves the baseflow bias where it was (+3.10):
  the wells cannot tell how much of the dry-season fall in head is drainage to rivers and how much is pumping (§6.1).
- *Streamflow at weight 1 helps the wells too (E2).* The gauges lower the drainage coefficient $k$ in 12 of 13
  regions (e.g. basalt 750–1000 mm 0.63 → 0.10, granite-gneiss < 750 mm 0.44 → 0.16) and raise the threshold $d_0$
  (10 regions) and the exponent $\beta$ (12 regions) a little. Less drainage means more of the dry-season fall is pumping, and the left-out wells
  improve: all wells 4.16 → 4.05 m, deep-store wells most (7.20 → 6.66 m, skill −0.04 → 0.11). Baseflow bias falls
  from +3.10 to +2.44, still far too much flow. Temporal skill is unchanged (3.16 vs 3.19 m).
- *At $w_Q = 3$ the baseflow level is right but the wells lose (E2w3).* The bias almost vanishes (+0.25; KGE
  −4.93 → −0.21), but left-out wells get worse (4.24 m, r 0.40) and the baseflow correlation drops (0.36 → 0.17):
  the fit lowers drainage everywhere without yet finding a pattern that suits both targets.
- *At $w_Q = 10$ both targets are matched about as well as either alone (E2w10).* Baseflow is unbiased (+0.06) and
  its correlation is the best of all runs (0.45); left-out wells are back to the E1 level (4.15 m against 4.16 m),
  and deep-store wells are the best of all runs (6.61 m, skill 0.13). The fit gets there by a much smaller
  drainage coefficient in every hard-rock region (median $k$ 0.47 in E1, 0.03 in E2w10) and a steeper recession
  (exponent $\beta$ 1.0–1.2 → 1.9–2.7): drainage stays small until the water table nears the stream threshold
  $d_0$ and then rises fast. No parameter sits at a bound, though $k$ in wet basalt (0.005) is close to zero. So the conflict at $w_Q = 3$ was a local compromise, not
  a contradiction between the targets; with the gauges given enough weight the fit moves to a different shape of
  recession that both accept.

- *Drainage by group (E3).* At $w_Q = 1$, letting $k$ vary by tehsil or by gauge catchment makes the left-out wells
  worse (4.27–4.29 m): with the wells dominating the fit, the group effects soak up well errors rather than real
  differences, and a left-out district gets the regional value back. At $w_Q = 3$ the gauge effects help (E3g3):
  the best left-out wells so far (4.10 m, r 0.45) and the best deep-store wells (6.36 m, skill 0.19), with baseflow
  nearly unbiased (+0.34, r 0.44). Its gauge multipliers are all small (×0.02 to ×0.07), which says again that the
  regional $k$ is too large everywhere rather than that catchments differ. The tehsil effects range from ×0.05
  (Ramdurg) to ×5.6 (Gokak).

- *Gauge-catchment drainage at $w_Q = 10$ gives the best wells (E3g10)*: 4.05 m, r 0.47, with dry-season baseflow
  nearly unbiased (+0.12, r 0.51). Per-tehsil drainage at the same weight (E3t10) is a little worse on both.
- *Capping channel seepage (E3g10c) is the working default for KRU.* It removes the cause of the flooded shallow
  stores (below), costs 0.07 m on the left-out wells (4.12 m) and gives the best dry-season baseflow of all runs
  (bias +0.07, r 0.64, KGE 0.36). At the example MWS of §13, channel seepage falls from 75–111 mm a season to 0–31 mm
  and the shallow water table stays 3–7 m below the surface instead of at it. With the cap, SPILL is rarely
  triggered and, fitted, makes both targets worse (E3g10cs); adding the monsoon to the gauge target (E3g10csK)
  matches the seasonal shape (r 0.68, KGE 0.40 over all seasons) at a cost to the wells (4.49 m). SPILL stays
  available as a mass-balance guard, off by default.
- *A single tehsil left out is not easier than a district (E1t).* Leaving out one tehsil gives 4.30 m against 4.16 m
  for a district (E1); the deep-store wells are worse (7.93 against 7.20 m). So the neighbours in the fit do not leak
  information into the left-out tehsil, and the district test is not harsher in practice; the tehsils of a district
  differ more from each other than the district does from its region.

**Where the model works.** Figure 7 compares the runs region by region and Figure 8 gauge by gauge; Figure 9 gives the
default run's (E3g10c) seasonal swing by region and store, Figures 10 and 11 its well series and summaries.

- *By aquifer.* Basalt holds most wells (277 shallow-store wells in 46 tehsils): RMSE 3.78 m against 4.31 m for no
  change (skill 0.12, r 0.48). Granite-gneiss shallow wells (80) have smaller changes and little skill (2.81 against
  2.98 m); schist-quartzite (30) almost none (4.35 against 4.59 m). Deep-store wells gain most where there are
  enough of them: basalt 7.22 against 8.27 m (20 wells), granite-gneiss 3.78 against 4.03 m (18).
- *By region.* The best groups are wet basalt shallow wells (> 1000 mm, 101 wells: skill 0.18, r 0.59), dry basalt
  deep wells (< 750 mm: 0.15, r 0.54) and dry sedimentary deep wells (0.16, r 0.61). The worst are the
  granite-gneiss and schist groups with under 20 wells, where skill is 0.00–0.05. Refitting on the basin (E0 → E1)
  helped most in schist-quartzite < 750 mm (7.33 → 4.62 m) and sedimentary < 750 mm deep wells (14.9 → 7.9 m),
  regions that were barely represented in the pilot fit. Streamflow (E1 → E2w10) helped wet basalt deep wells most
  (9.94 → 5.25 m), where E1 had drained too much.
- *The swing is too small.* Across regions the model's mean seasonal swing is a fraction of the wells' (basalt
  shallow wells 1.3–2.8 m against 5.9–6.2 m; Figure 9). In Figure 11 the predicted monsoon rise is about a third
  of the measured one and the dry-season fall is close to zero at most wells. This is now the largest error, and it
  is the same in all runs, so it does not come from drainage; candidates are specific yield in basalt, the monsoon
  recharge prior and the shrinkage of the well factor $A_w$ (median 0.75).
- *The deep store declines too fast.* The model's deep store falls by about 0.4 m a year in most tehsils, while the
  deep wells' long-term trend is near zero (Figure 11d).
- *Baseflow is near zero in most dry seasons.* Observed dry-season baseflow at the six gauges is 0–40 mm, and zero
  in many years, with peaks in a few wet years (2019, 2022). E0–E2 put 60–100 mm into the rivers every year
  (Figure 8); E2w10 gets the level (2–3 mm) but not the peaks, which may be late recession after a wet monsoon or
  releases from small reservoirs not in GDW.

**Screening regulated gauges (E5scr).** Two-thirds of the observed dry-season baseflow values (45 of 67
gauge-seasons) are exactly zero. In the dry season much of that is real: rivers above the dams in this basin run dry
by March. But the daily record shows that at some gauges the zeros are not natural. At Karad and Warunji the
discharge is zero on 28% of August days and 61–74% of September–October days, and in August it is either exactly 0
or at least 59 m³/s, with nothing in between: the mark of regulated releases switched on and off, or of low flows
booked as zero, not of a river drying. The 31%-above-dams rule does not catch these gauges. `GAUGE_SCREEN=1` drops a
gauge as regulated when more than 10% of its measured July–September days are zero and the 5th percentile of its
non-zero July–September flows is above a tenth of their median, and at the gauges kept, counts runs of 3 or more zero
days in July–September as missing. In KRU it drops 12 of the basin's gauges, among them three of the six inside the model
(Karad, Warunji and Talikot); Samdoli, Sadalga and Targaon remain, with 37 gauge-seasons. The refit
(E5scr) is slightly better on the wells (4.08 m, skill 0.21, against 4.12 m and 0.19) and becomes the KRU default.
Its baseflow score is on fewer, harder gauge-seasons and is not comparable with the others. Freed from the regulated zeros, it also
gives more baseflow at the screened gauges (Karad, Warunji, Talikot in Figure 12), closer to their observed seasonal means.

**Inputs refreshed on the dataset's graph (A1, E5scrA1).** KRU's MWS links now come from the pan-India graph in
useful-water-datasets (`derived/mws_connectivity`, the graph CoRE is to receive) instead of KRU's own raster walk;
the two are built by the same method and agree on 21,004 of 21,007 basin-04 MWS (the dataset adds a downstream link
for three MWS that ended in pits). Gauge catchments in the joint fit (53) use the same graph. Gauge 042 (Upper Krishna
Division, Pune) sits on a tributary matched to the main river's MWS (raster catchment 3,024 km² against 9,652 km² on
the graph); it was already out of the fit, which takes only gauges whose match is flagged `ok`. The other 58 gauges'
raster and graph areas agree within 7%, so the planned switch to graph areas for the mm conversion changed nothing in
KRU and was not made; where the two differ, the gauge is dropped (stage 1 will apply the same rule). E5scrA1 scores
exactly as E5scr: the three changed links are outside KRU. Adopted.

**Deep lateral flow and pumping limited by well depth (A2, E6).** Two features, each a switch:

- *Deep lateral flow* (`DEEP_LAT=1`): Darcy flow between neighbouring hard-rock deep stores, as between shallow
  stores, with its own transmissivity $T_2$ per region (0.5–500 m²/day, prior the sub-type's CGWB exploratory
  value). Alone (E6lat) it helps the shallow wells slightly (3.55 m) and not the deep ones. The fitted $T_2$ is poorly
  constrained: in one region it moved from 127 to 16 m²/day between E6lat and E6. Kept as a switch, off by default,
  until the stage-1 prior or bounds on storage give it something to fit.
- *Pumping limited by well depth* (`WELL_LIMIT=1`): each season, the share of an MWS's wells shallower than the
  water table cannot pump; pumping = demand × (1 − dry share), the rest reported as shortfall (lost to users, not
  drawn from the aquifer), return flow reduced with it. Well depths: the 6th MI Census village medians and 75th
  percentiles of the MWS's tehsil, as lognormals weighted by wells in use (dug wells for the shallow store, tube wells
  for the deep; both in alluvium). The water depth compared is anchored, because the model's absolute depths are
  weak (§13.6): each November it is reset to the measured depth (the MWS's own wells for 366 MWS, the median of its
  tehsil's MWS of the same class for 4,056, the model's own for 93), and the model's change is added after that.
  The first runs matched MI tehsils by name alone, which left 842 MWS unmatched (spellings such as Savadatti/Soundatti,
  Belagavi/Belgaum) and mixed same-name tehsils across states (Khanapur, Ron, Shahpur, Patan); with matching by
  state and tehsil and an alias table (`config/mi6_tehsil_alias.csv`) 4,471 of 4,515 MWS have depths. E6well's
  apparent gain on the deep wells (6.35 m) did not survive the corrected matching (E6well2: 6.64 m against E5scr's
  6.56 m); 9% of pumping demand goes unmet, almost all of it from tube wells, and with deep lateral flow added
  (E62) the wells' error rises to 4.38 m. **E5scr stays the KRU default.** The limit stays a switch for the
  what-if queries (U4, U5), where wells going dry is the answer asked for; its anchoring on tehsil medians is the
  first suspect and is being checked.

  *Why E6well2's shortfall was too large, and the fix (E6well3).* In E6well2, 12 tehsils held 81% of the unmet
  pumping and Koregaon, Khatav, Wai (Satara) and Kagal (Kolhapur) lost 44–53% of their demand. There, 55–64% of the
  MI Census tube wells are *shallow* tube wells, 5–12 m deep (dug wells 9–11 m; medium tube wells 40–50 m, deep ones
  about 100 m), and all tube wells had been pooled into the deep store's depth curve, so the deep store's wells
  counted as dry once its water table passed about 15 m. The share of shallow pumping that the model moves to the
  deep store (`SEMI`) was also limited by those tube wells, not by the dug wells that pump it. Many villages report
  one depth for all their wells (75th percentile equal to the median), which made the dry share jump at one depth.
  E6well3 puts shallow tube wells with the dug wells (shallow store), weights wells by the water they pump
  (horsepower × hours, from the MI Census) instead of by number, gives each village's depths at least a 15% spread,
  and limits the moved share by the shallow wells. The unmet share falls from 8.4% to 2.0% of demand (area-weighted;
  Koregaon 47% → 9%, Wai 53% → 4%, Kagal 45% → 3%), now led by Jath and Khatav, the driest tehsils. The wells'
  scores barely move (all 4.11 m, deep 6.65 m), still a little worse than E5scr. The tehsils with the large
  shortfalls have no deep observation wells, so the limit is not tested by the wells where it bites most. **Adopted
  for the what-if queries (U4, U5: E6well3 settings), not for the default fit, which stays E5scr.**

  *Where unmet demand goes.* Nowhere: it is water not withdrawn, a loss to the users, and return flow falls with it;
  nothing is moved to the other store, to neighbours or to surface water, though leakage and lateral inflow grow on
  their own as the water table falls. In the 2017–24 fit the pumping is an input (CGWB block extraction spread by
  ET-based crop water use), so a shortfall there says the modelled levels could not have supplied it: the input is too
  high locally, the well depths or bottom too shallow, or the water came from sources the model does not carry
  (deepened bores, tankers, tanks, canals); this is part of why the limit does not improve the fit. Decided: unmet in
  the calibration; in the what-ifs, a switch moves part of the unmet shallow demand to the deep store (wells deepened,
  up to the share of deep wells still working), and the shortfall is also reported as irrigated area lost per MWS.

**On $d_0$.** $d_0$ is the drainage level, fitted per region: drainage to streams is $k\,S_{y1}\,1000\,(d_0 - d_1)^{\beta}$
when the water table is above it and zero below, and streams lose water to the aquifer only where the water table is
below it. Making it seasonal or fortnightly was considered and not adopted: the stream beds do not move with the
seasons, two well readings a year cannot separate a seasonal $d_0$ from $k$, $\beta$ and recharge, and the seasonal
change in how much of the network meets the water table is what $\beta > 1$ already gives. If baseflow asks for a
seasonal term, it goes on $k$ (or $k$ tied to drainage density), tested against the gauges.

**Aquifer storage (A2b, agreed, not yet run).** The model has no aquifer bottom or thickness, so it cannot say how
much room an aquifer has, which is what decides whether recharge works can add storage. WELL Labs' monitoring of
recharge pits in Jalna (Marathwada, 2024–25) found the weathered basalt thin, with $S_y$ about 0.02, filling early in
the monsoon (waterlogging from lack of storage, not from impermeable black soil), ridges draining faster than
valleys, and no measurable effect of the pits on water levels. Planned: a bottom to the shallow store at the 75th
percentile of the MI dug-well depths (dug wells reach the base of the weathered zone), checked against Pelletier
regolith thickness; specific yield falling with depth in two layers; the room left at the end of the monsoon and the
whole bucket per MWS; recharge from U6 works capped by that room, the rest reported as rejected and routed as
baseflow; a map of room and of how often the aquifer fills; and ridge, slope and valley groups of CoRE's 11 terrain
classes, at each observation well (a swing factor per group) and as MWS shares (covariates on $k$ and $d_0$). CGWB
"dry" readings were ruled out earlier as poor data. NAQUIM aquifer thickness (district reports for all states, one
aquifer table per district with ranges only, plus per-well annexures; partly scrambled when extracted) is left for
later. The fill timing within the monsoon waits for the fortnightly step and the daily-rainfall check.

*Bottom and layered specific yield (E6b1, E6b2).* The bottom (75th percentile of the tehsil's dug and shallow
tube-well depths; median 36 m, 10th–90th percentile 14–40 m over the 4,468 hard-rock MWS that have one) almost never
stops pumping (about 1 Mm³ in eight years) and leaves the wells' scores unchanged (E6b1: 4.09 m). What it adds is
the storage answer: the bucket between $d_0$ and the bottom has a median of 504 mm, and at the end of the monsoon
the median MWS-year has no room left: in 67.5% of MWS-years less than 10 mm. In most years the weathered zone is
full after the monsoon, as WELL Labs found in Jalna, so works there add little lasting storage. Specific yield
falling below the split depth (E6b2; fitted factor $m$ 0.23–0.58 by region) shrinks the bucket by about 30% (353 mm)
and makes the wells clearly worse (4.73 m; deep 7.91 m, worse than no change), though baseflow improves (r 0.54):
rejected. The bottom is adopted for the storage outputs and the U6 cap (no new fitted parameter, so it can be added
to E5scr at query time), not for the default fit. Both runs used shallow tube wells in the shallow group everywhere;
in north Karnataka these are about 35 m deep (fractured zone), so the bottoms there are too deep. Shallow tube wells
are now assigned per tehsil (with the dug wells only where their median is within 1.5 × the dug wells' 75th
percentile). Rerun with that rule (E6b1b): the wells score as E5scr (4.07 m), the bucket's median is 502 mm, and
69.6% of MWS-years have less than 10 mm of room at the end of the monsoon. The rule moved few wells: only 11 of KRU's
77 tehsils (215 MWS) now put their shallow tube wells with the deep store, because in north Karnataka the MI Census
dug wells are deep too (75th percentile 38 m in Gadag, 56 m in Ron), so the 35 m shallow tube wells there fall
within 1.5 × of them. Those dug-well depths are doubtful for a weathered zone (WELL Labs and NAQUIM give 5–20 m in
the Deccan basalt; Sangli's Aquifer I is 5–20 m thick), so the bottom may be too deep in north Karnataka; an absolute
cap (or Pelletier's regolith thickness, or NAQUIM later) is the open choice. Since the store is full at the end of
most monsoons either way, the U6 answer there does not change.

*Terrain classes checked (09t).* The CoRE terrain raster on the mount (`terrain_raster_fabdam_pan_india.tif`, 30 m,
codes 1–11, undocumented in the file) reproduces the API's per-MWS terrain shares exactly (non-negative regression of
each API share on the raster's class shares, R² = 1.00 for all four groups over the 4,515 KRU MWS), which gives the
grouping: plain = code 5; slope = 6, 8; valley = 1, 2, 4, 9; ridge = 3, 7, 10, 11. Of KRU's 530 observation wells,
462 (87%) sit on plains and only 18–26 in each of the other groups, too few to fit a separate swing factor per group
with districts left out; a single plain/non-plain factor, and the MWS shares on $k$ and $d_0$, are tried first.

*Terrain in the fit (E6b3).* The plain/non-plain indicator on the well factor came out at −0.02 for hard rock: no
effect, as the few wells off the plains suggested. The ridge + slope share on $k$ came out at −0.74 for hard rock
(per standard deviation of the share): MWS with more ridge and slope drain *more slowly* at the MWS scale, the
opposite of the within-watershed picture from Jalna (ridges drain fast towards the valleys). The two are not in
conflict: Jalna's is about where water goes inside a watershed, whereas $k$ is how fast an MWS drains to its streams,
and hilly MWS hold thinner weathered zones and fewer losing reaches. Baseflow improves (r 0.39 → 0.60, KGE −0.01 →
0.14) and deep wells a little (6.56 → 6.45 m), but the shallow wells get worse (3.59 → 3.71 m) and so do all wells
(4.08 → 4.15 m). Not adopted as the default; kept as a switch, and worth trying again with the stage-1 baseflow prior,
which should take over the baseflow it helps with. $d_0$ by terrain was not tried.

**The seasonal swing (S1–S4).** The modelled swing is a third to a half of the wells' (Figure 9). Three levers were
tested on E3g10c, each with districts left out:

- *Smaller specific yield in hard rock* (S1, halved): the swing grows, but unevenly, overshooting badly in
  schist-quartzite 750–1000 mm (9.7 m against 2.9 m in the wells), and the wells' error rises to 4.27 m. Rejected.
- *Recharge fitted instead of held at the CGWB block estimate* (S2): the only lever that helps. The shallow wells'
  error falls from 3.67 to 3.50 m and their correlation rises from 0.45 to 0.52; the modelled swing grows in most
  shallow regions (basalt < 750 mm 1.3 → 2.1 m, granite-gneiss 750–1000 mm 1.35 → 2.15 m, schist-quartzite < 750 mm
  0.05 → 1.0 m), still about half the wells'. The CGWB block recharge appears too low here. But the deep wells get
  worse (6.73 m), and with the regulated gauges screened out (S2scr) the deep wells' error reaches 10.1 m: freed
  recharge then has too little to hold it, and the deep store absorbs it. A freed recharge needs a constraint
  other than the gauges, such as a prior from the daily soil balance (§12.6) or the CGWB figure with a looser prior.
- *Less shrinkage of each well's own factor* (S3): no gain. Rejected.
- *S2 plus the monsoon in the gauge target* (S4): the shallow wells hold (3.53 m) but the deep wells worsen (7.41 m);
  fitted before the screen, it was pulled towards the regulated zeros, so it is to be rerun on the screened gauges.

![Upper Krishna (KRU), runs compared: RMSE of seasonal well changes per region and store with whole districts left out, each run against predicting no change (open circle); groups with 5 or more wells. E3g10c2 is E3g10c refitted on the rebuilt inputs (with the last elevation tile); its scores are the same.](figures/fig_basin_runs_regions_kru.png){width=85%}

![KRU, baseflow per run. (a) Baseflow of the dry season (November–May) per gauge and water year, mm over the gauge's catchment on a log scale (0 at the bottom): observed (black dots; open circles where the observed baseflow is 0, the river dry or the gauge regulated) and each run's final fit (coloured lines). (b) Observed against modelled baseflow for each gauge and dry season (November–February, March–May), log(mm + 1); the line is 1:1. E5scr is fitted and drawn only at the screened gauges (Samdoli, Sadalga, Targaon). E1, whose baseflow is off this scale (it is not fitted to the gauges), is left out.](figures/fig_basin_runs_baseflow_kru.png){width=95%}

![KRU, E5scr: mean seasonal swing by region and store, model (filled) against wells (open), districts left out. Groups with 5 or more wells. The error by region is in Figure 7.](figures/fig_perf_regions_kru.png){width=68%}

![KRU, E5scr: measured depth to water (points) and modelled depth (solid: final fit; dashed: district left out) at one typical well per aquifer type and store, chosen as in Figure 4.](figures/fig_well_timeseries_kru.png){width=72%}

![KRU, E3g10c: measured against predicted with districts left out: mean monsoon and dry-season change per well, net yearly change per well (6 or more changes), and deep-store trend per tehsil.](figures/fig_scatter_kru.png){width=80%}

**Streamflow over time (Figure 12, E3g10 against E3g10c; E2w10sK is discussed below).** Observed baseflow at the target gauges is strongly seasonal: 1–10 mm/day
through the monsoon and the weeks after, close to zero by February. The modelled drainage is nearly flat across the
seasons: about 0.3 mm/day in E1, all year, and about 0.01 mm/day in E2w10. Only the dry seasons are fitted
(`SF_SEASONS=R,Z`), so the gauges can only push drainage down, and E2w10 met them by making drainage tiny everywhere.
That has a cost the scores do not show: with almost no drainage, the shallow store of many MWS fills to the surface
in the monsoon, and the simulation clipped the depth at zero, so the excess water left the balance unaccounted for
(at the U4–U6 example MWS, up to 160 mm in a season). This also flattens the monsoon rise at the wells. Two changes
follow: water above the surface now leaves as rejected recharge and is counted as drainage (`SPILL=1`), and the
monsoon season is added to the gauge target, so that the rejected recharge has to appear as monsoon baseflow.

With SPILL alone (E2w10s, E3g3s) the wells get worse and the dry-season baseflow is too high again (bias +1.3 to
+2.0): the spilled water now reaches the gauges in the dry season too. With the monsoon also in the target
(E2w10sK) the modelled drainage follows the seasonal shape of the observed baseflow (about 1 mm/day in
the monsoon, 0.01–0.1 mm/day in the dry season; r 0.72 and KGE 0.49 over all seasons), at a cost to the left-out
wells (4.32 m). Why the stores fill in the first place turned out to be the *channel* term: 5% of all surface runoff
arriving from upstream seeps into each MWS (§3.3). On the scattered pilots few MWS had much upstream; in a basin an
MWS on a main river receives the runoff of thousands of km², and 5% of it is 100–300 mm a season over the MWS (at
the example MWS of §13, 111 mm in one summer and 301 mm in the 2019 monsoon), even where the stream should be
gaining from the aquifer. Real channel losses are limited by the wetted channel area and stop where the water table
reaches the stream bed. `CHANNEL_CAP` holds seepage to at most 0.2 mm/day over the MWS and only where the water
table is below the drainage threshold $d_0$; the results of the capped runs are in the table above (E3g10c, E3g10cs, E3g10csK).

*Why Figure 12 compares fortnights with seasons.* The soil and surface step runs by fortnight, but the groundwater
step, and so the drainage to streams, runs by season (§3.3): the model has one drainage value for each of the three
seasons. Figure 12 therefore shows the observed baseflow as fortnightly means, which keep its shape, against the
model's seasonal steps; the black bars give the observed means over the same three seasons, which is the
like-for-like comparison. The comparison makes the main limit plain: the model does not track the peaks and troughs of
baseflow. In the default run (dry seasons fitted) the modelled drainage is 0.001–0.08 mm/day in every season, while
the observed baseflow rises to 1–10 mm/day in the monsoon and falls to near zero by February; the monsoon is
under-estimated a hundred times or more, and nothing can vary within a season. Tracking the hydrograph needs
two things: the monsoon in the gauge target (E2w10sK showed that the seasonal shape can be matched, at a cost to the
wells), and a groundwater step by fortnight, so that recharge and drainage can rise and recede after each spell of
rain. The second is a change to the model (the stores, Darcy flow and the well factor are now seasonal) and is
listed in §12.6.

![KRU: observed baseflow at the gauges inside the model with at least 100 days of record, as means over the model's seasons (black bars; June–October, November–February, March–May) and as fortnightly means (thin grey), with daily discharge faint behind; against the modelled drainage of all MWS upstream, as a mean per season (coloured steps): E3g10c2 and E5scr (regulated gauges screened out). "Regulated": dropped by the screen, not fitted. Log scale; values below 0.001 mm/day drawn at 0.001.](figures/fig_streamflow_kru.png){width=85%}

### 12.6 Next steps

1. Finish E1t (one tehsil left out, for comparison with §10).
2. The monsoon in the gauge target without losing the wells: monsoon baseflow includes interflow that the model
   does not carry, so fit the monsoon season with a lower weight or to the recession only.
3. The seasonal swing: of the three levers tried (S1–S3), only a fitted recharge helps, and it needs a constraint
   other than the gauges. Rerun S4 on the screened gauges; abstraction from rivers ($\hat E$, MI Census lift
   schemes), and dry-season pumping from MI and CGWB as targets in their own right.
4. Leave one gauge out to get a spatial score for baseflow. A groundwater step by fortnight, so that drainage can
   follow the baseflow hydrograph (Figure 12).
5. Rerun KRU with the last missing elevation tile (N16 E075) in place; then upper Bhima and the other Krishna
   sub-basins, in drainage order.
6. Pair GRRR outlets by their own upstream areas; add Chuphal & Mishra as a check.
7. *Recharge timing from a daily soil balance (future task).* Rain recharge is fixed in amount at the CGWB block
   estimate and spread over seasons and years by the spill of a monthly soil bucket (62), in which a month's ET is
   taken out of its rain at once. CoRE's runoff is computed daily with the 5-day antecedent rainfall and published
   as fortnightly sums, so P − runoff already carries the effect of intense against uniform rain; but the monthly
   netting does not: in a month with one large storm the soil fills and drains below the roots within days, before
   most of the ET, while the monthly bucket nets the month's ET first and shows little spill. Erratic years then look
   drier than they were, which would blur the year-to-year anomalies (the weakest part of the fit) and may help
   explain why the swing deficit is largest in the dry regions. *Quick check first:* from daily rainfall (IMD gridded
   0.25°), an erratic-rain index per MWS and year (the share of monsoon rain in its 5 wettest days); if the wells'
   anomaly errors follow it, *then the fix:* a daily soil bucket per MWS with daily rain, CoRE's fortnightly runoff
   split over the days by a daily SCS-CN with the same 5-day antecedent rule (so the fortnightly sums still match),
   MODIS ET from its 8-day composites capped by the soil water, and recharge timing (and, as a variant, its amount)
   from the daily spill.
8. *Query scripts for the use-cases.* `96_query.py` on a fitted run: U1, U1.1 and U2 for an MWS or village; U3 with
   chosen drought years; U4 with an industry type or a draw; U5 with a number of bores or the largest sustainable;
   U6 with crop changes and works, each writing a table and the community figure.

### 12.7 A two-stage prior from the basin's gauges

*Why.* After the regulation screen only four gauges inside KRU (37 gauge-seasons) are fitted, too few to pin the
drainage terms down or to let the recharge factor be freed (S2scr: deep wells 10.1 m). Gauges across the whole
Krishna basin carry information on how much baseflow a catchment of a given climate, size and regulation gives in
each season. Stage 1 learns that from coarse inputs and scores it on gauges it has not seen; stage 2 (53) takes its
predictions at large nodes inside KRU as soft priors on the modelled drainage, weighted by 1/σ².

*Stage 1* (`98_stage1.py`). Inputs per gauge catchment (MWS upstream on the graph), all from CoRE's fortnightly
hydrology for the basin's 21,007 MWS (fetched for this; 23 MWS in three Telangana tehsils return no data): the
season's P − runoff − ET and the two seasons before (mm/day), the season's rain, log catchment area, the share above
dams and drainage density (B1's `dline` store). Target: log(seasonal mean Lyne–Hollick baseflow + 0.01 mm/day),
seasons with 90% of days measured, 2017–24, gauges kept by the regulation screen, matched `ok`, at most 80% above
dams (the share is a feature; with the 31% rule of the micro-watershed fit only 6 gauges remained, too few). Ridge
regression on standardised features, its strength chosen by leave-one-gauge-out error.

| Training set | Gauges / seasons | Leave-one-gauge-out RMSE (log) | r | Skill vs seasonal mean |
|---|---|---|---|---|
| all screened gauges | 20 / 243 | 1.40 | 0.78 | 0.41 |
| without the four KRU stage-2 gauges | 17 / 189 | 1.16 | 0.84 | 0.63 |

The second set is used, so that stage 2 does not count the KRU gauges' data twice. Its own errors understate the
spread inside KRU: the KRU gauges, left out in the first set, have an RMSE of about 1.9 (003 1.42, 007 2.05, 040
2.20), so stage 2 uses σ = 1.9 (a factor of about 6 either way: a weak prior). The prior is set at 44 nodes of KRU
(MWS draining at least 500 km², all upstream inside KRU, thinned to one where the drainage enters a new doubling class
so the same river is not counted many times), with the dam share set to 0 (the model's drainage is natural flow).

*Stage 2* (`STAGE1=stage1_prior_KRU.csv STAGE1_SIGMA=1.9` in 53): one residual per node and dry season,
(log(modelled drainage above the node + 0.01) − stage-1 mean) / σ. Runs E7a (E5scr + the prior) and E7b (+ the
recharge factor freed, `ANCHOR=none`) are running.

*GRACE* (`99_grace_subbasin.py`; JPL mascons RL06.3 CRI, each MWS takes the 0.5° cell holding its centroid, 33 cells
over KRU, area-weighted). The water year's change in total storage is taken from April–May to April–May, when soil and
small surface stores are near their dry state, so it is mostly groundwater plus the large reservoirs. The GRACE /
GRACE-FO gap leaves out 2017 and 2018. In 53 (`GRACE=grace_KRU_yearly.csv`) the model's yearly storage change is
computed from its depths (−Δ depth × $S_y$, both stores, area-weighted) and compared with GRACE, residual
(model − GRACE) / 40 mm per water year.

*A leak found on the way: water dropped at the surface.* The balance's storage term $\Delta S_1$ and the storage from
the depths differ by about 47 mm a year in E5scr (68 in E7g): when a season's gain would lift the water table above
the ground, the depth is clipped at 0 and the excess is lost from the books (`SPILL`, which sends it to the stream as
drainage, is off; it worsened the baseflow in E3g10cs). The table is at the surface at the end of 18% of MWS-seasons
in E5scr (27% of monsoons), most in schist 750–1,000 mm (45%), basalt 750–1,000 mm (36%) and sedimentary > 1,000 mm
(31%). Three alluvium MWS in Gokak (Belagavi; region alluvium < 750 mm, no wells to hold its transmissivity) drop
about 9,800 mm a year each: lateral flow is computed once a season from the starting levels, and with the fitted
$T$ of 2,078 m²/day across a 9.9 km shared border it moves four to five times the water that would level the pair,
so their tables swap between the surface and the 200 m floor every season (±56,000 mm). `LAT_CAP=1` limits each
pair's flow in a season to half the volume that would level their tables (E7k: E7g with the cap; E7j: E7g with
`SPILL=1`, which sends the water reaching the surface to the stream). The deep store has no such leak.
Comparisons of the balance terms with GRACE are therefore made with the storage from the depths, which the GRACE term
in the fit also uses:

| Water year (mm) | 2019 | 2020 | 2021 | 2022 | 2023 | 2024 | Mean | r with GRACE |
|---|---|---|---|---|---|---|---|---|
| GRACE | +106 | +72 | +101 | −27 | −93 | +44 | +34 | – |
| E5scr | +56 | +56 | +29 | +15 | −26 | +18 | +25 | 0.89 |
| E7g | +80 | +70 | +51 | +9 | −20 | +23 | +36 | 0.93 |

Both follow GRACE closely in pattern; E7g's mean matches it. The model's storage does not drift; what drifts is the
balance's books, through the water dropped at the surface. (An earlier reading of the balance terms, which suggested
that E5scr gained twice and the freed-recharge runs three to four times GRACE's storage, counted that dropped water as
storage and is withdrawn.)

*Stage-2 results (E7a–E7i).* With the recharge factor held at the CGWB value, neither the stage-1 prior (E7a) nor
GRACE (E7c, E7e) changes much: the prior agrees with E5scr's dry-season node drainage within its spread (median log
difference +0.07 in R, +0.42 in Z), and E5scr's storage already follows GRACE. Freeing the recharge factor with the
stage-1 prior in place (E7b) is the first change in the basin runs that clearly improves every group of wells with
districts left out: all wells 4.08 → 3.89 m (skill 0.21 → 0.28), shallow 3.59 → 3.49 m, deep 6.56 → 5.99 m (r 0.39 →
0.53), baseflow r 0.39 → 0.55; without the prior the same freedom sent the deep wells to 10.1 m (S2scr). Its recharge
is high, though (factor: median 1.8 in hard rock, 3–4.5 in basalt), and much of the extra goes out of the books at
the surface. Adding GRACE (E7d weight 1, E7f weight 100) costs the wells a little; capping the factor at 2 (E7g:
recharge 103 against 57 mm a year) keeps most of the gain (all wells 4.00 m, shallow 3.55 m, deep 6.29 m, baseflow
r 0.56) with storage matching GRACE (mean +36 against +34 mm a year, r 0.93). All three basalt regions sit at the cap,
so their factor is set by it. The shallow-trend target (E7h, E7i) has little effect and with E7g's settings makes
the deep wells worse in Bagalkot and Belagavi (E7i: 7.67 m): not adopted. One region shows the recharge factor is
poorly pinned: basalt 750–1,000 mm moves from 3.9 to 1.1 times CGWB between E7d and E7f with little change in fit.

E7g was better than E5scr on every group of wells with districts left out and on baseflow, with storage matching
GRACE. Two fixes followed. *Lateral flow capped* (`LAT_CAP=1`, E7k): the overshoot was wider than Gokak (15 MWS had
seasonal lateral flows above 1,000 mm in E7g, none in E7k); with the cap the wells improve again (all 3.93 m, shallow
3.50 m, deep 6.15 m), baseflow and storage are unchanged (mean +37 mm a year, r 0.93 with GRACE). *Water above the
surface:* sent to the stream as drainage (`SPILL=1`, E7j) it closes the books but makes the modelled baseflow about
three times the observed (bias +1.20 in log) and the wells worse: rejected; physically this water is mostly quick
(saturation-excess) runoff, not baseflow. `SPILL_QUICK=1` books it as its own term, quick runoff, which closes the
balance (about 55 mm a year in E7k) without changing depths, drainage or scores (E7l, the same scores as E7k
expected).

E7l closes the shallow balance (spill 49 mm a year, books minus depth storage 0.0) but scores a little below E7k
(deep 6.28 against 6.15 m), for a reason not yet found; E7k stays the default and the spill is booked in E7l's
outputs only.

*Dry-season rises.* In the first U1 test (Ramdurg, basalt < 750 mm) the shallow table rose from 5.98 m in November
2017 to 1.00 m in May 2018 (4.45 → 2.24 m in 2021), driven by March–May rain recharge (111 and 70 mm) from the monthly
soil bucket; the monsoon of 2017 gave only 9 mm. Across KRU 10% of MWS-years rise by more than 1 m over November–May
(24% in 2017, 34% in 2021), against 9% of the wells' pairs in those years (Ramdurg: none). Dry soil and the hot
season's ET take most pre-monsoon rain, and CGWB's May readings come before the late-May storms. Tested: the
March–May recharge moved to the following monsoon (`Z_RECH=next`, E7m) or dropped (`Z_RECH=none`, E7n). Both remove the false
rises (November–May rises above 1 m: wells 7.3% of pairs, E7k 9.9% of MWS-years, E7m 1.8%, E7n 1.6%; 2021: 8.5%,
37.6%, 0.9%, 0.7%). Dropping the recharge (E7n) makes the later years worse than predicting no change (temporal
3.96 m, skill −0.11) and storage follows GRACE less well (r 0.69): some pre-monsoon recharge is real. Moving it
(E7m) gives the best scores so far on districts left out (all wells 3.85 m, shallow 3.39 m) but worse later years
(3.54 m, skill 0.11): the wet March–May of 2021 arrives whole in the 2022 monsoon (recharge 202 mm; storage +47 mm
where GRACE shows −27). Neither adopted. Carrying only a share and losing the rest (E7o half, E7p a
quarter) is worse still on the later years (3.76 and 3.86 m): the less is carried, the worse, and the recharge factor
leans on its cap. The temporal test is narrower than its label: its changes are those of 2022 and the 2023 monsoon
(none for 2024, none for November 2023–May 2024). On those same changes predicted by the district-left-out fits,
which include 2022–23, E7m and E7k tie (3.12 and 3.13 m), and E7m is better on the November–May changes (2017–21:
3.63 against 3.90 m; 2021: 3.31 against 3.70 m, bias −0.42 against −2.01). So E7m's weaker temporal score comes from
fitting on 2017–21 and predicting ahead: without the pre-monsoon recharge the shallow store starts the 2022 monsoon
emptier and takes in too much (2022 storage +47 mm in E7m against +10 in E7k and −27 in GRACE). The choice between E7k
(better on later years and GRACE's yearly pattern, r 0.93 against 0.74) and E7m (better on districts left out, on
the dry-season changes, no false rises) is left open for now; E7k stays the default and U1 marks its May levels of
2017 and 2021 as uncertain. The temporal-test predictions are now saved (53). Split by year (E7k2 and E7m2, reruns of E7k and E7m;
E7k2 reproduces E7k's scores exactly, so the runs are repeatable), the whole gap is the 2022 monsoon at shallow wells:
the wells rose 2.10 m on average, E7m predicts 3.22 m (RMSE 3.86 m) and E7k 1.22 m (2.84 m). Elsewhere E7m is level or
better (November 2022–May 2023, shallow: 2.58 against 2.92 m; 2023 monsoon: 2.61 against 2.65 m). E7m's weakness is
one unusual monsoon after a very wet March–May, not a general failure ahead; E7k undershoots the same monsoon by
nearly as much. With a test of 2022 and one more monsoon, this does not settle the choice by itself. Ramping the channel seepage on below $d_0$ (E7q), to remove the on/off jump that a U4 query met (a
1 cm crossing of $d_0$ added 18 mm of seepage), costs the wells a little (all 3.93 → 3.98 m, deep 6.15 → 6.26 m) and
changes nothing else: not adopted; U4/U5 answers near $d_0$ are read with that jump in mind.

**E7k is the KRU default** (E7g + `LAT_CAP=1`): stage-1 prior σ 1.9, GRACE
weight 100, recharge factor fitted up to 2, lateral flow capped. Against E5scr, with districts left out: all wells
4.08 → 3.93 m (skill 0.21 → 0.26), shallow 3.59 → 3.50 m, deep 6.56 → 6.15 m, baseflow r 0.39 → 0.56. Still open: the
quick spill does not yet reach the stream network downstream, and why the wells ask for more recharge than CGWB's
(the three basalt regions sit at the cap; the fixed hard-rock specific yield is the first suspect).

*Input bug found by the U3.1 map (25 Dec).* The table that times recharge within the year (soil-bucket spill by
season, `et_by_cover_mws_rs2.5`, from `62_et_by_cover.py`) had two faults. (1) The bucket stepped only through months
with ET rows, and the ET table lacks whole months for many MWS (July 2024 at 1,930 of KRU's 4,515, August 2024 at
1,170, July 2020 at 1,935, July–August 2025 at about 1,180), so the rain of those months never entered the bucket:
2024's kharif spill was too low at those MWS, and 925 MWS showed more kharif spill in the 2023 drought than in 2024
although their kharif rain was below 0.8 of 2024's (13 of 2,574 with a complete 2024 kharif). (2) The blue-water
table has a row per tehsil where an MWS spans tehsils, and the merge repeated the months of 1,687 MWS (37%), whose
rain and ET went through the bucket two to four times. Fixed: every month of the record for every MWS, a missing
month taking that MWS's mean ET and cover shares for the same calendar month; one blue-water row per MWS and season;
a stop if months repeat. The table was also built with a model folder that holds no KRU MWS, so the rain recharge
subtracted from the bucket input and the trees' groundwater use were zero. E7r (E7k on the fixed table, `ET_TAG=_v2`)
tests the two fixes alone; a v3 table built from E7k2's own recharge follows. Every closed-balance score above rests
on the faulty table. E7r (1,349 s): wells with districts left out 4.03 m (E7k 3.93), shallow 3.50 (3.50), deep 6.67
(6.15), later years 3.20 (3.18), baseflow r 0.55 (0.56), storage +37.3 mm/yr against GRACE's +33.8 (r 0.92). 85% of
the added deep error is one 35 m borewell at Khanapur (MWS 18_72291, schist/quartzite 750–1,000 mm, six readings):
with Belagavi district left out its region keeps only three shallow wells, nothing holds the deep parameters (sd2
about 0.008, so 1 mm moves the level 0.12 m), and the predicted swing flips sign; its two 25 m swings rest on one
May 2018 reading at 34.3 m, nearly the well's depth (likely a pumping level). Without it E7r and E7k are level (all
3.93 against 3.92 m, deep 6.22 against 6.14 m). **E7r replaces E7k as the KRU default**: its inputs are right, and the
loss is one poorly held left-out case. A v3 table built from E7r's own recharge and depths (recharge taken out of the
bucket input, trees drawing on groundwater: 67 and 1.2 mm/yr) was refitted as E7s (1,180 s): baseflow improves (RMSE
0.78, r 0.61, KGE 0.13, against 0.81, 0.55, 0.07; four gauges, 37 gauge-seasons), deep wells 6.24 m, but shallow wells
worsen (3.58 against 3.50 m; Radhanagari, Khanapur, Gaganbavda) and the later-years test too (3.23 against 3.20 m);
storage +30.5 mm/yr (r 0.92). Without the Khanapur well: all 3.97 against 3.94 m, deep 6.10 against 6.22 m. **Not
adopted**: no better on the wells, the table depends on a fitted run, and it is circular for timing, since the spill
that times the recharge would be computed after recharge was taken out of the bucket; v3 stays for the ET and tree
accounting, where recharge should be subtracted. E7t tests `DEEP_SHRINK=10`: a hard-rock region's deep-store
parameters (sy2, sd2, leakage c, deep share f) get a prior width of SIG_REGION × √(n_deep/10), at least a fifth,
recounted in each left-out fold without that fold's wells; KRU has 52 deep wells, and 10 of its 12 hard-rock regions
have fewer than 10 (three none). 53 now saves each fold's parameters (`closed_fold_params.csv.gz`). E7t (1,168 s): all wells 3.96 m (E7r 4.03),
shallow 3.52 (3.50), deep 6.23 (6.67), later years 3.18 (3.20), baseflow RMSE 0.79, r 0.57, KGE 0.12 (0.81, 0.55,
0.07), storage +36.5 mm/yr (r 0.92). The Khanapur borewell left out: RMSE 10.3 m, r 0.94 (E7r 20.9 m, r −0.45), every
predicted change now of the right sign; without it all 3.94 m in both, deep 6.15 against 6.22 m. In the full fit
the region's sd2 is 0.025 (E7r 0.008), so a millimetre moves the level a third as much. With Belagavi left out the
region's deep parameters still sit 5–10 prior widths from the class value (sy2, sd2, leakage c), so something besides
deep wells pulls them, likely shallow wells through leakage; and the hard-rock class deep share f moves from 0.44 to
0.78, so that share leans on one district. **E7t is the KRU default.** Not done: tie sd2 and leakage more firmly to the
hard-rock mean where a region has few deep wells; save each left-out fold's parameters.

### 12.8 The deep store, the time step and the gauge graph (25 December)

*Deep store, November deeper than May (E7t).* In 381 of 4,512 hard-rock MWS (8%) the November borewell level is
more than 2 m deeper than the next May in at least half the years (more than 5 m in 188); 343 of them are basalt
below 750 mm (27% of that region); E7u has 528, E7v 318. The cause is the DUAL_S2 bookkeeping: November and February
levels move with the small elastic sy2 (0.004 in basalt < 750 mm), May with the drained sd2 (0.075) for the whole
year's change, so a kharif deficit (borewell pumping 58 mm against leakage 28 mm) lowers November by about 7 m and the
drop all but vanishes in May with no water coming in. So November borewell levels there are too deep and May levels
answer too little to pumping, which makes the May-based headroom and drought answers optimistic there. A structural
fix (a slow drained level each season with an elastic swing on top that returns by the year's end, rather than
switching coefficients in May) needs a decision and a refit; the kharif borewell pumping of those MWS should be
checked as well.

*E7x (`DUAL_ADD=1`, approved 25 Dec): not adopted.* The deep head as a slow drained level moved every season, plus an
elastic swing about the usual seasonal path (the running mean of past years' net change spread by days), zero in May.
Shallow wells 3.47 m (E7t 3.52), baseflow r 0.60 (0.57), but deep wells fail: 7.41 m, r −0.30 (6.23 m, r 0.47), and
the later-years test 3.34 m (3.18); storage +41.6 mm/yr (r 0.89); sd2 at its bound 0.08 in all 12 hard-rock regions.
The November reversal falls in basalt below 750 mm (343 → 17 MWS) but spreads elsewhere (1,137 MWS in all; basalt
above 1,000 mm 693 of 1,162): the usual path spreads the year's gain by days (42% by November), but the model's deep
store gains about 70 mm a year of which only 5 mm in the kharif and 45 mm in the rabi, so November reads as a
shortfall every year. That points to the cause behind both this and the E7t reversal: in the model the deep store
gains little or loses water in the monsoon (kharif borewell pumping against leakage) and fills in the rabi, while deep
wells rise in the monsoon. (E7w for comparison: storage +34.0 mm/yr but r 0.75; reversal 334 MWS.) Leakage from the shallow store, proportional to
the head difference, is too small then, so the deep store lacks monsoon recharge; neither bookkeeping can fix a
balance with the wrong sign. Next: a share of the monsoon recharge passing straight to the fractured zone (through
fractures and borewell shafts, as Ballukraya & Srinivasan describe), fitted per class.

*Monsoon recharge straight to the fractured zone (`DEEP_RECH=1`, approved 25 Dec): not adopted.* A fitted share r2
of the hard-rock rain recharge goes to the deep store directly (through fractures and borewell shafts) instead of
only by leakage. E7y (E7t + DEEP_RECH): the deep store's mean kharif gain rises from 11 to 18 mm, now above its rabi
gain (11 mm), but the November reversal barely falls (381 → 364; basalt < 750 mm 343 → 271, schist 6 → 58); wells
4.03 m (E7t 3.96), deep 6.56 (6.23), later years 3.18, baseflow r 0.51 (0.57), storage +40.8 mm/yr (r 0.90). Fitted
r2 about 0.35 in granite-gneiss, 0.59 in schist < 750 mm, 0.20 in basalt < 750 mm, near 0 in the wetter basalt and
schist. E7z (with DUAL_ADD too) is worse (all 4.42 m, deep 8.31 m, later years 4.50 m; reversal 1,070). In E7x, E7y
and E7z sd2 runs to (or next to) its upper bound 0.08 in almost every hard-rock region (E7t 0.003–0.078): the fit
wants the deep level to move little from year to year, which points at the deep store's yearly balance (kharif
borewell pumping, leakage) rather than at its storage bookkeeping. Next: check the CoRE/MI borewell pumping by
season against the deep wells' own yearly change, before another structural change.

*The deep store's seasonal balance (diagnostic, 25 Dec, E7t, hard rock).* Deep pumping in the model is fairly even
through the year (19, 16 and 18 mm in kharif, rabi and summer; 35% in kharif; from `gw_withdrawals_pilots`, script
48: MI Census kharif pump energy plus a third of perennial, the rest split by ET-based irrigation, then a share f of
shallow pumping moved to the deep store), and leakage into it is larger in the rabi than in the kharif (32, 35, 25
mm). So the deep store gains 11 mm in the kharif and 23 mm over the dry season, while deep wells rise 3.1 m in the
monsoon and fall 2.4 m in the dry season (medians, 50 wells). The model's dry-season fall comes mostly from switching
from sy2 to sd2 in May, not from losing water; in most regions no storage value can turn its seasonal balance into
the observed changes. Moving all kharif deep pumping to the dry season would still leave a dry-season gain, so the
pumping split is not the main cause. Leakage is computed from the head difference at the start of each season, so the
monsoon rise of the shallow table drives leakage only from November. `LEAK_MID=1` uses the mid-season heads, solved
exactly (implicit midpoint, stable for any c): E8a (E7t + LEAK_MID), E8b (with DEEP_RECH too). sy2 also looks about
ten times too high in basalt above 1,000 mm (0.044 against an implied 0.004). Results: E8a (LEAK_MID) wells 3.91 m
(E7t 3.96), deep 5.91 (6.23), later years 3.08 (3.18), the best of the day on those three; leakage now peaks in the
kharif (39/31/26 mm) and the reversal falls to 290; but baseflow r 0.34 (0.57) and sd2 sits by its bound (0.071–0.079)
everywhere, and the deep store still gains 17 mm over the dry season. E8b (with DEEP_RECH) is level on all wells
(3.96 m), deep 6.11, later years 3.09, reversal 257, sd2 off its bound, but baseflow r 0.36. Neither adopted under
the rule (no worse on baseflow); both show the deep store's timing is a step-size problem, which A7 addresses.

*Fortnightly substeps (A7a, `SUBSTEPS=<n>`).* Each season is stepped in n parts with its inputs spread evenly and the
levels updated after each, so leakage, drainage, channel seepage, lateral flow and the well limit follow the moving
water table; n = 1 is the old scheme exactly (a replay of E7t at full precision matches the saved run to 0.0005 m;
`93_replay_check.py`). E7t's parameters replayed with 8 substeps, without refitting: wells 3.85 m (3.97 replayed at
one step), shallow 3.50, deep 5.73; reversal 272 (381); deep store net 13/13/8 mm, leakage 34/31/27 mm by season.
Refit E9a (E7t + SUBSTEPS=8, about 2 h): wells 3.96 m (E7t 3.96), shallow 3.57 (3.52), deep 6.05 (6.23), later years
3.09 (3.18), reversal 255 (381; 112 by more than 5 m), but baseflow r 0.33 (0.57) as in E8a, storage +40.6 mm/yr
(r 0.90), sd2 at its bound in every hard-rock region, and the deep store still gains 7 mm in March–May while the deep
wells fall 2.35 m (model 0.8 m). Not adopted: E7t stays. Both E8a and E9a move leakage into the monsoon and both lose
baseflow, so the loss follows the leakage timing (less water left in the shallow store to drain after the monsoon),
not the stepping; the baseflow score rests on 4 gauges and 37 gauge-seasons. E9c adds `SUB_SHAPE=1` (part 2: each
season's recharge spread by CoRE's fortnightly rain surplus, channel inflow by runoff, pumping by the irrigation
deficit), running; replayed with E9a's parameters it gives 308 reversals and a deep dry-season gain of 6 mm, so the
input shapes alone do not settle the dry season either. E9c (8,250 s): worse than E9a on every well test (all 4.00 m,
shallow 3.60, deep 6.10, later years 3.17), reversal 354, baseflow r 0.31; only storage comes closer to GRACE (+34.1
mm/yr). Not adopted; SUB_SHAPE dropped for now.

*Why baseflow falls (gauge check, 25 Dec).* At the three scored KRU gauges the rivers carry 3.91 mm in the rabi and
0.02 mm in the summer (means; the median rabi season is 0.05 mm and one, 040 in 2019, 37.8 mm). E7t gives 0.98 and
0.67: too little in the rabi and far too much in the summer, so its drainage is already too even; E8a, E9a and E9c
give 0.77–0.78 and 0.70–0.71, and 87% of the extra error is the rabi. The drainage exponent b collapses towards 1 as
the scheme changes (median 1.46 in E7t, 1.31 E8a, 1.11 E9a, 1.02 E9c in hard rock): near-linear drainage carries
on into the summer. The wells pull towards it and the three gauges against it, and with 37 gauge-seasons the wells
win; the deep store's sd2 sits at its 0.08 bound in E8a, E9a and E9c. Choices for the next runs (asked of the user):
hold b near E7t's values (or a tighter prior) in E8a/E9a; a larger weight on the baseflow targets; a prior or
higher bound for sd2. (Replays and queries through 95 now read the run's full-precision parameters;
the 3-decimal CSV files had put a few MWS up to 2–3 m off.)

*E7w (E7t + `Z_RECH=next`, E7m on the fixed table).* Wells with districts left out 3.89 m (E7t 3.96), shallow 3.43
(3.52), deep 6.23 (6.23), but later years 3.54 (3.18) and baseflow r 0.53 (0.57). **The same trade-off as E7k against
E7m, so E7t stays the default (decided 25 Dec)**: moving March–May recharge to the next monsoon fits the wells better
across space and removes false dry-season rises, but predicts later years worse (the 2022 monsoon at shallow wells),
and the later-years test is the one a nowcast depends on.

*A8, gauge graph (approved 25 Dec), first step.* Stage 1 with `--increments`: a gauge with gauges upstream is trained
on its baseflow less that measured at its nearest upstream gauges (regulated ones included), over the intervening
area. Of the 59 Krishna gauges 29 have a gauge upstream, but in half the matched seasons (48 of 97) the increment is
zero or negative: between gauges the river loses water (reservoirs, canal off-takes, evaporation, seepage), so
dropping those seasons keeps only gaining reaches and biases the prior high (median K 1.09 against 0.48 mm/day), and
the leave-one-gauge-out skill falls (r 0.81, skill 0.53, against 0.84 and 0.63 on 17 headwater-and-whole gauges).
Not adopted as is; the losses are information, and the next version should model them (a loss term per reach with a
dam or canal between gauges) instead of dropping them. The four KRU stage-2 gauges have no gauge upstream, so stage 2
in KRU is unchanged by A8 either way.

*A8 with loss terms (approved 25 Dec).* Surface water along each reach from CoRE's waterbody layer on the mount
(`base_layers/surface_waterbodies/pan_india_waterbodies_with_mws.fgb`, 276,483 waterbodies in the Krishna;
`08b_waterbodies_mount.py`): water spread by year and season, classed by overlay on CoRE's river and canal layers
(`base_layers/river`, `base_layers/canal`, the layers the API uses) and on the repaired drainage lines, and split
among MWS by the area inside each. The classes agree with 26,256 API waterbodies for 80.5% by number and 98.8% by
area; the API counts a waterbody within about 500 m of a river or canal as on it, and the stricter overlay is kept
for storage and evaporation. Two forms were tried. (i) One model with an asinh target so losing seasons count:
leave-one-gauge-out r 0.12, skill −0.17 (the target turns small gains and losses into large swings of sign).
(ii) The baseflow model on whole catchments in log space, and reach losses as a separate linear model of the
increment's residual in mm/day (open-water evaporation from the network's spread, its change between seasons, canal
spread, dam share): on 12 reaches and 93 seasons (34 losing) the natural gain alone gives r 0.38 with the observed
increment and the loss model makes the left-out reaches worse (r 0.27); one small reach between large rivers
(005-UKDPUNE, about 270 km² between gauges carrying thousands) holds 95% of the error; without it the gain alone gives
r 0.62 and the loss model −0.09, with unphysical coefficients (evaporation ×68, canals adding water). **Not adopted.**
An increment is the difference of two large measured flows, and the reaches between Krishna gauges are short beside
the catchments above them, so the gauge errors swamp what the reach adds or loses; twelve reaches are too few to
learn losses from. Stage 1 keeps its 17 whole-catchment gauges. What could change this: measured reservoir storage
(CWC) on the reaches with a large dam, reaches whose own area is a large share of the downstream catchment, and
more basins.


![U3 for a community: the borewell level in May through one, two or three drought years in a row (the driest kharif of 2017–24, repeated; shaded) against normal years, at the example MWS.](figures/fig_uc_u3_kru.png){width=75%}

*Holding the drainage exponent, more baseflow weight and a wider deep-storage bound (E8c–E8f, tried, not adopted).*
Three ways to keep E8a's well gains while bringing baseflow back, each on top of E8a: E8c pulls $b$ towards its prior
(class and region spread 0.3), E8d triples the baseflow weight (10 → 30), E8e raises the upper bound of $s_{d2}$ from
0.08 to 0.2 with a tighter pull to its prior; E8f does all three.

| Run | LOO all / shallow / deep (m) | Temporal | Baseflow RMSE / r / KGE | GRACE mm/yr (obs 33.8) | Nov>May | $b$ median | R / Z baseflow, mm (obs 3.91 / 0.02) |
|---|---|---|---|---|---|---|---|
| E7t | 3.96 / 3.52 / 6.23 | 3.18 | .79 / .57 / .12 | 36.5 | 381 | 1.46 | .98 / .67 |
| E8a | 3.91 / 3.54 / 5.91 | 3.08 | .86 / .34 / −.07 | 36.1 | 290 | 1.31 | .77 / .70 |
| E8c | 3.97 / 3.57 / 6.09 | 3.11 | .85 / .36 / −.05 | 36.7 | 267 | 1.29 | .79 / .70 |
| E8d | 3.97 / 3.62 / 5.87 | 3.24 | .73 / .62 / .27 | 50.2 | 215 | 2.90 | 1.34 / .43 |
| E8e | 3.97 / 3.55 / 6.14 | 3.10 | .78 / .62 / .13 | 51.3 | 269 | 1.40 | 1.04 / .65 |
| E8f | 3.92 / 3.60 / 5.67 | 3.14 | .69 / .67 / .35 | 65.8 | 126 | 2.44 | 1.51 / .36 |

*Why none is adopted.* E8f is the best yet on deep wells and on baseflow, and has the fewest November-deeper-than-May
MWS, but it gets there by nearly shutting off drainage from the weathered zone (mean hard-rock drainage 51 mm/yr in
E8a, 7 in E8f; $b$ near its upper bound of 3 in E8d) and keeping the water in storage: the yearly storage swing is
about twice GRACE's. Its rabi baseflow is still well under the observed. E8c did not test what was meant: its spread
narrowed $b$ but left the median at 1.29. With the wider bound, $s_{d2}$ goes to about 0.19–0.20 in basalt above
1,000 mm, so it is still not identified by these data. E7t stays the default.

*Holding storage to GRACE (E8g, E8h, tried, not adopted).* E8f with the $s_{d2}$ bound back at 0.08 (E8g) and E8d
(E8h), each with the GRACE weight tripled (100 → 300):

| Run | LOO all / shallow / deep (m) | Temporal | Baseflow RMSE / r / KGE | GRACE mm/yr (obs 33.8) | Nov>May | $b$ | Drainage, mm/yr | R / Z baseflow, mm |
|---|---|---|---|---|---|---|---|---|
| E7t | 3.96 / 3.52 / 6.23 | 3.18 | .79 / .57 / .12 | 36.5 | 381 | 1.46 | 37.5 | .98 / .67 |
| E8g | 3.96 / 3.60 / 5.91 | 3.21 | .74 / .61 / .26 | 47.2 | 184 | 2.28 | 10.3 | 1.32 / .40 |
| E8h | 3.96 / 3.61 / 5.83 | 3.24 | .74 / .62 / .26 | 43.6 | 224 | 2.89 | 12.6 | 1.32 / .43 |

Most of the baseflow gain survives (KGE .26 against .12), and deep wells stay better than E7t, but storage still gains
10–13 mm/yr more than GRACE, drainage stays at a third of E7t's or less, and shallow wells and the later-years test
are slightly worse. So E7t stays. What cuts drainage is the baseflow weight, which rests on 3 gauges and 37
gauge-seasons; a weight between (20) is the next thing to try.

*Diagnostics on the saved runs, no refit (`94_diagnostics.py`, plan A11, 25 December).* Before more refits, four
checks of what the comparisons above can bear.

(a) *Are the score gaps real?* Paired bootstrap of the left-out predictions (60 tehsils resampled, 14–16 for deep
wells, so the ranges may be somewhat narrow; baseflow by gauge-year). E8h minus E7t: deep wells −0.40 m (90% range
−0.70 to −0.17), shallow wells +0.09 m (+0.05 to +0.14), baseflow r +0.08 (+0.04 to +0.12); later years not
separable from zero except shallow wells, +0.13 m. E8a minus E7t: baseflow r −0.20 (−0.32 to −0.11), wells not
separable. So the trade-off is real and not noise: E8h gains 0.4 m on borewells and loses 0.1 m on open wells.

(b) *Where the drainage goes (E7t, hard rock, mm).* Drainage is 9.9 / 20.3 / 7.7 in kharif / rabi / summer, 38 a
year; pumping from the deep store is 18.5 / 16.4 / 17.7, nearly flat, which is doubtful for irrigation and bears on
the deep store's wrong season (to be traced to its source). Recharge in March–May is 25 mm and recharge from other
sources 16 mm, which keeps the shallow store draining in summer. The yearly terms sum to a net storage gain of about
85 mm, which has to be explained before the terms are used further.

(c) *What the baseflow target is.* Above the three scored gauges (003, 007, 040-UKDPUNE) the model drains only
1–3 mm a year. The observed rabi baseflow comes almost wholly from three years (2019: 17 mm, 2020: 3.6, 2022: 5.1;
other years under 0.2), while the model gives about 1 mm in every year; observed kharif baseflow by the same filter
is 140–370 mm against under 1 mm modelled. The target is therefore a wet-year pulse in three catchments that the
model hardly drains, not the basin's dry-season drainage; raising its weight (E8d–E8h) changed drainage over the
whole basin to fit it.

(d) *Can the structure fit it?* The E7t parameters replayed over a grid of the hard-rock drainage coefficient
(×0.25 to ×4) and exponent (fitted, 1.5 to 3): rabi and summer baseflow move together, their ratio never passes
about 2 where the wells still fit (observed about 200), and no cell beats the fit. The drainage law alone cannot dry
the streams in summer or give the wet-year pulse; the threshold depth $d_0$, held fixed here, is the next thing to
vary.

*Consequences.* A slow deep-store source for streams is ruled out (summer baseflow is already too high). The
baseflow weight should not be raised further on this target. Next (plan A11 rest, A12): the $d_0$ grid, the storage
closure, the seasonal split of pumping, regulation above the three gauges, then one structural refit.

*The dry-season baseflow target in KRU was false (plan A11, 25 December, late).* Following (c) above, the daily
records of the three scored gauges were opened. 003 (Samdoli, Warna) and 007 (Sadalga, Dudhganga) are CWC "seasonal"
stations, and 040 (Targaon, Krishna) behaves the same: the flow goes from tens of m³/s to exactly 0 overnight, often
on 31 October or 30 November, and stays 0 to the next June; under 1% of positive days are below 2 m³/s. In March–May
the record is 77–100% zeros in every year, and in November–February 58–100%. These are zeros of a station that has
stopped observing, not of a dry river, and they were averaged into the rabi and summer "baseflow" (3.91 and 0.02 mm).
With them set to missing (`GAUGE_SCREEN=2`: a run of 3 or more zero days that is not preceded by a recession, i.e.
whose last flow was at or above 5% of the gauge's median flow, or that opens the record), 4 of the 37 gauge-seasons
remain, too few to score. *Consequences:* (i) every baseflow score of the KRU runs so far, and the rule that kept
E8a out, rested on this target and is withdrawn; (ii) E8d–E8h cut drainage partly to match the false zeros; (iii)
KRU has no dry-season streamflow target of its own for now, only the stage-1 prior; (iv) other fixes that were judged
on this baseflow (SPILL, Z_RECH among them) are to be looked at again (plan A7c).

*Other diagnostics of the same evening.* Storage closure: in hard rock the shallow store's yearly terms sum to +54 mm
but its depth changes by 1 mm; 52 mm a year (101 mm above the three gauges) is recharge arriving at a store already
at the surface, clipped and lost from the balance (33% of hard-rock MWS are at the surface at the end of the kharif,
49% above the gauges). `SPILL_QUICK=1` books it as quick runoff and hardly changes the scores (E7l against E7k); it
should be on in the next default so the balance closes. The deep store closes. Shifting $d_0$ by −3 to +4 m does not
change the picture of the grid in (d). The kharif share of pumping is 37% (MI Census pump energy, kharif plus a third
of perennial); perennial energy is 19% overall but concentrated in a minority of MWS.

*Stage-1 prior rebuilt without the closed-station zeros (`98_stage1.py --closed`).* Training gauges 17 → 15 (028 and
034 drop out), gauge-seasons 189 → 141, leave-one-gauge-out RMSE 1.16 → 1.00 (log), rabi sigma 1.29 → 0.92. The prior
at the 44 KRU nodes now asks for much more baseflow: median 12 → 31 mm in the rabi, 4 → 15 mm in summer. Running:
E8j (E7t with `GAUGE_SCREEN=2` and this prior) and E8k (the same with `LEAK_MID=1`), to be judged on wells, GRACE and
drainage.

*Refits without the false zeros (E8j, E8k; 25 December, 23:30).* E8j is E7t with `GAUGE_SCREEN=2` and the rebuilt
stage-1 prior; E8k adds leakage from mid-season levels (`LEAK_MID=1`, E8a's scheme).

| | E7t | E8a | E8j | E8k |
|---|---|---|---|---|
| Wells, districts left out: all / shallow / deep (m) | 3.96 / 3.52 / 6.23 | 3.91 / 3.54 / 5.91 | 3.98 / 3.51 / 6.33 | 3.92 / 3.54 / 5.95 |
| Wells, later years (m) | 3.18 | 3.08 | 3.10 | 3.06 |
| GRACE, mm/yr (obs 33.8) | 36.5 | 36.1 | 31.4 | 31.6 |
| November deeper than May, MWS | 381 | 290 | 444 | 286 |
| Hard-rock drainage K / R / Z (year), mm | 10 / 20 / 8 (38) | 14 / 25 / 12 (51) | 15 / 26 / 14 (55) | 18 / 28 / 16 (61) |
| RMS against the rebuilt prior (log) | 1.49 | 1.38 | 1.12 | 1.09 |

Paired bootstrap against E7t (90% range): E8k later years −0.11 m (−0.20 to −0.01), deep wells with districts left out
−0.28 m (−0.52 to 0.00), shallow +0.02 (−0.02 to +0.07). With the false zeros gone, more drainage no longer costs
anything on the wells: the rebuilt prior improves the later-years test for open wells in both runs, and `LEAK_MID`
brings the deep-well gain and fewer reversals. E8k passes the adoption rule (wells no worse in both tests beyond
noise, GRACE within 10%, prior fit no worse) except that the recharge lost at the surface is not yet booked, so the
default candidate is E8l = E8k with `SPILL_QUICK=1`. Open in E8k: $s_{d2}$ sits at its bound (0.079) in every
hard-rock region, and KRU has no independent baseflow check beyond the prior. Running: E8l; E8m (E8l with the prior's
own spread, `STAGE1_SIGMA=1.0`); E9d (E8l with 8 substeps a season).

*Gauge data that could replace the lost target (looked at 25 December).* Maharashtra's Hydrology Project gauges are
not downloadable (sold on request by the Data Analysis Circle, Nashik; its Water Year Books give monsoon monthly
volumes only). CAMELS-IND (Mangukiya et al. 2025; Zenodo 14999580, CC BY 4.0; fetched with `75c_fetch_camels_ind.py`)
holds daily CWC flow 1980–2020 for 242 peninsular catchments: more hard-rock gauges for stage 1 after the same
closed-station screen, and the earlier record of the KRU stations. Also approved for fetching: India-WRIS reservoir
levels and HydroBASINS upstream areas (to pair GRRR outlets). GRRR is to be tested against the 141 clean gauge-seasons
before any use as a prior (plan A13).

*With the lost recharge booked (E8l, E8m; 25 December, 23:57).* E8l is E8k with `SPILL_QUICK=1`; E8m is E8l with
the prior at its own spread (`STAGE1_SIGMA=1.0`).

| | E7t | E8k | E8l | E8m |
|---|---|---|---|---|
| Wells, districts left out: all / shallow / deep (m) | 3.96 / 3.52 / 6.23 | 3.92 / 3.54 / 5.95 | 3.91 / 3.54 / 5.89 | 3.97 / 3.57 / 6.08 |
| Wells, later years (m) | 3.18 | 3.06 | 3.09 | 3.11 |
| GRACE, mm/yr (obs 33.8) | 36.5 | 31.6 | 29.5 | 31.1 |
| November deeper than May, MWS | 381 | 286 | 302 | 298 |
| $s_{d2}$ median (range) | .045 (.003–.079) | .079 (all) | .063 (.038–.077) | .080 (all) |
| Drainage / quick runoff from full stores, mm/yr | 38 / not booked | 61 / not booked | 63 / 60 | 63 / 60 |
| RMS against the rebuilt prior (log) | 1.49 | 1.09 | 1.12 | 1.00 |

E8l keeps E8k's gains (bootstrap against E7t: deep wells −0.34 m, 90% range −0.58 to −0.02; later years, open wells
−0.09 m, −0.14 to −0.05; shallow with districts left out +0.02, within noise), the shallow store's balance now
closes, and $s_{d2}$ leaves its bound in every hard-rock region. It is *not yet adopted*: its storage swing is 12.7%
below GRACE's, outside the 10% agreed. The tighter prior (E8m) fits the nodes better but costs well skill and sends
$s_{d2}$ back to its bound. To check: the water leaving full stores is 60 mm a year, 25 mm of it in November–May,
which is high for quick runoff (recharge from canals and tanks arriving at stores already at the surface is the likely
source). Running: E8n and E8o (E8l with the GRACE weight at 200 and 300), E9d (E8l with 8 substeps).

*More weight on GRACE (E8n, E8o; 26 December, 00:40), and a doubt about the fits.* E8l with the GRACE weight at 200
(E8n) and 300 (E8o):

| | E7t | E8l | E8n | E8o |
|---|---|---|---|---|
| Wells, districts left out: all / shallow / deep (m) | 3.96 / 3.52 / 6.23 | 3.91 / 3.54 / 5.89 | 3.92 / 3.54 / 5.95 | 3.99 / 3.57 / 6.19 |
| Wells, later years (m) | 3.18 | 3.09 | 3.05 | 3.10 |
| GRACE, mm/yr (obs 33.8) | 36.5 (+8.1%) | 29.5 (−12.7%) | 30.1 (−11.1%) | 32.8 (−2.8%) |
| November deeper than May, MWS | 381 | 302 | 285 | 281 |
| $b$ median | 1.46 | 1.08 | 1.80 | 1.05 |
| RMS against the rebuilt prior (log) | 1.49 | 1.12 | 1.10 | 1.11 |

Neither passes cleanly: E8n is the best yet on the later years (−0.13 m against E7t, 90% range −0.18 to −0.07; deep
wells −0.56, −0.90 to −0.13) but is 11.1% under GRACE; E8o is within GRACE but loses the gain with districts left out
(deep 6.19; shallow +0.05, range 0.00 to +0.10). None is adopted. *The doubt:* the median exponent goes 1.08, 1.80,
1.05 and the median drainage coefficient 0.36, 0.03 as the weight goes 100, 200, 300, so the fits are not settling
on one solution, and differences of this size between runs may be fit-to-fit noise. Each fit is capped at 50 function
evaluations. Tuning the GRACE weight to get under 10% would be fitting the rule, so instead the stability is tested
(`53`: `START_SEED`, `MAX_NFEV`, optimiser status now printed): E8p and E8q (E8n from two jittered starts) and E8r (E8n
with the cap at 150).

*How stable is a fit? (E8p, E8q, E8r, E9d; 26 December, 01:35.)* E8n refitted from two jittered starts (E8p, E8q)
and with the evaluation cap at 150 (E8r, identical to E8n: the cap was not the cause); E9d is E8l with 8 substeps.

| | E7t | E8n = E8r | E8p | E8q | E9d |
|---|---|---|---|---|---|
| Wells, districts left out: all / shallow / deep (m) | 3.96 / 3.52 / 6.23 | 3.92 / 3.54 / 5.95 | 3.94 / 3.54 / 6.05 | 3.99 / 3.58 / 6.14 | 3.94 / 3.55 / 5.99 |
| Wells, later years (m) | 3.18 | 3.05 | 3.06 | 3.06 | 3.06 |
| GRACE, % from 33.8 mm/yr | +8.1 | −11.1 | −17.9 | −7.0 | +3.3 |
| November deeper than May, MWS | 381 | 285 | 304 | 288 | 247 |
| $b$ / $k$ medians | 1.46 / .21 | 1.80 / .03 | 1.02 / .34 | 1.08 / .37 | 1.08 / .41 |
| Final cost | – | 21,474.7 | 21,638.9 | 21,474.9 | – |

What this shows. (i) The start alone moves the storage swing from 7% to 18% below GRACE and the deep-well error with
districts left out from 5.95 to 6.14 m, so neither a 10% GRACE limit nor a gap of 0.1–0.2 m in that test can be
judged on a single fit; several comparisons above (§12.7–12.8) were within this noise. (ii) $b$ and $k$ trade off:
E8q and E8r reach the same cost (21,474.9 and 21,474.7) with $b$ 1.08 and 1.80 and $k$ 0.37 and 0.03; the data do
not separate them. (iii) The optimiser stops on a small step while the gradient is still large, which points to kinks
in the model (thresholds at $d_0$ and the surface) or to the coarse derivative step (0.01). (iv) What holds from
every start: the later-years gain over E7t (0.11–0.13 m, outside bootstrap noise in all), drainage near 60 mm/yr, the
fit to the prior (1.09–1.12 against 1.49) and fewer reversals. E9d passes the adoption rule as written (GRACE +3.3%)
but on a single fit and with $s_{d2}$ at its bound in every region, so it is not adopted on that alone.

*Rule for choosing a fit from here on:* $b$ pinned to its prior of 1.5 (it is not identifiable beside $k$), three
starts, the fit with the lowest final cost is the candidate, the adoption rule is applied to that fit, and the spread
across starts is reported with it. Running: E8s–E8u (E8l so pinned, seeds 1–3) and E9e–E9g (E9d so pinned, seeds 1–3).

*Exponent pinned, three starts each (E8s–E8u seasonal, E9e–E9g fortnightly; 26 December) — E8t adopted.*

| | E8s | **E8t** | E8u | E9e | **E9f** | E9g |
|---|---|---|---|---|---|---|
| Final cost | 21,387 | **21,160** | 21,283 | 21,443 | **21,261** | 21,337 |
| Wells, districts left out: all / shallow / deep (m) | 3.95 / 3.56 / 5.99 | 3.96 / 3.58 / 6.01 | 4.02 / 3.56 / 6.36 | 3.96 / 3.58 / 5.99 | 3.98 / 3.60 / 6.05 | 3.96 / 3.57 / 6.04 |
| Wells, later years (m) | 3.06 | 3.07 | 3.11 | 3.08 | 3.06 | 3.08 |
| GRACE, % from 33.8 mm/yr | −22.8 | −9.5 | −15.2 | −13.0 | −4.6 | +10.2 |
| November deeper than May, MWS | 325 | 288 | 302 | 274 | 279 | 265 |
| $k$ median / $s_{d2}$ median | .14 / .049 | .07 / .058 | .24 / .053 | .21 / .046 | .11 / .079 | .13 / .079 |
| RMS against the rebuilt prior | 1.11 | 1.08 | 1.13 | 1.12 | 1.09 | 1.11 |

The lowest-cost fit of each family is the candidate. *E8t* against E7t (paired bootstrap, 90% range): later years
−0.11 m (−0.20 to −0.01), open wells in later years −0.09 (−0.14 to −0.04); with districts left out all 0.00 (−0.08
to +0.09), shallow +0.06 (−0.01 to +0.14), deep −0.22 (−0.44 to +0.11). It meets the rule (wells no worse than E7t
beyond noise in both tests, storage within 10% of GRACE, prior fit no worse, lost recharge booked) and is **the KRU
default from 26 December**. *E9f* is worse than E7t on open wells with districts left out (+0.08, +0.01 to +0.16) and
has $s_{d2}$ at its bound, so the fortnightly step is not adopted; it costs four times the run time and its only
steady gain is somewhat fewer reversals (265–279 against 288–325).

*What the adoption rests on, and what it does not.* It rests on the later-years test, the closed balance and the
corrected streamflow evidence; E7t was fitted to closed-station zeros and loses 52 mm a year at the surface. It does
not rest on the districts-left-out test, where E8t ties E7t. Pinning $b$ did not remove the spread between starts:
the storage swing runs from 9.5% to 23% below GRACE over the three seasonal starts (13% below to 10% above for the
fortnightly), and E8t passes the GRACE limit by 0.2 mm/yr. Storage totals and the drainage rate from this model are
therefore to be quoted as ranges across starts. Open: the recharge factor is at its cap (median 1.97 of 2); why the
starts differ (kinks at $d_0$ and the surface, derivative step); the 25 mm of quick runoff in November–May.

*The cap on the recharge factor (E8v, E8w; 26 December, 09:40) — tried, E8t kept.* E8t's setup with the cap at 1.5
(E8v1–3) and at 3 (E8w1–3), three starts each.

| | E8t (cap 2) | cap 1.5, three starts | cap 3, three starts (lowest cost: E8w3) |
|---|---|---|---|
| Final cost | 21,160 | 21,628–21,772 | 20,766–21,023 (20,766) |
| Wells, districts left out: all / deep (m) | 3.96 / 6.01 | 3.98–4.01 / 6.15–6.25 | 3.90–3.95 / 5.88–5.94 (3.90 / 5.88) |
| GRACE, % from 33.8 mm/yr | −9.5 | −26 to −36 | −15 to +7 (+7.0) |
| Median recharge factor; regions at the cap (of 12) | 1.97; 7 | 1.29–1.47; 5–6 | 2.15–2.61; 2–3 |
| Quick runoff from full stores: 705 high MWS / rest, mm/yr | 304 / 17 | 275–288 / 10 | 257–353 / 31–36 |

A lower cap fits worse and leaves storage far below GRACE; a higher cap fits better (E8w3 against E8t, paired
bootstrap: wells with districts left out −0.07 m, 90% range −0.13 to −0.01; deep −0.13, −0.23 to −0.04) and passes
the adoption rule. It is *not adopted*, on a check the rule does not hold: its rain recharge is not plausible in
basalt. The model's rain recharge is the factor times CGWB's assessed figure, so the factor is the ratio to CGWB: 1.9
over hard rock in E8t, 2.6 in E8w3, about 3 in all three basalt regions, where rain recharge becomes 26–29% of rainfall
below 1,000 mm (17–20% in E8t; CGWB's own figures give 8–9%). In E8w3 14% of MWS recharge more than 30% of their
rainfall (2.5% in E8t). The factor is also not pinned (median 2.15–2.61 across starts). Neither cap removes the
quick runoff from full stores, which stays concentrated in the same 705 MWS.

*Lead: recharge counted twice.* CGWB's "other sources" (canal seepage, tanks and ponds, conservation structures,
return flow of surface irrigation; 55 mm a year over hard rock, with the groundwater-irrigation return already taken
out) is added on top of the model's own seepage from water bodies and channels (35–40 mm; 111–213 mm in granite and
sedimentary rock above 1,000 mm). Tanks, ponds and structures are in both. That is of the size of the water leaving
full stores (61 mm). Running: E8x1–3, E8t's setup without the CGWB other-source recharge (`OTHER_RECHARGE=0`), three
starts. Not yet checked: CGWB blocks are matched to MWS by name, and 193 names occur under more than one state.

## 13. Use-cases: methods and sample results

Which calibrated run and which query-time switches each use-case uses, and why, is kept in one table in
`docs/USE_CASES.md` (§1a), updated whenever a run is adopted or rejected (§12.5).

The model is built for the questions of §1. They fall into three kinds. U1 and U1.1 *read* the fitted balance: the
state and the flows of each MWS and village in the years already past. U2 and U3 *predict* the next season from what
is known at its start. U4–U6 are *what-if* questions: the calibrated model is run again over past years with a
changed input (an extra draw, extra recharge, a different crop, a different order of wet and dry years), and the
answer is the difference from the same run without the change. This section gives, for each, the question, the
method, the output for a community and a sample result, with an assessment of how far it can be trusted now.

Each use-case has a figure meant to be shown to a Gram Sabha or a facilitator (Figures 13 and 15–19), all for the same
example MWS (18\_44157, basalt < 750 mm rain, 1,684 ha, Ramdurg tehsil; E3g10c parameters). They follow a few
rules: one question per figure, asked in its title; the water level as depth below the ground in metres (the number
people know from their wells), open wells and borewells apart; volumes in m³ or as hectares of a crop; a shaded band
or a stated range where the model is uncertain; and no model terms. The technical summary of the same scenarios is
Figure 20.

| | Question | Method | Output | Status (24–25 Dec 2026) |
|---|---|---|---|---|
| U1 | How deep is the water, in each store, where there is no well? | the fitted balance, carried to a well by its factor $A_w$ (§6.2); hybrid correction where wells exist (§6.6) | depth per MWS and season, with an interval (§6.4) | usable for the seasonal change (skill 0.21 in KRU), not yet for the size of the swing |
| U1.1 | Where does a village's water come from and go? | MWS terms per village by overlap; homes and animals per village (§9) | village sheet: rain, uses, sources, groundwater account | built on the pilot fit (40 tehsils); KRU after the SPILL refit |
| U2 | How much rabi crop can the groundwater carry this year? | storage gained over the monsoon (November minus May) | storage gain per MWS, as crop area at a crop's water need | not better than kharif rain alone yet |
| U3 | How bad will this dry season be, and how do droughts add up? | the dry season from the November state; replays of drought sequences | dry-season fall; depth after 1, 2, 3 drought years | weak year to year; sequences run |
| U4 | What will a new industry do to the water around it? | replay with an extra draw at the industry's MWS | extra depth over time, in the MWS and its neighbours; where the water comes from | engine built; local effect and its sources usable as ranges; neighbours under-estimated (lateral flow) |
| U5 | How many more borewells can the area carry? | replays with N extra bores; two limits: (A) no lasting extra decline, (B) few existing wells run dry | the number of bores under each limit | engine built; A usable as a range, B needs absolute depths |
| U6 | What would works or a crop change do? | replays with extra recharge (structures) or a changed irrigation draw (crops) | change in depth and in the balance | engine built; usable as comparisons between options |
| U3.1 | Which MWS suffer most in a run of droughts? (§13.9) | two replays of the whole basin: two kharifs like 2023 against two like 2024, rest of the year and pumping as 2024 | extra May depth per MWS, shallow and deep, in classes | map on E7t (25 Dec); 8% of MWS shallower after the drought, shown as uncertain (step-size artefact, §12.8) |
| U5.1 | How many more borewells can each MWS take? (§13.10) | U5 method A in batches of MWS that neither touch nor share a neighbour; 1 m precautionary limit | bores per MWS and per 100 ha, in classes | map on E7t (25 Dec); median 20 bores; each MWS tested alone |
| Room | Where can works add storage? (§13.11) | replay with the shallow-store bottom (MI dug wells, capped at 25 m) | room after the monsoon and how often it fills | map on E7t; 83% of hard-rock MWS full in most years ("full" = up to $d_0$) |
| Now | What does this year look like? (§13.12) | the saved run stepped from May 2025 with CoRE's 2025 inputs | November and May depths against last year | built (25 Dec); pumping carried from 2024 |

### 13.1 U1: water table where there is no well

*Method.* The balance gives, per MWS and season, the change in depth of the shallow and the deep store (§3.3). A well
sees the change of its store times its factor $A_w$, which follows from the well's type, depth and position (§3.3);
an MWS without wells gets the factor of a typical well from the covariates alone. The interval comes from 40
parameter sets drawn from the fit (§6.4).

*Results.* On the pilot tehsils, each left out in turn, the seasonal change is predicted with an RMSE of 5.01 m
(CLOSED5, §10); the hybrid correction brings unmonitored wells to 4.03 m. In
the upper Krishna with whole districts left out, 4.12 m (E3g10c, the default), skill 0.21 (§12.5, Figures
9–11). Basalt does best (wet basalt shallow wells: skill 0.18, r 0.59); granite-gneiss and schist groups with few wells
have almost no skill.

*Assessment.* The direction and timing of the seasonal change are right in most MWS (r 0.4–0.6), so U1 can already
say which MWS rise and fall most and in which years. The size of the swing is too small by a factor of two to four
(Figure 9), so absolute depths in May should not yet be given to a village as a number; a range (from the interval
and from the nearest wells) is the honest output until the swing is fixed.

*For the community (Figure 13).* The depth to water in open wells and borewells after the monsoon (November) and
before it (May), year by year, with the model's typical error as a band. At the example MWS the band is ±2 m for
open wells and ±4 m for borewells, about as wide as the swing, which is the honest message today: the model says
which years were better or worse and that the borewell level has risen since 2018, not a depth to the metre.

![U1 for a community: depth to water after and before the monsoon at the example MWS, open wells (shallow store) and borewells (deep store); shaded, the typical error of the model with districts left out (RMSE of the region and store).](figures/fig_uc_u1_kru.png){width=75%}

### 13.2 U1.1: village water balance

*Method.* §9: every MWS term is carried to the villages by overlap area (mm × ha × 10 = m³); homes (per person) and
animals (per large and small animal) are computed for each village from its census counts. A sheet gives, per year
and season, rain (run off, recharged, held in the soil), the uses (crops, trees, shrubs and grass on rain; irrigation;
homes; animals; ponds), the sources (soil, shallow and deep groundwater, surface water, piped scheme), and the
groundwater account. The sheets close by construction: the closure of Konheri's groundwater account is under 0.0001
million m³ in every year.

*Sample (Figure 14, Konheri, Mohol tehsil, 2017–24).* Of about 15 million m³ of rain a year, 12.3 million m³ are held
in the soil and used where they fall, 9.0 million m³ by crops; 1.5 million m³ run off and 1.2 million m³ recharge the
aquifer. Irrigation pumping takes 1.1–3.0 million m³ a year (1.1 million m³ in 2020–21, 3.0 million in 2017–18),
against 1.7–4.4 million m³ coming in; groundwater storage fell in four of the seven years. Homes and animals
take 0.14 million m³ a year, 5–13% of pumping.

*Assessment.* This is the use-case closest to ready: the sheet is a closed account built from measured rain, ET and
population, so most of it does not depend on the fitted parameters. The fitted part (how pumping splits between the
stores, how much drains to streams) carries the uncertainty of U1. The KRU sheets will be rebuilt once the SPILL refit
is chosen.

![U1.1 sample: Konheri (Mohol), water balance from the closed model. (a) Where the rain goes, million m³ a year (2017–24 average). (b) The groundwater account per water year: in (up), out (down), change in storage (diamond).](figures/konheri_closed_balance.png){width=80%}

### 13.3 U2: rabi crop choice

*Method.* The groundwater a village can draw on for the rabi crop is the storage gained over the monsoon (the
November state against May), less what drains to streams before the crop needs it. Divided by a crop's irrigation
need (e.g. wheat 350–450 mm, chickpea 100–150 mm), it gives the area the gain can carry; the model is scored by how
well the storage gain ranks the rabi area actually grown (from the LULC rabi share).

*Results.* On the pilots, the modelled storage gain ranks the rabi area with a correlation of 0.17–0.20, below the
0.30 of kharif rain alone (§10, §11). The dry-season fall follows the preceding monsoon rise (r −0.43) more than that
year's rain.

*Assessment.* Not yet useful as a prediction: a farmer gets as much from the kharif rain total. Two things block it:
the monsoon rise is too small in the model (§12.5), so the storage gain is too small and too even; and the rabi area
depends on canal water and prices as well as groundwater. Once the swing is fixed, U2 should be re-scored on KRU
against the rabi area, with canal MWS kept apart.

*For the community (Figure 15).* The water added to the ground by each monsoon, in m³, and the area of wheat (about
400 mm of irrigation) or gram (about 150 mm) it could carry. At the example MWS it ranges from 0.07 million m³
(2018, about 20 ha of wheat) to 1.4 million m³ (2019, about 360 ha of wheat or 960 ha of gram); in 2023 and 2024 the
store lost water over the monsoon. Read across years, the figure tells a village how much more it can plant after a
good monsoon than after a poor one; the numbers are as uncertain as U1's swing, which is too small, so they are
likely to be low.

![U2 for a community: water added to the ground by each monsoon at the example MWS (both stores, November minus May), and the area of wheat or gram it could irrigate. Red: the store lost water over the monsoon.](figures/fig_uc_u2_kru.png){width=75%}

### 13.4 U3: drought

*Method.* Two questions. (i) Given the state in November, how far will the water table fall by May? This is the
model's dry season, scored against the wells' dry-season change as an anomaly from each well's own mean (§6.3).
(ii) How does an area respond to droughts in a row? The calibrated model replays a sequence of past years in which the
driest kharif of the record is inserted one, two or three times running, and is compared with the same sequence with
a normal year in its place, as in a social-hydrology study of repeated drought years.

*Results.* (i) The dry-season anomaly correlation is 0.11 (CLOSED5); the deep-store long-term trend is matched in the
mean (bias +0.17 m/yr) but poorly ranked across tehsils. (ii) At the example MWS (basalt < 750 mm, Ramdurg; the
basin's driest kharif is 2023, at 0.57 of the mean; E3g10c), one drought year leaves the borewell level about 0.12 m
lower in May than a normal year would; two droughts in a row 0.26 m, three 0.38 m, and the deficit is recovered only
slowly (by about 0.02 m a year) after the run of droughts ends (Figure 16).

*Assessment.* (ii) is the more useful output: it ranks MWS by how much a run of droughts costs them and how long they
take to recover, which is what a drought plan needs. The size of the effect is too small for the same reason as U1's
swing, and the example MWS receives large channel inflow from upstream (up to 300 mm in a season), which damps it; the replay should be run for every MWS and
reported as a ranking, not a depth.



### 13.5 U4: a new industry

*Method.* An industry's draw (m³/day, from its type and capacity; the per-sector water draws of the industrial
water-use analysis plug in here) is added at its MWS as an extra draw from the deep store in hard rock, or from the
single store in alluvium, every season. The past years are replayed three times (24 years), with and without the draw.
The outputs for the Gram Sabhas of the MWS and its neighbours are: (a) the extra depth to water in May, year by year,
in the MWS, its neighbours (ring 1) and theirs (ring 2): how much and how soon; (b) where the water comes from: storage
(the water table falls), drainage to streams (rivers and springs lose it), lateral inflow (the neighbours lose it);
(c) the same under a drought sequence (U3), when the draw competes with irrigation most.

*Industry draws.* The draws per sector come from the industrial water-use analysis and are kept in
`config/industry_draws.csv`, so that a facilitator picks an industry type rather than a number. The table holds the
industries that draw groundwater (Tiers 1–2 of that analysis); cement, thermal power and steel draw mostly surface
water (Tier 3) and are left out. A sugar mill draws only in its crushing season (November–April); the others all
year, spread over the seasons by their length.

| Industry (size) | Draw, m³ a year | Source |
|---|---|---|
| Dairy / food processing | 109,500 | sector table |
| Sugar mill (3,500 TCD) | 262,500 in 150 days | sector table |
| Textile wet processing / dyeing unit | 360,000 | sector table |
| Tannery | 60,000 | sector table |
| Data centre (20 MW, evaporative cooling) | 350,000 | sector table |
| Bottling plant | 200,000 | Kaladera case (100,000–200,000) |
| Textile dyeing cluster (10 units) | 3,600,000 | Tiruppur-type cluster, 10 × unit |

*Sample (Figure 17).* At the example MWS (1,684 ha), the water level in borewells in May is, after 5, 10 and 20 years:

| Industry | Extra drop, borewells (m): 5 / 10 / 20 years | Open wells after 20 years (m) | From the stream |
|---|---|---|---|
| Textile dyeing unit | 0.7 / 1.3 / 2.2 | 1.5 | 32% |
| Data centre | 0.7 / 1.2 / 2.1 | 1.5 | 32% |
| Sugar mill | 0.6 / 1.1 / 1.8 | 1.1 | 31% |
| Bottling plant | 0.5 / 0.8 / 1.2 | 0.7 | 33% |
| Dairy | 0.3 / 0.5 / 0.7 | 0.5 | 37% |
| Tannery | 0.2 / 0.2 / 0.4 | 0.2 | 40% |
| Textile cluster (10 units) | 7 / 15 / 30 | 33 | 6% |

A single unit of the larger sectors (200,000–360,000 m³ a year, 12–21 mm over the MWS) lowers the borewell level by
1–2 m over 20 years, still falling slowly at the end. About a third of its water is taken from what would have
drained to the stream, so the stream below runs dry earlier in the year; the rest comes out of storage. A cluster of
ten units (214 mm a year over the MWS, close to the irrigation pumping) is a different kind of draw: the water table
sinks below the level from which it drains, only 6% comes from the stream, and the level falls by 30 m in 20 years
without settling. The neighbours see 3 mm from a single unit and 5–6 cm from the cluster after 20 years.

![U4 for a community: the extra drop of the borewell level in May after 5, 10 and 20 years if one industry of each type drew groundwater at the example MWS, and the share of its water that would otherwise have flowed out in the stream. The textile cluster (10 units) is in the title, as its scale is ten times the others.](figures/fig_uc_u4_kru.png){width=80%}

*Assessment.* The local result (how much, how fast, and from where) is plausible in size and physically sound: a
small draw is met largely by water that would have left as baseflow, a large one by mining storage. For a Gram
Sabha this can be told as "with a textile unit here, the borewell level falls by about 1 to 2 m over 20 years, and
the stream below dries earlier", with the range from the parameter draws, which are not yet run (§13.8). The neighbour result is too small: lateral flow is computed only between shallow stores and
transmissivity is weakly identified (§10), so a deep draw hardly spreads. A lateral term for the deep store, and a
back-test against an industrial area that opened during 2017–24 in a monitored tehsil (a Kaladera-type case), are
needed before the neighbours' numbers are shown.

### 13.6 U5: how many more borewells

*Method.* N new bores, each pumping a set volume (25 m³/day for 120 days of rabi and summer, about 3,000 m³ a year),
are added as an extra deep draw, and the 24-year replay is repeated for N = 5, 10, 20, … 640. The number the area
can carry needs a limit, and two can be computed from data:

- *A. No lasting decline.* The largest N whose extra decline over the last eight years stays under a set rate
  (0.1 m a year here), so that the water table settles rather than keeps falling. This needs only the modelled
  *change* in level, which is the part the model predicts best (§12.5).
- *B. Existing wells do not run dry.* The largest N for which no more than a set share (5% here) of the existing
  wells go dry in the driest May. The depths of the existing wells come from the Minor Irrigation Census, which
  gives for each village the number of dug wells, shallow, medium and deep tube wells in use and their depths
  (median and upper quartile). For the tehsil, each well type's depths are taken as a lognormal fitted to the
  village medians and quartiles, weighted by the wells in use; dug wells are compared with the shallow store's
  level and tube wells with the deep store's. A well counts as dry when the May level is below its depth. In
  Ramdurg the Census lists 201 dug wells (median depth 18.6 m) and 5,920 tube wells (median 70.7 m).

The well-depth rule is the one that matters to users: a falling level hurts when it passes the bottom of their
wells. It can be computed from data, as above, so it does not have to be put to the community as a question. What
does need the community is the share of wells that may go dry, and how to weigh a few deep farmers against many
shallow ones; the figure gives them the trade-off to discuss.

*Sample (Figure 18).* Under A, the extra decline grows faster than N (0.005 m/yr for 10 bores, 0.055 m/yr for 80,
0.13 m/yr for 160), because a deeper water table drains less and so captures less of the extra draw. With a limit of
0.1 m/yr the MWS can carry between 80 and 160 more bores (240,000–480,000 m³ a year). Under B, no limit is reached up
to 640 bores: with 640 new bores the borewell level in the driest May is still 23 m below the ground, far above the
tube wells' 70 m; open wells already dry are 11% in the baseline, and 640 bores add 2%.

*Assessment.* Method A is usable now as a range: it rests on changes, it says when the water table stops settling,
and it is the same in every MWS. Method B is the better criterion but cannot be trusted yet, for two reasons. The
model's absolute depths are poorly set (the deep store sits about 10 m below the surface at this MWS, against dug wells
of 18 m and tube wells of 70 m in the Census; the well factor $A_w$ carries the model's change to a well, not its depth), and an earlier test
found that predicting which wells run nearly dry needs a measured November level: the model alone ranks them
barely better than chance (AUC 0.55), the November depth of the well itself 0.77. Method B should therefore start
from each area's measured November depth (CGWB and state wells, or the community's own readings) and add the
model's extra fall; and pumping should stop when a well goes dry, so that the lost water shows. Until then the
answer to give is A's range, with B as the question for the community: "how many of today's wells can we accept
going dry in a bad year?"

![U5 for a community: (a) the extra yearly fall of the borewell level over the last eight years with N new borewells, against a limit of 10 cm a year (method A); (b) the extra share of existing open wells and borewells that go dry in the driest May, from the well depths of the Minor Irrigation Census, against a limit of 5% (method B).](figures/fig_uc_u5_kru.png){width=85%}


### 13.7 U6: supply-side works and crop changes

*Method.* Demand side: a change of crop on an area is a change of irrigation draw (area × difference in irrigation
need), split between the stores as the MWS's current pumping is. Supply side: a structure adds recharge to the
shallow store in the monsoon: storage × fills a season × the share that infiltrates (farm ponds, check dams), or the
capacity regained (desilting a tank), or the runoff intercepted (trenches and bunds). The defaults used here are
illustrative (a 300 m³ farm pond, a 5,000 m³ check dam, two fills, half infiltrating) and are to be replaced by
measured values; the per-structure effect can also be learned from the record, as the social-hydrology study did,
by relating the works of each MWS (MGNREGA asset layer) to the change in its wells and its dry-season ET.

*Sample (Figure 19).* Moving 20 ha from rabi jowar (about 150 mm of irrigation) to sugarcane (about 1,500 mm a year)
draws 270,000 m³ more a year and leaves the May water level 1.1 m lower in open wells and 0.8 m in borewells after
10 years (1.5–1.6 m after 24); the reverse raises it by 0.8 m. Twenty farm ponds and two check dams (16,000 m³ of
recharge a year) raise it by 0.07 m in open wells and 0.03 m in borewells, and with tank desilting (another
10,000 m³) by 0.13 and 0.06 m; about half of the added recharge leaves again as drainage to the stream, the rest
stays in storage.

*Assessment.* Usable as a comparison between options: a village can read that here each hectare of cane costs about
8 cm of water table over 24 years, and that the structures as sized offset about a twentieth of the cane change. The
structure sizes and fill rates are illustrative and should come from the MGNREGA asset records and local surveys, or
be learned from the record as described above. Results should be reported for MWS grouped by their dry-season
depth, since a structure adds little where the water table is already near the surface.

![U6 for a community: change of the water level in May after 10 years, open wells and borewells, for two crop changes and two sets of works at the example MWS. Structure sizes are illustrative.](figures/fig_uc_u6_kru.png){width=80%}

*With the room cap (`SHALLOW_BOTTOM=1`, 25 Dec).* For the example MWS (18_44157), 20 ponds and 10 check dams catch
112,000 m³ of monsoon runoff a year, but the weathered zone there has no room left at the end of the monsoon in the
baseline in any year (median room 0 mm): none of the 56,000 m³ that would infiltrate can be stored, it is rejected and
flows on, the water level does not change, and the works only cut the inflow to the MWS below by 56,000 m³ a year
(the water evaporated from the ponds). The query now says so and points to demand-side measures first. Without the
cap the same works showed a rise of 0.01–0.03 m and the same downstream loss.

### 13.8 Before these go to a Gram Sabha

1. Match the seasonal swing (U1–U3): the channel cap removed the flooded stores, but the modelled swing is still a
   third to a half of the wells' (specific yield, monsoon recharge, the well factor).
2. Lateral flow in the deep store, so that a deep draw (industry, bores) reaches the neighbours.
3. Pumping that stops when the water table passes a well's depth, so that a draw shows as water lost to users.
4. Every what-if run over the 40 parameter sets (§6.4), so that each answer is a range.
5. Back-tests: an industry or a cluster of new bores that started in 2017–24 in a monitored area; MWS with many
   MGNREGA structures against similar ones without.
6. Local crop water needs as a table in `config/`, as the industrial draws now are (`config/industry_draws.csv`),
   so that a facilitator picks a crop rather than a number; draws scaled by an industry's capacity.
7. U5 method B from each area's measured November depth, with pumping that stops when a well goes dry.
8. *Later:* read a Commons Connect plan (structures and volumes per MWS) as U6's input. The queries themselves
   are run with `scripts/96_query.py` (parameters and examples: `docs/USE_CASES.md`).

![Technical summary of the what-if scenarios at the example MWS (18\_44157, basalt < 750 mm, 1,684 ha, Ramdurg), 2017–24 replayed three times. (a) New industries of each sector: extra May depth to water in the MWS (solid) and its neighbours (dashed, dotted). (b) New borewells: extra decline over the last eight years against the number of bores. (c) Crop changes and supply-side works. (d) One, two or three drought years in a row (solid) against normal years (dotted). E3g10c parameters (channel seepage capped).](figures/fig_scenarios_kru.png){width=85%}

### 13.9 U3.1: drought-sensitivity map

*Why.* U3 answers for one MWS; a block or district plan needs every MWS ranked by how badly a run of droughts hurts
its wells, from one replay of the whole basin, so that upstream MWS also send less water in the drought.

*U3.1 map (`97_maps.py layer=drought`).* Two replays of the whole basin from one run: 2017–20, then two drought
kharifs (2023, the basin's driest at 0.57 of normal) or two normal ones (2024, 0.96); the score is the extra depth in
May after the second year, shallow and deep store, in classes. Only the kharif differs: rabi and summer inputs, and
pumping in every season, are the normal year's, so the map shows what the rain does. The first version, which
replayed whole years, put 27% of MWS shallower after the drought: more March–May recharge in 2023 than in 2024, and
CoRE's lower 2023 kharif pumping cutting the leakage to the deep store. With the kharif alone 16% stayed shallower,
which led to the input bug above. On E7t the median extra fall is 0.62 m (shallow) and 0.58 m (deep), p90 2.4 and 2.1 m; 360 MWS (8%) stay shallower in the shallow store (12 in the deep; E7r 287), from the bucket's recharge timing; the map shows them as a class of their own, to be read as uncertain, not drought-proof. The cause, at 255 of the 360 (167 of the 206 rising
more than 0.5 m are basalt above 1,000 mm): with one step a season, drainage is computed from the level at the start
of the season, so after a normal monsoon fills the aquifer to the surface, the rabi drains 75 mm from 52 mm stored
above $d_0$ and the table overshoots well below $d_0$ (to 4.1 m at MWS 25_9583, $d_0$ 2.6 m); the drought year never
fills, skips the overshoot and ends its summer shallower. `DIS_D0=1` lets a season's drainage take the table down to
$d_0$ but not below (E7u, 804 s): the shallower MWS fall to 238 (31 by more than 0.5 m, against 206), but wells
4.01 m (E7t 3.96), deep 6.42 (6.23), later years 3.22 (3.18), baseflow r 0.50 (0.57), and the fit ran the hard-rock
deep share f to 0.97–1.00 and sd2 to its bound 0.08 in every region, with $d_0$ as deep as 17 m: with less shallow
drainage, the wells' falls were put on pumping everything from a large deep store. Not adopted; E7v adds narrower
class priors on f and sd2 (`CLASS_SIG=f:0.5,sd2:0.5`). A second structural point found on the way: at some MWS
and parameter sets the borewell level is deeper in November than in May (35 against 18 m at 18_100348, in the fitted
2024 too), from the deep store's small within-year storage (sy2) with kharif pumping, reset in summer by the yearly
balance with sd2. E7v (731 s): f 0.12–0.87 and sd2 0.067–0.078 (off their bounds, sd2 only just), wells 4.00 m
(E7t 3.96), shallow 3.56 (3.52), deep 6.28 (6.23), later years 3.18 (3.18), baseflow r 0.55 (0.57), storage +39.7
mm/yr (r 0.90); drought map 318 shallower (83 by more than 0.5 m). Not adopted: E7t stays the default.

### 13.10 U5.1: borewell-headroom map

*Why.* "How many more borewells can this MWS take" is asked of every MWS; a replay per MWS and bore count would take
days, so many MWS are tested at once in batches that do not interact (this section).

*U5.1 map (`97_maps.py layer=headroom`, first on E7r; E7t below).* New bores of 25 m³/day for 60 rabi and 60 summer days are added
to many MWS in one replay, in 15 batches whose members neither touch nor share a neighbour or a drainage link
(distance-2 colouring), for 5 to 640 bores over two cycles of 2017–24; 121 replays take 25 s. The headroom is the
most bores before the first count that gives a lasting extra decline of the May level above 0.1 m/yr or a May level
more than 1 m deeper on average over the last cycle (a fall that levels off still dries wells, so the trend alone was
too lenient: it gave a median of 40 bores). Median 20 bores (2.4 per 100 ha); 68 MWS none, 669 5–10, 3,378 20–40,
398 80–160, 2 more. The depth test binds almost everywhere (84%), so the 1 m limit sets the map and should be
chosen with the users. **The 1 m limit is a precautionary limit (agreed 25 Dec)**, not a failure threshold: a
fall of the May level that people would notice. In hard rock a borewell fails when the water table drops below its
last water-yielding fracture, not below its bottom (Ballukraya & Srinivasan 2019, Current Science 117: borewells
completed in a dewatered zone show deeper water levels the deeper they are, and only yielding borewells with a joint
below the water level show the regional water table); bores are drilled far deeper than the water level, but the
depth of the yielding fractures is unknown, and drilling deeper often adds no water. Failing farmers rarely drill
again: in a Karnataka survey over 60% had a well dry up and fewer than a quarter meant to drill another, mostly for
the cost (Blakeslee, Fishman & Srinivasan 2020, American Economic Review). So no "buffer" norm can be read off
drilling practice; the answer is stated with the 1 m limit, beside it the share of existing wells that would go dry
by the MI Census depths (method B), and a less cautious 2 m can be shown alongside (`depth_limit=`). On E7t: median 20 bores (2.3 per 100 ha); 61 none, 846 5–10, 3,237 20–40, 367 80–160, 4
more. At the example MWS the batched replay gives the same extra decline as the single-MWS query to
three decimals, so neighbours in a batch do not interfere. Each MWS is tested alone: the headrooms do not add up over
a tehsil.

### 13.11 Storage room after the monsoon (supply side or demand side)

*Why.* Recharge works add water only where the aquifer has room after the monsoon (WELL Labs, Jalna); where it fills
in most years, the answer is on the demand side (crops, pumping). This map is the screen for U6.

*Storage room map (`97_maps.py layer=room`, E7k2 with `SHALLOW_BOTTOM=1`).* At the end of the monsoon 81% of KRU's
4,406 hard-rock MWS are full (room < 10 mm) in at least half the years; 423 have little room (< 50 mm), 337 some
(50–150 mm) and 66 room of 150 mm or more. "Full" means filled up to $d_0$ (2.6–6.4 m below ground by region), not to
the surface. The model is wetter than the wells in November (median depth 2.1 m against 3.5 m at 473 wells), so the
map probably understates the room; 262 MWS have a bucket under 100 mm (basalt 750–1,000 mm: median 161 mm), which
alone makes them fill. **Bottom capped at 25 m (agreed 25 Dec, `BOTTOM_CAP`, now the default)**: the bottom is the
smaller of the MI Census dug-well 75th percentile and 25 m. North Karnataka's dug wells reach 38–56 m, which means
wells dug into the fractured zone, not a weathered zone that deep. Pelletier's thickness is used only as a check: its
average-thickness layer (median 1.45 m) is not yet understood, and its upland regolith is an uncalibrated model.
On E7t the cap lowers the median bucket from 478 to 286 mm but hardly changes the classes (82.7% full against
83.0%), since most MWS fill to $d_0$ well above the bottom; it also gives a bottom to 106 MWS that had none. On E7t 83% are full (3,655; E7r 86%), 285 have little room, 396 some, 70 room of 150 mm or more; $d_0$ moved deeper in granite/gneiss above 750 mm (5.2 → 10.7 m and 2.8 → 7.5 m), which makes MWS there look full sooner.

### 13.12 Nowcast and figures from a query

*Nowcast* (`96_query.py usecase=NOW start=now years=2025 NOWCAST=2025`): the saved run stepped from its state of May
2025 through water year 2025 with CoRE's 2025 rain, runoff and ET; pumping is carried from 2024 (its table ends
there), and MWS whose CoRE inputs end in June 2025 (15 in KRU, 14 of them in Jath) are flagged "not a forecast".
Stepping through a fitted year only reproduces the fit, so the test of this mode is the later-years test (fitted on
2017–21, scored on 2022–23). Example, MWS 18_44157 (E7t): November 2025 at 3.5 m (open wells) and 8.8 m (borewells),
0.6 and 0.2 m shallower than November 2024.

*Figures* (`fig_query.py <name>`): every query writes `query_<name>.csv` and `.json`, and the figure is drawn from
those alone: U1 November/May depths (line = middle of the 40 parameter sets, shaded = their range, open dots where
the model is unsure), U2 monsoon gain with the wheat area it could irrigate, U3 the gap to normal years (both
sequences can rise together, so the difference is drawn), U4/U6 extra May depth by year, U5 extra depth and lasting
decline against new borewells with the 1 m limit and the answer.

*To redo on the next default (plan A10):* the three maps, the example queries and their figures.

### 13.13 The use-cases on the new default, E8t (26 December)

*Why.* Every map and example above was drawn on E7t; the default changed on 26 December (§12.8), so they were redone
on E8t with the same arguments (plan A10). Numbers in §13.1–13.12 remain E7t's and are kept as the record of that
model; the current ones are here.

| | E8t | E7t |
|---|---|---|
| Drought map: median extra May fall, shallow / deep | 0.92 / 0.52 m | 0.62 / 0.58 m |
| Drought map: MWS shallower after the drought, shallow / deep | 0.7% / 0% | 8.0% / 0.3% |
| Room map: hard-rock MWS "full" in at least half the years (25 m cap) | 96.3% | 82.7% |
| Headroom map: median new bores (per 100 ha); MWS with none | 20 (2.5); 0 | 20 (2.3); 61 |
| U1, MWS 18_44157, May 2025, shallow / deep | 6.01 / 10.04 m | 5.65 / 9.89 m |
| U1, same, deep, range of the parameter sets (p10–p90) | 8.7–10.2 m | 9.4–20.7 m |
| U3, same: extra deep May fall after 1 / 2 / 3 droughts | 0.15 / 0.30 / 0.46 m | 0.17 / 0.35 / 0.54 m |
| U5, same: bores within the limits (A); at 40 bores extra May depth, lasting decline | 40; 0.61 m, 0.036 m/yr | 40; 0.71 m, 0.042 m/yr |
| Nowcast, same: November 2025, shallow / deep | 3.83 / 8.55 m | 3.47 / 8.80 m |

First runs of the others on this MWS (E8t): U2, monsoon gain from −0.61 (2018) to +1.62 million m³ (2019), negative in
2018, 2021 and 2023; U4 (textile unit), May borewell level 0.98 m lower after 8 years and 2.16 m after 24, the water
coming 66% from less drainage to streams and 34% from storage; U6 (three ponds, two check dams, desilting; 28,100 m³ a
year recharging), May level 0.01–0.03 m higher.

*What changed and what to make of it.* The drought map loses nearly all of its "shallower after a drought" cases
(8% → 0.7%): these were the one-step artefacts of §12.8, and the mid-season leakage removes them. Headroom is
unchanged in the middle. The room map is *not* to be read as it stands: it calls a store full when the level is above
the drainage threshold $d_0$, and E8t's $d_0$ is much deeper in several regions (basalt above 1,000 mm: 2.6 → 11.9 m),
so 96% is a change of definition, not of water; the share of MWS-years at the surface in November is 31% (33% in
E7t). The map needs a definition that does not hang on a fitted parameter (room to the surface, or to a set depth)
before it is used to sort supply-side from demand-side MWS. U6 here is without the room limit. Method B of U5 shows no
unmet pumping even at 640 bores, so it limits nothing on this MWS. The nowcast carries 2025 pumping and most
ET-by-cover inputs from 2024.

*Open on E8t (being tested, E8v/E8w).* The recharge factor is at its cap of 2 in most hard-rock regions, while 61 mm
a year leaves full stores as quick runoff. The two are only partly linked: 10% of MWS give 69% of that runoff and 35%
give none, and the 705 MWS above 100 mm a year receive on average 205 mm of channel seepage beside 173 mm of rain
recharge. Refits with the cap at 1.5 and at 3, three starts each, are running.


## Appendix A. The MWS drainage graph and gauge matching

![MWS drainage graph](figures/fig_connectivity.png){width=85%}

*Figure A1. (a) The raster walk: from the outlet of MWS U (its cell with the largest catchment value) the path steps
to the neighbouring cell carrying more water, across any gap between polygons, until it enters MWS V; V is U's
downstream MWS if V's own outlet carries more water than U's. (b) The 21,007 Krishna MWS, each drawn at its outlet and
coloured by its drainage area accumulated over the resulting graph. (c) Drainage area accumulated over three graphs
against the raster's catchment value at the MWS outlet, for the 2,564 MWS with more than 1,000 km² upstream: the CoRE
connectivity layer, crossings of the drainage-line layer, and the raster walk; share within ±25% printed above each.*

**A.1 Sources tried.** Three ways to say which MWS drains into which were compared on the Krishna:

1. *CoRE connectivity layer* (`mws_connectivity_vector.geojson`, pan-India, `downstream` and `upstream` fields).
   Following `downstream`, chains end at 658 MWS inside the basin (440 with no downstream, 218 pointing outside it),
   often in the middle of a river; 2,479 small loops hold 4,982 MWS pan-India. Its downstream agrees with the raster
   walk for 81.8% of MWS. Largest accumulated area 3,900 km².
2. *Drainage-line layer* (`drainage_lines_pan_india.gpkg`, 17.1 million lines with Strahler order; each line runs
   from `start_node` to `end_node`, lines are split at confluences and no node starts two lines, so it is a directed
   tree; it agrees in direction with the catchment raster for 85% of sampled lines). An MWS's downstream is the MWS
   entered by its highest-order line crossing (`85`; 3.1 million lines in the Krishna box, median 263 m). Large rivers
   often form the boundary between two MWS, so a line can cross back and forth (178 loops dropped), and 0.8% of nodes
   fall in gaps between polygons, which break chains. Largest accumulated area 8,492 km².
3. *Catchment-area raster walk* (`83`, `86`; adopted). The pan-India single-flow (D8) catchment-area raster
   (30 m, values in hectares) gives, at each MWS's largest cell, its outlet and the area draining to it, independent
   of any graph. From that cell the walk steps to the neighbouring cell with the largest value above the current one
   (looking 2 and 3 cells away at flats, and up to 30 cells, about 800 m, at a pit), cell by cell, across gaps, until
   it stands in a cell of another MWS whose own outlet value exceeds the start MWS's. Because each step downstream
   goes to an MWS carrying strictly more water, the graph has no loops. The multiple-flow version of the raster could
   not be used: 5 of its 16 tiles on the mount are truncated.

**A.2 Result.** All 21,007 Krishna MWS are routed: 20,677 to another Krishna MWS, 229 out of the basin (across the
divide), 101 to a pit (the delta outlet among them); 146 walks jumped a pit, 1.4% crossed a gap. Accumulated over the
graph, the delta MWS has 249,906 km² upstream, against 252,509 km² from the raster and 259,112 km² for the basin. Of the
2,564 MWS with more than 1,000 km² upstream, 94% are within ±25% of the raster value (median ratio 1.00). Most of
the other 5% are MWS that merely clip a large river: their largest cell is on the river, so the raster gives them the
river's area, but only their own land drains through them. They are routed correctly but are kept out of gauge
matching.

![Gauge matching](figures/fig_gauge_matching.png){width=85%}

*Figure A2. (a) Snapping a gauge: the gauge's catchment is the largest raster value within 300 m, widened to 1 km and
then 2.5 km while it is below 100 km² (a gauge placed off its river); the gauge is then matched to the MWS on the
routing chain whose drainage area is closest. (b) Catchment read at the gauge against the matched MWS's area over the
graph, 59 Krishna CWC gauges: 56 within 2%; Nandre (open) matches no MWS. (c) Share of each gauge's catchment above
dams against its median baseflow index (54 gauges with baseflow; point size grows with catchment area).*

**A.3 Gauges and dams** (`81`). A gauge or dam is placed on the graph in three steps:

1. *Catchment at the point.* The largest raster value within 300 m of the gauge (500 m for GRRR outlets) is the
   river cell beside it. Six of the 59 Krishna gauges lie more than 300 m from their river in the station list; for
   gauges the search widens to 1 km and then 2.5 km while the value is below 100 km². Dams use GDW's catchment area
   (`CATCH_SKM`) and their river-snapped coordinates (`LAT_RIV`, `LONG_RIV`; the dam coordinates are blank in GDW
   v1.0); the raster value is kept beside it as a check.
2. *Candidate MWS.* MWS within 5 km whose drainage over the graph is at least half their raster value, i.e. MWS on
   the routing chain, not ones that clip a river.
3. *Match.* The candidate whose outlet catchment is closest to the point's catchment in log terms; flagged *ok*
   within a factor 1.43, *check* within 2, else *poor*. A gauge just above a tributary's mouth may have no fitting
   candidate (the lowest tributary MWS has its outlet on the main river); it is then put in the MWS that holds its
   river cell and flagged.

**Regulation.** For each gauge, the dams whose matched MWS are in its upstream set give the number of dams, their
storage, and the share of the gauge's catchment that lies above any dam (the union of the dams' upstream sets).

**Pan-India.** The method needs only the catchment raster and the MWS polygons, both pan-India on the mount, and
runs per basin. The resulting graph is a
candidate replacement for the CoRE connectivity layer.

## Appendix B. Datasets

Every dataset used by the model, with its source, coverage and use. Paths are relative to `data/` (not in git;
`RUNNING.md`) or to the CoRE base layers on the NFS mount (`/mnt/act4d/core_stack_data`). Column-level detail is in
`DATA_DICTIONARY.md`.

**Units, geometry and routing**

| Dataset | Source | Coverage, resolution | Used for | Where |
|---|---|---|---|---|
| MWS boundaries and attributes | CoRE Stack MWS layer, version 2 | pan-India, 260,149 MWS (1,000–3,000 ha) | unit of the model; areas | mount base_layers; API mws |
| Basin, sub-basin and tehsil tables | CoRE Stack basin tables (GeoPackage) | pan-India; MWS × tehsil × sub-basin | selecting a basin; tehsil links | mount base_layers/basins |
| MWS connectivity | CoRE Stack connectivity layer | pan-India, 259,435 MWS | superseded by the raster walk (Appendix A) | mount original/pan_india/… |
| Catchment area, single flow | CoRE Stack (D8, from the DEM) | pan-India, 30 m, hectares, 16 tiles | MWS outlets and drainage; gauge and dam catchments | mount original/pan_india/… |
| Catchment area, multiple flow | CoRE Stack | pan-India, 30 m | not used (5 of 16 tiles truncated) | same |
| Drainage lines | CoRE Stack drainage-line layer | pan-India, 17.1 M lines, Strahler order | compared for routing (Appendix A); drainage density | mount base_layers |
| Stream order | CoRE Stack | pan-India raster | check of gauge placement (planned) | mount base_layers/stream_order |
| MWS adjacency | built here (09e; 25 m buffer in batch 4) | pilot tehsils | lateral flow $F$ | data/interim |
| DEM | Copernicus GLO-30 | 30 m tiles over the pilots | heads ($z_{DEM}$), well covariates | raw/external/… |
| Villages and MWS overlaps | CoRE Stack (Census 2011 village codes as identifiers) | pilot tehsils | village sheets, population, livestock | raw/core_stack/… |

**Climate, land and soil**

| Dataset | Source | Coverage, resolution | Used for | Where |
|---|---|---|---|---|
| Fortnightly precipitation, runoff, ET | CoRE Stack (get mws data; IMD rain, SCS runoff, FLDAS ET) | per MWS, 2017–2026 | rain and runoff terms | raw/core_stack/… |
| ET by land cover | MOD16 via CoRE, 30 m by class | per MWS, monthly | evapotranspiration (§4.1) | data/interim/… |
| Land use | CoRE LULC (30 m, yearly) | pan-India | covers, rural mask (§2) | API / mount base_layers/lulc |
| Soil water capacity | CoRE soil layer | per MWS | soil bucket (§4.2) | API soil_type |
| Paddy extent | South and Southeast Asia paddy rice (Zenodo 21349862) | 2015, 2024 | crop water, irrigation | raw/external/… |
| Sugarcane | GEDI-based sugarcane map (Zenodo 10871164) | India | crop water, irrigation | raw/external/… |
| Crop statistics | DES district area, production, yield | 2010-11 to 2022-23 | dominant crops; irrigation checks | raw/des |

**Aquifers and groundwater**

| Dataset | Source | Coverage, resolution | Used for | Where |
|---|---|---|---|---|
| Principal aquifers | CoRE aquifer layer (CGWB) | pan-India polygons | aquifer class, Sy norms, regions | API aquifer_vector; mount base_layers/aquifer |
| Groundwater resource assessments | CGWB GWRA 2017, 2020, 2022–2025 (national and state reports) and CoRE soge vector | per assessment unit | irrigation and industrial extraction, recharge checks, T ranges | raw/cgwb; mount base_layers/SOGE |
| Specific-yield norms | GEC-2015 (in the state reports) | by aquifer | Sy (§4.5) | config |
| Soil and regolith thickness | Pelletier et al. (ORNL DAAC 1304) | 1 km | well covariate, finer regions | raw/external/… |
| GloFAS v4 groundwater parameters | JRC (LISFLOOD) | 0.05° | tested as priors, not adopted (§4.6) | raw/external/… |
| Dug-well levels | CGWB network (GEE asset) | 19,006 wells, 1994–2023, 4 a year | calibration and validation targets | raw/wells |
| Atal Bhujal wells | Atal Bhujal Yojana (GEE asset) | 5,490 points, 7 states, 2015–2022 | targets | raw/wells |
| India-WRIS wells | India-WRIS | 56,780 stations | targets (telemetric and manual) | raw/wells/… |
| Jaldoot wells | MoRD Jaldoot portal | 2-3 dug wells per village, May and Oct, 2022– | tested as targets, not adopted (§10) | raw/jaldoot |

**Use of water**

| Dataset | Source | Coverage, resolution | Used for | Where |
|---|---|---|---|---|
| 6th Minor Irrigation Census | Ministry of Jal Shakti (2017-18): scheme files and village schedules | every scheme and village | irrigation sources, pump energy, MI-based pumping | raw/mi6 |
| Population | Census 2011 by village (through CoRE) | village | domestic demand (§4.4) | raw/core_stack/… |
| Livestock | Livestock Census (through CoRE) | village / MWS | animal demand (§4.4) | API livestock |
| Canals | CoRE canal layer | pan-India lines | canal seepage, command (§4.7) | mount base_layers/canal |

**Streamflow and dams (basin scale, §12)**

| Dataset | Source | Coverage, resolution | Used for | Where |
|---|---|---|---|---|
| CWC river discharge | India-WRIS API (Central Water Commission) | 59 Krishna gauges, daily, 2015–2024; none for Ganga, Brahmaputra, Indus | baseflow target, flow checks | raw/streamflow/… |
| CWC station list | HydroSwift cwc_meta.csv (MIT) | all CWC stations, with basin and river | WRIS district spellings, basin filter | config/cwc_stations.csv |
| GRRR reanalysis | Google flood forecasting, global reanalysis (Nov 2026, CC-BY-4.0) | 50,342 Indian outlets, daily, 1980–2026 (2015–2026 kept) | check of CWC; flow where no gauge | raw/streamflow/… |
| Indian river flow reconstruction | Chuphal & Mishra 2023 (Zenodo 15637826) | Indian gauges, daily and monthly, to 2021 | independent check | raw/streamflow/… |
| Dams and barriers | Global Dam Watch v1.0 (Lehner et al. 2024, CC BY 4.0) | 41,145 barriers, 7,097 in India; capacity, catchment | regulation of each gauge | raw/external/… |
