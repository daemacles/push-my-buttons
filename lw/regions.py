"""Replaces a named, generated part of a text file and leaves the rest alone.

Some project documents hold a table or a list that a command writes, next to
text a person writes. The generated part stands between two marker lines of
the form `<!-- lw:NAME begin -->` and `<!-- lw:NAME end -->`, each on a line
of its own. `lw queue --write` and `lw plan render` use this module to write
such a part, and `lw plan check` uses it to read one back and compare.

Both functions work on text, not on files, so a caller decides when and how
the result is stored.
"""

from __future__ import annotations

from pathlib import Path


def _marker_lines(name: str) -> tuple[str, str]:
    """Returns the begin and end marker lines of a region, without line ends."""
    return f"<!-- lw:{name} begin -->", f"<!-- lw:{name} end -->"


def _locate(lines: list[str], name: str) -> tuple[int, int]:
    """Finds the two marker lines of a region.

    Args:
        lines: The text split into lines that keep their line ends.
        name: The region's name.

    Returns:
        The indexes in `lines` of the begin marker line and the end marker line.

    Raises:
        ValueError: A marker line is missing or occurs more than once, or the
            end comes before the begin. The message names both marker lines.
    """
    begin, end = _marker_lines(name)
    found = {begin: [], end: []}
    for index, line in enumerate(lines):
        stripped = line.strip()
        if stripped in found:
            found[stripped].append(index)
    pair = f"{begin!r} and {end!r}"
    for marker, places in found.items():
        if not places:
            raise ValueError(f"the text lacks the marker line {marker!r}; a region needs the lines {pair}")
        if len(places) > 1:
            raise ValueError(f"the marker line {marker!r} occurs {len(places)} times; the region needs the lines {pair} once each")
    first, last = found[begin][0], found[end][0]
    if last < first:
        raise ValueError(f"the marker lines are in the wrong order; {begin!r} must come before {end!r}")
    return first, last


def read_region(text: str, name: str) -> str:
    """Returns what stands between the two marker lines of a region.

    Args:
        text: The whole file's text.
        name: The region's name, the NAME of the marker lines.

    Returns:
        The lines between the markers, without the line end after the last
        one. An empty region gives an empty string.

    Raises:
        ValueError: A marker line is missing, occurs more than once, or the
            two are in the wrong order.
    """
    lines = text.splitlines(keepends=True)
    first, last = _locate(lines, name)
    return "".join(lines[first + 1 : last]).removesuffix("\n").removesuffix("\r")


def replace_region(text: str, name: str, body: str) -> str:
    """Puts new content between the two marker lines of a region.

    Args:
        text: The whole file's text.
        name: The region's name, the NAME of the marker lines.
        body: The new content. One line end is added after it. An empty
            string leaves the region with no line between the markers.

    Returns:
        The new text. The marker lines stay, and everything outside them is
        returned byte for byte.

    Raises:
        ValueError: A marker line is missing, occurs more than once, or the
            two are in the wrong order.
    """
    lines = text.splitlines(keepends=True)
    first, last = _locate(lines, name)
    middle = body.removesuffix("\n") + "\n" if body else ""
    return "".join(lines[: first + 1]) + middle + "".join(lines[last:])


def write_region(path: Path, name: str, body: str) -> bool:
    """Replaces a region of a file on disk and says whether the file changed.

    Args:
        path: The file to update. It is read and written as UTF-8 with its
            line ends kept as they are.
        name: The region's name, the NAME of the marker lines.
        body: The new content of the region, as for `replace_region`.

    Returns:
        True when the file's content changed. When it is False the file was
        not written, so its modification time stays.

    Raises:
        ValueError: The file's markers are missing, repeated or out of order.
        OSError: The file cannot be read or written.
    """
    old = path.read_bytes().decode("utf-8")
    new = replace_region(old, name, body)
    if new == old:
        return False
    path.write_bytes(new.encode("utf-8"))
    return True
