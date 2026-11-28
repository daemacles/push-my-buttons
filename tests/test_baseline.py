"""Checks that a regression baseline is recorded only when it can tell old failures from new.

A baseline says which tests already fail at a commit, so that a task's work
is not blamed for them. Two things can make one worthless: a sandbox that
does not start, whose own error is then taken for the command's, and a
command that fails without naming any failing test. Both are refused here.
No worker runs in these tests.
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

from lw import sandbox, setup, supervisor

# A command that fails and names one failing test in the form the default `fail_line` matches.
_KNOWN = "echo 'FAILED t::a'; exit 1"

# A command that fails and names nothing.
_BLIND = "echo 'something broke'; exit 3"


def _git(cwd: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, check=True).stdout


def _project(tmp_path: Path, regression: list[str]) -> supervisor.Project:
    """A committed repository whose settings hold the given regression commands."""
    root = tmp_path / "proj"
    (root / ".lw" / "tasks").mkdir(parents=True)
    (root / "a.txt").write_text("a\n")
    (root / ".lw" / "project.toml").write_text(f"regression = {json.dumps(regression)}\n")
    (root / ".lw" / ".gitignore").write_text("worktrees/\nrecords/\noutcomes/\nruns/\nlocks/\n")
    (root / ".lw" / "tasks" / "t.toml").write_text('goal = "g"\nallowed = ["a.txt"]\nacceptance = ["true"]\n')
    _git(root, "init", "-q", "-b", "main")
    _git(root, "add", "-A")
    _git(root, "-c", "user.name=t", "-c", "user.email=t@localhost", "commit", "-q", "-m", "base")
    return supervisor.load_project(root)


def _head(project: supervisor.Project) -> str:
    return _git(project.root, "rev-parse", "HEAD").strip()


@pytest.fixture
def no_sandbox(monkeypatch: pytest.MonkeyPatch) -> None:
    """Runs gate commands without the sandbox, so the tests do not depend on one being startable."""
    monkeypatch.setattr(sandbox, "available", lambda: False)


def test_a_sandbox_starts_here_or_the_check_says_no():
    # The answer depends on where the suite runs; what must hold is that it is a plain yes or no.
    assert sandbox.starts() in (True, False)
    if not sandbox.available():
        assert sandbox.starts() is False


def test_a_sandbox_that_cannot_start_stops_the_gate_before_the_command(tmp_path, monkeypatch):
    project = _project(tmp_path, ["true"])
    marker = tmp_path / "ran"
    monkeypatch.setattr(sandbox, "available", lambda: True)
    monkeypatch.setattr(sandbox, "starts", lambda: False)
    with pytest.raises(supervisor.SandboxError, match="cannot start a sandbox"):
        supervisor._run_gate(project, project.root, f"touch {marker}")
    assert not marker.exists()
    with pytest.raises(supervisor.SandboxError):
        supervisor.baseline(project, _head(project))
    assert not list((project.lw / "records").glob("baseline-*.json"))
    # The working copy made for the measurement is gone again.
    assert not list((project.lw / "worktrees").glob("*"))


def test_a_failure_that_names_a_test_is_recorded(tmp_path, no_sandbox):
    project = _project(tmp_path, ["true", _KNOWN])
    record = supervisor.baseline(project, _head(project))
    assert record == {"true": {"exit": 0, "failing": []}, _KNOWN: {"exit": 1, "failing": ["FAILED t::a"]}}


def test_a_failure_that_names_no_test_is_refused_and_not_kept(tmp_path, no_sandbox):
    project = _project(tmp_path, ["true", _BLIND])
    with pytest.raises(supervisor.BaselineError, match="exits 3") as caught:
        supervisor.baseline(project, _head(project))
    assert "something broke" in str(caught.value) and "fail_line" in str(caught.value)
    assert not list((project.lw / "records").glob("baseline-*.json"))
    assert not list((project.lw / "worktrees").glob("*"))


def test_a_kept_record_of_such_a_failure_is_measured_again(tmp_path, no_sandbox):
    # The record a faulty measurement left behind on 2026-11-27 had this shape.
    project = _project(tmp_path, [_KNOWN])
    cache = project.lw / "records" / f"baseline-{_head(project)[:12]}.json"
    cache.parent.mkdir(parents=True)
    cache.write_text(json.dumps({_KNOWN: {"exit": 1, "failing": []}}))
    assert supervisor.baseline(project, _head(project)) == {_KNOWN: {"exit": 1, "failing": ["FAILED t::a"]}}
    assert json.loads(cache.read_text())[_KNOWN]["failing"] == ["FAILED t::a"]
    # A sound record is read back and not measured again: the command is gone from the settings by now.
    project.regression = []
    assert supervisor.baseline(project, _head(project))[_KNOWN]["exit"] == 1


def test_a_run_ends_before_any_attempt(tmp_path, no_sandbox, capsys):
    project = _project(tmp_path, [_BLIND])
    with pytest.raises(supervisor.BaselineError):
        supervisor.run_task(project, "t")
    assert supervisor.main(["--project", str(project.root), "run", "t"]) == 1
    assert "lw run: t: " in capsys.readouterr().err
    assert not (project.lw / "outcomes" / "t.json").exists()
    assert not (project.lw / "records" / "attempts.jsonl").exists()


def test_a_sync_says_that_the_baseline_was_not_recorded(tmp_path, no_sandbox, capsys):
    project = _project(tmp_path, [_BLIND])
    with pytest.raises(setup.SetupError, match="the baseline was not recorded") as caught:
        setup.sync(project.root, "generic")
    # The files were written first, and the message still lists them.
    assert ".lw/template.toml" in str(caught.value)
    assert (project.lw / "template.toml").exists()
    assert supervisor.main(["--project", str(project.root), "sync"]) == 1
    assert "the baseline was not recorded" in capsys.readouterr().err
