"""Compare SEFT irrigation-source estimates with the 6th Minor Irrigation Census, by tehsil, for every
district in the SEFT cache.

SEFT splits each MWS's non-kharif cropped area (area x f_crop x irr_share) into canal, tank,
groundwater and residual shares (helpers canal_w, tank_w, gw_w, resid_w in knowledge/archetypes.json).
The census gives, per village (data/processed/mi6_village_irrigation.csv.gz, from 41_mi6_village_schedule.py):
  gia_rabi_ha        rabi gross irrigated area, all sources (village schedule)
  ipu_<type>_rabi_ha rabi irrigation potential utilised by minor-irrigation scheme type
Both are summed to tehsils (an MWS counts in its main tehsil; census villages by block/tehsil name) and
compared:
  - non-kharif irrigated area: SEFT f_crop x irr_share vs census rabi gross irrigated area
  - groundwater rabi area: SEFT gw_w part vs census dug + tube wells rabi IPU
  - canal rabi area: SEFT canal_w part vs census rabi gross irrigated minus minor-irrigation rabi IPU
    (floored at 0 per tehsil): what the MI census does not count, mostly major/medium canals
  - each ratio also per hectare (divided by SEFT tehsil area / census block geographical area), since the
    two units cover different land (median SEFT area is about 1.5 x the census block's)
  - groundwater share of minor irrigation: SEFT gw_w / (gw_w + tank_w) vs wells / (wells + surface flow)
District names are matched within the state (aliases below, then rapidfuzz >= 75); tehsil names within
the district (rapidfuzz >= 80). Census blocks and SOI tehsils differ in some states; unmatched tehsils are
kept with empty census columns. state_census_to_lus_nia is the state's census net irrigated area over
Land Use Statistics 2017-18 and state_area_reliability the label from data/processed/mi6_village_qa.csv:
area comparisons in "doubtful" states say more about the census than about SEFT.

Inputs : <seft_repo>/data/computed/<state>/<district>/mws.parquet
         data/processed/mi6_village_irrigation.csv.gz, data/processed/mi6_village_qa.csv
Output : data/processed/seft_vs_mi6_tehsil.csv (summary printed)

Usage: python scripts/50_seft_vs_mi6.py <repo_root> <seft_repo>
"""
import json
import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from rapidfuzz import fuzz, process

ROOT = Path(sys.argv[1])
SEFT = Path(sys.argv[2])
P = ROOT / "data" / "processed"
ST_CODE = {"andhra_pradesh": "AP", "chhattisgarh": "CG", "gujarat": "GJ", "jharkhand": "JH", "karnataka": "KR",
           "madhya_pradesh": "MP", "maharashtra": "MH", "odisha": "OD", "rajasthan": "RJ", "tamil_nadu": "TN",
           "uttar_pradesh": "UP", "west_bengal": "WB", "telangana": "TL", "bihar": "BH", "haryana": "HR",
           "punjab": "PJ", "uttarakhand": "UK", "himachal_pradesh": "HP", "kerala": "KL", "assam": "AS"}
ALIAS = {"ahamadnagar": "AHMEDNAGAR", "bid": "BEED", "tuticorin": "THOOTHUKUDI", "amaravati": "AMRAVATI",
         "bolangir_balangir": "BALANGIR", "keonjhar_kendujhar": "KENDUJHAR", "baragarh": "BARGARH",
         "chittaurgarh": "CHITTORGARH", "ananthapur": "ANANTAPUR"}


def k(s):
    return re.sub(r"[^A-Z]", "", str(s).upper())


def seft_tehsils():
    out = []
    for f in sorted((SEFT / "data" / "computed").glob("*/*/mws.parquet")):
        state, district = f.parent.parent.name, f.parent.name
        m = pd.read_parquet(f, columns=["uid", "tehsil", "area_ha", "record"])
        for r in m.itertuples():
            rec = r.record if isinstance(r.record, dict) else json.loads(r.record)
            ind, h = rec["ind"], rec["mix"]["helpers"]
            nk = r.area_ha * (ind.get("f_crop") or 0) * (ind.get("irr_share") or 0)
            out.append(dict(state=state, district=district, tehsil=r.tehsil, area_ha=r.area_ha, nonkharif_ha=nk,
                            canal_ha=nk * (h.get("canal_w") or 0), tank_ha=nk * (h.get("tank_w") or 0),
                            gw_ha=nk * (h.get("gw_w") or 0), resid_ha=nk * (h.get("resid_w") or 0),
                            gw_plaus=h.get("gw_plaus")))
    d = pd.DataFrame(out)
    g = d.groupby(["state", "district", "tehsil"])
    t = g[["area_ha", "nonkharif_ha", "canal_ha", "tank_ha", "gw_ha", "resid_ha"]].sum()
    t["gw_plaus_mean"] = g.apply(lambda x: np.average(x.gw_plaus.fillna(0), weights=x.area_ha))
    t["n_mws"] = g.size()
    return t.reset_index()


def census_blocks(u):
    u = u.copy()
    gw = [c for c in ["ipu_dgw_rabi_ha", "ipu_stw_rabi_ha", "ipu_mtw_rabi_ha", "ipu_dtw_rabi_ha"] if c in u]
    u["mi_wells_rabi"] = u[gw].sum(axis=1)
    u["mi_sf_rabi"] = u.get("ipu_sf_rabi_ha", 0)
    u["mi_sl_rabi"] = u.get("ipu_sl_rabi_ha", 0)
    u["n_wells_in_use"] = u[[c for c in u if c.startswith("n_in_use_") and c[-3:] in ("dgw", "stw", "mtw", "dtw")]].sum(axis=1)
    b = u.groupby(["st", "district", "block_tehsil"])[["geo_ha", "gia_rabi_ha", "gia_ha", "nsa_ha", "mi_wells_rabi",
                                                       "mi_sf_rabi", "mi_sl_rabi", "n_wells_in_use"]].sum(min_count=1)
    b["census_canal_rabi"] = (b.gia_rabi_ha - b.mi_wells_rabi - b.mi_sf_rabi - b.mi_sl_rabi).clip(lower=0)
    b["n_villages"] = u.groupby(["st", "district", "block_tehsil"]).size()
    return b.reset_index()


def main():
    s = seft_tehsils()
    u = pd.read_csv(P / "mi6_village_irrigation.csv.gz", low_memory=False)
    u = u[u.in_schedule == 1]
    cb = census_blocks(u)
    qa = pd.read_csv(P / "mi6_village_qa.csv").set_index("st")
    lus, rel = qa["nia_ratio_census_to_lus"], qa["area_reliability"]
    rows = []
    for (state, district), grp in s.groupby(["state", "district"]):
        st = ST_CODE.get(state)
        c = cb[cb.st == st]
        dkeys = sorted(c.district.unique())
        want = ALIAS.get(district, district)
        hit = process.extractOne(k(want), [k(x) for x in dkeys], scorer=fuzz.ratio) if dkeys else None
        cd = c[c.district == dkeys[hit[2]]] if hit and hit[1] >= 75 else c.iloc[0:0]
        names = cd.block_tehsil.tolist()
        keys = [k(n) for n in names]
        for r in grp.itertuples():
            rec = r._asdict()
            rec.pop("Index")
            rec.update(st=st, census_district=dkeys[hit[2]] if hit and hit[1] >= 75 else None,
                       state_census_to_lus_nia=lus.get(st, np.nan),
                       state_area_reliability=rel.get(st))
            best = process.extractOne(k(r.tehsil), keys, scorer=fuzz.ratio) if keys else None
            if best and best[1] >= 80:
                m = cd.iloc[best[2]]
                rec.update(census_block=m.block_tehsil, match_score=best[1],
                           **{x: m[x] for x in ["n_villages", "geo_ha", "nsa_ha", "gia_rabi_ha", "mi_wells_rabi", "mi_sf_rabi",
                                                "mi_sl_rabi", "census_canal_rabi", "n_wells_in_use"]})
            rows.append(rec)
    t = pd.DataFrame(rows)
    for x in ["geo_ha", "gia_rabi_ha", "mi_wells_rabi", "mi_sf_rabi", "census_canal_rabi", "n_wells_in_use"]:
        if x not in t:
            t[x] = np.nan
    t["seft_gw_share"] = t.gw_ha / (t.gw_ha + t.tank_ha)
    t["mi_gw_share"] = t.mi_wells_rabi / (t.mi_wells_rabi + t.mi_sf_rabi)
    t["nonkharif_ratio_seft_to_census"] = t.nonkharif_ha / t.gia_rabi_ha
    t["gw_ratio_seft_to_census"] = t.gw_ha / t.mi_wells_rabi
    t["canal_ratio_seft_to_census"] = t.canal_ha / t.census_canal_rabi
    # SEFT tehsils (MWS by main tehsil) and census blocks (villages listed) cover different areas, so the
    # ratios are also given per hectare of each side's own area: (SEFT ha / SEFT area) / (census ha / census geo)
    t["area_ratio_seft_to_census"] = t.area_ha / t.geo_ha
    for c in ["nonkharif", "gw", "canal"]:
        t[f"{c}_ratio_per_ha"] = t[f"{c}_ratio_seft_to_census"] / t.area_ratio_seft_to_census
    t["wells_per_100ha_nonkharif"] = 100 * t.n_wells_in_use / t.nonkharif_ha
    t.to_csv(P / "seft_vs_mi6_tehsil.csv", index=False)

    d = t.dropna(subset=["gia_rabi_ha"])
    print(f"SEFT tehsils: {len(t)} in {t.district.nunique()} districts; matched to a census block: {len(d)}")

    def gm(x):
        x = x.replace([0, np.inf], np.nan).dropna()
        x = x[x > 0]
        return np.exp(np.log(x).mean()), x.median(), len(x)

    for name, col in [("area", "area_ratio_seft_to_census"),
                      ("non-kharif irrigated", "nonkharif_ratio_seft_to_census"), ("groundwater", "gw_ratio_seft_to_census"),
                      ("canal", "canal_ratio_seft_to_census"), ("non-kharif per ha", "nonkharif_ratio_per_ha"),
                      ("groundwater per ha", "gw_ratio_per_ha"), ("canal per ha", "canal_ratio_per_ha")]:
        print("%-22s SEFT/census: geometric mean %.2f, median %.2f, n %d" % ((name,) + gm(d[col])))
    e = d.dropna(subset=["mi_gw_share", "seft_gw_share"])
    diff = e.seft_gw_share - e.mi_gw_share
    print("gw share of MI, SEFT - census: mean %.3f median %.3f MAD %.3f n %d" % (
        diff.mean(), diff.median(), (diff - diff.median()).abs().median(), len(e)))
    by = d.groupby("state").apply(lambda x: pd.Series({
        "tehsils": len(x), "census_to_lus_nia": x.state_census_to_lus_nia.iloc[0],
        "area_reliability": x.state_area_reliability.iloc[0],
        "area_ratio_median": x.area_ratio_seft_to_census.median(),
        "nonkharif_per_ha_median": x.nonkharif_ratio_per_ha.replace(np.inf, np.nan).median(),
        "gw_per_ha_median": x.gw_ratio_per_ha.replace(np.inf, np.nan).median(),
        "canal_per_ha_median": x.canal_ratio_per_ha.replace(np.inf, np.nan).median(),
        "gw_share_diff_median": (x.seft_gw_share - x.mi_gw_share).median()}))
    print(by.round(2).to_string())
    by.to_csv(P / "seft_vs_mi6_state.csv")


if __name__ == "__main__":
    main()
