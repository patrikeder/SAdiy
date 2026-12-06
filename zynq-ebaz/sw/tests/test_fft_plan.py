"""FFT mode (task L6): the planner and the level conversion, against the reference of the FFT block (`dspref`)."""
import math

import numpy as np
import pytest
from sadiy_ebaz import dspref, ifpath
from sadiy_ebaz.fft_plan import FftPlan, compute_cycles, droop, full_scale_power, plan_fft, scallop_corrected
from sadiy_ebaz.ifconst import FULL_SCALE_STREAM

from sadiy.core.freqplan import build_sweep

FS, IF_HZ, W, PFD = 50e6, 10.7e6, 1.5e6, 25e6
FS_DBM = 24.0


def sweep(start, stop, n, injection="high"):
    return build_sweep(start, stop, n, IF_HZ, injection, PFD)


def rf_of_words(plan: FftPlan, points) -> np.ndarray:
    return np.concatenate([points[c].f_rf_hz + plan.offsets_hz() for c in plan.centres])


@pytest.mark.parametrize("span, n, logn, bins, entries", [(100e6, 4001, 9, 122, 35), (4e6, 401, 9, 122, 2),
                                                          (100e6, 401, 6, 14, 45)])
@pytest.mark.parametrize("injection", ["high", "low"])
def test_every_point_has_its_bins(span, n, logn, bins, entries, injection):
    points = sweep(100e6, 100e6 + span, n, injection)
    plan = plan_fft(points, IF_HZ, FS, W)
    assert (plan.logn, plan.n_bins, len(plan.centres)) == (logn, bins, entries)
    assert plan.n_bins * plan.df_hz <= 2 * W and plan.first_bin == (1 << logn) - bins // 2
    step, rf = span / (n - 1), rf_of_words(plan, points)
    for k, p in enumerate(points):
        a, b = plan.start[k], plan.stop[k]
        base = plan.entry_of[k] * plan.n_bins
        assert base <= a < b <= base + plan.n_bins
        inside = rf[a:b] - p.f_rf_hz
        if b - a > 1:
            assert inside.min() >= -step / 2 - 1 and inside.max() < step / 2 + 1
        else:
            assert abs(inside[0]) <= max(step, plan.df_hz) / 2 + 1


def test_where_the_fft_mode_cannot_serve():
    assert plan_fft(sweep(100e6, 104e6, 41), IF_HZ, FS, 0.0) is None
    assert plan_fft(sweep(100e6, 550e6, 101), IF_HZ, FS, W) is None            # 4.5 MHz steps
    assert plan_fft(sweep(100e6, 104e6, 41)[:1], IF_HZ, FS, W) is None
    assert plan_fft(sweep(100e6, 104e6, 41)[::-1], IF_HZ, FS, W) is None
    assert plan_fft(sweep(100e6, 104e6, 41), IF_HZ + 1e6, FS, W) is None


def run_reference(plan: FftPlan, points, tone_rf_hz: float, amplitude: float, frames: int, shift: int) -> np.ndarray:
    """The words the core would store for a CW tone: filter outputs of every entry through `fft_mode_ref`."""
    n, words = 1 << plan.logn, []
    for c in plan.centres:
        d = -plan.side * (tone_rf_hz - points[c].f_rf_hz)                  # offset from the IF
        a = amplitude / 2 * plan.r ** 3 / (1 << shift) * float(droop(d, plan.r, plan.fs_hz))
        if abs(d) > W:
            a = 0.0
        phase = 2 * math.pi * d * plan.r / plan.fs_hz * np.arange(n)
        i = np.rint(a * np.cos(phase)).astype(int).tolist()
        q = np.rint(a * np.sin(phase)).astype(int).tolist()
        words += dspref.fft_mode_ref([(i, q)] * frames, plan.logn, True, plan.first_bin, plan.n_bins)
    return np.array([float(ifpath.decode(w)[0]) for w in words])


@pytest.mark.parametrize("injection", ["high", "low"])
@pytest.mark.parametrize("offset_bins", [0, 55, -55])
def test_a_tone_reads_its_level_at_its_point(injection, offset_bins):
    points = sweep(100e6, 106e6, 241, injection)                           # 25 kHz steps
    plan = plan_fft(points, IF_HZ, FS, W)
    tone = points[plan.centres[0]].f_rf_hz + offset_bins * plan.df_hz      # at a bin centre, up to 1.34 MHz out
    r, frames = plan.r, 2
    shift = max(0, ifpath.shift_for(r) - 1)
    amplitude = FULL_SCALE_STREAM / 4                                      # -12.04 dB from full scale
    power = run_reference(plan, points, tone, amplitude, frames, shift)
    levels = plan.levels(power, full_scale_power(r, shift, frames), FS_DBM)
    peak = int(levels.argmax())
    assert abs(points[peak].f_rf_hz - tone) <= 12.5e3 + 1
    assert levels[peak] == pytest.approx(FS_DBM + 20 * math.log10(1 / 4), abs=0.02)
    far = [k for k, p in enumerate(points) if abs(p.f_rf_hz - tone) > 200e3]
    assert levels[far].max() < levels[peak] - 50


def test_flags_of_an_entry_reach_its_points():
    points = sweep(100e6, 110e6, 401)
    plan = plan_fft(points, IF_HZ, FS, W)
    flags = [e == 1 for e in range(len(plan.centres)) for _ in range(plan.n_bins)]
    assert plan.per_point(flags).tolist() == (plan.entry_of == 1).tolist()


def test_zero_words_read_the_floor_of_the_scale():
    plan = plan_fft(sweep(100e6, 104e6, 41), IF_HZ, FS, W)
    assert set(plan.levels(np.zeros(plan.words), 1.0, FS_DBM).tolist()) == {-150.0}


def test_time_of_an_entry():
    plan = plan_fft(sweep(100e6, 200e6, 4001), IF_HZ, FS, W)
    one = 512 * 4 / FS + (9 * (256 + 5) + 512) / 100e6          # map 2.6: one butterfly per clock
    assert plan.entry_seconds(4, 4, 150e-6) == pytest.approx(150e-6 + 16 / FS + 4 * one + plan.n_bins / 100e6)
    assert compute_cycles(12) == 12 * 2053 + 4096                        # 4096: 0.29 ms (before 2.6: 1.02)


def test_index_arrays_have_the_platforms_index_type():
    plan = plan_fft(sweep(100e6, 104e6, 401), IF_HZ, FS, W)
    assert {plan.entry_of.dtype, plan.start.dtype, plan.stop.dtype} == {np.dtype(np.intp)}      # 32 bit on the board


@pytest.mark.parametrize("fraction", [0.0, 0.13, 0.25, 0.37, 0.5, 0.71, 0.9])
@pytest.mark.parametrize("injection", ["high", "low"])
def test_a_tone_between_two_bins_reads_its_level(fraction, injection):
    points = sweep(100e6, 106e6, 241, injection)                           # 25 kHz steps
    plan = plan_fft(points, IF_HZ, FS, W)
    tone = points[plan.centres[0]].f_rf_hz + (20 + fraction) * plan.df_hz
    r, frames = plan.r, 2
    shift = max(0, ifpath.shift_for(r) - 1)
    power = run_reference(plan, points, tone, FULL_SCALE_STREAM / 4, frames, shift)
    levels = plan.levels(power, full_scale_power(r, shift, frames), FS_DBM)
    assert levels.max() == pytest.approx(FS_DBM + 20 * math.log10(1 / 4), abs=0.05)
    assert abs(points[int(levels.argmax())].f_rf_hz - tone) <= 1.5 * plan.df_hz


def test_the_correction_raises_peaks_only_and_by_at_most_the_windows_loss():
    p = np.array([[1.0, 4.0, 4.0, 0.5, 2.0, 0.0, 3.0], [0.0] * 7])
    out = scallop_corrected(p)
    loss = (np.sinc(0.5) / 0.75) ** 2                                      # 1.42 dB
    assert out[0, 1] == pytest.approx(4.0 / loss) and out[0, 2] == pytest.approx(4.0 / loss)    # half a bin
    assert out[0, 4] == pytest.approx(2.0 / (np.sinc(0.0)) ** 2)           # both neighbours below half: d = 0
    assert out[0, [0, 3, 5, 6]].tolist() == [1.0, 0.5, 0.0, 3.0] and out[1].tolist() == [0.0] * 7
