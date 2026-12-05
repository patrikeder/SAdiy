#!/usr/bin/env python3
"""Board check of point groups (several points per LO setting, register map 2.1). Runs ON the EBAZ4205 as root with
sweepd stopped, with a steady signal of known frequency at the input:

  cd ~/sadiy && ./stop.sh; ./fpga.sh && . ./env.sh && sudo env PYTHONPATH="$PYTHONPATH" \\
      python3 zynq-ebaz/sw/tools/pl_group_check.py --mhz 100

1. Level: the signal is read with one LO setting per point and with groups, at five places in a group, i.e. at five
   IF offsets. The difference is what grouping changes: mainly the chain's level against the IF.
2. Time per sweep of both ways, for a few spans.
With --depth instead: one sweep of 4001 points without groups, to check the sweep table (register map 2.2 holds 8192
entries, so it runs as one table; the signal must read as before).
The RF outputs are switched off at the end.
"""
from __future__ import annotations

import argparse
import math
import sys
import time
from pathlib import Path
from typing import List, Optional, Sequence

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))        # zynq-ebaz/sw (or PYTHONPATH on the board)

from sadiy import config  # noqa: E402
from sadiy.core.freqplan import build_sweep  # noqa: E402

DEFAULT_WINDOW_HZ = 1.5e6
SPANS = ((4e6, 41), (4e6, 401), (100e6, 401), (450e6, 401))       # (span, points) timed in part 2
LONG_SWEEP = (100e6, 4001)                                           # (span, points) of --depth


def _mean_db(values: Sequence[float]) -> float:
    return 10.0 * math.log10(sum(10.0 ** (v / 10.0) for v in values) / len(values))


def _measure(engine, points, atten_db: float, window_hz: float, sweeps: int):
    """(per-sweep level lists, seconds per sweep, unlocked points, over-range points). The first sweep, which
    builds and uploads the table, is not counted."""
    engine.offload.group_window_hz = window_hz
    engine.run(points, atten_db)
    results, unlocked, over = [], 0, 0
    t0 = time.perf_counter()
    for _ in range(sweeps):
        results.append(list(engine.run(points, atten_db)))
        unlocked += engine.last_stats.unlocked
        over += engine.last_stats.overrange
    return results, (time.perf_counter() - t0) / sweeps, unlocked, over


def check_levels(engine, cfg, f_hz: float, step_hz: float, window_hz: float, atten_db: float, sweeps: int) -> List[dict]:
    """The signal at five places of a full group, each read both ways."""
    rf = cfg["rf"]
    side = 1 if rf["injection"] == "high" else -1
    size = int(2.0 * window_hz / step_hz + 1e-9) + 1
    rows = []
    for k in (0, (size - 1) // 4, (size - 1) // 2, 3 * (size - 1) // 4, size - 1):
        start = f_hz - k * step_hz
        points = build_sweep(start, start + (size - 1) * step_hz, size, rf["if_hz"], rf["injection"],
                             cfg["synth"]["pfd_hz"])
        row = {"offset_hz": side * ((size - 1) / 2.0 - k) * step_hz, "unlocked": 0, "overrange": 0}
        for name, window in (("single", 0.0), ("grouped", window_hz)):
            results, _s, unlocked, over = _measure(engine, points, atten_db, window, sweeps)
            row[name] = _mean_db([r[k] for r in results])
            row["unlocked"] += unlocked
            row["overrange"] += over
            if name == "grouped" and engine.offload.last_groups is None:
                raise RuntimeError("the sweep was not grouped (step wider than the window?)")
        rows.append(row)
    return rows


def check_times(engine, cfg, f_hz: float, window_hz: float, atten_db: float, sweeps: int) -> List[dict]:
    rf = cfg["rf"]
    rows = []
    for span, n in SPANS:
        start = max(rf["rf_min_hz"], min(f_hz - span / 2.0, rf["rf_max_hz"] - span))
        points = build_sweep(start, start + span, n, rf["if_hz"], rf["injection"], cfg["synth"]["pfd_hz"])
        row = {"span_hz": span, "points": n}
        for name, window in (("single", 0.0), ("grouped", window_hz)):
            _r, seconds, unlocked, _o = _measure(engine, points, atten_db, window, sweeps)
            row[name] = seconds
            row[name + "_unlocked"] = unlocked
        g = engine.offload.last_groups
        row["size"] = g.size if g else 1
        rows.append(row)
    return rows


def run_depth(engine, cfg, *, f_hz: float, atten_db: float = 0.0, sweeps: int = 5, out=print) -> int:
    """A long sweep without point groups: table depth of the bitstream, tables per sweep, time and the signal."""
    offload = engine.offload
    core = getattr(offload, "offload", None)
    if core is None or not hasattr(offload, "group_window_hz"):
        out('needs [platform] detector = "ad9226"')
        return 1
    rf = cfg["rf"]
    span, n = LONG_SWEEP
    start = max(rf["rf_min_hz"], min(f_hz - span / 2.0, rf["rf_max_hz"] - span))
    points = build_sweep(start, start + span, n, rf["if_hz"], rf["injection"], cfg["synth"]["pfd_hz"])
    before = offload.group_window_hz
    try:
        results, seconds, unlocked, over = _measure(engine, points, atten_db, 0.0, sweeps)
        tables = offload.chunks
    finally:
        offload.group_window_hz = before
    peak = max(range(n), key=lambda k: results[-1][k])
    signal = min(range(n), key=lambda k: abs(points[k].f_rf_hz - f_hz))
    near = range(max(0, signal - 20), min(n, signal + 21))              # +- 0.5 MHz: the source may be a little off
    signal = max(near, key=lambda k: results[-1][k])
    out(f"core: sweep table {core.max_entries} entries, result memory {core.max_points} points")
    out(f"{n} points, {span / 1e6:g} MHz, no groups: {tables} table{'s' if tables != 1 else ''} per sweep, "
        f"{seconds * 1e3:.0f} ms per sweep, {unlocked} unlocked, {over} over-range")
    out(f"at the signal   {points[signal].f_rf_hz / 1e6:.3f} MHz {_mean_db([r[signal] for r in results]):.2f} dBm")
    out(f"strongest point {points[peak].f_rf_hz / 1e6:.3f} MHz {_mean_db([r[peak] for r in results]):.2f} dBm"
        f" (without image rejection the image, {2 * rf['if_hz'] / 1e6:g} MHz away, reads as strong)")
    return 0


def report(levels: Sequence[dict], times: Sequence[dict], out=print) -> None:
    out("level of the signal    IF offset    one LO/point    grouped   difference")
    for r in levels:
        notes = "".join(f"  {r[k]} {k}" for k in ("unlocked", "overrange") if r[k])
        out(f"                     {r['offset_hz'] / 1e6:+8.2f} MHz  {r['single']:10.2f} dBm {r['grouped']:8.2f} dBm "
            f"{r['grouped'] - r['single']:+8.2f} dB{notes}")
    out("time per sweep         span  points  per group  one LO/point    grouped   unlocked (single / grouped)")
    for r in times:
        out(f"                {r['span_hz'] / 1e6:6.0f} MHz {r['points']:6d} {r['size']:10d} {r['single'] * 1e3:10.1f} ms "
            f"{r['grouped'] * 1e3:7.1f} ms   {r['single_unlocked']} / {r['grouped_unlocked']}")


def run_check(engine, cfg, *, f_hz: float, step_hz: float = 100e3, atten_db: float = 0.0, sweeps: int = 5,
              out=print) -> int:
    offload = engine.offload
    if not getattr(getattr(offload, "offload", None), "point_group", False) or not hasattr(offload, "group_window_hz"):
        out('needs [platform] detector = "ad9226" and a bitstream with register map 2.1 (./fpga.sh)')
        return 1
    window = offload.group_window_hz or DEFAULT_WINDOW_HZ
    before = offload.group_window_hz
    try:
        levels = check_levels(engine, cfg, f_hz, step_hz, window, atten_db, sweeps)
        times = check_times(engine, cfg, f_hz, window, atten_db, sweeps)
    finally:
        offload.group_window_hz = before
    out(f"signal {f_hz / 1e6:g} MHz, window +-{window / 1e6:g} MHz, step {step_hz / 1e3:g} kHz, attenuation "
        f"{atten_db:g} dB, {sweeps} sweeps each")
    report(levels, times, out)
    return 0


def main(argv: Optional[Sequence[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--mhz", type=float, required=True, help="frequency of the signal at the input")
    ap.add_argument("--step-khz", type=float, default=100.0, help="point spacing of the level check (default 100)")
    ap.add_argument("--atten", type=float, default=0.0, help="PE4302 attenuation in dB (default 0)")
    ap.add_argument("--sweeps", type=int, default=5, help="sweeps averaged per reading (default 5)")
    ap.add_argument("--config", help="TOML file merged over config/default.toml")
    ap.add_argument("--depth", action="store_true", help="only the 4001 point sweep without groups (sweep table size)")
    args = ap.parse_args(argv)

    from sadiy_ebaz.platforms.ebaz_pl import build_engine

    cfg = config.load(args.config)
    engine = build_engine(cfg)
    try:
        if args.depth:
            return run_depth(engine, cfg, f_hz=args.mhz * 1e6, atten_db=args.atten, sweeps=max(1, args.sweeps))
        return run_check(engine, cfg, f_hz=args.mhz * 1e6, step_hz=args.step_khz * 1e3, atten_db=args.atten,
                         sweeps=max(1, args.sweeps))
    finally:
        engine.safe_state()


if __name__ == "__main__":
    sys.exit(main())
