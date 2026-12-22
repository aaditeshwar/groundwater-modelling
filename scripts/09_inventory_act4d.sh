#!/usr/bin/env bash
# Inventory of the CoRE Stack data on the NFS mount (AET, PET, LULC, AEZ, MWS layer with its connectivity),
# written into the project folder so it can be read from there. Run in WSL from the groundwater-modelling folder:
#     bash scripts/09_inventory_act4d.sh [/mnt/act4d/core_stack_data]
# Needs gdal-bin (sudo apt install gdal-bin). Reads only; writes data/raw/core_stack/act4d_inventory/.
# Each step prints when it starts. Nothing walks the whole tree: listings stop at a few levels and 200 files.
set -u
[ -f .env ] && { set -a; . ./.env; set +a; }  # ACT4D_ROOT, CORE_API_KEY_FILE ... (see .env.example)
SRC="${1:-${ACT4D_ROOT:-/mnt/act4d/core_stack_data}}"
OUT="data/raw/core_stack/act4d_inventory"
mkdir -p "$OUT"
step() { echo "[$(date +%H:%M:%S)] $*"; }

step "1/6 folder tree, 3 levels"
find "$SRC" -maxdepth 3 | sort > "$OUT/tree.txt"

step "2/6 file lists per layer folder (first 200 files each, with sizes)"
for d in "$SRC"/AET_Rasters "$SRC"/PET_Rasters "$SRC"/base_layers "$SRC"/base_layers/lulc; do
  [ -d "$d" ] || continue
  find "$d" -maxdepth 3 -type f -printf '%P\t%s\n' 2>/dev/null | head -200 > "$OUT/files_$(basename "$d").tsv"
  echo "   $(basename "$d"): $(wc -l < "$OUT/files_$(basename "$d").tsv") files listed"
done
find "$SRC" -maxdepth 4 -ipath '*v4*' -type f 2>/dev/null | head -100 > "$OUT/files_lulc_v4.txt"

step "3/6 raster metadata: one AET, one PET, one LULC, one LULC v4 file"
for d in AET_Rasters PET_Rasters base_layers/lulc; do
  f=$(find "$SRC/$d" -maxdepth 3 -type f \( -iname '*.tif' -o -iname '*.tiff' -o -iname '*.vrt' \) 2>/dev/null | head -1)
  [ -n "$f" ] && { echo "   $f"; gdalinfo "$f" > "$OUT/gdalinfo_$(basename "$d").txt" 2>&1; }
done
f=$(grep -iE '\.(tif|tiff|vrt)$' "$OUT/files_lulc_v4.txt" | head -1)
[ -n "$f" ] && { echo "   $f"; gdalinfo "$f" > "$OUT/gdalinfo_lulc_v4.txt" 2>&1; }

step "4/6 AEZ boundaries: fields and attributes"
A="$SRC/base_layers/AEZ_GeoJSON.geojson"
[ -f "$A" ] && { ogrinfo -so -al "$A" > "$OUT/aez_summary.txt" 2>&1; ogr2ogr -f CSV "$OUT/aez_attributes.csv" "$A" 2>/dev/null; }

step "5/6 MWS layer: fields, feature count, extent"
M="$SRC/base_layers/Microwatershed_v2_with_details.fgb"
[ -f "$M" ] || M="$SRC/base_layers/Microwatershed_v2_with_details.geojson"
ogrinfo -so -al "$M" > "$OUT/mws_summary.txt" 2>&1
ogrinfo -al -limit 3 "$M" 2>/dev/null | grep -v -E '^\s*(MULTI)?POLYGON' | head -150 > "$OUT/mws_first3.txt"

step "6/6 MWS attributes without geometry (all MWS; includes upstream / downstream fields): can take a few minutes"
ogr2ogr -f CSV /vsistdout/ "$M" 2>/dev/null | gzip > "$OUT/mws_attributes.csv.gz"
echo "   $(zcat "$OUT/mws_attributes.csv.gz" | wc -l) lines"

step "done"
ls -la "$OUT"
