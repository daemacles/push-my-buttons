"""Measures the local model's generation speed, alone or beside another workload.

This is the driver for the RAM-headroom measurement. It sends the same
generation request to the model server over and over and reads the server's
own speed figures from the engine log. Given a shell command, it starts that
command first and keeps probing until the command ends, so the figures show
what a heavy build does to the model. It also reports how much the machine
swapped while it ran. One JSON line per invocation goes to the results file.

Usage:
    python3 -m bench.decode_probe --label idle --count 6
    python3 -m bench.decode_probe --label build --during "cargo build --release"
"""

from __future__ import annotations

import argparse
import datetime
import json
import subprocess
import time
import urllib.request
from pathlib import Path

from lw import stratalog, worker

REPO = Path(__file__).resolve().parent.parent

# The request asks for a long, steady answer so that generation dominates.
_PROMPT = (
    "Write a detailed, plain-prose explanation of how a B-tree handles insertion, "
    "including node splits, in about 500 words. Do not use code."
)


def _vm() -> dict:
    """Reads the kernel's swap counters and free-memory figures.

    Returns:
        Pages swapped in and out since boot, and available and free memory in
        megabytes.
    """
    out = {}
    for line in Path("/proc/vmstat").read_text().splitlines():
        key, value = line.split()
        if key in ("pswpin", "pswpout"):
            out[key] = int(value)
    for line in Path("/proc/meminfo").read_text().splitlines():
        key, value = line.split(":")
        if key in ("MemAvailable", "MemFree", "SwapFree"):
            out[key + "_mb"] = int(value.split()[0]) // 1024
    return out


def _probe(base_url: str, model: str, max_tokens: int) -> None:
    """Sends one generation request and waits for the whole answer.

    Raises:
        urllib.error.URLError: The server did not answer.
    """
    body = json.dumps(
        {"model": model, "max_tokens": max_tokens, "messages": [{"role": "user", "content": _PROMPT}]}
    ).encode()
    req = urllib.request.Request(
        base_url + "/v1/messages",
        data=body,
        headers={"content-type": "application/json", "x-api-key": "local", "anthropic-version": "2023-06-01"},
    )
    with urllib.request.urlopen(req, timeout=600) as resp:
        resp.read()


def main() -> None:
    """Parses the command line, runs the probes and prints and stores the result."""
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--label", required=True, help="name of the condition, for example idle or build")
    ap.add_argument("--count", type=int, default=6, help="probes to send when no command is given")
    ap.add_argument("--during", help="shell command to run beside the probes")
    ap.add_argument("--cwd", type=Path, help="directory the command runs in")
    ap.add_argument("--max-tokens", type=int, default=700)
    ap.add_argument("--model", default=worker.LOCAL_MODEL_ID)
    ap.add_argument("--base-url", default=worker.LOCAL_BASE_URL)
    ap.add_argument("--engine-log", type=Path, default=stratalog.DEFAULT_LOG)
    ap.add_argument("--out", type=Path, default=REPO / "results" / "probes.jsonl")
    args = ap.parse_args()

    worker.check_model_loaded(args.base_url, args.model)
    before = _vm()
    offset = stratalog.mark(args.engine_log)
    start = time.monotonic()
    min_available = before["MemAvailable_mb"]
    build = None
    build_s = None
    if args.during:
        build = subprocess.Popen(args.during, shell=True, cwd=args.cwd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    sent = 0
    while True:
        _probe(args.base_url, args.model, args.max_tokens)
        sent += 1
        min_available = min(min_available, _vm()["MemAvailable_mb"])
        if build is None and sent >= args.count:
            break
        if build is not None and build.poll() is not None:
            build_s = round(time.monotonic() - start, 1)
            break

    after = _vm()
    reqs = stratalog.requests_since(offset, args.engine_log)
    record = {
        "date": datetime.datetime.now().isoformat(timespec="seconds"),
        "label": args.label,
        "command": args.during,
        "command_exit": build.returncode if build else None,
        "command_wall_s": build_s,
        "probes": sent,
        "decode_tps": round(stratalog.decode_tps(reqs), 1),
        "decode_tps_each": [round(r.decode_tps, 1) for r in reqs],
        "gen_tokens": [r.gen_tokens for r in reqs],
        "swapped_in_pages": after["pswpin"] - before["pswpin"],
        "swapped_out_pages": after["pswpout"] - before["pswpout"],
        "mem_available_mb_before": before["MemAvailable_mb"],
        "mem_available_mb_min_seen": min_available,
        "mem_available_mb_after": after["MemAvailable_mb"],
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with open(args.out, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(record) + "\n")
    print(json.dumps(record, indent=1))


if __name__ == "__main__":
    main()
