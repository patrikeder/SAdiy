"""Parallel down-converter channels (task L5, register map 2.3) in the software, on the PL model. Until RTL's 2.3 is
on main this file brings a stand-in: the registers as RTL announced them (2026-12-05), added to REGS only where
regmap.toml does not have them, and a PlModel that stores `n_ch` result words per measured entry. No board."""
import inspect
import sys
from pathlib import Path

import pytest
from sadiy_ebaz.ebaz_pl_model import _END_TABLE_FULL, PlModel
from sadiy_ebaz.dspref import if_power_ref
from sadiy_ebaz.offload_sweep import plan_chunks
from sadiy_ebaz.platform import SUM_MASK
from sadiy_ebaz.platforms.ebaz_pl import EbazPlPlatform, engine_on
from sadiy_ebaz.regmap_toml import REGS, Field, Reg

from sadiy import config
from sadiy.core.freqplan import build_sweep

from test_point_groups import AD, IF_HZ, PFD_HZ, W, Mixer, pts, rd

K = 4
REAL_MODEL = "ddc_k" in inspect.signature(PlModel).parameters      # the model of map 2.3


@pytest.fixture(autouse=True)
def map_2_3(monkeypatch):
    if "DDC" not in REGS:
        monkeypatch.setitem(REGS, "DDC", Reg("DDC", 0x0E0, False, {
            "n_ch": Field("n_ch", 0, 4, "rw", 1), "k": Field("k", 8, 4, "ro", 0)}))
        monkeypatch.setitem(REGS, "DDC_CH_STEP", Reg("DDC_CH_STEP", 0x0E4, False, {
            "step": Field("step", 0, 32, "rw", 0)}))
    if "channels" not in REGS["FEATURES"].fields:
        monkeypatch.setitem(REGS["FEATURES"].fields, "channels", Field("channels", 2, 1, "ro", 0))


class StandInModel(PlModel):
    """Channel c measures at the entry's NCO increment + c * DDC_CH_STEP."""

    def __init__(self, k=K, **kw):
        super().__init__(**kw)
        self.k = k

    def _ro_values(self):
        values = super()._ro_values()
        values[("FEATURES", "channels")] = int(self.k > 1)
        values[("DDC", "k")] = self.k
        return values

    def _measure(self, entry):
        end = yield from super()._measure(entry)
        if end is not None or not self._rw[("DET_CFG", "mode")]:
            return end
        n_ch = min(max(1, self._rw[("DDC", "n_ch")]), self.k)
        first = self._results[self._point_count - 1]
        stream = self._stream()
        for c in range(1, n_ch):
            if self._point_count >= len(self._results):
                return _END_TABLE_FULL
            inc = (self._if_inc + c * self._rw[("DDC_CH_STEP", "step")]) & 0xFFFF_FFFF
            total, _ovr = if_power_ref(stream, inc, self._rw[("IF_CIC", "r")], self._rw[("IF_CIC", "shift")],
                                       self._rw[("IF_CIC", "skip")], self._rw[("N_AVG", "n")] or 1, self._stream_ovr)
            self._results[self._point_count] = (first & ~SUM_MASK) | (total & SUM_MASK)
            self._point_count += 1
        return None


def channel_model(k, **kw):
    return PlModel(ddc_k=k, **kw) if REAL_MODEL else StandInModel(k, **kw)


class ChannelMixer(Mixer):
    def __init__(self, k=K, **kw):
        super().__init__()
        fe_pins = self.m.fe_pins
        self.m = channel_model(k, **kw)
        self.m.ld_now, self.m.pcf_address, self.m.fe_pins = True, 0x25, fe_pins
        self.writes = []                         # values written to DDC.n_ch
        self.steps = []                          # values written to DDC_CH_STEP
        real = self.m.write

        def write(offset, value):
            if offset == REGS["DDC"].offset:
                self.writes.append(value & 0xF)
            if offset == REGS["DDC_CH_STEP"].offset:
                self.steps.append(value)
            real(offset, value)

        self.m.write = write


def words(sw):
    """Result words of every table of the last sweep."""
    return [n for n, _table, _keep in sw._plan]


def test_chunks_count_the_result_words_of_every_channel():
    spi = [[0x00000000 | (k << 15)] for k in range(3)]
    assert plan_chunks(spi, None, 16, sizes=[2, 2, 2], per_entry=4) == [(0, 2), (2, 3)]
    assert plan_chunks(spi, None, 16, sizes=[2, 2, 2]) == [(0, 3)]


@pytest.mark.parametrize("window_points", [41, 40])
def test_channels_read_the_same_as_one_channel(window_points):
    points = pts()[:window_points]
    one = ChannelMixer().sweeper(channels=1)
    mix = ChannelMixer()
    four = mix.sweeper(channels=4)
    a = one.run_points(points, 0.0, 4)[0]
    mix.writes.clear()
    b = four.run_points(points, 0.0, 4)[0]
    assert len(a) == len(b) == len(points) and four.last_channels == 4 and one.last_channels == 1
    assert a.index(max(a)) == b.index(max(b)) == 20
    for x, y in zip(a, b):
        if x > -20:
            assert y == pytest.approx(x, abs=0.2)
        else:
            assert y < -19
    # 31 points are 8 entries, the other 9 or 10 are 3
    measured = [e for t in four.tables[-1:] for e in t if e.measure]
    assert len(measured) == 11 and sum(1 for e in measured if e.spi_en) == 2 and words(four) == [44]
    assert rd(mix.m, "POINT_COUNT") == 44                       # 4 words from each of the 11 entries
    assert rd(mix.m, "IF_NCO_STEP") == (4 * rd_inc(-100e3)) & 0xFFFF_FFFF
    assert mix.writes == [4, 1] and rd(mix.m, "DDC") & 0xF == 1                # back on one channel
    info = four.last_vbw
    assert info["channels"] == 4 and info["points"] == len(points)
    assert info["sampling_s"] == pytest.approx(11 * info["point_s"])


def rd_inc(f_hz):
    return int(round(f_hz / 50e6 * 2 ** 32)) & 0xFFFF_FFFF


def test_the_table_is_cached_and_the_channel_step_set_again():
    mix = ChannelMixer()
    sw = mix.sweeper(channels=4)
    sw.run_points(pts(), 0.0, 4)
    uploads = sw.uploads
    mix.writes.clear()
    mix.steps.clear()
    sw.run_points(pts(), 0.0, 4)
    assert sw.uploads == uploads and mix.writes == [4, 1] and mix.steps == [rd_inc(-100e3), 0]


def test_no_more_channels_than_a_group_has_points():
    mix = ChannelMixer()
    sw = mix.sweeper(channels=4, window=1.0e5)              # 100 kHz steps in +-100 kHz: 3 points
    levels = sw.run_points(pts(), 0.0, 4)[0]
    assert sw.last_groups.size == 3 and sw.last_channels == 3 and len(levels) == 41
    assert levels.index(max(levels)) == 20
    assert words(sw) == [42]                                 # 13 groups of 3 and one of 2, one entry each


def test_the_bitstream_limits_the_channels():
    sw = ChannelMixer(k=2).sweeper(channels=4)
    sw.run_points(pts(), 0.0, 4)
    assert sw.offload.channels == 2 and sw.last_channels == 2 and words(sw) == [32 + 10]


def test_a_bitstream_without_channels_is_left_alone():
    mix = ChannelMixer(k=1)
    sw = mix.sweeper(channels=4)
    levels = sw.run_points(pts(), 0.0, 4)[0]
    assert sw.offload.channels == 1 and sw.last_channels == 1 and mix.writes == [] and len(levels) == 41
    assert sum(1 for e in sw.tables[-1] if e.measure) == 41


def test_without_groups_there_is_one_channel():
    mix = ChannelMixer()
    sw = mix.sweeper(channels=4, window=0.0)
    mix.writes.clear()
    sw.run_points(pts(), 0.0, 4)
    assert sw.last_groups is None and sw.last_channels == 1 and mix.writes == [1]


def test_a_small_result_memory_has_room_for_the_surplus_words():
    mix = ChannelMixer(table_aw=4, result_aw=3)             # 16 entries, 8 result words
    sw = mix.sweeper(channels=4)
    levels = sw.run_points(pts(), 0.0, 4)[0]
    assert sw.last_groups.size == 8 and sw.chunks == 6 and len(levels) == 41 and levels.index(max(levels)) == 20
    assert all(n <= 8 for n in words(sw))


def test_unlocked_covers_the_whole_group():
    mix = ChannelMixer()
    sw = mix.sweeper(channels=4)
    mix.m.lock_model = lambda index, word: index != 32      # the second group's first result word
    assert sw.run_points(pts(), 0.0, 4)[1] == [False] * 31 + [True] * 10


def test_a_failed_sweep_goes_back_to_one_channel():
    mix = ChannelMixer()
    sw = mix.sweeper(channels=4)

    def fail(n_avg):
        raise TimeoutError("sweep did not finish")

    sw.offload.run = fail
    with pytest.raises(TimeoutError):
        sw.run_points(pts(), 0.0, 4)
    assert rd(mix.m, "DDC") & 0xF == 1


def test_a_start_clears_channels_left_by_an_interrupted_program():
    mix = ChannelMixer()
    mix.m.write(REGS["DDC"].offset, 4)
    mix.sweeper(channels=1)
    assert rd(mix.m, "DDC") & 0xF == 1


def test_config_sets_the_channels():
    cfg = config.load()
    assert cfg["ad9226"]["channels"] == 4
    cfg["ad9226"] = {**cfg["ad9226"], **AD, "cic_r": "auto"}
    for asked, used in ((4, 4), (1, 1)):
        cfg["ad9226"]["channels"] = asked
        mix = ChannelMixer()
        plat = EbazPlPlatform(mix.m.read, mix.m.write, detector="ad9226", poll_s=0.0)
        engine = engine_on(plat, cfg, sleep=lambda s: None)
        engine.run(build_sweep(98e6, 102e6, 41, IF_HZ, "high", PFD_HZ), 0.0)
        assert engine.offload.last_channels == used and engine.offload.group_window_hz == W


@pytest.mark.parametrize("channels", [0, 16])
def test_a_channel_count_out_of_range_is_refused(channels):
    with pytest.raises(ValueError, match="channels"):
        ChannelMixer().sweeper(channels=channels)


def test_board_check_script_on_the_model():
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
    import pl_channel_check

    cfg = config.load()
    cfg["ad9226"] = {**cfg["ad9226"], **AD, "cic_r": "auto"}
    for k in (4, 1):
        mix = ChannelMixer(k=k)
        plat = EbazPlPlatform(mix.m.read, mix.m.write, detector="ad9226", poll_s=0.0)
        engine = engine_on(plat, cfg, sleep=lambda s: None)
        lines = []
        result = pl_channel_check.run_check(engine, cfg, f_hz=100e6, sweeps=1, out=lines.append, spans=((4e6, 41),))
        if k == 1:
            assert result == 1 and "map 2.3" in lines[0]
            continue
        assert result == 0 and "4 channels of 4 built" in lines[0]
        assert [int(line.split()[0]) for line in lines[2:6]] == [0, 1, 2, 3]
        assert all(abs(float(line.split()[-2])) < 0.3 for line in lines[2:6]), lines
        assert lines[7].split()[:4] == ["4", "MHz", "41", "4"]
        assert engine.offload.max_channels == 4 and engine.offload.group_window_hz == W
