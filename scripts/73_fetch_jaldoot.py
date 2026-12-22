"""Download Jaldoot well water levels (pre- and post-monsoon) for the pilot blocks from the public Jaldoot portal.

Jaldoot (Ministry of Rural Development and Panchayati Raj, launched September 2022): the village employment
assistant measures 2-3 open (dug) wells per village each May (pre-monsoon) and October (post-monsoon) and uploads
the depth to water with the well's coordinates. The public portal (mnregaweb4.nic.in/jaldootweb, Reports > Water
Level Report) gives, for each season, state -> district -> block pages; the block page lists every well with a
Well ID that stays the same across seasons. Seasons with per-well tables: pre and post monsoon 2024, 2025, 2026.
(The 2022 and 2023 reports give only counts in depth classes, so they are not fetched.)

Known problems (checked by hand in Daund block, 2026-12-22), to be filtered in 74_jaldoot_qa.py, not here:
  - many wells share one coordinate (uploaded from the block or panchayat office, not at the well);
  - many wells have no reading in a season; levels are often whole metres;
  - some post-monsoon levels are deeper than the same well's pre-monsoon level.

Personal data: the portal rows include the witness's name and phone number, the well's name (often the owner's
name), a landmark and a photo. None of these is kept: only the ids, place names, diameter, level and coordinates.

Which blocks: those whose name matches a pilot tehsil in config/pilot_tehsils.csv (normalised names, fuzzy match
>= 85 within the matched district), plus any rows in config/jaldoot_blocks.csv (state, district, tehsil, block) for
blocks named differently from the tehsil. Unmatched pilots are listed at the end.

Run where the portal is reachable (an Indian network); it needs no key. Polite: one request a second, retries.
    python scripts/73_fetch_jaldoot.py [--seasons pre2024,post2024,...] [--all-blocks-in-district]
Outputs: data/raw/jaldoot/<season>/<STATE>__<DISTRICT>__<BLOCK>.csv (one per block and season)
         data/interim/jaldoot_levels_pilots.csv  (all of them: season, state, district, block, panchayat, village,
                                                  well_id, diameter_m, dtw_m, lat, lon)
"""
import argparse
import io
import re
import time
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin

import pandas as pd
import requests
from rapidfuzz import fuzz

ROOT = Path(__file__).resolve().parents[1]
BASE = "https://mnregaweb4.nic.in/Jaldootweb/ReportABA/"
SEASONS = {f"{p}{y}": f"WellCoveredReport{p.capitalize()}_{y}.aspx" for y in (2024, 2025, 2026) for p in ("pre", "post")}
RAW = ROOT / "data" / "raw" / "jaldoot"
KEEP = {"State": "state", "District": "district", "Block": "block", "Panchayat": "panchayat", "Village": "village",
        "Well ID": "well_id", "Well Diameter": "diameter_m", "Water Level": "dtw_m", "Latitude": "lat",
        "Longitude": "lon"}


def norm(s):
    return re.sub(r"[^a-z]", "", str(s).lower())


class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links, self._href, self._text = [], None, []

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            self._href, self._text = dict(attrs).get("href"), []

    def handle_data(self, data):
        if self._href is not None:
            self._text.append(data)

    def handle_endtag(self, tag):
        if tag == "a" and self._href is not None:
            self.links.append(("".join(self._text).strip(), self._href))
            self._href = None


SESSION = requests.Session()
SESSION.headers["User-Agent"] = "Mozilla/5.0 (groundwater research; IIT Delhi)"


def get(url, tries=4):
    for i in range(tries):
        try:
            r = SESSION.get(url, timeout=120)
            if r.status_code == 200:
                time.sleep(1.0)
                return r.text
            err = f"HTTP {r.status_code}"
        except requests.RequestException as e:
            err = type(e).__name__
        time.sleep(5 * (i + 1))
    print(f"  failed: {url} ({err})", flush=True)
    return None


def links(html, url, level):
    p = Links()
    p.feed(html)
    return [(t, urljoin(url, h)) for t, h in p.links if h and f"level={level}" in h]


def pick(name, options, thr=85):
    """best option (text, url) for a name: exact normalised match, else fuzzy >= thr."""
    n = norm(name)
    for t, u in options:
        if norm(t) == n:
            return t, u
    best = max(options, key=lambda o: fuzz.ratio(n, norm(o[0])), default=None)
    if best and fuzz.ratio(n, norm(best[0])) >= thr:
        return best
    return None


def well_table(html):
    for t in pd.read_html(io.StringIO(html)):
        cols = [str(c) for c in t.columns]
        if any("Well ID" in c for c in cols):
            ren = {}
            for c in cols:
                for k, v in KEEP.items():
                    if k in c and v not in ren.values():
                        ren[c] = v
            t = t.rename(columns=ren)
            return t[[c for c in KEEP.values() if c in t.columns]]
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seasons", default=",".join(SEASONS))
    ap.add_argument("--all-blocks-in-district", action="store_true",
                    help="fetch every block of the pilot districts, not only the pilot blocks")
    a = ap.parse_args()
    pil = pd.read_csv(ROOT / "config" / "pilot_tehsils.csv")
    extra = ROOT / "config" / "jaldoot_blocks.csv"
    alias = {}
    if extra.exists():
        for r in pd.read_csv(extra).itertuples(index=False):
            alias[(norm(r.state), norm(r.district), norm(r.tehsil))] = r.block
    found, allrows = set(), []
    for season in a.seasons.split(","):
        top = BASE + SEASONS[season]
        html = get(top)
        if html is None:
            continue
        states = links(html, top, "S")
        for st, g in pil.groupby("state"):
            s = pick(st, states)
            if not s:
                print(f"{season}: state {st} not found", flush=True)
                continue
            sh = get(s[1])
            dists = links(sh or "", s[1], "D")
            for di, gg in g.groupby("district"):
                d = pick(di, dists)
                if not d:
                    print(f"{season}: district {st}/{di} not found", flush=True)
                    continue
                dh = get(d[1])
                blocks = links(dh or "", d[1], "B")
                want = blocks if a.all_blocks_in_district else []
                if not a.all_blocks_in_district:
                    for te in gg.tehsil:
                        name = alias.get((norm(st), norm(di), norm(te)), te)
                        b = pick(name, blocks)
                        if b:
                            want.append(b)
                            found.add((st, di, te))
                for bt, bu in want:
                    f = RAW / season / f"{norm(st).upper()}__{norm(di).upper()}__{norm(bt).upper()}.csv"
                    if f.exists():
                        t = pd.read_csv(f, dtype=str)
                    else:
                        bh = get(bu)
                        t = well_table(bh) if bh else None
                        if t is None:
                            print(f"{season}: no well table for {st}/{di}/{bt}", flush=True)
                            continue
                        f.parent.mkdir(parents=True, exist_ok=True)
                        t.to_csv(f, index=False)
                    print(f"{season}: {st}/{di}/{bt}: {len(t)} wells, "
                          f"{pd.to_numeric(t.get('dtw_m'), errors='coerce').notna().sum()} with a level", flush=True)
                    allrows.append(t.assign(season=season))
    if allrows:
        out = pd.concat(allrows, ignore_index=True)
        out = out[["season"] + [c for c in KEEP.values() if c in out.columns]]
        out.to_csv(ROOT / "data" / "interim" / "jaldoot_levels_pilots.csv", index=False)
        print(f"data/interim/jaldoot_levels_pilots.csv: {len(out)} rows, {out.well_id.nunique()} wells")
    miss = [(s, d, t) for s, d, t in pil[["state", "district", "tehsil"]].itertuples(index=False)
            if (s, d, t) not in found]
    if miss and not a.all_blocks_in_district:
        print("pilot tehsils with no matching block (add them to config/jaldoot_blocks.csv with the block's name):")
        for m in miss:
            print("  ", "/".join(m))


if __name__ == "__main__":
    main()
