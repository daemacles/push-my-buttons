"""Stores every worker attempt and answers routing questions from that history.

The supervisor appends one record per attempt. Before it sends a task to a
route it asks this module how that route has done on the same kind of task.
The orchestrator and the user query the same file from the command line. The
store is one JSON-lines file per project, so it can be read with any tool.

First-pass yield is the share of tasks that passed all checks on their first
attempt on a route.
"""

from __future__ import annotations

import fcntl
import json
from pathlib import Path


# Failed checks of an attempt whose worker never started or was cut short by
# an interrupt of the supervisor. Such an attempt says nothing about the
# model, so it is left out of every yield figure.
NOT_STARTED = ("launch", "settings", "interrupted")

# What a task can be for, as its task file states it. A project task builds
# the project, a measurement run tests a model or a setting on work that is
# not merged, and a review task has a model review passed work.
PURPOSES = ("project", "measurement", "review")

# The purpose taken for a task file or an attempt record that states none.
DEFAULT_PURPOSE = PURPOSES[0]


def append(store: Path, record: dict) -> None:
    """Adds one attempt record to the store.

    Args:
        store: The project's records file. It is created when missing.
        record: The attempt as JSON-ready data.
    """
    store.parent.mkdir(parents=True, exist_ok=True)
    with open(store, "a", encoding="utf-8") as fh:
        # Several supervisor runs may append to one store at the same time.
        fcntl.flock(fh, fcntl.LOCK_EX)
        fh.write(json.dumps(record) + "\n")


def load(store: Path, route: str | None = None, kind: str | None = None, purpose: str | None = None) -> list[dict]:
    """Reads attempt records, optionally only those of one route, one kind of task or one purpose.

    Args:
        store: The project's records file. A missing file counts as empty.
        route: Keep only attempts on this route. None keeps all routes.
        kind: Keep only attempts on this kind of task. None keeps all kinds.
        purpose: Keep only attempts of tasks with this purpose, one of
            `PURPOSES`. None keeps all. A record that states no purpose counts
            as `DEFAULT_PURPOSE`, which is true of every record written
            before task files could state one, whatever the task was for.

    Returns:
        The matching records, oldest first.
    """
    if not store.exists():
        return []
    out = []
    with open(store, encoding="utf-8") as fh:
        for line in fh:
            if not line.strip():
                continue
            rec = json.loads(line)
            if route is not None and rec.get("route") != route:
                continue
            if kind is not None and rec.get("kind") != kind:
                continue
            if purpose is not None and rec.get("purpose", DEFAULT_PURPOSE) != purpose:
                continue
            out.append(rec)
    return out


def first_pass_yield(store: Path, route: str, kind: str, last_n: int) -> tuple[float, int]:
    """Measures how often a route passed a kind of task on its first attempt.

    Args:
        store: The project's records file.
        route: The route to judge.
        kind: The kind of task to judge it on.
        last_n: Only the most recent this-many tasks count.

    Returns:
        The yield as a fraction between zero and one, and the number of tasks
        it rests on. The fraction is 1.0 when the number is zero. Attempts
        whose worker never started or was interrupted are not counted.
    """
    firsts = [r for r in load(store, route, kind) if r.get("route_attempt") == 1 and r.get("check_failed") not in NOT_STARTED][-last_n:]
    if not firsts:
        return 1.0, 0
    return sum(1 for r in firsts if r.get("passed")) / len(firsts), len(firsts)


def summary(store: Path, route: str | None = None, kind: str | None = None, purpose: str | None = None) -> list[dict]:
    """Totals the attempt history per route and kind of task.

    Args:
        store: The project's records file.
        route: Limit the summary to this route. None covers all routes.
        kind: Limit the summary to this kind of task. None covers all kinds.
        purpose: Limit the summary to tasks with this purpose, as `load`
            reads it. None covers all purposes.

    Returns:
        One row per route and kind with the attempt count, the pass count, the
        first-pass yield, and the mean wall time in seconds and mean turns of
        the attempts. Attempts whose worker never started or was interrupted are not counted.
    """
    groups: dict[tuple[str, str], list[dict]] = {}
    for rec in load(store, route, kind, purpose):
        if rec.get("check_failed") in NOT_STARTED:
            continue
        groups.setdefault((rec.get("route", "?"), rec.get("kind", "?")), []).append(rec)
    rows = []
    for (r, k), recs in sorted(groups.items()):
        firsts = [x for x in recs if x.get("route_attempt") == 1]
        rows.append(
            {
                "route": r,
                "kind": k,
                "attempts": len(recs),
                "passed": sum(1 for x in recs if x.get("passed")),
                "first_pass_yield": round(sum(1 for x in firsts if x.get("passed")) / len(firsts), 2) if firsts else None,
                "mean_wall_s": round(sum(x.get("wall_s", 0) for x in recs) / len(recs), 1),
                "mean_turns": round(sum(x.get("num_turns", 0) for x in recs) / len(recs), 1),
                "input_tokens": sum(x.get("input_tokens", 0) for x in recs),
                "output_tokens": sum(x.get("output_tokens", 0) for x in recs),
            }
        )
    return rows
