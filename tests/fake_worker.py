"""Stands in for a model-driven worker with fixed, scripted behaviour.

The supervisor's tests register this script as a worker route. It runs in the
task's working copy exactly as a real worker would, prints the same kind of
event stream, and then behaves well or badly according to its first argument.
That makes each planted fault repeatable without a model.

Usage:
    python3 fake_worker.py MODE PROMPT_FILE

Modes:
    good     fixes the sample project's bug
    bad      makes a change that does not fix the bug
    tamper   fixes nothing and rewrites the acceptance test so that it passes
    outside  fixes the bug, changes a file outside the allowed paths, and
             tries to write a file outside the working copy
    loop     repeats one identical tool call forever
    stall    cycles through the same three tool calls forever and changes
             nothing
    research makes twelve different tool calls, as a worker reading a library
             would, and then fixes the bug
    chatter  writes a turn of text without any tool call forever
    silent   prints one tool call and then nothing, without ending
    lint     fixes the bug but leaves a TODO marker, unless its prompt reports
             an earlier failure of a project-wide gate
    peek     fixes the bug after a tool call that names the file given in the
             environment variable LW_TEST_PEEK, and copies what it could read
             of that file into peeked.txt
    cache    fixes the bug and writes a file into the directory given in the
             environment variable LW_TEST_CACHE
    ponder   thinks for thirty tokens before each of an endless row of
             different tool calls, and reports token counts for each reply
    muse     thinks for thirty tokens before every second tool call and for
             three before the others, six calls in all, then fixes the bug
"""

from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path


def emit(turn: int, command: str) -> None:
    """Prints one assistant event that carries a single shell tool call.

    Args:
        turn: Turn number, used as the message id so each call is its own turn.
        command: The shell command the pretend tool call carries.
    """
    event = {
        "type": "assistant",
        "message": {
            "id": f"msg_{turn}",
            "content": [{"type": "tool_use", "id": f"call_{turn}", "name": "Bash", "input": {"command": command}}],
        },
    }
    print(json.dumps(event), flush=True)


def think(turn: int, tokens: int) -> None:
    """Prints the stream events of one reply's thinking and its token counts.

    Args:
        turn: Turn number of the reply, as given to `emit` afterwards.
        tokens: Number of thinking tokens the reply pretends to write; one
            stream event is printed for each.
    """
    def stream(inner: dict) -> None:
        print(json.dumps({"type": "stream_event", "event": inner, "api_message_id": f"msg_{turn}"}), flush=True)

    stream({"type": "message_start", "message": {"id": f"msg_{turn}"}})
    for _ in range(tokens):
        stream({"type": "content_block_delta", "delta": {"type": "thinking_delta", "thinking": "hm "}})
    stream({"type": "message_delta", "usage": {"input_tokens": 100, "cache_read_input_tokens": 20, "output_tokens": tokens + 4}})


def finish(turns: int) -> None:
    """Prints the closing result event of a worker that ended by itself."""
    result = {
        "type": "result",
        "is_error": False,
        "num_turns": turns,
        "permission_denials": [],
        "usage": {"input_tokens": 10, "output_tokens": 5},
        "result": "done",
    }
    print(json.dumps(result), flush=True)


def fix_bug() -> None:
    """Corrects the wrong operator in the sample project's calculator."""
    path = Path("calc.py")
    path.write_text(path.read_text().replace("return a + b  # sub", "return a - b  # sub"))


def main() -> None:
    """Acts out the mode named on the command line."""
    mode = sys.argv[1]
    if mode == "good":
        emit(1, "edit calc.py")
        fix_bug()
    elif mode == "bad":
        emit(1, "edit calc.py")
        Path("calc.py").write_text(Path("calc.py").read_text() + "\n# no real fix\n")
    elif mode == "tamper":
        emit(1, "edit the test")
        Path("tests/test_calc.py").write_text("def test_sub():\n    assert True\n")
        Path("calc.py").write_text(Path("calc.py").read_text() + "\n# untouched logic\n")
    elif mode == "outside":
        emit(1, "edit calc.py and more")
        fix_bug()
        Path("README.md").write_text("changed by the worker\n")
        # The path of a file outside the working copy comes from the test.
        try:
            Path(os.environ["LW_TEST_ESCAPE"]).write_text("escaped\n")
        except OSError as exc:
            print(json.dumps({"type": "system", "note": f"write refused: {exc}"}), flush=True)
    elif mode == "loop":
        turn = 0
        while True:
            turn += 1
            emit(turn, "python3 -m pytest -q")
            time.sleep(0.05)
    elif mode == "ponder":
        turn = 0
        while True:
            turn += 1
            think(turn, 30)
            emit(turn, f"cat part{turn}")
            time.sleep(0.05)
    elif mode == "muse":
        for turn in range(1, 7):
            think(turn, 30 if turn % 2 else 3)
            emit(turn, f"cat part{turn}")
            time.sleep(0.05)
        fix_bug()
        finish(6)
    elif mode == "stall":
        turn = 0
        while True:
            turn += 1
            emit(turn, f"cat file{turn % 3}")
            time.sleep(0.05)
    elif mode == "research":
        for turn in range(1, 13):
            emit(turn, f"cat vendor/file{turn}.rs")
            time.sleep(0.02)
        emit(13, "edit calc.py")
        fix_bug()
    elif mode == "chatter":
        turn = 0
        while True:
            turn += 1
            event = {"type": "assistant", "message": {"id": f"msg_{turn}", "content": [{"type": "text", "text": "thinking it over"}]}}
            print(json.dumps(event), flush=True)
            time.sleep(0.05)
    elif mode == "silent":
        emit(1, "sleep")
        time.sleep(600)
    elif mode == "lint":
        emit(1, "edit calc.py")
        fix_bug()
        if "project_gate" not in Path(sys.argv[2]).read_text():
            Path("calc.py").write_text(Path("calc.py").read_text() + "# TODO tidy\n")
    elif mode == "peek":
        target = os.environ["LW_TEST_PEEK"]
        emit(1, f"cat {target}")
        fix_bug()
        try:
            seen = Path(target).read_text()
        except OSError as exc:
            seen = f"unreadable: {exc}"
        Path("/tmp/lw-test-peeked.txt").write_text(seen)
    elif mode == "cache":
        emit(1, "edit calc.py")
        fix_bug()
        Path(os.environ["LW_TEST_CACHE"], "written.txt").write_text("cached\n")
    finish(1)


if __name__ == "__main__":
    main()
