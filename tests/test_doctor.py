"""Checks `lw doctor`: each check can produce each kind of line, and the exit status follows `missing`.

Every test builds a throwaway git repository with its own settings and calls
`doctor.examine`, or `supervisor.main` for the command line, then looks only at
the lines of the check it is about. The model servers are a stub HTTP server on
a free port, the Kata program is a script the test puts on the search path, and
no worker runs. The tests of the commands turn the sandbox off, so that they
run wherever the suite runs; the tests that need the sandbox itself try it once
and skip when it cannot start, which is the case inside another sandbox. The
one that expects the sandbox to hold also needs a directory outside the system
temporary directory, because the sandbox leaves that one writable.
"""

from __future__ import annotations

import http.server
import json
import os
import shutil
import subprocess
import tempfile
import threading
from collections.abc import Iterator
from pathlib import Path

import pytest

from lw import doctor, plan, sandbox, setup, supervisor

_STUB_MODEL = "m1"


def _git(cwd: Path, *args: str) -> None:
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@localhost", *args], cwd=cwd, capture_output=True, text=True, check=True)


def _repo(root: Path, settings: str = 'routes = ["jim"]\n') -> supervisor.Project:
    """Builds a git repository with one commit and the given `.lw/project.toml`, and loads it."""
    (root / ".lw").mkdir(parents=True)
    (root / ".lw" / "project.toml").write_text(settings)
    (root / ".lw" / ".gitignore").write_text("worktrees/\nrecords/\nlocks/\n")
    (root / "README.md").write_text("sample\n")
    _git(root, "init", "-q", "-b", "main")
    _git(root, "add", "-A")
    _git(root, "commit", "-q", "-m", "first")
    return supervisor.load_project(root)


@pytest.fixture
def project(tmp_path: Path) -> supervisor.Project:
    return _repo(tmp_path / "proj")


def _about(lines: list[str], word: str) -> list[str]:
    """Picks the lines of one check, which all name it right after the kind."""
    return [line for line in lines if line.split(": ", 1)[1].startswith(word)]


def _kind(line: str) -> str:
    return line.split(":", 1)[0]


@pytest.fixture
def no_sandbox(monkeypatch: pytest.MonkeyPatch) -> None:
    """Runs gate and regression commands without the sandbox, so that the test needs no sandbox."""
    monkeypatch.setattr(sandbox, "available", lambda: False)


def _sandbox_starts() -> bool:
    """Tries once whether a sandbox can be started here."""
    if not sandbox.available():
        return False
    return subprocess.run(sandbox.wrap(["true"], [], Path("/")), capture_output=True, check=False).returncode == 0


# ---- settings ----

def test_settings_that_load_are_ok(project):
    assert doctor.examine(project, quick=True)[0] == "ok: the settings load (template: none)"


def test_settings_that_do_not_load_are_missing(project):
    (project.lw / "project.toml").write_text("routes = [\n")
    lines = doctor.examine(project, quick=True)
    assert _kind(lines[0]) == "missing" and "do not load" in lines[0]


# ---- set-up ----

@pytest.fixture
def small_templates(tmp_path, monkeypatch):
    """Points the system's templates at a directory of one kind of project."""
    folder = tmp_path / "templates"
    folder.mkdir()
    (folder / "common.toml").write_text('routes = ["jim"]\n')
    (folder / "alpha.toml").write_text('template = "alpha"\n')
    (folder / "common.rules.md").write_text("- common\n")
    (folder / "alpha.rules.md").write_text("- alpha\n")
    monkeypatch.setattr(setup, "TEMPLATES_DIR", folder)
    return folder


def test_a_project_set_up_before_templates_gets_a_warning(project):
    (line,) = _about(doctor.examine(project, quick=True), "set-up")
    assert _kind(line) == "warn" and "before templates existed" in line


def test_template_copies_that_match_are_ok(project, small_templates):
    setup.sync(project.root, "alpha")
    (line,) = _about(doctor.examine(project, quick=True), "set-up")
    assert line == "ok: set-up: the three template copies match the system's template alpha"


def test_a_changed_system_template_or_edited_copy_gets_a_warning(project, small_templates):
    setup.sync(project.root, "alpha")
    (small_templates / "common.toml").write_text('routes = ["jim", "sonnet"]\n')
    (project.lw / "rules.template.md").write_text("edited by hand\n")
    (line,) = _about(doctor.examine(project, quick=True), "set-up")
    assert _kind(line) == "warn" and "template.common.toml, rules.template.md differ" in line and "run `lw sync`" in line


def test_a_missing_copy_or_unknown_template_gets_a_warning(project, small_templates):
    setup.sync(project.root, "alpha")
    (project.lw / "template.common.toml").unlink()
    (line,) = _about(doctor.examine(project, quick=True), "set-up")
    assert _kind(line) == "warn" and "template.common.toml" in line
    (project.lw / "template.toml").write_text('template = "gone"\n')
    (line,) = _about(doctor.examine(project, quick=True), "set-up")
    assert _kind(line) == "warn" and "not available" in line
    (project.lw / "template.toml").write_text("# no entry\n")
    (line,) = _about(doctor.examine(project, quick=True), "set-up")
    assert _kind(line) == "warn" and "names no template" in line
    (project.lw / "template.toml").write_text("x = [\n")
    (line,) = _about(doctor.examine(project, quick=True), "set-up")
    assert _kind(line) == "warn" and "lw sync" in line


# ---- rules ----

def test_rules_that_exist_are_ok(project):
    (project.lw / "rules.template.md").write_text("template rules\n")
    (project.root / "own.md").write_text("own rules\n")
    project.rules_file = "own.md"
    (line,) = _about(doctor.examine(project, quick=True), "rules")
    assert line.startswith("ok: rules: .lw/rules.template.md and own.md read, ")


def test_a_rules_file_that_does_not_exist_is_missing(project):
    project.rules_file = "absent.md"
    (line,) = _about(doctor.examine(project, quick=True), "rules")
    assert _kind(line) == "missing" and "absent.md" in line


def test_no_rules_text_at_all_gets_a_warning(project):
    (line,) = _about(doctor.examine(project, quick=True), "rules")
    assert _kind(line) == "warn"


# ---- sandbox ----

def test_a_missing_sandboxing_tool_is_missing(project, monkeypatch):
    monkeypatch.setattr(sandbox, "available", lambda: False)
    (line,) = _about(doctor.examine(project, quick=True), "sandbox")
    assert _kind(line) == "missing" and "not installed" in line


def test_a_sandbox_that_cannot_start_is_missing(project, monkeypatch):
    monkeypatch.setattr(sandbox, "available", lambda: True)
    monkeypatch.setattr(sandbox, "wrap", lambda cmd, *a, **k: ["sh", "-c", "echo 'bwrap: no namespace' >&2; exit 1"])
    (line,) = _about(doctor.examine(project, quick=True), "sandbox")
    assert _kind(line) == "missing" and "cannot start" in line and "no namespace" in line


def test_a_sandbox_that_lets_a_file_appear_is_missing_and_the_canary_is_removed(project, monkeypatch):
    # A wrapper that confines nothing: the command it runs can write anywhere.
    monkeypatch.setattr(sandbox, "available", lambda: True)
    monkeypatch.setattr(sandbox, "wrap", lambda cmd, *a, **k: list(cmd))
    (line,) = _about(doctor.examine(project, quick=True), "sandbox")
    assert _kind(line) == "missing" and "created a file" in line
    assert not (project.lw / "doctor-canary").exists()


@pytest.fixture
def outside_tmp() -> Iterator[Path]:
    """A directory in the working copy of this suite, which the sandbox does not leave writable."""
    base = Path(tempfile.mkdtemp(prefix=".doctor-", dir=Path(__file__).resolve().parent.parent))
    yield base
    shutil.rmtree(base, ignore_errors=True)


def test_a_sandbox_that_holds_is_ok(outside_tmp):
    if not _sandbox_starts():
        pytest.skip("a sandbox cannot be started here")
    if outside_tmp.is_relative_to("/tmp"):
        pytest.skip("the working copy is under /tmp, which the sandbox leaves writable")
    project = _repo(outside_tmp / "proj")
    (line,) = _about(doctor.examine(project, quick=True), "sandbox")
    assert _kind(line) == "ok", line
    assert not (project.lw / "doctor-canary").exists()


# ---- commands ----

_SETTINGS = 'routes = ["jim"]\nregression = {regression}\n[gates]\nacceptance = {gates}\n'


def _with(tmp_path: Path, regression: list[str], gates: list[str] | None = None) -> supervisor.Project:
    return _repo(tmp_path / "proj", _SETTINGS.format(regression=json.dumps(regression), gates=json.dumps(gates or [])))


def test_regression_commands_report_exit_and_failing_lines(tmp_path, no_sandbox):
    passing = "true"
    known = "echo 'FAILED t::a'; echo 'FAILED t::b'; exit 1"
    project = _with(tmp_path, [passing, known])
    lines = _about(doctor.examine(project), "regression")
    assert lines == [f"ok: regression `{passing}`: exit 0, 0 failing lines", f"ok: regression `{known}`: exit 1, 2 failing lines"]


def test_a_failing_regression_command_without_a_matching_line_is_missing(tmp_path, no_sandbox):
    project = _with(tmp_path, ["echo 'something broke'; exit 3"])
    (line,) = _about(doctor.examine(project), "regression")
    assert _kind(line) == "missing" and "exits 3" in line and "fail_line" in line
    # Nothing was recorded, so the command is measured again once it is put right.
    assert not list((project.lw / "records").glob("baseline-*.json"))


def test_a_baseline_that_lacks_a_command_gets_a_warning_and_no_command_gets_one(tmp_path, no_sandbox):
    project = _with(tmp_path, ["true"])
    doctor.examine(project)
    project.regression = ["true", "echo new"]
    lines = _about(doctor.examine(project), "regression")
    assert [_kind(line) for line in lines] == ["ok", "warn"] and "does not hold it" in lines[1]
    project.regression = []
    (line,) = _about(doctor.examine(project), "regression")
    assert _kind(line) == "warn"


def test_gate_commands_run_once_and_warn_when_they_fail(tmp_path, no_sandbox):
    project = _with(tmp_path, [], ["true", "echo 'lint says no'; exit 2"])
    lines = _about(doctor.examine(project), "gate")
    assert lines[0] == "ok: gate `true`: exit 0"
    assert _kind(lines[1]) == "warn" and "exit 2" in lines[1] and "lint says no" in lines[1]
    # The working copy made for the gates is gone again.
    assert not list((project.lw / "worktrees").glob("*"))


def test_no_gate_command_is_ok(tmp_path, no_sandbox):
    (line,) = _about(doctor.examine(_with(tmp_path, [])), "gates")
    assert _kind(line) == "ok"


def test_quick_skips_the_commands_and_measures_nothing(tmp_path, no_sandbox):
    project = _with(tmp_path, ["false"], ["false"])
    lines = doctor.examine(project, quick=True)
    assert _about(lines, "commands") == ["ok: commands: not run (--quick)"]
    assert not _about(lines, "regression") and not _about(lines, "gate")
    assert not (project.lw / "records").exists()


# ---- routes ----

class _Stub(http.server.BaseHTTPRequestHandler):
    """Answers the two requests a route check makes, from the class attributes the test sets."""

    models: list[dict] = []
    defaults: dict | None = None

    def do_GET(self) -> None:
        if self.path == "/v1/models":
            body = {"data": self.models}
        elif self.path == "/settings" and self.defaults is not None:
            body = {"defaults": self.defaults}
        else:
            self.send_error(404)
            return
        data = json.dumps(body).encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *args: object) -> None:
        pass


@pytest.fixture
def server() -> Iterator[str]:
    """A stub model server on a free port that lists the model as loaded and shares one default."""
    _Stub.models = [{"id": _STUB_MODEL, "status": {"value": "loaded"}}]
    _Stub.defaults = {"temperature": 0.6}
    httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _Stub)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{httpd.server_address[1]}"
    httpd.shutdown()
    httpd.server_close()


def _routed(tmp_path: Path, routes: list[str], url: str, expect: str = "{ temperature = 0.6 }") -> supervisor.Project:
    return _repo(
        tmp_path / "proj",
        f'routes = {json.dumps(routes)}\n[local]\nbase_url = "{url}"\nmodel = "{_STUB_MODEL}"\nexpect = {expect}\n'
        f'[models.fast]\nbase_url = "{url}"\nmodel = "other"\n[fake_routes]\nstub = ["true"]\n',
    )


def test_routes_name_what_is_not_checked_and_check_a_model_server(tmp_path, server):
    project = _routed(tmp_path, ["local", "orchestrator", "sonnet", "stub", "jim"], server)
    lines = _about(doctor.examine(project, quick=True), "route")
    assert lines[0] == f"ok: route local: {_STUB_MODEL} is loaded at {server}; its settings are as expected"
    assert lines[1:] == [
        "ok: route orchestrator: a hand-off, not checked",
        "ok: route sonnet: a Claude model, not checked",
        "ok: route stub: a stand-in worker, not checked",
        "ok: route jim: a hand-off, not checked",
    ]


def test_a_first_route_whose_settings_differ_is_missing_and_a_later_one_is_a_warning(tmp_path, server):
    project = _routed(tmp_path, ["local"], server, expect="{ temperature = 0.1 }")
    (line,) = _about(doctor.examine(project, quick=True), "route")
    assert _kind(line) == "missing" and "temperature is 0.6, expected 0.1" in line
    project = _routed(tmp_path / "second", ["jim", "local"], server, expect="{ temperature = 0.1 }")
    assert [_kind(line) for line in _about(doctor.examine(project, quick=True), "route")] == ["ok", "warn"]


def test_a_model_that_is_not_loaded_or_not_listed_is_unusable(tmp_path, server):
    _Stub.models = [{"id": _STUB_MODEL, "status": {"value": "unloaded"}}]
    project = _routed(tmp_path, ["local", "fast"], server)
    first, second = _about(doctor.examine(project, quick=True), "route")
    assert _kind(first) == "missing" and "unloaded" in first
    assert _kind(second) == "warn" and "other is not listed" in second


def test_a_server_that_does_not_answer_is_unusable(tmp_path):
    project = _routed(tmp_path, ["local"], "http://127.0.0.1:1")
    (line,) = _about(doctor.examine(project, quick=True), "route")
    assert _kind(line) == "missing" and "no answer" in line


def test_a_route_without_expected_settings_needs_no_settings_endpoint(tmp_path, server):
    _Stub.defaults = None
    project = _routed(tmp_path, ["local"], server, expect="{}")
    (line,) = _about(doctor.examine(project, quick=True), "route")
    assert line == f"ok: route local: {_STUB_MODEL} is loaded at {server}"


def test_an_unknown_route_and_an_empty_order_are_reported(tmp_path, server):
    project = _routed(tmp_path, ["nonesuch"], server)
    (line,) = _about(doctor.examine(project, quick=True), "route")
    assert _kind(line) == "missing" and "unknown route" in line
    project.routes = []
    (line,) = _about(doctor.examine(project, quick=True), "routes")
    assert _kind(line) == "warn"


# ---- tracker ----

def _kata(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, script: str) -> supervisor.Project:
    """Builds a project that uses the Kata tracker and puts a stand-in `kata` program first on the search path."""
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    program = bin_dir / "kata"
    program.write_text(f"#!/bin/sh\n{script}\n")
    program.chmod(0o755)
    monkeypatch.setenv("PATH", f"{bin_dir}:{os.environ['PATH']}")
    return _repo(tmp_path / "proj", f'routes = ["jim"]\ntracker = "kata"\n[kata]\nhome = "{tmp_path}/kata-home"\nproject = "p"\n')


def test_the_files_tracker_is_ok(project):
    assert _about(doctor.examine(project, quick=True), "tracker") == ["ok: tracker: files"]


def test_the_kata_tracker_is_ok_when_it_lists_tickets(tmp_path, monkeypatch):
    project = _kata(tmp_path, monkeypatch, "echo '{\"issues\": [{\"id\": 1}, {\"id\": 2}]}'")
    assert _about(doctor.examine(project, quick=True), "tracker") == ["ok: tracker: kata lists 2 tickets"]


def test_the_kata_tracker_is_missing_when_it_cannot_list_tickets(tmp_path, monkeypatch):
    project = _kata(tmp_path, monkeypatch, "echo 'project p is not registered' >&2; exit 4")
    (line,) = _about(doctor.examine(project, quick=True), "tracker")
    assert _kind(line) == "missing" and "not registered" in line


def test_the_kata_tracker_is_missing_when_the_program_is_absent_or_the_settings_are_wrong(tmp_path, monkeypatch):
    project = _kata(tmp_path, monkeypatch, "true")
    real = shutil.which
    monkeypatch.setattr(shutil, "which", lambda name, *a, **k: None if name == "kata" else real(name, *a, **k))
    (line,) = _about(doctor.examine(project, quick=True), "tracker")
    assert _kind(line) == "missing" and "not installed" in line
    project.kata = {}
    (line,) = _about(doctor.examine(project, quick=True), "tracker")
    assert _kind(line) == "missing" and "needs `home` and `project`" in line
    project.tracker = "jira"
    (line,) = _about(doctor.examine(project, quick=True), "tracker")
    assert _kind(line) == "missing" and "unknown tracker" in line


# ---- plan ----

def test_a_project_without_plan_files_says_so(project):
    assert "ok: no plan files" in doctor.examine(project, quick=True)


def _write_plan(root: Path) -> None:
    (root / "SPEC.md").write_text("# Spec\n\nRule: the supervisor never edits the spec.\n")
    (root / "DECISIONS.md").write_text("# Decisions\n")
    (root / "MILESTONES.md").write_text("# Milestones\n\n<!-- lw:milestones begin -->\n<!-- lw:milestones end -->\n")
    (root / ".lw" / "requirements.toml").write_text('spec = "SPEC.md"\n[[requirement]]\nid = "R-1"\ntext = "the supervisor never edits the spec"\n')
    (root / ".lw" / "milestones.toml").write_text(
        'decisions = "DECISIONS.md"\ndocument = "MILESTONES.md"\n[[milestone]]\nid = "M1"\ntitle = "Scaffold"\nstate = "current"\n'
        'exit = ["a passes"]\nrequirements = ["R-1"]\n'
    )
    plan.render(root, root / ".lw")
    _git(root, "add", "-A")
    _git(root, "commit", "-q", "-m", "plan")


def test_a_sound_plan_is_ok_and_a_faulty_one_gets_a_warning(project):
    _write_plan(project.root)
    assert plan.check(project.root, project.lw)[0] == []
    assert "ok: plan: no findings" in doctor.examine(project, quick=True)
    (project.lw / "requirements.toml").write_text('[[requirement]]\nid = "R-1"\ntext = "words that are not in the spec"\n')
    (line,) = _about(doctor.examine(project, quick=True), "plan")
    assert _kind(line) == "warn" and "findings" in line


# ---- the command ----

def test_the_command_prints_the_lines_and_exits_one_for_missing(tmp_path, capsys, no_sandbox):
    project = _repo(tmp_path / "proj", 'routes = ["jim"]\n')
    where = ["--project", str(project.root)]
    # The sandbox is off in this test, so the sandbox line is missing.
    assert supervisor.main([*where, "doctor", "--quick"]) == 1
    out = capsys.readouterr().out.splitlines()
    assert out and all(line.split(":", 1)[0] in ("ok", "warn", "missing") for line in out)
    assert any(line.startswith("missing: sandbox") for line in out)


def test_the_command_exits_zero_when_nothing_is_missing(tmp_path, monkeypatch, capsys):
    project = _repo(tmp_path / "proj", 'routes = ["jim"]\n')
    monkeypatch.setattr(doctor, "_sandbox", lambda p: ["ok: sandbox: stubbed"])
    assert supervisor.main(["--project", str(project.root), "doctor", "--quick"]) == 0
    out = capsys.readouterr().out
    assert "warn:" in out and "missing:" not in out


def test_the_command_reports_settings_that_do_not_load(tmp_path, capsys):
    project = _repo(tmp_path / "proj")
    (project.lw / "project.toml").write_text("routes = [\n")
    assert supervisor.main(["--project", str(project.root), "doctor"]) == 1
    assert capsys.readouterr().out.startswith("missing: the settings do not load")
