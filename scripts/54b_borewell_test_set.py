#!/usr/bin/env python
"""Borewell test set: how well a fit predicts the seasonal change at deep stations it never saw (2026-12-29).

Usage: python scripts/54b_borewell_test_set.py <run dir, e.g. gw-var/E30a3> [regions=data/interim/mws_regions_pilots.csv]

WHY: the fits see few borewells (about 50 in the upper Krishna, 13 in the upper Bhima), and leaving districts out
of those says little. India-WRIS telemetric bore wells and piezometers (09m; mostly 2022 onwards) are not in the
fit. Entering them as targets did not improve prediction at wells left out (methodology 6.4), so they are kept out
and used as an independent test: every candidate main fit is scored on them, and the paper reports borewell skill
from this table.

Reads   data/interim/wells_tele_deep_pilots.csv.gz   (09m)
        data/interim/wells_mws_pilots.csv            (the manual wells; a telemetric station whose id, or its id
                                                      without the KAGW prefix, is among them is left out)
        <run>/data/processed/jointw_pilots_mws.csv.gz (the fit's deep-store depth dtw2 at the end of each season)
Writes  <run>/data/processed/borewell_test_set.csv: per span (May-November, November-May) and region: changes, wells,
        error of the model, of "no change" and of the span's median change (m; root mean square, and mean absolute, which
        a few very large changes at pumped stations do not dominate), correlation, medians; printed.
The model value is the change of the MWS's deep-store depth over the span, with no well factor.
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
ARGS = dict(a.split("=", 1) for a in sys.argv[2:] if "=" in a)
RUN = Path(sys.argv[1]) if Path(sys.argv[1]).is_absolute() else ROOT / sys.argv[1]
I = ROOT / "data" / "interim"


def main():
    t = pd.read_csv(I / "wells_tele_deep_pilots.csv.gz", dtype={"station_id": str, "uid": str})
    man = pd.read_csv(I / "wells_mws_pilots.csv", dtype=str)
    have = set(man.station_id) | set(man.station_id.str.replace(r"^(W|KAGW)", "", regex=True))
    twin = t.station_id.isin(have) | t.station_id.str.replace(r"^KAGW", "", regex=True).isin(have)
    n_all = t.station_id.nunique()
    t = t[~twin]
    t = t[~(t.well_depth_m.notna() & (t.dtw_m > t.well_depth_m + 2))]  # deeper than the well: as the fit's own check
    m = pd.read_csv(RUN / "data/processed/jointw_pilots_mws.csv.gz", dtype={"uid": str},
                    usecols=["uid", "year", "season", "dtw2"])
    d2 = m.set_index(["uid", "year", "season"]).dtw2
    p = t.pivot_table(index=["station_id", "uid", "year"], columns="season", values="dtw_m").reset_index()
    rows = []
    for _, r in p.iterrows():
        y, u = int(r.year), r.uid
        may, nov = r.get("season2", np.nan), r.get("season4", np.nan)
        if np.isfinite(may) and np.isfinite(nov) and (u, y, "K") in d2.index and (u, y - 1, "Z") in d2.index:
            rows.append((r.station_id, u, y, "May-November", nov - may, d2[(u, y, "K")] - d2[(u, y - 1, "Z")]))
        nxt = p[(p.station_id == r.station_id) & (p.year == y + 1)]
        if np.isfinite(nov) and len(nxt) and np.isfinite(nxt.iloc[0].get("season2", np.nan)) \
                and (u, y, "Z") in d2.index and (u, y, "K") in d2.index:
            rows.append((r.station_id, u, y, "November-May", nxt.iloc[0]["season2"] - nov,
                         d2[(u, y, "Z")] - d2[(u, y, "K")]))
    c = pd.DataFrame(rows, columns=["station_id", "uid", "year", "span", "obs", "model"])
    reg = Path(ARGS.get("regions", I / "mws_regions_pilots.csv"))
    c["region"] = "all"
    if reg.exists():
        g = pd.read_csv(reg, dtype=str)
        col = next((k for k in ("region", "cls", "class") if k in g.columns), None)
        if col:
            c["region"] = c.uid.map(g.set_index("uid")[col]).fillna("unknown")
    rm = lambda x: float(np.sqrt(np.mean(np.square(x))))  # noqa: E731
    out = []
    for (span, region), x in list(c.assign(region="all").groupby(["span", "region"])) + list(c.groupby(["span", "region"])):
        if len(x) < 20:
            continue
        out.append(dict(span=span, region=region, changes=len(x), wells=x.station_id.nunique(),
                        rmse_model=rm(x.model - x.obs), rmse_no_change=rm(x.obs), rmse_span_median=rm(x.obs - x.obs.median()),
                        mae_model=float((x.model - x.obs).abs().mean()), mae_no_change=float(x.obs.abs().mean()),
                        mae_span_median=float((x.obs - x.obs.median()).abs().mean()),
                        r=float(np.corrcoef(x.obs, x.model)[0, 1]) if x.model.std() > 0 else np.nan,
                        median_obs=float(x.obs.median()), median_model=float(x.model.median())))
    o = pd.DataFrame(out).drop_duplicates(["span", "region"]).round(2)
    o.to_csv(RUN / "data/processed/borewell_test_set.csv", index=False)
    print(f"{t.station_id.nunique()} telemetric deep stations not in the manual record (of {n_all}); "
          f"{len(c)} seasonal changes at {c.station_id.nunique()} stations, years {c.year.min()}-{c.year.max()}")
    print(o.to_string(index=False))
    both = rm(c.model - c.obs), rm(c.obs)
    print(f"both spans: model {both[0]:.2f} m, no change {both[1]:.2f} m; skill against no change "
          f"{1 - both[0] ** 2 / both[1] ** 2:+.2f}")


if __name__ == "__main__":
    main()
