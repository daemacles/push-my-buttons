"""Checks that the Kata tracker shows drafts and held tasks with their own labels.

A draft task, whose file the orchestrator has not finished, must keep an open
ticket labelled `draft`, and a task held back by a proposed amendment of scope
must keep one labelled `held`. In both cases Kata must not offer the ticket as
ready, and the label must go when the cause goes. Each test builds a throwaway
git repository as the project, writes task files by hand, and uses a real Kata
with a fresh home and runtime directory under the system temporary directory,
so that a person's own Kata is never touched and the daemon's socket path
stays short. No worker and no sandbox is involved. The module is skipped when
`kata` is not installed.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path

import pytest

from lw import tracker, triage

pytestmark = pytest.mark.skipif(shutil.which("kata") is None, reason="kata is not installed")

_TASK = 'goal = "Do {name}."\nallowed = ["{name}.txt"]\nacceptance = ["test -f {name}.txt"]\n'


def _git(cwd: Path, *args: str) -> str:
    return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@localhost", *args], cwd=cwd, capture_output=True, text=True, check=True).stdout.strip()


@dataclass
class Kit:
    """A throwaway project and its Kata database."""

    root: Path
    home: Path

    @property
    def lw(self) -> Path:
        return self.root / ".lw"

    def task(self, name: str, head: str = "") -> None:
        (self.lw / "tasks" / f"{name}.toml").write_text(head + _TASK.format(name=name))

    def board(self) -> tracker.KataTracker:
        return tracker.KataTracker(self.root, self.lw, self.home, "kit")

    def ticket(self, name: str) -> dict:
        return self.board()._index()[name]


@pytest.fixture
def kit(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """A git project with no tasks and a Kata home and runtime directory of its own, removed on teardown with the daemon stopped."""
    base = Path(tempfile.mkdtemp(prefix="lwt"))
    runtime = base / "run"
    runtime.mkdir(mode=0o700)
    home = base / "home"
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(runtime))
    monkeypatch.setenv("KATA_HOME", str(home))
    monkeypatch.setenv("KATA_AUTHOR", "lw-supervisor")
    root = tmp_path / "proj"
    (root / ".lw" / "tasks").mkdir(parents=True)
    _git(root, "init", "-q", "-b", "main")
    (root / "README.md").write_text("sample\n")
    (root / ".gitignore").write_text(".lw/\n")
    _git(root, "add", "-A")
    _git(root, "commit", "-q", "-m", "first")
    yield Kit(root, home)
    subprocess.run(["kata", "daemon", "stop"], env=dict(os.environ), capture_output=True, check=False, timeout=60)
    shutil.rmtree(base, ignore_errors=True)


def _ready(kit: Kit) -> set[str]:
    board = kit.board()
    board.sync()
    assert board.sync() == []
    return {e.id for e in board.ready()}


def test_a_draft_keeps_an_open_ticket_that_kata_does_not_offer(kit):
    kit.task("plain")
    kit.task("sketch", "draft = true\n")
    assert _ready(kit) == {"plain"}
    ticket = kit.ticket("sketch")
    assert ticket["status"] == "open" and ticket["labels"] == ["draft"]
    # Finishing the file frees the ticket and takes the label off.
    kit.task("sketch")
    assert _ready(kit) == {"plain", "sketch"}
    assert not kit.ticket("sketch").get("labels")


def test_a_held_task_keeps_a_labelled_ticket_until_the_amendment_is_answered(kit):
    (kit.lw / "requirements.toml").write_text('spec = "README.md"\n\n[[requirement]]\nid = "R-1"\ntext = "sample"\n')
    kit.task("plain")
    kit.task("served", 'serves = ["R-1"]\n')
    assert _ready(kit) == {"plain", "served"}
    triage.propose_amendment(kit.root, kit.lw, "Drop it", "x", ["R-1"], True)
    assert _ready(kit) == {"plain"}
    assert kit.ticket("served")["labels"] == ["held"] and kit.ticket("served")["status"] == "open"
    assert kit.board().state("served").waiting_on == "the answer to amendment A-1"
    triage.answer(kit.root, kit.lw, "A-1", "approved")
    assert _ready(kit) == {"plain", "served"}
    assert not kit.ticket("served").get("labels")
