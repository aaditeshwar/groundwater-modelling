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
for _a in [x for x in sys.argv[1:] if x.startswith(("RAIN=", "RAIN_FILE=", "RO_SCALE="))]:
    os.environ[_a.split("=", 1)[0]] = _a.split("=", 1)[1]
    sys.argv.remove(_a)
RAIN = os.environ.get("RAIN", "")
# RO_SCALE=1 (2026-12-29, the user's suggestion; default off): with RAIN=imd, CoRE's runoff is multiplied by IMD rain
# over CoRE rain. WHY: the runoff was computed from the satellite rain, which is lower than IMD's (basin means: upper
# Krishna and Bhima a little, upper Tungabhadra 761 against 1,255 mm, 2.3 to 2.9 times lower in the Western Ghats).
# With IMD rain and the old runoff, the rain left over for the ground is too large where IMD is much the wetter. The
# ratio is taken per MWS and water year (June to May) from the two rain totals, kept between 0.5 and 4; where a year
# has no CoRE rain the MWS's ratio over all years is used. Runoff is not let above the fortnight's IMD rain. This is
# a stop-gap: runoff rises faster than rain, so a proportional factor is a lower bound where IMD is higher.
RO_SCALE = os.environ.get("RO_SCALE", "0") == "1"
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
    if RO_SCALE and "runoff_mm" in f:
        f = scale_runoff(f)
    f["precip_mm"] = f.imd_mm.where(f.imd_mm.notna(), f.precip_mm)
    return f.drop(columns=["_d", "imd_mm"])


def scale_runoff(f):
    """f with precip_mm (CoRE), imd_mm, runoff_mm and _d (date as text): runoff x IMD rain / CoRE rain (see RO_SCALE)."""
    d = pd.to_datetime(f["_d"])
    wy = (d.dt.year - (d.dt.month < 6)).values
    both = f.imd_mm.notna() & f.precip_mm.notna()
    t = pd.DataFrame({"uid": f.uid.values, "wy": wy, "c": f.precip_mm.where(both, 0.0).values,
                      "i": f.imd_mm.where(both, 0.0).values})
    y = t.groupby(["uid", "wy"])[["c", "i"]].sum()
    a = t.groupby("uid")[["c", "i"]].sum()
    ra = (a.i / a.c.where(a.c > 0)).clip(0.5, 4.0).fillna(1.0)
    ry = (y.i / y.c.where(y.c > 50)).clip(0.5, 4.0)
    k = pd.MultiIndex.from_arrays([f.uid.values, wy])
    r = pd.Series(ry.reindex(k).values, index=f.index).fillna(pd.Series(ra.reindex(f.uid.values).values, index=f.index))
    r = r.where(f.imd_mm.notna(), 1.0)
    q0 = f.runoff_mm
    q1 = (q0 * r).where(f.imd_mm.isna(), (q0 * r).clip(upper=f.imd_mm.clip(lower=0)))
    print(f"runoff: scaled by IMD/CoRE rain per MWS and water year (median factor {r[f.imd_mm.notna()].median():.2f}, "
          f"5th-95th percentile {r.quantile(0.05):.2f}-{r.quantile(0.95):.2f}); mean per fortnight {q0.mean():.2f} -> "
          f"{q1.mean():.2f} mm", flush=True)
    f = f.copy()
    f["runoff_mm"] = q1.where(q0.notna(), q0)
    return f
