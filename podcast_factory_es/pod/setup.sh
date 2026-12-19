#!/bin/bash
set -e
cd /workspace
export HF_TOKEN=$(cat /root/.hf_token)
(sed -i 's/ main restricted$/ main restricted universe multiverse/' /etc/apt/sources.list; apt-get update -qq; DEBIAN_FRONTEND=noninteractive apt-get install -y -qq ffmpeg rar tmux) > /dev/null
pip install -q uv
[ -x v/bin/python ] || uv venv -q --python 3.11 v
uv pip install -q --python v/bin/python vllm==0.7.3 transformers==4.49.0 snac soundfile huggingface_hub==0.30.2 "numpy<2" "setuptools<80"
[ -x dlv/bin/python ] || uv venv -q --python 3.11 dlv
uv pip install -q --python dlv/bin/python "huggingface_hub[hf_xet]==0.34.4"
dl() { for k in $(seq 1 15); do timeout 420 dlv/bin/huggingface-cli download "$@" --quiet > /dev/null && return 0; echo "retry $1 $k"; done; return 1; }
# Voz en espanol: modelo multilingue (es/it) de Canopy Labs. Es GATED: hay que aceptar los
# terminos en huggingface.co/canopylabs/3b-es_it-ft-research_release con la misma cuenta del token.
dl canopylabs/3b-es_it-ft-research_release --include "*.safetensors" "*.json" "*.txt" "*.model" --local-dir orpheus_es
dl hubertsiuzdak/snac_24khz --local-dir snac
dl Qwen/Qwen2.5-32B-Instruct-AWQ --local-dir qwen32
rm -rf /root/.cache/uv
df -h / ; du -sh orpheus_es snac qwen32
echo SETUP_OK
