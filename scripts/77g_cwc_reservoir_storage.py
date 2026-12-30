"""Live storage of the upper-Krishna reservoirs from the CWC weekly bulletins fetched by 77f, and its April-May to
April-May change, the part of the GRACE target that is not groundwater (methodology 12.9, issue 1).

    python scripts/77g_cwc_reservoir_storage.py [repo_root] [--area-km2 54533]
Input : data/raw/reservoirs/cwc_bulletins/pdf/<date>.pdf
Output: data/raw/reservoirs/cwc_bulletins/storage.csv        date, reservoir, frl_m, level_m, capacity_bcm, storage_bcm
        data/processed/reservoir_KRU_yearly.csv              water year, April-May mean storage, change, change in mm
Each bulletin's first table gives, per reservoir: full level, current level, live capacity at full level, current
live storage (BCM), date. Only reservoirs present in every year are summed, so that a reservoir joining the bulletin
(Kanher and Urmodi, October 2019) does not look like a rise in storage. Water year y: April-May of y to April-May of
y + 1, as in the GRACE target (99_grace_subbasin.py).
"""
import argparse
import functools
import re
from pathlib import Path

import numpy as np
import pandas as pd

print = functools.partial(print, flush=True)
NAMES = {"KOYANA": "Koyna", "KOYNA": "Koyna", "ALMATTI": "Almatti", "NARAYANPUR": "Narayanpur",
         "GHATAPRABHA": "Ghataprabha", "MALAPRABHA": "Malaprabha", "DHOM": "Dhom", "DUDHGANGA": "Dudhganga",
         "KANHER": "Kanher", "URMODI": "Urmodi"}
# April 2022: the four April bulletins are listed on CWC's page but their files are gone (404). The April 2023
# bulletins print "storage on the same day last year" for every reservoir; summed over the seven reservoirs used here
# these are (read from the 6, 13 and 20 April 2023 bulletins and checked on the NFS machine, 26 Dec 2026):
APRIL_2022_TOTAL_BCM = [4.051, 3.606, 3.436]
NUM = r"(\d{2,4}\.\d{1,3})"
ROW = re.compile(r"(" + "|".join(NAMES) + r")[^\d\n]{0,25}?" + NUM + r"\s*" + NUM + r"\s*(\d\.\d{3})\s*(\d\.\d{3})\s*"
                 r"(\d{2}[.\-/]\d{2}[.\-/]\d{4})", re.I)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("root", nargs="?", default=str(Path(__file__).resolve().parents[1]))
    ap.add_argument("--area-km2", type=float, default=54533.0)
    ap.add_argument("--sub", default="KRU", help="sub-basin code in the output names (2026-12-29: other sub-basins)")
    ap.add_argument("--reservoirs", default="", help="for another sub-basin: NAME=Label,NAME=Label as printed in the "
                    "bulletins (upper case), in place of the upper-Krishna list")
    ap.add_argument("--bulletins", default="", help="folder with pdf/ (default <root>/data/raw/reservoirs/cwc_bulletins)")
    a = ap.parse_args()
    root = Path(a.root)
    B = Path(a.bulletins) if a.bulletins else root / "data/raw/reservoirs/cwc_bulletins"
    names, row = NAMES, ROW
    if a.reservoirs:
        # a name of several words is written with ++ between them (UPPER++TAPI=Upper_Tapi): the job runner takes no spaces
        names = {k.replace("++", " ").upper(): v for k, v in (x.split("=", 1) for x in a.reservoirs.split(","))}
        row = re.compile(r"(" + "|".join(re.escape(k).replace(r"\ ", r"\s+") for k in names) + r")[^\d\n]{0,25}?" + NUM + r"\s*" + NUM +
                         r"\s*(\d\.\d{3})\s*(\d\.\d{3})\s*(\d{2}[.\-/]\d{2}[.\-/]\d{4})", re.I)
    import pdfplumber
    import logging
    logging.getLogger("pdfminer").setLevel(logging.ERROR)
    rows = []
    for pdf in sorted((B / "pdf").glob("[0-9]*.pdf")):  # dated bulletins only
        with pdfplumber.open(pdf) as doc:
            txt = "\n".join((pg.extract_text() or "") for pg in doc.pages)
        seen = set()
        for m in row.finditer(txt):
            nm = names[re.sub(r"\s+", " ", m.group(1)).upper()]
            if nm in seen:
                continue  # the first table only
            frl, lev, cap, sto = (float(m.group(k)) for k in (2, 3, 4, 5))
            if not (lev <= frl + 1 and sto <= cap * 1.05 and 100 < frl < 900):
                continue
            seen.add(nm)
            rows.append(dict(date=pd.Timestamp(pdf.stem), reservoir=nm, frl_m=frl, level_m=lev, capacity_bcm=cap,
                             storage_bcm=sto))
    d = pd.DataFrame(rows)
    d.to_csv((B / "storage.csv") if a.sub == "KRU" else root / f"data/interim/reservoir_storage_{a.sub}.csv", index=False)
    print(f"{len(d)} rows from {d.date.nunique()} bulletins; reservoirs: " +
          ", ".join(f"{k} {v}" for k, v in d.reservoir.value_counts().items()))
    print("capacity (BCM):", d.groupby("reservoir").capacity_bcm.median().round(3).to_dict())
    am = d[d.date.dt.month.isin([4, 5])].copy()
    am["year"] = am.date.dt.year
    P = am.pivot_table(index="year", columns="reservoir", values="storage_bcm", aggfunc="mean")
    N = am.groupby("year").date.nunique()
    print("\nApril-May mean live storage (BCM) and the number of bulletins:")
    print(P.round(3).assign(bulletins=N).to_string())
    full = [c for c in P if P[c].notna().all()]
    print("\nsummed (in every year):", ", ".join(full), "| left out:", ", ".join(c for c in P if c not in full))
    # a year's value = mean of the April mean and the May mean, so that a year with few bulletins in one month
    # (2022: May only; 2025: one bulletin in May) is not pulled towards the other month
    am["month"] = am.date.dt.month
    bymon = am[am.reservoir.isin(full)].pivot_table(index=["year", "month", "date"], columns="reservoir",
                                                    values="storage_bcm").dropna().sum(axis=1)
    mon = bymon.groupby(level=["year", "month"]).mean().unstack("month")
    if a.sub == "KRU" and 2022 in mon.index and np.isnan(mon.loc[2022, 4]):
        mon.loc[2022, 4] = float(np.mean(APRIL_2022_TOTAL_BCM))
    # another sub-basin: April 2022 has no bulletins, so 2022 rests on May alone (printed below)
    print(f"\nsum of the {len(full)} reservoirs, by month (BCM):")
    print(mon.round(3).to_string())
    tot = mon.mean(axis=1)
    oc = d[d.date.dt.month == 10].copy()
    oc["year"] = oc.date.dt.year
    octot = oc.pivot_table(index="year", columns="reservoir", values="storage_bcm", aggfunc="mean")[full].sum(axis=1,
                                                                                                             min_count=len(full))
    mm = lambda bcm: bcm * 1e9 / (a.area_km2 * 1e6) * 1000  # noqa: E731
    Y = pd.DataFrame({"water_year": tot.index[:-1], "apr_may_start_bcm": tot.values[:-1],
                      "apr_may_end_bcm": tot.values[1:]})
    Y["change_bcm"] = Y.apr_may_end_bcm - Y.apr_may_start_bcm
    if a.sub != "KRU":
        # another sub-basin (2026-12-29): reservoirs join the bulletin in different years (upper Bhima: 3 from 2015,
        # 4 more from 2020, 5 more from 2022-23), so "present in every year" would leave most of the capacity out.
        # Each water year's change is summed over the reservoirs that have an April-May value at both of its ends.
        R = am.pivot_table(index=["year", "month"], columns="reservoir", values="storage_bcm", aggfunc="mean") \
            .groupby(level="year").mean()
        ch = R.shift(-1) - R
        Y = pd.DataFrame({"water_year": R.index[:-1], "apr_may_start_bcm": R.where(ch.notna()).sum(axis=1).values[:-1],
                          "apr_may_end_bcm": R.shift(-1).where(ch.notna()).sum(axis=1).values[:-1],
                          "change_bcm": ch.sum(axis=1, min_count=1).values[:-1],
                          "reservoirs": ch.notna().sum(axis=1).values[:-1]})
        octot = oc.pivot_table(index="year", columns="reservoir", values="storage_bcm", aggfunc="mean").sum(axis=1)
    Y["change_mm"] = mm(Y.change_bcm)
    Y["october_bcm"] = Y.water_year.map(octot)
    Y["within_year_mm"] = mm(Y.october_bcm - Y.apr_may_start_bcm)
    Y.round(3).to_csv(root / f"data/processed/reservoir_{a.sub}_yearly.csv", index=False)
    print("\nwater year = April-May of that year to April-May of the next:")
    print(Y.round(3).to_string(index=False))
    print(f"\nchange_mm: mean {Y.change_mm.mean():+.1f}, sd {Y.change_mm.std():.1f}, largest {Y.change_mm.abs().max():.1f}; "
          f"filling within a year: median {Y.within_year_mm.median():.0f} mm")
    g = root / f"data/interim/grace_{a.sub}_yearly.csv"
    if g.exists():
        G = pd.read_csv(g)
        G["reservoir_mm"] = G.year.map(Y.set_index("water_year").change_mm)
        G["dtws_all_mm"] = G.dtws_mm
        G["dtws_mm"] = (G.dtws_all_mm - G.reservoir_mm.fillna(0)).round(1)  # years without bulletins: unchanged
        G.round(2).to_csv(root / f"data/interim/grace_{a.sub}_yearly_nores.csv", index=False)
        print(f"\nGRACE target without the reservoirs (grace_{a.sub}_yearly_nores.csv):")
        print(G.round(1).to_string(index=False))
        k = G[G.reservoir_mm.notna()]
        print(f"years with bulletins: mean change, all water {k.dtws_all_mm.mean():+.1f} mm; reservoirs "
              f"{k.reservoir_mm.mean():+.1f}; without reservoirs {k.dtws_mm.mean():+.1f}")


if __name__ == "__main__":
    main()
