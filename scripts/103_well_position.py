"""Do open wells low in a valley keep their water longer than wells high up? A test on the wells we already hold.

WHY (2 Jan 2027). In basalt, practitioners divide a watershed into a seasonal zone up the valley, whose shallow
groundwater has drained away by late winter, and a perennial zone lower down, which still has water for a summer
crop. The balance has one shallow store per micro-watershed, so it cannot show a contrast inside one. Before giving
it an upland and a valley part, this script asks whether the observation wells show the contrast at all: if they do
not, the model should not be made to.

For every dug well of the sub-basin with a location (wells_mws_pilots.csv) and seasonal levels
(wells_levels_pilots.csv.gz; season 2 = May, season 4 = November):
  - height above the nearest stream: elevation at the well minus elevation at the nearest point of the nearest
    drainage line of Strahler order >= --order (DEM read at both points);
  - distance to that stream, its drainage area (km2), the slope at the well;
  - the well's median May depth, median November depth and median November-to-May fall (same water year).
It prints rank correlations (Spearman) of the three well measures with the four position measures, over all wells
and again after taking out each micro-watershed's mean (so that rain, rock and pumping differences between
micro-watersheds do not stand in for position), and medians by thirds of height above the stream.

    python scripts/103_well_position.py root=/mnt/act4d/core_stack_data lines=<lines.parquet> order=3 rock=basalt
Output: data/interim/well_position.csv (one row per well) and well_position_summary.txt. Reads only.
"""
import sys
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import rasterio
from scipy.stats import spearmanr

import settings

ROOT = Path(__file__).resolve().parents[1]
I = ROOT / "data" / "interim"
a = dict(x.split("=", 1) for x in sys.argv[1:])
R = Path(a.get("root", settings.ACT4D_ROOT))
ORDER = int(a.get("order", "3"))
ROCK = a.get("rock", "basalt")
DEM = Path(a.get("dem", str(R / "base_layers" / "dem" / "dem.tif")))
SLOPE = Path(a.get("slope", str(R / "base_layers" / "slope_percentage" / "slope_percentage.tif")))

w = pd.read_csv(I / "wells_mws_pilots.csv", dtype={"uid": str, "station_id": str})
w = w[w.well_type.astype(str).str.lower().str.contains("dug|open", regex=True) & w.lat.notna() & w.lon.notna()]
reg = pd.read_csv(I / "mws_regions_pilots_imd.csv", dtype={"uid": str})
rc = next(c for c in reg.columns if reg[c].astype(str).str.contains(ROCK, case=False).any())
w = w[w.uid.isin(set(reg[reg[rc].astype(str).str.contains(ROCK, case=False)].uid))]
L = pd.read_csv(I / "wells_levels_pilots.csv.gz", dtype={"station_id": str})
L["season"] = pd.to_numeric(L.season.astype(str).str[-1], errors="coerce")  # "season2" -> 2
L = L[L.season.isin([2, 4]) & L.dtw_m.notna()]
p = L.pivot_table(index=["source", "station_id", "year"], columns="season", values="dtw_m", aggfunc="median")
may = p[2].groupby(level=[0, 1]).median().rename("may_m")
nov = p[4].groupby(level=[0, 1]).median().rename("nov_m")
# November of year y to May of year y+1: the dry-season fall
q = p.reset_index()
nxt = q[["source", "station_id", "year", 2]].assign(year=lambda d: d.year - 1).rename(columns={2: "may_next"})
f = q.merge(nxt, on=["source", "station_id", "year"])
f["fall"] = f.may_next - f[4]
fall = f.dropna(subset=["fall"]).groupby(["source", "station_id"]).fall.agg(["median", "size"])
fall.columns = ["fall_m", "n_falls"]
w = w.merge(pd.concat([may, nov], axis=1).reset_index(), on=["source", "station_id"], how="left") \
     .merge(fall.reset_index(), on=["source", "station_id"], how="left")
w = w[w.may_m.notna() | w.nov_m.notna()]
# the same physical well under two sources: keep the record with more falls
w["k"] = w.lat.round(4).astype(str) + "_" + w.lon.round(4).astype(str)
w = w.sort_values("n_falls", ascending=False).drop_duplicates("k")
print(f"dug wells in {ROCK} with levels: {len(w)}; with a November-to-May fall: {int(w.fall_m.notna().sum())}", flush=True)

g = gpd.GeoDataFrame(w, geometry=gpd.points_from_xy(w.lon, w.lat), crs="EPSG:4326").to_crs("EPSG:32643")
x0, y0, x1, y1 = g.total_bounds
ln = gpd.read_parquet(a["lines"])
ln = ln[ln.strahler >= ORDER]
ln = ln.to_crs("EPSG:32643") if ln.crs is not None else ln.set_crs("EPSG:4326").to_crs("EPSG:32643")
ln = ln.cx[x0 - 5000:x1 + 5000, y0 - 5000:y1 + 5000][["strahler", "drainage_km2", "geometry"]].reset_index(drop=True)
print(f"drainage lines of order >= {ORDER} near the wells: {len(ln)}", flush=True)
j = gpd.sjoin_nearest(g, ln, how="left", distance_col="dist_stream_m")
j = j[~j.index.duplicated()]
near = ln.geometry.reindex(j.index_right.values)
pt = [ls.interpolate(ls.project(p_)) if ls is not None else None for ls, p_ in zip(near.values, j.geometry.values)]
sp = gpd.GeoSeries(pt, index=j.index, crs="EPSG:32643")


def sample(path, pts):
    with rasterio.open(path) as ds:
        q_ = pts.to_crs(ds.crs)
        v = np.array([x[0] for x in ds.sample([(p_.x, p_.y) for p_ in q_])], dtype=float)
        if ds.nodata is not None:
            v[v == ds.nodata] = np.nan
    return v


j["z_well"] = sample(DEM, j.geometry)
j["z_stream"] = sample(DEM, sp)
j["hand_m"] = j.z_well - j.z_stream
j["slope_pct"] = sample(SLOPE, j.geometry)
cols = ["source", "station_id", "uid", "lat", "lon", "well_depth_m", "may_m", "nov_m", "fall_m", "n_falls",
        "hand_m", "dist_stream_m", "drainage_km2", "strahler", "slope_pct", "z_well"]
o = pd.DataFrame(j[cols])
o.to_csv(I / "well_position.csv", index=False)

out = [f"{len(o)} dug wells in {ROCK}; streams of order >= {ORDER}; height above stream (m): median "
       f"{o.hand_m.median():.1f}, 10th-90th pct {o.hand_m.quantile(.1):.1f} to {o.hand_m.quantile(.9):.1f}; "
       f"distance to stream (m): median {o.dist_stream_m.median():.0f}"]
pos = ["hand_m", "dist_stream_m", "drainage_km2", "slope_pct"]
mea = ["may_m", "nov_m", "fall_m"]


def table(d, title):
    out.append("")
    out.append(title + " (Spearman rho, p, n)")
    for m in mea:
        row = [f"{m:8s}"]
        for c in pos:
            s = d[[m, c]].dropna()
            if len(s) < 20:
                row.append(f"{c}: n {len(s)}")
                continue
            r, pv = spearmanr(s[m], s[c])
            row.append(f"{c}: {r:+.2f} (p {pv:.3f}, n {len(s)})")
        out.append("  " + " | ".join(row))


table(o, "All wells")
n = o.groupby("uid").station_id.transform("size")
d = o[n >= 2].copy()
for c in pos + mea:
    d[c] = d[c] - d.groupby("uid")[c].transform("mean")
table(d, f"Within micro-watersheds holding two or more wells ({d.uid.nunique()} MWS, {len(d)} wells; each measure less its MWS mean)")
out.append("")
out.append("Medians by thirds of height above the stream (low, middle, high):")
t = o.dropna(subset=["hand_m"]).copy()
t["third"] = pd.qcut(t.hand_m, 3, labels=["low", "middle", "high"])
out.append(t.groupby("third", observed=True)[["hand_m", "may_m", "nov_m", "fall_m", "well_depth_m"]].median().round(2).to_string())
out.append("wells per third: " + str(t.third.value_counts().to_dict()))
(I / "well_position_summary.txt").write_text("\n".join(out))
print("\n".join(out))
