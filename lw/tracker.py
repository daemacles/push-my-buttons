"""Says what state every task of a project is in and which tasks may start.

The orchestrator writes task files and the supervisor writes an outcome file
for each task it has run. This module reads both and answers the questions a
person or a planning step asks of them: what is in flight, what can start
now, and what each remaining task is waiting for. The supervisor asks it
before a run whether the task's needs are met, and tells it when a task is
taken up and how the run ended.

Design. Task files and outcome files are the record: a task's state is
always derived from them, on every call. `FileTracker` stores nothing, so it
cannot disagree with them, and the three calls by which the supervisor
reports a run do nothing there. `KataTracker` keeps a second copy of the
state in the issue tracker Kata, one ticket per task, so that Kata can answer
which tasks are ready and show them to a person. The copy follows the record
and never leads it: `sync` brings the tickets in line with the files, and the
three reporting calls bring one ticket in line at once. A ticket is closed
only when its task is merged, because Kata frees a blocked ticket as soon as
its blocker is closed, while work may build on a task only once that task is
merged. Both classes offer the same calls, so a caller need not ask which one
it holds.

A task file may carry these entries this module reads:

    needs = ["other-task", ...]   tasks whose work this one builds on
    milestone = "M2"              the milestone the task belongs to
    purpose = "project"           what the task is for; see `records.PURPOSES`
    serves = ["REQ-1", ...]       the requirements the task serves
    draft = true                  the orchestrator has not finished the file

A task that has never run is held back, and so is blocked, while a proposed
amendment that changes the scope names a requirement the task serves; see
`triage`.

A need is met when the needed task's work was accepted in review and is part
of the commit the new work would start from. Acceptance alone is not enough:
a worker starts from a commit, and work that is not merged is not in it.
"""

from __future__ import annotations

import fcntl
import json
import os
import re
import subprocess
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

from lw import records, triage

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
# A task file that says `draft = true` and has never run: the orchestrator has to finish it.
DRAFT = "draft"

# The order in which `queue_report` lists the states, most urgent first.
QUEUE_ORDER = (RUNNING, READY, BLOCKED, DRAFT, IN_REVIEW, ACCEPTED, HANDED_OFF, INTERRUPTED, REJECTED)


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
        amendments = triage.load(self.lw)
        out = []
        for task_id, data in files.items():
            state, waiting_on = self._own_state(task_id, base)
            needs = [str(n) for n in data.get("needs", [])]
            # A task that has run keeps the state of its run: its needs were
            # met when it started, or it was run before it had any.
            if state == READY and data.get("draft") is True:
                state, waiting_on = DRAFT, "the orchestrator, who has to finish the task file"
            elif state == READY:
                unmet = [text for text in (self.unmet(need, base) for need in needs) if text]
                unmet += [f"the answer to amendment {a}" for a in triage.holding_ids(amendments, [str(s) for s in data.get("serves", [])])]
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
            The tasks that have never run, are not drafts, are not held back
            by an amendment and whose needs are all met, ordered by task name.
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

    def sync(self, base: str = "HEAD") -> list[str]:
        """Brings a second copy of the task state in line with the files.

        This tracker keeps no second copy, so there is nothing to change.

        Args:
            base: The commit new work would start from, as for `tasks`.

        Returns:
            An empty list.
        """
        return []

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


class TrackerError(RuntimeError):
    """Raised when a command of the issue tracker fails.

    The message holds the command and the error text the tracker printed.
    """


# The ticket labels `KataTracker` sets and removes. A ticket carries at most
# the one that belongs to its task's state; labels a person adds are left alone.
_PASSED = "passed"
_ACCEPTED = "accepted"
_NEEDS_REVIEW = "needs-review"
_DRAFT = "draft"
_HELD = "held"
_MANAGED_LABELS = (_PASSED, _ACCEPTED, _NEEDS_REVIEW, _DRAFT, _HELD)

# The ticket metadata key that holds a task's name.
_TASK_KEY = "lw.task"

# Seconds one Kata command may take before it counts as failed.
_KATA_TIMEOUT_S = 60


class KataTracker(FileTracker):
    """Keeps a copy of every task's state as a ticket in Kata and answers readiness from it.

    The task files stay the definition of each task and the outcome files stay
    the record of what happened, so the calls that read them are inherited
    unchanged. A task's ticket is found by the metadata entry that
    holds the task's name, not by an idempotency key, which Kata forgets after
    a week. A ticket is closed only when its task is merged.

    The object holds nothing between calls, so any number of processes may use
    one for the same project. Kata serializes their changes. The first call that
    needs Kata binds the project's checkout to the Kata project, which adds the
    file `.kata.toml` and a line in `.gitignore` there.

    Attributes:
        home: Directory Kata keeps its database and daemon state in. It is
            passed to every command as `KATA_HOME`.
        project: Name of the Kata project that holds the tickets.
        author: Name the changes are made under, passed as `KATA_AUTHOR`.
    """

    def __init__(self, root: Path, lw: Path, home: Path, project: str, author: str = "lw-supervisor") -> None:
        """Binds the tracker to one project and one Kata database.

        Args:
            root: The project's main checkout.
            lw: The project's supervisor directory.
            home: The Kata home directory. Kata creates it when missing.
            project: The Kata project name. Kata creates the project when the
                checkout is first bound.
            author: The actor name Kata records for every change.
        """
        super().__init__(root, lw)
        self.home = home
        self.project = project
        self.author = author

    def sync(self, base: str = "HEAD") -> list[str]:
        """Brings the tickets in line with the task files and the outcomes.

        Makes sure each task file has one ticket, that the tickets block each
        other as the tasks' needs say, and that each ticket's owner, labels and
        status show its task's state. Run it before asking `ready`, and again
        whenever a change to a ticket did not get through.

        Args:
            base: The commit new work would start from, as for `tasks`.

        Returns:
            One line per change made, naming the task. Empty when the tickets
            already matched, so a second call right after the first returns
            an empty list.

        Raises:
            TrackerError: A Kata command failed. Changes made before it stay.
            tomllib.TOMLDecodeError: A task file is not valid TOML.
        """
        self._bind()
        entries = {e.id: e for e in self.tasks(base)}
        changes: list[str] = []
        index = self._index()
        # 1. Every task gets a ticket, the tasks it needs first.
        for task_id in entries:
            self._ensure(task_id, index, changes, set())
        # A ticket just made lacks the links and labels Kata lists for the others.
        if changes:
            index = self._index()
        # 2. The blocking links follow the needs, then each ticket follows the state.
        for task_id, entry in entries.items():
            self._sync_blockers(task_id, index[task_id], index, changes)
            self._sync_state(task_id, index[task_id], entry, changes)
        return changes

    def ready(self, base: str = "HEAD") -> list[TaskState]:
        """Lists the tasks Kata offers as startable.

        It does not call `sync`, so it is only as current as the tickets are.
        Call `sync` first when task files or outcomes may have changed without
        the tickets following.

        Args:
            base: The commit new work would start from, as for `tasks`.

        Returns:
            The tasks whose tickets Kata lists as ready, leaving out owned
            tickets and tickets labelled passed, accepted, needs-review,
            draft or held, ordered by task name. Each entry is the one `tasks` gives, so its
            state shows a difference between the files and the tickets. A task
            without a task file is left out. A need without a task file blocks
            nothing in Kata.

        Raises:
            TrackerError: A Kata command failed.
        """
        self._bind()
        args = ["ready", "--unowned", "--limit", "0"]
        for label in _MANAGED_LABELS:
            args += ["--no-label", label]
        offered = {_task_of(issue) for issue in self._json(*args)["issues"]}
        return [entry for entry in self.tasks(base) if entry.id in offered]

    def count_tickets(self) -> int:
        """Counts the project's tickets, to show that Kata answers.

        Unlike the other calls it does not bind the checkout, so it changes
        nothing in the project directory. A project that was never bound makes
        Kata report an error.

        Returns:
            The number of tickets of the Kata project, open or closed.

        Raises:
            TrackerError: Kata is not installed, or a command failed.
        """
        return len(self._json("list", "--status", "all", "--limit", "0")["issues"])

    def claim(self, task_id: str) -> None:
        """Takes the task's ticket as owned, so that Kata no longer offers it.

        Args:
            task_id: The task's name. Its ticket is made when missing.

        Raises:
            TrackerError: A Kata command failed, or another actor owns the ticket.
        """
        self._run("claim", self._ticket(task_id)["short_id"])

    def close(self, task_id: str, evidence: str) -> None:
        """Marks the task's ticket as passed and releases it.

        The ticket stays open: it is closed only when the task is merged.

        Args:
            task_id: The task's name. Its ticket is made when missing.
            evidence: What shows the pass, recorded as a comment on the ticket.

        Raises:
            TrackerError: A Kata command failed.
        """
        ref = self._ticket(task_id)["short_id"]
        self._relabel(ref, _PASSED, evidence or "the checks passed")
        self._run("unassign", ref)

    def needs_review(self, task_id: str, reason: str) -> None:
        """Marks the task's ticket as waiting for someone to look, and releases it.

        Args:
            task_id: The task's name. Its ticket is made when missing.
            reason: Why the run ended without a pass, recorded as a comment.

        Raises:
            TrackerError: A Kata command failed.
        """
        ref = self._ticket(task_id)["short_id"]
        self._relabel(ref, _NEEDS_REVIEW, reason or "the run ended without a pass")
        self._run("unassign", ref)

    def _run(self, *args: str) -> str:
        """Runs one Kata command for this project and returns what it printed.

        This is the only place Kata is called.

        Args:
            *args: The command and its arguments, without the program name and
                without the project option, which is added here.

        Returns:
            The command's standard output.

        Raises:
            TrackerError: Kata is not installed, did not answer in time, or
                exited with an error status. The message holds its error text.
        """
        # KATA_HOME keeps every call on this project's database. The rest of the
        # environment is inherited, XDG_RUNTIME_DIR included, because the daemon
        # Kata starts by itself needs it.
        env = dict(os.environ, KATA_HOME=str(self.home), KATA_AUTHOR=self.author)
        command = ["kata", *args, "--project", self.project]
        try:
            done = subprocess.run(command, cwd=self.root, env=env, capture_output=True, text=True, timeout=_KATA_TIMEOUT_S, check=False)
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise TrackerError(f"kata {args[0]}: {exc}") from exc
        if done.returncode != 0:
            text = done.stderr.strip() or done.stdout.strip() or f"exit status {done.returncode}"
            raise TrackerError(f"kata {args[0]}: {text}")
        return done.stdout

    def _json(self, *args: str) -> dict:
        """Runs a Kata command that can print JSON and returns the parsed answer.

        Args:
            *args: As for `_run`.

        Returns:
            The decoded JSON object.

        Raises:
            TrackerError: As for `_run`, or Kata printed something that is not JSON.
        """
        text = self._run(*args, "--json")
        try:
            return json.loads(text)
        except json.JSONDecodeError as exc:
            raise TrackerError(f"kata {args[0]}: the answer is not JSON: {exc}") from exc

    def _bind(self) -> None:
        """Binds the project's checkout to the Kata project when it is not yet.

        Kata finds the project from a `.kata.toml` file at the top of the
        checkout. `kata init` writes it, creates the project when it is new,
        and adds a line to `.gitignore`.
        """
        if not (self.root / ".kata.toml").exists():
            self._run("init")

    def _index(self) -> dict[str, dict]:
        """Lists every ticket that belongs to a task, by task name.

        Returns:
            The oldest ticket for each task name that has one, open or closed.
            Later duplicates are ignored and never deleted.

        Raises:
            TrackerError: A Kata command failed.
        """
        issues = self._json("list", "--status", "all", "--meta", _TASK_KEY, "--limit", "0")["issues"]
        index: dict[str, dict] = {}
        for issue in sorted(issues, key=lambda i: i["id"]):
            index.setdefault(_task_of(issue), issue)
        return index

    def _ticket(self, task_id: str) -> dict:
        """Finds the task's ticket, making it and the tickets it needs when missing.

        Args:
            task_id: The task's name.

        Returns:
            The ticket as Kata lists it.

        Raises:
            TrackerError: A Kata command failed.
            FileNotFoundError: A ticket had to be made and its task has no task file.
        """
        self._bind()
        index = self._index()
        self._ensure(task_id, index, [], set())
        return index[task_id]

    def _ensure(self, task_id: str, index: dict[str, dict], changes: list[str], making: set[str]) -> None:
        """Makes the ticket of one task exist, after the tickets of the tasks it needs.

        Args:
            task_id: The task's name.
            index: The tickets found so far, by task name. New tickets are added.
            changes: Gets one line per ticket made.
            making: The tasks being made further up the call chain, so that a
                cycle of needs ends. A need that closes a cycle gets its link
                from `sync`.

        Raises:
            TrackerError: A Kata command failed.
        """
        if task_id in index:
            return
        making = making | {task_id}
        blockers = []
        for need in self.needs(task_id):
            if need in making or not (self.lw / "tasks" / f"{need}.toml").exists():
                continue
            self._ensure(need, index, changes, making)
            blockers.append(need)
        data = tomllib.loads((self.lw / "tasks" / f"{task_id}.toml").read_text(encoding="utf-8"))
        args = ["create", task_id, "--body", str(data.get("goal", "")).strip(), "--meta", f"{_TASK_KEY}={task_id}"]
        for need in blockers:
            args += ["--blocked-by", index[need]["short_id"]]
        # Kata refuses a ticket that looks like an existing one, which tasks with
        # similar goals would trigger. The caller has already looked the task up
        # by its metadata and found no ticket.
        args.append("--force-new")
        index[task_id] = self._json(*args)["issue"]
        blocked = f", blocked by {', '.join(blockers)}" if blockers else ""
        changes.append(f"{task_id}: ticket {index[task_id]['short_id']} created{blocked}")

    def _sync_blockers(self, task_id: str, ticket: dict, index: dict[str, dict], changes: list[str]) -> None:
        """Adds and removes blocking links until they match the task's needs.

        Only links to tickets of other tasks are touched.

        Args:
            task_id: The task's name.
            ticket: The task's ticket as Kata lists it.
            index: Every task's ticket by task name.
            changes: Gets one line per link added or removed.

        Raises:
            TrackerError: A Kata command failed.
        """
        by_short = {t["short_id"]: name for name, t in index.items()}
        wanted = {need for need in self.needs(task_id) if need in index and need != task_id}
        have = {by_short[b["short_id"]] for b in ticket.get("blocked_by", []) if b["short_id"] in by_short}
        for need in sorted(wanted - have):
            self._run("edit", ticket["short_id"], "--blocked-by", index[need]["short_id"])
            changes.append(f"{task_id}: now blocked by {need}")
        for need in sorted(have - wanted):
            self._run("edit", ticket["short_id"], "--remove-blocked-by", index[need]["short_id"])
            changes.append(f"{task_id}: no longer blocked by {need}")

    def _sync_state(self, task_id: str, ticket: dict, entry: TaskState, changes: list[str]) -> None:
        """Makes a ticket's status, owner and labels show its task's state.

        Args:
            task_id: The task's name.
            ticket: The task's ticket as Kata lists it.
            entry: The task's state derived from the files.
            changes: Gets one line per change made.

        Raises:
            TrackerError: A Kata command failed.
        """
        ref = ticket["short_id"]
        state = entry.state
        outcome = self._outcome(task_id)
        commit = (outcome.get("reviewed") or {}).get("commit") or outcome.get("commit", "")
        # 1. A closed ticket of a task that is not merged is opened again.
        if ticket["status"] == "closed" and state != MERGED:
            self._run("reopen", ref, "--comment", f"the task is {state}, not merged")
            changes.append(f"{task_id}: ticket {ref} reopened, the task is {state}")
        # 2. Only a task that is running is owned.
        owner = ticket.get("owner", "")
        if state == RUNNING and not owner:
            self._run("claim", ref)
            changes.append(f"{task_id}: ticket {ref} claimed")
        elif state != RUNNING and owner:
            self._run("unassign", ref)
            changes.append(f"{task_id}: ticket {ref} released")
        # 3. The labels are exactly the one that belongs to the state, if any.
        wanted, comment = {
            IN_REVIEW: (_PASSED, f"commit {commit}" if commit else "the checks passed"),
            ACCEPTED: (_ACCEPTED, "accepted in review"),
            HANDED_OFF: (_NEEDS_REVIEW, entry.waiting_on),
            INTERRUPTED: (_NEEDS_REVIEW, entry.waiting_on),
            REJECTED: (_NEEDS_REVIEW, entry.waiting_on),
            DRAFT: (_DRAFT, entry.waiting_on),
        }.get(state, ("", ""))
        if state == BLOCKED and triage.holding(self.lw, entry.serves):
            wanted, comment = _HELD, entry.waiting_on
        have = set(ticket.get("labels", []))
        for label in _MANAGED_LABELS:
            if label != wanted and label in have:
                self._run("label", "rm", ref, label)
                changes.append(f"{task_id}: label {label} removed")
        if wanted and wanted not in have:
            self._run("label", "add", ref, wanted, "--comment", comment)
            changes.append(f"{task_id}: label {wanted} added")
        # 4. Only a merged task closes its ticket.
        if state == MERGED and ticket["status"] != "closed":
            self._run("close", ref, "--done", "-m", _merge_message(task_id), *self._evidence(task_id, commit))
            changes.append(f"{task_id}: ticket {ref} closed, the task is merged")

    def _relabel(self, ref: str, add: str, comment: str) -> None:
        """Gives a ticket one of the state labels and takes the others off.

        Args:
            ref: The ticket's short id.
            add: The label to put on.
            comment: The comment that goes with the new label.

        Raises:
            TrackerError: A Kata command failed.
        """
        for label in _MANAGED_LABELS:
            if label != add:
                self._run("label", "rm", ref, label)
        self._run("label", "add", ref, add, "--comment", comment)

    def _outcome(self, task_id: str) -> dict:
        """Reads the task's outcome file.

        Args:
            task_id: The task's name.

        Returns:
            The decoded outcome, or an empty dict when the task has not run.
        """
        path = self.lw / "outcomes" / f"{task_id}.json"
        return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}

    def _evidence(self, task_id: str, commit: str) -> list[str]:
        """Chooses the evidence Kata asks for when a ticket is closed as done.

        Args:
            task_id: The task's name.
            commit: The merged commit the outcome names, or an empty string.

        Returns:
            Options for the close command: the commit when there is one,
            otherwise the task's first acceptance command, otherwise the
            outcome file as the reviewed path.
        """
        if commit:
            return ["--commit", commit]
        data = tomllib.loads((self.lw / "tasks" / f"{task_id}.toml").read_text(encoding="utf-8"))
        acceptance = [str(c) for c in data.get("acceptance", [])]
        if acceptance:
            return ["--test", acceptance[0]]
        return ["--reviewed", f".lw/outcomes/{task_id}.json"]


def _task_of(issue: dict) -> str:
    """Names the task a Kata ticket stands for.

    Args:
        issue: A ticket as Kata prints it.

    Returns:
        The task name in its metadata, or an empty string for a ticket that
        was not made for a task.
    """
    return str((issue.get("metadata") or {}).get(_TASK_KEY, ""))


def _merge_message(task_id: str) -> str:
    """Writes the message that closes the ticket of a merged task.

    Args:
        task_id: The task's name.

    Returns:
        A sentence long enough for Kata, which refuses short close messages.
    """
    return f"Accepted in review and merged: the work of task {task_id} is part of the branch new work starts from."


def open_tracker(root: Path, lw: Path, kind: str = "files", kata: dict | None = None) -> FileTracker:
    """Makes the tracker a project's settings ask for.

    Args:
        root: The project's main checkout.
        lw: The project's supervisor directory.
        kind: `files` for the file tracker, `kata` for the Kata tracker.
        kata: The project settings' `[kata]` table, used only for `kata`. It
            must hold `home`, the Kata home directory, where a leading `~`
            means the user's home directory, and `project`, the Kata project name.

    Returns:
        The tracker.

    Raises:
        ValueError: `kind` names no tracker, or `kata` lacks `home` or `project`.
    """
    if kind == "files":
        return FileTracker(root, lw)
    if kind == "kata":
        settings = kata or {}
        if not settings.get("home") or not settings.get("project"):
            raise ValueError("tracker 'kata' needs `home` and `project` in the [kata] table of the project settings")
        return KataTracker(root, lw, Path(str(settings["home"])).expanduser(), str(settings["project"]))
    raise ValueError(f"unknown tracker {kind!r}: use 'files' or 'kata'")


def _queue_sections(entries: list[TaskState], every_purpose: bool) -> tuple[list[tuple[str, list[TaskState]]], list[str]]:
    """Groups a project's tasks by state for a queue listing.

    Args:
        entries: The tasks to report, as `FileTracker.tasks` lists them.
        every_purpose: Whether measurement runs and review tasks are listed
            too, or only counted.

    Returns:
        The states that have a task, in the order of `QUEUE_ORDER`, each with
        its tasks, and the closing count lines.
    """
    left_out = 0 if every_purpose else sum(1 for e in entries if e.purpose != records.DEFAULT_PURPOSE)
    if not every_purpose:
        entries = [e for e in entries if e.purpose == records.DEFAULT_PURPOSE]
    sections = [(state, group) for state in QUEUE_ORDER if (group := [e for e in entries if e.state == state])]
    closing = [f"Merged: {sum(1 for e in entries if e.state == MERGED)} of {len(entries)} tasks."]
    if left_out:
        closing.append(f"Not listed: {left_out} measurement and review tasks.")
    return sections, closing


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
    sections, closing = _queue_sections(entries, every_purpose)
    lines = []
    for state, group in sections:
        lines.append(f"{state.capitalize()} ({len(group)}):")
        for e in group:
            milestone = f" [{e.milestone}]" if e.milestone else ""
            waiting = f"  waits on {e.waiting_on}" if e.waiting_on else ""
            lines.append(f"  {e.id}{milestone}{waiting}")
    return "\n".join([*lines, *closing])


def queue_markdown(entries: list[TaskState], every_purpose: bool = False) -> str:
    """Writes the state of a project's tasks as Markdown for a document.

    The text holds the same facts as `queue_report` and nothing that changes
    between two calls on the same tasks, so that writing it into a file twice
    changes the file once.

    Args:
        entries: The tasks to report, as `FileTracker.tasks` lists them.
        every_purpose: Whether to list measurement runs and review tasks
            too, as in `queue_report`.

    Returns:
        A bold line `**State (n)**` and a list of its tasks for each state
        that has a task, then the closing count lines, each block separated
        by an empty line. There is no line end after the last line.
    """
    sections, closing = _queue_sections(entries, every_purpose)
    blocks = []
    for state, group in sections:
        items = []
        for e in group:
            milestone = f" [{e.milestone}]" if e.milestone else ""
            waiting = f": waits on {e.waiting_on}" if e.waiting_on else ""
            items.append(f"- {e.id}{milestone}{waiting}")
        blocks.append("\n".join([f"**{state.capitalize()} ({len(group)})**", "", *items]))
    return "\n\n".join([*blocks, *closing])
