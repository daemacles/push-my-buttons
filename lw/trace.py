"""Checks that every requirement of one milestone has a task and a test.

The orchestrator splits the current milestone into task files, each naming
the requirements it serves, and writes the acceptance tests of a task into
the task's overlay directory. This module reads the plan files and the task
files and finds the gaps between them before any worker is started: a
requirement no task serves, a requirement no test names, a task that serves
nothing or something undefined, and a task that belongs to a milestone that
is not yet being worked on. It reads only; it never edits a file.

A task file may carry two entries this module reads, besides those `tracker`
documents:

    milestone = "M2"           the milestone the task belongs to
    serves = ["R-1", ...]      the requirements the task serves

A test names a requirement when the requirement's ID occurs as a whole token
in a file under the task's overlay directory. A requirement marked
`check = "hand"` in `requirements.toml` is validated by a person, so it needs
a task but no test.

`lw trace` prints the findings; `supervisor.run_task` calls `trace` and
refuses a task whose milestone does not pass. The plan files are read with
`plan`, which also checks them against each other.
"""

from __future__ import annotations

import re
import sys
import tomllib
from pathlib import Path

from lw import plan, records


def _tasks(root: Path, lw: Path) -> list[tuple[str, dict]]:
    """Reads every task file of the project's own work, ordered by task name.

    Args:
        root: The project's main checkout, used to name files in messages.
        lw: The project's supervisor directory.

    Returns:
        The name and the decoded entries of each task file whose purpose is
        `project`. Measurement and review tasks are left out.

    Raises:
        ValueError: A task file is not valid TOML or an entry has the wrong
            type. The message names the file.
    """
    out = []
    for path in sorted((lw / "tasks").glob("*.toml")):
        label = str(path.relative_to(root)) if path.is_relative_to(root) else str(path)
        try:
            data = tomllib.loads(path.read_text(encoding="utf-8"))
        except (tomllib.TOMLDecodeError, UnicodeDecodeError) as exc:
            raise ValueError(f"{label}: not valid TOML: {exc}") from exc
        value = data.get("serves", [])
        if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
            raise ValueError(f"{label}: `serves` must be a list of strings")
        if not isinstance(data.get("milestone", ""), str):
            raise ValueError(f"{label}: `milestone` must be a string")
        if data.get("purpose", records.DEFAULT_PURPOSE) == records.DEFAULT_PURPOSE:
            out.append((path.stem, data))
    return out


def names(text: str, requirement: str) -> bool:
    """Tells whether a text names a requirement by its ID.

    Args:
        text: The text of one test file.
        requirement: The requirement's ID.

    Returns:
        True when the ID occurs as a whole token: not inside a longer ID,
        where the characters of an ID are letters, digits, dot, underscore
        and hyphen. A dot after the ID that ends a sentence does not make the
        token longer; a dot that a letter or digit follows does.
    """
    pattern = r"(?<![A-Za-z0-9._-])" + re.escape(requirement) + r"(?![A-Za-z0-9_-])(?!\.[A-Za-z0-9_-])"
    return re.search(pattern, text) is not None


def _test_text(lw: Path, task_id: str) -> str:
    """Reads the text of every file in a task's overlay directory.

    Args:
        lw: The project's supervisor directory.
        task_id: The task's name.

    Returns:
        The files' text joined by line ends, empty when the task has no
        overlay. Bytes that are not text are replaced.
    """
    overlay = lw / "tasks" / f"{task_id}.files"
    if not overlay.is_dir():
        return ""
    return "\n".join(p.read_text(encoding="utf-8", errors="replace") for p in sorted(overlay.rglob("*")) if p.is_file())


def trace(root: Path, lw: Path, milestone: str | None = None) -> tuple[list[str], list[str], str]:
    """Checks one milestone's requirements against the tasks and tests that cover them.

    Args:
        root: The project's main checkout.
        lw: The project's supervisor directory.
        milestone: The milestone to check. None takes the one whose state is
            `current`.

    Returns:
        The findings, the notes and the id of the milestone traced. A
        finding is a gap to fix; the milestone passes when there is none. A
        note, such as a requirement that a person validates, is only
        information. The findings about task files that name a planned or an
        unknown milestone are given whichever milestone is traced.

    Raises:
        FileNotFoundError: `requirements.toml` or `milestones.toml` does not exist.
        ValueError: A plan file or a task file cannot be read, no milestone
            is current and none is named, more than one is current, or the
            named milestone does not exist.
    """
    reqs = {r.id: r for r in plan.load_requirements(root, lw)}
    milestones, _ = plan.load_milestones(root, lw)
    by_id = {m.id: m for m in milestones}
    if milestone is None:
        currents = [m.id for m in milestones if m.state == "current"]
        if not currents:
            raise ValueError("no milestone is current; name one with --milestone")
        if len(currents) > 1:
            raise ValueError(f"more than one milestone is current: {', '.join(currents)}; name one with --milestone")
        milestone = currents[0]
    elif milestone not in by_id:
        raise ValueError(f"milestone {milestone!r} does not exist in milestones.toml")
    target = by_id[milestone]
    findings: list[str] = []
    notes: list[str] = []
    tasks = _tasks(root, lw)
    # 1. Task files that belong to a milestone that cannot have tasks, whichever milestone is traced.
    for task_id, data in tasks:
        named = data.get("milestone", "")
        if not named:
            continue
        if named not in by_id:
            findings.append(f"task {task_id}: milestone {named!r} does not exist in milestones.toml")
        elif by_id[named].state == "planned":
            findings.append(f"task {task_id}: milestone {named!r} is planned; only the current milestone is divided into tasks")
    # 2. Each task of the traced milestone serves something that exists.
    mine = [(task_id, list(data.get("serves", []))) for task_id, data in tasks if data.get("milestone") == milestone]
    other = {r: m.id for m in milestones if m.id != milestone for r in m.requirements}
    for task_id, serves in mine:
        if not serves:
            findings.append(f"task {task_id}: serves no requirement")
        for name in serves:
            if name not in reqs:
                findings.append(f"task {task_id}: serves {name!r}, which requirements.toml does not define")
            elif name not in target.requirements and name in other:
                notes.append(f"note: task {task_id} serves requirement {name!r} of milestone {other[name]!r}")
    # 3. Each requirement of the milestone has a task and, unless a person validates it, a test.
    texts = {task_id: _test_text(lw, task_id) for task_id, _ in mine}
    for name in target.requirements:
        if name not in reqs:
            continue
        servers = [task_id for task_id, serves in mine if name in serves]
        if reqs[name].check == "hand":
            notes.append(f"note: requirement {name!r} is checked by hand")
        if not servers:
            findings.append(f"milestone {milestone}: requirement {name!r} is served by no task")
        elif reqs[name].check != "hand" and not any(names(texts[t], name) for t in servers):
            findings.append(f"milestone {milestone}: requirement {name!r} is named by no test of the tasks that serve it")
    return findings, notes, milestone


def run(root: Path, lw: Path, milestone: str | None) -> int:
    """Runs `lw trace` and prints what it found.

    Args:
        root: The project's main checkout.
        lw: The project's supervisor directory.
        milestone: The milestone to check, or None for the current one.

    Returns:
        The process exit status: one when there is a finding or the plan
        cannot be read, otherwise zero.

    Side effects:
        Prints to standard output; the failure to read the plan goes to
        standard error.
    """
    try:
        findings, notes, traced = trace(root, lw, milestone)
    except (ValueError, OSError) as exc:
        print(f"lw trace: {exc}", file=sys.stderr)
        return 1
    for line in [*findings, *notes]:
        print(line)
    if findings:
        return 1
    count = len(next(m for m in plan.load_milestones(root, lw)[0] if m.id == traced).requirements)
    tasks = sum(1 for _, data in _tasks(root, lw) if data.get("milestone") == traced)
    print(f"trace ok: milestone {traced}, {count} requirements, {tasks} tasks")
    return 0
