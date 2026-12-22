# What is new in the gw-deep approach

> **Where this fits.** A short positioning note: how the per-MWS groundwater outputs (PROCESS_FLOW §8) differ from basin-scale process models (SWAT, MODFLOW, coupled hydrological–groundwater models) and from observation-based depletion maps of the Ganga and Indo-Gangetic basins. "MI Census 2017-18" is the 6th Minor Irrigation Census; see [PROCESS_FLOW.md](PROCESS_FLOW.md).

## The comparison points

Groundwater dynamics in the Ganga and Indo-Gangetic basins have been mapped in four ways.

- **Satellite gravity (GRACE).** GRACE showed large storage losses in northern India and attributed them mainly to irrigation pumping ([Rodell 2009](https://doi.org/10.1038/nature08238) (not read in full); [Panda 2016](https://doi.org/10.1002/2015WR017797) (not read in full)). Its footprint is a few hundred kilometres, so it cannot say which villages or blocks are losing water. Separating rainfall and pumping effects needs a further model ([Asoka 2017](https://doi.org/10.1038/ngeo2869) (not read in full)).
- **Observation-well syntheses.** [MacDonald 2016](https://doi.org/10.1038/ngeo2791) mapped water-table change across the basin from about 3,650 multi-year well records and national maps for 2000–2012, binned into rise and fall classes. Storage change follows from specific yield taken from hydrogeological typologies, and specific-yield uncertainty dominates the error. Water-level change is not split into pumping and recharge.
- **Basin-scale process models.**
  - SWAT for the whole Ganga basin, or sub-basins such as the Ramganga, gives sub-basin water balances and recharge scenarios ([Muthuwatta 2017](https://doi.org/10.5194/hess-21-2545-2017) (not read in full)).
  - A transient MODFLOW model of the Ganga basin was built for the national basin plan ([Maheswaran 2016](https://doi.org/10.1016/j.jhydrol.2016.07.029) (not read in full)).
  - Regional MODFLOW 6 models resolve 1 km cells: one example is a single-layer, 16,500 km² model of the Upper Ganges–Yamuna interfluve, accepted against 94 observation wells with a mean absolute error up to 7.5 m ([van Broekhoven 2026](https://doi.org/10.5194/hess-30-6315-2026)). Its irrigation demand comes from global land cover, Census 2011 shares and national trends.
- **Coupled large-scale models.**
  - CWatM coupled to MODFLOW at 250 m is the closest in resolution ([Guillaumot 2022](https://doi.org/10.5194/gmd-15-7099-2022)). It simulates pumping from the gap between potential ET and soil moisture, not from records, and its authors call the pumping uncertain in amount, season and location.
  - Others drive groundwater irrigation from model demand and check against GRACE ([Xie 2020](https://doi.org/10.1016/j.ejrh.2020.100681) (not read in full); [Joseph 2022](https://doi.org/10.1088/1748-9326/ac8f5d) (not read in full)).

## Where gw-deep differs

1. **Unit and coverage.** The unit is the CoRE micro-watershed (about 1,000–1,500 ha), in a uniform national set of about 260,000 MWS. Each MWS is linked to the villages that use it and to an upstream/downstream graph. The process models above are built one basin or one region at a time, on grids that do not match planning units.
2. **Pumping from records and satellite ET, not from simulated demand.** Withdrawal is constrained three ways at once:
   - irrigation consumption from 30 m satellite AET minus a local rain-fed reference, by land-use class and season;
   - the MI Census 2017-18 inventory of every well and surface scheme (type, depth, pump hours, horsepower, irrigated area) carried to MWS through a village match;
   - CGWB block extraction totals.
   In the models above, abstraction is the term most often simulated or taken from coarse statistics, and the one their authors flag as least certain.
3. **Shallow and deep stores, split by well type.** Two stores per MWS (dug wells vs tube/bore wells), with leakage between them, drawn by the census depth classes. Basin models are mostly one layer, and the well syntheses do not separate depths.
4. **Aquifer parameters calibrated per MWS, nationally, and tested by holdout.** Specific yield, transmissivity, leakage and discharge coefficients are fitted to about 80,000 observation wells (CGWB, ABY, India-WRIS) and regionalised on MWS covariates. Skill is reported under spatial holdout (whole tehsils or zones withheld) and temporal holdout (later years and dry years withheld), against climatology, kriging and CoRE's vertical-only well-depth layer. Basin models are usually tuned on a few dozen to a few hundred wells, with no holdout reported.
5. **Use-case outputs, not only depletion.** Per MWS and season: rabi carrying capacity as a function of kharif rain, availability after one and two dry years, aquifer capacity above the deepest working wells, and village statements. The other approaches report storage trends, recharge or scenario runs at basin scale.
6. **Light and updatable.** A seasonal two-store balance with runoff routing and Darcy-type exchange between neighbours runs from CoRE layers that are refreshed every year. No 3D groundwater-flow solution is needed, so all of India can be rerun as new seasons arrive.

## What it gives up

Lateral groundwater flow and river–aquifer exchange are coarser than in MODFLOW. Confined aquifers below the deepest wells are not represented. Canal seepage rests on CGWB norms. In deep alluvium (the Ganga plain) these terms matter more than in hard rock. There, a basin MODFLOW model remains the better tool for river–aquifer questions, and could take gw-deep's MWS withdrawal and recharge as inputs.
