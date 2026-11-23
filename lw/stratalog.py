"""Reads per-request speed figures out of a model server's log.

The engine appends one summary line per request to its log file. A benchmark
script notes the log's size before a worker run and afterwards asks this module
for the requests logged since then. The figures are the server's own counts,
which is what the measurement requirements ask for (MOD-2).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

# Log file of the engine serving the 8-bit Qwen3.8-Flash-Next build.
DEFAULT_LOG = Path("/mnt/win_f/llms/Strata/terminal/strata-unsloth-q8_0.log")

_LINE = re.compile(
    r"prompt (\d+) tokens = (\d+) reused \+ (\d+) read in (\d+) ms .*?"
    r"(\d+) generated in (\d+) ms"
)


@dataclass
class Request:
    """One request as the engine logged it.

    Attributes:
        prompt_tokens: Size of the whole prompt in tokens.
        reused_tokens: Prompt tokens taken from the server's cache.
        read_tokens: Prompt tokens the model had to process.
        read_ms: Time spent processing them, in milliseconds.
        gen_tokens: Tokens generated in the reply.
        gen_ms: Time spent generating them, in milliseconds.
    """

    prompt_tokens: int
    reused_tokens: int
    read_tokens: int
    read_ms: int
    gen_tokens: int
    gen_ms: int

    @property
    def prefill_tps(self) -> float:
        """Prompt-processing speed in tokens per second. Zero when no time was logged."""
        return self.read_tokens * 1000.0 / self.read_ms if self.read_ms else 0.0

    @property
    def decode_tps(self) -> float:
        """Generation speed in tokens per second. Zero when no time was logged."""
        return self.gen_tokens * 1000.0 / self.gen_ms if self.gen_ms else 0.0


def mark(log: Path = DEFAULT_LOG) -> int:
    """Returns the log's current size in bytes, to pass to `requests_since` later.

    A missing log counts as empty.
    """
    return log.stat().st_size if log.exists() else 0


def requests_since(offset: int, log: Path = DEFAULT_LOG) -> list[Request]:
    """Lists the requests the engine logged after a given point.

    Args:
        offset: Byte position returned earlier by `mark`.
        log: The engine's log file.

    Returns:
        The requests in the order they were logged. Empty when none were logged
        or the log is missing.
    """
    if not log.exists():
        return []
    with open(log, "rb") as fh:
        fh.seek(offset)
        text = fh.read().decode("utf-8", errors="replace")
    return [Request(*map(int, m.groups())) for m in _LINE.finditer(text)]


def decode_tps(requests: list[Request], min_tokens: int = 50) -> float:
    """Computes the overall generation speed of a set of requests.

    Args:
        requests: Requests to combine.
        min_tokens: Replies shorter than this many tokens are left out, because
            their timing is dominated by start-up cost.

    Returns:
        Total generated tokens divided by total generation time, in tokens per
        second. Zero when no request qualifies.
    """
    kept = [r for r in requests if r.gen_tokens >= min_tokens and r.gen_ms]
    total_ms = sum(r.gen_ms for r in kept)
    return sum(r.gen_tokens for r in kept) * 1000.0 / total_ms if total_ms else 0.0


_LLAMA_PROMPT = re.compile(r"prompt eval time =\s*([\d.]+) ms /\s*(\d+) tokens")
_LLAMA_GEN = re.compile(r"\beval time =\s*([\d.]+) ms /\s*(\d+) tokens")


def llama_requests_since(offset: int, log: Path) -> list[Request]:
    """Lists the requests a llama.cpp server logged after a given point.

    The llama.cpp log gives only the tokens it processed, not the size of the
    whole prompt. Each returned request therefore carries the processed count
    as its prompt size and a reused count of zero.

    Args:
        offset: Byte position returned earlier by `mark`.
        log: The llama.cpp server's log file.

    Returns:
        The requests in the order they were logged. Empty when none were logged
        or the log is missing.
    """
    if not log.exists():
        return []
    with open(log, "rb") as fh:
        fh.seek(offset)
        text = fh.read().decode("utf-8", errors="replace")
    out = []
    pending = None
    for line in text.splitlines():
        m = _LLAMA_PROMPT.search(line)
        if m:
            pending = (int(m.group(2)), round(float(m.group(1))))
            continue
        m = _LLAMA_GEN.search(line)
        if m and pending is not None:
            out.append(Request(pending[0], 0, pending[0], pending[1], int(m.group(2)), round(float(m.group(1)))))
            pending = None
    return out
