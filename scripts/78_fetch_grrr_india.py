"""Google Runoff Reanalysis & Reforecast (GRRR), November 2026 version, for river points in India.

GRRR (CC-BY-4.0) gives daily streamflow (m3/s) from Google's AI semi-distributed model at ~970k HydroBASINS outlets
("subhybas_<id>"), 1981 to October 2026, left-labelled (value at T = mean over [T, T+1 day]); the flow is for all the
area draining to that outlet. Public, anonymous Cloud Storage (from Google's GRRR Colab):
  gs://flood-forecasting/hydrologic_predictions/distributed_model_2026_11/
      reanalysis/streamflow.zarr/                  (time, gauge_id) -> streamflow
      subhybas_outlet_locations_UNOFFICIAL.zarr/   approximate outlet lat/lon per gauge_id (Lehner; unofficial)
      return_periods.parquet
This keeps the reanalysis for outlets inside a lat/lon box (default: India) for a period (default 2015-2026).

    python scripts/78_fetch_grrr_india.py --inspect          # print the datasets' structure only
    python scripts/78_fetch_grrr_india.py [--start 2015-01-01] [--end 2026-10-18] [--bbox 68,6,98,37.5]
Needs zarr >= 3 (the reanalysis is a zarr v3 store), so Python >= 3.11, e.g. in its own environment:
    python3.11 -m venv .venv-grrr && .venv-grrr/bin/pip install -q "zarr>=3" xarray gcsfs pyarrow pandas numpy
Through a proxy, http(s)_proxy must be set (trust_env is turned on).
Layout (checked 2026-12-23): reanalysis streamflow float32 (gauge_id, time) = 970,005 x 16,728 days, chunks of
128 gauges x the whole period, so fetching by gauge is cheap; outlets zarr (v2): gauge_id, latitude, longitude.
Output: data/raw/streamflow/grrr/outlets_box.csv (gauge_id, lat, lon)
        data/raw/streamflow/grrr/reanalysis_<start>_<end>_part<k>.parquet (time, gauge_id, streamflow), 2,000 gauges each
Re-running skips parts already written.
"""
import argparse
from pathlib import Path

import numpy as np
import pandas as pd
import xarray as xr

ROOT = Path(__file__).resolve().parents[1]
BASE = "gs://flood-forecasting/hydrologic_predictions/distributed_model_2026_11/"
OPTS = dict(token="anon", session_kwargs={"trust_env": True})
OUT = ROOT / "data" / "raw" / "streamflow" / "grrr"


def open_zarr(path):
    return xr.open_zarr(store=BASE + path, chunks=None, storage_options=OPTS)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--inspect", action="store_true")
    ap.add_argument("--start", default="2015-01-01")
    ap.add_argument("--end", default="2026-10-18")
    ap.add_argument("--bbox", default="68,6,98,37.5", help="lon_min,lat_min,lon_max,lat_max")
    ap.add_argument("--batch", type=int, default=2000)
    a = ap.parse_args()
    rea = open_zarr("reanalysis/streamflow.zarr/")
    out = open_zarr("subhybas_outlet_locations_UNOFFICIAL.zarr/")
    if a.inspect:
        print(rea)
        print(out)
        print("reanalysis chunks:", {k: v.encoding.get("chunks") for k, v in rea.data_vars.items()})
        return
    OUT.mkdir(parents=True, exist_ok=True)
    loc = out.to_dataframe().reset_index()
    lat = next(c for c in loc.columns if c.lower() in ("lat", "latitude"))
    lon = next(c for c in loc.columns if c.lower() in ("lon", "long", "longitude"))
    x0, y0, x1, y1 = map(float, a.bbox.split(","))
    box = loc[loc[lon].between(x0, x1) & loc[lat].between(y0, y1)][["gauge_id", lat, lon]]
    box = box.rename(columns={lat: "lat", lon: "lon"}).drop_duplicates("gauge_id")
    have = set(rea.gauge_id.values.astype(str))
    box = box[box.gauge_id.astype(str).isin(have)].sort_values("gauge_id")
    box.to_csv(OUT / "outlets_box.csv", index=False)
    print(f"{len(box)} outlets in the box with reanalysis", flush=True)
    ids = box.gauge_id.astype(str).tolist()
    sub = rea.sel(time=slice(a.start, a.end))
    tag = f"{a.start[:4]}_{a.end[:4]}"
    for k in range(0, len(ids), a.batch):
        f = OUT / f"reanalysis_{tag}_part{k // a.batch:03d}.parquet"
        if f.exists():
            continue
        part = sub.sel(gauge_id=ids[k:k + a.batch]).streamflow.load()
        df = part.to_dataframe().reset_index()[["time", "gauge_id", "streamflow"]]
        df["streamflow"] = df.streamflow.astype(np.float32)
        df.to_parquet(f, index=False)
        print(f"part {k // a.batch}: {len(df)} rows -> {f.name}", flush=True)
    print("done")


if __name__ == "__main__":
    main()
