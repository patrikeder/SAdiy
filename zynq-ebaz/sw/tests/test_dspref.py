"""Python references of the standalone DSP modules (`sadiy_ebaz.dspref`)."""
import cmath
import math
import random

import pytest
from sadiy_ebaz import dspref
from sadiy_ebaz.ifpath import decode, float28, if_power_ref, inc_for, iq_outputs, make_pattern, shift_for


def test_twiddle_table():
    rom = dspref.twiddle_rom()
    assert len(rom) == 2048 and rom[0] == (131071, 0) and rom[1024] == (0, -131071)


@pytest.mark.parametrize("logn", [2, 5, 9])
def test_fft_matches_a_float_dft(logn):
    n = 1 << logn
    rng = random.Random(logn)
    re = [rng.randint(-(1 << 22), 1 << 22) for _ in range(n)]
    im = [rng.randint(-(1 << 22), 1 << 22) for _ in range(n)]
    xr, xi = dspref.fft_ref(re, im, logn)
    assert max(map(abs, xr + xi)) < 1 << 23                      # no overflow at the input limit
    for k in (0, 1, n // 2, n - 1):
        exact = sum(complex(re[i], im[i]) * cmath.exp(-2j * math.pi * k * i / n) for i in range(n)) / n
        # truncation: a few LSB per stage; twiddle scale 131071 / 131072: up to 7.6 ppm of the value per stage
        assert abs(complex(xr[k], xi[k]) - exact) < 4 + 2 * logn + 7.7e-6 * logn * abs(exact) + 7.7e-6 * logn * (1 << 23)


def test_fft_tone_and_hann_window():
    logn, n = 8, 256
    re = [int(1_000_000 * math.cos(2 * math.pi * 20 * i / n)) for i in range(n)]
    xr, xi = dspref.fft_ref(re, [0] * n, logn)
    mag = [math.hypot(a, b) for a, b in zip(xr, xi)]
    assert mag[20] == pytest.approx(500_000, rel=1e-3) and mag[236] == pytest.approx(500_000, rel=1e-3)
    assert max(m for k, m in enumerate(mag) if k not in (20, 236)) < 20
    # a tone between two bins leaks without a window and much less with it
    re = [int(1_000_000 * math.cos(2 * math.pi * 20.5 * i / n)) for i in range(n)]
    plain = [math.hypot(a, b) for a, b in zip(*dspref.fft_ref(re, [0] * n, logn))]
    hann = [math.hypot(a, b) for a, b in zip(*dspref.fft_ref(re, [0] * n, logn, True))]
    assert plain[40] > 20 * hann[40]


def test_fir_gaussian_gain_step_and_decimation():
    taps = dspref.gaussian_taps(33, 0.1)
    assert taps == taps[::-1] and abs(sum(taps) - 131071) < 40
    yr, yi = dspref.fir_ref([1000] * 200, [-500] * 200, taps, decim=4, shift=17)
    assert len(yr) == 50 and yr[-1] in (999, 1000) and yi[-1] in (-501, -500)
    assert yr[0] < 10 and yr == sorted(yr)                       # the filter fills up monotonically
    with_zero = dspref.fir_ref([7, 0, 0, 0], [0] * 4, [1, 2, 3], shift=0)[0]
    assert with_zero == [7, 14, 21, 0]                           # the impulse response is the taps


def test_fir_saturates():
    yr, _ = dspref.fir_ref([131071] * 4, [0] * 4, [131071, 131071], shift=2)
    assert max(yr) == 131071


def test_power_word():
    assert decode(dspref.power_ref(3, 4))[0] == 25
    big = dspref.power_ref(-8388608, -8388608)
    assert decode(big)[0] == pytest.approx(2 * 8388608 ** 2, rel=1e-6)


def test_adc_conversions():
    assert dspref.ad9226_ref(0) == -32768 and dspref.ad9226_ref(2048) == 0 and dspref.ad9226_ref(4095) == 32752
    assert dspref.ad9226_ref(0x800, twos=True) == -32768 and dspref.ad9226_ref(0x7FF, twos=True) == 32752
    assert dspref.spi_sar_ref(0xFFFF) == 32767 and dspref.spi_sar_ref(0) == 0


def test_capture_words_and_back():
    samples = [-32768, -16, 0, 16, 32752, 1234]
    words = dspref.capture_ref(samples, [False, True, False, False, True, False])
    assert words[0] == 0x800 and words[1] == 0x1FFF and words[4] == 0x17FF
    back, ovr = dspref.capture_decode(words)
    assert back == [-32768, -16, 0, 16, 32752, 1232] and ovr == [False, True, False, False, True, False]
    # the AD9226 stream has its low 4 bits at 0: nothing is lost
    codes = [dspref.ad9226_ref(c) for c in range(0, 4096, 37)]
    assert dspref.capture_decode(dspref.capture_ref(codes, [False] * len(codes)))[0] == codes


def test_iir_follows_a_float_filter():
    rng = random.Random(5)
    powers = [rng.randint(0, 1 << 35) for _ in range(400)]
    for k in (0, 3, 9, 15):
        y = powers[0]
        for p, got in zip(powers, dspref.video_iir_ref(powers, k)):
            y += (p - y) / (1 << k)
            assert abs(got - y) <= 2                      # the rounding down stays at the last bit for k <= 15
    assert dspref.video_iir_ref(powers, 0) == powers


def test_iir_settles_after_about_five_time_constants():
    k, tau = 4, 16
    step = dspref.video_iir_ref([0] + [10**9] * (6 * tau), k)
    assert step[tau] < 0.7 * 10**9 < 0.94 * 10**9 < step[3 * tau] < 0.99 * 10**9 < step[5 * tau]


def test_extended_if_path_without_iir_is_the_if_path():
    pat = make_pattern(256, ((40, 20000.0),), 100.0)
    args = (pat, inc_for(40 / 256, 1.0), 8, shift_for(8), 4, 16)
    assert dspref.if_power_x_ref(*args) == if_power_ref(*args)
    # k = 0 keeps only the last output; the IIR result is one power value, not a sum of 16
    last = [yi * yi + yq * yq for _, (yi, yq, _) in zip(range(20), iq_outputs(*args[:4]))][-1]
    assert dspref.if_power_x_ref(*args, iir_k=0)[0] == float28(last)


def test_ddc_channels_are_if_paths_at_their_own_frequency():
    pat = make_pattern(256, ((40, 20000.0),))
    base, step, shift = inc_for(40 / 256, 1.0), inc_for(-20 / 256, 1.0), shift_for(16)
    out = dspref.ddc_ref(pat, base, step, 3, 16, shift, 4, 8)
    assert out[1] == if_power_ref(pat, (base + step) & 0xFFFF_FFFF, 16, shift, 4, 8)
    on, off1, off2 = (decode(w)[0] for w, _ in out)
    assert on > 1000 * max(off1, off2, 1)                 # only channel 0 sits on the tone


def test_fft_mode_bins_come_in_window_order():
    logn, n = 6, 64
    tone = ([int(round(100000 * math.cos(2 * math.pi * -3 * i / n))) for i in range(n)],
            [int(round(100000 * math.sin(2 * math.pi * -3 * i / n))) for i in range(n)])
    words = dspref.fft_mode_ref([tone, tone], logn, first_bin=n - 8, n_bins=16)    # -8 .. +7
    power = [decode(w)[0] for w in words]
    assert len(power) == 16 and power.index(max(power)) == 5                       # -3 is the sixth word
    assert max(power) == pytest.approx(2 * (100000 * 16) ** 2, rel=1e-3)           # 2 frames, input shifted by 4
    assert len(dspref.fft_mode_ref([tone], logn, n_bins=0)) == n == len(dspref.fft_mode_ref([tone], logn, n_bins=999))
