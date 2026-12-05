"""Capture buffer access (reg_offload, map 2.2) and the board tool sw/tools/pl_capture.py, on the PL model."""
import math
import runpy
from pathlib import Path

import pytest

from sadiy_ebaz import capture, devmem, dspref
from sadiy_ebaz.ebaz_pl_model import PlModel
from sadiy_ebaz.reg_offload import RegOffload
from sadiy_ebaz.regmap_toml import REGS

TOOL = runpy.run_path(str(Path(__file__).resolve().parents[1] / "tools" / "pl_capture.py"))
DEPTH = 1 << 14


def tone_pins(n):
    """The AD9226 module's offset binary code of a 10.7 MHz tone 20 dB below full scale."""
    return 2048 + int(round(204.7 * math.sin(2 * math.pi * 10.7e6 / 50e6 * n))), False


def offload_on(model, **kw):
    return RegOffload(model.read, model.write, sleep=lambda s: None, **kw)


def test_the_ramp_check_passes_and_restores_the_front_end():
    off = offload_on(PlModel())
    assert off.has_capture
    off.configure_if(nco_inc=1, cic_r=217, cic_shift=8, cic_skip=4)
    before = off.front_end_state()
    lines = []
    assert TOOL["check_ramp"](off, div=2, out=lines.append) == 0
    assert lines == [f"ramp: {DEPTH} samples, all in order"] and off.front_end_state() == before


def test_a_broken_ramp_is_reported():
    codes = [c % 4096 for c in range(4000, 4200)]                   # the generator's ramp across its wrap
    good = [(int(c == 4095) << 12) | ((c ^ 0x800) & 0xFFF) for c in codes]
    assert TOOL["ramp_errors"](good) == []                                     # OTR on the top code
    assert "sample 50: 0x" in TOOL["ramp_errors"](good[:50] + good[51:])[0]    # one sample missing
    lost = list(good)
    lost[95] &= 0xFFF                                                           # the over-range bit of the top code
    assert TOOL["ramp_errors"](lost) == ["sample 95: over-range 0 at 0x7FF"]
    assert TOOL["ramp_errors"]([0] * 100)[-1] == "... 99 errors in all"


def test_a_tone_at_the_pins_is_saved_and_reads_right(tmp_path):
    model = PlModel()
    model.fe_pins = tone_pins
    off = offload_on(model)
    off.configure_fe(src=2)
    lines = []
    path = TOOL["take"](off, fs_hz=50e6, full_scale_dbm=24.0, path=tmp_path / "t", note="n", out=lines.append)
    c = capture.load(path)
    report = capture.analyze(c["samples"], c["ovr"], c["fs_hz"], c["full_scale_dbm"])
    assert len(c["samples"]) == DEPTH and report.peak_hz == pytest.approx(10.7e6, abs=3e3)
    assert report.peak_dbm == pytest.approx(4.0, abs=0.1) and "strongest line 10.7000 MHz" in "\n".join(lines)


def test_over_range_arrives_with_its_sample():
    model = PlModel()
    model.fe_pins = lambda n: (4095, True) if n == 5 else (2048, False)
    off = offload_on(model)
    off.configure_fe(src=2)
    samples, ovr = dspref.capture_decode(off.capture(8))
    assert ovr == [False] * 5 + [True] + [False] * 2 and samples == [0] * 5 + [2047 * 16] + [0] * 2
    assert off.capture_status()["ovr_seen"] == 1


def test_a_shorter_capture_and_the_limits():
    off = offload_on(PlModel())
    off.configure_fe(src=1)
    assert len(off.capture(100)) == 100 and len(off.capture()) == DEPTH
    assert dspref.capture_decode(off.capture(1))[0] == [(0 - 2048) * 16]
    with pytest.raises(ValueError):
        off.capture(DEPTH + 1)


def test_without_samples_it_times_out_and_clears():
    ticks = iter(range(10**6))
    off = offload_on(PlModel(), clock=lambda: next(ticks) * 0.1)        # front end off: nothing delivers
    with pytest.raises(TimeoutError, match="is the ADC front end on"):
        off.capture()
    assert off.capture_status()["busy"] == 0


def test_a_bitstream_without_the_buffer_is_refused():
    model = PlModel()
    mask = REGS["FEATURES"].fields["capture"].mask
    read = lambda a: model.read(a) & (~mask if a == REGS["FEATURES"].offset else 0xFFFFFFFF)  # noqa: E731
    off = RegOffload(read, model.write)
    assert not off.has_capture
    with pytest.raises(RuntimeError, match="2.2"):
        off.capture()


@pytest.fixture
def board(monkeypatch):
    """The tool's `main` with the PL model behind /dev/mem."""
    model = PlModel()
    model.fe_pins = tone_pins
    model.ld_now = True

    class Regs:
        def __init__(self, base, *a, **kw):
            self.read, self.write = model.read, model.write

        def close(self):
            pass

    monkeypatch.setattr(devmem, "DevMemRegs", Regs)
    return model


def test_the_tool_checks_the_ramp(board, capsys):
    assert TOOL["main"](["--ramp"]) == 0
    assert "all in order" in capsys.readouterr().out


def test_the_tool_captures_the_pins_without_the_lo(board, tmp_path, capsys):
    assert TOOL["main"](["--out", str(tmp_path / "pins")]) == 0
    c = capture.load(tmp_path / "pins.npz")
    assert c["note"] == "ADC pins, LO not tuned" and len(c["samples"]) == DEPTH
    assert not board.spi_words and "strongest line 10.7000 MHz" in capsys.readouterr().out


def test_the_tool_tunes_the_lo_and_switches_it_off_again(board, tmp_path, capsys):
    assert TOOL["main"](["--rf-mhz", "100", "--out", str(tmp_path / "rf")]) == 0
    out = capsys.readouterr().out
    # the pins' tone is 4 dBm at the ADC: the sweep says so referred to the input, the capture directly
    assert "LO tuned for 100 MHz" in out and "(4.0 dBm at the ADC input)" in out and "at 4.0 dBm (ADC input)" in out
    assert capture.load(tmp_path / "rf.npz")["note"] == "RF 100 MHz, attenuation 0 dB, LO tuned"
    r4 = [w for w in board.spi_words if w & 7 == 4][-1]             # the last word of R4 ...
    assert not r4 & (1 << 5) and not r4 & (1 << 8)                  # ... has both RF outputs off
