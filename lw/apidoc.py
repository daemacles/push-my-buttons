"""Turns a tree of HTML documentation pages into plain text files a worker can search.

Documentation tools for programming libraries write HTML meant for a browser.
A worker reads files with search tools, where markup and navigation bars are
noise. This module keeps the text of each page's main content, mirrors the
page tree as ``.txt`` files, and writes an index. The supervisor's
``reference`` commands run it after the documentation tool, for example
after ``cargo doc``.

Usage:
    python3 -m lw.apidoc HTML_DIR OUT_DIR
"""

from __future__ import annotations

import sys
from html.parser import HTMLParser
from pathlib import Path

# Elements whose content is navigation, styling or program text, not documentation.
_SKIPPED = frozenset({"script", "style", "nav", "head", "button", "template", "noscript", "rustdoc-search", "rustdoc-toolbar"})

# Elements that end a line of text when they open or close.
_BLOCKS = frozenset({"p", "div", "section", "li", "tr", "dt", "dd", "pre", "summary", "details", "table", "ul", "ol", "br",
                     "h1", "h2", "h3", "h4", "h5", "h6"})

# Elements with no closing tag, which must not be counted as open.
_VOID = frozenset({"br", "img", "hr", "meta", "link", "input", "wbr", "area", "base", "col", "embed", "source", "track"})

# Directory names inside a documentation tree that hold no page worth keeping:
# rendered source listings, style assets and cross-reference tables.
_SKIPPED_DIRS = frozenset({"src", "static.files", "implementors", "trait.impl", "type.impl", "search.desc", "search.index"})

# Whole lines that are page furniture of the Rust documentation tool: links to
# source listings, anchors and buttons. They carry nothing a reader needs.
_NOISE = frozenset({"Source", "Source§", "§", "Expand description", "Copy item path", "Search", "Settings", "Help"})

# A page with less text than this many characters is a redirect or an empty stub.
_MIN_CHARS = 40


class _TextOf(HTMLParser):
    """Collects the readable text of one HTML page.

    When the page has a ``main`` element, only its content is kept, which
    drops side bars and page chrome. Otherwise the whole body is kept. Text
    inside ``pre`` keeps its line breaks. A heading starts with one ``#`` per
    level.

    Attributes:
        parts: The text pieces collected so far, in page order.
    """

    def __init__(self, only_main: bool) -> None:
        """Starts an empty collection.

        Args:
            only_main: True keeps only what is inside the ``main`` element.
        """
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self._only_main = only_main
        self._in_main = 0
        self._skipping = 0
        self._pre = 0

    def handle_starttag(self, tag: str, attrs: list) -> None:
        """Tracks which element is open and breaks the line at block elements."""
        if tag in _VOID:
            if tag == "br":
                self.parts.append("\n")
            return
        if tag == "main":
            self._in_main += 1
        if tag in _SKIPPED:
            self._skipping += 1
        if tag == "pre":
            self._pre += 1
        if tag in _BLOCKS:
            self.parts.append("\n")
        if tag[0] == "h" and tag[1:].isdigit():
            self.parts.append("#" * int(tag[1:]) + " ")

    def handle_endtag(self, tag: str) -> None:
        """Closes the element and breaks the line after block elements."""
        if tag == "main":
            self._in_main = max(0, self._in_main - 1)
        if tag in _SKIPPED:
            self._skipping = max(0, self._skipping - 1)
        if tag == "pre":
            self._pre = max(0, self._pre - 1)
        if tag in _BLOCKS:
            self.parts.append("\n")

    def handle_data(self, data: str) -> None:
        """Keeps text that is inside the wanted region and outside skipped elements."""
        if self._skipping or (self._only_main and not self._in_main):
            return
        # Outside preformatted text a line break in the source is only a space.
        if self._pre:
            self.parts.append(data)
            return
        # A space at either end separates this piece from its neighbours.
        lead = " " if data[:1].isspace() else ""
        trail = " " if data[-1:].isspace() else ""
        self.parts.append(lead + " ".join(data.split()) + trail if data.strip() else " ")


def page_text(html: str) -> str:
    """Extracts the readable text of one documentation page.

    Args:
        html: The page's HTML source.

    Returns:
        The text, with at most one blank line in a row and no trailing spaces.
    """
    parser = _TextOf(only_main="<main" in html)
    parser.feed(html)
    lines = [line.rstrip() for line in "".join(parser.parts).splitlines()]
    out: list[str] = []
    for line in lines:
        bare = line.strip()
        # A heading with no words is an anchor the page hangs a link on.
        if bare in _NOISE or (bare and not bare.strip("#")):
            continue
        if not bare:
            line = ""
        if line or (out and out[-1]):
            out.append(line)
    return "\n".join(out).strip() + "\n"


def convert_tree(source: Path, target: Path) -> int:
    """Converts every documentation page under a directory to a text file.

    Args:
        source: Root of the HTML documentation tree.
        target: Directory that receives the text files, at the same relative
            paths with the suffix ``.txt``, and an ``INDEX.md`` that lists
            them. Existing files with the same names are overwritten.

    Returns:
        The number of pages written.
    """
    written: list[Path] = []
    for page in sorted(source.rglob("*.html")):
        rel = page.relative_to(source)
        if _SKIPPED_DIRS & set(rel.parts[:-1]):
            continue
        text = page_text(page.read_text(encoding="utf-8", errors="replace"))
        if len(text) < _MIN_CHARS:
            continue
        out = (target / rel).with_suffix(".txt")
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(text, encoding="utf-8")
        written.append(out.relative_to(target))
    lines = [
        "# Library documentation",
        "",
        "One text file per documentation page. A file is named after the item it describes,",
        "for example `struct.Name.txt` or `fn.name.txt`; `index.txt` describes a module or library.",
        "Search the files with Grep, or open one from this list.",
        "",
    ]
    lines += [f"- {rel}" for rel in written]
    target.mkdir(parents=True, exist_ok=True)
    (target / "INDEX.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return len(written)


def main(argv: list[str] | None = None) -> int:
    """Runs the converter from the command line.

    Args:
        argv: The source and target directories. None reads the process's
            own arguments.

    Returns:
        Zero when at least one page was written, one otherwise.
    """
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 2:
        print(__doc__.strip().splitlines()[-1].strip(), file=sys.stderr)
        return 1
    count = convert_tree(Path(args[0]), Path(args[1]))
    print(f"{count} pages written to {args[1]}")
    return 0 if count else 1


if __name__ == "__main__":
    sys.exit(main())
