#!/usr/bin/env python3
"""Show a raw ADC capture (.npz made by sadiy_ebaz.capture) on the PC: the report as text, spectrum and samples as plots.

  python zynq-ebaz/sw/pc/show_capture.py <file.npz> [--no-plot]
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Optional, Sequence

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "zynq-ebaz" / "sw")]

import numpy as np  # noqa: E402

from sadiy_ebaz import capture  # noqa: E402

SHOWN_SAMPLES = 2000


def main(argv: Optional[Sequence[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("file", help="capture file (.npz)")
    ap.add_argument("--no-plot", action="store_true", help="only print the report")
    args = ap.parse_args(argv)

    try:
        c = capture.load(args.file)
    except (OSError, ValueError, KeyError) as exc:
        print(f"{args.file}: not a capture file ({exc})", file=sys.stderr)
        return 2
    report = capture.analyze(c["samples"], c["ovr"], c["fs_hz"], c["full_scale_dbm"])
    if c["note"]:
        print(c["note"])
    print("\n".join(report.lines()))
    if args.no_plot:
        return 0

    import pyqtgraph as pg

    app = pg.mkQApp("SAdiy capture")
    win = pg.GraphicsLayoutWidget(title=f"SAdiy capture {Path(args.file).name}")
    freqs, dbm = capture.spectrum(c["samples"], c["fs_hz"], c["full_scale_dbm"])
    p = win.addPlot(row=0, col=0, title="Spectrum (Hann), dBm at the ADC input")
    p.setLabel("bottom", "Frequency", units="Hz")
    p.showGrid(x=True, y=True)
    p.plot(freqs, dbm, pen="y")
    n = min(SHOWN_SAMPLES, len(c["samples"]))
    q = win.addPlot(row=1, col=0, title=f"First {n} samples (16 bit stream)")
    q.setLabel("bottom", "Time", units="s")
    q.showGrid(x=True, y=True)
    q.plot(np.arange(n) / c["fs_hz"], np.asarray(c["samples"][:n], dtype=float), pen="c")
    win.resize(1100, 700)
    win.show()
    app.exec()
    return 0


if __name__ == "__main__":
    sys.exit(main())
