"""Per-MWS covariates for the joint model (script 53), from CoRE static layers fetched by 08b and the district
LULC fetched by 08c.

Why: the well factor A_w (how much a well swings relative to its MWS) and the natural-discharge rate k should
depend on where the MWS sits in the landscape: dense drainage drains the aquifer faster after the monsoon,
valleys and plains hold water longer than ridges and slopes, forested MWS pump less.

Columns (data/interim/mws_covariates_pilots.csv):
  drain_density      drainage_density_weighted (km/km2)
  plain, valley, ridge, slope   terrain shares (%): plain_area, valley_area, ridge_area, hill_slope + slopy
  terrain_cluster    terrain_cluster_id
  hi_order_share     % of the MWS draining into stream order >= 4 (stream_order layer)
  mean_order         area-weighted mean stream order
  canal              1 if a canal crosses the MWS
  forest_share       tree/forest share of the MWS area, mean 2017-2024 (district LULC)
Usage: python scripts/09i_mws_covariates.py [repo_root]
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parents[1]
S = ROOT / "data" / "raw" / "core_stack" / "static"


def read(name):
    f = S / f"{name}.csv"
    if not f.exists():
        print(f"missing {f.name}")
        return None
    return pd.read_csv(f, dtype={"uid": str}).drop_duplicates("uid").set_index("uid")


def main():
    uids = pd.read_csv(ROOT / "data/interim/mws_fortnight_pilots.csv.gz", usecols=["uid"], dtype={"uid": str}).uid.unique()
    out = pd.DataFrame(index=pd.Index(uids, name="uid"))
    dd = read("drainage_density")
    if dd is not None:
        out["drain_density"] = dd.drainage_density_weighted
    te = read("terrain")
    if te is not None:
        out["plain"], out["valley"], out["ridge"] = te.plain_area, te.valley_area, te.ridge_area
        out["slope"] = te.hill_slope_area.fillna(0) + te.slopy_area.fillna(0)
        out["terrain_cluster"] = te.terrain_cluster_id
    so = read("stream_order")
    if so is not None:
        hi, mo = {}, {}
        for u, o, v in zip(so.index, so["order"], so["value"]):
            try:
                o = np.array([float(x) for x in json.loads(o)])
                v = np.array([float(x) for x in json.loads(v)])
            except (TypeError, ValueError):
                continue
            if v.sum() > 0:
                hi[u] = v[o >= 4].sum() / v.sum() * 100
                mo[u] = (o * v).sum() / v.sum()
        out["hi_order_share"] = pd.Series(hi)
        out["mean_order"] = pd.Series(mo)
    ca = S / "canal.csv"
    if ca.exists():
        c = pd.read_csv(ca, dtype={"uid": str})
        out["canal"] = out.index.isin(c.uid).astype(float)
    lu = [f for f in [ROOT / "data/raw/core_stack/district_lulc/lulc_vector.csv",
                      ROOT / "data/raw/core_stack/district_lulc/lulc_vector_batch.csv"] if f.exists()]
    if lu:
        l = pd.concat([pd.read_csv(f, dtype={"uid": str}) for f in lu]).drop_duplicates(["uid", "year"])
        l = l[l.year.between(2017, 2024)]
        area = l.filter(like="_area").sum(axis=1)
        l["fs"] = l.tree_forest_area / area.where(area > 0)
        out["forest_share"] = l.groupby("uid").fs.mean()
    out.reset_index().round(4).to_csv(ROOT / "data/interim/mws_covariates_pilots.csv", index=False)
    print(out.describe().T.round(2).to_string())
    print("missing share per column:", out.isna().mean().round(2).to_dict())


if __name__ == "__main__":
    main()
