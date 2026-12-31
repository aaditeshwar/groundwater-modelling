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


SEASON = {"K": "Monsoon season (June to October)", "R": "Winter season (November to February)", "Z": "Summer season (March to May)"}


def flows(csv, vill, season=None):
    """season: K, R or Z for one season's account (mean over the years) in place of the whole year's (31 Dec 2026)"""
    v = pd.read_csv(csv)
    x = v[v.vill_id == vill]
    area = x.area_ha.iloc[0]
    if season:
        x = x[x.season == season]
    cols = COLS + [c for c in ("lateral_in", "lateral2") if c in x.columns]
    a = x.groupby("year")[cols].sum().mean() / area / 10
    f = {k: float(v_) for k, v_ in a.items()}
    if "lateral_in" in f:   # sideways flow: in from higher neighbours, out to lower ones (user, 31 Dec 2026)
        f["lateral"] = f["lateral"] + f.get("lateral2", 0.0)
        f["lat_in"], f["lat_out"] = f["lateral_in"], f["lateral_in"] - f["lateral"]
    f["area"] = float(area)
    if season:
        f["period"] = SEASON[season]
    f["name"] = str(x.vill_name.iloc[0]).title()
    f["seep_in"] = f["channel"] + f["seepage"] + f["other_recharge"] + f["return"]
    f["hai"] = f["homes_animals_gw"] + f["gw_out_industry"]
    lo = f["dS2"] + f["W2"]
    f["leak"] = (lo, lo + f["hai"])
    return f


ROCK = {"granite_gneiss": "granite and gneiss", "basalt": "basalt", "schist_quartzite": "schist and quartzite", "sedimentary": "sandstone, limestone and shale",
        "alluvium": "alluvium"}


def region_params(final_dir, run, uid, sy_top, mult):
    """The fitted values of the kind of ground (rock x rain band) the MWS belongs to, for the panel under the diagram
    (user, 31 Dec 2026: show the inferred parameters beside the picture). From the main fit's jointw_params.csv and
    map_depth.csv. Meanings as in 49: R = a x CGWB block recharge; D = k x Sy1 x max(d0 - depth, 0) a season;
    L = c x (deep depth - shallow depth), mm a season; above sy_top metres the yield is mult times Sy1."""
    from pathlib import Path
    d = Path(final_dir) / "gw-var" / run / "data" / "processed"
    reg = pd.read_csv(d / "map_depth.csv", dtype={"uid": str}).set_index("uid").loc[uid, "region"]
    p = pd.read_csv(d / "jointw_params.csv").set_index("region").loc[reg].to_dict()
    rock, band = reg.split("|")
    band = {"P<750": "rain under 750 mm a year", "P750-1000": "rain 750 to 1,000 mm a year", "P>1000": "rain over 1,000 mm a year"}.get(band, band)
    p.update(region=reg, rock=ROCK.get(rock, rock.replace("_", " ")), band=band, sy_top=sy_top, mult=mult)
    # the model's November and May open-well levels at the example MWS over the years, for the depth strip
    import glob, json
    cf = glob.glob(str(Path(final_dir) / "data" / "processed" / f"card_facts_{run}_{uid}.json"))
    if cf:
        u1 = json.load(open(cf[0]))["facts"].get("u1", {})
        if "nov_open_min" in u1:
            p["nov"] = (u1["nov_open_min"], u1["nov_open_max"]); p["may"] = (u1["may_open_min"], u1["may_open_max"])
    return p


def params_lines(p, two):
    g = lambda v: f"{v:.0f}" if v >= 9.5 else f"{v:.1f}"
    sy = p["sy1"] * 1000
    L = [f"{'Shallow ground' if two else 'The ground'} holds about {g(sy)} mm of water for each metre the water level rises or falls" + ("," if p["mult"] > 1 else ".")]
    if p["mult"] > 1:   # alluvium has no top zone in the model (49: the multiplier applies to hard rock and one-store rock only)
        L += [f"   and about {g(sy * p['mult'])} mm for each metre in the top {p['sy_top']:g} m below the surface."]
    L += [
         f"Groundwater drains to streams only while it stands shallower than {g(p['d0'])} m; each season about {100 * p['k']:.0f}% of the water above that level drains.",
         f"Rain recharge is {p['a']:.1f} times the official (CGWB) estimate for the block{' (the most the fit was allowed)' if 1.19 <= p['a'] < 1.21 else ''}, spread over seasons by the rain left after runoff and plant use."]
    if two:
        L += [f"Leakage to the deep rock: about {g(p['c'])} mm a season for each metre the deep water level lies below the shallow one.",
              f"Deep rock holds about {g(p['sy2'] * 1000)} mm of water for each metre of level change."]
    L += [f"Sideways flow to neighbours: the ground passes about {g(p['T_m2_per_day'])} m\u00b2 of water a day through each metre of width, per unit slope of the water table."]
    return L


def draw(f, out, two=True, rock1="weathered rock", rock2="cracks of hard rock", one_name="sandstone, limestone\nand shale", check=None, params=None):
    PH = 6.9 if params else 0.0     # room below the block for the panel of fitted values
    fig, ax = plt.subplots(figsize=(13.8, 6.9 * (14.2 + PH) / 14.2))
    ax.set_xlim(-8.6, 29.6); ax.set_ylim(-1.6 - PH, 12.6); ax.axis("off")
    if params:
        import textwrap
        BX = 0.4      # the list of fitted values starts here; the depth strip stands to its left
        head = (f"What the model has worked out for this kind of ground ({params['rock']}, {params['band']}), "
                f"from {int(params['n_changes']):,} well readings in such ground")
        ax.text(BX, -1.2, "\n".join(textwrap.wrap(head, 105)), fontsize=10, fontweight="bold", color="#1b1b1b", va="top", linespacing=1.2)
        rows = []
        for l in params_lines(params, two):
            w = textwrap.wrap(l.strip(), 112)
            rows += [("   " if l.startswith("   ") else "\u2022 ") + w[0]] + ["   " + x for x in w[1:]]
        ax.text(BX, -2.35, "\n".join(rows), fontsize=10, color="#1b1b1b", va="top", linespacing=1.35)
        # depth strip, to scale (31 Dec 2026): the top zone, the depth above which groundwater drains to streams, and
        # where the model puts the water after the monsoon and at the end of summer, on one ruler of metres below ground
        deep = max(params["d0"], params["sy_top"] if params["mult"] > 1 else 0, params.get("may", (0, 0))[1]) * 1.12
        X0, X1, Y0, Y1 = -7.2, -5.8, -2.6, -6.3
        yy = lambda m: Y0 + (Y1 - Y0) * m / deep
        ax.text(X0 - 1.0, -1.2, "Depths below ground,\nto scale", fontsize=10, fontweight="bold", color="#1b1b1b", va="top", linespacing=1.2)
        ax.add_patch(Rectangle((X0, Y1), X1 - X0, Y0 - Y1, fc="#e3d3b5", ec="#5a5148", lw=0.8))
        if params["mult"] > 1:
            ax.add_patch(Rectangle((X0, yy(params["sy_top"])), X1 - X0, Y0 - yy(params["sy_top"]), fc="#c9b48a", ec="none"))
        ax.plot([X0, X1], [yy(params["d0"])] * 2, color="#2171b5", lw=1.6, ls="--")
        step = 5 if deep > 12 else 2
        for m in range(0, int(deep) + 1, step):
            ax.plot([X0 - 0.25, X0], [yy(m)] * 2, color="#5a5148", lw=0.8)
            ax.text(X0 - 0.4, yy(m), f"{m} m", fontsize=9, ha="right", va="center", color="#1b1b1b")
        if params["mult"] > 1:
            ax.text(X1 + 0.3, yy(params["sy_top"] / 2), f"top zone: holds\n{params['mult']:g} times as much", fontsize=9, va="center", color="#1b1b1b", linespacing=1.1)
        ax.text(X1 + 0.3, yy(params["d0"]), f"drains to streams\nabove {params['d0']:.0f} m", fontsize=9, va="center", color="#08519c", linespacing=1.1)
        for key, xc, col in (("nov", X0 + 0.45, "#2171b5"), ("may", X0 + 0.95, "#c0601a")):
            if key in params:
                a_, b_ = params[key]
                ax.plot([xc, xc], [yy(a_), yy(b_)], color=col, lw=5, solid_capstyle="butt")
        if "nov" in params:
            ax.text(X0 - 1.0, Y1 - 0.3, f"Model's water level over the years:\nNovember {params['nov'][0]:.0f} to {params['nov'][1]:.0f} m (blue),\nMay {params['may'][0]:.0f} to {params['may'][1]:.0f} m (orange)",
                    fontsize=9, va="top", color="#1b1b1b", linespacing=1.15)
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
    n1 = lambda v: f"{v:,.0f}" if v >= 9.5 else f"{v:.1f}"
    sums = (f"in {n1(f['lat_in'])} \u2212 out {n1(f['lat_out'])} = net {n1(abs(lat))} mm {'in' if lat >= 0 else 'out'}") if "lat_in" in f else None
    if lat >= 0:
        arrow((-2.4, ymid), (0.8, ymid), lat, DB)
        lab(-2.6, ymid, "Sideways through the ground,\nfrom and to neighbours" if sums else "Sideways through the ground\nfrom neighbours (net)", sums or lat, big=lat >= BIG, ha="right", va="center")
    if two:
        arrow((1.6, ys[1] + 0.75), (1.6, ys[1] - 0.95), max(sum(f["leak"]) / 2, 0.1), DB)
        lo, hi = max(f["leak"][0], 0), max(f["leak"][1], 0)
        lab(LX, 1.4, "Leaks down from the shallow\nto the deep groundwater", f"{lo:.0f} to {hi:.0f} mm" if round(hi) > round(lo) else num(lo), big=lo >= BIG, ha="right", va="center")
        lead((LX + 0.1, 1.5), (1.45, ys[1] - 0.5))
    # ---- on and above the surface: three tiers of labels
    arrow((2.7, 7.55), (2.7, 12.0), f["soil_held"], GR); lab(3.75, 11.5, "Held in the soil, used by crops, trees and grass", f["soil_held"], ha="left", va="center")
    arrow((9.3, 6.85), (7.35, 6.85), f["Q"], BL)
    lab(5.9, 10.05, "Runs off to ponds and streams", f["Q"], ha="left", va="center"); lead((8.3, 9.6), (8.3, 7.1))
    arrow((4.9, 7.2), (4.9, 8.9), f["ponds_evaporation"], BL); lab(5.3, 8.5, "Dries up", f["ponds_evaporation"] if f["ponds_evaporation"] >= 0.05 else "under\n0.1 mm", ha="left", va="center")   # narrow, so it clears the well label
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
        arrow((W + dx - 0.6, 1.3 + dy), (RX - 0.3, 1.3 + dy), -lat, DB); lab(RX, 1.3 + dy - 0.6, "Sideways through the ground,\nfrom and to neighbours" if sums else "Sideways through the ground\nto neighbours (net)", sums or -lat, big=-lat >= BIG, ha="left", va="center")
    # ---- what is held
    word = lambda d: f"{'gains' if d >= 0 else 'loses'} {abs(d):.0f} mm {'this season' if 'period' in f else 'a year'}"
    if two:
        ax.text(5.9, ys[2] - 0.2, f"Shallow groundwater\nin {rock1}\n{word(f['dS1'])}", fontsize=10, va="top", color="#1b1b1b", linespacing=1.2)
        ax.text(5.9, 2.5, f"Deep groundwater\nin {rock2}\n{word(f['dS2'])}", fontsize=10, va="top", color="#1b1b1b", linespacing=1.2)
    else:
        ax.text(1.0, 2.9, f"Groundwater: one body of water\nin {one_name}\n{word(f['dS1'] + f['dS2'])}", fontsize=10, va="top", color="#1b1b1b", linespacing=1.2)
    ax.text(7.6, H - 0.35, "Soil", fontsize=10, va="center", color="white")
    ax.set_title(f"Where the water of {f['name']} comes from and where it goes\n{f.get('period', 'Average year')}, 2017 to 2024, in millimetres over the village ({f['area']:,.0f} hectares)", loc="left", fontsize=11)
    fig.text(0.01, 0.01, "Water held in ponds, tanks and streams from one season to the next is not counted: what does not dry up, seep in or get used flows on downstream.\n"
             "Bold: flows of at least 5% of the rain. Arrows grow with the amount but are not in proportion. Layers, wells, pond and stream are not to scale. Amounts are the model's estimates.",
             fontsize=9, color="#6B6B6B", ha="left", va="bottom")
    fig.savefig(out)
    if check is not None:
        check(fig, out, final_width_in=13.8, min_pt=8)
    plt.close(fig)
    return params


def seasons(csv, vill, out, two=True, **kw):
    """the three seasons' accounts stacked in one picture (user, 31 Dec 2026: pictorial ways to explain the model)"""
    import tempfile
    from PIL import Image
    ims = []
    for se in "KRZ":
        t = tempfile.NamedTemporaryFile(suffix=".png", delete=False).name
        draw(flows(csv, vill, se), t, two=two, **kw)
        ims.append(Image.open(t).convert("RGB"))
    w = max(i.width for i in ims)
    im = Image.new("RGB", (w, sum(i.height for i in ims)), "white")
    y = 0
    for i in ims:
        im.paste(i, (0, y)); y += i.height
    im = im.resize((im.width // 2, im.height // 2), Image.LANCZOS)   # three diagrams at full size are too heavy for the page
    im.save(out, optimize=True)
    return [flows(csv, vill, se) for se in "KRZ"]
