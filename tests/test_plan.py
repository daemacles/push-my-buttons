"""Checks `lw plan check` on the requirements file of a throwaway project.

Each test builds a small, sound project in a temporary git repository, spoils
exactly one thing and expects exactly one finding that names the file and the
id concerned. The sound project itself must pass. No worker, sandbox or Kata
is involved.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from lw import plan, supervisor

SPEC = "# Spec\n\nRules: the supervisor never\n\tedits   the spec.\n"
OTHER = "Rule: every task has\na purpose.\n"

REQUIREMENTS = """\
spec = "SPEC.md"

[[requirement]]
id = "R-1"
text = "the supervisor never edits the spec"

[[requirement]]
id = "R-2"
text = "every task has a purpose"
source = "docs/OTHER.md"
"""


def _git(root: Path, *args: str) -> None:
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@localhost", *args], cwd=root, capture_output=True, text=True, check=True)


@pytest.fixture
def root(tmp_path: Path) -> Path:
    root = tmp_path / "proj"
    (root / "docs").mkdir(parents=True)
    (root / ".lw").mkdir()
    (root / "SPEC.md").write_text(SPEC)
    (root / "docs" / "OTHER.md").write_text(OTHER)
    (root / ".lw" / "requirements.toml").write_text(REQUIREMENTS)
    _git(root, "init", "-q", "-b", "main")
    _git(root, "add", "-A")
    _git(root, "commit", "-q", "-m", "base")
    return root


def append(root: Path, text: str) -> None:
    path = root / ".lw" / "requirements.toml"
    path.write_text(path.read_text() + text)
    _git(root, "add", "-A")


def _req(id_: str, text: str = "the supervisor never edits the spec", extra: str = "") -> str:
    return f'\n[[requirement]]\nid = "{id_}"\ntext = "{text}"\n{extra}'


def one_finding(root: Path, *words: str) -> None:
    found = plan.check(root, root / ".lw")[0]
    assert len(found) == 1, found
    for word in words:
        assert word in found[0], found


def test_sound_project_passes_and_whitespace_does_not_matter(root: Path):
    # The spec splits the first sentence over two lines and a tab; the requirement quotes it on one line.
    assert plan.check(root, root / ".lw") == ([], [])
    assert [(r.id, r.source) for r in plan.load_requirements(root, root / ".lw")] == [("R-1", "SPEC.md"), ("R-2", "docs/OTHER.md")]


def test_missing_and_malformed_file(root: Path):
    (root / ".lw" / "requirements.toml").write_text("spec = [")
    one_finding(root, "requirements.toml", "TOML")
    with pytest.raises(ValueError, match="requirements.toml"):
        plan.load_requirements(root, root / ".lw")
    (root / ".lw" / "requirements.toml").unlink()
    one_finding(root, "requirements.toml", "missing")
    with pytest.raises(FileNotFoundError):
        plan.load_requirements(root, root / ".lw")


def test_lacking_entries(root: Path):
    append(root, '\n[[requirement]]\nid = "R-3"\n')
    one_finding(root, "requirements.toml", "requirement 3", "text")


def test_id_faults(root: Path):
    append(root, _req(""))
    one_finding(root, "empty id")


def test_id_used_twice(root: Path):
    append(root, _req("R-2"))
    one_finding(root, "'R-2'", "more than once")


def test_id_pattern(root: Path):
    append(root, _req("1 bad"))
    one_finding(root, "'1 bad'", "does not match")


def test_source_file_missing(root: Path):
    append(root, _req("R-3", extra='source = "docs/NOPE.md"\n'))
    one_finding(root, "'R-3'", "docs/NOPE.md", "missing")


def test_text_not_in_source(root: Path):
    append(root, _req("R-3", text="words that nobody wrote"))
    one_finding(root, "'R-3'", "SPEC.md")


@pytest.mark.parametrize("name", ["SPEC.md", "docs/OTHER.md", ".lw/requirements.toml"])
def test_untracked_file(root: Path, name: str):
    _git(root, "rm", "--cached", "-q", name)
    one_finding(root, name, "not tracked")


def test_main_reports_findings_and_success(root: Path, capsys):
    assert supervisor.main(["--project", str(root), "plan", "check"]) == 0
    assert capsys.readouterr().out.strip() == "plan ok: 2 requirements"
    append(root, _req("R-3", text="words that nobody wrote"))
    assert supervisor.main(["--project", str(root), "plan", "check"]) == 1
    assert "'R-3'" in capsys.readouterr().out
