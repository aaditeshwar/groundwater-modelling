"""Fetch one public page or file from a host the user has approved by name, into a folder outside git.

WHY a separate script: the other fetchers each have one host and one dataset built in, and the NFS agent may not
run raw curl. This one takes url= and out=, and refuses every host that is not in HOSTS below, also after a redirect.
Hosts are added here only after the user approves them in the chat (date and reason beside each).

  python scripts/fetch_public_file.py url=https://data.icrisat.org/dld/src/irrigation.html out=data/raw/icrisat_dld/irrigation.html
  python scripts/fetch_public_file.py url=... out=... head=1      # status, type and size only, nothing written

No key or cookie is sent. The User-Agent is a generic browser string (it names neither the project nor a person).
"""
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

HOSTS = {
    "data.icrisat.org",   # 1 Jan 2027: ICRISAT district-level database, irrigated area by source (canal command proxy)
    "storage.googleapis.com",   # 1 Jan 2027: ONLY the one FAO AQUASTAT file below (FAO's own bucket, linked from fao.org)
}
# hosts that serve many owners: only these exact paths
ONLY_PATHS = {"storage.googleapis.com": {"/fao-aquastat.appspot.com/irrigation/docs/IND-gmia.xls"}}
UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36"
ARGS = dict(a.split("=", 1) for a in sys.argv[1:] if "=" in a)
ROOT = Path(__file__).resolve().parents[1]


def host_ok(u):
    p = urllib.parse.urlsplit(u)
    if not (p.scheme == "https" and p.hostname in HOSTS and not p.username):
        return False
    return p.hostname not in ONLY_PATHS or (p.path in ONLY_PATHS[p.hostname] and not p.query)


class SameHost(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not host_ok(newurl):
            raise urllib.error.HTTPError(req.full_url, code, "redirect to a host that is not approved: "
                                         + urllib.parse.urlsplit(newurl).netloc, headers, fp)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def main():
    url, out = ARGS.get("url", ""), ARGS.get("out", "")
    if not host_ok(url):
        sys.exit("refused: host not in the approved list " + str(sorted(HOSTS)))
    dest = (ROOT / out).resolve() if out else None
    if dest is not None and (ROOT / "data" / "raw").resolve() not in dest.parents:
        sys.exit("refused: out= must lie under data/raw/")
    if dest is not None and dest.exists():
        sys.exit(f"refused: {out} exists (nothing is overwritten)")
    op = urllib.request.build_opener(SameHost)
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "*/*"})
    try:
        with op.open(req, timeout=120) as r:
            print("status", r.status, "| type", r.headers.get("Content-Type"), "| length", r.headers.get("Content-Length"),
                  "| final url", r.geturl())
            if ARGS.get("head") == "1" or dest is None:
                return
            data = r.read(200 * 1024 * 1024 + 1)
            if len(data) > 200 * 1024 * 1024:
                sys.exit("refused: over 200 MB")
    except urllib.error.HTTPError as e:
        sys.exit(f"HTTP {e.code}: {e.reason}")
    except Exception as e:  # noqa: BLE001
        sys.exit(f"failed: {type(e).__name__}: {e}")
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(data)
    print(f"wrote {out}: {len(data)} bytes")


if __name__ == "__main__":
    main()
