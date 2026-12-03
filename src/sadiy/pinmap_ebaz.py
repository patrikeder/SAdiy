"""EBAZ4205 pin map: the DATA1, DATA2 and DATA3 connectors (2 x 10, 2.0 mm) as the SAdiy adapter uses them.

Same role as `pinmap.py` for the BeagleBone Black, and the same Pin / PinMap types, so the daemon's bench mode,
the GUI and `tools/gen_diagrams.py` read both the same way. No hardware access, no Qt.

Which net sits on which connector pin comes from `NETS` in `pinmap.py` (column `ebaz`). The FPGA balls and the signal
names are copied from `zynq-ebaz/rtl/vivado/pins.toml`, the master list of the PCB and the XDC;
`tests/test_platforms.py` fails when the two disagree.

New adapter board (2026-12-01): its long header carries pins 5..20 of DATA1, DATA2 and DATA3 one after the other (pins
10 and 12 are 3.3 V and GND there), its short 2x9 connector the 14 balls of DATA3 plus L20 and L17 of DATA2.

2026-12-03: the HDMI socket of the HelloFPGA carrier ties A20 B19 B20 C20 D19 D20 F19 F20 (and E19 on the user's
board) to 3.3 V with 49.9 ohm, so **no signal sits on DATA1 any more**: the AD9226 moved to DATA2 (same pin numbers,
pins 5..20), the ADF4351 SPI, lock detect, CE and I2C are all on DATA3 (the short connector: CLK DATA3-11, DAT -5,
LE -6, LD -8, CE -19, SCL -9, SDA -7), and the six spare GPIO are on DATA3 balls, too. The old adapter's LCD, LEDs and
keys are gone (2026-12-01): their balls are plain spare PL IOs. Layout: `zynq-ebaz/docs/pinmap.md`.

Pins are PL IOs. Only the signals of the Phase 1 design (EMIO SPI0, I2C0 and GPIO) exist in the bitstream:
everything else is display-only. SPI and I2C are hardware controllers in the PS, wired to their pins in the
bitstream, so those pins can not be turned into GPIO (the backend has no pin mux, `can_mux` is False).
GPIO numbers are offsets on the Zynq gpiochip: EMIO line n is 54 + n (CE = 60, LD = 61). EMIO 0..5 (DATA3-14, -13, -15, -18, -17, -20 since 2026-12-03; DATA2 before)
carried the PE4302 inputs until register map 1.3; since 2.0 the PE4302 hangs on a PCF8574 on I2C and these six are
spare GPIO straight to the pads (expert pins in bench mode). pins.toml and the bitstream keep their old port names.
"""
from __future__ import annotations

from typing import Dict, Optional, Tuple

from .pinmap import (BoardBlock, DISPLAY, EXPERT, Layout, NETS, PCF8574_STRAPS, Pin, PinMap, _access, _category,
                     _short)

HEADERS = ("DATA1", "DATA2", "DATA3")

# FPGA ball of every usable connector pin (14 per connector; 1 and 2 supply, 3 4 12 ground, 10 NC).
BALLS: Dict[str, Dict[int, str]] = {
    "DATA1": {5: "A20", 6: "H16", 7: "B19", 8: "B20", 9: "C20", 11: "H17", 13: "D20", 14: "D18", 15: "H18",
              16: "D19", 17: "F20", 18: "E19", 19: "F19", 20: "K17"},
    "DATA2": {5: "G20", 6: "J18", 7: "G19", 8: "H20", 9: "J19", 11: "K18", 13: "K19", 14: "J20", 15: "L16",
              16: "L19", 17: "M18", 18: "L20", 19: "M20", 20: "L17"},
    "DATA3": {5: "M19", 6: "N20", 7: "P18", 8: "M17", 9: "N17", 11: "P20", 13: "R18", 14: "R19", 15: "P19",
              16: "T20", 17: "U20", 18: "T19", 19: "V20", 20: "U19"},
}

# Port names (pins.toml) by pin number. Since 2026-12-03 DATA2 is the AD9226 block (Phase 4, built only with the ADC pads)
# and DATA3, the short connector, carries everything else: ADF4351 SPI, lock detect, CE, I2C and the six spare GPIO.
# The AD9226 order follows the module's header P2 (photo 2026-12-02, zynq-ebaz/docs/adc-module.md section 4):
# D0|CLK, D2|D1, D4|D3, ... OTR|D11.
DATA2_SIGNALS: Dict[int, str] = {
    5: "adc_clk", 6: "adc_d[0]", 7: "adc_d[1]", 8: "adc_d[2]", 9: "adc_d[3]", 11: "adc_d[4]", 13: "adc_d[5]",
    14: "adc_d[6]", 15: "adc_d[7]", 16: "adc_d[8]", 17: "adc_d[9]", 18: "adc_d[10]", 19: "adc_d[11]", 20: "adc_otr",
}
DATA3_SIGNALS: Dict[int, str] = {
    5: "adf4351_dat", 6: "adf4351_le", 7: "i2c_sda", 8: "adf4351_ld", 9: "i2c_scl", 11: "adf4351_clk",
    19: "adf4351_ce",
    14: "pe4302_v[0]", 13: "pe4302_v[1]", 15: "pe4302_v[2]", 18: "pe4302_v[3]", 17: "pe4302_v[4]", 20: "pe4302_v[5]",
}

# DATA1 carries no signal: the HDMI socket of the HelloFPGA carrier terminates A20 B19 B20 C20 D19 D20 F19 F20 (and,
# on the user's board, E19) with 49.9 ohm to 3.3 V; H16 / H17 are the carrier's UART, D18 its buzzer, H18 / K17 LEDs.
DATA1_ROLES: Dict[int, str] = {}
HDMI_BALLS = ("A20", "B19", "B20", "C20", "D19", "D20", "F19", "F20", "E19")      # terminated to 3.3 V: never use

SUPPLY = {1: ("VCC in (5 to 12 V)", "power"), 2: ("VCC in (5 to 12 V)", "power"), 3: ("GND", "gnd"),
          4: ("GND", "gnd"), 10: ("NC", "special"), 12: ("GND", "gnd")}   # pin 10: not connected on the EBAZ (3.3 V on the new adapter)

# EMIO line n of the Zynq gpiochip is 54 + n. LD is input only; CE is an output (tri-stated at boot).
EMIO_GPIO = {"SYN_CE": 60, "SYN_LD": 61}
SPARE_EMIO = {14: 54, 13: 55, 15: 56, 18: 57, 17: 58, 20: 59}     # DATA3 pin -> gpiochip offset (EMIO 0..5)

PIN_NOTES = {
    "DATA3.8": "pulled down inside the FPGA, so a missing cable reads unlocked",
    "DATA3.7": "pulled up inside the FPGA",
    "DATA3.9": "pulled up inside the FPGA",
    "DATA3.19": "tri-stated until software drives it; the ADF4351 module's CE is normally strapped high",
}
for _n, _gpio in SPARE_EMIO.items():
    PIN_NOTES[f"DATA3.{_n}"] = (f"spare EMIO GPIO {_gpio - 54}, tri-stated at boot. Was a PE4302 input until 2026-11-25: "
                                "take any old wire to the PE4302 off before driving it. On the vendor carrier this ball "
                                "may carry a 10 kohm pull-up (keys) or the LCD: check it with a meter")
for _n, _ball in BALLS["DATA1"].items():
    PIN_NOTES[f"DATA1.{_n}"] = ("terminated to 3.3 V with 49.9 ohm by the HDMI socket of the HelloFPGA carrier: not usable"
                                if _ball in HDMI_BALLS else
                                "loaded by the HelloFPGA carrier (UART, buzzer or LED): not used")


def _net_by_pin() -> Dict[str, dict]:
    return {n["ebaz"]: n for n in NETS if n.get("ebaz")}


def _build() -> Dict[str, Pin]:
    by_pin = _net_by_pin()
    out: Dict[str, Pin] = {}
    for header in HEADERS:
        for number in range(1, 21):
            pid = f"{header}.{number}"
            net = by_pin.get(pid)
            if number in SUPPLY:
                name, kind = SUPPLY[number]
            else:
                ball = BALLS[header][number]
                signal = {"DATA2": DATA2_SIGNALS, "DATA3": DATA3_SIGNALS}.get(header, {}).get(number)
                if signal and header == "DATA2":
                    name, kind = f"{ball}  {signal} (AD9226)", "special"
                elif signal:
                    name, kind = f"{ball}  {signal}", "free"
                elif header == "DATA1":
                    name, kind = f"{ball}  not used (carrier load)", "special"
                else:
                    name, kind = f"{ball}  PL IO, spare", "special"
            gpio = EMIO_GPIO.get(net["id"]) if net else None
            if header == "DATA3" and number in SPARE_EMIO:
                name, kind, gpio = f"{BALLS[header][number]}  spare EMIO {SPARE_EMIO[number] - 54}", "free", SPARE_EMIO[number]
            if net is not None:
                access, category = _access(kind, net), _category(kind, net)
            elif header == "DATA3" and number in SPARE_EMIO:
                access, category = EXPERT, "free"
            else:
                access, category = DISPLAY, {"power": "power", "gnd": "gnd"}.get(kind, "reserved")
            out[pid] = Pin(
                id=pid, header=header, number=number, name=name, kind=kind, access=access, category=category,
                short=_short(name, net) if net is not None else name.split("  ")[-1].split(" (")[0],
                gpio=gpio, ain=None,
                net=net["id"] if net else None, board=net["dev"] if net else None,
                board_pin=net["dpin"] if net else None, direction=net["dir"] if net else None, mux=None,
                note=" ".join(x for x in ((net.get("note_ebaz", net["note"]) if net else ""), PIN_NOTES.get(pid, "")) if x),
            )
    return out


PINS: Dict[str, Pin] = _build()
BY_NET: Dict[str, Pin] = {p.net: p for p in PINS.values() if p.net}

BOARDS: Tuple[BoardBlock, ...] = (
    BoardBlock("PCF8574", "I2C0 0x25, drives the PE4302", ("I2C_SCL", "I2C_SDA"), PCF8574_STRAPS),
    BoardBlock("ADF4351", "LO, 25 MHz reference", ("SYN_LE", "SYN_DATA", "SYN_CLK", "SYN_LD", "SYN_CE"),
               ("PDR: tied high (JP5)", "CE: strapped high on module", "5 V jack; never feed 3V3 pin")),
)

_LEGEND = (
    ("spi", "SPI (PS SPI0)"), ("lock", "Lock detect"), ("synth", "ADF4351 CE"),
    ("i2c", "I2C (PCF8574, PE4302)"), ("power", "Power in"), ("gnd", "Ground"), ("free", "Spare EMIO GPIO"),
    ("reserved", "AD9226 / NC / not used"),
)

# DATA3 leftmost: every control wire is on it and runs left to the boards. DATA2 (AD9226) is in the middle, DATA1 (unused,
# HDMI terminations) rightmost.
EBAZ = PinMap(
    name="ebaz", label="EBAZ4205", pins=PINS, by_net=BY_NET, boards=BOARDS,
    layout=Layout(
        headers=(("DATA3", 312.0, 58.0), ("DATA2", 502.0, 58.0), ("DATA1", 692.0, 58.0)), rows=10,
        board_rect=(244.0, 8.0, 640.0, 58.0 + 10 * 23.0 - 2), board_title="EBAZ4205",
        canvas=(900.0, 700.0),
        blocks=(("PCF8574", 8, 300, 214, True), ("ADF4351", 8, 60, 214, True)),
        legend=_LEGEND,
    ),
)
