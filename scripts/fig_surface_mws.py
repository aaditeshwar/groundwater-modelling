"""3D picture of the real ground surface of one micro-watershed (community page, U1.1, below the block diagram):
elevation as a solid block with the land use draped over it, turned so that the pour point (where water leaves)
faces the viewer and the largest entry point (the pour point of an upstream MWS) lies on the far side.

Why: people recognise their own place from its hills, valley and fields; turning every picture the same way (water
flows towards the viewer) makes them comparable and matches the block diagram, where the stream comes to the front.

Inputs : data/interim/surface_<uid>.npz from 98s (dem, lulc, inside, lon, lat, pour, entries).
Usage  : from a figure cell: exec this file, then surface(npz_path, "fig_surface_<sub>.png", "Dodamangadi", check=check_figure)
Notes  : heights are exaggerated so that the relief is about a seventh of the longer side (3 to 25 times); land-use
         shares are counted on the elevation grid (about 30 m; land use put there by nearest cell). With no upstream
         MWS (a headwater), the far side is the point of the MWS farthest from the pour point.
"""
import numpy as np
import matplotlib.pyplot as plt
from matplotlib.colors import LightSource, to_rgb
from matplotlib.patches import Patch
from mpl_toolkits.mplot3d.art3d import Poly3DCollection

LAND = [("Trees", [6], "#2e7d32"), ("Shrub and scrub", [12], "#a5b56a"), ("Orchards and plantations", [13], "#7b5ea7"),
        ("Crops, three seasons", [11], "#b8860b"), ("Crops, two seasons", [10], "#e3b23c"), ("Crops, one season", [8, 9], "#f3dc8b"),
        ("Built-up", [1], "#b5483a"), ("Water", [2, 3, 4], "#2171b5"), ("Barren", [7], "#bdb5aa")]
COMPASS = ["east", "north-east", "north", "north-west", "west", "south-west", "south", "south-east"]


def surface(npz, out, place, season="2023-24", check=None, lines=None):
    z = np.load(npz)
    dem, lulc, ins, lon, lat = z["dem"], z["lulc"], z["inside"], z["lon"], z["lat"]
    lon0, lat0, c = lon[ins].min(), lat[ins].min(), np.cos(np.deg2rad(lat[ins].mean()))
    km = lambda lo, la: ((lo - lon0) * 111.32 * c, (la - lat0) * 110.57)
    x, y = km(lon, lat)
    xr, yr = np.ptp(x[ins]), np.ptp(y[ins])
    zmin, zmax = float(np.nanmin(dem[ins])), float(np.nanmax(dem[ins]))
    EX = float(np.clip(0.14 * max(xr, yr) * 1000 / max(zmax - zmin, 1), 3, 25))
    base = zmin - 0.25 * (zmax - zmin) - 5
    # where water leaves and enters
    pour = km(*z["pour"]) if "pour" in z.files and len(z["pour"]) == 2 else None
    ent = [km(e[0], e[1]) + (e[2],) for e in z["entries"]] if "entries" in z.files else []
    ent.sort(key=lambda e: -e[2])
    if pour is None:   # no outlet table: lowest cell of the MWS
        i = np.nanargmin(np.where(ins, dem, np.nan)); pour = (x.flat[i], y.flat[i])
    # an entry point close to the pour point (a large river clipping a corner of the MWS: Dodamangadi, 0.9 km apart
    # on a 7.9 km MWS) gives no usable direction: then, as for a headwater, look towards the farthest point
    if ent and np.hypot(ent[0][0] - pour[0], ent[0][1] - pour[1]) >= 0.25 * max(xr, yr):
        far = ent[0][:2]
    else:
        d2 = np.where(ins, (x - pour[0]) ** 2 + (y - pour[1]) ** 2, -1); i = d2.argmax(); far = (x.flat[i], y.flat[i])
    d = np.array([pour[0] - far[0], pour[1] - far[1]]); d = d / np.hypot(*d)
    azim = float(np.degrees(np.arctan2(d[1], d[0])))
    seen = COMPASS[int(round((azim % 360) / 45)) % 8]
    # colours
    rgb = np.ones(dem.shape + (4,)); rgb[..., :3] = 0.85
    share = {}
    for name, codes, col in LAND:
        m = np.isin(lulc, codes)
        rgb[m, :3] = to_rgb(col)
        share[name] = float((m & ins).sum() / ins.sum())
    hs = LightSource(azdeg=(90 - azim + 60) % 360, altdeg=35).hillshade(np.nan_to_num(dem, nan=zmin), vert_exag=EX, dx=30, dy=30)
    rgb[..., :3] = np.clip(rgb[..., :3] * (0.4 + 0.8 * hs[..., None]), 0, 1); rgb[~ins, 3] = 0
    zz = np.where(ins, dem, np.nan)
    hx, hy = abs(x[0, 1] - x[0, 0]) / 2, abs(y[1, 0] - y[0, 0]) / 2
    sy = 1 if y[1, 0] > y[0, 0] else -1        # +1 if the row index grows northwards
    R, C = dem.shape
    quads = []
    # walls on the sides that face the viewer: (row step, column step, outward normal)
    for di, dj, n in [(sy, 0, (0, 1)), (-sy, 0, (0, -1)), (0, 1, (1, 0)), (0, -1, (-1, 0))]:
        if n[0] * d[0] + n[1] * d[1] <= 0.05:
            continue
        for i, j in zip(*np.where(ins)):
            a, b = i + di, j + dj
            if 0 <= a < R and 0 <= b < C and ins[a, b]:
                continue
            t, cx, cy = float(dem[i, j]), x[i, j], y[i, j]
            if n[0]:
                e = cx + n[0] * hx; quads.append([(e, cy - hy, base), (e, cy + hy, base), (e, cy + hy, t), (e, cy - hy, t)])
            else:
                e = cy + n[1] * hy; quads.append([(cx - hx, e, base), (cx + hx, e, base), (cx + hx, e, t), (cx - hx, e, t)])
    r0, r1 = np.where(ins.any(1))[0][[0, -1]]; c0, c1 = np.where(ins.any(0))[0][[0, -1]]
    sl = (slice(r0, r1 + 1), slice(c0, c1 + 1))
    fig = plt.figure(figsize=(9.0, 6.6)); ax = fig.add_axes([0.0, 0.15, 1.0, 0.8], projection="3d")
    ax.computed_zorder = False
    ax.add_collection3d(Poly3DCollection(quads, facecolors="#a8875f", edgecolors="none", zorder=1))
    ax.plot_surface(x[sl], y[sl], zz[sl], facecolors=rgb[sl], rstride=1, cstride=1, linewidth=0, antialiased=False, shade=False, zorder=2)
    # drainage lines (user, 31 Dec): cells whose catchment is at least 30 hectares, from the catchment-area raster
    # (values in hectares), drawn on the surface; thicker where the catchment is larger. Cells on the rim of the MWS
    # are left out and values above the pour point's are ignored: on the rim a cell can catch a neighbour's stream.
    nline = 0
    if lines:
        # the repaired drainage lines (useful-water-datasets, clipped by 98l; user, 31 Dec 2026): drawn on the surface
        # where they run inside the MWS, thicker with Strahler order. They replace the raster-derived dots below.
        import json as _json
        lo0, dlo, la0, dla = lon[0, 0], lon[0, 1] - lon[0, 0], lat[0, 0], lat[1, 0] - lat[0, 0]
        zl = 0.012 * (zmax - base)
        for ft in _json.load(open(lines))["features"]:
            gm = ft["geometry"]
            parts = [gm["coordinates"]] if gm["type"] == "LineString" else gm["coordinates"]
            o = float(ft["properties"].get("strahler") or 1)
            for pc in parts:
                pc = np.asarray(pc, float)[:, :2]
                if len(pc) < 2:
                    continue
                seg = np.hypot(np.diff(pc[:, 0]), np.diff(pc[:, 1])); t = np.r_[0, np.cumsum(seg)]
                n = max(int(t[-1] / abs(dlo) * 2), 2); tt = np.linspace(0, t[-1], n)   # two points a cell
                lo_, la_ = np.interp(tt, t, pc[:, 0]), np.interp(tt, t, pc[:, 1])
                jj = np.rint((lo_ - lo0) / dlo).astype(int); ii = np.rint((la_ - la0) / dla).astype(int)
                ok = (ii >= 0) & (ii < R) & (jj >= 0) & (jj < C)
                ok[ok] &= ins[ii[ok], jj[ok]]
                if ok.sum() < 2:
                    continue
                # unbroken runs inside the MWS
                edges = np.flatnonzero(np.diff(np.r_[0, ok.astype(int), 0]))
                for a0, a1 in zip(edges[::2], edges[1::2]):
                    if a1 - a0 < 2:
                        continue
                    xx, yy = km(lo_[a0:a1], la_[a0:a1])
                    ax.plot(xx, yy, dem[ii[a0:a1], jj[a0:a1]] + zl, color="#1f6fb5", lw=0.5 + 0.45 * o, zorder=3, solid_capstyle="round")
                    nline += 1
    if "ca" in z.files and not nline:
        ca = np.array(z["ca"], dtype=float)
        core = ins.copy()
        core[1:, :] &= ins[:-1, :]; core[:-1, :] &= ins[1:, :]; core[:, 1:] &= ins[:, :-1]; core[:, :-1] &= ins[:, 1:]
        ip = np.where(ins, (x - pour[0]) ** 2 + (y - pour[1]) ** 2, np.inf).argmin()
        r_, c_ = np.unravel_index(ip, ins.shape)
        cap = float(ca[max(r_ - 1, 0):r_ + 2, max(c_ - 1, 0):c_ + 2].max()) * 1.05
        st = core & (ca >= 30) & (ca <= cap)
        if st.any():
            w = np.clip(np.log10(ca[st] / 30) + 0.6, 0.6, 3.0)
            ax.scatter(x[st], y[st], dem[st] + 0.01 * (zmax - base), s=1.3 * w ** 2, color="#1f6fb5", zorder=3, depthshade=False, linewidths=0)
    def height(px, py):
        i = np.where(ins, (x - px) ** 2 + (y - py) ** 2, np.inf).argmin(); return float(dem.flat[i])
    lift = 0.06 * (zmax - base)
    hp = height(*pour)
    ax.plot([pour[0]] * 2, [pour[1]] * 2, [hp, hp + 2.5 * lift], color="#08519c", lw=1.6, zorder=4)
    ax.scatter([pour[0]], [pour[1]], [hp + 2.5 * lift], s=60, color="#08519c", zorder=5, depthshade=False)
    ax.text(pour[0], pour[1], hp + 2.5 * lift, "Water leaves here  ", color="#08519c", fontsize=10, ha="right", va="center", zorder=6, fontweight="bold")
    for k, e in enumerate(ent[:3]):
        he = height(e[0], e[1])
        up = (6.5 + 2.5 * k) * lift   # taller stems than the pour point's, so that the labels do not sit on each other
        ax.plot([e[0]] * 2, [e[1]] * 2, [he, he + up], color="#1b7837", lw=1.6, zorder=4)
        ax.scatter([e[0]], [e[1]], [he + up], s=50, color="#1b7837", zorder=5, depthshade=False)
        ax.text(e[0], e[1], he + up, "  Water enters here" if k == 0 else "  and here", color="#1b7837", fontsize=10, ha="left", va="center", zorder=6, fontweight="bold")
    ax.set_xlim(x[ins].min(), x[ins].max()); ax.set_ylim(y[ins].min(), y[ins].max()); ax.set_zlim(base, zmax + 9 * lift)
    ax.set_box_aspect((xr, yr, (zmax + 9 * lift - base) / 1000 * EX), zoom=1.2); ax.view_init(elev=28, azim=azim)
    ax.set_xlabel("km east", labelpad=10); ax.set_ylabel("km north", labelpad=10); ax.set_zlabel("m above sea level", labelpad=8)
    step = 100 if zmax - zmin > 150 else 50 if zmax - zmin > 60 else 10
    ax.set_zticks(np.arange(np.ceil(zmin / step) * step, zmax + 1, step))
    ax.xaxis.pane.set_alpha(0); ax.yaxis.pane.set_alpha(0); ax.zaxis.pane.set_alpha(0); ax.grid(False)
    fig.suptitle(f"The ground of the micro-watershed that holds {place}, seen from the {seen}: water flows towards you\n"
                 f"Land use in {season}; heights drawn {EX:.0f} times taller than true", x=0.02, y=0.98, ha="left", fontsize=11)
    fig.legend(handles=[Patch(fc=col, ec="#555", lw=0.5, label=f"{n}  {100 * share[n]:.0f}%" if share[n] >= 0.005 else f"{n}  under 1%")
                        for n, codes, col in LAND if share[n] > 0], loc="lower center", ncols=5, frameon=False, fontsize=10, title="Share of the area", title_fontsize=10)
    fig.savefig(out)
    if check is not None:
        check(fig, out, final_width_in=9.0, min_pt=8)
    plt.close(fig)
    return dict(place=place, seen=seen, ex=round(EX), zmin=round(zmin), zmax=round(zmax), km=(round(float(xr), 1), round(float(yr), 1)),
                entries=len(ent), share={k: round(100 * v, 1) for k, v in share.items() if v > 0}, lines=('repaired' if nline else 'raster'), n_lines=nline)
