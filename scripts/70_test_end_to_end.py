"""End-to-end test: re-run the processing scripts into a clean copy and compare with the first run,
then spot-check parsed CGWB rows against the text of their PDF pages.

Usage: python scripts/70_test_end_to_end.py <repo_root> <scratch_dir> [--with-extraction]
Without --with-extraction the raw-table file data/interim/cgwb_tables_raw.jsonl is reused (the PDF
extraction takes about 15 minutes); the spot check still reads the PDFs.
"""
import hashlib
import json
import random
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pandas as pd
import pypdfium2 as pdfium

ROOT = Path(sys.argv[1]).resolve()
TMP = Path(sys.argv[2]).resolve()
FULL = "--with-extraction" in sys.argv


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()[:16]


def frame_sig(p):
    """Row count and an order-independent content hash (gzip headers carry timestamps)."""
    d = pd.read_csv(p, low_memory=False)
    h = pd.util.hash_pandas_object(d.sort_values(list(d.columns)).reset_index(drop=True), index=False).sum()
    return len(d), int(h)


def main():
    if TMP.exists():
        shutil.rmtree(TMP)
    (TMP / "data").mkdir(parents=True)
    (TMP / "data" / "raw").symlink_to(ROOT / "data" / "raw")
    shutil.copytree(ROOT / "scripts", TMP / "scripts")
    if not FULL:
        (TMP / "data" / "interim").mkdir()
        shutil.copy(ROOT / "data" / "interim" / "cgwb_tables_raw.jsonl", TMP / "data" / "interim")
    steps = (["10_cgwb_tables_raw.py"] if FULL else []) + [
        "11_cgwb_tables_normalise.py", "12_validate_cgwb_vs_core.py", "20_wells.py", "30_des_crops.py", "40_mi6_village.py"]
    for s in steps:
        r = subprocess.run([sys.executable, str(TMP / "scripts" / s), str(TMP)], capture_output=True, text=True)
        print(s, "ok" if r.returncode == 0 else "FAILED\n" + r.stderr[-2000:], flush=True)
    rows = []
    for f in sorted((ROOT / "data" / "processed").rglob("*.csv*")):
        rel = f.relative_to(ROOT)
        g = TMP / rel
        if not g.exists():
            if "seft_vs_mi6" in str(rel) or "QA" in str(rel) or "twin" in str(rel) or "cgwb_failed" in str(rel):
                continue  # produced by 50/60, not re-run here
            rows.append((str(rel), "missing in re-run", "", ""))
            continue
        a, b = frame_sig(f), frame_sig(g)
        rows.append((str(rel), "same" if a == b else "DIFFERENT", a[0], b[0]))
    res = pd.DataFrame(rows, columns=["file", "result", "rows_first", "rows_rerun"])
    print(res.result.value_counts().to_string())
    print(res[res.result != "same"].to_string(index=False))

    # spot check: 10 random block rows whose unit name and stage of extraction appear on the PDF page
    d = pd.read_csv(ROOT / "data" / "processed" / "cgwb_block_resources.csv", low_memory=False)
    d = d[d.soge_pct.notna() & d.extraction_total.notna()]
    random.seed(1)
    picks = d.sample(10, random_state=1)
    ok = 0
    for r in picks.itertuples():
        year = str(r.year)
        pdf = pdfium.PdfDocument(str(ROOT / "data" / "raw" / "cgwb" / "state_reports" / year / r.file))
        found = False
        for p in range(max(0, r.page_first - 1), min(len(pdf), r.page_first + 40)):
            t = re.sub(r"\s+", " ", pdf[p].get_textpage().get_text_range())
            if r.unit.split()[0][:6].upper() in t.upper():
                nums = set(re.findall(r"\d+\.\d+", t.replace(" ", "")))
                want = [f"{r.soge_pct:.2f}", f"{r.soge_pct:.1f}", f"{r.extraction_total:.2f}", f"{r.extraction_total:.1f}"]
                if any(w in nums or w in t for w in want):
                    found = True
                    break
        ok += found
        print(f"{'OK  ' if found else 'MISS'} {r.state} {r.year} {r.district} / {r.unit}: stage {r.soge_pct}, extraction {r.extraction_total} (p{r.page_first})")
    print(f"spot check: {ok}/10 rows found on their PDF pages")


if __name__ == "__main__":
    main()
