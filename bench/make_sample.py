"""Generates the sample project and its ten hand-written tasks for supervisor verification.

The sample is a small inventory library called ``tally`` with a few planted
defects and missing features. Each task has an acceptance test that was
written here, by the orchestrator, and reaches the worker through the task's
overlay directory. The supervisor's unattended batch run over these tasks is
the evidence for the checks in section 6 of the spec.

Usage:
    python3 -m bench.make_sample DIR
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

from lw import supervisor

_FILES = {
    "tally/__init__.py": '"""Small inventory toolkit."""\n',
    "tally/stats.py": '''"""Summary statistics over lists of numbers."""


def mean(values):
    """Return the arithmetic mean. Raises ValueError on an empty list."""
    if not values:
        raise ValueError("mean of empty list")
    return sum(values) / len(values)


def median(values):
    """Return the median. Raises ValueError on an empty list."""
    if not values:
        raise ValueError("median of empty list")
    ordered = sorted(values)
    return ordered[len(ordered) // 2]
''',
    "tally/parse.py": '''"""Reads inventory records from comma-separated text."""


def parse_line(line):
    """Turn 'name,qty,price' into (name, int qty, float price)."""
    name, qty, price = line.split(",")
    return name, int(qty), float(price)


def parse_text(text):
    """Parse every line of a text into a list of records."""
    return [parse_line(line) for line in text.splitlines()]
''',
    "tally/fmt.py": '''"""Formats values for display."""


def format_money(amount):
    """Return an amount as dollars with two decimals, for example $3.50."""
    return "$" + str(round(amount, 2))
''',
    "tally/store.py": '''"""An in-memory inventory."""


class Inventory:
    """Holds item quantities and unit prices by name."""

    def __init__(self):
        self.items = {}

    def add(self, name, qty, price):
        """Add stock. A known item keeps its old price unless a new one is given."""
        if qty <= 0:
            raise ValueError("qty must be positive")
        old_qty, _ = self.items.get(name, (0, price))
        self.items[name] = (old_qty + qty, price)

    def quantity(self, name):
        """Return the stock of an item, zero when unknown."""
        return self.items.get(name, (0, 0.0))[0]
''',
    "tests/test_base.py": '''from tally.parse import parse_line
from tally.stats import mean
from tally.store import Inventory


def test_mean():
    assert mean([1, 2, 3]) == 2


def test_parse_line():
    assert parse_line("bolt,3,0.25") == ("bolt", 3, 0.25)


def test_add():
    inv = Inventory()
    inv.add("bolt", 3, 0.25)
    inv.add("bolt", 2, 0.25)
    assert inv.quantity("bolt") == 5
''',
    "conftest.py": "",
    ".gitignore": "__pycache__/\n.pytest_cache/\n",
    "README.md": "# tally\n\nSample project for supervisor verification. Generated; do not edit by hand.\n",
}

# Each task: id, kind, goal, allowed paths, test file content.
_TASKS = [
    (
        "t01-median-even",
        "bugfix",
        "tally.stats.median returns the upper middle value for a list of even length. "
        "It must return the mean of the two middle values.",
        ["tally/stats.py"],
        "from tally.stats import median\n\n\ndef test_even():\n    assert median([4, 1, 3, 2]) == 2.5\n\n\n"
        "def test_odd():\n    assert median([3, 1, 2]) == 2\n\n\ndef test_single():\n    assert median([7]) == 7\n",
    ),
    (
        "t02-mode",
        "feature",
        "Add tally.stats.mode(values): the most frequent value. On a tie return the smallest of the tied values. "
        "Raise ValueError on an empty list.",
        ["tally/stats.py"],
        "import pytest\n\nfrom tally.stats import mode\n\n\ndef test_mode():\n    assert mode([1, 2, 2, 3]) == 2\n\n\n"
        "def test_tie():\n    assert mode([3, 1, 3, 1, 2]) == 1\n\n\ndef test_empty():\n    with pytest.raises(ValueError):\n        mode([])\n",
    ),
    (
        "t03-parse-whitespace",
        "bugfix",
        "tally.parse.parse_line must ignore spaces around each field, so ' bolt , 3 , 0.25 ' parses like 'bolt,3,0.25'. "
        "A line that does not have exactly three fields must raise ValueError naming the line.",
        ["tally/parse.py"],
        "import pytest\n\nfrom tally.parse import parse_line\n\n\ndef test_spaces():\n"
        "    assert parse_line(' bolt , 3 , 0.25 ') == ('bolt', 3, 0.25)\n\n\n"
        "def test_bad_field_count():\n    with pytest.raises(ValueError, match='a,b'):\n        parse_line('a,b')\n",
    ),
    (
        "t04-parse-comments",
        "feature",
        "tally.parse.parse_text must skip blank lines and lines whose first non-space character is '#'.",
        ["tally/parse.py"],
        "from tally.parse import parse_text\n\n\ndef test_skips():\n"
        "    text = '# stock\\n\\nbolt,3,0.25\\n   # note\\nnut,10,0.1\\n\\n'\n"
        "    assert parse_text(text) == [('bolt', 3, 0.25), ('nut', 10, 0.1)]\n",
    ),
    (
        "t05-format-money",
        "bugfix",
        "tally.fmt.format_money must always show two decimals and group thousands with commas: 3.5 -> '$3.50', "
        "1234567.891 -> '$1,234,567.89'. A negative amount puts the minus sign before the dollar sign: -2 -> '-$2.00'.",
        ["tally/fmt.py"],
        "from tally.fmt import format_money\n\n\ndef test_two_decimals():\n    assert format_money(3.5) == '$3.50'\n\n\n"
        "def test_thousands():\n    assert format_money(1234567.891) == '$1,234,567.89'\n\n\n"
        "def test_negative():\n    assert format_money(-2) == '-$2.00'\n\n\ndef test_zero():\n    assert format_money(0) == '$0.00'\n",
    ),
    (
        "t06-inventory-remove",
        "feature",
        "Add Inventory.remove(name, qty): take stock out. Raise KeyError for an unknown item and ValueError when qty is "
        "not positive or exceeds the stock. An item whose stock reaches zero is dropped from the inventory.",
        ["tally/store.py"],
        "import pytest\n\nfrom tally.store import Inventory\n\n\ndef make():\n    inv = Inventory()\n    inv.add('bolt', 5, 0.25)\n    return inv\n\n\n"
        "def test_remove():\n    inv = make()\n    inv.remove('bolt', 2)\n    assert inv.quantity('bolt') == 3\n\n\n"
        "def test_remove_all_drops_item():\n    inv = make()\n    inv.remove('bolt', 5)\n    assert 'bolt' not in inv.items\n\n\n"
        "def test_too_many():\n    with pytest.raises(ValueError):\n        make().remove('bolt', 6)\n\n\n"
        "def test_unknown():\n    with pytest.raises(KeyError):\n        make().remove('nut', 1)\n\n\n"
        "def test_not_positive():\n    with pytest.raises(ValueError):\n        make().remove('bolt', 0)\n",
    ),
    (
        "t07-inventory-total",
        "feature",
        "Add Inventory.total_value(): the sum of quantity times unit price over all items, rounded to two decimals. "
        "An empty inventory is worth 0.0.",
        ["tally/store.py"],
        "from tally.store import Inventory\n\n\ndef test_total():\n    inv = Inventory()\n    inv.add('bolt', 3, 0.25)\n"
        "    inv.add('nut', 10, 0.1)\n    assert inv.total_value() == 1.75\n\n\ndef test_empty():\n    assert Inventory().total_value() == 0.0\n",
    ),
    (
        "t08-add-price-rule",
        "bugfix",
        "Inventory.add documents that a known item keeps its old price unless a new one is given, but it always "
        "overwrites the price. Change the signature to add(name, qty, price=None): for a known item, price=None keeps "
        "the old price; for an unknown item, price=None raises ValueError.",
        ["tally/store.py"],
        "import pytest\n\nfrom tally.store import Inventory\n\n\ndef test_keeps_price():\n    inv = Inventory()\n"
        "    inv.add('bolt', 1, 0.25)\n    inv.add('bolt', 1)\n    assert inv.items['bolt'] == (2, 0.25)\n\n\n"
        "def test_new_price():\n    inv = Inventory()\n    inv.add('bolt', 1, 0.25)\n    inv.add('bolt', 1, 0.30)\n"
        "    assert inv.items['bolt'] == (2, 0.30)\n\n\ndef test_unknown_needs_price():\n"
        "    with pytest.raises(ValueError):\n        Inventory().add('nut', 1)\n",
    ),
    (
        "t09-json-round-trip",
        "feature",
        "Add Inventory.to_json() returning a JSON string and the class method Inventory.from_json(text) that rebuilds an "
        "equal inventory. The JSON is an object mapping each item name to an object with the keys 'qty' and 'price', "
        "with names in sorted order.",
        ["tally/store.py"],
        "import json\n\nfrom tally.store import Inventory\n\n\ndef test_round_trip():\n    inv = Inventory()\n"
        "    inv.add('nut', 10, 0.1)\n    inv.add('bolt', 3, 0.25)\n    text = inv.to_json()\n"
        "    assert json.loads(text) == {'bolt': {'qty': 3, 'price': 0.25}, 'nut': {'qty': 10, 'price': 0.1}}\n"
        "    assert list(json.loads(text)) == ['bolt', 'nut']\n    assert Inventory.from_json(text).items == inv.items\n",
    ),
    (
        "t10-report-cli",
        "feature",
        "Add a command-line entry point: `python3 -m tally report FILE` reads inventory records from FILE in the format "
        "tally.parse understands and prints one line per item as 'name qty' in input order, then a last line "
        "'total N' where N is the sum of qty times price with exactly two decimals. A missing file prints an error "
        "to stderr and exits with status 2.",
        ["tally/__main__.py", "tally/cli.py"],
        "import subprocess\nimport sys\n\n\ndef run(*args):\n"
        "    return subprocess.run([sys.executable, '-m', 'tally', *args], capture_output=True, text=True)\n\n\n"
        "def test_report(tmp_path):\n    f = tmp_path / 'stock.csv'\n    f.write_text('bolt,3,0.25\\nnut,10,0.1\\n')\n"
        "    done = run('report', str(f))\n    assert done.returncode == 0\n"
        "    assert done.stdout.splitlines() == ['bolt 3', 'nut 10', 'total 1.75']\n\n\n"
        "def test_missing_file(tmp_path):\n    done = run('report', str(tmp_path / 'none.csv'))\n"
        "    assert done.returncode == 2\n    assert done.stderr.strip() != ''\n",
    ),
]


def make(root: Path) -> None:
    """Writes the sample project, its supervisor settings and its tasks, and commits them.

    Args:
        root: Directory to create. It must not exist yet.

    Raises:
        FileExistsError: The directory already exists.
    """
    root.mkdir(parents=True)
    for rel, content in _FILES.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
    lw = root / ".lw"
    (lw / "tasks").mkdir(parents=True)
    settings = supervisor._PROJECT_TEMPLATE.replace(
        "regression = []", 'regression = ["python3 -m pytest -q -p no:cacheprovider tests/test_base.py"]'
    )
    (lw / "project.toml").write_text(settings, encoding="utf-8")
    (lw / ".gitignore").write_text("worktrees/\nrecords/\noutcomes/\nruns/\ninbox/\n", encoding="utf-8")
    for task_id, kind, goal, allowed, test in _TASKS:
        test_rel = f"tests/test_{task_id.split('-')[0]}.py"
        allowed_toml = ", ".join(f'"{a}"' for a in allowed)
        (lw / "tasks" / f"{task_id}.toml").write_text(
            f'kind = "{kind}"\ngoal = """\n{goal}\n"""\nallowed = [{allowed_toml}]\n'
            f'acceptance = ["python3 -m pytest -q -p no:cacheprovider {test_rel}"]\n',
            encoding="utf-8",
        )
        overlay = lw / "tasks" / f"{task_id}.files" / test_rel
        overlay.parent.mkdir(parents=True)
        overlay.write_text(test, encoding="utf-8")
    for args in (
        ["git", "init", "-q", "-b", "main"],
        ["git", "add", "-A"],
        ["git", "-c", "user.name=lw-sample", "-c", "user.email=lw-sample@localhost", "commit", "-q", "-m", "sample project and tasks"],
    ):
        subprocess.run(args, cwd=root, check=True)


if __name__ == "__main__":
    make(Path(sys.argv[1]))
    print("\n".join(t[0] for t in _TASKS))
