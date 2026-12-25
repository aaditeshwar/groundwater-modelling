"""Seasonal water spread per MWS from CoRE's waterbody layer on the mount, by class (river, canal, drainage line,
other), for the A8 loss terms (plan A8, 25 Dec). Replaces the slow API fetch (08) for the spread; 08's replies, where
fetched, check the classes.

Why the mount: the API takes about a minute per tehsil (576 in the Krishna); the layer on the mount
(base_layers/surface_waterbodies/pan_india_waterbodies_with_mws.fgb, 7.7 M waterbodies) gives the same areas and
seasonal shares (checked on 549 waterbodies in Athni, all 9 years), read by bounding box in minutes. It lacks the
API's waterbody_type and on_drainage_line, which the API takes from CoRE's canal and river layers (all canal and river
codes in the Athni replies are found in base_layers/canal/canal.fgb and base_layers/river/river.fgb); here they are
rebuilt by overlay:
  river     the waterbody intersects a river polygon (river.fgb)
  canal     not river, and within 30 m of a canal line (canal.fgb)
  drainage  neither, and crossed by a drainage line (--lines: the repaired lines of useful-water-datasets, with
            Strahler order; CoRE computed its flag on its original lines, so a few differ by design)
  other     the rest (tanks and ponds off the network)
A waterbody touching several MWS is split among them by the share of its area inside each (one river polygon in
Athni covers 62,550 ha and hundreds of MWS, so an equal split would misplace its water).
Seasonal spread: K = area x k/100, R = area x kr/100, Z = area x krz/100 (water present through that season); the
year columns 17-18 ... 25-26 are water years 2017 ... 2025.

Usage: python scripts/08b_waterbodies_mount.py --uids config/local/ALL_uids.txt [--lines PATH/lines.parquet]
       [--check data/raw/core_stack/waterbodies]
Output: data/interim/waterbodies_mount.csv.gz   one row per waterbody: wb_id, cls, river, canal, drainage,
                                                max_strahler, area_ored_ha, n_mws
        data/interim/waterbody_spread_mws.csv.gz  uid, water_year, season, cls, spread_ha
"""
import argparse
import json
import time
from pathlib import Path

import numpy as np
import pandas as pd

import settings

ROOT = Path(__file__).resolve().parents[1]
I = ROOT / "data" / "interim"


def log(m):
    print(time.strftime("%H:%M:%S"), m, flush=True)


def main():
    import geopandas as gpd
    import pyogrio
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=settings.ACT4D_ROOT)
    ap.add_argument("--uids", required=True, help="MWS of the basin (one uid per line)")
    ap.add_argument("--lines", default="", help="repaired drainage lines (GeoParquet with strahler)")
    ap.add_argument("--check", default="", help="folder of 08's API replies, to compare classes")
    a = ap.parse_args()
    base = Path(a.root) / "base_layers"
    uids = set(Path(a.uids).read_text().split())
    log("MWS polygons")
    mws = pyogrio.read_dataframe(base / "Microwatershed_v2_with_details.fgb", columns=["uid"])
    mws = mws[mws.uid.isin(uids)][["uid", "geometry"]].reset_index(drop=True)
    bbox = tuple(mws.total_bounds)
    log(f"{len(mws)} MWS; bbox {np.round(bbox, 2).tolist()}")
    wbf = base / "surface_waterbodies" / "pan_india_waterbodies_with_mws.fgb"
    W = pyogrio.read_dataframe(wbf, bbox=bbox)
    W["uids"] = W.mws_uid_list.fillna("").str.split("|")
    W = W[W.uids.apply(lambda u: any(x in uids for x in u))].reset_index(drop=True)
    log(f"{len(W)} waterbodies touch the basin's MWS")
    # classes by overlay
    riv = pyogrio.read_dataframe(base / "river" / "river.fgb", bbox=bbox, columns=["objectid"])
    can = pyogrio.read_dataframe(base / "canal" / "canal.fgb", bbox=bbox, columns=["cancode"])
    g = W[["wb_id", "geometry"]].copy()
    W["river"] = W.wb_id.isin(gpd.sjoin(g, riv, predicate="intersects").wb_id)
    canb = can.to_crs(32643).buffer(30).to_crs(4326)
    W["canal"] = W.wb_id.isin(gpd.sjoin(g, gpd.GeoDataFrame(geometry=canb), predicate="intersects").wb_id)
    W["drainage"], W["max_strahler"] = False, np.nan
    if a.lines:
        L = gpd.read_parquet(a.lines, columns=["strahler", "geometry"])
        L = L.cx[bbox[0]:bbox[2], bbox[1]:bbox[3]]
        j = gpd.sjoin(g, L, predicate="intersects")
        ms = j.groupby("wb_id").strahler.max()
        W["drainage"] = W.wb_id.isin(ms.index)
        W["max_strahler"] = W.wb_id.map(ms)
    W["cls"] = np.select([W.river, W.canal, W.drainage], ["river", "canal", "drainage"], "other")
    log("classes: " + json.dumps(W.cls.value_counts().to_dict()))
    # share of each waterbody's area inside each MWS (overlay only where it touches several)
    W["n_mws"] = W.uids.str.len()
    one = W[W.n_mws <= 1]
    sh = [pd.DataFrame({"wb_id": one.wb_id, "uid": one.uids.str[0], "share": 1.0})]
    multi = W[W.n_mws > 1][["wb_id", "geometry"]].to_crs(32643)
    if len(multi):
        ov = gpd.overlay(multi, mws.to_crs(32643), how="intersection", keep_geom_type=True)
        ov["a"] = ov.area
        ov["share"] = ov.a / ov.groupby("wb_id").a.transform("sum")
        sh.append(ov[["wb_id", "uid", "share"]])
    S = pd.concat(sh)
    S = S[S.uid.isin(uids)]
    log(f"{len(multi)} waterbodies split among MWS by area")
    # seasonal spread per MWS
    out = []
    for c in [c for c in W.columns if c.startswith("area_") and c[5:7].isdigit()]:
        tag = c[5:]  # "17-18"
        wy = 2000 + int(tag[:2])
        for se, col in (("K", f"k_{tag}"), ("R", f"kr_{tag}"), ("Z", f"krz_{tag}")):
            if col not in W:
                continue
            x = pd.DataFrame({"wb_id": W.wb_id, "cls": W.cls,
                              "spread": W[c].fillna(0) * W[col].fillna(0) / 100.0}).merge(S, on="wb_id")
            x["spread_ha"] = x.spread * x.share
            y = x.groupby(["uid", "cls"]).spread_ha.sum().reset_index()
            y["water_year"], y["season"] = wy, se
            out.append(y)
    P = pd.concat(out)[["uid", "water_year", "season", "cls", "spread_ha"]]
    P.to_csv(I / "waterbody_spread_mws.csv.gz", index=False)
    W.drop(columns=["geometry", "uids"])[["wb_id", "cls", "river", "canal", "drainage", "max_strahler",
                                          "area_ored", "n_mws"]].to_csv(I / "waterbodies_mount.csv.gz", index=False)
    log(f"spread for {P.uid.nunique()} MWS, years {P.water_year.min()}-{P.water_year.max()}; written "
        f"waterbody_spread_mws.csv.gz")
    if a.check:
        rows = []
        for f in Path(a.check).glob("*/*.json"):
            for w in json.loads(f.read_text()).get("data", []):
                m = w.get("metadata", {})
                rows.append(dict(wb_id=m.get("wb_id"), api_type=m.get("waterbody_type"),
                                 api_drain=m.get("on_drainage_line"), api_order=m.get("max_stream_order")))
        if rows:
            C = pd.DataFrame(rows).drop_duplicates("wb_id").merge(W[["wb_id", "cls", "max_strahler"]], on="wb_id")
            C["api_cls"] = np.select([C.api_type == "river", C.api_type == "canal",
                                      C.api_drain.fillna(0).astype(float) > 0], ["river", "canal", "drainage"], "other")
            log(f"check against {len(C)} API waterbodies: classes agree {np.mean(C.cls == C.api_cls):.1%}")
            print(pd.crosstab(C.api_cls, C.cls).to_string(), flush=True)


if __name__ == "__main__":
    main()
