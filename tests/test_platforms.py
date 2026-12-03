"""The platform layer: BBB and EBAZ4205 pin maps, `platforms`, the bench on the EBAZ map, the pin list of pins.toml."""
import json
import tomllib
from pathlib import Path

import pytest

from sadiy import config, pinmap, pinmap_ebaz, platforms
from sadiy.hal.fake import FakeBackend
from sadiy.server.bench import Bench, fake_backend
from sadiy.server.sweepd import Sweepd, build_sim_engine
from sadiy.ui import bench_core

PINS_TOML = Path(__file__).resolve().parents[1] / "zynq-ebaz" / "rtl" / "vivado" / "pins.toml"


# ---------------------------------------------------------------- platforms
@pytest.mark.real_default_platform
def test_names_and_default():
    assert platforms.NAMES == ("bbb", "ebaz")
    assert platforms.DEFAULT == "ebaz"                  # the main board since 2026-11-25; the BBB is the backup
    assert platforms.get() is pinmap_ebaz.EBAZ
    assert platforms.get("bbb") is pinmap.BBB
    assert platforms.get("ebaz") is pinmap_ebaz.EBAZ


@pytest.mark.parametrize("name,want", [("BBB", "bbb"), (" ebaz ", "ebaz"), ("ebaz-ps", "ebaz"), ("ebaz-pl", "ebaz"), (None, "ebaz")])
@pytest.mark.real_default_platform
def test_normalize(name, want):
    assert platforms.normalize(name) == want


def test_unknown_platform_is_an_error():
    with pytest.raises(ValueError, match="unknown platform"):
        platforms.get("rpi")


@pytest.mark.real_default_platform
def test_from_config():
    assert platforms.from_config({}).name == "ebaz"
    assert platforms.from_config({"platform": {"name": "bbb"}}).name == "bbb"
    assert platforms.from_config({"platform": {"name": "ebaz-pl"}}).name == "ebaz"
    assert config.load()["platform"]["name"] == "ebaz"


def test_bbb_map_is_the_module_level_one():
    assert pinmap.BBB.pins is pinmap.PINS
    assert pinmap.BBB.by_net is pinmap.BY_NET
    assert len(pinmap.BBB.pins) == 92


# ---------------------------------------------------------------- the EBAZ map
def test_ebaz_pins():
    pm = pinmap_ebaz.EBAZ
    assert len(pm.pins) == 60
    assert {p.header for p in pm.pins.values()} == {"DATA1", "DATA2", "DATA3"}
    assert not set(pm.att_nets) & set(pm.by_net)                      # the PE4302 hangs on the PCF8574
    spare = [pm.pins[f"DATA3.{n}"] for n in (14, 13, 15, 18, 17, 20)]       # EMIO 0..5, on the short connector since 2026-12-03
    assert all(p.net is None and p.access == pinmap.EXPERT for p in spare)
    assert [p.gpio for p in spare] == [54, 55, 56, 57, 58, 59]           # EMIO n is 54 + n
    assert pm.ids(pm.spi_nets) == ("DATA3.11", "DATA3.5", "DATA3.6")          # clock, data, LE: the short connector
    assert pm.ids(pm.i2c_nets) == ("DATA3.9", "DATA3.7")          # SCL, SDA
    assert pm.by_net[pm.lock_net].access == pinmap.INPUT_ONLY
    assert pm.by_net[pm.ce_net].access == pinmap.WIRED
    assert (pm.by_net["SYN_CE"].gpio, pm.by_net["SYN_LD"].gpio) == (60, 61)
    assert pm.find("I2C_SCL") is pm.pins["DATA3.9"]
    with pytest.raises(KeyError):
        pm.find("ATT_V1")
    with pytest.raises(KeyError):
        pm.find("P8.7")


def test_ebaz_has_every_net_but_the_bbb_adc():
    missing = {n["id"] for n in pinmap.NETS if not n.get("ebaz")}
    assert missing == {"DET_ADC", "ADC_GND"}
    assert set(pinmap_ebaz.BY_NET) == {n["id"] for n in pinmap.NETS} - missing


def test_ebaz_display_pins_cannot_be_driven():
    pm = pinmap_ebaz.EBAZ
    for pin in pm.pins.values():
        if pin.net is None:
            spare = pin.header == "DATA3" and pin.number in pinmap_ebaz.SPARE_EMIO     # the former PE4302 balls: spare EMIO GPIO
            assert pin.access == (pinmap.EXPERT if spare else pinmap.DISPLAY), pin.id
    assert not any(p.ain is not None for p in pm.pins.values())


def test_ebaz_boards_have_no_ain_block():
    assert [b.title for b in pinmap_ebaz.EBAZ.boards] == ["PCF8574", "ADF4351"]
    assert "AIN0" in [b.title for b in pinmap.BBB.boards]


def _toml_signals():
    return {s["name"]: s for s in tomllib.loads(PINS_TOML.read_text())["signal"]}


def test_ebaz_pin_map_agrees_with_pins_toml():
    """pins.toml is the master list of the PCB and the XDC; pinmap_ebaz copies balls and port names. A ball that no
    port uses (the old adapter's LCD, LEDs and keys are gone) has no role in the pin map either."""
    by_pin = {(s["connector"], s["pin"]): s for s in _toml_signals().values()}
    roles = {"DATA1": pinmap_ebaz.DATA1_ROLES, "DATA2": pinmap_ebaz.DATA2_SIGNALS, "DATA3": pinmap_ebaz.DATA3_SIGNALS}
    for header, balls in pinmap_ebaz.BALLS.items():
        for number, ball in balls.items():
            if (header, number) not in by_pin:
                assert number not in roles[header], f"{header}.{number} has a role but no port in pins.toml"
                continue
            assert by_pin[(header, number)]["ball"] == ball, f"{header}.{number}"
    for header, signals in roles.items():
        for number, signal in signals.items():
            sig = by_pin[(header, number)]
            assert sig["name"] == signal, f"{header}.{number}"
            assert sig.get("active", True) or header == "DATA2", f"{header}.{number}"     # the AD9226 ports are ADC_PADS only
    assert {n for (h, n) in by_pin if h == "DATA3"} == set(pinmap_ebaz.DATA3_SIGNALS)
    assert {n for (h, n) in by_pin if h == "DATA2"} == set(pinmap_ebaz.DATA2_SIGNALS)           # the AD9226 block
    assert not {n for (h, n) in by_pin if h == "DATA1"}                                     # DATA1: HDMI terminations, no port
    used = {s["ball"] for s in _toml_signals().values()}
    assert not used & set(pinmap_ebaz.HDMI_BALLS)          # the balls the carrier ties to 3.3 V with 49.9 ohm
    names = " ".join(_toml_signals())
    assert "lcd_" not in names and "led[" not in names and "keys[" not in names


# ---------------------------------------------------------------- bench on the EBAZ map
def _ebaz_rig(sim=True):
    cfg = config.load()
    bench = Bench(fake_backend("ebaz"), cfg, platform="ebaz")
    daemon = Sweepd(cfg, build_sim_engine(cfg), bench)
    daemon.running = False

    def call(cmd):
        return json.loads(json.dumps(daemon.apply(json.loads(json.dumps(cmd)))))

    return daemon, bench, call


def test_fake_backend_for_ebaz_has_no_pin_mux():
    assert fake_backend("ebaz").can_mux is False
    assert fake_backend("bbb").can_mux is True
    assert fake_backend(pinmap_ebaz.EBAZ).can_mux is False


def test_bench_defaults_to_the_config_platform():
    cfg = config.load()
    assert Bench(FakeBackend(lock_gpio=pinmap.BY_NET["SYN_LD"].gpio), cfg).pm.name == "bbb"
    assert Bench(FakeBackend(lock_gpio=61), dict(cfg, platform={"name": "ebaz"})).pm.name == "ebaz"


def test_sweepd_status_and_bench_open_name_the_platform():
    daemon, _bench, call = _ebaz_rig()
    assert call({"cmd": "status"})["platform"] == "ebaz"
    opened = call({"cmd": "bench_open"})
    assert opened["ok"] and opened["platform"] == "ebaz"
    assert opened["limits"]["can_mux"] is False
    assert set(opened["pins"]) >= {"DATA3.9", "DATA3.8", "DATA3.19"}
    assert not any(pid.startswith(("P8", "P9")) for pid in opened["pins"])


def test_ebaz_bench_rejects_bbb_pins_and_bus_pins():
    _daemon, _bench, call = _ebaz_rig()
    tok = call({"cmd": "bench_open"})["token"]
    wrong = call({"cmd": "bench_pin", "token": tok, "pin": "P8.7", "action": "read"})
    assert not wrong["ok"] and "EBAZ4205" in wrong["error"]
    assert call({"cmd": "bench_pin", "token": tok, "pin": "SYN_CE", "action": "read"})["ok"]
    expander = call({"cmd": "bench_pin", "token": tok, "pin": "ATT_V1", "action": "read"})
    assert not expander["ok"] and "PCF8574" in expander["error"]
    spare = call({"cmd": "bench_pin", "token": tok, "pin": "DATA3.14", "action": "write", "value": 1, "confirm": True})
    assert not spare["ok"] and "xpert" in spare["error"]
    # DATA3.11 is the SPI clock, wired to the PS in the bitstream: it can not become a GPIO
    gpio = call({"cmd": "bench_pin", "token": tok, "pin": "DATA3.11", "action": "read"})
    assert not gpio["ok"] or gpio.get("dir") != "out"
    atten = call({"cmd": "bench_atten", "token": tok, "db": 31.5, "confirm": True})
    assert atten["ok"] and atten["attenuation_db"] == 31.5


def test_bbb_bench_rejects_ebaz_pins():
    cfg = config.load()
    daemon = Sweepd(cfg, build_sim_engine(cfg), Bench(fake_backend(), cfg))
    daemon.running = False
    tok = daemon.apply({"cmd": "bench_open"})["token"]
    reply = daemon.apply({"cmd": "bench_pin", "token": tok, "pin": "DATA3.14", "action": "read"})
    assert not reply["ok"] and "BeagleBone" in reply["error"]


def test_attenuator_pattern_runs_through_the_expander_on_ebaz():
    _daemon, _bench, call = _ebaz_rig()
    tok = call({"cmd": "bench_open"})["token"]
    reply = call({"cmd": "bench_pattern", "token": tok, "action": "start", "confirm": True,
                  "spec": {"kind": "pe4302_stages", "mode": "one_out"}, "rate_hz": 5.0, "loop": False})
    assert reply["ok"], reply
    call({"cmd": "bench_pattern", "token": tok, "action": "stop"})


# ---------------------------------------------------------------- the session refuses a platform mismatch
def test_session_refuses_a_daemon_of_the_other_platform():
    daemon, _bench, call = _ebaz_rig()
    daemon.bench.pm  # ebaz daemon, BBB session (the default)
    session = bench_core.BenchSession(call, lambda _t: True)
    reply = session.open(lambda: True)
    assert not reply["ok"] and "ebaz" in reply["error"] and not session.active
    assert not daemon.bench_active                      # the daemon side was closed again
    ok = bench_core.BenchSession(call, lambda _t: True, pm=pinmap_ebaz.EBAZ)
    assert ok.open(lambda: True)["ok"] and ok.active
    ok.close()


# ---------------------------------------------------------------- the drawn board
@pytest.mark.parametrize("pm", [pinmap.BBB, pinmap_ebaz.EBAZ], ids=lambda p: p.name)
def test_board_geometry(pm):
    w, h = bench_core.canvas_size(pm)
    blocks = bench_core.blocks(pm)
    assert [b.board.title for b in blocks] == [t for t, *_ in pm.layout.blocks]
    rows = [r for b in blocks for r in b.rows]
    assert {r.net for r in rows} >= set(pm.spi_nets) | set(pm.i2c_nets)
    for pin in pm.pins.values():
        x, y, pw, ph = bench_core.pin_rect(pin, pm)
        assert 0 <= x and x + pw <= w and 0 <= y and y + ph <= h, pin.id
        assert bench_core.hit_test(x + pw / 2, y + ph / 2, pm) == pin.id
    for wire in bench_core.wires(pm):
        for px, py in wire.points:
            assert 0 <= px <= w and 0 <= py <= h
    assert {k for k, _ in pm.layout.legend} <= set(bench_core.CATEGORY_COLOURS)
    assert {p.category for p in pm.pins.values()} <= set(bench_core.CATEGORY_COLOURS)


def test_ebaz_connectors_do_not_overlap():
    rects = [bench_core.pin_rect(p, pinmap_ebaz.EBAZ) for p in pinmap_ebaz.EBAZ.pins.values()]
    for i, a in enumerate(rects):
        for b in rects[i + 1:]:
            assert a[0] + a[2] <= b[0] or b[0] + b[2] <= a[0] or a[1] + a[3] <= b[1] or b[1] + b[3] <= a[1]


def test_pin_page_names_the_gpio_the_way_the_board_does():
    assert "GPIO: EMIO 0 (Linux line 54)" in bench_core.describe_pin(pinmap_ebaz.EBAZ.pins["DATA3.14"])
    assert "GPIO: EMIO 7 (Linux line 61)" in bench_core.describe_pin(pinmap_ebaz.EBAZ.pins["DATA3.8"])
    assert "GPIO: none" in bench_core.describe_pin(pinmap_ebaz.EBAZ.pins["DATA3.11"])
    assert "GPIO: GPIO2_2 (number 66)" in bench_core.describe_pin(pinmap.BBB.pins["P8.7"])
