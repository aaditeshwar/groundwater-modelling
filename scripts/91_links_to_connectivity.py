"""Replace the CoRE connectivity table with the raster-walk graph (script 86), in the format the model reads.

The model (49) routes runoff from upstream MWS (channel seepage) with data/interim/mws_connectivity.csv.gz (uid,
downstream, upstream, direction), which 09c copies from the CoRE connectivity layer. That layer breaks chains and
disagrees with the catchment raster for ~18% of MWS (methodology Appendix A), so in a basin clone it is rebuilt from
basin_<code>_mws_links_rw.csv. MWS outside the basin keep no links. The CoRE table, if present, is kept as
mws_connectivity_core.csv.gz.

    python3 scripts/91_links_to_connectivity.py [repo_root] --basin 04
    python3 scripts/91_links_to_connectivity.py [repo_root] --basin 04 --dataset <path>/mws_connectivity.parquet

--dataset (2026-12-24, plan A1): take the links from useful-water-datasets' pan-India graph
(derived/mws_connectivity, the graph CoRE is to receive) instead of the raster walk, for the MWS of this basin.
The two are built by the same method; the counts of links that agree / differ / exist in only one are printed and
written to basin_<code>_links_compare.csv, so a refit uses what CoRE will get.
"""
import argparse
import sys
from pathlib import Path

import pandas as pd

ap = argparse.ArgumentParser()
ap.add_argument("root", nargs="?", default=str(Path(__file__).resolve().parents[1]))
ap.add_argument("--basin", default="04")
ap.add_argument("--dataset", help="useful-water-datasets mws_connectivity.parquet (pan-India graph)")
a = ap.parse_args()
I = Path(a.root) / "data" / "interim"
lk = pd.read_csv(I / f"basin_{a.basin}_mws_links_rw.csv", dtype=str).fillna("")
if a.dataset:
    g = pd.read_parquet(a.dataset, columns=["uid", "downstream"])
    g["downstream"] = g.downstream.fillna("").astype(str)
    dsm = g.set_index("uid").downstream
    inb = set(lk.uid)
    new = lk.uid.map(dsm).fillna("")
    new = new.where(new.isin(inb) | (new == ""), "")     # links leaving the basin are dropped, as before
    cmp_ = pd.DataFrame({"uid": lk.uid, "rw": lk.downstream, "dataset": new})
    cmp_["status"] = "same"
    cmp_.loc[(cmp_.rw != cmp_.dataset) & (cmp_.rw != "") & (cmp_.dataset != ""), "status"] = "differ"
    cmp_.loc[(cmp_.rw == "") & (cmp_.dataset != ""), "status"] = "dataset_only"
    cmp_.loc[(cmp_.rw != "") & (cmp_.dataset == ""), "status"] = "rw_only"
    cmp_.loc[~lk.uid.isin(dsm.index).values, "status"] = "missing_in_dataset"
    cmp_.to_csv(I / f"basin_{a.basin}_links_compare.csv", index=False)
    print("raster walk vs dataset:", cmp_.status.value_counts().to_dict())
    lk = lk.assign(downstream=new.values)
ups = lk[lk.downstream != ""].groupby("downstream").uid.apply(lambda s: str(sorted(s)))
out = pd.DataFrame({"uid": lk.uid, "downstream": lk.downstream, "upstream": lk.uid.map(ups).fillna("[]"),
                    "direction": ""})
f = I / "mws_connectivity.csv.gz"
if f.exists() and not (I / "mws_connectivity_core.csv.gz").exists():
    f.rename(I / "mws_connectivity_core.csv.gz")
out.to_csv(f, index=False, compression="gzip")
print(f"mws_connectivity.csv.gz from the {'dataset' if a.dataset else 'raster walk'}: {len(out)} MWS, {(out.downstream != '').sum()} links")
