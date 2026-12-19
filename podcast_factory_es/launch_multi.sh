#!/bin/bash
# Multi-GPU podcast run on RunPod. Run from Git Bash:
#   bash launch_multi.sh [N_GPUS=4]        (keys from .env or environment)
# Optional env: LIMIT=k (only k episodes per part, for a cheap test), DEADLINE_H=4, OUT=<download dir>,
#               TOPICS=<topics json> (default topics/topics_200.json)
set -u
cd "$(dirname "$0")"
[ -f .env ] && { set -a; . ./.env; set +a; }
TOPICS=${TOPICS:-topics/topics_200.json}
: "${RUNPOD_API_KEY:?set RUNPOD_API_KEY}"; : "${HF_TOKEN:?set HF_TOKEN}"
NG=${1:-4}; LIMIT=${LIMIT:-0}; DEADLINE_H=${DEADLINE_H:-4}
OUT=${OUT:-/c/Users/Steven/Podcasts_2026}
SSHKEY=~/.ssh/runpod_ed25519
RUN=runs/$(date +%Y%m%d_%H%M%S); mkdir -p $RUN "$OUT"; touch $RUN/pods.txt
GPUS=("NVIDIA A40" "NVIDIA RTX A6000" "NVIDIA L40S" "NVIDIA RTX 6000 Ada Generation")

log() { echo "[$(date +%H:%M:%S)] $*" | tee -a $RUN/launch.log >&2; }
API() { curl -s -m 60 -H 'content-type: application/json' -H "Authorization: Bearer $RUNPOD_API_KEY" https://api.runpod.io/graphql -d "$1"; }
term() { API "{\"query\":\"mutation { podTerminate(input:{podId:\\\"$1\\\"}) }\"}" >/dev/null; log "terminated $1"; }

# ---- preflight ----
[ -f $SSHKEY ] && [ -f $SSHKEY.pub ] || { log "missing $SSHKEY(.pub)"; exit 1; }
PUB=$(cat $SSHKEY.pub)
B=$(API '{"query":"query { myself { clientBalance } }"}' | grep -o '"clientBalance":[0-9.]*' | cut -d: -f2)
[ -n "$B" ] || { log "RunPod API key rejected"; exit 1; }
TOTAL=$(python -c "import json;print(len(json.load(open('$TOPICS',encoding='utf-8'))))")
EPS=$TOTAL; [ $LIMIT -gt 0 ] && EPS=$((LIMIT * NG))
NEED_MB=$((EPS * 15 + 200)); FREE_MB=$(df -m "$OUT" | awk 'NR==2{print $4}')
log "balance \$$B, episodes $EPS, disk free ${FREE_MB}MB need ${NEED_MB}MB"
[ $FREE_MB -ge $NEED_MB ] || { log "NOT ENOUGH DISK in $OUT: free ${FREE_MB}MB, need ${NEED_MB}MB"; exit 1; }

deploy() {  # $1 = pod name; prints pod id
  local g c J R id
  for g in "${GPUS[@]}"; do for c in SECURE COMMUNITY; do
    J=$(printf '{"query":"mutation($i: PodFindAndDeployOnDemandInput) { podFindAndDeployOnDemand(input:$i) { id costPerHr } }","variables":{"i":{"cloudType":"%s","gpuCount":1,"gpuTypeId":"%s","name":"%s","imageName":"runpod/pytorch:2.4.0-py3.11-cuda12.4.1-devel-ubuntu22.04","containerDiskInGb":80,"volumeInGb":0,"minVcpuCount":4,"minMemoryInGb":32,"supportPublicIp":true,"startSsh":true,"ports":"22/tcp","env":[{"key":"PUBLIC_KEY","value":"%s"}]}}}' "$c" "$g" "$1" "$PUB")
    R=$(API "$J"); id=$(echo "$R" | grep -o '"id":"[^"]*"' | head -1 | cut -d'"' -f4)
    if [ -n "$id" ]; then
      echo $id >> $RUN/pods.txt
      log "deployed $1 -> $id ($g, $c, $(echo "$R" | grep -o '"costPerHr":[0-9.]*'))"; echo $id; return 0
    fi
  done; done
  return 1
}

# ---- 1. get GPUs (wait up to 5 min for the full set) ----
PODS=(); end=$((SECONDS + 300))
while [ ${#PODS[@]} -lt $NG ] && [ $SECONDS -lt $end ]; do
  n=$(( ${#PODS[@]} + 1 ))
  id=$(deploy "podcast-$n") && { PODS+=($id); continue; }
  log "no GPU free, have ${#PODS[@]}/$NG, retrying"; sleep 30
done
NP=${#PODS[@]}
[ $NP -ge 1 ] || { log "NO_GPU_AVAILABLE"; exit 1; }
log "running with $NP pods"

# ---- 2. split topics (interleaved so each part mixes the 3 pillars) ----
python - "$NP" "$LIMIT" "$RUN" "$TOPICS" <<'EOF' || { log "split failed"; for p in "${PODS[@]}"; do term $p; done; exit 1; }
import json, sys
n, lim, run = int(sys.argv[1]), int(sys.argv[2]), sys.argv[3]
t = json.load(open(sys.argv[4], encoding="utf-8"))
ids = []
for k in range(n):
    p = t[k::n][:lim] if lim else t[k::n]
    ids += [e["id"] for e in p]
    json.dump(p, open(f"{run}/topics_part{k+1}.json", "w", encoding="utf-8"), indent=1)
assert len(ids) == len(set(ids))
print("parts", n, "episodes", len(ids))
EOF

# ---- 3+4. one worker per pod: start, watch, download, verify, terminate ----
addr() {  # $1 pod id -> "ip port"
  local i R A
  for i in $(seq 1 60); do
    R=$(API "{\"query\":\"query { pod(input:{podId:\\\"$1\\\"}) { runtime { ports { ip publicPort privatePort isIpPublic } } } }\"}")
    A=$(echo "$R" | grep -o '"ip":"[^"]*","publicPort":[0-9]*,"privatePort":22,"isIpPublic":true' | sed 's/"ip":"\([^"]*\)","publicPort":\([0-9]*\).*/\1 \2/')
    [ -n "$A" ] && { echo $A; return 0; }; sleep 10
  done; return 1
}

attempt() {  # $1 part, $2 pod id; returns 0 when the part's RAR is downloaded and verified
  local K=$1 P=$2 IP PORT S C bad=0 WANT GOT k A F op L LAST=""
  A=$(addr $P); [ -n "$A" ] || { log "part$K: no ssh port"; return 1; }
  set -- $A; IP=$1; PORT=$2
  S=$RUN/s_$K.sh
  printf '#!/bin/bash\nexec ssh -i %s -o StrictHostKeyChecking=accept-new -o UserKnownHostsFile=%s/kh_%s -o LogLevel=ERROR -o ConnectTimeout=10 -o ServerAliveInterval=20 -p %s root@%s "$@"\n' $SSHKEY $RUN $P $PORT $IP > $S
  for k in $(seq 1 30); do bash $S true 2>/dev/null && break; sleep 10; done
  bash $S true 2>/dev/null || { log "part$K: ssh never came up"; return 1; }
  scp -q -i $SSHKEY -o UserKnownHostsFile=$RUN/kh_$P -o LogLevel=ERROR -P $PORT pod/setup.sh pod/run.sh pod/gen_scripts.py pod/tts.py root@$IP:/workspace/ &&
  scp -q -i $SSHKEY -o UserKnownHostsFile=$RUN/kh_$P -o LogLevel=ERROR -P $PORT $RUN/topics_part$K.json root@$IP:/workspace/topics.json &&
  printf '%s' "$HF_TOKEN" | bash $S "cat > /root/.hf_token; chmod 600 /root/.hf_token; cd /workspace; echo $K > part.txt; sed -i 's/\r$//' *.sh; setsid nohup bash run.sh > chain.log 2>&1 < /dev/null & sleep 2; pgrep -f '[r]un.sh' >/dev/null" ||
    { log "part$K: upload/start failed"; return 1; }
  log "part$K: started on $P ($IP:$PORT)"
  while true; do
    sleep 60
    C=$(bash $S 'tail -n 3 /workspace/chain.log; echo ALIVE; pgrep -f "[r]un.sh" >/dev/null || echo NORUN' 2>/dev/null)
    case "$C" in
      *CHAIN_OK*) break ;;
      *CHAIN_FAIL*|*NORUN*) log "part$K: failed: $(echo $C | tr '\n' ' ')"; bash $S 'tail -n 20 /workspace/chain.log /workspace/setup.log /workspace/gen.log /workspace/tts.log' > $RUN/fail_part$K.log 2>&1; return 1 ;;
      *ALIVE*) bad=0; L=$(echo "$C" | grep -v ALIVE | tail -1); [ "$L" != "$LAST" ] && { log "part$K: $L"; LAST=$L; } ;;
      *) bad=$((bad + 1)); [ $bad -gt 20 ] && { log "part$K: unreachable 20 min"; return 1; } ;;
    esac
  done
  WANT=$(bash $S 'cut -d" " -f1 /workspace/rar.sha')
  F=$OUT/Podcasts_part$K.rar
  for k in 1 2 3 4 5 6; do
    if [ -f $F ]; then op=reget; else op=get; fi
    printf '%s /workspace/Podcasts_part%s.rar %s\n' $op $K $F > $RUN/b_$K.txt
    sftp -i $SSHKEY -o UserKnownHostsFile=$RUN/kh_$P -o LogLevel=ERROR -o ServerAliveInterval=20 -P $PORT -b $RUN/b_$K.txt root@$IP >/dev/null 2>&1
    GOT=$(sha256sum $F 2>/dev/null | cut -d' ' -f1)
    [ -n "$WANT" ] && [ "$GOT" = "$WANT" ] && break
    [ $k -ge 3 ] && rm -f $F
  done
  [ -n "$WANT" ] && [ "$GOT" = "$WANT" ] || { log "part$K: download sha mismatch"; return 1; }
  "/c/Program Files/WinRAR/UnRAR.exe" t -idq "$(cygpath -w $F)" >/dev/null || { log "part$K: RAR test failed"; return 1; }
  bash $S 'cat /workspace/stats.jsonl' > $RUN/stats_part$K.jsonl 2>/dev/null
  log "part$K: OK $(du -h $F | cut -f1) sha verified"
  return 0
}

worker() {  # $1 part, $2 first pod id; one replacement pod on failure
  local K=$1 P=$2 try
  for try in 1 2; do
    if attempt $K $P; then term $P; touch $RUN/done_$K; return 0; fi
    term $P
    [ $try = 2 ] && break
    log "part$K: deploying replacement"
    P=$(deploy "podcast-$K-retry") || { log "part$K: no replacement GPU"; break; }
  done
  touch $RUN/failed_$K; return 1
}

# ---- 5. global guard: deadline / low balance -> terminate everything ----
guard() {
  local endt=$((SECONDS + DEADLINE_H * 3600)) b
  while true; do
    sleep 300
    b=$(API '{"query":"query { myself { clientBalance } }"}' | grep -o '"clientBalance":[0-9.]*' | cut -d: -f2)
    if [ $SECONDS -gt $endt ] || awk "BEGIN{exit !(${b:-9} < 0.8)}"; then
      log "GUARD: deadline or low balance (\$$b): terminating all pods"
      for p in $(cat $RUN/pods.txt); do term $p; done
      kill $WPIDS 2>/dev/null; exit 0
    fi
  done
}

WPIDS=""
for k in $(seq 1 $NP); do worker $k ${PODS[$((k - 1))]} & WPIDS="$WPIDS $!"; done
guard & GP=$!
wait $WPIDS
kill $GP 2>/dev/null

# ---- 6. summary + make sure nothing is left running ----
for p in $(cat $RUN/pods.txt); do term $p; done
python - "$RUN" <<'EOF'
import json, glob, sys
s = [json.loads(l) for f in glob.glob(sys.argv[1] + "/stats_part*.jsonl") for l in open(f) if l.strip()]
if s:
    m = [x["min"] for x in s]
    print(f"episodes {len(s)} | min {min(m)} max {max(m)} avg {sum(m)/len(m):.1f} | audio {sum(m)/60:.1f} h | "
          f"missing {sum(x['missing'] for x in s)} suspect {sum(len(x['suspect']) for x in s)}")
EOF
log "done: $(ls $RUN/done_* 2>/dev/null | wc -l)/$NP parts ok, failed: $(ls $RUN/failed_* 2>/dev/null | wc -l)"
log "account: $(API '{"query":"query { myself { clientBalance currentSpendPerHr pods { id } } }"}')"
ls -la "$OUT"/Podcasts_part*.rar 2>/dev/null
