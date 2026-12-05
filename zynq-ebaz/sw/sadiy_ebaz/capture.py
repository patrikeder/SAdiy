"""Raw ADC samples of a capture: file, spectrum and a short report. No register access here (the capture buffer is not
in the bitstream yet); the samples are stream samples as `dspref.capture_decode` returns them: signed 16 bit, full scale
+-32768, with an over-range flag each.

Level convention, as in the swept mode: a sine whose peak is full scale reads `full_scale_dbm` (`[ad9226]`, dBm at the
ADC module input).
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from pathlib import Path
from typing import Sequence, Tuple

import numpy as np

FULL_SCALE = 32768.0
STREAM_MAX_12 = 32752        # the largest left-justified 12-bit sample
FLOOR_DB = -200.0


@dataclass(frozen=True)
class Report:
    n: int
    fs_hz: float
    mean: float              # sample units
    minimum: int
    maximum: int
    at_limit: int            # samples at the most positive or most negative 12-bit code
    overrange: int           # samples with the ADC's over-range bit
    rms_dbm: float           # of all of it without the mean, as the sine level of the same rms
    peak_hz: float           # strongest line of the spectrum (DC left out)
    peak_dbm: float

    def lines(self) -> Sequence[str]:
        return [f"{self.n} samples at {self.fs_hz / 1e6:g} MS/s ({self.n / self.fs_hz * 1e6:.0f} us)",
                f"codes (16 bit stream) min {self.minimum}, max {self.maximum}, mean {self.mean:.1f}",
                f"at the code limits {self.at_limit}, over-range bit {self.overrange}",
                f"strongest line {self.peak_hz / 1e6:.4f} MHz at {self.peak_dbm:.1f} dBm (ADC input)",
                f"rms without DC {self.rms_dbm:.1f} dBm"]


def _db(power_ratio: np.ndarray) -> np.ndarray:
    return 10.0 * np.log10(np.maximum(power_ratio, 10.0 ** (FLOOR_DB / 10.0)))


def spectrum(samples: Sequence[int], fs_hz: float, full_scale_dbm: float) -> Tuple[np.ndarray, np.ndarray]:
    """(frequencies 0 .. fs / 2, level in dBm) with a Hann window: a sine in a bin centre reads its level."""
    x = np.asarray(samples, dtype=np.float64)
    if x.size < 16:
        raise ValueError("a capture needs at least 16 samples")
    w = np.hanning(x.size + 1)[:-1]                 # periodic Hann
    amplitude = np.abs(np.fft.rfft((x - x.mean()) * w)) * 2.0 / w.sum()
    return np.fft.rfftfreq(x.size, 1.0 / fs_hz), _db((amplitude / FULL_SCALE) ** 2) + full_scale_dbm


def analyze(samples: Sequence[int], ovr: Sequence[bool], fs_hz: float, full_scale_dbm: float) -> Report:
    x = np.asarray(samples, dtype=np.float64)
    freqs, dbm = spectrum(samples, fs_hz, full_scale_dbm)
    k = 2 + int(np.argmax(dbm[2:]))                 # bins 0 and 1 hold what is left of DC under the window
    # between two bins, exact for one sine under a Hann window: from the ratio of the two largest lines
    side = 1 if k + 1 < dbm.size and dbm[k + 1] >= dbm[k - 1] else -1
    ratio = 10.0 ** ((dbm[k + side] - dbm[k]) / 20.0)
    d = min(max((2.0 * ratio - 1.0) / (ratio + 1.0), 0.0), 0.5)          # distance from bin k in bins
    scallop = 1.0 if d < 1e-9 else math.sin(math.pi * d) / (math.pi * d * (1.0 - d * d))
    delta, peak = side * d, dbm[k] - 20.0 * math.log10(scallop)
    ac = x - x.mean()
    return Report(
        n=x.size, fs_hz=float(fs_hz), mean=float(x.mean()), minimum=int(x.min()), maximum=int(x.max()),
        at_limit=int(np.count_nonzero((x >= STREAM_MAX_12) | (x <= -FULL_SCALE))),
        overrange=int(np.count_nonzero(np.asarray(ovr, dtype=bool))),
        rms_dbm=float(_db(np.asarray(2.0 * np.mean(ac ** 2) / FULL_SCALE ** 2)) + full_scale_dbm),
        peak_hz=float((k + delta) * fs_hz / x.size), peak_dbm=float(peak))


def save(path, samples: Sequence[int], ovr: Sequence[bool], fs_hz: float, full_scale_dbm: float, note: str = "") -> Path:
    """One capture as a compressed .npz (the suffix is added when missing)."""
    path = Path(path)
    if path.suffix != ".npz":
        path = path.with_name(path.name + ".npz")
    np.savez_compressed(path, samples=np.asarray(samples, dtype=np.int16), ovr=np.asarray(ovr, dtype=bool),
                        fs_hz=float(fs_hz), full_scale_dbm=float(full_scale_dbm), note=str(note))
    return path


def load(path) -> dict:
    with np.load(Path(path), allow_pickle=False) as f:
        return {"samples": f["samples"], "ovr": f["ovr"], "fs_hz": float(f["fs_hz"]),
                "full_scale_dbm": float(f["full_scale_dbm"]), "note": str(f["note"])}
