"""Figure: schematic cross-section of a micro-watershed (MWS) with the four stores and the flows of the closed balance.

Notation follows docs/BALANCE_METHODOLOGY.md. Saves docs/figures/fig_cross_section.png (run from the repo root).
"""
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.patches import FancyArrowPatch, Polygon, Rectangle

try:
    apply_figure_style(sizes=(9, 8, 7))  # noqa: F821  (figure helpers, when loaded)
except NameError:
    plt.rcParams.update({"font.size": 9, "axes.spines.top": False, "axes.spines.right": False})

C_SOIL, C_S1, C_S2, C_WATER, C_ROCK = "#d9c39a", "#9ecae1", "#4292c6", "#6baed6", "#bdbdbd"
C_IN, C_OUT, C_USE = "#08519c", "#b2182b", "#4d7f3a"

fig, ax = plt.subplots(figsize=(7.2, 4.9))
ax.set_xlim(0, 100)
ax.set_ylim(-60, 22)
ax.axis("off")

x = np.linspace(0, 100, 200)
ground = 8 + 3 * np.sin(x / 100 * np.pi) - 2.5 * np.exp(-((x - 62) / 6) ** 2)
soil_bot = ground - 7
wt = soil_bot - 6 - 1.2 * np.sin(x / 100 * np.pi)          # shallow water table (depth d1)
s1_bot = soil_bot - 22                                      # base of weathered zone
s2_bot = np.full_like(x, -55)

ax.fill_between(x, s1_bot, s2_bot, color=C_S2, alpha=0.55, lw=0)
ax.fill_between(x, wt, s1_bot, color=C_S1, alpha=0.8, lw=0)
ax.fill_between(x, soil_bot, wt, color="#eeeeee", lw=0)
ax.fill_between(x, ground, soil_bot, color=C_SOIL, lw=0)
ax.plot(x, ground, color="black", lw=1)
ax.plot(x, wt, color=C_IN, lw=1.2, ls="--")
pond = (x > 55) & (x < 69)
ax.fill_between(x[pond], ground[pond], np.minimum(ground[pond] + 0.0, 8.2), where=None, color=C_WATER, lw=0)
ax.add_patch(Polygon([[55.5, 7.6], [68.5, 7.6], [65, 5.4], [59, 5.4]], closed=True, color=C_WATER, lw=0))

# store labels
ax.text(3, 5.3, "Soil (root zone)  θ", fontsize=8, va="center")
ax.text(3, -3.6, "Unsaturated zone", fontsize=7, color="#6B6B6B", va="center")
ax.text(3, -16, "Shallow aquifer S₁\n(weathered zone; dug wells)\nspecific yield Sy₁, depth to water d₁",
        fontsize=8, va="center")
ax.text(3, -44, "Deep aquifer S₂ (fractured rock; bore and tube wells)\nstorage coefficient Sy₂, head depth d₂",
        fontsize=8, va="center", color="white")
ax.text(70, 9.6, "Tank / pond  V", fontsize=8, ha="left")
ax.annotate("water table", xy=(93, wt[186]), xytext=(93, 0.5), fontsize=7, color=C_IN, ha="center",
            arrowprops=dict(arrowstyle="-", lw=0.6, color=C_IN))


def arr(x0, y0, x1, y1, c, label, tx, ty, ha="left"):
    ax.add_patch(FancyArrowPatch((x0, y0), (x1, y1), arrowstyle="-|>", mutation_scale=9, lw=1.3, color=c))
    if label:
        ax.text(tx, ty, label, color=c, fontsize=8, ha=ha, va="center",
                bbox=dict(boxstyle="round,pad=0.15", fc="white", ec="none", alpha=0.85))


# atmosphere
arr(22, 21, 22, 12.5, C_IN, "P", 23, 18)
arr(31, 12, 31, 20.5, C_USE, "ET_c, ET_t, ET_x", 32, 18)
arr(62, 9.5, 62, 15.5, C_USE, "E_w", 63, 14)
arr(38, 12.3, 54, 8.6, C_OUT, "Q", 44, 13.2)
# soil to aquifer
arr(20, 1.5, 20, -10, C_IN, "R_r (recharge)", 21, -1.5)
arr(62, 5.2, 62, -9, C_IN, "R_s (seepage)", 63, -5.5)
arr(40, -12, 40, 3.5, C_USE, "W₁ (dug wells);\nR_ret back", 41, -6.5)
arr(80, -9, 80, 5.3, C_USE, "U_t (trees)", 81, -3.5)
# within aquifer
arr(96, -15, 99.5, -15, C_OUT, "D (drainage\n to streams)", 99, -19.5, ha="right")
arr(0.5, -27, 4.5, -27, C_IN, "", 0, 0)
arr(95.5, -27, 99.5, -27, C_OUT, "", 0, 0)
ax.text(50, -26.8, "F (lateral flow between MWS, Darcy: T·∇H)", fontsize=8, ha="center", color="#333333")
arr(36, -29.5, 36, -38, C_IN, "L (leakage)", 37, -33.5)
arr(52, -48, 52, 3.5, C_USE, "W₂ (bore wells)", 53, -36)
arr(84, -47, 84, -31, C_OUT, "W_ind, W_d", 85, -40)

ax.set_title("Stores and flows of the closed balance in one micro-watershed", loc="left")
handles = [Rectangle((0, 0), 1, 1, color=c) for c in [C_IN, C_OUT, C_USE]]
ax.legend(handles, ["inflow to a store", "outflow from the MWS", "use (evaporation, pumping, uptake)"],
          loc="lower center", bbox_to_anchor=(0.5, -0.07), ncol=3, frameon=False, fontsize=7)
# Shows: Schematic cross-section of an MWS: soil, tank, shallow aquifer S1 and deep aquifer S2 with rain P, runoff Q, ET by cover, open-water evaporation, recharge R_r, seepage R_s, pumping W1/W2 with return flow, tree uptake U_t, drainage D, lateral flow F, leakage L, industry and homes W_ind, W_d.
# Methods:
# 1. Schematic, not to scale; store and flow names as defined in BALANCE_METHODOLOGY.md section 3.
fig.savefig("docs/figures/fig_cross_section.png")
