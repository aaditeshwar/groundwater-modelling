#!/usr/bin/env python
"""Daily mean discharge per CWC station from GUARDIAN, written in the layout 81 and 87 read for India-WRIS discharge
(2026-12-30).

WHY: the sub-basins outside the Krishna need measured river discharge for the dam screen, baseflow and the drainage
prior, and India-WRIS has not answered since 29 December 2026. GUARDIAN (77h) gives discharge computed from CWC
telemetry water levels with rating curves, hourly to a few readings a day, January 2020 to July 2024. It is computed,
not measured: low flows depend on the rating curve, so 87's own screens still apply and the source is kept apart from
India-WRIS (its own folder), never mixed in one folder.

    python scripts/77i_guardian_daily.py <root> --basin 13 --name Tapi [--also CODE,CODE] [--min-readings 2]
Reads   data/raw/streamflow/guardian/data.rar (members data/discharge/discharge_<NAME>2020_2024_July.xlsx with
        code, time (Excel day number), name, WSE, discharge), config/cwc_stations.csv (code, basin, lat, lon)
Writes  data/raw/streamflow/guardian/basin_<code>/stations.csv (stationCode, stationName, latitude, longitude, rows,
        first, last) and one <stationCode>.csv per station (stationCode, datatypeCode, description, dataValue,
        dataTime, unit), one row per day.
Rules: blank and negative discharges are dropped before the mean (a rating curve below its range gives negatives); a
day needs --min-readings readings; a station belongs to the basin by the station list's basin column (as 81 does);
--also adds stations the list files under a neighbouring basin.
The archive is read through the system's libarchive (no unpacker needed) and the sheet's XML directly (no openpyxl).
"""
import argparse
import ctypes as C
import io
import re
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

import pandas as pd

NS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
L = C.CDLL("libarchive.so.13")
P = C.c_void_p
for f, res, args in [("archive_read_new", P, []), ("archive_read_support_format_all", C.c_int, [P]),
                     ("archive_read_support_filter_all", C.c_int, [P]),
                     ("archive_read_open_filename", C.c_int, [P, C.c_char_p, C.c_size_t]),
                     ("archive_read_next_header", C.c_int, [P, C.POINTER(P)]),
                     ("archive_entry_pathname", C.c_char_p, [P]), ("archive_entry_size", C.c_int64, [P]),
                     ("archive_read_data", C.c_ssize_t, [P, P, C.c_size_t]),
                     ("archive_error_string", C.c_char_p, [P]), ("archive_read_free", C.c_int, [P])]:
    fn = getattr(L, f)
    fn.restype, fn.argtypes = res, args


def members(rar, pattern):
    """yield (path, bytes) of the members whose path matches, in archive order"""
    a = L.archive_read_new()
    L.archive_read_support_format_all(a)
    L.archive_read_support_filter_all(a)
    if L.archive_read_open_filename(a, str(rar).encode(), 1 << 20) != 0:
        raise OSError(L.archive_error_string(a))
    e = P()
    try:
        while True:
            r = L.archive_read_next_header(a, C.byref(e))
            if r == 1:
                return
            if r < 0:
                raise OSError(L.archive_error_string(a))
            path = L.archive_entry_pathname(e).decode("utf8", "replace")
            if not re.search(pattern, path):
                continue
            size, got = L.archive_entry_size(e), 0
            buf = C.create_string_buffer(size)
            while got < size:
                n = L.archive_read_data(a, C.byref(buf, got), size - got)
                if n <= 0:
                    raise OSError(L.archive_error_string(a) or b"short read")
                got += n
            yield path, buf.raw
    finally:
        L.archive_read_free(a)


def read_xlsx(b):
    """first sheet as a DataFrame of text; blank cells are NaN"""
    z = zipfile.ZipFile(io.BytesIO(b))
    ss = ["".join(t.text or "" for t in si.iter(NS + "t")) for si in ET.fromstring(z.read("xl/sharedStrings.xml"))]
    rows = []
    for r in ET.fromstring(z.read("xl/worksheets/sheet1.xml")).iter(NS + "row"):
        d = {}
        for c in r.iter(NS + "c"):
            v = c.find(NS + "v")
            if v is not None:
                d[re.match("[A-Z]+", c.get("r")).group()] = ss[int(v.text)] if c.get("t") == "s" else v.text
        rows.append(d)
    return pd.DataFrame(rows[1:]).rename(columns=rows[0])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("root")
    ap.add_argument("--basin", required=True)
    ap.add_argument("--name", required=True, help="basin name as in config/cwc_stations.csv (Tapi, Cauvery, Mahanadi)")
    ap.add_argument("--also", default="", help="station codes to add although the list files them under another basin")
    ap.add_argument("--min-readings", type=int, default=2)
    a = ap.parse_args()
    root = Path(a.root)
    G = root / "data" / "raw" / "streamflow" / "guardian"
    out = G / f"basin_{a.basin}"
    out.mkdir(parents=True, exist_ok=True)
    meta = pd.read_csv(root / "config" / "cwc_stations.csv")
    want = set(meta[meta.basin.astype(str).str.lower() == a.name.lower()].code) | {c for c in a.also.split(",") if c}
    st, rep = [], []
    for path, b in members(G / "data.rar", r"^data/discharge/.*\.xlsx$"):
        d = read_xlsx(b)
        if "code" not in d or "discharge" not in d:
            continue
        code = str(d.code.dropna().iloc[0]) if d.code.notna().any() else ""
        if code not in want:
            continue
        t = pd.to_datetime(pd.to_numeric(d.time, errors="coerce"), unit="D", origin="1899-12-30").dt.round("min")
        q = pd.to_numeric(d.discharge, errors="coerce")
        n0, neg = len(q), int((q < 0).sum())
        ok = q.notna() & (q >= 0) & t.notna()
        x = pd.DataFrame({"day": t[ok].dt.strftime("%Y-%m-%d"), "q": q[ok]})
        g = x.groupby("day").q.agg(["mean", "size"])
        g = g[g["size"] >= a.min_readings]
        m = meta[meta.code == code].iloc[0]
        pd.DataFrame({"stationCode": code, "datatypeCode": "GUARDIAN", "description": "discharge from telemetry "
                      "water level by rating curve (Patidar et al. 2024), daily mean", "dataValue": g["mean"].round(3).values,
                      "dataTime": g.index, "unit": "m3/sec"}).to_csv(out / f"{code}.csv", index=False)
        st.append(dict(stationCode=code, stationName=m["name"], latitude=m.lat, longitude=m.lon, rows=len(g),
                       first=g.index.min() if len(g) else "", last=g.index.max() if len(g) else ""))
        rep.append(f"  {code} {m['name']}: {n0} readings, {neg} negative, {int((~ok).sum()) - neg} blank; {len(g)} days "
                   f"{g.index.min() if len(g) else ''} to {g.index.max() if len(g) else ''}; daily median "
                   f"{g['mean'].median():.1f}, 5th percentile {g['mean'].quantile(0.05):.2f}, max {g['mean'].max():.0f} m3/s")
    pd.DataFrame(st).to_csv(out / "stations.csv", index=False)
    print(f"GUARDIAN daily means, basin {a.basin} ({a.name}): {len(st)} stations -> {out}")
    print("\n".join(rep), flush=True)


if __name__ == "__main__":
    main()
