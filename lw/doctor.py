"""Says whether a project is ready for a worker, one line per check.

``lw doctor`` runs the checks below in this order and prints each result as a
line that starts with ``ok:``, ``warn:`` or ``missing:``. ``missing`` means
that a run would fail or its checks would be meaningless; ``warn`` means that
something is out of date or unusual and a person should look. The command
exits with status one when any line is ``missing``.

    settings    the settings files load
    set-up      the three template copies are what ``lw sync`` would write now
    rules       the rules texts that workers get exist
    sandbox     the sandboxing tool is installed, starts, and keeps a command
                from writing inside the project
    commands    each regression command, as the baseline recorded it, and each
                gate command run once; ``--quick`` leaves them out
    routes      each route of the project's order can be used
    tracker     the tracker the settings name answers
    plan        the plan files, when the project has them

`lw.supervisor` calls `run`; `examine` is the same work on a project that is
already loaded.
"""

from __future__ import annotations

import contextlib
import shutil
import subprocess
from collections.abc import Iterator
from pathlib import Path

from lw import plan, sandbox, setup, supervisor, tracker, worker

# Seconds a probe of the sandbox may take. The probes run trivial commands.
_PROBE_TIMEOUT_S = 30

# File names of the three copies `lw sync` writes, inside the project's `.lw` directory.
_COPIES = ("template.common.toml", "template.toml", "rules.template.md")


def _one_line(text: str) -> str:
    """Folds text onto one line, so that every result stays one line."""
    return " ".join(text.split())


def _settings(project: supervisor.Project) -> list[str]:
    """Checks that the project's settings files load."""
    try:
        supervisor.load_project(project.root)
    except (ValueError, OSError) as exc:
        return [f"missing: the settings do not load: {_one_line(str(exc))}"]
    return [f"ok: the settings load (template: {project.template or 'none'})"]


def _setup(project: supervisor.Project) -> list[str]:
    """Checks that the three template copies equal what `setup.sync` would write now."""
    lw = project.lw
    if not any((lw / name).is_file() for name in _COPIES):
        return ["warn: set-up: the project was set up before templates existed; run `lw sync --template NAME` to adopt one"]
    try:
        name = setup.recorded_template(project.root)
    except setup.SetupError as exc:
        return [f"warn: set-up: {_one_line(str(exc))}; run `lw sync --template NAME`"]
    if not name:
        return ["warn: set-up: .lw/template.toml names no template; run `lw sync --template NAME`"]
    try:
        wanted = setup.render(name)
    except setup.SetupError as exc:
        return [f"warn: set-up: the recorded template is not available: {_one_line(str(exc))}; run `lw sync --template NAME`"]
    differ = [n for n in _COPIES if not (lw / n).is_file() or (lw / n).read_bytes() != wanted[n]]
    if differ:
        return [f"warn: set-up: {', '.join(differ)} differ from the system's template {name}; run `lw sync`"]
    return [f"ok: set-up: the three template copies match the system's template {name}"]


def _rules(project: supervisor.Project) -> list[str]:
    """Checks that the rules texts workers get exist."""
    shared = project.lw / "rules.template.md"
    named = [".lw/rules.template.md"] if shared.is_file() else []
    if project.rules_file:
        if not (project.root / project.rules_file).is_file():
            return [f"missing: rules: the settings name the rules file {project.rules_file}, which does not exist"]
        named.append(project.rules_file)
    if not named:
        return ["warn: rules: workers get no rules text; run `lw sync` or name a `rules_file`"]
    try:
        size = len(project.rules())
    except OSError as exc:
        return [f"missing: rules: {_one_line(str(exc))}"]
    return [f"ok: rules: {' and '.join(named)} read, {size} characters"]


def _sandbox(project: supervisor.Project) -> list[str]:
    """Checks that the sandbox starts and keeps a command from writing inside the project."""
    if not sandbox.available():
        return ["missing: sandbox: the sandboxing tool bwrap is not installed"]
    root = project.root
    try:
        probe = subprocess.run(sandbox.wrap(["true"], [], root), cwd=root, capture_output=True, text=True,
                               timeout=_PROBE_TIMEOUT_S, check=False)
        if probe.returncode != 0:
            return [f"missing: sandbox: it cannot start here: {_one_line(probe.stderr or probe.stdout)[:200]}"]
        # The canary goes where workers must not write: the project's own `.lw`, or the root of a project without one.
        folder = project.lw if project.lw.is_dir() else root
        canary = folder / "doctor-canary"
        canary.unlink(missing_ok=True)
        subprocess.run(sandbox.wrap(["touch", str(canary)], [], root), cwd=root, capture_output=True,
                       timeout=_PROBE_TIMEOUT_S, check=False)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return [f"missing: sandbox: {_one_line(str(exc))}"]
    if canary.exists():
        canary.unlink()
        # The sandbox leaves the temporary directory writable for every
        # command, so a project kept there is not confined at all.
        why = "; the project is inside /tmp, which the sandbox leaves writable" if Path("/tmp") in root.resolve().parents else ""
        return [f"missing: sandbox: a sandboxed command created a file inside the project{why}"]
    return ["ok: sandbox: it starts, and a sandboxed command cannot create a file inside the project"]


@contextlib.contextmanager
def _working_copy(project: supervisor.Project, base: str) -> Iterator[Path]:
    """Gives a throwaway working copy of one commit, like the one a baseline is measured in.

    Args:
        project: The project to copy.
        base: The commit to check out, detached.

    Yields:
        The working copy's path. It is removed when the block ends.
    """
    name = f"doctor-{base[:12]}"
    path = project.lw / "worktrees" / name
    # Two doctors at once would share the path.
    with supervisor._locked(project, name):
        path.parent.mkdir(parents=True, exist_ok=True)
        with supervisor._locked(project, "git"):
            supervisor._git(project.root, "worktree", "remove", "--force", str(path), check=False)
            shutil.rmtree(path, ignore_errors=True)
            supervisor._git(project.root, "worktree", "add", "-q", "--detach", str(path), base)
        try:
            yield path
        finally:
            with supervisor._locked(project, "git"):
                supervisor._git(project.root, "worktree", "remove", "--force", str(path), check=False)
                shutil.rmtree(path, ignore_errors=True)
                supervisor._git(project.root, "worktree", "prune", check=False)


def _commands(project: supervisor.Project) -> list[str]:
    """Reports each regression command from the baseline, and runs each gate command once."""
    try:
        base = supervisor._git(project.root, "rev-parse", "HEAD").strip()
    except (subprocess.CalledProcessError, OSError):
        return ["missing: commands: the project has no commit to run them at"]
    out: list[str] = []
    if not project.regression:
        out.append("warn: regression: the settings list no regression command, so nothing guards against new failures")
    else:
        record = supervisor.baseline(project, base)
        for command in project.regression:
            result = record.get(command)
            if result is None:
                out.append(f"warn: regression `{command}`: the baseline recorded for this commit does not hold it; "
                           f"delete .lw/records/baseline-{base[:12]}.json to measure again")
            elif result["exit"] != 0 and not result["failing"]:
                out.append(f"missing: regression `{command}`: exit {result['exit']} and no output line matches fail_line, so old failures "
                           f"cannot be told from new ones; delete .lw/records/baseline-{base[:12]}.json to measure again")
            else:
                out.append(f"ok: regression `{command}`: exit {result['exit']}, {len(result['failing'])} failing lines")
    if not project.gate_commands:
        out.append("ok: gates: the settings list no gate command")
        return out
    with _working_copy(project, base) as path:
        for command in project.gate_commands:
            code, output = supervisor._run_gate(project, path, command)
            if code == 0:
                out.append(f"ok: gate `{command}`: exit 0")
            else:
                last = _one_line(output.strip().splitlines()[-1]) if output.strip() else "no output"
                out.append(f"warn: gate `{command}`: exit {code}; last line: {last[:150]}")
    return out


def _routes(project: supervisor.Project) -> list[str]:
    """Checks each route of the project's order: a model server must list its model and match its settings."""
    if not project.routes:
        return ["warn: routes: the settings list no route"]
    out: list[str] = []
    for position, name in enumerate(project.routes):
        # Only the first route decides whether a run can start at all.
        fault = "missing:" if position == 0 else "warn:"
        if name in project.fake_routes:
            out.append(f"ok: route {name}: a stand-in worker, not checked")
        elif name in supervisor.HANDOFF_ROUTES:
            out.append(f"ok: route {name}: a hand-off, not checked")
        elif name in supervisor.CLAUDE_ROUTES:
            out.append(f"ok: route {name}: a Claude model, not checked")
        else:
            try:
                route = supervisor._route(project, name)
                worker.check_model_loaded(route.base_url, route.model)
            except (ValueError, KeyError, worker.ModelNotLoadedError) as exc:
                out.append(f"{fault} route {name}: {_one_line(str(exc))}")
                continue
            wrong = worker.settings_mismatch(route.expect, worker.server_settings(route.base_url)) if route.expect else []
            if wrong:
                out.append(f"{fault} route {name}: server settings differ: {'; '.join(wrong)}")
            else:
                out.append(f"ok: route {name}: {route.model} is loaded at {route.base_url}"
                           + ("; its settings are as expected" if route.expect else ""))
    return out


def _tracker(project: supervisor.Project) -> list[str]:
    """Checks that the tracker the settings name is usable."""
    try:
        board = tracker.open_tracker(project.root, project.lw, project.tracker, project.kata)
    except ValueError as exc:
        return [f"missing: tracker: {_one_line(str(exc))}"]
    if not isinstance(board, tracker.KataTracker):
        return ["ok: tracker: files"]
    if shutil.which("kata") is None:
        return ["missing: tracker: the kata program is not installed"]
    try:
        count = board.count_tickets()
    except tracker.TrackerError as exc:
        return [f"missing: tracker: kata cannot list the tickets: {_one_line(str(exc))[:200]}"]
    return [f"ok: tracker: kata lists {count} tickets"]


def _plan(project: supervisor.Project) -> list[str]:
    """Reports how many findings `plan.check` has, when the project keeps plan files."""
    if not any((project.lw / name).exists() for name in ("requirements.toml", "milestones.toml")):
        return ["ok: no plan files"]
    findings, _notes = plan.check(project.root, project.lw)
    if findings:
        return [f"warn: plan: {len(findings)} findings, the first: {_one_line(findings[0])[:150]}; see `lw plan check`"]
    return ["ok: plan: no findings"]


def examine(project: supervisor.Project, quick: bool = False) -> list[str]:
    """Checks whether a project is ready for a worker.

    Args:
        project: The project, already loaded.
        quick: When true, the regression and gate commands are not run and
            one line says so.

    Returns:
        One line per result, each starting with ``ok:``, ``warn:`` or
        ``missing:``. A caller treats any ``missing`` line as a failure.

    Side effects:
        Unless ``quick``, measures the regression baseline of the current
        commit when none is recorded and runs each gate command in a
        temporary working copy. A kata tracker is asked to list its tickets,
        which may start the Kata daemon. The sandbox probe creates and
        removes a file inside the project when the sandbox fails to hold.
    """
    lines = _settings(project) + _setup(project) + _rules(project) + _sandbox(project)
    lines += ["ok: commands: not run (--quick)"] if quick else _commands(project)
    return lines + _routes(project) + _tracker(project) + _plan(project)


def run(root: Path, quick: bool = False) -> int:
    """Loads a project, prints the result of `examine` and says whether the project is ready.

    Args:
        root: The project's main checkout.
        quick: As for `examine`.

    Returns:
        One when any line is ``missing`` or the settings do not load, else zero.
    """
    try:
        project = supervisor.load_project(root)
    except (ValueError, OSError) as exc:
        print(f"missing: the settings do not load: {_one_line(str(exc))}")
        return 1
    lines = examine(project, quick)
    print("\n".join(lines))
    return 1 if any(line.startswith("missing:") for line in lines) else 0
