#!/bin/bash
# One-shot status: which groups are done/pending, live pods, balance, disk.
set -u
cd "$(dirname "$0")/.."
[ -f .env ] && { set -a; . ./.env; set +a; }
HOST=dan
GUESTS=(mia leo leah zac)
BASE=/c/Users/Steven/Podcasts_2026
UNRAR="/c/Program Files/WinRAR/UnRAR.exe"

echo "=== groups ==="
for N in 1 2 3 4; do
  G=${GUESTS[$((N - 1))]}; dir=$BASE/out_grp${N}_${HOST}_${G}
  ids=$(python -c "import json;print(' '.join(e['id'] for e in json.load(open('topics/topics_grp${N}.json',encoding='utf-8'))))" 2>/dev/null)
  got=""; nrar=0
  if [ -d "$dir" ]; then
    for f in "$dir"/Podcasts_part*.rar; do
      [ -f "$f" ] || continue; nrar=$((nrar + 1))
      got="$got $("$UNRAR" lb "$(cygpath -w "$f")" 2>/dev/null)"
    done
  fi
  have=0; total=0
  for id in $ids; do total=$((total + 1)); echo "$got" | grep -q "${id}_" && have=$((have + 1)); done
  st="PENDING"; [ "$have" = "$total" ] && [ "$total" -gt 0 ] && st="DONE"
  echo "  group $N ($HOST/$G): $st  $have/$total eps, $nrar rar(s)  -> $dir"
done

echo "=== runpod ==="
if [ -n "${RUNPOD_API_KEY:-}" ]; then
  curl -s -m 60 -H 'content-type: application/json' -H "Authorization: Bearer $RUNPOD_API_KEY" \
    https://api.runpod.io/graphql \
    -d '{"query":"query { myself { clientBalance currentSpendPerHr pods { id name desiredStatus costPerHr } } }"}'
  echo
else
  echo "  (no RUNPOD_API_KEY)"
fi

echo "=== disk (C) ==="
df -m /c | awk 'NR==1 || /\/c$/{print}'
