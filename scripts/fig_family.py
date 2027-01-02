#!/usr/bin/env python
"""Two grids on how far a family of equally good fits agrees, for all sub-basins at once.

Why: the cards quote one fit; the family (same data, different defensible settings) says how much an answer depends
on settings the data cannot choose between. Two questions are asked of it: do the members agree on the SIZE of each
card's headline number (within the card script's line, 20%), and, asking less, do they move every store and flux in
the same DIRECTION from season to season and year to year (82f_family_direction.py).

Use (as a module; nothing is read from the command line so that a notebook cell or an API can call it):
    size_grid(basins, out)        basins = [(name, card_facts json of the example MWS), ...]
    direction_grid(basins, out)   basins = [(name, family_direction csv), ...]
Input : card_facts_<RUN>_<uid>.json written by 82_card_facts.py with family= (facts.family: members, tol, outputs);
        family_direction_<sub>.csv written by 82f_family_direction.py.
Output: one PNG each; both return the numbers drawn (for captions and for checking a text against the picture).
"""
import json

import matplotlib
import numpy as np
import pandas as pd

matplotlib.use("Agg")
import matplotlib.pyplot as plt

KEYS = [("U1", "Level\nin May"), ("U1.2", "Level in\nNovember"), ("U2", "Best\nmonsoon\ngain"), ("U3", "Fall after\nthree\ndroughts"),
        ("U4", "A textile\nunit"), ("U5", "Room\nfor new\nborewells"), ("U6", "Sugarcane\nin place\nof jowar")]
VARS = [("dtw1", "Shallow water level"), ("dtw2", "Deep water level"), ("dS1", "Shallow storage"), ("dS2", "Deep storage"),
        ("recharge", "Rain recharge"), ("seepage", "Seepage from water bodies"), ("channel", "Stream-bed seepage"),
        ("discharge", "Drainage to streams"), ("leakage", "Leakage to the deep store"), ("lateral", "Sideways flow"),
        ("W1", "Shallow pumping"), ("W2", "Deep pumping")]


def _bare(ax):
    ax.tick_params(length=0)
    ax.xaxis.tick_top()
    for sp in ax.spines.values():
        sp.set_visible(False)


def size_grid(basins, out):
    """Spread of each card's headline number across the family, % of the middle value; a tick where within the line."""
    S = np.full((len(basins), len(KEYS)), np.nan)
    A = np.zeros_like(S, bool)
    rows, tols = [], set()
    for i, (name, path) in enumerate(basins):
        f = json.load(open(path))["facts"]["family"]
        tols.add(f["tol"])
        rows.append(f"{name} ({len(f['members'])} fits)")
        for j, (q, _) in enumerate(KEYS):
            if q in f["outputs"]:
                S[i, j], A[i, j] = 100 * f["outputs"][q]["spread"], bool(f["outputs"][q]["agree"])
    if len(tols) != 1:
        raise SystemExit(f"the card facts were made with different agreement lines: {tols}")
    tol = 100 * tols.pop()
    fig, ax = plt.subplots(figsize=(8.6, 5.0), layout="constrained")
    im = ax.imshow(np.clip(S, 0, 100), cmap="Oranges", vmin=0, vmax=100, aspect="auto")
    for i in range(S.shape[0]):
        for j in range(S.shape[1]):
            t = "\u2013" if np.isnan(S[i, j]) else f"{S[i, j]:.0f}%" + (" \u2713" if A[i, j] else "")
            ax.text(j, i, t, ha="center", va="center", fontsize=9, color="white" if S[i, j] > 60 else "#1b1b1b")
    ax.set_xticks(range(len(KEYS)), [n for _, n in KEYS])
    ax.set_yticks(range(len(rows)), rows)
    _bare(ax)
    cb = fig.colorbar(im, ax=ax, shrink=0.85, pad=0.02)
    cb.set_label("Spread across the family of fits,\n% of the middle value")
    cb.set_ticks([0, tol, 50, 100])
    fig.suptitle(f"How far equally good versions of the model agree in size, card by card (\u2713 = within {tol:.0f}%)",
                 x=0.01, ha="left", fontsize=11)
    fig.savefig(out)
    return fig, {"tol": tol, "agree_total": int(A.sum()), "cells": int(A.size),
                 "agree_by_card": dict(zip([q for q, _ in KEYS], A.sum(axis=0).tolist())),
                 "agree_by_basin": dict(zip([b[0] for b in basins], A.sum(axis=1).tolist())),
                 "spread": {b[0]: dict(zip([q for q, _ in KEYS], np.round(S[i], 0).tolist())) for i, b in enumerate(basins)}}


def direction_grid(basins, out, members=None):
    """Share of MWS-by-time cases in which every member moves a store or flux the same way; season and year steps."""
    D = [pd.read_csv(p) for _, p in basins]
    fig, axs = plt.subplots(2, 1, figsize=(9.6, 9.6), layout="constrained")
    summ = {}
    for ax, kind, ttl in zip(axs, ("season", "year"), ("From one season to the next", "From one year to the next (same season)")):
        G = np.full((len(basins), len(VARS)), np.nan)
        ov = []
        for i, d in enumerate(D):
            x = d[(d.scope == "basin") & (d.kind == kind)].set_index("variable")
            ov.append(100 * (x.share_agree * x.cases).sum() / x.cases.sum())
            for j, (v, _) in enumerate(VARS):
                if v in x.index:
                    G[i, j] = 100 * x.share_agree[v]
        im = ax.imshow(G, cmap="Greens", vmin=50, vmax=100, aspect="auto")
        for i in range(G.shape[0]):
            for j in range(G.shape[1]):
                ax.text(j, i, "\u2013" if np.isnan(G[i, j]) else f"{G[i, j]:.0f}", ha="center", va="center", fontsize=9,
                        color="white" if G[i, j] > 85 else "#1b1b1b")
        ax.set_xticks(range(len(VARS)), [n for _, n in VARS], rotation=35, ha="left", rotation_mode="anchor")
        lab = [f"{b[0]}" + (f" ({members[b[0]]} fits)" if members else "") + f": {o:.0f}% overall" for b, o in zip(basins, ov)]
        ax.set_yticks(range(len(basins)), lab)
        _bare(ax)
        ax.set_xlabel(ttl, loc="left", fontsize=10, labelpad=6)
        summ[kind] = {"overall": dict(zip([b[0] for b in basins], np.round(ov, 0).tolist())),
                      "lowest_by_variable": {n: float(np.nanmin(G[:, j])) for j, (_, n) in enumerate(VARS) if np.isfinite(G[:, j]).any()}}
    cb = fig.colorbar(im, ax=axs, shrink=0.55, pad=0.02)
    cb.set_label("Cases in which every fit of the family moves\nthe store or flux the same way (%)")
    fig.suptitle("Do equally good versions of the model move the same way? Every store and flux, all micro-watersheds",
                 x=0.01, ha="left", fontsize=11)
    fig.savefig(out)
    return fig, summ
