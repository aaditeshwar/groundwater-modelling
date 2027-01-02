# Use-case queries: parameters and examples

`scripts/96_query.py` answers one planning question (a *use-case*) for one micro-watershed (MWS) on a basin model
that has already been built and calibrated. Nothing is refitted: a query replays the calibrated model over past
years, with or without a change, and reports the difference. The method behind each use-case, its assessment and
sample results are in `BALANCE_METHODOLOGY.md` §13.

## 1. Workflow

1. **Build the basin inputs** (once per basin): `scripts/92_run_subbasin_pipeline.py`.
2. **Calibrate** (once, or when inputs change): `scripts/94_run_variant.py <run name> <switches>`. The run folder
   (`gw-var/<run name>`) keeps the fitted parameters, the 40 parameter sets behind the ranges, and a
   `switches.json` with the run's settings. The current upper Krishna (KRU) default is `E16a3` (§1a). A candidate
   model is fitted from three starts (`START_SEED=1`, `2`, `3`) and the lowest-cost fit is kept (methodology §12.8).
3. **Query**: `python scripts/96_query.py gw-var/<run> usecase=<U1..U6> mws=<uid> [parameters]`.

The query reads the run's `switches.json`, so the model is simulated with the settings it was fitted with. For a
run made before `switches.json` existed, give the switches on the command line (e.g. `K_RE=gauge GAUGE_SCREEN=1`).

**Timing** (KRU, 4,515 MWS, on the NFS machine): about 6 s to load the basin and the fitted parameters, then about
1 s per replay; U5 with `bores=find` tries 8 sizes in about 2 s more. Every replay simulates the whole basin, so
changes reach neighbours (lateral groundwater flow) and the MWS downstream (stream flow).

## 1a. Which run and switches for each use-case, and why

**Main fits since 30 December 2026 (one rule for every sub-basin; `docs/DATA_SOURCES.md`).** Each is the step-19 switches plus `REGIONS_FILE=mws_regions_pilots_imd.csv` (rainfall classes of the regions from IMD rain), `RO_SCALE=1 ET_TAG=_imdros` (runoff scaled to IMD rain, with the soil and plant-water table made with it) and `STAGE1=stage1_prior_<SUB>_closed_imd_ros_allg.csv` (drainage prior trained on all 18 gauges); methodology §6.2 step 20, §11.1, §11.2. Limits: storage gain 0.4–1.75 × the GRACE target, prior misfit ≤ 1.10 against the all-gauge prior, November open-well median 0.6–1.5 × the measured.

| Sub-basin | Main fit | Second start (map check M6) | Family (rules L4, M7) | Borewell cards | Example MWS |
|---|---|---|---|---|---|
| Upper Krishna (`gw-kru`) | `KRU_F1_3` (1 Jan 2027): the `E34a3` line with `STREAMFLOW=0` (no direct gauge targets; the two that were fitted held only zero readings of seasonal stations; methodology §6.2 step 21). Before it: `E34a3` (30 Dec 05:50) | `KRU_F1_4` (stopped at the evaluation cap) | `KRU_Fk2`, `KRU_Ffb2`, `KRU_Feb2` (cap noted) | shown with the caveat | 18_44157, Dodamangadi (598379), Ramdurg; drought 2018, normal 2021 |
| Upper Bhima (`gw-bhu`) | `BHU_B10_3` (04:10) | `BHU_B10_2` | `BHU_Jk2`, `BHU_Jf1`, `BHU_Je1` | **withheld** (deep store moves the wrong way in dry basalt; skill −0.01) | 18_68343, Bavi (558786), Ashti |
| Upper Tungabhadra (`gw-tuu`) | `TUU_T10_1` (06:05); also `DIS_CAP_WET=10`, `STREAMFLOW=0` (Tunga gauges in the prior, not fitted) and the prior written `--in-range` | `TUU_T10_2` | `TUU_Lk2`, `TUU_Lf2`, `TUU_Le1` | shown with the caveat (skill +0.09, direction right in every class) | 18_22683, Attigere (606683), Davangere |
| Upper Tapi (`gw-tau`) | `TUU`-style line with `BASIN=13 STREAMFLOW=0 AREA_FILL=1 GRACE_W=100 SY_TOP=5 SY_TOP_MULT=4`: `TAU_U4_3` (30 Dec 13:10); Krishna-trained prior loaded | `TAU_U4_1` | `TAU_Wk1` (top zone `SY_TOP=6`), `TAU_We1` (recharge anchor); the heavier-GRACE member is the main fit | **withheld** (no skill on 11 stations) | 24_14080, Ichhapur (506221), Burhanpur |
| Upper Cauvery (`gw-cau`) | `CAU_E2_2` (30 Dec 17:50): TAU line with `BASIN=05 DIS_CAP_WET=10` on IMD nearest-point rain (`RAIN_FILE`, regions `_imd_near`, ET `_imdnear`, prior `_allg_near`) | `CAU_E2_3` | `CAU_Fk2`, `CAU_Fe2`, `CAU_E1_2` | **withheld** (skill +0.08 but wrong direction in both seasons) | 1_5145, Doddaganni (617186), Channarayapatna |
| Upper Mahanadi (`gw-mau`) | `MAU_S9_3` (30 Dec 23:55): TAU line with `BASIN=08 SINGLE_STORE=sedimentary DEEP_TREND_W=5` | `MAU_S9_2` | `MAU_Pe2` (recharge anchor), `MAU_Pf1` (lighter GRACE weight); thicker top zone dropped (November too deep) | with caveat (skill +0.24 on 56 stations; swing 14–20% of observed); one answer for both well types in sedimentary MWS | 5_42048, Matang (442686), Patan, Durg |
| Wainganga (`gw-wei`) | `WEI_A2_2` (31 Dec): TAU line with `BASIN=03 DEEP_TREND_W=5` | `WEI_A2_3` | `WEI_Fe2`, `WEI_Ff2` (both just outside the limits; accepted by the user as near-misses) | **withheld** (worse than no change on 28 stations) | 4_105500, Gaigohan (494834), Parasia, Chhindwara; drought 2018, normal 2024 |
| Gomti (`gw-gom`) | `GOM_A4_1` (1 Jan 2027): TAU line with `ANCHOR=none A_MAX=2`; adopted under the absolute gain band with two caveats (wrong-sign storage trend; recharge factor 1.9 unexplained); methodology §11.6 | `GOM_A4_2` | `GOM_Fe1`, `GOM_Ff1`, `GOM_A4_2` (nearly identical to the main fit) | none (alluvium: one store; skill +0.07 on 12 stations) | 12_275880, Gonda Rao (140344), Hardoi; drought 2024, normal 2020 |
| Middle Ganga (`gw-ugo`, "Upstream of Gomti Confluence to Muzaffarnagar") | `UGO_A4_1` (1 Jan 2027): as the Gomti | `UGO_A4_2` | `UGO_Fe1`, `UGO_A4_2` (`UGO_Ff1` fails the gain band) | none (skill −0.46 on 31 stations; deep tube wells not described) | 12_233512, Mamarkha (162761), Hadiya, Prayagraj; drought 2023, normal 2024 |
| Yamuna Middle (`gw-yam`) | not adopted: `YAM_A4_1` passes the limits but puts 236 deep wells in alluvium at 13 m against 30 m measured; awaits the two-store alluvium decision | | | | |

For river-flow questions in the Western Ghats of the upper Tungabhadra read `TUU_T9_3` (same settings with the Tunga gauges fitted: half the measured baseflow against a fifth, open wells 0.09 m worse). Family members = the main fit's switches plus `SY_TOP=5` (k), `GRACE_W=100 SY_TOP=5 SY_TOP_MULT=4` (fb), `ANCHOR=recharge A_MAX=2 SY_TOP=5 SY_TOP_MULT=4` (eb). Outputs: `98_output_set.py <main> alt=<second start> mws=<uid> tehsil=<tehsil> suffix=_<sub> dry= normal=`; the village account (57), the sanity rules (81) and the by-region figure now read the run's rain, runoff scaling and regions from its `switches.json` (before 30 December the village account showed satellite rain beside an IMD-rain fit). Borewell test set: `54b_borewell_test_set.py gw-var/<run> regions=data/interim/mws_regions_pilots_imd.csv`.

**Ganga plain on the corrected CGWB input (1–2 January 2027; trials, none adopted; methodology §7 error 6 and §11.6).** All are the main-fit line of the sub-basin plus `RO_NM_BLANK=skip` unless noted; no use-case answer is drawn from them until the reference line is decided.

| Runs | Switches added | Result |
|---|---|---|
| `GOM/UGO/YAM_F2_1..3` | `RO_NM_BLANK=skip` (recharge factor free to 2) | all pass; Gomti factor 1.4–1.7, cost below the published fit, later years 0.07 m worse; factor stays 1.9–2.0 in the other two |
| `UGO_F4_1..2` | the same on the two-store line | pass; 76–81 MWS at the surface (163), districts left out 1.92 m (1.82) |
| `GOM/UGO/YAM_F1_1..2`, `UGO_F3_1..2` | `A_MAX=1.0` (rain recharge at CGWB's figure) | pass only at the edge of the storage band in the Gomti and Yamuna Middle (one Yamuna start fails); two-store middle Ganga fails by 0.05–0.2 |
| `GOM/UGO/YAM_I1_1` | `A_MAX=1.3` (Gomti), `1.4` | factor at its cap; Gomti fails the band by 0.01 |

**Adopted on 2 January 2027** (user: refit on the corrected official table, even if a little worse on wells). These
replace the main fits of the table above for the Gomti, middle Ganga, Yamuna Middle and upper Mahanadi.

| Sub-basin | Main fit | Switch on top of the earlier main fit | Second start | Family | Published |
|---|---|---|---|---|---|
| Gomti | `GOM_F2_2` (one store) | `RO_NM_BLANK=skip` | `GOM_F2_1` | `GOM_Fe2`, `GOM_Ff2` | tab rebuilt |
| Middle Ganga | `UGO_F4_1` (two stores) | `RO_NM_BLANK=skip` | `UGO_F4_2` | `UGO_Fg5`, `UGO_Fs5` | tab rebuilt; borewell answers withheld (unseen-borewell skill −0.15) |
| Yamuna Middle | `YAM_F2_1` (one store) | `RO_NM_BLANK=skip` | `YAM_F2_3` | `YAM_Fh1` | not published: deep tube wells 13 m against 30 m measured |
| Upper Mahanadi | `MAU_T1_2` | `CGWB_SPLIT=merge` | `MAU_T1_3` | `MAU_Pf3` (`MAU_Pe3` stopped at its evaluation cap, left out) | tab rebuilt |

**Ranges (the 40 parameter sets), 2 January 2027.** Every run made before this date drew its sets without checking
them against the wells (methodology §5.7). To remake the sets of a finished run without refitting:

```
python scripts/94_run_variant.py <RUN> REDRAW=1 DRAW_CHECK=0.95 DRAW_CAP=1
```

then rerun U1, U2 and the `sets=40` queries, the sanity rules and the card facts, and repack
(`98p_pack_stage.py ... out=<new name>`). State of the run folders on 2 January, 16:40: `UGO_F4_1`, `BHU_B10_3`,
`WEI_A2_2` hold cap-and-check sets; `KRU_F1_3`, `TUU_T10_1`, `TAU_U4_3`, `CAU_E2_2`, `YAM_F2_1`, `MAU_T1_2` hold
check-alone sets (too narrow, not adopted); the original sets are beside them as `*.before_drawcheck`. The published
tabs of the middle Ganga and the Mahanadi were built on check-alone sets; the seven older tabs on the original sets.
| `GOM/UGO/YAM_G1_1`, `G2_1` | `A_MAX=1.0 RO_ROOM=3`, `2` | set aside: more MWS at the surface, storage band fails in the Gomti and Yamuna Middle |
| `GOM_H1_1`, `H2_1` | `STAGE1=stage1_prior_GOM_maighat.csv STAGE1_SIGMA=1.0` (drainage prior from the Maighat record), factor free and 1 | factor 1.25–1.40 when free; November level too shallow (2.6 m), later years 0.08 m worse |
| `GOM/UGO/YAM_E1_1`, `E2_1` (before the correction) | `A_MAX=1.0 CANAL_DIST_MM=60`, `120` (canal recharge spread by FAO district surface-water share) | 120 passes in all three; superseded by the corrected table |

**Before it, 29 December 12:08 to 30 December 05:50 (upper Krishna): `E30a3`** = the `E23c3` switches plus `STAGE1=stage1_prior_KRU_closed_imd.csv` (drainage prior built on IMD rain; limit on its misfit 1.10) and `JAN_TARGET=1` (November-to-January well changes as targets); methodology §6.2 step 19. Second start for the map check M6: `E30a1`. Family (rules L4 and M7): `E30k1` (top zone 5 m: `SY_TOP=5`), `E30eb2` (recharge fixed at the CGWB figure: `ANCHOR=recharge A_MAX=2 SY_TOP=5 SY_TOP_MULT=4`), `E30fb1` (`GRACE_W=100 SY_TOP=5 SY_TOP_MULT=4`). No separate borewell fit: `E20h2` and `E20k3` left the family on 29 December (no fit predicts borewells at unseen stations; `82_card_facts.py` is run without `bore=`). Every use-case reads `E30a3`; the family gives the ranges. All output jobs are in `scripts/98_output_set.py`; the borewell test is `scripts/54b_borewell_test_set.py`. The table and notes below describe earlier fits and are kept as history.

**Before it, 28 December 18:25 to 29 December 12:08: `E23c3`** = the `E21m2` switches plus `RO_ROOM=5` (methodology §6.2 step 18; limit on the drainage-prior misfit 1.17 from here on). Comparison fit for M6: `E23c1`. It is no worse than `E20h2` on borewells in districts left out (−0.12 m, 90% range −0.27 to +0.02), so whether borewell questions still need `E20h2` beside it is open; until decided, quote both. Family members for rule L4 (`82 family=`), all with `RO_ROOM=5`: `E23k51`, `E23e52`, `E23f52`; borewell side `E20h2`, `E20k3` (kept beside the main fit for borewell questions, user decision of 28 December). Read `E23c3` for `E21m2` and `E23c1` for `E21m3` in the table below.

**Before it, 17:50 to 18:25: `E23b2`** = the `E21m2` switches plus `RO_ROOM=3` (CGWB other-source recharge tapers to nothing as the shallow water table reaches the ground; methodology §6.2 step 17). Comparison fit for M6: `E23b3`. Read `E23b2` for `E21m2` and `E23b3` for `E21m3` in the table below; the borewell fit stays `E20h2`. Family members for rule L4 (`82 family=`): `E21k2`, `E21e2`, `E21f1` (being refitted with `RO_ROOM=3`).

**Two fits by question (28 December 2026, 11:20 IST).**

| Question | Fit | Why |
|---|---|---|
| Open wells, November and May levels, monsoon gain, where recharge stays, all basin maps (U1, U1.1, U1.2, U2, U6.1, U3.1 open wells) | **`E21m2`** (main fit) | November level near the wells (3.6 m against 3.3 measured); open wells in districts left out 0.18 m better beyond noise |
| Borewells: long-run fall under a draw, borewell headroom (U3 borewells, U4, U5, U5.1, U6 borewells) | quote **`E21m2`** with **`E20h2`** beside it and give the wider range | E21m2 has the deep storage coefficient at its bound; E20h2 has the lowest borewell error (6.07 against 6.29 m) and the coefficient inside its bounds |
| Map check M6 (does a class change with a second fit?) | `E21m3` against `E21m2` | same switches, another start |

`E21m2` = the `E20h2` switches plus `RECH_MIX=1 SY_TOP=4 SY_TOP_MULT=3 A_MAX=1.2 START_SEED=2` (recharge spread over the years; top 4 m of the shallow store at three times the yield; recharge factor up to 1.2). The page and the methodology figures are drawn from `E21m2`; the commands below name `gw-var/E20h2` and work the same with `gw-var/E21m2`. Methodology §6.2 step 16 and §6.4.

**Before it, KRU default `E20h2`** (27 December 2026, 22:05 IST): `E20f2` plus `CHANNEL_RAMP=1` (channel seepage phased in; fixes the open-well sign flip under a draw). `E20f2` (17:45 to 22:05) was: the `E17c3` switches plus `RAIN=imd ET_TAG=_imd REGIONS_FILE=mws_regions_pilots.csv GRACE_W=30` (IMD rain, CoRE runoff, regions on their CoRE-rain classes, heavier GRACE weight). `96_query.py` and `97` read the run's own `switches.json`; `57` and `57c` need `RAIN=imd ET_TAG=_imd`. Second run for borewell questions: `E20h1`. After each output set run `81_sanity_rules.py` and `82_card_facts.py` (labels, map checks and card wording by rule). Before it, on the same day: `E17c3` (13:45; CoRE rain), `E16a3` (the same without the fitted specific yield; the use-case figures are being redone from it), `E14a3` (E16a3 without the seepage cap), and `E8t`, fitted on input tables that counted 1,741 MWS
two to four times (cannot be used). Why this model, step by step, is in the methodology (version 2) §6.2 (steps 10 to
13) and §6.4; how a fit is chosen in §5.6; what is still open in §9. Its switches:

```
K_RE=gauge STREAMFLOW=10 CHANNEL_CAP=0.2 LOO_GROUP=district GAUGE_SCREEN=2 STAGE1=stage1_prior_KRU_closed.csv
STAGE1_SIGMA=1.3 GRACE=grace_KRU_yearly_nores_nosoil_gldas.csv GRACE_W=10 ANCHOR=none A_MAX=2 LAT_CAP=1 ET_TAG=_v2
DEEP_SHRINK=10 LEAK_MID=1 SPILL_QUICK=1 CLASS_SIG=b:0.05 REGION_SIG=b:0.05 BLOCK_JOIN=state SEEP_CAP=0.5 SY_FIT=1 SY_FIT_LO=0.5 SY_FIT_HI=1.5 START_SEED=3
```

**Second run for borewell questions: `E20h1`** (the same switches, `START_SEED=1`; before: `E20f3`, `E17c2`, `E16a2`). The wells cannot tell the two
apart; they differ in the drained storage of the deep store (median 0.041 in E20h2, 0.076 in E20h1). U4 and U5 are
run on both and the wider range is quoted.

| Switch | What it does | Why |
|---|---|---|
| `CHANNEL_CAP=0.2` | caps seepage from stream channels | uncapped, channels flooded the stores below them |
| `GAUGE_SCREEN=2` | zeros of closed gauging stations are missing, not dry | the dry-season "baseflow" fitted before was a closed station |
| `STAGE1=…_closed.csv`, `STAGE1_SIGMA=1.9` | a weak prior on dry-season drainage from gauges across the Krishna | wells alone do not fix drainage |
| `GRACE=…_nores_nosoil_gldas.csv`, `GRACE_W=10` | yearly storage change compared with GRACE, after the change in reservoir storage (CWC bulletins) and in soil water (GLDAS) is taken out | wells alone do not fix storage; GRACE sees all water, and soil water changes as much between years as groundwater; a higher weight only pushes the deep storage to its bound |
| `SEEP_CAP=0.5` | seepage from water bodies capped at 0.5 mm a day over the MWS | uncapped, a few MWS that are mostly reservoir or river took over 3,000 mm a year, nearly all of which spilled out again |
| `BLOCK_JOIN=state` | CGWB figures joined to blocks by state and name | five KRU blocks carried a mixed figure |
| `A_MAX=2`, `ANCHOR=none` | recharge factor fitted, up to twice CGWB's figure | at 3 the recharge is implausible in basalt; at 1.5 storage is far below GRACE |
| `LAT_CAP=1` | caps lateral flow between shallow stores | uncapped it moved more water than gradients support |
| `ET_TAG=_v2` | corrected table that times recharge within the year | missing months and repeated rows in the first table |
| `DEEP_SHRINK=10` | deep-store parameters held near the class value where a region has few borewells | a region left without borewells flipped a prediction's sign |
| `LEAK_MID=1` | leakage between stores from mid-season levels | from start-of-season levels the deep store filled in the wrong season |
| `SPILL_QUICK=1` | recharge reaching a store at the surface becomes quick runoff | it was being dropped from the balance (52 mm a year) |
| `CLASS_SIG=b:0.05 REGION_SIG=b:0.05` | drainage exponent held at 1.5 | it trades off against the drainage rate; the data cannot separate them |
| `START_SEED=3` | of three starts with equal well scores and costs within 0.1%, the one whose deep storage is near its outside value | a single start is not reproducible, and cost cannot separate the starts (methodology §12.5) |

The input tables must be those rebuilt on 27 December 2026 (one row per MWS; methodology §12.6, error 5).

**Quote with ranges.** Across starts the storage swing runs from 9.5% to 23% below GRACE and the drainage rate's
median from 0.07 to 0.24, so storage totals and drainage parameters from this model are ranges, not single values.
Every what-if answer should be run with `sets=40` (§2) and given as a middle value with its range.

**Switches at query time.** A few switches change only how the model is replayed and can be added to a query without
refitting, because they add no fitted parameters:

| Use-case | Switch | Why |
|---|---|---|
| U1, U1.1, U1.2, U2 | none | they read the fitted balance |
| U3, U3.1 | `WELL_LIMIT=1` optional | to see wells going dry and unmet demand in long droughts |
| U4, U5 | `WELL_LIMIT=1` | how much demand goes unmet when wells go dry can only be answered with the limit; without it a large draw shows an endless fall |
| U6 | `SHALLOW_BOTTOM=1` optional | caps the recharge works can add by the room in the weathered zone; U6.1 is the better screen |

With `WELL_LIMIT`, unmet demand is a loss to users, not drawn from elsewhere; `DEEPEN=1` moves the unmet dry-season
shallow demand to the deep store (wells deepened), and the query prints the unmet water also as hectares of a
dry-season crop (`area_crop=`, default wheat). Switches that add fitted parameters (`DEEP_LAT`, `SY_LAYERS`) need a
run fitted with them; neither improved the fit (methodology §12.5).

**Sequences and starting point (U3–U6).** `years=2023,2023,2023,2019,2019` replays those water years in that order;
`cycles=` repeats the sequence; `start=now` begins from the saved run's state of May 2025 instead of May 2017. Any
intervention (U4–U6) can so be asked under a drought sequence of U3.

## 2. Common parameters

| Parameter | Meaning | Default |
|---|---|---|
| `usecase` | `U1` … `U6` | `U1` |
| `mws` | the MWS asked about (CoRE uid, e.g. `18_44157`) | required |
| `cycles` | how many times the years 2017–24 are replayed for U4–U6 (16 years with 2) | 3 |
| `out` | name of the output files | `q_<usecase>_<mws>` |

**Outputs** go to `data/processed/`:

- `query_<out>.csv`: the answer table;
- `query_<out>_sources.csv`: for draws, where the water comes from (storage, stream, neighbours);
- `query_<out>_downstream.csv`: for U4–U6, the 12 MWS below on the drainage graph.

The answer is also printed in plain words, with the time taken.

**Water levels** are depths below the ground in metres. `dtw1` is the shallow store (open wells); `dtw2` is the deep
store (borewells; in alluvium the two are one). In what-if results, + means the water is deeper than without the
change, and − means it is higher.

## 3. The use-cases

### U1: How deep is the water?

Depth to water in May (before the monsoon) and November (after it), each year, for both stores.

```
python scripts/96_query.py gw-var/E20h2 usecase=U1 mws=18_44157
```

*Note:* U1 currently replays the model. The calibrated run already holds these values for every MWS, with
uncertainty ranges for the fluxes, and U1 will be changed to read them from there.

### U1.1: Village water balance

Not in this script: `scripts/57_village_balance.py` (rain, runoff, recharge, pumping and storage for a village, from
the MWS it lies in).

### U2: Water stored by the monsoon, for the rabi crop

The water added to the ground by each monsoon (m³), and the area of wheat (400 mm of irrigation) or gram (150 mm) it
could irrigate.

```
python scripts/96_query.py gw-var/E20h2 usecase=U2 mws=18_44157
```

### U3: Droughts in a row

The water level in May through a run of drought years, against the same years with normal years in their place.

| Parameter | Meaning | Default |
|---|---|---|
| `drought_years` | water years replayed in a row as the droughts (a water year runs June–May) | the basin's driest kharif, 1, 2 and 3 times |
| `before` | years replayed before the droughts | `2017,2018,2019,2020` |
| `after` | years replayed after them | `2021,2022,2023,2024` |

`drought_years=2023,2023` replays water year 2023 (June 2023 – May 2024, the driest kharif of 2017–24 in KRU, about
0.57 of the mean monsoon rain) twice in a row: two droughts like 2023 back to back. It is compared with the same
sequence where those two years are the most normal year.

```
# two droughts like 2023
python scripts/96_query.py gw-var/E20h2 usecase=U3 mws=18_44157 drought_years=2023,2023
# a 2018-type drought followed by a 2023-type drought
python scripts/96_query.py gw-var/E20h2 usecase=U3 mws=18_44157 drought_years=2018,2023
# the default: the driest year once, twice and three times
python scripts/96_query.py gw-var/E20h2 usecase=U3 mws=18_44157
```

### U4: A new industry

A new groundwater draw at the MWS: from the deep store in hard rock, from the single store in alluvium.

| Parameter | Meaning | Default |
|---|---|---|
| `industry` | a sector of `config/industry_draws.csv` (`dairy`, `sugar_mill`, `textile_unit`, `tannery`, `data_centre`, `bottling_kaladera`, `textile_cluster`) | – |
| `draw_m3_yr` | or a draw of your own, m³ a year | – |
| `days_K`, `days_R`, `days_Z` | with `draw_m3_yr`: days of drawing in the monsoon (Jun–Oct), Nov–Feb and Mar–May | the season lengths (all year) |

```
python scripts/96_query.py gw-var/E20h2 usecase=U4 mws=18_44157 industry=textile_unit
python scripts/96_query.py gw-var/E20h2 usecase=U4 mws=18_44157 industry=sugar_mill cycles=2
# a 300 m3/day unit working only in the dry season (Nov-May, 212 days)
python scripts/96_query.py gw-var/E20h2 usecase=U4 mws=18_44157 draw_m3_yr=63600 days_K=0 days_R=120 days_Z=92
```

The answer gives the extra drop each year in the MWS and its two rings of neighbours, where the water comes from
(storage, water that would have drained to the stream, inflow from around), and the change in stream flow
downstream.

### U5: How many more borewells?

N new borewells, each pumping a set volume in the dry season, as an extra draw.

| Parameter | Meaning | Default |
|---|---|---|
| `bores` | a number of new bores, or `find` to try 5, 10, 20, 40, 80, 160, 320, 640 | `find` |
| `m3_day` | pumping per bore per day | 25 |
| `days_R`, `days_Z` | pumping days in Nov–Feb and Mar–May (none in the monsoon) | 60, 60 |
| `limit` | method A: largest acceptable extra fall of the water level, m a year, over the last cycle | 0.1 |
| `dry_limit` | method B: largest acceptable extra share of existing wells (MI Census, tehsil) that run dry in the driest May | 0.05 |

```
python scripts/96_query.py gw-var/E20h2 usecase=U5 mws=18_44157
python scripts/96_query.py gw-var/E20h2 usecase=U5 mws=18_44157 bores=80
# bigger bores pumping longer
python scripts/96_query.py gw-var/E20h2 usecase=U5 mws=18_44157 bores=find m3_day=40 days_R=90 days_Z=60
```

Method A (no lasting decline) is usable now as a range. Method B rests on the model's absolute depths, which are not
yet reliable (§13.6): treat it as a question for the community ("how many of today's wells can we accept going dry
in a bad year?").

### U6: Works and crops

Supply-side works and demand-side changes at one MWS, alone or together in one query.

**Crops.** The seasonal irrigation of each crop is in `config/crop_water.csv` (mm over the cropped area in the
monsoon, Nov–Feb and Mar–May; the values are illustrative and should be replaced by local ones). A crop change draws
water only in the seasons each crop is irrigated, from open wells and borewells in the MWS's current shares.

| Parameter | Meaning |
|---|---|
| `crop=<from>:<to>:<ha>` | change `<ha>` hectares from one crop to another; several changes joined by `+` |
| rotations | a crop may be a rotation on the same land, kharif/rabi/summer: `fallow/wheat`, `cotton/gram`, `soybean/onion` |
| `drip=<crop>:<ha>:<share>` | drip or sprinkler on `<ha>` of a crop, saving `<share>` of its irrigation; several joined by `+` |

Crops in the table: jowar (rabi), wheat, gram, sugarcane, cotton, groundnut (summer), paddy, vegetables, soybean,
maize, onion, fallow. Add a row to the table for another crop.

**Works.** Works catch monsoon runoff (at most the MWS's mean monsoon runoff). A share infiltrates to the shallow
store, and the rest evaporates. What they catch no longer flows downstream: the loss is routed down the drainage
graph, together with the extra drainage that the recharge feeds back to the stream later in the year.

| Parameter | Meaning | Default |
|---|---|---|
| `ponds` | number of farm ponds, or their volumes in m³ (`ponds=300,450,600`) | 0 |
| `pond_m3` | volume of each pond, with a number of ponds | 300 |
| `check_dams` | number of check dams, or their capacities in m³ (`check_dams=5000,8000`) | 0 |
| `dam_m3` | capacity of each check dam, with a number of dams | 5000 |
| `desilt_m3` | extra tank capacity from desilting, m³ | 0 |
| `fills` | times the works fill in a monsoon | 2 |
| `infil` | share of the caught water that recharges | 0.5 |
| `works_at` | put the works at another MWS (e.g. upstream) and see the effect at `mws` | the queried MWS |

```
# demand side
python scripts/96_query.py gw-var/E20h2 usecase=U6 mws=18_44157 crop=jowar:sugarcane:20
python scripts/96_query.py gw-var/E20h2 usecase=U6 mws=18_44157 crop=jowar:wheat:20+jowar:sugarcane:10 drip=sugarcane:10:0.3
# a second (rabi) crop on 30 ha of kharif-only soybean
python scripts/96_query.py gw-var/E20h2 usecase=U6 mws=18_44157 crop=soybean/fallow:soybean/gram:30
# supply side
python scripts/96_query.py gw-var/E20h2 usecase=U6 mws=18_44157 ponds=20 check_dams=2
python scripts/96_query.py gw-var/E20h2 usecase=U6 mws=18_44157 ponds=300,300,500 check_dams=5000,12000 desilt_m3=10000
# both
python scripts/96_query.py gw-var/E20h2 usecase=U6 mws=18_44157 crop=jowar:sugarcane:20 ponds=20 check_dams=2
# check dams upstream: what reaches the MWS below?
python scripts/96_query.py gw-var/E20h2 usecase=U6 mws=18_16580 check_dams=10 works_at=18_44157
```

**Reading the downstream table.** For the MWS below, it gives the change in the stream flow coming in (m³) in each
season, in the seepage from the stream to the ground, and in the May water level. Works upstream typically take
water from the stream in the monsoon and return part of it in the dry season (drainage of the extra recharge).
Seepage changes only where the stream loses water to the ground: in the model, where the water table is below the
drainage threshold, so mostly in the dry season.

### U1.2: This year's water level (nowcast)

`python scripts/96_query.py gw-var/E20h2 usecase=NOW mws=<uid> start=now years=2025 NOWCAST=2025`. The saved run is
stepped from its state of May 2025 through the water year under way with CoRE's rain, runoff and evapotranspiration;
pumping is carried from the last year with data. Output: this November's and next May's depth against last year's.
MWS whose CoRE inputs end before the monsoon does are flagged "not a forecast". Methodology §13.3.

### U3.1: Which MWS suffer most in a run of droughts? (map)

`python scripts/97_maps.py gw-var/E20h2 layer=drought`. Two replays of the whole basin: two kharifs like the driest
(2023) against two like a normal one (2024), the rest of the year and pumping as 2024. Output per MWS: extra May depth
after the second drought year, open wells and borewells, in classes. Methodology §13.6.

### U5.1: How many more borewells can each MWS take? (map)

`python scripts/97_maps.py gw-var/E20h2 layer=headroom [depth_limit=1] [limit=0.1]`. U5 for every MWS at once, in
batches of MWS that do not interact. Each MWS is tested alone, so the numbers do not add up over a tehsil.
Methodology §13.9.

### U6.1: Can recharge works add storage here? (figure and map)

`python scripts/97_maps.py gw-var/E20h2 layer=retain [mws=<uid>] [add_mm=10]`. Extra recharge is added to the shallow
store of every MWS each monsoon; of the water added, the share that cannot enter (store at the surface), the share
that drains to the stream, and the share that stays in the ground. With `mws=` a figure for that MWS is drawn too.
Where most of it stays, supply-side works make sense; elsewhere the answer is in crops and pumping. Methodology
§13.11. (`layer=room`, the earlier map, depends on a fitted parameter and is not used.)

### U6.2: Where is land cropped in the monsoon only, and where through the dry season? (pilot map)

Not a query on a fitted run: a map from nine years of land use, terrain and distance to outside water
(methodology §10.11a). Called a cropping map until a water-use classification from the NDVI series exists.

```
python scripts/104_zones_pilot.py <clone root> sub=bhu run=BHU_B10_3 procs=8
# the rules are arguments: most=5 few=2 slope=15 canal_m=1000 wb_ha=1 wb_m=200 big_ha=50 big_m=1000 river_order=5 river_m=500
```

Writes `zones_pilot_<sub>.tif` (10 m; 1 high runoff, 2 seasonal, 3 mixed, 4 perennial, 5 cropped and set aside,
6 other), `_coarse.tif` (every 10th pixel), `_mws.csv` (per MWS shares and terrain of the two zones) and
`_check.txt` (terrain check and the check against the run's shallow water level). `run=` is used only for the list
of MWS and for the last check. Upper Bhima: about 8 minutes on 8 processes.

### U1 for the basin (map)

`python scripts/97_maps.py gw-var/E20h2 layer=depth`. Median May depth 2017–24 per MWS. The open-well map is usable; the
borewell map is not (the model's absolute deep level is weakly set).

### Ranges and figures

Add `sets=40` to any U3, U4, U5, U6 or U1.2 query: the answer is computed again for the run's 40 saved parameter sets
and the 10th, 50th and 90th percentiles are added to the table (about a minute a query). U1 and U2 take their ranges
from the saved run.

`python scripts/fig_query.py <query name>` draws the figure for a community from what the query wrote: the middle
of the 40 sets as the line and their range as a band. Several U4 or U6 queries, separated by commas, are drawn as one
panel each on a common scale: `python scripts/fig_query.py q_a,q_b,q_c titles=Works;Cane;Both` (in a title, `_`
stands for a space).

## 4. Planned (not yet in the script)

- A stocks-and-flows picture of the village balance (U1.1) and a figure for U1.2.
- Ranges that include the districts-left-out error and the spread between fits from different starts.
- Ranges for the maps, U2 and U6.1.
- Reading a Commons Connect plan (the planned structures and their volumes per MWS) as U6's input.
