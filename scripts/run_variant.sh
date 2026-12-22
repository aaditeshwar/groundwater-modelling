#!/usr/bin/env bash
# Run one model variant (joint fit 53 with leave-one-tehsil-out validation) in its own folder.
#   bash scripts/run_variant.sh <NAME> [VAR=value ...]
# e.g. bash scripts/run_variant.sh KD K_COV=drainage
# The folder $VARIANTS_DIR/<NAME> (default ../gw-var/<NAME>) links config/, scripts/, data/raw and data/interim back
# to this repository and gets its own copy of data/processed, so variants can run side by side. Switches on top of
# the current default (CLOSED5, methodology §10) are given as VAR=value. Then score with
#   python scripts/66_usecase_eval.py "$VARIANTS_DIR" <BASE> <NAME> ...
set -euo pipefail
[ -f .env ] && { set -a; . ./.env; set +a; }
NAME=$1; shift
REPO=$(pwd)
VD=${VARIANTS_DIR:-$REPO/../gw-var}
BASE=${BASE_PROCESSED:-$REPO/data/processed}
D="$VD/$NAME"
mkdir -p "$D/data/processed"
ln -sfn "$REPO/config" "$D/config"; ln -sfn "$REPO/scripts" "$D/scripts"
ln -sfn "$REPO/data/interim" "$D/data/interim"; ln -sfn "$REPO/data/raw" "$D/data/raw"
cp -r "$BASE/." "$D/data/processed/"
DEFAULTS="OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 CLOSED=1 ROOT_SCALE=2.5 HOMES=1 PUMP_YEAR=1 DEEP_TREND=1 SY_NORMS=1 SEEP_MAX=10 RECESSION=1 SEMI=1 DEEP_RULE=thick WEIGHTS=cgwb DUAL_S2=1 T_PRIORS=pdf CANAL_RO=3"
cd "$D"
env $DEFAULTS "$@" nohup python3 scripts/53_joint_wells.py . > run.log 2>&1 &
echo "started $NAME in $D (pid $!); progress: tail -f $D/run.log"
