"""Several points per LO setting (task L3, docs/vbw-plan.md) on the PlModel. The pins of the model act as a mixer:
the IF is |LO - signal|, with the LO decoded from the words the engine last sent to the ADF4351. No board."""
import math
import sys
from pathlib import Path

import pytest
from sadiy_ebaz.ebaz_pl_model import PlModel
from sadiy_ebaz.offload_sweep import IfSweep, group_points, plan_chunks
from sadiy_ebaz.platforms.ebaz_pl import EbazPlPlatform, engine_on
from sadiy_ebaz.regmap_toml import REGS

from sadiy import config
from sadiy.core.freqplan import SweepPoint, build_opposite_sweep, build_sweep
from sadiy.drivers.adf4351 import Adf4351

IF_HZ, FS_HZ, PFD_HZ, W = 10.7e6, 50e6, 25e6, 1.5e6
AD = {"div": 2, "phase": 1, "cic_r": 64, "skip": 4, "full_scale_dbm": 24.0}


def lo_of(words):
    """Output frequency the ADF4351 is at after these words."""
    last = {w & 7: w for w in words}
    int_n, frac = (last[0] >> 15) & 0xFFFF, (last[0] >> 3) & 0xFFF
    mod, div = (last[1] >> 3) & 0xFFF, 1 << ((last[4] >> 20) & 7)
    return PFD_HZ * (int_n + frac / mod) / div


class Mixer:
    def __init__(self, signal_hz=100e6, amp=1000, **model_kw):
        self.signal_hz, self.amp = signal_hz, amp
        self.m = PlModel(**model_kw)
        self.m.ld_now, self.m.pcf_address, self.m.fe_pins = True, 0x25, self._pins
        self._seen = (None, 0.0)

    def _pins(self, n):
        count = len(self.m.spi_words)
        if self._seen[0] != count:
            words = self.m.spi_words
            self._seen = (count, abs(lo_of(words) - self.signal_hz) if {0, 1, 4} <= {w & 7 for w in words} else 0.0)
        return int(round(2048 + self.amp * math.sin(2 * math.pi * self._seen[1] / FS_HZ * n + 0.3))), False

    def sweeper(self, window=W, **kw):
        plat = EbazPlPlatform(self.m.read, self.m.write, detector="ad9226", poll_s=0.0)
        synth = Adf4351(plat.synth_link(), pfd_hz=PFD_HZ)
        sw = IfSweep(plat.offload(), synth, if_hz=IF_HZ, group_window_hz=window, **{**AD, **kw})
        sw.tables = []
        real = sw.offload.upload
        sw.offload.upload = lambda entries: (sw.tables.append(list(entries)), real(entries))[1]
        return sw


def pts(start=98e6, stop=102e6, n=41):
    return build_sweep(start, stop, n, IF_HZ, "high", PFD_HZ)


def rd(m, name):
    return m.read(REGS[name].offset)


def lo_settings(tables):
    return sum(1 for t in tables for e in t if e.spi_en and e.measure)


# ---- the grouping ----------------------------------------------------------------------------------------------
def test_groups_centre_the_lo_and_stay_in_the_window():
    g = group_points(pts(), IF_HZ, W)                       # 100 kHz steps: 31 points in 3 MHz
    assert g.size == 31 and g.groups == ((0, 31), (31, 41))
    assert g.side == 1 and g.if0_hz == pytest.approx(IF_HZ + 1.5e6) and g.step_hz == pytest.approx(-100e3)
    assert g.lo_hz(98e6) == pytest.approx(99.5e6 + IF_HZ)                  # centre of 98.0 .. 101.0 MHz


def test_low_side_points_step_the_if_up():
    other, _have = build_opposite_sweep(pts(), IF_HZ, "high", PFD_HZ)
    g = group_points(other, IF_HZ, W)
    assert g.side == -1 and g.if0_hz == pytest.approx(IF_HZ - 1.5e6) and g.step_hz == pytest.approx(100e3)
    assert g.lo_hz(98e6) == pytest.approx(99.5e6 - IF_HZ)


def test_a_gap_ends_a_group():
    p = pts()
    g = group_points(p[:5] + p[9:20], IF_HZ, W)
    assert g.groups == ((0, 5), (5, 16))


@pytest.mark.parametrize("points, window", [
    (build_sweep(30e6, 480e6, 11, IF_HZ), W),               # 45 MHz steps: wider than the window
    (pts(), 0.0),                                           # off
    (pts()[:1], W),                                         # one point
    ([SweepPoint(1e8, 1e8 + 9e6, None), SweepPoint(1.001e8, 1.001e8 + 9e6, None)], W),     # LO not at the IF
])
def test_nothing_to_group(points, window):
    assert group_points(points, IF_HZ, window) is None


def test_chunks_do_not_split_a_group():
    words = [[0x00000000 | (k << 15)] for k in range(5)]
    assert plan_chunks(words, None, 8, sizes=[4, 4, 4, 4, 2]) == [(0, 2), (2, 4), (4, 5)]
    assert plan_chunks(words, 7, None, sizes=[4, 4, 4, 4, 2]) == [(0, 1), (1, 2), (2, 3), (3, 5)]
    with pytest.raises(ValueError):
        plan_chunks(words, None, 3, sizes=[4, 4, 4, 4, 2])


# ---- on the model ----------------------------------------------------------------------------------------------
def test_table_and_registers():
    mix = Mixer()
    sw = mix.sweeper()
    sw.run_points(pts(), 0.0, 4)
    table = sw.tables[-1]
    leads = [e for e in table if e.measure and e.spi_en]
    followers = [e for e in table if e.measure and not e.spi_en]
    assert len(leads) == 2 and len(followers) == 39
    assert all(e.nco_restart and not e.no_wait for e in leads) and table[0].att_en
    assert all(e.no_wait and not (e.att_en or e.nco_restart or e.skip_lock) for e in followers)
    assert rd(mix.m, "IF_NCO") == int(round(12.2e6 / FS_HZ * 2 ** 32))
    assert rd(mix.m, "IF_NCO_STEP") == (1 << 32) - int(round(100e3 / FS_HZ * 2 ** 32))     # negative
    uploads = sw.uploads
    sw.run_points(pts(), 0.0, 4)
    assert sw.uploads == uploads                                             # cached as before


def test_the_grouping_is_made_again_only_when_it_has_to_be():
    sw = Mixer().sweeper()
    sw.run_points(pts(), 0.0, 4)
    first = sw.last_groups
    sw.run_points(pts(), 0.0, 4)                           # equal points, a new list
    assert sw.last_groups is first and first.size == 31
    newest = pts()
    uploads = sw.uploads
    sw.run_points(newest, 0.0, 4)                          # the caches hold on to the newest equal points
    assert sw.uploads == uploads and sw._grouped[0][0][5] is newest[5]
    assert sw._plan_key[0][5] is newest[5] and sw._key[0][5] is newest[5]
    sw.group_window_hz = 1.0e5
    sw.run_points(pts(), 0.0, 4)
    assert sw.last_groups.size == 3
    sw.run_points(pts()[:20], 0.0, 4)
    assert sw.last_groups.groups[-1][1] == 20
    sw.group_window_hz = 0.0
    sw.run_points(pts()[:20], 0.0, 4)
    assert sw.last_groups is None


@pytest.mark.parametrize("other_side", [False, True])
def test_grouped_and_ungrouped_read_the_same(other_side):
    points = pts()
    if other_side:
        points, _have = build_opposite_sweep(points, IF_HZ, "high", PFD_HZ)
    plain = Mixer().sweeper(window=0.0)
    grouped = Mixer().sweeper()
    a = plain.run_points(points, 0.0, 4)[0]
    b = grouped.run_points(points, 0.0, 4)[0]
    assert lo_settings(plain.tables) == len(points) == 41 and lo_settings(grouped.tables) == 2
    assert max(a) == pytest.approx(24.0 + 20 * math.log10(1000 / 2048), abs=0.2)           # the tone is found
    assert a.index(max(a)) == b.index(max(b)) == 20                                        # at 100 MHz
    for x, y in zip(a, b):
        if x > -20:                      # down to 38 dB below the tone; further out the IF itself shows in the skirt
            assert y == pytest.approx(x, abs=0.2)
        else:
            assert y < -19


def test_a_group_larger_than_the_core_is_made_smaller():
    mix = Mixer(table_aw=4, result_aw=3)                    # 16 entries, 8 results
    sw = mix.sweeper()
    levels = sw.run_points(pts(), 0.0, 4)[0]
    assert sw.last_groups.size == 8 and sw.chunks == 6 and len(levels) == 41
    assert levels.index(max(levels)) == 20 and all(len(t) <= 16 for t in sw.tables)
    assert sum(1 for t in sw.tables for e in t if e.measure) == 41


def test_unlocked_is_copied_to_the_whole_group():
    mix = Mixer()
    sw = mix.sweeper()
    mix.m.lock_model = lambda index, word: index != 31      # the second group's first point
    unlocked = sw.run_points(pts(), 0.0, 4)[1]
    assert unlocked == [False] * 31 + [True] * 10


def test_a_core_without_the_feature_gets_no_groups(caplog):
    caplog.set_level("INFO", logger="sadiy.ebaz_pl")
    mix = Mixer()
    real = mix.m.read
    mix.m.read = lambda off: 0 if off == REGS["FEATURES"].offset else real(off)
    sw = mix.sweeper()
    sw.run_points(pts(), 0.0, 4)
    assert not sw.offload.point_group and sw.last_groups is None and lo_settings(sw.tables) == 41
    assert not any(e.nco_restart or e.no_wait for e in sw.tables[-1]) and rd(mix.m, "IF_NCO_STEP") == 0
    assert "no point groups" in caplog.text


def test_wide_steps_after_a_grouped_sweep_go_back_to_a_fixed_if():
    mix = Mixer()
    sw = mix.sweeper()
    sw.run_points(pts(), 0.0, 4)
    sw.run_points(build_sweep(30e6, 480e6, 11, IF_HZ, "high", PFD_HZ), 0.0, 4)
    assert sw.last_groups is None and rd(mix.m, "IF_NCO_STEP") == 0 and rd(mix.m, "IF_NCO") == 919123001
    assert not any(e.nco_restart or e.no_wait for e in sw.tables[-1])


def test_the_response_hook_corrects_by_if_offset():
    flat, hooked = Mixer().sweeper(), Mixer().sweeper()
    hooked.if_response = lambda offset: offset / 1e6        # +1 dB per MHz above the IF
    a = flat.run_points(pts(), 0.0, 4)[0]
    b = hooked.run_points(pts(), 0.0, 4)[0]
    assert a[0] - b[0] == pytest.approx(1.5) and a[30] - b[30] == pytest.approx(-1.5)


@pytest.mark.parametrize("window", [-1.0, 10.7e6, 15e6])
def test_a_window_that_leaves_the_adc_band_is_refused(window):
    with pytest.raises(ValueError, match="group_window_hz"):
        Mixer().sweeper(window=window)


def test_config_switches_grouping_on_and_off():
    cfg = config.load()
    assert cfg["ad9226"]["group_window_hz"] == W
    cfg["ad9226"] = {**cfg["ad9226"], **AD}
    for window in (W, 0):
        cfg["ad9226"]["group_window_hz"] = window
        mix = Mixer()
        plat = EbazPlPlatform(mix.m.read, mix.m.write, detector="ad9226", poll_s=0.0)
        assert engine_on(plat, cfg, sleep=lambda s: None).offload.group_window_hz == window


# ---- the board check script -------------------------------------------------------------------------------------
def test_board_check_script_on_the_model():
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
    import pl_group_check

    cfg = config.load()
    cfg["ad9226"] = {**cfg["ad9226"], **AD, "cic_r": "auto"}
    mix = Mixer()
    plat = EbazPlPlatform(mix.m.read, mix.m.write, detector="ad9226", poll_s=0.0)
    engine = engine_on(plat, cfg, sleep=lambda s: None)
    lines = []
    levels = pl_group_check.check_levels(engine, cfg, 100e6, 100e3, W, 0.0, 1)
    assert [r["offset_hz"] for r in levels] == pytest.approx([1.5e6, 0.8e6, 0.0, -0.7e6, -1.5e6])
    assert all(r["grouped"] == pytest.approx(r["single"], abs=0.1) for r in levels)
    pl_group_check.report(levels, [], lines.append)
    assert any("+1.50 MHz" in line for line in lines)
    assert engine.offload.group_window_hz == W
    mix.m.read = (lambda real: lambda off: 0 if off == REGS["FEATURES"].offset else real(off))(mix.m.read)
    old = engine_on(EbazPlPlatform(mix.m.read, mix.m.write, detector="ad9226", poll_s=0.0), cfg, sleep=lambda s: None)
    assert pl_group_check.run_check(old, cfg, f_hz=100e6, out=lines.append) == 1


@pytest.mark.parametrize("table_aw, tables", [(13, 1), (12, 2)])
def test_board_check_long_sweep(table_aw, tables):
    """`--depth`: 4001 points without groups are one table of 8192 (map 2.2), two of 4096."""
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
    import pl_group_check

    cfg = config.load()
    cfg["ad9226"] = {**cfg["ad9226"], **AD, "cic_r": 8}           # a short filter keeps the model quick
    mix = Mixer(table_aw=table_aw)
    engine = engine_on(EbazPlPlatform(mix.m.read, mix.m.write, detector="ad9226", poll_s=0.0), cfg, sleep=lambda s: None)
    lines = []
    assert pl_group_check.run_depth(engine, cfg, f_hz=100e6, sweeps=1, out=lines.append) == 0
    assert lines[0] == f"core: sweep table {1 << table_aw} entries, result memory {1 << mix.m.result_aw} points"
    assert lines[1].startswith(f"4001 points, 100 MHz, no groups: {tables} table{'s' if tables > 1 else ''} per sweep")
    assert "0 unlocked" in lines[1] and lines[2].startswith("at the signal   100.0") and lines[3].startswith("strongest point ")
    # the model's mixer has no filter: the signal, its image (IF 10.7 MHz) and the aliases of 50 MS/s all respond
    assert min(abs(float(lines[3].split()[2]) - f) for f in (100.0, 78.6, 128.6, 121.4)) < 0.05, lines[3]
    assert engine.offload.group_window_hz == W
