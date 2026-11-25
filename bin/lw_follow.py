#!/usr/bin/env python3
"""Shows a worker's thinking, tool calls and tool results as it works.

The supervisor writes each worker's transcript as one JSON object per line
under a project's `.lw/runs/TASK/`. This program follows one task: it prints
each block of the task's newest transcript in a readable form and moves to a
newer one when another attempt of that task starts. It only reads.

Which task is followed: the one named with `--task`; otherwise the task that
has a supervisor run under way; and when several have one, the program lists
them and asks. With no run under way it follows whichever transcript in the
project was written to most recently.

Usage:
    python3 bin/lw_follow.py PROJECT_DIR [MAX_CHARS] [--task TASK]
"""

from __future__ import annotations

import argparse
import fcntl
import json
import sys
import time
from pathlib import Path

#: Characters printed of one tool input or tool result when the command line
#: gives no other number. Thinking and answers are printed in full.
DEFAULT_MAX_CHARS = 600

#: Seconds between two looks at the transcript for new lines.
POLL_S = 1.0


def newest(runs: Path, task: str | None = None) -> Path | None:
    """Finds the transcript that was written to most recently.

    Args:
        runs: A project's `.lw/runs` directory.
        task: Look only at this task's transcripts. None looks at all tasks.

    Returns:
        The path of the newest transcript, or None when there is none yet.
    """
    files = [p for p in runs.glob(f"{task or '*'}/*.jsonl") if p.is_file()]
    return max(files, key=lambda p: p.stat().st_mtime) if files else None


def active_tasks(lw: Path) -> list[str]:
    """Lists the tasks that a supervisor run is working on at this moment.

    The supervisor holds a lock file per task for as long as its run lasts
    (`_locked` in `lw/supervisor.py`). A task counts as active when its lock
    cannot be taken.

    Args:
        lw: A project's `.lw` directory.

    Returns:
        The names of the active tasks in alphabetical order.
    """
    busy = []
    for path in sorted((lw / "locks").glob("task-*.lock")):
        try:
            with open(path, encoding="ascii") as fh:
                # Taken and released at once when free: closing the file drops it.
                fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            busy.append(path.name.removeprefix("task-").removesuffix(".lock"))
        except OSError:
            continue
    return busy


def choose_task(lw: Path) -> str | None:
    """Decides which task to follow when the command line names none.

    Asks on the terminal when several tasks are active.

    Args:
        lw: A project's `.lw` directory.

    Returns:
        The only active task, the one the user picked among several, or None
        when no task is active.
    """
    tasks = active_tasks(lw)
    if len(tasks) < 2:
        return tasks[0] if tasks else None
    print("Several workers are running. Which one do you want to follow?")
    for number, task in enumerate(tasks, start=1):
        transcript = newest(lw / "runs", task)
        print(f"  {number}. {task}" + (f"  ({transcript.name})" if transcript else ""))
    while True:
        answer = input(f"Number 1 to {len(tasks)}: ").strip()
        if answer.isdigit() and 1 <= int(answer) <= len(tasks):
            return tasks[int(answer) - 1]


def render(line: str, max_chars: int) -> list[str]:
    """Turns one transcript line into the text to print for it.

    Args:
        line: One line of a transcript.
        max_chars: Longest tool input or tool result printed; longer ones are
            cut and marked.

    Returns:
        One string per block of thinking, answer text, tool call or tool
        result on the line. Empty for lines that hold none of these or that
        are not complete JSON.
    """
    try:
        record = json.loads(line)
    except ValueError:
        return []
    message = record.get("message")
    content = message.get("content") if isinstance(message, dict) else None
    if not isinstance(content, list):
        return []

    def cut(text: str) -> str:
        return text if len(text) <= max_chars else f"{text[:max_chars]} ... [{len(text) - max_chars} more characters]"

    out = []
    for block in content:
        if not isinstance(block, dict):
            continue
        kind = block.get("type")
        if kind == "thinking":
            out.append(f"--- thinking ---\n{block.get('thinking', '')}")
        elif kind == "text":
            out.append(f"--- answer ---\n{block.get('text', '')}")
        elif kind == "tool_use":
            out.append(f"--- tool call: {block.get('name')} ---\n{cut(json.dumps(block.get('input'), indent=1))}")
        elif kind == "tool_result":
            body = block.get("content")
            if isinstance(body, list):
                body = "\n".join(str(part.get("text", "")) for part in body if isinstance(part, dict))
            out.append(f"--- tool result ---\n{cut(str(body))}")
    return out


def main(argv: list[str]) -> int:
    """Follows one task's newest transcript until the program is interrupted.

    Args:
        argv: Command-line arguments after the program name: the project
            directory, optionally the longest tool input or result to print
            in characters, and optionally `--task` with a task's name.

    Returns:
        Process exit code: 2 when the arguments are wrong. It does not return
        otherwise.
    """
    parser = argparse.ArgumentParser(prog="lw_follow.py", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("project", type=Path, help="the project directory")
    parser.add_argument("max_chars", type=int, nargs="?", default=DEFAULT_MAX_CHARS, help="longest tool input or result printed")
    parser.add_argument("--task", help="follow this task only")
    args = parser.parse_args(argv)
    lw = args.project / ".lw"
    runs = lw / "runs"
    task = args.task or choose_task(lw)
    print(f"following {task or 'the newest transcript of any task'}", flush=True)
    current: Path | None = None
    offset = 0
    while True:
        latest = newest(runs, task)
        if latest is not None and latest != current:
            current, offset = latest, 0
            print(f"\n===== {current} =====", flush=True)
        if current is not None:
            with current.open(encoding="utf-8", errors="replace") as fh:
                fh.seek(offset)
                while True:
                    line = fh.readline()
                    # A line without its newline is still being written.
                    if not line.endswith("\n"):
                        break
                    offset = fh.tell()
                    for text in render(line, args.max_chars):
                        print(text + "\n", flush=True)
        time.sleep(POLL_S)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
