"""Check the vector base layers on the act4d mount against what the CoRE Stack API returns for the same MWS.

The API knows which source layer and version each dataset comes from, so it is the reference: a mount layer is used
in place of the API (for basin-scale runs) only where it reproduces the API's values. Checked here, for a sample of
pilot tehsils (the API is called tehsil by tehsil; its answers are cached):

  layer (mount, under --root)                                         API dataset (get_tehsil_data / describe_basin)
  1 base_layers/Microwatershed_v2_with_details.fgb                     mws: uid set, area (ha)
  2 base_layers/basins/pan_india_basins.gpkg (sub-basin x MWS table)   mws: basin_code, sub_basin_code, watershed_code
  3 original/pan_india/hydrological_boundaries/mws_connectivity_vector.geojson
                                                                       mws_connectivity: downstream, upstream, direction
  4 base_layers/AEZ_GeoJSON.geojson (AEZ holding the MWS centroid)     agroecological (if the API has it)
  5 base_layers/SOGE/gwra_<year>.fgb (block with the largest overlap)  soge_vector: class_name, soge_dev by year

Field names of the mount layers are not assumed: each layer's fields are printed, and for 4 and 5 the field that agrees
best with the API value is reported with its agreement.

Run where both the mount and the API can be reached (e.g. WSL on the laptop):
    python3 scripts/80_check_layers_vs_api.py --root /mnt/act4d/core_stack_data [--tehsils Daund,Baramati,...] [--n 8]
The CoRE key is read from --key-file (default: .env CORE_API_KEY_FILE) and sent only to the CoRE API host.
Output: data/interim/layer_check_vs_api.csv (layer, check, n, agree_share, detail), data/interim/layer_check_vs_api.txt
        API answers cached in data/raw/core_stack/layer_check_api/<state>__<district>__<tehsil>__<data>.json
"""
import argparse
import ast
import importlib.util
import json
import re
from pathlib import Path

import numpy as np
import pandas as pd
import pyogrio

import gisutil
import settings

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("f07", ROOT / "scripts" / "07_fetch_mws_fortnight.py")
f07 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(f07)
CACHE = ROOT / "data" / "raw" / "core_stack" / "layer_check_api"
LOG = []


def say(*a):
    s = " ".join(str(x) for x in a)
    print(s, flush=True)
    LOG.append(s)


def api(st, di, te, data, key):
    CACHE.mkdir(parents=True, exist_ok=True)
    f = CACHE / f"{f07.norm(st)}__{f07.norm(di)}__{f07.norm(te)}__{data}.json"
    if f.exists():
        return json.loads(f.read_text())
    rows, off = [], 0
    while True:
        body, err = f07.get("get_tehsil_data", {"state": st, "district": di, "tehsil": te, "data": data,
                                                "compact": "true", "limit": 500, "offset": off}, key)
        if err:  # e.g. HTTP 404 when the dataset is missing for this tehsil
            say(f"  API {data} {te}: {err}")
            return {"rows": [], "time": None}
        dd = body["data"]
        rows += dd["tehsil_data"].get(data, [])
        pg = dd.get("pagination", {})
        if not pg.get("has_more"):
            break
        off = pg["next_offset"]
    f.write_text(json.dumps({"rows": rows, "time": (body["data"].get("tehsil_time") or {}).get(data)}))
    return json.loads(f.read_text())


def fields(path, layer=None):
    i = pyogrio.read_info(path, layer=layer)
    return list(i["fields"]), i["features"]


def lst(s):
    if isinstance(s, (list, tuple)):
        return sorted(str(x) for x in s)
    try:
        v = ast.literal_eval(str(s))
        return sorted(str(x) for x in v) if isinstance(v, (list, tuple)) else [str(v)]
    except (ValueError, SyntaxError):
        return [x for x in re.split(r"[,;\s]+", str(s).strip("[]")) if x]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=settings.ACT4D_ROOT)
    ap.add_argument("--key-file", default=settings.CORE_API_KEY_FILE)
    ap.add_argument("--tehsils", default="", help="comma-separated pilot tehsils (default: --n spread over states)")
    ap.add_argument("--n", type=int, default=8)
    a = ap.parse_args()
    R = Path(a.root)
    pil = pd.read_csv(ROOT / "config" / "pilot_tehsils.csv")
    if a.tehsils:
        pil = pil[pil.tehsil.isin(a.tehsils.split(","))]
    else:
        pil = pil.groupby("state", group_keys=False).head(1).head(a.n)
    say("tehsils:", ", ".join(pil.tehsil))
    out = []

    def rec(layer, check, n, agree, detail=""):
        out.append(dict(layer=layer, check=check, n=n, agree_share=None if agree is None else round(agree, 4), detail=detail))
        say(f"  [{layer}] {check}: n={n} agree={agree if agree is None else round(agree, 4)} {detail}")

    # API reference
    M, C, A, S, times = [], [], [], [], None
    for r in pil.itertuples(index=False):
        m = api(r.state, r.district, r.tehsil, "mws", a.key_file)["rows"]
        for x in m:
            x["tehsil"] = r.tehsil
        M += m
        C += api(r.state, r.district, r.tehsil, "mws_connectivity", a.key_file)["rows"]
        A += api(r.state, r.district, r.tehsil, "agroecological", a.key_file)["rows"]
        s = api(r.state, r.district, r.tehsil, "soge_vector", a.key_file)
        S += s["rows"]
        times = times or s["time"]
    M = pd.DataFrame(M).drop_duplicates("uid")
    M["uid"] = M.uid.astype(str)
    uids = sorted(M.uid)
    say(f"API: {len(M)} MWS, {len(C)} connectivity rows, {len(A)} agroecological rows, {len(S)} soge rows")

    # 1 MWS boundaries
    f1 = R / "base_layers" / "Microwatershed_v2_with_details.fgb"
    fl, nf = fields(f1)
    say(f"\n1 {f1.name}: {nf} features; fields {fl}")
    g = gisutil.read_in(f1, uids)
    g["uid"] = g.uid.astype(str)
    rec("mws_fgb", "API uids found in the layer", len(uids), g.uid.nunique() / len(uids))
    g["area_geom_ha"] = g.to_crs("EPSG:6933").area / 1e4  # equal-area
    j = M.rename(columns={c: "api_" + c for c in M.columns if c != "uid"}).merge(g.drop(columns="geometry"), on="uid")
    rel = (j.area_geom_ha - j.api_area) / j.api_area
    rec("mws_fgb", "geometry area within 1% of API area", len(j), (rel.abs() <= 0.01).mean(),
        f"median rel diff {rel.median():+.4f}")
    for c in fl:
        if re.search(r"area", c, re.I) and c in j and pd.api.types.is_numeric_dtype(j[c]):
            for scale in (1, 1e-4, 100):
                rr = (j[c] * scale - j.api_area) / j.api_area
                if (rr.abs() <= 0.01).mean() > 0.5:
                    rec("mws_fgb", f"field {c} x{scale:g} within 1% of API area", len(j), (rr.abs() <= 0.01).mean())
    for c in ("basin_code", "sub_basin_code", "watershed_code"):
        if c in j and "api_" + c in j:
            rec("mws_fgb", f"field {c} equals API", len(j), (j[c].astype(str) == j["api_" + c].astype(str)).mean())

    # 2 basin table
    f2 = R / "base_layers" / "basins" / "pan_india_basins.gpkg"
    import sqlite3
    con = sqlite3.connect(f"file:{f2}?mode=ro", uri=True)
    tabs = [x[0] for x in con.execute("select name from sqlite_master where type='table'") if not x[0].startswith(("gpkg", "rtree", "sqlite"))]
    say(f"\n2 {f2.name}: tables {tabs}")
    for t in tabs:
        cols = [x[1] for x in con.execute(f'pragma table_info("{t}")')]
        uc = next((c for c in cols if c.lower() in ("uid", "mws_id", "mws_uid")), None)
        say(f"  {t}: {cols}")
        if not uc:
            continue
        q = ",".join("'" + u + "'" for u in uids)
        b = pd.read_sql(f'select * from "{t}" where "{uc}" in ({q})', con).rename(columns={uc: "uid"})
        b["uid"] = b.uid.astype(str)
        rec("basins_gpkg", f"{t}: API uids found", len(uids), b.uid.nunique() / len(uids),
            f"rows per uid: max {b.groupby('uid').size().max() if len(b) else 0}")
        jb = M.rename(columns={c: "api_" + c for c in M.columns if c not in ("uid",)}).merge(b, on="uid")
        for api_c in ("basin_code", "sub_basin_code", "watershed_code"):
            best = None
            for c in b.columns:
                if c == "uid" or c.startswith("api_"):
                    continue
                v = jb[c].astype(str).str.strip().str.lstrip("0").str.upper()
                w = jb["api_" + api_c].astype(str).str.strip().str.lstrip("0").str.upper()
                share = (v == w).mean() if len(jb) else 0
                if best is None or share > best[1]:
                    best = (c, share)
            if best:
                rec("basins_gpkg", f"{t}: {api_c} best field {best[0]}", len(jb), best[1])
    con.close()

    # 3 connectivity
    f3 = R / "original" / "pan_india" / "hydrological_boundaries" / "mws_connectivity_vector.geojson"
    fl, nf = fields(f3)
    say(f"\n3 {f3.name}: {nf} features; fields {fl}")
    cv = gisutil.read_in(f3, uids, read_geometry=False)
    cv["uid"] = cv.uid.astype(str)
    Cd = pd.DataFrame(C)
    Cd["uid"] = Cd.uid.astype(str)
    Cd = Cd.rename(columns={c: "api_" + c for c in Cd.columns if c != "uid"})
    jc = Cd.merge(cv, on="uid")
    rec("connectivity", "API uids found", len(Cd), cv.uid.nunique() / max(len(Cd), 1))
    dn = next((c for c in fl if re.search(r"down", c, re.I)), None)
    up = next((c for c in fl if re.search(r"up", c, re.I)), None)
    di = next((c for c in fl if re.search(r"dir", c, re.I)), None)
    if dn:
        rec("connectivity", f"downstream ({dn}) equals API", len(jc),
            (jc[dn].astype(str) == jc["api_downstream_mws"].astype(str)).mean())
    if up:
        rec("connectivity", f"upstream set ({up}) equals API", len(jc),
            np.mean([lst(p) == lst(q) for p, q in zip(jc[up], jc["api_upstream_mws"])]))
    if di:
        rec("connectivity", f"direction ({di}) equals API", len(jc),
            (pd.to_numeric(jc[di], errors="coerce") == pd.to_numeric(jc["api_direction"], errors="coerce")).mean())

    # 4 AEZ
    f4 = R / "base_layers" / "AEZ_GeoJSON.geojson"
    fl, nf = fields(f4)
    say(f"\n4 {f4.name}: {nf} features; fields {fl}")
    if not A:
        rec("aez", "API agroecological rows", 0, None, "the API returned no agroecological rows for these tehsils")
    else:
        Ad = pd.json_normalize(A)
        say(f"  API agroecological columns: {list(Ad.columns)}")
        idc = next(c for c in Ad.columns if c.endswith("uid"))
        Ad["uid"] = Ad[idc].astype(str)
        Ad = Ad.rename(columns={c: "api_" + c for c in Ad.columns if c != "uid"})
        aez = pyogrio.read_dataframe(f4).to_crs(g.crs)
        pts = g[["uid", "geometry"]].copy()
        pts["geometry"] = pts.representative_point()
        hit = pts.sjoin(aez, how="left", predicate="within").drop_duplicates("uid")
        ja = Ad.merge(hit.drop(columns="geometry"), on="uid")
        for ac in [c for c in Ad.columns if c != "uid" and not c.endswith("uid")]:
            best = max(((c, (ja[c].astype(str).str.lower() == ja[ac].astype(str).str.lower()).mean()) for c in fl if c in ja),
                       key=lambda x: x[1], default=None)
            if best:
                rec("aez", f"API {ac}: best field {best[0]}", len(ja), best[1])

    # 5 SOGE blocks
    Sd = pd.DataFrame([{"uid": str(r["metadata"]["uid"]), **{k: v for k, v in r["annual"].items()}} for r in S])
    say(f"\n5 SOGE: API years {times}")
    for k, year in enumerate(times or []):
        f5 = R / "base_layers" / "SOGE" / f"gwra_{year}.fgb"
        if not f5.exists():
            rec("soge", f"{year}: layer gwra_{year}.fgb", 0, None, "not on the mount")
            continue
        fl, nf = fields(f5)
        if k == 0 or year == times[-1]:
            say(f"  gwra_{year}.fgb: {nf} blocks; fields {fl}")
        bbox = tuple(g.to_crs(pyogrio.read_info(f5)["crs"] or "EPSG:4326").total_bounds)
        bl = pyogrio.read_dataframe(f5, bbox=bbox).to_crs("EPSG:6933")
        bl["geometry"] = bl.geometry.make_valid()
        bl["bidx"] = bl.index
        ov = g[["uid", "geometry"]].to_crs("EPSG:6933").overlay(bl, how="intersection", keep_geom_type=True)
        ov["a"] = ov.area
        top = ov.sort_values("a").drop_duplicates("uid", keep="last")
        api_y = Sd[["uid"]].assign(cls=[v[k] if isinstance(v, list) and k < len(v) else None for v in Sd.class_name],
                                   dev=[v[k] if isinstance(v, list) and k < len(v) else None for v in Sd.soge_dev])
        js = api_y.merge(top, on="uid")
        num = [c for c in fl if pd.api.types.is_numeric_dtype(js.get(c, pd.Series(dtype=object)))]
        best_n = max(((c, (np.abs(pd.to_numeric(js[c], errors="coerce") - pd.to_numeric(js.dev, errors="coerce")) <= 0.5).mean())
                      for c in num), key=lambda x: x[1], default=(None, 0))
        txt = [c for c in fl if c not in num]
        nrm = lambda s: s.astype(str).str.lower().str.replace(r"[^a-z]", "", regex=True)
        best_c = max(((c, (nrm(js[c]) == nrm(js.cls)).mean()) for c in txt if c in js), key=lambda x: x[1], default=(None, 0))
        rec("soge", f"{year}: stage % best field {best_n[0]} (within 0.5)", len(js), best_n[1])
        rec("soge", f"{year}: category best field {best_c[0]}", len(js), best_c[1])

    pd.DataFrame(out).to_csv(ROOT / "data" / "interim" / "layer_check_vs_api.csv", index=False)
    (ROOT / "data" / "interim" / "layer_check_vs_api.txt").write_text("\n".join(LOG) + "\n")
    say("\nwritten data/interim/layer_check_vs_api.csv and .txt")


if __name__ == "__main__":
    main()
