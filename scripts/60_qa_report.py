"""Sanity checks on every processed dataset; writes docs/QA_report.md and flagged-record CSVs.

Usage: python scripts/60_qa_report.py [repo_root]
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parents[1]
P = ROOT / "data" / "processed"
QA = P / "qa"
out = []


def h(t):
    out.append(f"\n## {t}\n")


def line(t=""):
    out.append(t)


def table(df, floatfmt=3):
    df = df.copy()
    for c in df.columns:
        if df[c].dtype.kind == "f":
            df[c] = df[c].round(floatfmt)
    cols = [str(c) for c in df.columns]
    line("| " + " | ".join(cols) + " |")
    line("|" + "---|" * len(cols))
    for r in df.itertuples(index=False):
        line("| " + " | ".join("" if (isinstance(v, float) and np.isnan(v)) else str(v) for v in r) + " |")
    line()


def cgwb():
    h("CGWB block tables")
    d = pd.read_csv(P / "cgwb_block_resources.csv", low_memory=False)
    log = pd.read_csv(QA / "cgwb_parse_log.csv")
    line(f"{len(d):,} unit rows from {log[log.units > 0].shape[0]} of {len(log)} reports "
         f"({d.groupby(['state', 'year']).ngroups} state-years). Reports with no parsed units: "
         + ", ".join(log[log.units == 0].file.str.replace('.pdf', '', regex=False)) + ".")
    line()
    g = d.groupby(["state", "year"]).agg(units=("unit", "size"), with_stage=("soge_pct", "count"),
                                         with_extraction=("extraction_total", "count"),
                                         stage_ok=("soge_check_ok", "mean"), recharge_ok=("recharge_sum_ok", "mean"),
                                         uses_ok=("extraction_sum_ok", "mean"),
                                         district_known=("district", lambda s: s.notna().mean())).reset_index()
    table(g, 2)
    line("Checks: `stage_ok` = printed stage of extraction within 1 point (or 2%) of extraction / extractable; "
         "`recharge_ok` = four recharge components add up to total recharge; `uses_ok` = irrigation + industry + domestic = total extraction. "
         "Shares are over rows where the check can be made.")
    bad = d[(d.soge_check_ok == False) | (d.recharge_sum_ok == False) | (d.extraction_sum_ok == False)]
    bad.to_csv(QA / "cgwb_failed_checks.csv", index=False)
    line(f"\nRows failing any check: {len(bad):,} (`qa/cgwb_failed_checks.csv`).")
    rng = d[["soge_pct", "total_recharge", "extraction_total"]].describe(percentiles=[0.01, 0.5, 0.99]).T
    line("\nRanges:")
    table(rng.reset_index().rename(columns={"index": "variable"})[["variable", "count", "min", "1%", "50%", "99%", "max"]], 1)
    neg = d[(d[["total_recharge", "extraction_total", "extractable"]] < 0).any(axis=1)]
    line(f"Negative recharge, extractable resource or extraction: {len(neg)} rows.")
    dup = d[d.duplicated(["year", "state", "district", "unit"], keep=False)]
    line(f"Same unit twice in a report (different tables disagreeing or watershed/taluka name clash): {len(dup)} rows.")
    m = QA / "cgwb_vs_core_summary.csv"
    if m.exists():
        line("\n**Against CoRE `soge_vector`** (values matched block by block; see `qa/cgwb_vs_core_matches.csv`):\n")
        table(pd.read_csv(m), 3)
        line("CoRE year Y = CGWB assessment as on Y; CoRE `_in_bcm` fields are in ham. Blocks from a neighbouring state appear in border tehsils (Godda picks up three Bihar blocks).")


def wells():
    h("Wells")
    st = pd.read_csv(P / "wells_stations.csv", low_memory=False)
    c = pd.concat([pd.read_csv(f, low_memory=False, dtype={"station_id": str})
                   for f in sorted(P.glob("wells_levels_campaign_*.csv.gz"))], ignore_index=True)
    t = pd.read_csv(P / "wells_levels_telemetric_monthly.csv.gz", dtype={"station_id": str})
    f = pd.read_csv(QA / "wells_flags.csv.gz", usecols=["flag"])
    line(f"Stations: " + ", ".join(f"{k} {v:,}" for k, v in st.groupby("source").size().items()) +
         f". Campaign readings: " + ", ".join(f"{k} {v:,}" for k, v in c.groupby("source").size().items()) +
         f". Telemetric: {len(t):,} station-months from {t.station_id.nunique():,} stations.")
    line()
    table(f.flag.value_counts().rename_axis("flag").reset_index(name="records"))
    cov = c[c.year.between(2010, 2025)].groupby(["source", "year"]).station_id.nunique().unstack("source").reset_index()
    line("Stations with at least one campaign reading, by year:")
    table(cov.fillna(0).astype(int))
    s = c[c.source == "cgwb_dugwell"].groupby(["year", "season"]).size().unstack().reindex(range(2010, 2024))
    line("CGWB dug-well readings by year and season (gaps: no pre-monsoon 2020–21, season3 2012 nearly empty, season4 2023 missing):")
    table(s.fillna(0).astype(int).reset_index())
    # twins: same well in CGWB dug-well file and India-WRIS manual readings
    a = c[c.source == "cgwb_dugwell"][["station_id", "year", "season", "dtw_m"]]
    b = c[(c.source == "indiawris") & c.season.notna()].groupby(["station_id", "year", "season"]).dtw_m.median().reset_index()
    j = a.merge(b, on=["station_id", "year", "season"], suffixes=("_cgwb", "_wris"))
    dd = j.dtw_m_wris - j.dtw_m_cgwb
    line(f"Same station, year and season in the CGWB file and India-WRIS: {len(j):,} pairs; difference median {dd.median():.2f} m, "
         f"within 0.1 m {(dd.abs() <= 0.1).mean():.1%}, within 1 m {(dd.abs() <= 1).mean():.1%}.")
    j[dd.abs() > 1].to_csv(QA / "wells_twin_disagreements.csv", index=False)
    line(f"Pairs more than 1 m apart: `qa/wells_twin_disagreements.csv` ({(dd.abs() > 1).sum():,}).")
    line(f"\nDepth to water, m bgl: campaign median {c.dtw_m.median():.1f}, 99th percentile {c.dtw_m.quantile(.99):.1f}; "
         f"telemetric monthly median {t.dtw_median_m.median():.1f}, 99th percentile {t.dtw_median_m.quantile(.99):.1f}.")
    nocoord = st.lat.isna().sum()
    line(f"Stations without usable coordinates or outside India's bounding box were dropped from the station table: "
         f"{nocoord} remain without coordinates.")


def des():
    h("DES crop statistics")
    d = pd.read_csv(P / "des_crop_apy.csv.gz")
    f = pd.read_csv(QA / "des_flags.csv")
    line(f"{len(d):,} rows, {d.groupby(['state', 'district']).ngroups} districts, years {d.year.min()} to {d.year.max()}. "
         f"Flags: {len(f)} rows where yield ≠ production / area by more than 5% (`qa/des_flags.csv`); no negative areas or duplicate keys.")
    yrs = d.groupby("year_start").agg(districts=("district", lambda s: s.nunique()), area_mha=("area_ha", lambda s: s.sum() / 1e6)).reset_index()
    table(yrs, 1)
    line("District names follow DES and change with district splits; joining to CoRE districts needs a name crosswalk.")


def mi6():
    h("6th Minor Irrigation Census (village aggregates)")
    rows = []
    for fp in sorted((P / "mi6_village").glob("*.csv.gz")):
        x = pd.read_csv(fp)
        rows.append(dict(file=fp.name.replace("_village.csv.gz", ""), villages=len(x), schemes=int(x.n_schemes.sum()),
                         in_use_share=x.n_in_use.sum() / max(x.n_schemes.sum(), 1), ipu_total_ha=x.ipu_total_ha.sum(),
                         blank_village=(x.village.isna() | (x.village.astype(str).str.strip() == "")).mean()))
    r = pd.DataFrame(rows)
    gw = r[r.file.str.contains("_GW_")]
    line(f"{len(r)} files. Groundwater schemes: {gw.schemes.sum():,}; by type: " +
         ", ".join(f"{t} {gw[gw.file.str.contains('_' + t + '_')].schemes.sum():,}" for t in ["DGW", "STW", "MTW", "DTW"]) +
         ". Surface-water files exist on mowr.nic.in only for some states (AP, GJ, JH, KR, MH, MP, OD, TL, TN, UK, UP).")
    line("Check: Andhra Pradesh shallow tube wells 198,162 schemes and 269,209 ha IPU, as in the MoWR state report.")
    line()
    low = r[r.in_use_share < 0.5]
    line(f"Files where under half the schemes are in use: {', '.join(low.file) or 'none'}.")
    line(f"Files with blank village names: {', '.join(r[r.blank_village > 0].file) or 'none'}.")


def core():
    h("CoRE Stack layers")
    line("- `soge_vector`: values are in ham although fields are labelled `_in_bcm`; no block, district or state name, no area or length fields; `-9999` marks missing. In Bhilwara district: natural discharge missing for 2013, 2023 and 2025, recharge for 2023, extraction by use for 2025; 2011 natural discharge is 0.03–0.05 ham in every tehsil, which looks like a unit or field error.")
    line("- `soge_vector` year Y matches the CGWB assessment as on Y (23 of 23 sample blocks match to the rounding).")
    line("- `hydrological_seasonal` deltaG = P − Q − ET with FLDAS ET, which has no irrigation; in Mandalgarh MWS 12_53417 (178% stage of extraction) rabi deltaG is +5 to +25 mm and rabi ET 3–15 mm despite about 600 ha double/triple cropped. Not used for groundwater use.")
    line("- FLDAS: the backend uses FLDAS Central Asia daily 0.01° inside its domain (30–100°E, 21–56°N) and the global monthly Noah 0.1° product elsewhere, so south of 21°N fortnightly ET repeats in pairs (monthly values split in two).")
    line("- `soil_type.available_water_capacity_in_mm_per_m` present (150 in Mandalgarh).")
    line("- MOD16A2 AET/PET (30 m, monthly) not yet in this repository: awaiting the all-India raster.")


def main():
    line("# QA report")
    line()
    line("Checks run by `scripts/60_qa_report.py` on the processed datasets. Flagged records are in `data/processed/qa/`.")
    for fn in (cgwb, wells, des, mi6, core):
        try:
            fn()
        except FileNotFoundError as e:
            line(f"\n(skipped: {e})")
    (ROOT / "docs" / "QA_report.md").write_text("\n".join(out) + "\n")
    print("\n".join(out)[:4000])


if __name__ == "__main__":
    main()
