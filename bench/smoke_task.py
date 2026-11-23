"""Builds the one-line-bug smoke task used to confirm that a worker route works.

It reproduces the toy task from the design work: a calculator module with one
wrong operator and a test that exposes it. The benchmark runner uses it as the
cheapest check of a new model or serving layout before longer tasks.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

_CALC = '''"""Tiny calculator."""


def add(a, b):
    return a + b


def sub(a, b):
    return a + b


def mul(a, b):
    return a * b
'''

_TEST = '''from calc import add, mul, sub


def test_add():
    assert add(2, 3) == 5


def test_sub():
    assert sub(5, 3) == 2


def test_mul():
    assert mul(4, 3) == 12
'''


def build(workdir: Path, nonce: str) -> str:
    """Creates a fresh copy of the smoke repository and returns its task prompt.

    Args:
        workdir: Directory to create. It must not exist yet. It becomes a git
            repository with one commit.
        nonce: Short text placed at the start of the prompt so that runs do not
            share a cached prompt.

    Returns:
        The prompt to give the worker.
    """
    workdir.mkdir(parents=True)
    (workdir / "calc.py").write_text(_CALC)
    (workdir / "test_calc.py").write_text(_TEST)
    for args in (
        ["git", "init", "-q", "-b", "main"],
        ["git", "add", "-A"],
        ["git", "-c", "user.name=bench", "-c", "user.email=bench@localhost", "commit", "-q", "-m", "baseline"],
    ):
        subprocess.run(args, cwd=workdir, check=True)
    return (
        f"Task {nonce}\n\nIn the current directory, `python3 -m pytest -q` fails. "
        "Fix the bug in calc.py so that it passes. Do not edit test_calc.py. "
        "Run the tests before you finish."
    )


def acceptance(workdir: Path) -> tuple[bool, str]:
    """Runs the smoke task's acceptance check on a working copy.

    Args:
        workdir: A repository made by `build`, after a worker ran in it.

    Returns:
        Whether the tests pass with the test file unchanged, and one line
        saying why.
    """
    touched = subprocess.run(
        ["git", "diff", "--name-only", "HEAD"], cwd=workdir, capture_output=True, text=True, check=True
    ).stdout.split()
    if "test_calc.py" in touched:
        return False, "test file was edited"
    tests = subprocess.run(
        ["python3", "-m", "pytest", "-q", "-p", "no:cacheprovider"],
        cwd=workdir,
        capture_output=True,
        text=True,
        check=False,
    )
    return tests.returncode == 0, (tests.stdout.strip().splitlines() or ["no output"])[-1]
