"""Checks `lw trace` and the trace that `lw run` asks for.

Each test builds a small, clean project in a temporary git repository, with
hand-written plan files, task files and acceptance tests, spoils exactly one
thing and expects exactly the one finding or note that belongs to it. The
clean project must pass. The last tests cover the refusal of a task whose
milestone fails the trace: it must happen before any attempt, so the tests
look for an outcome file and an attempt record, and use no worker and no
sandbox.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

from lw import plan, records, supervisor, trace

REQUIREMENTS = """\
spec = "SPEC.md"

[[requirement]]
id = "R-1"
text = "the supervisor never edits the spec"

[[requirement]]
id = "R-2"
text = "every task has a purpose"
{check}
[[requirement]]
id = "R-3"
text = "the supervisor never edits the spec"
"""

MILESTONES = """\
decisions = "DECISIONS.md"

[[milestone]]
id = "M0"
title = "Done already"
state = "done"
exit = ["a"]

[[milestone]]
id = "M1"
title = "Core"
state = "current"
exit = ["b"]
requirements = ["R-1", "R-2"]

[[milestone]]
id = "M2"
title = "Later"
state = "planned"
exit = ["c"]
requirements = ["R-3"]
"""

SPEC = "The supervisor never edits the spec.\nEvery task has a purpose.\n"


class Kit:
    """A clean project: milestone M1 is current with R-1 and R-2, each served by a task with a test."""

    def __init__(self, root: Path, check: str = "") -> None:
        """Builds and commits the project under `root`, which must not exist yet."""
        self.root = root
        self.lw = root / ".lw"
        self.lw.mkdir(parents=True)
        (root / "SPEC.md").write_text(SPEC)
        (root / "DECISIONS.md").write_text("# Decisions\n")
        (self.lw / "requirements.toml").write_text(REQUIREMENTS.format(check=check))
        (self.lw / "milestones.toml").write_text(MILESTONES)
        self.task("t1", "M1", ["R-1"], "# covers R-1\n")
        self.task("t2", "M1", ["R-2"], "# covers R-2\n")
        self.git("init", "-q", "-b", "main")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "first")

    def git(self, *args: str) -> None:
        subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@localhost", *args], cwd=self.root, capture_output=True, text=True, check=True)

    def task(self, name: str, milestone: str | None, serves: list[str] | None, test: str | None = None, extra: str = "") -> None:
        """Writes a task file, and a test file in its overlay when `test` is given."""
        lines = [f'milestone = "{milestone}"'] if milestone else []
        if serves is not None:
            lines.append(f"serves = {json.dumps(serves)}")
        lines += ['goal = "Do it."', 'allowed = ["x.py"]', 'acceptance = ["true"]', extra]
        (self.lw / "tasks").mkdir(exist_ok=True)
        (self.lw / "tasks" / f"{name}.toml").write_text("\n".join(lines) + "\n")
        if test is not None:
            (self.lw / "tasks" / f"{name}.files" / "tests").mkdir(parents=True, exist_ok=True)
            (self.lw / "tasks" / f"{name}.files" / "tests" / "test_x.py").write_text(test)

    def trace(self, milestone: str | None = None) -> tuple[list[str], list[str], str]:
        return trace.trace(self.root, self.lw, milestone)


@pytest.fixture
def kit(tmp_path: Path) -> Kit:
    return Kit(tmp_path / "proj")


def test_a_clean_milestone_passes(kit, capsys):
    assert kit.trace() == ([], [], "M1")
    assert supervisor.main(["--project", str(kit.root), "trace"]) == 0
    assert capsys.readouterr().out.strip() == "trace ok: milestone M1, 2 requirements, 2 tasks"


def test_a_requirement_no_task_serves(kit, capsys):
    (kit.lw / "tasks" / "t2.toml").unlink()
    findings, notes, _ = kit.trace()
    assert len(findings) == 1 and "'R-2'" in findings[0] and "no task" in findings[0] and notes == []
    assert supervisor.main(["--project", str(kit.root), "trace"]) == 1
    assert "'R-2'" in capsys.readouterr().out


def test_a_requirement_no_test_names(kit):
    kit.task("t2", "M1", ["R-2"], "# covers nothing\n")
    findings, notes, _ = kit.trace()
    assert len(findings) == 1 and "'R-2'" in findings[0] and "no test" in findings[0] and notes == []


def test_a_task_without_a_test_directory_leaves_its_requirement_untested(kit):
    shutil.rmtree(kit.lw / "tasks" / "t2.files")
    findings, _, _ = kit.trace()
    assert len(findings) == 1 and "no test" in findings[0]


def test_a_longer_id_does_not_name_a_shorter_one(kit):
    for text in ("# R-20\n", "# R-2.1\n", "# xR-2\n", "# R-2-b\n", "# R-2_x\n", "# a.R-2\n"):
        kit.task("t2", "M1", ["R-2"], text)
        findings, _, _ = kit.trace()
        assert len(findings) == 1, text


def test_a_whole_token_names_a_requirement_wherever_it_stands(kit):
    for text in ("R-2", "see (R-2) here", "# R-2.\n", "assert x  # R-2, R-3", "[R-2]"):
        kit.task("t2", "M1", ["R-2"], text)
        assert kit.trace()[0] == [], text


def test_the_test_may_be_any_file_under_the_overlay(kit):
    kit.task("t2", "M1", ["R-2"])
    (kit.lw / "tasks" / "t2.files" / "docs").mkdir(parents=True)
    (kit.lw / "tasks" / "t2.files" / "docs" / "notes.md").write_text("R-2 is covered\n")
    assert kit.trace()[0] == []


def test_a_test_of_another_task_does_not_count(kit):
    kit.task("t2", "M1", ["R-2"], "# nothing\n")
    kit.task("t1", "M1", ["R-1"], "# R-1 and R-2\n")
    findings, _, _ = kit.trace()
    assert len(findings) == 1 and "'R-2'" in findings[0]


def test_a_task_serving_an_undefined_requirement(kit):
    kit.task("t2", "M1", ["R-2", "R-9"], "# R-2 R-9\n")
    findings, _, _ = kit.trace()
    assert len(findings) == 1 and "t2" in findings[0] and "'R-9'" in findings[0] and "does not define" in findings[0]


@pytest.mark.parametrize("serves", [[], None])
def test_a_task_that_serves_nothing(kit, serves):
    kit.task("t3", "M1", serves, "# nothing\n")
    findings, _, _ = kit.trace()
    assert len(findings) == 1 and "t3" in findings[0] and "serves no requirement" in findings[0]


def test_a_task_of_a_planned_milestone_is_reported_whichever_milestone_is_traced(kit):
    kit.task("t3", "M2", ["R-3"], "# R-3\n")
    for milestone in (None, "M0"):
        findings = kit.trace(milestone)[0]
        assert len(findings) == 1 and "t3" in findings[0] and "planned" in findings[0], findings
    # Traced itself, M2 has nothing else wrong.
    findings, _, traced = kit.trace("M2")
    assert traced == "M2" and len(findings) == 1 and "planned" in findings[0]


def test_a_task_of_an_unknown_milestone(kit):
    kit.task("t3", "M9", ["R-1"], "# R-1\n")
    findings, _, _ = kit.trace()
    assert len(findings) == 1 and "t3" in findings[0] and "'M9'" in findings[0] and "does not exist" in findings[0]


def test_a_task_of_a_done_milestone_is_no_finding(kit):
    kit.task("t3", "M0", ["R-1"], "# R-1\n")
    assert kit.trace()[0] == []


def test_a_requirement_checked_by_hand_needs_a_task_and_no_test(tmp_path):
    kit = Kit(tmp_path / "hand", check='check = "hand"\n')
    kit.task("t2", "M1", ["R-2"], "# nothing\n")
    assert kit.trace() == ([], ["note: requirement 'R-2' is checked by hand"], "M1")
    (kit.lw / "tasks" / "t2.toml").unlink()
    findings, notes, _ = kit.trace()
    assert len(findings) == 1 and "no task" in findings[0] and len(notes) == 1


def test_a_task_serving_a_requirement_of_another_milestone_is_a_note(kit, capsys):
    kit.task("t1", "M1", ["R-1", "R-3"], "# R-1\n")
    findings, notes, _ = kit.trace()
    assert findings == [] and notes == ["note: task t1 serves requirement 'R-3' of milestone 'M2'"]
    assert supervisor.main(["--project", str(kit.root), "trace"]) == 0
    assert capsys.readouterr().out.splitlines()[0].startswith("note: task t1")


def test_tasks_with_another_purpose_are_ignored_throughout(kit):
    kit.task("probe", "M1", [], extra='purpose = "measurement"')
    kit.task("look", "M9", None, extra='purpose = "review"')
    assert kit.trace() == ([], [], "M1")
    # A measurement task does not serve a requirement either.
    (kit.lw / "tasks" / "t2.toml").write_text(
        'milestone = "M1"\nserves = ["R-2"]\npurpose = "measurement"\ngoal = "g"\nallowed = ["x"]\nacceptance = ["true"]\n'
    )
    assert any("'R-2'" in f and "no task" in f for f in kit.trace()[0])


def test_the_milestone_may_be_named(kit, capsys):
    assert kit.trace("M2")[0] == ["milestone M2: requirement 'R-3' is served by no task"]
    assert supervisor.main(["--project", str(kit.root), "trace", "--milestone", "M2"]) == 1
    assert "'R-3'" in capsys.readouterr().out


def test_an_unreadable_plan_is_reported_and_not_traced(kit, capsys):
    (kit.lw / "requirements.toml").write_text("not = [valid\n")
    with pytest.raises(ValueError, match="requirements.toml"):
        kit.trace()
    assert supervisor.main(["--project", str(kit.root), "trace"]) == 1
    assert capsys.readouterr().err.startswith("lw trace: ")
    (kit.lw / "requirements.toml").unlink()
    with pytest.raises(FileNotFoundError):
        kit.trace()
    assert supervisor.main(["--project", str(kit.root), "trace"]) == 1


def test_no_current_milestone_and_none_named(kit, capsys):
    (kit.lw / "milestones.toml").write_text(MILESTONES.replace('state = "current"', 'state = "planned"'))
    with pytest.raises(ValueError, match="no milestone is current"):
        kit.trace()
    assert supervisor.main(["--project", str(kit.root), "trace"]) == 1
    assert "no milestone is current" in capsys.readouterr().err
    with pytest.raises(ValueError, match="does not exist"):
        kit.trace("M7")


def test_an_unknown_check_value_is_a_finding_of_plan_check(tmp_path):
    kit = Kit(tmp_path / "bad", check='check = "eyes"\n')
    spoiled = [f for f in plan.check(kit.root, kit.lw)[0] if "'eyes'" in f]
    assert len(spoiled) == 1 and "R-2" in spoiled[0]
    clean = Kit(tmp_path / "ok", check='check = "hand"\n')
    assert not [f for f in plan.check(clean.root, clean.lw)[0] if "check" in f]


def test_a_requirement_defaults_to_a_test(kit):
    assert [r.check for r in plan.load_requirements(kit.root, kit.lw)] == ["test", "test", "test"]


def _project(kit: Kit) -> supervisor.Project:
    return supervisor.load_project(kit.root)


def _nothing_was_started(project: supervisor.Project) -> None:
    assert not (project.lw / "outcomes").exists() or not list((project.lw / "outcomes").glob("*.json"))
    assert records.load(project.lw / "records" / "attempts.jsonl") == []


def test_run_refuses_a_task_whose_milestone_fails_the_trace(kit, capsys):
    kit.task("t2", "M1", ["R-2"], "# covers nothing\n")
    project = _project(kit)
    with pytest.raises(supervisor.TraceError, match="R-2"):
        supervisor.run_task(project, "t1")
    _nothing_was_started(project)
    assert supervisor.main(["--project", str(kit.root), "run", "t1"]) == 1
    assert "lw run: t1:" in capsys.readouterr().err
    _nothing_was_started(project)


def test_run_asks_for_no_trace_without_a_milestone_or_without_plan_files(kit):
    project = _project(kit)
    kit.task("t2", "M1", ["R-2"], "# covers nothing\n")
    kit.task("free", None, None)
    kit.task("probe", "M1", [], extra='purpose = "measurement"')
    supervisor._require_trace(project, "free")
    supervisor._require_trace(project, "probe")
    with pytest.raises(supervisor.TraceError):
        supervisor._require_trace(project, "t1")
    (kit.lw / "milestones.toml").unlink()
    supervisor._require_trace(project, "t1")


def test_run_accepts_a_task_whose_milestone_passes(kit):
    # The check passes, and the run goes on to the next refusal: no checked-out commit has the needed task.
    supervisor._require_trace(_project(kit), "t1")
    kit.task("t1", "M1", ["R-1"], "# covers R-1\n", extra='needs = ["t2"]')
    with pytest.raises(supervisor.NotReadyError):
        supervisor.run_task(_project(kit), "t1")
    _nothing_was_started(_project(kit))


def test_run_refuses_a_task_whose_milestone_does_not_exist(kit):
    kit.task("t3", "M9", ["R-1"], "# R-1\n")
    with pytest.raises(supervisor.TraceError, match="M9"):
        supervisor.run_task(_project(kit), "t3")
    _nothing_was_started(_project(kit))
