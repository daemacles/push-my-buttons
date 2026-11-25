#!/bin/sh
# Serves DeepSeek V4.1 Flash on all three cards plus system RAM (layout A) with
# the weights of one quantisation and the separate Q5_K engram table, as Jim
# asked on 2026-11-24. The table is given with --ple, so the quantisation's own
# table shard need not be on disk (the repository's engram/README.md). The
# table stays on the NVMe drive and its rows are read on demand. Sampling
# follows the layout B servers: temperature 0.1, top_p 0.95, top_k 20,
# reasoning high.
#
# Usage: llama-deepseek41-engram-q5k.sh QUANT SHARDS [extra llama-server options...]
#   QUANT   folder name of the quantisation, for example UD-IQ3_S
#   SHARDS  number of shards in that quantisation, zero-padded to five digits
QUANT=$1; SHARDS=$2; shift 2
L="$HOME/.unsloth/llama.cpp"
# The build needs the CUDA 13 runtime libraries; Strata's Python environment has them.
C=/mnt/win_f/llms/Strata/terminal/.venv/lib/python3.14/site-packages/nvidia/cu13/lib
export LD_LIBRARY_PATH="$L/build/bin:$C${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
M=/mnt/win_f/llms/models/unsloth/DeepSeek-V4.1-Flash-1017-GGUF
PORT=8090
echo "llama-server: HTTP port $PORT on 127.0.0.1; live metrics at http://127.0.0.1:$PORT/metrics"
exec "$L/llama-server" \
    --model "$M/$QUANT/DeepSeek-V4.1-Flash-1017-$QUANT-00001-of-$SHARDS.gguf" \
    --ple "$M/engram/DeepSeek-V4.1-Flash-1017-engram-Q5_K.gguf_file" \
    --alias "deepseek-v4.1-flash-$(echo "$QUANT" | tr 'A-Z' 'a-z')-engram-q5_k" \
    --host 127.0.0.1 --port "$PORT" --metrics \
    --ctx-size 131072 --parallel 1 --jinja \
    --temp 0.1 --top-p 0.95 --top-k 20 \
    --chat-template-kwargs '{"reasoning_effort":75}' \
    --load-mode mmap --lazy-mode on \
    "$@"
