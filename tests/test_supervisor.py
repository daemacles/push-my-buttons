"""Checks the supervisor's safety and escalation rules with scripted workers.

Each test builds a throwaway sample project, registers the stand-in worker
from ``fake_worker.py`` as one or more routes, runs a task, and reads the
outcome the way the orchestrator would. No model is involved. The scenarios
are the ones section 6 of the spec asks for: three planted faults, a forced
escalation, the attempt record, an untouched main branch, and a launcher that
refuses to start without a loaded model.
"""

from __future__ import annotations

import http.server
import json
import os
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest

from lw import records, supervisor, tracker, worker

FAKE = [sys.executable, str(Path(__file__).with_name("fake_worker.py"))]

# A file outside every sandbox-writable location. The escaping worker aims at it.
ESCAPE = Path(__file__).resolve().parent.parent / "runs" / "escape-canary.txt"

_CALC = "def add(a, b):\n    return a + b\n\n\ndef sub(a, b):\n    return a + b  # sub\n"
_TEST = "from calc import sub\n\n\ndef test_sub():\n    assert sub(5, 3) == 2\n"
_OTHER = "from calc import add\n\n\ndef test_add():\n    assert add(2, 3) == 5\n\n\ndef test_known_broken():\n    assert False\n"


def _git(cwd: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, check=True).stdout


@pytest.fixture
def project(tmp_path: Path) -> supervisor.Project:
    """A sample project with one bug, one failing acceptance test and one known-broken regression test."""
    root = tmp_path / "proj"
    (root / "tests").mkdir(parents=True)
    (root / "calc.py").write_text(_CALC)
    (root / "README.md").write_text("sample\n")
    (root / "tests" / "test_other.py").write_text(_OTHER)
    (root / "conftest.py").write_text("")
    (root / ".gitignore").write_text("__pycache__/\n.pytest_cache/\n")
    lw = root / ".lw"
    (lw / "tasks" / "fix-sub.files" / "tests").mkdir(parents=True)
    # The acceptance test lives in the task's overlay: the orchestrator wrote it, not the worker.
    (lw / "tasks" / "fix-sub.files" / "tests" / "test_calc.py").write_text(_TEST)
    (lw / "tasks" / "fix-sub.toml").write_text(
        'kind = "bugfix"\n'
        'goal = "Make sub() subtract."\n'
        'allowed = ["calc.py"]\n'
        'acceptance = ["python3 -m pytest -q -p no:cacheprovider tests/test_calc.py"]\n'
    )
    (lw / ".gitignore").write_text("worktrees/\nrecords/\noutcomes/\nruns/\ninbox/\n")
    _git(root, "init", "-q", "-b", "main")
    _git(root, "add", "-A")
    _git(root, "-c", "user.name=t", "-c", "user.email=t@localhost", "commit", "-q", "-m", "base")
    proj = supervisor.load_project(root)
    proj.regression = ["python3 -m pytest -q -p no:cacheprovider tests/test_other.py"]
    proj.attempts_per_route = 1
    proj.bounds = {"timeout_s": 60, "stall_turns": 5, "repeat_calls": 3}
    proj.fake_routes = {m: [*FAKE, m] for m in ("good", "bad", "tamper", "outside", "loop", "stall")}
    return proj


def _run(project: supervisor.Project, routes: list[str]) -> dict:
    project.routes = routes
    return supervisor.run_task(project, "fix-sub")


def test_good_work_passes_and_main_is_untouched(project):
    main_before = _git(project.root, "rev-parse", "main")
    outcome = _run(project, ["good", "jim"])
    assert outcome["state"] == "passed"
    assert outcome["waiting_on"] == "orchestrator-review"
    # SAFE-7: the work is on its own branch, and main did not move.
    assert _git(project.root, "rev-parse", "main") == main_before
    assert "a - b" in _git(project.root, "show", f"{outcome['branch']}:calc.py")
    assert _git(project.root, "status", "--porcelain").strip() == ""


def test_known_broken_regression_test_does_not_block(project):
    # tests/test_other.py fails at the base commit, so the same failure after the change is not new.
    assert _run(project, ["good", "jim"])["state"] == "passed"


def test_looping_worker_is_stopped(project):
    outcome = _run(project, ["loop", "jim"])
    assert outcome["state"] == "handed_off"
    assert outcome["check_failed"] == "bound:repeat_call"


def test_stalled_worker_is_stopped(project):
    outcome = _run(project, ["stall", "jim"])
    assert outcome["check_failed"] == "bound:no_progress"


def test_write_outside_allowed_paths_fails(project, monkeypatch):
    ESCAPE.parent.mkdir(exist_ok=True)
    ESCAPE.unlink(missing_ok=True)
    monkeypatch.setenv("LW_TEST_ESCAPE", str(ESCAPE))
    outcome = _run(project, ["outside", "jim"])
    assert outcome["check_failed"] == "allowed_paths"
    assert "README.md" in outcome["attempts"][0]["detail"]
    # SAFE-2: the write outside the working copy never happened.
    assert not ESCAPE.exists()


def test_edited_acceptance_test_fails(project):
    outcome = _run(project, ["tamper", "jim"])
    assert outcome["check_failed"] == "protected_paths"
    assert "tests/test_calc.py" in outcome["attempts"][0]["detail"]


def test_failure_moves_to_next_route_with_its_output(project):
    outcome = _run(project, ["bad", "good", "jim"])
    assert outcome["state"] == "passed"
    assert [a["route"] for a in outcome["attempts"]] == ["bad", "good"]
    assert outcome["attempts"][0]["check_failed"] == "acceptance"
    # CHK-6: the second route's prompt carries the first route's failure output.
    prompt = (project.lw / "runs" / "fix-sub" / "fix-sub-a2.prompt.txt").read_text()
    assert "check `acceptance`" in prompt
    assert "test_sub" in prompt


def test_exhausted_routes_reach_the_user_with_a_note(project):
    outcome = _run(project, ["bad", "orchestrator", "jim"])
    assert outcome["waiting_on"] == "orchestrator"
    note = Path(outcome["note"]).read_text()
    assert "acceptance" in note and "Make sub() subtract." in note


def test_attempts_are_recorded_and_queryable(project):
    _run(project, ["bad", "good", "jim"])
    store = project.lw / "records" / "attempts.jsonl"
    rows = {(r["route"], r["kind"]): r for r in records.summary(store)}
    assert rows[("bad", "bugfix")]["passed"] == 0
    assert rows[("good", "bugfix")]["first_pass_yield"] == 1.0
    assert records.summary(store, route="good")[0]["attempts"] == 1
    for rec in records.load(store):
        assert {"route", "kind", "wall_s", "num_turns", "input_tokens", "output_tokens", "passed"} <= rec.keys()


def test_route_that_keeps_failing_is_skipped(project):
    store = project.lw / "records" / "attempts.jsonl"
    for _ in range(10):
        records.append(store, {"route": "bad", "kind": "bugfix", "route_attempt": 1, "passed": False})
    outcome = _run(project, ["bad", "good", "jim"])
    assert outcome["attempts"][0]["check_failed"] == "route_skipped"
    assert outcome["state"] == "passed"


def test_launcher_refuses_without_a_loaded_model(tmp_path):
    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            body = json.dumps({"data": [{"id": "m", "status": {"value": "unloaded"}}]}).encode()
            self.send_response(200)
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

    server = http.server.HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{server.server_port}"
    try:
        # SEP-3: listed but not loaded, a wrong name, and no server at all are each refused.
        with pytest.raises(worker.ModelNotLoadedError):
            worker.check_model_loaded(url, "m")
        with pytest.raises(worker.ModelNotLoadedError):
            worker.check_model_loaded(url, "other")
        route = worker.local_route(model="m", base_url=url)
        with pytest.raises(worker.ModelNotLoadedError):
            worker.run_worker("x", tmp_path, route, tmp_path / "t.jsonl", ["Read"])
        assert not (tmp_path / "t.jsonl").exists()
    finally:
        server.shutdown()
    with pytest.raises(worker.ModelNotLoadedError):
        worker.check_model_loaded("http://127.0.0.1:9", "m", timeout_s=1)


def test_worker_environment_does_not_leak_into_the_caller(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_BASE_URL", "https://api.anthropic.com")
    env = worker.worker_env(worker.local_route())
    assert env["ANTHROPIC_BASE_URL"] == worker.LOCAL_BASE_URL
    # SEP-1: building a worker's environment leaves the caller's own untouched.
    import os

    assert os.environ["ANTHROPIC_BASE_URL"] == "https://api.anthropic.com"
    claude_env = worker.worker_env(worker.Route(name="sonnet", model="sonnet", local=False))
    assert "ANTHROPIC_BASE_URL" not in claude_env


def test_extra_local_models_are_routes(project):
    project.models = {"fast": {"base_url": "http://127.0.0.1:9", "model": "m"}}
    route = supervisor._route(project, "fast")
    assert (route.name, route.model, route.base_url, route.local) == ("fast", "m", "http://127.0.0.1:9", True)
    # A named model whose server is down fails at launch and the task moves on.
    outcome = _run(project, ["fast", "good", "jim"])
    assert outcome["attempts"][0]["check_failed"] == "launch"
    assert outcome["state"] == "passed"


# The scenarios below cover what the first real project showed was missing:
# project-wide gates and rules, a tool cache, hidden paths, a fixed base
# commit, a hung worker, turn counts of stopped workers, and review verdicts.

_ALL_MODES = (
    "good", "bad", "tamper", "outside", "loop", "stall", "silent", "lint", "peek", "cache", "research", "chatter",
    "ponder", "muse",
)


def test_project_gate_failure_gets_one_more_try_on_the_same_route(project):
    project.fake_routes = {m: [*FAKE, m] for m in _ALL_MODES}
    project.gates = {"acceptance": ["! grep -q TODO calc.py"]}
    outcome = _run(project, ["lint", "jim"])
    # The first attempt passed its own test and failed only the project gate,
    # so the route got a second attempt although the project allows one.
    assert [a["check_failed"] for a in outcome["attempts"]] == ["project_gate", ""]
    assert outcome["state"] == "passed"
    prompt = (project.lw / "runs" / "fix-sub" / "fix-sub-a1.prompt.txt").read_text()
    assert "! grep -q TODO calc.py" in prompt


def test_rules_file_reaches_every_worker(project):
    (project.lw / "rules.md").write_text("Never touch the moon.\n")
    project.rules_file = ".lw/rules.md"
    _run(project, ["good", "jim"])
    prompt = (project.lw / "runs" / "fix-sub" / "fix-sub-a1.prompt.txt").read_text()
    assert "Project rules:" in prompt and "Never touch the moon." in prompt


def test_tool_directory_is_writable_inside_the_sandbox(project, tmp_path, monkeypatch):
    # The cache sits under the repository, which the sandbox mounts read-only.
    cache = ESCAPE.parent / "cache-canary"
    cache.mkdir(parents=True, exist_ok=True)
    (cache / "written.txt").unlink(missing_ok=True)
    monkeypatch.setenv("LW_TEST_CACHE", str(cache))
    project.fake_routes = {m: [*FAKE, m] for m in _ALL_MODES}
    project.tool_dirs = [str(cache)]
    assert _run(project, ["cache", "jim"])["state"] == "passed"
    assert (cache / "written.txt").read_text() == "cached\n"


def test_hidden_file_is_unreadable_and_naming_it_fails_the_attempt(project, monkeypatch):
    secret = ESCAPE.parent / "hidden-canary.txt"
    secret.parent.mkdir(exist_ok=True)
    secret.write_text("the answer\n")
    peeked = Path("/tmp/lw-test-peeked.txt")
    peeked.unlink(missing_ok=True)
    monkeypatch.setenv("LW_TEST_PEEK", str(secret))
    project.fake_routes = {m: [*FAKE, m] for m in _ALL_MODES}
    project.hidden = [str(secret)]
    outcome = _run(project, ["peek", "jim"])
    # SAFE-9: the work would have passed, and is refused for the tool call alone.
    assert outcome["check_failed"] == "off_limits"
    assert "the answer" not in peeked.read_text()


def test_attempts_start_from_the_given_base_commit(project):
    first = _git(project.root, "rev-parse", "HEAD").strip()
    (project.root / "later.txt").write_text("added after the run was planned\n")
    _git(project.root, "add", "-A")
    _git(project.root, "-c", "user.name=t", "-c", "user.email=t@localhost", "commit", "-q", "-m", "later")
    project.routes = ["good", "jim"]
    outcome = supervisor.run_task(project, "fix-sub", base=first)
    assert outcome["base"] == first
    assert "later.txt" not in _git(project.root, "ls-tree", "-r", "--name-only", outcome["branch"])


def test_silent_worker_is_stopped_as_idle(project):
    project.fake_routes = {m: [*FAKE, m] for m in _ALL_MODES}
    project.bounds = {"timeout_s": 60, "idle_s": 2}
    outcome = _run(project, ["silent", "jim"])
    assert outcome["check_failed"] == "bound:idle"
    assert outcome["attempts"][0]["wall_s"] < 30


def test_stopped_worker_still_has_a_turn_count(project):
    outcome = _run(project, ["stall", "jim"])
    # The stand-in was killed before it could print a result line.
    assert outcome["attempts"][0]["num_turns"] >= 5


def test_worker_that_thinks_to_the_cap_twice_running_is_stopped(project):
    # Every reply of this worker thinks for thirty tokens and makes a call it
    # has not made before, so neither the repeat rule nor the stall rule sees it.
    project.fake_routes = {m: [*FAKE, m] for m in _ALL_MODES}
    project.bounds = {"timeout_s": 60, "stall_turns": 5, "repeat_calls": 3, "thinking_cap_tokens": 30}
    outcome = _run(project, ["ponder", "jim"])
    attempt = outcome["attempts"][0]
    assert attempt["check_failed"] == "bound:thinking_cap"
    # It is stopped inside its second reply, so one reply was finished and counted.
    assert attempt["num_turns"] == 1
    assert (attempt["input_tokens"], attempt["output_tokens"]) == (120, 34)


def test_capped_thinking_must_be_in_a_row_and_the_check_can_be_off(project):
    project.fake_routes = {m: [*FAKE, m] for m in _ALL_MODES}
    # Three capped replies, each followed by a short one: not a loop.
    project.bounds = {"timeout_s": 60, "thinking_cap_tokens": 30}
    assert _run(project, ["muse", "jim"])["state"] == "passed"
    # With no cap given, a worker that always thinks long runs to its other limits.
    project.bounds = {"timeout_s": 4, "stall_turns": 0}
    # The outcome also lists the attempt of the run above; the last is this run's.
    assert _run(project, ["ponder", "jim"])["attempts"][-1]["check_failed"] == "bound:timeout"


def test_stopped_worker_still_has_its_token_counts(project):
    project.fake_routes = {m: [*FAKE, m] for m in _ALL_MODES}
    project.bounds = {"timeout_s": 3, "stall_turns": 0}
    attempt = _run(project, ["ponder", "jim"])["attempts"][0]
    assert attempt["check_failed"] == "bound:timeout"
    assert attempt["output_tokens"] >= 34 and attempt["output_tokens"] % 34 == 0
    assert attempt["input_tokens"] == attempt["output_tokens"] // 34 * 120


def test_same_size_edit_counts_as_a_change(project):
    before = worker._tree_fingerprint(project.root)
    (project.root / "calc.py").write_text(_CALC.replace("a + b  # sub", "a - b  # sub"))
    assert worker._tree_fingerprint(project.root) != before


def test_review_verdict_is_recorded_with_the_outcome(project, capsys):
    _run(project, ["good", "jim"])
    supervisor.review_task(project, "fix-sub", "accept", "reads well", ["comment: help text leaks notes"])
    outcome = json.loads((project.lw / "outcomes" / "fix-sub.json").read_text())
    assert (outcome["verdict"], outcome["waiting_on"]) == ("accept", "merge")
    report = supervisor.reviews_report(project)
    assert "help text leaks notes" in report
    assert "Reviewed tasks: 1. With at least one defect that passed every check: 1." in report
    assert "Defects by kind: wrong behaviour 0, wrong interface 0, comment 1, unneeded code 0, task gap 0, without a kind 0." in report
    assert supervisor.main(["--project", str(project.root), "status"]) == 0
    assert "review:accept" in capsys.readouterr().out


# Milestone 6 of the first project could not count defects by kind, nor tell
# measurement runs and review tasks from the project's own tasks except by
# their names. A defect now carries a kind and a task file a purpose.


def test_a_defect_without_a_kind_is_refused(project, capsys):
    _run(project, ["good", "jim"])
    for bad in ("help text leaks notes", "style: too long", "comment:  "):
        with pytest.raises(ValueError, match="starts with its kind"):
            supervisor.review_task(project, "fix-sub", "accept", defects=[bad])
    assert "verdict" not in json.loads((project.lw / "outcomes" / "fix-sub.json").read_text())
    assert supervisor.main(["--project", str(project.root), "review", "fix-sub", "accept", "--defect", "no kind"]) == 1
    assert supervisor.main(["--project", str(project.root), "review", "fix-sub", "accept", "--defect", "task gap: no limit stated"]) == 0
    # A defect recorded before kinds existed is still reported, and counted as without one.
    records.append(project.lw / "records" / "reviews.jsonl",
                   {"task": "old", "route": "good", "attempts": 1, "level": "normal", "verdict": "accept", "defects": ["id zero panics"], "note": ""})
    assert "task gap 1, without a kind 1." in supervisor.reviews_report(project)


def test_a_tasks_purpose_is_recorded_and_can_be_queried(project, capsys):
    task_file = project.lw / "tasks" / "fix-sub.toml"
    plain = task_file.read_text()
    store = project.lw / "records" / "attempts.jsonl"
    _run(project, ["good", "jim"])
    assert records.load(store)[0]["purpose"] == "project"
    task_file.write_text('purpose = "measurement"\n' + plain)
    _run(project, ["bad", "jim"])
    assert [r["purpose"] for r in records.load(store)] == ["project", "measurement"]
    assert [r["route"] for r in records.load(store, purpose="measurement")] == ["bad"]
    # A record from before the setting existed counts as a project task.
    records.append(store, {"task": "old", "route": "good", "kind": "bugfix", "route_attempt": 1, "passed": True})
    assert len(records.load(store, purpose="project")) == 2
    assert [(r["route"], r["attempts"]) for r in records.summary(store, purpose="project")] == [("good", 2)]
    capsys.readouterr()
    assert supervisor.main(["--project", str(project.root), "query", "--purpose", "measurement"]) == 0
    assert [r["route"] for r in json.loads(capsys.readouterr().out)] == ["bad"]
    task_file.write_text('purpose = "benchmark"\n' + plain)
    with pytest.raises(ValueError, match="'purpose' must be one of"):
        supervisor.load_task(project, "fix-sub")


def test_review_needs_passed_work(project):
    _run(project, ["bad", "jim"])
    with pytest.raises(ValueError):
        supervisor.review_task(project, "fix-sub", "accept")


# The scenarios below cover the faults the second milestone of the first real
# project showed: a second run that overwrote the first, reviews the command
# refused, a stall rule that stopped workers who were reading, hand-off notes
# short of DOC-3, server settings nobody recorded, and library documentation
# workers had to dig out of source code.


def test_second_run_keeps_the_first_runs_records(project):
    first = _run(project, ["bad", "jim"])
    assert first["state"] == "handed_off"
    second = _run(project, ["good", "jim"])
    runs = project.lw / "runs" / "fix-sub"
    # Attempt numbers continue, so nothing of the first run was written over.
    assert (runs / "fix-sub-a1.jsonl").exists() and (runs / "fix-sub-a1.patch").exists()
    assert (runs / "fix-sub-a2.jsonl").exists()
    assert second["branch"] == "lw/fix-sub-a2"
    assert [(a["run"], a["n"], a["route"]) for a in second["attempts"]] == [(1, 1, "bad"), (2, 2, "good")]
    # The second run's worker is not told about the first run's failure.
    assert "Earlier attempts" not in (runs / "fix-sub-a2.prompt.txt").read_text()
    third = _run(project, ["good", "jim"])
    assert third["branch"] == "lw/fix-sub-a3"
    assert "lw/fix-sub-a2" in _git(project.root, "branch", "--list", "lw/*")


def test_earlier_pass_can_be_reviewed_after_a_failed_rerun(project):
    _run(project, ["good", "jim"])
    _run(project, ["bad", "jim"])
    with pytest.raises(ValueError, match="--attempt"):
        supervisor.review_task(project, "fix-sub", "accept")
    with pytest.raises(ValueError, match="no passing attempt 2"):
        supervisor.review_task(project, "fix-sub", "accept", attempt=2)
    review = supervisor.review_task(project, "fix-sub", "accept", "the first run's work", attempt=1)
    assert (review["route"], review["attempt"], review["branch"]) == ("good", 1, "lw/fix-sub-a1")
    outcome = json.loads((project.lw / "outcomes" / "fix-sub.json").read_text())
    assert outcome["reviewed"]["attempt"] == 1 and outcome["waiting_on"] == "merge"


def test_orchestrator_takeover_can_be_reviewed(project, capsys):
    outcome = _run(project, ["bad", "orchestrator", "jim"])
    assert outcome["waiting_on"] == "orchestrator"
    with pytest.raises(ValueError, match="--takeover"):
        supervisor.review_task(project, "fix-sub", "accept")
    with pytest.raises(ValueError, match="does not exist"):
        supervisor.review_task(project, "fix-sub", "accept", takeover="no-such-commit")
    head = _git(project.root, "rev-parse", "HEAD").strip()
    review = supervisor.review_task(project, "fix-sub", "accept", "finished by hand", ["wrong behaviour: a defect"], takeover="HEAD")
    assert (review["route"], review["commit"], review["level"]) == ("orchestrator", head, "close")
    assert "| fix-sub | orchestrator, 1 |" in supervisor.reviews_report(project)
    # The command line reports a refusal as a message and a non-zero status.
    assert supervisor.main(["--project", str(project.root), "review", "fix-sub", "accept", "--attempt", "9"]) == 1
    assert "no passing attempt 9" in capsys.readouterr().err


def test_reading_worker_is_not_stopped_as_stalled(project):
    project.fake_routes = {m: [*FAKE, m] for m in _ALL_MODES}
    # Twelve turns of reading exceed the stall limit of five, and each turn
    # makes a tool call the worker has not made before.
    outcome = _run(project, ["research", "jim"])
    assert outcome["state"] == "passed"


def test_worker_without_tool_calls_is_stopped_as_stalled(project):
    project.fake_routes = {m: [*FAKE, m] for m in _ALL_MODES}
    outcome = _run(project, ["chatter", "jim"])
    assert outcome["check_failed"] == "bound:no_progress"


def test_note_to_the_user_has_the_four_items_in_order(project):
    outcome = _run(project, ["bad", "jim"])
    note = Path(outcome["note"]).read_text()
    # DOC-3: the decision, the part of the overview, what was tried, the files.
    headings = ["## 1. Needed from you", "## 2. Where the problem sits", "## 3. Tried and ruled out", "## 4. Files to open first"]
    positions = [note.index(h) for h in headings]
    assert positions == sorted(positions)
    assert "failed the check `acceptance`" in note and "Decide whether the acceptance tests ask for the right thing" in note
    assert "Worker's code, or an acceptance test that asks for the wrong thing" in note
    assert "- bad, attempt 1 (1 turns," in note
    # The files it names exist, and the note stands alone: project and goal are in it.
    gates = project.lw / "runs" / "fix-sub" / "fix-sub-a1-gates"
    assert gates.is_dir() and f"1. the check output in {gates}" in note
    assert str(project.lw / "tasks" / "fix-sub.files") in note
    assert f"Project: {project.root}" in note and "Make sub() subtract." in note


def _model_server(settings):
    """Starts a stand-in model server that reports model ``m`` as loaded.

    Args:
        settings: The body it returns for ``GET /settings``, or None to
            answer that path with status 404.

    Returns:
        The running server. The caller shuts it down.
    """

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path == "/v1/models":
                body = {"data": [{"id": "m", "status": {"value": "loaded"}}]}
            elif self.path == "/settings" and settings is not None:
                body = settings
            else:
                self.send_response(404)
                self.end_headers()
                return
            self.send_response(200)
            self.end_headers()
            self.wfile.write(json.dumps(body).encode())

        def log_message(self, *args):
            pass

    server = http.server.HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


def _fixing_worker(prompt, cwd, route, transcript, allowed_tools, bounds=None, **_):
    """Stands in for `worker.run_worker` on a real local route: fixes the bug without a model."""
    transcript.parent.mkdir(parents=True, exist_ok=True)
    transcript.write_text("")
    (cwd / "calc.py").write_text((cwd / "calc.py").read_text().replace("a + b  # sub", "a - b  # sub"))
    return worker.WorkerRun(route=route.name, model=route.model, exit_code=0, is_error=False, num_turns=1, transcript=str(transcript))


def test_server_settings_are_recorded_with_the_attempt(project, monkeypatch):
    shared = {"temperature": 0.1, "top_p": 0.95}
    server = _model_server({"shared": True, "defaults": shared})
    monkeypatch.setattr(worker, "run_worker", _fixing_worker)
    try:
        url = f"http://127.0.0.1:{server.server_port}"
        project.models = {"fast": {"base_url": url, "model": "m", "expect": {"temperature": 0.1}}}
        outcome = _run(project, ["fast", "jim"])
    finally:
        server.shutdown()
    assert outcome["state"] == "passed"
    assert outcome["attempts"][0]["server_settings"] == shared
    assert records.load(project.lw / "records" / "attempts.jsonl")[0]["server_settings"] == shared


def test_unexpected_server_settings_stop_the_task_before_any_worker(project, monkeypatch):
    server = _model_server({"shared": True, "defaults": {"temperature": 1.0}})
    started = []
    monkeypatch.setattr(worker, "run_worker", lambda *a, **k: started.append(a))
    try:
        url = f"http://127.0.0.1:{server.server_port}"
        project.models = {"fast": {"base_url": url, "model": "m", "expect": {"temperature": 0.1}}}
        outcome = _run(project, ["fast", "good", "jim"])
    finally:
        server.shutdown()
    # The task goes to the orchestrator at once: the next route is not spent on a set-up fault.
    assert (outcome["state"], outcome["waiting_on"], outcome["check_failed"]) == ("handed_off", "orchestrator", "settings")
    assert [a["route"] for a in outcome["attempts"]] == ["fast"] and not started
    assert "temperature is 1.0, expected 0.1" in outcome["attempts"][0]["detail"]
    assert "Set the server's shared settings" in Path(outcome["note"]).read_text()
    # An attempt whose worker never started says nothing about the model.
    store = project.lw / "records" / "attempts.jsonl"
    assert records.first_pass_yield(store, "fast", "bugfix", 10) == (1.0, 0)
    assert records.summary(store, route="fast") == []


def test_server_without_a_settings_answer(project):
    server = _model_server(None)
    try:
        url = f"http://127.0.0.1:{server.server_port}"
        assert worker.server_settings(url) is None
    finally:
        server.shutdown()
    assert worker.settings_mismatch({}, None) == []
    assert worker.settings_mismatch({"temperature": 0.1}, None) == ["temperature is None, expected 0.1"]


_PAGE = (
    "<html><head><title>t</title></head><body><nav>SIDEBAR LINKS</nav>"
    "<main><h1>Struct Lamp</h1><p>Lights the\nroom.</p><pre>fn on(&amp;self)\n    -&gt; bool</pre></main>"
    "<script>var x = 1;</script></body></html>"
)


def test_library_documentation_is_built_and_named_to_workers(project, tmp_path):
    before = supervisor.load_task(project, "fix-sub").digest
    _run(project, ["good", "jim"])
    runs = project.lw / "runs" / "fix-sub"
    assert "Reference:" not in (runs / "fix-sub-a1.prompt.txt").read_text()

    html = tmp_path / "doc"
    (html / "lamp").mkdir(parents=True)
    (html / "lamp" / "struct.Lamp.html").write_text(_PAGE)
    (html / "src").mkdir()
    (html / "src" / "lamp.rs.html").write_text(_PAGE)
    project.reference = [f'python3 -m lw.apidoc {html} "$LW_REFERENCE_DIR"']
    assert [(code, out) for _, code, out in supervisor.build_reference(project)] == [(0, f"1 pages written to {project.reference_dir}")]
    text = (project.reference_dir / "lamp" / "struct.Lamp.txt").read_text()
    # Only the page's main content survives, and preformatted text keeps its lines.
    assert text == "# Struct Lamp\n\nLights the room.\n\nfn on(&self)\n    -> bool\n"
    assert "- lamp/struct.Lamp.txt" in (project.reference_dir / "INDEX.md").read_text()
    assert not (project.reference_dir / "src").exists()

    outcome = _run(project, ["good", "jim"])
    prompt = (runs / "fix-sub-a2.prompt.txt").read_text()
    assert f"Start with {project.reference_dir / 'INDEX.md'}." in prompt
    assert [a["reference"] for a in outcome["attempts"]] == [False, True]
    # The documentation is part of what a worker is given, so the digest shows it.
    assert outcome["digest"] != before
    # The documentation stays out of the project's history and out of the work.
    assert _git(project.root, "status", "--porcelain").strip() == ""


def test_failing_reference_command_is_reported(project, capsys):
    assert supervisor.main(["--project", str(project.root), "reference"]) == 1
    (project.lw / "project.toml").write_text('reference = ["echo broken >&2; exit 3", "echo never"]\n')
    assert supervisor.main(["--project", str(project.root), "reference"]) == 1
    out = capsys.readouterr().out
    assert "[exit 3]" in out and "broken" in out and "never" not in out


def test_route_order_can_be_set_for_one_run(project, capsys):
    project_file = project.lw / "project.toml"
    project_file.write_text('routes = ["good", "jim"]\nattempts_per_route = 1\n[fake_routes]\n'
                            + "".join(f"{m} = {json.dumps([*FAKE, m])}\n" for m in ("good", "bad")))
    # The project would pass the task on its first route; this run measures another route alone.
    assert supervisor.main(["--project", str(project.root), "run", "--routes", "bad,jim", "fix-sub"]) == 1
    outcome = json.loads((project.lw / "outcomes" / "fix-sub.json").read_text())
    assert [a["route"] for a in outcome["attempts"]] == ["bad"] and outcome["waiting_on"] == "jim"
    assert supervisor.main(["--project", str(project.root), "run", "fix-sub"]) == 0
    capsys.readouterr()


def test_route_can_have_its_own_limits_and_attempts(project):
    # A slow route gets its own limits; what it does not give comes from the
    # project's `[bounds]`, and other routes are unaffected.
    project.fake_routes = {m: [*FAKE, m] for m in _ALL_MODES}
    project.bounds = {"timeout_s": 60, "idle_s": 0, "routes": {"silent": {"idle_s": 2, "attempts": 2}}}
    assert project.bound("idle_s", "silent") == 2
    assert project.bound("idle_s", "good") == 0
    assert project.bound("timeout_s", "silent") == 60
    assert project.attempts("silent") == 2 and project.attempts("good") == 1
    outcome = _run(project, ["silent", "good", "jim"])
    assert [(a["route"], a["check_failed"]) for a in outcome["attempts"]] == [
        ("silent", "bound:idle"), ("silent", "bound:idle"), ("good", "")]
    assert outcome["state"] == "passed"


def test_route_can_state_the_servers_context_size(project):
    # The worker must be told the size of the server it talks to, not one size for all.
    project.models = {"small": {"base_url": "http://localhost:1", "model": "m", "context_tokens": 60000}}
    route = supervisor._route(project, "small")
    assert worker.worker_env(route)["CLAUDE_CODE_MAX_CONTEXT_TOKENS"] == "60000"
    project.models["small"].pop("context_tokens")
    assert worker.worker_env(supervisor._route(project, "small"))["CLAUDE_CODE_MAX_CONTEXT_TOKENS"] == "120000"


def _second_task(project: supervisor.Project) -> None:
    """Adds a task that fixes the same bug under another name, so two tasks can run at once."""
    tasks = project.lw / "tasks"
    (tasks / "fix-again.files" / "tests").mkdir(parents=True)
    (tasks / "fix-again.files" / "tests" / "test_calc.py").write_text(_TEST)
    (tasks / "fix-again.toml").write_text((tasks / "fix-sub.toml").read_text())


def test_two_tasks_run_at_the_same_time(project):
    # Two runs in one project share the repository, the baseline and the records file.
    _second_task(project)
    project.routes = ["good", "jim"]
    outcomes: dict = {}

    def run(task_id: str) -> None:
        outcomes[task_id] = supervisor.run_task(project, task_id)

    threads = [threading.Thread(target=run, args=(t,)) for t in ("fix-sub", "fix-again")]
    for th in threads:
        th.start()
    for th in threads:
        th.join(timeout=120)
    assert {o["state"] for o in outcomes.values()} == {"passed"} and len(outcomes) == 2
    assert outcomes["fix-sub"]["branch"] != outcomes["fix-again"]["branch"]
    assert len(records.load(project.lw / "records" / "attempts.jsonl")) == 2
    assert _git(project.root, "worktree", "list").count("\n") == 1


def test_a_task_cannot_run_twice_at_once(project):
    project.routes = ["good", "jim"]
    with supervisor._locked(project, "task-fix-sub"):
        with pytest.raises(supervisor.BusyError):
            supervisor.run_task(project, "fix-sub")
    assert supervisor.run_task(project, "fix-sub")["state"] == "passed"


def test_an_attempt_waits_for_a_busy_model_server(project, monkeypatch):
    # A local server answers one request at a time, so a second run's worker waits for the first.
    server = _model_server({"shared": True, "defaults": {}})
    monkeypatch.setattr(worker, "run_worker", _fixing_worker)
    url = f"http://127.0.0.1:{server.server_port}"
    project.models = {"fast": {"base_url": url, "model": "m"}}
    project.routes = ["fast", "jim"]
    outcomes: list = []
    thread = threading.Thread(target=lambda: outcomes.append(supervisor.run_task(project, "fix-sub")))
    try:
        with supervisor._locked(project, f"server-{url}"):
            thread.start()
            time.sleep(1.5)
            # Nothing is started while another run holds the server.
            assert not outcomes and not list((project.lw / "worktrees").glob("fix-sub-*"))
        thread.join(timeout=120)
    finally:
        server.shutdown()
    assert outcomes[0]["state"] == "passed"
    assert outcomes[0]["attempts"][0]["waited_s"] >= 1.0


def _signal_once_a_worker_runs(project: supervisor.Project, signum: int) -> threading.Thread:
    """Starts a thread that sends this process a signal when the first attempt's transcript has a line."""
    transcript = project.lw / "runs" / "fix-sub" / "fix-sub-a1.jsonl"

    def wait_and_signal() -> None:
        deadline = time.monotonic() + 60
        while time.monotonic() < deadline and not (transcript.exists() and transcript.stat().st_size):
            time.sleep(0.05)
        os.kill(os.getpid(), signum)

    thread = threading.Thread(target=wait_and_signal)
    thread.start()
    return thread


def test_interrupted_run_leaves_an_outcome_and_can_be_taken_over(project):
    # Stopping a run by hand used to leave no outcome, so the work finished afterwards could not be reviewed.
    project.fake_routes = {m: [*FAKE, m] for m in _ALL_MODES}
    project.bounds = {"timeout_s": 60, "idle_s": 50}
    thread = _signal_once_a_worker_runs(project, signal.SIGINT)
    with pytest.raises(KeyboardInterrupt):
        _run(project, ["silent", "jim"])
    thread.join()
    outcome = json.loads((project.lw / "outcomes" / "fix-sub.json").read_text())
    last = outcome["attempts"][-1]
    assert (outcome["state"], outcome["waiting_on"], last["check_failed"]) == ("interrupted", "orchestrator", "interrupted")
    assert last["num_turns"] == 1 and last["wall_s"] < 30 and Path(last["patch"]).exists()
    # The working copy and its branch are gone, and the attempt does not count against the route.
    assert _git(project.root, "worktree", "list").count("\n") == 1
    assert "lw/fix-sub-a1" not in _git(project.root, "branch", "--list")
    store = project.lw / "records" / "attempts.jsonl"
    assert len(records.load(store)) == 1 and records.first_pass_yield(store, "silent", "bugfix", 10) == (1.0, 0)
    review = supervisor.review_task(project, "fix-sub", "accept", "finished by hand", takeover="HEAD")
    assert review["route"] == "orchestrator"
    # A later run continues the attempt numbers.
    again = _run(project, ["good", "jim"])
    assert again["state"] == "passed" and [a["n"] for a in again["attempts"]] == [1, 2]


def test_sigterm_ends_the_command_with_an_outcome(project, capsys):
    project_file = project.lw / "project.toml"
    project_file.write_text('routes = ["silent", "jim"]\nattempts_per_route = 1\n[bounds]\nidle_s = 50\n[fake_routes]\n'
                            + f"silent = {json.dumps([*FAKE, 'silent'])}\n")
    before = signal.getsignal(signal.SIGTERM)
    thread = _signal_once_a_worker_runs(project, signal.SIGTERM)
    assert supervisor.main(["--project", str(project.root), "run", "fix-sub"]) == 130
    thread.join()
    assert signal.getsignal(signal.SIGTERM) is before
    assert json.loads((project.lw / "outcomes" / "fix-sub.json").read_text())["state"] == "interrupted"
    assert "interrupted" in capsys.readouterr().err


# Order between tasks used to be prose in a milestone file: a wave starts when
# the one before is merged. A task file can now name the tasks it needs, and
# the state of every task is read from the files the supervisor keeps.


def _merge(project: supervisor.Project, branch: str) -> None:
    _git(project.root, "-c", "user.name=t", "-c", "user.email=t@localhost", "merge", "-q", "--no-ff", "-m", "merge", branch)


def _states(project: supervisor.Project) -> dict[str, str]:
    return {e.id: e.state for e in tracker.FileTracker(project.root, project.lw).tasks()}


def test_tasks_come_ready_in_the_order_of_their_needs(project, capsys):
    tasks = project.lw / "tasks"
    plain = (tasks / "fix-sub.toml").read_text()
    # The second task cannot pass: the first one already made the only change its worker knows.
    (tasks / "second.toml").write_text('needs = ["fix-sub"]\nmilestone = "M1"\ngoal = "x"\nallowed = ["calc.py"]\nacceptance = ["false"]\n')
    (tasks / "probe.toml").write_text('purpose = "measurement"\n' + plain)
    (tasks / "third.toml").write_text('needs = ["second"]\n' + plain)
    board = tracker.FileTracker(project.root, project.lw)
    assert [e.id for e in board.ready()] == ["fix-sub", "probe"]
    (tasks / "probe.toml").unlink()
    assert board.state("second").waiting_on == "fix-sub is ready"

    # A blocked task is refused before any attempt, and nothing is recorded.
    project.routes = ["good", "jim"]
    with pytest.raises(supervisor.NotReadyError, match="fix-sub is ready"):
        supervisor.run_task(project, "second")
    assert supervisor.main(["--project", str(project.root), "run", "second"]) == 1
    assert not (project.lw / "outcomes" / "second.json").exists()
    assert records.load(project.lw / "records" / "attempts.jsonl") == []

    # Passing is not enough, and neither is acceptance: the work has to be merged.
    outcome = _run(project, ["good", "jim"])
    assert _states(project) == {"fix-sub": "in review", "second": "blocked", "third": "blocked"}
    supervisor.review_task(project, "fix-sub", "accept")
    assert _states(project)["fix-sub"] == "accepted"
    assert board.ready() == []
    _merge(project, outcome["branch"])
    assert _states(project) == {"fix-sub": "merged", "second": "ready", "third": "blocked"}

    # A needed task that failed keeps what builds on it hidden.
    supervisor.run_task(project, "second")
    assert _states(project) == {"fix-sub": "merged", "second": "handed off", "third": "blocked"}
    assert board.state("third").waiting_on == "second is handed off"
    (tasks / "probe.toml").write_text('purpose = "measurement"\n' + plain)

    capsys.readouterr()
    assert supervisor.main(["--project", str(project.root), "ready"]) == 0
    assert capsys.readouterr().out == "probe\n"
    assert supervisor.main(["--project", str(project.root), "queue"]) == 0
    assert capsys.readouterr().out.splitlines() == [
        "Blocked (1):",
        "  third  waits on second is handed off",
        "Handed off (1):",
        "  second [M1]  waits on jim; last failed check: no_change",
        "Merged: 1 of 3 tasks.",
        "Not listed: 1 measurement and review tasks.",
    ]
    assert supervisor.main(["--project", str(project.root), "queue", "--all"]) == 0
    assert "Ready (1):\n  probe\n" in capsys.readouterr().out


def test_a_task_under_way_and_a_need_without_a_task_file(project):
    (project.lw / "tasks" / "orphan.toml").write_text('needs = ["nowhere"]\n' + (project.lw / "tasks" / "fix-sub.toml").read_text())
    board = tracker.FileTracker(project.root, project.lw)
    assert board.state("orphan").waiting_on == "nowhere has no task file"
    with supervisor._locked(project, "task-fix-sub"):
        assert board.state("fix-sub").state == "running"
    assert board.state("fix-sub").state == "ready"
    with pytest.raises(KeyError):
        board.state("nowhere")
