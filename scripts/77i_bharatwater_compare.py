"""Check of the BharatWater compilation (Hugging Face, judicialmind/BharatWater-Data; daily CWC reservoir series from
data.gov.in, district soil moisture from NRSC) against the CWC weekly bulletins, for the upper Krishna.

Why (27 Dec 2026): two independent routes to the same CWC numbers; if they agree, the daily file can stand in for
India-WRIS and adds reservoirs the bulletins lack. The soil-moisture file is looked at for the April-May to
April-May change of soil water, the part of GRACE's storage change not yet taken out (methodology 12.9, issue 1).
The files are downloaded by the user (the dataset is gated; licence CC BY-NC-SA 4.0) into
data/raw/reservoirs/bharatwater/.

    python scripts/77i_bharatwater_compare.py [repo_root] [--area-km2 54533]
Output: printed tables; data/processed/reservoir_KRU_yearly_bharatwater.csv
"""
import argparse
import functools
from pathlib import Path

import numpy as np
import pandas as pd

print = functools.partial(print, flush=True)
SEVEN = {"Koyna": ["KOYNA", "KOYANA"], "Almatti": ["ALMATTI"], "Narayanpur": ["NARAYANPUR", "NARAYANAPUR"],
         "Ghataprabha": ["GHATAPRABHA", "HIDKAL"], "Malaprabha": ["MALAPRABHA", "RENUKA"], "Dhom": ["DHOM"],
         "Dudhganga": ["DUDHGANGA"]}
MORE = ["WARNA", "RADHANAGARI", "KANHER", "URMODI", "TARALI", "TULSHI", "KASARI", "PATGAON", "CHANDOLI", "YERALWADI"]
DISTRICTS = ["SATARA", "SANGLI", "KOLHAPUR", "BELAGAVI", "BELGAUM", "BAGALKOT", "BAGALKOTE", "VIJAYAPURA", "BIJAPUR",
             "DHARWAD", "GADAG", "RAICHUR", "YADGIR", "KOPPAL"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("root", nargs="?", default=str(Path(__file__).resolve().parents[1]))
    ap.add_argument("--area-km2", type=float, default=54533.0)
    a = ap.parse_args()
    root = Path(a.root)
    H = root / "data/raw/reservoirs/bharatwater"
    pd.set_option("display.width", 250)
    pd.set_option("display.max_columns", 40)
    r = pd.read_parquet(H / "reservoirs_daily.parquet")
    print("reservoirs_daily:", r.shape, list(r.columns))
    r["date"] = pd.to_datetime(r.date)
    r["NAME"] = r.reservoir.astype(str).str.upper()
    print(f"{r.NAME.nunique()} reservoirs, {r.date.min().date()} to {r.date.max().date()}; outliers flagged "
          f"{int(r.outlier.sum()) if 'outlier' in r else 'n/a'}")
    if "basin" in r:
        kb = r[r.basin.astype(str).str.upper().str.contains("KRISHNA")]
        print("Krishna-basin reservoirs:", ", ".join(sorted(kb.NAME.unique())))
    print("extra upper-Krishna names present:", ", ".join(n for n in sorted(r.NAME.unique()) if any(m in n for m in MORE)))
    if "outlier" in r:
        r = r[~r.outlier.fillna(False)]
    rows = {}
    for nm, keys in SEVEN.items():
        k = r[r.NAME.apply(lambda s: any(x in s for x in keys))]
        if k.empty:
            print("  not found:", nm)
            continue
        if k.NAME.nunique() > 1:
            print(f"  {nm}: several names {sorted(k.NAME.unique())}; the one with most rows is used")
            k = k[k.NAME == k.NAME.value_counts().index[0]]
        k = k[k.date.dt.month.isin([4, 5]) & (k.date.dt.year >= 2015)]
        mon = k.groupby([k.date.dt.year, k.date.dt.month]).storage_bcm.mean().unstack()
        rows[nm] = mon.mean(axis=1)
        print(f"  {nm}: {k.NAME.iloc[0]}, April-May days per year {k.groupby(k.date.dt.year).size().to_dict()}")
    D = pd.DataFrame(rows)
    print("\nBharatWater, April-May mean live storage (BCM; mean of the April mean and the May mean):")
    print(D.round(3).assign(total=D.sum(axis=1, min_count=len(D.columns)).round(3)).to_string())
    f = root / "data/raw/reservoirs/cwc_bulletins/storage.csv"
    if f.exists():
        c = pd.read_csv(f, parse_dates=["date"])
        c = c[c.date.dt.month.isin([4, 5])]
        C = c.groupby(["reservoir", c.date.dt.year, c.date.dt.month]).storage_bcm.mean().groupby(level=[0, 1]).mean() \
            .unstack(0)[list(D.columns)]
        print("\nCWC bulletins, the same (2022 has May only here):")
        print(C.round(3).to_string())
        print("\ndifference, BharatWater minus bulletins (BCM):")
        print((D.reindex(C.index) - C).round(3).to_string())
        # same-day check: the bulletin's value against the daily series on the bulletin's printed day
    tot = D.sum(axis=1, min_count=len(D.columns))
    Y = pd.DataFrame({"water_year": tot.index[:-1], "change_bcm": np.diff(tot.values)})
    Y["change_mm"] = Y.change_bcm * 1e9 / (a.area_km2 * 1e6) * 1000
    Y.round(3).to_csv(root / "data/processed/reservoir_KRU_yearly_bharatwater.csv", index=False)
    print("\nApril-May to April-May change of the seven, from BharatWater:")
    print(Y.round(2).to_string(index=False))
    g = root / "data/processed/reservoir_KRU_yearly.csv"
    if g.exists():
        G = pd.read_csv(g).set_index("water_year").change_mm
        print("against the bulletins (mm):")
        print(pd.DataFrame({"bharatwater": Y.set_index("water_year").change_mm, "bulletins": G}).dropna().round(1).to_string())

    for nm in ("soil_moisture_district.parquet", "rainfall_district_daily.parquet"):
        s = pd.read_parquet(H / nm)
        print(f"\n{nm}: {s.shape}")
        print(s.dtypes.to_string())
        print(s.head(4).to_string())
        if nm.startswith("soil"):
            dcol = next((c_ for c_ in s if "district" in c_.lower()), None)
            tcol = next((c_ for c_ in s if c_.lower() in ("date", "day", "time")), None)
            vcol = next((c_ for c_ in s if s[c_].dtype.kind == "f" and c_.lower() not in ("lat", "lon")), None)
            print("district, date, value columns taken as:", dcol, tcol, vcol)
            if dcol and tcol and vcol:
                s[tcol] = pd.to_datetime(s[tcol])
                k = s[s[dcol].astype(str).str.upper().isin(DISTRICTS)]
                scol = next((c_ for c_ in s if "state" in c_.lower()), None)
                if scol:
                    k = k[k[scol].astype(str).str.upper().isin(["MAHARASHTRA", "KARNATAKA"])]
                print("districts found:", sorted(k[dcol].astype(str).unique()))
                k = k[k[tcol].dt.month.isin([4, 5])]
                m = k.groupby([k[dcol].astype(str), k[tcol].dt.year])[vcol].mean().unstack(0)
                print(f"April-May mean of {vcol} by district and year:")
                print(m.round(2).to_string())
                print("mean over districts, and its change to the next year:")
                mm = m.mean(axis=1)
                print(pd.DataFrame({"apr_may": mm.round(2), "change_to_next": mm.diff().shift(-1).round(2)}).to_string())
                full = s[s[dcol].astype(str).str.upper().isin(DISTRICTS)]
                cl = full.groupby(full[tcol].dt.month)[vcol].mean()
                print("mean by calendar month (the size of the yearly cycle):")
                print(cl.round(2).to_string())


if __name__ == "__main__":
    main()
