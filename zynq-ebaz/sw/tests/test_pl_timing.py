"""The timing script sw/tools/pl_timing.py (task L2) on the PL model. The model takes no time, so only the bookkeeping,
the register handling and the readings are checked, not the times."""
import sys
from pathlib import Path

import pytest

from sadiy import config
from sadiy_ebaz.platforms.ebaz_pl import EbazPlPlatform, engine_on
from sadiy_ebaz.regmap_toml import REGS

from test_point_groups import AD, Mixer, W

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import pl_timing  # noqa: E402


def engine_and_model():
    cfg = config.load()
    cfg["ad9226"] = {**cfg["ad9226"], **AD, "cic_r": "auto", "vbw_hz": 1000.0}
    mix = Mixer()
    plat = EbazPlPlatform(mix.m.read, mix.m.write, detector="ad9226", poll_s=0.0)
    return cfg, mix, engine_on(plat, cfg, sleep=lambda s: None)


def reg(mix, name):
    return mix.m.read(REGS[name].offset)


def test_the_breakdown_counts_settings_samples_and_waits():
    cfg, mix, engine = engine_and_model()
    engine.offload.vbw_hz = 0.0
    points = pl_timing._points(cfg, 100e6, 4e6, 41)
    single = pl_timing.time_sweep(engine, points, 0.0, 0.0, 2)
    grouped = pl_timing.time_sweep(engine, points, 0.0, W, 2)
    assert (single["settings"], grouped["settings"]) == (41, 2) and single["tables"] == 1
    assert single["waits"] == pytest.approx(41 * 150e-6) and grouped["waits"] == pytest.approx(2 * 150e-6)
    assert single["n"] == 4 and single["sampling"] == pytest.approx(41 * (4 + 4) * single["r"] / 50e6)
    assert single["unlocked"] == 0
    assert single["host"] == pytest.approx(single["wall"] - single["hw"] - single["read"])


def test_the_whole_script_puts_everything_back():
    cfg, mix, engine = engine_and_model()
    off = engine.offload
    before = (reg(mix, "T_MIN_US"), reg(mix, "T_SETTLE_US"), off.auto_r, off.group_window_hz, off.vbw_hz, engine.averages)
    lines = []
    assert pl_timing.run_timing(engine, cfg, f_hz=100e6, sweeps=1, out=lines.append, sizes=((4e6, 41),),
                                averages=(1, 16), waits=((200, 500), (50, 10)), jumps=(25e3, 5e6, 600e6), reads=3, settle_r=23) == 0
    assert (reg(mix, "T_MIN_US"), reg(mix, "T_SETTLE_US"), off.auto_r, off.group_window_hz, off.vbw_hz,
            engine.averages) == before
    text = "\n".join(lines)
    assert "CIC R 23)" in text and "T_MIN_US 100, T_SETTLE_US 50" in text and "600 MHz does not fit the range" in text
    assert text.count(" 4 MHz    41") == 2                      # without and with groups
    rows = [ln for ln in lines if ln.startswith(("  0.025 MHz", "  5.000 MHz"))]
    assert len(rows) == 6 and all("+0.00 dB" in ln for ln in rows)          # the model settles at once


def test_without_a_signal_the_wait_test_is_skipped():
    cfg, mix, engine = engine_and_model()
    lines = []
    assert pl_timing.run_timing(engine, cfg, f_hz=None, sweeps=1, out=lines.append, sizes=((4e6, 41),),
                                averages=(1,)) == 0
    assert lines[-1].startswith("3. skipped")
