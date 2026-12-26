# Use-case queries: parameters and examples

`scripts/96_query.py` answers one planning question (a *use-case*) for one micro-watershed (MWS) on a basin model
that has already been built and calibrated. Nothing is refitted: a query replays the calibrated model over past
years, with or without a change, and reports the difference. The method behind each use-case, its assessment and
sample results are in `BALANCE_METHODOLOGY.md` §13.

## 1. Workflow

1. **Build the basin inputs** (once per basin): `scripts/92_run_subbasin_pipeline.py`.
2. **Calibrate** (once, or when inputs change): `scripts/94_run_variant.py <run name> <switches>`. The run folder
   (`gw-var/<run name>`) keeps the fitted parameters and a `switches.json` with the run's settings. The current
   upper Krishna (KRU) default is `E7t` (E7k on the corrected ET table, `ET_TAG=_v2`, with the deep store held near the class value where a region has few deep wells, `DEEP_SHRINK=10`; `K_RE=gauge STREAMFLOW=10 CHANNEL_CAP=0.2 LOO_GROUP=district
   GAUGE_SCREEN=1 STAGE1=stage1_prior_KRU.csv STAGE1_SIGMA=1.9 GRACE=grace_KRU_yearly.csv GRACE_W=100 ANCHOR=none
   A_MAX=2 LAT_CAP=1 ET_TAG=_v2 DEEP_SHRINK=10`); E7r (without `DEEP_SHRINK`) 10:00–11:00, E7k (without either) until 25 Dec 10:00, `E5scr` before that.
3. **Query**: `python scripts/96_query.py gw-var/<run> usecase=<U1..U6> mws=<uid> [parameters]`.

The query reads the run's `switches.json`, so the model is simulated with the settings it was fitted with. For a
run made before `switches.json` existed, give the switches on the command line (e.g. `K_RE=gauge GAUGE_SCREEN=1`).

**Timing** (KRU, 4,515 MWS, on the NFS machine): about 6 s to load the basin and the fitted parameters, then about
1 s per replay; U5 with `bores=find` tries 8 sizes in about 2 s more. Every replay simulates the whole basin, so
changes reach neighbours (lateral groundwater flow) and the MWS downstream (stream flow).

## 1a. Which run and switches for each use-case, and why

The calibrated run sets the parameters; a few switches change only how the model is replayed and can be added on the
command line of a query (they take precedence over the run's `switches.json`) without refitting, because they add no
fitted parameters: `WELL_LIMIT=1` (pumping stops where wells run dry) and, once adopted, `SHALLOW_BOTTOM=1` (a
bottom to the weathered zone). Switches that add parameters (`DEEP_LAT`, `SY_LAYERS`) need a run fitted with them.
Every choice below, and the runs it rests on, is in `docs/BALANCE_METHODOLOGY.md` §12.5.

**KRU default from 26 December 2026: `E8t`** (replaces E7t; adopted under the rule agreed on 25 December).
Switches: E7t's, with `GAUGE_SCREEN=2` (zeros of closed CWC stations are missing, not dry), `STAGE1=stage1_prior_KRU_closed.csv`
(the prior rebuilt without those zeros), `LEAK_MID=1` (leakage from mid-season levels), `SPILL_QUICK=1` (recharge
reaching a store already at the surface is booked as quick runoff, so the balance closes), the drainage exponent
pinned at 1.5 (`CLASS_SIG=b:0.05 REGION_SIG=b:0.05`; it is not identifiable beside the drainage rate) and
`START_SEED=2` (the lowest-cost fit of three starts). Why: E7t was fitted to a dry-season baseflow target that turned
out to be closed-station zeros, and it loses 52 mm a year of recharge at the surface. Against E7t (paired bootstrap):
later years −0.11 m (90% range −0.20 to −0.01), open wells in later years −0.09 m; with districts left out it ties
(all 3.96 m, shallow 3.58, deep 6.01). Storage swing 9.5% below GRACE; prior fit 1.08 (E7t 1.49); November deeper
than May in 288 MWS (381). *Quote with ranges:* across the three starts the storage swing is 9.5–23% below GRACE and
the drainage rate's median 0.07–0.24, so storage totals and drainage parameters from this model are ranges, not
single values; the recharge factor sits near its cap of 2 (median 1.97), which is open. The maps, example queries and figures were redone on E8t
on 26 December (methodology §13.13); do not use the storage-room map until its definition of "full" is changed. Where the rows below say E7t, read E8t.


| Use-case | Run | Switches at query time | Why |
|---|---|---|---|
| U1 water table, U1.1 village balance (past years) | E7t | none | E7k's model on the corrected recharge-timing table (§12.7 of the methodology; E7k rests on the faulty one): with the deep store held where deep wells are few: wells with districts left out 3.96 m, shallow 3.52 m, deep 6.23 m, baseflow r 0.57, storage matching GRACE, baseflow r 0.56, storage matching GRACE; the well limit, deep lateral flow, layered Sy and terrain did not improve the fit |
| U2 rabi water (past years; future with `years=`) | E7t | none | as U1; pumping is an input for past years, so a limit adds nothing there |
| U3 droughts in a row | E7t | `WELL_LIMIT=1` optional | the drought replay is about levels; add the limit to see wells going dry and unmet demand in long droughts |
| U4 a new industry | E7t | `WELL_LIMIT=1` (E6well3 settings) | the question is how many wells go dry and how much demand goes unmet, which only the limit can answer; without it a large draw shows an endless fall |
| U5 how many more borewells | E7t | `WELL_LIMIT=1` | as U4: method B's "level that wells can follow" needs wells that stop when dry |
| U6 works and crops | E7t | `SHALLOW_BOTTOM=1` (once the cap is in the query) | the room left in the aquifer caps the recharge works can add (WELL Labs, Jalna; bottom = the smaller of the MI dug-well 75th percentile and 25 m, `BOTTOM_CAP` default); in E6b1 the median MWS-year has no room left at the end of the monsoon; the bottom does not change the fit (E6b1), so it is added at query time |

Not used for any use-case yet: `DEEP_LAT` (deep lateral flow; poorly constrained, cancels the well limit's effect),
`SY_LAYERS` (rejected: wells much worse, E6b2). The unmet demand under `WELL_LIMIT` is a loss to users, not drawn from elsewhere;
in the what-ifs `DEEPEN=1` moves the unmet dry-season shallow demand to the deep store in the share of deep wells
still working (wells deepened), and the query prints the unmet water also as hectares of a dry-season crop that can no
longer be irrigated (`area_crop=`, default wheat). Test (E5scr, MWS 18_44157, a textile unit with `WELL_LIMIT=1`):
unmet pumping is about 30 m³ a year after 24 years: the borewells there (50–100 m) stay well below the water table,
which falls 2.4 m, so the limit hardly acts and the answer is the fall itself.

**Sequences and starting point (U4–U6).** `years=2023,2023,2023,2019,2019` replays those water years in that order
(`cycles=` repeats the list, default 1 when `years=` is given), for a run of droughts or a guess at the coming years
from past ones. `start=now` begins from the saved run's state at the end of its last water year (May 2025) instead of
May 2017, so the answer is about the years ahead. Example (E7k, MWS 18_44157, a textile unit, three years like 2023
then two like 2019, from May 2025): borewells 0.16 m lower after one year, 0.68 m after five; the open-well column
jumped by 0.5 m in the first year because channel seepage switched on fully when the table crossed $d_0$ by 1 cm,
which `CHANNEL_RAMP` smooths but at a small cost to the fit (E7q, not adopted), so near $d_0$ the open-well
column can jump in a year where the table crosses it.

**E7k/E7t against E7m (decided 25 Dec).** Moving the March–May recharge to the next monsoon (E7m, refitted on the
fixed table as E7w) fits wells better with districts left out (3.89 against 3.96 m) and removes false dry-season
rises, but predicts later years worse (3.54 against 3.18 m, the 2022 monsoon at shallow wells). The default keeps
E7t; for U1 in past years the dry-season rises are marked, and for nowcasts the later-years score is the one that
matters.

**Nowcast (built 25 Dec).** `python scripts/96_query.py gw-var/E7t usecase=NOW mws=<uid> start=now years=2025
NOWCAST=2025`: the saved run from its state of May 2025 through water year 2025, with CoRE's 2025 rain, runoff and
ET; pumping is carried from 2024 (its table ends there; the run prints what it carried); November and May levels
against the run's last fitted year. MWS whose CoRE inputs end in June 2025 (15 in KRU, 14 of them in Jath) are
flagged "not a forecast". Example, 18_44157: November 2025 3.5 m (open wells) and 8.8 m (borewells), 0.6 and 0.2 m
shallower than November 2024. Earlier plan text:  Stepping the saved run through a year it was fitted on reproduces the fit, so the check of
predicting ahead is the temporal test (fitted on 2017–21, scored on 2022–23). The nowcast itself is `start=now` with
`years=` set to a new water year once its inputs are in: CoRE already serves rain, runoff and ET to June 2026 (water
year 2025) for 4,500 of KRU's 4,515 MWS; the pumping and ET-by-cover inputs end in 2024 and would be carried forward
from 2024 (stated in the answer) until refreshed.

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
python scripts/96_query.py gw-var/E5scr usecase=U1 mws=18_44157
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
python scripts/96_query.py gw-var/E5scr usecase=U2 mws=18_44157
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
python scripts/96_query.py gw-var/E5scr usecase=U3 mws=18_44157 drought_years=2023,2023
# a 2018-type drought followed by a 2023-type drought
python scripts/96_query.py gw-var/E5scr usecase=U3 mws=18_44157 drought_years=2018,2023
# the default: the driest year once, twice and three times
python scripts/96_query.py gw-var/E5scr usecase=U3 mws=18_44157
```

### U4: A new industry

A new groundwater draw at the MWS: from the deep store in hard rock, from the single store in alluvium.

| Parameter | Meaning | Default |
|---|---|---|
| `industry` | a sector of `config/industry_draws.csv` (`dairy`, `sugar_mill`, `textile_unit`, `tannery`, `data_centre`, `bottling_kaladera`, `textile_cluster`) | – |
| `draw_m3_yr` | or a draw of your own, m³ a year | – |
| `days_K`, `days_R`, `days_Z` | with `draw_m3_yr`: days of drawing in the monsoon (Jun–Oct), Nov–Feb and Mar–May | the season lengths (all year) |

```
python scripts/96_query.py gw-var/E5scr usecase=U4 mws=18_44157 industry=textile_unit
python scripts/96_query.py gw-var/E5scr usecase=U4 mws=18_44157 industry=sugar_mill cycles=2
# a 300 m3/day unit working only in the dry season (Nov-May, 212 days)
python scripts/96_query.py gw-var/E5scr usecase=U4 mws=18_44157 draw_m3_yr=63600 days_K=0 days_R=120 days_Z=92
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
python scripts/96_query.py gw-var/E5scr usecase=U5 mws=18_44157
python scripts/96_query.py gw-var/E5scr usecase=U5 mws=18_44157 bores=80
# bigger bores pumping longer
python scripts/96_query.py gw-var/E5scr usecase=U5 mws=18_44157 bores=find m3_day=40 days_R=90 days_Z=60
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
python scripts/96_query.py gw-var/E5scr usecase=U6 mws=18_44157 crop=jowar:sugarcane:20
python scripts/96_query.py gw-var/E5scr usecase=U6 mws=18_44157 crop=jowar:wheat:20+jowar:sugarcane:10 drip=sugarcane:10:0.3
# a second (rabi) crop on 30 ha of kharif-only soybean
python scripts/96_query.py gw-var/E5scr usecase=U6 mws=18_44157 crop=soybean/fallow:soybean/gram:30
# supply side
python scripts/96_query.py gw-var/E5scr usecase=U6 mws=18_44157 ponds=20 check_dams=2
python scripts/96_query.py gw-var/E5scr usecase=U6 mws=18_44157 ponds=300,300,500 check_dams=5000,12000 desilt_m3=10000
# both
python scripts/96_query.py gw-var/E5scr usecase=U6 mws=18_44157 crop=jowar:sugarcane:20 ponds=20 check_dams=2
# check dams upstream: what reaches the MWS below?
python scripts/96_query.py gw-var/E5scr usecase=U6 mws=18_16580 check_dams=10 works_at=18_44157
```

**Reading the downstream table.** For the MWS below, it gives the change in the stream flow coming in (m³) in each
season, in the seepage from the stream to the ground, and in the May water level. Works upstream typically take
water from the stream in the monsoon and return part of it in the dry season (drainage of the extra recharge).
Seepage changes only where the stream loses water to the ground: in the model, where the water table is below the
drainage threshold, so mostly in the dry season.

### U3.1: Which MWS suffer most in a run of droughts? (map)

`python scripts/97_maps.py <run> layer=drought`. Two replays of the whole basin: two kharifs like the driest
(2023) against two like a normal one (2024), the rest of the year and pumping as 2024. Output per MWS: extra May depth
after the second drought year, shallow and deep store, in classes; MWS that come out shallower are their own class
(uncertain, not drought-proof). Methodology §13.9.

### U5.1: How many more borewells can each MWS take? (map)

`python scripts/97_maps.py <run> layer=headroom [depth_limit=1] [limit=0.1]`. Method A of U5 for every MWS at once,
in batches of MWS that neither touch nor share a neighbour or drainage link. Headroom = the most new bores (25 m³/day,
60 rabi + 60 summer days) before a lasting extra decline above 0.1 m/yr or a May level more than 1 m deeper (the
precautionary limit). Each MWS is tested alone, so headrooms do not add up. Methodology §13.10.

### Storage room: where can works add water? (map)

`python scripts/97_maps.py <run> layer=room`. Room left in the weathered zone after the monsoon (bottom = MI dug-well
75th percentile, at most 25 m) and the share of years it is full: full most years → demand side; room → supply side.
Methodology §13.11.

### Nowcast: what does this year look like?

`python scripts/96_query.py <run> usecase=NOW mws=<uid> start=now years=2025 NOWCAST=2025`. Methodology §13.12.

### Figures

`python scripts/fig_query.py <query name>` draws the community figure of any query from what it wrote.

## 4. Planned (not yet in the script)

- U1 and U2 for past years read from the calibrated run, with uncertainty ranges; depth ranges to be saved by the
  run.
- A `years=` sequence for U2, U4, U5 and U6, so that any change can be tried under a chosen run of years (e.g. a
  textile unit through two droughts like 2023).
- A nowcast mode: step the calibrated run forward with a new year's inputs, without refitting (U1 and U2 for the
  current year).
- Community figures from a query, as in §13 (`fig_usecases.py` draws them from the scenario script today).
- Later: reading a Commons Connect plan (the planned structures and their volumes per MWS) as U6's input.


**Maps (`97_maps.py`).** `layer=drought` (U3.1): two replays of the whole basin, two kharifs like 2023 against two
like 2024, the rest of the year and pumping as 2024; extra May depth per MWS in classes. `layer=room`: room left in
the weathered zone after the monsoon (`SHALLOW_BOTTOM=1`) and how often it is full, which says where works can add
storage (supply side) and where the answer is demand side. Outputs in the run folder (`data/processed/map_*.csv`,
`figures/map_*.png`). `layer=headroom` (U5.1): new bores of 25 m3/day added in batches of MWS that do not touch, the most bores before a
lasting extra decline above 0.1 m/yr or a May level more than 1 m deeper (`depth_limit=`; a precautionary limit,
agreed 25 Dec: a fall people would notice, not the depth at which bores fail, which in hard rock is set by the
unknown depth of the yielding fractures; shown beside the share of wells that would go dry, methodology §13.6); each MWS is tested
alone, so headrooms do not add up. On E7t: drought median extra fall 0.62 m shallow, 0.58 m deep; 360 MWS (8%)
shallower after the drought (shown as their own class: uncertain, not drought-proof); 83% of hard-rock MWS full
after the monsoon in most years ("full" = up to $d_0$, not the surface); headroom median 20 bores (2.3 per 100 ha).

**Figures (`fig_query.py`).** Every query writes `query_<name>.csv` and `query_<name>.json` (use-case, MWS, run,
limits); `python scripts/fig_query.py <name>` draws the community figure from those two alone: U1 November/May depths
(line = middle of the 40 parameter sets, shaded = their range, open dots where the model is unsure), U2 monsoon gain
with the wheat area it could irrigate, U3 how much lower the May level is than with normal monsoons (the difference,
since both sequences can rise together), U4/U6 the extra May depth by year, U5 extra depth and lasting decline against
new borewells with the limits and the answer.
