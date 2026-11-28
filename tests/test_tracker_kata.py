"""Checks that the Kata tracker keeps its tickets in step with the task files.

The invariant under test is that, after a sync, the tasks Kata offers as ready
are exactly the tasks the file tracker derives as ready, at every stage of a
chain of three tasks. Each test builds a throwaway git repository as the
project, writes task files and outcome files by hand, and talks to a real Kata
whose home and runtime directories are fresh and short, so that it never
touches a person's own Kata and its daemon socket path stays short enough.
No worker and no sandbox is involved. The whole module is skipped when `kata`
is not installed.
"""

from __future__ import annotations

import fcntl
import json
import os
import shutil
import signal
import subprocess
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path

import pytest

from lw import supervisor, tracker

pytestmark = pytest.mark.skipif(shutil.which("kata") is None, reason="kata is not installed")

_TASK = 'goal = "Do {name}."\nallowed = ["{name}.txt"]\nacceptance = ["test -f {name}.txt"]\n'


def _git(cwd: Path, *args: str) -> str:
    return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@localhost", *args], cwd=cwd, capture_output=True, text=True, check=True).stdout.strip()


@dataclass
class Kit:
    """A throwaway project, its Kata database and helpers to change both."""

    root: Path
    home: Path
    env: dict

    @property
    def lw(self) -> Path:
        return self.root / ".lw"

    def tracker(self) -> tracker.KataTracker:
        return tracker.KataTracker(self.root, self.lw, self.home, "kit")

    def files(self) -> tracker.FileTracker:
        return tracker.FileTracker(self.root, self.lw)

    def task(self, name: str, needs: tuple[str, ...] = ()) -> None:
        text = (f"needs = {json.dumps(list(needs))}\n" if needs else "") + _TASK.format(name=name)
        (self.lw / "tasks" / f"{name}.toml").write_text(text)

    def outcome(self, name: str, **fields) -> None:
        (self.lw / "outcomes" / f"{name}.json").write_text(json.dumps({"task": name, **fields}))

    def work(self, name: str) -> str:
        """Makes a commit that is a child of HEAD and not yet part of its history, and returns its id."""
        return _git(self.root, "commit-tree", "HEAD^{tree}", "-p", "HEAD", "-m", f"work of {name}")

    def merge(self, commit: str) -> None:
        _git(self.root, "merge", "-q", "--no-ff", "-m", "merge", commit)

    def kata(self, *args: str) -> dict:
        done = subprocess.run(["kata", *args, "--project", "kit", "--json"], cwd=self.root, env=self.env, capture_output=True, text=True, check=True)
        return json.loads(done.stdout)

    def tickets(self) -> dict[str, dict]:
        """Every ticket, open or closed, by task name. Fails when a task has two."""
        out: dict[str, dict] = {}
        for issue in self.kata("list", "--status", "all", "--limit", "0")["issues"]:
            name = issue["metadata"]["lw.task"]
            assert name not in out, f"two tickets for {name}"
            out[name] = issue
        return out

    def offered(self) -> set[str]:
        """The task names `kata ready` lists, owned or not."""
        return {i["metadata"]["lw.task"] for i in self.kata("ready", "--limit", "0")["issues"]}

    def unowned(self) -> set[str]:
        return {i["metadata"]["lw.task"] for i in self.kata("ready", "--unowned", "--limit", "0")["issues"]}

    def daemon_pid(self) -> int:
        """The process id of the daemon that serves this kit's home, checked against the home it reports."""
        status = self.kata("daemon", "status")["selected"]
        assert status["home"] == str(self.home)
        return int(status["pid"])


@pytest.fixture
def kit(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """A git project with no tasks, and a Kata home and runtime directory of its own.

    Both Kata directories are made under the system temporary directory and not
    under `tmp_path`, because the daemon's socket lives in the runtime
    directory and a unix socket path is short. The daemon is stopped and both
    directories are removed on teardown.
    """
    base = Path(tempfile.mkdtemp(prefix="lwk"))
    runtime = base / "run"
    runtime.mkdir(mode=0o700)
    home = base / "home"
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(runtime))
    monkeypatch.setenv("KATA_HOME", str(home))
    monkeypatch.setenv("KATA_AUTHOR", "lw-supervisor")
    root = tmp_path / "proj"
    for sub in ("tasks", "outcomes", "locks"):
        (root / ".lw" / sub).mkdir(parents=True)
    _git(root, "init", "-q", "-b", "main")
    (root / "README.md").write_text("sample\n")
    (root / ".gitignore").write_text(".lw/\n")
    _git(root, "add", "-A")
    _git(root, "commit", "-q", "-m", "first")
    yield Kit(root, home, dict(os.environ))
    subprocess.run(["kata", "daemon", "stop"], env=dict(os.environ), capture_output=True, check=False, timeout=60)
    shutil.rmtree(base, ignore_errors=True)


def _chain(kit: Kit) -> None:
    kit.task("a")
    kit.task("b", ("a",))
    kit.task("c", ("b",))


def _ids(entries) -> set[str]:
    return {e.id for e in entries}


def _same_ready(kit: Kit) -> set[str]:
    """Syncs, checks that a second sync changes nothing, and checks that both trackers agree on what is ready."""
    board = kit.tracker()
    board.sync()
    assert board.sync() == []
    expected = _ids(kit.files().ready())
    assert _ids(board.ready()) == expected
    return expected


def test_ready_agrees_with_the_files_at_every_stage_of_a_chain(kit):
    _chain(kit)
    board = kit.tracker()

    # Stage 0: nothing has run. Three tickets, linked as the needs say.
    lines = board.sync()
    assert len(lines) == 3
    tickets = kit.tickets()
    assert set(tickets) == {"a", "b", "c"}
    short = {name: t["short_id"] for name, t in tickets.items()}
    assert tickets["a"]["body"] == "Do a."
    assert [x["short_id"] for x in tickets["b"]["blocked_by"]] == [short["a"]]
    assert [x["short_id"] for x in tickets["c"]["blocked_by"]] == [short["b"]]
    assert "blocked_by" not in tickets["a"]
    assert _same_ready(kit) == {"a"}

    # Stage 1: a passed its checks and waits for review. It is open and labelled.
    work_a = kit.work("a")
    kit.outcome("a", state="passed", commit=work_a)
    assert _same_ready(kit) == set()
    assert kit.tickets()["a"]["labels"] == ["passed"]
    assert kit.tickets()["a"]["status"] == "open"

    # Stage 2: a was accepted but is not merged. Kata must not free b yet.
    kit.outcome("a", state="passed", commit=work_a, verdict="accept", reviewed={"commit": work_a})
    assert _same_ready(kit) == set()
    assert kit.tickets()["a"]["labels"] == ["accepted"]
    assert kit.tickets()["a"]["status"] == "open"

    # Stage 3: a is merged by a real merge. Its ticket closes and b is free.
    kit.merge(work_a)
    assert _same_ready(kit) == {"b"}
    closed = kit.tickets()["a"]
    assert closed["status"] == "closed"
    assert "labels" not in closed

    # Stage 4: b ran and no route passed. It waits for a person and c stays blocked.
    kit.outcome("b", state="handed_off", waiting_on="jim", check_failed="no_change")
    assert _same_ready(kit) == set()
    ticket_b = kit.tickets()["b"]
    assert ticket_b["labels"] == ["needs-review"]
    comments = kit.kata("show", ticket_b["short_id"])["comments"]
    assert [c["body"] for c in comments] == ["jim; last failed check: no_change"]


def test_a_merged_ticket_is_closed_with_the_commit_as_evidence_or_the_acceptance_command(kit):
    kit.task("a")
    kit.task("b")
    work_a = kit.work("a")
    kit.outcome("a", state="passed", commit=work_a, verdict="accept", reviewed={"commit": work_a})
    kit.merge(work_a)
    # An outcome without a commit counts as merged and leaves only the task file to cite.
    kit.outcome("b", state="passed", verdict="accept")
    assert len(kit.tracker().sync()) == 4
    assert {name: t["status"] for name, t in kit.tickets().items()} == {"a": "closed", "b": "closed"}
    # The evidence is in the close events Kata keeps.
    closes = [json.dumps(e["payload"]) for e in kit.kata("events", "--limit", "500")["events"] if e["type"] == "issue.closed"]
    assert len(closes) == 2
    assert sum(work_a in payload for payload in closes) == 1, closes
    assert sum("test -f b.txt" in payload for payload in closes) == 1, closes


def test_a_second_object_finds_the_tickets_by_their_metadata(kit):
    _chain(kit)
    kit.tracker().sync()
    before = {name: t["short_id"] for name, t in kit.tickets().items()}
    assert kit.tracker().sync() == []
    assert {name: t["short_id"] for name, t in kit.tickets().items()} == before
    kit.task("d", ("c",))
    lines = kit.tracker().sync()
    assert len(lines) == 1 and "d" in lines[0]
    assert len(kit.tickets()) == 4


def test_a_ticket_follows_its_task_back_to_ready_and_through_a_run(kit):
    kit.task("a")
    board = kit.tracker()
    kit.outcome("a", state="handed_off", waiting_on="jim", check_failed="x")
    board.sync()
    assert kit.tickets()["a"]["labels"] == ["needs-review"]

    # The outcome file goes: the task is ready again, so the label must go too.
    (kit.lw / "outcomes" / "a.json").unlink()
    assert _same_ready(kit) == {"a"}
    assert "labels" not in kit.tickets()["a"]

    # A task under way holds its lock. Its ticket is owned, and Kata stops offering it.
    with open(kit.lw / "locks" / "task-a.lock", "w", encoding="ascii") as held:
        fcntl.flock(held, fcntl.LOCK_EX)
        assert _same_ready(kit) == set()
        assert kit.tickets()["a"]["owner"] == "lw-supervisor"
    # The lock is released without an outcome, as after a crash. The ticket is released with it.
    assert _same_ready(kit) == {"a"}
    assert "owner" not in kit.tickets()["a"]

    # A task whose merge went away from the branch is open again.
    work_a = kit.work("a")
    kit.outcome("a", state="passed", commit=work_a, verdict="accept", reviewed={"commit": work_a})
    kit.merge(work_a)
    assert _same_ready(kit) == set()
    assert kit.tickets()["a"]["status"] == "closed"
    _git(kit.root, "reset", "-q", "--hard", "HEAD~1")
    assert _same_ready(kit) == set()
    assert kit.tickets()["a"]["status"] == "open"
    assert kit.tickets()["a"]["labels"] == ["accepted"]


def test_the_answer_survives_a_killed_daemon(kit):
    _chain(kit)
    board = kit.tracker()
    assert _same_ready(kit) == {"a"}
    pid = kit.daemon_pid()
    # `daemon_pid` checked that the daemon serves this kit's home, and the process is a Kata daemon.
    assert b"kata" in Path(f"/proc/{pid}/cmdline").read_bytes()
    os.kill(pid, signal.SIGKILL)
    deadline = time.time() + 10
    while Path(f"/proc/{pid}").exists() and time.time() < deadline:
        time.sleep(0.05)
    assert not Path(f"/proc/{pid}").exists()
    work_a = kit.work("a")
    kit.outcome("a", state="passed", commit=work_a, verdict="accept", reviewed={"commit": work_a})
    kit.merge(work_a)
    assert _same_ready(kit) == {"b"}
    assert kit.daemon_pid() != pid
    assert board.ready()[0].id == "b"


def test_claim_hides_a_ticket_and_close_and_needs_review_label_it(kit):
    kit.task("a")
    kit.task("b")
    kit.task("c")
    board = kit.tracker()
    board.sync()
    assert kit.unowned() == {"a", "b", "c"}

    board.claim("a")
    assert kit.unowned() == {"b", "c"}
    assert kit.tickets()["a"]["owner"] == "lw-supervisor"
    assert _ids(board.ready()) == {"b", "c"}

    # The passed label replaces nothing else and carries the evidence as a comment.
    board.close("a", "commit abc123")
    ticket = kit.tickets()["a"]
    assert ticket["labels"] == ["passed"]
    assert ticket["status"] == "open"
    assert "owner" not in ticket
    assert [c["body"] for c in kit.kata("show", ticket["short_id"])["comments"]] == ["commit abc123"]

    board.claim("b")
    board.needs_review("b", "no_change")
    ticket = kit.tickets()["b"]
    assert ticket["labels"] == ["needs-review"]
    assert [c["body"] for c in kit.kata("show", ticket["short_id"])["comments"]] == ["no_change"]
    assert _ids(board.ready()) == {"c"}

    # A task the tracker never synced gets its ticket from the first call about it.
    kit.task("d")
    board.claim("d")
    assert kit.tickets()["d"]["owner"] == "lw-supervisor"


def test_open_tracker_picks_by_name_and_refuses_bad_settings(tmp_path):
    root, lw = tmp_path / "r", tmp_path / "r" / ".lw"
    assert type(tracker.open_tracker(root, lw)) is tracker.FileTracker
    assert type(tracker.open_tracker(root, lw, "files", {"home": "x"})) is tracker.FileTracker
    kata = tracker.open_tracker(root, lw, "kata", {"home": "~/lw-kata-test", "project": "p"})
    assert isinstance(kata, tracker.KataTracker)
    assert kata.home == Path.home() / "lw-kata-test"
    assert kata.project == "p"
    with pytest.raises(ValueError, match="unknown tracker 'jira'"):
        tracker.open_tracker(root, lw, "jira")
    for settings in (None, {}, {"home": "h"}, {"project": "p"}):
        with pytest.raises(ValueError, match="home"):
            tracker.open_tracker(root, lw, "kata", settings)
    assert tracker.FileTracker(root, lw).sync() == []


def test_a_failing_kata_command_raises_tracker_error(kit, tmp_path):
    kit.task("a")
    blocker = tmp_path / "plain-file"
    blocker.write_text("not a directory")
    board = tracker.KataTracker(kit.root, kit.lw, blocker / "home", "kit")
    with pytest.raises(tracker.TrackerError) as caught:
        board.sync()
    assert str(caught.value).startswith("kata ")
    assert len(str(caught.value)) > len("kata init: ")
    # The files were not touched, and the tracker still answers from them.
    assert [e.id for e in board.tasks()] == ["a"]


def test_a_tracker_fault_is_a_warning_in_a_run(kit, tmp_path, capsys):
    kit.task("a")
    blocker = tmp_path / "plain-file"
    blocker.write_text("not a directory")
    board = tracker.KataTracker(kit.root, kit.lw, blocker / "home", "kit")
    supervisor._tell_board(board.claim, "a")
    supervisor._tell_board(board.close, "a", "commit x")
    supervisor._tell_board(board.needs_review, "a", "no_change")
    err = capsys.readouterr().err.splitlines()
    assert len(err) == 3
    assert all(line.startswith("lw run: warning: the tracker did not record a: kata ") and line.endswith("`lw tickets` repairs it") for line in err)


def _settings(kit: Kit, extra: str = 'tracker = "kata"\n[kata]\nhome = "{home}"\nproject = "kit"\n') -> None:
    (kit.lw / "project.toml").write_text(extra.format(home=kit.home))


def test_the_commands_sync_and_ready_use_the_kata_tracker_of_the_settings(kit, capsys):
    _chain(kit)
    _settings(kit)
    project = supervisor.load_project(kit.root)
    assert project.tracker == "kata" and project.kata == {"home": str(kit.home), "project": "kit"}
    where = ["--project", str(kit.root)]

    assert supervisor.main([*where, "ready"]) == 0
    out = capsys.readouterr()
    assert out.out == "a\n"
    assert out.err.count("sync: ") == 3

    assert supervisor.main([*where, "tickets"]) == 0
    assert capsys.readouterr().out == "nothing to change\n"

    work_a = kit.work("a")
    kit.outcome("a", state="passed", commit=work_a, verdict="accept", reviewed={"commit": work_a})
    kit.merge(work_a)
    assert supervisor.main([*where, "tickets"]) == 0
    assert "a: ticket" in capsys.readouterr().out
    assert supervisor.main([*where, "ready"]) == 0
    assert capsys.readouterr().out == "b\n"
    assert supervisor.main([*where, "queue"]) == 0
    assert "Ready (1):\n  b" in capsys.readouterr().out


def test_the_commands_report_a_failing_tracker_and_an_unknown_one(kit, tmp_path, capsys):
    kit.task("a")
    where = ["--project", str(kit.root)]
    (kit.lw / "project.toml").write_text('tracker = "jira"\n')
    for command in ("tickets", "ready", "queue"):
        assert supervisor.main([*where, command]) == 1
        assert f"lw {command}: unknown tracker 'jira'" in capsys.readouterr().err
    (kit.lw / "project.toml").write_text('tracker = "kata"\n')
    assert supervisor.main([*where, "tickets"]) == 1
    assert "lw tickets: tracker 'kata' needs `home` and `project`" in capsys.readouterr().err
    blocker = tmp_path / "plain-file"
    blocker.write_text("not a directory")
    _settings(kit, f'tracker = "kata"\n[kata]\nhome = "{blocker}/home"\nproject = "kit"\n')
    assert supervisor.main([*where, "ready"]) == 1
    assert capsys.readouterr().err.startswith("lw ready: kata ")
    # The default needs no setting at all.
    (kit.lw / "project.toml").unlink()
    assert supervisor.main([*where, "tickets"]) == 0
    assert capsys.readouterr().out == "nothing to change\n"
