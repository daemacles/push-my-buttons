"""Checks `lw sync`, the layered loading of settings, and the renamed `lw tickets`.

Every test works on a throwaway git repository. The templates come either from
a small templates directory built in the test, so that a change to "the
system's" templates can be simulated, or from the real `lw/templates/`, whose
files must at least parse and render. The invariants under test: a second sync
changes nothing, a changed template is reported and then applied, the project's
own `project.toml` is never touched, the three layers load in order with tables
merged at every depth, and a project that has only `project.toml` loads as it
did before templates existed. No worker, model server or Kata is involved, and
no sandbox is needed because the templates built here name no regression command.
"""

from __future__ import annotations

import subprocess
import tomllib
from pathlib import Path

import pytest

from lw import setup, supervisor

_COMMON = 'attempts_per_route = 2\nroutes = ["local", "jim"]\n\n[bounds]\nmax_turns = 40\n\n[bounds.routes.glm]\ntimeout_s = 10\nattempts = 3\n'
_ALPHA = 'template = "alpha"\nregression = []\n'
_BETA = 'template = "beta"\nregression = []\n\n[bounds]\nmax_turns = 80\n'
_RULES = {"common": "- common rule\n", "alpha": "- alpha rule\n", "beta": "- beta rule\n"}


def _git(cwd: Path, *args: str) -> None:
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@localhost", *args], cwd=cwd, capture_output=True, text=True, check=True)


def _write_templates(folder: Path) -> Path:
    """Writes a templates directory with two kinds of project, `alpha` and `beta`."""
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "common.toml").write_text(_COMMON)
    (folder / "alpha.toml").write_text(_ALPHA)
    (folder / "beta.toml").write_text(_BETA)
    for name, text in _RULES.items():
        (folder / f"{name}.rules.md").write_text(text)
    return folder


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    """A git repository with one commit and no `.lw` directory."""
    root = tmp_path / "proj"
    root.mkdir()
    (root / "README.md").write_text("sample\n")
    _git(root, "init", "-q", "-b", "main")
    _git(root, "add", "-A")
    _git(root, "commit", "-q", "-m", "first")
    return root


@pytest.fixture
def templates(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """The system's templates directory, replaced for the test by a small one of its own."""
    folder = _write_templates(tmp_path / "templates")
    monkeypatch.setattr(setup, "TEMPLATES_DIR", folder)
    return folder


def _lw(args: list[str], root: Path) -> int:
    return supervisor.main(["--project", str(root), *args])


def test_a_first_sync_without_a_template_names_the_templates(repo, templates, capsys):
    assert _lw(["sync"], repo) == 1
    err = capsys.readouterr().err
    assert "no template given or recorded" in err and "alpha, beta" in err
    assert not (repo / ".lw").exists()


def test_an_unknown_template_names_the_templates(repo, templates, capsys):
    assert _lw(["sync", "--template", "cobol"], repo) == 1
    err = capsys.readouterr().err
    assert "unknown template 'cobol'" in err and "alpha, beta" in err
    assert not (repo / ".lw").exists()


def test_a_directory_without_a_commit_is_refused(tmp_path, templates, capsys):
    empty = tmp_path / "empty"
    empty.mkdir()
    subprocess.run(["git", "init", "-q", "-b", "main"], cwd=empty, check=True)
    assert _lw(["sync", "--template", "alpha"], empty) == 1
    assert "at least one commit" in capsys.readouterr().err
    assert _lw(["sync", "--template", "alpha"], empty.parent / "missing") == 1


def test_the_first_sync_writes_every_file(repo, templates, capsys):
    assert _lw(["sync", "--template", "alpha"], repo) == 0
    out = capsys.readouterr().out.splitlines()
    status = {line.split()[-1]: line.split()[0] for line in out if ".lw/" in line}
    assert status == {f".lw/{n}": "created" for n in ("template.common.toml", "template.toml", "rules.template.md", ".gitignore", "project.toml")}
    assert out[-1].startswith("baseline ") and "no regression commands" in out[-1]
    lw = repo / ".lw"
    # Each copy is the system's file with one line in front that names the command.
    for copy, source in (("template.common.toml", "common.toml"), ("template.toml", "alpha.toml")):
        first, _, rest = (lw / copy).read_bytes().partition(b"\n")
        assert first.startswith(b"# ") and b"lw sync" in first
        assert rest == (templates / source).read_bytes()
    rules = (lw / "rules.template.md").read_text()
    assert "lw sync" in rules.splitlines()[0]
    assert rules.index("- common rule") < rules.index("- alpha rule")
    assert tomllib.loads((lw / "project.toml").read_text()) == {}
    assert (lw / "tasks").is_dir() and "worktrees/" in (lw / ".gitignore").read_text()
    assert any((lw / "records").glob("baseline-*.json"))


def test_a_second_sync_prints_only_unchanged(repo, templates, capsys):
    assert setup.sync(repo, "alpha")[1] is True
    capsys.readouterr()
    lines, changed = setup.sync(repo)
    assert changed is False
    files = [line for line in lines if not line.startswith("baseline")]
    assert len(files) == 5 and all(line.startswith("unchanged ") for line in files)


def test_a_changed_template_is_reported_and_applied_and_project_toml_stays(repo, templates):
    setup.sync(repo, "alpha")
    own = repo / ".lw" / "project.toml"
    own.write_text('regression = []\n[bounds]\nmax_turns = 7  # set by hand\n')
    before = own.read_bytes()
    (templates / "common.toml").write_text(_COMMON.replace("max_turns = 40", "max_turns = 60"))
    (templates / "alpha.rules.md").write_text("- alpha rule, sharper\n")

    would, changed = setup.sync(repo, check=True)
    assert changed is True
    assert [line.split()[:2] for line in would if "would" in line] == [["would", "update"]] * 2
    assert any(".lw/template.common.toml" in line and "would update" in line for line in would)
    # The check wrote nothing.
    assert "max_turns = 40" in (repo / ".lw" / "template.common.toml").read_text()

    done, changed = setup.sync(repo)
    assert changed is True
    assert sum(line.startswith("updated ") for line in done) == 2
    assert "max_turns = 60" in (repo / ".lw" / "template.common.toml").read_text()
    assert "alpha rule, sharper" in (repo / ".lw" / "rules.template.md").read_text()
    assert own.read_bytes() == before
    assert setup.sync(repo, check=True)[1] is False


def test_check_writes_nothing_and_exits_one_when_something_would_change(repo, templates, capsys):
    assert _lw(["sync", "--template", "alpha", "--check"], repo) == 1
    out = capsys.readouterr().out
    assert out.count("would create") == 5
    assert not (repo / ".lw").exists()
    assert _lw(["sync", "--template", "alpha"], repo) == 0
    capsys.readouterr()
    assert _lw(["sync", "--check"], repo) == 0
    out = capsys.readouterr().out
    assert "baseline" not in out and "would" not in out


def test_check_does_not_record_a_baseline(repo, templates):
    setup.sync(repo, "alpha")
    for found in (repo / ".lw" / "records").glob("baseline-*.json"):
        found.unlink()
    setup.sync(repo, check=True)
    assert not list((repo / ".lw" / "records").glob("baseline-*.json"))


def test_switching_template_is_reported_as_a_change(repo, templates):
    setup.sync(repo, "alpha")
    would, changed = setup.sync(repo, "beta", check=True)
    assert changed is True and would[0] == "would switch template: alpha -> beta"
    done, changed = setup.sync(repo, "beta")
    assert changed is True and done[0] == "switched template: alpha -> beta"
    assert setup.recorded_template(repo) == "beta"
    assert "- beta rule" in (repo / ".lw" / "rules.template.md").read_text()
    assert supervisor.load_project(repo).bound("max_turns") == 80


def test_the_templates_of_the_system_render_and_parse(tmp_path):
    names = setup.template_names()
    assert names == ["generic", "python", "rust"]
    common = tomllib.loads((setup.TEMPLATES_DIR / "common.toml").read_text())
    assert common["routes"] and "bounds" in common
    for name in names:
        copies = setup.render(name)
        own = tomllib.loads(copies["template.toml"].decode())
        assert own["template"] == name
        # `template = ...` is the first entry after the comment line that `render` puts in front.
        assert [line for line in copies["template.toml"].decode().splitlines() if not line.startswith("#") and line.strip()][0] == f'template = "{name}"'
        tomllib.loads(copies["template.common.toml"].decode())
        assert "lw sync" in copies["rules.template.md"].decode().splitlines()[0]


def _install(root: Path, name: str) -> None:
    """Writes the copies of a real template into a project without syncing, which would run its regression command."""
    (root / ".lw").mkdir(exist_ok=True)
    for file, data in setup.render(name).items():
        (root / ".lw" / file).write_bytes(data)


def test_a_real_template_lays_over_the_common_one(repo):
    _install(repo, "rust")
    project = supervisor.load_project(repo)
    assert project.template == "rust"
    assert project.regression == ["cargo test --locked"] and project.tool_dirs == ["~/.cargo"]
    assert project.fail_line == r"^test .* \.\.\. FAILED$"
    # A value only the common template gives still shows through, and a value the kind changes does not leak back.
    assert project.bound("idle_s") == 600 and project.bound("max_turns") == 80 and project.bound("max_changed_lines") == 800
    assert project.routes == ["local", "sonnet", "orchestrator", "jim"]
    assert "cargo fmt" in project.rules()


def test_the_python_template_runs_pytest_without_pythonpath(repo):
    _install(repo, "python")
    assert supervisor.load_project(repo).regression == ["env -u PYTHONPATH python3 -m pytest -q -p no:cacheprovider"]
    assert supervisor.load_project(repo).bound("max_turns") == 40


def _lay(root: Path, common: str = "", template: str = "", own: str = "") -> supervisor.Project:
    lw = root / ".lw"
    lw.mkdir(exist_ok=True)
    for name, text in (("template.common.toml", common), ("template.toml", template), ("project.toml", own)):
        if text:
            (lw / name).write_text(text)
    return supervisor.load_project(root)


def test_layers_merge_tables_to_any_depth_and_replace_everything_else(tmp_path):
    project = _lay(
        tmp_path,
        common='routes = ["a", "b", "c"]\ntemplate = "x"\n[bounds]\nmax_turns = 40\nidle_s = 600\n[bounds.routes.glm]\ntimeout_s = 10\nattempts = 3\n'
               '[local]\nbase_url = "http://one"\nmodel = "m"\nexpect = { temperature = 0.6, top_p = 0.9 }\n',
        template='template = "y"\n[bounds]\nmax_turns = 80\n[bounds.routes.glm]\nstall_turns = 4\n',
        own='routes = ["z"]\n[bounds.routes.glm]\ntimeout_s = 99\n[local]\nexpect = { temperature = 0.1 }\n',
    )
    # A project value over a template value inside a nested table.
    assert project.bounds["routes"]["glm"]["timeout_s"] == 99
    # A template value shows through, at the same depth and one level up.
    assert project.bounds["routes"]["glm"]["attempts"] == 3 and project.bounds["routes"]["glm"]["stall_turns"] == 4
    assert project.bounds["max_turns"] == 80 and project.bounds["idle_s"] == 600
    assert project.local == {"base_url": "http://one", "model": "m", "expect": {"temperature": 0.1, "top_p": 0.9}}
    # A list is replaced, not joined, and the last layer's template name wins.
    assert project.routes == ["z"]
    assert project.template == "y"


_FULL = """\
template = "old"
regression = ["make test"]
protected = ["docs/*"]
tool_dirs = ["~/.cache"]
hidden = ["secret"]
rules_file = ".lw/rules.md"
reference = ["make doc"]
routes = ["fast", "jim"]
attempts_per_route = 3
allowed_tools = ["Read"]
fail_line = "^BAD"
tracker = "files"
[bounds]
max_turns = 12
[bounds.routes.fast]
attempts = 1
[gates]
acceptance = ["make lint"]
[routing]
window = 4
[local]
base_url = "http://localhost:1"
model = "mm"
[models.fast]
base_url = "http://localhost:2"
model = "ff"
[fake_routes]
stub = ["true"]
[kata]
home = "/k"
project = "p"
"""


def test_a_project_with_only_project_toml_loads_as_before(tmp_path):
    project = _lay(tmp_path, own=_FULL)
    assert project.regression == ["make test"] and project.protected == ["docs/*"] and project.tool_dirs == ["~/.cache"]
    assert project.hidden == ["secret"] and project.rules_file == ".lw/rules.md" and project.reference == ["make doc"]
    assert project.routes == ["fast", "jim"] and project.attempts_per_route == 3 and project.allowed_tools == ["Read"]
    assert project.fail_line == "^BAD" and project.tracker == "files"
    assert project.bounds == {"max_turns": 12, "routes": {"fast": {"attempts": 1}}}
    assert project.gates == {"acceptance": ["make lint"]} and project.gate_commands == ["make lint"]
    assert project.routing == {"window": 4} and project.local == {"base_url": "http://localhost:1", "model": "mm"}
    assert project.models == {"fast": {"base_url": "http://localhost:2", "model": "ff"}} and project.fake_routes == {"stub": ["true"]}
    assert project.kata == {"home": "/k", "project": "p"} and project.attempts("fast") == 1
    (tmp_path / ".lw" / "rules.md").write_text("  own rules \n")
    assert project.rules() == "own rules"


def test_a_project_without_any_settings_gets_the_defaults(tmp_path):
    project = supervisor.load_project(tmp_path)
    assert project.template == "" and project.regression == [] and project.routes == ["local", "sonnet", "orchestrator", "jim"]
    assert project.rules() == ""


def test_rules_read_the_template_text_first_and_then_the_projects_own(tmp_path):
    lw = tmp_path / ".lw"
    lw.mkdir()
    (tmp_path / "own.md").write_text("OWN\n")
    (lw / "project.toml").write_text('rules_file = "own.md"\n')
    assert supervisor.load_project(tmp_path).rules() == "OWN"
    (lw / "rules.template.md").write_text("TEMPLATE\n")
    assert supervisor.load_project(tmp_path).rules() == "TEMPLATE\n\nOWN"
    (lw / "project.toml").write_text("")
    assert supervisor.load_project(tmp_path).rules() == "TEMPLATE"
    (lw / "project.toml").write_text('rules_file = "absent.md"\n')
    with pytest.raises(FileNotFoundError):
        supervisor.load_project(tmp_path).rules()


def test_the_task_digest_follows_the_template_rules(repo, templates):
    setup.sync(repo, "alpha")
    (repo / ".lw" / "tasks" / "t.toml").write_text('goal = "g"\nallowed = ["a"]\nacceptance = ["true"]\n')
    first = supervisor.load_task(supervisor.load_project(repo), "t").digest
    assert supervisor.load_task(supervisor.load_project(repo), "t").digest == first
    (templates / "alpha.rules.md").write_text("- another rule\n")
    setup.sync(repo)
    assert supervisor.load_task(supervisor.load_project(repo), "t").digest != first


def test_the_gitignore_keeps_lines_a_project_added(repo, templates):
    (repo / ".lw").mkdir()
    (repo / ".lw" / ".gitignore").write_text("worktrees/\nmine/\n")
    lines, _ = setup.sync(repo, "alpha")
    assert any(line.startswith("updated") and ".gitignore" in line for line in lines)
    held = (repo / ".lw" / ".gitignore").read_text().splitlines()
    assert held[:2] == ["worktrees/", "mine/"] and "locks/" in held


def test_the_command_tickets_replaces_the_old_sync_and_init_is_gone(repo, capsys):
    where = ["--project", str(repo)]
    assert supervisor.main([*where, "tickets"]) == 0
    assert capsys.readouterr().out == "nothing to change\n"
    with pytest.raises(SystemExit):
        supervisor.main([*where, "init"])
    capsys.readouterr()
    assert not hasattr(supervisor, "init_project") and not hasattr(supervisor, "_PROJECT_TEMPLATE")
