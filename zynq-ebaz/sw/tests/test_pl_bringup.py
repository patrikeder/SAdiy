"""The board bring-up script (sw/tools/pl_bringup.py) against the PlModel: it must pass on a correct core and
fail where the core misbehaves. No board needed."""
import importlib.util
import sys
from pathlib import Path

import pytest

SW = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SW))
from sadiy_ebaz.ebaz_pl_model import PlModel  # noqa: E402
from sadiy_ebaz.regmap_toml import REGS  # noqa: E402

spec = importlib.util.spec_from_file_location("pl_bringup", SW / "tools" / "pl_bringup.py")
pl_bringup = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pl_bringup)

RESULT_DATA = REGS["RESULT_DATA"].offset
ID = REGS["ID"].offset


def run(model, *stages):
    return pl_bringup.run(["--no-prompt", *stages], model=model)


def locking_model(ld: bool) -> PlModel:
    m = PlModel()
    m.pcf_address = 0x25                                       # the board's expander; ATT_I2C resets to another one
    m.ld_now = ld
    m.lock_model = lambda idx, word: ld
    return m


def test_all_stages_pass_on_a_correct_core(capsys):
    assert run(locking_model(False), "all") == 0
    out = capsys.readouterr().out
    assert "0 failed" in out and "FAIL" not in out


def test_lock_stage_with_lock_detect_high(capsys):
    assert run(locking_model(True), "lock") == 0
    assert "LD high: no err_lock" in capsys.readouterr().out


def test_wrong_results_are_reported(capsys):
    class Bad(PlModel):
        def read(self, offset):
            v = super().read(offset)
            return v ^ 1 if offset == RESULT_DATA else v

    assert run(Bad(), "gen") == 1
    assert "FAIL" in capsys.readouterr().out


def test_wrong_lock_flag_is_reported(capsys):
    # LD reads high but the core times out anyway: the LD-high branch must fail
    m = PlModel()
    m.ld_now = True
    m.lock_model = lambda idx, word: False
    assert run(m, "lock") == 1


def test_unknown_core_stops_before_any_write(capsys):
    writes = []

    class NotOurs(PlModel):
        def read(self, offset):
            return 0 if offset == ID else super().read(offset)

        def write(self, offset, value):
            writes.append(offset)
            super().write(offset, value)

    assert run(NotOurs(), "all") == 2
    assert writes == []


def test_unknown_stage_is_refused():
    assert pl_bringup.run(["nonsense"], model=PlModel()) == 2


def test_missing_pcf8574_is_reported(capsys):
    m = locking_model(False)
    m.pcf_address = None
    assert run(m, "att") == 1
    assert "no PCF8574 answers at 0x25, 0x23" in (out := capsys.readouterr().out)
    assert "FAIL  the PCF8574 answers at 0x25" in out


def test_configured_address_replaces_the_reset_value(capsys):
    m = locking_model(False)                                    # expander at 0x25, ATT_I2C still at its reset value
    assert REGS["ATT_I2C"].fields["addr"].get(m.read(REGS["ATT_I2C"].offset)) != 0x25
    assert run(m, "att") == 0
    assert "PCF8574 at 0x25" in capsys.readouterr().out


def test_att_address_option_wins_over_the_config(capsys):
    m = locking_model(False)
    m.pcf_address = 0x3D
    assert pl_bringup.run(["att", "--att-address", "0x3D"], model=m) == 0
    assert "PCF8574 at 0x3D" in capsys.readouterr().out


def test_address_without_a_config_file_is_the_driver_default(monkeypatch):
    from sadiy import config

    def missing(path=None):
        raise FileNotFoundError("config/default.toml")

    monkeypatch.setattr(config, "load", missing)
    assert pl_bringup.configured_att_addresses()[:3] == (0x25, 0x23, 0x26)
    assert pl_bringup.configured_att_addresses(0x23) == (0x23,)


def test_pcf8574_at_another_address_is_reported(capsys):
    m = locking_model(False)
    m.pcf_address = 0x3F                                       # a PCF8574A board, but 0x25 asked for
    assert pl_bringup.run(["--no-prompt", "--att-address", "0x25", "att"], model=m) == 1
    assert "PCF8574A is 0x38..0x3F" in capsys.readouterr().out


def test_old_bitstream_is_reported_and_skips_the_new_stages(capsys):
    class Old(PlModel):
        def read(self, offset):
            return 0x00010000 if offset == REGS["VERSION"].offset else super().read(offset)

    assert run(Old(), "att", "ce", "if") == 1
    out = capsys.readouterr().out
    assert "FAIL  VERSION major = 2" in out and "do not match" in out
    assert out.count("SKIP") == 3


def test_if_stage_detects_a_wrong_dsp_result(capsys):
    class Bad(PlModel):
        def read(self, offset):
            v = super().read(offset)
            return v ^ 0x10 if offset == RESULT_DATA and self._rw[("DET_CFG", "mode")] else v

    assert run(Bad(), "if") == 1
    assert "FAIL  every result word equals the Python reference" in capsys.readouterr().out


@pytest.mark.parametrize("stage", ["ident", "regs", "gen", "push", "owner", "ctrl", "lock", "att", "if", "fe", "ce", "spi"])
def test_each_stage_alone(stage):
    assert run(locking_model(False), stage) == 0


# ---- adc stage: the AD9226 module on the pins (the model's fe_pins stands for the module)
import math  # noqa: E402


def adc_model(amp=1000.0, cycles_per_sample=0.1, stuck0=0, otr=False) -> PlModel:
    m = locking_model(False)
    m.fe_pins = lambda n: (((2048 + int(round(amp * math.cos(2 * math.pi * cycles_per_sample * n)))) & ~stuck0) & 0xFFF, otr)
    return m


def run_adc(model, *args):
    return pl_bringup.run(["--no-prompt", "adc", *args], model=model)


def test_adc_without_a_module_says_so(capsys):
    assert run_adc(locking_model(False)) == 1
    out = capsys.readouterr().out
    assert "FAIL  data lines change" in out and "no pads in this bitstream or no module" in out


def test_adc_tone_through_the_module_passes(capsys):
    assert run_adc(adc_model(), "--tone-hz", "5e6") == 0
    out = capsys.readouterr().out
    assert "FAIL" not in out and "PASS  no stuck data line" in out and "reaches the IF path" in out
    assert "phase 0:" in out and "phase 1:" in out and "best capture phase" in out


def test_adc_without_a_tone_option_does_not_take_the_pins(capsys):
    m = adc_model()
    assert run_adc(m) == 0
    out = capsys.readouterr().out
    assert "capture phase scan skipped" in out and "taking the pins" not in out
    assert m.read(REGS["STATUS"].offset) >> REGS["STATUS"].fields["pin_owner_act"].lsb & 1 == 0


def test_adc_reports_a_stuck_data_line(capsys):
    assert run_adc(adc_model(stuck0=1 << 4)) == 1
    out = capsys.readouterr().out
    assert "FAIL  no stuck data line" in out and "missing 0x010" in out


def test_adc_small_signal_skips_the_stuck_line_check(capsys):
    assert run_adc(adc_model(amp=8)) == 0
    out = capsys.readouterr().out
    assert "stuck-line check skipped" in out and "no stuck data line" not in out


def test_adc_otr_with_a_small_signal_is_reported(capsys):
    assert run_adc(adc_model(otr=True)) == 1
    assert "FAIL  OTR clear" in capsys.readouterr().out


def test_adc_over_range_tone_is_reported(capsys):
    assert run_adc(adc_model(amp=2047.0, otr=True), "--tone-hz", "5e6") == 1
    out = capsys.readouterr().out
    assert "OVER-RANGE" in out and "FAIL  no over-range" in out


def test_adc_tone_above_half_the_sample_rate_is_refused(capsys):
    assert run_adc(adc_model(), "--tone-hz", "30e6") == 1
    assert "FAIL  --tone-hz" in capsys.readouterr().out


def test_adc_div_gives_more_capture_phases(capsys):
    assert run_adc(adc_model(), "--tone-hz", "2.5e6", "--adc-div", "4") == 0
    out = capsys.readouterr().out
    assert all(f"phase {p}:" in out for p in range(4))


def test_adc_hold_reads_for_a_time_and_prints_the_histogram(capsys):
    assert run_adc(adc_model(), "--adc-hold", "0.05") == 0
    out = capsys.readouterr().out
    assert "HOLD: adc_clk runs for 0.05 s" in out and "distinct codes" in out and "code histogram" in out
    assert "D11 (adc_d[11]): min 0 max 1" in out and "most common codes" in out


def test_adc_leaves_the_clock_off_and_reports_a_clock_left_on(capsys):
    m = adc_model()
    m.write(REGS["FE_CFG"].offset, 1)                                   # an earlier run left the clock running
    assert run_adc(m) == 0
    out = capsys.readouterr().out
    assert "adc_clk ON (enable = 1" in out and "FE_CFG.enable cleared at exit" in out
    assert m.read(REGS["FE_CFG"].offset) & 1 == 0


@pytest.mark.parametrize("stages", [("att",), ("all",)])
def test_the_expander_is_searched(capsys, stages):
    m = locking_model(False)
    m.pcf_address = 0x23                                       # A2 closed
    assert run(m, *stages) == 0
    out = capsys.readouterr().out
    assert "PCF8574 found at 0x23" in out and out.count("PCF8574 found") == 1
    assert REGS["ATT_I2C"].fields["addr"].get(m.read(REGS["ATT_I2C"].offset)) == 0x23
