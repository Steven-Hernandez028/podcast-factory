#!/bin/bash
# Emergency stop: terminates every pod whose name starts with "podcast-" (only the pods this project creates).
cd "$(dirname "$0")/.."
[ -f .env ] && { set -a; . ./.env; set +a; }
: "${RUNPOD_API_KEY:?set RUNPOD_API_KEY (or put it in .env)}"
API() { curl -s -m 60 -H 'content-type: application/json' -H "Authorization: Bearer $RUNPOD_API_KEY" https://api.runpod.io/graphql -d "$1"; }
IDS=$(API '{"query":"query { myself { pods { id name } } }"}' | python -c "
import json, sys
for p in json.load(sys.stdin)['data']['myself']['pods']:
    if p['name'].startswith('podcast-'):
        print(p['id'])")
for p in $IDS; do API "{\"query\":\"mutation { podTerminate(input:{podId:\\\"$p\\\"}) }\"}" >/dev/null; echo "terminated $p"; done
[ -z "$IDS" ] && echo "no podcast pods running"
bash tools/status.sh
