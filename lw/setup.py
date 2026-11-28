"""Sets a project up for the supervisor and brings it up to date with the system's templates.

A template is a settings file plus a rules text that the supervisor keeps in
`lw/templates/`. A refinement made to a template, such as a better limit or a
clearer rule, reaches every project that uses it the next time ``lw sync``
runs there, and what the project set by hand stays untouched.

The project holds three copies, which this module alone writes and which
nobody edits by hand:

    .lw/template.common.toml  the settings every project gets
    .lw/template.toml         what the project's kind of template adds or changes
    .lw/rules.template.md     the rules texts given to every worker

and one file of its own, ``.lw/project.toml``, which is created once and never
changed here. `lw.supervisor.load_project` lays the two settings copies and
that file over each other. The command ``lw doctor``, in `lw.doctor`, uses `render` to tell whether
the copies are current. `lw.supervisor` calls `sync` for the ``sync`` command and
imports this module only when that command runs, because this module imports
`lw.supervisor` itself.
"""

from __future__ import annotations

import subprocess
import tomllib
from pathlib import Path

from lw import supervisor

# Directory of the system's templates. Tests point `sync` and `render` at
# another one through their ``templates`` parameter.
TEMPLATES_DIR = Path(__file__).resolve().parent / "templates"

# Name of the template file and rules text every project gets, in addition to the one it picks.
COMMON = "common"

# First line of each copy: it names the command that rewrites the file. A TOML file takes it as a comment and
# a Markdown file as an HTML comment.
_TOML_HEADER = "# Written by `lw sync`. Do not edit by hand: run `lw sync` to rewrite this file from the system's template.\n"
_MD_HEADER = "<!-- Written by `lw sync`. Do not edit by hand: run `lw sync` to rewrite this file from the system's template. -->\n"

# Lines `.lw/.gitignore` must hold so that the supervisor's working data stays out of version control.
_IGNORED = ("worktrees/", "records/", "outcomes/", "runs/", "inbox/", "reference/", "locks/")

# What a new `.lw/project.toml` holds: no setting, only the explanation and examples.
_PROJECT_TOML = """\
# This project's own settings. They are laid over the system's templates:
# first `.lw/template.common.toml`, then `.lw/template.toml`, then this file.
# A table here is merged with the template's table key by key, at every depth.
# Any other value, a list included, replaces the template's value.
#
# The two template files and `.lw/rules.template.md` are written by `lw sync`
# and are never edited by hand. Everything this project sets itself goes here,
# and `lw sync` never changes this file.
#
# Examples:
# regression = ["make test"]
# protected = ["docs/*"]
# rules_file = ".lw/rules.md"      # text added after the template's rules
#
# [bounds]
# max_changed_lines = 800
#
# [gates]
# acceptance = ["make lint"]
"""


class SetupError(ValueError):
    """Raised when a project cannot be set up, with a message that says what to do."""


def template_names(templates: Path | None = None) -> list[str]:
    """Lists the kinds of project the system has a template for.

    Args:
        templates: Directory of the templates. None means the system's own.

    Returns:
        The names, sorted. The settings every project gets are not a kind of
        project and are left out.
    """
    folder = templates or TEMPLATES_DIR
    return sorted(p.stem for p in folder.glob("*.toml") if p.stem != COMMON)


def recorded_template(root: Path) -> str:
    """Reads the template a project was last set up with.

    Args:
        root: The project's main checkout.

    Returns:
        The ``template`` entry of ``.lw/template.toml``, or an empty string
        when the file or the entry is missing.

    Raises:
        SetupError: The file exists but is not valid TOML.
    """
    path = root / ".lw" / "template.toml"
    if not path.is_file():
        return ""
    try:
        data = tomllib.loads(path.read_text(encoding="utf-8"))
    except (tomllib.TOMLDecodeError, UnicodeDecodeError) as exc:
        raise SetupError(f"{path}: {exc}") from exc
    return str(data.get("template", ""))


def render(name: str, templates: Path | None = None) -> dict[str, bytes]:
    """Builds the content of the three template copies a project of one kind holds.

    Args:
        name: The kind of project, one of `template_names`.
        templates: Directory of the templates. None means the system's own.

    Returns:
        The file content by file name inside the project's ``.lw`` directory.
        A settings copy is the system's file with one comment line in front,
        and the rules copy is the common rules text and the kind's rules text
        under one such line.

    Raises:
        SetupError: The name is not one of the system's templates, or a file
            of the template is missing.
    """
    folder = templates or TEMPLATES_DIR
    if name not in template_names(folder):
        raise SetupError(f"unknown template {name!r}; the system has: {', '.join(template_names(folder)) or 'none'}")
    try:
        common = (folder / f"{COMMON}.toml").read_bytes()
        own = (folder / f"{name}.toml").read_bytes()
        common_rules = (folder / f"{COMMON}.rules.md").read_text(encoding="utf-8")
        own_rules = (folder / f"{name}.rules.md").read_text(encoding="utf-8")
    except OSError as exc:
        raise SetupError(f"template {name!r} is incomplete: {exc}") from exc
    rules = f"{_MD_HEADER}\n{common_rules.rstrip()}\n\n{own_rules.strip()}\n"
    return {
        "template.common.toml": _TOML_HEADER.encode() + common,
        "template.toml": _TOML_HEADER.encode() + own,
        "rules.template.md": rules.encode(),
    }


def _status(path: Path, content: bytes, check: bool) -> str:
    """Names what writing a file would do to it."""
    if not path.exists():
        return "would create" if check else "created"
    if path.read_bytes() != content:
        return "would update" if check else "updated"
    return "unchanged"


def _gitignore_text(path: Path) -> bytes:
    """Returns what `.lw/.gitignore` must hold: the existing lines, then any required line it lacks."""
    have = path.read_text(encoding="utf-8").splitlines() if path.exists() else []
    lines = have + [line for line in _IGNORED if line not in have]
    return ("\n".join(lines) + "\n").encode()


def _require_commit(root: Path) -> None:
    """Fails unless the directory is a git repository with at least one commit."""
    try:
        done = subprocess.run(["git", "rev-parse", "--verify", "-q", "HEAD"], cwd=root, capture_output=True, text=True, check=False)
    except OSError as exc:
        raise SetupError(f"{root}: {exc}") from exc
    if done.returncode != 0:
        raise SetupError(f"{root} is not a git repository with at least one commit; make one first")


def sync(root: Path, template: str | None = None, check: bool = False, templates: Path | None = None) -> tuple[list[str], bool]:
    """Sets a project up for the supervisor, or brings it up to date with the system's templates.

    It copies the system's template files into ``.lw``, creates
    ``.lw/project.toml`` when it is missing, keeps the working-data
    directories out of version control, and records the regression baseline of
    the current commit. Running it again changes nothing until a template
    changes.

    Args:
        root: The project's main checkout, a git repository with at least one
            commit.
        template: The kind of project to use. None keeps the one the project
            was last set up with. A different name than the recorded one
            switches the project and is reported as a change.
        check: When true, nothing is written and no baseline is recorded; the
            lines say what would change.
        templates: Directory of the templates. None means the system's own.

    Returns:
        One line per file, saying ``created``, ``updated`` or ``unchanged``,
        a line for a switch of template when there is one, and then, unless
        ``check`` is true, one line per regression command with its baseline.
        Under ``check`` the first two words become ``would create`` and
        ``would update``. The second value is true when anything changed, or
        would change under ``check``.

    Raises:
        SetupError: The directory is not a git repository with a commit, no
            template is given or recorded, the name is unknown, or a template
            file is missing. The message names the templates the system has
            when the name is the problem. It is also raised when the files
            are written and the baseline cannot be recorded; the message then
            holds the lines about the files and the reason.
        ValueError: A settings file of the project is not valid TOML, when the
            baseline is recorded.
    """
    root = root.resolve()
    _require_commit(root)
    recorded = recorded_template(root)
    name = template or recorded
    if not name:
        raise SetupError(f"no template given or recorded; use --template with one of: {', '.join(template_names(templates)) or 'none'}")
    copies = render(name, templates)
    lw = root / ".lw"
    lines: list[str] = []
    changed = False
    if recorded and recorded != name:
        lines.append(f"{'would switch' if check else 'switched'} template: {recorded} -> {name}")
        changed = True
    wanted = {**copies, ".gitignore": _gitignore_text(lw / ".gitignore")}
    for file, data in wanted.items():
        status = _status(lw / file, data, check)
        lines.append(f"{status:<12} .lw/{file}")
        changed = changed or status != "unchanged"
        if not check and status != "unchanged":
            lw.mkdir(parents=True, exist_ok=True)
            (lw / file).write_bytes(data)
    # The project's own settings are only ever created, never rewritten.
    own = lw / "project.toml"
    if own.exists():
        lines.append(f"{'unchanged':<12} .lw/project.toml")
    else:
        lines.append(f"{'would create' if check else 'created':<12} .lw/project.toml")
        changed = True
        if not check:
            own.write_text(_PROJECT_TOML, encoding="utf-8")
    if check:
        return lines, changed
    (lw / "tasks").mkdir(parents=True, exist_ok=True)
    project = supervisor.load_project(root)
    base = supervisor._git(root, "rev-parse", "HEAD").strip()
    try:
        record = supervisor.baseline(project, base)
    except (supervisor.BaselineError, supervisor.SandboxError) as exc:
        # The files are written by now; the caller is told both.
        raise SetupError("\n".join([*lines, f"the baseline was not recorded: {exc}"])) from exc
    for command, result in record.items():
        lines.append(f"baseline {base[:12]}: `{command}` exit {result['exit']}, {len(result['failing'])} failing lines")
    if not record:
        lines.append(f"baseline {base[:12]}: no regression commands")
    return lines, changed
