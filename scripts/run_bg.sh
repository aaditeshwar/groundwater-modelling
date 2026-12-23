#!/bin/sh
# Start a long job in the background on the NFS machine, for the Claude Code agent reached through the bridge.
#
#   sh scripts/run_bg.sh NAME 'STEP [&& STEP ...]'
#
# Each STEP must be `.venv/bin/python scripts/<name>.py [args]` (or .venv-grrr/bin/python); arguments may hold only
# letters, digits and _ . / , = : - ; no quotes, pipes, redirections, $, ; or a lone &. Anything else is refused,
# so this launcher can start the repo's own scripts and nothing else. Output goes to data/interim/_NAME.log (ending
# with "EXIT <status>"), and a line "NAME | PID | log | start time" is added to handoff/jobs.txt.
set -eu
cd "$(dirname "$0")/.."
[ $# -eq 2 ] || { echo "usage: sh scripts/run_bg.sh NAME 'STEP [&& STEP ...]'"; exit 2; }
name=$1
cmd=$2
case "$name" in "" | *[!A-Za-z0-9_-]*) echo "refused: NAME may hold only letters, digits, _ and -"; exit 2 ;; esac
if printf '%s' "$cmd" | grep -q "[;|\`\$<>(){}\\\\'\"]"; then
    echo "refused: the command holds a shell metacharacter"; exit 2
fi
printf '%s\n' "$cmd" | sed 's/&&/\n/g' | while IFS= read -r step; do
    step=$(printf '%s' "$step" | sed 's/^ *//; s/ *$//')
    printf '%s' "$step" | grep -Eq '^\.venv(-grrr)?/bin/python scripts/[A-Za-z0-9_]+\.py( +[A-Za-z0-9_./,=:-]+)*$' \
        || { echo "refused step: $step"; exit 2; }
done || exit 2
log="data/interim/_$name.log"
[ -e "$log" ] && { echo "refused: $log exists already (pick another NAME)"; exit 2; }
mkdir -p data/interim handoff
nohup sh -c "$cmd; echo EXIT \$?" > "$log" 2>&1 &
pid=$!
start=$(date '+%Y-%m-%d %H:%M:%S %Z')
echo "$name | $pid | $log | $start" >> handoff/jobs.txt
echo "started $name: PID $pid, log $log, $start"
