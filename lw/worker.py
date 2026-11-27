"""Starts one headless coding worker and reports how its run ended.

A worker is a separate Claude Code process that edits code for one task. This
module is fed a task prompt and a working directory by a benchmark script or by
the supervisor. It hands back a `WorkerRun` record that the caller checks and
stores. It never judges whether the task succeeded: that is the caller's job,
done with the task's own acceptance commands.

Two routes exist. The local route points the worker at the model server on this
machine. The Claude route leaves the worker on the user's normal sign-in. The
endpoint variables for the local route are placed only in the child process's
environment, so the calling session keeps talking to Anthropic (SEP-1).
"""

from __future__ import annotations

import hashlib
import json
import os
import signal
import subprocess
import time
import urllib.error
import urllib.request
from dataclasses import asdict, dataclass, field
from pathlib import Path

from lw import sandbox

# Address of the local model server's Anthropic-compatible API.
LOCAL_BASE_URL = "http://localhost:8080"

# Model id the local server reports for the 8-bit Qwen3.8-Flash-Next build.
LOCAL_MODEL_ID = "qwen3.8-flash-next-unsloth-q8_0"

# Environment variables that select the endpoint or the credentials. They are
# removed from the inherited environment before a route sets its own.
_ENDPOINT_VARS = (
    "ANTHROPIC_BASE_URL",
    "ANTHROPIC_API_KEY",
    "ANTHROPIC_AUTH_TOKEN",
    "ANTHROPIC_MODEL",
    "ANTHROPIC_DEFAULT_HAIKU_MODEL",
    "ANTHROPIC_DEFAULT_SONNET_MODEL",
    "ANTHROPIC_DEFAULT_OPUS_MODEL",
    "ANTHROPIC_SMALL_FAST_MODEL",
)


class ModelNotLoadedError(RuntimeError):
    """The local server is unreachable or does not report the expected model as loaded."""


@dataclass
class WorkerRun:
    """What one worker process did, as observed from outside it.

    Attributes:
        route: Name of the route that ran, for example ``local`` or ``sonnet``.
        model: Model id the worker was asked to use.
        exit_code: Process exit status. None means the process was killed.
        stopped_by: Why the launcher ended the run early: ``timeout``,
            ``no_progress``, ``repeat_call``, ``thinking_cap`` or ``idle``, or
            ``interrupted`` when the supervisor itself was stopped. Empty when the worker
            ended by itself.
        wall_s: Wall-clock duration of the process in seconds.
        num_turns: Turns the worker reported. For a worker that was stopped
            and wrote no result line, the turns counted in its event stream.
        is_error: The worker's own error flag. True when no result line was written.
        permission_denials: Count of tool calls the permission rules refused.
        input_tokens: Input tokens the worker reported for the whole run,
            including cached ones. For a worker that wrote no result line, the
            sum of what its event stream reports for each finished reply.
        output_tokens: Output tokens the worker reported for the whole run.
            For a worker that wrote no result line, the sum over its finished
            replies; the reply it was stopped in is not counted.
        result_text: The worker's closing message. It is a claim, not evidence.
        transcript: Path of the file holding the worker's event stream.
    """

    route: str
    model: str
    exit_code: int | None = None
    stopped_by: str = ""
    wall_s: float = 0.0
    num_turns: int = 0
    is_error: bool = True
    permission_denials: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    result_text: str = ""
    transcript: str = ""

    def to_dict(self) -> dict:
        """Returns the record as plain JSON-ready data."""
        return asdict(self)


@dataclass
class Bounds:
    """Limits that end a worker run early (CHK-4).

    Attributes:
        max_turns: Turn limit passed to the worker itself.
        timeout_s: Wall-clock limit in seconds, enforced by the launcher.
        stall_turns: Number of consecutive assistant turns without progress
            that stops the worker. A turn makes progress when the working copy
            changed during it or when it made a tool call the worker had not
            made before in this run. Zero disables the check.
        repeat_calls: Number of identical consecutive tool calls that counts as
            a loop. Zero disables the check.
        idle_s: Seconds without any line of output from the worker that
            counts as a hung worker. Zero disables the check.
        thinking_cap_tokens: The serving model's limit on the thinking of one
            reply, in tokens. A reply whose thinking reaches it counts as
            capped. Zero disables the check.
        capped_replies: Number of capped replies in a row that stops the
            worker. Measured on the first project: a model that thought to
            the cap twice running was repeating itself and went on doing so.
    """

    max_turns: int = 40
    timeout_s: float = 1800.0
    stall_turns: int = 8
    repeat_calls: int = 3
    idle_s: float = 0.0
    thinking_cap_tokens: int = 0
    capped_replies: int = 2


@dataclass
class Route:
    """One way of running a worker: which endpoint and which model.

    Attributes:
        name: Short label stored in records.
        model: Model id passed to the worker.
        local: True when the worker must talk to the local model server.
        base_url: Server address for a local route. Unused otherwise.
        extra_env: Further variables set in the worker's environment only.
        expect: Server settings an attempt on a local route requires, by
            name. Empty requires nothing. See `settings_mismatch`.
        command: A stand-in program to run instead of Claude Code, used by
            tests that need a worker with scripted behaviour. The path of a
            file holding the prompt is appended as its last argument. None
            runs the real worker.
    """

    name: str
    model: str
    local: bool = True
    base_url: str = LOCAL_BASE_URL
    extra_env: dict = field(default_factory=dict)
    expect: dict = field(default_factory=dict)
    command: list[str] | None = None


def local_route(model: str = LOCAL_MODEL_ID, base_url: str = LOCAL_BASE_URL, name: str = "local") -> Route:
    """Builds the route for a model served on this machine.

    Args:
        model: Model id the server must report as loaded.
        base_url: Address of the server's API root, without a path.
        name: Label stored in records.

    Returns:
        A route whose workers talk only to that server.
    """
    return Route(name=name, model=model, local=True, base_url=base_url)


def check_model_loaded(base_url: str, model: str, timeout_s: float = 5.0) -> None:
    """Confirms that the local server has the expected model loaded.

    The server answers a request that names the wrong model, so a worker must
    not start until this check passes (SEP-3).

    Args:
        base_url: Address of the server's API root, without a path.
        model: Model id that must be present and loaded.
        timeout_s: Seconds to wait for the server's answer.

    Raises:
        ModelNotLoadedError: The server did not answer, the model id is absent,
            or it reports a status other than ``loaded``. An entry without any
            status counts as loaded.
    """
    url = base_url.rstrip("/") + "/v1/models"
    try:
        with urllib.request.urlopen(url, timeout=timeout_s) as resp:
            listing = json.load(resp)
    except (urllib.error.URLError, OSError, ValueError) as exc:
        raise ModelNotLoadedError(f"no answer from {url}: {exc}") from exc
    for entry in listing.get("data", []):
        if entry.get("id") != model:
            continue
        status = entry.get("status")
        value = status.get("value") if isinstance(status, dict) else status
        # A server that lists only the model it has in memory reports no status.
        if value == "loaded" or status is None:
            return
        raise ModelNotLoadedError(f"model {model} is listed but its status is {value!r}")
    ids = [entry.get("id") for entry in listing.get("data", [])]
    raise ModelNotLoadedError(f"model {model} is not listed at {url}; listed: {ids}")


def server_settings(base_url: str, timeout_s: float = 5.0) -> dict | None:
    """Reads the default request settings a local model server applies.

    A worker's requests name no sampling values, so the server's defaults
    decide them. The supervisor stores the answer with each attempt.

    Args:
        base_url: Address of the server's API root, without a path.
        timeout_s: Seconds to wait for the server's answer.

    Returns:
        The server's shared defaults by name, for example ``temperature``.
        An empty map means the server shares none and applies its built-in
        ones. None means the server did not answer the question in the
        expected form, which is normal for a server without this endpoint.
    """
    url = base_url.rstrip("/") + "/settings"
    try:
        with urllib.request.urlopen(url, timeout=timeout_s) as resp:
            answer = json.load(resp)
    except (urllib.error.URLError, OSError, ValueError):
        return None
    defaults = answer.get("defaults") if isinstance(answer, dict) else None
    return dict(defaults) if isinstance(defaults, dict) else None


def settings_mismatch(expected: dict, actual: dict | None) -> list[str]:
    """Compares the server settings a project expects with what the server reports.

    Args:
        expected: Setting names and the values the project requires.
        actual: The server's answer from `server_settings`. None counts as
            every expected setting being absent.

    Returns:
        One sentence per expected setting that is absent or different, in
        the order of ``expected``. Empty when all of them match.
    """
    out = []
    for key, want in expected.items():
        have = (actual or {}).get(key)
        if have != want:
            out.append(f"{key} is {have!r}, expected {want!r}")
    return out


def worker_env(route: Route) -> dict:
    """Builds the environment for a worker process on the given route.

    Args:
        route: The route the worker will run on.

    Returns:
        A copy of the caller's environment with the endpoint variables replaced
        by the route's own. The caller's environment is not changed.
    """
    env = {k: v for k, v in os.environ.items() if k not in _ENDPOINT_VARS}
    if route.local:
        env.update(
            ANTHROPIC_BASE_URL=route.base_url,
            ANTHROPIC_API_KEY="local",
            ANTHROPIC_AUTH_TOKEN="local",
            ANTHROPIC_DEFAULT_HAIKU_MODEL=route.model,
            CLAUDE_CODE_MAX_CONTEXT_TOKENS="120000",
            CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC="1",
            CLAUDE_CODE_DISABLE_EXPERIMENTAL_BETAS="1",
            CLAUDE_CODE_ATTRIBUTION_HEADER="0",
        )
    env.update(route.extra_env)
    return env


def _tree_fingerprint(cwd: Path) -> str:
    """Summarises the working copy's uncommitted state as one string.

    Two calls return the same string exactly when no tracked or untracked file
    changed between them. A directory that is not a git repository always
    yields an empty string.
    """
    # The full diff, not its line counts: an edit that replaces a line with
    # another line leaves the counts alone and would look like no progress.
    diff = subprocess.run(
        ["git", "diff", "HEAD"], cwd=cwd, capture_output=True, text=True, errors="replace", check=False
    ).stdout
    status = subprocess.run(
        ["git", "status", "--porcelain", "-uall"], cwd=cwd, capture_output=True, text=True, check=False
    ).stdout
    # git reports an untracked file by name only, so its size and time of
    # last change stand in for its content.
    untracked = []
    for line in status.splitlines():
        if line.startswith("?? "):
            try:
                st = (cwd / line[3:].strip().strip('"')).stat()
                untracked.append(f"{line[3:]}:{st.st_size}:{st.st_mtime_ns}")
            except OSError:
                continue
    return hashlib.sha256((diff + status + "\n".join(untracked)).encode()).hexdigest()


def run_worker(
    prompt: str,
    cwd: Path,
    route: Route,
    transcript: Path,
    allowed_tools: list[str],
    bounds: Bounds | None = None,
    disallowed_tools: list[str] | None = None,
    settings_file: Path | None = None,
    writable: list[Path] | None = None,
    hidden: list[Path] | None = None,
) -> WorkerRun:
    """Runs one worker to completion or to a bound and reports what happened.

    Args:
        prompt: The full task text given to the worker.
        cwd: The task's working copy. The worker starts there.
        route: Endpoint and model to use. A local route is checked for a loaded
            model before the process starts.
        transcript: File that receives the worker's event stream, one JSON
            object per line. It is overwritten.
        allowed_tools: Tool rules the worker may use without asking.
        bounds: Limits on the run. None selects the defaults of `Bounds`.
        disallowed_tools: Tool rules the worker is refused outright.
        settings_file: Extra Claude Code settings file for this worker, for
            example one that registers hooks. None means no extra settings.
        writable: When given, the worker runs confined: it can write only to
            these paths, the temporary directory and Claude Code's own state.
            None runs it unconfined.
        hidden: Paths the confined worker must not be able to read. Ignored
            when ``writable`` is None.

    Returns:
        The run's record. A run that was stopped early has a non-empty
        ``stopped_by`` field.

    Raises:
        ModelNotLoadedError: The route is local and its model is not loaded.
            No process is started in that case.
        KeyboardInterrupt: The caller was interrupted while the worker ran.
            The worker is stopped first, and the transcript keeps what it
            had printed.
    """
    bounds = bounds or Bounds()
    if route.local and route.command is None:
        check_model_loaded(route.base_url, route.model)

    run = WorkerRun(route=route.name, model=route.model, transcript=str(transcript))
    transcript.parent.mkdir(parents=True, exist_ok=True)
    if route.command is not None:
        prompt_file = transcript.with_suffix(".prompt.txt")
        prompt_file.write_text(prompt, encoding="utf-8")
        cmd = [*route.command, str(prompt_file)]
    else:
        cmd = ["claude", "-p", prompt, "--model", route.model, "--permission-mode", "acceptEdits"]
        if route.local:
            # Bare mode skips the user's own settings, memory and plugins. It also
            # skips subscription sign-in, so it is used on the local route only.
            cmd.insert(1, "--bare")
        else:
            # A Claude worker must not inherit the user's plugins and MCP servers.
            cmd += ["--strict-mcp-config", "--setting-sources", ""]
        cmd += ["--allowedTools", *allowed_tools]
        if disallowed_tools:
            cmd += ["--disallowedTools", *disallowed_tools]
        if settings_file is not None:
            cmd += ["--settings", str(settings_file)]
        cmd += ["--max-turns", str(bounds.max_turns), "--output-format", "stream-json", "--verbose"]
        # Without this the worker prints a message only when it is complete,
        # so the transcript cannot be followed while the model writes. The
        # partial lines also count as output for the idle limit, which then
        # measures real silence and not the length of one answer.
        cmd += ["--include-partial-messages"]
    if writable is not None:
        cmd = sandbox.wrap(cmd, writable, cwd, hidden)
    start = time.monotonic()
    with open(transcript, "w", encoding="utf-8") as out:
        proc = subprocess.Popen(
            cmd,
            cwd=cwd,
            env=worker_env(route),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            start_new_session=True,
        )
        try:
            run.stopped_by = _watch(proc, out, cwd, bounds, start)
        except KeyboardInterrupt:
            # The worker has a session of its own, so an interrupt of the
            # supervisor does not reach it and it would run on unwatched.
            _end(proc, kill=True)
            raise
    run.wall_s = round(time.monotonic() - start, 1)
    run.exit_code = proc.returncode if not run.stopped_by else None
    _fill_from_transcript(run, transcript)
    return run


def _watch(proc: subprocess.Popen, out, cwd: Path, bounds: Bounds, start: float) -> str:
    """Copies the worker's event stream to a file and enforces the run's bounds.

    Args:
        proc: The running worker, with its output on a text pipe.
        out: Open file that receives every line the worker prints.
        cwd: The worker's working copy, watched for changes.
        bounds: The limits to enforce.
        start: Monotonic clock reading taken when the worker started, in seconds.

    Returns:
        The reason the worker was killed, or an empty string when it ended by itself.
    """
    import selectors

    sel = selectors.DefaultSelector()
    sel.register(proc.stdout, selectors.EVENT_READ)
    last_fp = _tree_fingerprint(cwd)
    stalled = 0
    # Every tool call made so far, and whether the turn now arriving has made
    # one that is not among them.
    seen_calls: set[str] = set()
    turn_novel = False
    last_call = None
    last_msg_id = None
    repeats = 0
    # Thinking tokens of the reply now arriving, and how many replies in a row
    # have reached the cap, this one included once it does.
    thinking = 0
    capped = 0
    reason = ""
    last_output = start
    while True:
        now = time.monotonic()
        if now - start > bounds.timeout_s:
            reason = "timeout"
            break
        if not sel.select(timeout=1.0):
            if proc.poll() is not None:
                break
            if bounds.idle_s and now - last_output > bounds.idle_s:
                reason = "idle"
                break
            continue
        line = proc.stdout.readline()
        if not line:
            break
        last_output = time.monotonic()
        try:
            event = json.loads(line)
        except ValueError:
            event = None
        if isinstance(event, dict):
            # The worker's lines carry no time of their own. The stamp lets a
            # reader of the transcript give times and speeds afterwards.
            event["lw_time"] = round(time.time(), 3)
            out.write(json.dumps(event) + "\n")
        else:
            out.write(line)
        out.flush()
        if not isinstance(event, dict):
            continue
        if event.get("type") == "stream_event" and bounds.thinking_cap_tokens:
            inner = event.get("event") or {}
            if inner.get("type") == "message_start":
                # A reply that stayed under the cap ends the run of capped ones.
                if thinking < bounds.thinking_cap_tokens:
                    capped = 0
                thinking = 0
            elif (inner.get("delta") or {}).get("type") == "thinking_delta":
                # The stream carries one such event per token of thinking.
                thinking += 1
                if thinking == bounds.thinking_cap_tokens:
                    capped += 1
                    if capped >= bounds.capped_replies:
                        reason = "thinking_cap"
                        break
            continue
        if event.get("type") != "assistant":
            continue
        # The stream carries one assistant event per content block, so a model
        # turn is recognised by a change of message id.
        message = event.get("message", {})
        new_turn = message.get("id") != last_msg_id
        first_turn = last_msg_id is None
        last_msg_id = message.get("id")
        if new_turn and not first_turn:
            # The turn that just ended is judged here, when the next one
            # begins, because only now have its tool calls run. Reading a file
            # for the first time counts as progress: measured on the first
            # Rust project, workers stopped by a rule that counted only file
            # changes were still reading a library's source.
            fp = _tree_fingerprint(cwd)
            stalled = 0 if fp != last_fp or turn_novel else stalled + 1
            last_fp = fp
            turn_novel = False
            if bounds.stall_turns and stalled >= bounds.stall_turns:
                reason = "no_progress"
                break
        for block in message.get("content", []):
            if block.get("type") != "tool_use":
                continue
            call = json.dumps([block.get("name"), block.get("input")], sort_keys=True)
            repeats = repeats + 1 if call == last_call else 1
            last_call = call
            if call not in seen_calls:
                seen_calls.add(call)
                turn_novel = True
        if bounds.repeat_calls and repeats >= bounds.repeat_calls:
            reason = "repeat_call"
            break
    _end(proc, kill=bool(reason))
    return reason


def _end(proc: subprocess.Popen, kill: bool) -> None:
    """Waits for a worker to end, after stopping it when asked.

    Args:
        proc: The worker, started in a session of its own.
        kill: True asks the worker and its child processes to stop first.
            False only waits, for a worker that is ending by itself.

    Side effects:
        A worker that has not ended after the wait is killed outright.
    """
    if kill:
        # The worker runs in its own session, so this also ends its child processes.
        try:
            os.killpg(proc.pid, signal.SIGTERM)
        except ProcessLookupError:
            pass
    try:
        proc.wait(timeout=20)
    except subprocess.TimeoutExpired:
        os.killpg(proc.pid, signal.SIGKILL)
        proc.wait()


#: The fields of a usage record that together are the input tokens of a reply
#: or of a run, cached ones included.
_INPUT_KEYS = ("input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens")


def _fill_from_transcript(run: WorkerRun, transcript: Path) -> None:
    """Copies the worker's own closing figures from its event stream into the record.

    A worker that was killed writes no result line. Its record then keeps the
    failure defaults, except that its turns and its tokens are counted from the
    stream. Each finished reply ends with a stream event that gives its token
    counts; measured on a worker that ended by itself, their sum equals the
    totals of the result line.
    """
    result = None
    turns = 0
    last_msg_id = None
    stream_in = stream_out = 0
    with open(transcript, encoding="utf-8") as fh:
        for line in fh:
            try:
                event = json.loads(line)
            except ValueError:
                continue
            if not isinstance(event, dict):
                continue
            if event.get("type") == "result":
                result = event
            elif event.get("type") == "stream_event":
                inner = event.get("event") or {}
                if inner.get("type") == "message_delta":
                    usage = inner.get("usage") or {}
                    stream_in += sum(int(usage.get(k) or 0) for k in _INPUT_KEYS)
                    stream_out += int(usage.get("output_tokens") or 0)
            elif event.get("type") == "assistant":
                # One model turn arrives as several events with the same message id.
                msg_id = (event.get("message") or {}).get("id")
                if msg_id != last_msg_id:
                    turns += 1
                    last_msg_id = msg_id
    if result is None:
        run.num_turns = turns
        run.input_tokens = stream_in
        run.output_tokens = stream_out
        return
    usage = result.get("usage") or {}
    run.num_turns = int(result.get("num_turns") or 0)
    run.is_error = bool(result.get("is_error"))
    run.permission_denials = len(result.get("permission_denials") or [])
    run.input_tokens = sum(int(usage.get(k) or 0) for k in _INPUT_KEYS)
    run.output_tokens = int(usage.get("output_tokens") or 0)
    run.result_text = str(result.get("result") or "")[:2000]
