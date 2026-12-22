"""Download CoRE Stack village names, polygons' area and village x micro-watershed overlaps for the pilot
tehsils, so that census (MI6) villages can be matched to CoRE villages and summed to MWS.

Run locally. Your CoRE Stack API key is read from a file you name and sent only to the CoRE Stack API host
in the X-API-Key header; it is never printed or saved.

    python scripts/08_fetch_core_villages.py --key-file C:/path/to/core_key.txt [--only Godda,Baramati]

Per row of config/pilot_tehsils.csv (names resolved as in 07_fetch_mws_fortnight.py):
  get_village_geometries  -> data/raw/core_stack/villages/<State>/<District>__<Tehsil>/villages.csv
                             vill_id, vill_name, area_ha (polygon area, equal-area approximation),
                             lon, lat (bounding-box centre)
  get_tehsil_data(data=mws_intersect_villages) -> .../mws_villages.csv
                             mws_uid, mws_area_ha, vill_id, area_intersect_ha
Raw replies are kept beside them as JSON. Existing outputs are skipped.
"""
import settings  # .env: paths to the NFS mount, key files, SEFT
import argparse
import csv
import importlib.util
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "raw" / "core_stack" / "villages"
spec = importlib.util.spec_from_file_location("f07", ROOT / "scripts" / "07_fetch_mws_fortnight.py")
f07 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(f07)


def ring_area_ha(ring):
    """Area of a lon/lat ring in ha (sinusoidal projection about the ring's mean latitude)."""
    if len(ring) < 4:
        return 0.0
    lat0 = math.radians(sum(p[1] for p in ring) / len(ring))
    k = 6371008.8 * math.pi / 180
    xy = [(p[0] * k * math.cos(lat0), p[1] * k) for p in ring]
    a = sum(x1 * y2 - x2 * y1 for (x1, y1), (x2, y2) in zip(xy, xy[1:]))
    return abs(a) / 2 / 1e4


def geom_area_ha(g):
    if not g:
        return None
    polys = g["coordinates"] if g["type"] == "MultiPolygon" else [g["coordinates"]]
    return sum(ring_area_ha(p[0]) - sum(ring_area_ha(h) for h in p[1:]) for p in polys)


def villages(st, di, te, d, key_file):
    body, err = f07.get("get_village_geometries", {"state": st, "district": di, "tehsil": te}, key_file)
    if err:
        return err
    (d / "villages.json").write_text(json.dumps(body))
    feats = body.get("data", {}).get("features", body.get("features", []))
    with open(d / "villages.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["vill_id", "vill_name", "area_ha", "lon", "lat"])
        for f in feats:
            p, g = f.get("properties", {}), f.get("geometry")
            bb = f.get("bbox")
            if not bb and g:
                pts = [c for poly in (g["coordinates"] if g["type"] == "MultiPolygon" else [g["coordinates"]])
                       for c in poly[0]]
                bb = [min(c[0] for c in pts), min(c[1] for c in pts), max(c[0] for c in pts), max(c[1] for c in pts)]
            a = geom_area_ha(g)
            w.writerow([p.get("vill_ID"), p.get("vill_name"), round(a, 2) if a is not None else "",
                        (bb[0] + bb[2]) / 2 if bb else "", (bb[1] + bb[3]) / 2 if bb else ""])
    return None


def overlaps(st, di, te, d, key_file):
    rows, off, raw = [], 0, []
    while True:
        body, err = f07.get("get_tehsil_data", {"state": st, "district": di, "tehsil": te,
                                                "data": "mws_intersect_villages", "compact": "true",
                                                "limit": 500, "offset": off}, key_file)
        if err:
            return err
        raw.append(body)
        dd = body["data"]
        for r in dd["tehsil_data"]["mws_intersect_villages"]:
            det = r.get("village_details") or {}
            for k, v in zip(det.get("keys", []), det.get("values", [])):
                rows.append([r["mws_uid"], r.get("area"), k, v.get("area_intersect")])
        pg = dd.get("pagination", {})
        if not pg.get("has_more"):
            break
        off = pg["next_offset"]
    (d / "mws_villages.json").write_text(json.dumps(raw))
    with open(d / "mws_villages.csv", "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["mws_uid", "mws_area_ha", "vill_id", "area_intersect_ha"])
        w.writerows(rows)
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--key-file", default=settings.CORE_API_KEY_FILE)
    ap.add_argument("--only", default="")
    a = ap.parse_args()
    only = {f07.norm(x) for x in a.only.split(",") if x.strip()}
    with open(f07.PILOTS, newline="") as fh:
        pilots = list(csv.DictReader(fh))
    for p in pilots:
        if only and f07.norm(p["tehsil"]) not in only:
            continue
        names, err = f07.resolve(p["state"], p["district"], p["tehsil"], a.key_file)
        if err:
            print(p["tehsil"], "resolve:", err)
            continue
        st, di, te = names
        d = OUT / st.replace(" ", "_") / f"{di}__{te}".replace("/", "-").replace(" ", "_")
        d.mkdir(parents=True, exist_ok=True)
        (d / "_names.json").write_text(json.dumps({"state": st, "district": di, "tehsil": te,
                                                   "pilot_state": p["state"], "pilot_district": p["district"]}))
        for name, fn in [("villages.csv", villages), ("mws_villages.csv", overlaps)]:
            if (d / name).exists():
                continue
            err = fn(st, di, te, d, a.key_file)
            print(f"{st}/{di}/{te} {name}: {err or 'saved'}")


if __name__ == "__main__":
    main()
