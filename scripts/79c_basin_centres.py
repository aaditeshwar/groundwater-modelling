"""Centre point of every micro-watershed of a river basin, for the IMD rain table of the whole basin (79 mws=...).

Usage : python scripts/79c_basin_centres.py <root> basin=13 [fortnight=<mws_fortnight_basin13.csv.gz>]
                                            [outlets=<basin_13_mws_outlets.csv>] [fgb=<Microwatershed fgb>]
Input : data/interim/basin_<c>_mws_outlets.csv (88; the box to read), mws_fortnight_basin<c>.csv.gz (the uids of the
        basin), the all-India micro-watershed outlines of the CoRE Stack base layers
Output: data/interim/mws_centres_basin<c>.csv   uid, lat, lon
Method: polygon centroid computed in EPSG:7755 (metres), written in degrees. This is the snippet that made the Krishna
        file (basin 04) on 29 Dec 2026, as a script.
"""
import sys
from pathlib import Path

import pandas as pd


def main():
    root = Path(sys.argv[1])
    kw = dict(x.split("=", 1) for x in sys.argv[2:])
    c = kw["basin"]
    I = root / "data" / "interim"
    o = pd.read_csv(kw.get("outlets") or I / f"basin_{c}_mws_outlets.csv", dtype=dict(uid=str))
    U = set(pd.read_csv(kw.get("fortnight") or I / f"mws_fortnight_basin{c}.csv.gz", usecols=["uid"], dtype=str).uid)
    import pyogrio
    p = 0.3
    g = pyogrio.read_dataframe(kw.get("fgb", "/mnt/act4d/core_stack_data/base_layers/Microwatershed_v2_with_details.fgb"),
                               columns=["uid"], bbox=(o.outlet_lon.min() - p, o.outlet_lat.min() - p,
                                                      o.outlet_lon.max() + p, o.outlet_lat.max() + p))
    g["uid"] = g.uid.astype(str)
    g = g[g.uid.isin(U)].to_crs("EPSG:7755")
    g["geometry"] = g.geometry.make_valid()
    g = g.drop_duplicates("uid")
    ll = g.geometry.centroid.to_crs("EPSG:4326")
    out = pd.DataFrame(dict(uid=g.uid.values, lat=ll.y.round(5).values, lon=ll.x.round(5).values)).sort_values("uid")
    out.to_csv(I / f"mws_centres_basin{c}.csv", index=False)
    print(f"{len(out)} of {len(U)} micro-watersheds of basin {c} with a centre; written mws_centres_basin{c}.csv")


if __name__ == "__main__":
    main()
