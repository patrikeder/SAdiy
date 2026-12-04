"""The AD9226 detector (`[platform] detector = "ad9226"`) on the PlModel: register setup, levels in dBm at the module
input, over-range, restore after other users of the IF path, what a build without ADC pads says. No board."""
import math

import pytest
from sadiy_ebaz import ifpath
from sadiy_ebaz.ebaz_pl_model import PlModel
from sadiy_ebaz.offload_sweep import MIN_LEVEL_DBM, IfSweep, auto_cic_r
from sadiy_ebaz.platforms.ebaz_pl import EbazPlPlatform, engine_on
from sadiy_ebaz.regmap_toml import REGS

from sadiy import config
from sadiy.core.detector import Detector
from sadiy.core.freqplan import build_sweep
from sadiy.drivers.adf4351 import Adf4351

IF_HZ, FS_HZ = 10.7e6, 50e6
AD = {"div": 2, "phase": 1, "cic_r": 64, "skip": 4, "full_scale_dbm": 24.0}     # r 64: quick in the model


def sine(amp_codes, f_hz=IF_HZ, otr=False, offset=0.0):
    return lambda n: (int(round(2048 + offset + amp_codes * math.sin(2 * math.pi * f_hz / FS_HZ * n + 0.3))), otr)


def model(pins=sine(204)):
    m = PlModel()
    m.ld_now = True
    m.pcf_address = 0x25
    m.fe_pins = pins
    return m


def platform(m):
    return EbazPlPlatform(m.read, m.write, detector="ad9226", poll_s=0.0)


def sweeper(m, **kw):
    plat = platform(m)
    synth = Adf4351(plat.synth_link(), pfd_hz=25e6)
    return IfSweep(plat.offload(), synth, if_hz=IF_HZ, **{**AD, **kw})


def points(n=4):
    return build_sweep(50e6, 450e6, n, IF_HZ, "high", 25e6)


def rd(m, name):
    return m.read(REGS[name].offset)


def test_registers_of_the_front_end_and_the_if_path():
    m = model()
    sweeper(m, cic_r=217)
    assert rd(m, "FE_CFG") == 0x00010205                 # enable, pins, div 2, phase 1
    assert rd(m, "DET_CFG") == 0x12                      # IF path, stream source, front end
    assert rd(m, "IF_NCO") == ifpath.inc_for(IF_HZ, FS_HZ) == 919123001
    assert rd(m, "IF_NCO_STEP") == 0
    f = REGS["IF_CIC"].fields
    w = rd(m, "IF_CIC")
    assert (f["r"].get(w), f["shift"].get(w), f["skip"].get(w)) == (217, ifpath.shift_for(217) - 1, 4)


@pytest.mark.parametrize("amp", [2000, 204, 20])
def test_level_is_dbm_at_the_module_input(amp):
    sw = sweeper(model(sine(amp)))
    levels, unlocked, _ = sw.run_points(points(), 0.0, 4)
    assert levels == pytest.approx([24.0 + 20 * math.log10(amp / 2048)] * 4, abs=0.2)
    assert unlocked == [False] * 4 and sw.last_overrange == [False] * 4
    assert sw.level_unit == "dbm"


def test_a_tone_outside_the_filter_reads_low():
    sw = sweeper(model(sine(204, f_hz=IF_HZ + 2 * FS_HZ / 64)))        # on the second filter null
    assert max(sw.run_points(points(), 0.0, 4)[0]) < -30


def test_a_silent_input_is_finite():
    sw = sweeper(model(lambda n: (0x800, False)))
    levels = sw.run_points(points(), 0.0, 4)[0]
    assert all(MIN_LEVEL_DBM <= v < -60 for v in levels)
    assert sw.level_dbm(0, 4) == MIN_LEVEL_DBM


def test_over_range_is_reported_per_point_across_chunks():
    m = PlModel(table_aw=4, result_aw=2)                  # 4 results per run: 10 points need several runs
    m.ld_now, m.pcf_address, m.fe_pins = True, 0x25, sine(2000, otr=True)
    sw = sweeper(m)
    levels = sw.run_points(points(10), 0.0, 4)[0]
    assert sw.chunks > 1 and len(levels) == 10 and sw.last_overrange == [True] * 10
    m.fe_pins = sine(204)
    sw.run_points(points(10), 0.0, 4)
    assert sw.last_overrange == [False] * 10


def test_setup_is_written_again_every_sweep_and_the_clock_stops_on_close():
    m = model()
    sw = sweeper(m)
    m.write(REGS["DET_CFG"].offset, 1)                    # as the ramp self-test leaves it
    m.write(REGS["IF_NCO"].offset, 5)
    m.write(REGS["FE_CFG"].offset, 0)
    assert sw.run_points(points(), 0.0, 4)[0][0] == pytest.approx(4.0, abs=0.2)
    assert rd(m, "DET_CFG") == 0x12 and rd(m, "IF_NCO") == 919123001
    sw.close()
    assert not REGS["FE_CFG"].fields["enable"].get(rd(m, "FE_CFG"))
    sw.run_points(points(), 0.0, 4)
    assert REGS["FE_CFG"].fields["enable"].get(rd(m, "FE_CFG"))
    sw.safe_state()
    assert not REGS["FE_CFG"].fields["enable"].get(rd(m, "FE_CFG"))


def test_virtual_spectrum_gives_dbm_too_and_the_adc_sweep_works_after_it():
    m = model()
    sw = sweeper(m)
    det, cal = Detector(), type("C", (), {"gain_db": staticmethod(lambda f: 0.0)})()
    vs = sw.virtual(det, cal)
    assert vs.level_unit == "dbm"
    pts = build_sweep(50e6, 450e6, 64, IF_HZ, "high", 25e6)
    levels = vs.run_points(pts, 0.0, 4)[0]
    assert -100 < min(levels) < max(levels) < 20 and vs.last_overrange == [False] * 64      # dBm, not detector volts
    assert max(levels) - min(levels) > 20
    vs.close()
    assert sw.run_points(points(), 0.0, 4)[0][0] == pytest.approx(4.0, abs=0.2)


@pytest.mark.parametrize("pins, text", [(None, "no ADC pads"), (lambda n: (0x123, False), "code 0x123")])
def test_a_dead_front_end_is_said_in_the_log(caplog, pins, text):
    sweeper(model(pins))
    assert text in caplog.text


def test_a_working_front_end_logs_no_error(caplog):
    sw = sweeper(model())
    assert sw.check_adc() and "AD9226" not in caplog.text


@pytest.mark.parametrize("bad", [{"phase": 2}, {"div": 1}, {"cic_r": 0}, {"skip": 2}])
def test_bad_settings_are_refused(bad):
    with pytest.raises(ValueError):
        sweeper(model(), **bad)


def test_timeout_estimate_counts_the_filter_time():
    m = model()
    sw = sweeper(m, cic_r=60000)
    sw.offload.upload([])
    sw.offload._n_measure = 100
    assert sw.offload.estimated_s(100) > 100 * 104 * 60000 * 2 / 100e6


def test_engine_on_builds_the_adc_sweep(monkeypatch):
    seen = {}

    def from_level_config(section):                       # session L's classmethod (core/detector.py)
        seen.update(section)
        return Detector()

    monkeypatch.setattr(Detector, "from_level_config", from_level_config, raising=False)
    cfg = config.load()
    cfg["ad9226"] = dict(AD, chain_gain_db=-6.5)
    engine = engine_on(platform(model()), cfg, sleep=lambda s: None)
    assert isinstance(engine.offload, IfSweep) and engine.offload.level_unit == "dbm"
    assert seen["chain_gain_db"] == -6.5 and engine.cal.default_gain_db == -6.5
    assert engine.offload.if_hz == cfg["rf"]["if_hz"]
    with pytest.raises(RuntimeError, match="no volts"):
        engine.adc.read_volts()


@pytest.mark.parametrize("step_hz, r", [(450e6 / 400, 23), (0, 217), (1e3, 1000), (20e6, 8), (100e3, 262)])
def test_auto_r_follows_the_point_spacing(step_hz, r):
    assert auto_cic_r(step_hz, FS_HZ) == r


@pytest.mark.parametrize("r", [8, 23, 1000])
def test_the_level_does_not_depend_on_r(r):
    sw = sweeper(model(sine(1000)), cic_r=r)
    assert sw.run_points(points(), 0.0, 4)[0] == pytest.approx([24.0 + 20 * math.log10(1000 / 2048)] * 4, abs=0.2)


@pytest.mark.parametrize("r", [23, 217])
def test_width_hz_is_the_3_db_width(r):
    centre = sweeper(model(sine(1000)), cic_r=r)
    edge = sweeper(model(sine(1000, f_hz=IF_HZ + centre.width_hz / 2)), cic_r=r)
    drop = centre.run_points(points(), 0.0, 16)[0][0] - edge.run_points(points(), 0.0, 16)[0][0]
    assert drop == pytest.approx(3.0, abs=0.4)


def test_auto_r_is_applied_per_sweep_and_logged_once(caplog):
    caplog.set_level("INFO", logger="sadiy.ebaz_pl")
    m = model()
    sw = sweeper(m, cic_r="auto")
    wide = build_sweep(30e6, 480e6, 401, IF_HZ, "high", 25e6)
    narrow = build_sweep(100e6, 101e6, 11, IF_HZ, "high", 25e6)
    sw.run_points(wide, 0.0, 1)
    sw.run_points(wide, 0.0, 1)
    assert sw.cic_r == 23 and REGS["IF_CIC"].fields["r"].get(rd(m, "IF_CIC")) == 23
    assert caplog.text.count("resolution bandwidth") == 1 and "can be missed" not in caplog.text
    levels = sw.run_points(narrow, 0.0, 4)[0]
    assert sw.cic_r == 262 and REGS["IF_CIC"].fields["r"].get(rd(m, "IF_CIC")) == 262
    assert levels[0] == pytest.approx(4.0, abs=0.2) and caplog.text.count("resolution bandwidth") == 2
    sw.run_points(build_sweep(30e6, 480e6, 11, IF_HZ, "high", 25e6), 0.0, 1)
    assert sw.cic_r == 8 and "can be missed" in caplog.text
