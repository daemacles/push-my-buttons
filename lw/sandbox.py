"""Confines a command's file writes to a short list of directories.

The supervisor wraps every worker process and every gate command with this
module, because both run code that a model wrote. Inside the wrapper the whole
file system is readable but only the named directories can be written, which
is the worker path rule SAFE-2. The network stays reachable (SAFE-8). A
project may also name paths that must not be readable inside the wrapper
(SAFE-9); those appear empty there.

The wrapper is bubblewrap, a small unprivileged sandboxing tool that most
desktop Linux systems ship as ``bwrap``. It needs no root rights.
"""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

# Claude Code's own configuration and state locations under the home
# directory. A worker may write to those that exist.
_CLAUDE_STATE = (".claude", ".claude.json", ".config/claude", ".cache/claude", ".local/state/claude", ".local/share/claude")


def available() -> bool:
    """Reports whether the sandboxing tool is installed."""
    return shutil.which("bwrap") is not None


def starts() -> bool:
    """Reports whether a sandbox can be started here and now.

    The tool can be installed and still be refused, most often because the
    caller is itself inside a sandbox. Its own error and exit status would
    then be taken for those of the command it was meant to run.

    Returns:
        True when a command that does nothing ran inside a sandbox and
        succeeded. False when the tool is missing, was refused, or did not
        answer within a few seconds.
    """
    if not available():
        return False
    try:
        done = subprocess.run(wrap(["true"], [], Path("/")), capture_output=True, timeout=10, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return False
    return done.returncode == 0


def wrap(cmd: list[str], writable: list[Path], cwd: Path, hidden: list[Path] | None = None) -> list[str]:
    """Builds a command line that runs a command with restricted write access.

    Args:
        cmd: The command and its arguments.
        writable: Directories or files the command may write to, besides the
            temporary directory and Claude Code's own state. Entries that do
            not exist are skipped.
        cwd: Directory the command starts in.
        hidden: Files or directories the command must not be able to read.
            A hidden file reads as empty and a hidden directory as an empty
            directory. Entries that do not exist are skipped. None hides
            nothing.

    Returns:
        The wrapped command line. The command's process group dies with the
        caller.
    """
    out = ["bwrap", "--ro-bind", "/", "/", "--dev", "/dev", "--proc", "/proc", "--bind", "/tmp", "/tmp"]
    home = Path.home()
    for path in [*writable, *(home / rel for rel in _CLAUDE_STATE)]:
        if path.exists():
            out += ["--bind", str(path), str(path)]
    # Hiding comes after the binds above, so it also wins inside a writable directory.
    for path in hidden or []:
        if path.is_dir():
            out += ["--tmpfs", str(path)]
        elif path.exists():
            out += ["--ro-bind", "/dev/null", str(path)]
    out += ["--die-with-parent", "--chdir", str(cwd), "--"]
    return out + cmd
