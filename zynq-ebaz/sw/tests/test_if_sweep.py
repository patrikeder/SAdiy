"""The AD9226 detector (`[platform] detector = "ad9226"`) on the PlModel: register setup, levels in dBm at the module
input, over-range, restore after other users of the IF path, what a build without ADC pads says. No board."""
import math

import pytest
from sadiy_ebaz import ifpath
from sadiy_ebaz.ebaz_pl_model import PlModel
from sadiy_ebaz.offload_sweep import MIN_LEVEL_DBM, IfSweep, auto_cic_r, vbw_count
from sadiy_ebaz.platform import OffloadResult
from sadiy_ebaz.platforms.ebaz_pl import EbazPlPlatform, engine_on
from sadiy_ebaz.regmap_toml import REGS

from sadiy import config
from sadiy.core.detector import Detector
from sadiy.core.freqplan import build_sweep
from sadiy.drivers.adf4351 import Adf4351
from sadiy.server import protocol
from sadiy.server.sweepd import Sweepd, build_sim_engine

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


def test_levels_of_a_whole_run_match_the_single_word_decode():
    sw = sweeper(model())
    words = [0, 1, 0x3FFFFF, (1 << 22) | 0x200000, (20 << 22) | 12345, (40 << 22) | 0x3FFFFF, (63 << 22) | 1]
    res = OffloadResult(sums=words, unlocked=[False] * len(words), n_avg=4, overrange=[False] * len(words))
    want = [max(MIN_LEVEL_DBM, 10 * math.log10(ifpath.decode(w)[0] / 4 / sw._p_full) + sw.full_scale_dbm) if w
            else MIN_LEVEL_DBM for w in words]
    levels = sw._levels(res)
    assert type(levels) is list and levels == pytest.approx(want, abs=1e-9)
    assert levels == [sw.level_dbm(ifpath.decode(w)[0], 4) for w in words]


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


# ---- VBW setting (task L1, docs/vbw-plan.md) --------------------------------------------------------------------
@pytest.mark.parametrize("vbw, r, want", [
    (10e3, 23, (97, None)),                 # 0.443 * 50e6 / (23 * 10e3) = 96.3
    (1e3, 1000, (23, None)),
    (5.0, 1000, (4095, "max")),             # would need 4430
    (100e3, 1000, (1, "min")),              # one output is only 22 kHz wide
    (0.443 * FS_HZ / (64 * 8), 64, (8, None)),          # an exact number is not rounded up
])
def test_vbw_count(vbw, r, want):
    assert vbw_count(vbw, r, FS_HZ) == want


def test_vbw_sets_n_after_the_filter_and_replaces_averages():
    m = model()
    sw = sweeper(m, vbw_hz=40e3)                          # r 64: N = ceil(8.65) = 9
    levels = sw.run_points(points(), 0.0, 4)[0]
    assert rd(m, "N_AVG") == 9
    assert levels == pytest.approx([24.0 + 20 * math.log10(204 / 2048)] * 4, abs=0.2)      # level does not depend on N
    info = sw.last_vbw
    assert info["n_avg"] == 9 and info["vbw_hz"] == 40e3 and info["limit"] is None
    assert info["effective_hz"] == pytest.approx(0.443 * FS_HZ / (64 * 9))
    assert info["point_s"] == pytest.approx((4 + 9) * 64 / FS_HZ)
    assert info["sampling_s"] == pytest.approx(4 * info["point_s"])
    sw.vbw_hz = 0.0                                       # off: the caller's averages again
    sw.run_points(points(), 0.0, 4)
    assert rd(m, "N_AVG") == 4 and sw.last_vbw["n_avg"] == 4 and sw.last_vbw["vbw_hz"] == 0.0


def test_vbw_follows_the_automatic_filter():
    sw = sweeper(model(), cic_r="auto", vbw_hz=100e3)
    sw.run_points(build_sweep(200e6, 201e6, 11, IF_HZ, "high", 25e6), 0.0, 4)      # 100 kHz steps: r 262
    assert sw.cic_r == 262 and sw.last_vbw["n_avg"] == math.ceil(0.443 * FS_HZ / (262 * 100e3))


def test_the_run_timeout_covers_the_largest_n():
    sw = sweeper(model(), cic_r=1000)
    sw.offload.upload([])
    sw.offload._n_measure = 401
    assert sw.offload.estimated_s(4095) > 401 * (4 + 4095) * 1000 / FS_HZ          # about 33 s, far above the 10 s floor


def test_sweepd_sets_vbw_and_reports_it():
    cfg = config.load()
    cfg["ad9226"] = {**cfg["ad9226"], **AD, "vbw_hz": 40e3, "channels": 1}      # one point sampled at a time
    engine = engine_on(platform(model()), cfg, sleep=lambda s: None)
    d = Sweepd(cfg, engine)
    assert d.settings["vbw_hz"] == 40e3 and d.apply({"cmd": "status"})["vbw"] == {"available": True, "fft_available": True, "last": None}
    assert d.apply({"cmd": "set", "start_hz": 100e6, "stop_hz": 101e6, "points": 5, "auto_atten": False})["ok"]
    header = protocol.decode_frame(d.step())[0]
    assert header["vbw"]["n_avg"] == 9 and d.apply({"cmd": "status"})["vbw"]["last"] == header["vbw"]
    assert header["vbw"]["sampling_s"] == pytest.approx(5 * header["vbw"]["point_s"])
    assert d.apply({"cmd": "set", "image_reject": True})["ok"]
    both = protocol.decode_frame(d.step())[0]["vbw"]
    assert both["sampling_s"] == pytest.approx(10 * both["point_s"])            # two passes of 5 points
    assert d.apply({"cmd": "set", "vbw_hz": 0, "image_reject": False})["ok"]
    assert protocol.decode_frame(d.step())[0]["vbw"]["n_avg"] == cfg["sweep"]["averages"]
    for bad in (-1, "wide", float("inf"), float("nan"), None):
        assert not d.apply({"cmd": "set", "vbw_hz": bad})["ok"], bad
    assert d.settings["vbw_hz"] == 0.0
    d.shutdown()


def test_sweepd_without_the_ad9226_reports_no_vbw():
    cfg = config.load()
    d = Sweepd(cfg, build_sim_engine(cfg))
    assert d.apply({"cmd": "set", "vbw_hz": 1e3})["ok"] and d.apply({"cmd": "status"})["vbw"]["available"] is False
    assert "vbw" not in protocol.decode_frame(d.step())[0]
