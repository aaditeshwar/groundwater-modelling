"""Seasonal and perennial groundwater zones from what is grown, pilot for one sub-basin (user, 2 Jan 2027).

The idea (basalt field practice): up the valley the shallow groundwater drains away after the monsoon, so land there
is cropped in the kharif only ("seasonal" zone, where recharge happens); lower down the water is still within reach in
winter and summer, so land there carries rabi or summer crops or plantations ("perennial" zone, where groundwater
discharges); steep and ridge land sheds the rain ("high runoff"). Cropping through the dry season is also possible
on water brought from outside the local groundwater (canals, tanks, reservoirs, big rivers): such land is set aside,
because it says nothing about the groundwater under it. Borewells are a confounder that this script does NOT remove:
deep pumping can keep land green anywhere.

Rules per 10 m pixel, from the nine land-use years 2017-18 to 2025-26 (CoRE Stack LULC v4):
  cropped    : class 8 (single kharif), 9 (single non-kharif), 10 (double), 11 (triple) or 13 (plantation) in at least
               MOST of the years (default 5 of 9)
  perennial  : cropped, and class 9, 10, 11 or 13 in at least MOST years          -> zone 4
  seasonal   : cropped, and class 9, 10, 11 or 13 in at most FEW years (default 2) -> zone 2
  mixed      : cropped, neither of the two                                         -> zone 3
  set aside  : cropped, but within reach of outside water (see below)              -> zone 5
  high runoff: not cropped, and landform steep slope or ridge, or slope above SLOPE % (default 15) -> zone 1
  other      : not cropped, not high runoff (forest, scrub, built-up, water on flat land) -> zone 6
Outside water (all distances are first guesses, given as arguments): a canal within canal_m (1000 m; no command
areas are mapped), a water body of at least wb_ha (1 ha) within wb_m (200 m), one of at least big_ha (50 ha) within
big_m (1000 m), a stream of Strahler order >= river_order (5) within river_m (500 m).

Outputs (data/interim of <root>):
  zones_pilot_<sub>.tif          the zone of every 10 m pixel (uint8, 0 = outside the sub-basin)
  zones_pilot_<sub>_coarse.tif   every 10th pixel, for drawing
  zones_pilot_<sub>_mws.csv      per MWS: pixels by zone, share of perennial in the cropped land that is not set aside,
                                 mean distance to drainage, share in valley landforms and mean sink depth of the
                                 seasonal and of the perennial pixels
  zones_pilot_<sub>_check.txt    (a) is perennial land lower down than seasonal land? (b) idea 2: does the fitted
                                 model put shallower water, late in the dry season, under MWS with more perennial land?

Usage: python scripts/104_zones_pilot.py <root> sub=bhu run=BHU_B10_3 [bl=<base_layers>] [lines=<lines.parquet>]
           [most=5 few=2 slope=15 canal_m=1000 wb_ha=1 wb_m=200 big_ha=50 big_m=1000 river_order=5 river_m=500 procs=10 tag=_near]
"""
import sys
from multiprocessing import Pool
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import rasterio
from rasterio import features
from rasterio.enums import Resampling
from rasterio.vrt import WarpedVRT
from rasterio.windows import Window
from rasterio.windows import bounds as wbounds
from rasterio.windows import from_bounds
from rasterio.windows import transform as wtransform
from scipy.stats import spearmanr
from shapely import STRtree

YEARS = [f"{y}_{y + 1}" for y in range(2017, 2026)]
CROP, DRY = (8, 9, 10, 11, 13), (9, 10, 11, 13)
VALLEY, STEEP = (1, 2, 4, 9), (3, 7, 8, 10, 11)  # landform groups of the backend's terrain_clusters.py
G = {}


def load_vectors(kw, bl, lines, box, m):
    utm = m.estimate_utm_crs()
    parts = []
    c = gpd.read_file(bl / "canal" / "canal.fgb", bbox=box)
    if len(c):
        parts.append(c.to_crs(utm).buffer(float(kw["canal_m"])))
    w = gpd.read_file(bl / "surface_waterbodies" / "pan_india_waterbodies_with_mws.fgb", bbox=box, columns=["area_ored"])
    w = w[w.area_ored >= float(kw["wb_ha"])].to_crs(utm)
    big = w.area_ored >= float(kw["big_ha"])
    parts += [w[~big].buffer(float(kw["wb_m"])), w[big].buffer(float(kw["big_m"]))]
    if lines and Path(lines).exists():
        ln = gpd.read_parquet(lines)
        if ln.crs is None:
            ln = ln.set_crs(4326)
        ln = ln.cx[box[0] - 0.05:box[2] + 0.05, box[1] - 0.05:box[3] + 0.05]
        G["streams"] = np.array(ln[ln.strahler >= int(kw["dist_order"])].geometry.values)
        ln = ln[ln.strahler >= int(kw["river_order"])]
        parts.append(ln.to_crs(utm).buffer(float(kw["river_m"])))
    else:
        print("no drainage lines: big rivers are not set aside", flush=True)
    out = gpd.GeoSeries(pd.concat(parts), crs=utm).to_crs(4326)
    out = out[~out.is_empty & out.notna()]
    print(f"{len(m)} MWS; outside water: {len(c)} canals, {int((~big).sum())} small and {int(big.sum())} big water bodies, "
          f"{len(parts[-1])} shapes in the last group (river reaches if lines were found)", flush=True)
    return np.array(out.values)


def landform(tr, h, w, bb):
    """the 11-class landform raster (CoRE Stack, topographic position index on SRTM) comes as four tiles: those that
    touch the window are read and laid over each other"""
    out = np.zeros((h, w), "uint8")
    for path, (x0, y0, x1, y1) in G["landform"]:
        if x1 <= bb[0] or x0 >= bb[2] or y1 <= bb[1] or y0 >= bb[3]:
            continue
        a = warped(path, tr, h, w, Resampling.nearest)
        out = np.where(out == 0, a, out)
    return out


def stream_distance(win, tr, h, w, halo=256):
    """metres to the nearest drainage line of order >= dist_order, measured here from the lines themselves (2 Jan 2027:
    the pan-India 'distance to nearest drainage' raster is the distance to the nearest drainage UPSTREAM, by design,
    and so gives over 1 km where lines lie 100-200 m apart; here the stream the land drains towards is wanted). The lines are burnt into the window plus a halo of 256 pixels and the distance is taken on the
    grid; beyond the halo (about 2.5 km) the distance is capped. One pixel is 8.983e-5 degrees: about 9.9 m north-south
    and 9.9 m x cos(latitude) east-west, allowed for by the sampling of the transform."""
    from scipy.ndimage import distance_transform_edt
    from shapely.geometry import box as sbox
    if G.get("stree") is None:
        return np.full((h, w), np.nan, "float32")
    H, W = h + 2 * halo, w + 2 * halo
    tr2 = tr * tr.translation(-halo, -halo)
    x0, y1 = tr2 * (0, 0)
    x1, y0 = tr2 * (W, H)
    ix = G["stree"].query(sbox(x0, y0, x1, y1))
    if len(ix) == 0:
        return np.full((h, w), halo * 9.9, "float32")
    m = features.rasterize((G["streams"][i] for i in ix), out_shape=(H, W), transform=tr2, fill=0, dtype="uint8", all_touched=True)
    lat = 0.5 * (y0 + y1)
    dy = abs(tr.e) * 110574.0
    dx = abs(tr.a) * 111320.0 * np.cos(np.radians(lat))
    d = distance_transform_edt(m == 0, sampling=(dy, dx))
    return d[halo:halo + h, halo:halo + w].astype("float32")


def warped(path, tr, h, w, how):
    with rasterio.open(path) as src, WarpedVRT(src, crs="EPSG:4326", transform=tr, width=w, height=h, resampling=how) as v:
        return v.read(1)


def tile(win):
    kw, bl = G["kw"], G["bl"]
    h, w = int(win.height), int(win.width)
    with rasterio.open(bl / "lulc" / f"lulc_v4_{YEARS[0]}.tif") as src:
        tr = wtransform(win, src.transform)
        bb = wbounds(win, src.transform)
    from shapely.geometry import box as sbox
    tb = sbox(*bb)
    mi = G["mtree"].query(tb)
    if len(mi) == 0:
        return win, None, None
    ids = features.rasterize(((G["mgeom"][i], int(G["midx"][i])) for i in mi), out_shape=(h, w), transform=tr, fill=0, dtype="uint16")
    if not ids.any():
        return win, None, None
    ncrop = np.zeros((h, w), "uint8")
    ndry = np.zeros((h, w), "uint8")
    for y in YEARS:
        with rasterio.open(bl / "lulc" / f"lulc_v4_{y}.tif") as src:
            a = src.read(1, window=win)
        ncrop += np.isin(a, CROP)
        ndry += np.isin(a, DRY)
    most, few = int(kw["most"]), int(kw["few"])
    crop = ncrop >= most
    slope = warped(bl / "slope_percentage" / "slope_percentage.tif", tr, h, w, Resampling.bilinear)
    land = landform(tr, h, w, bb)
    dist = stream_distance(win, tr, h, w)
    sink = warped(bl / "Pan_India_natural_depression.tif", tr, h, w, Resampling.bilinear)
    wi = G["wtree"].query(tb)
    aside = features.rasterize((G["wgeom"][i] for i in wi), out_shape=(h, w), transform=tr, fill=0, dtype="uint8").astype(bool) \
        if len(wi) else np.zeros((h, w), bool)
    z = np.full((h, w), 6, "uint8")
    z[~crop & (np.isin(land, STEEP) | (slope > float(kw["slope"])))] = 1
    z[crop] = 3
    z[crop & (ndry <= few)] = 2
    z[crop & (ndry >= most)] = 4
    z[crop & aside] = 5
    z[ids == 0] = 0
    n = len(G["midx"]) + 1
    f = ids.ravel().astype(np.int64)
    zr = z.ravel()
    tab = {"n%d" % k: np.bincount(f[zr == k], minlength=n) for k in range(1, 7)}
    valley = np.isin(land, VALLEY).ravel()
    for k, nm in ((2, "seas"), (4, "per")):
        s = zr == k
        tab[f"dist_{nm}"] = np.bincount(f[s], weights=dist.ravel()[s], minlength=n)
        tab[f"valley_{nm}"] = np.bincount(f[s & valley], minlength=n)
        tab[f"sink_{nm}"] = np.bincount(f[s], weights=np.clip(sink.ravel()[s], 0, None), minlength=n)
        tab[f"slope_{nm}"] = np.bincount(f[s], weights=slope.ravel()[s], minlength=n)
    # years of dry-season cropping on the cropped land not set aside, for a sensitivity look at MOST and FEW
    s = np.isin(zr, (2, 3, 4))
    tab["dry_years"] = np.bincount(f[s], weights=ndry.ravel()[s], minlength=n)
    return win, z, tab


def main():
    """one sub-basin (sub=, run=), or several in turn: jobs=kru:KRU_F1_3:04,tau:TAU_U4_3:13 takes each sub-basin from its
    clone <root>/gw-<sub> (or <root>/../gw-<sub> when <root> is itself a clone) with the drainage lines of that basin code"""
    root = Path(sys.argv[1]).resolve()
    args = dict(a.split("=", 1) for a in sys.argv[2:])
    if "jobs" not in args:
        return run_one(root, args)
    base = root if (root / "gw-kru").exists() else root.parent
    for j in args["jobs"].split(","):
        sb, run, code = j.split(":")
        a = {k: v for k, v in args.items() if k != "jobs"}
        a.update(sub=sb, run=run)
        a.setdefault("lines", str(base.parent.parent / "useful-water-datasets" / "out" / "assets" / "drainage_lines" / f"basin_{code}" / "lines.parquet"))
        print(f"==== {sb} ({run}), drainage lines of basin {code}", flush=True)
        G.clear()
        try:
            run_one(base / f"gw-{sb}", a)
        except Exception as e:  # one sub-basin failing must not stop the rest
            import traceback
            traceback.print_exc()
            print(f"==== {sb} FAILED: {e}", flush=True)


def run_one(root, args):
    kw = dict(most=5, few=2, slope=15, canal_m=1000, wb_ha=1, wb_m=200, big_ha=50, big_m=1000, river_order=5, river_m=500, dist_order=3, procs=10,
              bl="/mnt/act4d/core_stack_data/base_layers", lines=str(root.parent.parent.parent / "useful-water-datasets" / "out" / "assets" / "drainage_lines" / "basin_04" / "lines.parquet"))
    kw.update(args)
    sub, run = kw["sub"], kw["run"]
    tag = kw.get("tag", "")  # added to the output names, so that a run with other distances or year rules keeps the adopted files
    bl = Path(kw["bl"])
    I = root / "data" / "interim"
    rp = root / "gw-var" / run / "data" / "processed"
    if not rp.exists():
        rp = root.parent / "gw-var" / run / "data" / "processed"
    mod = pd.read_csv(rp / "jointw_pilots_mws.csv.gz", dtype={"uid": str})
    uids = set(mod.uid)
    with rasterio.open(bl / "lulc" / f"lulc_v4_{YEARS[0]}.tif") as src:
        prof, T0 = src.profile, src.transform
    m = gpd.read_file(bl / "Microwatershed_v2_with_details.fgb", columns=["uid"])
    m = m[m.uid.astype(str).isin(uids)].reset_index(drop=True)
    m["idx"] = np.arange(1, len(m) + 1)
    box = tuple(m.total_bounds)
    water = load_vectors(kw, bl, kw["lines"], box, m)
    # the SRTM-derived landform tiles (user, 2 Jan 2027: keep to the SRTM copy; a FABDEM copy also exists)
    ld = Path(kw.get("landform_dir") or "/mnt/act4d/core_stack_data/original/pan_india/terrain/terrain_srtm_raster_terrain_raster_(srtm)")
    lf = []
    for f in sorted(ld.glob("*.tif")):
        with rasterio.open(f) as src:
            lf.append((f, tuple(src.bounds)))
    print(f"landform tiles: {len(lf)} in {ld.name}", flush=True)
    G.update(kw=kw, bl=bl, landform=lf, mgeom=np.array(m.geometry.values), midx=m.idx.values, mtree=STRtree(m.geometry.values),
             wgeom=water, wtree=STRtree(water), stree=STRtree(G["streams"]) if G.get("streams") is not None else None)
    full = from_bounds(*box, transform=T0).round_offsets().round_lengths()
    c0, r0, W, H = int(full.col_off), int(full.row_off), int(full.width), int(full.height)
    tr_full = wtransform(full, T0)
    S = 2048
    wins = [Window(c0 + c, r0 + r, min(S, W - c), min(S, H - r)) for r in range(0, H, S) for c in range(0, W, S)]
    print(f"grid {W} x {H} pixels, {len(wins)} tiles, {kw['procs']} processes", flush=True)
    p = dict(driver="GTiff", dtype="uint8", count=1, width=W, height=H, crs="EPSG:4326", transform=tr_full, nodata=0,
             compress="deflate", tiled=True, blockxsize=512, blockysize=512, BIGTIFF="IF_SAFER")
    tabs = None
    step = 10
    coarse = np.zeros((len(range(0, H, step)), len(range(0, W, step))), "uint8")
    with rasterio.open(I / f"zones_pilot_{sub}{tag}.tif", "w", **p) as dst, Pool(int(kw["procs"])) as pool:
        for k, (win, z, tab) in enumerate(pool.imap_unordered(tile, wins)):
            if z is None:
                continue
            r, c = int(win.row_off) - r0, int(win.col_off) - c0
            dst.write(z, 1, window=Window(c, r, win.width, win.height))
            rr, cc = (-r) % step, (-c) % step
            sl = z[rr::step, cc::step]
            coarse[(r + rr) // step:(r + rr) // step + sl.shape[0], (c + cc) // step:(c + cc) // step + sl.shape[1]] = sl
            tabs = tab if tabs is None else {q: tabs[q] + tab[q] for q in tab}
            if k % 20 == 0:
                print(f"  tile {k + 1} of {len(wins)}", flush=True)
    pc = dict(p, width=coarse.shape[1], height=coarse.shape[0], transform=tr_full * tr_full.scale(step, step))
    with rasterio.open(I / f"zones_pilot_{sub}{tag}_coarse.tif", "w", **pc) as dst:
        dst.write(coarse, 1)
    t = pd.DataFrame({q: v[1:] for q, v in tabs.items()})
    t.insert(0, "uid", m.uid.astype(str).values)
    t["pixels"] = t[[f"n{k}" for k in range(1, 7)]].sum(axis=1)
    own = t.n2 + t.n3 + t.n4
    t["share_perennial"] = t.n4 / own.where(own > 0)
    t["share_seasonal"] = t.n2 / own.where(own > 0)
    t["dry_years_mean"] = t.dry_years / own.where(own > 0)
    t["share_cropped"] = (own + t.n5) / t.pixels
    t["share_aside"] = t.n5 / (own + t.n5).where((own + t.n5) > 0)
    t["share_runoff"] = t.n1 / t.pixels
    for nm, k in (("seas", "n2"), ("per", "n4")):
        for q in ("dist", "valley", "sink", "slope"):
            t[f"{q}_{nm}"] = t[f"{q}_{nm}"] / t[k].where(t[k] > 0)
    t.round(4).to_csv(I / f"zones_pilot_{sub}{tag}_mws.csv", index=False)

    L = [f"Zones pilot, {sub}, model run {run}; rules: most {kw['most']} of 9 years, few {kw['few']}, slope {kw['slope']}%, "
         f"canal {kw['canal_m']} m, water bodies {kw['wb_ha']} ha / {kw['wb_m']} m and {kw['big_ha']} ha / {kw['big_m']} m, "
         f"rivers of order {kw['river_order']} / {kw['river_m']} m; distance to streams of order {kw['dist_order']} or more, from the lines", ""]
    tot = t[[f"n{k}" for k in range(1, 7)]].sum()
    nm = {1: "high runoff", 2: "seasonal (kharif only)", 3: "mixed", 4: "perennial (dry-season crops)", 5: "cropped, set aside (outside water)", 6: "other"}
    L.append("Share of the sub-basin by zone:")
    L += [f"  {nm[k]:38s} {100 * tot[f'n{k}'] / tot.sum():5.1f} %" for k in range(1, 7)]
    ok = t[(t.n2 >= 200) & (t.n4 >= 200)]
    L += ["", f"(a) Is perennial land lower down than seasonal land? Within the same MWS ({len(ok)} MWS with at least 2 ha of each):"]
    for q, lab in (("dist", f"distance to the nearest stream of order {kw['dist_order']} or more, m"), ("valley", "share on valley landforms"), ("sink", "sink depth"), ("slope", "slope, %")):
        d = ok[f"{q}_per"] - ok[f"{q}_seas"]
        L.append(f"  {lab:44s} perennial {ok[f'{q}_per'].median():8.3f}  seasonal {ok[f'{q}_seas'].median():8.3f}  "
                 f"perennial lower in {100 * (d < 0).mean():.0f}% of MWS")
    # (b) idea 2: the fitted model's shallow water level late in the dry season against the share of perennial land
    piv = mod.pivot_table(index="uid", columns="season", values="dtw1", aggfunc="mean")
    x = t.set_index("uid").join(piv.rename(columns={"K": "dtw_oct", "R": "dtw_feb", "Z": "dtw_may"}))
    x["fall"] = x.dtw_may - x.dtw_oct
    x["pump"] = mod.groupby("uid")[["W1", "W2"]].sum().sum(axis=1) / mod.year.nunique()
    reg = rp / "map_depth.csv"
    if reg.exists():
        x = x.join(pd.read_csv(reg, dtype={"uid": str}).drop_duplicates("uid").set_index("uid")[["region"]])
    else:
        x["region"] = "all"
    use = x[(x.share_cropped >= 0.2) & (x.share_aside <= 0.5) & x.share_perennial.notna()]
    L += ["", f"(b) Model ({run}) against the share of perennial land; {len(use)} of {len(x)} MWS (at least 20% cropped, at most half of it set aside).",
          "    Spearman rho; 'within' = after taking out each region's mean (rock x rain band). Expected if the zones show the",
          "    groundwater: more perennial land with SHALLOWER water in February and May (negative rho) and a smaller fall.",
          "    Pumping is shared out by satellite ET in the model, so its row is partly by construction."]
    for q, lab in (("dtw_oct", "depth end of monsoon"), ("dtw_feb", "depth end of winter"), ("dtw_may", "depth end of summer"),
                   ("fall", "fall, monsoon end to summer end"), ("pump", "pumping, mm a year")):
        u = use[["share_perennial", q, "region"]].dropna()
        r1 = spearmanr(u.share_perennial, u[q])
        dm = u[["share_perennial", q]] - u.groupby("region")[["share_perennial", q]].transform("mean")
        r2 = spearmanr(dm.share_perennial, dm[q])
        L.append(f"  {lab:34s} rho {r1.statistic:+.2f} (p {r1.pvalue:.1g})   within {r2.statistic:+.2f} (p {r2.pvalue:.1g})   n {len(u)}")
    L += ["", "    By quarter of MWS on the share of perennial land (medians):"]
    use = use.assign(q4=pd.qcut(use.share_perennial, 4, labels=False, duplicates="drop"))
    g = use.groupby("q4")[["share_perennial", "share_aside", "dtw_oct", "dtw_feb", "dtw_may", "fall", "pump"]].median().round(2)
    L += ["    " + ln for ln in g.to_string().split("\n")]
    (I / f"zones_pilot_{sub}{tag}_check.txt").write_text("\n".join(L) + "\n")
    print("\n".join(L), flush=True)


if __name__ == "__main__":
    main()
