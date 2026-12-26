"""Weekly reservoir storage bulletins of the Central Water Commission (CWC), as an alternative to India-WRIS.

Why (26 Dec 2026): the GRACE target is the April-May to April-May change of all water stored (methodology 12.9,
issue 1); the part that is reservoirs has to be known for 2019-2024. India-WRIS, which serves daily reservoir
storage, has been down. CWC publishes a weekly bulletin (PDF) with the live storage and level of the reservoirs it
monitors, archived back to 2015 at
  https://cwc.gov.in/en/reservoir-level-storage-bulletin   (25 bulletins a page, ?page=N)
Only the bulletins of April, May and the first week of June are needed (and October, for the storage within a year).

    python scripts/77f_fetch_cwc_bulletins.py [repo_root] [--pages 30] [--years 2018-2025] [--months 4,5,6,10]
Output: data/raw/reservoirs/cwc_bulletins/listing.csv     every bulletin listed (page, title, date, url)
        data/raw/reservoirs/cwc_bulletins/pdf/<date>.pdf  the bulletins in the chosen months
        data/raw/reservoirs/cwc_bulletins/lines.csv       per bulletin, the text lines that name a reservoir of the
                                                          upper Krishna (as extracted; numbers are parsed later)
Host  : cwc.gov.in only; no key.
"""
import argparse
import functools
import html
import re
import subprocess
import time
from pathlib import Path
from urllib.parse import urljoin

import pandas as pd
import requests

print = functools.partial(print, flush=True)
BASE = "https://cwc.gov.in/en/reservoir-level-storage-bulletin"
NAMES = ["KOYNA", "ALMATTI", "NARAYANPUR", "GHATAPRABHA", "MALAPRABHA", "DHOM", "KANHER", "URMODI", "DUDHGANGA",
         "WARNA", "RADHANAGARI", "HIDKAL", "TUNGABHADRA", "UJJANI", "BHIMA"]
S = requests.Session()
S.headers["User-Agent"] = "Mozilla/5.0 (X11; Linux x86_64) python-requests (research)"
DATE = re.compile(r"(\d{1,2})\s*[./-]\s*(\d{1,2})\s*[./-]\s*(\d{4})")


def get(url, tries=4, **kw):
    for k in range(tries):
        try:
            r = S.get(url, timeout=90, **kw)
            if r.status_code == 200:
                return r
            print("  http", r.status_code, url[-60:])
        except Exception as e:  # noqa: BLE001
            print("  ", type(e).__name__, url[-60:])
        time.sleep(4 * (k + 1))
    return None


def listing(out, pages):
    f = out / "listing.csv"
    rows = []
    for p in range(pages):
        r = get(BASE, params={"page": p})
        if r is None:
            print(f"page {p}: not served")
            continue
        trs = re.findall(r"<tr[^>]*>(.*?)</tr>", r.text, flags=re.S | re.I)
        n = 0
        for tr in trs:
            hrefs = re.findall(r'href="([^"]+)"', tr)
            pdf = [h for h in hrefs if ".pdf" in h.lower() or "/files/" in h.lower()]
            if not pdf:
                continue
            txt = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", tr))).strip()
            m = DATE.search(txt)
            date = None
            if m:
                try:
                    date = pd.Timestamp(int(m.group(3)), int(m.group(2)), int(m.group(1))).date()
                except ValueError:
                    pass
            rows.append(dict(page=p, title=txt[:200], date=date, url=urljoin(r.url, html.unescape(pdf[0]))))
            n += 1
        print(f"page {p}: {n} bulletins" + (f", {rows[-1]['date']} at the end" if n else ""))
        if n == 0 and p > 2:
            break
        time.sleep(1.0)
    d = pd.DataFrame(rows)
    d.to_csv(f, index=False)
    return d


def text_of(pdf):
    try:
        import pdfplumber
        with pdfplumber.open(pdf) as doc:
            return "\n".join((pg.extract_text() or "") for pg in doc.pages), "pdfplumber"
    except Exception:  # noqa: BLE001
        pass
    try:
        from pypdf import PdfReader
        return "\n".join((pg.extract_text() or "") for pg in PdfReader(str(pdf)).pages), "pypdf"
    except Exception:  # noqa: BLE001
        pass
    try:
        r = subprocess.run(["pdftotext", "-layout", str(pdf), "-"], capture_output=True, text=True, timeout=120)
        return r.stdout, "pdftotext"
    except Exception:  # noqa: BLE001
        return "", "none"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("root", nargs="?", default=str(Path(__file__).resolve().parents[1]))
    ap.add_argument("--pages", type=int, default=30)
    ap.add_argument("--years", default="2018-2025")
    ap.add_argument("--months", default="4,5,6,10")
    ap.add_argument("--all", action="store_true",
                    help="every bulletin listed, all months and years (the all-India archive); no text lines")
    a = ap.parse_args()
    out = Path(a.root) / "data/raw/reservoirs/cwc_bulletins"
    (out / "pdf").mkdir(parents=True, exist_ok=True)
    y0, y1 = (int(x) for x in a.years.split("-"))
    months = {int(x) for x in a.months.split(",")}
    f = out / "listing.csv"
    d = pd.read_csv(f) if f.exists() and f.stat().st_size > 50 else listing(out, a.pages)
    if d.empty:
        raise SystemExit("no bulletins were listed (the page layout may differ: see the saved page)")
    d["date"] = pd.to_datetime(d.date, errors="coerce")
    print(f"listed {len(d)} bulletins, {d.date.min().date()} to {d.date.max().date()}; without a date {int(d.date.isna().sum())}")
    if a.all:
        k = d[d.date.notna()].drop_duplicates("date").sort_values("date")
        und = d[d.date.isna()].reset_index(drop=True)
        for i, r in und.iterrows():  # bulletins whose title carries no date: kept under their place in the listing
            pdf = out / "pdf" / f"undated_p{int(r.page):02d}_{i}.pdf"
            if not pdf.exists():
                g = get(r.url, tries=2)
                if g is not None and g.content.startswith(b"%PDF"):
                    pdf.write_bytes(g.content)
    else:
        k = d[d.date.notna() & d.date.dt.year.between(y0, y1) & d.date.dt.month.isin(months)]
        k = k[(k.date.dt.month != 6) | (k.date.dt.day <= 10)].drop_duplicates("date").sort_values("date")
    print(f"to fetch: {len(k)} bulletins")
    lines, how, missing = [], {}, []
    for r in k.itertuples():
        pdf = out / "pdf" / f"{r.date.date()}.pdf"
        if not pdf.exists() or pdf.stat().st_size < 1000:
            g = get(r.url, tries=2 if a.all else 4)
            if g is None or not g.content.startswith(b"%PDF"):
                print(f"  {r.date.date()}: not a PDF or not served")
                missing.append(dict(date=r.date.date(), url=r.url, title=r.title))
                continue
            pdf.write_bytes(g.content)
            time.sleep(1.0)
        if a.all:
            continue
        txt, h = text_of(pdf)
        how[h] = how.get(h, 0) + 1
        for ln in txt.splitlines():
            u = ln.upper()
            if any(nm in u for nm in NAMES):
                lines.append(dict(date=r.date.date(), line=re.sub(r"\s+", " ", ln).strip()))
    pd.DataFrame(missing, columns=["date", "url", "title"]).to_csv(out / "missing.csv", index=False)
    print(f"saved {len(list((out / 'pdf').glob('*.pdf')))} PDFs in all; listed but not served now: {len(missing)}")
    if a.all:
        return
    L = pd.DataFrame(lines)
    L.to_csv(out / "lines.csv", index=False)
    print(f"text read with: {how}; lines naming a reservoir: {len(L)} from {L.date.nunique() if len(L) else 0} bulletins")
    if len(L):
        print("examples:")
        for ln in L.line.head(12):
            print("  ", ln[:200])
        d0 = L.date.max()
        print(f"bulletin {d0}:")
        for ln in L[L.date == d0].line:
            print("  ", ln[:200])


if __name__ == "__main__":
    main()
