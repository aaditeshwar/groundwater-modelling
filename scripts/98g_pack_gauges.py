"""Pack what a gauge map of one sub-basin needs (community page, Area tab; user, 31 Dec 2026): every river gauge of
the basin with its position, catchment and share above dams, what the fit did with it (trained the drainage prior,
fit target, screened out and why), observed against modelled flow, and the outline and main rivers to draw it on.

Usage : python scripts/98g_pack_gauges.py <root> sub=KRU code=04 run=E34a3
Output: data/interim/_stage_<sub>_gauges.tgz with gauges/<the files below>. Reads only; a missing file is listed.
Holds : basin_<code>_gauges_mws.csv, basin_<code>_baseflow_years.csv, stage1_scores_closed_imd_ros.csv,
        jointw_streamflow.csv and jointw_k_effects.csv of the run, run_gauge_lines.txt (the lines of the run's log
        that name gauges: the screen, the fit targets), outline.geojson (sub-basin and basin from locator_<SUB>.gpkg),
        rivers.geojson (HydroRIVERS reaches draining at least 1,000 km2 inside the basin's bounding box).
"""
import io
import re
import sys
import tarfile
from pathlib import Path

import geopandas as gpd


def main():
    root = Path(sys.argv[1]).resolve()
    kw = dict(a.split("=", 1) for a in sys.argv[2:])
    sub, code, run = kw["sub"].upper(), kw["code"], kw["run"]
    I = root / "data" / "interim"
    V = root / "gw-var" / run
    files = {f"basin_{code}_gauges_mws.csv": I / f"basin_{code}_gauges_mws.csv", f"basin_{code}_baseflow_years.csv": I / f"basin_{code}_baseflow_years.csv",
             "stage1_scores_closed_imd_ros.csv": I / "stage1_scores_closed_imd_ros.csv", "jointw_streamflow.csv": V / "data" / "processed" / "jointw_streamflow.csv",
             "jointw_k_effects.csv": V / "data" / "processed" / "jointw_k_effects.csv"}
    out = I / f"_stage_{sub.lower()}_gauges.tgz"
    with tarfile.open(out, "w:gz") as tf:
        def add_text(name, text):
            b = text.encode()
            ti = tarfile.TarInfo("gauges/" + name)
            ti.size = len(b)
            tf.addfile(ti, io.BytesIO(b))
        for name, p in files.items():
            if p.exists():
                tf.add(p, "gauges/" + name)
            else:
                print("missing", p)
        log = V / "run.log"
        if log.exists():
            keep = [l for l in log.read_text(errors="replace").splitlines() if re.search(r"gauge|streamflow|GAUGE_SCREEN|stage1|prior", l, flags=re.I)]
            add_text("run_gauge_lines.txt", "\n".join(keep[:400]))
        else:
            print("missing", log)
        loc = I / f"locator_{sub}.gpkg"
        if loc.exists():
            s = gpd.read_file(loc, layer="sub").to_crs(4326).assign(layer="sub")
            b = gpd.read_file(loc, layer="basin").to_crs(4326).assign(layer="basin")
            both = gpd.GeoDataFrame({"layer": ["sub", "basin"]}, geometry=[s.union_all().simplify(0.005), b.union_all().simplify(0.01)], crs=4326)
            add_text("outline.geojson", both.to_json())
            hr = root / "data" / "raw" / "external" / "hydrorivers" / "HydroRIVERS_v10_as_shp.zip"
            if hr.exists():
                r = gpd.read_file(f"zip://{hr}!HydroRIVERS_v10_as_shp/HydroRIVERS_v10_as.shp", bbox=tuple(b.total_bounds))   # the shapefile sits in a folder inside the zip
                r = r[r.UPLAND_SKM >= 1000][["UPLAND_SKM", "ORD_STRA", "geometry"]]
                r = r[r.intersects(b.union_all())]
                r["geometry"] = r.geometry.simplify(0.003)
                add_text("rivers.geojson", r.to_json())
                print(f"rivers: {len(r)} reaches of 1,000 km2 and more")
            else:
                print("missing", hr)
        else:
            print("missing", loc)
    print("wrote", out, f"{out.stat().st_size / 1e3:.0f} kB")


if __name__ == "__main__":
    main()
