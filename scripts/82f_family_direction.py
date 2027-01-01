#!/usr/bin/env python
"""Do the family's fits move the same way? Directional agreement of every store and flux across the family of fits.

Why (user, 1 Jan 2027): the family agreement on the cards compares sizes (within 20%). A parallel check asks less and
is more robust: for each store and flux, in what share of cases do all members of the family move in the same
direction from one season to the next, and from one year to the next? A family can disagree on how much the water
level falls in a drought and still agree that it falls.

Usage : python scripts/82f_family_direction.py runs=<main,member,...> sub=<sub> [mws=<uid>] [eps_mm=0.5] [eps_m=0.01]
Input : gw-var/<run>/data/processed/jointw_pilots_mws.csv.gz of each run (uid, year, season, stores and fluxes);
        a run named without a folder under gw-var is read from data/processed/jointw_pilots_mws.csv.gz
Method: per MWS and variable, the change between consecutive seasons (K -> R -> Z -> next K) and the change between
        the same season of consecutive years. A change smaller than eps in every member counts as "no change" and as
        agreement; otherwise the members agree when the sign is the same in all of them.
Output: data/processed/family_direction_<sub>.csv: variable, kind (season / year), scope (basin / example MWS),
        cases, share_agree, share_no_change; printed.
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

A = dict(a.split("=", 1) for a in sys.argv[1:] if "=" in a)
ROOT = Path(__file__).resolve().parents[1]
runs, sub, mws = A["runs"].split(","), A["sub"], A.get("mws")
EPS = {"mm": float(A.get("eps_mm", "0.5")), "m": float(A.get("eps_m", "0.01"))}
VARS = [("dtw1", "m", "shallow water level"), ("dtw2", "m", "deep water level"), ("dS1", "mm", "shallow storage change"),
        ("dS2", "mm", "deep storage change"), ("recharge", "mm", "rain recharge"), ("other_recharge", "mm", "other recharge"),
        ("seepage", "mm", "seepage from water bodies"), ("channel", "mm", "stream-bed seepage"), ("discharge", "mm", "drainage to streams"),
        ("leakage", "mm", "leakage to the deep store"), ("lateral", "mm", "sideways flow"), ("W1", "mm", "shallow pumping"),
        ("W2", "mm", "deep pumping"), ("spill", "mm", "quick spill")]
SE = {"K": 0, "R": 1, "Z": 2}
T = []
for r in runs:
    f = ROOT / "gw-var" / r / "data" / "processed" / "jointw_pilots_mws.csv.gz"
    if not f.exists():
        f = ROOT / "data" / "processed" / "jointw_pilots_mws.csv.gz"
    t = pd.read_csv(f, dtype={"uid": str})
    t["t"] = t.year * 3 + t.season.map(SE)
    T.append(t.sort_values(["uid", "t"]).reset_index(drop=True))
    print(r, f, len(t), flush=True)
base = T[0][["uid", "t"]]
for t in T[1:]:
    if len(t) != len(base) or not (t.uid.values == base.uid.values).all() or not (t.t.values == base.t.values).all():
        raise SystemExit("the runs do not hold the same MWS and seasons")
rows = []
for v, unit, name in VARS:
    if not all(v in t.columns for t in T):
        continue
    X = np.stack([t[v].to_numpy(float) for t in T])                 # member x (uid, t)
    n_t = base.groupby("uid").t.size().iloc[0]
    X = X.reshape(len(T), -1, n_t)                                   # member x uid x time
    uids = base.uid.to_numpy().reshape(-1, n_t)[:, 0]
    for kind, lag in (("season", 1), ("year", 3)):
        D = X[:, :, lag:] - X[:, :, :-lag]
        small = (np.abs(D) < EPS[unit]).all(axis=0)
        same = (np.sign(D) == np.sign(D[0])).all(axis=0)
        ok = small | same
        for scope, sel in (("basin", np.ones(len(uids), bool)), ("example", uids == mws)):
            if sel.any():
                rows.append(dict(variable=v, name=name, kind=kind, scope=scope, cases=int(ok[sel].size),
                                 share_agree=float(ok[sel].mean()), share_no_change=float(small[sel].mean())))
R = pd.DataFrame(rows)
out = ROOT / "data" / "processed" / f"family_direction_{sub}.csv"
R.to_csv(out, index=False)
print(R.round(3).to_string())
for scope in R.scope.unique():
    for kind in ("season", "year"):
        x = R[(R.scope == scope) & (R.kind == kind)]
        print(f"{scope}, {kind} to {kind}: stores and fluxes moving the same way in all {len(runs)} fits: "
              f"{(x.share_agree * x.cases).sum() / x.cases.sum():.1%} of cases")
print("written", out)
