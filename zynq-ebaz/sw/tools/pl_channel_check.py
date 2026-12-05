#!/usr/bin/env python3
"""Board check of the parallel down-converter channels (register map 2.3, task L5). Runs ON the EBAZ4205 as root with
sweepd stopped, with a steady signal of known frequency at the input:

  cd ~/sadiy && ./stop.sh; ./fpga.sh && . ./env.sh && sudo env PYTHONPATH="$PYTHONPATH" \\
      python3 zynq-ebaz/sw/tools/pl_channel_check.py --mhz 100

1. Every channel reads the signal: sweeps of one point group, shifted by one point each time, so that the signal's
   point falls on channel 0, 1, ... Each reading with one channel and with all of them.
2. Whole sweeps with one channel and with all of them: time, unlocked points, the level at the signal, the largest
   difference among the strong points, the noise floor (median) and points that read much higher with the channels.
Both ways use point groups. The RF outputs are switched off at the end.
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
SPANS = ((4e6, 401), (100e6, 4001), (100e6, 401), (450e6, 401))      # (span, points) of part 2
FIRST_INDEX = 12                                                     # signal's point in the first sweep of part 1
STRONG_DB = 30.0                       # points within this of the signal are compared one by one
SPUR_DB = 10.0                         # a point this much higher with the channels (and above the floor) is counted


def _mean_db(values: Sequence[float]) -> float:
    return 10.0 * math.log10(sum(10.0 ** (v / 10.0) for v in values) / len(values))


def _median(values: Sequence[float]) -> float:
    return sorted(values)[len(values) // 2]


def _points(cfg, start_hz: float, span_hz: float, n: int):
    rf = cfg["rf"]
    start = max(rf["rf_min_hz"], min(start_hz, rf["rf_max_hz"] - span_hz))
    return build_sweep(start, start + span_hz, n, rf["if_hz"], rf["injection"], cfg["synth"]["pfd_hz"])


def _measure(engine, points, atten_db: float, channels: int, sweeps: int) -> dict:
    """Mean level per point and mean time of `sweeps` sweeps; the first one, which uploads the table, is not counted."""
    offload = engine.offload
    offload.max_channels = channels
    engine.run(points, atten_db)
    results, unlocked, over = [], 0, 0
    t0 = time.perf_counter()
    for _ in range(sweeps):
        results.append(list(engine.run(points, atten_db)))
        unlocked += engine.last_stats.unlocked
        over += engine.last_stats.overrange
    seconds = (time.perf_counter() - t0) / sweeps
    return {"levels": [_mean_db(column) for column in zip(*results)], "seconds": seconds, "unlocked": unlocked,
            "overrange": over, "channels": offload.last_channels, "grouped": offload.last_groups is not None}


def check_channels(engine, cfg, f_hz: float, step_hz: float, channels: int, atten_db: float, sweeps: int,
                   window_hz: float) -> List[dict]:
    size = int(2.0 * window_hz / step_hz + 1e-9) + 1
    rows = []
    for shift in range(channels):
        index = FIRST_INDEX + shift
        points = _points(cfg, f_hz - index * step_hz, (size - 1) * step_hz, size)
        one = _measure(engine, points, atten_db, 1, sweeps)
        many = _measure(engine, points, atten_db, channels, sweeps)
        if not many["grouped"] or many["channels"] != channels:
            raise RuntimeError("the sweep did not run on all channels (step too wide for the window?)")
        rows.append({"channel": index % channels, "one": one["levels"][index], "many": many["levels"][index],
                     "unlocked": one["unlocked"] + many["unlocked"],
                     "overrange": one["overrange"] + many["overrange"]})
    return rows


def check_sweeps(engine, cfg, f_hz: float, channels: int, atten_db: float, sweeps: int,
                 spans: Sequence = SPANS) -> List[dict]:
    rows = []
    for span, n in spans:
        points = _points(cfg, f_hz - span / 2.0, span, n)
        one = _measure(engine, points, atten_db, 1, sweeps)
        many = _measure(engine, points, atten_db, channels, sweeps)
        a, b = one["levels"], many["levels"]
        signal = min(range(n), key=lambda k: abs(points[k].f_rf_hz - f_hz))
        near = range(max(0, signal - 20), min(n, signal + 21))      # the source may be a little off
        signal = max(near, key=lambda k: a[k])
        strong = [k for k in range(n) if a[k] > a[signal] - STRONG_DB]
        floor_a, floor_b = _median(a), _median(b)
        rows.append({"span_hz": span, "points": n, "channels": many["channels"],
                     "one_s": one["seconds"], "many_s": many["seconds"],
                     "unlocked": (one["unlocked"], many["unlocked"]),
                     "overrange": (one["overrange"], many["overrange"]),
                     "signal": (a[signal], b[signal]), "strong": len(strong),
                     "worst": max((b[k] - a[k] for k in strong), key=abs),
                     "floor": (floor_a, floor_b),
                     "spurs": sum(1 for x, y in zip(a, b) if y > x + SPUR_DB and y > floor_a + SPUR_DB)})
    return rows


def report(rows: Sequence[dict], sweeps: Sequence[dict], out=print) -> None:
    out("1. signal on channel   one channel   all channels   difference")
    for r in rows:
        notes = "".join(f"  {r[k]} {k}" for k in ("unlocked", "overrange") if r[k])
        out(f"{r['channel']:19d}  {r['one']:9.2f} dBm  {r['many']:9.2f} dBm  {r['many'] - r['one']:+8.2f} dB{notes}")
    out("2.    span  points  ch   time 1 -> all (ms)   signal 1 / all (dBm)   strong: n, worst   floor 1 / all (dBm)  "
        "spurs  unlocked  over-range")
    for r in sweeps:
        out(f"  {r['span_hz'] / 1e6:4.0f} MHz {r['points']:6d} {r['channels']:3d}   {r['one_s'] * 1e3:7.1f} -> "
            f"{r['many_s'] * 1e3:7.1f}      {r['signal'][0]:7.2f} / {r['signal'][1]:7.2f}     {r['strong']:4d}, "
            f"{r['worst']:+6.2f} dB     {r['floor'][0]:7.1f} / {r['floor'][1]:6.1f}      {r['spurs']:4d}    "
            f"{r['unlocked'][0]} / {r['unlocked'][1]}       {r['overrange'][0]} / {r['overrange'][1]}")


def run_check(engine, cfg, *, f_hz: float, step_hz: float = 100e3, atten_db: float = 0.0, sweeps: int = 5,
              out=print, spans: Sequence = SPANS) -> int:
    offload = engine.offload
    channels = getattr(getattr(offload, "offload", None), "channels", 1)
    if channels < 2 or not hasattr(offload, "max_channels"):
        out('needs [platform] detector = "ad9226" and a bitstream with down-converter channels (map 2.3, ./fpga.sh)')
        return 1
    before = (offload.max_channels, offload.group_window_hz)
    window = offload.group_window_hz or DEFAULT_WINDOW_HZ
    channels = min(channels, max(offload.max_channels, 2))
    try:
        offload.group_window_hz = window
        rows = check_channels(engine, cfg, f_hz, step_hz, channels, atten_db, sweeps, window)
        whole = check_sweeps(engine, cfg, f_hz, channels, atten_db, sweeps, spans)
    finally:
        offload.max_channels, offload.group_window_hz = before
    out(f"signal {f_hz / 1e6:g} MHz, {channels} channels of {offload.offload.channels} built, window +-{window / 1e6:g} "
        f"MHz, attenuation {atten_db:g} dB, {sweeps} sweeps each")
    report(rows, whole, out)
    return 0


def main(argv: Optional[Sequence[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--mhz", type=float, required=True, help="frequency of the signal at the input")
    ap.add_argument("--step-khz", type=float, default=100.0, help="point spacing of part 1 (default 100)")
    ap.add_argument("--atten", type=float, default=0.0, help="PE4302 attenuation in dB (default 0)")
    ap.add_argument("--sweeps", type=int, default=5, help="sweeps averaged per reading (default 5)")
    ap.add_argument("--config", help="TOML file merged over config/default.toml")
    args = ap.parse_args(argv)

    from sadiy_ebaz.platforms.ebaz_pl import build_engine

    cfg = config.load(args.config)
    engine = build_engine(cfg)
    try:
        return run_check(engine, cfg, f_hz=args.mhz * 1e6, step_hz=args.step_khz * 1e3, atten_db=args.atten,
                         sweeps=max(1, args.sweeps))
    finally:
        engine.safe_state()


if __name__ == "__main__":
    sys.exit(main())
