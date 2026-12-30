"""Water balance, step 1: which micro-watersheds (MWS) to close the balance over, and the villages that live on them.

Why: the work is for rural communities. Town MWS have water uses (municipal supply, industry, imports) that the
rural data do not describe, so the balance is closed only where land is mostly crops, trees and shrubs. Each kept
MWS then gets the villages that overlap it, with their people and animals, and each village is classed rural or
town by its density; only rural villages count towards village water demand.

Rule (2026-12-20, approved plan): keep an MWS when, averaged over 2017-2024 LULC v4 (CoRE lulc_vector),
  crops (single kharif, single non-kharif, double, triple, cropland, plantation) + trees/forest + shrubs/scrub
  >= RURAL_MIN (0.60) of its classified land, and built-up <= BUILT_MAX (0.15).
Village class: town when people per ha of its CoRE polygon > 50 or population > 100,000
(config/village_balance_params.csv), else rural.

Inputs : data/raw/core_stack/district_lulc/lulc_vector*.csv, data/interim/mws_centroids_pilots.csv,
         data/raw/core_stack/villages/*/*/{villages,mws_villages}.csv,
         data/raw/core_stack/static/{social_economic_indicator,livestock}.csv
Outputs: data/processed/rural_mws.csv        one row per pilot MWS: land shares, kept flag, reason
         data/processed/mws_village_links.csv one row per kept MWS x village: overlap, village class, people, animals
Usage  : python scripts/61_rural_mws.py [repo_root]
"""
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parents[1]
P, I, RAW = ROOT / "data" / "processed", ROOT / "data" / "interim", ROOT / "data" / "raw" / "core_stack"
RURAL_MIN, BUILT_MAX = 0.60, 0.15
ANIMALS = ["cattle_total", "buffalo_total", "pig_total", "sheep_total", "goat_total"]


def land_shares():
    lu = pd.concat([pd.read_csv(f, dtype={"uid": str}) for f in
                    [RAW / "district_lulc/lulc_vector.csv", RAW / "district_lulc/lulc_vector_batch.csv"]
                    if f.exists()]).drop_duplicates(["uid", "year"])
    lu = lu[lu.year.between(2017, 2024)]
    # CoRE leaves plantation_area blank (not 0) for a third of Bhilwara's MWS in every year; blank = none
    lu[[c for c in lu.columns if c.endswith("_area")]] = lu[[c for c in lu.columns if c.endswith("_area")]].fillna(0)
    g = lu.groupby("uid").mean(numeric_only=True)
    # a class CoRE has no pixels of in the whole fetch (e.g. plantation in the Krishna districts) has no column
    for c in ["single_kharif_cropped_area", "single_non_kharif_cropped_area", "doubly_cropped_area",
              "triply_cropped_area", "cropland_area", "plantation_area", "k_water_area", "kr_water_area",
              "krz_water_area", "tree_forest_area", "shrub_scrub_area", "barrenlands_area", "built-up_area"]:
        if c not in g:
            g[c] = 0.0
    crop = (g.single_kharif_cropped_area + g.single_non_kharif_cropped_area + g.doubly_cropped_area +
            g.triply_cropped_area + g.cropland_area + g.plantation_area)
    water = g.k_water_area + g.kr_water_area + g.krz_water_area
    land = crop + g.tree_forest_area + g.shrub_scrub_area + g.barrenlands_area + g["built-up_area"] + water
    S = pd.DataFrame({"crop": crop / land, "trees": g.tree_forest_area / land, "shrubs": g.shrub_scrub_area / land,
                      "barren": g.barrenlands_area / land, "built": g["built-up_area"] / land,
                      "water": water / land, "land_ha": land})
    return S.reset_index()


def main():
    pil = pd.read_csv(I / "mws_centroids_pilots.csv", dtype={"uid": str})[["uid", "area_ha"]].drop_duplicates("uid")
    S = pil.merge(land_shares(), on="uid", how="left")
    S["vegetated"] = S.crop + S.trees + S.shrubs
    S["kept"] = (S.vegetated >= RURAL_MIN) & (S.built <= BUILT_MAX)
    S["reason"] = ""
    S.loc[S.vegetated.isna(), "reason"] = "no LULC"
    S.loc[S.vegetated < RURAL_MIN, "reason"] = "vegetated share below %.2f" % RURAL_MIN
    S.loc[S.built > BUILT_MAX, "reason"] = "built-up above %.2f" % BUILT_MAX
    S.to_csv(P / "rural_mws.csv", index=False)

    prm = pd.read_csv(ROOT / "config" / "village_balance_params.csv")
    prm = dict(zip(prm.key, prm.value.astype(float)))
    pop = pd.read_csv(RAW / "static/social_economic_indicator.csv").drop_duplicates("village_id")
    liv = pd.read_csv(RAW / "static/livestock.csv")
    liv = liv[liv.data_availability_status == "matched"].drop_duplicates("village_id")
    links = []
    for d in (RAW / "villages").glob("*/*__*"):
        if not (d / "villages.csv").exists() or not (d / "mws_villages.csv").exists():
            # a tehsil the CoRE API returned no villages for (Janjgir - Champa, 30 Dec 2026): its MWS get no village data
            print(f"left out, no village files: {d.parent.name}/{d.name}", flush=True)
            continue
        ov = pd.read_csv(d / "mws_villages.csv", dtype={"mws_uid": str}).rename(columns={"mws_uid": "uid"})
        vl = pd.read_csv(d / "villages.csv").drop_duplicates("vill_id")
        ov = ov[ov.vill_id > 0].drop_duplicates(["uid", "vill_id"])
        ov = ov.merge(vl[["vill_id", "vill_name", "area_ha"]].rename(columns={"area_ha": "vill_area_ha"}),
                      on="vill_id", how="left")
        ov["tehsil_dir"] = d.name.split("__")[1]
        links.append(ov)
    L = pd.concat(links).drop_duplicates(["uid", "vill_id"])
    L = L[L.uid.isin(S.loc[S.kept, "uid"])]
    L = L.merge(pop[["village_id", "total_population"]].rename(columns={"village_id": "vill_id"}), on="vill_id",
                how="left").merge(liv[["village_id"] + ANIMALS].rename(columns={"village_id": "vill_id"}),
                                  on="vill_id", how="left")
    L["livestock_matched"] = L[ANIMALS].notna().any(axis=1)
    dens = L.total_population / L.vill_area_ha.clip(lower=1)
    L["village_class"] = "rural"
    L.loc[(dens > prm["urban_density_per_ha"]) | (L.total_population > prm["urban_population"]), "village_class"] \
        = "town"
    L.loc[L.total_population.isna(), "village_class"] = "no census match"
    L["share_of_village_in_mws"] = L.area_intersect_ha / L.vill_area_ha.clip(lower=1e-6)
    L.to_csv(P / "mws_village_links.csv", index=False)
    print(f"MWS kept: {int(S.kept.sum())} of {len(S)} ({S.kept.mean():.0%}); dropped by reason:",
          S.loc[~S.kept, "reason"].value_counts().to_dict())
    print("links:", len(L), "| villages by class:", L.drop_duplicates("vill_id").village_class.value_counts().to_dict())


if __name__ == "__main__":
    main()
