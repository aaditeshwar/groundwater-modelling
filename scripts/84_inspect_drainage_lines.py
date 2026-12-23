"""Inspect the pan-India drainage-lines layer before building MWS connectivity from it (read only).

Reports: layer(s), fields, geometry type, CRS, feature count; a sample of lines in a test box (default: around Pune,
upper Bhima), with field summaries; whether lines are drawn downstream (catchment-area raster at the last vertex vs
the first); whether lines are split at confluences (how many lines meet at each end point); line lengths.

    python3 scripts/84_inspect_drainage_lines.py --root /mnt/act4d/core_stack_data [--bbox 73.8,18.4,74.3,18.8]
Output: data/interim/drainage_lines_inspect.txt
"""
import argparse
import importlib.util
from collections import Counter
from pathlib import Path

import numpy as np
import pandas as pd
import pyogrio

import settings

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("m83", ROOT / "scripts" / "83_raster_outlets.py")
m83 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m83)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=settings.ACT4D_ROOT)
    ap.add_argument("--file", default="base_layers/drainage_lines_pan_india.gpkg")
    ap.add_argument("--bbox", default="73.8,18.4,74.3,18.8")
    a = ap.parse_args()
    R = Path(a.root)
    f = R / a.file
    L = [f"file: {f}"]
    layers = pyogrio.list_layers(f)
    L.append(f"layers: {layers.tolist()}")
    lay = layers[0][0]
    info = pyogrio.read_info(f, layer=lay)
    L += [f"layer {lay}: {info['features']} features, geometry {info['geometry_type']}, crs {info['crs']}",
          f"fields: {list(zip(info['fields'], info['dtypes']))}"]
    bb = tuple(float(x) for x in a.bbox.split(","))
    if info["crs"] and "4326" not in str(info["crs"]):
        import geopandas as gpd
        from shapely.geometry import box
        bb = tuple(gpd.GeoSeries([box(*bb)], crs="EPSG:4326").to_crs(info["crs"]).total_bounds)
    s = pyogrio.read_dataframe(f, layer=lay, bbox=bb)
    L.append(f"test box {a.bbox}: {len(s)} lines")
    L.append(s.drop(columns="geometry").head(8).to_string())
    for c in s.columns.drop("geometry"):
        v = s[c]
        if v.nunique() <= 15:
            L.append(f"  {c}: {v.value_counts().sort_index().to_dict()}")
        elif pd.api.types.is_numeric_dtype(v):
            L.append(f"  {c}: min {v.min()}, median {v.median()}, max {v.max()}, unique {v.nunique()}")
        else:
            L.append(f"  {c}: {v.nunique()} unique, e.g. {v.astype(str).head(3).tolist()}")
    s = s.explode(index_parts=False)
    s4 = s.to_crs("EPSG:4326") if s.crs and not s.crs.is_geographic else s
    first = np.array([g.coords[0] for g in s4.geometry])
    last = np.array([g.coords[-1] for g in s4.geometry])
    L.append(f"parts after exploding multi-lines: {len(s)}; vertices per line median {np.median([len(g.coords) for g in s4.geometry]):.0f}")
    lengths = s.to_crs("EPSG:32643").length
    L.append(f"length m: 10th {lengths.quantile(.1):.0f}, median {lengths.median():.0f}, 90th {lengths.quantile(.9):.0f}")

    # end-point degree (lines split at confluences -> 3 lines meet at a node)
    key = lambda p: (round(p[0], 6), round(p[1], 6))
    deg = Counter([key(p) for p in first] + [key(p) for p in last])
    L.append(f"lines meeting at end points: {dict(sorted(Counter(deg.values()).items()))}")
    starts, ends = Counter(key(p) for p in first), Counter(key(p) for p in last)
    nodes = set(starts) | set(ends)
    L.append(f"nodes where >=2 lines end (confluence if drawn downstream): {sum(ends[n] >= 2 for n in nodes)}; "
             f"where >=2 lines start: {sum(starts[n] >= 2 for n in nodes)}")

    # direction from the catchment-area raster
    files = sorted((R / m83.CA_DIR).glob("*.tif"))
    M = m83.Mosaic(files)

    def val(pts):
        out = []
        for x, y in pts:
            arr, tf = M.read(x, y, x, y, pad=1)
            out.append(np.nanmax(arr) if np.isfinite(arr).any() else np.nan)  # 3x3 max: the vertex may sit beside the cell
        return np.array(out)
    k = min(len(s4), 400)
    idx = np.random.default_rng(0).choice(len(s4), k, replace=False)
    p0, p1 = first[idx], last[idx]
    if M.crs.to_epsg() != 4326:
        from pyproj import Transformer
        t = Transformer.from_crs("EPSG:4326", M.crs, always_xy=True)
        p0, p1 = np.column_stack(t.transform(*p0.T)), np.column_stack(t.transform(*p1.T))
    v0, v1 = val(p0), val(p1)
    ok = np.isfinite(v0) & np.isfinite(v1)
    L.append(f"direction (catchment area at last vertex > first) on {ok.sum()} sampled lines: "
             f"{np.mean(v1[ok] > v0[ok]):.3f} downstream-drawn, {np.mean(v1[ok] < v0[ok]):.3f} upstream-drawn, "
             f"{np.mean(v1[ok] == v0[ok]):.3f} equal")
    out = ROOT / "data" / "interim" / "drainage_lines_inspect.txt"
    out.write_text("\n".join(map(str, L)))
    print("\n".join(map(str, L)))


if __name__ == "__main__":
    main()
