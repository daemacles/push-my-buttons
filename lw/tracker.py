"""Says what state every task of a project is in and which tasks may start.

The orchestrator writes task files and the supervisor writes an outcome file
for each task it has run. This module reads both and answers the questions a
person or a planning step asks of them: what is in flight, what can start
now, and what each remaining task is waiting for. The supervisor asks it
before a run whether the task's needs are met, and tells it when a task is
taken up and how the run ended.

Design. The state is derived on every call and stored nowhere, so it cannot
disagree with the files it comes from. The three calls by which the
supervisor reports a run do nothing here for that reason. They exist so that
a tracker which keeps state of its own, such as an issue tracker, can stand
behind the same calls.

A task file may carry three entries this module reads:

    needs = ["other-task", ...]   tasks whose work this one builds on
    milestone = "M2"              the milestone the task belongs to
    purpose = "project"           what the task is for; see `records.PURPOSES`
    serves = ["REQ-1", ...]       the requirements the task serves

A need is met when the needed task's work was accepted in review and is part
of the commit the new work would start from. Acceptance alone is not enough:
a worker starts from a commit, and work that is not merged is not in it.
"""

from __future__ import annotations

import fcntl
import json
import re
import subprocess
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

from lw import records

# A task one of whose needs is not met.
BLOCKED = "blocked"
# A task that has never run and whose needs are met.
READY = "ready"
# A task that a supervisor run holds now.
RUNNING = "running"
# A task that passed its checks and has no review verdict yet.
IN_REVIEW = "in review"
# A task whose work was accepted in review and is not yet merged.
ACCEPTED = "accepted"
# A task whose accepted work is part of the commit that was asked about.
MERGED = "merged"
# A task whose work was rejected in review.
REJECTED = "rejected"
# A task that no route passed and that waits for the orchestrator or the user.
HANDED_OFF = "handed off"
# A task whose run was stopped by hand.
INTERRUPTED = "interrupted"

# The order in which `queue_report` lists the states, most urgent first.
QUEUE_ORDER = (RUNNING, READY, BLOCKED, IN_REVIEW, ACCEPTED, HANDED_OFF, INTERRUPTED, REJECTED)


@dataclass
class TaskState:
    """Where one task stands, as derived from its task file and its outcome.

    Attributes:
        id: The task's name.
        state: One of the state constants of this module.
        waiting_on: What has to happen before the task moves on, in words.
            Empty for a task that is ready or merged.
        milestone: The milestone the task file names, or an empty string.
        needs: The tasks this one builds on, as its task file lists them.
        serves: The requirement names the task file lists.
        purpose: What the task is for, one of `records.PURPOSES`.
    """

    id: str
    state: str
    waiting_on: str = ""
    milestone: str = ""
    needs: list[str] = field(default_factory=list)
    serves: list[str] = field(default_factory=list)
    purpose: str = records.DEFAULT_PURPOSE


class FileTracker:
    """Reads the state of a project's tasks from the files the supervisor keeps.

    It holds nothing between calls. Any number of processes may use it at
    once, also while supervisor runs are under way: it only reads, and it
    tests a task's lock without waiting for it.

    Attributes:
        root: The project's main checkout, a git repository.
        lw: The project's supervisor directory, which holds `tasks`,
            `outcomes` and `locks`.
    """

    def __init__(self, root: Path, lw: Path) -> None:
        """Binds the tracker to one project.

        Args:
            root: The project's main checkout.
            lw: The project's supervisor directory.
        """
        self.root = root
        self.lw = lw

    def tasks(self, base: str = "HEAD") -> list[TaskState]:
        """Lists every task that has a task file, with its state.

        Args:
            base: The commit new work would start from, in any form git
                resolves. It decides whether accepted work counts as merged.

        Returns:
            One entry per task file, ordered by task name.

        Raises:
            tomllib.TOMLDecodeError: A task file is not valid TOML.
        """
        files = {p.stem: tomllib.loads(p.read_text(encoding="utf-8")) for p in sorted((self.lw / "tasks").glob("*.toml"))}
        out = []
        for task_id, data in files.items():
            state, waiting_on = self._own_state(task_id, base)
            needs = [str(n) for n in data.get("needs", [])]
            # A task that has run keeps the state of its run: its needs were
            # met when it started, or it was run before it had any.
            if state == READY:
                unmet = [text for text in (self.unmet(need, base) for need in needs) if text]
                if unmet:
                    state, waiting_on = BLOCKED, "; ".join(unmet)
            out.append(TaskState(task_id, state, waiting_on, str(data.get("milestone", "")), needs,
                                 [str(s) for s in data.get("serves", [])], str(data.get("purpose", records.DEFAULT_PURPOSE))))
        return out

    def state(self, task_id: str, base: str = "HEAD") -> TaskState:
        """Gives the state of one task.

        Args:
            task_id: The task's name.
            base: The commit new work would start from, as for `tasks`.

        Returns:
            The task's state.

        Raises:
            KeyError: The task has no task file.
        """
        for entry in self.tasks(base):
            if entry.id == task_id:
                return entry
        raise KeyError(task_id)

    def ready(self, base: str = "HEAD") -> list[TaskState]:
        """Lists the tasks that can be started now.

        Args:
            base: The commit new work would start from, as for `tasks`.

        Returns:
            The tasks that have never run and whose needs are all met,
            ordered by task name.
        """
        return [entry for entry in self.tasks(base) if entry.state == READY]

    def needs(self, task_id: str) -> list[str]:
        """Lists the tasks one task builds on.

        Args:
            task_id: The task's name.

        Returns:
            The names in the task file's `needs` entry, or an empty list.

        Raises:
            FileNotFoundError: The task has no task file.
        """
        data = tomllib.loads((self.lw / "tasks" / f"{task_id}.toml").read_text(encoding="utf-8"))
        return [str(n) for n in data.get("needs", [])]

    def unmet(self, need: str, base: str = "HEAD") -> str:
        """Says why a needed task does not yet allow work that builds on it.

        Args:
            need: The name of the needed task.
            base: The commit new work would start from, as for `tasks`.

        Returns:
            A phrase naming the needed task and its state, or an empty string
            when its accepted work is part of `base`.
        """
        if not (self.lw / "tasks" / f"{need}.toml").exists():
            return f"{need} has no task file"
        state = self._own_state(need, base)[0]
        return "" if state == MERGED else f"{need} is {state}"

    def claim(self, task_id: str) -> None:
        """Records that a supervisor run has taken a task up.

        Nothing is written: the run's lock on the task already says so.

        Args:
            task_id: The task's name.
        """

    def close(self, task_id: str, evidence: str) -> None:
        """Records that a task passed its checks.

        Nothing is written: the outcome file the supervisor writes says so.

        Args:
            task_id: The task's name.
            evidence: What shows the pass, such as the commit that holds the work.
        """

    def needs_review(self, task_id: str, reason: str) -> None:
        """Records that a run ended without a pass and someone has to look.

        Nothing is written: the outcome file the supervisor writes says so.

        Args:
            task_id: The task's name.
            reason: The check that failed last, or why the run stopped.
        """

    def _own_state(self, task_id: str, base: str) -> tuple[str, str]:
        """Derives a task's state from its lock and outcome, leaving its needs aside.

        Args:
            task_id: The task's name.
            base: The commit new work would start from.

        Returns:
            The state and what the task waits on. A task that has never run
            is reported as ready; the caller turns that into blocked when a
            need is unmet.
        """
        if self._held(task_id):
            return RUNNING, "its worker and checks"
        path = self.lw / "outcomes" / f"{task_id}.json"
        if not path.exists():
            return READY, ""
        outcome = json.loads(path.read_text(encoding="utf-8"))
        verdict = outcome.get("verdict")
        if verdict == "accept":
            commit = (outcome.get("reviewed") or {}).get("commit") or outcome.get("commit", "")
            if self._contains(base, commit):
                return MERGED, ""
            return ACCEPTED, "its merge into the branch new work starts from"
        if verdict == "reject":
            return REJECTED, "the orchestrator, who rejected the work"
        if outcome.get("state") == "passed":
            return IN_REVIEW, "the orchestrator's review"
        if outcome.get("state") == "interrupted":
            return INTERRUPTED, "the orchestrator: run it again or finish it"
        return HANDED_OFF, f"{outcome.get('waiting_on', 'the orchestrator')}; last failed check: {outcome.get('check_failed') or 'none'}"

    def _held(self, task_id: str) -> bool:
        """Tells whether a supervisor run holds the task's lock now.

        Args:
            task_id: The task's name.

        Returns:
            True when another open file holds the lock.
        """
        # The same file name the supervisor's lock for a task has.
        path = self.lw / "locks" / (re.sub(r"[^A-Za-z0-9._-]+", "_", f"task-{task_id}") + ".lock")
        if not path.exists():
            return False
        with open(path, encoding="ascii") as fh:
            try:
                fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                return True
        return False

    def _contains(self, base: str, commit: str) -> bool:
        """Tells whether a commit is part of the history of another.

        Args:
            base: The commit whose history is searched.
            commit: The commit looked for. An empty string counts as found,
                because an outcome written without a commit cannot be checked.

        Returns:
            True when `commit` is `base` or one of its ancestors. False also
            when git knows neither.
        """
        if not commit:
            return True
        done = subprocess.run(["git", "merge-base", "--is-ancestor", commit, base], cwd=self.root, capture_output=True, check=False)
        return done.returncode == 0


def queue_report(entries: list[TaskState], every_purpose: bool = False) -> str:
    """Writes the state of a project's tasks as a short text for a person.

    Args:
        entries: The tasks to report, as `FileTracker.tasks` lists them.
        every_purpose: Whether to list measurement runs and review tasks
            too. When false they are only counted: they are never merged, so
            they would stand in the list for good.

    Returns:
        One section per state that has a task, in the order of `QUEUE_ORDER`,
        with one line per task giving its milestone and what it waits on.
        Merged tasks are only counted, in the closing line.
    """
    left_out = 0 if every_purpose else sum(1 for e in entries if e.purpose != records.DEFAULT_PURPOSE)
    if not every_purpose:
        entries = [e for e in entries if e.purpose == records.DEFAULT_PURPOSE]
    lines = []
    for state in QUEUE_ORDER:
        group = [e for e in entries if e.state == state]
        if not group:
            continue
        lines.append(f"{state.capitalize()} ({len(group)}):")
        for e in group:
            milestone = f" [{e.milestone}]" if e.milestone else ""
            waiting = f"  waits on {e.waiting_on}" if e.waiting_on else ""
            lines.append(f"  {e.id}{milestone}{waiting}")
    lines.append(f"Merged: {sum(1 for e in entries if e.state == MERGED)} of {len(entries)} tasks.")
    if left_out:
        lines.append(f"Not listed: {left_out} measurement and review tasks.")
    return "\n".join(lines)
