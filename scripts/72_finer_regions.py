"""Finer parameter regions: split each region by the regolith/sediment thickness of its MWS.

Why (BALANCE_METHODOLOGY §13, 2026-12-22): leave-one-tehsil-out skill does not rise with the number of tehsils or
wells in a region, so the limit is the spread between tehsils inside a region. Thickness of the weathered zone or
sediment already explains part of how much wells swing (well factor, -0.65 per SD in alluvium, -0.20 in hard rock);
here it is tried as a third split of the regions, so that drainage, leakage and storage parameters can differ
between thin and thick settings of one aquifer type and rainfall band.

Thickness: Pelletier et al. (2016) average soil + regolith + sediment thickness (data/raw/external/
pelletier_thickness/india_thickness_avg.tif), mean of the 3 x 3 cells at the MWS centroid.
Rule: a region is split at the median thickness of its MWS when each half keeps at least --min-wells wells and
--min-tehsils tehsils with wells (wells_mws_pilots.csv); otherwise it stays whole.
Output: data/interim/mws_regions_pilots_finer.csv (columns as mws_regions_pilots.csv, region with |thin or |thick,
        plus thick_m); used by 49 / 53 with REGIONS=finer.
Usage : python scripts/72_finer_regions.py [repo_root] [--min-wells 15] [--min-tehsils 2]
"""
import argparse
from pathlib import Path

import numpy as np
import pandas as pd
import rasterio


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("root", nargs="?", default=str(Path(__file__).resolve().parents[1]))
    ap.add_argument("--min-wells", type=int, default=15)
    ap.add_argument("--min-tehsils", type=int, default=2)
    a = ap.parse_args()
    R = Path(a.root)
    I = R / "data" / "interim"
    reg = pd.read_csv(I / "mws_regions_pilots.csv", dtype={"uid": str})
    cen = pd.read_csv(I / "mws_centroids_pilots.csv", dtype={"uid": str}).set_index("uid")
    with rasterio.open(R / "data/raw/external/pelletier_thickness/india_thickness_avg.tif") as ds:
        nod = ds.nodata
        vals = []
        for u in reg.uid:
            if u not in cen.index:
                vals.append(np.nan)
                continue
            r, c = ds.index(cen.lon[u], cen.lat[u])
            w = ds.read(1, window=((r - 1, r + 2), (c - 1, c + 2))).astype(float)
            if nod is not None:
                w[w == nod] = np.nan
            w[w < 0] = np.nan
            vals.append(np.nanmean(w) if np.isfinite(w).any() else np.nan)
    reg["thick_m"] = np.round(vals, 2)
    w = pd.read_csv(I / "wells_mws_pilots.csv", dtype={"uid": str, "station_id": str})
    te = pd.read_csv(I / "mws_fortnight_pilots.csv.gz", usecols=["uid", "tehsil"], dtype=str).drop_duplicates("uid")
    w = w.merge(te, on="uid", how="left")
    out = []
    for r, g in reg.groupby("region"):
        med = g.thick_m.median()
        g = g.copy()
        half = np.where(g.thick_m.fillna(med) <= med, "thin", "thick")
        g["half"] = half
        wg = w.merge(g[["uid", "half"]], on="uid")
        ok = all((wg.half == h).sum() >= a.min_wells and wg[wg.half == h].tehsil.nunique() >= a.min_tehsils
                 for h in ["thin", "thick"])
        g["region"] = np.where(ok, g.region + "|" + g.half, g.region)
        print(f"{r}: {'split at %.1f m' % med if ok else 'kept whole'}; wells thin {(wg.half == 'thin').sum()}, "
              f"thick {(wg.half == 'thick').sum()}")
        out.append(g.drop(columns="half"))
    o = pd.concat(out)
    o.to_csv(I / "mws_regions_pilots_finer.csv", index=False)
    print(f"{o.region.nunique()} regions (was {reg.region.nunique()})")


if __name__ == "__main__":
    main()
