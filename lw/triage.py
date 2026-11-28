"""Turns something found in testing into a task or into a proposed change to the specification.

Two kinds of finding need a record before work goes on. A defect in the work
of a task becomes a draft task file that the orchestrator finishes. A gap or
a conflict in the specification becomes an amendment: a table in
`.lw/amendments.toml`, a dated entry in the project's decisions file, and,
when the change would alter the scope of the project, a note for the user
that asks for an answer. The user's answer is recorded the same way. The
specification itself is never edited here.

`.lw/amendments.toml` holds one table per amendment:

    [[amendment]]
    id = "A-1"
    date = "2026-11-27"
    title = "..."
    text = "..."
    requirements = ["R-1"]       the requirements the amendment touches
    scope = true                 whether the change alters the scope
    status = "proposed"          proposed, approved or declined

An answer adds `answered`, the date, and `answer_note`, when a note was given.

While an amendment that changes the scope is proposed, the tasks that serve
one of its requirements are held back: `tracker` reports them as blocked and
`supervisor.run_task` refuses them. The standard library has no TOML writer,
so this module has a small one, `dump`, for the shape of the file above. Every
file it writes is read back with `tomllib` before it replaces the old one.
`plan.check` reports faults in the amendments file.
"""

from __future__ import annotations

import datetime
import os
import re
import tomllib
from pathlib import Path

from lw import plan

# The escapes TOML requires in a basic string, besides the quote and the backslash.
_ESCAPES = {"\b": "\\b", "\t": "\\t", "\n": "\\n", "\f": "\\f", "\r": "\\r"}


def toml_string(text: str) -> str:
    """Writes text as a TOML basic string, in quotes.

    Args:
        text: Any text. Non-ASCII characters are kept as they are.

    Returns:
        The quoted string, with the quote, the backslash and every control
        character escaped, so that the text survives a round trip through a
        TOML reader unchanged.

    Raises:
        ValueError: The text holds a lone surrogate, which TOML cannot carry.
    """
    out = ['"']
    for char in text:
        code = ord(char)
        if 0xD800 <= code <= 0xDFFF:
            raise ValueError("a lone surrogate cannot be written to a TOML file")
        if char == '"':
            out.append('\\"')
        elif char == "\\":
            out.append("\\\\")
        elif char in _ESCAPES:
            out.append(_ESCAPES[char])
        elif code < 0x20 or code == 0x7F:
            out.append(f"\\u{code:04X}")
        else:
            out.append(char)
    out.append('"')
    return "".join(out)


def _value(value: object) -> str:
    """Writes one entry value: a string, a flag, a number or a list of strings.

    Raises:
        ValueError: The value has another type.
    """
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, int):
        return str(value)
    if isinstance(value, str):
        return toml_string(value)
    if isinstance(value, list) and all(isinstance(v, str) for v in value):
        return "[" + ", ".join(toml_string(v) for v in value) + "]"
    raise ValueError(f"cannot write {value!r} to an amendments file")


def amendment_table(amendment: dict) -> str:
    """Writes one amendment as an `[[amendment]]` table.

    Args:
        amendment: The entries of the amendment, in the order they are written.
            Keys must be plain names of letters, digits, underscore and hyphen.

    Returns:
        The table, ending with a line end.

    Raises:
        ValueError: A key is not a plain name or a value has a type the file
            does not use.
    """
    lines = ["[[amendment]]"]
    for key, value in amendment.items():
        if not re.fullmatch(r"[A-Za-z0-9_-]+", key):
            raise ValueError(f"cannot write the key {key!r} to an amendments file")
        lines.append(f"{key} = {_value(value)}")
    return "\n".join(lines) + "\n"


def dump(amendments: list[dict]) -> str:
    """Writes a whole amendments file.

    Args:
        amendments: The amendments in file order.

    Returns:
        The file's text: the tables separated by empty lines.

    Raises:
        ValueError: As for `amendment_table`.
    """
    return "\n".join(amendment_table(a) for a in amendments)


def amendments_path(lw: Path) -> Path:
    """Names the project's amendments file.

    Args:
        lw: The project's supervisor directory.
    """
    return lw / "amendments.toml"


def load(lw: Path) -> list[dict]:
    """Reads the project's amendments.

    Args:
        lw: The project's supervisor directory.

    Returns:
        The amendments in file order, each as the entries it has, or an empty
        list when the project has no amendments file.

    Raises:
        ValueError: The file is not valid TOML or `amendment` is not an array
            of tables. The message names the file.
    """
    path = amendments_path(lw)
    if not path.is_file():
        return []
    try:
        data = tomllib.loads(path.read_text(encoding="utf-8"))
    except (tomllib.TOMLDecodeError, UnicodeDecodeError) as exc:
        raise ValueError(f"{path.name}: not valid TOML: {exc}") from exc
    tables = data.get("amendment", [])
    if not isinstance(tables, list) or not all(isinstance(t, dict) for t in tables):
        raise ValueError(f"{path.name}: `amendment` must be an array of `[[amendment]]` tables")
    return tables


def holding_ids(amendments: list[dict], serves: list[str]) -> list[str]:
    """Names the amendments that hold back a task.

    Args:
        amendments: The amendments, as `load` returns them.
        serves: The requirement IDs the task's file lists.

    Returns:
        The IDs of the amendments that change the scope, are still proposed
        and name a requirement the task serves, in file order.
    """
    wanted = set(serves)
    return [
        str(a.get("id", ""))
        for a in amendments
        if a.get("scope") is True and a.get("status") == "proposed" and wanted & {str(r) for r in a.get("requirements", [])}
    ]


def holding(lw: Path, serves: list[str]) -> list[str]:
    """Names the amendments that hold back a task, reading the file afresh.

    Args:
        lw: The project's supervisor directory.
        serves: The requirement IDs the task's file lists.

    Returns:
        As for `holding_ids`.

    Raises:
        ValueError: As for `load`.
    """
    return holding_ids(load(lw), serves)


def _today() -> str:
    """Gives today's date as the files write it."""
    return datetime.date.today().isoformat()


def _write_checked(path: Path, text: str) -> None:
    """Replaces a TOML file by new text after proving that the text parses.

    Args:
        path: The file. Its directory is made when missing.
        text: The new content.

    Raises:
        ValueError: The text is not valid TOML. The old file is left as it was.
    """
    try:
        tomllib.loads(text)
    except tomllib.TOMLDecodeError as exc:
        raise ValueError(f"{path.name}: the text to write is not valid TOML: {exc}") from exc
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(text, encoding="utf-8")
    os.replace(temporary, path)


def _decisions_file(root: Path, lw: Path) -> tuple[Path | None, str]:
    """Finds the project's decisions file.

    Args:
        root: The project's main checkout.
        lw: The project's supervisor directory.

    Returns:
        The file's path, or None when the project has none, with a sentence
        that says why not. The sentence is empty when there is a file.

    Raises:
        ValueError: `milestones.toml` is not valid TOML.
    """
    path = lw / "milestones.toml"
    if not path.is_file():
        return None, "the project has no milestones.toml, so no entry was written to a decisions file"
    try:
        data = tomllib.loads(path.read_text(encoding="utf-8"))
    except (tomllib.TOMLDecodeError, UnicodeDecodeError) as exc:
        raise ValueError(f"milestones.toml: not valid TOML: {exc}") from exc
    name = data.get("decisions")
    if not isinstance(name, str) or not name.strip():
        return None, "milestones.toml names no decisions file, so no entry was written to one"
    return root / name, ""


def _append_decision(path: Path, heading: str, body: list[str]) -> None:
    """Adds a dated entry to the end of the decisions file.

    Args:
        path: The decisions file. It is created when missing.
        heading: The entry's heading line, with its leading marks.
        body: The paragraphs of the entry.
    """
    old = path.read_text(encoding="utf-8") if path.is_file() else ""
    gap = "" if not old else ("\n" if old.endswith("\n") else "\n\n")
    path.write_text(old + gap + "\n".join([heading, "", *[f"{p}\n" for p in body]]), encoding="utf-8")


def _next_id(amendments: list[dict]) -> str:
    """Chooses the ID after the highest `A-n` ID in use."""
    numbers = [int(m.group(1)) for a in amendments if (m := re.fullmatch(r"A-(\d+)", str(a.get("id", ""))))]
    return f"A-{max(numbers, default=0) + 1}"


def _squash(text: str) -> str:
    """Collapses every run of whitespace to one space and trims the ends."""
    return " ".join(text.split())


def propose_amendment(
    root: Path, lw: Path, title: str, text: str, requirements: list[str], scope: bool, check_known: bool = True
) -> tuple[str, list[str]]:
    """Records that the specification has a gap or a conflict.

    Args:
        root: The project's main checkout.
        lw: The project's supervisor directory.
        title: A short name for the amendment.
        text: What is missing or in conflict, and what to change.
        requirements: IDs of the requirements the amendment touches.
        scope: Whether the change alters the scope of the project. When true,
            tasks that serve one of the requirements are held back and the user
            gets a note in `inbox/jim`.
        check_known: Whether an ID that `requirements.toml` does not define is
            an error. The check is skipped when the project has no such file.
            `plan check` reports such an ID in any case.

    Returns:
        The new amendment's ID, and lines for the person who ran the command
        about what was not written.

    Raises:
        ValueError: An ID is unknown, a file that is read cannot be parsed, or
            a text cannot be written to TOML. Nothing is written then.
        OSError: A file cannot be written.

    Side effects:
        Appends a table to `amendments.toml`, an entry to the decisions file
        when the project has one, and a note when `scope` is true.
    """
    if check_known and (lw / "requirements.toml").is_file():
        known = {r.id for r in plan.load_requirements(root, lw)}
        unknown = [r for r in requirements if r not in known]
        if unknown:
            raise ValueError(f"unknown requirement {', '.join(repr(r) for r in unknown)}: requirements.toml does not define it")
    existing = load(lw)
    decisions, skipped = _decisions_file(root, lw)
    name = _next_id(existing)
    date = _today()
    table = amendment_table(
        {"id": name, "date": date, "title": title, "text": text, "requirements": list(requirements), "scope": scope, "status": "proposed"}
    )
    path = amendments_path(lw)
    old = path.read_text(encoding="utf-8") if path.is_file() else ""
    _write_checked(path, old + ("" if not old else "\n" if old.endswith("\n") else "\n\n") + table)
    left = [skipped] if skipped else []
    if decisions is not None:
        _append_decision(
            decisions,
            f"## {date}: proposed amendment {name}: {_squash(title)}",
            [text.strip(), f"Requirements: {', '.join(requirements) or 'none'}.", f"Changes scope: {'yes' if scope else 'no'}."],
        )
    if scope:
        _write_note(root, lw, name, title, text, requirements, decisions)
    return name, left


def _write_note(root: Path, lw: Path, name: str, title: str, text: str, requirements: list[str], decisions: Path | None) -> Path:
    """Writes the note that asks the user to answer an amendment that changes the scope.

    The note has the four parts of a hand-off note: what is needed from the
    reader, the part concerned, what was tried and the files to open first.

    Args:
        root: The project's main checkout.
        lw: The project's supervisor directory.
        name: The amendment's ID.
        title: The amendment's title.
        text: The amendment's text.
        requirements: The requirement IDs the amendment names.
        decisions: The decisions file, or None when the project has none.

    Returns:
        The note's path, `inbox/jim/amendment-<id>.md` under `lw`.
    """
    note = lw / "inbox" / "jim" / f"amendment-{name}.md"
    note.parent.mkdir(parents=True, exist_ok=True)
    held = "Tasks that serve those requirements wait until you answer." if requirements else "No requirement is named, so no task is held back."
    files = [f"{amendments_path(lw)}", str(decisions) if decisions is not None else "the project's specification"]
    lines = [
        f"# Amendment {name} needs jim",
        "",
        f"Project: {root}",
        "",
        "## 1. Needed from you",
        "",
        f"Decide whether to approve the change to the scope that amendment {name} proposes: {_squash(title)}. "
        f"Answer with `lw triage answer {name} approve` or `lw triage answer {name} decline`. {held}",
        "",
        "## 2. Where the problem sits",
        "",
        f"Requirements concerned: {', '.join(requirements) or 'none named'}.",
        "",
        text.strip(),
        "",
        "## 3. Tried and ruled out",
        "",
        "- Nothing was tried: a gap or conflict in the specification cannot be settled by a worker or by the orchestrator.",
        "",
        "## 4. Files to open first",
        "",
        *[f"{i}. {entry}" for i, entry in enumerate(files, 1)],
        "",
    ]
    note.write_text("\n".join(lines), encoding="utf-8")
    return note


def answer(root: Path, lw: Path, name: str, decision: str, note: str = "") -> list[str]:
    """Records the user's answer to a proposed amendment.

    Args:
        root: The project's main checkout.
        lw: The project's supervisor directory.
        name: The amendment's ID.
        decision: `approved` or `declined`.
        note: The user's reason, or an empty string for none.

    Returns:
        Lines for the person who ran the command about what was not written.

    Raises:
        ValueError: The ID is unknown, the amendment was answered before, the
            decision is not one of the two words, or a file cannot be parsed.
            Nothing is written then.
        OSError: A file cannot be written.

    Side effects:
        Rewrites `amendments.toml` and appends an entry to the decisions file
        when the project has one. A task that the amendment held back is free
        again at once.
    """
    if decision not in ("approved", "declined"):
        raise ValueError(f"the decision must be approved or declined, not {decision!r}")
    amendments = load(lw)
    found = next((a for a in amendments if a.get("id") == name), None)
    if found is None:
        raise ValueError(f"no amendment {name!r} in {amendments_path(lw).name}")
    if found.get("status") != "proposed":
        raise ValueError(f"amendment {name} is already {found.get('status')}")
    decisions, skipped = _decisions_file(root, lw)
    date = _today()
    found["status"] = decision
    found["answered"] = date
    if note:
        found["answer_note"] = note
    _write_checked(amendments_path(lw), dump(amendments))
    if decisions is not None:
        body = [f"The user recorded amendment {name} as {decision}. It proposed: {_squash(str(found.get('title', '')))}."]
        if note:
            body.append(note.strip())
        _append_decision(decisions, f"## {date}: amendment {name} {decision}", body)
    return [skipped] if skipped else []


def propose_defect(root: Path, lw: Path, task_id: str, title: str, text: str) -> str:
    """Writes a draft task for a defect found in the work of a task.

    Args:
        root: The project's main checkout.
        lw: The project's supervisor directory.
        task_id: The task whose work has the defect. It must have a task file.
        title: A short name for the defect.
        text: What was found.

    Returns:
        The new task's ID, `<task>-d<n>` with the first free number. Its file
        has `draft = true`, the kind, milestone and requirements of the
        origin, a need on the origin, and empty `allowed` and `acceptance`
        lists for the orchestrator to fill in.

    Raises:
        FileNotFoundError: The origin has no task file.
        ValueError: The origin's file is not valid TOML or the text cannot
            be written to TOML.
    """
    source = lw / "tasks" / f"{task_id}.toml"
    try:
        data = tomllib.loads(source.read_text(encoding="utf-8"))
    except tomllib.TOMLDecodeError as exc:
        raise ValueError(f"{source.name}: not valid TOML: {exc}") from exc
    lines = ["draft = true", f"found_in = {toml_string(task_id)}", f"kind = {toml_string(str(data.get('kind', 'general')))}"]
    if data.get("milestone"):
        lines.append(f"milestone = {toml_string(str(data['milestone']))}")
    goal = title.strip() + "\n\n" + text.strip()
    lines += [
        f"serves = {_value([str(s) for s in data.get('serves', [])])}",
        f"needs = {_value([task_id])}",
        f"goal = {toml_string(goal)}",
        "allowed = []",
        "acceptance = []",
    ]
    content = "\n".join(lines) + "\n"
    tomllib.loads(content)
    number = 1
    while True:
        path = lw / "tasks" / f"{task_id}-d{number}.toml"
        try:
            with open(path, "x", encoding="utf-8") as fh:
                fh.write(content)
        except FileExistsError:
            number += 1
            continue
        return path.stem
