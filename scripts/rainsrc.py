"""Which rain the model reads (switch RAIN, 2026-12-27).

CoRE's fortnightly rain (precip_mm) is JAXA's satellite product; its runoff was computed from that rain. In the upper
Krishna the satellite rain is far too low in the Western Ghats (wettest MWS 1,335 mm a year against 5,038 mm in IMD's
rain-gauge grid; 158 MWS over 1,000 mm against 1,146) and puts more rain in March-May and less in the monsoon than
IMD does. RAIN=imd replaces precip_mm by IMD's rain on the same MWS and dates (79_imd_rain.py writes the table);
runoff and evapotranspiration stay CoRE's. Fortnights IMD does not cover keep CoRE's rain.
RAIN_FILE names the table (default: the one imd_rain_*_mws_fortnight.csv.gz in data/interim).
"""
import os
import sys
from pathlib import Path

import pandas as pd

# RAIN=imd / RAIN_FILE=<path> may also be given as arguments, for launchers that take no environment prefix
for _a in [x for x in sys.argv[1:] if x.startswith(("RAIN=", "RAIN_FILE="))]:
    os.environ[_a.split("=", 1)[0]] = _a.split("=", 1)[1]
    sys.argv.remove(_a)
RAIN = os.environ.get("RAIN", "")
TAG = "_imd" if RAIN == "imd" else ""


def swap(f, interim):
    """f: CoRE's fortnight table with uid, date, precip_mm (one row per MWS and date). Returns it with the rain of
    the chosen source."""
    if RAIN != "imd":
        return f
    p = os.environ.get("RAIN_FILE") or next(iter(sorted(Path(interim).glob("imd_rain_*_mws_fortnight.csv.gz"))), None)
    if p is None:
        raise FileNotFoundError("RAIN=imd but no imd_rain_*_mws_fortnight.csv.gz in data/interim (run 79_imd_rain.py)")
    r = pd.read_csv(p, dtype={"uid": str})
    r["_d"] = r.date.astype(str).str[:10]
    f = f.copy()
    f["_d"] = f.date.astype(str).str[:10]
    f = f.merge(r[["uid", "_d", "imd_mm"]], on=["uid", "_d"], how="left")
    n = int(f.imd_mm.notna().sum())
    print(f"rain: IMD for {n} of {len(f)} MWS-fortnights ({n / max(len(f), 1):.0%}); CoRE's rain kept for the rest; "
          f"mean per fortnight CoRE {f.precip_mm.mean():.1f} mm, IMD {f.imd_mm.mean():.1f} mm", flush=True)
    f["precip_mm"] = f.imd_mm.where(f.imd_mm.notna(), f.precip_mm)
    return f.drop(columns=["_d", "imd_mm"])
