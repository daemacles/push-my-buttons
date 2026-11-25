#!/usr/bin/env python3
"""Computes the electricity used by each worker attempt from a power log.

The log comes from `powerlog.py`. Each attempt in a project's attempt records
is matched to the samples taken between its start and its end. The cards'
energy is measured. The energy of the rest of the machine is an estimate from
the processors' load, with the constants below, because the processors' power
cannot be read without root on this machine.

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

#: Estimated share of wall power that reaches the components.
PSU_EFFICIENCY = 0.90


def load_power(path: Path) -> tuple[list[float], list[float], list[float]]:
    """Reads a power log.

    Args:
        path: File written by `powerlog.py`.

    Returns:
        Three lists of equal length: sample time in seconds since the epoch,
        watts of all cards together, and the processors' load from 0 to 1.
    """
    times, gpu, load = [], [], []
    for line in path.read_text(encoding="ascii").splitlines()[1:]:
        parts = line.split(",")
        if len(parts) < 3:
            continue
        times.append(float(parts[0]))
        load.append(float(parts[1]))
        gpu.append(sum(float(x) for x in parts[2:]))
    return times, gpu, load


def energy(times: list[float], gpu: list[float], load: list[float], start: float, end: float) -> dict | None:
    """Sums the energy between two moments.

    Args:
        times: Sample times in seconds since the epoch, ascending.
        gpu: Watts of all cards at each sample.
        load: Processors' load at each sample, from 0 to 1.
        start: Start of the period in seconds since the epoch.
        end: End of the period in seconds since the epoch.

    Returns:
        None when the log covers less than nine tenths of the period.
        Otherwise the measured card energy and the estimated wall energy in
        kilowatt-hours, the mean card watts, the mean load, and the cost in
        dollars at `PRICE_PER_KWH`.
    """
    lo, hi = bisect.bisect_left(times, start), bisect.bisect_right(times, end)
    if hi - lo < 2 or times[hi - 1] - times[lo] < 0.9 * (end - start):
        return None
    gpu_j = rest_j = load_sum = 0.0
    for i in range(lo + 1, hi):
        dt = times[i] - times[i - 1]
        gpu_j += gpu[i] * dt
        rest_j += (REST_IDLE_W + REST_FULL_LOAD_EXTRA_W * load[i]) * dt
        load_sum += load[i] * dt
    span = times[hi - 1] - times[lo]
    wall_kwh = (gpu_j + rest_j) / PSU_EFFICIENCY / 3.6e6
    return {
        "gpu_kwh": round(gpu_j / 3.6e6, 4),
        "wall_kwh_est": round(wall_kwh, 4),
        "gpu_w_mean": round(gpu_j / span, 1),
        "cpu_load_mean": round(load_sum / span, 3),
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
    times, gpu, load = load_power(Path(argv[0]))
    since = argv[2] if len(argv) == 3 else ""
    for line in Path(argv[1]).read_text(encoding="utf-8").splitlines():
        rec = json.loads(line)
        if rec.get("date", "") < since:
            continue
        # An attempt's date is the local time at which it started.
        start = time.mktime(time.strptime(rec["date"], "%Y-%m-%dT%H:%M:%S"))
        used = energy(times, gpu, load, start, start + float(rec.get("wall_s") or 0))
        if used is None:
            continue
        keys = ("date", "task", "n", "route", "model", "passed", "check_failed", "wall_s", "num_turns", "input_tokens", "output_tokens")
        print(json.dumps({**{k: rec.get(k) for k in keys}, **used}))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
