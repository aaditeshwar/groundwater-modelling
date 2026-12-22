"""Map CGWB assessment units (blocks) onto CoRE micro-watersheds (MWS), using the block polygons in the
CoRE base layers (act4d NFS: base_layers/SOGE/gwra_<year>.fgb).

Where this fits (docs/PROCESS_FLOW.md §5 item 8): CGWB block irrigation extraction sets the annual
withdrawal volume, which is then spread over MWS, seasons and stores in proportion to ET-based irrigation.
That needs, for each block, which MWS it covers and how much of each. CoRE's soge_vector layer copied
the block attributes onto MWS but dropped the block names and areas, so the overlay is redone here.

Run locally in WSL (the NFS mount is not reachable from the cloud workspace), in the same venv as 09c:
    python scripts/09d_soge_blocks_to_mws.py                 # pilot MWS only (fast)
    python scripts/09d_soge_blocks_to_mws.py --all           # all India (slower: tens of minutes)
Options: --years 2022 2023 2024 2025   --root /mnt/act4d/core_stack_data

Outputs (data/interim/):
    gwra_blocks_<year>.csv.gz      one row per block touching the MWS set: block_idx, every attribute
                                   field of the layer, block_area_ha, lon, lat (representative point)
    mws_gwra_blocks_<year>.csv.gz  uid, block_idx, intersect_ha, mws_area_ha
    gwra_fields.txt                field names and types of each year's layer
"""
import settings  # .env: paths to the NFS mount, key files, SEFT
import argparse
import sys
import time
from pathlib import Path

import geopandas as gpd
import pandas as pd
import pyogrio

REPO = Path(__file__).resolve().parents[1]
EA = "EPSG:6933"  # equal-area, for hectares


def log(msg):
    print(time.strftime("%H:%M:%S"), msg, flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=settings.ACT4D_ROOT)
    ap.add_argument("--years", nargs="+", default=["2022", "2023", "2024", "2025"])
    ap.add_argument("--all", action="store_true")
    a = ap.parse_args()
    root, out = Path(a.root), REPO / "data" / "interim"
    out.mkdir(parents=True, exist_ok=True)

    log("reading MWS polygons")
    where = None
    if not a.all:
        uids = pd.read_csv(out / "mws_fortnight_pilots.csv.gz", usecols=["uid"], dtype=str).uid.unique()
        where = "uid IN (%s)" % ",".join("'%s'" % u for u in uids)
    mws = pyogrio.read_dataframe(root / "base_layers" / "Microwatershed_v2_with_details.fgb",
                                 columns=["uid"], where=where)
    mws["uid"] = mws.uid.astype(str)
    mws = mws.to_crs(EA)
    mws["geometry"] = mws.geometry.make_valid()
    mws["mws_area_ha"] = mws.area / 1e4
    log(f"{len(mws)} MWS")

    with open(out / "gwra_fields.txt", "w") as fh:
        for y in a.years:
            f = root / "base_layers" / "SOGE" / f"gwra_{y}.fgb"
            if not f.exists():
                log(f"missing {f}")
                continue
            info = pyogrio.read_info(f)
            fh.write(f"gwra_{y}: {info['features']} features, crs {info['crs']}\n")
            for n, t in zip(info["fields"], info["dtypes"]):
                fh.write(f"    {n}: {t}\n")
            log(f"gwra_{y}: reading {info['features']} blocks")
            bbox = tuple(mws.to_crs(info["crs"] or "EPSG:4326").total_bounds)
            b = pyogrio.read_dataframe(f, bbox=None if a.all else bbox).reset_index(drop=True)
            b["block_idx"] = b.index
            if b.crs is None:
                b = b.set_crs("EPSG:4326")
            rp = b.to_crs("EPSG:4326").geometry.representative_point()
            b = b.to_crs(EA)
            b["geometry"] = b.geometry.make_valid()
            b["block_area_ha"] = b.area / 1e4
            log(f"gwra_{y}: overlay with MWS")
            ov = gpd.overlay(mws[["uid", "mws_area_ha", "geometry"]], b[["block_idx", "geometry"]],
                             how="intersection", keep_geom_type=True)
            ov["intersect_ha"] = ov.area / 1e4
            ov = ov[ov.intersect_ha > 0.01][["uid", "block_idx", "intersect_ha", "mws_area_ha"]]
            ov.round(3).to_csv(out / f"mws_gwra_blocks_{y}.csv.gz", index=False)
            keep = b.block_idx.isin(ov.block_idx)
            attrs = pd.DataFrame(b.drop(columns="geometry")[keep])
            attrs["lon"], attrs["lat"] = rp[keep].x.round(5).values, rp[keep].y.round(5).values
            attrs.to_csv(out / f"gwra_blocks_{y}.csv.gz", index=False)
            cover = ov.groupby("uid").intersect_ha.sum() / mws.set_index("uid").mws_area_ha
            log(f"gwra_{y}: {keep.sum()} blocks, {ov.uid.nunique()} MWS covered, "
                f"median MWS area covered {cover.median():.1%}")
    log("done")


if __name__ == "__main__":
    sys.exit(main())
