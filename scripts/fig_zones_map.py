"""Map of the cropping zones of a sub-basin (use-case U6.2) with each zone's share, from the coarse zone raster
written by 104_zones_pilot.py.

Usage: python scripts/fig_zones_map.py <zones_pilot_<sub>_coarse.tif> name="Upper Krishna" out=<png>
Shares are counted on the pixels of the coarse raster (every 10th row and column of the 10 m raster).
"""
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.colors import ListedColormap
from PIL import Image

NAMES = ["High runoff (steep, ridge)", "Seasonal (kharif only)", "Mixed", "Perennial (dry-season crops)",
         "Cropped, set aside\n(canal, tank, river nearby)", "Other (forest, scrub, built-up)"]
COLS = ["#8C6D46", "#E8C547", "#9CCB86", "#1B7837", "#6BAED6", "#D9D9D9"]


def draw(tif, name, out):
    Image.MAX_IMAGE_PIXELS = None
    z = np.array(Image.open(tif))
    n = np.bincount(z.ravel(), minlength=7)[1:7]
    sh = 100 * n / n.sum()
    plt.rcParams.update({"font.size": 9, "axes.titlesize": 9, "axes.titlelocation": "left", "axes.spines.top": False,
                         "axes.spines.right": False, "xtick.labelsize": 7, "ytick.labelsize": 7})
    fig, (ax, bx) = plt.subplots(1, 2, figsize=(7.2, 4.0), gridspec_kw=dict(width_ratios=[1.55, 1]), layout="constrained")
    ax.imshow(z, cmap=ListedColormap(["white"] + COLS), vmin=0, vmax=6, interpolation="nearest")
    ax.set_axis_off()
    ax.set_title(f"{name}: zones from nine years of land use (pilot)")
    y = np.arange(6)[::-1]
    bx.barh(y, sh, color=COLS, edgecolor="#555555", linewidth=0.4)
    bx.set_yticks(y, NAMES)
    bx.set_xlabel("share of the sub-basin (%)")
    bx.set_xlim(0, max(sh) * 1.25)
    for yy, v in zip(y, sh):
        bx.text(v + 0.5, yy, f"{v:.0f}", va="center", fontsize=8)
    bx.set_title("Share by zone")
    fig.savefig(out, dpi=400, bbox_inches="tight")
    plt.close(fig)
    return dict(zip(["runoff", "seasonal", "mixed", "perennial", "aside", "other"], np.round(sh, 1).tolist()))


if __name__ == "__main__":
    kw = dict(a.split("=", 1) for a in sys.argv[2:])
    print(draw(sys.argv[1], kw.get("name", ""), kw.get("out", "zones_map.png")))
