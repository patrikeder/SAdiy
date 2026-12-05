#!/usr/bin/env python3
"""Read raw ADC samples from the PL's capture buffer (register map 2.2). Runs ON the EBAZ4205 as root with sweepd
stopped:

  cd ~/sadiy && ./stop.sh; ./fpga.sh && . ./env.sh && sudo env PYTHONPATH="$PYTHONPATH" \\
      python3 zynq-ebaz/sw/tools/pl_capture.py --ramp                  # the test ramp, checked sample for sample
  ... python3 zynq-ebaz/sw/tools/pl_capture.py                         # the ADC pins as they are (LO off)
  ... python3 zynq-ebaz/sw/tools/pl_capture.py --rf-mhz 100            # LO tuned so that 100 MHz lands on the IF

It prints a short report and saves the samples as captures/adc-<time>.npz (--out for another name); look at them on the
PC with `python zynq-ebaz/sw/pc/show_capture.py <file>` after copying the file. With --rf-mhz the RF outputs are
switched off again at the end.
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
from sadiy_ebaz import capture, dspref  # noqa: E402

SRC_RAMP, SRC_PINS = 1, 2
RAMP_TOP = 0x7FF            # capture word of ramp code 4095: the one with over-range


def ramp_errors(words: Sequence[int], shown: int = 5) -> List[str]:
    """What is wrong with a capture of the engine's test ramp; empty when every sample follows the one before it and
    the over-range bit is set exactly on the top code."""
    errors = []
    for k, w in enumerate(words):
        value, ovr = w & 0xFFF, bool(w >> 12 & 1)
        if k and value != ((words[k - 1] & 0xFFF) + 1) & 0xFFF:
            errors.append(f"sample {k}: 0x{value:03X} after 0x{words[k - 1] & 0xFFF:03X}")
        if ovr != (value == RAMP_TOP):
            errors.append(f"sample {k}: over-range {int(ovr)} at 0x{value:03X}")
    return errors if len(errors) <= shown else errors[:shown] + [f"... {len(errors)} errors in all"]


def check_ramp(offload, *, div: int, out=print) -> int:
    before = offload.front_end_state()
    try:
        offload.configure_fe(src=SRC_RAMP, div=div, tg_mode=0)
        words = offload.capture()
    finally:
        offload.restore_front_end(before)
    errors = ramp_errors(words)
    out(f"ramp: {len(words)} samples, " + ("all in order" if not errors else "WRONG"))
    for e in errors:
        out("  " + e)
    return 1 if errors else 0


def take(offload, *, fs_hz: float, full_scale_dbm: float, path, note: str, out=print) -> Path:
    """Capture what the front end delivers now, report it and save it."""
    samples, ovr = dspref.capture_decode(offload.capture())
    for line in capture.analyze(samples, ovr, fs_hz, full_scale_dbm).lines():
        out(line)
    path = capture.save(path, samples, ovr, fs_hz, full_scale_dbm, note)
    out(f"saved {path}")
    return path


def main(argv: Optional[Sequence[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--ramp", action="store_true", help="capture the engine's test ramp and check it")
    ap.add_argument("--rf-mhz", type=float, help="tune the LO so that this RF frequency lands on the IF")
    ap.add_argument("--atten", type=float, default=0.0, help="PE4302 attenuation in dB with --rf-mhz (default 0)")
    ap.add_argument("--out", help="capture file (default captures/adc-<date>-<time>.npz)")
    ap.add_argument("--config", help="TOML file merged over config/default.toml")
    args = ap.parse_args(argv)

    from sadiy_ebaz.devmem import DEFAULT_BASE, DevMemRegs
    from sadiy_ebaz.reg_offload import RegOffload

    cfg = config.load(args.config)
    adc = cfg.get("ad9226", {})
    div, phase = int(adc.get("div", 2)), int(adc.get("phase", 1))
    full_scale = float(adc.get("full_scale_dbm", 24.0))
    path = args.out or Path("captures") / time.strftime("adc-%Y%m%d-%H%M%S.npz")

    engine = regs = None
    try:
        if args.rf_mhz is not None:
            from sadiy_ebaz.platforms.ebaz_pl import build_engine

            engine = build_engine(cfg)                      # tunes: one point, then the LO stays there
            offload = getattr(engine.offload, "offload", None)
            if offload is None or not hasattr(engine.offload, "fs_hz"):
                print('--rf-mhz needs [platform] detector = "ad9226"', file=sys.stderr)
                return 1
        else:
            regs = DevMemRegs(int(cfg.get("platform", {}).get("base", DEFAULT_BASE)))
            offload = RegOffload(regs.read, regs.write)
        if not offload.has_capture:
            print("no capture buffer in this bitstream (register map 2.2): ./fpga.sh --force after a deploy",
                  file=sys.stderr)
            return 1
        if args.ramp:
            return check_ramp(offload, div=div)
        fs_hz = offload.clk_hz / div
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        if engine is not None:
            f_rf, rf = args.rf_mhz * 1e6, cfg["rf"]
            points = build_sweep(f_rf, f_rf, 1, rf["if_hz"], rf["injection"], cfg["synth"]["pfd_hz"])
            level = engine.run(points, args.atten)[0]
            # the sweep reads at the analyzer input, the capture below at the ADC input
            at_adc = level + float(adc.get("chain_gain_db", 0.0)) - args.atten
            print(f"LO tuned for {args.rf_mhz:g} MHz, attenuation {args.atten:g} dB; swept reading {level:.1f} dBm at the "
                  f"analyzer input ({at_adc:.1f} dBm at the ADC input)")
            take(offload, fs_hz=fs_hz, full_scale_dbm=full_scale, path=path,
                 note=f"RF {args.rf_mhz:g} MHz, attenuation {args.atten:g} dB, LO tuned")
        else:
            before = offload.front_end_state()
            try:
                offload.configure_fe(src=SRC_PINS, div=div, phase=phase)
                take(offload, fs_hz=fs_hz, full_scale_dbm=full_scale, path=path, note="ADC pins, LO not tuned")
            finally:
                offload.restore_front_end(before)
        return 0
    except (RuntimeError, TimeoutError) as exc:
        print(f"pl_capture: {exc}", file=sys.stderr)
        return 1
    finally:
        if engine is not None:
            engine.safe_state()
        if regs is not None:
            regs.close()


if __name__ == "__main__":
    sys.exit(main())
