# Stage 1 on all gauges, with rock shares: design note

*2 January 2027. A design to agree before anything is run. Nothing here changes a main fit.*

## Why

The drainage prior (methodology §5.3) is a regression from a catchment's climate, size and regulation to its
seasonal baseflow, trained on the screened gauges of the Krishna basin only (15 gauges, 141 gauge-seasons, error
1.00 in log units leaving a gauge out). It is then applied in eight other sub-basins. Three things say this is the
weakest link of the fits outside the Krishna:

1. *It extrapolates in rock.* The Krishna gauges are on basalt and granite-gneiss. The Gomti and the middle Ganga
   are alluvium, and there the model drains two to three times the river flow that published studies report at
   Maighat. No training gauge has an alluvial catchment, so the prior cannot know that a flat, thick aquifer gives
   its water up more slowly.
2. *It extrapolates in rain.* The Ghats nodes of the Tungabhadra needed an in-range rule (§6.2) because no Krishna
   gauge is as wet.
3. *Its error is measured inside one basin.* Leaving a gauge out within the Krishna says how well the regression
   interpolates among neighbours, not how well it carries to another river. The honest number for a prior used in
   the Mahanadi is the error when the whole Mahanadi is left out.

## What changes

| | Now | Proposed |
|---|---|---|
| Training gauges | Krishna (basin 04), screened | every basin with a gauge pack: Krishna, Godavari (03), Mahanadi (08), Cauvery (05), Tapi (13), plus CAMELS-IND catchments that pass the same screens |
| Features | water balance of the season and the two before, rain, log area, dam share, drainage density, season | the same, plus the catchment's area shares by rock class (the region classes the joint fit already uses: basalt, granite-gneiss, sedimentary, alluvium, other), plus mean slope |
| Score | leave one gauge out | leave one **basin** out (the number quoted), and leave one gauge out (for comparison with today) |
| Spread given to the joint fit | one value per season | the leave-one-basin-out error of the basins most like the target in rock |
| Where it may be applied | anywhere, within the feature range | only where the target's rock shares and rain lie within the training range; outside it, no prior is written and the page says so |

The screens stay as they are: at most 31% of the catchment above dams, at least 90% of days measured in the season,
closed-station zeros treated as missing. Increments between gauges (`--increments`) stay available.

## Steps, in order

1. **Count before building.** For each basin: gauges and gauge-seasons that pass the screens, and their spread in
   rock share, rain and area. If no alluvial catchment passes, say so here and stop the alluvium part: rock shares
   then cannot fix point 1, and the Ganga tabs need measured flow instead (the CWC data for the Ganga are not
   published; GRRR reanalysis was ruled out as a target because it is itself a model).
2. **Catchment rock shares and slope** from the MWS regions table and the SRTM terrain raster, through the
   connectivity graph. The drainage lines' `mws_uid` tags are incomplete, so membership comes from the graph, not
   the tags.
3. **`98_stage1.py`: two default-off switches**, `--basins 04,03,08,…` and `--rock`, and a `--lobo` score. With
   neither switch the output must equal today's file byte for byte (the test).
4. **Read the scores.** Adopt only if leave-one-basin-out error is no worse than today's leave-one-gauge-out error
   in the Krishna *and* better than a Krishna-only model scored on the other basins. Otherwise record it as tried
   and not adopted.
5. **One trial refit**, in a clone, of the sub-basin where the prior matters most (upper Mahanadi: it has its own
   gauges to check against), as a new run name. The main fit and the page do not change until the result is
   reported.

## What could go wrong

- *Rock shares stand in for something else.* Basalt catchments are also the drier ones in this sample. The
  leave-one-basin-out score is the guard: a feature that only memorises a basin does not help on the basin left out.
- *Few independent basins.* Five basins give five folds. The error of the error is large; quote the range across
  folds, not one number.
- *Regulation differs by basin.* The Mahanadi and Godavari have fewer large dams above their gauges than the
  Krishna. The dam-share feature is kept, and increments are scored separately.
- *Stage 1 of the Krishna fits changes.* It must not, unless adopted on purpose: the Krishna-only file stays the
  default input of the Krishna, Bhima and Tungabhadra fits until a refit is approved.

## Decisions (user, 2 January 2027, 18:46)

- **All nine sub-basins are refitted if the new prior is adopted, the Krishna ones included,** for consistency: one
  prior, built one way, behind every tab. The last "what could go wrong" point therefore applies only until
  adoption: the Krishna-only file stays the default until the scores of step 4 are reported.
- **CAMELS-IND catchments outside the five basins may train the prior where needed** (above all alluvial ones). The
  MWS connectivity graph exists for all of India, so their catchments and inputs are built the same way as
  elsewhere; what has to be fetched for them is CoRE's fortnightly hydrology for the MWS of each catchment.

## Step 1, first count (2 January 2027, read-only)

Project gauge tables (`basin_<code>_gauges_mws.csv`, yearly baseflow from script 87):

| Basin | Gauges | At most 31% above dams | Water years of flow |
|---|---|---|---|
| Godavari (03) | 30 | 3 | 2019–2024 |
| Krishna (04) | 59 | 11 | 2014–2024 |
| Cauvery (05) | 18 | 6 | 2019–2024 |
| Mahanadi (08) | 22 | 6 | 2019–2024 |
| Tapi (13) | 7 | 3 | 2019–2024 |
| Ganga (2A) | 567 | 397 | no flow (not published) |

So 29 gauges pass the dam screen across five basins, against 11 in the Krishna alone, before the screens on days
measured and closed stations. The Ganga has stations on the graph and no flow at any of them.

CAMELS-IND (242 catchments with sufficient streamflow; daily flow 1980 to 2020): 16 have unconsolidated sediment as
their main geology class. **None is in the Ganga basin.** They lie in the Godavari, Subernarekha,
Brahmani-Baitarani, Mahi, Sabarmati, Narmada, Tapi and the coastal rivers. Their observations stop by March 2019
in all but a few days: nine have 85% or more of water year 2017, none reaches 77% of 2018. The model's inputs start
in 2017, so **these catchments give at most one usable year each**. Their geology fractions are coarse (halves and
quarters), and two of them (Ayilam, Yennehole) have a porosity of 0.01, which is not loose sediment: the class has
to be checked against the aquifer layer before any is called alluvial.

What this means for the design:

- The all-basin prior with rock shares is worth building for hard rock: the gauge count nearly triples and four
  basins can be left out in turn.
- For alluvium, point 1 of "Why" stays unsolved by gauges. At best a handful of small sediment catchments outside
  the Ganga plain, one year each, and only if the aquifer layer confirms them. That cannot carry a prior for the
  Gomti or the middle Ganga. Their drainage needs another line of evidence (published dry-season flows such as the
  Gomti at Maighat used as a direct check, or the river-stage stations through the dry season).

## Result (2 January 2027): tried, not adopted

Steps 1 to 4 were run without rock shares (`98_stage1.py --train-table --links`, `98b_stage1_pool.py`).

- The flows outside the Krishna are GUARDIAN values (rating curve on telemetered level). Many are wrong: all three
  Tapi gauges (flow several times the rain), Saradaput (catchment five times too small and a flow that never falls
  below 167 m3/s), and 8 of 22 gauges that can be compared with CAMELS-IND are off by more than a factor of two.
- On the 13 GUARDIAN gauges that agree with CAMELS-IND in flow and area, the Krishna-only prior has an error of 0.78
  (log units), against 1.05 inside the Krishna. The pooled prior, each basin left out, is no better (see methodology
  §5.3). The adoption test of step 4 fails on its second half: pooling does not beat the Krishna-only model.
- Rock shares were not added: with 31 usable gauges in four basins the feature cannot be told from the basin, and
  the store has no rock or slope column (only soil and regolith thickness).

So no refit follows. What stays open: the alluvium (no gauge evidence at all), and a cleaner flow record for the
other basins (India-WRIS manual observations, as used for the Krishna, if they can be had for 2017 to 2024).
