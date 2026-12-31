"""Block diagram of one village's yearly water account (community page, U1.1): a cut-away block of ground with the
stores (soil, shallow and deep groundwater, or one body of groundwater) and every flow of the account as an arrow.

Why: the account table is hard to read for a village meeting; one picture shows what comes in (left), what leaves
(above and right), and what is held. A pond on the surface sits above the seepage arrow and feeds the stream, which is
cut in cross-section on the front face so that drainage of groundwater into it shows.

Inputs : data/processed/village_balance_<Tehsil>.csv of the main fit (57), mean of water years in the file.
Usage  : from a figure cell: exec this file, then draw(flows(csv, vill_id), "fig_block_village_<sub>.png", two=True)
         two=False draws one body of groundwater (one-store rock, alluvium), with one_name naming the rock.
Notes  : leakage from shallow to deep is not in the village table; it is bounded from the two stores' balances
         (dS2 + W2, plus homes/animals/industry if those draw on the deep store). Labels are bold for flows of at
         least 5% of the rain. Arrow width grows with the square root of the amount.
"""
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from matplotlib.patches import Polygon, FancyArrowPatch, Rectangle

COLS = ["P", "Q", "recharge", "W1", "W2", "other_recharge", "channel", "return", "discharge", "lateral", "dS1", "dS2", "seepage",
        "tree_gw", "soil_held", "ponds_evaporation", "src_surface", "homes_animals_gw", "gw_out_industry", "gw_out_lateral"]


def flows(csv, vill):
    v = pd.read_csv(csv)
    x = v[v.vill_id == vill]
    area = x.area_ha.iloc[0]
    a = x.groupby("year")[COLS].sum().mean() / area / 10
    f = {k: float(v_) for k, v_ in a.items()}
    f["area"] = float(area)
    f["name"] = str(x.vill_name.iloc[0]).title()
    f["seep_in"] = f["channel"] + f["seepage"] + f["other_recharge"] + f["return"]
    f["hai"] = f["homes_animals_gw"] + f["gw_out_industry"]
    lo = f["dS2"] + f["W2"]
    f["leak"] = (lo, lo + f["hai"])
    return f


def draw(f, out, two=True, rock1="weathered rock", rock2="cracks of hard rock", one_name="sandstone, limestone\nand shale", check=None):
    fig, ax = plt.subplots(figsize=(13.8, 6.9))
    ax.set_xlim(-8.6, 29.6); ax.set_ylim(-1.6, 12.6); ax.axis("off")
    W, H, dx, dy = 18.2, 6.4, 2.0, 1.2   # widened 31 Dec: room between the homes arrow and the stream
    ys = [0, 3.0, 5.7, H] if two else [0, 5.7, H]
    cols = ["#b9b3ac", "#e3d3b5", "#9c7a54"] if two else ["#e3d3b5", "#9c7a54"]
    sx0, sx1, sb = 16.4, 17.6, 5.0
    WAT = "#6aaed6"
    top = lambda xb, t: (xb + t * dx, H + t * dy)     # a point on the top face: base position xb, depth t from front (0) to back (1)
    for (y0, y1), c in zip(zip(ys[:-1], ys[1:]), cols):
        ax.add_patch(Polygon([(0, y0), (W, y0), (W, y1), (0, y1)], fc=c, ec="#5a5148", lw=0.8))
        ax.add_patch(Polygon([(W, y0), (W + dx, y0 + dy), (W + dx, y1 + dy), (W, y1)], fc=c, ec="#5a5148", lw=0.8, alpha=0.85))
    ax.add_patch(Polygon([(0, H), (W, H), (W + dx, H + dy), (dx, H + dy)], fc="#bfd8a5", ec="#5a5148", lw=0.8))
    # one waterbody: a pond on the left that feeds a stream; the stream turns forward and is cut in cross-section on the front face
    ax.add_patch(Polygon([top(3.3, 0.15), top(6.3, 0.15), top(6.3, 0.85), top(3.3, 0.85)], fc=WAT, ec="none"))
    ax.add_patch(Polygon([top(6.2, 0.55), top(sx1, 0.55), top(sx1, 0.78), top(6.2, 0.78)], fc=WAT, ec="none"))
    ax.add_patch(Polygon([top(sx0, 0), top(sx1, 0), top(sx1, 1), top(sx0, 1)], fc=WAT, ec="none"))
    ax.add_patch(Polygon([(sx0, H + 0.02), (sx0 + 0.3, sb), (sx1 - 0.3, sb), (sx1, H + 0.02)], fc="white", ec="#5a5148", lw=0.8))
    ax.add_patch(Polygon([(sx0 + 0.12, H - 0.55), (sx0 + 0.3, sb), (sx1 - 0.3, sb), (sx1 - 0.12, H - 0.55)], fc=WAT, ec="none"))
    base = ys[1] if two else 0
    wt = (ys[1] + 1.25) if two else 3.2
    ax.add_patch(Rectangle((0, base), W, wt - base, fc="#9fcbe8", ec="none", alpha=0.9))
    if two:
        rng = np.random.default_rng(3); n = 0
        while n < 26:
            x0, y0 = rng.uniform(0.3, W - 0.6), rng.uniform(0.25, ys[1] - 0.6)
            if 5.6 < x0 < 11.6 and y0 > 0.5:
                continue
            ax.plot([x0, x0 + rng.uniform(-0.4, 0.4)], [y0, y0 + rng.uniform(0.25, 0.55)], color="#2171b5", lw=1.1, alpha=0.8); n += 1
    BIG = 0.05 * f["P"]

    def arrow(p0, p1, v, color, z=5):
        ax.add_patch(FancyArrowPatch(p0, p1, arrowstyle="-|>", mutation_scale=9 + 1.6 * np.sqrt(max(v, 0.1)), lw=1.2 + 1.05 * np.sqrt(max(v, 0.1)),
                                     color=color, shrinkA=0, shrinkB=0, zorder=z, capstyle="butt"))

    def num(v):
        return f"{v:,.0f} mm" if v >= 9.5 else f"{v:.1f} mm" if v >= 0.05 else "under 0.1 mm"

    def lab(x, y, text, v=None, big=None, **k):
        amount = v if not isinstance(v, str) else None
        bold = big if big is not None else (amount is not None and amount >= BIG)
        ax.text(x, y, text + ("\n" + (v if isinstance(v, str) else num(v)) if v is not None else ""), fontsize=10, color="#1b1b1b", zorder=6,
                linespacing=1.15, fontweight="bold" if bold else "normal", **k)

    def lead(p0, p1):
        ax.plot([p0[0], p1[0]], [p0[1], p1[1]], color="#6B6B6B", lw=0.7, zorder=4)

    BL, GR, OR, DB = "#2171b5", "#3a8f3a", "#c0601a", "#08519c"
    LX, RX = -0.6, 21.8
    # ---- what comes in: left column
    arrow((0.9, 12.0), (0.9, 7.2), f["P"], BL); lab(LX, 10.4, "Rain", f["P"], ha="right", va="center")
    arrow((0.8, 6.3), (0.8, wt + 0.45), f["recharge"], DB); lab(LX, 7.5, "Rain that sinks\nto groundwater", f["recharge"], ha="right", va="center"); lead((LX + 0.1, 7.2), (0.65, 6.15))
    arrow((5.3, 6.75), (5.3, wt + 0.45), f["seep_in"], DB); lab(LX, 5.6, "Seeps in from stream beds,\nponds, tanks and fields", f["seep_in"], ha="right", va="center"); lead((LX + 0.1, 5.6), (5.05, wt + 1.3))
    lat = f["lateral"]; ymid = (base + wt) / 2 if two else 1.7
    if lat >= 0:
        arrow((-2.4, ymid), (0.8, ymid), lat, DB); lab(-2.6, ymid, "Sideways through the ground\nfrom neighbours (net)", lat, ha="right", va="center")
    if two:
        arrow((1.6, ys[1] + 0.75), (1.6, ys[1] - 0.95), max(sum(f["leak"]) / 2, 0.1), DB)
        lo, hi = max(f["leak"][0], 0), max(f["leak"][1], 0)
        lab(LX, 1.4, "Leaks down from the shallow\nto the deep groundwater", f"{lo:.0f} to {hi:.0f} mm" if round(hi) > round(lo) else num(lo), big=lo >= BIG, ha="right", va="center")
        lead((LX + 0.1, 1.5), (1.45, ys[1] - 0.5))
    # ---- on and above the surface: three tiers of labels
    arrow((2.7, 7.55), (2.7, 12.0), f["soil_held"], GR); lab(3.75, 11.5, "Held in the soil, used by crops, trees and grass", f["soil_held"], ha="left", va="center")
    arrow((9.3, 6.85), (7.35, 6.85), f["Q"], BL)
    lab(5.9, 10.05, "Runs off to ponds and streams", f["Q"], ha="left", va="center"); lead((8.3, 9.6), (8.3, 7.1))
    arrow((4.9, 7.2), (4.9, 8.9), f["ponds_evaporation"], BL); lab(5.3, 8.5, "Dries up", f["ponds_evaporation"], ha="left", va="center")
    if two:
        ax.add_patch(Rectangle((11.65, ys[1] + 0.5), 0.5, H - ys[1] - 0.5, fc="white", ec="#333", lw=0.9))
        ax.add_patch(Rectangle((11.65, ys[1] + 0.5), 0.5, 0.75, fc="#9fcbe8", ec="none"))
        ax.add_patch(Rectangle((13.0, 0.6), 0.14, H - 0.6, fc="white", ec="#333", lw=0.8))
        arrow((11.9, 5.2), (11.9, 7.9), f["W1"], OR); lab(11.65, 8.7, "Open wells,\nirrigation", f["W1"], ha="right", va="center")
        arrow((13.07, 3.2), (13.07, 7.9), f["W2"], OR); lab(13.4, 8.7, "Borewells,\nirrigation", f["W2"], ha="left", va="center")
    else:
        ax.add_patch(Rectangle((12.1, 1.2), 0.3, H - 1.2, fc="white", ec="#333", lw=0.9))
        arrow((12.25, 3.6), (12.25, 7.9), f["W1"] + f["W2"], OR); lab(12.9, 8.7, "Wells,\nirrigation", f["W1"] + f["W2"], ha="left", va="center")
    arrow((14.6, 5.05), (14.6, 6.3), f["hai"], OR)
    # ---- right column: the stream and what leaves
    arrow((sx1 + dx - 0.2, H + dy), (RX - 0.3, 8.35), 30.0, BL); lab(RX, 8.35, "The stream flows on to those below", None, ha="left", va="center")
    arrow((15.2, wt + 0.2), (sx0 + 0.25, sb + 0.2), f["discharge"], BL)
    # label order follows the height of what each points to, so that no two leader lines cross
    lab(RX, 6.7, "Pumped for homes, animals and industry", f["hai"], ha="left", va="center"); lead((RX - 0.1, 6.6), (14.85, 6.0))
    lab(RX, 5.1, "Taken from streams and ponds to fields", f["src_surface"], ha="left", va="center"); lead((RX - 0.1, 5.1), (sx1 - 0.35, H - 0.75))
    lab(RX, 3.5, "Groundwater drains to the stream", f["discharge"], ha="left", va="center"); lead((RX - 0.1, 3.6), (sx0 + 0.3, sb - 0.05))
    if lat < 0:
        arrow((W + dx - 0.6, 1.3 + dy), (RX - 0.3, 1.3 + dy), -lat, DB); lab(RX, 1.3 + dy - 0.6, "Sideways through the ground\nto neighbours (net)", -lat, ha="left", va="center")
    # ---- what is held
    word = lambda d: f"{'gains' if d >= 0 else 'loses'} {abs(d):.0f} mm a year"
    if two:
        ax.text(5.9, ys[2] - 0.2, f"Shallow groundwater\nin {rock1}\n{word(f['dS1'])}", fontsize=10, va="top", color="#1b1b1b", linespacing=1.2)
        ax.text(5.9, 2.5, f"Deep groundwater\nin {rock2}\n{word(f['dS2'])}", fontsize=10, va="top", color="#1b1b1b", linespacing=1.2)
    else:
        ax.text(1.0, 2.9, f"Groundwater: one body of water\nin {one_name}\n{word(f['dS1'] + f['dS2'])}", fontsize=10, va="top", color="#1b1b1b", linespacing=1.2)
    ax.text(7.6, H - 0.35, "Soil", fontsize=10, va="center", color="white")
    ax.set_title(f"Where the water of {f['name']} comes from and where it goes\nAverage year, 2017 to 2024, in millimetres over the village ({f['area']:,.0f} hectares)", loc="left", fontsize=11)
    fig.text(0.01, 0.01, "Water held in ponds, tanks and streams from one season to the next is not counted: what does not dry up, seep in or get used flows on downstream.\n"
             "Bold: flows of at least 5% of the rain. Arrows grow with the amount but are not in proportion. Layers, wells, pond and stream are not to scale. Amounts are the model's estimates.",
             fontsize=9, color="#6B6B6B", ha="left", va="bottom")
    fig.savefig(out)
    if check is not None:
        check(fig, out, final_width_in=13.8, min_pt=8)
    plt.close(fig)
