#!/usr/bin/env python
"""Ponds and tanks as a store, step 1: sort the detected water bodies and give each MWS a water volume by season.

WHY (2026-12-27, plan T3.5): the model's surface store is only a water-spread share. Evaporation and seepage are
drawn from it without a check that the water is there, and all runoff is passed to streams although part of it
fills ponds and tanks (CoRE computes runoff on non-water land only). A light pond store needs, per MWS and season,
the water held in ponds and tanks. The detected water layer (water pixels of the land-use rasters, vectorised)
holds everything that is water: ponds and tanks, but also reservoirs and rivers, which often appear as long bodies
broken by dry patches. So each polygon is first sorted:
  reservoir   it intersects a polygon of the reservoir layer, or is larger than RES_HA (storage from CWC, not here)
  river       long and narrow: its smallest enclosing rectangle is at least RIVER_ASPECT times longer than wide,
              or it fills under RIVER_FILL of that rectangle while being at least RIVER_MIN_HA (a winding channel);
              a river carries water, it is not a store
  pond/tank   the rest
The Water Bodies Census cannot give an area-to-volume relation (its capacity does not follow its area; units
mixed; 80_waterbody_census_look.py). Agreed with the user on 27 December: volume = SHAPE x water area x a typical
full depth, SHAPE = 0.5, depth from the census of Maharashtra where depth is filled for 90% of rows (tanks, ponds
and lakes 4 m; conservation structures and check dams 3 m). The detected layer has no type, so depth goes by size
(an assumption): under SMALL_HA 3 m, otherwise 4 m. A body listed in several MWS is shared equally among them.

Water area of a season = total area x the layer's share with water in that season: kharif (k), kharif and rabi
(kr), all three seasons (krz), taken for the end of K, R and Z.

Usage: python scripts/83_pond_store_inputs.py [basin=KRU] [regions=data/interim/mws_regions_pilots.csv]
         [centres=data/processed/region_kru.csv] [areas=<csv with uid, area_ha>] [out=data/interim/pond_store_KRU_mws.csv.gz]
Reads (read only): /mnt/act4d/core_stack_data/base_layers/surface_waterbodies/pan_india_waterbodies_with_mws.fgb,
                   /mnt/act4d/core_stack_data/original/pan_india/waterbodies_layers/reservoir_vector.geojson
Outputs: <out>  uid, year, season, pond_area_ha, pond_volume_m3, pond_volume_mm (over the MWS, where areas given)
         data/processed/pond_store_<basin>_classes.csv  per class: bodies, area; and per MWS the area by class
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pyogrio
import shapely

ROOT = Path(__file__).resolve().parents[1]
ARGS = dict(a.split("=", 1) for a in sys.argv[1:] if "=" in a)
BASIN = ARGS.get("basin", "KRU")
WB = "/mnt/act4d/core_stack_data/base_layers/surface_waterbodies/pan_india_waterbodies_with_mws.fgb"
RES = "/mnt/act4d/core_stack_data/original/pan_india/waterbodies_layers/reservoir_vector.geojson"
RES_HA, RIVER_ASPECT, RIVER_FILL, RIVER_MIN_HA, SMALL_HA = 500.0, 8.0, 0.25, 2.0, 1.0
SHAPE, DEPTH_SMALL, DEPTH = 0.5, 3.0, 4.0
YEARS = [f"{y % 100:02d}-{(y + 1) % 100:02d}" for y in range(2017, 2026)]


def main():
    rg = pd.read_csv(Path(ARGS.get("regions", ROOT / "data" / "interim" / "mws_regions_pilots.csv")), dtype={"uid": str})
    uids = set(rg.uid)
    c = pd.read_csv(Path(ARGS.get("centres", ROOT / "data" / "processed" / "region_kru.csv")), dtype={"uid": str})
    bbox = (c.lon.min() - 0.15, c.lat.min() - 0.15, c.lon.max() + 0.15, c.lat.max() + 0.15)
    cols = ["wb_id", "mws_uid_list", "total_area"] + [f"{p}_{y}" for y in YEARS for p in ("k", "kr", "krz")]
    info = pyogrio.read_info(WB)
    cols = [x for x in cols if x in list(info["fields"])]
    g = pyogrio.read_dataframe(WB, bbox=bbox, columns=cols)
    print(f"{len(g)} water bodies in the box of {BASIN}", flush=True)
    g["mws"] = g.mws_uid_list.astype(str).str.replace(r"[\[\]'\" ]", "", regex=True).str.split(r"[,;|]")
    g = g[g.mws.apply(lambda l: any(u in uids for u in l))].reset_index(drop=True)
    print(f"{len(g)} of them listed in an MWS of {BASIN}; total area {g.total_area.sum():,.0f} ha", flush=True)
    geom = g.geometry.values
    # reservoirs
    r = pyogrio.read_dataframe(RES, bbox=bbox, columns=[])
    tree = shapely.STRtree(r.geometry.values)
    hit = np.zeros(len(g), bool)
    hit[np.unique(tree.query(geom, predicate="intersects")[0])] = True
    is_res = hit | (g.total_area.values >= RES_HA)
    # rivers: shape of the smallest enclosing rectangle (in metres, local scale)
    lat0 = np.radians(c.lat.mean())
    sx, sy = 111320 * np.cos(lat0), 110570
    gm = shapely.transform(geom, lambda xy: xy * np.array([sx, sy]))
    rect = shapely.minimum_rotated_rectangle(gm)
    asp, fill = np.ones(len(g)), np.ones(len(g))
    for i, q in enumerate(rect):
        if q is None or q.is_empty or q.geom_type != "Polygon":
            continue
        xy = np.asarray(q.exterior.coords)
        a, b = np.hypot(*(xy[1] - xy[0])), np.hypot(*(xy[2] - xy[1]))
        lo, hi = min(a, b), max(a, b)
        asp[i] = hi / lo if lo > 0 else np.inf
        fill[i] = shapely.area(gm[i]) / (a * b) if a * b > 0 else 1.0
    is_riv = ~is_res & ((asp >= RIVER_ASPECT) | ((fill < RIVER_FILL) & (g.total_area.values >= RIVER_MIN_HA)))
    g["cls"] = np.where(is_res, "reservoir", np.where(is_riv, "river", "pond_tank"))
    s = g.groupby("cls").agg(bodies=("wb_id", "size"), area_ha=("total_area", "sum"), median_ha=("total_area", "median"))
    print(s.round(1).to_string(), flush=True)
    print("ponds and tanks by size (ha):", pd.cut(g[g.cls == "pond_tank"].total_area, [0, 0.5, 1, 5, 20, 100, 500]).value_counts().sort_index().to_dict())
    # volume per MWS, year and season
    g["n"] = g.mws.apply(len)
    e = g.explode("mws").rename(columns={"mws": "uid"})
    e = e[e.uid.isin(uids)]
    pc = e.pivot_table(index="uid", columns="cls", values="total_area", aggfunc=lambda v: v.sum()).fillna(0)  # not shared
    p = e[e.cls == "pond_tank"].copy()
    p["depth"] = np.where(p.total_area < SMALL_HA, DEPTH_SMALL, DEPTH)
    rows = []
    for y in YEARS:
        if f"k_{y}" not in p:
            continue
        for seas, col in (("K", "k"), ("R", "kr"), ("Z", "krz")):
            a = p.total_area * p[f"{col}_{y}"].fillna(0) / 100.0 / p.n
            t = pd.DataFrame(dict(uid=p.uid, pond_area_ha=a, pond_volume_m3=SHAPE * a * 1e4 * p.depth)).groupby("uid").sum()
            t["year"], t["season"] = 2000 + int(y[:2]), seas
            rows.append(t.reset_index())
    out = pd.concat(rows, ignore_index=True)
    af = ARGS.get("areas")
    if af:
        ar = pd.read_csv(af, dtype={"uid": str}).drop_duplicates("uid").set_index("uid").area_ha
        out["pond_volume_mm"] = out.pond_volume_m3 / (out.uid.map(ar) * 10)
    of = Path(ARGS.get("out", ROOT / "data" / "interim" / f"pond_store_{BASIN}_mws.csv.gz"))
    out.to_csv(of, index=False)
    pc.reset_index().to_csv(ROOT / "data" / "processed" / f"pond_store_{BASIN}_classes.csv", index=False)
    yk = out[out.season == "K"].groupby("uid").pond_volume_m3.mean()
    print(f"MWS with ponds or tanks: {out.uid.nunique()} of {len(uids)}; volume at the end of the monsoon, mean over years: "
          f"basin total {yk.sum() / 1e6:,.1f} million m3")
    if "pond_volume_mm" in out:
        m = out.pivot_table(index="uid", columns="season", values="pond_volume_mm", aggfunc="mean").reindex(sorted(uids)).fillna(0)
        print("mm over the MWS, mean over years, by season end (median, 90th pct, max):")
        for sname in ("K", "R", "Z"):
            print(f"  {sname}: {m[sname].median():.1f}  {m[sname].quantile(0.9):.1f}  {m[sname].max():.1f}")
        print("  monsoon fill less summer remainder (K - Z), a first measure of what ponds take from runoff and give up to "
              f"evaporation, seepage and use: median {(m.K - m.Z).median():.1f} mm, 90th pct {(m.K - m.Z).quantile(0.9):.1f} mm")
    print("wrote", of)


if __name__ == "__main__":
    main()
