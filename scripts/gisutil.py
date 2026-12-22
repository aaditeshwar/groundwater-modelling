"""Shared helper: read the features of a vector file whose uid is in a list, in chunks.

One SQL `uid IN (...)` with thousands of values is refused by the FlatGeobuf driver ("Invalid SQL query"; batch 4,
2026-12-22, 5,600 pilot MWS), so the list is split into chunks and the parts are concatenated.
"""
import pandas as pd
import pyogrio


def where_in(uids):
    return "uid IN (" + ",".join("'" + str(u).replace("'", "") + "'" for u in uids) + ")"


def read_in(path, uids, chunk=400, **kw):
    uids = list(uids)
    parts = [pyogrio.read_dataframe(path, where=where_in(uids[i:i + chunk]), **kw) for i in range(0, len(uids), chunk)]
    parts = [p for p in parts if len(p)]
    if not parts:
        return pyogrio.read_dataframe(path, max_features=0, **kw)
    return pd.concat(parts, ignore_index=True)  # GeoDataFrames concatenate to a GeoDataFrame with their CRS
