"""Daily river discharge at CWC gauges from the India-WRIS API, for every district of a river basin.

India-WRIS (indiawris.gov.in) serves CWC gauge data through its public API: a POST to
  https://indiawris.gov.in/Dataset/River Water Discharge
with stateName, districtName, agencyName=CWC, startdate, enddate (YYYY-MM-DD), download=false, page, size (<= 1000).
The reply is JSON {statusCode, message, data: [rows]}; rows carry stationCode, station name, coordinates, dataTime and
dataValue (m3/s). "No data" comes back as statusCode 500 with an empty list. The API's paging repeats and drops rows,
so each request asks for few enough days to fit in one reply (the window is halved when a reply is full), and repeats
are removed. (Endpoint and its quirks as documented by the HydroSwift package, github.com/carbform/HydroSwift.)

Districts come from the basin table on the NFS mount (base_layers/basins/pan_india_basins.gpkg, read with sqlite3:
table tehsil_basin_summary, by basin code, e.g. 04 = Krishna, 2A = Ganga). India-WRIS spells some districts
differently; districts with no rows are listed at the end.

    python scripts/77_fetch_wris_discharge.py --basin 04 [--start 2015-01-01] [--end 2024-12-31]
Output: data/raw/streamflow/wris/basin_<code>/<state>__<district>.csv (all rows as served, repeats removed),
        data/raw/streamflow/wris/basin_<code>/stations.csv (station code, name, lat, lon, rows, first, last day)
Re-running skips districts already saved. Run where indiawris.gov.in is reachable.

Certificates: indiawris.gov.in does not send its intermediate certificate, so a normal verified request fails
("unable to get local issuer certificate"). On that error the script fetches the missing intermediate from the
address named in the server's own certificate (its Authority Information Access field), adds it to the usual CA
list in data/raw/streamflow/wris/ca_bundle.pem and verifies against that, so verification stays on. It needs the
`cryptography` package. --insecure turns verification off instead (not recommended; only if the repair fails).
"""
import argparse
import sqlite3
import time
from datetime import date, timedelta
from pathlib import Path

import pandas as pd
import requests
import certifi

import settings

ROOT = Path(__file__).resolve().parents[1]
URL = "https://indiawris.gov.in/Dataset/River Water Discharge"
SIZE = 1000
S = requests.Session()
S.headers.update({"Accept": "application/json"})  # generic User-Agent (agreed 25 Dec 2026): names no project or institution


def repaired_bundle(host="indiawris.gov.in"):
    """CA bundle = certifi + the intermediate certificate(s) named in the server's AIA field."""
    import os
    import socket
    import ssl
    from urllib.parse import urlsplit
    from cryptography import x509
    from cryptography.hazmat.primitives.serialization import Encoding
    from cryptography.hazmat.primitives.serialization import pkcs7
    from cryptography.x509.oid import AuthorityInformationAccessOID, ExtensionOID
    trusted = {c.subject.rfc4514_string() for c in x509.load_pem_x509_certificates(Path(certifi.where()).read_bytes())}
    proxy = os.environ.get("https_proxy") or os.environ.get("HTTPS_PROXY")
    if proxy:  # CONNECT through the proxy, as requests does
        p = urlsplit(proxy if "://" in proxy else "http://" + proxy)
        sock = socket.create_connection((p.hostname, p.port or 80), timeout=30)
        sock.sendall(f"CONNECT {host}:443 HTTP/1.1\r\nHost: {host}:443\r\n\r\n".encode())
        if b" 200" not in sock.recv(4096).split(b"\r\n")[0]:
            raise RuntimeError("proxy refused CONNECT")
    else:
        sock = socket.create_connection((host, 443), timeout=30)
    ctx = ssl.create_default_context()
    ctx.check_hostname, ctx.verify_mode = False, ssl.CERT_NONE  # only to read the server's certificate
    with ctx.wrap_socket(sock, server_hostname=host) as t:
        leaf = x509.load_der_x509_certificate(t.getpeercert(binary_form=True))
    pems, cert = [], leaf
    for _ in range(3):  # walk up until an issuer is already trusted
        try:
            aia = cert.extensions.get_extension_for_oid(ExtensionOID.AUTHORITY_INFORMATION_ACCESS).value
        except x509.ExtensionNotFound:
            break
        urls = [d.access_location.value for d in aia if d.access_method == AuthorityInformationAccessOID.CA_ISSUERS]
        if not urls:
            break
        raw = requests.get(urls[0], timeout=60).content
        found = []
        for load in (lambda b: [x509.load_der_x509_certificate(b)], lambda b: [x509.load_pem_x509_certificate(b)],
                     pkcs7.load_der_pkcs7_certificates, pkcs7.load_pem_pkcs7_certificates):
            try:
                found = load(raw)
                break
            except ValueError:
                continue
        if not found:
            raise RuntimeError(f"cannot read the certificate file at {urls[0]}")
        # the address came from an unverified certificate: add only intermediates (never a self-signed root), so a
        # chain still has to end at a root that certifi already trusts
        inter = [c for c in found if c.issuer != c.subject]
        if not inter:
            break
        pems += [c.public_bytes(Encoding.PEM).decode() for c in inter]
        cert = next((c for c in inter if c.subject == cert.issuer), inter[0])
        if cert.issuer.rfc4514_string() in trusted:
            break
    if not pems:
        raise RuntimeError("server certificate names no intermediate to fetch")
    out = ROOT / "data" / "raw" / "streamflow" / "wris" / "ca_bundle.pem"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(Path(certifi.where()).read_text() + "\n" + "\n".join(pems))
    print(f"CA bundle repaired with {len(pems)} intermediate certificate(s): {out}", flush=True)
    return str(out)


def check_tls(insecure):
    if insecure:
        import urllib3
        urllib3.disable_warnings()
        S.verify = False
        print("WARNING: certificate verification is off (--insecure)", flush=True)
        return
    try:
        S.get("https://indiawris.gov.in/", timeout=60)
    except requests.exceptions.SSLError:
        S.verify = repaired_bundle()
        S.get("https://indiawris.gov.in/", timeout=60)  # raises if still unverifiable


def post(params, tries=3):
    for i in range(tries):
        try:
            r = S.post(URL, params=params, timeout=60)
            if r.status_code == 200:
                b = r.json()
                data = b.get("data") or []
                if data or b.get("statusCode", 200) == 200 or "no data" in str(b.get("message", "")).lower():
                    return data
            err = f"HTTP {r.status_code}: {r.text[:120]}"
        except (requests.RequestException, ValueError) as e:
            err = type(e).__name__
        time.sleep(2 * (i + 1))
    raise RuntimeError(err)


def district_rows(state, district, start, end):
    rows, day, width = [], start, 60
    while day <= end:
        stop = min(day + timedelta(days=width - 1), end)
        p = dict(stateName=state, districtName=district, agencyName="CWC", startdate=day.isoformat(),
                 enddate=stop.isoformat(), download="false", page=0, size=SIZE)
        batch = post(p)
        if not batch:  # an empty reply is sometimes wrong: ask once more before believing it
            time.sleep(1)
            batch = post(p)
        if len(batch) >= SIZE and width > 1:
            width = max(1, width // 3)
            continue
        rows.extend(batch)
        day = stop + timedelta(days=1)
        time.sleep(0.5)
        if batch and len(batch) < SIZE // 3:
            width = min(366, width * 2)
    return pd.DataFrame(rows).drop_duplicates() if rows else pd.DataFrame()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--basin", required=True, help="basin code in pan_india_basins.gpkg, e.g. 04 (Krishna), 2A (Ganga)")
    ap.add_argument("--start", default="2015-01-01")
    ap.add_argument("--end", default="2024-12-31")
    ap.add_argument("--districts-from-stations", metavar="BASIN_NAME",
                    help="take the districts from config/cwc_stations.csv for this basin name (e.g. Krishna), as WRIS spells them")
    ap.add_argument("--ca-bundle", help="verify against this CA bundle (e.g. one repaired earlier)")
    ap.add_argument("--insecure", action="store_true", help="turn certificate verification off (not recommended)")
    ap.add_argument("--gpkg", default=str(Path(settings.ACT4D_ROOT) / "base_layers/basins/pan_india_basins.gpkg"))
    a = ap.parse_args()
    if a.ca_bundle:
        S.verify = a.ca_bundle
    check_tls(a.insecure)
    if a.districts_from_stations:  # India-WRIS's own spellings, from the CWC station list (config/cwc_stations.csv)
        st = pd.read_csv(ROOT / "config" / "cwc_stations.csv")
        st = st[st.basin.str.lower() == a.districts_from_stations.lower()]
        dist = st[["state", "district"]].drop_duplicates()
        dist = pd.DataFrame({"state_slug": dist.state.str.lower().str.replace(" ", "_"),
                             "district_slug": dist.district.str.lower().str.replace(" ", "_"),
                             "state_name": dist.state.values, "district_name": dist.district.values})
    else:
        con = sqlite3.connect(f"file:{a.gpkg}?mode=ro", uri=True)
        dist = pd.read_sql("select distinct state_slug, district_slug from tehsil_basin_summary where bacode = ?",
                           con, params=(a.basin,))
        con.close()
    out = ROOT / "data" / "raw" / "streamflow" / "wris" / f"basin_{a.basin}"
    out.mkdir(parents=True, exist_ok=True)
    start, end = date.fromisoformat(a.start), date.fromisoformat(a.end)
    empty, failed = [], []
    for r in dist.itertuples(index=False):
        st, di = r.state_slug, r.district_slug
        state = getattr(r, "state_name", st.replace("_", " ").title())
        district = getattr(r, "district_name", di.replace("_", " ").title())
        f = out / f"{st}__{di}.csv"
        if f.exists():
            continue
        try:
            df = district_rows(state, district, start, end)
        except RuntimeError as e:
            failed.append((state, district, str(e)))
            print(f"{state}/{district}: failed ({e})", flush=True)
            continue
        if df.empty:  # not saved, so a re-run (e.g. after a spelling fix) tries the district again
            empty.append((state, district))
            print(f"{state}/{district}: 0 rows", flush=True)
            continue
        df.to_csv(f, index=False)
        n_st = df.stationCode.nunique() if "stationCode" in df else 0
        print(f"{state}/{district}: {len(df)} rows, {n_st} stations", flush=True)
    parts = [pd.read_csv(p, dtype=str) for p in sorted(out.glob("*__*.csv")) if p.stat().st_size > 5]
    if parts:
        allr = pd.concat(parts, ignore_index=True).drop_duplicates()
        lat = next((c for c in allr.columns if c.lower() == "latitude"), None)
        lon = next((c for c in allr.columns if c.lower() == "longitude"), None)
        name = next((c for c in allr.columns if c.lower() in ("stationname", "station_name")), None)
        g = allr.groupby("stationCode")
        st = pd.DataFrame({"rows": g.size(), "first": g.dataTime.min(), "last": g.dataTime.max()})
        for c in (name, lat, lon):
            if c:
                st[c] = g[c].first()
        st.to_csv(out / "stations.csv")
        print(f"{len(st)} stations, {len(allr)} rows in all -> {out / 'stations.csv'}")
    if empty:
        print("districts with no discharge rows (no CWC gauge, or WRIS spells the name differently):",
              "; ".join("/".join(x) for x in empty))
    if failed:
        print("districts that failed (re-run to retry):", "; ".join(f"{s}/{d}" for s, d, _ in failed))


if __name__ == "__main__":
    main()
