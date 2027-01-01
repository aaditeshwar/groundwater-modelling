#!/usr/bin/env python
"""Per-MWS maps for the use-cases, from a saved KRU run (plan A3).

Usage: python scripts/97_maps.py <run folder> layer=drought|room|headroom|retain|depth (one per call: room switches SHALLOW_BOTTOM on) [out=<tag>] [mws=<uid>] [SWITCH=value ...]

Layers
  drought  U3.1 drought sensitivity. Two replays for every MWS at once: the years 2017-20, then each MWS's own driest
           kharif twice in a row (drought) or its own most normal kharif twice (reference); local=0: one pair for the basin. The score is
           how much deeper the water table is in May after the second drought year than after the second normal
           year (m), for the shallow store (dug wells) and the deep store (borewells; hard rock only). WHY: the
           question a Gram Panchayat asks is "how badly do our wells suffer in a two-year drought", and the answer
           depends on the MWS's own aquifer, pumping and position on the drainage, which only a replay of the
           whole basin gives (upstream MWS send less water in a drought too).
  room     Storage room (A2b, WELL Labs Jalna). One replay of 2017-24 with SHALLOW_BOTTOM=1: at the end of each
           monsoon the room left in the weathered zone (room1, mm = Sy1 x (depth to water - d0) down to the bottom),
           its median over the years and the share of years it is full (< 10 mm). WHY: recharge works add water only
           where the aquifer has room after the monsoon; where it fills in most years, works add little and the
           answer is on the demand side (crops, pumping). Hard rock only; alluvium has no bottom in the model.

  headroom U5.1 borewell headroom, method A. New borewells pumping BORE m3/day (25) for 60 rabi and 60 summer days
           (as 96 U5) are added at many MWS at once, in batches whose members neither touch nor share a neighbour
           or a drainage link (greedy colouring of the adjacency and drainage graph, distance 2), so one MWS's new
           bores do not reach another's deep store in the same replay. Each batch is replayed for 5, 10, 20, ..., 640
           bores over two cycles of 2017-24 (no downstream routing: the stream change of a member reaches none of the
           others); the headroom is the most bores with an extra decline of the May level of at most 0.1 m/yr over
           the last cycle, and a May level on average at most 1 m deeper (depth_limit=) over it; counted up to the first
           count that fails. Each MWS is tested alone (neighbours get no bores), so headrooms do not add up. WHY: "how many more borewells can this MWS take" is asked of every MWS, and a full replay
           per MWS and bore count would take days; the batches give the same answer where effects stay local.

  retain   U6.1 where recharge works can add storage (2026-12-26; replaces "room" for that question). ADD mm (10) of
           extra recharge is put into the shallow store of every MWS each monsoon, in the batches of the headroom
           layer, for the years 2017-24, and compared with the same years without it. Of the water added, the share
           that cannot enter because the store is at the surface (rejected), the share that drains to the stream,
           and the rest, which stays in the ground or is drawn by wells (retained). WHY: the first "room" map called
           a store full when its level stood above the depth from which it drains (d0), a fitted parameter, so the
           map followed the fit (96% "full" on E8t, 83% on E7t, with the same share of stores at the surface). What a
           community needs is what happens to the water its works would add, and that can be asked of the model
           directly. With mws=<uid> a figure for that MWS is drawn too (fig_retain_<uid>.png).
  depth    U1 for the basin: the median May depth to water 2017-24, open wells and borewells.

Outputs (in the run folder): data/processed/map_<layer>[_<tag>].csv (one row per MWS, values and class) and
figures/map_<layer>[_<tag>].png (MWS centroids coloured by class).
"""
import importlib.util
import json
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

T0 = time.time()
ROOT = Path(__file__).resolve().parents[1]
ARGS = dict(a.split("=", 1) for a in sys.argv[2:] if "=" in a)
RUN = Path(sys.argv[1])
LAYER = ARGS.get("layer", "drought")
TAG = f"_{ARGS['out']}" if "out" in ARGS else ""
_sw = RUN / "switches.json"
if _sw.exists():
    for k, v in json.loads(_sw.read_text()).items():
        ARGS.setdefault(k, v)
if LAYER == "room":
    ARGS["SHALLOW_BOTTOM"] = "1"  # needed for room1; it changes only pumping below the bottom, not the fit (E6b1b)
sys.argv = [sys.argv[0], str(RUN), "mws=auto", "cycles=1"] + [f"{k}={v}" for k, v in ARGS.items() if k.isupper()]
spec = importlib.util.spec_from_file_location("s95", ROOT / "scripts" / "95_scenarios.py")
s95 = importlib.util.module_from_spec(spec)
sys.modules["s95"] = s95
spec.loader.exec_module(s95)
YEARS0 = s95.YEARS0
P_OUT = RUN / "data" / "processed"
FIG = RUN / "figures"


def log(msg):
    print(f"[{time.time() - T0:6.0f} s] {msg}", flush=True)


def centroids(D):
    for f in (ROOT / "data" / "interim" / "mws_centroids_pilots.csv",
              ROOT / "data" / "interim" / "mws_centroids_neighbours.csv"):
        if f.exists():
            c = pd.read_csv(f, dtype={"uid": str}).drop_duplicates("uid").set_index("uid")
            if c.index.isin(D.uids).mean() > 0.9:
                return c.reindex(D.uids)[["lon", "lat"]]
    log("no centroid table covers the run's MWS: maps skipped, CSVs written")
    return None


def draw(xy, cls, order, colors, title, path, panels):
    """one panel per column in panels: MWS centroids coloured by class, a legend with the count in each class"""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams.update({"font.size": 9, "axes.titlesize": 9, "legend.fontsize": 8, "xtick.labelsize": 7,
                         "ytick.labelsize": 7, "axes.spines.top": False, "axes.spines.right": False})
    fig, axs = plt.subplots(1, len(panels), figsize=(3.6 * len(panels), 4.2), squeeze=False, layout="constrained")
    for ax, (col, sub) in zip(axs[0], panels):
        c = cls[col]
        ax.scatter(xy.lon, xy.lat, s=1.2, c="#DDDDDD", linewidths=0, rasterized=True)
        handles = []
        for k, colr in zip(order, colors):
            m = (c == k).values
            h = ax.scatter(xy.lon[m], xy.lat[m], s=1.6, c=colr, linewidths=0, rasterized=True,
                           label=f"{k} ({m.sum():,})")
            handles.append(h)
        ax.set_title(sub, loc="left")
        ax.set_aspect(1 / np.cos(np.deg2rad(np.nanmean(xy.lat))))
        ax.set_xlabel("longitude (°E)")
        ax.set_ylabel("latitude (°N)")
        lg = ax.legend(handles=handles, loc="upper left", bbox_to_anchor=(0, -0.16), frameon=False, markerscale=5,
                       ncols=1, handletextpad=0.2)
        lg.set_title(None)
    import textwrap
    # wrapped to the width of the panels: a one-line title ran far past a single map, and the picture was then shrunk
    # or cut in the document; placed above the panel titles, which it overlapped
    wrapped = "\n".join(textwrap.wrap(title, 62 * len(fig.axes)))
    fig.suptitle(wrapped, x=0.01, y=1.03, ha="left", va="bottom", fontsize=9)
    FIG.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=300, bbox_inches="tight")
    plt.close(fig)
    log(f"map written: {path}")



def one_store(D):
    """MWS of rock run with one store (SINGLE_STORE): open wells and borewells read the same water table there"""
    return np.asarray(getattr(D, "single", np.zeros(len(D.uids), bool)), bool)


def aquifer_label(D):
    return np.where(one_store(D), "rock_one_store", D.cls)

def bins(x, edges, labels):
    x = pd.Series(np.asarray(x, dtype=float))
    return pd.cut(x, edges, labels=labels, right=False).astype(object).where(np.isfinite(x), "no data").values


PUMPING = {"W", "W1", "W2"}


def layer_drought(D, p, xy):
    # skip_years=2017 (31 Dec 2026, default off until the published basins are redone): years not to be chosen as
    # the drought or the normal year. WHY: the fortnightly inputs start on 1 July 2017, so the 2017 kharif lacks
    # June and its ratio to normal is too low; it was chosen as "driest" for 10-66% of MWS in five of six basins.
    SKIP = [YEARS0.index(int(y)) for y in ARGS.get("skip_years", "").split(",") if y.strip() and int(y) in YEARS0]
    KP = np.array(D.kratio, dtype=float)   # a copy used only to choose the years: D.kratio also sets each year's pumping (PUMP_YEAR)
    if SKIP:
        KP[:, SKIP] = np.nan
        log(f"skip_years: {[YEARS0[k] for k in SKIP]} cannot be the drought or the normal year")
    kr = np.nanmedian(KP, axis=0)
    dry, mid = int(np.nanargmin(kr)), int(np.nanargmin(np.abs(kr - 1.0)))
    before = [YEARS0.index(y) for y in (2017, 2018, 2019, 2020) if y in YEARS0]
    log(f"driest kharif {YEARS0[dry]} (basin median {kr[dry]:.2f} of normal), reference {YEARS0[mid]} "
        f"({kr[mid]:.2f}); replays of {len(before) + 2} years")
    last = len(before) + 1
    # only the kharif differs: the drought year keeps its June-October inputs but takes the normal year's
    # November-May inputs (rain, ET, pumping), so a wetter or drier dry season in the drought year does not count
    # as drought (first version: 27% of MWS came out shallower after the drought, from more March-May recharge in
    # 2023 than in 2024)
    # local=1 (2026-12-28): the drought and the normal year are chosen for each MWS from its own kharif rain (driest
    # of the years, and the one nearest its own normal), not one pair for the basin. WHY: with the basin's pair
    # (2023, 2024) about 290 MWS came out shallower after the "drought": there 2023 was hardly a drought (rain
    # recharge 0.78-0.86 of 2024 at the median against 0.63 elsewhere; in 28-42% of them 2023 had more recharge than
    # 2024), and for 62% of all MWS the year of lowest recharge is 2018. Each MWS's own two years are copied into
    # the basin's two year slots before the replays, and put back after.
    LOCAL = ARGS.get("local", "1") == "1"  # default since 2026-12-28 (local=0: one pair of years for the basin)
    saved_all, dry_i, mid_i = {}, None, None
    if LOCAL:
        kra = np.where(np.isfinite(KP), KP, np.nan)
        dry_i = np.where(np.isfinite(kra).any(axis=1), np.nanargmin(np.where(np.isfinite(kra), kra, np.inf), axis=1), dry)
        mid_i = np.where(np.isfinite(kra).any(axis=1), np.nanargmin(np.where(np.isfinite(kra), np.abs(kra - 1.0), np.inf), axis=1), mid)
        rows = np.arange(D.n)
        for name, v in s95.year_arrays(D).items():
            saved_all[name] = v.copy()
            vd, vm = v[rows, dry_i].copy(), v[rows, mid_i].copy()
            v[:, dry], v[:, mid] = vd, vm
        log("local=1: drought and normal year per MWS; driest year, share of MWS: "
            + ", ".join(f"{YEARS0[k]} {100 * (dry_i == k).mean():.0f}%" for k in sorted(set(dry_i.tolist())))
            + f"; own kharif ratio in the drought year, median {np.nanmedian(kra[rows, dry_i]):.2f} (basin pair: {np.nanmedian(kra[:, dry]):.2f})")
    saved = {}
    for name, v in s95.year_arrays(D).items():
        if v.ndim == 3 and v.shape[2] == 3:
            saved[name] = v[:, dry].copy()
            # pumping (W, W1, W2) from the normal year in every season: the map shows what the rain does,
            # not CoRE's lower 2023 kharif pumping (which cut the leakage to the deep store at some MWS)
            v[:, dry, 0 if name in PUMPING else 1:] = v[:, mid, 0 if name in PUMPING else 1:]
    log("seasonal inputs with the kharif from the drought year, rabi and summer from the normal year: "
        + ", ".join(sorted(saved)))
    log("yearly inputs kept from the drought year: "
        + ", ".join(sorted(k for k, v in s95.year_arrays(D).items() if v.ndim == 2)))
    zz = {}
    for case, seq in (("drought", before + [dry, dry]), ("normal", before + [mid, mid])):
        t = s95.simulate_seq(D, p, seq)
        zz[case] = t[(t.step == last) & (t.season == "Z")].set_index("uid").reindex(D.uids)
        log(f"{case} replay done")
    for name, v0 in saved.items():
        getattr(D, name)[:, dry] = v0
    for name, v0 in saved_all.items():
        s95.year_arrays(D)[name][...] = v0
    hr = np.asarray(getattr(D, "two", D.cls == "hard_rock"), bool)  # two stores (hard rock; alluvium too under ALLUVIUM_TWO): borewells read and draw from the deeper one
    d1 = (zz["drought"].dtw1 - zz["normal"].dtw1).values
    one = one_store(D)  # one-store rock: borewells read the same level as open wells
    d2 = np.where(hr, (zz["drought"].dtw2 - zz["normal"].dtw2).values, np.where(one, d1, np.nan))
    out = pd.DataFrame(dict(uid=D.uids, region=D.region, aquifer=aquifer_label(D),
                            drought_year=[YEARS0[k] for k in dry_i] if LOCAL else YEARS0[dry],
                            normal_year=[YEARS0[k] for k in mid_i] if LOCAL else YEARS0[mid], may_dtw1_drought=zz["drought"].dtw1.values,
                            may_dtw1_normal=zz["normal"].dtw1.values, extra_drop_shallow_m=d1,
                            may_dtw2_drought=np.where(hr, zz["drought"].dtw2.values, np.where(one, zz["drought"].dtw1.values, np.nan)),
                            may_dtw2_normal=np.where(hr, zz["normal"].dtw2.values, np.where(one, zz["normal"].dtw1.values, np.nan)), extra_drop_deep_m=d2))
    edges, labels = [-np.inf, -0.1, 0.5, 1, 2, 4, np.inf], ["shallower", "< 0.5 m", "0.5-1 m", "1-2 m", "2-4 m", "> 4 m"]
    out["class_shallow"] = bins(d1, edges, labels)
    out["class_deep"] = bins(d2, edges, labels)
    f = P_OUT / f"map_drought{TAG}.csv"
    out.to_csv(f, index=False)
    log(f"{f}: {len(out)} MWS; extra drop shallow median {np.nanmedian(d1):.2f} m (p10 {np.nanpercentile(d1, 10):.2f}, "
        f"p90 {np.nanpercentile(d1, 90):.2f}); deep median {np.nanmedian(d2):.2f} m "
        f"(p10 {np.nanpercentile(d2, 10):.2f}, p90 {np.nanpercentile(d2, 90):.2f})")
    for c in ("class_shallow", "class_deep"):
        log(f"{c}: " + ", ".join(f"{k} {v}" for k, v in out[c].value_counts().reindex(labels + ['no data']).fillna(0)
                                 .astype(int).items()))
    if xy is not None:
        draw(xy, out.set_index("uid"), labels, ["#a1d99b", "#c6dbef", "#6baed6", "#2171b5", "#e6550d", "#7f2704"],
             ("U3.1 drought sensitivity: extra fall of the May water table after two kharifs as dry as each "
              "micro-watershed's own driest of 2017-24, against two as its own most normal year" if LOCAL else
              f"U3.1 drought sensitivity: extra fall of the May water table after two kharifs as dry as "
              f"{YEARS0[dry]} against two as {YEARS0[mid]} (rest of the year as {YEARS0[mid]})"), FIG / f"map_drought{TAG}.png",
             [("class_shallow", "Shallow store (dug wells)"), ("class_deep", "Borewells (one-store rock: as open wells)" if one_store(D).any() else "Deep store (borewells, hard rock)")])


def layer_room(D, p, xy):
    once = list(range(len(YEARS0)))
    t = s95.simulate_seq(D, p, once)
    log("baseline replay with the shallow-store bottom done")
    if "room1" not in t:
        sys.exit("room1 missing from the replay: SHALLOW_BOTTOM not active in 49_balance_pilots.py")
    k = t[t.season == "K"]
    g = k.groupby("uid")
    out = pd.DataFrame(dict(room1_median_mm=g.room1.median(), room1_p25_mm=g.room1.quantile(0.25),
                            room1_p75_mm=g.room1.quantile(0.75), bucket1_mm=g.bucket1.median(),
                            share_years_full=g.room1.apply(lambda r: float((r < 10).mean()) if r.notna().any()
                                                           else np.nan))).reindex(D.uids)
    out.insert(0, "aquifer", aquifer_label(D))
    out.insert(0, "region", D.region)
    full, room = out.share_years_full.values, out.room1_median_mm.values
    cls = np.where(one_store(D), "not estimated (one store)", "no data (alluvium)").astype(object)
    ok = np.isfinite(full)
    cls[ok & (full >= 0.5)] = "full most years: demand side"
    cls[ok & (full < 0.5) & (room < 50)] = "little room (< 50 mm)"
    cls[ok & (full < 0.5) & (room >= 50) & (room < 150)] = "some room (50-150 mm)"
    cls[ok & (full < 0.5) & (room >= 150)] = "room (>= 150 mm): supply side"
    out["class"] = cls
    out = out.reset_index().rename(columns={"index": "uid"})
    f = P_OUT / f"map_room{TAG}.csv"
    out.to_csv(f, index=False)
    log(f"{f}: {ok.sum()} hard-rock MWS; median room after the monsoon {np.nanmedian(room):.0f} mm, bucket "
        f"{np.nanmedian(out.bucket1_mm):.0f} mm; full in >= half the years: {np.mean(full[ok] >= 0.5):.1%}")
    labels = ["full most years: demand side", "little room (< 50 mm)", "some room (50-150 mm)",
              "room (>= 150 mm): supply side"]
    log("classes: " + ", ".join(f"{k} {v}" for k, v in pd.Series(cls).value_counts().items()))
    if xy is not None:
        draw(xy, out.set_index("uid"), labels, ["#7f2704", "#e6550d", "#6baed6", "#08519c"],
             "Room left in the weathered zone at the end of the monsoon (median 2017-24) and how often it is full",
             FIG / f"map_room{TAG}.png", [("class", "Hard-rock MWS (alluvium and one-store rock grey)")])


def colour_batches(D):
    """greedy distance-2 colouring of the graph of lateral neighbours and drainage links: MWS of one colour are
    neither neighbours nor share a neighbour"""
    nb = [set() for _ in range(D.n)]
    for a, b in zip(D.ia, D.ib):
        nb[a].add(b)
        nb[b].add(a)
    for a, b in getattr(D, "down_of", {}).items():
        nb[a].add(b)
        nb[b].add(a)
    col = np.full(D.n, -1)
    for i in np.argsort([-len(x) for x in nb]):
        near = set(nb[i])
        for j in nb[i]:
            near |= nb[j]
        used = {col[j] for j in near if col[j] >= 0}
        c = 0
        while c in used:
            c += 1
        col[i] = c
    return col


def layer_headroom(D, p, xy):
    m3d, dR, dZ = float(ARGS.get("m3_day", 25)), float(ARGS.get("days_R", 60)), float(ARGS.get("days_Z", 60))
    tries = [int(x) for x in ARGS.get("tries", "5,10,20,40,80,160,320,640").split(",")]
    lim = float(ARGS.get("limit", 0.1))
    cyc = list(range(len(YEARS0))) * int(ARGS.get("cycles", 2))
    last = list(range(len(cyc) - len(YEARS0), len(cyc)))
    col = colour_batches(D)
    nc = int(col.max()) + 1
    log(f"{nc} batches (median {int(np.median(np.bincount(col)))} MWS each); {len(tries)} bore counts; "
        f"{nc * len(tries) + 1} replays of {len(cyc)} years")
    hr = np.asarray(getattr(D, "two", D.cls == "hard_rock"), bool)  # two stores (hard rock; alluvium too under ALLUVIUM_TWO): borewells read and draw from the deeper one
    dcol = np.where(hr, "dtw2", "dtw1")
    base = s95.simulate_seq(D, p, cyc)

    def slopes(t):
        """trend (m/yr) and mean (m) of the May level over the last cycle, per MWS"""
        z = t[(t.season == "Z") & t.step.isin(last)]
        v = np.where(hr[None, :], z.pivot(index="step", columns="uid", values="dtw2").reindex(columns=D.uids).values,
                     z.pivot(index="step", columns="uid", values="dtw1").reindex(columns=D.uids).values)
        x = np.array(last, float) - np.mean(last)
        return (x[:, None] * (v - v.mean(axis=0))).sum(axis=0) / (x ** 2).sum(), v.mean(axis=0)

    s0, m0 = slopes(base)
    dlim = float(ARGS.get("depth_limit", 1.0))
    res = np.full((D.n, len(tries)), np.nan)
    dep = np.full((D.n, len(tries)), np.nan)
    for c in range(nc):
        mem = col == c
        for k, nbr in enumerate(tries):
            mm = nbr * m3d / (D.area * 1e4) * 1000  # mm over each MWS per day of pumping
            e = np.zeros((D.n, 3))
            e[mem, 1], e[mem, 2] = (mm * dR)[mem], (mm * dZ)[mem]
            e1, e2 = np.where(hr[:, None], 0.0, e), np.where(hr[:, None], e, 0.0)
            t = s95.simulate_seq(D, p, cyc, e1, e2)
            sl_, mn_ = slopes(t)
            res[mem, k], dep[mem, k] = (sl_ - s0)[mem], (mn_ - m0)[mem]
            if np.all((res[mem, k] > lim) | (dep[mem, k] > dlim)):
                break  # every member is past the limit: more bores only fall faster
        log(f"batch {c + 1}/{nc} ({mem.sum()} MWS) done")
    # headroom: the most bores before the first count that fails either test (a lasting extra decline above lim, or
    # a May level more than depth_limit deeper on average over the last cycle, which would dry existing wells even
    # if it then levels off)
    ok = (res <= lim) & (dep <= dlim)
    first_bad = np.where((~ok).any(axis=1), (~ok).argmax(axis=1), len(tries))
    head = np.array([tries[f - 1] if f > 0 else 0 for f in first_bad])
    out = pd.DataFrame(dict(uid=D.uids, region=D.region, aquifer=aquifer_label(D), area_ha=D.area, batch=col,
                            headroom_bores=head, headroom_bores_per_100ha=head / D.area * 100,
                            at_top=first_bad == len(tries),
                            **{f"extra_decline_{n}": res[:, k] for k, n in enumerate(tries)},
                            **{f"extra_may_depth_{n}": dep[:, k] for k, n in enumerate(tries)}))
    labels = ["0", "5-10", "20-40", "80-160", "320 or more"]  # at_top: passed the largest count tried
    out["class"] = pd.cut(out.headroom_bores, [-1, 0, 10, 40, 160, np.inf], labels=labels).astype(str)
    f = P_OUT / f"map_headroom{TAG}.csv"
    out.to_csv(f, index=False)
    log(f"{f}: headroom median {np.median(head):.0f} bores ({np.median(out.headroom_bores_per_100ha):.1f} per 100 ha); "
        + ", ".join(f"{k} {v}" for k, v in out["class"].value_counts().reindex(labels).fillna(0).astype(int).items()))
    if xy is not None:
        draw(xy, out.set_index("uid"), labels, ["#7f2704", "#e6550d", "#fdae6b", "#6baed6", "#08519c"],
             f"U5.1 borewell headroom: new bores of {m3d:.0f} m3/day for {dR:.0f} rabi and {dZ:.0f} summer days with "
             f"no lasting extra decline (<= {lim} m/yr) and May level at most {dlim:g} m deeper", FIG / f"map_headroom{TAG}.png",
             [("class", "New borewells an MWS can take")])


def layer_retain(D, p, xy):
    add = float(ARGS.get("add_mm", 10))
    seq = list(range(len(YEARS0)))
    col = colour_batches(D)
    nc = int(col.max()) + 1
    base = s95.simulate_seq(D, p, seq)
    for c_ in ("discharge", "spill"):
        if c_ not in base:
            base[c_] = 0.0
    hr = np.asarray(getattr(D, "two", D.cls == "hard_rock"), bool)  # two stores (hard rock; alluvium too under ALLUVIUM_TWO): borewells read and draw from the deeper one

    def per_uid(t, c_):
        return t.groupby("uid")[c_].sum().reindex(D.uids).values

    def may(t, c_):
        z = t[t.season == "Z"]
        return z.groupby("uid")[c_].mean().reindex(D.uids).values

    b_dis, b_sp = per_uid(base, "discharge"), per_uid(base, "spill")
    b_m1, b_m2 = may(base, "dtw1"), may(base, "dtw2")
    drained, rejected = np.full(D.n, np.nan), np.full(D.n, np.nan)
    rise1, rise2 = np.full(D.n, np.nan), np.full(D.n, np.nan)
    for c in range(nc):
        mem = col == c
        e = np.zeros((D.n, 3))
        e[mem, 0] = -add  # a negative draw from the shallow store in the kharif = recharge
        t = s95.simulate_seq(D, p, seq, e, None)
        for c_ in ("discharge", "spill"):
            if c_ not in t:
                t[c_] = 0.0
        tot = add * len(seq)
        drained[mem] = ((per_uid(t, "discharge") - b_dis) / tot)[mem]
        rejected[mem] = ((per_uid(t, "spill") - b_sp) / tot)[mem]
        rise1[mem], rise2[mem] = (b_m1 - may(t, "dtw1"))[mem], (b_m2 - may(t, "dtw2"))[mem]
        log(f"batch {c + 1}/{nc} ({mem.sum()} MWS) done")
    drained, rejected = np.clip(drained, 0, 1), np.clip(rejected, 0, 1)
    retained = np.clip(1 - drained - rejected, 0, 1)
    out = pd.DataFrame(dict(uid=D.uids, region=D.region, aquifer=aquifer_label(D), area_ha=D.area, batch=col,
                            share_retained=retained, share_to_stream=drained, share_rejected=rejected,
                            may_rise_open_wells_m=rise1, may_rise_borewells_m=np.where(hr, rise2, np.where(one_store(D), rise1, np.nan))))
    labels = ["under a quarter stays", "a quarter to a half stays", "a half to three quarters stays",
              "over three quarters stays"]
    out["class"] = pd.cut(out.share_retained, [-0.01, 0.25, 0.5, 0.75, 1.01], labels=labels).astype(str)
    f = P_OUT / f"map_retain{TAG}.csv"
    out.round(4).to_csv(f, index=False)
    log(f"{f}: of {add:g} mm added each monsoon, median share retained {np.nanmedian(retained):.0%}, to the stream "
        f"{np.nanmedian(drained):.0%}, rejected at the surface {np.nanmedian(rejected):.0%}; hard rock retained "
        f"{np.nanmedian(retained[hr]):.0%}; median May rise open wells {np.nanmedian(rise1):.3f} m; "
        + ", ".join(f"{k} {v}" for k, v in out["class"].value_counts().reindex(labels).fillna(0).astype(int).items()))
    if xy is not None:
        draw(xy, out.set_index("uid"), labels, ["#7f2704", "#e6550d", "#6baed6", "#08519c"],
             f"U6.1 where recharge works can add storage: of {add:g} mm of extra recharge each monsoon, the share "
             f"that stays in the ground over 2017-24 (the rest drains to the stream or cannot enter)",
             FIG / f"map_retain{TAG}.png", [("class", "Share of added recharge that stays")])
    u = ARGS.get("mws")
    if u and u in set(D.uids):
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        r = out.set_index("uid").loc[u]
        fig, ax = plt.subplots(figsize=(6.5, 1.9), layout="constrained")
        parts = [("stays in the ground", r.share_retained, "#08519c"),
                 ("flows out to the stream", r.share_to_stream, "#6baed6"),
                 ("cannot enter: ground full", r.share_rejected, "#e6550d")]
        left = 0.0
        for lab, v, c in parts:
            ax.barh([0], [100 * v], left=left, color=c, edgecolor="white", label=f"{lab} ({100 * v:.0f})")
            left += 100 * v
        ax.set_xlim(0, 100)
        ax.set_yticks([])
        ax.set_xlabel("of every 100 m³ that works add to the ground in the monsoon")
        for sp in ("top", "right", "left"):
            ax.spines[sp].set_visible(False)
        ax.set_title(f"Where the water from recharge works would go\nMWS {u} ({r.area_ha:.0f} ha)", loc="left",
                     fontsize=10)
        fig.legend(loc="outside lower left", ncols=3, frameon=False, fontsize=8)
        fig.savefig(FIG / f"fig_retain_{u}.png", dpi=220, bbox_inches="tight")
        log(f"figure written: {FIG / f'fig_retain_{u}.png'}")


def layer_depth(D, p, xy):
    t = s95.simulate_seq(D, p, list(range(len(YEARS0))))
    z = t[t.season == "Z"].groupby("uid")[["dtw1", "dtw2"]].median().reindex(D.uids)
    hr = np.asarray(getattr(D, "two", D.cls == "hard_rock"), bool)  # two stores (hard rock; alluvium too under ALLUVIUM_TWO): borewells read and draw from the deeper one
    out = pd.DataFrame(dict(uid=D.uids, region=D.region, aquifer=aquifer_label(D), may_depth_open_wells_m=z.dtw1.values,
                            may_depth_borewells_m=np.where(hr, z.dtw2.values, np.where(one_store(D), z.dtw1.values, np.nan))))
    edges, labels = [-np.inf, 2, 5, 10, 20, np.inf], ["< 2 m", "2-5 m", "5-10 m", "10-20 m", "> 20 m"]
    out["class_open"] = bins(out.may_depth_open_wells_m, edges, labels)
    out["class_bore"] = bins(out.may_depth_borewells_m, edges, labels)
    f = P_OUT / f"map_depth{TAG}.csv"
    out.round(3).to_csv(f, index=False)
    log(f"{f}: median May depth open wells {np.nanmedian(out.may_depth_open_wells_m):.1f} m, borewells "
        f"{np.nanmedian(out.may_depth_borewells_m):.1f} m")
    if xy is not None:
        draw(xy, out.set_index("uid"), labels, ["#c6dbef", "#6baed6", "#2171b5", "#e6550d", "#7f2704"],
             f"U1 depth to water in May, median of {YEARS0[0]}-{YEARS0[-1]}", FIG / f"map_depth{TAG}.png",
             [("class_open", "Open wells (shallow store)"), ("class_bore", "Borewells (deep store, hard rock)")])


def main():
    D, p = s95.setup()
    log(f"run {RUN.name}: {D.n} MWS, years {YEARS0[0]}-{YEARS0[-1]}")
    P_OUT.mkdir(parents=True, exist_ok=True)
    xy = centroids(D)
    {"drought": layer_drought, "room": layer_room, "headroom": layer_headroom, "retain": layer_retain,
     "depth": layer_depth}[LAYER](D, p, xy)
    log("done")


if __name__ == "__main__":
    main()
