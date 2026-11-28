"""Checks `lw plan check` and `lw plan render` on a throwaway project.

Each test builds a small, sound project in a temporary git repository: a
specification and a second source file, a decisions file, a requirements
file, a milestones file and a document with the generated table. It then
spoils exactly one thing and expects exactly one finding that names the file
and the id concerned. The sound project itself must pass. No worker, sandbox
or Kata is involved.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from lw import plan, regions, supervisor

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

MILESTONES = """\
decisions = "DECISIONS.md"
document = "MILESTONES.md"

[[milestone]]
id = "M1"
title = "Scaffold"
state = "done"
exit = ["a | b passes"]
requirements = ["R-1"]

[[milestone]]
id = "M2"
title = "Core"
state = "current"
exit = ["x", "y"]
requirements = ["R-2"]

[[milestone]]
id = "M3"
title = "Release"
state = "planned"
exit = ["z"]
"""

DOCUMENT = "# Milestones\n\n<!-- lw:milestones begin -->\n<!-- lw:milestones end -->\n\nclosing words\n"


class Kit:
    """A sound project in a temporary git repository, with helpers to spoil it."""

    def __init__(self, root: Path) -> None:
        """Builds and commits the sound project under `root`, which must not exist yet."""
        self.root = root
        self.lw = root / ".lw"
        (root / "docs").mkdir(parents=True)
        self.lw.mkdir()
        self.write("SPEC.md", SPEC)
        self.write("docs/OTHER.md", OTHER)
        self.write("DECISIONS.md", "# Decisions\n")
        self.write("MILESTONES.md", DOCUMENT)
        self.write(".lw/requirements.toml", REQUIREMENTS)
        self.write(".lw/milestones.toml", MILESTONES)
        self.git("init", "-q", "-b", "main")
        assert plan.render(root, self.lw) is True
        self.commit()

    def git(self, *args: str) -> None:
        subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@localhost", *args], cwd=self.root, capture_output=True, text=True, check=True)

    def commit(self) -> None:
        self.git("add", "-A")
        self.git("commit", "-q", "--allow-empty", "-m", "state")

    def write(self, name: str, text: str) -> None:
        (self.root / name).write_text(text, encoding="utf-8")

    def read(self, name: str) -> str:
        return (self.root / name).read_text(encoding="utf-8")

    def settle(self, name: str, render: bool) -> None:
        """Commits, after bringing the generated table in line with an edited milestones file."""
        if render and name == ".lw/milestones.toml":
            try:
                plan.render(self.root, self.lw)
            except (ValueError, OSError):
                pass
        self.commit()

    def append(self, name: str, text: str, render: bool = True) -> None:
        self.write(name, self.read(name) + text)
        self.settle(name, render)

    def replace(self, name: str, old: str, new: str, render: bool = True) -> None:
        text = self.read(name)
        assert old in text
        self.write(name, text.replace(old, new))
        self.settle(name, render)

    def remove(self, name: str) -> None:
        (self.root / name).unlink()
        self.commit()

    def untrack(self, name: str) -> None:
        self.git("rm", "--cached", "-q", name)

    def findings(self) -> list[str]:
        return plan.check(self.root, self.lw)[0]


@pytest.fixture
def kit(tmp_path: Path) -> Kit:
    return Kit(tmp_path / "proj")


def one_finding(kit: Kit, *words: str) -> str:
    """Asserts that the project has exactly one finding and that it contains every word."""
    found = kit.findings()
    assert len(found) == 1, found
    for word in words:
        assert word in found[0], found
    return found[0]


def _req(id_: str, text: str = "the supervisor never edits the spec", extra: str = "") -> str:
    return f'\n[[requirement]]\nid = "{id_}"\ntext = "{text}"\n{extra}'


def _ms(id_: str, state: str = "planned", exit_: str = '["e"]', reqs: str = "[]") -> str:
    return f'\n[[milestone]]\nid = "{id_}"\ntitle = "t"\nstate = "{state}"\nexit = {exit_}\nrequirements = {reqs}\n'


# The sound project and the note.


def test_sound_project_has_no_finding_and_no_note(kit: Kit):
    assert plan.check(kit.root, kit.lw) == ([], [])


def test_requirement_text_matches_across_line_breaks_and_tabs(kit: Kit):
    # The spec splits the sentence over two lines and a tab; the requirement quotes it on one line.
    assert "\n\t" in kit.read("SPEC.md")
    assert kit.findings() == []


def test_unnamed_requirement_is_a_note_not_a_finding(kit: Kit):
    kit.append(".lw/requirements.toml", _req("R-3"))
    findings, notes = plan.check(kit.root, kit.lw)
    assert findings == []
    assert len(notes) == 1
    assert notes[0].startswith("note:")
    assert "R-3" in notes[0]


def test_loaders_return_the_data(kit: Kit):
    reqs = plan.load_requirements(kit.root, kit.lw)
    assert [(r.id, r.source) for r in reqs] == [("R-1", "SPEC.md"), ("R-2", "docs/OTHER.md")]
    ms, top = plan.load_milestones(kit.root, kit.lw)
    assert [(m.id, m.state) for m in ms] == [("M1", "done"), ("M2", "current"), ("M3", "planned")]
    assert top == {"decisions": "DECISIONS.md", "document": "MILESTONES.md"}


def test_loaders_raise_for_missing_and_malformed_files(kit: Kit):
    kit.write(".lw/requirements.toml", "spec = [")
    with pytest.raises(ValueError, match="requirements.toml"):
        plan.load_requirements(kit.root, kit.lw)
    kit.remove(".lw/milestones.toml")
    with pytest.raises(FileNotFoundError):
        plan.load_milestones(kit.root, kit.lw)


# One scenario per finding.


def test_requirements_file_missing(kit: Kit):
    kit.remove(".lw/requirements.toml")
    one_finding(kit, "requirements.toml", "missing")


def test_milestones_file_missing(kit: Kit):
    kit.remove(".lw/milestones.toml")
    one_finding(kit, "milestones.toml", "missing")


def test_requirements_file_not_toml(kit: Kit):
    kit.write(".lw/requirements.toml", "spec = [")
    kit.commit()
    one_finding(kit, "requirements.toml", "TOML")


def test_milestones_file_not_toml(kit: Kit):
    kit.write(".lw/milestones.toml", "decisions = [")
    kit.commit()
    one_finding(kit, "milestones.toml", "TOML")


def test_requirements_file_lacks_spec(kit: Kit):
    kit.replace(".lw/requirements.toml", 'spec = "SPEC.md"\n', "")
    one_finding(kit, "requirements.toml", "spec")


def test_requirement_lacks_text(kit: Kit):
    kit.append(".lw/requirements.toml", '\n[[requirement]]\nid = "R-3"\n')
    one_finding(kit, "requirements.toml", "requirement 3", "text")


def test_milestone_lacks_title(kit: Kit):
    kit.append(".lw/milestones.toml", '\n[[milestone]]\nid = "M4"\nstate = "planned"\nexit = ["e"]\n')
    one_finding(kit, "milestones.toml", "milestone 4", "title")


def test_requirement_id_empty(kit: Kit):
    kit.append(".lw/requirements.toml", _req(""))
    one_finding(kit, "requirements.toml", "empty id")


def test_requirement_id_used_twice(kit: Kit):
    kit.append(".lw/requirements.toml", _req("R-2"))
    one_finding(kit, "requirements.toml", "'R-2'", "more than once")


def test_requirement_id_does_not_match_the_pattern(kit: Kit):
    kit.append(".lw/requirements.toml", _req("1 bad"))
    one_finding(kit, "requirements.toml", "'1 bad'", "does not match")


def test_requirement_source_file_missing(kit: Kit):
    kit.append(".lw/requirements.toml", _req("R-3", extra='source = "docs/NOPE.md"\n'))
    one_finding(kit, "requirements.toml", "'R-3'", "docs/NOPE.md", "missing")


def test_requirement_text_not_in_source(kit: Kit):
    kit.append(".lw/requirements.toml", _req("R-3", text="words that nobody wrote"))
    one_finding(kit, "requirements.toml", "'R-3'", "SPEC.md")


def test_milestone_id_empty(kit: Kit):
    kit.append(".lw/milestones.toml", _ms(""))
    one_finding(kit, "milestones.toml", "empty id")


def test_milestone_id_used_twice(kit: Kit):
    kit.append(".lw/milestones.toml", _ms("M3"))
    one_finding(kit, "milestones.toml", "'M3'", "more than once")


def test_milestone_without_exit_criterion(kit: Kit):
    kit.append(".lw/milestones.toml", _ms("M4", exit_="[]"))
    one_finding(kit, "milestones.toml", "'M4'", "no exit criterion")


def test_milestone_with_empty_exit_criterion(kit: Kit):
    kit.append(".lw/milestones.toml", _ms("M4", exit_='["ok", " "]'))
    one_finding(kit, "milestones.toml", "'M4'", "empty exit criterion")


def test_milestone_with_unknown_state(kit: Kit):
    kit.append(".lw/milestones.toml", _ms("M4", state="paused"))
    one_finding(kit, "milestones.toml", "'M4'", "paused")


def test_milestone_names_an_undefined_requirement(kit: Kit):
    kit.append(".lw/milestones.toml", _ms("M4", reqs='["R-9"]'))
    one_finding(kit, "milestones.toml", "'M4'", "'R-9'")


def test_more_than_one_current_milestone(kit: Kit):
    kit.replace(".lw/milestones.toml", 'state = "planned"', 'state = "current"')
    one_finding(kit, "milestones.toml", "more than one", "'M2'", "'M3'")


def test_states_out_of_order(kit: Kit):
    kit.replace(".lw/milestones.toml", 'state = "planned"', 'state = "done"')
    one_finding(kit, "milestones.toml", "'M3'", "'M2'", "order")


def test_planned_before_done_is_out_of_order(kit: Kit):
    kit.replace(".lw/milestones.toml", 'state = "done"', 'state = "planned"')
    kit.replace(".lw/milestones.toml", 'state = "current"', 'state = "done"')
    kit.replace(".lw/milestones.toml", 'title = "Release"\nstate = "planned"', 'title = "Release"\nstate = "current"')
    one_finding(kit, "'M2'", "order")


def test_decisions_not_named(kit: Kit):
    kit.replace(".lw/milestones.toml", 'decisions = "DECISIONS.md"\n', "")
    one_finding(kit, "milestones.toml", "decisions")


def test_decisions_file_missing(kit: Kit):
    kit.remove("DECISIONS.md")
    one_finding(kit, "milestones.toml", "DECISIONS.md", "does not exist")


@pytest.mark.parametrize("name", ["SPEC.md", "docs/OTHER.md", "DECISIONS.md", ".lw/requirements.toml", ".lw/milestones.toml"])
def test_untracked_plan_file(kit: Kit, name: str):
    kit.untrack(name)
    one_finding(kit, name, "not tracked")


def test_document_missing(kit: Kit):
    kit.remove("MILESTONES.md")
    one_finding(kit, "milestones.toml", "MILESTONES.md", "missing")


def test_document_without_markers(kit: Kit):
    kit.write("MILESTONES.md", "# Milestones\n")
    kit.commit()
    one_finding(kit, "MILESTONES.md", "lw:milestones begin")


def test_stale_table(kit: Kit):
    kit.replace(".lw/milestones.toml", 'title = "Core"', 'title = "Core and more"', render=False)
    one_finding(kit, "MILESTONES.md", "stale")


def test_check_does_not_raise_on_wrongly_typed_entries(kit: Kit):
    kit.write(".lw/milestones.toml", 'decisions = "DECISIONS.md"\nmilestone = 3\n')
    kit.commit()
    one_finding(kit, "milestones.toml")


# The table and `render`.


def test_table_shape_and_escapes(kit: Kit):
    ms, _ = plan.load_milestones(kit.root, kit.lw)
    lines = plan.milestone_table(ms).splitlines()
    assert lines[0] == "| # | Milestone | State | Exit criteria | Requirements |"
    assert len(lines) == 2 + len(ms)
    assert lines[2] == "| 1 | M1: Scaffold | done | a \\| b passes | R-1 |"
    assert lines[3] == "| 2 | M2: Core | current | x<br>y | R-2 |"
    assert lines[4].endswith("| z |  |")


def test_render_is_idempotent_and_keeps_the_rest_of_the_file(kit: Kit):
    before = kit.read("MILESTONES.md")
    assert plan.render(kit.root, kit.lw) is False
    assert kit.read("MILESTONES.md") == before
    kit.replace(".lw/milestones.toml", 'title = "Core"', 'title = "Core and more"', render=False)
    assert plan.render(kit.root, kit.lw) is True
    after = kit.read("MILESTONES.md")
    assert "Core and more" in after
    assert after.startswith("# Milestones\n\n")
    assert after.endswith("\nclosing words\n")
    assert plan.render(kit.root, kit.lw) is False
    assert regions.read_region(after, "milestones").startswith("| # |")
    assert kit.findings() == []


def test_render_errors(kit: Kit):
    kit.write("MILESTONES.md", "no markers\n")
    with pytest.raises(ValueError, match="lw:milestones begin"):
        plan.render(kit.root, kit.lw)
    kit.replace(".lw/milestones.toml", 'document = "MILESTONES.md"\n', "")
    with pytest.raises(ValueError, match="document"):
        plan.render(kit.root, kit.lw)


# Through the command line.


def test_main_check_on_a_sound_project(kit: Kit, capsys):
    assert supervisor.main(["--project", str(kit.root), "plan", "check"]) == 0
    assert capsys.readouterr().out.strip().splitlines()[-1] == "plan ok: 2 requirements, 3 milestones"


def test_main_check_prints_findings_and_notes(kit: Kit, capsys):
    kit.append(".lw/requirements.toml", _req("R-3", text="words that nobody wrote"))
    assert supervisor.main(["--project", str(kit.root), "plan", "check"]) == 1
    out = capsys.readouterr().out.splitlines()
    assert any("'R-3'" in line and "SPEC.md" in line for line in out)
    assert any(line.startswith("note:") for line in out)
    assert not any(line.startswith("plan ok") for line in out)


def test_main_render_writes_then_reports_unchanged(kit: Kit, capsys):
    kit.replace(".lw/milestones.toml", 'title = "Core"', 'title = "Other"', render=False)
    assert supervisor.main(["--project", str(kit.root), "plan", "render"]) == 0
    assert "changed" in capsys.readouterr().out
    assert supervisor.main(["--project", str(kit.root), "plan", "render"]) == 0
    assert "unchanged" in capsys.readouterr().out


def test_main_render_fails_without_markers(kit: Kit, capsys):
    kit.write("MILESTONES.md", "none\n")
    assert supervisor.main(["--project", str(kit.root), "plan", "render"]) == 1
    assert capsys.readouterr().err.startswith("lw plan render: ")
    assert kit.read("MILESTONES.md") == "none\n"
