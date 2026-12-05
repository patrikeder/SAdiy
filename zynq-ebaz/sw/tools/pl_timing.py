#!/usr/bin/env python3
"""Where the time of a PL sweep goes (task L2, docs/vbw-tasks-L.md). Runs ON the EBAZ4205 as root with sweepd stopped:

  cd ~/sadiy && ./stop.sh; ./fpga.sh && . ./env.sh && sudo env PYTHONPATH="$PYTHONPATH" \\
      python3 zynq-ebaz/sw/tools/pl_timing.py --mhz 100          # without --mhz: no part 3; --cic-r 23: wide filter

1. Sweeps of several sizes, with and without point groups: wall time, time in the PL, time reading the results back and
   the rest (Python). From the registers: the sampling time and the fixed waits (T_MIN_US + T_SETTLE_US per LO
   setting); what is left of the PL time is lock wait, SPI words and the 1 ms polling.
2. The same sweep with more filter outputs summed per point (averages / VBW).
3. With a steady signal: how short the waits can be. The signal is read after LO jumps of several sizes, with shorter
   T_MIN_US / T_SETTLE_US, against the reading with the configured values.
The timing registers are put back and the RF outputs switched off at the end.
"""
from __future__ import annotations

import argparse
import sys
import time
from contextlib import contextmanager
from pathlib import Path
from typing import List, Optional, Sequence

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))        # zynq-ebaz/sw (or PYTHONPATH on the board)

from sadiy import config  # noqa: E402
from sadiy.core.freqplan import build_sweep  # noqa: E402
from sadiy_ebaz.regmap_toml import REGS  # noqa: E402

SIZES = ((4e6, 401), (100e6, 401), (450e6, 401), (100e6, 4001))      # (span, points) of part 1
AVERAGES = (1, 4, 16, 64)                                            # part 2, on 100 MHz / 401
WAITS = ((200, 500), (200, 200), (200, 100), (200, 50), (200, 10), (100, 50), (50, 10))  # part 3: (T_MIN_US, T_SETTLE_US)
JUMPS_HZ = (25e3, 5e6, 50e6, 300e6)                                  # LO jump before each reading of part 3
JUMP_READS = 20
SETTLE_CIC_R = 217                                                   # about 120 kHz wide: the signal need not be exact


def _reg(core, name: str, value: Optional[int] = None) -> int:
    if value is not None:
        core._wr(REGS[name].offset, value)
    return core._rd(REGS[name].offset)


@contextmanager
def _counting_runs(core):
    """Sum the PL time and the read-back time over every run (table) of a sweep."""
    real = core.run
    total = {"hw": 0.0, "read": 0.0, "runs": 0}

    def run(*args, **kw):
        res = real(*args, **kw)
        total["hw"] += core.last_sweep_s
        total["read"] += core.last_read_s
        total["runs"] += 1
        return res

    core.run = run
    try:
        yield total
    finally:
        del core.run


def _points(cfg, f_hz: float, span: float, n: int):
    rf = cfg["rf"]
    start = max(rf["rf_min_hz"], min(f_hz - span / 2.0, rf["rf_max_hz"] - span))
    return build_sweep(start, start + span, n, rf["if_hz"], rf["injection"], cfg["synth"]["pfd_hz"])


def time_sweep(engine, points, atten_db: float, window_hz: float, sweeps: int) -> dict:
    """Mean times per sweep; the first sweep, which builds and uploads the table, is not counted."""
    offload = engine.offload
    core = offload.offload
    offload.group_window_hz = window_hz
    engine.run(points, atten_db)
    unlocked = 0
    with _counting_runs(core) as total:
        t0 = time.perf_counter()
        for _ in range(sweeps):
            engine.run(points, atten_db)
            unlocked += engine.last_stats.unlocked
        wall = (time.perf_counter() - t0) / sweeps
    g = offload.last_groups
    settings = len(g.groups) if g else len(points)
    n = offload.last_vbw["n_avg"]
    sampling = offload.last_vbw["sampling_s"]                    # less than points * time with parallel channels
    waits = settings * (_reg(core, "T_MIN_US") + _reg(core, "T_SETTLE_US")) * 1e-6
    hw, read = total["hw"] / sweeps, total["read"] / sweeps
    return {"points": len(points), "settings": settings, "tables": total["runs"] // sweeps, "r": offload.cic_r, "n": n,
            "wall": wall, "hw": hw, "read": read, "host": wall - hw - read, "sampling": sampling, "waits": waits,
            "other": hw - sampling - waits, "unlocked": unlocked}


def _header(out) -> None:
    out("  span  points  settings tables    R    N |    total      PL    read  Python | sampling   waits  rest of PL | unlocked")


def _row(span: float, r: dict, out) -> None:
    out(f"{span / 1e6:4.0f} MHz {r['points']:5d} {r['settings']:9d} {r['tables']:6d} {r['r']:4d} {r['n']:4d} | "
        f"{r['wall'] * 1e3:7.1f} {r['hw'] * 1e3:7.1f} {r['read'] * 1e3:7.1f} {r['host'] * 1e3:7.1f} | "
        f"{r['sampling'] * 1e3:8.1f} {r['waits'] * 1e3:7.1f} {r['other'] * 1e3:11.1f} | {r['unlocked']}")


def check_sizes(engine, cfg, f_hz: float, atten_db: float, window_hz: float, sweeps: int, out=print,
                sizes: Sequence = SIZES, averages: Sequence[int] = AVERAGES) -> None:
    core = engine.offload.offload
    out(f"timing registers: T_MIN_US {_reg(core, 'T_MIN_US')}, T_SETTLE_US {_reg(core, 'T_SETTLE_US')}, "
        f"SPI_DIV {_reg(core, 'SPI_DIV')}; down-converter channels in grouped sweeps: {engine.offload.usable_channels()}; "
        "times in ms per sweep")
    for label, window in (("one LO setting per point", 0.0), (f"point groups +-{window_hz / 1e6:g} MHz", window_hz)):
        out(f"1. {label}")
        _header(out)
        for span, n in sizes:
            _row(span, time_sweep(engine, _points(cfg, f_hz, span, n), atten_db, window, sweeps), out)
    out("2. filter outputs summed per point (100 MHz, 401 points, one LO setting per point)")
    _header(out)
    before = engine.averages
    try:
        for count in averages:
            engine.averages = count
            _row(100e6, time_sweep(engine, _points(cfg, f_hz, 100e6, 401), atten_db, 0.0, sweeps), out)
    finally:
        engine.averages = before


def jump_points(cfg, f_hz: float, jump_hz: float, reads: int):
    """The signal's point, each time after a point `jump_hz` away: the LO has just jumped when it is read."""
    rf = cfg["rf"]
    other = f_hz - jump_hz if f_hz - jump_hz >= rf["rf_min_hz"] else f_hz + jump_hz
    if not rf["rf_min_hz"] <= other <= rf["rf_max_hz"]:
        return None
    make = lambda f: build_sweep(f, f, 1, rf["if_hz"], rf["injection"], cfg["synth"]["pfd_hz"])[0]  # noqa: E731
    return [make(other), make(f_hz)] * reads


def check_waits(engine, cfg, f_hz: float, atten_db: float, sweeps: int, out=print, waits: Sequence = WAITS,
                jumps: Sequence[float] = JUMPS_HZ, reads: int = JUMP_READS, settle_r: int = SETTLE_CIC_R) -> List[dict]:
    offload = engine.offload
    core = offload.offload
    configured = (_reg(core, "T_MIN_US"), _reg(core, "T_SETTLE_US"))
    auto_r, r = offload.auto_r, offload.cic_r
    rows: List[dict] = []
    try:
        offload.auto_r, offload.group_window_hz = False, 0.0
        offload._use_r(settle_r)
        out(f"3. the signal read after an LO jump (CIC R {settle_r}); level against T_MIN_US {configured[0]}, "
            f"T_SETTLE_US {configured[1]}")
        out("     jump   T_MIN  T_SETTLE      level     change  worst reading  unlocked")
        for jump in jumps:
            points = jump_points(cfg, f_hz, jump, reads)
            if points is None:
                out(f"  {jump / 1e6:g} MHz does not fit the range")
                continue
            reference = None
            for t_min, t_settle in (configured, *waits):
                _reg(core, "T_MIN_US", t_min)
                _reg(core, "T_SETTLE_US", t_settle)
                levels, unlocked = [], 0
                for _ in range(sweeps):
                    levels += [float(x) for x in engine.run(points, atten_db)][1::2]
                    unlocked += engine.last_stats.unlocked
                mean = sum(levels) / len(levels)
                reference = mean if reference is None else reference
                worst = max(levels, key=lambda v: abs(v - reference)) - reference
                rows.append({"jump_hz": jump, "t_min": t_min, "t_settle": t_settle, "level": mean,
                             "change": mean - reference, "worst": worst, "unlocked": unlocked})
                out(f"{jump / 1e6:7.3f} MHz {t_min:5d} {t_settle:9d} {mean:9.2f} dBm {mean - reference:+7.2f} dB "
                    f"{worst:+10.2f} dB {unlocked:9d}")
    finally:
        _reg(core, "T_MIN_US", configured[0])
        _reg(core, "T_SETTLE_US", configured[1])
        offload.auto_r = auto_r
        offload._use_r(r)
    return rows


def run_timing(engine, cfg, *, f_hz: Optional[float], atten_db: float = 0.0, sweeps: int = 3, out=print, **kw) -> int:
    offload = engine.offload
    if not hasattr(offload, "group_window_hz"):
        out('needs [platform] detector = "ad9226"')
        return 1
    window, vbw = offload.group_window_hz, offload.vbw_hz
    try:
        offload.vbw_hz = 0.0                        # N comes from `averages` here
        check_sizes(engine, cfg, f_hz or 100e6, atten_db, window or 1.5e6, sweeps, out,
                    **{k: kw[k] for k in ("sizes", "averages") if k in kw})
        if f_hz is None:
            out("3. skipped: no signal given (--mhz)")
        else:
            check_waits(engine, cfg, f_hz, atten_db, sweeps, out,
                        **{k: kw[k] for k in ("waits", "jumps", "reads", "settle_r") if k in kw})
    finally:
        offload.group_window_hz, offload.vbw_hz = window, vbw
    return 0


def main(argv: Optional[Sequence[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--mhz", type=float, help="frequency of a steady signal at the input (needed for part 3)")
    ap.add_argument("--atten", type=float, default=0.0, help="PE4302 attenuation in dB (default 0)")
    ap.add_argument("--sweeps", type=int, default=3, help="sweeps averaged per figure (default 3)")
    ap.add_argument("--cic-r", type=int, default=SETTLE_CIC_R,
                    help=f"CIC decimation of part 3 (default {SETTLE_CIC_R}; 23 is what a 450 MHz span uses)")
    ap.add_argument("--config", help="TOML file merged over config/default.toml")
    args = ap.parse_args(argv)

    from sadiy_ebaz.platforms.ebaz_pl import build_engine

    cfg = config.load(args.config)
    engine = build_engine(cfg)
    try:
        return run_timing(engine, cfg, f_hz=None if args.mhz is None else args.mhz * 1e6, atten_db=args.atten,
                          sweeps=max(1, args.sweeps), settle_r=args.cic_r)
    finally:
        engine.safe_state()


if __name__ == "__main__":
    sys.exit(main())
