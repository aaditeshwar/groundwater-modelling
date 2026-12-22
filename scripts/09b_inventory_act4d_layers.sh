#!/usr/bin/env bash
# Second inventory pass: the fields of the vector layers that may hold the MWS connectivity graph and the
# pan-India hydrology, and the band metadata of AET/PET. Reads only; prints progress; writes into
# data/raw/core_stack/act4d_inventory/. Run in WSL from the groundwater-modelling folder:
#     bash scripts/09b_inventory_act4d_layers.sh [/mnt/act4d/core_stack_data]
set -u
[ -f .env ] && { set -a; . ./.env; set +a; }  # ACT4D_ROOT, CORE_API_KEY_FILE ... (see .env.example)
SRC="${1:-${ACT4D_ROOT:-/mnt/act4d/core_stack_data}}"
B="$SRC/base_layers"
OUT="data/raw/core_stack/act4d_inventory"
mkdir -p "$OUT"
step() { echo "[$(date +%H:%M:%S)] $*"; }

step "1/7 start of the MWS GeoJSON (its properties may differ from the .fgb)"
head -c 4000 "$B/Microwatershed_v2_with_details.geojson" | sed -E 's/\[\[\[[^]]*\]/[[[…]/g' > "$OUT/mws_geojson_head.txt"

step "2/7 converted/MWSv2.parquet schema and first rows"
P="$SRC/converted/MWSv2.parquet"
python3 - "$P" > "$OUT/mwsv2_parquet.txt" 2>&1 <<'EOF'
import sys
try:
    import pyarrow.parquet as pq
    f = pq.ParquetFile(sys.argv[1]); print(f.schema_arrow); print("rows", f.metadata.num_rows)
    t = f.read_row_group(0).slice(0, 3).to_pandas()
    for c in t.columns:
        v = t[c].astype(str).str.slice(0, 300).tolist(); print(c, "|", v)
except Exception as e:
    print("pyarrow failed:", type(e).__name__, e)
EOF
grep -q "pyarrow failed" "$OUT/mwsv2_parquet.txt" && ogrinfo -so -al "$P" >> "$OUT/mwsv2_parquet.txt" 2>&1

step "3/7 folders that may hold connectivity or tehsil-MWS links"
for d in tehsil_mws tehsil_watersheds basins static_layers SOGE aquifer soil_type surface_waterbodies drought spei; do
  [ -d "$B/$d" ] && find "$B/$d" -maxdepth 2 -type f -printf "$d/%P\t%s\n" | head -40
done > "$OUT/files_more_layers.tsv"
find "$SRC/original" -maxdepth 3 | head -100 > "$OUT/files_original.txt"

step "4/7 fields of candidate vector layers"
for f in "$B"/tehsil_mws/* "$B"/basins/pan_india_basins.gpkg "$B"/drainage_lines_pan_india.gpkg "$B"/aquifer/aquifer.geojson "$B"/gwra_2011.geojson "$B"/canal/canal.fgb "$B"/River_pan_india.geojson; do
  [ -f "$f" ] || continue
  case "$f" in *.gpkg|*.fgb|*.geojson|*.shp|*.parquet) ;; *) continue ;; esac
  echo "   $f"
  echo "=== $f" >> "$OUT/vector_fields.txt"
  timeout 300 ogrinfo -so -al "$f" 2>&1 | grep -v -E "MEMBER|ELLIPSOID|LENGTHUNIT|ANGLEUNIT|AXIS|ORDER|ENSEMBLE|PRIMEM|USAGE|SCOPE|AREA\[|BBOX|ID\[|CS\[" >> "$OUT/vector_fields.txt"
done

step "5/7 pan-India hydrology layers: fields, manifest, record"
for v in hydrology hydrology_v3; do
  f=$(ls "$B/$v/fortnightly/"*.gpkg 2>/dev/null | head -1)
  [ -n "$f" ] && { echo "=== $f"; timeout 300 ogrinfo -so -al "$f" | grep -v -E "MEMBER|ELLIPSOID|LENGTHUNIT|ANGLEUNIT|AXIS|ORDER|ENSEMBLE|PRIMEM|USAGE|SCOPE|AREA\[|BBOX|ID\[|CS\[" | head -80; } >> "$OUT/hydrology_fields.txt" 2>&1
  m=$(ls "$B/$v/fortnightly/"*manifest.csv 2>/dev/null | head -1); [ -n "$m" ] && head -5 "$m" >> "$OUT/hydrology_fields.txt"
  r=$(ls "$B/$v/fortnightly/"*record.json 2>/dev/null | head -1); [ -n "$r" ] && head -c 3000 "$r" >> "$OUT/hydrology_fields.txt"
done

step "6/7 AET and PET band metadata (descriptions, scale, offset, tags)"
for f in "$SRC/AET_Rasters/AET_AEZ_10/AET_10_2017_cog.tif" "$SRC/PET_Rasters/PET_AEZ_10/merge_PET_10_2017_cog.tif"; do
  echo "=== $f"; gdalinfo -mdd all "$f" | grep -i -E "band|description|scale|offset|unit|nodata|=" | grep -v -i overview | head -80
done > "$OUT/aet_pet_bands.txt" 2>&1
ls "$SRC/AET_Rasters/AET_AEZ_10/" "$SRC/PET_Rasters/PET_AEZ_10/" >> "$OUT/aet_pet_bands.txt" 2>&1

step "7/7 AET and PET values for 2017, all 13 bands, at one point in Godda (87.21 E, 24.83 N; AEZ 12)"
for f in $(ls "$SRC"/AET_Rasters/AET_AEZ_12/*2017* "$SRC"/PET_Rasters/PET_AEZ_12/*2017* 2>/dev/null); do
  echo "=== $f"; gdallocationinfo -valonly -wgs84 "$f" 87.21 24.83
done > "$OUT/aet_pet_point_godda.txt" 2>&1

step "done"; ls -la "$OUT"
