"""Checks the helper that rewrites a marked part of a text file.

The invariants under test: text outside the two marker lines comes back byte
for byte, writing the same body twice changes nothing, and every fault in the
markers raises an error that names the marker lines.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from lw import regions

BEGIN = "<!-- lw:table begin -->"
END = "<!-- lw:table end -->"
DOC = f"# Title\r\n\ntext\twith  odd spacing \n{BEGIN}\nold\nlines\n{END}\nafter, no final newline"


def test_replace_swaps_only_the_region():
    out = regions.replace_region(DOC, "table", "new body")
    assert out == f"# Title\r\n\ntext\twith  odd spacing \n{BEGIN}\nnew body\n{END}\nafter, no final newline"


def test_text_outside_is_kept_byte_for_byte():
    out = regions.replace_region(DOC, "table", "x\ny\n")
    head, tail = DOC.split(BEGIN)[0], DOC.split(END)[1]
    assert out.startswith(head + BEGIN + "\n")
    assert out.endswith("\n" + END + tail)


def test_one_line_end_follows_the_body():
    assert regions.replace_region(DOC, "table", "a\n") == regions.replace_region(DOC, "table", "a")


def test_empty_body_leaves_no_line_between_markers():
    out = regions.replace_region(DOC, "table", "")
    assert f"{BEGIN}\n{END}" in out
    assert regions.read_region(out, "table") == ""


def test_replace_is_idempotent_and_read_returns_the_body():
    once = regions.replace_region(DOC, "table", "| a |\n| b |")
    assert regions.replace_region(once, "table", "| a |\n| b |") == once
    assert regions.read_region(once, "table") == "| a |\n| b |"


def test_read_region_of_the_original():
    assert regions.read_region(DOC, "table") == "old\nlines"


def test_other_regions_are_not_touched():
    text = "<!-- lw:one begin -->\n1\n<!-- lw:one end -->\n<!-- lw:two begin -->\n2\n<!-- lw:two end -->\n"
    out = regions.replace_region(text, "two", "22")
    assert regions.read_region(out, "one") == "1"
    assert regions.read_region(out, "two") == "22"


@pytest.mark.parametrize(
    "text",
    [
        f"{END}\n",
        f"{BEGIN}\nbody\n",
        "no markers\n",
        f"{BEGIN}\n{BEGIN}\nx\n{END}\n",
        f"{BEGIN}\nx\n{END}\n{END}\n",
        f"{END}\nx\n{BEGIN}\n",
    ],
    ids=["no begin", "no end", "neither", "begin twice", "end twice", "wrong order"],
)
def test_marker_faults_raise_and_name_the_markers(text):
    for call in (lambda: regions.replace_region(text, "table", "b"), lambda: regions.read_region(text, "table")):
        with pytest.raises(ValueError) as info:
            call()
        assert BEGIN in str(info.value)
        assert END in str(info.value)


def test_write_region_reports_change_and_leaves_an_unchanged_file_alone(tmp_path: Path):
    path = tmp_path / "doc.md"
    path.write_bytes(DOC.encode())
    assert regions.write_region(path, "table", "new") is True
    mtime = path.stat().st_mtime_ns
    assert regions.write_region(path, "table", "new") is False
    assert path.stat().st_mtime_ns == mtime
    assert path.read_bytes().startswith(b"# Title\r\n")
