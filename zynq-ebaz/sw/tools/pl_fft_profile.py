#!/usr/bin/env python3
"""Where the time of an FFT sweep goes on the board, table by table summed up. Runs ON the EBAZ4205 as root with sweepd
stopped; no signal is needed:

  cd ~/sadiy && ./stop.sh; . ./env.sh && sudo env PYTHONPATH="$PYTHONPATH" python3 zynq-ebaz/sw/tools/pl_fft_profile.py

1. Reading the result memory: time per word for every way this software has, and whether they return the same words.
2. The sweep: total, the time in the PL, reading the results, and Python, of that uploading the tables, splitting the
   words and converting them to levels. Levels computed while the next table runs count as PL time, not as Python.
The script imports nothing from the other tools, so that it also runs from /tmp against an older installation, for a
comparison before and after an update. No cProfile: it may be missing on the board and inflates small calls. The RF
outputs are switched off at the end.
"""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path
from typing import List, Optional, Sequence

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))        # zynq-ebaz/sw (or PYTHONPATH on the board)

from sadiy import config  # noqa: E402
from sadiy.core.freqplan import build_sweep  # noqa: E402
from sadiy_ebaz import fft_plan, reg_offload  # noqa: E402
from sadiy_ebaz.regmap_toml import REGS  # noqa: E402

READ_WORDS = 10000


class Sections:
    """Time spent in wrapped functions, by name; `restore` takes the wrappers off again."""

    def __init__(self) -> None:
        self.seconds: dict = {}
        self._undo: list = []

    def wrap(self, owner, attr: str, name: str) -> None:
        real, had = getattr(owner, attr), attr in vars(owner)

        def timed(*args, **kw):
            t0 = time.perf_counter()
            try:
                return real(*args, **kw)
            finally:
                self.seconds[name] = self.seconds.get(name, 0.0) + time.perf_counter() - t0

        setattr(owner, attr, timed)
        self._undo.append(lambda: setattr(owner, attr, real) if had else delattr(owner, attr))

    def restore(self) -> None:
        while self._undo:
            self._undo.pop()()


def check_reads(core, words: int = READ_WORDS, out=print) -> bool:
    """Read the start of the result memory in every way there is. False when two ways disagree."""
    address, data = REGS["RESULT_ADDR"].offset, REGS["RESULT_DATA"].offset
    out(f"1. reading {words} result words")
    reference, same = None, True
    for name in ("read_repeated", "read_block"):
        read = getattr(core, name, None)
        if read is None:
            out(f"   {name:14s} not in this software (or switched off by its check)")
            continue
        core._wr(address, 0)
        t0 = time.perf_counter()
        got = read(data, words)
        seconds = time.perf_counter() - t0
        index = core._rd(address)
        got = [int(w) for w in got]
        reference = got if reference is None else reference
        ok = got == reference and index == words & 0xFFFF
        same = same and ok
        out(f"   {name:14s} {seconds / words * 1e6:6.2f} us per word, RESULT_ADDR afterwards {index}"
            f"{'' if ok else '   WRONG: words or address differ'}")
    return same


def profile_sweep(engine, points, atten_db: float, sweeps: int) -> dict:
    """Mean seconds per sweep; the first sweep, which plans and builds the tables, is not counted."""
    offload, sections = engine.offload, Sections()
    core = offload.offload
    engine.run(points, atten_db)
    if offload.last_fft is None:
        raise RuntimeError("the sweep did not run in FFT mode (bitstream without it, or point spacing too wide)")
    total = {"pl": 0.0, "read": 0.0}
    real = core.run

    def run(*args, **kw):
        res = real(*args, **kw)
        total["pl"] += core.last_sweep_s
        total["read"] += core.last_read_s
        return res

    core.run = run
    sections.wrap(core, "upload", "upload")
    sections.wrap(reg_offload, "result_from_words", "split")
    sections.wrap(fft_plan.FftPlan, "levels", "levels")
    walls: List[float] = []
    try:
        for _ in range(sweeps):
            t0 = time.perf_counter()
            engine.run(points, atten_db)
            walls.append(time.perf_counter() - t0)
    finally:
        sections.restore()
        del core.run
    mean = {name: s / sweeps for name, s in {**total, **sections.seconds}.items()}
    wall = sum(walls) / sweeps
    return {"wall": wall, "best": min(walls), "python": wall - mean["pl"] - mean["read"], "tables": offload.chunks,
            "settings": len(offload.last_fft.centres), "words": offload.last_fft.words, **mean}


def report(r: dict, out=print) -> None:
    ms = lambda name: f"{r[name] * 1e3:7.1f}"  # noqa: E731
    out(f"2. {r['settings']} LO settings, {r['tables']} tables, {r['words']} result words; ms per sweep")
    out(f"   total   {ms('wall')}   (fastest {r['best'] * 1e3:.1f})")
    out(f"   PL      {ms('pl')}   (with the Python work done meanwhile)")
    out(f"   read    {ms('read')}   ({r['read'] / r['words'] * 1e6:.2f} us per word)")
    out(f"   Python  {ms('python')}")
    out(f"   timed functions: upload {ms('upload').strip()}, split words {ms('split').strip()}, "
        f"levels {ms('levels').strip()} (all tables, also what the PL time hides)")


def run_profile(engine, cfg, *, centre_hz: float, span_hz: float, points: int, rbw_hz: float, atten_db: float = 0.0,
                sweeps: int = 20, out=print) -> int:
    offload = engine.offload
    if not getattr(getattr(offload, "offload", None), "has_fft", False) or not hasattr(offload, "fft_on"):
        out('needs [platform] detector = "ad9226" and a bitstream with the FFT mode (map 2.4, ./fpga.sh --force)')
        return 1
    rf = cfg["rf"]
    start = max(rf["rf_min_hz"], min(centre_hz - span_hz / 2.0, rf["rf_max_hz"] - span_hz))
    sweep = build_sweep(start, start + span_hz, points, rf["if_hz"], rf["injection"], cfg["synth"]["pfd_hz"])
    before = offload.fft_on, offload.fft_rbw_hz
    try:
        offload.fft_on, offload.fft_rbw_hz = True, float(rbw_hz)
        result = profile_sweep(engine, sweep, atten_db, sweeps)
        same = check_reads(offload.offload, min(READ_WORDS, offload.offload.max_points), out)
        report(result, out)
    finally:
        offload.fft_on, offload.fft_rbw_hz = before
    return 0 if same else 1


def main(argv: Optional[Sequence[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--mhz", type=float, default=100.0, help="centre of the sweep (default 100)")
    ap.add_argument("--span-mhz", type=float, default=100.0, help="default 100")
    ap.add_argument("--points", type=int, default=4001, help="default 4001")
    ap.add_argument("--rbw-khz", type=float, default=4.4, help="FFT resolution bandwidth (default 4.4: 4096 bins)")
    ap.add_argument("--atten", type=float, default=0.0, help="PE4302 attenuation in dB (default 0)")
    ap.add_argument("--sweeps", type=int, default=20, help="sweeps averaged (default 20)")
    ap.add_argument("--config", help="TOML file merged over config/default.toml")
    args = ap.parse_args(argv)

    from sadiy_ebaz.platforms.ebaz_pl import build_engine

    cfg = config.load(args.config)
    engine = build_engine(cfg)
    try:
        return run_profile(engine, cfg, centre_hz=args.mhz * 1e6, span_hz=args.span_mhz * 1e6, points=args.points,
                           rbw_hz=args.rbw_khz * 1e3, atten_db=args.atten, sweeps=max(1, args.sweeps))
    finally:
        engine.safe_state()


if __name__ == "__main__":
    sys.exit(main())
