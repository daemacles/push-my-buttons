"""Checks `lw triage`: draft tasks for defects, proposed amendments and their answers.

Each test builds a small git repository with hand-written plan files, task
files and outcome files, then drives the code through its functions and,
at least once per command, through `supervisor.main`. The invariants under
test are that every file written parses as TOML and keeps the text it was
given, that a failed command writes nothing, that a draft never runs, and
that a proposed amendment of scope holds back exactly the tasks that serve
its requirements and releases them when it is answered. No worker, sandbox
or Kata is involved.
"""

from __future__ import annotations

import json
import subprocess
import tomllib
from pathlib import Path

import pytest

from lw import plan, records, supervisor, tracker, triage

SPEC = "Rule: the supervisor never edits the spec.\nRule: every task has a purpose.\n"

REQUIREMENTS = """\
spec = "SPEC.md"

[[requirement]]
id = "R-1"
text = "the supervisor never edits the spec"

[[requirement]]
id = "R-2"
text = "every task has a purpose"
"""

MILESTONES = """\
decisions = "DECISIONS.md"

[[milestone]]
id = "M1"
title = "Core"
state = "current"
exit = ["b"]
requirements = ["R-1", "R-2"]
"""

TASK = 'goal = "Do it."\nallowed = ["x.py"]\nacceptance = ["true"]\n'

NASTY = 'He said "no" \\ and\nleft\ttabs, a \x01 control, DEL \x7f, """triple""", ünï — 日本 😀, # not a comment'


class Kit:
    """A project with two requirements, a decisions file and two tasks that serve one each."""

    def __init__(self, root: Path, plan_files: bool = True) -> None:
        """Builds and commits the project under `root`, which must not exist yet."""
        self.root = root
        self.lw = root / ".lw"
        (self.lw / "tasks").mkdir(parents=True)
        (root / "SPEC.md").write_text(SPEC)
        (root / "DECISIONS.md").write_text("# Decisions\n")
        if plan_files:
            (self.lw / "requirements.toml").write_text(REQUIREMENTS)
            (self.lw / "milestones.toml").write_text(MILESTONES)
        self.task("one", 'serves = ["R-1"]\nkind = "bugfix"\nmilestone = "M1"\n')
        self.task("two", 'serves = ["R-2"]\n')
        self.git("init", "-q", "-b", "main")
        self.commit()

    def git(self, *args: str) -> None:
        subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@localhost", *args], cwd=self.root, capture_output=True, text=True, check=True)

    def commit(self) -> None:
        self.git("add", "-A")
        self.git("commit", "-q", "--allow-empty", "-m", "state")

    def task(self, name: str, head: str = "") -> None:
        (self.lw / "tasks" / f"{name}.toml").write_text(head + TASK)

    def main(self, *args: str) -> int:
        return supervisor.main(["--project", str(self.root), *args])

    def amendments(self) -> list[dict]:
        return tomllib.loads((self.lw / "amendments.toml").read_text(encoding="utf-8"))["amendment"]

    def decisions(self) -> str:
        return (self.root / "DECISIONS.md").read_text(encoding="utf-8")

    def board(self) -> tracker.FileTracker:
        return tracker.FileTracker(self.root, self.lw)

    def states(self) -> dict[str, str]:
        return {e.id: e.state for e in self.board().tasks()}

    def project(self) -> supervisor.Project:
        return supervisor.load_project(self.root)

    def nothing_started(self, name: str) -> None:
        assert not (self.lw / "outcomes" / f"{name}.json").exists()
        assert records.load(self.lw / "records" / "attempts.jsonl") == []


@pytest.fixture
def kit(tmp_path: Path) -> Kit:
    return Kit(tmp_path / "proj")


# The writer.


def test_the_writer_keeps_awkward_strings_unchanged():
    table = {"id": "A-1", "title": NASTY, "text": NASTY * 3, "requirements": [NASTY, "R-1"], "scope": True, "empty": "", "list": []}
    back = tomllib.loads(triage.dump([table, {**table, "scope": False}]))["amendment"]
    assert back == [table, {**table, "scope": False}]


@pytest.mark.parametrize("text", ["", '"', "\\", "\\n", "\n", "\r\n", "\x00", "\x1f", "\x7f", "é", " ", "😀", 'a"""b', "'''"])
def test_the_writer_round_trips_each_awkward_character(text):
    assert tomllib.loads("v = " + triage.toml_string(text))["v"] == text


def test_the_writer_refuses_what_it_cannot_write():
    with pytest.raises(ValueError, match="surrogate"):
        triage.toml_string("a\ud800b")
    with pytest.raises(ValueError):
        triage.amendment_table({"id": 1.5})
    with pytest.raises(ValueError):
        triage.amendment_table({"bad key": "x"})


# Defects.


def test_a_defect_becomes_a_draft_task(kit, capsys):
    assert kit.main("triage", "defect", "one", "--title", "Wrong sum", "--text", NASTY) == 0
    assert capsys.readouterr().out.strip() == "one-d1"
    data = tomllib.loads((kit.lw / "tasks" / "one-d1.toml").read_text(encoding="utf-8"))
    assert data == {
        "draft": True,
        "found_in": "one",
        "kind": "bugfix",
        "milestone": "M1",
        "serves": ["R-1"],
        "needs": ["one"],
        "goal": "Wrong sum\n\n" + NASTY,
        "allowed": [],
        "acceptance": [],
    }
    assert triage.propose_defect(kit.root, kit.lw, "one", "Again", "x") == "one-d2"
    assert triage.propose_defect(kit.root, kit.lw, "one-d1", "Nested", "x") == "one-d1-d1"
    # The origin's own entries are only copied when it has them.
    assert triage.propose_defect(kit.root, kit.lw, "two", "t", "x") == "two-d1"
    two = tomllib.loads((kit.lw / "tasks" / "two-d1.toml").read_text())
    assert two["kind"] == "general" and "milestone" not in two and two["serves"] == ["R-2"]


def test_a_defect_of_an_unknown_task_writes_nothing(kit, capsys):
    before = sorted(p.name for p in (kit.lw / "tasks").iterdir())
    assert kit.main("triage", "defect", "ghost", "--title", "t", "--text", "x") == 1
    assert "lw triage defect" in capsys.readouterr().err
    assert sorted(p.name for p in (kit.lw / "tasks").iterdir()) == before


def test_a_draft_cannot_run(kit):
    triage.propose_defect(kit.root, kit.lw, "one", "Wrong sum", "x")
    with pytest.raises(ValueError, match="draft.*finish.*remove `draft`"):
        supervisor.load_task(kit.project(), "one-d1")
    with pytest.raises(ValueError, match="draft"):
        supervisor.run_task(kit.project(), "one-d1")
    with pytest.raises(ValueError, match="draft"):
        kit.main("run", "one-d1")
    kit.nothing_started("one-d1")
    # A finished task file that still says `draft` is refused as well.
    (kit.lw / "tasks" / "one-d1.toml").write_text("draft = true\n" + TASK)
    with pytest.raises(ValueError, match="draft"):
        supervisor.load_task(kit.project(), "one-d1")
    (kit.lw / "tasks" / "one-d1.toml").write_text(TASK)
    assert supervisor.load_task(kit.project(), "one-d1").allowed == ["x.py"]


def test_a_draft_is_listed_after_blocked_and_never_ready(kit):
    triage.propose_defect(kit.root, kit.lw, "one", "Wrong sum", "x")
    kit.task("late", 'needs = ["one"]\n')
    states = kit.states()
    assert states["one-d1"] == "draft" and states["late"] == "blocked"
    entry = kit.board().state("one-d1")
    assert entry.waiting_on == "the orchestrator, who has to finish the task file"
    assert [e.id for e in kit.board().ready()] == ["one", "two"]
    report = tracker.queue_report(kit.board().tasks())
    assert report.index("Blocked") < report.index("Draft (1)") and "one-d1 [M1]  waits on the orchestrator" in report
    # Once the orchestrator has finished the file and removed `draft`, the task waits only for its need.
    (kit.lw / "tasks" / "one-d1.toml").write_text('needs = ["one"]\n' + TASK)
    assert kit.board().state("one-d1").waiting_on == "one is ready"


# Amendments.


def test_an_amendment_is_recorded_in_two_places(kit, capsys):
    assert kit.main("triage", "amendment", "--title", "Gap: R-1", "--text", NASTY, "--requirement", "R-1") == 0
    assert capsys.readouterr().out.strip() == "A-1"
    [one] = kit.amendments()
    assert {k: one[k] for k in ("id", "title", "text", "requirements", "scope", "status")} == {
        "id": "A-1", "title": "Gap: R-1", "text": NASTY, "requirements": ["R-1"], "scope": False, "status": "proposed"
    }
    assert one["date"] == triage._today()
    assert f"## {one['date']}: proposed amendment A-1: Gap: R-1\n" in kit.decisions()
    assert "Requirements: R-1." in kit.decisions() and "Changes scope: no." in kit.decisions()
    assert kit.decisions().startswith("# Decisions\n")
    assert not (kit.lw / "inbox").exists()
    assert kit.main("triage", "amendment", "--title", "Second", "--text", "t", "--requirement", "R-1", "--requirement", "R-2") == 0
    assert [a["id"] for a in kit.amendments()] == ["A-1", "A-2"]
    assert kit.amendments()[1]["requirements"] == ["R-1", "R-2"]


def test_an_amendment_of_scope_writes_a_note_for_the_user(kit, capsys):
    assert kit.main("triage", "amendment", "--title", "Drop it", "--text", "Cut R-2.", "--requirement", "R-2", "--scope") == 0
    assert capsys.readouterr().out.strip() == "A-1"
    assert kit.amendments()[0]["scope"] is True
    assert "Changes scope: yes." in kit.decisions()
    note = (kit.lw / "inbox" / "jim" / "amendment-A-1.md").read_text(encoding="utf-8")
    headings = [line for line in note.splitlines() if line.startswith("## ")]
    assert headings == ["## 1. Needed from you", "## 2. Where the problem sits", "## 3. Tried and ruled out", "## 4. Files to open first"]
    assert "lw triage answer A-1 approve" in note and "Cut R-2." in note and "amendments.toml" in note


def test_an_unknown_requirement_is_refused_and_nothing_is_written(kit, capsys):
    assert kit.main("triage", "amendment", "--title", "t", "--text", "x", "--requirement", "R-1", "--requirement", "R-9", "--scope") == 1
    assert "'R-9'" in capsys.readouterr().err
    assert not (kit.lw / "amendments.toml").exists() and not (kit.lw / "inbox").exists()
    assert kit.decisions() == "# Decisions\n"


def test_an_amendment_without_a_milestones_file_skips_the_decisions_entry(tmp_path, capsys):
    kit = Kit(tmp_path / "bare", plan_files=False)
    assert kit.main("triage", "amendment", "--title", "t", "--text", "x", "--requirement", "R-77") == 0
    out = capsys.readouterr().out.splitlines()
    assert out[0] == "A-1" and "no milestones.toml" in out[1]
    assert kit.amendments()[0]["requirements"] == ["R-77"]
    assert kit.decisions() == "# Decisions\n"


def test_a_milestones_file_without_a_decisions_entry_is_skipped_too(kit, capsys):
    (kit.lw / "milestones.toml").write_text(MILESTONES.replace('decisions = "DECISIONS.md"\n', ""))
    assert kit.main("triage", "amendment", "--title", "t", "--text", "x") == 0
    assert "names no decisions file" in capsys.readouterr().out
    assert kit.decisions() == "# Decisions\n"


def test_an_unparsable_amendments_file_is_not_overwritten(kit, capsys):
    (kit.lw / "amendments.toml").write_text("not = [valid\n")
    assert kit.main("triage", "amendment", "--title", "t", "--text", "x") == 1
    assert (kit.lw / "amendments.toml").read_text() == "not = [valid\n"
    assert "not valid TOML" in capsys.readouterr().err


def test_hand_written_amendments_survive_a_new_one(kit):
    (kit.lw / "amendments.toml").write_text('# kept\n[[amendment]]\nid = "A-4"\nstatus = "approved"\n')
    assert triage.propose_amendment(kit.root, kit.lw, "t", "x", [], False)[0] == "A-5"
    assert (kit.lw / "amendments.toml").read_text().startswith('# kept\n[[amendment]]\nid = "A-4"')


# Answers.


def test_an_answer_is_recorded_and_cannot_be_given_twice(kit, capsys):
    kit.main("triage", "amendment", "--title", "Drop it", "--text", "x", "--requirement", "R-2", "--scope")
    kit.main("triage", "amendment", "--title", "Other", "--text", "y")
    capsys.readouterr()
    assert kit.main("triage", "answer", "A-1", "approve", "--note", NASTY) == 0
    assert capsys.readouterr().out.splitlines()[0] == "A-1: approved"
    first, second = kit.amendments()
    assert first["status"] == "approved" and first["answer_note"] == NASTY and first["answered"] == triage._today()
    assert second["status"] == "proposed" and first["title"] == "Drop it" and first["scope"] is True
    assert f"## {triage._today()}: amendment A-1 approved" in kit.decisions() and NASTY in kit.decisions()
    before = (kit.lw / "amendments.toml").read_text()
    assert kit.main("triage", "answer", "A-1", "decline") == 1
    assert "already approved" in capsys.readouterr().err
    assert kit.main("triage", "answer", "A-9", "approve") == 1
    assert "A-9" in capsys.readouterr().err
    assert (kit.lw / "amendments.toml").read_text() == before
    assert kit.main("triage", "answer", "A-2", "decline") == 0
    assert kit.amendments()[1]["status"] == "declined" and "answer_note" not in kit.amendments()[1]


def test_an_answer_works_without_a_decisions_file(tmp_path, capsys):
    kit = Kit(tmp_path / "bare", plan_files=False)
    kit.main("triage", "amendment", "--title", "t", "--text", "x")
    capsys.readouterr()
    assert kit.main("triage", "answer", "A-1", "decline") == 0
    assert "no milestones.toml" in capsys.readouterr().out
    assert kit.amendments()[0]["status"] == "declined"


# Holding back.


def test_an_amendment_of_scope_holds_back_the_tasks_of_its_requirements(kit, capsys):
    kit.main("triage", "amendment", "--title", "Drop it", "--text", "x", "--requirement", "R-2", "--scope")
    assert kit.states() == {"one": "ready", "two": "blocked"}
    assert kit.board().state("two").waiting_on == "the answer to amendment A-1"
    assert [e.id for e in kit.board().ready()] == ["one"]
    assert "Blocked (1):\n  two  waits on the answer to amendment A-1" in tracker.queue_report(kit.board().tasks())
    with pytest.raises(supervisor.NotReadyError, match="the answer to amendment A-1"):
        supervisor.run_task(kit.project(), "two")
    assert kit.main("run", "two") == 1
    assert "amendment A-1" in capsys.readouterr().err
    kit.nothing_started("two")
    # Approval or refusal frees the task.
    kit.main("triage", "answer", "A-1", "decline")
    assert kit.states() == {"one": "ready", "two": "ready"}


def test_an_amendment_without_scope_holds_nothing_back(kit):
    kit.main("triage", "amendment", "--title", "Wording", "--text", "x", "--requirement", "R-2")
    assert kit.states() == {"one": "ready", "two": "ready"}


def test_an_amendment_names_the_requirements_it_holds(kit):
    kit.main("triage", "amendment", "--title", "Nothing named", "--text", "x", "--scope")
    assert kit.states() == {"one": "ready", "two": "ready"}
    kit.main("triage", "amendment", "--title", "Both", "--text", "x", "--requirement", "R-1", "--requirement", "R-2", "--scope")
    assert kit.states() == {"one": "blocked", "two": "blocked"}
    assert kit.board().state("one").waiting_on == "the answer to amendment A-2"


def test_a_task_that_has_run_keeps_the_state_of_its_run(kit):
    (kit.lw / "outcomes").mkdir()
    (kit.lw / "outcomes" / "two.json").write_text(json.dumps({"task": "two", "state": "passed", "attempts": []}))
    kit.main("triage", "amendment", "--title", "Drop it", "--text", "x", "--requirement", "R-2", "--scope")
    assert kit.states()["two"] == "in review"


def test_a_held_task_waits_for_its_needs_and_the_answer(kit):
    kit.task("late", 'needs = ["one"]\nserves = ["R-2"]\n')
    kit.main("triage", "amendment", "--title", "Drop it", "--text", "x", "--requirement", "R-2", "--scope")
    assert kit.board().state("late").waiting_on == "one is ready; the answer to amendment A-1"


# Reviews that find a gap in the task.


def _passed(kit: Kit, name: str) -> None:
    attempt = {"n": 1, "route_attempt": 1, "passed": True, "route": "local", "branch": f"lw/{name}-a1", "commit": "abc"}
    outcome = {"task": name, "kind": "bugfix", "state": "passed", "route": "local", "branch": attempt["branch"], "commit": "abc", "attempts": [attempt]}
    (kit.lw / "outcomes").mkdir(exist_ok=True)
    (kit.lw / "outcomes" / f"{name}.json").write_text(json.dumps(outcome))


def test_a_review_that_finds_a_task_gap_proposes_an_amendment(kit, capsys):
    _passed(kit, "one")
    review = supervisor.review_task(kit.project(), "one", "accept", "ok", ["task gap: the task never says what a tie does", "comment: stale"])
    assert review["amendments"] == ["A-1"]
    [one] = kit.amendments()
    assert one["title"] == one["text"] == "the task never says what a tie does"
    assert one["requirements"] == ["R-1"] and one["scope"] is False and one["status"] == "proposed"
    assert "proposed amendment A-1: the task never says what a tie does" in kit.decisions()
    logged = [json.loads(line) for line in (kit.lw / "records" / "reviews.jsonl").read_text().splitlines()]
    assert logged[0]["amendments"] == ["A-1"]
    # Through the command line, with two gaps at once.
    assert kit.main("review", "one", "accept", "--defect", "task gap: first", "--defect", "task gap: second") == 0
    assert "proposed amendment A-2, A-3" in capsys.readouterr().out


def test_a_review_without_a_task_gap_proposes_nothing(kit):
    _passed(kit, "one")
    review = supervisor.review_task(kit.project(), "one", "accept", "ok", ["comment: stale"])
    assert review["amendments"] == []
    assert not (kit.lw / "amendments.toml").exists()


def test_a_review_proposes_an_amendment_in_a_project_without_milestones(tmp_path):
    kit = Kit(tmp_path / "bare", plan_files=False)
    _passed(kit, "two")
    review = supervisor.review_task(kit.project(), "two", "reject", "no", ["task gap: unclear"])
    assert review["amendments"] == ["A-1"]
    assert kit.amendments()[0]["requirements"] == ["R-2"]
    assert kit.decisions() == "# Decisions\n"


# `plan check` and the amendments file.


@pytest.fixture
def pkit(tmp_path: Path) -> Kit:
    """A project whose plan files are sound, so that every finding comes from the amendments file."""
    kit = Kit(tmp_path / "plan")
    assert plan.check(kit.root, kit.lw)[0] == []
    return kit


def _findings(pkit: Kit) -> list[str]:
    return plan.check(pkit.root, pkit.lw)[0]


def _one(pkit: Kit, *words: str) -> None:
    found = _findings(pkit)
    assert len(found) == 1, found
    for word in words:
        assert word in found[0], found


def test_plan_check_accepts_proposed_and_answered_amendments(pkit):
    triage.propose_amendment(pkit.root, pkit.lw, "t", "x", ["R-1"], True)
    triage.answer(pkit.root, pkit.lw, "A-1", "approved")
    triage.propose_amendment(pkit.root, pkit.lw, "u", "y", [], False)
    pkit.commit()
    assert _findings(pkit) == []


def test_plan_check_reports_an_amendments_file_that_is_not_toml(pkit):
    (pkit.lw / "amendments.toml").write_text("[[amendment\n")
    pkit.commit()
    _one(pkit, "amendments.toml", "not valid TOML")


def test_plan_check_reports_an_unknown_status(pkit):
    triage.propose_amendment(pkit.root, pkit.lw, "t", "x", [], False)
    (pkit.lw / "amendments.toml").write_text((pkit.lw / "amendments.toml").read_text().replace("proposed", "pending"))
    pkit.commit()
    _one(pkit, "'A-1'", "unknown status", "'pending'")


def test_plan_check_reports_a_duplicate_id(pkit):
    triage.propose_amendment(pkit.root, pkit.lw, "t", "x", [], False)
    (pkit.lw / "amendments.toml").write_text((pkit.lw / "amendments.toml").read_text() * 2)
    pkit.commit()
    _one(pkit, "'A-1'", "more than once")


def test_plan_check_reports_an_unknown_requirement(pkit):
    triage.propose_amendment(pkit.root, pkit.lw, "t", "x", ["R-8"], False, check_known=False)
    pkit.commit()
    _one(pkit, "'A-1'", "'R-8'", "not defined")


def test_plan_check_reports_an_amendments_file_git_does_not_track(pkit):
    triage.propose_amendment(pkit.root, pkit.lw, "t", "x", [], False)
    _one(pkit, "amendments.toml", "not tracked by git")
