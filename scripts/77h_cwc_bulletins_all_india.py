"""All-India table of reservoir storage from the archive of CWC weekly bulletins (77f --all), with a README.

Why (26 Dec 2026): India-WRIS, the usual source of reservoir storage, was down for days; CWC's weekly bulletins are
an independent, public, official record for every reservoir CWC monitors (91 in 2015, more later). They are archived
here so that the reservoir part of any basin's storage change can be had without India-WRIS, and as a check on
compilations of the daily series.

    python scripts/77h_cwc_bulletins_all_india.py [repo_root] [--workers 6]
Input : data/raw/reservoirs/cwc_bulletins/pdf/*.pdf, listing.csv, missing.csv (77f)
Output: data/raw/reservoirs/cwc_bulletins/all_india_storage.csv   one row per bulletin and reservoir
        data/raw/reservoirs/cwc_bulletins/all_india_reservoirs.csv  one row per reservoir name: dates, capacity
        data/raw/reservoirs/cwc_bulletins/README.md
Each bulletin's first table has, per reservoir: serial number, name, full reservoir level (m), current level (m),
live capacity at full level (BCM), current live storage (BCM), date. Rows are read with a pattern on that order;
a row is kept only if level <= full level + 1 m and storage <= 1.05 x capacity. Names are as printed (upper case,
spaces squeezed); spellings change over the years and are not merged here.
"""
import argparse
import functools
import logging
import re
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import pandas as pd

print = functools.partial(print, flush=True)
ROW = re.compile(r"^\s*[*#@$]?\s*(\d{1,3})\s*[*#@$]?\s*([A-Z][A-Z0-9 .()\-/&'’]{2,45}?)\s*"
                 r"(\d{2,4}\.\d{1,3})\s*(\d{2,4}\.\d{1,3})\s*(\d{1,2}\.\d{3})\s*(\d{1,2}\.\d{3})\s*"
                 r"(\d{1,2}[.\-/]\d{1,2}[.\-/]\d{4})", re.M)


def parse(pdf):
    import pdfplumber
    logging.getLogger("pdfminer").setLevel(logging.ERROR)
    try:
        with pdfplumber.open(pdf) as doc:
            txt = "\n".join((pg.extract_text() or "") for pg in doc.pages[:12])
    except Exception as e:  # noqa: BLE001
        return pdf.stem, [], f"{type(e).__name__}"
    rows, seen = [], set()
    for m in ROW.finditer(txt.upper()):
        nm = re.sub(r"\s+", " ", m.group(2)).strip(" .-")
        frl, lev, cap, sto = (float(m.group(k)) for k in (3, 4, 5, 6))
        if nm in seen or not (lev <= frl + 1 and sto <= cap * 1.05):
            continue
        seen.add(nm)
        rows.append((pdf.stem, int(m.group(1)), nm, frl, lev, cap, sto, m.group(7)))
    return pdf.stem, rows, ""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("root", nargs="?", default=str(Path(__file__).resolve().parents[1]))
    ap.add_argument("--workers", type=int, default=6)
    a = ap.parse_args()
    B = Path(a.root) / "data/raw/reservoirs/cwc_bulletins"
    pdfs = sorted((B / "pdf").glob("*.pdf"))
    print(f"{len(pdfs)} bulletins to read")
    rows, bad, empty = [], [], []
    with ProcessPoolExecutor(a.workers) as ex:
        for n, (stem, r, err) in enumerate(ex.map(parse, pdfs, chunksize=4)):
            rows += r
            if err:
                bad.append(stem)
            elif not r:
                empty.append(stem)
            if (n + 1) % 50 == 0:
                print(f"  {n + 1} read, {len(rows)} rows")
    d = pd.DataFrame(rows, columns=["bulletin", "serial", "reservoir", "frl_m", "level_m", "live_capacity_bcm",
                                    "live_storage_bcm", "date_printed"])
    d["bulletin_date"] = pd.to_datetime(d.bulletin, errors="coerce")
    d = d.sort_values(["bulletin", "serial"])
    d.to_csv(B / "all_india_storage.csv", index=False)
    per = d.groupby("bulletin").reservoir.nunique()
    R = d.groupby("reservoir").agg(bulletins=("bulletin", "nunique"), first=("bulletin", "min"),
                                   last=("bulletin", "max"), frl_m=("frl_m", "median"),
                                   live_capacity_bcm=("live_capacity_bcm", "median")).reset_index()
    R.to_csv(B / "all_india_reservoirs.csv", index=False)
    print(f"rows {len(d)}; bulletins with rows {len(per)}; reservoirs per bulletin: median {per.median():.0f}, "
          f"min {per.min()}, max {per.max()}; names {len(R)}; unreadable {len(bad)}; no rows found {len(empty)}")
    yr = d.assign(y=d.bulletin_date.dt.year).groupby("y").agg(bulletins=("bulletin", "nunique"),
                                                               reservoirs=("reservoir", "nunique"))
    print(yr.to_string())
    print("no rows found in:", ", ".join(empty[:40]))
    miss = pd.read_csv(B / "missing.csv") if (B / "missing.csv").exists() else pd.DataFrame(columns=["date"])
    (B / "README.md").write_text(f"""# CWC weekly reservoir storage bulletins: archive

Source: Central Water Commission, https://cwc.gov.in/en/reservoir-level-storage-bulletin (public; weekly PDF bulletins
of the live storage of the reservoirs CWC monitors, all India). Fetched {pd.Timestamp.now().date()} by
`scripts/77f_fetch_cwc_bulletins.py --all`; read by `scripts/77h_cwc_bulletins_all_india.py`.

## Files
- `listing.csv`: every bulletin on CWC's index pages (page, title, date in the title, URL).
- `pdf/<date>.pdf`: the bulletins as published ({len(pdfs)} files); `undated_*.pdf` where the title has no date.
- `missing.csv`: bulletins listed by CWC whose file was not served ({len(miss)}).
- `all_india_storage.csv`: one row per bulletin and reservoir ({len(d)} rows, {len(per)} bulletins,
  {d.bulletin.min()} to {d.bulletin.max()}).
- `all_india_reservoirs.csv`: one row per reservoir name as printed ({len(R)} names).
- `storage.csv`, `lines.csv`: the upper-Krishna subset used for the GRACE correction (`77g`).

## Columns of `all_india_storage.csv`
`bulletin` (date in the bulletin's title, the file name), `serial` (number in the bulletin), `reservoir` (name as
printed, upper case), `frl_m` (full reservoir level, m), `level_m` (level on the date), `live_capacity_bcm` (live
capacity at full level, billion m3), `live_storage_bcm` (live storage on the date), `date_printed` (the date in the
row, as printed), `bulletin_date`.

## Know before use
- Weekly, not daily. Reservoirs per bulletin: median {per.median():.0f} (min {per.min()}, max {per.max()}); CWC's list
  grew over the years, so a sum over reservoirs must use a fixed set.
- Names are as printed: spellings change (KOYANA / KOYNA) and are not merged.
- A row is kept only if level <= full level + 1 m and storage <= 1.05 x capacity; rows the pattern does not match are
  not in the table. Bulletins where no row was found: {len(empty)}; unreadable: {len(bad)}.
- The bulletins also print last year's and the ten-year average storage and the irrigation and power benefits; these
  are in the PDFs, not in the table.
- Live storage excludes dead storage; a reservoir below its minimum draw-down level shows 0.
""")
    print("README written")


if __name__ == "__main__":
    main()
