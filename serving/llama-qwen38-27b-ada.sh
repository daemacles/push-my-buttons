#!/bin/sh
# Serves Qwen 3.8 27B at 8 bits (UD-Q8_K_XL) on the two RTX 4000 Ada cards with
# its draft head, as Jim asked on 2026-11-25. Sampling is what Unsloth's page
# recommends for thinking mode (https://unsloth.ai/docs/models/qwen3.8), with
# reasoning at its highest level. The server is the upstream llama.cpp built on
# 2026-11-25 under /mnt/win_f/llms/llama.cpp-builds.
L=/mnt/win_f/llms/llama.cpp-builds/upstream/build/bin
M=/mnt/win_f/llms/models/unsloth/Qwen3.8-27B-GGUF
export LD_LIBRARY_PATH="/usr/local/cuda/lib64${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
# Cards are numbered as nvidia-smi numbers them; 1 and 2 are the Ada cards.
export CUDA_DEVICE_ORDER=PCI_BUS_ID CUDA_VISIBLE_DEVICES=1,2
PORT=${PROBE_PORT:-8091}
echo "llama-server: HTTP port $PORT on 127.0.0.1; live metrics at http://127.0.0.1:$PORT/metrics"
exec "$L/llama-server" \
    --model "$M/Qwen3.8-27B-UD-Q8_K_XL.gguf" \
    --model-draft "$M/MTP/mtp-Qwen3.8-27B-Q4_0.gguf" \
    --spec-type draft-mtp \
    --alias qwen3.8-27b-ud-q8_k_xl \
    --host 127.0.0.1 --port "$PORT" --metrics \
    --ctx-size 131072 --parallel 1 --jinja \
    --temp 1.0 --top-p 0.95 --top-k 20 --min-p 0.0 --presence-penalty 0.0 \
    --chat-template-kwargs '{"reasoning_effort":"xhigh"}' \
    "$@"
