"""The resolution bandwidth setting of the FFT mode (`fft_rbw_hz`), on the PL model. No board."""
import sys
from pathlib import Path

import numpy as np
import pytest
from sadiy_ebaz.platforms.ebaz_pl import EbazPlPlatform, engine_on

from sadiy import config
from sadiy.ui.sa_core import FFT_RBW_CHOICES

from test_point_groups import AD, W, Mixer, pts


def sweeper(**kw):
    args = {**AD, "cic_r": "auto", "fft": True, "channels": 4, **kw}
    return Mixer(table_aw=13, result_aw=14).sweeper(window=W, **args)


@pytest.mark.parametrize("rbw_hz, size", list(zip(FFT_RBW_CHOICES, (512, 128, 256, 512, 1024, 2048, 4096))))
def test_every_choice_of_the_gui_gives_its_frame_length(rbw_hz, size):
    sw = sweeper(fft_rbw_hz=rbw_hz)
    plan = sw._fft_plan(pts(), 100e3 if rbw_hz == FFT_RBW_CHOICES[1] else 10e3)
    if rbw_hz:
        assert 1 << plan.logn == size and plan.width_hz == pytest.approx(rbw_hz)


def test_a_narrow_rbw_shows_a_narrower_tone_at_the_same_place():
    points = pts(99.9e6, 100.1e6, 81)                          # 2.5 kHz steps
    wide, narrow = sweeper(), sweeper(fft_rbw_hz=4394.53125)
    a = np.array(wide.run_points(points, 0.0, 4)[0])
    b = np.array(narrow.run_points(points, 0.0, 4)[0])
    assert wide.last_vbw["fft_size"] == 512 and narrow.last_vbw["fft_size"] == 4096
    assert a.argmax() == pytest.approx(40, abs=5) and b.argmax() == pytest.approx(40, abs=1)
    assert b.max() == pytest.approx(a.max(), abs=1.5)
    assert b[40 + 8] < b.max() - 40 and a[40 + 8] > a.max() - 15          # 20 kHz away


def test_changing_the_rbw_between_sweeps_takes_effect_and_the_swept_mode_is_not_touched():
    sw = sweeper()
    points = pts()
    sw.run_points(points, 0.0, 4)
    uploads = sw.uploads
    sw.fft_rbw_hz = 8789.0625
    levels = sw.run_points(points, 0.0, 4)[0]
    assert sw.last_vbw["fft_size"] == 2048 and sw.uploads > uploads and levels.index(max(levels)) == 20
    sw.fft_on = False
    sw.run_points(points, 0.0, 4)
    other = sweeper()
    other.fft_on = False
    other.run_points(points, 0.0, 4)
    assert sw.last_fft is None and sw.cic_r == other.cic_r


def test_a_long_sweep_at_the_narrowest_rbw_runs_in_several_tables():
    points = pts(60e6, 160e6, 1001)                             # 100 kHz steps, 35 LO settings of 982 words
    sw = sweeper(fft_rbw_hz=4394.53125)
    levels = sw.run_points(points, 0.0, 1)[0]
    assert len(levels) == 1001 and sw.last_vbw["fft_size"] == 4096
    # without the chain's low-pass the model's ADC aliases give further full-scale responses, so look at the signal
    assert max(levels[399:402]) == pytest.approx(max(levels), abs=1.5)
    assert sw.last_fft.words > 16384 and sw.chunks > 1


@pytest.mark.parametrize("bad", [-1.0, float("inf"), float("nan")])
def test_an_rbw_out_of_range_is_refused(bad):
    with pytest.raises(ValueError, match="fft_rbw_hz"):
        sweeper(fft_rbw_hz=bad)


def test_config_and_the_check_script():
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
    import pl_fft_check

    cfg = config.load()
    assert cfg["ad9226"]["fft_rbw_hz"] == 0
    cfg["ad9226"] = {**cfg["ad9226"], **AD, "cic_r": "auto", "fft_rbw_hz": 8789.0625}
    mix = Mixer(table_aw=13, result_aw=14)
    plat = EbazPlPlatform(mix.m.read, mix.m.write, detector="ad9226", poll_s=0.0)
    engine = engine_on(plat, cfg, sleep=lambda s: None)
    assert engine.offload.fft_rbw_hz == 8789.0625
    lines = []
    assert pl_fft_check.run_check(engine, cfg, f_hz=100e6, sweeps=1, out=lines.append, spans=((4e6, 401),),
                                  rbw_hz=4394.53125) == 0
    assert "FFT RBW 4.39453 kHz" in lines[0] and engine.offload.fft_rbw_hz == 8789.0625
