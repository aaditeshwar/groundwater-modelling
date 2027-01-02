"""Four maps of a sub-basin: what the model worked out for each kind of ground, and where it is most wrong
(community page, Area tab).

Why: the model does not fit each place on its own; all micro-watersheds of one rock and rain class share one set of
values. Three maps show those values where they apply; the fourth shows every observation well by the model's error
there when the well's whole district (or tehsil) was left out of the fit.

Inputs : from an unpacked pack (98p): data/processed/region_<sub>.csv (uid, lon, lat), gw-var/<RUN>/data/processed/
         map_depth.csv (uid, region) and jointw_params.csv (region, d0, k, sy1); and the run's
         jointw_predictions_spatial.csv.gz (left-out predictions of the seasonal change at each well).
Usage  : python scripts/fig_region_params.py final=<unpacked pack> run=<RUN> sub=<sub> name="Upper Bhima" mws=<uid>
                                            spatial=<jointw_predictions_spatial.csv.gz> out=<png>
         or from a cell: region_params_map(final, run, sub, name, mws, spatial, out) -> dict with the two median errors
Notes  : a well's error is the root-mean-square difference between predicted and observed seasonal change over its
         readings (Jaldoot and January readings left out, as in the scores); wells are drawn at the centre of their
         micro-watershed. Errors above 10 m share the darkest colour.
"""
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.lines import Line2D


def region_params_map(final, run, sub, name, mws, spatial, out):
    F = Path(final)
    xy = pd.read_csv(F / "data" / "processed" / f"region_{sub}.csv", dtype={"uid": str}).drop_duplicates("uid").set_index("uid")[["lon", "lat"]]
    d = F / "gw-var" / run / "data" / "processed"
    md = pd.read_csv(d / "map_depth.csv", dtype={"uid": str}).drop_duplicates("uid").set_index("uid")
    p = pd.read_csv(d / "jointw_params.csv").set_index("region")
    m = xy.join(md[["region"]], how="inner")
    for c in ("d0", "k", "sy1"):
        m[c] = m.region.map(p[c])
    sp = pd.read_csv(spatial, dtype={"uid": str, "station_id": str})
    sp = sp[(sp.source != "jaldoot") & (sp.span <= 1)]
    w = sp.assign(e2=(sp.pred - sp.ddtw) ** 2).groupby(["well", "uid", "deep"]).e2.mean().pow(0.5).rename("rmse").reset_index()
    w = w.join(xy, on="uid").dropna(subset=["lon"])
    plt.rcParams.update({"font.size": 9, "axes.titlesize": 8.5, "axes.titlelocation": "left"})
    asp = 1 / np.cos(np.radians(m.lat.mean()))
    fig, axs = plt.subplots(2, 2, figsize=(7.2, 6.2), layout="constrained")
    ps = max(0.6, min(4.0, 9000 / len(m)))
    panels = [("d0", "Groundwater drains to streams only above this depth (m)", "viridis_r", 1),
              ("k", "Share of the water above that depth that drains in a season", "YlGnBu", 1),
              ("sy1", "Water held per metre of level, below any top zone (mm)", "YlOrBr", 1000)]
    for ax, (c, ttl, cm, mult) in zip(axs.ravel()[:3], panels):
        s = ax.scatter(m.lon, m.lat, c=m[c] * mult, s=ps, cmap=cm, linewidths=0)
        fig.colorbar(s, ax=ax, shrink=0.75)
        ax.set_title(ttl)
    ax = axs[1, 1]
    ax.scatter(m.lon, m.lat, s=ps * 0.5, color="#DDDDDD", linewidths=0)
    for deep, mk in ((False, "o"), (True, "^")):
        g = w[w.deep == deep]
        s = ax.scatter(g.lon, g.lat, c=g.rmse.clip(upper=10), s=14, marker=mk, cmap="magma_r", vmin=0, vmax=10, edgecolors="#333333", linewidths=0.3)
    cb = fig.colorbar(s, ax=ax, shrink=0.75)
    cb.set_ticks([0, 2, 4, 6, 8, 10])
    cb.set_ticklabels(["0", "2", "4", "6", "8", "10+"])
    ax.set_title("Error at each observation well, its district left out (m)")
    ax.legend(handles=[Line2D([], [], marker="o", lw=0, color="#999999", markeredgecolor="#333333", ms=5, label="open well"),
                       Line2D([], [], marker="^", lw=0, color="#999999", markeredgecolor="#333333", ms=5, label="deep well")],
              loc="lower left", frameon=False, fontsize=7)
    for ax in axs.ravel():
        if mws in xy.index:
            ax.plot(xy.at[mws, "lon"], xy.at[mws, "lat"], "o", mfc="none", mec="#D7301F", mew=1.4, ms=9)
        ax.set_aspect(asp)
        ax.set_axis_off()
    fig.suptitle(f"{name}: what the model worked out for each kind of ground, and where it is most wrong (red ring: the example)", fontsize=9, x=0.01, ha="left")
    fig.savefig(out, dpi=300, bbox_inches="tight")
    plt.close(fig)
    med = lambda deep: float(w[w.deep == deep].rmse.median()) if (w.deep == deep).any() else float("nan")
    return dict(open_wells=int((~w.deep).sum()), deep_wells=int(w.deep.sum()), median_open=round(med(False), 2), median_deep=round(med(True), 2))


if __name__ == "__main__":
    A = dict(a.split("=", 1) for a in sys.argv[1:] if "=" in a)
    print(region_params_map(A["final"], A["run"], A["sub"], A.get("name", ""), A.get("mws", ""), A["spatial"], A.get("out", "fig_region_params.png")))
