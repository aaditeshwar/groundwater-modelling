#!/usr/bin/env bash
# One-time set-up of a basin clone of this repo, inside it (run by hand, from this repo's folder):
#     bash scripts/setup_basin_clone.sh KRU            -> ./gw-kru (ignored by this repo's git)
# The clone has its own config/local, data/interim, data/processed and gw-var, so a basin run never touches the pilot
# data here. It shares, by symbolic link, this repo's raw data that does not depend on the tehsil list, the Python
# environments, the key files (linked, never read here) and handoff/ (so the NFS loop sees its jobs).
set -euo pipefail
NAME=${1:?usage: bash scripts/setup_basin_clone.sh <SUB-BASIN CODE, e.g. KRU>}
MAIN=$(cd "$(dirname "$0")/.." && pwd)
DEST="$MAIN/gw-$(echo "$NAME" | tr 'A-Z' 'a-z')"
[ -e "$DEST" ] && { echo "$DEST exists already"; exit 2; }
git clone "$(git -C "$MAIN" remote get-url origin)" "$DEST"
# settings.py keeps the first value of a key, so drop the keys the clone sets itself; a relative SEFT_DIR gains one ../
grep -vE '^(PILOTS_FILE|SUBBASIN_UIDS|VARIANTS_DIR|SEFT_DIR)=' "$MAIN/.env" > "$DEST/.env" || true
SEFT=$(grep -E '^SEFT_DIR=' "$MAIN/.env" | tail -1 | cut -d= -f2- || true)
if [ -n "$SEFT" ]; then
  case "$SEFT" in /*) echo "SEFT_DIR=$SEFT" >> "$DEST/.env" ;; *) echo "SEFT_DIR=../$SEFT" >> "$DEST/.env" ;; esac
fi
cat >> "$DEST/.env" <<EOF

# basin clone $NAME (scripts/setup_basin_clone.sh)
PILOTS_FILE=config/local/${NAME}_tehsils.csv
SUBBASIN_UIDS=config/local/${NAME}_uids.txt
VARIANTS_DIR=$DEST/gw-var
EOF
for f in core-stack-key.txt data.gov.in.txt; do [ -e "$MAIN/$f" ] && ln -s "$MAIN/$f" "$DEST/$f"; done
for v in .venv .venv-grrr; do [ -e "$MAIN/$v" ] && ln -s "$MAIN/$v" "$DEST/$v"; done
ln -s "$MAIN/handoff" "$DEST/handoff"
mkdir -p "$DEST/config/local" "$DEST/data/raw/core_stack" "$DEST/data/interim" "$DEST/data/processed"
for d in cgwb mi6 wells des external streamflow jaldoot; do
  [ -e "$MAIN/data/raw/$d" ] && ln -s "$MAIN/data/raw/$d" "$DEST/data/raw/$d"
done
# tables that do not depend on the tehsil list (CGWB, wells, MI census, crops) live in data/processed: copy them all;
# the pipeline rewrites every pilot-specific one
cp -a "$MAIN/data/processed/." "$DEST/data/processed/"
# the basin's drainage graph, gauges, dams and baseflow (scripts 81-88)
cp -a "$MAIN"/data/interim/basin_* "$DEST/data/interim/" 2>/dev/null || true
# national well lists that the per-basin steps read (09e, 49)
for f in wells_active_all.csv wells_near_pilots_active.csv; do
    [ -e "$MAIN/data/interim/$f" ] && cp -a "$MAIN/data/interim/$f" "$DEST/data/interim/"
done
echo "basin clone ready: $DEST"
echo "add to ~/.claude/settings.json deny: \"Edit(~/core-stack/hydrological-toolkit/groundwater-modelling/$(basename "$DEST")/scripts/**)\", \"Write(~/core-stack/hydrological-toolkit/groundwater-modelling/$(basename "$DEST")/scripts/**)\""
