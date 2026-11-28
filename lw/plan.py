"""Keeps a project's plan, its requirements and milestones, as checked data.

A project may describe its plan in two files of its supervisor directory.
`requirements.toml` gives each requirement a stable ID and quotes the words
of the specification that the ID stands for, so that a rewrite of the
specification that loses the words is noticed. `milestones.toml` lists the
milestones in order, each with its state, its exit criteria and the
requirements it covers. Neither the specification nor any other source file
is ever edited by this module.

`requirements.toml`:

    spec = "SPEC.md"            default source file, relative to the project root

    [[requirement]]
    id = "R-6A-1"
    text = "the words of the spec this ID stands for"
    source = "docs/OTHER.md"    optional: a source file other than `spec`
    check = "hand"              optional: "test" (default) or "hand"; see `trace`

`milestones.toml`:

    decisions = "DECISIONS.md"  the record of design decisions
    document = "MILESTONES.md"  optional: a file that holds the generated table

    [[milestone]]
    id = "M1"
    title = "Scaffold and core modules"
    state = "done"              done, current or planned
    exit = ["`sh scripts/gate.sh` passes"]
    requirements = ["R-6A-1"]

A third file, `amendments.toml`, records proposed changes to the specification
(see `triage`). `plan check` reports faults in it when it exists.

The `plan check` command reads the files and reports every fault it finds,
so that a person or the orchestrator can fix them in one pass. The `plan
render` command writes the milestone table into the region `milestones` of
the document file; see `regions`. Both are wired into `supervisor.main`.
"""

from __future__ import annotations

import re
import subprocess
import sys
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

from lw import regions

# Milestone states in the order a plan moves through them.
STATES = ("done", "current", "planned")

# How a requirement is validated: by a test the orchestrator wrote, or by a person.
CHECKS = ("test", "hand")

# The states of an amendment in `amendments.toml`, in the order it passes through them.
AMENDMENT_STATUSES = ("proposed", "approved", "declined")

# What a requirement's ID may look like.
_ID_PATTERN = re.compile(r"[A-Za-z][A-Za-z0-9._-]*")

# The name of the region of the document file that holds the milestone table.
_REGION = "milestones"


@dataclass
class Requirement:
    """One requirement: a stable ID and the specification words it stands for.

    Attributes:
        id: The stable name other files use to refer to the requirement.
        text: Words that must occur in the source file. Line breaks and runs
            of spaces there do not matter.
        source: Path of the file that holds the words, relative to the
            project root. It is the file's `spec` when the entry names none.
        check: How the requirement is validated, one of `CHECKS` as written
            in the file; `check` reports any other value. `hand` means a
            person validates it and no test is expected.
    """

    id: str
    text: str
    source: str
    check: str = "test"


@dataclass
class Milestone:
    """One milestone of the plan.

    Attributes:
        id: The milestone's short name.
        title: What the milestone delivers, in words.
        state: One of `STATES`, as written in the file. `check` reports any
            other value.
        exit: The criteria that must hold for the milestone to be done.
        requirements: IDs of the requirements the milestone covers.
    """

    id: str
    title: str
    state: str
    exit: list[str] = field(default_factory=list)
    requirements: list[str] = field(default_factory=list)


def _label(root: Path, path: Path) -> str:
    """Names a file by its path under the project root when it has one."""
    try:
        return str(path.relative_to(root))
    except ValueError:
        return str(path)


def _read_toml(root: Path, path: Path) -> dict:
    """Reads a TOML file.

    Raises:
        FileNotFoundError: The file does not exist.
        ValueError: The file is not valid TOML. The message names the file.
    """
    try:
        return tomllib.loads(path.read_text(encoding="utf-8"))
    except (tomllib.TOMLDecodeError, UnicodeDecodeError) as exc:
        raise ValueError(f"{_label(root, path)}: not valid TOML: {exc}") from exc


def _tables(root: Path, path: Path, data: dict, key: str) -> list[dict]:
    """Returns the `[[key]]` tables of a file, none when the file has none.

    Raises:
        ValueError: The entry is not an array of tables.
    """
    tables = data.get(key, [])
    if not isinstance(tables, list) or not all(isinstance(t, dict) for t in tables):
        raise ValueError(f"{_label(root, path)}: `{key}` must be an array of `[[{key}]]` tables")
    return tables


def _string(root: Path, path: Path, table: dict, key: str, where: str, default: str | None = None) -> str:
    """Returns a string entry of a table, or `default` when it is absent and a default is given.

    Raises:
        ValueError: The entry is absent without a default, or is not a string.
    """
    if key not in table:
        if default is not None:
            return default
        raise ValueError(f"{_label(root, path)}: {where} lacks `{key}`")
    if not isinstance(table[key], str):
        raise ValueError(f"{_label(root, path)}: {where}: `{key}` must be a string")
    return table[key]


def _strings(root: Path, path: Path, table: dict, key: str, where: str) -> list[str]:
    """Returns a list-of-strings entry of a table, empty when it is absent.

    Raises:
        ValueError: The entry is present and is not a list of strings.
    """
    value = table.get(key, [])
    if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
        raise ValueError(f"{_label(root, path)}: {where}: `{key}` must be a list of strings")
    return value


def load_requirements(root: Path, lw: Path) -> list[Requirement]:
    """Reads the project's requirements.

    Args:
        root: The project's main checkout.
        lw: The project's supervisor directory, which holds `requirements.toml`.

    Returns:
        The requirements in file order. An ID that is empty, repeated or
        oddly written is returned as it stands; `check` reports it.

    Raises:
        FileNotFoundError: The file does not exist.
        ValueError: The file is not valid TOML, lacks `spec`, or has a
            requirement without `id` or `text`, or an entry of the wrong
            type. The message names the file and the fault.
    """
    path = lw / "requirements.toml"
    data = _read_toml(root, path)
    spec = _string(root, path, data, "spec", "the file")
    out = []
    for index, table in enumerate(_tables(root, path, data, "requirement"), start=1):
        where = f"requirement {index}"
        out.append(
            Requirement(
                id=_string(root, path, table, "id", where),
                text=_string(root, path, table, "text", where),
                source=_string(root, path, table, "source", where, default=spec),
                check=_string(root, path, table, "check", where, default="test"),
            )
        )
    return out


def load_milestones(root: Path, lw: Path) -> tuple[list[Milestone], dict]:
    """Reads the project's milestones.

    Args:
        root: The project's main checkout.
        lw: The project's supervisor directory, which holds `milestones.toml`.

    Returns:
        The milestones in file order, and the file's top-level entries, such
        as `decisions` and `document`. A state or an exit list that `check`
        would reject is returned as it stands.

    Raises:
        FileNotFoundError: The file does not exist.
        ValueError: The file is not valid TOML, has a milestone without
            `id`, `title` or `state`, or an entry of the wrong type. The
            message names the file and the fault.
    """
    path = lw / "milestones.toml"
    data = _read_toml(root, path)
    out = []
    for index, table in enumerate(_tables(root, path, data, "milestone"), start=1):
        where = f"milestone {index}"
        out.append(
            Milestone(
                id=_string(root, path, table, "id", where),
                title=_string(root, path, table, "title", where),
                state=_string(root, path, table, "state", where),
                exit=_strings(root, path, table, "exit", where),
                requirements=_strings(root, path, table, "requirements", where),
            )
        )
    top = {k: v for k, v in data.items() if k != "milestone"}
    return out, top


def _squash(text: str) -> str:
    """Collapses every run of whitespace to one space and trims the ends."""
    return " ".join(text.split())


def _is_tracked(root: Path, relative: str) -> bool:
    """Tells whether git tracks a file of the project."""
    done = subprocess.run(["git", "ls-files", "--error-unmatch", "--", relative], cwd=root, capture_output=True, text=True)
    return done.returncode == 0


def _check_requirements(root: Path, reqs: list[Requirement], label: str, findings: list[str]) -> None:
    """Adds the findings about the requirements and their source files."""
    seen: set[str] = set()
    reported: set[str] = set()
    for req in reqs:
        if not req.id.strip():
            findings.append(f"{label}: a requirement has an empty id")
        elif not _ID_PATTERN.fullmatch(req.id):
            findings.append(f"{label}: requirement {req.id!r}: id does not match {_ID_PATTERN.pattern}")
        if req.check not in CHECKS:
            findings.append(f"{label}: requirement {req.id!r}: unknown check {req.check!r}; use one of {', '.join(CHECKS)}")
        if req.id in seen and req.id not in reported:
            findings.append(f"{label}: requirement {req.id!r}: id is used more than once")
            reported.add(req.id)
        seen.add(req.id)
    # Each source file is read and asked about git once, however many requirements use it.
    sources: dict[str, str | None] = {}
    for req in reqs:
        if req.source not in sources:
            path = root / req.source
            sources[req.source] = _squash(path.read_text(encoding="utf-8", errors="replace")) if path.is_file() else None
            if sources[req.source] is not None and not _is_tracked(root, req.source):
                findings.append(f"{req.source}: not tracked by git; the plan must be kept in git")
        text = sources[req.source]
        if text is None:
            findings.append(f"{label}: requirement {req.id!r}: source file {req.source!r} is missing")
        elif not _squash(req.text):
            findings.append(f"{label}: requirement {req.id!r}: text is empty")
        elif _squash(req.text) not in text:
            findings.append(f"{label}: requirement {req.id!r}: its text is not in {req.source!r}")


def _check_milestones(ms: list[Milestone], known: set[str] | None, label: str, findings: list[str]) -> None:
    """Adds the findings about milestone ids, exit criteria, states and requirement references.

    Args:
        ms: The milestones in file order.
        known: The requirement IDs `requirements.toml` defines, or None when
            that file could not be read, which turns off the reference check.
        label: How the findings name `milestones.toml`.
        findings: The list the findings are appended to.
    """
    seen: set[str] = set()
    reported: set[str] = set()
    for m in ms:
        if not m.id.strip():
            findings.append(f"{label}: a milestone has an empty id")
        elif m.id in seen and m.id not in reported:
            findings.append(f"{label}: milestone {m.id!r}: id is used more than once")
            reported.add(m.id)
        seen.add(m.id)
        if not m.exit:
            findings.append(f"{label}: milestone {m.id!r}: has no exit criterion")
        elif any(not c.strip() for c in m.exit):
            findings.append(f"{label}: milestone {m.id!r}: has an empty exit criterion")
        if m.state not in STATES:
            findings.append(f"{label}: milestone {m.id!r}: unknown state {m.state!r}; use one of {', '.join(STATES)}")
        if known is not None:
            for name in m.requirements:
                if name not in known:
                    findings.append(f"{label}: milestone {m.id!r}: requirement {name!r} is not defined in requirements.toml")
    valid = [m for m in ms if m.state in STATES]
    currents = [m.id for m in valid if m.state == "current"]
    if len(currents) > 1:
        findings.append(f"{label}: more than one milestone is current: {', '.join(repr(c) for c in currents)}")
    for before, after in zip(valid, valid[1:]):
        if STATES.index(after.state) < STATES.index(before.state):
            findings.append(
                f"{label}: milestone {after.id!r} ({after.state}) comes after {before.id!r} ({before.state}); "
                f"the order is done, current, planned"
            )


def _check_decisions(root: Path, top: dict, label: str, findings: list[str]) -> None:
    """Adds the findings about the decisions file named in the milestones file."""
    decisions = top.get("decisions")
    if not isinstance(decisions, str) or not decisions.strip():
        findings.append(f"{label}: `decisions` does not name the record of design decisions")
    elif not (root / decisions).is_file():
        findings.append(f"{label}: decisions file {decisions!r} does not exist")
    elif not _is_tracked(root, decisions):
        findings.append(f"{decisions}: not tracked by git; the plan must be kept in git")


def _check_document(root: Path, ms: list[Milestone], top: dict, label: str, findings: list[str]) -> None:
    """Adds the findings about the document file that holds the generated table."""
    document = top.get("document")
    if document is None:
        return
    if not isinstance(document, str) or not document.strip():
        findings.append(f"{label}: `document` must name a file")
        return
    path = root / document
    if not path.is_file():
        findings.append(f"{label}: document file {document!r} is missing")
        return
    try:
        current = regions.read_region(path.read_text(encoding="utf-8"), _REGION)
    except ValueError as exc:
        findings.append(f"{document}: {exc}")
        return
    if current != milestone_table(ms):
        findings.append(f"{document}: the milestone table is stale; run `lw plan render`")


def _check_amendments(root: Path, lw: Path, known: set[str] | None, findings: list[str]) -> None:
    """Adds the findings about `amendments.toml`, when the project has one.

    Args:
        root: The project's main checkout.
        lw: The project's supervisor directory.
        known: The requirement IDs `requirements.toml` defines, or None when
            that file could not be read, which turns off the reference check.
        findings: The list the findings are appended to.
    """
    path = lw / "amendments.toml"
    if not path.is_file():
        return
    label = _label(root, path)
    if not _is_tracked(root, label):
        findings.append(f"{label}: not tracked by git; the plan must be kept in git")
    try:
        tables = _tables(root, path, _read_toml(root, path), "amendment")
    except ValueError as exc:
        findings.append(str(exc))
        return
    seen: set[str] = set()
    reported: set[str] = set()
    for index, table in enumerate(tables, start=1):
        name = table.get("id")
        if not isinstance(name, str) or not name.strip():
            findings.append(f"{label}: amendment {index} has no id")
            name = f"#{index}"
        elif name in seen and name not in reported:
            findings.append(f"{label}: amendment {name!r}: id is used more than once")
            reported.add(name)
        seen.add(name)
        if table.get("status") not in AMENDMENT_STATUSES:
            findings.append(f"{label}: amendment {name!r}: unknown status {table.get('status')!r}; use one of {', '.join(AMENDMENT_STATUSES)}")
        wanted = table.get("requirements", [])
        if not isinstance(wanted, list) or not all(isinstance(r, str) for r in wanted):
            findings.append(f"{label}: amendment {name!r}: `requirements` must be a list of strings")
        elif known is not None:
            for req in wanted:
                if req not in known:
                    findings.append(f"{label}: amendment {name!r}: requirement {req!r} is not defined in requirements.toml")


def check(root: Path, lw: Path) -> tuple[list[str], list[str]]:
    """Checks the project's plan files against each other and against git.

    Args:
        root: The project's main checkout, a git repository.
        lw: The project's supervisor directory.

    Returns:
        The findings and the notes, one line each. A finding is a fault that
        should be fixed; a project with none is sound. A note, such as a
        requirement that no milestone names, is only information. A fault in
        one file does not stop the checks that need only the other.
        This function never raises for a fault in the project's own files.
    """
    findings: list[str] = []
    notes: list[str] = []
    req_label = _label(root, lw / "requirements.toml")
    ms_label = _label(root, lw / "milestones.toml")
    reqs: list[Requirement] | None = None
    ms: list[Milestone] | None = None
    top: dict = {}
    try:
        reqs = load_requirements(root, lw)
    except FileNotFoundError:
        findings.append(f"{req_label}: missing")
    except ValueError as exc:
        findings.append(str(exc))
    try:
        ms, top = load_milestones(root, lw)
    except FileNotFoundError:
        findings.append(f"{ms_label}: missing")
    except ValueError as exc:
        findings.append(str(exc))
    if reqs is not None:
        _check_requirements(root, reqs, req_label, findings)
    if ms is not None:
        _check_milestones(ms, {r.id for r in reqs} if reqs is not None else None, ms_label, findings)
        _check_decisions(root, top, ms_label, findings)
        _check_document(root, ms, top, ms_label, findings)
    for name in ("requirements.toml", "milestones.toml"):
        path = lw / name
        if path.is_file() and not _is_tracked(root, _label(root, path)):
            findings.append(f"{_label(root, path)}: not tracked by git; the plan must be kept in git")
    _check_amendments(root, lw, {r.id for r in reqs} if reqs is not None else None, findings)
    if reqs is not None and ms is not None:
        named = {name for m in ms for name in m.requirements}
        notes.extend(f"note: requirement {r.id!r} is not named by any milestone" for r in reqs if r.id not in named)
    return findings, notes


def _cell(text: str) -> str:
    """Makes text safe inside one cell of a Markdown table."""
    return text.replace("|", "\\|")


def milestone_table(milestones: list[Milestone]) -> str:
    """Writes the milestones as a Markdown table.

    Args:
        milestones: The milestones in plan order.

    Returns:
        A header row, a separator row and one row per milestone, joined by
        line ends, with none after the last row. Exit criteria in a cell are
        joined by `<br>`, requirement IDs by a comma and a space, and a
        vertical bar inside a cell is escaped.
    """
    rows = ["| # | Milestone | State | Exit criteria | Requirements |", "| --- | --- | --- | --- | --- |"]
    for number, m in enumerate(milestones, start=1):
        cells = [str(number), f"{m.id}: {m.title}", m.state, "<br>".join(m.exit), ", ".join(m.requirements)]
        rows.append("| " + " | ".join(_cell(c) for c in cells) + " |")
    return "\n".join(rows)


def render(root: Path, lw: Path) -> bool:
    """Writes the milestone table into the region of the document file.

    Args:
        root: The project's main checkout.
        lw: The project's supervisor directory.

    Returns:
        True when the document file changed. When False the file was not written.

    Raises:
        FileNotFoundError: `milestones.toml` or the document file does not exist.
        ValueError: `milestones.toml` is malformed or names no `document`, or
            the document lacks the markers of the region `milestones`.
    """
    ms, top = load_milestones(root, lw)
    document = top.get("document")
    if not isinstance(document, str) or not document.strip():
        raise ValueError(f"{_label(root, lw / 'milestones.toml')}: names no `document` file to write the table into")
    try:
        return regions.write_region(root / document, _REGION, milestone_table(ms))
    except ValueError as exc:
        raise ValueError(f"{document}: {exc}") from exc


def run(root: Path, lw: Path, subcommand: str) -> int:
    """Runs `plan check` or `plan render` and prints what it found.

    Args:
        root: The project's main checkout.
        lw: The project's supervisor directory.
        subcommand: Either `check` or `render`.

    Returns:
        The process exit status: one when `check` has a finding or `render`
        cannot write the table, otherwise zero.

    Side effects:
        Prints to standard output, and to standard error for a `render`
        failure. `render` may write the document file.
    """
    if subcommand == "render":
        try:
            changed = render(root, lw)
        except (ValueError, OSError) as exc:
            print(f"lw plan render: {exc}", file=sys.stderr)
            return 1
        print("milestone table changed" if changed else "milestone table unchanged")
        return 0
    findings, notes = check(root, lw)
    for line in [*findings, *notes]:
        print(line)
    if findings:
        return 1
    reqs = load_requirements(root, lw)
    ms, _ = load_milestones(root, lw)
    print(f"plan ok: {len(reqs)} requirements, {len(ms)} milestones")
    return 0
