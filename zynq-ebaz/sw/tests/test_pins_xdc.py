"""pins.toml / gen_xdc.py checks (lane L). Runs without Vivado."""
import importlib.util
import tomllib
from pathlib import Path

VIVADO = Path(__file__).resolve().parents[2] / "rtl" / "vivado"


def _gen():
    spec = importlib.util.spec_from_file_location("gen_xdc", VIVADO / "gen_xdc.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _cfg():
    return tomllib.loads((VIVADO / "pins.toml").read_text())


def test_committed_xdc_is_current():
    gen = _gen()
    assert (VIVADO / "constraints" / "ebaz4205.xdc").read_text() == gen.render(_cfg())


def test_phase1_signal_names_follow_the_contract():
    names = {s["name"] for s in _cfg()["signal"] if s.get("active")}
    expected = {f"pe4302_v[{i}]" for i in range(6)} | {
        "adf4351_clk", "adf4351_dat", "adf4351_le", "adf4351_ce", "adf4351_ld",
        "i2c_scl", "i2c_sda",
    }
    assert names == expected


def test_former_attenuator_ports_are_spare_gpio_in_emio_order():
    # the port names stay (the top level uses them); the PE4302 is behind a PCF8574 on I2C since 2026-11-25
    # DATA2 until 2026-12-03; since then DATA2 is the AD9226 block and the six spare GPIO are on DATA3 balls
    sigs = {s["name"]: s for s in _cfg()["signal"] if s["name"].startswith("pe4302")}
    pin = {0: 14, 1: 13, 2: 15, 3: 18, 4: 17, 5: 20}
    for i in range(6):
        s = sigs[f"pe4302_v[{i}]"]
        assert (s["connector"], s["pin"], s["dir"]) == ("DATA3", pin[i], "inout")
        assert s["note"].startswith(f"spare EMIO GPIO {i} ") and f"PE4302 V{i + 1} " in s["note"]


def test_no_duplicate_balls_or_pins():
    sigs = _cfg()["signal"]
    assert len({s["ball"] for s in sigs}) == len(sigs)
    assert len({(s["connector"], s["pin"]) for s in sigs}) == len(sigs)


def test_top_level_uses_every_active_port():
    top = (VIVADO / "phase1_top.v").read_text()
    for s in _cfg()["signal"]:
        if s.get("active"):
            base = s["name"].split("[")[0]
            assert base in top, base


HDMI_AND_E19 = {"A20", "B19", "B20", "C20", "D19", "D20", "F19", "F20", "E19"}


def test_no_signal_on_a_terminated_ball():
    # the carrier's HDMI socket ties these eight balls (four TMDS pairs) to 3.3 V with 49.9 ohm, E19 was measured too
    # (user, 2026-12-03): a signal there reads wrong levels (seven AD9226 bits read 1, the clock pad idled at 1.5 V)
    assert not {s["ball"] for s in _cfg()["signal"]} & HDMI_AND_E19
    assert set(_gen().FORBIDDEN_BALLS) == HDMI_AND_E19


def test_gen_xdc_refuses_a_terminated_ball():
    import pytest
    cfg = _cfg()
    cfg["signal"][0] = dict(cfg["signal"][0], ball="A20")
    with pytest.raises(SystemExit, match="A20"):
        _gen().render(cfg)


def test_adc_block_is_data2_in_bank_35_and_control_is_data3():
    sigs = {s["name"]: s for s in _cfg()["signal"]}
    adc = [n for n in sigs if n.startswith("adc_")]
    assert len(adc) == 14 and {sigs[n]["connector"] for n in adc} == {"DATA2"}
    assert {sigs[n]["pin"] for n in adc} == {5, 6, 7, 8, 9, 11, 13, 14, 15, 16, 17, 18, 19, 20}
    ctrl = ["adf4351_clk", "adf4351_dat", "adf4351_le", "adf4351_ld", "adf4351_ce", "i2c_scl", "i2c_sda"]
    assert {sigs[n]["connector"] for n in ctrl} == {"DATA3"}
