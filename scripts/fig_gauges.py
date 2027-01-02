"""Map of a basin's river gauges and what the model did with each (community page, Area tab; user, 31 Dec 2026).

Why: the model's drainage to rivers is learnt from river gauges, but most gauges sit below dams and cannot be used.
One map shows which gauges taught the model, which were left out and why, and which were used in the fit itself.

Inputs : the unpacked gauge pack of 98g (basin_<code>_gauges_mws.csv, stage1_scores_closed_imd_ros.csv,
         jointw_streamflow.csv, run_gauge_lines.txt, outline.geojson, rivers.geojson).
Usage  : from a figure cell: exec this file, then gauges(folder, code, "Krishna", "Upper Krishna", out, prior_scores=None)
         prior_scores: another basin's stage1 scores file where this one's holds an older gauge list.
Notes  : categories: taught the drainage prior (stage-1 score list); left out as regulated (the screen's list in the
         run log); left out with over 80% of the catchment above dams; left out for too little data or a poor match
         (the rest). Marker size grows with the square root of the catchment.
"""
import ast
import re

import geopandas as gpd
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.lines import Line2D

STYLE = {"prior": ("Taught the model how fast groundwater drains to rivers", "#0072B2", "o"),
         "reg": ("Left out: its flow pattern shows regulation by dams", "#D55E00", "s"),
         "dams": ("Left out: over 80% of its catchment lies above dams", "#E69F00", "^"),
         "cmp": ("Passed the checks: compared with the model, not used to fit it", "#009E73", "D"),
         "bad": ("Checked later and found faulty: its flow record cannot be right", "#CC79A7", "v"),
         "unv": ("Could not be verified: no long record to check its flow against, or its catchment differs", "#56B4E9", "P"),
         "other": ("Left out: too little usable data, or a poor match", "#7f7f7f", "X")}


def gauges(folder, code, basin_name, sub_name, out, prior_scores=None, check=None, label_at=(-1.3, 1.5), compared_only=False, ring_label="Also used directly in the fit", flow_check=None):
    """flow_check (2 Jan 2027): {stationCode: "bad" | "unv"} for gauges that had passed the screens and were compared
    with the model, from the check of their flow record against rain and against the long CWC record in CAMELS-IND
    (the flows outside the Krishna are GUARDIAN values from a rating curve on telemetered level, and several are
    wrong). "bad": flow impossible or off by more than a factor of two; "unv": nothing to check against, or the
    catchment area differs from CWC's by more than a fifth. Codes are matched without regard to case."""
    G = str(folder).rstrip("/") + "/"
    g = pd.read_csv(G + f"basin_{code}_gauges_mws.csv")
    # compared_only: the fit gave the gauges no weight (basins outside the Krishna): they are a category of their own,
    # not a ring. A basin without a stage-1 score file trained no prior of its own (it uses the Krishna's).
    import os
    ps = prior_scores or G + "stage1_scores_closed_imd_ros.csv"
    prior = set(pd.read_csv(ps).gauge) if os.path.exists(ps) else set()
    m = re.search(r"dropped as regulated (\[.*?\])", open(G + "run_gauge_lines.txt").read())
    reg = set(ast.literal_eval(m.group(1))) if m else set()
    try:
        fit = set(pd.read_csv(G + "jointw_streamflow.csv").gauge)
    except (FileNotFoundError, pd.errors.EmptyDataError):
        fit = set()
    g["cat"] = [("prior" if c in prior else "cmp" if (compared_only and c in fit) else "reg" if c in reg else "dams" if s > 0.8 else "other")
                for c, s in zip(g.stationCode, g.share_above_dams)]
    if flow_check:
        fc = {k.lower(): v for k, v in flow_check.items()}
        g["cat"] = [fc.get(str(c).lower(), cat) if cat == "cmp" else cat for c, cat in zip(g.stationCode, g.cat)]
    if compared_only:
        fit = set()
    ST = dict(STYLE)
    if compared_only:   # outside the Krishna the gauges beyond the part studied were never judged one by one
        ST["other"] = ("Not used: outside the part studied, too little usable data, or a poor match", "#7f7f7f", "X")
    o = gpd.read_file(G + "outline.geojson"); riv = gpd.read_file(G + "rivers.geojson")
    sub, bas = o[o.layer == "sub"], o[o.layer == "basin"]
    x, y = g.river_lon.fillna(g.longitude), g.river_lat.fillna(g.latitude)
    fig, ax = plt.subplots(figsize=(10.5, 6.6), layout="constrained")
    bas.plot(ax=ax, fc="#eef3f7", ec="#8aa0b3", lw=0.8); sub.plot(ax=ax, fc="#d6e6f2", ec="#1f4e79", lw=1.4)
    for lo, hi, lw in [(1000, 5000, 0.5), (5000, 30000, 0.9), (30000, 1e9, 1.5)]:
        r = riv[(riv.UPLAND_SKM >= lo) & (riv.UPLAND_SKM < hi)]
        if len(r):
            r.plot(ax=ax, color="#5b9bd5", lw=lw, alpha=0.85)
    sz = 14 + 1.1 * np.sqrt(g.raster_catch_km2.clip(lower=50))
    for c, (lab, col, mk) in ST.items():
        k = g.cat == c
        ax.scatter(x[k], y[k], s=sz[k], marker=mk, fc=col, ec="white", lw=0.7, zorder=4)
    k = g.stationCode.isin(fit)
    ax.scatter(x[k], y[k], s=sz[k] + 160, marker="o", fc="none", ec="#111", lw=1.6, zorder=5)
    ax.set_aspect(1 / np.cos(np.deg2rad(float(y.mean())))); ax.set_xticks([]); ax.set_yticks([]); ax.set_xlabel(""); ax.set_ylabel("")
    for s_ in ax.spines.values():
        s_.set_visible(False)
    b = sub.total_bounds
    ax.annotate(sub_name, ((b[0] + b[2]) / 2, b[3] - 0.15), xytext=(b[0] + label_at[0], b[3] + label_at[1] - 1.0), fontsize=10, color="#1f4e79", fontweight="bold",
                arrowprops=dict(arrowstyle="-", color="#1f4e79", lw=0.8))
    h = [Line2D([], [], marker=mk, ls="", mfc=col, mec="white", ms=9, label=f"{lab} ({int((g.cat == c).sum())})") for c, (lab, col, mk) in ST.items() if (g.cat == c).any()]
    if k.any():
        h.append(Line2D([], [], marker="o", ls="", mfc="none", mec="#111", mew=1.6, ms=13, label=f"{ring_label} ({int(k.sum())})"))
    h.append(Line2D([], [], ls="", label="A bigger marker means a bigger catchment."))
    fig.legend(handles=h, loc="outside lower center", ncols=1, frameon=False, fontsize=10)
    ax.set_title(f"River gauges of the {basin_name} basin, and what the model did with each", loc="left", fontsize=11)
    fig.savefig(out)
    if check is not None:
        check(fig, out, final_width_in=10.5, min_pt=8)
    plt.close(fig)
    return dict(n=len(g), counts=g.cat.value_counts().to_dict(), fit=sorted(fit))
