"""Pack the outputs of a sub-basin's main fit into one archive for drawing the community-page figures elsewhere.

Usage : python scripts/98p_pack_stage.py <root> sub=cau main=CAU_E2_2 alt=CAU_E2_3 mws=1_5145 tehsil=Channarayapatna
                                        [members=CAU_Fk2,CAU_Fe2,CAU_E1_2]
Output: data/interim/_stage_<sub>_final.tgz
Holds : gw-var/<main> and <alt>: data/processed/jointw_params.csv, map_*.csv, borewell_test_set.csv, figures/*.png;
        data/processed: the two runs' query files, card facts of main and members, sanity and performance tables of
        the main fit, the tehsil's village balance and village view, the region tables; docs/figures/*_<sub>.png and
        the locator maps of the example MWS. Reads only; a missing file is listed, not an error.
"""
import glob
import sys
import tarfile
from pathlib import Path


def main():
    root = Path(sys.argv[1]).resolve()
    kw = dict(a.split("=", 1) for a in sys.argv[2:])
    sub, mn, alt, mws, teh = kw["sub"].lower(), kw["main"], kw["alt"], kw["mws"], kw["tehsil"]
    members = [m for m in kw.get("members", "").split(",") if m]
    pats = []
    for r in (mn, alt):
        pats += [f"gw-var/{r}/data/processed/jointw_params.csv", f"gw-var/{r}/data/processed/map_*.csv",
                 f"gw-var/{r}/data/processed/borewell_test_set.csv", f"gw-var/{r}/figures/*.png",
                 f"data/processed/query_{r.lower()}_*"]
    pats += [f"data/processed/card_facts*{r}*" for r in [mn] + members]
    pats += [f"data/processed/sanity*{mn}*", f"data/processed/*{mn.lower()}*perf_by_region*",
             f"data/processed/village_balance_{teh}.csv", f"data/processed/village_mws_view_{teh}.json",
             f"data/processed/region_{sub}*.csv", f"docs/figures/*_{sub}.png", f"docs/figures/locator_{mws}*"]
    out = root / "data" / "interim" / kw.get("out", f"_stage_{sub}_final.tgz")  # out=<file name> (2027-01-02): a repack beside the earlier pack
    if "/" in out.name or out.exists() and "out" in kw:
        sys.exit(f"{out} exists already: pick another name")
    n = 0
    with tarfile.open(out, "w:gz") as t:
        for p in pats:
            hits = sorted(glob.glob(str(root / p)))
            if not hits:
                print("nothing matches:", p)
            for h in hits:
                t.add(h, arcname=str(Path(h).relative_to(root)))
                n += 1
    print(f"{n} files, {out.stat().st_size:,} bytes: {out}")


if __name__ == "__main__":
    main()
