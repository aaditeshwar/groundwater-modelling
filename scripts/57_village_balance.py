"""U1.1: village water balance, demand first, for communities and CSOs (version 2, 2026-12-20).

Why: communities and the CSOs that work with them budget water by village, starting from what water is needed and
then asking where it comes from. The groundwater model works by micro-watershed (MWS); a village usually spans
several MWS. This script builds, per village, water year and season:

  1. RAIN: rainfall, of which some runs off, some recharges the aquifer and the rest is held in the soil.
  2. NEEDS (water consumed): crops on rain, other vegetation on rain, irrigation (consumed by crops), homes,
     animals; plus irrigation water applied but not consumed (it returns to the aquifer or evaporates).
  3. SOURCES: every need is attributed to a source by editable rules (config/village_balance_params.csv, with
     per-village overrides in config/village_overrides.csv: vill_id,key,value):
       - crops and plants on rain    <- rain held in the soil
       - irrigation                  <- the MI Census source shares of each MWS (dug wells = shallow groundwater,
                                         tube and bore wells = deep groundwater, surface schemes and canals = surface)
                                         as pumped in the groundwater model (W1, W2, CGWB-anchored) and applied from
                                         surface sources (consumption / surface efficiency)
       - homes                       <- piped scheme (default 80%, pumped from borewells = deep groundwater), and for
                                         the rest hand pumps and borewells (deep), open wells (shallow), ponds and
                                         streams; in Mar-May part of the open-well share moves to borewells
       - animals                     <- ponds, tanks and streams while they hold water (the LULC water classes give
                                         the water area left in each season, as a share of the kharif water area),
                                         the rest from open wells and borewells
  4. GROUNDWATER ACCOUNT: into the aquifer (rain recharge; canals, tanks, return flow and stream seepage), out of it
     (pumping for irrigation; pumping for homes and animals; natural drainage to streams), and the change in storage.

Towns (people per ha of the CoRE polygon above urban_density_per_ha, or more than urban_population) are reported
separately at the urban norm and not counted as groundwater pumping (their supply is usually a surface scheme).
Villages without a livestock match get the tehsil's animals per person (flagged livestock_filled).

Inputs : <run>/data/processed/jointw_pilots_mws.csv.gz and blue_water_pilots_mws.csv.gz (the model run to use),
         data/interim/mws_fortnight_pilots.csv.gz, data/raw/core_stack/district_lulc/lulc_vector*.csv,
         data/raw/core_stack/villages/<state>/<district>__<tehsil>/, data/raw/core_stack/static/
         {social_economic_indicator,livestock}.csv (from 08b), config/village_balance_params.csv
Outputs: data/processed/village_balance_<tehsil>.csv (one row per village x water year x season; volumes in m3)
Usage  : python scripts/57_village_balance.py <tehsil> [model_processed_dir]

Closed balance (version 3, 2026-12-20, plan step 8): when the run directory holds et_by_cover_mws*.csv.gz (62) and the
model terms carry seepage / tree_gw / industry (49 with CLOSED=1), the sheet uses them: ET by cover from MOD16 (crops,
orchards, trees, shrubs and other vegetation, open water), green from the soil bucket, trees topping up from shallow
groundwater; seepage from tanks and canals enters the groundwater account; industrial pumping leaves it.
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
P, I = ROOT / "data" / "processed", ROOT / "data" / "interim"
DAYS = {"K": 153, "R": 120, "Z": 92}  # Jun-Oct, Nov-Feb, Mar-May
ANIMALS = {"cattle_total": "l_cattle", "buffalo_total": "l_buffalo", "pig_total": "l_pig", "sheep_total": "l_sheep",
           "goat_total": "l_goat"}


def et_files(run):
    """The ET-by-cover table of the run: the one it was fitted with (ET_TAG in its switches.json) if that is there,
    else the last by name (27 Dec 2026: the newest table, _v3, had been taken for a run fitted with _v2)."""
    ef = sorted(run.glob("et_by_cover_mws_rs*.csv.gz")) or sorted(run.glob("et_by_cover_mws.csv.gz"))
    try:
        import json as _json
        tag = _json.loads((run.parents[1] / "switches.json").read_text()).get("ET_TAG", "")
        own = [f_ for f_ in ef if f_.name.endswith(f"{tag}.csv.gz")] if tag else []
        return own or ef
    except Exception:  # noqa: BLE001
        return ef


def params():
    c = pd.read_csv(ROOT / "config" / "village_balance_params.csv")
    return dict(zip(c.key, c.value.astype(float)))


def overrides():
    f = ROOT / "config" / "village_overrides.csv"
    if not f.exists():
        return {}
    o = pd.read_csv(f)
    return {(int(r.vill_id), r.key): float(r.value) for r in o.itertuples()}


def mws_terms(run):
    """per MWS, water year and season, mm over the MWS"""
    J = pd.read_csv(run / "jointw_pilots_mws.csv.gz", dtype={"uid": str})
    B = pd.read_csv(run / "blue_water_pilots_mws.csv.gz", dtype={"uid": str})
    B = B.drop_duplicates(["uid", "wyear", "season"]) if "wyear" in B else B
    B["season"] = B.season.map({"kharif": "K", "rabi": "R", "zaid": "Z"})
    B = B.rename(columns={"wyear": "year", "shallow_mm": "blue_shallow", "deep_mm": "blue_deep", "sw_mm": "blue_sw"})
    f = pd.read_csv(I / "mws_fortnight_pilots.csv.gz", dtype={"uid": str})
    f = f.drop_duplicates(["uid", "date"])  # an MWS that straddles tehsils is listed under each of them (found 27 Dec 2026): one row per MWS and date
    # the run's own rain and runoff (30 Dec 2026: the village account read CoRE rain and unscaled runoff beside the
    # recharge of a run fitted on IMD rain, because RAIN and RO_SCALE were taken from the environment only)
    try:
        import json as _json
        import os as _os
        _sw = _json.loads((run.parents[1] / "switches.json").read_text())
        for _k in ("RAIN", "RAIN_FILE", "RO_SCALE"):
            if _sw.get(_k) not in (None, "") and _k not in _os.environ:
                _os.environ[_k] = str(_sw[_k])
    except Exception:  # noqa: BLE001
        pass
    import rainsrc
    f = rainsrc.swap(f, I)  # RAIN=imd, RO_SCALE (rainsrc.py)
    d = pd.to_datetime(f.date)
    m = d.dt.month
    f["season"] = np.select([m.between(6, 10), (m >= 11) | (m <= 2)], ["K", "R"], "Z")
    f["year"] = np.where(m >= 6, d.dt.year, d.dt.year - 1)
    F = f.groupby(["uid", "year", "season"]).agg(P=("precip_mm", "sum"), Q=("runoff_mm", "sum"),
                                                  green_et=("et_mm", "sum")).reset_index()
    lu = pd.concat([pd.read_csv(x, dtype={"uid": str}) for x in
                    [ROOT / "data/raw/core_stack/district_lulc/lulc_vector.csv",
                     ROOT / "data/raw/core_stack/district_lulc/lulc_vector_batch.csv"] if x.exists()])
    lu = lu.drop_duplicates(["uid", "year"])
    if "plantation_area" not in lu:  # some states' LULC tables have no plantation column (KRU, 27 Dec 2026)
        lu["plantation_area"] = 0.0
    crop = (lu.single_kharif_cropped_area + lu.single_non_kharif_cropped_area + lu.doubly_cropped_area +
            lu.triply_cropped_area + lu.cropland_area + lu.plantation_area)
    land = crop + lu.tree_forest_area + lu.shrub_scrub_area + lu.barrenlands_area + lu["built-up_area"] + \
        lu.k_water_area + lu.kr_water_area + lu.krz_water_area
    L = pd.DataFrame({"uid": lu.uid, "year": lu.year, "crop_share": (crop / land.where(land > 0)).fillna(0),
                      "water_K": lu.k_water_area + lu.kr_water_area + lu.krz_water_area,
                      "water_R": lu.kr_water_area + lu.krz_water_area, "water_Z": lu.krz_water_area,
                      "land_ha": land})
    T = J.merge(F, on=["uid", "year", "season"], how="left").merge(
        B[["uid", "year", "season", "blue_shallow", "blue_deep", "blue_sw"]], on=["uid", "year", "season"],
        how="left").merge(L, on=["uid", "year"], how="left")
    T = T.fillna({"blue_shallow": 0, "blue_deep": 0, "blue_sw": 0, "crop_share": 0})
    ef = et_files(run)
    if ef:
        E = pd.read_csv(ef[-1], dtype={"uid": str})[["uid", "year", "season", "soil_crops", "soil_orchards",
                                                       "soil_trees", "soil_other", "e_open"]]
        T = T.merge(E, on=["uid", "year", "season"], how="left")
    for c in ["seepage", "tree_gw", "industry", "homes_animals"]:
        if c not in T.columns:
            T[c] = 0.0
    # water area left in the season, as a share of the kharif water area, and how much water area there is at all
    wK = T.water_K.fillna(0)
    T["water_left"] = np.select([T.season == "K", T.season == "R"], [1.0, T.water_R / wK.where(wK > 0)],
                                T.water_Z / wK.where(wK > 0))
    T["water_left"] = T.water_left.fillna(0).clip(0, 1)
    T["water_frac"] = (wK / T.land_ha.where(T.land_ha > 0)).fillna(0)
    return T


def village_counts(tehsil):
    S = ROOT / "data" / "raw" / "core_stack" / "static"
    pop = pd.read_csv(S / "social_economic_indicator.csv")
    liv = pd.read_csv(S / "livestock.csv")
    pop = pop[pop.tehsil == tehsil].drop_duplicates("village_id")
    liv = liv[(liv.tehsil == tehsil) & (liv.data_availability_status == "matched")].drop_duplicates("village_id")
    C = pop[["village_id", "total_population"]].merge(liv[["village_id"] + list(ANIMALS)], on="village_id",
                                                      how="left")
    C["livestock_filled"] = C[list(ANIMALS)].isna().all(axis=1)
    m = ~C.livestock_filled & (C.total_population > 0)
    for c in ANIMALS:
        rate = C.loc[m, c].sum() / max(C.loc[m, "total_population"].sum(), 1)
        C.loc[C.livestock_filled, c] = C.loc[C.livestock_filled, "total_population"] * rate
    return C.rename(columns={"village_id": "vill_id"})


def main():
    tehsil = sys.argv[1]
    run = Path(sys.argv[2]) if len(sys.argv) > 2 else P
    k = params()
    ovr = overrides()
    vdir = next((ROOT / "data" / "raw" / "core_stack" / "villages").glob(f"*/*__{tehsil.replace(' ', '_')}"))
    ov = pd.read_csv(vdir / "mws_villages.csv", dtype={"mws_uid": str}).rename(columns={"mws_uid": "uid"})
    vl = pd.read_csv(vdir / "villages.csv").drop_duplicates("vill_id")  # Patan lists Bhilai Nagar 140 times
    ov = ov[ov.vill_id > 0].drop_duplicates(["uid", "vill_id"])
    T = mws_terms(run)
    # rock run with one store (SINGLE_STORE in the run's switches.json): all pumping there is booked on the one store,
    # so "shallow" and "deep" are not separate sources in those MWS; one_store_share says how much of a village's
    # groundwater irrigation comes from such MWS, and a figure or card must then speak of groundwater, not of well type
    T["gw_one"] = 0.0
    try:
        import json as _json
        _sw = _json.loads((run.parents[1] / "switches.json").read_text())
        _ss = [x for x in str(_sw.get("SINGLE_STORE") or "").split(",") if x]
        if _ss:
            _reg = pd.read_csv(I / (_sw.get("REGIONS_FILE") or "mws_regions_pilots.csv"), dtype={"uid": str}) \
                .drop_duplicates("uid").set_index("uid").subtype
            _one = T.uid.map(_reg).isin(_ss)
            T.loc[_one, "gw_one"] = (T.W1 + T.W2)[_one]
            print(f"one-store rock ({', '.join(_ss)}): {int(T[_one].uid.nunique())} of {T.uid.nunique()} MWS in this table")
    except Exception as e:  # noqa: BLE001
        print("one-store flag not set:", e)
    vol = ["P", "Q", "recharge", "green_et", "blue_shallow", "blue_deep", "blue_sw", "W1", "W2", "other_recharge",
           "channel", "return", "discharge", "lateral", "dS1", "dS2", "seepage", "tree_gw", "industry", "homes_animals", "gw_one"]
    vol += [c for c in ("lateral_in", "lateral2") if c in T.columns]  # 31 Dec 2026: sideways flow in and out, not only net
    BY_COVER = "soil_crops" in T.columns
    if BY_COVER:
        vol += ["soil_crops", "soil_orchards", "soil_trees", "soil_other", "e_open"]
        T[["soil_crops", "soil_orchards", "soil_trees", "soil_other", "e_open"]] = \
            T[["soil_crops", "soil_orchards", "soil_trees", "soil_other", "e_open"]].fillna(0)
    X = ov.merge(T, on="uid")
    X["green_crop"] = X.green_et * X.crop_share
    a10 = X.area_intersect_ha * 10.0  # mm x ha x 10 = m3
    for c in vol + ["green_crop"]:
        X[c] = X[c] * a10
    X["wl_w"] = X.water_left * X.area_intersect_ha
    X["wf_w"] = X.water_frac * X.area_intersect_ha
    V = X.groupby(["vill_id", "year", "season"])[vol + ["green_crop", "wl_w", "wf_w", "area_intersect_ha"]].sum() \
        .reset_index()
    V["water_left"] = V.wl_w / V.area_intersect_ha
    V["water_frac"] = V.wf_w / V.area_intersect_ha
    V = V.drop(columns=["wl_w", "wf_w"])
    V = V.merge(village_counts(tehsil), on="vill_id", how="left").merge(vl[["vill_id", "vill_name", "area_ha"]],
                                                                         on="vill_id", how="left")

    def par(key):
        """the parameter, with any per-village override"""
        base = k[key]
        if not ovr:
            return np.full(len(V), base)
        return np.array([ovr.get((int(v), key), base) for v in V.vill_id])

    days = V.season.map(DAYS).values
    zaid = (V.season == "Z").values
    popn = V.total_population.fillna(0).values

    # 1. rain
    V["rain"], V["runoff"], V["recharge_rain"] = V.P, V.Q, V.recharge
    V["soil_held"] = V.P - V.Q - V.recharge

    # 2. needs
    V["urban"] = (popn / V.area_ha.clip(lower=1).values > k["urban_density_per_ha"]) | (popn > k["urban_population"])
    rural = np.where(V.urban, 0.0, popn)
    V["homes"] = rural * par("lpcd_rural") * (1 + par("conveyance_loss")) * days / 1000.0
    V["homes_town"] = np.where(V.urban, popn, 0.0) * k["lpcd_urban"] * (1 + k["conveyance_loss"]) * days / 1000.0
    lpd = sum(V[c].fillna(0).values * par(p) for c, p in ANIMALS.items())
    lpd = np.where(V.urban & V.livestock_filled.fillna(False).astype(bool), 0.0, lpd)
    V["animals"] = lpd * days / 1000.0 * np.where(zaid, par("livestock_summer_factor"), 1.0)
    if BY_COVER:
        V["crops_on_rain"] = V.soil_crops + V.soil_orchards
        V["trees_on_rain"] = V.soil_trees
        V["trees_on_groundwater"] = V.tree_gw
        V["shrubs_on_rain"] = V.soil_other
        V["plants_on_rain"] = V.trees_on_rain + V.shrubs_on_rain
        V["ponds_evaporation"] = V.e_open
        V["green_et"] = V.crops_on_rain + V.plants_on_rain
        V["soil_held"] = V.P - V.Q - V.recharge  # held in the soil, or moving below the root zone to streams
    else:
        V["crops_on_rain"] = V.green_crop
        V["plants_on_rain"] = V.green_et - V.green_crop
    eff = par("surface_irrigation_efficiency")
    gw_pumped = V.W1 + V.W2
    blue_gw = V.blue_shallow + V.blue_deep
    V["irrigation_consumed"] = np.minimum(blue_gw, gw_pumped) + V.blue_sw
    V["irrigation_not_consumed"] = (gw_pumped - np.minimum(blue_gw, gw_pumped)) + V.blue_sw * (1 / eff - 1)

    # 3. sources
    # homes
    piped = par("piped_share")
    pdeep = par("piped_from_deep_gw")
    dug = par("nonpiped_dugwell") * np.where(zaid, 1 - par("dugwell_summer_shift"), 1.0)
    bore = par("nonpiped_borewell") + (par("nonpiped_dugwell") - dug)
    surf = par("nonpiped_surface")
    h = V.homes.values
    homes_deep = h * (piped * pdeep + (1 - piped) * bore)
    homes_shallow = h * (1 - piped) * dug
    homes_surface = h * (piped * (1 - pdeep) + (1 - piped) * surf)
    # animals: surface share x water still present x whether there is enough water area at all
    base = np.select([V.season == "K", V.season == "R"], [par("livestock_surface_kharif"),
                                                          par("livestock_surface_rabi")], par("livestock_surface_zaid"))
    present = np.clip(V.water_frac.values / par("livestock_pond_area_full"), 0, 1)
    s_surf = base * np.where(V.season == "K", 1.0, V.water_left.values) * present
    an = V.animals.values
    animals_surface = an * s_surf
    animals_shallow = an * (1 - s_surf) * par("livestock_gw_shallow")
    animals_deep = an * (1 - s_surf) * (1 - par("livestock_gw_shallow"))
    V["src_rain_in_soil"] = V.green_et
    V["src_shallow_gw"] = V.W1 + homes_shallow + animals_shallow + V.tree_gw
    V["src_deep_gw"] = V.W2 + homes_deep + animals_deep
    V["src_surface"] = V.blue_sw / eff + homes_surface + animals_surface
    V["src_piped_scheme"] = h * piped  # part of the above (deep groundwater by default)
    V["homes_animals_gw"] = homes_shallow + animals_shallow + homes_deep + animals_deep

    # 4. groundwater account (both stores); the model's storage change does not include homes and animals
    V["gw_in_rain"] = V.recharge
    V["gw_in_other"] = V.other_recharge + V.channel + V["return"] + V.seepage + V.lateral.clip(lower=0)
    V["gw_in_tanks_canals"] = V.seepage
    V["gw_out_irrigation"] = gw_pumped
    V["gw_out_trees"] = V.tree_gw
    V["gw_out_industry"] = V.industry
    V["gw_out_lateral"] = (-V.lateral).clip(lower=0)
    V["gw_out_homes_animals"] = V.homes_animals_gw
    V["gw_out_drainage"] = V.discharge
    # where the model already took homes and animals out at MWS level (HOMES=1), swap that MWS-level amount for the
    # village's own; otherwise take the village's amount out here
    V["gw_change"] = V.dS1 + V.dS2 + V.homes_animals - V.homes_animals_gw
    V["one_store_share"] = (V.gw_one / gw_pumped.where(gw_pumped > 0)).fillna(0).clip(0, 1).round(3)
    out = P / f"village_balance_{tehsil}.csv"
    V.to_csv(out, index=False)
    print(f"{V.vill_id.nunique()} villages, {len(V)} rows -> {out.name}")


if __name__ == "__main__":
    main()
