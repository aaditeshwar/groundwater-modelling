#!/usr/bin/env python
"""A village and the micro-watersheds (MWS) it lies in, with the water account of each: data for a clickable map.

Why (2026-12-27): the model keeps its accounts per MWS; the village sheet (57) carries them to a village by overlap
area. People should be able to see both: the village's boundary laid over the MWS it touches, and, on clicking an
MWS, that MWS's own account. One JSON per run holds, for each village asked for, its outline, the outlines of the MWS
it intersects, and for the village and each MWS the same account in mm a year (mean over the water years):
  where the rain goes     rain = runoff + recharge + held in the soil (used by crops and plants)
  the groundwater account in: recharge from rain, other inflow (canals, tanks, return flow, stream and tank seepage,
                          sideways inflow); out: irrigation pumping, homes and animals, trees, industry, drainage to
                          streams, sideways outflow; change in storage; and what is left over (quick spill at a full
                          store, and rounding), so that the bars close
and the change in storage of each year. The village's values are those of its sheet (57: MWS depths by overlap area,
homes and animals from its own census counts); an MWS's values are the model's own, homes and animals included as
attributed to the MWS by village area shares (67).

Usage: python scripts/57c_village_mws_view.py <tehsil> <run processed dir> vills=<id>[,<id>...] | mws=<uid>
       [out=data/processed/village_mws_view_<tehsil>.json]
       mws=<uid> takes every village that has at least 5% of its area in that MWS.
Inputs: data/raw/core_stack/villages/*/*__<tehsil>/{villages.json, mws_villages.csv, villages.csv},
        data/processed/village_balance_<tehsil>.csv (57, same run), the MWS polygons on the mount (read only).
"""
import importlib.util
import json
import sys
from pathlib import Path

import pandas as pd
import pyogrio
from shapely.geometry import mapping, shape

import gisutil
import settings

ROOT = Path(__file__).resolve().parents[1]
ARGS = dict(a.split("=", 1) for a in sys.argv[3:] if "=" in a)
TEHSIL, RUN = sys.argv[1], Path(sys.argv[2])
spec = importlib.util.spec_from_file_location("v57", ROOT / "scripts" / "57_village_balance.py")
v57 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(v57)
TOL = 0.0002  # degrees, about 20 m: enough for a map a few hundred pixels wide


def geo(g):
    """simplified outline as lists of [lon, lat] rings (outer rings only)"""
    g = g.simplify(TOL, preserve_topology=True)
    polys = [g] if g.geom_type == "Polygon" else list(g.geoms)
    return [[[round(x, 5), round(y, 5)] for x, y in p.exterior.coords] for p in polys if not p.is_empty]


COLS = ["P", "Q", "recharge", "in_sources", "in_stream", "in_ponds", "in_return", "in_lat", "irr1", "irr2",
        "homes_animals", "trees", "industry", "drainage", "lat_out", "spill", "leakage", "dS1", "dS2", "change"]


def account(y):
    """y: yearly sums in mm (index = water year) -> the account: means over the years, and every term year by year.
    Every flow of the model's groundwater balance is named (2026-12-27: sideways flow, the two stores and the leakage
    between them, the parts of 'other inflow', spill and tree uptake were missing or lumped)."""
    m = y.mean()
    inn = dict(rain_recharge=m.recharge, canals_tanks_structures=m.in_sources, stream_seepage=m.in_stream,
               pond_seepage=m.in_ponds, irrigation_return=m.in_return, from_neighbours=m.in_lat)
    out = dict(drainage=m.drainage, irrigation_shallow=m.irr1, irrigation_deep=m.irr2, homes_animals=m.homes_animals,
               industry=m.industry, trees=m.trees, to_neighbours=m.lat_out, spill=m.spill)
    left = sum(inn.values()) - sum(out.values()) - m.change
    r = lambda d: {k: round(float(v), 1) for k, v in d.items()}  # noqa: E731
    return dict(rain=round(float(m.P), 1), runoff=round(float(m.Q), 1), recharge=round(float(m.recharge), 1),
                soil=round(float(m.P - m.Q - m.recharge), 1), gw_in=r(inn), gw_out=r(out),
                stores=r(dict(shallow_change=m.dS1, deep_change=m.dS2, leakage=m.leakage)),
                change=round(float(m.change), 1), left_over=round(float(left), 1),
                by_year={c: [round(float(v), 1) for v in y[c].values] for c in COLS},
                years=[int(k) for k in y.index])


def main():
    vdir = next((ROOT / "data" / "raw" / "core_stack" / "villages").glob(f"*/*__{TEHSIL.replace(' ', '_')}"))
    ov = pd.read_csv(vdir / "mws_villages.csv", dtype={"mws_uid": str}).rename(columns={"mws_uid": "uid"})
    ov = ov[ov.vill_id > 0].drop_duplicates(["uid", "vill_id"])
    vl = pd.read_csv(vdir / "villages.csv").drop_duplicates("vill_id").set_index("vill_id")
    if "vills" in ARGS:
        vills = [int(v) for v in ARGS["vills"].split(",")]
    else:
        tot = ov.groupby("vill_id").area_intersect_ha.sum()
        o = ov[ov.uid == ARGS["mws"]].set_index("vill_id").area_intersect_ha
        vills = [int(v) for v in o.index if o[v] / tot[v] >= 0.05]
    feats = {}
    for f in json.loads((vdir / "villages.json").read_text())["data"]["features"]:
        feats.setdefault(int(f["properties"]["vill_ID"]), shape(f["geometry"]))  # ids repeat: the first is kept
    T = v57.mws_terms(RUN)
    lat = T.lateral + (T.lateral2 if "lateral2" in T else 0.0)
    T["in_sources"], T["in_stream"], T["in_ponds"], T["in_return"] = T.other_recharge, T.channel, T.seepage, T["return"]
    T["in_lat"], T["lat_out"] = lat.clip(lower=0), (-lat).clip(lower=0)
    T["irr1"], T["irr2"], T["trees"], T["drainage"] = T.W1, T.W2, T.tree_gw, T.discharge
    T["spill"] = T.spill if "spill" in T else 0.0
    T["leakage"] = T.leakage if "leakage" in T else 0.0
    T["change"] = T.dS1 + T.dS2
    cols = COLS
    sheet = pd.read_csv(ROOT / "data" / "processed" / f"village_balance_{TEHSIL}.csv")
    uids = sorted(set(ov[ov.vill_id.isin(vills)].uid))
    if not uids:  # an empty list makes the SQL "uid IN ()", which the driver refuses with no hint of the cause
        sys.exit(f"57c: no village of {TEHSIL} overlaps MWS {ARGS.get('mws')} by 5% or more "
                 f"({int((ov.uid == ARGS.get('mws')).sum())} rows for it in mws_villages.csv): wrong tehsil for this MWS, or pass vills=")
    mp = pyogrio.read_dataframe(Path(settings.ACT4D_ROOT) / "base_layers" / "Microwatershed_v2_with_details.fgb",
                                where=gisutil.where_in(uids), columns=["uid"]).to_crs(4326).set_index("uid")
    area = ov.drop_duplicates("uid").set_index("uid").mws_area_ha
    mws = {}
    for u in uids:
        y = T[T.uid == u].groupby("year")[cols].sum()
        if y.empty or u not in mp.index:
            continue
        mws[u] = dict(area_ha=round(float(area[u]), 1), outline=geo(mp.geometry[u]), account=account(y))
    out = dict(tehsil=TEHSIL, run=RUN.parents[1].name, mws=mws, villages={})
    for v in vills:
        s = sheet[sheet.vill_id == v]
        if s.empty or v not in feats:
            continue
        a10 = s.area_intersect_ha.iloc[0] * 10.0
        pc = ov[(ov.vill_id == v) & ov.uid.isin(mws)]
        y = sum(T[T.uid == r_.uid].groupby("year")[cols].sum() * r_.area_intersect_ha for r_ in pc.itertuples()) \
            / pc.area_intersect_ha.sum()
        sv = s.groupby("year")[["gw_out_homes_animals", "gw_change"]].sum() / a10  # the village's own people and animals
        y["homes_animals"], y["change"] = sv.gw_out_homes_animals.reindex(y.index).values, sv.gw_change.reindex(y.index).values
        o = ov[ov.vill_id == v]
        out["villages"][str(v)] = dict(
            name=str(vl.vill_name.get(v, v)), area_ha=round(float(vl.area_ha.get(v, a10 / 10)), 1),
            outline=geo(feats[v]), account=account(y),
            pieces=[dict(uid=r.uid, ha=round(float(r.area_intersect_ha), 1)) for r in
                    o.sort_values("area_intersect_ha", ascending=False).itertuples() if r.uid in mws])
    f = Path(ARGS.get("out", ROOT / "data" / "processed" / f"village_mws_view_{TEHSIL}.json"))
    f.write_text(json.dumps(out, separators=(",", ":")))
    print(f"{len(out['villages'])} villages, {len(mws)} MWS -> {f} ({f.stat().st_size / 1e3:.0f} kB)")
    for v, d in out["villages"].items():
        print(v, d["name"], d["area_ha"], "ha;", ", ".join(f"{p['uid']} {p['ha']} ha" for p in d["pieces"]))


if __name__ == "__main__":
    main()
