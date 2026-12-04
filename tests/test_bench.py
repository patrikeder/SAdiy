"""The bench mode against the fake backend: protocol, safety rules, patterns. No hardware involved."""
import json

import pytest

from sadiy import config, pinmap
from sadiy.drivers.adf4351 import Output, Outputs, pack_r4, r4_enables_output, r4_with_outputs
from sadiy.drivers.pcf8574 import levels_of, port_byte
from sadiy.hal.fake import FakeBackend
from sadiy.server.bench import Bench
from sadiy.server.sweepd import Sweepd, build_sim_engine

CE_GPIO = pinmap.BY_NET["SYN_CE"].gpio
LD_GPIO = pinmap.BY_NET["SYN_LD"].gpio
R4_OFF = 0x0080C004                # an R4 with no output enabled
R4_MAIN_ON = R4_OFF | (1 << 5)


class Clock:
    def __init__(self):
        self.t = 100.0

    def __call__(self):
        return self.t

    def sleep(self, s):
        self.t += s


class Rig:
    """A daemon with fake hardware, a fake clock and a JSON round trip like the real socket."""

    def __init__(self, engine=True):
        self.cfg = config.load()
        self.clock = Clock()
        self.backend = FakeBackend(lock_gpio=LD_GPIO)
        self.bench = Bench(self.backend, self.cfg, self.clock, self.clock.sleep)
        self.daemon = Sweepd(self.cfg, build_sim_engine(self.cfg) if engine else None, self.bench)
        self.daemon.running = False
        self.token = None

    def cmd(self, name, **kw):
        if self.token and "token" not in kw:
            kw["token"] = self.token
        return json.loads(json.dumps(self.daemon.apply(json.loads(json.dumps({"cmd": f"bench_{name}", **kw})))))

    def open(self):
        r = self.cmd("open")
        assert r["ok"], r
        self.token = r["token"]
        return r

    def att_levels(self):
        """V1..V6 on the expander's pins."""
        return [(levels_of(self.backend.pcf.port) >> i) & 1 for i in range(6)]

    def ce_level(self):
        return self.backend.lines[CE_GPIO].level

    def r4_words(self):
        return [w for w in self.backend.spi_sent if w[3] & 7 == 4]

    def sent(self):
        return [int.from_bytes(w, "big") for w in self.backend.spi_sent]

    def lock(self):
        assert self.cmd("spi", word=0x00000000, confirm=True)["ok"]


@pytest.fixture
def rig():
    return Rig()


@pytest.fixture
def opened(rig):
    rig.open()
    return rig


# ---------------------------------------------------------------- exclusivity
def test_bench_is_refused_while_sweeping(rig):
    rig.daemon.running = True
    r = rig.cmd("open")
    assert not r["ok"] and r["sweep_running"]
    assert not rig.bench.active
    assert not rig.cmd("pin", pin="P9.27", action="read")["ok"]


def test_status_of_bench_is_allowed_while_sweeping(rig):
    rig.daemon.running = True
    r = rig.cmd("status")
    assert r["ok"] and r["active"] is False and r["owner"] is False


def test_run_is_refused_while_bench_is_open(opened):
    r = opened.daemon.apply({"cmd": "run"})
    assert not r["ok"] and "bench" in r["error"]
    assert not opened.daemon.running
    opened.cmd("close")
    assert opened.daemon.apply({"cmd": "run"})["ok"] and opened.daemon.running


def test_status_reports_bench_state(opened):
    assert opened.daemon.apply({"cmd": "status"})["bench"] == {"active": True}


def test_bench_only_daemon_has_no_sweeps():
    rig = Rig(engine=False)
    assert not rig.daemon.apply({"cmd": "run"})["ok"]
    assert Sweepd(rig.cfg, None).running is False
    rig.open()


def test_daemon_without_bench_backend_refuses_politely():
    cfg = config.load()
    d = Sweepd(cfg, build_sim_engine(cfg))
    d.running = False
    assert not d.apply({"cmd": "bench_open"})["ok"]


# ---------------------------------------------------------------- open, ownership, lease
def test_open_goes_to_the_safe_state(rig):
    r = rig.open()
    assert r["warnings"] == [] and r["limits"]["simulated"] is True
    assert rig.att_levels() == [1] * 6 and r["attenuation_db"] == 31.5
    assert r["attenuator"] is True and r["att_levels"] == [1] * 6 and r["att_ok"] is True
    assert rig.backend.pcf.writes == [bytes([0xFF])]                  # one write: every stage in, backlight on
    first = int.from_bytes(rig.backend.spi_sent[0], "big")
    assert first & 7 == 4 and not r4_enables_output(first)        # outputs-off R4 before anything else
    assert rig.backend.lines[LD_GPIO].output is False


def test_open_twice_is_refused(opened):
    assert not opened.cmd("open")["ok"]


def test_commands_need_the_token(opened):
    assert "another client" in opened.cmd("pin", pin="P9.27", token="wrong")["error"]
    assert opened.cmd("status", token="wrong")["owner"] is False


def test_commands_need_an_open_bench(rig):
    assert "not open" in rig.cmd("pin", pin="P9.27", action="read")["error"]


def test_unknown_bench_command(opened):
    assert "unknown" in opened.cmd("nope")["error"]


def test_lease_expiry_returns_to_safe(opened):
    opened.cmd("atten", db=0.0, confirm=True)
    assert opened.att_levels() == [0] * 6
    opened.clock.t += 4.0
    opened.daemon.service_bench()
    assert opened.bench.active                                     # still inside the lease
    opened.cmd("status")                                           # renews it
    opened.clock.t += 4.0
    opened.daemon.service_bench()
    assert opened.bench.active
    opened.clock.t += 6.0
    opened.daemon.service_bench()
    assert not opened.bench.active and opened.att_levels() == [1] * 6
    r = opened.cmd("status")
    assert r["active"] is False and "no command" in r["closed_reason"]


def test_shutdown_returns_to_safe(opened):
    opened.cmd("atten", db=0.0, confirm=True)
    opened.daemon.shutdown()
    assert opened.att_levels() == [1] * 6 and not opened.bench.active


def test_close_closes_the_buses(opened):
    spi = opened.backend.spi_bus
    opened.cmd("close")
    assert spi.closed and opened.backend.pcf.closed


# ---------------------------------------------------------------- pin rules
@pytest.mark.parametrize("pin", ["P9.1", "P9.3", "P9.5", "P8.3", "P8.27", "P9.32", "P9.34"])
def test_display_only_pins_cannot_be_touched(opened, pin):
    for kw in ({"action": "write", "value": 1, "confirm": True, "expert": True},
               {"action": "input", "expert": True}, {"action": "read", "expert": True}):
        r = opened.cmd("pin", pin=pin, **kw)
        assert not r["ok"], kw
    assert pinmap.PINS[pin].gpio not in opened.backend.lines or pin not in opened.bench._lines


def test_ain0_is_input_only(opened):
    r = opened.cmd("pin", pin="P9.39", action="write", value=1, confirm=True, expert=True)
    assert not r["ok"] and "input-only" in r["error"]


def test_lock_detect_is_input_only(opened):
    r = opened.cmd("pin", pin="P9.23", action="write", value=1, confirm=True, expert=True)
    assert not r["ok"] and "input-only" in r["error"]
    assert opened.cmd("pin", pin="P9.23", action="read")["level"] == 0


def test_free_gpio_needs_expert(opened):
    assert "Expert" in opened.cmd("pin", pin="P9.15", action="write", value=1)["error"]
    assert "Expert" in opened.cmd("pin", pin="P9.15", action="read")["error"]
    r = opened.cmd("pin", pin="P9.15", action="write", value=1, expert=True)
    assert r["ok"] and r["level"] == 1                           # not wired to a board: no confirm
    assert opened.backend.lines[pinmap.PINS["P9.15"].gpio].level == 1


def test_wired_pin_needs_a_confirm(opened):
    r = opened.cmd("pin", pin="P9.27", action="write", value=1)
    assert not r["ok"] and r["needs_confirm"] and "SYN_CE" in r["error"]
    assert opened.backend.lines[CE_GPIO].output is False           # nothing happened
    assert opened.cmd("pin", pin="P9.27", action="write", value=1, confirm=True)["ok"]
    assert opened.ce_level() == 1


def test_attenuator_lines_are_not_sbc_pins(opened):
    r = opened.cmd("pin", pin="ATT_V1", action="write", value=0, confirm=True)
    assert not r["ok"] and "PCF8574" in r["error"]
    assert opened.att_levels() == [1] * 6
    # the former GPIO pins of the PE4302 are ordinary free pins now
    assert "Expert" in opened.cmd("pin", pin="P8.7", action="write", value=0, confirm=True)["error"]


def test_bad_values_are_refused(opened):
    assert not opened.cmd("pin", pin="P9.27", action="write", value=2, confirm=True)["ok"]
    assert not opened.cmd("pin", pin="P99.1", action="read")["ok"]
    assert not opened.cmd("pin", pin="P9.27", action="fly")["ok"]
    assert not opened.cmd("pin", action="read")["ok"]


def test_input_releases_a_line_without_confirm(opened):
    opened.cmd("pin", pin="P9.27", action="write", value=1, confirm=True)
    r = opened.cmd("pin", pin="P9.27", action="input")
    assert r["ok"] and r["dir"] == "in" and r["attenuation_db"] == 31.5
    assert opened.backend.lines[CE_GPIO].output is False


# ---------------------------------------------------------------- bus pins as GPIO
def test_spi_pin_as_gpio_switches_the_mux_and_back(opened):
    r = opened.cmd("pin", pin="P9.22", action="write", value=1, confirm=True)
    assert r["ok"]
    assert opened.backend.mux_log == [("P9_22", "gpio")]
    assert opened.cmd("status")["pins"]["P9.22"] == {"level": 1, "dir": "out"}
    before = len(opened.r4_words())
    assert opened.cmd("pin", pin="P9.22", action="bus")["ok"]
    assert opened.backend.mux_log[-1] == ("P9_22", "spi_sclk")
    assert opened.cmd("status")["pins"]["P9.22"] == {"level": None, "dir": "bus"}
    assert len(opened.r4_words()) == before + 1                   # the chip may have latched junk


def test_spi_send_takes_the_pins_back(opened):
    opened.cmd("pin", pin="P9.18", action="write", value=1, confirm=True)
    assert opened.cmd("spi", word=0x00580005, confirm=True)["ok"]
    assert ("P9_18", "spi") in opened.backend.mux_log
    assert opened.sent()[-1] == 0x00580005


def test_attenuator_takes_the_i2c_pins_back_and_is_written_again(opened):
    """While the I2C pins are GPIO anything could reach the expander: back on the bus its setting is sent again."""
    opened.cmd("atten", db=16.0, confirm=True)
    opened.cmd("pin", pin="P9.19", action="write", value=1, confirm=True)
    assert opened.cmd("status")["attenuation_db"] is None          # not readable while the pins are GPIO
    opened.backend.pcf.port = 0x00                                 # the junk
    assert opened.cmd("pin", pin="P9.19", action="bus")["ok"]
    assert ("P9_19", "i2c") in opened.backend.mux_log and opened.cmd("status")["attenuation_db"] == 16.0
    opened.cmd("pin", pin="P9.20", action="write", value=1, confirm=True)
    assert opened.cmd("atten", db=3.0, confirm=True)["ok"]         # takes the pins back by itself
    assert ("P9_20", "i2c") in opened.backend.mux_log and opened.cmd("status")["attenuation_db"] == 3.0


def test_safe_state_with_the_i2c_pins_as_gpio(opened):
    opened.cmd("atten", db=0.0, confirm=True)
    opened.cmd("pin", pin="P9.19", action="write", value=0, confirm=True)
    del opened.backend.pcf.bytes[:]
    opened.cmd("close")
    assert opened.backend.pcf.bytes == [0xFF]                      # straight to 31.5 dB, not back through 0 dB
    assert ("P9_19", "i2c") in opened.backend.mux_log


def test_close_restores_bus_and_expert_pins(opened):
    opened.cmd("pin", pin="P9.20", action="write", value=0, confirm=True)
    opened.cmd("pin", pin="P9.15", action="write", value=1, expert=True)
    opened.cmd("pin", pin="P9.27", action="write", value=1, confirm=True)
    opened.cmd("close")
    assert ("P9_20", "i2c") in opened.backend.mux_log
    assert opened.backend.lines[pinmap.PINS["P9.15"].gpio].output is False
    assert opened.backend.lines[pinmap.PINS["P9.27"].gpio].output is False


# ---------------------------------------------------------------- attenuator
def test_set_db_is_one_i2c_write_with_make_before_break(opened):
    opened.cmd("atten", db=15.5, confirm=True)
    del opened.backend.pcf.writes[:]
    r = opened.cmd("atten", db=16.0, confirm=True)
    assert r["ok"] and r["attenuation_db"] == 16.0 and r["warning"] == ""
    assert opened.backend.pcf.writes == [bytes([port_byte(0x3F), port_byte(0x20)])]
    assert r["port_bytes"] == ["0xFF", "0xC8"]
    assert r["writes"][0] == ["ATT_V6", 1]                       # the stage turning on goes first
    assert [w[0] for w in r["writes"][1:]] == list(pinmap.ATT_NETS[:5])


def test_atten_needs_a_confirm(opened):
    r = opened.cmd("atten", db=0.0)
    assert r["needs_confirm"] and "I2C_SCL" in r["error"] and opened.att_levels() == [1] * 6


def test_levels_ordered_vs_raw(opened):
    opened.cmd("atten", db=15.5, confirm=True)
    target = [0, 0, 0, 0, 0, 1]                                  # 16 dB
    ordered = opened.cmd("atten", levels=target, confirm=True)
    assert ordered["writes"][0] == ["ATT_V6", 1] and len(ordered["port_bytes"]) == 2
    opened.cmd("atten", db=15.5, confirm=True)
    raw = opened.cmd("atten", levels=target, raw=True, confirm=True)
    assert raw["port_bytes"] == [f"0x{port_byte(0x20):02X}"] and raw["attenuation_db"] == 16.0
    assert not opened.cmd("atten", levels=[1, 0], confirm=True)["ok"]


def test_missing_pull_ups_show_in_the_readback(opened):
    """The PCF8574 drives high only weakly: without pull-ups the PE4302 module's resistors win and the pin reads low."""
    opened.backend.pcf.pulled_down = 1 << 6                     # P6 = V6
    r = opened.cmd("atten", db=31.5, confirm=True)
    assert r["ok"] and r["attenuation_db"] == 15.5 and "V6" in r["warning"] and "pull-up" in r["warning"]
    assert opened.cmd("status")["att_ok"] is False


def test_missing_pull_ups_are_said_at_open():
    rig = Rig()
    rig.backend.pcf.pulled_down = 0xFF
    r = rig.open()
    assert any("pull-up" in w for w in r["warnings"]) and r["attenuation_db"] == 0.0


def test_backlight_and_address_come_from_the_config():
    from sadiy.server.bench import linux_backend

    cfg = config.load()
    assert linux_backend(cfg)._i2c_args == (2, 0x25)
    cfg["attenuator"]["pcf8574_address"] = 0x3F
    cfg["attenuator"]["pcf8574_backlight"] = 0
    assert linux_backend(cfg)._i2c_args == (2, 0x3F)
    rig = Rig()
    rig.bench.pcf_backlight = 0
    rig.open()
    assert rig.backend.pcf.writes == [bytes([0xF7])]


# ---------------------------------------------------------------- ADF4351
def test_r4_helpers():
    word = pack_r4(8, Outputs(), 200)
    on = r4_with_outputs(word, Outputs(main=Output(True, 5)))
    assert r4_enables_output(on) and not r4_enables_output(word)
    assert on == pack_r4(8, Outputs(main=Output(True, 5)), 200)
    assert r4_with_outputs(on, Outputs()) == word
    assert not r4_enables_output(0x00000020)                     # bit 5 of a non-R4 word is something else
    with pytest.raises(ValueError):
        r4_with_outputs(0x00000000, Outputs())


def test_raw_word_goes_out_big_endian(opened):
    r = opened.cmd("spi", word=0x00580005, confirm=True)
    assert r["ok"] and r["sent"] == ["0x00580005"]
    assert opened.backend.spi_sent[-1] == bytes.fromhex("00580005")


def test_raw_spi_needs_a_confirm_and_checks_the_range(opened):
    assert opened.cmd("spi", word=5)["needs_confirm"]
    assert not opened.cmd("spi", word=1 << 32, confirm=True)["ok"]
    assert not opened.cmd("spi", word="x", confirm=True)["ok"]


def test_init_sequence_keeps_its_order(opened):
    words = [0x00580005, R4_OFF, 0x000004B3, 0x00004E42, 0x08008011, 0x00320000]
    assert opened.cmd("spi", words=words, confirm=True)["ok"]
    assert opened.sent()[-6:] == words


def test_raw_r4_that_enables_an_output_is_refused(opened):
    before = len(opened.backend.spi_sent)
    r = opened.cmd("spi", word=R4_MAIN_ON, confirm=True)
    assert not r["ok"] and "RF output" in r["error"]
    r = opened.cmd("spi", words=[0x00580005, R4_MAIN_ON], confirm=True)      # nothing of the list goes out
    assert not r["ok"] and len(opened.backend.spi_sent) == before


def test_outputs_need_r0_then_lock_then_confirm(opened):
    assert "R0" in opened.cmd("rf", main=True, confirm=True)["error"]
    opened.lock()
    opened.backend.lines[LD_GPIO].external = 0                   # R0 sent but not locked
    assert "not locked" in opened.cmd("rf", main=True, confirm=True)["error"]
    opened.backend.lines[LD_GPIO].external = 1
    assert opened.cmd("rf", main=True)["needs_confirm"]
    r = opened.cmd("rf", main=True, power_dbm=-1, confirm=True)
    assert r["ok"] and r["rf"] == {"main": True, "aux": False}
    assert r4_enables_output(opened.sent()[-1])
    assert opened.cmd("status")["rf"]["main"] is True


def test_turning_outputs_off_needs_nothing(opened):
    assert opened.cmd("rf", main=False, aux=False)["ok"]
    assert not r4_enables_output(opened.sent()[-1])


def test_rf_keeps_the_divider_of_the_last_raw_r4(opened):
    r4 = pack_r4(16, Outputs(), 100)
    opened.cmd("spi", word=r4, confirm=True)
    opened.lock()
    opened.cmd("rf", main=True, power_dbm=5, confirm=True)
    assert opened.sent()[-1] == pack_r4(16, Outputs(main=Output(True, 5)), 100)


def test_while_rf_is_on_raw_words_and_spi_gpio_are_refused(opened):
    opened.lock()
    opened.cmd("rf", main=True, confirm=True)
    assert "RF output is on" in opened.cmd("spi", word=0x00580005, confirm=True)["error"]
    assert "RF output is on" in opened.cmd("pin", pin="P9.22", action="write", value=1, confirm=True)["error"]
    assert "RF output is on" in opened.cmd("pin", pin="P9.22", action="input")["error"]
    # an R4 that turns it off is the one raw word that is allowed, and the state follows
    assert opened.cmd("spi", word=R4_OFF, confirm=True)["ok"]
    assert opened.cmd("status")["rf"]["main"] is False


def test_close_turns_outputs_off(opened):
    opened.lock()
    opened.cmd("rf", aux=True, confirm=True)
    opened.cmd("close")
    assert not r4_enables_output(opened.sent()[-1]) and opened.sent()[-1] & 7 == 4


# ---------------------------------------------------------------- ADCs
def test_ain_is_the_only_adc(opened):
    assert opened.cmd("adc")["source"] == "ain"
    r = opened.cmd("adc", source="ads1115")
    assert not r["ok"] and "removed" in r["error"] and "safe state" not in r["error"]


def test_ain_raw_and_volts(opened):
    opened.backend.analog[0].raw = 2048
    r = opened.cmd("adc", source="ain", channel=0, n=4)
    assert r["raw"] == 2048 and r["volts"] == pytest.approx(2048 * 1.8 / 4095)
    assert r["volts_detector"] == pytest.approx(r["volts"] / 0.751)   # AIN0 has its own divider
    assert not opened.cmd("adc", source="ain", channel=7)["ok"]
    assert not opened.cmd("adc", source="dmm")["ok"]


def test_missing_i2c_bus_is_a_warning_not_a_failure():
    rig = Rig()

    def no_bus(address=None):
        raise OSError("no /dev/i2c-2")

    rig.backend.i2c = no_bus
    r = rig.open()
    assert r["ok"] and any("PE4302" in w and "/dev/i2c-2" in w for w in r["warnings"])
    assert r["attenuator"] is False and r["attenuation_db"] is None
    assert "not available" in rig.cmd("atten", db=3.0, confirm=True)["error"]
    assert not rig.cmd("pattern", action="start", spec={"kind": "walking", "signals": ["ATT_V1"]}, confirm=True)["ok"]
    assert rig.cmd("spi", word=0x00580005, confirm=True)["ok"]      # the rest still works
    assert rig.cmd("close")["ok"]


def test_spi_missing_is_a_warning_that_says_rf_state_is_unknown():
    rig = Rig()

    def no_bus():
        raise ImportError("no spidev")

    rig.backend.spi = no_bus
    r = rig.open()
    assert r["ok"] and any("RF output state is unknown" in w for w in r["warnings"])
    assert "not available" in rig.cmd("spi", word=5, confirm=True)["error"]
    assert rig.cmd("close")["ok"]


# ---------------------------------------------------------------- errors go to the safe state
def test_hardware_error_returns_everything_to_safe(opened):
    opened.cmd("atten", db=0.0, confirm=True)
    assert opened.att_levels() == [0] * 6

    def boom(_data):
        raise OSError("SPI went away")

    opened.backend.spi_bus.on_xfer = boom
    r = opened.cmd("spi", word=0x00580005, confirm=True)
    assert not r["ok"] and "safe state" in r["error"] and "SPI went away" in r["error"]
    assert opened.att_levels() == [1] * 6
    assert "SPI went away" in opened.cmd("status")["last_error"]
    assert opened.bench.active                                    # still open: the operator sees what happened


def test_failing_mux_changes_nothing(opened):
    def boom(_name, _mode):
        raise OSError("config-pin: not found")

    opened.backend.set_mux = boom
    r = opened.cmd("pin", pin="P9.22", action="write", value=1, confirm=True)
    assert not r["ok"] and "config-pin" in r["error"]
    assert opened.att_levels() == [1] * 6


# ---------------------------------------------------------------- patterns
def start(rig, spec, rate=100.0, loop=False, **kw):
    kw.setdefault("confirm", True)
    return rig.cmd("pattern", action="start", spec=spec, rate_hz=rate, loop=loop, **kw)


def run_for(rig, seconds):
    end = rig.clock.t + seconds
    while rig.clock.t < end and rig.bench.pattern_running:
        rig.bench.service(0.01)


def test_pattern_needs_a_confirm_and_checks_every_pin(opened):
    spec = {"kind": "walking", "signals": ["ATT_V1", "ATT_V2"]}
    assert start(opened, spec, confirm=False)["needs_confirm"]
    assert not start(opened, {"kind": "walking", "signals": ["SYN_LD"]})["ok"]
    assert not start(opened, {"kind": "walking", "signals": ["P9.1"]})["ok"]
    assert not start(opened, {"kind": "walking", "signals": ["P9.39"]})["ok"]
    assert "Expert" in start(opened, {"kind": "walking", "signals": ["P9.15"]})["error"]
    assert not opened.bench.pattern_running


def test_pattern_runs_on_schedule_and_writes_what_was_previewed(opened):
    from sadiy import patterns

    spec = {"kind": "walking", "signals": ["ATT_V1", "ATT_V2", "ATT_V3"]}
    expected = patterns.from_spec(spec, pinmap.ATT_NETS)
    assert start(opened, spec, rate=100.0)["ok"]
    t0 = opened.clock.t
    del opened.backend.pcf.writes[:]
    r = opened.cmd("status")["pattern"]
    assert r["running"] and r["total"] == 4
    run_for(opened, 10.0)
    # one write per step; its last byte has the lines of the preview (the others stay in), then back to safe
    level, finals = {n: 1 for n in pinmap.ATT_NETS}, []
    level.update(expected.idle)
    for group in expected.groups:
        level.update({e.signal: e.level for e in group})
        finals.append(sum(level[n] << i for i, n in enumerate(pinmap.ATT_NETS)))
    writes = opened.backend.pcf.writes
    assert [levels_of(w[-1]) for w in writes[:len(finals)]] == finals and writes[len(finals):] == [bytes([0xFF])]
    assert opened.clock.t - t0 == pytest.approx(0.03, abs=0.015)  # 4 steps at 100 per s, the first at once
    done = opened.cmd("status")["pattern"]
    assert done["running"] is False and done["end"] == "finished" and done["steps"] == 4


def test_lines_go_back_to_safe_after_a_pattern(opened):
    assert start(opened, {"kind": "walking", "signals": list(pinmap.ATT_NETS)})["ok"]
    assert opened.att_levels() == [0] * 6                         # idle of a walking one
    run_for(opened, 10.0)
    assert opened.att_levels() == [1] * 6


def test_loop_runs_until_stopped(opened):
    assert start(opened, {"kind": "square", "signals": ["ATT_V1"]}, rate=1000.0, loop=True)["ok"]
    run_for(opened, 0.1)
    st = opened.cmd("status")["pattern"]
    assert st["running"] and st["loops"] >= 10
    assert st["measured_hz"] == pytest.approx(1000.0, rel=0.2)
    r = opened.cmd("pattern", action="stop")
    assert r["pattern"]["end"] == "stopped" and not opened.bench.pattern_running
    assert opened.att_levels() == [1] * 6


def test_other_commands_are_refused_during_a_pattern(opened):
    start(opened, {"kind": "square", "signals": ["ATT_V1"]}, loop=True)
    for reply in (opened.cmd("atten", db=1.0, confirm=True), opened.cmd("spi", word=5, confirm=True),
                  opened.cmd("pin", pin="P9.27", action="read"), opened.cmd("adc"),
                  start(opened, {"kind": "square", "signals": ["ATT_V2"]})):
        assert not reply["ok"] and "running" in reply["error"]
    assert opened.cmd("status")["ok"]


def test_lease_expiry_stops_a_looping_pattern(opened):
    start(opened, {"kind": "square", "signals": ["ATT_V1"]}, loop=True)
    opened.clock.t += 6.0
    opened.daemon.service_bench()
    assert not opened.bench.active and not opened.bench.pattern_running
    assert opened.att_levels() == [1] * 6


def test_close_during_a_pattern(opened):
    start(opened, {"kind": "square", "signals": ["ATT_V1"]}, loop=True)
    assert opened.cmd("close")["ok"]
    assert opened.att_levels() == [1] * 6 and not opened.bench.pattern_running


def test_hardware_error_during_a_pattern_stops_it_safely(opened):
    start(opened, {"kind": "square", "signals": ["ATT_V1"]}, loop=True)
    pcf = opened.backend.pcf
    original = pcf.write

    def boom(_data):
        pcf.write = original                                       # only once: the safe state must get through
        raise OSError("i2c went away")

    pcf.write = boom
    opened.bench.service(0.01)
    assert not opened.bench.pattern_running and opened.att_levels() == [1] * 6
    st = opened.cmd("status")
    assert "i2c went away" in st["last_error"] and st["pattern"]["end"] == "error"


def test_pattern_over_expander_and_sbc_pins(opened):
    assert start(opened, {"kind": "walking", "signals": ["ATT_V1", "P9.15"]}, expert=True)["ok"]
    run_for(opened, 10.0)
    assert opened.att_levels() == [1] * 6 and opened.backend.lines[pinmap.PINS["P9.15"].gpio].output is False


def test_pattern_cannot_use_the_attenuator_and_the_i2c_pins_as_gpio(opened):
    r = start(opened, {"kind": "walking", "signals": ["ATT_V1", "I2C_SCL"]})
    assert not r["ok"] and "I2C bus" in r["error"] and opened.backend.mux_log == []


def test_spi_pin_pattern_restores_the_bus_and_rewrites_r4(opened):
    before = len(opened.r4_words())
    assert start(opened, {"kind": "walking", "signals": ["SYN_CLK", "SYN_DATA", "SYN_LE"]})["ok"]
    assert ("P9_22", "gpio") in opened.backend.mux_log
    run_for(opened, 10.0)
    assert opened.backend.mux_log[-1] in (("P9_22", "spi_sclk"), ("P9_18", "spi"), ("P9_17", "spi_cs"))
    assert {"P9_22", "P9_18", "P9_17"} == {n for n, m in opened.backend.mux_log if m != "gpio"}
    assert len(opened.r4_words()) == before + 1


def test_expert_pin_pattern_releases_the_line(opened):
    assert start(opened, {"kind": "square", "signals": ["P9.15"]}, expert=True, confirm=False)["ok"]
    run_for(opened, 10.0)
    assert opened.backend.lines[pinmap.PINS["P9.15"].gpio].output is False


def test_adf4351_frame_pattern_goes_through_spi(opened):
    assert start(opened, {"kind": "adf4351_frame", "words": [0x00580005], "repeat": 3})["ok"]
    run_for(opened, 10.0)
    assert opened.sent()[-3:] == [0x00580005] * 3
    assert opened.cmd("status")["pattern"]["steps"] == 3


def test_adf4351_frame_pattern_cannot_enable_outputs(opened):
    r = start(opened, {"kind": "adf4351_frame", "words": [R4_MAIN_ON]})
    assert not r["ok"] and "RF output" in r["error"]


def test_pattern_bad_arguments(opened):
    assert not start(opened, {"kind": "square", "signals": ["ATT_V1"]}, rate=0)["ok"]
    assert not start(opened, {"kind": "nope"})["ok"]
    assert not opened.cmd("pattern", action="pause")["ok"]
    assert not opened.cmd("pattern", action="start")["ok"]        # no spec


def test_stop_without_a_pattern_is_harmless(opened):
    assert opened.cmd("pattern", action="stop")["ok"]


# ---------------------------------------------------------------- Linux backend, without touching any hardware
def test_sysfs_direction_and_level(tmp_path, monkeypatch):
    from sadiy.hal.linux import SysfsGpio

    monkeypatch.setattr(SysfsGpio, "ROOT", tmp_path)
    (tmp_path / "gpio66").mkdir()
    line = SysfsGpio(66, output=True, initial=1)
    assert (tmp_path / "gpio66" / "direction").read_text() == "high"
    line.set_direction(True, 0)
    assert (tmp_path / "gpio66" / "direction").read_text() == "low"
    line.set_direction(False)
    assert (tmp_path / "gpio66" / "direction").read_text() == "in"
    line.write(1)
    assert line.read() == 1


def test_mux_failure_is_an_oserror(monkeypatch):
    import subprocess

    from sadiy.hal.linux import LinuxBackend

    calls = []

    def fake_run(argv, **kw):
        calls.append(argv)
        raise FileNotFoundError("config-pin")

    monkeypatch.setattr(subprocess, "run", fake_run)
    with pytest.raises(OSError, match="config-pin P9_22 gpio"):
        LinuxBackend().set_mux("P9_22", "gpio")
    assert calls == [["config-pin", "P9_22", "gpio"]]


def test_linux_i2c_uses_the_device_address(monkeypatch):
    import fcntl
    import os

    from sadiy.hal.linux import LinuxI2c

    r, w = os.pipe()
    seen = {}
    monkeypatch.setattr(os, "open", lambda path, flags: seen.setdefault("path", path) and w)
    monkeypatch.setattr(fcntl, "ioctl", lambda fd, req, arg: seen.update(req=req, addr=arg))
    bus = LinuxI2c(2, 0x48)
    assert seen == {"path": "/dev/i2c-2", "req": LinuxI2c.I2C_SLAVE, "addr": 0x48}
    bus.write(b"\x01")
    assert os.read(r, 1) == b"\x01"
    bus.close()
    os.close(r)


# ---------------------------------------------------------------- what the real BBB showed (kernel 6.18, bbb-info)
# chip name in sysfs -> (base, label, register address). The label says bank 0 where the hardware is bank 1.
BBB_618 = {"gpiochip512": (512, "gpio-0-31", "4804c000"), "gpiochip544": (544, "gpio-32-63", "481ac000"),
           "gpiochip576": (576, "gpio-64-95", "481ae000"), "gpiochip608": (608, "gpio-96-127", "44e07000")}


def fake_sysfs(root, chips=BBB_618):
    for name, (base, label, address) in chips.items():
        chip = root / name
        chip.mkdir(parents=True)
        (chip / "base").write_text(f"{base}\n")
        (chip / "label").write_text(f"{label}\n")
        device = root / "platform" / f"{address}.target-module" / f"{address}.gpio"
        device.mkdir(parents=True)
        (chip / "device").symlink_to(device)
    return root


def test_banks_are_found_by_address_not_by_chip_order(tmp_path):
    from sadiy.hal.linux import gpio_bank_bases

    assert gpio_bank_bases(fake_sysfs(tmp_path)) == {0: 608, 1: 512, 2: 544, 3: 576}


@pytest.mark.parametrize("pin, chip, line", [
    # chip index and line as printed by gpioinfo on the real board
    ("P8.12", 0, 12), ("P8.11", 0, 13), ("P9.23", 0, 17), ("P8.10", 1, 4), ("P9.27", 2, 19),
    ("P9.22", 3, 2), ("P9.18", 3, 4), ("P9.17", 3, 5), ("P9.20", 3, 12), ("P9.19", 3, 13),
])
def test_sysfs_numbers_match_gpioinfo_on_the_real_board(tmp_path, pin, chip, line):
    from sadiy.hal.linux import gpio_bank_bases, sysfs_number

    bases = gpio_bank_bases(fake_sysfs(tmp_path))
    assert sysfs_number(pinmap.PINS[pin].gpio, bases) == 512 + 32 * chip + line


def test_old_kernel_numbering_still_works(tmp_path):
    from sadiy.hal.linux import gpio_bank_bases, sysfs_number

    old = {"gpiochip0": (0, "gpio-0-31", "44e07000"), "gpiochip32": (32, "gpio-32-63", "4804c000"),
           "gpiochip64": (64, "gpio-64-95", "481ac000"), "gpiochip96": (96, "gpio-96-127", "481ae000")}
    assert sysfs_number(66, gpio_bank_bases(fake_sysfs(tmp_path, old))) == 66


def test_unknown_chips_are_refused_rather_than_guessed(tmp_path):
    from sadiy.hal.linux import gpio_bank_bases

    partial = dict(list(BBB_618.items())[:3])
    with pytest.raises(OSError, match=r"banks \[0\]"):
        gpio_bank_bases(fake_sysfs(tmp_path, partial))


def test_chip_without_a_device_link_is_refused(tmp_path):
    from sadiy.hal.linux import gpio_bank_bases

    (tmp_path / "gpiochip512").mkdir()
    (tmp_path / "gpiochip512" / "base").write_text("512\n")
    with pytest.raises(OSError):
        gpio_bank_bases(tmp_path)


def test_linux_backend_opens_the_translated_line(tmp_path, monkeypatch):
    from sadiy.hal import linux

    fake_sysfs(tmp_path)
    (tmp_path / "gpio546").mkdir()
    monkeypatch.setattr(linux.SysfsGpio, "ROOT", tmp_path)
    linux.LinuxBackend().gpio(pinmap.PINS["P8.7"].gpio, output=True, initial=1)
    assert (tmp_path / "gpio546" / "direction").read_text() == "high"


def test_missing_gpio_chips_only_warn_at_open(tmp_path, monkeypatch):
    """A kernel where the banks can not be identified must not drive anything, or crash the daemon."""
    from sadiy.hal import linux

    monkeypatch.setattr(linux.SysfsGpio, "ROOT", tmp_path)
    rig = Rig()
    rig.bench.backend = linux.LinuxBackend()
    rig.bench.backend.spi = rig.backend.spi
    rig.bench.backend.i2c = rig.backend.i2c
    r = rig.open()
    assert r["ok"] and any("SYN_LD not available" in w for w in r["warnings"])
    assert r["attenuation_db"] == 31.5                         # the attenuator needs only the I2C bus
    assert rig.cmd("close")["ok"]


@pytest.fixture
def no_mux():
    rig = Rig()
    rig.backend.can_mux = False
    rig.open()
    return rig


@pytest.mark.parametrize("pin", ["P9.22", "P9.19"])
def test_without_config_pin_bus_pins_stay_on_their_bus(no_mux, pin):
    r = no_mux.cmd("pin", pin=pin, action="write", value=1, confirm=True)
    assert not r["ok"] and "config-pin" in r["error"] and "safe state" not in r["error"]
    assert "config-pin" in no_mux.cmd("pin", pin=pin, action="input")["error"]
    assert no_mux.backend.mux_log == [] and no_mux.cmd("status")["last_error"] == ""


def test_without_config_pin_a_bus_pattern_is_refused_before_touching_anything(no_mux):
    no_mux.backend.log.events.clear()
    del no_mux.backend.pcf.bytes[:]
    r = no_mux.cmd("pattern", action="start", spec={"kind": "walking", "signals": ["ATT_V1", "SYN_CLK"]}, confirm=True)
    assert not r["ok"] and "config-pin" in r["error"]
    assert no_mux.backend.log.events == [] and no_mux.backend.pcf.bytes == [] and not no_mux.bench.pattern_running


def test_without_config_pin_everything_else_still_works(no_mux):
    assert no_mux.cmd("status")["ok"]
    assert no_mux.cmd("pin", pin="P9.27", action="write", value=1, confirm=True)["ok"]
    assert no_mux.cmd("atten", db=3.0, confirm=True)["ok"]
    assert no_mux.cmd("spi", word=0x00580005, confirm=True)["ok"]
    assert no_mux.cmd("adc", source="ain")["ok"]
    assert no_mux.cmd("pattern", action="start", spec={"kind": "adf4351_frame", "words": [5]}, confirm=True)["ok"]
    assert no_mux.cmd("close")["ok"] and no_mux.backend.mux_log == []


def test_open_reports_whether_pins_can_change_function(rig):
    assert rig.open()["limits"]["can_mux"] is True


def test_nothing_on_the_i2c_bus_closes_it_and_only_warns():
    """The dry test: nothing connected, so the PCF8574 does not answer."""
    rig = Rig()
    rig.backend.pcf.present = False
    r = rig.open()
    assert r["ok"] and any("no PCF8574 answers at 0x25, 0x23, 0x26, 0x27" in w for w in r["warnings"])
    assert rig.backend.pcf.closed and "not available" in rig.cmd("atten", db=1.0, confirm=True)["error"]
    assert rig.cmd("close")["ok"]


def test_spi_error_names_the_device_and_what_is_there(tmp_path, monkeypatch):
    from sadiy.hal import linux

    (tmp_path / "spidev0.0").touch()
    (tmp_path / "spidev0.1").touch()

    def no_device(self, *args):
        raise FileNotFoundError(2, "No such file or directory")

    monkeypatch.setattr(linux.SpidevBus, "__init__", no_device)
    monkeypatch.setattr(linux.LinuxBackend, "DEV", tmp_path)
    with pytest.raises(OSError, match=r"/dev/spidev1\.0 .*Present: spidev0\.0, spidev0\.1.*spi_bus"):
        linux.LinuxBackend(spi_bus=1).spi()


def test_refused_spi_command_says_why_not_just_that_it_failed():
    rig = Rig()

    def no_bus():
        raise OSError("could not open /dev/spidev1.0")

    rig.backend.spi = no_bus
    rig.open()
    for reply in (rig.cmd("spi", word=5, confirm=True), rig.cmd("rf", main=False)):
        assert not reply["ok"] and "/dev/spidev1.0" in reply["error"]
    assert "/dev/spidev1.0" in rig.cmd("pattern", action="start", spec={"kind": "adf4351_frame", "words": [5]}, confirm=True)["error"]


# ---------------------------------------------------------------- bench_synth: preset in one step, readback
def synth(rig, f_hz=110.7e6, **kw):
    return rig.cmd("synth", f_hz=f_hz, **kw)


def test_synth_programs_all_six_words_with_the_outputs_off(opened):
    r = synth(opened, confirm=True)
    assert r["ok"] and r["locked"] is True and r["note"] == "" and r["rf"] == {"main": False, "aux": False}
    assert abs(r["f_actual_hz"] - 110.7e6) < 100
    words = opened.sent()[-6:]
    assert [w & 7 for w in words] == [5, 4, 3, 2, 1, 0] and not any(r4_enables_output(w) for w in words)
    assert r["sent"] == [f"0x{w:08X}" for w in words]


def test_synth_asks_for_the_spi_confirm_before_writing(opened):
    before = len(opened.backend.spi_sent)
    r = synth(opened)
    assert r["needs_confirm"] and r["confirm_kind"] == "pins" and len(opened.backend.spi_sent) == before


def test_synth_output_needs_lock_and_its_own_confirm(opened):
    r = synth(opened, main=True, confirm=True)
    assert r["needs_confirm"] and r["confirm_kind"] == "rf"
    assert not any(r4_enables_output(w) for w in opened.sent())          # nothing was written yet
    r = synth(opened, main=True, power_dbm=2, confirm=True, confirm_rf=True)
    assert r["ok"] and r["locked"] and r["rf"] == {"main": True, "aux": False}
    assert r4_enables_output(opened.sent()[-1])
    assert opened.cmd("status")["synth"]["main"] == {"enabled": True, "power_dbm": 2}


def test_synth_that_does_not_lock_leaves_the_output_off(opened):
    opened.backend.lock_gpio = None                     # the fake PLL never reports lock
    r = synth(opened, main=True, confirm=True, confirm_rf=True)
    assert r["ok"] and r["locked"] is False and "did not lock" in r["note"]
    assert r["rf"] == {"main": False, "aux": False} and not any(r4_enables_output(w) for w in opened.sent())
    assert opened.clock.t > 100.0 + 0.19                # it waited for lock detect about 0.2 s


def test_synth_turns_a_running_output_off_before_it_moves_the_pll(opened):
    assert synth(opened, confirm=True, confirm_rf=True, main=True)["rf"]["main"]
    before = len(opened.sent())
    assert synth(opened, f_hz=250e6, confirm=True)["ok"]
    words = opened.sent()[before:]
    assert [w & 7 for w in words] == [4, 5, 4, 3, 2, 1, 0] and not any(r4_enables_output(w) for w in words)


def test_synth_refuses_what_the_pll_or_the_mixer_can_not_take(opened):
    assert "outside" in synth(opened, f_hz=10e6, confirm=True)["error"]
    assert "power" in synth(opened, power_dbm=3, confirm=True)["error"]
    r = synth(opened, f_hz=800e6, main=True, confirm=True, confirm_rf=True)
    assert not r["ok"] and "AD831" in r["error"]
    assert not any(r4_enables_output(w) for w in opened.sent())
    assert synth(opened, f_hz=800e6, confirm=True)["ok"]           # to look at it elsewhere, output off


def test_synth_is_refused_while_a_pattern_runs_or_without_bench_mode(rig):
    assert not synth(rig)["ok"]
    rig.open()
    assert start(rig, {"kind": "walking", "signals": ["ATT_V1", "ATT_V2"]}, rate=10.0, loop=True)["ok"]
    assert "pattern" in synth(rig, confirm=True)["error"]


def test_status_has_the_decoded_synth_readback(opened):
    s0 = opened.cmd("status")["synth"]
    assert s0["programmed"] is False and s0["f_out_hz"] is None and s0["ld"] == 0
    assert s0["main"] == {"enabled": False, "power_dbm": -4} and list(s0["words"]) == ["R4"]
    synth(opened, f_hz=100e6, confirm=True)
    s1 = opened.cmd("status")["synth"]
    assert s1["programmed"] and abs(s1["f_out_hz"] - 100e6) < 1 and s1["mode"] == "integer-N" and s1["ld"] == 1
    assert (s1["int_n"], s1["frac"], s1["rf_div"]) == (128, 0, 32)
    assert list(s1["words"]) == ["R5", "R4", "R3", "R2", "R1", "R0"]
    # raw words show up too, and the decoded output follows what was really written last
    opened.cmd("spi", word=pack_r4(16, Outputs(), 200), confirm=True)
    assert opened.cmd("status")["synth"]["rf_div"] == 16


def test_daemon_status_reports_the_lo_and_the_synth(opened):
    st = opened.daemon.apply({"cmd": "status"})
    assert st["lo"] == {"if_hz": 10.7e6, "injection": "high", "pfd_hz": 25e6, "mod_max": 4095}
    assert st["synth"]["source"] == "bench"
    opened.cmd("close")
    assert opened.daemon.apply({"cmd": "status"})["synth"] is None          # idle: nothing knows
    assert opened.daemon.apply({"cmd": "run"})["ok"]
    sw = opened.daemon.apply({"cmd": "status"})["synth"]
    assert sw == {"source": "sweep", "f_out_hz": None, "ld": 1}              # nothing tuned yet
    opened.daemon.step()
    sw = opened.daemon.apply({"cmd": "status"})["synth"]
    assert sw["source"] == "sweep" and sw["f_out_hz"] > 40e6 and sw["ld"] == 1


@pytest.mark.parametrize("address", [0x25, 0x23, 0x26, 0x3B])
def test_bench_finds_the_expander_at_any_searched_address(address):
    rig = Rig()
    rig.backend.pcf.address = address
    r = rig.open()
    assert r["ok"] and r["attenuator"] and r["pcf_address"] == address and not any("PE4302" in w for w in r["warnings"])
    assert rig.backend.pcf.writes == [bytes([0xFF])]


def test_bench_with_one_configured_address_does_not_search():
    cfg = config.load()
    cfg["attenuator"]["pcf8574_address"] = 0x23
    from sadiy.server.bench import Bench

    backend = FakeBackend()                                     # its expander sits at 0x25
    bench = Bench(backend, cfg)
    r = bench.handle({"cmd": "bench_open"})
    assert r["pcf_address"] is None and any("no PCF8574 answers at 0x23" in w for w in r["warnings"])


def test_shutdown_closes_the_sweep_engine_and_survives_a_failing_close(opened):
    calls = []

    class Offload:
        def close(self):
            calls.append("close")
            raise OSError("registers gone")

    class Engine:
        offload = Offload()

    opened.daemon.engine = Engine()
    opened.daemon.shutdown()
    assert calls == ["close"] and not opened.bench.active
