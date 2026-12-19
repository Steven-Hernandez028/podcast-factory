#!/bin/bash
# 200 episodes = 4 groups of 50. HOST=dan fixed; GUEST differs per group.
# Sequential (shared pod/tts.py GUEST is edited between groups).
# RESUMABLE: a group whose RARs already cover its 50 ids is skipped.
set -u
cd "$(dirname "$0")"
HOST=dan
GUESTS=(mia leo leah zac)
BASE=/c/Users/Steven/Podcasts_2026
LOG=$BASE/run_groups.log
UNRAR="/c/Program Files/WinRAR/UnRAR.exe"

outdir() { echo "$BASE/out_grp$1_${HOST}_${GUESTS[$(($1 - 1))]}"; }

group_done() {  # $1 = group number; 0 if all 50 ids present in verified RARs
  local N=$1 dir ids got id f
  dir=$(outdir "$N")
  [ -d "$dir" ] || return 1
  ids=$(python -c "import json;print(' '.join(e['id'] for e in json.load(open('topics/topics_grp${N}.json',encoding='utf-8'))))" 2>/dev/null) || return 1
  got=""
  for f in "$dir"/Podcasts_part*.rar; do
    [ -f "$f" ] || continue
    "$UNRAR" t -idq "$(cygpath -w "$f")" >/dev/null 2>&1 || return 1
    got="$got $("$UNRAR" lb "$(cygpath -w "$f")" 2>/dev/null)"
  done
  [ -n "$got" ] || return 1
  for id in $ids; do echo "$got" | grep -q "${id}_" || return 1; done
  return 0
}

echo "=== start $(date) ===" | tee -a "$LOG"
for N in 1 2 3 4; do
  G=${GUESTS[$((N - 1))]}; OUTDIR=$(outdir "$N")
  if group_done "$N"; then
    echo "--- group $N ($HOST/$G): already complete, skipping ($(date)) ---" | tee -a "$LOG"
    continue
  fi
  mkdir -p "$OUTDIR"
  sed -i "s/^V = {.*/V = {\"HOST\": \"$HOST\", \"GUEST\": \"$G\"}/" pod/tts.py
  echo "--- group $N: $HOST/$G -> $OUTDIR ($(date)) ---" | tee -a "$LOG"
  TOPICS=topics/topics_grp${N}.json OUT="$OUTDIR" DEADLINE_H=8 bash launch_multi.sh 2 2>&1 | tee -a "$LOG"
  echo "--- group $N done ($(date)) ---" | tee -a "$LOG"
done
echo "=== all groups finished $(date) ===" | tee -a "$LOG"
ls -la "$BASE"/out_grp*/*.rar 2>&1 | tee -a "$LOG"
