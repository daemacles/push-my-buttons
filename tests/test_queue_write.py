"""Checks that `lw queue --write` keeps a project's queue in a marked part of a file.

Each test builds a throwaway git repository as the project, with task files
only, and runs the command through `supervisor.main`. The invariants under
test: the region holds the queue as Markdown, a second write changes nothing,
a file without the markers is left untouched, and the regions of two projects
in one file do not disturb each other. No worker, sandbox or Kata is involved.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from lw import regions, supervisor, tracker


def _git(cwd: Path, *args: str) -> None:
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@localhost", *args], cwd=cwd, capture_output=True, text=True, check=True)


def make_project(parent: Path, name: str, tasks: dict[str, str]) -> Path:
    """Builds a committed project directory called `name` with the given task files."""
    root = parent / name
    (root / ".lw" / "tasks").mkdir(parents=True)
    (root / ".lw" / ".gitignore").write_text("worktrees/\nrecords/\noutcomes/\nruns/\ninbox/\nlocks/\n")
    for task, extra in tasks.items():
        (root / ".lw" / "tasks" / f"{task}.toml").write_text(f'goal = "Do {task}."\nallowed = ["{task}.txt"]\nacceptance = ["true"]\n{extra}')
    _git(root, "init", "-q", "-b", "main")
    _git(root, "add", "-A")
    _git(root, "commit", "-q", "-m", "base")
    return root


@pytest.fixture
def alpha(tmp_path: Path) -> Path:
    return make_project(tmp_path, "alpha", {"first": 'milestone = "M1"\n', "second": 'needs = ["first"]\n', "plain": ""})


def _doc(tmp_path: Path, *names: str) -> Path:
    doc = tmp_path / "STATUS.md"
    doc.write_text("intro\n" + "".join(f"<!-- lw:queue {n} begin -->\n<!-- lw:queue {n} end -->\n" for n in names) + "outro")
    return doc


def test_queue_markdown_lists_each_state_with_its_tasks():
    entries = [
        tracker.TaskState("a", tracker.READY, milestone="M1"),
        tracker.TaskState("b", tracker.BLOCKED, waiting_on="a", milestone="M2"),
        tracker.TaskState("c", tracker.BLOCKED, waiting_on="a"),
        tracker.TaskState("d", tracker.MERGED),
        tracker.TaskState("m", tracker.READY, purpose="measurement"),
    ]
    text = tracker.queue_markdown(entries)
    assert text.splitlines() == [
        "**Ready (1)**",
        "",
        "- a [M1]",
        "",
        "**Blocked (2)**",
        "",
        "- b [M2]: waits on a",
        "- c: waits on a",
        "",
        "Merged: 1 of 4 tasks.",
        "",
        "Not listed: 1 measurement and review tasks.",
    ]
    assert "- m" in tracker.queue_markdown(entries, every_purpose=True)


def test_queue_report_still_prints_the_plain_text():
    text = tracker.queue_report([tracker.TaskState("a", tracker.READY, milestone="M1")])
    assert text == "Ready (1):\n  a [M1]\nMerged: 0 of 1 tasks."


def test_write_changes_then_leaves_the_file_unchanged(alpha: Path, tmp_path: Path, monkeypatch, capsys):
    doc = _doc(tmp_path, "alpha")
    monkeypatch.chdir(tmp_path)
    assert supervisor.main(["--project", str(alpha), "queue", "--write", "STATUS.md"]) == 0
    assert "changed" in capsys.readouterr().out
    body = regions.read_region(doc.read_text(), "queue alpha")
    assert "**Ready (2)**" in body
    assert "- first [M1]" in body
    assert "**Blocked (1)**" in body
    assert "- second: waits on first" in body
    assert doc.read_text().startswith("intro\n")
    assert doc.read_text().endswith("outro")
    before = doc.read_bytes()
    assert supervisor.main(["--project", str(alpha), "queue", "--write", "STATUS.md"]) == 0
    assert "unchanged" in capsys.readouterr().out
    assert doc.read_bytes() == before


def test_missing_markers_exit_one_and_leave_the_file_alone(alpha: Path, tmp_path: Path, monkeypatch, capsys):
    doc = tmp_path / "STATUS.md"
    doc.write_text("no markers here\n")
    monkeypatch.chdir(tmp_path)
    assert supervisor.main(["--project", str(alpha), "queue", "--write", "STATUS.md"]) == 1
    err = capsys.readouterr().err
    assert err.startswith("lw queue: ")
    assert "<!-- lw:queue alpha begin -->" in err
    assert doc.read_text() == "no markers here\n"


def test_markers_of_another_project_do_not_count(alpha: Path, tmp_path: Path, monkeypatch):
    doc = _doc(tmp_path, "beta")
    before = doc.read_bytes()
    monkeypatch.chdir(tmp_path)
    assert supervisor.main(["--project", str(alpha), "queue", "--write", "STATUS.md"]) == 1
    assert doc.read_bytes() == before


def test_two_projects_share_one_file_without_disturbing_each_other(alpha: Path, tmp_path: Path, monkeypatch):
    beta = make_project(tmp_path, "beta", {"only": ""})
    doc = _doc(tmp_path, "alpha", "beta")
    monkeypatch.chdir(tmp_path)
    assert supervisor.main(["--project", str(alpha), "queue", "--write", "STATUS.md"]) == 0
    alpha_body = regions.read_region(doc.read_text(), "queue alpha")
    assert supervisor.main(["--project", str(beta), "queue", "--write", "STATUS.md"]) == 0
    text = doc.read_text()
    assert regions.read_region(text, "queue alpha") == alpha_body
    assert "- only" in regions.read_region(text, "queue beta")
    assert "- only" not in alpha_body


def test_a_missing_file_is_reported(alpha: Path, tmp_path: Path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    assert supervisor.main(["--project", str(alpha), "queue", "--write", "nothing.md"]) == 1
    assert capsys.readouterr().err.startswith("lw queue: ")
    assert not (tmp_path / "nothing.md").exists()
