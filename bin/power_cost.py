#!/usr/bin/env python3
"""Computes the electricity used by each worker attempt from a power log.

The log comes from `powerlog.py`. Each attempt in a project's attempt records
is matched to the samples taken between its start and its end. The cards'
energy is measured. In a log that has the `cpu_watts` column, the energy of
the processors and the memory is measured too, and only the remainder of the
machine is an estimate. In an older log, everything but the cards is estimated
from the processors' load. The constants below hold the estimates.

Usage:
    python3 bin/power_cost.py POWER.csv ATTEMPTS.jsonl [SINCE_ISO_DATE]
"""

from __future__ import annotations

import bisect
import json
import sys
import time
from pathlib import Path

#: Price of electricity in dollars per kilowatt-hour, set by Jim on 2026-11-24.
PRICE_PER_KWH = 0.12

#: Estimated watts drawn by everything but the cards with the processors idle:
#: two Xeon Platinum 8168 at rest, 277 GB of memory, board, drives and fans.
#: RATIONALE-UNKNOWN: not measured; is a wall meter or root access available?
REST_IDLE_W = 150.0

#: Estimated extra watts when all processor threads are busy. The two
#: processors are rated at 205 W each by Intel.
REST_FULL_LOAD_EXTRA_W = 330.0

#: Estimated watts drawn by what neither the cards' nor the processors'
#: counters cover: board, drives and fans.
#: RATIONALE-UNKNOWN: not measured; is a wall meter available?
REST_UNMEASURED_W = 60.0

#: Estimated share of wall power that reaches the components.
PSU_EFFICIENCY = 0.90


def load_power(path: Path) -> tuple[list[float], list[float], list[float]]:
    """Reads a power log.

    Args:
        path: File written by `powerlog.py`, with or without the `cpu_watts`
            column.

    Returns:
        Three lists of equal length: sample time in seconds since the epoch,
        watts of all cards together, and watts of the rest of the machine.
        The last is measured processor and memory power plus
        `REST_UNMEASURED_W` where the log has it, and otherwise the estimate
        from the processors' load.
    """
    times, gpu, rest = [], [], []
    lines = path.read_text(encoding="ascii").splitlines()
    measured = "cpu_watts" in lines[0].split(",")
    first_gpu = 3 if measured else 2
    for line in lines[1:]:
        parts = line.split(",")
        if len(parts) <= first_gpu:
            continue
        times.append(float(parts[0]))
        if measured and parts[2]:
            rest.append(float(parts[2]) + REST_UNMEASURED_W)
        else:
            rest.append(REST_IDLE_W + REST_FULL_LOAD_EXTRA_W * float(parts[1]))
        gpu.append(sum(float(x) for x in parts[first_gpu:]))
    return times, gpu, rest


def energy(times: list[float], gpu: list[float], rest: list[float], start: float, end: float) -> dict | None:
    """Sums the energy between two moments.

    Args:
        times: Sample times in seconds since the epoch, ascending.
        gpu: Watts of all cards at each sample.
        rest: Watts of the rest of the machine at each sample.
        start: Start of the period in seconds since the epoch.
        end: End of the period in seconds since the epoch.

    Returns:
        None when the log covers less than nine tenths of the period.
        Otherwise the card energy and the wall energy in kilowatt-hours, the
        mean watts of the cards and of the rest of the machine, and the cost
        in dollars at `PRICE_PER_KWH`.
    """
    lo, hi = bisect.bisect_left(times, start), bisect.bisect_right(times, end)
    if hi - lo < 2 or times[hi - 1] - times[lo] < 0.9 * (end - start):
        return None
    gpu_j = rest_j = 0.0
    for i in range(lo + 1, hi):
        dt = times[i] - times[i - 1]
        gpu_j += gpu[i] * dt
        rest_j += rest[i] * dt
    span = times[hi - 1] - times[lo]
    wall_kwh = (gpu_j + rest_j) / PSU_EFFICIENCY / 3.6e6
    return {
        "gpu_kwh": round(gpu_j / 3.6e6, 4),
        "wall_kwh_est": round(wall_kwh, 4),
        "gpu_w_mean": round(gpu_j / span, 1),
        "rest_w_mean": round(rest_j / span, 1),
        "cost_usd_est": round(wall_kwh * PRICE_PER_KWH, 4),
    }


def main(argv: list[str]) -> int:
    """Prints one JSON line per attempt that the power log covers.

    Args:
        argv: Command-line arguments after the program name: the power log,
            the attempt records and, optionally, the earliest attempt date to
            include in ISO form.

    Returns:
        Process exit code: 2 when the arguments are wrong, otherwise 0.
    """
    if len(argv) not in (2, 3):
        print(__doc__, file=sys.stderr)
        return 2
    times, gpu, rest = load_power(Path(argv[0]))
    since = argv[2] if len(argv) == 3 else ""
    for line in Path(argv[1]).read_text(encoding="utf-8").splitlines():
        rec = json.loads(line)
        if rec.get("date", "") < since:
            continue
        # An attempt's date is the local time at which it started.
        start = time.mktime(time.strptime(rec["date"], "%Y-%m-%dT%H:%M:%S"))
        used = energy(times, gpu, rest, start, start + float(rec.get("wall_s") or 0))
        if used is None:
            continue
        keys = ("date", "task", "n", "route", "model", "passed", "check_failed", "wall_s", "num_turns", "input_tokens", "output_tokens")
        print(json.dumps({**{k: rec.get(k) for k in keys}, **used}))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
