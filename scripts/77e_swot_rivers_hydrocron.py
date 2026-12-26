"""SWOT river heights for the reaches of a sub-basin, without NASA's GIS service: the reach list from the SWOT River
Database (SWORD v17b, Zenodo) and each reach's series from Hydrocron.

Why (26 Dec 2026): 77d asked NASA's Earthdata GIS service for every overpass in a box; the service answered once
(199,011 rows) and then timed out on every query. This route asks small things only: (1) from the 2.1 GB SWORD
shapefile zip on Zenodo, only the attribute tables (.dbf) of the Asian reach files are read, by byte range, a few
tens of MB; (2) one Hydrocron request per reach that lies in the sub-basin. Both are public; no key is read or sent.
The question is the same as in 77d (methodology 12.9, issue 4): does SWOT see the rivers through the dry season,
and how fast does their level fall after the monsoon?

    python scripts/77e_swot_rivers_hydrocron.py [repo_root] [--sub KRU] [--km 3] [--min-width 0]
Input : data/interim/mws_centroids_pilots.csv (uid, lon, lat)
Output: data/raw/swot/sword_reaches_<sub>.csv   reaches of SWORD within --km of an MWS centroid (id, x, y, width,
                                                river_name, facc, lakeflag, ...)
        data/raw/swot/<sub>_hydrocron/<reach_id>.csv   the series of each reach, as served (skipped if present)
        data/raw/swot/<sub>_reach_summary.csv   per reach: passes, good heights, dry-season heights, height range,
                                                dry-season fall
Hosts : zenodo.org (and the host its file links redirect to), soto.podaac.earthdatacloud.nasa.gov
"""
import argparse
import functools
import io
import struct
import time
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd
import requests

print = functools.partial(print, flush=True)
ZIP_URL = "https://zenodo.org/records/15299138/files/SWORD_v17b_shp.zip?download=1"
HYDROCRON = "https://soto.podaac.earthdatacloud.nasa.gov/hydrocron/v1/timeseries"
FIELDS = ["reach_id,time_str,wse,wse_u,width,width_u,reach_q,dark_frac,obs_frac_n,xovr_cal_q,p_width,river_name",
          "reach_id,time_str,wse,width,reach_q", "reach_id,time_str,wse,width"]
FILL = -1e11
S = requests.Session()
S.headers["User-Agent"] = "python-requests (research)"


class HttpFile(io.RawIOBase):
    """A remote file read by byte range (so that a few members of a large zip can be read without downloading it)."""

    def __init__(self, url, block=4 << 20):
        r = S.get(url, headers={"Range": "bytes=0-0"}, timeout=120, allow_redirects=True)
        r.raise_for_status()
        if r.status_code != 206:
            raise SystemExit("the server does not serve byte ranges; the whole 2.1 GB file would be needed")
        self.url, self.size, self.pos, self.block, self.cache, self.sent = r.url, int(
            r.headers["Content-Range"].split("/")[1]), 0, block, {}, 0

    def seekable(self):
        return True

    def readable(self):
        return True

    def tell(self):
        return self.pos

    def seek(self, off, whence=0):
        self.pos = off if whence == 0 else self.pos + off if whence == 1 else self.size + off
        return self.pos

    def _blk(self, k):
        if k not in self.cache:
            a, b = k * self.block, min((k + 1) * self.block, self.size) - 1
            for t in range(6):
                try:
                    r = S.get(self.url, headers={"Range": f"bytes={a}-{b}"}, timeout=180)
                    if r.status_code == 206 and len(r.content) == b - a + 1:
                        break
                except Exception as e:  # noqa: BLE001
                    print("  ", type(e).__name__)
                time.sleep(5 * (t + 1))
            else:
                raise SystemExit("a byte range of the SWORD file could not be read")
            if len(self.cache) > 12:
                self.cache.pop(next(iter(self.cache)))
            self.cache[k] = r.content
            self.sent += len(r.content)
        return self.cache[k]

    def readinto(self, buf):
        n = min(len(buf), self.size - self.pos)
        done = 0
        while done < n:
            k, o = divmod(self.pos, self.block)
            chunk = self._blk(k)[o:o + n - done]
            buf[done:done + len(chunk)] = chunk
            done += len(chunk)
            self.pos += len(chunk)
        return done


def read_dbf(raw, keep):
    """Minimal dBase reader: the fields in `keep` of every record, as strings."""
    nrec, hlen, rlen = struct.unpack("<IHH", raw[4:12])
    flds, off, p = [], 1, 32
    while raw[p] != 0x0D:
        name = raw[p:p + 11].split(b"\x00")[0].decode("ascii", "replace")
        ln = raw[p + 16]
        flds.append((name, off, ln))
        off += ln
        p += 32
    rec = np.frombuffer(raw, dtype=f"S{rlen}", count=nrec, offset=hlen)
    out = {}
    for name, o, ln in flds:
        if name in keep:
            out[name] = [r[o:o + ln].decode("latin-1").strip() for r in rec]
    return pd.DataFrame(out)


def sword_reaches(f_out, c, km):
    if f_out.exists():
        sw = pd.read_csv(f_out, dtype={"reach_id": str})
        print(f"reusing {f_out.name}: {len(sw)} reaches")
        return sw
    w, s, e, n = c.lon.min() - 0.1, c.lat.min() - 0.1, c.lon.max() + 0.1, c.lat.max() + 0.1
    hf = HttpFile(ZIP_URL)
    print(f"SWORD zip: {hf.size / 1e9:.2f} GB, read by byte range")
    z = zipfile.ZipFile(io.BufferedReader(hf, buffer_size=1 << 20))
    names = [x for x in z.namelist() if x.lower().endswith(".dbf") and "reaches" in x.lower()
             and Path(x).name.lower().startswith("as_")]
    print("Asian reach tables:", ", ".join(f"{Path(x).name} ({z.getinfo(x).file_size / 1e6:.0f} MB)" for x in names))
    keep = {"reach_id", "x", "y", "width", "max_width", "river_name", "facc", "lakeflag", "reach_len", "type", "wse",
            "dist_out", "n_chan_max", "obstr_type", "swot_obs"}
    got = []
    for nm in sorted(names):
        d = read_dbf(z.read(nm), keep)
        d[["x", "y"]] = d[["x", "y"]].apply(pd.to_numeric, errors="coerce")
        k = d[(d.x > w) & (d.x < e) & (d.y > s) & (d.y < n)]
        print(f"  {Path(nm).name}: {len(d)} reaches, {len(k)} in the box (sent so far {hf.sent / 1e6:.0f} MB)")
        if len(k):
            got.append(k.assign(file=Path(nm).name))
    sw = pd.concat(got, ignore_index=True)
    dd = np.hypot((sw.x.values[:, None] - c.lon.values[None, :]) * np.cos(np.radians(c.lat.mean())),
                  sw.y.values[:, None] - c.lat.values[None, :]).min(axis=1) * 111
    sw["km_to_mws"] = dd.round(2)
    sw = sw[dd < km].reset_index(drop=True)
    for k_ in ("width", "max_width", "facc", "wse", "reach_len"):
        if k_ in sw:
            sw[k_] = pd.to_numeric(sw[k_], errors="coerce")
    sw.to_csv(f_out, index=False)
    print(f"reaches within {km} km of an MWS: {len(sw)}; saved {f_out.name}")
    return sw


def series(folder, reaches):
    folder.mkdir(parents=True, exist_ok=True)
    # a file that is empty is not trusted (26 Dec: every request had been refused and was saved as "no data")
    reaches = [r for r in reaches if not (folder / f"{r}.nodata").exists()]
    todo = [r for r in reaches if not (folder / f"{r}.csv").exists() or (folder / f"{r}.csv").stat().st_size == 0]
    end = time.strftime("%Y-%m-%dT00:00:00Z")
    shown = 0
    print(f"series: {len(reaches) - len(todo)} saved, {len(todo)} to ask")
    bad, fi = 0, 0
    for n_, rid in enumerate(todo):
        try:
            r = S.get(HYDROCRON, params={"feature": "Reach", "feature_id": rid, "start_time": "2023-07-01T00:00:00Z",
                                         "end_time": end, "fields": FIELDS[fi]},
                      headers={"Accept": "text/csv"}, timeout=60)  # no output=: it is refused with this Accept
            txt = r.text
            if txt.lstrip().startswith('"'):  # the CSV arrives as one JSON-encoded string
                try:
                    txt = __import__("json").loads(txt)
                except Exception:  # noqa: BLE001
                    txt = txt.strip().strip('"').replace("\\n", "\n")
            if r.status_code == 200 and txt.lstrip().startswith("reach_id"):
                (folder / f"{rid}.csv").write_text(txt)
                bad = 0
            elif r.status_code == 400 and "field" in r.text.lower() and fi < len(FIELDS) - 1:
                fi += 1
                print(f"  field list refused ({r.text[:160]!r}); using {FIELDS[fi]}")
                todo.append(rid)
            elif r.status_code == 400 and ("no data" in r.text.lower() or "not found" in r.text.lower()
                                           or "no results" in r.text.lower()):
                (folder / f"{rid}.nodata").write_text(r.text[:300])  # no observations of this reach
                bad = 0
            elif r.status_code == 400:
                bad += 1
                if shown < 5:
                    shown += 1
                    print(f"  {rid}: http 400 {r.text[:300]!r}")
            else:
                bad += 1
                if bad <= 3:
                    print(f"  {rid}: http {r.status_code} {r.text[:160]!r}")
        except Exception as e:  # noqa: BLE001
            bad += 1
            print(f"  {rid}: {type(e).__name__}")
        if bad >= 15:
            print("  15 failures in a row: stopping; a rerun continues from here")
            break
        if (n_ + 1) % 50 == 0:
            print(f"  {n_ + 1} asked")
        time.sleep(0.25)


def dry_fall(x):
    """Median over dry seasons of (height in April-May) minus (height in December-January): negative = falling."""
    x = x[x.good]
    if len(x) < 6:
        return np.nan
    wy = np.where(x.t.dt.month >= 6, x.t.dt.year, x.t.dt.year - 1)
    out = []
    for y in np.unique(wy):
        k = x[wy == y]
        a_, b_ = k[k.t.dt.month.isin([12, 1])].wse, k[k.t.dt.month.isin([4, 5])].wse
        if len(a_) and len(b_):
            out.append(b_.median() - a_.median())
    return float(np.median(out)) if out else np.nan


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("root", nargs="?", default=str(Path(__file__).resolve().parents[1]))
    ap.add_argument("--sub", default="KRU")
    ap.add_argument("--km", type=float, default=3.0)
    ap.add_argument("--min-width", type=float, default=0.0, help="ask only for reaches at least this wide in SWORD")
    a = ap.parse_args()
    root = Path(a.root)
    out = root / "data/raw/swot"
    out.mkdir(parents=True, exist_ok=True)
    c = pd.read_csv(root / "data/interim/mws_centroids_pilots.csv", dtype={"uid": str}).drop_duplicates("uid")
    sw = sword_reaches(out / f"sword_reaches_{a.sub}.csv", c, a.km)
    print("SWORD width of the reaches (m): " + ", ".join(
        f"{lab} {int(((sw.width >= lo) & (sw.width < hi)).sum())}" for lab, lo, hi in
        [("under 50:", 0, 50), ("50-100:", 50, 100), ("100-200:", 100, 200), ("200+:", 200, 1e9)]))
    ask = sw[sw.width >= a.min_width]
    folder = out / f"{a.sub}_hydrocron"
    series(folder, list(ask.reach_id))
    rows = []
    for rid in ask.reach_id:
        f = folder / f"{rid}.csv"
        if f.exists() and f.stat().st_size > 0:
            try:
                rows.append(pd.read_csv(f, dtype={"reach_id": str}))
            except Exception:  # noqa: BLE001
                pass
    if not rows:
        raise SystemExit("no series were served")
    d = pd.concat(rows, ignore_index=True)
    d = d[d.reach_id.astype(str).str.fullmatch(r"\d+")]  # drops unit lines, if any
    for k_ in ("wse", "width", "reach_q"):
        if k_ in d:
            d[k_] = pd.to_numeric(d[k_], errors="coerce")
    d["t"] = pd.to_datetime(d.time_str, errors="coerce", utc=True).dt.tz_localize(None)
    d = d[d.t.notna()]
    d["ok"] = d.wse > FILL
    d["good"] = d.ok & (d.reach_q <= 1) if "reach_q" in d else d.ok
    d["dry"] = d.t.dt.month.isin([1, 2, 3, 4, 5])
    g = d.groupby("reach_id")
    sm = pd.DataFrame(dict(passes=g.size(), with_height=g.ok.sum(), good=g.good.sum(), dry_passes=g.dry.sum(),
                           dry_good=g.apply(lambda x: int((x.good & x.dry).sum())),
                           first=g.t.min().dt.date, last=g.t.max().dt.date,
                           width_obs_m=g.apply(lambda x: x.loc[x.good & (x.width > FILL), "width"].median()),
                           wse_range_m=g.apply(lambda x: (x.loc[x.good, "wse"].quantile(.95) -
                                                          x.loc[x.good, "wse"].quantile(.05))
                                               if x.good.sum() >= 5 else np.nan),
                           dry_fall_m=g.apply(dry_fall))).reset_index()
    sm = sw[[k_ for k_ in ("reach_id", "river_name", "x", "y", "width", "facc", "lakeflag", "km_to_mws")
             if k_ in sw]].merge(sm, on="reach_id", how="left")
    for k_ in ("passes", "with_height", "good", "dry_passes", "dry_good"):
        sm[k_] = sm[k_].fillna(0).astype(int)
    sm.round(2).to_csv(out / f"{a.sub}_reach_summary.csv", index=False)
    print(f"\nreaches {len(sm)}; with any pass {int((sm.passes > 0).sum())}; with 10+ good heights "
          f"{int((sm.good >= 10).sum())}; with 5+ good dry-season heights {int((sm.dry_good >= 5).sum())}; "
          f"rows {len(d)}, {d.t.min().date()} to {d.t.max().date()}")
    sm["wclass"] = pd.cut(sm.width, [0, 50, 100, 200, 1e9], labels=["under 50 m", "50-100 m", "100-200 m", "200 m+"],
                          right=False)
    print("\nby SWORD width (medians over reaches):")
    print(sm.groupby("wclass", observed=True).agg(reaches=("reach_id", "size"), good=("good", "median"),
                                                  dry_good=("dry_good", "median"),
                                                  share_5_dry=("dry_good", lambda v: round(float((v >= 5).mean()), 2)),
                                                  wse_range=("wse_range_m", "median"),
                                                  dry_fall=("dry_fall_m", "median")).round(2).to_string())
    if "river_name" in sm:
        by = sm.groupby("river_name").agg(reaches=("reach_id", "size"), width=("width", "median"),
                                          good=("good", "median"), dry_good=("dry_good", "median"),
                                          wse_range=("wse_range_m", "median"), dry_fall=("dry_fall_m", "median"))
        print("\nby river (medians over its reaches; 12 with most reaches):")
        print(by.sort_values("reaches", ascending=False).head(12).round(2).to_string())


if __name__ == "__main__":
    main()
