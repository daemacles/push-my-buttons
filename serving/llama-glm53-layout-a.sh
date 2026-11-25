#!/bin/sh
# Serves GLM 5.3 Flash at 6 bits on all three cards plus system RAM (layout A)
# with the llama.cpp build that Unsloth's tool installed. Sampling follows the
# layout B servers: temperature 0.1, top_p 0.95, top_k 20, reasoning high.
# The weights are read into RAM, not memory-mapped, and the model's own draft
# head proposes two tokens at a time: the fastest of the settings measured on
# 2026-11-24 (results/llama-probes.jsonl).
L="$HOME/.unsloth/llama.cpp"
# The build needs the CUDA 13 runtime libraries; Strata's Python environment has them.
C=/mnt/win_f/llms/Strata/terminal/.venv/lib/python3.14/site-packages/nvidia/cu13/lib
export LD_LIBRARY_PATH="$L/build/bin:$C${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
PORT=8090
echo "llama-server: HTTP port $PORT on 127.0.0.1; live metrics at http://127.0.0.1:$PORT/metrics"
exec "$L/llama-server" \
    --model /mnt/coldstorage/llms/models/unsloth/GLM-5.3-Flash-GGUF/UD-Q6_K_XL/GLM-5.3-Flash-UD-Q6_K_XL-00001-of-00007.gguf \
    --alias glm-5.3-flash-ud-q6_k_xl \
    --host 127.0.0.1 --port "$PORT" --metrics \
    --ctx-size 131072 --parallel 1 --jinja \
    --temp 0.1 --top-p 0.95 --top-k 20 \
    --reasoning-effort high \
    --load-mode none \
    --spec-type draft-mtp --spec-draft-n-max 2 \
    --fit on "$@"
