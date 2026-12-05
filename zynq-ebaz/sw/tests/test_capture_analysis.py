"""Analysis of raw ADC captures (sadiy_ebaz/capture.py), on samples made the way the capture buffer stores them."""
import math

import numpy as np
import pytest

from sadiy_ebaz import capture, dspref

FS = 50e6
FULL = 24.0
N = 16384


def captured(freq_hz, amplitude, ovr_above=None, noise=0.0, offset=0.0):
    """A tone through `adc_capture`'s reference: 12-bit words, decoded again."""
    t = np.arange(N) / FS
    v = offset + amplitude * np.sin(2 * math.pi * freq_hz * t) + noise * np.random.default_rng(1).standard_normal(N)
    stream = [int(max(-32768, min(32767, round(float(s))))) for s in v]
    ovr = [ovr_above is not None and abs(float(s)) > ovr_above for s in v]
    return dspref.capture_decode(dspref.capture_ref(stream, ovr))


@pytest.mark.parametrize("freq", [10.7e6, 10.7005e6, 1.2345e6, 19.9e6])
def test_a_tone_reads_its_frequency_and_level(freq):
    amplitude = 32767 * 10 ** (-20 / 20)
    samples, ovr = captured(freq, amplitude)
    r = capture.analyze(samples, ovr, FS, FULL)
    assert r.peak_hz == pytest.approx(freq, abs=0.2 * FS / N)
    assert r.peak_dbm == pytest.approx(FULL - 20, abs=0.1)
    assert r.rms_dbm == pytest.approx(FULL - 20, abs=0.1)
    assert r.at_limit == 0 and r.overrange == 0 and r.n == N


def test_dc_is_not_taken_for_the_signal():
    samples, ovr = captured(10.7e6, 300, offset=4000)
    r = capture.analyze(samples, ovr, FS, FULL)
    assert r.peak_hz == pytest.approx(10.7e6, abs=FS / N) and r.mean == pytest.approx(4000, abs=20)


def test_clipping_and_over_range_are_counted():
    samples, ovr = captured(10.7e6, 40000, ovr_above=32767)
    r = capture.analyze(samples, ovr, FS, FULL)
    assert r.maximum == capture.STREAM_MAX_12 and r.minimum == -32768
    assert r.at_limit > 0.3 * N and r.overrange > 0.3 * N


def test_the_report_names_the_peak():
    samples, ovr = captured(10.7e6, 3277)
    text = "\n".join(capture.analyze(samples, ovr, FS, FULL).lines())
    assert "10.7000 MHz at 4.0 dBm" in text


def test_a_capture_file_reads_back(tmp_path):
    samples, ovr = captured(10.7e6, 40000, ovr_above=32767)
    path = capture.save(tmp_path / "cap", samples, ovr, FS, FULL, note="generator at 100 MHz")
    assert path.name == "cap.npz"
    back = capture.load(path)
    assert back["samples"].tolist() == samples and back["ovr"].tolist() == ovr
    assert back["fs_hz"] == FS and back["full_scale_dbm"] == FULL and back["note"] == "generator at 100 MHz"


def test_too_few_samples_are_refused():
    with pytest.raises(ValueError):
        capture.spectrum([1, 2, 3], FS, FULL)


def test_the_pc_viewer_prints_the_report(tmp_path, capsys):
    import runpy
    from pathlib import Path

    viewer = runpy.run_path(str(Path(__file__).resolve().parents[1] / "pc" / "show_capture.py"))
    samples, ovr = captured(10.7e6, 3277)
    path = capture.save(tmp_path / "cap", samples, ovr, FS, FULL, note="a note")
    assert viewer["main"]([str(path), "--no-plot"]) == 0
    out = capsys.readouterr().out
    assert out.startswith("a note\n16384 samples at 50 MS/s") and "10.7000 MHz" in out
    assert viewer["main"]([str(tmp_path / "missing.npz")]) == 2
