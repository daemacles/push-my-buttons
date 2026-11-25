#!/usr/bin/env python3
"""Shows a worker's thinking, tool calls and tool results as it works.

The supervisor writes each worker's transcript as one JSON object per line
under a project's `.lw/runs/TASK/`. This program follows the newest such file,
moves to a newer one when another attempt starts, and prints each block in a
readable form. It only reads.

Usage:
    python3 bin/lw_follow.py PROJECT_DIR [MAX_CHARS]
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

#: Characters printed of one tool input or tool result when the command line
#: gives no other number. Thinking and answers are printed in full.
DEFAULT_MAX_CHARS = 600

#: Seconds between two looks at the transcript for new lines.
POLL_S = 1.0


def newest(runs: Path) -> Path | None:
    """Finds the transcript that was written to most recently.

    Args:
        runs: A project's `.lw/runs` directory.

    Returns:
        The path of the newest transcript, or None when there is none yet.
    """
    files = [p for p in runs.glob("*/*.jsonl") if p.is_file()]
    return max(files, key=lambda p: p.stat().st_mtime) if files else None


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
    """Follows the newest transcript of a project until the program is interrupted.

    Args:
        argv: Command-line arguments after the program name: the project
            directory and, optionally, the longest tool input or result to
            print in characters.

    Returns:
        Process exit code: 2 when the arguments are wrong. It does not return
        otherwise.
    """
    if not argv or len(argv) > 2:
        print(__doc__, file=sys.stderr)
        return 2
    runs = Path(argv[0]) / ".lw" / "runs"
    max_chars = int(argv[1]) if len(argv) == 2 else DEFAULT_MAX_CHARS
    current: Path | None = None
    offset = 0
    while True:
        latest = newest(runs)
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
                    for text in render(line, max_chars):
                        print(text + "\n", flush=True)
        time.sleep(POLL_S)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
