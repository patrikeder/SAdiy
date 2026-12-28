"""Adapter between `SweepEngine` (seam 1) and a `SweepOffload`: builds and uploads the table, runs it, converts
the sums to volts. Provides the `run_points` call the engine uses when it has an offload."""
from __future__ import annotations

import logging
import math
from dataclasses import dataclass, replace
from typing import Callable, List, Optional, Sequence, Tuple

import numpy as np

from sadiy.core.freqplan import SweepPoint
from sadiy.drivers.pe4302 import DEFAULT_WEIGHTS_DB, STEP_DB

from . import ifpath
from .fft_plan import FFT_R, FftPlan, full_scale_power, plan_fft
from .ifconst import AUTO_R_MAX, CIC3_WIDTH, FULL_SCALE_STREAM, GRID_TOL_HZ, MIN_LEVEL_DBM
from .platform import SweepOffload, TableEntry, att_pins_for, point_words, table_from_words

log = logging.getLogger("sadiy.ebaz_pl")
DEFAULT_STEPS = tuple(int(round(w / STEP_DB)) for w in DEFAULT_WEIGHTS_DB)


@dataclass(frozen=True)
class PointGroups:
    """Points measured at one LO setting each (register map 2.1): the LO stays, the NCO follows the points.
    `groups` are (first, stop) point index pairs, in order, no gaps. Every group starts at the IF `if0_hz` and
    moves by `step_hz` per point; its LO is `first point + side * if0_hz` (side +1: LO above the signal)."""

    groups: Tuple[Tuple[int, int], ...]
    size: int                     # points of a full group
    side: int
    if0_hz: float
    step_hz: float

    def lo_hz(self, f_first_rf_hz: float) -> float:
        return f_first_rf_hz + self.side * self.if0_hz


def group_points(points: Sequence, if_hz: float, window_hz: float,
                 max_size: Optional[int] = None) -> Optional[PointGroups]:
    """Groups of points whose IF stays within `if_hz` +- `window_hz`, with the LO at the centre of a full group.
    A group ends where the spacing differs from the sweep's. None = nothing to group (one point per LO setting):
    window 0, spacing wider than the window, or points that are not all at LO = RF + side * `if_hz`."""
    n = len(points)
    if n < 2 or window_hz <= 0:
        return None
    side = 1 if points[0].f_lo_hz >= points[0].f_rf_hz else -1
    if any(abs(side * (p.f_lo_hz - p.f_rf_hz) - if_hz) > GRID_TOL_HZ for p in points):
        return None
    diffs = [b.f_rf_hz - a.f_rf_hz for a, b in zip(points, points[1:])]
    step = sorted(diffs, key=abs)[len(diffs) // 2]          # the sweep's spacing, not one of the gaps
    size = n if step == 0 else min(n, int(2.0 * window_hz / abs(step) + 1e-9) + 1)
    if max_size is not None:
        size = min(size, max_size)
    if size < 2:
        return None
    groups, first = [], 0
    while first < n:
        stop = first + 1
        while stop < n and stop - first < size and abs(diffs[stop - 1] - step) <= GRID_TOL_HZ:
            stop += 1
        groups.append((first, stop))
        first = stop
    if len(groups) == n:
        return None
    return PointGroups(tuple(groups), size, side, if_hz + side * (size - 1) * step / 2.0, -side * step)


def plan_chunks(words_per_point: Sequence[Sequence[int]], max_entries: Optional[int], max_points: Optional[int],
                *, full: bool = False, sizes: Optional[Sequence[int]] = None,
                per_entry: int = 1) -> List[Tuple[int, int]]:
    """Split a sweep into runs that each fit the core: (first, stop) point index pairs, in order, no gaps.

    A run is a table of whole points. Its first point carries every register word (the table of a run does not
    know what the previous run sent), the others only the changed ones, as in `table_from_words`. A run holds at
    most `max_entries` entries and `max_points` points (None = no limit). Raises ValueError when one point alone
    does not fit.

    With `sizes`, `words_per_point[k]` are the words of the group k of `sizes[k]` measured entries (one LO setting,
    one more table entry per further one): a group is not split, and the pairs are group indices. `per_entry` result
    words are stored by every measured entry (parallel channels); `max_points` limits the result words."""
    chunks: List[Tuple[int, int]] = []
    start, entries, last, points = 0, 0, {}, 0
    for k, words in enumerate(words_per_point):
        size = 1 if sizes is None else sizes[k]
        for attempt in (0, 1):
            seen = dict(last)
            n = size - 1
            for word in words:
                reg = word & 7
                if full or reg == 0 or seen.get(reg) != word:
                    seen[reg] = word
                    n += 1
            fits = (max_entries is None or entries + n <= max_entries) and \
                   (max_points is None or points + size * per_entry <= max_points)
            if fits:
                last, entries, points = seen, entries + n, points + size * per_entry
                break
            if attempt or k == start:       # a new run would not help: this point alone is too big
                raise ValueError(f"point {k} needs {n} table entries, the core holds {max_entries}")
            chunks.append((start, k))
            start, entries, last, points = k, 0, {}, 0
    if words_per_point:
        chunks.append((start, len(words_per_point)))
    return chunks


class OffloadSweep:
    """`atten_steps` are the stage weights in 0.5 dB units (as in `drivers/pe4302.py`), `active_high` the
    pin polarity. `atten` is the PS-side PE4302 driver; it is only used by `safe_state()` (see there)."""

    def __init__(self, offload: SweepOffload, synth, atten_steps: Sequence[int] = DEFAULT_STEPS,
                 active_high: bool = True, *, atten=None, full: bool = False, skip_lock: bool = False) -> None:
        self.offload = offload
        self.synth = synth
        self.steps = tuple(atten_steps)
        self.active_high = active_high
        self.atten = atten
        self.full = full
        self.skip_lock = skip_lock
        self.uploads = 0                 # how often a table was sent (for tests and logging)
        self._key: Optional[tuple] = None          # the table of the whole sweep is the one in the core
        self._plan_key: Optional[tuple] = None
        # per run of the sweep: (result words, table, indices of the words that are points; None = all of them)
        self._plan: List[Tuple[int, List[TableEntry], Optional[List[int]]]] = []
        self.chunks = 0                            # runs of the last sweep (1 = the sweep fitted the core)

    def code_for(self, db: float) -> int:
        """Attenuation in 0.5 dB steps, clamped like `PE4302.code_for`."""
        return max(0, min(sum(self.steps), int(db / STEP_DB + 0.5)))

    def _table_key(self, points, att_pins: int) -> tuple:
        s = self.synth
        return (list(points), att_pins, s.outputs, getattr(s, "cp_index", None), getattr(s, "low_spur", None),
                getattr(s, "band_select_div", None), getattr(s, "mod_max", None), self.full, self.skip_lock)

    def _build_plan(self, points: Sequence, att_pins: int) -> list:
        words = point_words(points, self.synth)
        chunks = plan_chunks(words, getattr(self.offload, "max_entries", None),
                             getattr(self.offload, "max_points", None), full=self.full)
        return [(stop - first, table_from_words(words[first:stop], att_pins, full=self.full, skip_lock=self.skip_lock),
                 None) for first, stop in chunks]

    def run_points(self, points: Sequence, atten_db: float, n_avg: int) -> Tuple[List[float], List[bool], float]:
        """Returns (volts per point, unlocked per point, attenuation set in dB). A sweep that does not fit the
        core's table or result memory runs as several tables in a row (`chunks`); the caller sees one sweep. A sweep
        that fits uploads its table only when points, attenuation, output state or synth settings changed since the
        last upload; a chunked sweep uploads every table at every sweep (the core holds only the last one)."""
        code = self.code_for(atten_db)
        pins = att_pins_for(code, self.steps, self.active_high)
        key = self._table_key(points, pins)
        if getattr(self.offload, "table_dirty", False):     # single SPI words / detector reads used the table
            self._key = None
        if key != self._plan_key:
            self._plan_key, self._key = None, None
            self._plan = self._build_plan(points, pins)
            self._plan_key = key
        else:
            # keep the caller's newest point objects: equal points of another list are compared field by field, which
            # costs tens of microseconds per point on the board at every sweep; the same objects cost next to nothing
            self._plan_key = key
            if self._key is not None:
                self._key = key
        volts: List[float] = []
        unlocked: List[bool] = []
        self._begin_sweep()
        self.chunks = len(self._plan)
        for n_words, table, keep in self._plan:
            if len(self._plan) > 1 or key != self._key:
                self._key = None
                self.offload.upload(table)
                self._key = key if len(self._plan) == 1 else None
                self.uploads += 1
            work = self._pending_work()             # results of the table before this one, while the core measures
            res = self.offload.run(n_avg) if work is None else self.offload.run(n_avg, while_running=work)
            if res.aborted or len(res.sums) != n_words:
                self._key = None
                raise RuntimeError(f"offloaded sweep incomplete: {len(volts) + len(res.sums)} of {len(points)} points"
                                   f"{', aborted' if res.aborted else ''}")
            if keep is not None:
                pick = lambda column: list(map(column.__getitem__, keep))      # noqa: E731
                res = replace(res, sums=pick(res.sums), unlocked=pick(res.unlocked),
                              overrange=pick(res.overrange) if res.overrange else [])
            volts += self._levels(res)
            unlocked += self._unlocked(res)
        return volts, unlocked, code * STEP_DB

    def _begin_sweep(self) -> None:
        """Before the first run of every sweep: what a subclass has to set up in the core."""

    def _pending_work(self) -> Optional[Callable[[], None]]:
        """Evaluation left over from the previous run that can be done during the next one; None: nothing."""
        return None

    def _unlocked(self, res) -> List[bool]:
        """Result of one run -> the unlocked flags `run_points` returns for its points."""
        return list(res.unlocked)

    def _levels(self, res) -> List[float]:
        """Result of one run -> what `run_points` returns for its points: volts at the detector ADC."""
        return [self.offload.counts_to_volts(x / res.n_avg) for x in res.sums]

    def self_test(self, **params):
        """Ramp self-test on the core of this engine (`ramp_test.run_on_core`), for the sweepd `selftest` command.
        Only between sweeps. The engine keeps its pins; the sweep table is uploaded again at the next sweep."""
        from . import ramp_test

        try:
            return ramp_test.run_on_core(self.offload, release=False, **params)
        finally:
            self._key = None

    def virtual(self, detector, cal):
        """The virtual spectrum on the core of this engine (`virtual_spectrum.VirtualSweep`, same `run_points`), for the
        sweepd `virtual` command; None when this build has no such module."""
        try:
            from .virtual_spectrum import VirtualSweep
        except ImportError:
            return None
        return VirtualSweep(self.offload, detector, cal)

    def safe_state(self) -> None:
        """After a failed sweep: stop the engine and give the pins back with the PS lines in the safe state
        (all stages in), so the PS can switch the synthesiser outputs off over its own SPI. Needs `atten`
        and an offload with `release_pins`; without them only the abort is done."""
        self.offload.abort()
        release = getattr(self.offload, "release_pins", None)
        if self.atten is not None and release is not None:
            self.atten.safe_state()       # the PS lines only matter once the pins are handed back
            release()


POWERS_OF_2 = np.ldexp(1.0, np.arange(64, dtype=np.int32))       # by the exponent of a result word
NO_PADS_CODE = 0x800             # the front end's data lines in a bitstream without ADC pads
AUTO_R_MIN = 8                   # about fs / 15 wide; the filter's first null (fs / R) stays below a 10.7 MHz IF
SINGLE_POINT_R = 217
VBW_FACTOR = 0.443               # video bandwidth of a boxcar sum of N filter outputs: about this * fs / (R * N)
                                 # (neighbouring CIC outputs are correlated, so it is approximate)
MAX_VIDEO_N = 4095               # N_AVG register
FFT_WINDOW_HZ = 1.5e6            # FFT mode: bins within [rf] if_hz +- this are used (every alias is 50 dB down there)
FFT_MAX_STEP_HZ = 100e3          # FFT mode only up to this point spacing: with wider spacing an LO setting serves so few
                                 # points that the swept mode is as fast or faster


def vbw_count(vbw_hz: float, r: int, fs_hz: float) -> Tuple[int, Optional[str]]:
    """Filter outputs to sum for a video bandwidth of `vbw_hz` or narrower -> (N, limit). `limit` is None, "max"
    (N would have to be above MAX_VIDEO_N: the result is wider than asked) or "min" (asked wider than one output
    gives: the result is narrower than asked)."""
    x = VBW_FACTOR * fs_hz / (r * vbw_hz)
    if x > MAX_VIDEO_N:
        return MAX_VIDEO_N, "max"
    if x < 1.0 - 1e-9:
        return 1, "min"
    return max(1, int(math.ceil(x - 1e-9))), None


def auto_cic_r(step_hz: float, fs_hz: float) -> int:
    """CIC decimation whose 3 dB width is about the point spacing, within AUTO_R_MIN .. AUTO_R_MAX."""
    if step_hz <= 0:
        return SINGLE_POINT_R
    return max(AUTO_R_MIN, min(AUTO_R_MAX, int(round(CIC3_WIDTH * fs_hz / step_hz))))


class IfSweep(OffloadSweep):
    """Sweep with the AD9226 as the detector: the engine's IF path (NCO, CIC, power) on the ADC front end, at the
    fixed IF `if_hz`. `run_points` returns levels in dBm at the ADC module input (`level_unit`), not volts, and sets
    `last_overrange` (one bool per point: ADC over-range or saturation in the filter).

    `cic_r` sets the resolution bandwidth (`width_hz`): a number, or "auto" = from the spacing of the points of
    each sweep (`auto_cic_r`), so that a signal between two points is not lost.

    `group_window_hz` (0 = off) lets several points share one LO setting when the bitstream can (`FEATURES.point_group`,
    map 2.1): the IF then moves within `if_hz` +- this value (`group_points`), and only the first point of a group
    waits for the synthesiser. `if_response(offset_hz) -> dB` is the hook for the chain's level against the IF offset
    (None = flat; the values have to come from a calibration).

    `channels` (1 = off) is the most parallel down-converter channels to use when the bitstream has them (map 2.3):
    inside a point group, one measured entry then takes that many neighbouring points at once. The surplus words of a
    group's last entry are dropped. Without groups nothing changes, and the core is back on one channel after a sweep.

    `fft` switches the FFT mode on (map 2.4, `FEATURES.fft`): a sweep with a point spacing of at most FFT_MAX_STEP_HZ
    then takes a block of bins at every LO setting (`fft_plan`) instead of one point; wider spacing, and a bitstream
    without the mode, sweep as before. `n_avg` and `vbw_hz` then count frames. `fft_rbw_hz` is the wanted resolution
    bandwidth of the FFT mode (the frame length with the nearest one is used); 0 = automatic: the point spacing, or the
    width of a numeric `cic_r`. It changes nothing in the swept mode. `last_fft` is the plan of the last sweep (None:
    not FFT).

    `vbw_hz` (0 = off) sets the video bandwidth: the number of filter outputs summed per point then follows from
    it and from the filter in use (`vbw_count`) instead of from the caller's `n_avg`. `last_vbw` says what the
    last sweep used."""

    level_unit = "dbm"

    def __init__(self, offload, synth, atten_steps: Sequence[int] = DEFAULT_STEPS, active_high: bool = True, *,
                 if_hz: float, div: int = 2, phase: int = 1, cic_r="auto", skip: int = 4,
                 full_scale_dbm: float = 24.0, vbw_hz: float = 0.0, group_window_hz: float = 0.0, channels: int = 1,
                 fft: bool = False, fft_rbw_hz: float = 0.0, **kw) -> None:
        super().__init__(offload, synth, atten_steps, active_high, **kw)
        fs_hz = offload.clk_hz / div if 2 <= div <= 255 else 0.0
        if not fs_hz:
            raise ValueError(f"[ad9226] div = {div}: 2..255")
        if not 0 <= phase < div:
            raise ValueError(f"[ad9226] phase = {phase}: 0..{div - 1} (below div)")
        self.auto_r = cic_r == "auto"
        if not self.auto_r and not (isinstance(cic_r, int) and 1 <= cic_r <= 0xFFFF):
            raise ValueError(f'[ad9226] cic_r = {cic_r!r}: "auto" or 1..65535')
        if not 3 <= skip <= 15:
            raise ValueError(f"[ad9226] skip = {skip}: 3..15 (the filter needs 3 outputs to fill)")
        if not 0 < if_hz < fs_hz / 2:
            raise ValueError(f"[rf] if_hz = {if_hz:g}: above 0 and below half the sample rate ({fs_hz / 2:g} Hz)")
        if not 0 <= group_window_hz < min(if_hz, fs_hz / 2 - if_hz):
            raise ValueError(f"[ad9226] group_window_hz = {group_window_hz:g}: 0 (off) or below both the IF and half the "
                             "sample rate minus the IF")
        if not 1 <= channels <= 15:
            raise ValueError(f"[ad9226] channels = {channels}: 1 (off) .. 15")
        if not 0 <= fft_rbw_hz < float("inf"):
            raise ValueError(f"[ad9226] fft_rbw_hz = {fft_rbw_hz:g}: 0 (automatic) or a positive number of Hz")
        self.max_channels = int(channels)
        self.last_channels = 1                     # channels of the last sweep
        self.if_hz, self.fs_hz, self.full_scale_dbm = float(if_hz), fs_hz, float(full_scale_dbm)
        self.group_window_hz = float(group_window_hz)
        self.if_response: Optional[Callable[[float], float]] = None
        self.last_groups: Optional[PointGroups] = None         # grouping of the last sweep (None: one point per LO)
        self._grouped: Optional[tuple] = None                  # (what it was made from, the grouping): see _group
        self.fft_on = bool(fft)
        self.fft_rbw_hz = float(fft_rbw_hz)
        self.last_fft: Optional[FftPlan] = None                # plan of the last sweep (None: swept mode)
        self._fft_cache: Optional[tuple] = None                # (what it was made from, the plan): see _fft_plan
        self._fft_words: Optional[np.ndarray] = None           # result words of the last table, not evaluated yet
        self._fft_levels: List[np.ndarray] = []                # dBm of the points of the tables before it
        self._fft_next = 0                                     # first entry of the table in `_fft_words`
        self._fft_full = 1.0                                   # result value of a full-scale tone in this sweep
        self._fft_flags: List[tuple] = []                      # their (unlocked, over-range) flags, per table
        self._logged_fft: Optional[tuple] = None               # its own: one pass of two may be swept (image reject)
        if fft and not getattr(offload, "has_fft", False):
            log.info("this bitstream has no FFT mode (register map 2.4): sweeping point by point")
        if group_window_hz and not getattr(offload, "point_group", False):
            log.info("this bitstream has no point groups (register map 2.1): one point per LO setting")
        self._setup = dict(nco_inc=ifpath.inc_for(if_hz, fs_hz), cic_skip=skip, adc_div=div, adc_phase=phase)
        self._logged: Optional[tuple] = None
        self._use_r(SINGLE_POINT_R if self.auto_r else cic_r)
        self.last_overrange: List[bool] = []
        self.vbw_hz = float(vbw_hz)
        self.last_vbw: Optional[dict] = None
        self.offload.configure_if(**self._setup)
        self.check_adc()

    def _use_r(self, r: int) -> None:
        # one bit less shift than `shift_for`: a full-scale tone then uses half of the 18 bit instead of a quarter,
        # which keeps the rounding of the result 6 dB further below the signal (before map 2.5 the down-converter
        # truncated, and that set the swept floor at low noise)
        self.cic_r = r
        self.shift = max(0, ifpath.shift_for(r) - 1)
        self.width_hz = CIC3_WIDTH * self.fs_hz / r
        self._setup.update(cic_r=r, cic_shift=self.shift)
        self._p_full = ifpath.tone_power(FULL_SCALE_STREAM, r, self.shift)

    def usable_channels(self) -> int:
        """Channels a grouped sweep may use: the setting, limited to what the bitstream has."""
        return min(self.max_channels, getattr(self.offload, "channels", 1))

    def _group(self, points: Sequence) -> Optional[PointGroups]:
        if not getattr(self.offload, "point_group", False):
            return None
        # a group has to fit one table: up to six words for its first point and one entry per further point
        limits = [x for x in (getattr(self.offload, "max_points", None),
                              (getattr(self.offload, "max_entries", None) or 0) - 5) if x and x > 0]
        size = min(limits) if limits else None
        k = self.usable_channels()
        if size and size >= k:
            size -= size % k            # the last entry's surplus words need room too
        # kept from sweep to sweep: walking all points every time costs milliseconds on the board
        key = (list(points), self.if_hz, self.group_window_hz, size)
        if self._grouped is None or self._grouped[0] != key:
            self._grouped = (key, group_points(points, self.if_hz, self.group_window_hz, size))
        else:
            self._grouped = (key, self._grouped[1])        # the newest point objects, as in `run_points`
        return self._grouped[1]

    def _fft_plan(self, points: Sequence, step_hz: float) -> Optional[FftPlan]:
        """The FFT plan of a sweep, or None: the swept mode serves it."""
        if not (self.fft_on and getattr(self.offload, "has_fft", False)) or len(points) < 2:
            return None
        if step_hz > FFT_MAX_STEP_HZ + GRID_TOL_HZ:
            return None
        width = self.fft_rbw_hz or (None if self.auto_r else CIC3_WIDTH * self.fs_hz / self.cic_r)
        key = (list(points), self.if_hz, width)
        if self._fft_cache is None or self._fft_cache[0] != key:
            logn_max = getattr(self.offload, "fft_logn_max", 12)
            self._fft_cache = (key, plan_fft(points, self.if_hz, self.fs_hz, FFT_WINDOW_HZ, logn_max=logn_max,
                                             width_hz=width))
        else:
            self._fft_cache = (key, self._fft_cache[1])        # the newest point objects, as in `run_points`
        return self._fft_cache[1]

    def _table_key(self, points, att_pins: int) -> tuple:
        if self.last_fft is not None:
            points = ()                 # `_fft_plan` compared them: it returns the same plan object for equal points only
        return super()._table_key(points, att_pins) + (self.last_groups, self.last_channels, self.last_fft)

    def _build_plan(self, points: Sequence, att_pins: int) -> list:
        if self.last_fft is not None:
            return self._build_fft_plan(points, att_pins)
        g = self.last_groups
        if g is None:
            return super()._build_plan(points, att_pins)
        leads = []                  # one point per group: the LO setting its points share
        for first, _stop in g.groups:
            f_rf = points[first].f_rf_hz
            leads.append(SweepPoint(f_rf, g.lo_hz(f_rf), self.synth.plan(g.lo_hz(f_rf))))
        words = point_words(leads, self.synth)
        n_ch = self.last_channels
        sizes = [(stop - first + n_ch - 1) // n_ch for first, stop in g.groups]        # measured entries per group
        chunks = plan_chunks(words, getattr(self.offload, "max_entries", None),
                             getattr(self.offload, "max_points", None), full=self.full, sizes=sizes, per_entry=n_ch)
        runs = []
        for first, stop in chunks:
            table, k, keep, n_words = [], first, [], 0
            for entry in table_from_words(words[first:stop], att_pins, full=self.full, skip_lock=self.skip_lock):
                if not entry.measure:
                    table.append(entry)
                    continue
                table.append(replace(entry, nco_restart=True))      # every group starts at the same IF
                table += [TableEntry(word=0, measure=True, no_wait=True)] * (sizes[k] - 1)
                start, end = g.groups[k]
                keep += range(n_words, n_words + end - start)                           # words are in point order
                n_words += sizes[k] * n_ch
                k += 1
            runs.append((n_words, table, keep if len(keep) < n_words else None))
        return runs

    def _build_fft_plan(self, points: Sequence, att_pins: int) -> list:
        """One measured entry per LO setting; every entry stores `n_bins` result words."""
        fft = self.last_fft
        words = point_words([points[c] for c in fft.centres], self.synth)
        chunks = plan_chunks(words, getattr(self.offload, "max_entries", None),
                             getattr(self.offload, "max_points", None), full=self.full, per_entry=fft.n_bins)
        return [((stop - first) * fft.n_bins,
                 table_from_words(words[first:stop], att_pins, full=self.full, skip_lock=self.skip_lock), None)
                for first, stop in chunks]

    def _run_fft(self, points: Sequence, atten_db: float, n_avg: int,
                 fft: FftPlan) -> Tuple[List[float], List[bool], float]:
        n = 1 << fft.logn
        asked = self.vbw_hz if self.vbw_hz > 0 else 0.0
        limit = None
        if asked:                                   # a frame of n outputs counts like n outputs of the swept mode
            n_avg, limit = vbw_count(asked, fft.r * n, self.fs_hz)
        frames = max(1, n_avg)
        shift = max(0, ifpath.shift_for(fft.r) - 1)
        plan = (fft.logn, fft.n_bins, len(fft.centres))
        if plan != self._logged_fft:
            self._logged_fft = plan
            log.info("AD9226: FFT mode, %d bins of %.4g kHz (resolution bandwidth %.4g kHz), %d LO settings for %d "
                     "points", n, fft.df_hz / 1e3, fft.width_hz / 1e3, len(fft.centres), len(points))
        self._fft_full = full_scale_power(fft.r, shift, frames)
        self._fft_words, self._fft_levels, self._fft_next, self._fft_flags = None, [], 0, []
        try:
            _none, unlocked, atten_set = super().run_points(points, atten_db, frames)
        finally:                                    # everything else on the IF path expects one result word per entry
            self.offload.set_fft(None)
        self._evaluate_fft()                        # the last table; the others were done while the next one ran
        levels = np.concatenate(self._fft_levels)
        unlocked = fft.per_point(np.concatenate([u for u, _o in self._fft_flags])).tolist()
        self.last_overrange = fft.per_point(np.concatenate([o for _u, o in self._fft_flags])).tolist()
        self._fft_levels, self._fft_flags = [], []
        if self.if_response is not None:
            for k, p in enumerate(points):
                offset = -fft.side * (p.f_rf_hz - points[fft.centres[fft.entry_of[k]]].f_rf_hz)
                levels[k] -= self.if_response(offset)
        sampling = len(fft.centres) * fft.entry_seconds(frames, self._setup["cic_skip"])
        self.last_vbw = {"vbw_hz": asked, "effective_hz": VBW_FACTOR * self.fs_hz / (fft.r * n * frames),
                         "n_avg": frames, "point_s": sampling / len(points), "sampling_s": sampling,
                         "points": len(points), "channels": 1, "limit": limit, "rbw_hz": fft.width_hz, "mode": "fft",
                         "fft_size": n, "lo_settings": len(fft.centres)}
        return levels.tolist(), unlocked, atten_set

    def run_points(self, points: Sequence, atten_db: float, n_avg: int) -> Tuple[List[float], List[bool], float]:
        step = abs(points[1].f_rf_hz - points[0].f_rf_hz) if len(points) > 1 else 0.0
        fft = self.last_fft = self._fft_plan(points, step)
        if fft is not None:
            self.last_groups, self.last_channels = None, 1
            return self._run_fft(points, atten_db, n_avg, fft)
        if self.auto_r:
            self._use_r(auto_cic_r(step, self.fs_hz))
        g = self.last_groups = self._group(points)
        n_ch = self.last_channels = min(self.usable_channels(), g.size) if g else 1
        point_inc = ifpath.inc_for(g.step_hz, self.fs_hz) if g else 0
        self._setup.update(nco_inc=ifpath.inc_for(g.if0_hz if g else self.if_hz, self.fs_hz),
                           nco_step=(n_ch * point_inc) & 0xFFFF_FFFF)       # the advance per measured entry
        if getattr(self.offload, "channels", 1) > 1:
            self._setup.update(n_ch=n_ch, ch_step=point_inc if n_ch > 1 else 0)
        plan = (self.cic_r, round(step), g and (g.size, len(g.groups), n_ch))
        if plan != self._logged:
            self._logged = plan
            log.info("AD9226: CIC R %d, resolution bandwidth %.4g kHz (point spacing %.4g kHz)%s", self.cic_r,
                     self.width_hz / 1e3, step / 1e3,
                     ": wider spacing than the filter, signals between points can be missed"
                     if step > 1.5 * self.width_hz else "")
            if g:
                ends = sorted((g.if0_hz, g.if0_hz + (g.size - 1) * g.step_hz))
                log.info("AD9226: up to %d points per LO setting (%d settings for %d points), IF %.4g to %.4g MHz%s",
                         g.size, len(g.groups), len(points), ends[0] / 1e6, ends[1] / 1e6,
                         f", {n_ch} channels in parallel" if n_ch > 1 else "")
        asked = self.vbw_hz if self.vbw_hz > 0 else 0.0
        limit = None
        if asked:
            n_avg, limit = vbw_count(asked, self.cic_r, self.fs_hz)      # after auto RBW: it depends on R
        try:
            levels, unlocked, atten_set = super().run_points(points, atten_db, n_avg)
        finally:
            if n_ch > 1:                # everything else on the IF path expects one result word per entry
                self.offload.set_channels(1)
        if g:                       # the core never flags a point without a wait: the group's first point speaks
            for first, stop in g.groups:
                unlocked[first:stop] = [unlocked[first]] * (stop - first)
                if self.if_response is not None:
                    for k in range(first, stop):
                        levels[k] -= self.if_response(g.if0_hz + (k - first) * g.step_hz - self.if_hz)
        n = max(1, n_avg)
        point_s = (self._setup["cic_skip"] + n) * self.cic_r / self.fs_hz
        measured = sum((stop - first + n_ch - 1) // n_ch for first, stop in g.groups) if g else len(points)
        self.last_vbw = {"vbw_hz": asked, "effective_hz": VBW_FACTOR * self.fs_hz / (self.cic_r * n), "n_avg": n,
                         "point_s": point_s, "sampling_s": point_s * measured, "points": len(points),
                         "channels": n_ch, "limit": limit, "rbw_hz": self.width_hz, "mode": "swept"}
        return levels, unlocked, atten_set

    def check_adc(self) -> bool:
        """Look at the raw codes and say what is plainly wrong (a flat trace alone would not). True when plausible."""
        running, codes = self.offload.fe_codes()
        if not running:
            log.error("AD9226: the sample counter does not advance: the ADC front end is not running")
            return False
        if all(code == NO_PADS_CODE and not otr for code, otr in codes):
            log.error("AD9226: every sample reads 0x800 exactly: the bitstream has no ADC pads (build with "
                      "SADIY_ADC_PADS=1) or the data lines are not connected. The trace will be empty")
            return False
        if len(set(codes)) == 1:
            log.error("AD9226: every sample reads code 0x%03X: module not powered or not clocked, or the input is "
                      "saturated. Check with pl_bringup.py adc", codes[0][0])
            return False
        return True

    def level_dbm(self, power_sum: float, n_avg: int) -> float:
        """Power sum of `n_avg` filter outputs -> dBm at the ADC module input."""
        return float(self._dbm(np.float64(power_sum), n_avg))

    def _dbm(self, power_sum, n_avg: int):
        """`level_dbm` of a number or an array; a sum of zero reads MIN_LEVEL_DBM."""
        with np.errstate(divide="ignore"):
            dbfs = 10.0 * np.log10(power_sum / max(1, n_avg) / self._p_full)
        return np.maximum(MIN_LEVEL_DBM, dbfs + self.full_scale_dbm)

    def _begin_sweep(self) -> None:
        self.last_overrange = []
        fft = self.last_fft
        if fft is None:
            self.offload.configure_if(**self._setup)  # the self-test and the virtual spectrum rewrite these
            return
        self.offload.configure_if(nco_inc=ifpath.inc_for(self.if_hz, self.fs_hz), cic_r=fft.r,
                                  cic_shift=max(0, ifpath.shift_for(fft.r) - 1), cic_skip=self._setup["cic_skip"],
                                  adc_div=self._setup["adc_div"], adc_phase=self._setup["adc_phase"])
        self.offload.set_fft((fft.logn, fft.first_bin, fft.n_bins))

    def _unlocked(self, res) -> List[bool]:
        if self.last_fft is not None:               # arrays in FFT mode (`RegOffload.run`): collected per table
            self._fft_flags.append((np.asarray(res.unlocked, dtype=bool), np.asarray(res.overrange, dtype=bool)))
            return []
        return list(res.unlocked)

    def _pending_work(self) -> Optional[Callable[[], None]]:
        return None if self.last_fft is None or self._fft_words is None else self._evaluate_fft

    def _evaluate_fft(self) -> None:
        """Result words of one table in FFT mode -> dBm of the points read from its entries."""
        fft, words, self._fft_words = self.last_fft, self._fft_words, None
        self._fft_levels.append(fft.levels(self._decode(words), self._fft_full, self.full_scale_dbm, self._fft_next))
        self._fft_next += len(words) // fft.n_bins

    @staticmethod
    def _decode(sums) -> np.ndarray:
        """`ifpath.decode` of all words at once."""
        words = np.asarray(sums).astype(np.int32)               # 28 bit; the board's 32 bit CPU is slow with int64
        return (words & ((1 << ifpath.MANT_BITS) - 1)) * POWERS_OF_2[words >> ifpath.MANT_BITS]

    def _levels(self, res) -> List[float]:
        if self.last_fft is not None:               # words are bins, not points, and the next table can start already
            self._fft_words = res.sums
            return []
        self.last_overrange += list(res.overrange)
        return self._dbm(self._decode(res.sums), res.n_avg).tolist()

    def virtual(self, detector, cal):
        vs = super().virtual(detector, cal)
        if vs is not None:
            vs.level_unit = self.level_unit
        return vs

    def close(self) -> None:
        """ADC clock off. Never raises; the next `run_points` switches it on again."""
        try:
            self.offload.stop_adc_clock()
        except Exception as exc:                      # noqa: BLE001 - closing must not fail
            log.warning("AD9226: could not stop the ADC clock: %s", exc)

    def safe_state(self) -> None:
        super().safe_state()
        self.close()
