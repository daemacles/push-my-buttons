#!/usr/bin/env python3
"""Logs the power draw of the graphics cards, the processors and the memory.

The cost figures for local models in `SPEC-local-worker.md` section 2 are
computed from this log. It runs beside a measurement for as long as the
measurement lasts and is stopped with SIGTERM.

The cards' power is read from `nvidia-smi`. The power of the processors and
of the memory is computed from the kernel's energy counters under
`/sys/class/powercap`, which Jim made readable on 2026-11-25. Both are
measurements. The processors' load is logged as well, so that logs made before
that date, which have no processor power, can still be costed by estimate.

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

#: Directory of the kernel's energy counters: one per processor package and
#: one per package's memory.
RAPL_ROOT = Path("/sys/class/powercap")


def cpu_times() -> tuple[int, int]:
    """Reads the processors' cumulative time counters.

    Returns:
        Busy time and total time over all processors since boot, in clock
        ticks. The share of busy time between two readings is the load.
    """
    fields = [int(x) for x in Path("/proc/stat").read_text(encoding="ascii").splitlines()[0].split()[1:]]
    idle = fields[3] + fields[4]
    return sum(fields) - idle, sum(fields)


def cpu_energy() -> list[tuple[int, int]]:
    """Reads the energy counters of the processors and of the memory.

    Returns:
        One pair per counter: energy in microjoules since the counter last
        wrapped, and the value at which it wraps. Empty when the counters
        cannot be read.
    """
    pairs = []
    for zone in sorted(RAPL_ROOT.glob("intel-rapl:*")):
        try:
            pairs.append((int((zone / "energy_uj").read_text()), int((zone / "max_energy_range_uj").read_text())))
        except (OSError, ValueError):
            return []
    return pairs


def cpu_watts(before: list[tuple[int, int]], after: list[tuple[int, int]], seconds: float) -> float | None:
    """Computes the mean power of the processors and the memory between two readings.

    Args:
        before: Earlier result of `cpu_energy`.
        after: Later result of `cpu_energy`.
        seconds: Time between the two readings, greater than zero.

    Returns:
        Watts over all counters, or None when either reading is empty or the
        two differ in length.
    """
    if not before or len(before) != len(after):
        return None
    joules = 0.0
    for (e0, _), (e1, wrap) in zip(before, after):
        # A counter that went backwards has wrapped once.
        joules += ((e1 - e0) if e1 >= e0 else (e1 + wrap - e0)) / 1e6
    return joules / seconds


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
    since the previous sample as a fraction from 0 to 1, the watts of the
    processors and memory together since the previous sample, and the watts of
    each card. The processor field is empty when the counters cannot be read.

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
    energy0, t0 = cpu_energy(), time.time()
    with out.open("a", encoding="ascii") as fh:
        if out.stat().st_size == 0:
            fh.write("epoch_s,cpu_load,cpu_watts,gpu_watts...\n")
        while True:
            time.sleep(interval)
            busy1, total1 = cpu_times()
            load = (busy1 - busy0) / max(1, total1 - total0)
            busy0, total0 = busy1, total1
            energy1, t1 = cpu_energy(), time.time()
            cpu = cpu_watts(energy0, energy1, max(1e-3, t1 - t0))
            energy0, t0 = energy1, t1
            watts = gpu_watts()
            fields = [f"{t1:.1f}", f"{load:.4f}", "" if cpu is None else f"{cpu:.1f}", *(f"{w:.1f}" for w in watts)]
            fh.write(",".join(fields) + "\n")
            fh.flush()


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
