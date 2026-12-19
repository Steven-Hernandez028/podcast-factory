#!/bin/bash
# Shows RunPod balance, current spend and every pod on the account.
cd "$(dirname "$0")/.."
[ -f .env ] && { set -a; . ./.env; set +a; }
: "${RUNPOD_API_KEY:?set RUNPOD_API_KEY (or put it in .env)}"
curl -s -m 60 -H 'content-type: application/json' -H "Authorization: Bearer $RUNPOD_API_KEY" https://api.runpod.io/graphql \
  -d '{"query":"query { myself { clientBalance currentSpendPerHr pods { id name desiredStatus costPerHr } } }"}'
echo
