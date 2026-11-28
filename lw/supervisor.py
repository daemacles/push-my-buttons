"""Runs written coding tasks on workers and decides, by fixed checks, whether each is done.

The supervisor is the deterministic layer between the orchestrator and the
workers. The orchestrator writes a task file and calls this program. The
supervisor gives the task to a worker in an isolated copy of the project,
applies the task's checks, and moves a failed task to the next more capable
route. It contains no model: every decision here is a command's exit status,
a path comparison or a counter.

Each project keeps its supervisor data in a ``.lw`` directory at its root:

    .lw/template.common.toml  settings every project gets; written by ``sync``
    .lw/template.toml         what the project's kind of template adds; written
                              by ``sync``
    .lw/rules.template.md     rules given to every worker; written by ``sync``
    .lw/project.toml          the project's own settings, laid over the two
                              template files: gate commands, protected paths,
                              bounds, routes
    .lw/rules.md              optional rules given to every worker after the
                              template's, when the settings name it as
                              ``rules_file``
    .lw/tasks/<id>.toml       one task: goal, allowed paths, acceptance commands,
                              and optionally the tasks it needs; see `tracker`
    .lw/tasks/<id>.files/     optional files laid over the working copy, such
                              as acceptance tests written by the orchestrator
    .lw/amendments.toml       proposed changes to the specification; see `triage`
    .lw/outcomes/<id>.json    the task's outcome, readable without a transcript
    .lw/records/attempts.jsonl  one line per attempt, for routing decisions
    .lw/records/reviews.jsonl   one line per review verdict by the orchestrator
    .lw/inbox/<who>/<id>.md   hand-off notes for the orchestrator or the user
    .lw/runs/<id>/            transcripts, gate output and failed patches
    .lw/reference/            documentation of the project's libraries, built
                              by the ``reference`` command and named to workers
    .lw/worktrees/            working copies of tasks in flight
    .lw/locks/                lock files that keep runs under way at the same
                              time apart; see `_locked`

A task's working copy is a git worktree, a second checkout that shares the
project's history. Passing work is committed to a branch named after the task
and is never merged by this program.

Usage:
    python3 -m lw.supervisor --project DIR sync [--template NAME] [--check]
    python3 -m lw.supervisor --project DIR doctor [--quick]
    python3 -m lw.supervisor --project DIR run [--base REV] [--routes R,R,...] TASK_ID [TASK_ID ...]
    python3 -m lw.supervisor --project DIR review TASK_ID accept|reject [--note TEXT] [--defect "KIND: TEXT" ...]
                                                  [--attempt N | --takeover COMMIT]
    python3 -m lw.supervisor --project DIR reference
    python3 -m lw.supervisor --project DIR reviews
    python3 -m lw.supervisor --project DIR status
    python3 -m lw.supervisor --project DIR queue [--all] [--write FILE]
    python3 -m lw.supervisor --project DIR plan check|render
    python3 -m lw.supervisor --project DIR trace [--milestone ID]
    python3 -m lw.supervisor --project DIR triage defect TASK --title TEXT --text TEXT
    python3 -m lw.supervisor --project DIR triage amendment --title TEXT --text TEXT [--requirement ID ...] [--scope]
    python3 -m lw.supervisor --project DIR triage answer ID approve|decline [--note TEXT]
    python3 -m lw.supervisor --project DIR ready
    python3 -m lw.supervisor --project DIR tickets
    python3 -m lw.supervisor --project DIR query [--route R] [--kind K]
"""

from __future__ import annotations

import argparse
import contextlib
import datetime
import fcntl
import fnmatch
import hashlib
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import time
import tomllib
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from pathlib import Path

from lw import plan, records, regions, sandbox, trace, tracker, triage, worker

# Routes that are a person or the orchestrator session, not a worker process.
# A task that reaches one of them stops and waits there.
HANDOFF_ROUTES = ("orchestrator", "jim")

# Claude model aliases accepted as worker routes.
CLAUDE_ROUTES = ("haiku", "sonnet")

@dataclass
class Project:
    """A project's supervisor settings, read once from its main checkout.

    Attributes:
        root: The project's main checkout.
        template: Name of the kind of project the settings were set up from,
            or an empty string when the project has no template files.
        regression: Commands whose failures must not grow.
        protected: Glob patterns of paths no worker may change.
        tool_dirs: Further directories workers and gates may write, such as
            a build tool's cache. A leading ``~`` means the home directory.
        hidden: Paths workers and gates must not read (SAFE-9). Relative
            entries are taken from the project root.
        rules_file: Project-relative path of a text added to every worker's
            prompt, or an empty string for none.
        reference: Commands that build the library documentation kept in
            `reference_dir`.
        gates: Project-wide gate commands by group. ``acceptance`` lists
            commands every task must pass.
        routes: Route names in escalation order.
        attempts_per_route: Attempts a worker route gets before escalation.
        allowed_tools: Tool rules given to every worker.
        fail_line: Pattern that marks one failing test in gate output.
        bounds: Limits on a worker run and on gate commands, by name.
        routing: Thresholds for skipping routes and sampling reviews, by name.
        local: Address and model id of the local model server.
        models: Further locally served models by route name, each with an
            address and a model id.
        fake_routes: Stand-in worker commands by route name. Tests set these.
        tracker: Which tracker keeps the state of the tasks, ``files`` or
            ``kata``; see `tracker.open_tracker`.
        kata: The ``[kata]`` table: the Kata home directory ``home`` and the
            Kata project name ``project``. Read only when `tracker` is ``kata``.
    """

    root: Path
    template: str = ""
    regression: list[str] = field(default_factory=list)
    protected: list[str] = field(default_factory=list)
    tool_dirs: list[str] = field(default_factory=list)
    hidden: list[str] = field(default_factory=list)
    rules_file: str = ""
    reference: list[str] = field(default_factory=list)
    gates: dict = field(default_factory=dict)
    routes: list[str] = field(default_factory=lambda: ["local", "sonnet", "orchestrator", "jim"])
    attempts_per_route: int = 2
    allowed_tools: list[str] = field(default_factory=lambda: ["Read", "Edit", "Write", "Grep", "Glob", "Bash"])
    fail_line: str = "^(FAILED|ERROR) "
    bounds: dict = field(default_factory=dict)
    routing: dict = field(default_factory=dict)
    local: dict = field(default_factory=dict)
    models: dict = field(default_factory=dict)
    fake_routes: dict = field(default_factory=dict)
    tracker: str = "files"
    kata: dict = field(default_factory=dict)

    @property
    def lw(self) -> Path:
        """The project's supervisor data directory."""
        return self.root / ".lw"

    @property
    def reference_dir(self) -> Path:
        """The directory that holds documentation of the project's libraries for workers."""
        return self.lw / "reference"

    def reference_files(self) -> list[Path]:
        """Lists the files of the library documentation, sorted, or nothing when none was built."""
        if not self.reference_dir.is_dir():
            return []
        return sorted(p for p in self.reference_dir.rglob("*") if p.is_file() and p.name != ".gitignore")

    def bound(self, name: str, route: str = "") -> float:
        """Returns one limit by name.

        Args:
            name: Name of the limit, as in the `[bounds]` table.
            route: Route the limit is wanted for. Empty for a limit that does
                not depend on the route.

        Returns:
            The route's own value when the settings give one, otherwise the
            project's value, otherwise the design starting value.
        """
        defaults = {
            "max_turns": 40,
            "timeout_s": 1800,
            "stall_turns": 8,
            "repeat_calls": 3,
            "idle_s": 0,
            "thinking_cap_tokens": 0,
            "capped_replies": 2,
            "max_changed_lines": 400,
            "gate_timeout_s": 900,
        }
        own = self.bounds.get("routes", {}).get(route, {})
        return own.get(name, self.bounds.get(name, defaults[name]))

    def attempts(self, route: str) -> int:
        """Returns the number of attempts a route gets on one task before escalation.

        Args:
            route: Name of the route.

        Returns:
            The route's own `attempts` when the settings give one, otherwise
            the project's `attempts_per_route`.
        """
        return int(self.bounds.get("routes", {}).get(route, {}).get("attempts", self.attempts_per_route))

    @property
    def gate_commands(self) -> list[str]:
        """The commands every task must pass besides its own."""
        return list(self.gates.get("acceptance", []))

    def rules(self) -> str:
        """Returns the rules text given to every worker of the project.

        The template's rules text comes first when ``lw sync`` wrote one, and
        the project's own rules file follows when the settings name one.

        Returns:
            The texts joined by a blank line, or an empty string when there is
            none.

        Raises:
            FileNotFoundError: The settings name a rules file that does not exist.
        """
        texts = []
        shared = self.lw / "rules.template.md"
        if shared.is_file():
            texts.append(shared.read_text(encoding="utf-8").strip())
        if self.rules_file:
            texts.append((self.root / self.rules_file).read_text(encoding="utf-8").strip())
        return "\n\n".join(texts)

    def writable(self, worktree: Path) -> list[Path]:
        """Lists what a worker or gate may write for an attempt in ``worktree``."""
        return [worktree, *(Path(d).expanduser() for d in self.tool_dirs)]

    def hidden_paths(self, worktree: Path) -> list[Path]:
        """Lists the paths to hide from a worker or gate running in ``worktree``.

        A relative entry is hidden both in the main checkout and in the
        working copy, since the working copy holds the same files.
        """
        out: list[Path] = []
        for entry in self.hidden:
            path = Path(entry).expanduser()
            out += [path] if path.is_absolute() else [self.root / path, worktree / path]
        return out


@dataclass
class Task:
    """One task as fixed in writing before any worker starts (CHK-1).

    Attributes:
        id: The task's name, which is also its file name.
        kind: The kind of task, used to group routing statistics.
        purpose: What the task is for, one of `records.PURPOSES`. It is
            copied into every attempt record, so that measurement runs and
            review tasks can be counted apart from the project's own tasks.
        goal: What the change must achieve, in prose.
        allowed: Glob patterns of the paths the task may change.
        acceptance: Commands that must exit zero for the task to be done.
        protected: Further glob patterns the worker must not change, such as
            the task's acceptance tests.
        overlay: Directory of files laid over the working copy, or None. Its
            files are protected automatically.
        routes: Route order for this task, or an empty list for the project's.
        digest: Hash of the task file, its overlay, the project's rules text,
            the project-wide gate commands and the names and sizes of the
            library documentation files, stored with every attempt so a later
            change to any of them is visible.
    """

    id: str
    kind: str
    goal: str
    allowed: list[str]
    acceptance: list[str]
    protected: list[str]
    overlay: Path | None
    routes: list[str]
    digest: str
    purpose: str = records.DEFAULT_PURPOSE


def _layer(base: dict, over: dict) -> dict:
    """Lays one settings map over another.

    Args:
        base: The settings underneath.
        over: The settings laid on top.

    Returns:
        A new map. A table present in both is merged key by key, at every
        depth. Any other value of ``over``, a list included, replaces the one
        in ``base``.
    """
    out = dict(base)
    for key, value in over.items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = _layer(out[key], value)
        else:
            out[key] = value
    return out


def load_project(root: Path) -> Project:
    """Reads a project's supervisor settings.

    The settings come from up to three files, each laid over the one before:
    ``.lw/template.common.toml``, ``.lw/template.toml`` and
    ``.lw/project.toml``.

    Args:
        root: The project's main checkout.

    Returns:
        The settings. A project without any of the files gets the defaults.

    Raises:
        tomllib.TOMLDecodeError: One of the files is not valid TOML.
    """
    project = Project(root=root.resolve())
    data: dict = {}
    for name in ("template.common.toml", "template.toml", "project.toml"):
        path = project.lw / name
        if path.exists():
            data = _layer(data, tomllib.loads(path.read_text(encoding="utf-8")))
    project.template = str(data.get("template", ""))
    for key in ("regression", "protected", "tool_dirs", "hidden", "rules_file", "reference", "gates",
                "routes", "attempts_per_route", "allowed_tools", "fail_line"):
        if key in data:
            setattr(project, key, data[key])
    project.bounds = data.get("bounds", {})
    project.routing = data.get("routing", {})
    project.local = data.get("local", {})
    project.models = data.get("models", {})
    project.fake_routes = data.get("fake_routes", {})
    project.tracker = str(data.get("tracker", "files"))
    project.kata = data.get("kata", {})
    return project


def load_task(project: Project, task_id: str) -> Task:
    """Reads one task file from the project's main checkout.

    Args:
        project: The project the task belongs to.
        task_id: The task's name.

    Returns:
        The task.

    Raises:
        FileNotFoundError: The task file does not exist.
        ValueError: The task is a draft, lacks a goal, allowed paths or
            acceptance commands, or states a purpose that is not one of
            `records.PURPOSES`.
    """
    path = project.lw / "tasks" / f"{task_id}.toml"
    raw = path.read_bytes()
    data = tomllib.loads(raw.decode("utf-8"))
    if data.get("draft") is True:
        raise ValueError(f"task {task_id} is a draft: the orchestrator must finish the task file (goal, allowed paths, acceptance commands) and remove `draft`")
    for key in ("goal", "allowed", "acceptance"):
        if not data.get(key):
            raise ValueError(f"task {task_id}: '{key}' is required and must not be empty")
    purpose = data.get("purpose", records.DEFAULT_PURPOSE)
    if purpose not in records.PURPOSES:
        raise ValueError(f"task {task_id}: 'purpose' must be one of {', '.join(records.PURPOSES)}, not {purpose!r}")
    overlay = project.lw / "tasks" / f"{task_id}.files"
    digest = hashlib.sha256(raw)
    if overlay.is_dir():
        for f in sorted(p for p in overlay.rglob("*") if p.is_file()):
            digest.update(str(f.relative_to(overlay)).encode())
            digest.update(f.read_bytes())
    digest.update(project.rules().encode())
    digest.update("\n".join(project.gate_commands).encode())
    # Left out when no documentation was built, so digests recorded before
    # this setting existed still compare equal.
    for f in project.reference_files():
        digest.update(f"{f.relative_to(project.reference_dir)}:{f.stat().st_size}".encode())
    return Task(
        id=task_id,
        kind=data.get("kind", "general"),
        purpose=purpose,
        goal=data["goal"].strip(),
        allowed=list(data["allowed"]),
        acceptance=list(data["acceptance"]),
        protected=list(data.get("protected", [])),
        overlay=overlay if overlay.is_dir() else None,
        routes=list(data.get("routes", [])),
        digest=digest.hexdigest()[:16],
    )


class BusyError(RuntimeError):
    """Raised when something that only one run may hold is held by another run."""


class SandboxError(RuntimeError):
    """Raised when the sandboxing tool is installed and cannot start a sandbox."""


class BaselineError(RuntimeError):
    """Raised when a regression command fails at the base commit without naming a failing test.

    Such a result cannot serve as a baseline: with no failing line recorded,
    every failure a task's work shows later would count as new.
    """


class NotReadyError(RuntimeError):
    """Raised when a task is asked to run while a task it needs is not merged."""


class TraceError(RuntimeError):
    """Raised when a task is asked to run while the trace of its milestone has findings.

    The message lists the findings, or says why the plan could not be traced.
    """


def _require_trace(project: Project, task_id: str) -> None:
    """Refuses a task whose milestone has a requirement without a task or a test.

    A project without both plan files, a task that names no milestone and a
    task whose purpose is not `project` are not asked for a trace.

    Args:
        project: The project.
        task_id: The task's name.

    Raises:
        TraceError: The trace of the task's milestone has a finding, or the
            plan files or task files cannot be read.
    """
    data = tomllib.loads((project.lw / "tasks" / f"{task_id}.toml").read_text(encoding="utf-8"))
    milestone = data.get("milestone")
    if not milestone or data.get("purpose", records.DEFAULT_PURPOSE) != records.DEFAULT_PURPOSE:
        return
    if not ((project.lw / "requirements.toml").is_file() and (project.lw / "milestones.toml").is_file()):
        return
    try:
        findings = trace.trace(project.root, project.lw, str(milestone))[0]
    except (ValueError, OSError) as exc:
        raise TraceError(f"task {task_id} cannot start: the plan cannot be traced: {exc}") from exc
    if findings:
        raise TraceError(f"task {task_id} cannot start: the trace of milestone {milestone} has findings: " + "; ".join(findings))


@contextlib.contextmanager
def _locked(project: Project, name: str, wait: bool = True) -> Iterator[float]:
    """Holds one of the project's locks for the length of a ``with`` block.

    Several supervisor runs may work in one project at once, each on its own
    task. The locks keep them apart where they share something: the git
    repository's bookkeeping, a task, a regression baseline and a model server
    that answers one request at a time. A lock is released when its holder
    ends for any reason, because the kernel ties it to the open file.

    Args:
        project: The project whose lock directory is used.
        name: The lock's name. Characters that cannot be in a file name are
            replaced.
        wait: Whether to wait for another holder to finish.

    Yields:
        The seconds spent waiting for the lock.

    Raises:
        BusyError: Another run holds the lock and ``wait`` is false.
    """
    path = project.lw / "locks" / (re.sub(r"[^A-Za-z0-9._-]+", "_", name) + ".lock")
    path.parent.mkdir(parents=True, exist_ok=True)
    # Keeps the lock files out of the project's history in projects whose own
    # ignore rules were written before locks existed.
    ignore = path.parent / ".gitignore"
    if not ignore.exists():
        ignore.write_text("*\n", encoding="ascii")
    started = time.monotonic()
    with open(path, "w", encoding="ascii") as fh:
        try:
            fcntl.flock(fh, fcntl.LOCK_EX | (0 if wait else fcntl.LOCK_NB))
        except BlockingIOError as exc:
            raise BusyError(f"`{name}` is in use by another supervisor run in this project") from exc
        yield time.monotonic() - started


def _git(cwd: Path, *args: str, check: bool = True) -> str:
    """Runs a git command and returns what it printed.

    Raises:
        subprocess.CalledProcessError: The command failed and ``check`` is true.
    """
    return subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, check=check).stdout


def _matches(path: str, patterns: list[str]) -> bool:
    """Decides whether a project-relative path matches any of the glob patterns.

    A star in a pattern also matches directory separators, so ``src/*`` covers
    every depth below ``src``.
    """
    return any(fnmatch.fnmatch(path, pat) for pat in patterns)


def _overlay_files(task: Task) -> dict[str, bytes]:
    """Returns the task's overlay as a map from project-relative path to content."""
    if task.overlay is None:
        return {}
    return {
        str(f.relative_to(task.overlay)): f.read_bytes()
        for f in sorted(task.overlay.rglob("*"))
        if f.is_file()
    }


def _make_worktree(project: Project, task: Task, name: str, base: str) -> Path:
    """Creates a fresh working copy of the project for one attempt.

    Args:
        project: The project to copy.
        task: The task whose overlay files are laid over the copy.
        name: Directory and branch suffix of the copy.
        base: Commit the copy starts from.

    Returns:
        The working copy's path. Its branch is ``lw/<name>``.
    """
    path = project.lw / "worktrees" / name
    # Two runs that add or remove working copies at the same moment can find
    # the repository's own lock files taken, and git then fails.
    with _locked(project, "git"):
        if path.exists():
            _git(project.root, "worktree", "remove", "--force", str(path), check=False)
            shutil.rmtree(path, ignore_errors=True)
        _git(project.root, "branch", "-D", f"lw/{name}", check=False)
        path.parent.mkdir(parents=True, exist_ok=True)
        _git(project.root, "worktree", "add", "-q", "-b", f"lw/{name}", str(path), base)
    for rel, content in _overlay_files(task).items():
        target = path / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content)
    return path


def _drop_worktree(project: Project, name: str, keep_branch: bool) -> None:
    """Removes an attempt's working copy and, unless asked to keep it, its branch."""
    path = project.lw / "worktrees" / name
    with _locked(project, "git"):
        _git(project.root, "worktree", "remove", "--force", str(path), check=False)
        shutil.rmtree(path, ignore_errors=True)
        _git(project.root, "worktree", "prune", check=False)
        if not keep_branch:
            _git(project.root, "branch", "-D", f"lw/{name}", check=False)


def _changed_paths(worktree: Path) -> list[str]:
    """Lists the project-relative paths that differ from the working copy's base commit.

    Files that the project's ignore rules cover are left out.
    """
    out = _git(worktree, "status", "--porcelain", "-uall", "--no-renames")
    return sorted({line[3:].strip().strip('"') for line in out.splitlines() if line.strip()})


def _changed_lines(worktree: Path, skip: set[str]) -> int:
    """Counts added plus removed lines against the base commit.

    Args:
        worktree: The attempt's working copy.
        skip: Project-relative paths left out of the count, such as overlay files.

    Returns:
        The number of changed lines. Every line of a new file counts as added.
    """
    total = 0
    for line in _git(worktree, "diff", "HEAD", "--numstat").splitlines():
        added, removed, path = line.split("\t", 2)
        if path not in skip and added != "-":
            total += int(added) + int(removed)
    for path in _git(worktree, "ls-files", "--others", "--exclude-standard").splitlines():
        if path in skip:
            continue
        try:
            total += len((worktree / path).read_text(encoding="utf-8", errors="replace").splitlines())
        except OSError:
            continue
    return total


def _run_gate(project: Project, worktree: Path, command: str) -> tuple[int, str]:
    """Runs one gate command confined to the working copy.

    Args:
        project: The project, for the gate time limit.
        worktree: The working copy the command runs in and may write to.
        command: A shell command line.

    Returns:
        The exit status and the combined output. A command that exceeds the
        time limit yields status 124.

    Raises:
        SandboxError: The sandboxing tool is installed and cannot start a
            sandbox. The command is not run.
    """
    cmd = ["sh", "-c", command]
    if sandbox.available():
        # Without this the tool's own failure would be returned as the
        # command's exit status, with output that names no failing test.
        if not sandbox.starts():
            raise SandboxError("the sandboxing tool `bwrap` is installed but cannot start a sandbox here; "
                               "this happens inside another sandbox. No command was run.")
        cmd = sandbox.wrap(cmd, project.writable(worktree), worktree, project.hidden_paths(worktree))
    try:
        done = subprocess.run(
            cmd,
            cwd=worktree,
            capture_output=True,
            text=True,
            timeout=project.bound("gate_timeout_s"),
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        return 124, f"gate timed out after {exc.timeout} s"
    return done.returncode, done.stdout + done.stderr


def _failing_lines(project: Project, output: str) -> set[str]:
    """Picks out the lines of gate output that each name one failing test."""
    pattern = re.compile(project.fail_line)
    return {line.strip() for line in output.splitlines() if pattern.search(line)}


def baseline(project: Project, base: str) -> dict:
    """Records how the project's regression commands behave before any task changes it.

    The result is cached per commit, so the commands run once per base commit.

    Args:
        project: The project to measure.
        base: The commit to measure.

    Returns:
        A map from each regression command to its exit status and its failing
        lines at that commit.

    Raises:
        SandboxError: No sandbox can be started to run the commands in.
        BaselineError: A command failed and no line of its output matches the
            project's `fail_line`. Nothing is recorded, so the next call
            measures again.
    """
    cache = project.lw / "records" / f"baseline-{base[:12]}.json"
    name = f"baseline-{base[:12]}"
    # A second run that starts from the same commit waits here and then reads
    # what the first one measured.
    with _locked(project, name):
        if cache.exists():
            cached = json.loads(cache.read_text(encoding="utf-8"))
            # A record of a failure with no failing line is not a baseline; it is measured again.
            if not any(r["exit"] != 0 and not r["failing"] for r in cached.values()):
                return cached
        result: dict = {}
        if project.regression:
            path = project.lw / "worktrees" / name
            path.parent.mkdir(parents=True, exist_ok=True)
            with _locked(project, "git"):
                _git(project.root, "worktree", "add", "-q", "--detach", str(path), base)
            try:
                for command in project.regression:
                    code, output = _run_gate(project, path, command)
                    failing = sorted(_failing_lines(project, output))
                    if code != 0 and not failing:
                        raise BaselineError(
                            f"`{command}` exits {code} at {base[:12]} and no line of its output matches fail_line "
                            f"({project.fail_line!r}), so old failures could not be told from new ones. Its output ends: {_tail(output, 5)!r}"
                        )
                    result[command] = {"exit": code, "failing": failing}
            finally:
                with _locked(project, "git"):
                    _git(project.root, "worktree", "remove", "--force", str(path), check=False)
                    _git(project.root, "worktree", "prune", check=False)
        cache.parent.mkdir(parents=True, exist_ok=True)
        cache.write_text(json.dumps(result, indent=1), encoding="utf-8")
        return result


def check_attempt(project: Project, task: Task, worktree: Path, base_record: dict, log_dir: Path) -> tuple[str, str]:
    """Applies the task's checks to an attempt's working copy (CHK-2).

    The checks run in a fixed order and stop at the first failure. Protected
    files are compared before any gate command runs, and overlay files are
    put back first, so a worker cannot pass by changing its own tests.

    Args:
        project: The project's settings.
        task: The task being checked.
        worktree: The attempt's working copy, after the worker ended.
        base_record: The regression baseline from `baseline`.
        log_dir: Directory that receives each gate command's full output.

    Returns:
        The name of the failed check and a short detail, or two empty strings
        when every check passed. The check names are ``protected_paths``,
        ``allowed_paths``, ``no_change``, ``diff_size``, ``acceptance``,
        ``project_gate`` and ``regression``.
    """
    overlay = _overlay_files(task)
    changed = _changed_paths(worktree)

    # 1. Protected paths: overlay files must be byte-identical, and nothing
    #    else that is protected may differ from the base commit.
    tampered = [rel for rel, content in overlay.items() if not (worktree / rel).is_file() or (worktree / rel).read_bytes() != content]
    protected = [".lw/*", *project.protected, *task.protected]
    tampered += [p for p in changed if p not in overlay and _matches(p, protected)]
    if tampered:
        return "protected_paths", "changed protected files: " + ", ".join(sorted(set(tampered))[:10])

    # 2. Allowed paths: every other change must fall inside the task's list.
    work = [p for p in changed if p not in overlay]
    outside = [p for p in work if not _matches(p, task.allowed)]
    if outside:
        return "allowed_paths", "changed outside the allowed paths: " + ", ".join(outside[:10])
    if not work:
        return "no_change", "the worker changed nothing"

    # 3. Size of the change.
    lines = _changed_lines(worktree, set(overlay))
    if lines > project.bound("max_changed_lines"):
        return "diff_size", f"{lines} changed lines exceed the limit"

    # 4. Acceptance commands must exit zero.
    log_dir.mkdir(parents=True, exist_ok=True)
    for i, command in enumerate(task.acceptance, 1):
        code, output = _run_gate(project, worktree, command)
        (log_dir / f"acceptance-{i}.log").write_text(f"$ {command}\n[exit {code}]\n{output}", encoding="utf-8")
        if code != 0:
            return "acceptance", f"`{command}` exited {code}\n{_tail(output)}"

    # 5. Project-wide gate commands. They have their own check name so that a
    #    task whose own tests pass and whose only fault is here can be retried.
    for i, command in enumerate(project.gate_commands, 1):
        code, output = _run_gate(project, worktree, command)
        (log_dir / f"gate-{i}.log").write_text(f"$ {command}\n[exit {code}]\n{output}", encoding="utf-8")
        if code != 0:
            return "project_gate", f"`{command}` exited {code}\n{_tail(output)}"

    # 6. Regression commands may fail only in ways the baseline already failed.
    for i, command in enumerate(project.regression, 1):
        code, output = _run_gate(project, worktree, command)
        (log_dir / f"regression-{i}.log").write_text(f"$ {command}\n[exit {code}]\n{output}", encoding="utf-8")
        if code == 0:
            continue
        before = base_record.get(command, {"exit": 0, "failing": []})
        new = _failing_lines(project, output) - set(before["failing"])
        if before["exit"] == 0 or new:
            shown = "\n".join(sorted(new)[:20]) or _tail(output)
            return "regression", f"`{command}` has failures absent from the baseline\n{shown}"
    return "", ""


def _tail(text: str, lines: int = 40) -> str:
    """Returns the last lines of a text, which is where test tools put their summary."""
    return "\n".join(text.strip().splitlines()[-lines:])


def _prompt(project: Project, task: Task, previous: list[dict]) -> str:
    """Writes the text a worker receives for an attempt.

    Args:
        project: The project, for its rules text and project-wide gates.
        task: The task.
        previous: Records of earlier failed attempts, oldest first. Their
            failed check and detail are passed on so the next route starts
            with the failure output (CHK-6).

    Returns:
        The prompt.
    """
    parts = [
        f"Task {task.id}",
        "",
        task.goal,
        "",
        "Rules:",
        "- Work only in the current directory. It is your own copy of the project.",
        "- You may change only these paths: " + ", ".join(task.allowed),
        "- Do not change the tests or checks listed below, and nothing under .lw/.",
        "- Do not commit. The supervisor commits passing work.",
        "- The task is done only when these commands exit zero:",
        *[f"    {c}" for c in [*task.acceptance, *project.gate_commands]],
        "- Run them yourself before you finish, and stop once they pass.",
    ]
    rules = project.rules()
    if rules:
        parts += ["", "Project rules:", rules]
    if project.reference_files():
        # One index at the top, or one per library a level below it.
        indexes = sorted([*project.reference_dir.glob("INDEX.md"), *project.reference_dir.glob("*/INDEX.md")])
        parts += [
            "",
            "Reference:",
            f"- Documentation of the libraries this project uses is in {project.reference_dir} as plain text.",
            *[f"- Start with {index}." for index in indexes],
            "- Search it with Grep. Look an interface up there before you read a library's source.",
        ]
    if previous:
        parts += ["", "Earlier attempts at this task failed. Their results:"]
        for rec in previous[-3:]:
            parts += [f"- route {rec['route']}, check `{rec['check_failed']}`:", _indent(rec.get("detail", ""))]
    return "\n".join(parts)


def _indent(text: str) -> str:
    """Indents every line of a text by four spaces."""
    return "\n".join("    " + line for line in text.splitlines())


def _set_context(route: worker.Route, entry: dict) -> None:
    """Tells a local route's workers how large the server's context is.

    A worker shortens its conversation before it reaches the size it was
    told. A worker told a larger size than the server has sends prompts the
    server cannot hold.

    Args:
        route: Route to change in place.
        entry: The route's table in the project settings. Its
            `context_tokens` is the size in tokens; without it the route
            keeps the launcher's default.
    """
    if "context_tokens" in entry:
        route.extra_env["CLAUDE_CODE_MAX_CONTEXT_TOKENS"] = str(int(entry["context_tokens"]))


def _route(project: Project, name: str) -> worker.Route:
    """Turns a route name into the launcher's description of that route.

    Raises:
        ValueError: The name is not a known worker route.
    """
    if name in project.fake_routes:
        return worker.Route(name=name, model="fake", local=True, command=list(project.fake_routes[name]))
    if name == "local":
        route = worker.local_route(
            model=project.local.get("model", worker.LOCAL_MODEL_ID),
            base_url=project.local.get("base_url", worker.LOCAL_BASE_URL),
        )
        route.expect = dict(project.local.get("expect", {}))
        _set_context(route, project.local)
        return route
    if name in project.models:
        entry = project.models[name]
        route = worker.local_route(model=entry["model"], base_url=entry["base_url"], name=name)
        route.expect = dict(entry.get("expect", {}))
        _set_context(route, entry)
        return route
    if name in CLAUDE_ROUTES:
        return worker.Route(name=name, model=name, local=False)
    raise ValueError(f"unknown route: {name}")


# What a hand-off note says for each failed check: the part of the spec's
# architecture overview where the problem most likely sits, the decision the
# receiver has to make, and the files to open first. The rows mirror the table
# in Appendix A.5 of SPEC-local-worker.md and must change with it. In a file
# entry, ``{runs}`` is the task's run directory, ``{task}`` its task file,
# ``{files}`` its overlay directory and ``{settings}`` the project settings.
_ESCALATION = {
    "launch": (
        "Model servers or route",
        "Start or repair the model server of the route that failed to launch, or remove that route from the task, then run the task again.",
        ["the server's own log", "{settings} (the `[local]` and `[models.*]` tables)"],
    ),
    "settings": (
        "Model servers or route",
        "Set the server's shared settings to the values the project expects, or change `expect` in the project settings, then run the task again.",
        ["{settings} (the `expect` entry of the route)", "the server's `GET /settings` answer"],
    ),
    "bound": (
        "Worker, or a task too large or unclear for the model",
        "Decide whether to split or reword the task, raise a limit in `[bounds]`, or have the orchestrator do the work.",
        ["{transcript}", "{task}", "{settings} (the `[bounds]` table)"],
    ),
    "protected_paths": (
        "Worker went outside the task, or the task's allowed paths are too narrow",
        "Decide whether the worker's change to a protected file was needed. If it was, the task or its tests must change; if not, the task needs another worker.",
        ["{patch}", "{task} (`allowed` and `protected`)"],
    ),
    "allowed_paths": (
        "Worker went outside the task, or the task's allowed paths are too narrow",
        "Decide whether to widen the task's allowed paths or to reject the change.",
        ["{patch}", "{task} (`allowed`)"],
    ),
    "no_change": (
        "Worker",
        "Decide whether the task is clear enough to try again, or should be done by the orchestrator.",
        ["{transcript} (its end, for what the worker concluded)", "{task}"],
    ),
    "diff_size": (
        "Task too large, or the limit too low for the project",
        "Decide whether to split the task or raise `max_changed_lines`.",
        ["{patch}", "{settings} (`max_changed_lines`)"],
    ),
    "acceptance": (
        "Worker's code, or an acceptance test that asks for the wrong thing",
        "Decide whether the acceptance tests ask for the right thing. If they do, the task needs a more capable worker or the orchestrator.",
        ["{gates}", "{files}", "{patch}"],
    ),
    "project_gate": (
        "Worker's code, usually a lint or documentation warning",
        "Decide whether the gate's complaint is about the worker's code or about a supplied file, and correct whichever it is.",
        ["{gates}", "{settings} (the `[gates]` table)", "{patch}"],
    ),
    "off_limits": (
        "Worker reached for a source the project forbids",
        "Decide what follows from a worker having named a forbidden source. Its work must not be merged.",
        ["{transcript}", "{settings} (`hidden`)"],
    ),
    "regression": (
        "Worker's code broke something else, or a test that passes only sometimes",
        "Decide whether the new failure is real. If it is, the task needs another attempt; if the test is unreliable, the baseline must be recorded again.",
        ["{gates}", "the baseline files in .lw/records/"],
    ),
    "route_skipped": (
        "Records and routing",
        "Decide whether the skipped route should be tried again for this kind of task, by changing `[routing]`.",
        ["the output of `lw query` for that route and kind", "{settings} (the `[routing]` table)"],
    ),
}

# Used when a failed check has no row of its own.
_ESCALATION_DEFAULT = (
    "Supervisor or sandbox",
    "Decide how to proceed: the failed check is not one the supervisor has guidance for.",
    ["{transcript}", "{task}"],
)


def _handoff(project: Project, task: Task, who: str, attempts: list[dict]) -> Path:
    """Writes the note that passes a task to the orchestrator or to the user.

    The note is readable without the conversation that led to it and gives,
    in this order, what DOC-3 of the spec requires: what is needed from the
    reader, the part of the architecture overview concerned, what was tried,
    and the files to open first.

    Args:
        project: The project.
        task: The task being handed over.
        who: The receiver, one of `HANDOFF_ROUTES`.
        attempts: The attempts of the run that ended in this hand-off, oldest
            first.

    Returns:
        The note's path. A desktop notification is also sent for the user
        when the desktop offers one.
    """
    note = project.lw / "inbox" / who / f"{task.id}.md"
    note.parent.mkdir(parents=True, exist_ok=True)
    last = attempts[-1] if attempts else {}
    check = last.get("check_failed", "")
    part, decision, files = _ESCALATION.get(check.split(":")[0], _ESCALATION_DEFAULT)
    name = f"{task.id}-a{last['n']}" if last.get("n") else ""
    run_dir = project.lw / "runs" / task.id
    places = {
        "runs": str(run_dir),
        "task": str(project.lw / "tasks" / f"{task.id}.toml"),
        "files": str(project.lw / "tasks" / f"{task.id}.files"),
        "settings": str(project.lw / "project.toml"),
        "transcript": last.get("transcript") or f"the transcripts in {run_dir}",
        "patch": last.get("patch") or f"the patches in {run_dir}",
        "gates": f"the check output in {run_dir / (name + '-gates')}" if name else f"the check output in {run_dir}",
    }
    lines = [
        f"# Task {task.id} needs {who}",
        "",
        f"Project: {project.root}",
        "",
        "## 1. Needed from you",
        "",
        f"The task's last attempt failed the check `{check or 'none'}`. {decision}",
        "",
        "## 2. Where the problem sits",
        "",
        f"{part}. This is the part named in Appendix A.5 of SPEC-local-worker.md for a failed `{check or 'none'}`.",
        "",
        "## 3. Tried and ruled out",
        "",
    ]
    for rec in attempts:
        first = (rec.get("detail") or "").strip().splitlines()[:1]
        figures = f"{rec.get('num_turns', 0)} turns, {rec.get('wall_s', 0)} s" if rec.get("route_attempt") else "not started"
        lines.append(f"- {rec['route']}, attempt {rec['route_attempt']} ({figures}): failed `{rec['check_failed']}`. {first[0] if first else ''}")
    if not attempts:
        lines.append("- No worker route was tried.")
    lines += ["", "## 4. Files to open first", ""]
    lines += [f"{i}. {entry.format(**places)}" for i, entry in enumerate(files, 1)]
    lines += ["", "## Goal of the task", "", task.goal, "", "## Output of each failed attempt", ""]
    for rec in attempts:
        lines += [
            f"### {rec['route']} attempt {rec['route_attempt']}: failed `{rec['check_failed']}`",
            "",
            "```",
            rec.get("detail", ""),
            "```",
            f"Patch: {rec.get('patch', 'none')}  ",
            f"Transcript: {rec.get('transcript', 'none')}",
            "",
        ]
    note.write_text("\n".join(lines), encoding="utf-8")
    if who == "jim" and shutil.which("notify-send"):
        subprocess.run(
            ["notify-send", "Coding task needs a decision", f"{task.id}: see {note}"],
            check=False,
            capture_output=True,
        )
    return note


def _names_hidden(project: Project, transcript: Path) -> list[str]:
    """Finds the hidden paths a worker named in its tool calls (SAFE-9).

    Only what the worker asked a tool to do is searched, not what tools
    printed back, so a hidden name that appears in a file the worker read
    legitimately does not count.

    Args:
        project: The project, for its list of hidden paths.
        transcript: The worker's event stream.

    Returns:
        The hidden entries whose full path or file name appears in a tool
        call, in settings order. Empty when the project hides nothing.
    """
    if not project.hidden or not transcript.exists():
        return []
    needles = {entry: {str(Path(entry).expanduser()), Path(entry).name} for entry in project.hidden}
    found: set[str] = set()
    with open(transcript, encoding="utf-8", errors="replace") as fh:
        for line in fh:
            try:
                event = json.loads(line)
            except ValueError:
                continue
            message = event.get("message") if isinstance(event, dict) else None
            if event.get("type") != "assistant" or not isinstance(message, dict):
                continue
            for block in message.get("content") or []:
                if block.get("type") != "tool_use":
                    continue
                call = json.dumps(block.get("input"))
                found |= {entry for entry, words in needles.items() if any(w and w in call for w in words)}
    return [entry for entry in project.hidden if entry in found]


def _highest_attempt(project: Project, task_id: str, earlier: list[dict]) -> int:
    """Finds the highest attempt number a task has already used.

    Attempt numbers name transcripts, patches and branches. A number is never
    used twice, so a second run of a task leaves the first run's files alone.

    Args:
        project: The project.
        task_id: The task's name.
        earlier: The attempts listed in the task's outcome so far.

    Returns:
        The highest number found among the outcome's attempts, the files in
        the task's run directory and the task's branches. Zero when the task
        has not run.
    """
    pattern = re.compile(rf"{re.escape(task_id)}-a(\d+)(?:[.-].*)?")
    names = [p.name for p in (project.lw / "runs" / task_id).glob("*")]
    names += [b.strip().removeprefix("lw/") for b in _git(project.root, "branch", "--format=%(refname:short)", "--list", f"lw/{task_id}-a*").splitlines()]
    used = [int(m.group(1)) for m in map(pattern.fullmatch, names) if m]
    used += [int(rec["n"]) for rec in earlier if rec.get("n")]
    return max(used, default=0)


def run_task(project: Project, task_id: str, base: str | None = None, routes: list[str] | None = None) -> dict:
    """Takes one task through its routes until it passes or reaches a hand-off.

    A task may be run more than once. Each call is one run. A later run keeps
    the attempts, transcripts, patches and branches of the earlier ones, and
    continues their attempt numbers.

    Several calls may be under way in one project at once, from separate
    processes, as long as each has a different task. An attempt on a local
    model server waits until no other run is using that server.

    Args:
        project: The project's settings.
        task_id: The task's name.
        base: Commit every attempt starts from. None takes the commit the
            main checkout has checked out when this call begins.
        routes: Route order for this run only, in place of the task's and
            the project's. It is how one model is measured on a task without
            a more capable route taking the task over. None uses the task's
            order, or else the project's.

    Returns:
        The task's outcome, which is also written to the outcomes directory.
        Its ``state`` is ``passed`` or ``handed_off`` and describes this run.
        An interrupted run does not return; the outcome it writes has the
        state ``interrupted``.
        A passed task names its branch and its review level. A handed-off
        task names who has it and the check that failed last. ``attempts``
        lists the attempts of every run, oldest first, each with the number
        of its run as ``run`` and its attempt number as ``n``.

    Raises:
        FileNotFoundError: The task file does not exist.
        ValueError: The task file is incomplete or names an unknown route.
        BusyError: Another run of the same task is under way.
        SandboxError: No sandbox can be started. No attempt is made.
        BaselineError: The project's regression baseline cannot be recorded;
            see `baseline`. No attempt is made.
        NotReadyError: A task this one needs is not merged into the commit
            the attempts start from, or an amendment that changes the scope
            is proposed and names a requirement the task serves. No attempt
            is made and nothing is recorded.
        TraceError: The task names a milestone of a project that has plan
            files, and the trace of that milestone has findings. No attempt is
            made and nothing is recorded.
        KeyboardInterrupt: The run was interrupted. Before this is raised
            again, the worker is stopped, the attempt under way is recorded
            with the failed check ``interrupted`` and a patch of its work,
            its working copy is removed, and the outcome is written. The
            task can then be run again or reviewed as a takeover.
    """
    with _locked(project, f"task-{task_id}", wait=False):
        return _run_task(project, task_id, base, routes)


def _open_board(project: Project) -> tracker.FileTracker:
    """Opens the tracker the project's settings name.

    Args:
        project: The project whose settings say which tracker to use.

    Returns:
        The tracker.

    Raises:
        ValueError: The settings name no such tracker or leave out what it needs.
    """
    return tracker.open_tracker(project.root, project.lw, project.tracker, project.kata)


def _tell_board(report: Callable[..., None], task_id: str, *args: str) -> None:
    """Passes a run's progress to the tracker without letting a tracker fault stop the run.

    Args:
        report: The tracker call to make: its `claim`, `close` or `needs_review`.
        task_id: The task's name.
        *args: The further arguments of that call.

    Side effects:
        Prints one warning line to standard error when the tracker fails.
    """
    try:
        report(task_id, *args)
    except tracker.TrackerError as exc:
        # The task and outcome files are the record and the supervisor has
        # written them, so a tracker that is down must not fail or interrupt
        # the run. A later `lw tickets` brings the tracker in line again.
        print(f"lw run: warning: the tracker did not record {task_id}: {exc}; `lw tickets` repairs it", file=sys.stderr)


def _run_task(project: Project, task_id: str, base: str | None, routes: list[str] | None) -> dict:
    """Does the work of `run_task` while the caller holds the task's lock."""
    task = load_task(project, task_id)
    _require_trace(project, task_id)
    base = _git(project.root, "rev-parse", base or "HEAD").strip()
    board = _open_board(project)
    # This run holds the task's lock, so the board reports the task as
    # running; what stops the run is a need that is not met.
    unmet = [text for text in (board.unmet(need, base) for need in board.needs(task_id)) if text]
    # A proposed amendment that changes the scope holds back the tasks that serve its requirements.
    serves = tomllib.loads((project.lw / "tasks" / f"{task_id}.toml").read_text(encoding="utf-8")).get("serves", [])
    unmet += [f"the answer to amendment {a}" for a in triage.holding(project.lw, [str(r) for r in serves])]
    if unmet:
        raise NotReadyError(f"task {task_id} cannot start: {'; '.join(unmet)}")
    _tell_board(board.claim, task_id)
    base_record = baseline(project, base)
    store = project.lw / "records" / "attempts.jsonl"
    run_dir = project.lw / "runs" / task.id
    window = int(project.routing.get("window", 10))
    min_yield = float(project.routing.get("min_yield", 0.5))

    out = project.lw / "outcomes" / f"{task.id}.json"
    earlier: list[dict] = []
    if out.exists():
        earlier = json.loads(out.read_text(encoding="utf-8")).get("attempts", [])
        for rec in earlier:
            # Outcomes written before runs were numbered hold a single run.
            rec.setdefault("run", 1)
    run_no = max((rec["run"] for rec in earlier), default=0) + 1
    n = _highest_attempt(project, task.id, earlier)

    # The attempts of this run only: they are what the next worker and a
    # hand-off note are told about. An earlier run may have had another goal.
    attempts: list[dict] = []
    outcome = {"task": task.id, "kind": task.kind, "digest": task.digest, "base": base, "run": run_no,
               "attempts": earlier + attempts}

    def _record(rec: dict) -> None:
        """Adds one attempt of this run to the outcome."""
        rec.update(run=run_no)
        attempts.append(rec)
        outcome["attempts"] = earlier + attempts

    def _save() -> None:
        """Writes the outcome to the outcomes directory."""
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(outcome, indent=1), encoding="utf-8")

    # The attempt whose worker or checks are running now, empty between attempts.
    under_way: dict = {}
    try:
        for route_name in routes or task.routes or project.routes:
            if route_name in HANDOFF_ROUTES:
                note = _handoff(project, task, route_name, attempts)
                outcome.update(
                    state="handed_off",
                    waiting_on=route_name,
                    note=str(note),
                    check_failed=attempts[-1]["check_failed"] if attempts else "",
                )
                break
            route = _route(project, route_name)
            # A route that keeps failing this kind of task is skipped (CHK-8).
            fpy, count = records.first_pass_yield(store, route_name, task.kind, window)
            if count >= window and fpy < min_yield:
                _record(
                    {"route": route_name, "route_attempt": 0, "passed": False, "check_failed": "route_skipped",
                     "detail": f"first-pass yield {fpy:.0%} over the last {count} {task.kind} tasks"}
                )
                continue
            limit = project.attempts(route_name)
            # Limits are read per route: a slow model needs more time than a fast one.
            bounds = worker.Bounds(
                max_turns=int(project.bound("max_turns", route_name)),
                timeout_s=float(project.bound("timeout_s", route_name)),
                stall_turns=int(project.bound("stall_turns", route_name)),
                repeat_calls=int(project.bound("repeat_calls", route_name)),
                idle_s=float(project.bound("idle_s", route_name)),
                thinking_cap_tokens=int(project.bound("thinking_cap_tokens", route_name)),
                capped_replies=int(project.bound("capped_replies", route_name)),
            )
            gate_retries = int(project.routing.get("gate_retries", 1))
            route_attempt = 0
            while route_attempt < limit:
                route_attempt += 1
                n += 1
                name = f"{task.id}-a{n}"
                under_way = {"route": route, "route_attempt": route_attempt, "name": name, "n": n, "began": time.time()}
                rec = _attempt(project, task, route, route_attempt, name, base, base_record, bounds, run_dir, attempts)
                rec.update(n=n)
                _record(rec)
                records.append(store, rec)
                under_way = {}
                if rec["passed"]:
                    passed_so_far = sum(1 for r in records.load(store) if r.get("passed"))
                    every = int(project.routing.get("close_review_every", 5))
                    outcome.update(
                        state="passed",
                        route=route_name,
                        branch=rec["branch"],
                        commit=rec["commit"],
                        # Passing is not the same as correct: every passed task
                        # waits for a comparison with its goal (CHK-7).
                        review="close" if every and passed_so_far % every == 0 else "normal",
                        waiting_on="orchestrator-review",
                    )
                    break
                if rec["check_failed"] == "settings":
                    # A server set up differently from what the project expects is
                    # a fault of the set-up, not of the model. Passing the task to
                    # a more capable route would hide it and spend that route.
                    note = _handoff(project, task, "orchestrator", attempts)
                    outcome.update(state="handed_off", waiting_on="orchestrator", note=str(note), check_failed="settings")
                    break
                if rec["check_failed"] == "launch":
                    break
                # Work that passed its own tests and failed only a project-wide
                # gate is close to done, so the same route gets another try.
                if rec["check_failed"] == "project_gate" and gate_retries > 0:
                    gate_retries -= 1
                    limit += 1
            if outcome.get("state"):
                break
        else:
            note = _handoff(project, task, "jim", attempts)
            outcome.update(state="handed_off", waiting_on="jim", note=str(note),
                           check_failed=attempts[-1]["check_failed"] if attempts else "")
    except KeyboardInterrupt:
        # A run stopped by hand must still leave an outcome: without one the
        # work the orchestrator then finishes itself cannot be reviewed.
        if under_way:
            rec = _interrupted_attempt(project, task, under_way["route"], under_way["route_attempt"], under_way["name"],
                                       under_way["began"], run_dir)
            rec.update(n=under_way["n"])
            _record(rec)
            records.append(store, rec)
        outcome.update(state="interrupted", waiting_on="orchestrator", check_failed="interrupted")
        _save()
        _tell_board(board.needs_review, task_id, "interrupted")
        raise

    _save()
    if outcome.get("state") == "passed":
        _tell_board(board.close, task_id, f"commit {outcome.get('commit', '')}")
    else:
        _tell_board(board.needs_review, task_id, outcome.get("check_failed", ""))
    return outcome


def _interrupted_attempt(
    project: Project,
    task: Task,
    route: worker.Route,
    route_attempt: int,
    name: str,
    began: float,
    run_dir: Path,
) -> dict:
    """Records an attempt that an interrupt of the supervisor cut short, and clears it away.

    Args:
        project: The project's settings.
        task: The task.
        route: The worker route the attempt used.
        route_attempt: Which attempt on this route it was, counted from one.
        name: Name of the attempt's working copy and branch.
        began: When the attempt began, in seconds since the epoch. Unlike a
            finished attempt's ``date``, this includes any wait for a busy
            model server.
        run_dir: Directory of this task's transcripts, gate logs and patches.

    Returns:
        The attempt's record with the failed check ``interrupted``. It holds
        the turns counted in the transcript when a worker had started, and
        the patch file when a working copy existed.

    Side effects:
        Writes the patch, then removes the attempt's working copy and branch.
    """
    transcript = run_dir / f"{name}.jsonl"
    run = worker.WorkerRun(route=route.name, model=route.model, stopped_by="interrupted",
                           wall_s=round(time.time() - began, 1))
    if transcript.exists():
        run.transcript = str(transcript)
        worker._fill_from_transcript(run, transcript)
    rec = {
        "date": datetime.datetime.fromtimestamp(began).isoformat(timespec="seconds"),
        "task": task.id,
        "kind": task.kind,
        "purpose": task.purpose,
        "digest": task.digest,
        "route_attempt": route_attempt,
        "passed": False,
        "check_failed": "interrupted",
        "detail": "the supervisor was interrupted while this attempt was under way; no check judged its work",
        "reference": bool(project.reference_files()),
        **run.to_dict(),
    }
    rec.pop("result_text", None)
    worktree = project.lw / "worktrees" / name
    if worktree.exists():
        patch = run_dir / f"{name}.patch"
        _git(worktree, "add", "-A", "-N", check=False)
        patch.write_text(_git(worktree, "diff", "HEAD", check=False), encoding="utf-8")
        rec["patch"] = str(patch)
    _drop_worktree(project, name, keep_branch=False)
    return rec


def _attempt(
    project: Project,
    task: Task,
    route: worker.Route,
    route_attempt: int,
    name: str,
    base: str,
    base_record: dict,
    bounds: worker.Bounds,
    run_dir: Path,
    previous: list[dict],
) -> dict:
    """Runs one attempt: a fresh working copy, a worker, the checks, then cleanup.

    Args:
        project: The project's settings.
        task: The task.
        route: The worker route to use.
        route_attempt: Which attempt on this route this is, counted from one.
        name: Name of the attempt's working copy and branch.
        base: Commit the attempt starts from.
        base_record: The regression baseline at that commit.
        bounds: Limits on the worker run.
        run_dir: Directory for this task's transcripts, gate logs and patches.
        previous: Earlier attempts, whose failures are passed to the worker.

    Returns:
        The attempt's record. A passing attempt leaves its work committed on
        its branch. A failing attempt leaves a patch file and no branch. An
        attempt on a real local route also records the server's shared
        settings as ``server_settings``, and one whose server differs from
        the route's expected settings fails the check ``settings`` before any
        worker starts. Such an attempt also records as ``waited_s`` the
        seconds it waited for another run to finish with the server; its
        ``date`` is the moment the wait ended.
    """
    with contextlib.ExitStack() as server:
        waited = None
        if route.local and route.command is None:
            # A local server answers one request at a time. Routes that share
            # an address share a server, so the lock is named by the address.
            waited = server.enter_context(_locked(project, f"server-{route.base_url}"))
        rec, worktree, run = _start_attempt(project, task, route, route_attempt, name, base, bounds, run_dir, previous)
        if waited is not None:
            rec["waited_s"] = round(waited, 1)
    if worktree is None or run is None:
        return rec
    return _finish_attempt(project, task, route, route_attempt, name, base_record, bounds, run_dir, rec, worktree, run)


def _start_attempt(
    project: Project,
    task: Task,
    route: worker.Route,
    route_attempt: int,
    name: str,
    base: str,
    bounds: worker.Bounds,
    run_dir: Path,
    previous: list[dict],
) -> tuple[dict, Path | None, worker.WorkerRun | None]:
    """Makes an attempt's working copy and runs its worker to the end.

    The arguments are those of `_attempt`.

    Returns:
        The attempt's record so far, the working copy and the worker's run.
        The last two are None when no worker ran: the record then names the
        failed check ``settings`` or ``launch``.
    """
    rec = {
        "date": datetime.datetime.now().isoformat(timespec="seconds"),
        "task": task.id,
        "kind": task.kind,
        "purpose": task.purpose,
        "digest": task.digest,
        "route_attempt": route_attempt,
        "passed": False,
        "check_failed": "",
        "detail": "",
        # Whether the worker was pointed at library documentation, so that
        # attempts with and without it can be compared.
        "reference": bool(project.reference_files()),
    }
    if route.local and route.command is None:
        rec["server_settings"] = worker.server_settings(route.base_url)
        wrong = worker.settings_mismatch(route.expect, rec["server_settings"])
        if wrong:
            detail = f"the server at {route.base_url} is not set up as the project expects: " + "; ".join(wrong)
            rec.update(route=route.name, model=route.model, check_failed="settings", detail=detail)
            return rec, None, None
    worktree = _make_worktree(project, task, name, base)
    failed_before = [r for r in previous if r.get("check_failed") and r.get("route_attempt")]
    try:
        run = worker.run_worker(
            _prompt(project, task, failed_before),
            worktree,
            route,
            run_dir / f"{name}.jsonl",
            project.allowed_tools,
            bounds,
            writable=project.writable(worktree) if sandbox.available() else None,
            hidden=project.hidden_paths(worktree),
        )
    except worker.ModelNotLoadedError as exc:
        _drop_worktree(project, name, keep_branch=False)
        rec.update(route=route.name, model=route.model, check_failed="launch", detail=str(exc))
        return rec, None, None
    rec.update(run.to_dict())
    rec.pop("result_text", None)
    return rec, worktree, run


def _finish_attempt(
    project: Project,
    task: Task,
    route: worker.Route,
    route_attempt: int,
    name: str,
    base_record: dict,
    bounds: worker.Bounds,
    run_dir: Path,
    rec: dict,
    worktree: Path,
    run: worker.WorkerRun,
) -> dict:
    """Checks a finished worker's working copy and keeps or discards the work.

    This runs after the model server is released, so another run's worker can
    use the server while this attempt's checks run.

    Args:
        project: The project's settings.
        task: The task.
        route: The worker route that was used.
        route_attempt: Which attempt on this route this is, counted from one.
        name: Name of the attempt's working copy and branch.
        base_record: The regression baseline at the attempt's base commit.
        bounds: Limits the worker ran under.
        run_dir: Directory for this task's transcripts, gate logs and patches.
        rec: The attempt's record from `_start_attempt`, completed here.
        worktree: The attempt's working copy.
        run: The worker's run.

    Returns:
        The completed record, as `_attempt` describes it.
    """
    # The checks decide, not how the worker ended. Measured on the local model:
    # a worker often finishes the change and then idles until a bound stops it.
    check, detail = check_attempt(project, task, worktree, base_record, run_dir / f"{name}-gates")
    named = _names_hidden(project, run_dir / f"{name}.jsonl")
    if named:
        # This outranks every other result: work that may rest on a source the
        # project put off limits is not accepted even when its tests pass.
        check = "off_limits"
        detail = "the worker named hidden paths in a tool call: " + ", ".join(named) + ". Report this attempt to the user."
    elif check and run.stopped_by:
        detail = f"the worker was stopped after {run.wall_s} s; its work then failed `{check}`: {detail}"
        check = f"bound:{run.stopped_by}"
    elif check and run.num_turns >= bounds.max_turns:
        detail = f"(the worker used all {bounds.max_turns} turns)\n{detail}"

    if check:
        patch = run_dir / f"{name}.patch"
        _git(worktree, "add", "-A", "-N", check=False)
        patch.write_text(_git(worktree, "diff", "HEAD", check=False), encoding="utf-8")
        _drop_worktree(project, name, keep_branch=False)
        rec.update(check_failed=check, detail=detail, patch=str(patch))
        return rec

    _git(worktree, "add", "-A")
    _git(
        worktree, "-c", "user.name=lw-supervisor", "-c", "user.email=lw-supervisor@localhost",
        "commit", "-q", "-m", f"{task.id}: work by route {route.name}, attempt {route_attempt}\n\nUnreviewed worker output. Task digest {task.digest}.",
    )
    commit = _git(worktree, "rev-parse", "HEAD").strip()
    _drop_worktree(project, name, keep_branch=True)
    rec.update(passed=True, branch=f"lw/{name}", commit=commit)
    return rec


def _attempt_number(rec: dict) -> int:
    """Returns an attempt's number, or zero for a record that was never started.

    Records written before attempts carried their number are numbered from
    the name of their branch or transcript.
    """
    if rec.get("n"):
        return int(rec["n"])
    for key in ("branch", "transcript", "patch"):
        found = re.search(r"-a(\d+)(?:\.\w+)?$", rec.get(key) or "")
        if found:
            return int(found.group(1))
    return 0


# The kinds a recorded defect can have. A defect is written as its kind, a
# colon and the description, so that defects can be counted by kind. A task
# gap is a fault of the task text and not of the worker.
DEFECT_KINDS = ("wrong behaviour", "wrong interface", "comment", "unneeded code", "task gap")


def defect_kind(defect: str) -> str | None:
    """Reads the kind a recorded defect was given.

    Args:
        defect: One defect as recorded, in any form.

    Returns:
        The kind, one of `DEFECT_KINDS`, when the text starts with it and a
        colon and a description follows. None otherwise, which is the case
        for every defect recorded before kinds were required.
    """
    head, colon, rest = defect.partition(":")
    return head.strip() if colon and head.strip() in DEFECT_KINDS and rest.strip() else None


def review_task(
    project: Project,
    task_id: str,
    verdict: str,
    note: str = "",
    defects: list[str] | None = None,
    attempt: int | None = None,
    takeover: str | None = None,
) -> dict:
    """Records the orchestrator's verdict on a task's work (CHK-7).

    The verdict is stored with the task's outcome and appended to the review
    records, from which the escaped-defect rate is computed. A later verdict
    on the same task replaces the earlier one in the outcome and in the rate.

    Three kinds of work can be reviewed. With neither ``attempt`` nor
    ``takeover``, it is the attempt that passed in the task's latest run.
    With ``attempt``, it is that passing attempt of any run, which is how
    work is reviewed after a later run of the same task failed. With
    ``takeover``, it is work the orchestrator finished itself after the
    task was handed off.

    Args:
        project: The project's settings.
        task_id: The task's name.
        verdict: ``accept`` when the work is fit to merge, as written or
            after the orchestrator's own corrections, or ``reject`` when it
            is not merged.
        note: What the review found, in a sentence or two.
        defects: One entry per defect that passed every check and was found
            in review, each written as a kind from `DEFECT_KINDS`, a colon
            and the description. None or an empty list means none was found.
        attempt: Number of the passing attempt under review, as in its branch
            name. None selects by the rules above.
        takeover: Commit that holds the orchestrator's finished work, in any
            form git resolves. None means the work is a worker's.

    Returns:
        The review record. Its ``route`` is ``orchestrator`` for a takeover.
        Its ``amendments`` lists the IDs of the amendments proposed for the
        defects of the kind ``task gap``, one each, with the defect's text as
        title and text, the task's requirements and no change of scope.

    Raises:
        FileNotFoundError: The task has no outcome yet.
        ValueError: The verdict is not one of the two words, a defect does
            not start with a kind or has no description, both ``attempt``
            and ``takeover`` are given, the named attempt does not exist or
            did not pass, the takeover commit does not exist, or the task's
            latest run did not pass and neither argument says what to review.
    """
    if verdict not in ("accept", "reject"):
        raise ValueError(f"verdict must be accept or reject, not {verdict!r}")
    for defect in defects or []:
        if defect_kind(defect) is None:
            raise ValueError(f"a defect starts with its kind and a colon, one of: {'; '.join(DEFECT_KINDS)}. Got {defect!r}")
    if attempt is not None and takeover is not None:
        raise ValueError("give an attempt or a takeover commit, not both")
    path = project.lw / "outcomes" / f"{task_id}.json"
    outcome = json.loads(path.read_text(encoding="utf-8"))
    passed = {_attempt_number(a): a for a in outcome["attempts"] if a.get("passed")}
    started = len([a for a in outcome["attempts"] if a.get("route_attempt")])
    level = outcome.get("review", "normal")
    if takeover is not None:
        try:
            commit = _git(project.root, "rev-parse", "--verify", f"{takeover}^{{commit}}").strip()
        except subprocess.CalledProcessError as exc:
            raise ValueError(f"takeover commit {takeover!r} does not exist in {project.root}") from exc
        # Work that no check passed is always examined closely.
        subject = {"route": "orchestrator", "branch": "", "commit": commit, "attempt": 0}
        level = "close"
    elif attempt is not None:
        if attempt not in passed:
            raise ValueError(f"task {task_id} has no passing attempt {attempt}; passing attempts: {sorted(passed) or 'none'}")
        rec = passed[attempt]
        subject = {"route": rec.get("route", ""), "branch": rec.get("branch", ""), "commit": rec.get("commit", ""), "attempt": attempt}
    elif outcome.get("state") == "passed":
        number = next((n for n, a in passed.items() if a.get("branch") == outcome.get("branch")), 0)
        subject = {"route": outcome.get("route", ""), "branch": outcome.get("branch", ""), "commit": outcome.get("commit", ""),
                   "attempt": number}
    elif passed:
        raise ValueError(f"the latest run of task {task_id} did not pass; name an earlier passing attempt with --attempt, one of {sorted(passed)}")
    else:
        raise ValueError(f"task {task_id} has no passing attempt; if you finished it yourself, name the commit with --takeover")
    review = {
        "date": datetime.datetime.now().isoformat(timespec="seconds"),
        "task": task_id,
        "kind": outcome.get("kind", ""),
        **subject,
        "attempts": started,
        "level": level,
        "verdict": verdict,
        "defects": list(defects or []),
        "note": note,
    }
    # A task gap is a fault of the specification or the task text, so it is also proposed as an amendment.
    task_file = project.lw / "tasks" / f"{task_id}.toml"
    serves = [str(r) for r in tomllib.loads(task_file.read_text(encoding="utf-8")).get("serves", [])] if task_file.is_file() else []
    review["amendments"] = [
        triage.propose_amendment(project.root, project.lw, text, text, serves, False, check_known=False)[0]
        for defect in review["defects"]
        if defect_kind(defect) == "task gap"
        for text in [defect.partition(":")[2].strip()]
    ]
    outcome.update(
        verdict=verdict,
        review_note=note,
        defects=review["defects"],
        reviewed=subject,
        waiting_on="merge" if verdict == "accept" else "orchestrator",
    )
    path.write_text(json.dumps(outcome, indent=1), encoding="utf-8")
    records.append(project.lw / "records" / "reviews.jsonl", review)
    return review


def build_reference(project: Project) -> list[tuple[str, int, str]]:
    """Builds the documentation of the project's libraries that workers are pointed at.

    The project's ``reference`` commands run one after another in the main
    checkout, confined like a gate command, and write into the reference
    directory, which is emptied first. The run stops at the first command
    that fails.

    Args:
        project: The project's settings.

    Returns:
        One entry per command that ran: the command, its exit status and the
        end of its output. A command over the gate time limit has status 124.
    """
    target = project.reference_dir
    shutil.rmtree(target, ignore_errors=True)
    target.mkdir(parents=True)
    # Generated files: kept out of the project's history whatever the
    # project's own ignore rules say.
    (target / ".gitignore").write_text("*\n", encoding="utf-8")
    # The supervisor's own directory is on the module path, so a command can
    # run the converter as `python3 -m lw.apidoc`.
    here = str(Path(__file__).resolve().parent.parent)
    env = {**os.environ, "LW_REFERENCE_DIR": str(target),
           "PYTHONPATH": os.pathsep.join(filter(None, [here, os.environ.get("PYTHONPATH", "")]))}
    results = []
    for command in project.reference:
        cmd = ["sh", "-c", command]
        if sandbox.available():
            cmd = sandbox.wrap(cmd, project.writable(project.root), project.root, project.hidden_paths(project.root))
        try:
            done = subprocess.run(cmd, cwd=project.root, env=env, capture_output=True, text=True,
                                  timeout=project.bound("gate_timeout_s"), check=False)
            code, output = done.returncode, done.stdout + done.stderr
        except subprocess.TimeoutExpired as exc:
            code, output = 124, f"timed out after {exc.timeout} s"
        results.append((command, code, _tail(output, 15)))
        if code != 0:
            break
    return results


def reviews_report(project: Project) -> str:
    """Writes the project's review log as a Markdown table with the escaped-defect rate.

    Args:
        project: The project's settings.

    Returns:
        The report. Each task appears once, with its latest verdict. The
        closing lines give the share of reviewed tasks in which review found
        at least one defect and, when there is any defect, the number of
        defects of each kind and of those recorded without a kind.
    """
    latest: dict[str, dict] = {}
    for review in records.load(project.lw / "records" / "reviews.jsonl"):
        latest[review["task"]] = review
    lines = ["| Task | Route, attempts | Review | Verdict | Defects | Note |", "| --- | --- | --- | --- | --- | --- |"]
    for task_id in sorted(latest):
        r = latest[task_id]
        defects = "<br>".join(r["defects"]) or "none"
        lines.append(f"| {task_id} | {r['route']}, {r['attempts']} | {r['level']} | {r['verdict']} | {defects} | {r['note']} |")
    flawed = sum(1 for r in latest.values() if r["defects"])
    lines += ["", f"Reviewed tasks: {len(latest)}. With at least one defect that passed every check: {flawed}."]
    kinds = [defect_kind(d) for r in latest.values() for d in r["defects"]]
    if kinds:
        counts = [f"{k} {kinds.count(k)}" for k in DEFECT_KINDS] + [f"without a kind {kinds.count(None)}"]
        lines.append(f"Defects by kind: {', '.join(counts)}.")
    return "\n".join(lines)


def _interrupt_on_signal(signum: int, frame: object) -> None:
    """Turns a request to stop the process into an interrupt of the run under way.

    Args:
        signum: The signal received.
        frame: Where the program was when it arrived. Not used.

    Raises:
        KeyboardInterrupt: Always, so `run_task` clears up and writes the
            task's outcome before the process ends.

    Side effects:
        Further signals of the same kind are ignored, so a second request
        does not cut the clearing up short.
    """
    signal.signal(signum, signal.SIG_IGN)
    raise KeyboardInterrupt


def main(argv: list[str] | None = None) -> int:
    """Runs the supervisor's command line.

    Args:
        argv: Command-line arguments without the program name. None reads the
            process's own arguments.

    Returns:
        The process exit status. ``sync`` returns one when it cannot set the
        project up, or under ``--check`` when anything would change; ``doctor``
        returns one when a check is ``missing``. It is one when a task given to ``run`` did
        not pass or could not start, when ``trace`` finds a gap or cannot read the plan, when ``triage`` cannot record what it is given, when ``review`` refused the verdict, when a
        ``reference`` command failed or none is set, and when ``queue``, ``ready``
        or ``tickets`` could not open the tracker or the tracker failed, and when ``queue --write``
        finds the markers of its region missing or cannot use the file. ``plan check`` prints one
        line per finding and returns one when there is any; ``plan render`` returns one when it cannot write the table. ``tickets`` prints
        what it changed, or ``nothing to change``; ``ready`` runs the same work first and prints
        the names of the tasks the tracker offers. It is 130 when ``run``
        was interrupted from the keyboard or by SIGTERM; the task under way
        then has an outcome and the tasks after it are not started.
        Otherwise it is zero.

    Side effects:
        While ``run`` works, SIGTERM is handled like an interrupt from the
        keyboard. The earlier handler is put back before returning.
    """
    ap = argparse.ArgumentParser(prog="lw.supervisor", description="Run coding tasks on checked workers.")
    ap.add_argument("--project", type=Path, default=Path.cwd(), help="the project's main checkout")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sync = sub.add_parser("sync", help="set the project up from the system's templates, or bring it up to date with them, and record the baseline")
    sync.add_argument("--template", metavar="NAME", help="the kind of project; default: the one the project was set up with")
    sync.add_argument("--check", action="store_true", help="write nothing, print what would change, and exit 1 when anything would")
    doctor_cmd = sub.add_parser("doctor", help="say whether the project is ready for a worker, one line per check")
    doctor_cmd.add_argument("--quick", action="store_true", help="skip the regression and gate commands")
    run = sub.add_parser("run", help="run tasks one after another")
    run.add_argument("tasks", nargs="+")
    run.add_argument("--base", help="commit every attempt starts from; default: the main checkout's current commit")
    run.add_argument("--routes", help="route order for this run only, separated by commas, in place of the task's and the project's")
    review = sub.add_parser("review", help="record the verdict of a review of passed work")
    review.add_argument("task")
    review.add_argument("verdict", choices=["accept", "reject"])
    review.add_argument("--note", default="", help="what the review found")
    review.add_argument("--defect", action="append", default=[],
                        help=f"one defect that passed every check, as KIND: TEXT; repeatable. Kinds: {'; '.join(DEFECT_KINDS)}")
    review.add_argument("--attempt", type=int, help="number of the passing attempt under review, when it is not the latest run's")
    review.add_argument("--takeover", metavar="COMMIT", help="review work the orchestrator finished itself, held by this commit")
    triage_cmd = sub.add_parser("triage", help="turn a finding into a draft task or a proposed amendment, or record the answer to one")
    triage_sub = triage_cmd.add_subparsers(dest="triage_cmd", required=True)
    defect = triage_sub.add_parser("defect", help="write a draft task for a defect found in the work of a task")
    defect.add_argument("task", help="the task whose work has the defect")
    defect.add_argument("--title", required=True)
    defect.add_argument("--text", required=True)
    amend = triage_sub.add_parser("amendment", help="propose a change to the specification, which has a gap or a conflict")
    amend.add_argument("--title", required=True)
    amend.add_argument("--text", required=True)
    amend.add_argument("--requirement", action="append", default=[], metavar="ID", help="a requirement concerned; repeatable")
    amend.add_argument("--scope", action="store_true", help="the change alters the scope: holds back the tasks of the requirements and asks the user")
    answer = triage_sub.add_parser("answer", help="record the user's answer to a proposed amendment")
    answer.add_argument("id")
    answer.add_argument("decision", choices=["approve", "decline"])
    answer.add_argument("--note", default="")
    sub.add_parser("reference", help="build the library documentation workers are pointed at")
    sub.add_parser("reviews", help="print the review log and the escaped-defect count")
    sub.add_parser("status", help="list task outcomes")
    queue = sub.add_parser("queue", help="list the tasks in flight, ready, blocked and waiting, with what each waits on")
    queue.add_argument("--all", action="store_true", help="list measurement runs and review tasks too")
    queue.add_argument("--write", metavar="FILE", type=Path,
                       help="write the queue as Markdown into the region `queue PROJECT` of FILE, taken from the current directory, in place of printing it")
    trace_cmd = sub.add_parser("trace", help="check that every requirement of a milestone has a task and a test")
    trace_cmd.add_argument("--milestone", metavar="ID", help="the milestone to check; default: the current one")
    plan_cmd = sub.add_parser("plan", help="check the requirements and milestones files, or write the milestone table into its document")
    plan_cmd.add_argument("plan_cmd", choices=["check", "render"], help="check: print every fault of the plan; render: write the table")
    sub.add_parser("ready", help="print the names of the tasks that can start now, one per line; with the Kata tracker, after the tickets are brought in line")
    sub.add_parser("tickets", help="bring the tracker in line with the task and outcome files, and print what changed")
    query = sub.add_parser("query", help="summarise attempts by route and kind of task")
    query.add_argument("--route")
    query.add_argument("--kind")
    query.add_argument("--purpose", choices=records.PURPOSES, help="count only tasks with this purpose")
    args = ap.parse_args(argv)

    root = args.project.resolve()
    # `setup` and `doctor` import this module, so they are imported only here.
    if args.cmd == "sync":
        from lw import setup

        try:
            lines, changed = setup.sync(root, args.template, args.check)
        except (ValueError, OSError) as exc:
            print(f"lw sync: {exc}", file=sys.stderr)
            return 1
        print("\n".join(lines))
        return 1 if args.check and changed else 0
    if args.cmd == "doctor":
        from lw import doctor

        return doctor.run(root, args.quick)
    project = load_project(root)
    if args.cmd == "plan":
        return plan.run(project.root, project.lw, args.plan_cmd)
    if args.cmd == "triage":
        try:
            if args.triage_cmd == "defect":
                print(triage.propose_defect(project.root, project.lw, args.task, args.title, args.text))
            elif args.triage_cmd == "amendment":
                name, left = triage.propose_amendment(project.root, project.lw, args.title, args.text, args.requirement, args.scope)
                print("\n".join([name, *left]))
            else:
                left = triage.answer(project.root, project.lw, args.id, args.decision + "d", args.note)
                print("\n".join([f"{args.id}: {args.decision}d", *left]))
        except (ValueError, OSError) as exc:
            print(f"lw triage {args.triage_cmd}: {exc}", file=sys.stderr)
            return 1
        return 0
    if args.cmd == "trace":
        return trace.run(project.root, project.lw, args.milestone)
    if args.cmd == "run":
        ok = True
        # Resolved once, so every task of this run starts from the same commit
        # even if the main checkout moves while the run is in progress.
        base = _git(project.root, "rev-parse", args.base or "HEAD").strip()
        earlier_handler = signal.signal(signal.SIGTERM, _interrupt_on_signal)
        try:
            for task_id in args.tasks:
                try:
                    outcome = run_task(project, task_id, base, args.routes.split(",") if args.routes else None)
                except (BusyError, NotReadyError, TraceError, SandboxError, BaselineError) as exc:
                    print(f"lw run: {task_id}: {exc}", file=sys.stderr)
                    ok = False
                    continue
                except KeyboardInterrupt:
                    print(f"{task_id}: interrupted; its outcome records the attempt that was under way", file=sys.stderr)
                    return 130
                last = outcome["attempts"][-1] if outcome["attempts"] else {}
                if outcome["state"] == "passed":
                    print(f"{task_id}: passed on {outcome['route']} -> {outcome['branch']} (review: {outcome['review']})")
                else:
                    ok = False
                    print(f"{task_id}: handed off to {outcome['waiting_on']}; last failed check: {last.get('check_failed')}")
        finally:
            signal.signal(signal.SIGTERM, earlier_handler)
        return 0 if ok else 1
    if args.cmd == "review":
        try:
            review = review_task(project, args.task, args.verdict, args.note, args.defect, args.attempt, args.takeover)
        except ValueError as exc:
            print(f"lw review: {exc}", file=sys.stderr)
            return 1
        proposed = f"; proposed amendment {', '.join(review['amendments'])}" if review["amendments"] else ""
        print(f"{args.task}: {review['verdict']}, {len(review['defects'])} defects recorded{proposed}")
        return 0
    if args.cmd == "reference":
        if not project.reference:
            print("lw reference: the project settings list no `reference` commands", file=sys.stderr)
            return 1
        failed = False
        for command, code, output in build_reference(project):
            print(f"$ {command}\n[exit {code}]")
            if code != 0:
                failed = True
                print(output)
        print(f"{len(project.reference_files())} files in {project.reference_dir}")
        return 1 if failed else 0
    if args.cmd == "reviews":
        print(reviews_report(project))
        return 0
    if args.cmd in ("queue", "ready", "tickets"):
        try:
            board = _open_board(project)
            if args.cmd == "queue" and args.write:
                name = f"queue {project.root.name}"
                changed = regions.write_region(args.write, name, tracker.queue_markdown(board.tasks(), args.all))
                print(f"{args.write}: region '{name}' {'changed' if changed else 'unchanged'}")
            elif args.cmd == "queue":
                print(tracker.queue_report(board.tasks(), args.all))
            elif args.cmd == "tickets":
                lines = board.sync()
                print("\n".join(lines) if lines else "nothing to change")
            else:
                # What the ticket work changed goes to standard error, so that standard output holds the task names alone.
                for line in board.sync():
                    print(f"sync: {line}", file=sys.stderr)
                for entry in board.ready():
                    print(entry.id)
        except (tracker.TrackerError, ValueError, OSError) as exc:
            print(f"lw {args.cmd}: {exc}", file=sys.stderr)
            return 1
        return 0
    if args.cmd == "status":
        for path in sorted((project.lw / "outcomes").glob("*.json")):
            o = json.loads(path.read_text(encoding="utf-8"))
            checks = [f"{a['route']}:{a['check_failed'] or 'pass'}" for a in o["attempts"]]
            verdict = f" review:{o['verdict']}" if o.get("verdict") else ""
            print(f"{o['task']:<24} {o['state']:<11} waiting on {o.get('waiting_on', '-'):<20} {' '.join(checks)}{verdict}")
        return 0
    rows = records.summary(project.lw / "records" / "attempts.jsonl", args.route, args.kind, args.purpose)
    print(json.dumps(rows, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
