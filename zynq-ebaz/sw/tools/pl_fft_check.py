#!/usr/bin/env python3
"""Board check of the FFT mode (register map 2.4, task L6). Runs ON the EBAZ4205 as root with sweepd stopped, with a
steady signal of known frequency at the input:

  cd ~/sadiy && ./stop.sh; ./fpga.sh --force && . ./env.sh && sudo env PYTHONPATH="$PYTHONPATH" \\
      python3 zynq-ebaz/sw/tools/pl_fft_check.py --mhz 100

(--force once after a deploy with a new bitstream and no power cycle.)

1. The level across the FFT window: sweeps of one LO setting, placed so that the signal lies at different distances
   from it, swept and FFT. The distances are whole FFT bins, so the signal sits the same way in its bin every time; the
   last row puts it half a bin further, where the Hann window loses 1.42 dB that the software corrects.
2. Whole sweeps, swept and FFT: time (of that the PL and the read back), unlocked and over-range points, the level at
   the signal, the noise floor (median), and what the points are that read much higher with the FFT than swept: the
   signal's skirt, images, spurs (aliases of the shorter filter would show there) or not assigned (`fft_responses.py`).
   For that the FFT sweep runs once more with the LO on the other side, as `image_reject` does, and where an unknown
   image points to a signal elsewhere, two short sweeps (swept mode, LO on either side) look for it there. Every
   response but the skirt is listed.
--rbw-khz sets the FFT's resolution bandwidth (default: automatic). The RF outputs are switched off at the end.
"""
from __future__ import annotations

import argparse
import math
import sys
import time
from pathlib import Path
from typing import List, Optional, Sequence, Tuple

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))        # zynq-ebaz/sw (or PYTHONPATH on the board)
sys.path.insert(0, str(Path(__file__).resolve().parent))

from fft_responses import IMAGE, SKIRT, SPUR, UNASSIGNED, Response, classify  # noqa: E402
from pl_channel_check import SPUR_DB, _mean_db, _median, _points  # noqa: E402
from sadiy import config  # noqa: E402
from sadiy.core.freqplan import build_opposite_sweep  # noqa: E402
from sadiy.core.sweep import FLAGS_UNRELIABLE  # noqa: E402
from sadiy_ebaz.fft_plan import plan_fft  # noqa: E402
from sadiy_ebaz.offload_sweep import FFT_WINDOW_HZ  # noqa: E402

STEP_HZ = 10e3                                                       # point spacing of part 1
OFFSETS_HZ = (-1.4e6, -0.7e6, 0.0, 0.7e6, 1.4e6)                     # signal from the LO setting, rounded to bins
SPANS = ((4e6, 401), (10e6, 1001), (100e6, 4001))                    # (span, points) of part 2
KINDS = (SKIRT, IMAGE, SPUR, UNASSIGNED)
SIDE_DB = 3.0                          # the signal may differ this much between the LO sides, else they do not compare


def _measure(engine, points, atten_db: float, fft: bool, sweeps: int) -> dict:
    """Mean level per point and mean time of `sweeps` sweeps; the first one, which uploads the table, is not counted."""
    offload = engine.offload
    offload.fft_on = fft
    engine.run(points, atten_db)
    if fft and offload.last_fft is None:
        raise RuntimeError("the sweep did not run in FFT mode (point spacing too wide?)")
    results, unlocked, over, pl, read, bad = [], 0, 0, 0.0, 0.0, [False] * len(points)
    t0 = time.perf_counter()
    for _ in range(sweeps):
        results.append(list(engine.run(points, atten_db)))
        unlocked += engine.last_stats.unlocked
        over += engine.last_stats.overrange
        bad = [x or bool(flag & FLAGS_UNRELIABLE) for x, flag in zip(bad, engine.last_flags.tolist())]
        pl += offload.offload.last_sweep_s                           # of the last table of the sweep
        read += offload.offload.last_read_s
    seconds = (time.perf_counter() - t0) / sweeps
    return {"levels": [_mean_db(column) for column in zip(*results)], "seconds": seconds, "bad": bad,
            "unlocked": unlocked, "overrange": over, "pl": pl / sweeps, "read": read / sweeps,
            "tables": offload.chunks, "plan": offload.last_fft,
            "settings": len(offload.last_fft.centres) if fft else None}


def check_offsets(engine, cfg, f_hz: float, atten_db: float, sweeps: int) -> List[dict]:
    if_hz = engine.offload.if_hz
    fs_hz = engine.offload.fs_hz
    probe = plan_fft(_points(cfg, f_hz, 10e6, int(10e6 / STEP_HZ) + 1), if_hz, fs_hz, FFT_WINDOW_HZ,
                     width_hz=engine.offload.fft_rbw_hz or None)
    mid, df = probe.centres[0], probe.df_hz                          # the LO setting's point, from the sweep's start
    n = 2 * mid + 1
    rows = []
    for offset, half in [(o, 0.0) for o in OFFSETS_HZ] + [(0.7e6, 0.5)]:
        d = (round(offset / df) + half) * df
        points = _points(cfg, f_hz - d - mid * STEP_HZ, (n - 1) * STEP_HZ, n)
        swept = _measure(engine, points, atten_db, False, sweeps)
        fft = _measure(engine, points, atten_db, True, sweeps)
        if fft["settings"] != 1:
            raise RuntimeError("part 1 expects one LO setting per sweep")
        signal = min(range(n), key=lambda k: abs(points[k].f_rf_hz - f_hz))
        near = range(max(0, signal - 5), min(n, signal + 6))         # the source may be a little off
        rows.append({"offset_hz": d, "half": half, "swept": max(swept["levels"][k] for k in near),
                     "fft": max(fft["levels"][k] for k in near),
                     "unlocked": swept["unlocked"] + fft["unlocked"],
                     "overrange": swept["overrange"] + fft["overrange"]})
    return rows


def _opposite(engine, cfg, points, atten_db: float, fft: bool, sweeps: int) -> List[Optional[float]]:
    """A sweep with the LO on the other side: level per point, None where that LO is out of range or a reading
    was unlocked or over range (`run_rejecting` keeps only the lower reading; here both are needed)."""
    rf = cfg["rf"]
    other, have = build_opposite_sweep(points, rf["if_hz"], rf["injection"], cfg["synth"]["pfd_hz"])
    if len(other) < 2:
        return [None] * len(points)
    got = _measure(engine, other, atten_db, fft, sweeps)
    values = iter(None if bad else level for level, bad in zip(got["levels"], got["bad"]))
    return [next(values) if h else None for h in have]


def _responses(engine, cfg, points, fft: dict, candidates: List[int], signal: int, atten_db: float,
               sweeps: int) -> Tuple[List[Response], Optional[float]]:
    """What the candidates are, and the signal's level with the LO on the other side."""
    if not candidates:
        return [], None
    plan, levels = fft["plan"], fft["levels"]
    step = points[1].f_rf_hz - points[0].f_rf_hz
    other = _opposite(engine, cfg, points, atten_db, True, sweeps)
    signal_other = max((x for x in other[max(0, signal - 1):signal + 2] if x is not None), default=None)
    note = "no usable reading with the LO on the other side"
    if signal_other is None or abs(signal_other - levels[signal]) > SIDE_DB:
        other, note = [None] * len(points), "the LO sides cannot be compared, the signal itself reads differently"
    reach = math.ceil(max(step, plan.df_hz) / step)                  # points a tone can be off its predicted place

    def verify(f_hz: float):
        n = 2 * (reach + 10) + 1
        start = f_hz - (n // 2) * step
        rf = cfg["rf"]
        if start < rf["rf_min_hz"] or start + (n - 1) * step > rf["rf_max_hz"]:
            return None, "that is outside the frequency range"
        there = _points(cfg, start, (n - 1) * step, n)
        # swept, so that a spur of the FFT mode is not taken for a signal, and the lower reading of the two LO sides, so
        # that an image is not
        main = _measure(engine, there, atten_db, False, sweeps)
        second = _opposite(engine, cfg, there, atten_db, False, sweeps)
        both = [(min(a, b), k) for k, (a, bad, b) in enumerate(zip(main["levels"], main["bad"], second))
                if abs(k - n // 2) <= reach and not bad and b is not None]
        if not both:
            return None, "no usable reading there with both LO sides"
        level, k = max(both)
        return (there[k].f_rf_hz, level), ""

    lo_hz = [points[c].f_lo_hz for c in plan.centres]
    found = classify([p.f_rf_hz for p in points], [lo_hz[e] for e in plan.entry_of], levels, other, candidates, signal,
                     df_hz=plan.df_hz, step_hz=step, verify=verify, other_note=note)
    return found, signal_other


def check_sweeps(engine, cfg, f_hz: float, atten_db: float, sweeps: int, spans: Sequence = SPANS) -> List[dict]:
    rows = []
    for span, n in spans:
        points = _points(cfg, f_hz - span / 2.0, span, n)
        swept = _measure(engine, points, atten_db, False, sweeps)
        fft = _measure(engine, points, atten_db, True, sweeps)
        a, b = swept["levels"], fft["levels"]
        signal = min(range(n), key=lambda k: abs(points[k].f_rf_hz - f_hz))
        near = range(max(0, signal - 20), min(n, signal + 21))
        floor_a, floor_b = _median(a), _median(b)
        higher = [k for k in range(n) if b[k] > a[k] + SPUR_DB and b[k] > floor_b + SPUR_DB]
        found, other_side = _responses(engine, cfg, points, fft, higher, max(near, key=lambda k: b[k]), atten_db,
                                       sweeps)
        rows.append({"span_hz": span, "points": n, "settings": fft["settings"], "swept_s": swept["seconds"],
                     "fft_s": fft["seconds"], "pl": fft["pl"], "read": fft["read"], "tables": fft["tables"],
                     "unlocked": (swept["unlocked"], fft["unlocked"]),
                     "overrange": (swept["overrange"], fft["overrange"]),
                     "signal": (max(a[k] for k in near), max(b[k] for k in near)), "floor": (floor_a, floor_b),
                     "higher": len(higher), "signal_other": other_side,
                     "counts": {kind: sum(len(r.points) for r in found if r.kind == kind) for kind in KINDS},
                     "responses": [(r, points[r.point].f_rf_hz, b[r.point], a[r.point]) for r in found]})
    return rows


def describe(r: Response, f_hz: float, fft_dbm: float, swept_dbm: float) -> str:
    text = f"{f_hz / 1e6:.3f} MHz, {fft_dbm:.1f} dBm (swept {swept_dbm:.1f} dBm), {len(r.points)} points"
    note = f" ({r.note})" if r.note else ""
    if r.kind == IMAGE:
        source = "the signal" if r.known else f"a signal at {r.source_hz / 1e6:.3f} MHz, {r.source_dbm:.1f} dBm"
        return f"image of {source}: {text}{note}"
    if r.kind == SPUR:
        return f"SPUR: {text}, also there with the LO on the other side"
    return f"NOT ASSIGNED: {text}; as an image it would come from {r.source_hz / 1e6:.3f} MHz{note}"


def report(offsets: Sequence[dict], sweeps: Sequence[dict], out=print) -> None:
    out("1. signal from the LO setting     swept          FFT        difference")
    for r in offsets:
        notes = "".join(f"  {r[k]} {k}" for k in ("unlocked", "overrange") if r[k])
        label = " (+ half a bin)" if r["half"] else ""
        out(f"   {r['offset_hz'] / 1e3:+9.1f} kHz{label:15s} {r['swept']:8.2f} dBm {r['fft']:8.2f} dBm "
            f"{r['fft'] - r['swept']:+8.2f} dB{notes}")
    out("2.    span  points  LO   time swept -> FFT (ms)  PL / read (ms)  signal swept / FFT (dBm)  floor swept / FFT  "
        "skirt / image / spur / not assigned (points)  unlocked  over-range")
    for r in sweeps:
        more = f", {r['tables']} tables (PL / read of the last)" if r["tables"] > 1 else ""
        out(f"  {r['span_hz'] / 1e6:4.0f} MHz {r['points']:6d} {r['settings']:3d}   {r['swept_s'] * 1e3:8.1f} -> "
            f"{r['fft_s'] * 1e3:6.1f}        {r['pl'] * 1e3:5.1f} / {r['read'] * 1e3:5.1f}     "
            f"{r['signal'][0]:8.2f} / {r['signal'][1]:7.2f}      {r['floor'][0]:7.1f} / {r['floor'][1]:6.1f}    "
            f"{' / '.join(str(r['counts'][kind]) for kind in KINDS):>20s}                          "
            f"{r['unlocked'][0]} / {r['unlocked'][1]}       {r['overrange'][0]} / {r['overrange'][1]}{more}")
        for response, f_hz, fft_dbm, swept_dbm in r["responses"]:
            if response.kind != SKIRT:
                out(f"        {describe(response, f_hz, fft_dbm, swept_dbm)}")


def run_check(engine, cfg, *, f_hz: float, atten_db: float = 0.0, sweeps: int = 5, out=print,
              spans: Sequence = SPANS, rbw_hz: float = 0.0) -> int:
    offload = engine.offload
    if not getattr(getattr(offload, "offload", None), "has_fft", False) or not hasattr(offload, "fft_on"):
        out('needs [platform] detector = "ad9226" and a bitstream with the FFT mode (map 2.4, ./fpga.sh --force)')
        return 1
    before = offload.fft_on, offload.fft_rbw_hz
    try:
        offload.fft_rbw_hz = float(rbw_hz)
        offsets = check_offsets(engine, cfg, f_hz, atten_db, sweeps)
        whole = check_sweeps(engine, cfg, f_hz, atten_db, sweeps, spans)
    finally:
        offload.fft_on, offload.fft_rbw_hz = before
    out(f"signal {f_hz / 1e6:g} MHz, {engine.averages} averages / frames, attenuation {atten_db:g} dB, "
        f"{sweeps} sweeps each, FFT RBW {f'{rbw_hz / 1e3:g} kHz' if rbw_hz else 'automatic'}")
    report(offsets, whole, out)
    return 0


def main(argv: Optional[Sequence[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--mhz", type=float, required=True, help="frequency of the signal at the input")
    ap.add_argument("--atten", type=float, default=0.0, help="PE4302 attenuation in dB (default 0)")
    ap.add_argument("--sweeps", type=int, default=5, help="sweeps averaged per reading (default 5)")
    ap.add_argument("--rbw-khz", type=float, default=0.0, help="FFT resolution bandwidth (default 0 = automatic)")
    ap.add_argument("--config", help="TOML file merged over config/default.toml")
    args = ap.parse_args(argv)

    from sadiy_ebaz.platforms.ebaz_pl import build_engine

    cfg = config.load(args.config)
    engine = build_engine(cfg)
    try:
        return run_check(engine, cfg, f_hz=args.mhz * 1e6, atten_db=args.atten, sweeps=max(1, args.sweeps),
                         rbw_hz=args.rbw_khz * 1e3)
    finally:
        engine.safe_state()


if __name__ == "__main__":
    sys.exit(main())
