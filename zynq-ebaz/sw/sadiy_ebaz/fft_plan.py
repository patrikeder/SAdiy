"""Planner and level conversion of the FFT mode (task L6, register map 2.4). No hardware, no registers.

One measured table entry is one LO setting and returns `n_bins` result words: the power of the FFT bins around the IF,
in ascending IF frequency, word `n_bins // 2` at the IF itself (`FFT_BINS.first` = N - n_bins / 2). `plan_fft` decides
the frame length, the LO settings and which words belong to which point of the sweep; `FftPlan.levels` turns the words
of all entries into one level per point: the strongest bin within half a point spacing (the nearest bin where the bins
are wider apart than the points), corrected for the droop of the 3rd order CIC and, at a peak, for the Hann window's
loss of up to 1.42 dB when the tone lies between two bins (`scallop_corrected`).
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from functools import cached_property
from typing import Optional, Sequence, Tuple

import numpy as np

from .ifconst import AUTO_R_MAX, CIC3_WIDTH, FULL_SCALE_STREAM, GRID_TOL_HZ, MIN_LEVEL_DBM
from .ifpath import tone_power

FFT_R = 4                 # CIC decimation: over +-1.5 MHz the filter droops 0.6 dB and an alias onto the edge is -50 dB
LOGN_MIN, LOGN_MAX = 6, 12
HANN_WIDTH = 1.44         # 3 dB width of the Hann window in bins
IQ_GAIN = 16              # the filter outputs enter the FFT shifted left by 4
CLK_HZ = 100e6


def droop(offset_hz, r: int, fs_hz: float):
    """Amplitude of the 3rd order CIC at `offset_hz` from the IF, relative to the centre (number or array)."""
    d = np.asarray(offset_hz, dtype=float) / fs_hz
    num, den = np.sin(np.pi * d * r), r * np.sin(np.pi * d)
    ratio = np.where(den == 0.0, 1.0, num / np.where(den == 0.0, 1.0, den))
    return np.abs(ratio) ** 3


def compute_cycles(logn: int) -> int:
    """Clocks from the last sample of a frame to the end of its power sum: the transform, one butterfly per clock
    (map 2.6; 2 N logn before), and the N clocks of the power stage (`rtl-spec.md` 8g)."""
    n = 1 << logn
    return logn * (n // 2 + 5) + n


def scallop_corrected(p: np.ndarray) -> np.ndarray:
    """Bin powers (rows: entries) with every peak raised by the Hann window's loss for its distance from the tone.

    A peak is a bin at least as strong as both neighbours. For one sine the amplitude ratio of the stronger neighbour to
    the peak, r, gives the distance d = (2 r - 1) / (r + 1) bins, and the window passes (sinc(d) / (1 - d^2))^2 of its
    power (as in `capture.analyze`). d is kept within 0 .. 0.5, so no bin is raised by more than 1.42 dB. Bins that are
    not peaks, and the first and last bin of an entry, are left alone. Noise peaks are raised as well, a little.

    Only the peaks (about a third of the bins in noise) go through the root and the sine: over all bins those took most
    of the time of an FFT sweep's evaluation."""
    out = np.array(p, dtype=float, order="C")
    n = out.shape[-1]
    if n < 3:
        return out
    flat = out.reshape(-1)                              # a view: row after row
    peak = np.zeros(flat.shape, dtype=bool)
    peak[1:-1] = (flat[1:-1] >= flat[:-2]) & (flat[1:-1] >= flat[2:])
    peak[::n] = peak[n - 1::n] = False                  # the neighbours of an entry's end bins are another entry's
    k = np.flatnonzero(peak)
    k = k[flat[k] > 0.0]
    mid = flat[k]
    r = np.sqrt(np.maximum(flat[k - 1], flat[k + 1]) / mid)
    d = np.clip((2.0 * r - 1.0) / (r + 1.0), 0.0, 0.5)
    flat[k] = mid / (np.sinc(d) / (1.0 - d * d)) ** 2
    return out


def fft_logn(width_hz: float, r: int, fs_hz: float, logn_max: int = LOGN_MAX) -> int:
    """log2 of the frame length whose Hann 3 dB width comes closest to `width_hz`."""
    ideal = HANN_WIDTH * fs_hz / (r * width_hz)
    return max(LOGN_MIN, min(logn_max, int(round(math.log2(ideal)))))


def full_scale_power(r: int, shift: int, frames: int, hann: bool = True) -> float:
    """Result word value of a tone at ADC full scale, at a bin centre at the IF."""
    return tone_power(IQ_GAIN * FULL_SCALE_STREAM, r, shift) * max(1, frames) / (4.0 if hann else 1.0)


@dataclass(frozen=True, eq=False)
class FftPlan:
    r: int
    logn: int
    n_bins: int                   # result words of one entry
    side: int                     # +1: LO above the signal (ascending IF = descending RF)
    df_hz: float                  # bin spacing
    fs_hz: float
    centres: Tuple[int, ...]      # per entry: the point whose LO setting it uses
    entry_of: np.ndarray          # per point: the entry it is read from
    start: np.ndarray             # per point: its words, [start, stop) of all words in ascending RF per entry
    stop: np.ndarray

    @property
    def first_bin(self) -> int:
        return (1 << self.logn) - self.n_bins // 2

    @property
    def width_hz(self) -> float:
        return HANN_WIDTH * self.df_hz

    @property
    def words(self) -> int:
        return len(self.centres) * self.n_bins

    def offsets_hz(self) -> np.ndarray:
        """RF offset from the centre point of the words of one entry, in ascending RF."""
        return (np.arange(self.n_bins) - self.n_bins // 2 + (1 if self.side > 0 else 0)) * self.df_hz

    def entry_seconds(self, frames: int, skip: int, wait_s: float = 0.0) -> float:
        """Time of one entry: waits, filter fill, frames (load and compute), unload."""
        n = 1 << self.logn
        frame = n * self.r / self.fs_hz + compute_cycles(self.logn) / CLK_HZ
        return wait_s + skip * self.r / self.fs_hz + max(1, frames) * frame + self.n_bins / CLK_HZ

    @cached_property
    def _droop_power(self) -> np.ndarray:
        """The filter's power droop over the words of one entry, in ascending RF."""
        return droop(self.offsets_hz(), self.r, self.fs_hz) ** 2

    def levels(self, power: np.ndarray, full_power: float, full_scale_dbm: float, first_entry: int = 0) -> np.ndarray:
        """`power`: the decoded values of the words of whole entries, from `first_entry` on, in the order the core stored
        them (all entries, or those of one table). dBm for each point read from these entries."""
        p = np.asarray(power, dtype=float).reshape(-1, self.n_bins)
        if self.side > 0:
            p = p[:, ::-1]
        first, stop = np.searchsorted(self.entry_of, (first_entry, first_entry + len(p)))      # in ascending order
        base = first_entry * self.n_bins
        p = scallop_corrected(p / self._droop_power).ravel()
        # maximum of every [start, stop): the odd results of reduceat are the gaps and are dropped. reduceat takes the
        # platform's index type only: int64 is refused on the 32-bit board
        pairs = np.stack((self.start[first:stop] - base, self.stop[first:stop] - base), axis=1).ravel().astype(np.intp)
        peak = np.maximum.reduceat(np.append(p, 0.0), pairs)[::2]
        with np.errstate(divide="ignore"):
            dbfs = 10.0 * np.log10(peak / full_power)
        return np.maximum(MIN_LEVEL_DBM, dbfs + full_scale_dbm)

    def per_point(self, flags: Sequence[bool]) -> np.ndarray:
        """One flag per word (all words of an entry carry the same) -> one per point."""
        first = np.asarray(flags, dtype=bool)[::self.n_bins]
        return first[self.entry_of]


def plan_fft(points: Sequence, if_hz: float, fs_hz: float, window_hz: float, *, r: int = FFT_R,
             logn_max: int = LOGN_MAX, width_hz: Optional[float] = None) -> Optional[FftPlan]:
    """Plan for a sweep, or None where the FFT mode cannot serve it: fewer than two points, not ascending in RF,
    spacing wider than the window (+-`window_hz` around the IF) or points not all at LO = RF + side * `if_hz`.

    `width_hz` is the wanted resolution bandwidth; default: the point spacing, but not below the narrowest filter of
    the swept mode."""
    n = len(points)
    if n < 2 or window_hz <= 0:
        return None
    side = 1 if points[0].f_lo_hz >= points[0].f_rf_hz else -1
    if any(abs(side * (p.f_lo_hz - p.f_rf_hz) - if_hz) > GRID_TOL_HZ for p in points):
        return None
    f = np.array([p.f_rf_hz for p in points], dtype=float)
    diffs = np.diff(f)
    if diffs.min() <= 0:
        return None
    step = float(np.sort(diffs)[len(diffs) // 2])
    if step > window_hz:
        return None
    if width_hz is None:
        width_hz = max(step, CIC3_WIDTH * fs_hz / AUTO_R_MAX)
    logn = fft_logn(width_hz, r, fs_hz, min(logn_max, LOGN_MAX))
    df = fs_hz / (r * (1 << logn))
    n_bins = min(1 << logn, 2 * int(window_hz / df))
    # how far from its centre point an entry reaches: one bin less than half, as the words sit one bin off centre
    reach = (n_bins // 2 - 1) * df - step / 2.0
    if reach < 0:
        return None
    centres, entry_of, centre_f = [], np.zeros(n, dtype=np.intp), np.zeros(n)
    first = 0
    while first < n:
        mid = int(np.searchsorted(f, f[first] + reach, side="right")) - 1
        stop = int(np.searchsorted(f, f[mid] + reach, side="right"))
        entry_of[first:stop], centre_f[first:stop] = len(centres), f[mid]
        centres.append(mid)
        first = stop
    low = 1 if side > 0 else 0
    offsets = (np.arange(n_bins) - n_bins // 2 + low) * df
    x = f - centre_f
    lo = np.searchsorted(offsets, x - step / 2.0, side="left")
    hi = np.searchsorted(offsets, x + step / 2.0, side="left")
    nearest = np.clip(np.rint(x / df).astype(np.intp) + n_bins // 2 - low, 0, n_bins - 1)
    empty = hi <= lo
    lo, hi = np.where(empty, nearest, lo), np.where(empty, nearest + 1, hi)
    base = entry_of * n_bins
    return FftPlan(r, logn, n_bins, side, df, float(fs_hz), tuple(centres), entry_of, base + lo, base + hi)
