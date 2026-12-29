#!/usr/bin/env python
"""Fetch GUARDIAN (Patidar, Indu and Karmakar 2024, Sci. Data 11, 1155): sub-daily river discharge at about 210 CWC
stations from 2020 onward, made from telemetry water levels by rating curves (2026-12-30, approved by the user).

WHY: India-WRIS, our source of measured river discharge, has not answered since 29 December 2026, and the sub-basins
outside the Krishna (Tapi, Cauvery, Mahanadi) have no discharge fetched. CAMELS-IND ends in 2020. GUARDIAN covers the
model years from 2020.

    python scripts/77h_fetch_guardian.py <root> [list=1]
Source: figshare record 10.6084/m9.figshare.27004282 (public, no key). Hosts contacted: api.figshare.com (file list)
and the download links it gives (ndownloader.figshare.com, which redirects to figshare's storage). A redirect to any
host outside figshare.com, figstatic.com, amazonaws.com and figshare's one Cloudflare R2 account is refused. No credentials are sent anywhere.
Output: <root>/data/raw/streamflow/guardian/ (record.json and the record's files; existing complete files are kept).
"""
import json
import sys
import urllib.request
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(sys.argv[1])
ARGS = dict(a.split("=", 1) for a in sys.argv[2:] if "=" in a)
OUT = ROOT / "data" / "raw" / "streamflow" / "guardian"
ARTICLE = "27004282"
# the last one is the storage host figshare's download link redirects to (approved by the user, 30 Dec 2026): that
# exact account, not all of cloudflarestorage.com
OK_HOSTS = ("figshare.com", "figstatic.com", "amazonaws.com", "44c1cec316ec56bca76dfd65d2882b20.r2.cloudflarestorage.com")
UA = {"User-Agent": "Mozilla/5.0 (research data fetch)"}


def allowed(url):
    h = urlsplit(url).hostname or ""
    return urlsplit(url).scheme == "https" and any(h == d or h.endswith("." + d) for d in OK_HOSTS)


class Guard(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not allowed(newurl):
            raise RuntimeError(f"redirect to a host outside figshare's refused: {urlsplit(newurl).hostname}")
        print(f"  redirect -> {urlsplit(newurl).hostname}", flush=True)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


opener = urllib.request.build_opener(Guard)


def get(url, dest=None):
    assert allowed(url), url
    with opener.open(urllib.request.Request(url, headers=UA), timeout=120) as r:
        if dest is None:
            return r.read()
        tmp = dest.with_suffix(dest.suffix + ".part")
        with open(tmp, "wb") as f:
            while True:
                b = r.read(1 << 20)
                if not b:
                    break
                f.write(b)
        tmp.rename(dest)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    rec = json.loads(get(f"https://api.figshare.com/v2/articles/{ARTICLE}"))
    (OUT / "record.json").write_text(json.dumps(rec, indent=1))
    files = rec.get("files", [])
    print(f"{rec.get('title')}: version {rec.get('version')}, licence {rec.get('license', {}).get('name')}, "
          f"{len(files)} files, {sum(f['size'] for f in files) / 1e6:.1f} MB", flush=True)
    for f in files:
        print(f"  {f['name']}  {f['size'] / 1e6:.2f} MB", flush=True)
    if ARGS.get("list"):
        return
    for f in files:
        dest = OUT / Path(f["name"]).name
        if dest.exists() and dest.stat().st_size == f["size"]:
            print(f"have {dest.name}", flush=True)
            continue
        print(f"fetching {dest.name}", flush=True)
        get(f["download_url"], dest)
        import hashlib
        h = hashlib.md5()
        with open(dest, "rb") as fh:
            for b in iter(lambda: fh.read(1 << 20), b""):
                h.update(b)
        md5 = f.get("computed_md5") or f.get("supplied_md5")
        print(f"  {dest.stat().st_size} bytes (listed {f['size']}); md5 {'matches' if h.hexdigest() == md5 else 'DIFFERS from'} "
              f"the record's", flush=True)


if __name__ == "__main__":
    main()
