"""Replace the CoRE connectivity table with the raster-walk graph (script 86), in the format the model reads.

The model (49) routes runoff from upstream MWS (channel seepage) with data/interim/mws_connectivity.csv.gz (uid,
downstream, upstream, direction), which 09c copies from the CoRE connectivity layer. That layer breaks chains and
disagrees with the catchment raster for ~18% of MWS (methodology Appendix A), so in a basin clone it is rebuilt from
basin_<code>_mws_links_rw.csv. MWS outside the basin keep no links. The CoRE table, if present, is kept as
mws_connectivity_core.csv.gz.

    python3 scripts/91_links_to_connectivity.py [repo_root] --basin 04
"""
import argparse
import sys
from pathlib import Path

import pandas as pd

ap = argparse.ArgumentParser()
ap.add_argument("root", nargs="?", default=str(Path(__file__).resolve().parents[1]))
ap.add_argument("--basin", default="04")
a = ap.parse_args()
I = Path(a.root) / "data" / "interim"
lk = pd.read_csv(I / f"basin_{a.basin}_mws_links_rw.csv", dtype=str).fillna("")
ups = lk[lk.downstream != ""].groupby("downstream").uid.apply(lambda s: str(sorted(s)))
out = pd.DataFrame({"uid": lk.uid, "downstream": lk.downstream, "upstream": lk.uid.map(ups).fillna("[]"),
                    "direction": ""})
f = I / "mws_connectivity.csv.gz"
if f.exists() and not (I / "mws_connectivity_core.csv.gz").exists():
    f.rename(I / "mws_connectivity_core.csv.gz")
out.to_csv(f, index=False, compression="gzip")
print(f"mws_connectivity.csv.gz from the raster walk: {len(out)} MWS, {(out.downstream != '').sum()} links")
