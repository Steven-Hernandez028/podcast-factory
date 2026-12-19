#!/bin/bash
# Runs on each pod. Needs /workspace/{setup.sh,gen_scripts.py,tts.py,topics.json,part.txt} and /root/.hf_token
cd /workspace
K=$(cat part.txt)
cnt() { ls $1 2>/dev/null | wc -l; }
bash setup.sh > setup.log 2>&1 || bash setup.sh >> setup.log 2>&1 || { echo CHAIN_FAIL setup; exit 1; }
echo SETUP_DONE
N=$(v/bin/python -c "import json; print(len(json.load(open('topics.json'))))")
for k in 1 2; do
  v/bin/python gen_scripts.py $N >> gen.log 2>&1
  [ $(cnt "scripts/*.json") = $N ] && break
done
[ $(cnt "scripts/*.json") = $N ] || { echo CHAIN_FAIL scripts; exit 1; }
echo "SCRIPTS_DONE $N"
rm -rf qwen32
for k in 1 2 3; do
  v/bin/python tts.py >> tts.log 2>&1
  [ $(cnt "podcasts/*.mp3") = $N ] && break
done
[ $(cnt "podcasts/*.mp3") = $N ] || { echo CHAIN_FAIL tts; exit 1; }
echo TTS_DONE
P=Podcasts_part$K
mkdir -p $P/audio $P/scripts
mv podcasts/*.mp3 $P/audio/; cp scripts/*.txt $P/scripts/
for f in $P/audio/*.mp3; do echo "$(ffprobe -v error -show_entries format=duration -of csv=p=0 "$f"),$(basename "$f")"; done > $P/durations.csv
rar a -m0 -r -idq $P.rar $P && rar t -idq $P.rar && sha256sum $P.rar > rar.sha && echo CHAIN_OK
