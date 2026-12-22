"""Compare CoRE LULC cropping-intensity classes, summed to districts, with DES district crop areas by season.

Why: the ET-based irrigation (45) and the joint model (52/53) lean on the LULC classes single kharif, single
non-kharif, double, triple and plantation. The v3 paper validates cropping intensity only in Raichur, and v4 reports
no per-class accuracy for plantations. DES (Area, Production and Yield) gives each district's sown area by season
every year, so summing the classes over all MWS of a district shows whether a class is over- or under-mapped,
in which districts, and whether the year-to-year swings agree (which U2 and U3 need).

LULC seasonal cropped area per MWS (ha), year Y = agricultural year Y-(Y+1):
  kharif = single kharif + double + triple;  rabi = single non-kharif + double + triple;  zaid = triple;
  plantation = plantation (v4 class 13).
DES seasons -> crop seasons:
  Kharif, Autumn, and Winter rice (aman, sown in the monsoon) -> kharif;
  Rabi and Winter crops other than rice -> rabi;  Summer -> zaid (boro rice in WB and Odisha is grown Dec-May,
  so it shows partly as rabi in LULC: reported separately);  Whole Year (sugarcane, banana, coconut, ...) ->
  perennial, compared with triple + plantation.
DES APY covers the principal field crops; vegetables, fruit and fodder are mostly missing, so LULC above DES by
10-30% is expected even when the map is right. Ratios far outside that, or a poor year-to-year correlation, flag
a class problem.
MWS on a district boundary are counted whole in one district (the one where most of its tehsil rows sit).

Area check: MWS on a district boundary are counted whole, so the summed MWS area exceeds the district. The
summed LULC area (all classes, 2017) is compared with the MI Census 2017-18 geographic area of the district's
villages (area_ratio), and LULC net cropped area (single kharif + single non-kharif + double + triple) with the
census net sown area; ratios divided by area_ratio are the area-adjusted ones.

Output: data/processed/lulc_vs_census_area.csv (district: area_ratio, netcrop_ratio, netcrop_ratio_areaadj),
        data/processed/lulc_vs_des_district.csv (district x year x season: lulc_ha, des_ha, ratio),
        data/processed/lulc_vs_des_summary.csv (district x season: median ratio, year correlation)
Usage : python scripts/54_lulc_vs_des.py [repo_root]
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parents[1]
P = ROOT / "data" / "processed"
DES_NAME = {"Amaravati": "Amravati", "Bolangir (Balangir)": "Balangir", "Kalaburagi": "Gulbarga",
            "Bara banki": "Barabanki"}


CEN_STATE = {"andhra pradesh": "AP", "bihar": "BH", "chhattisgarh": "CG", "gujarat": "GJ", "haryana": "HR",
             "jharkhand": "JH", "karnataka": "KR", "kerala": "KL", "madhya pradesh": "MP", "maharashtra": "MH",
             "odisha": "OD", "punjab": "PJ", "rajasthan": "RJ", "uttar pradesh": "UP", "west bengal": "WB",
             "telangana": "TL", "tamil nadu": "TN"}
CEN_NAME = {"Amaravati": "AMRAVATI", "Bolangir (Balangir)": "BALANGIR", "Kalaburagi": "GULBARGA",
            "Bara banki": "BARABANKI", "Mahesana": "MEHSANA"}


def census_area(lu):
    from rapidfuzz import fuzz, process
    lu = lu[lu.year == 2017].copy()
    cls = [c for c in lu.columns if c.endswith("_area") and c != "cropland_area"]
    lu["tot"] = lu[cls].sum(axis=1)
    lu["net_crop"] = lu[["single_kharif_cropped_area", "single_non_kharif_cropped_area", "doubly_cropped_area",
                         "triply_cropped_area"]].sum(axis=1)
    L = lu.groupby(["state", "district"])[["tot", "net_crop"]].sum()
    u = pd.read_csv(P / "mi6_village_irrigation.csv.gz", low_memory=False)
    u = u[u.in_schedule == 1]
    cen = u.groupby(["st", "district"])[["geo_ha", "nsa_ha"]].sum()
    rows = []
    for (s, d), r in L.iterrows():
        st = CEN_STATE[s.lower()]
        ks = list(cen.loc[st].index) if st in cen.index.get_level_values(0) else []
        h = process.extractOne(CEN_NAME.get(d, d.upper()), ks, scorer=fuzz.WRatio) if ks else None
        c = cen.loc[(st, h[0])] if h and h[1] > 85 else None
        rows.append(dict(state=s, district=d, census_district=h[0] if c is not None else None,
                         lulc_area_ha=r.tot, census_geo_ha=np.nan if c is None else c.geo_ha,
                         lulc_net_crop_ha=r.net_crop, census_nsa_ha=np.nan if c is None else c.nsa_ha))
    n = pd.DataFrame(rows)
    n["area_ratio"] = n.lulc_area_ha / n.census_geo_ha
    n.loc[(n.area_ratio < 0.7) | (n.area_ratio > 2), "area_ratio"] = np.nan  # census aggregate implausible
    n["netcrop_ratio"] = n.lulc_net_crop_ha / n.census_nsa_ha
    n["netcrop_ratio_areaadj"] = n.netcrop_ratio / n.area_ratio
    n.round(3).to_csv(P / "lulc_vs_census_area.csv", index=False)
    return n.set_index("district").area_ratio


def main():
    lu = pd.concat([pd.read_csv(f, dtype={"uid": str}) for f in
                    [ROOT / "data/raw/core_stack/district_lulc/lulc_vector.csv",
                     ROOT / "data/raw/core_stack/district_lulc/lulc_vector_batch.csv"] if f.exists()])
    home = lu.groupby(["uid", "district"]).size().reset_index().sort_values(0, ascending=False).drop_duplicates("uid")
    lu = lu.merge(home[["uid", "district"]], on=["uid", "district"]).drop_duplicates(["uid", "year"])
    lu["kharif"] = lu.single_kharif_cropped_area + lu.doubly_cropped_area + lu.triply_cropped_area
    lu["rabi"] = lu.single_non_kharif_cropped_area + lu.doubly_cropped_area + lu.triply_cropped_area
    lu["zaid"] = lu.triply_cropped_area
    lu["perennial"] = lu.triply_cropped_area + lu.plantation_area
    lu["plantation"] = lu.plantation_area
    L = lu.groupby(["state", "district", "year"])[["kharif", "rabi", "zaid", "perennial", "plantation"]].sum()
    L = L.stack().rename("lulc_ha").reset_index().rename(columns={"level_3": "season"})
    nm = lu.groupby(["state", "district"]).uid.nunique().rename("n_mws")

    des = pd.read_csv(P / "des_crop_apy.csv.gz")
    des["des_district"] = des.district.str.lower()
    s = des.season
    rice = des.crop.str.lower().str.startswith("rice")
    # Kerala's "Winter" rice (mundakan) is the second crop, sown Sep-Oct after the kharif (virippu) crop: rabi
    kl = des.state.str.lower() == "kerala"
    rice_k = rice & ~kl
    des["cs"] = np.select([s.isin(["Kharif", "Autumn"]) | ((s == "Winter") & rice_k),
                           (s == "Rabi") | ((s == "Winter") & ~rice_k), s == "Summer", s == "Whole Year"],
                          ["kharif", "rabi", "zaid", "perennial"], "other")
    des["year"] = des.year_start
    D = des.groupby(["state", "des_district", "year", "cs"]).area_ha.sum().rename("des_ha").reset_index()
    boro = des[(des.cs == "zaid") & rice].groupby(["state", "des_district", "year"]).area_ha.sum().rename("boro_ha")

    L["des_district"] = L.district.map(lambda d: DES_NAME.get(d, d)).str.lower()
    m = L.merge(D.rename(columns={"cs": "season"}), on=["state", "des_district", "year", "season"], how="left")
    m = m.merge(boro.reset_index(), on=["state", "des_district", "year"], how="left")
    m["ratio"] = m.lulc_ha / m.des_ha.where(m.des_ha > 0)
    m = m.merge(nm.reset_index(), on=["state", "district"])
    m.drop(columns="des_district").round(2).to_csv(P / "lulc_vs_des_district.csv", index=False)

    ov = m[m.des_ha.notna() & (m.season != "plantation")]
    rows = []
    for (st, di, se), g in ov.groupby(["state", "district", "season"]):
        r = g.lulc_ha.corr(g.des_ha) if len(g) >= 4 and g.des_ha.std() > 0 and g.lulc_ha.std() > 0 else np.nan
        rows.append(dict(state=st, district=di, season=se, n_years=len(g), lulc_median_ha=g.lulc_ha.median(),
                         des_median_ha=g.des_ha.median(), median_ratio=g.ratio.median(), year_corr=r,
                         lulc_cv=g.lulc_ha.std() / g.lulc_ha.mean(), des_cv=g.des_ha.std() / g.des_ha.mean()))
    sm = pd.DataFrame(rows)
    ar = census_area(lu)
    sm["area_ratio"] = sm.district.map(ar)
    sm["median_ratio_areaadj"] = sm.median_ratio / sm.area_ratio
    sm.round(3).to_csv(P / "lulc_vs_des_summary.csv", index=False)
    pd.set_option("display.width", 220)
    print("years compared:", sorted(ov.year.unique()))
    print("LULC / DES, area-adjusted (median over years):")
    print(sm.pivot_table(index="district", columns="season", values="median_ratio_areaadj").round(2).to_string())
    print("\nyear-to-year correlation, LULC vs DES:")
    print(sm.pivot_table(index="district", columns="season", values="year_corr").round(2).to_string())
    print("\nmedian over districts:", sm.groupby("season")[["median_ratio", "median_ratio_areaadj", "year_corr", "lulc_cv", "des_cv"]].median()
          .round(2).to_string())


if __name__ == "__main__":
    main()
