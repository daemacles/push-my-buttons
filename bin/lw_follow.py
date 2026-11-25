#!/usr/bin/env python3
"""Shows a worker's thinking, tool calls and tool results as it works.

The supervisor writes each worker's transcript as one JSON object per line
under a project's `.lw/runs/TASK/`. This program follows one task: it prints
the task's newest transcript in a readable form, text as the model writes
it, and moves to a newer one when another attempt of that task starts. It
only reads.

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
POLL_S = 0.2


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


class Printer:
    """Prints a transcript, text piece by piece where the transcript holds the pieces.

    A transcript written with partial messages holds each piece of thinking,
    answer and tool input as it arrived, and then the complete message again.
    The pieces are printed as they come and the complete message is skipped.
    A transcript without partial messages is printed message by message.
    One printer serves one transcript, read from its start.
    """

    def __init__(self, max_chars: int) -> None:
        """Starts a printer.

        Args:
            max_chars: Longest tool input or tool result printed; longer ones
                are cut and marked.
        """
        self.max_chars = max_chars
        #: Whether the transcript has shown partial messages so far.
        self.partial = False
        #: Characters of the tool input now arriving that were printed, or
        #: None when the block now arriving is not a tool input.
        self.tool_chars: int | None = None

    def _cut(self, text: str) -> str:
        """Shortens a tool input or result to the printer's limit."""
        if len(text) <= self.max_chars:
            return text
        return f"{text[: self.max_chars]} ... [{len(text) - self.max_chars} more characters]"

    def feed(self, line: str) -> None:
        """Prints what one transcript line adds.

        Args:
            line: One complete line of a transcript. A line that is not JSON
                or holds nothing printable is skipped.
        """
        try:
            record = json.loads(line)
        except ValueError:
            return
        if not isinstance(record, dict):
            return
        if record.get("type") == "stream_event":
            self.partial = True
            self._piece(record.get("event") or {})
            return
        message = record.get("message")
        content = message.get("content") if isinstance(message, dict) else None
        if not isinstance(content, list):
            return
        for block in content:
            if not isinstance(block, dict):
                continue
            kind = block.get("type")
            if kind == "tool_result":
                body = block.get("content")
                if isinstance(body, list):
                    body = "\n".join(str(part.get("text", "")) for part in body if isinstance(part, dict))
                self._write(f"--- tool result ---\n{self._cut(str(body))}\n\n")
            elif self.partial:
                # Already printed piece by piece.
                continue
            elif kind == "thinking":
                self._write(f"--- thinking ---\n{block.get('thinking', '')}\n\n")
            elif kind == "text":
                self._write(f"--- answer ---\n{block.get('text', '')}\n\n")
            elif kind == "tool_use":
                self._write(f"--- tool call: {block.get('name')} ---\n{self._cut(json.dumps(block.get('input'), indent=1))}\n\n")

    def _piece(self, event: dict) -> None:
        """Prints one piece of a message that is still being generated.

        Args:
            event: The streaming event of the model interface: the start of a
                block, a piece of its content, or its end.
        """
        kind = event.get("type")
        if kind == "content_block_start":
            block = event.get("content_block") or {}
            self.tool_chars = None
            if block.get("type") == "thinking":
                self._write("--- thinking ---\n")
            elif block.get("type") == "text":
                self._write("--- answer ---\n")
            elif block.get("type") == "tool_use":
                self._write(f"--- tool call: {block.get('name')} ---\n")
                self.tool_chars = 0
        elif kind == "content_block_delta":
            delta = event.get("delta") or {}
            if delta.get("type") == "thinking_delta":
                self._write(delta.get("thinking", ""))
            elif delta.get("type") == "text_delta":
                self._write(delta.get("text", ""))
            elif delta.get("type") == "input_json_delta" and self.tool_chars is not None:
                room = self.max_chars - self.tool_chars
                text = delta.get("partial_json", "")
                if room > 0:
                    self._write(text[:room] + (" ... [cut]" if len(text) > room else ""))
                self.tool_chars += len(text)
        elif kind == "content_block_stop":
            self._write("\n\n")

    @staticmethod
    def _write(text: str) -> None:
        """Writes text to the terminal at once, without adding a line end."""
        sys.stdout.write(text)
        sys.stdout.flush()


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
    printer = Printer(args.max_chars)
    while True:
        latest = newest(runs, task)
        if latest is not None and latest != current:
            current, offset = latest, 0
            printer = Printer(args.max_chars)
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
                    printer.feed(line)
        time.sleep(POLL_S)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
