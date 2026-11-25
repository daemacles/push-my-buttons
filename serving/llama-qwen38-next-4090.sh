#!/bin/sh
# Serves Qwen 3.8 Flash-Next UD-Q5_K_XL on the RTX 4090 plus system RAM with
# the Q4_K_M draft head, as Jim asked on 2026-11-25. The quantisation's own
# engram shard is the Q8_0 table, so no separate table is given. Sampling is
# what Unsloth's page recommends for thinking mode
# (https://unsloth.ai/docs/models/qwen3.8-next), with reasoning at its highest
# level. The server is the llama.cpp build that Unsloth's tool installed: the
# upstream build of 2026-11-25 cannot load the shared draft head, as the
# repository's MTP/README.md says of stock builds (measured the same day,
# results/llama-probes.jsonl).
# The weights and the engram table are read into RAM: that read prompts about
# twice as fast as memory-mapping them, and the card-side expert cache wrote
# three to eight times slower (same probes).
L="$HOME/.unsloth/llama.cpp/build/bin"
M=/mnt/win_f/llms/models/unsloth/Qwen3.8-Flash-Next-GGUF
export LD_LIBRARY_PATH="$L:/usr/local/cuda/lib64${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
# Cards are numbered as nvidia-smi numbers them; 0 is the RTX 4090.
export CUDA_DEVICE_ORDER=PCI_BUS_ID CUDA_VISIBLE_DEVICES=0
PORT=${PROBE_PORT:-8092}
echo "llama-server: HTTP port $PORT on 127.0.0.1; live metrics at http://127.0.0.1:$PORT/metrics"
exec "$L/llama-server" \
    --model "$M/UD-Q5_K_XL/Qwen3.8-Flash-Next-UD-Q5_K_XL-00001-of-00006.gguf" \
    --model-draft "$M/MTP/mtp-Qwen3.8-Flash-Next-shared-Q4_K_M.gguf" \
    --spec-type draft-mtp \
    --alias qwen3.8-flash-next-ud-q5_k_xl \
    --host 127.0.0.1 --port "$PORT" --metrics \
    --ctx-size 131072 --parallel 1 --jinja \
    --temp 1.0 --top-p 0.95 --top-k 20 --min-p 0.0 --presence-penalty 0.0 \
    --chat-template-kwargs '{"reasoning_effort":"xhigh"}' \
    --load-mode none --lazy-mode off \
    "$@"
