#!/usr/bin/env python3
"""Logs the power draw of the graphics cards and the load of the processors.

The cost figures for local models in `SPEC-local-worker.md` section 2 are
computed from this log. It runs beside a measurement for as long as the
measurement lasts and is stopped with SIGTERM.

The cards' power is read from `nvidia-smi` and is a measurement. The
processors' power cannot be read without root on this machine, so only their
load is logged and their power is estimated from it later, by `power_cost.py`.

Usage:
    python3 bin/powerlog.py OUT.csv [INTERVAL_SECONDS]
"""

from __future__ import annotations

import subprocess
import sys
import time
from pathlib import Path

#: Seconds between two samples when the command line gives none.
DEFAULT_INTERVAL_S = 2.0


def cpu_times() -> tuple[int, int]:
    """Reads the processors' cumulative time counters.

    Returns:
        Busy time and total time over all processors since boot, in clock
        ticks. The share of busy time between two readings is the load.
    """
    fields = [int(x) for x in Path("/proc/stat").read_text(encoding="ascii").splitlines()[0].split()[1:]]
    idle = fields[3] + fields[4]
    return sum(fields) - idle, sum(fields)


def gpu_watts() -> list[float]:
    """Reads the present power draw of every graphics card.

    Returns:
        Watts per card in the order of the cards' index. Empty when
        `nvidia-smi` fails, so one failed reading does not end the log.
    """
    try:
        out = subprocess.run(
            ["nvidia-smi", "--query-gpu=power.draw", "--format=csv,noheader,nounits"],
            capture_output=True,
            text=True,
            timeout=10,
            check=True,
        ).stdout
        return [float(line) for line in out.split()]
    except (OSError, subprocess.SubprocessError, ValueError):
        return []


def main(argv: list[str]) -> int:
    """Appends one line per sample to the output file until the process is stopped.

    Each line holds the time in seconds since the epoch, the processors' load
    since the previous sample as a fraction from 0 to 1, and the watts of each
    card.

    Args:
        argv: Command-line arguments after the program name: the output path
            and, optionally, the seconds between samples.

    Returns:
        Process exit code: 2 when the arguments are wrong. It does not return
        otherwise.
    """
    if not argv or len(argv) > 2:
        print(__doc__, file=sys.stderr)
        return 2
    out = Path(argv[0])
    interval = float(argv[1]) if len(argv) == 2 else DEFAULT_INTERVAL_S
    out.parent.mkdir(parents=True, exist_ok=True)
    busy0, total0 = cpu_times()
    with out.open("a", encoding="ascii") as fh:
        if out.stat().st_size == 0:
            fh.write("epoch_s,cpu_load,gpu_watts...\n")
        while True:
            time.sleep(interval)
            busy1, total1 = cpu_times()
            load = (busy1 - busy0) / max(1, total1 - total0)
            busy0, total0 = busy1, total1
            watts = gpu_watts()
            fh.write(",".join([f"{time.time():.1f}", f"{load:.4f}", *(f"{w:.1f}" for w in watts)]) + "\n")
            fh.flush()


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
