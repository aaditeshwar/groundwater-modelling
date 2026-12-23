# Groundwater modelling for micro-watersheds in India

Season-by-season groundwater use, shallow and deep storage, and aquifer capacity for each micro-watershed (MWS) in
India, from CoRE Stack layers, CGWB assessments, well networks, the 6th Minor Irrigation Census and crop statistics;
and a socio-hydrological model on top of it: a water balance that is closed per MWS and fitted jointly to the wells.
Developed on 40 pilot tehsils (47 in batch 4); since December 2026 set up per river sub-basin, with river
baseflow at CWC gauges as a second calibration target (Krishna first; methodology §12 and Appendix A).

**Start with:**
- [`docs/BALANCE_METHODOLOGY.md`](docs/BALANCE_METHODOLOGY.md) (typeset: [`BALANCE_METHODOLOGY.pdf`](docs/BALANCE_METHODOLOGY.pdf)) —
  the method: stores and flows, equations, estimation, validation and every result, run by run.
- [`docs/BALANCE_PROCESS_FLOW.md`](docs/BALANCE_PROCESS_FLOW.md) — how to run it, the switches, and the open items.
- [`RUNNING.md`](RUNNING.md) — setting up a machine: `.env`, data to copy, which steps need the NFS mount or an API key.

Background and earlier stages: `docs/PROCESS_FLOW.md` (use-cases, datasets, history), `docs/STRATEGY_REVIEW.md`,
`docs/WATER_BALANCE.md` (term tables and audits), `docs/DATA_DICTIONARY.md`, `docs/DOWNLOADS.md`, `docs/PILOTS.md`,
`docs/QA_report.md`, `docs/core_stack_issues.md`, `docs/seft_census_comparison.md`, `docs/NOVELTY.md`.

## Layout

```
config/            pilot tehsils, calibration rules, parameters
scripts/           numbered in run order; settings.py reads .env
  run_batch4.sh    adds tehsils and rebuilds the MWS adjacency (needs the NFS mount and a CoRE key)
  run_variant.sh   runs one model variant (joint fit + leave-one-tehsil-out) in its own folder
  run_bg.sh        starts a repo script in the background on the NFS machine (used through the chat's bridge)
  79-88            basin scale: inventory, layer checks, MWS drainage graph, gauges and dams, baseflow, GRRR
docs/              methodology, process flow, results; figures/
data/              not in git (about 14.5 GB; see RUNNING.md)
  raw/               original files: cgwb/, mi6/, wells/, des/, core_stack/, external/, streamflow/, jaldoot/
  interim/           per-MWS and per-well tables built from raw
  processed/         model inputs and outputs
```

Every script takes the repository root as an optional first argument and documents its inputs, outputs and usage
in its header.
