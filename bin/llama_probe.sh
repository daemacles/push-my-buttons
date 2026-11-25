#!/bin/sh
# Restarts a llama.cpp server script with extra options and measures its
# prompt-reading and writing speed on one fixed request.
#
# Usage: bin/llama_probe.sh SERVER_SCRIPT MODEL_ID LABEL [extra server options...]
# The server script must pass "$@" to llama-server and listen on the port in
# the environment variable PROBE_PORT, 8090 when that is unset. Only the
# server on that port is stopped, so another model can keep serving beside it.
# One JSON line per probe is appended to results/llama-probes.jsonl.
script=$1; model=$2; label=$3; shift 3
cd "$(dirname "$0")/.." || exit 1
port=${PROBE_PORT:-8090}
# Prints the process id of the server listening on the port, if any.
listener() { ss -ltnpH "sport = :$port" 2>/dev/null | sed -n 's/.*pid=\([0-9]*\).*/\1/p' | head -n 1; }
old=$(listener)
[ -n "$old" ] && kill -TERM "$old"
while [ -n "$(listener)" ]; do sleep 1; done
start=$(date +%s)
setsid nohup "$script" "$@" > "runs/servers/$port-probe-$label.out" 2>&1 < /dev/null &
sleep 3
while ! curl -s -m 3 "localhost:$port/health" | grep -q '"ok"'; do
    [ -n "$(listener)" ] || pgrep -f "port $port " >/dev/null || { echo "$label: server died"; echo "{\"label\": \"$label\", \"died\": true, \"options\": \"$*\"}" >> results/llama-probes.jsonl; exit 1; }
    sleep 5
done
load_s=$(( $(date +%s) - start ))
python3 - "$model" "$label" "$load_s" "$*" "$port" <<'PY'
import json, sys, time, urllib.request
model, label, load_s, options, port = sys.argv[1:6]
text = open("lw/supervisor.py", encoding="utf-8").read()[:6000]
out = {"date": time.strftime("%Y-%m-%dT%H:%M:%S"), "label": label, "model": model, "options": options, "load_s": int(load_s)}
for name, prompt in (("first", "Summarise in three sentences what this file does.\n\n" + text),
                     ("second", "Summarise in three sentences what this file does.\n\n" + text + "\n\nNow list its imports.")):
    body = {"model": model, "max_tokens": 120, "messages": [{"role": "user", "content": prompt}]}
    req = urllib.request.Request(f"http://localhost:{port}/v1/chat/completions", json.dumps(body).encode(), {"Content-Type": "application/json"})
    t = json.load(urllib.request.urlopen(req, timeout=3000))["timings"]
    out[name] = {k: round(t[k], 2) for k in ("cache_n", "prompt_n", "prompt_per_second", "predicted_n", "predicted_per_second")}
print(json.dumps(out))
open("results/llama-probes.jsonl", "a", encoding="utf-8").write(json.dumps(out) + "\n")
PY
