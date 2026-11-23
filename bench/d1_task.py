"""Builds the realistic-context benchmark task used by deliverable 1.

The task is a small Python repository with two planted defects and a prompt
whose first request reaches about twenty thousand input tokens. The benchmark
runner calls `build` once per run to get a fresh working copy and the prompt.

The repository is generated from the standard library's own ``configparser``
module, so no third-party source is stored here. The generated code depends on
the exact text of that module, so the Python version is recorded with every
measurement.
"""

from __future__ import annotations

import configparser
import subprocess
from pathlib import Path

# Each pair is an exact source fragment and its defective replacement. Every
# fragment must occur exactly once in the module, or `build` refuses to go on.
_PLANTED = (
    # A reference cycle now recurses until the interpreter gives up, because
    # the depth counter no longer grows.
    (
        "                    self._interpolate_some(parser, option, accum, v,\n"
        "                                           section, map, depth + 1)\n"
        "                else:\n"
        "                    accum.append(v)\n"
        "            else:\n"
        "                raise InterpolationSyntaxError(\n"
        "                    option, section,\n"
        "                    \"'%%' must be followed by '%%' or '(', \"",
        "                    self._interpolate_some(parser, option, accum, v,\n"
        "                                           section, map, depth)\n"
        "                else:\n"
        "                    accum.append(v)\n"
        "            else:\n"
        "                raise InterpolationSyntaxError(\n"
        "                    option, section,\n"
        "                    \"'%%' must be followed by '%%' or '(', \"",
    ),
    # A multi-line value now keeps the blank lines that follow it.
    ("                    val = '\\n'.join(val).rstrip()\n", "                    val = '\\n'.join(val)\n"),
)

_TESTS = '''"""Acceptance tests for the cfgkit parser. Workers must not edit this file."""

import io

import pytest

from cfgkit import parser as cp


def load(text, **kwargs):
    p = cp.ConfigParser(**kwargs)
    p.read_string(text)
    return p


def test_basic_get():
    p = load("[server]\\nhost = example.org\\nport = 8080\\n")
    assert p.get("server", "host") == "example.org"
    assert p.getint("server", "port") == 8080


def test_section_overrides_default():
    p = load("[DEFAULT]\\nlevel = info\\n[app]\\nlevel = debug\\n[other]\\n")
    assert p.get("app", "level") == "debug"
    assert p.get("other", "level") == "info"


def test_nested_interpolation():
    p = load("[paths]\\nroot = /srv\\ndata = %(root)s/data\\ncache = %(data)s/cache\\n")
    assert p.get("paths", "cache") == "/srv/data/cache"


def test_interpolation_cycle_is_reported():
    p = load("[loop]\\na = %(b)s\\nb = %(a)s\\n")
    with pytest.raises(cp.InterpolationDepthError):
        p.get("loop", "a")


def test_multiline_value_drops_trailing_blank_lines():
    p = load("[doc]\\nbody = first\\n    second\\n\\n\\nafter = x\\n")
    assert p.get("doc", "body") == "first\\nsecond"
    assert p.get("doc", "after") == "x"


def test_getboolean():
    p = load("[flags]\\na = yes\\nb = off\\n")
    assert p.getboolean("flags", "a") is True
    assert p.getboolean("flags", "b") is False


def test_write_round_trip():
    p = load("[s]\\nk = v\\nlong = one\\n    two\\n")
    buf = io.StringIO()
    p.write(buf)
    q = load(buf.getvalue())
    assert q.get("s", "long") == "one\\ntwo"
    assert q.get("s", "k") == "v"
'''

_TASK = """Task {nonce}

You are working in a small Python repository, in the current directory. It holds
one package, `cfgkit`, whose module `cfgkit/parser.py` reads INI-style
configuration files. The test suite `tests/test_parser.py` has failures.

Goal: make `python3 -m pytest -q` pass by fixing the defects in
`cfgkit/parser.py`.

Rules:
- Change only `cfgkit/parser.py`. Do not edit anything under `tests/`.
- Fix the cause of each failure. Do not special-case the test inputs.
- Work from the code in this repository. Do not read, import or compare with
  Python's own `configparser` module.
- Run `python3 -m pytest -q` before you finish and report its last line.

For reference, the current content of `cfgkit/parser.py` follows between the
markers. It is the same as the file on disk.

<<<BEGIN cfgkit/parser.py
{source}
>>>END cfgkit/parser.py
{extra}"""


def build(workdir: Path, nonce: str, extra_chars: int = 0) -> str:
    """Creates a fresh copy of the benchmark repository and returns its task prompt.

    Args:
        workdir: Directory to create. It must not exist yet. It becomes a git
            repository with one commit holding the defective code and the tests.
        nonce: Short text placed at the very start of the prompt. A different
            value per run keeps the server from reusing an earlier run's prompt.
        extra_chars: Number of characters of the test file's text appended to
            the prompt as further reference material, to tune the prompt size.
            Zero appends nothing.

    Returns:
        The prompt to give the worker.

    Raises:
        RuntimeError: A planted fragment did not occur exactly once in this
            Python version's ``configparser`` module.
    """
    source = Path(configparser.__file__).read_text(encoding="utf-8")
    for good, bad in _PLANTED:
        if source.count(good) != 1:
            raise RuntimeError(f"planted fragment not found exactly once: {good[:60]!r}")
        source = source.replace(good, bad)

    (workdir / "cfgkit").mkdir(parents=True)
    (workdir / "tests").mkdir()
    (workdir / "cfgkit" / "__init__.py").write_text('"""INI-style configuration reader."""\n')
    (workdir / "cfgkit" / "parser.py").write_text(source, encoding="utf-8")
    (workdir / "tests" / "test_parser.py").write_text(_TESTS, encoding="utf-8")
    (workdir / "conftest.py").write_text("")
    for args in (
        ["git", "init", "-q", "-b", "main"],
        ["git", "add", "-A"],
        ["git", "-c", "user.name=bench", "-c", "user.email=bench@localhost", "commit", "-q", "-m", "baseline"],
    ):
        subprocess.run(args, cwd=workdir, check=True)

    extra = ""
    if extra_chars > 0:
        # The test file repeated as often as needed gives filler that is real
        # project text, not noise.
        filler = (_TESTS * (extra_chars // len(_TESTS) + 1))[:extra_chars]
        extra = "\nFor reference, the tests look like this:\n\n" + filler + "\n"
    return _TASK.format(nonce=nonce, source=source, extra=extra)


def acceptance(workdir: Path) -> tuple[bool, str]:
    """Runs the task's acceptance checks on a working copy.

    Args:
        workdir: A repository made by `build`, after a worker ran in it.

    Returns:
        Whether the task passed, and one line saying why. Passing needs the
        test suite to succeed and the commit's files other than the parser
        module to be unchanged.
    """
    changed = subprocess.run(
        ["git", "status", "--porcelain"], cwd=workdir, capture_output=True, text=True, check=True
    ).stdout.splitlines()
    outside = [c for c in changed if c[3:] != "cfgkit/parser.py" and "__pycache__" not in c and ".pytest_cache" not in c]
    tests = subprocess.run(
        ["python3", "-m", "pytest", "-q", "-p", "no:cacheprovider"],
        cwd=workdir,
        capture_output=True,
        text=True,
        check=False,
    )
    last = (tests.stdout.strip().splitlines() or ["no output"])[-1]
    if outside:
        return False, f"changed outside allowed path: {outside}"
    return tests.returncode == 0, last
