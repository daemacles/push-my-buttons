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
import subprocess
import sys
import threading
from pathlib import Path

import pytest

from lw import records, supervisor, worker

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

_ALL_MODES = ("good", "bad", "tamper", "outside", "loop", "stall", "silent", "lint", "peek", "cache")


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


def test_same_size_edit_counts_as_a_change(project):
    before = worker._tree_fingerprint(project.root)
    (project.root / "calc.py").write_text(_CALC.replace("a + b  # sub", "a - b  # sub"))
    assert worker._tree_fingerprint(project.root) != before


def test_review_verdict_is_recorded_with_the_outcome(project, capsys):
    _run(project, ["good", "jim"])
    supervisor.review_task(project, "fix-sub", "accept", "reads well", ["help text leaks notes"])
    outcome = json.loads((project.lw / "outcomes" / "fix-sub.json").read_text())
    assert (outcome["verdict"], outcome["waiting_on"]) == ("accept", "merge")
    report = supervisor.reviews_report(project)
    assert "help text leaks notes" in report
    assert "Reviewed tasks: 1. With at least one defect that passed every check: 1." in report
    assert supervisor.main(["--project", str(project.root), "status"]) == 0
    assert "review:accept" in capsys.readouterr().out


def test_review_needs_passed_work(project):
    _run(project, ["bad", "jim"])
    with pytest.raises(ValueError):
        supervisor.review_task(project, "fix-sub", "accept")
