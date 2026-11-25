#!/bin/sh
# Restarts a llama.cpp server script with extra options and measures its
# prompt-reading and writing speed on one fixed request.
#
# Usage: bin/llama_probe.sh SERVER_SCRIPT MODEL_ID LABEL [extra server options...]
# The server script must listen on port 8090 and pass "$@" to llama-server.
# One JSON line per probe is appended to results/llama-probes.jsonl.
script=$1; model=$2; label=$3; shift 3
cd "$(dirname "$0")/.." || exit 1
for pid in $(pgrep -x llama-server); do kill -TERM "$pid"; done
while pgrep -x llama-server >/dev/null; do sleep 1; done
start=$(date +%s)
setsid nohup "$script" "$@" > "runs/servers/8090-probe-$label.out" 2>&1 < /dev/null &
while ! curl -s -m 3 localhost:8090/health | grep -q '"ok"'; do
    pgrep -x llama-server >/dev/null || { echo "$label: server died"; echo "{\"label\": \"$label\", \"died\": true, \"options\": \"$*\"}" >> results/llama-probes.jsonl; exit 1; }
    sleep 5
done
load_s=$(( $(date +%s) - start ))
python3 - "$model" "$label" "$load_s" "$*" <<'PY'
import json, sys, time, urllib.request
model, label, load_s, options = sys.argv[1:5]
text = open("lw/supervisor.py", encoding="utf-8").read()[:6000]
out = {"date": time.strftime("%Y-%m-%dT%H:%M:%S"), "label": label, "model": model, "options": options, "load_s": int(load_s)}
for name, prompt in (("first", "Summarise in three sentences what this file does.\n\n" + text),
                     ("second", "Summarise in three sentences what this file does.\n\n" + text + "\n\nNow list its imports.")):
    body = {"model": model, "max_tokens": 120, "messages": [{"role": "user", "content": prompt}]}
    req = urllib.request.Request("http://localhost:8090/v1/chat/completions", json.dumps(body).encode(), {"Content-Type": "application/json"})
    t = json.load(urllib.request.urlopen(req, timeout=3000))["timings"]
    out[name] = {k: round(t[k], 2) for k in ("cache_n", "prompt_n", "prompt_per_second", "predicted_n", "predicted_per_second")}
print(json.dumps(out))
open("results/llama-probes.jsonl", "a", encoding="utf-8").write(json.dumps(out) + "\n")
PY
