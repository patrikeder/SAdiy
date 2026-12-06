"""FFT mode (task L6, register map 2.4) in the sweep, on the PL model: the pins act as a mixer (`test_point_groups`).
No board."""
import math
import sys
from pathlib import Path

import pytest
from sadiy_ebaz.fft_plan import plan_fft
from sadiy_ebaz.platforms.ebaz_pl import EbazPlPlatform, engine_on
from sadiy_ebaz.regmap_toml import REGS

from sadiy import config
from sadiy.core.freqplan import build_opposite_sweep, build_sweep
from sadiy.server import protocol
from sadiy.server.sweepd import Sweepd

from test_point_groups import AD, IF_HZ, PFD_HZ, Mixer, lo_settings, pts, rd

STEP = 10e3
START = 99e6
LEVEL = 24.0 + 20 * math.log10(1000 * 16 / 32768)         # the mixer's tone: amplitude 1000 codes
BIN = 50e6 / (4 * 512)


def fine(n=401):
    return build_sweep(START, START + (n - 1) * STEP, n, IF_HZ, "high", PFD_HZ)


def fft_bits(m):
    return rd(m, "FFT") & 1


def tone_at(points, offset_bins):
    """A signal at a bin centre of the first entry: its LO point, plus some bins."""
    plan = plan_fft(points, IF_HZ, 50e6, 1.5e6)
    return points[plan.centres[0]].f_rf_hz + offset_bins * plan.df_hz


@pytest.mark.parametrize("side", ["high", "low"])
@pytest.mark.parametrize("offset_bins", [20, -37])
def test_a_tone_reads_where_it_is_and_like_the_swept_mode(side, offset_bins):
    points = fine()
    if side == "low":
        points = build_opposite_sweep(points, IF_HZ, "high", PFD_HZ)[0]
    signal = tone_at(points, offset_bins)
    swept = Mixer(signal).sweeper(cic_r="auto")
    ref = swept.run_points(points, 0.0, 2)[0]
    fft = Mixer(signal).sweeper(cic_r="auto", fft=True)
    levels = fft.run_points(points, 0.0, 2)[0]
    assert fft.last_fft is not None and fft.last_fft.side == (1 if side == "high" else -1)
    assert len(levels) == len(ref) == len(points)
    peak = levels.index(max(levels))
    assert abs(points[peak].f_rf_hz - signal) <= STEP and abs(points[ref.index(max(ref))].f_rf_hz - signal) <= STEP
    assert levels[peak] == pytest.approx(LEVEL, abs=0.1) and max(ref) == pytest.approx(LEVEL, abs=0.5)
    assert max(v for p, v in zip(points, levels) if abs(p.f_rf_hz - signal) > 300e3) < LEVEL - 40


def test_one_entry_per_lo_setting_and_the_mode_off_afterwards():
    mix = Mixer(100e6)
    sw = mix.sweeper(cic_r="auto", fft=True)
    levels, unlocked, _att = sw.run_points(fine(), 0.0, 2)
    plan = sw.last_fft
    assert len(plan.centres) == 2 and plan.n_bins == 122
    assert lo_settings(sw.tables) == 2 and sum(1 for e in sw.tables[-1] if e.measure) == 2
    assert rd(mix.m, "POINT_COUNT") == 2 * 122
    assert fft_bits(mix.m) == 0 and rd(mix.m, "IF_NCO_STEP") == 0 and rd(mix.m, "IF_CIC") & 0xFFFF == 4
    assert len(unlocked) == len(levels) == 401 and not any(unlocked) and sw.last_overrange == [False] * 401
    info = sw.last_vbw
    assert (info["mode"], info["fft_size"], info["lo_settings"], info["n_avg"], info["points"]) == ("fft", 512, 2, 2, 401)
    assert info["rbw_hz"] == pytest.approx(1.44 * BIN) and info["sampling_s"] == pytest.approx(info["point_s"] * 401)
    uploads = sw.uploads
    sw.run_points(fine(), 0.0, 2)                              # equal points: the table stays
    assert sw.uploads == uploads


def test_wide_spacing_and_the_switch_sweep_as_before():
    mix = Mixer(100e6)
    sw = mix.sweeper(cic_r="auto", fft=True)
    sw.run_points(fine(), 0.0, 2)
    sw.run_points(build_sweep(98e6, 102e6, 21, IF_HZ, "high", PFD_HZ), 0.0, 2)          # 200 kHz steps
    assert sw.last_fft is None and sw.last_vbw["mode"] == "swept" and fft_bits(mix.m) == 0
    levels = sw.run_points(fine(), 0.0, 2)[0]
    assert sw.last_fft is not None and levels.index(max(levels)) == 100
    sw.fft_on = False
    levels = sw.run_points(fine(), 0.0, 2)[0]
    assert sw.last_fft is None and levels.index(max(levels)) == 100 and rd(mix.m, "POINT_COUNT") >= 401
    sw.fft_on = True
    sw.offload.has_fft = False                                  # a bitstream without the mode
    sw.run_points(fine(), 0.0, 2)
    assert sw.last_fft is None


def test_vbw_and_a_fixed_bandwidth():
    mix = Mixer(100e6)
    sw = mix.sweeper(cic_r="auto", fft=True, vbw_hz=2e3)
    sw.run_points(fine(), 0.0, 2)
    n = math.ceil(0.443 * 50e6 / (4 * 512 * 2e3))
    assert sw.last_vbw["n_avg"] == n and sw.last_vbw["effective_hz"] == pytest.approx(0.443 * 50e6 / (4 * 512 * n))
    assert rd(mix.m, "N_AVG") == n
    fixed = Mixer(100e6).sweeper(cic_r=250, fft=True)           # 105 kHz wide asked: 128 points
    fixed.run_points(fine(), 0.0, 2)
    assert fixed.last_vbw["fft_size"] == 128


def test_a_long_sweep_runs_as_several_tables():
    points = fine(1201)                                         # 12 MHz: 5 LO settings
    sw = Mixer(105e6, result_aw=8).sweeper(cic_r="auto", fft=True)      # 256 result words: 2 settings per table
    levels = sw.run_points(points, 0.0, 1)[0]
    assert sw.chunks == 3 and len(levels) == 1201
    assert abs(points[levels.index(max(levels))].f_rf_hz - 105e6) <= STEP


def test_unlocked_covers_the_points_of_the_setting():
    mix = Mixer(100e6)
    sw = mix.sweeper(cic_r="auto", fft=True)
    mix.m.lock_model = lambda index, word: index != 122         # the second entry's first word
    unlocked = sw.run_points(fine(), 0.0, 2)[1]
    assert unlocked == (sw.last_fft.entry_of == 1).tolist() and any(unlocked) and not all(unlocked)


def test_a_failed_sweep_and_a_new_start_leave_the_mode_off():
    mix = Mixer(100e6)
    sw = mix.sweeper(cic_r="auto", fft=True)

    def fail(n_avg):
        assert fft_bits(mix.m) == 1
        raise TimeoutError("sweep did not finish")

    sw.offload.run = fail
    with pytest.raises(TimeoutError):
        sw.run_points(fine(), 0.0, 2)
    assert fft_bits(mix.m) == 0
    mix.m.write(REGS["FFT"].offset, 1)                          # left on by an interrupted program
    mix.sweeper()
    assert fft_bits(mix.m) == 0


def test_the_timeout_estimate_covers_the_frames():
    sw = Mixer(100e6).sweeper(cic_r="auto", fft=True)
    sw.run_points(fine(), 0.0, 2)
    off = sw.offload
    off.configure_if(**sw._setup)
    off.set_fft((12, 4096 - 61, 122))
    assert off.words_per_entry == 122
    assert off.estimated_s(4000) > 2 * 4000 * (4096 * 4 / 50e6)  # two entries of 4000 long frames
    off.set_fft(None)
    assert off.words_per_entry == 1


def test_config_switches_it_on():
    cfg = config.load()
    assert cfg["ad9226"]["fft"] is False
    for asked in (True, False):
        mix = Mixer(100e6)
        cfg["ad9226"] = {**cfg["ad9226"], **AD, "cic_r": "auto", "fft": asked}
        plat = EbazPlPlatform(mix.m.read, mix.m.write, detector="ad9226", poll_s=0.0)
        engine = engine_on(plat, cfg, sleep=lambda s: None)
        engine.run(fine(), 0.0)
        assert (engine.offload.last_fft is not None) == asked


def test_sweepd_switches_the_mode():
    mix = Mixer(100e6)
    cfg = config.load()
    cfg["ad9226"] = {**cfg["ad9226"], **AD, "cic_r": "auto"}
    plat = EbazPlPlatform(mix.m.read, mix.m.write, detector="ad9226", poll_s=0.0)
    d = Sweepd(cfg, engine_on(plat, cfg, sleep=lambda s: None))
    assert d.settings["fft"] is False and d.apply({"cmd": "status"})["vbw"]["fft_available"] is True
    assert d.apply({"cmd": "set", "start_hz": 99e6, "stop_hz": 103e6, "points": 401, "auto_atten": False, "fft": True,
                    "averages": 1})["ok"]
    info = protocol.decode_frame(d.step())[0]["vbw"]
    assert info["mode"] == "fft" and info["sampling_s"] == pytest.approx(401 * info["point_s"])
    assert "FFT 512 (2 LO settings" in d._video_text() and "1 frames" in d._video_text()
    assert d.apply({"cmd": "set", "fft": False})["ok"]
    assert protocol.decode_frame(d.step())[0]["vbw"]["mode"] == "swept" and "FFT" not in d._video_text()
    d.shutdown()


def test_board_check_script_on_the_model():
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
    import pl_fft_check

    cfg = config.load()
    cfg["ad9226"] = {**cfg["ad9226"], **AD, "cic_r": "auto"}
    cfg["sweep"]["averages"] = 1
    mix = Mixer(100e6)
    plat = EbazPlPlatform(mix.m.read, mix.m.write, detector="ad9226", poll_s=0.0)
    engine = engine_on(plat, cfg, sleep=lambda s: None)
    lines = []
    assert pl_fft_check.run_check(engine, cfg, f_hz=100e6, sweeps=1, out=lines.append, spans=((4e6, 401),)) == 0
    rows = [line.split() for line in lines[2:8]]
    assert [round(float(r[0]) / 100) for r in rows] == [-14, -7, 0, 7, 14, 7]
    assert all(abs(float(r[-2])) < 0.3 for r in rows[:5]), lines
    assert abs(float(rows[5][-2])) < 0.3, lines                     # half a bin: the window's dip is corrected
    assert lines[9].split()[:4] == ["4", "MHz", "401", "2"] and engine.offload.fft_on is False
    engine.offload.offload.has_fft = False
    lines.clear()
    assert pl_fft_check.run_check(engine, cfg, f_hz=100e6, out=lines.append) == 1 and "map 2.4" in lines[0]


def test_result_words_split_as_the_platform_does():
    import numpy as np
    import random

    from sadiy_ebaz.platform import OffloadResult
    from sadiy_ebaz.reg_offload import result_from_words

    words = [random.Random(k).getrandbits(32) for k in range(500)]
    ref = OffloadResult.from_result_words(words, 4, err_lock=True)
    assert result_from_words(words, 4, aborted=False, err_lock=True) == ref
    arr = result_from_words(words, 4, aborted=False, err_lock=True, arrays=True)
    assert arr.sums.tolist() == ref.sums and arr.unlocked.tolist() == ref.unlocked
    assert arr.overrange.tolist() == ref.overrange and arr.sums.dtype == np.int64


def test_the_board_reads_the_result_port_in_one_call(tmp_path):
    from sadiy_ebaz.devmem import DevMemRegs

    f = tmp_path / "mem"
    f.write_bytes(bytes(4096))
    with DevMemRegs(0, path=str(f)) as regs:
        regs.write(0x10, 0xDEADBEEF)
        assert regs.read_repeated(0x10, 3) == [0xDEADBEEF] * 3 and regs.read_repeated(0x10, 0) == []
        with pytest.raises(ValueError):
            regs.read_repeated(0x11, 1)
