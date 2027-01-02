"""Map of the streams round one micro-watershed, seen from above (community page, U1.1, beside the 3D surface).

Why: the 3D picture shows the ground of the example; this one shows where its water comes from and goes to: the
streams inside it, those of its neighbours, where the stream enters and where it leaves.

Inputs : surface_<uid>.npz of 98s (outline, pour, entries) and lines_<uid>.geojson of 98l (the repaired drainage lines,
         with strahler, start_node, end_node).
Usage  : python scripts/fig_network.py npz=<surface_uid.npz> lines=<lines_uid.geojson> name=<village> out=<png>
         or from a cell: network(npz, lines, name, out)
Notes  : a line counts as inside the micro-watershed when its middle point lies inside the outline (the lines' own
         mws_uid tags are incomplete). Line width grows with the Strahler order; arrows on streams of order 3 and above
         point from start_node to end_node. Entries are the pour points of upstream micro-watersheds (lon, lat, km2).
"""
import json
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.lines import Line2D
from matplotlib.path import Path as MPath


def network(npz, lines, name, out):
    z = np.load(npz, allow_pickle=True)
    ol = np.asarray(z["outline"], float)
    poly = MPath(ol)
    feats = json.load(open(lines))["features"]
    plt.rcParams.update({"font.size": 9, "axes.titlesize": 9, "axes.titlelocation": "left", "axes.spines.top": False,
                         "axes.spines.right": False, "xtick.labelsize": 7, "ytick.labelsize": 7})
    pad = 0.35 * max(np.ptp(ol[:, 0]), np.ptp(ol[:, 1]))
    x0, x1, y0, y1 = ol[:, 0].min() - pad, ol[:, 0].max() + pad, ol[:, 1].min() - pad, ol[:, 1].max() + pad
    asp = 1 / np.cos(np.radians(0.5 * (y0 + y1)))
    w = 3.5
    hgt = min(max(w * (y1 - y0) / (x1 - x0) * asp, 2.6), 5.2)
    fig, ax = plt.subplots(figsize=(w, hgt + 0.7), layout="constrained")
    for f in feats:
        g = f["geometry"]
        parts = [g["coordinates"]] if g["type"] == "LineString" else g["coordinates"]
        so = int(f["properties"].get("strahler") or 1)
        for c in parts:
            c = np.asarray(c, float)[:, :2]
            mid = c[len(c) // 2]
            ins = bool(poly.contains_point(mid))
            ax.plot(c[:, 0], c[:, 1], color="#0B4F9C" if ins else "#9AA7B4", lw=0.5 + 0.55 * (so - 1), zorder=3 if ins else 2,
                    solid_capstyle="round")
            if so >= 3 and len(c) >= 2 and not ins:
                try:
                    sx, sy = [float(v) for v in str(f["properties"]["start_node"]).split(",")]
                    fwd = np.hypot(c[0, 0] - sx, c[0, 1] - sy) <= np.hypot(c[-1, 0] - sx, c[-1, 1] - sy)
                except Exception:  # noqa: BLE001
                    fwd = True
                i = len(c) // 2
                a, b = (c[i - 1], c[i]) if fwd else (c[i], c[i - 1])
                if x0 < b[0] < x1 and y0 < b[1] < y1:
                    ax.annotate("", xy=b, xytext=a, arrowprops=dict(arrowstyle="-|>", color="#6B7785", lw=0, mutation_scale=7), zorder=2)
    ax.plot(ol[:, 0], ol[:, 1], color="#D7301F", lw=1.2, zorder=4)
    pour = np.asarray(z["pour"], float)
    ax.plot(*pour[:2], "o", color="#0B4F9C", ms=6, zorder=5)
    ent = np.asarray(z["entries"], float).reshape(-1, 3) if "entries" in z.files and np.size(z["entries"]) else np.zeros((0, 3))
    for e in ent:
        ax.plot(e[0], e[1], "o", color="#1B7837", ms=5, zorder=5)
    ax.set_xlim(x0, x1)
    ax.set_ylim(y0, y1)
    ax.set_aspect(asp)
    ax.set_xlabel("longitude (°E)")
    ax.set_ylabel("latitude (°N)")
    ax.locator_params(nbins=5)
    ax.set_title(f"Streams round the example near {name}\n(thicker = larger stream; arrows show the flow)")
    up = f"water enters (from {ent[:, 2].sum():,.0f} km² upstream)" if len(ent) else "no stream enters: a headwater"
    hs = [Line2D([], [], color="#D7301F", lw=1.2, label="the example micro-watershed"),
          Line2D([], [], color="#0B4F9C", lw=1.6, label="streams inside it"),
          Line2D([], [], color="#9AA7B4", lw=1.6, label="streams of its neighbours"),
          Line2D([], [], color="#0B4F9C", marker="o", lw=0, ms=5, label="water leaves here")]
    hs += [Line2D([], [], color="#1B7837", marker="o", lw=0, ms=5, label=up)] if len(ent) else [Line2D([], [], lw=0, label=up)]
    fig.legend(handles=hs, loc="outside lower center", ncols=1, frameon=False, fontsize=7)
    fig.savefig(out, dpi=400, bbox_inches="tight")
    plt.close(fig)
    return dict(lines=len(feats), entries=len(ent), upstream_km2=float(ent[:, 2].sum()) if len(ent) else 0.0)


if __name__ == "__main__":
    A = dict(a.split("=", 1) for a in sys.argv[1:] if "=" in a)
    print(network(A["npz"], A["lines"], A.get("name", ""), A.get("out", "fig_network.png")))
