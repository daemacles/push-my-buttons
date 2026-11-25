#!/bin/sh
# Serves DeepSeek V4.1 Flash at 8 bits on all three cards plus system RAM
# (layout A) with the llama.cpp build that Unsloth's tool installed. Sampling
# follows the layout B servers: temperature 0.1, top_p 0.95, top_k 20,
# reasoning high. Loading follows Unsloth's guide for this model
# (https://unsloth.ai/docs/models/deepseek-v4.1-flash#usage-guide): the weights
# are memory-mapped and the engram table stays on the NVMe drive, where its
# rows are read on demand.
# The guide's --override-tensor for the engram table is left out: with it this
# build's automatic fit does not run and the load fails for lack of card memory
# (measured 2026-11-24, SPEC-local-worker.md section 2).
L="$HOME/.unsloth/llama.cpp"
# The build needs the CUDA 13 runtime libraries; Strata's Python environment has them.
C=/mnt/win_f/llms/Strata/terminal/.venv/lib/python3.14/site-packages/nvidia/cu13/lib
export LD_LIBRARY_PATH="$L/build/bin:$C${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
PORT=8090
echo "llama-server: HTTP port $PORT on 127.0.0.1; live metrics at http://127.0.0.1:$PORT/metrics"
exec "$L/llama-server" \
    --model /mnt/win_f/llms/models/unsloth/DeepSeek-V4.1-Flash-1017-GGUF/UD-Q8_K_XL/DeepSeek-V4.1-Flash-1017-UD-Q8_K_XL-00001-of-00009.gguf \
    --alias deepseek-v4.1-flash-ud-q8_k_xl \
    --host 127.0.0.1 --port "$PORT" --metrics \
    --ctx-size 131072 --parallel 1 --jinja \
    --temp 0.1 --top-p 0.95 --top-k 20 \
    --chat-template-kwargs '{"reasoning_effort":75}' \
    --load-mode mmap --lazy-mode on \
    --fit on "$@"
