#!/usr/bin/env python
"""Replay a saved run with other model switches and compare (plan A7a: the substep scheme).

Usage: python scripts/93_replay_check.py <run folder> [SWITCH=value ...] [tag=<name>]
       e.g.  ... gw-var/E7t SUBSTEPS=1      (must reproduce the saved fit)
             ... gw-var/E7t SUBSTEPS=8      (the fitted parameters stepped about fortnightly)

Prints, for the run's fitted parameters replayed with the switches given: the well RMSE against the seasonal
changes the run was fitted to (all, shallow, deep), the difference from the saved fitted values, the hard-rock deep
store's mean net change and leakage by season, and the count of hard-rock MWS whose November borewell level is more
than 2 m deeper than May in at least half the years. Writes data/processed/replay_<tag>.csv.gz (terms per MWS and
season) in the run folder.
"""
import importlib.util
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RUN = Path(sys.argv[1])
ARGS = dict(a.split("=", 1) for a in sys.argv[2:] if "=" in a)
TAG = ARGS.pop("tag", "check")
ZF = ARGS.pop("zfinal", "1")
sw = json.loads((RUN / "switches.json").read_text()) if (RUN / "switches.json").exists() else {}
sw.update({k: v for k, v in ARGS.items() if k.isupper()})
sys.argv = [sys.argv[0], str(RUN), "mws=auto", "cycles=1"] + [f"{k}={v}" for k, v in sw.items()]
spec = importlib.util.spec_from_file_location("s95", ROOT / "scripts" / "95_scenarios.py")
s95 = importlib.util.module_from_spec(spec)
sys.modules["s95"] = s95
spec.loader.exec_module(s95)


def main():
    D, p = s95.setup()
    b49 = s95.b49
    zf_ = RUN / "data" / "processed" / "jointw_zfinal.npy"
    if zf_.exists() and ZF == "1":
        # the run's parameters at full precision (95 reads them from CSV files rounded to 3 decimals, which is enough
        # for queries but moves thresholds such as channel seepage at d0 by a little)
        zf = np.load(zf_)
        npz, nl = D.n_phys, len(D.lab)
        s95.j52.apply_withdrawal(D, zf[npz:npz + nl])
        p = s95.j53.params(D, zf[:npz], zf[npz + nl:])
        print(f"parameters from {zf_.name} (full precision)", flush=True)
    dd1, dd2, terms = b49.simulate(D, p, keep=True)
    t = pd.concat(terms, ignore_index=True)
    ob = D.ob[D.ob.source != "jaldoot"] if "source" in D.ob else D.ob
    pred = b49.predict_obs(D, ob, dd1, dd2)
    err = pred - ob.ddtw.values
    deep = ob.deep.values
    print(f"replay {RUN.name} with {ARGS}: wells (fitted changes, model at MWS scale) RMSE all "
          f"{np.sqrt(np.nanmean(err ** 2)):.2f}, shallow {np.sqrt(np.nanmean(err[~deep] ** 2)):.2f}, deep "
          f"{np.sqrt(np.nanmean(err[deep] ** 2)):.2f} m", flush=True)
    f_fit = RUN / "data" / "processed" / "jointw_pilots_mws.csv.gz"
    if f_fit.exists():
        e = pd.read_csv(f_fit, dtype={"uid": str}, usecols=["uid", "year", "season", "dtw1", "dtw2"])
        m = t.merge(e, on=["uid", "year", "season"], suffixes=("", "_fit"))
        print(f"against the saved run: max |dtw1 - fit| {np.nanmax(np.abs(m.dtw1 - m.dtw1_fit)):.4f} m, "
              f"max |dtw2 - fit| {np.nanmax(np.abs(m.dtw2 - m.dtw2_fit)):.4f} m (0 for the same scheme)", flush=True)
    hr = set(np.array(D.uids)[D.cls == "hard_rock"])
    h = t[t.uid.isin(hr)]
    g = h.groupby("season")[["dS2", "leakage", "W2", "recharge2"]].mean().reindex(["K", "R", "Z"])
    print("hard-rock deep store, mean mm by season (K/R/Z): net dS2 " + "/".join(f"{v:.0f}" for v in g.dS2) +
          ", leakage " + "/".join(f"{v:.0f}" for v in g.leakage) + ", W2 " + "/".join(f"{v:.0f}" for v in g.W2),
          flush=True)
    k = h[h.season == "K"].set_index(["uid", "year"]).dtw2
    z = h[h.season == "Z"].set_index(["uid", "year"]).dtw2
    rev = ((k - z.reindex(k.index)) > 2).groupby("uid").mean()
    print(f"November borewell level > 2 m deeper than May in at least half the years: {(rev >= 0.5).sum()} of "
          f"{len(rev)} hard-rock MWS", flush=True)
    out = RUN / "data" / "processed" / f"replay_{TAG}.csv.gz"
    t.to_csv(out, index=False)
    print(f"written {out}")


if __name__ == "__main__":
    main()
