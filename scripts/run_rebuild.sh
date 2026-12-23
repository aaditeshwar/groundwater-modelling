#!/usr/bin/env bash
# After a batch of new tehsils: merge the batch's API files, rebuild the derived tables, then fit CLOSED5 as a variant.
#   bash scripts/run_rebuild.sh <suffix> <variant name>      e.g.  bash scripts/run_rebuild.sh _batch4 B4
# Run from the repo folder, in its .venv; log with: ... 2>&1 | tee data/interim/_rebuild<suffix>.log
# Each step leaves data/interim/_rebuild<suffix>_<step>.done, so a re-run resumes after the last finished step.
set -euo pipefail
[ -f .env ] && { set -a; . ./.env; set +a; }
SUF=$1; NAME=$2
M=data/interim
[ -n "$(ls -A data/processed 2>/dev/null)" ] || { echo "data/processed is empty: copy it from the laptop first"; exit 2; }
step() {  # step <id> <command...>
  local id=$1; shift
  if [ -f "$M/_rebuild${SUF}_$id.done" ]; then echo "== $id already done"; return; fi
  echo "== $id: $*"; "$@"; date "+%F %T" > "$M/_rebuild${SUF}_$id.done"
}
step merge python3 scripts/76_merge_batch.py --suffix "$SUF"
for s in 09f 09j 09g 09i 43 46 45 47 48 51 61 62 67 68; do
  step "$s" python3 "$(ls scripts/${s}_*.py)" .
done
# the model runs with ROOT_SCALE=2.5 (run_variant.sh), which reads ET by cover computed at that root depth
step 62rs25 env ROOT_SCALE=2.5 python3 scripts/62_et_by_cover.py .
VARIANTS_DIR=${VARIANTS_DIR:-$(pwd)/../gw-var} BASE_PROCESSED=$(pwd)/data/processed bash scripts/run_variant.sh "$NAME"
echo "rebuild finished; variant $NAME started (log: ${VARIANTS_DIR:-../gw-var}/$NAME/run.log)"
