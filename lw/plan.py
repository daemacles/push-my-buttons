"""Keeps a project's requirements as checked data with stable IDs.

A project may give each requirement of its specification a stable ID in
`.lw/requirements.toml`, which also quotes the words of the specification
that the ID stands for, so that a rewrite that loses the words is noticed.
The specification and every other source file are never edited by this
module.

    spec = "SPEC.md"            default source file, relative to the project root

    [[requirement]]
    id = "R-6A-1"
    text = "the words of the spec this ID stands for"
    source = "docs/OTHER.md"    optional: a source file other than `spec`

The `plan check` command reads the file and reports every fault it finds, so
that a person or the orchestrator can fix them in one pass. It is wired into
`supervisor.main`.
"""

from __future__ import annotations

import re
import subprocess
import tomllib
from dataclasses import dataclass
from pathlib import Path

# What a requirement's ID may look like.
_ID_PATTERN = re.compile(r"[A-Za-z][A-Za-z0-9._-]*")


@dataclass
class Requirement:
    """One requirement: a stable ID and the specification words it stands for.

    Attributes:
        id: The stable name other files use to refer to the requirement.
        text: Words that must occur in the source file. Line breaks and runs
            of spaces there do not matter.
        source: Path of the file that holds the words, relative to the
            project root. It is the file's `spec` when the entry names none.
    """

    id: str
    text: str
    source: str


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
            )
        )
    return out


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


def check(root: Path, lw: Path) -> tuple[list[str], list[str]]:
    """Checks the project's requirements against their source files and git.

    Args:
        root: The project's main checkout, a git repository.
        lw: The project's supervisor directory.

    Returns:
        The findings and the notes, one line each. A finding is a fault that
        should be fixed; a project with none is sound. This function never
        raises for a fault in the project's own files.
    """
    findings: list[str] = []
    label = _label(root, lw / "requirements.toml")
    try:
        reqs = load_requirements(root, lw)
    except FileNotFoundError:
        findings.append(f"{label}: missing")
        return findings, []
    except ValueError as exc:
        return [str(exc)], []
    _check_requirements(root, reqs, label, findings)
    if not _is_tracked(root, label):
        findings.append(f"{label}: not tracked by git; the plan must be kept in git")
    return findings, []


def run(root: Path, lw: Path, subcommand: str) -> int:
    """Runs `plan check` and prints what it found.

    Args:
        root: The project's main checkout.
        lw: The project's supervisor directory.
        subcommand: `check`.

    Returns:
        The process exit status: one when there is a finding, otherwise zero.

    Side effects:
        Prints to standard output.
    """
    findings, notes = check(root, lw)
    for line in [*findings, *notes]:
        print(line)
    if findings:
        return 1
    print(f"plan ok: {len(load_requirements(root, lw))} requirements")
    return 0
