"""Runs a benchmark task on a local worker several times and records each run.

This is the measurement driver for the early deliverables. It builds a fresh
copy of a benchmark task, starts a worker on it through `lw.worker`, applies
the task's acceptance check, and appends one JSON line per run to a results
file. The speed figures come from the engine's log through `lw.stratalog`.

Usage:
    python3 -m bench.run_task --task d1 --runs 3 --label baseline
"""

from __future__ import annotations

import argparse
import datetime
import json
import platform
import shutil
import subprocess
import uuid
from pathlib import Path

from bench import d1_task, smoke_task
from lw import stratalog, worker

REPO = Path(__file__).resolve().parent.parent

# Benchmark tasks by name. Each module offers `build` and `acceptance`.
TASKS = {"d1": d1_task, "smoke": smoke_task}

# Tools a benchmark worker may use without asking.
TOOLS = ["Bash(python3 -m pytest:*)", "Read", "Edit", "Grep", "Glob"]


def main() -> None:
    """Parses the command line, runs the requested benchmark and prints a summary."""
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--task", choices=sorted(TASKS), default="d1")
    ap.add_argument("--runs", type=int, default=3)
    ap.add_argument("--label", default="baseline", help="name of the serving layout or condition")
    ap.add_argument("--model", default=worker.LOCAL_MODEL_ID)
    ap.add_argument("--base-url", default=worker.LOCAL_BASE_URL)
    ap.add_argument("--engine-log", type=Path, default=stratalog.DEFAULT_LOG)
    ap.add_argument("--log-format", choices=["strata", "llama"], default="strata", help="which server wrote the engine log")
    ap.add_argument("--extra-chars", type=int, default=0, help="filler added to the d1 prompt")
    ap.add_argument("--max-turns", type=int, default=40)
    ap.add_argument("--stall-turns", type=int, default=8, help="turns without a change that stop a run")
    ap.add_argument("--timeout", type=float, default=1800.0, help="seconds per run")
    ap.add_argument("--sandbox", action="store_true", help="confine the worker and allow it every shell command")
    ap.add_argument("--out", type=Path, default=REPO / "results" / "runs.jsonl")
    args = ap.parse_args()

    route = worker.local_route(model=args.model, base_url=args.base_url)
    bounds = worker.Bounds(max_turns=args.max_turns, timeout_s=args.timeout, stall_turns=args.stall_turns)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")

    for i in range(1, args.runs + 1):
        run_id = f"{args.task}-{args.label}-{stamp}-{i}"
        workdir = Path("/tmp/lw-bench") / run_id
        if workdir.exists():
            shutil.rmtree(workdir)
        workdir.parent.mkdir(parents=True, exist_ok=True)
        kwargs = {"extra_chars": args.extra_chars} if args.task == "d1" else {}
        prompt = TASKS[args.task].build(workdir, nonce=uuid.uuid4().hex[:12], **kwargs)

        offset = stratalog.mark(args.engine_log)
        # A confined worker cannot write outside its copy, so it may run any shell command.
        tools = [*TOOLS, "Bash", "Write"] if args.sandbox else TOOLS
        run = worker.run_worker(
            prompt,
            workdir,
            route,
            REPO / "runs" / "transcripts" / f"{run_id}.jsonl",
            tools,
            bounds,
            writable=[workdir] if args.sandbox else None,
        )
        passed, why = TASKS[args.task].acceptance(workdir)
        if args.log_format == "llama":
            reqs = stratalog.llama_requests_since(offset, args.engine_log)
        else:
            reqs = stratalog.requests_since(offset, args.engine_log)

        record = {
            "id": run_id,
            "date": datetime.datetime.now().isoformat(timespec="seconds"),
            "task": args.task,
            "label": args.label,
            "log_format": args.log_format,
            "sandbox": args.sandbox,
            "stall_turns": args.stall_turns,
            "python": platform.python_version(),
            "claude_code": subprocess.run(
                ["claude", "--version"], capture_output=True, text=True, check=False
            ).stdout.strip(),
            "passed": passed,
            "check": why,
            **run.to_dict(),
            "requests": [
                {
                    "prompt": r.prompt_tokens,
                    "reused": r.reused_tokens,
                    "read": r.read_tokens,
                    "read_ms": r.read_ms,
                    "prefill_tps": round(r.prefill_tps, 1),
                    "gen": r.gen_tokens,
                    "gen_ms": r.gen_ms,
                    "decode_tps": round(r.decode_tps, 1),
                }
                for r in reqs
            ],
            "decode_tps": round(stratalog.decode_tps(reqs), 1),
        }
        with open(args.out, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(record) + "\n")

        first = reqs[0] if reqs else None
        print(
            f"{run_id}: passed={passed} ({why}) wall={run.wall_s}s turns={run.num_turns} "
            f"stopped_by={run.stopped_by or '-'} decode={record['decode_tps']} tok/s"
        )
        if first:
            print(
                f"  first request: prompt {first.prompt_tokens} tokens, {first.reused_tokens} reused, "
                f"{first.read_tokens} read in {first.read_ms} ms = {first.prefill_tps:.1f} tok/s"
            )


if __name__ == "__main__":
    main()
