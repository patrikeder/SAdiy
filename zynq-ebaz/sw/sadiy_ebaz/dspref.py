"""Bit-exact Python references of the standalone DSP modules in `rtl/dsp/` (interfaces: `docs/dsp-modules.md`).

Every function mirrors the integer arithmetic of its module, so a testbench can compare word for word:
    fft_ref        rtl/dsp/fft_r2.sv        radix-2 FFT, scaled by 1/N, optional Hann window
    fir_ref        rtl/dsp/fir_mac.sv       complex FIR with decimation (RBW shaping after the CIC)
    power_ref      rtl/dsp/iq_power.sv      re^2 + im^2 as {exp[5:0], mant[21:0]}
    ad9226_ref / spi_sar_ref                ADC code -> sample stream format
    video_iir_ref / if_power_x_ref          rtl/dsp/video_iir.sv, if_power_x.sv: the IF path with the IIR video filter
    ddc_ref                                 rtl/dsp/ddc_bank.sv: parallel down-converters
    fft_mode_ref                            rtl/dsp/fft_mode.sv: power spectrum of the filter output, averaged
    capture_ref / capture_decode            rtl/dsp/adc_capture.sv: raw samples in block RAM
"""
from __future__ import annotations

import math
from typing import List, Sequence, Tuple

from .ifpath import float28, if_power_ref, iq_outputs

LOGN_MAX = 12
TW_BITS = 18
TW_ONE = (1 << (TW_BITS - 1)) - 1          # 131071
DATA_BITS = 24


def twiddle_rom() -> List[Tuple[int, int]]:
    """(wr, wi) = round(131071 * (cos, -sin)(2 pi k / 4096)) for k = 0 .. 2047."""
    n = 1 << LOGN_MAX
    out = []
    for k in range(n // 2):
        a = 2.0 * math.pi * k / n
        out.append((int(math.floor(TW_ONE * math.cos(a) + 0.5)), int(math.floor(-TW_ONE * math.sin(a) + 0.5))))
    return out


_TW = twiddle_rom()


def bitrev(v: int, bits: int) -> int:
    return int(format(v, f"0{bits}b")[::-1], 2) if bits else 0


def fft_ref(re: Sequence[int], im: Sequence[int], logn: int, hann: bool = False) -> Tuple[List[int], List[int]]:
    """X[k] = (1/N) sum x[n] e^(-j 2 pi k n / N), in the fixed-point steps of fft_r2 (floor after every stage).
    With `hann` the window is applied in the frequency domain: (2 X[k] - X[k-1] - X[k+1]) >> 2."""
    n = 1 << logn
    assert len(re) == n and len(im) == n
    xr, xi = [0] * n, [0] * n
    for i in range(n):
        xr[bitrev(i, logn)], xi[bitrev(i, logn)] = re[i], im[i]
    for s in range(1, logn + 1):
        half = 1 << (s - 1)
        for i in range(n // 2):
            j, group = i & (half - 1), i >> (s - 1)
            a = (group << s) | j
            b = a | half
            wr, wi = _TW[j << (LOGN_MAX - s)]
            tr = (xr[b] * wr - xi[b] * wi) >> (TW_BITS - 1)
            ti = (xr[b] * wi + xi[b] * wr) >> (TW_BITS - 1)
            xr[a], xr[b] = (xr[a] + tr) >> 1, (xr[a] - tr) >> 1
            xi[a], xi[b] = (xi[a] + ti) >> 1, (xi[a] - ti) >> 1
    if hann:
        yr = [(2 * xr[k] - xr[k - 1] - xr[(k + 1) % n]) >> 2 for k in range(n)]
        yi = [(2 * xi[k] - xi[k - 1] - xi[(k + 1) % n]) >> 2 for k in range(n)]
        return yr, yi
    return xr, xi


def _sat(v: int, bits: int) -> int:
    hi = (1 << (bits - 1)) - 1
    return hi if v > hi else -hi - 1 if v < -hi - 1 else v


def fir_ref(re: Sequence[int], im: Sequence[int], coef: Sequence[int], decim: int = 1,
            shift: int = 17) -> Tuple[List[int], List[int]]:
    """y[m] = sat18((sum_t coef[t] x[n - t]) >> shift) at n = decim - 1, 2 decim - 1, ...; history starts at 0."""
    yr, yi = [], []
    for n in range(decim - 1, len(re), decim):
        ar = sum(c * re[n - t] for t, c in enumerate(coef) if n - t >= 0)
        ai = sum(c * im[n - t] for t, c in enumerate(coef) if n - t >= 0)
        yr.append(_sat(ar >> shift, 18))
        yi.append(_sat(ai >> shift, 18))
    return yr, yi


def gaussian_taps(ntaps: int, bw_rel: float, scale: int = TW_ONE) -> List[int]:
    """Gaussian RBW filter: `bw_rel` = 3 dB bandwidth (two-sided) / input sample rate; DC gain = scale."""
    sigma_f = bw_rel / (2.0 * math.sqrt(2.0 * math.log(2.0)))
    sigma_t = 1.0 / (2.0 * math.pi * sigma_f)
    mid = (ntaps - 1) / 2.0
    w = [math.exp(-0.5 * ((t - mid) / sigma_t) ** 2) for t in range(ntaps)]
    total = sum(w)
    return [int(round(scale * v / total)) for v in w]


def power_ref(re: int, im: int) -> int:
    return float28(re * re + im * im)


def ad9226_ref(code: int, twos: bool = False) -> int:
    """12-bit AD9226 code -> stream sample (16 bit signed, left justified)."""
    v = code & 0xFFF
    v = (v - 0x1000 if v & 0x800 else v) if twos else v - 2048
    return v << 4


def spi_sar_ref(code: int) -> int:
    """16-bit unipolar SAR ADC code -> stream sample (0 .. 32767)."""
    return (code & 0xFFFF) >> 1


IIR_FRAC = 15                          # fraction bits of the IIR state (video_iir FW)
FFT_IQ_SHIFT = 4                       # 18-bit filter output -> FFT input


def video_iir_ref(powers: Sequence[int], k: int) -> List[int]:
    """State of the IIR video filter after each input: y = first value, then y += (p - y) >> k, kept with
    IIR_FRAC fraction bits (the shift rounds down); returned without the fraction."""
    out, state = [], None
    for p in powers:
        state = p << IIR_FRAC if state is None else state + (((p << IIR_FRAC) - state) >> k)
        out.append(state >> IIR_FRAC)
    return out


def if_power_x_ref(pattern: Sequence[int], nco_inc: int, r: int, shift: int, skip: int, n_avg: int,
                   iir_k: "int | None" = None, ovr: bool = False) -> Tuple[int, bool]:
    """One point of `if_power_x`: `if_power_ref` (iir_k None), or the IIR filter over the n_avg outputs after the
    skipped ones instead of their sum."""
    if iir_k is None:
        return if_power_ref(pattern, nco_inc, r, shift, skip, n_avg, ovr)
    n_avg = max(1, n_avg)
    powers, sat = [], bool(ovr)
    for k, (yi, yq, sat) in enumerate(iq_outputs(pattern, nco_inc, r, shift, ovr)):
        if k >= skip:
            powers.append(yi * yi + yq * yq)
        if k + 1 == skip + n_avg:
            break
    return float28(video_iir_ref(powers, iir_k)[-1]), sat


def ddc_ref(pattern: Sequence[int], nco_inc: int, ch_step: int, n_ch: int, r: int, shift: int, skip: int,
            n_avg: int, iir_k: "int | None" = None, ovr: bool = False) -> List[Tuple[int, bool]]:
    """(word, over-range) per channel of one table entry of `ddc_bank`: channel c at nco_inc + c * ch_step."""
    return [if_power_x_ref(pattern, (nco_inc + c * ch_step) & 0xFFFF_FFFF, r, shift, skip, n_avg, iir_k, ovr)
            for c in range(n_ch)]


def fft_mode_ref(frames: Sequence[Tuple[Sequence[int], Sequence[int]]], logn: int, hann: bool = False,
                 first_bin: int = 0, n_bins: int = 0) -> List[int]:
    """Result words of `fft_mode`: `frames` are (I, Q) lists of 2^logn filter outputs each. Word i is the power of
    bin (first_bin + i) mod N summed over the frames, as mantissa / exponent. n_bins 0 or above N: all N."""
    n = 1 << logn
    if not 0 < n_bins <= n:
        n_bins = n
    acc = [0] * n
    for re, im in frames:
        xr, xi = fft_ref([v << FFT_IQ_SHIFT for v in re], [v << FFT_IQ_SHIFT for v in im], logn, hann)
        for k in range(n):
            acc[k] += xr[k] * xr[k] + xi[k] * xi[k]
    return [float28(acc[(first_bin + i) % n]) for i in range(n_bins)]


CAPTURE_BITS = 12                      # bits of a sample that adc_capture keeps (its DW)


def capture_ref(samples: Sequence[int], ovr: Sequence[bool], dw: int = CAPTURE_BITS) -> List[int]:
    """Words of `adc_capture`: {over-range, the upper `dw` bits of the 16-bit stream sample}."""
    return [(int(bool(o)) << dw) | ((v & 0xFFFF) >> (16 - dw)) for v, o in zip(samples, ovr)]


def capture_decode(words: Sequence[int], dw: int = CAPTURE_BITS) -> Tuple[List[int], List[bool]]:
    """(stream samples, signed 16 bit with the dropped low bits 0, over-range flags) of capture words."""
    samples = []
    for w in words:
        v = (w & ((1 << dw) - 1)) << (16 - dw)
        samples.append(v - 0x1_0000 if v & 0x8000 else v)
    return samples, [bool(w >> dw & 1) for w in words]
