#!/bin/bash
# Recovery after a reboot or a restarted chat:
#   1. kill any orphaned podcast-* pods (stop runaway spend from a dead orchestrator)
#   2. re-run run_groups.sh, which skips groups already complete and finishes the rest.
# Safe to run anytime; if nothing is pending it just reports and exits.
set -u
cd "$(dirname "$0")/.."
[ -f .env ] && { set -a; . ./.env; set +a; }
: "${RUNPOD_API_KEY:?set RUNPOD_API_KEY}"

echo "[resume] killing any orphan podcast-* pods first..."
bash tools/kill_podcast_pods.sh
echo "[resume] continuing remaining groups..."
exec bash run_groups.sh
