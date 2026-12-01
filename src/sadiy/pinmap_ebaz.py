"""EBAZ4205 pin map: the DATA1, DATA2 and DATA3 connectors (2 x 10, 2.0 mm) as the SAdiy adapter uses them.

Same role as `pinmap.py` for the BeagleBone Black, and the same Pin / PinMap types, so the daemon's bench mode,
the GUI and `tools/gen_diagrams.py` read both the same way. No hardware access, no Qt.

Which net sits on which connector pin comes from `NETS` in `pinmap.py` (column `ebaz`). The FPGA balls and the signal
names are copied from `zynq-ebaz/rtl/vivado/pins.toml`, the master list of the PCB and the XDC;
`tests/test_platforms.py` fails when the two disagree.

New adapter board (2026-12-01): its long header carries pins 5..20 of DATA1, DATA2 and DATA3 one after the other (pins
10 and 12 are 3.3 V and GND there), its short 2x9 connector the 14 balls of DATA3 plus L20 and L17 of DATA2. The
ADF4351 SPI, lock detect, CE and I2C are on the short connector (DATA2-18, DATA2-20 and DATA3-5..8, 19); the AD9226
is DATA1; DATA2 holds the spare GPIO, LEDs and KEY5. Layout: `zynq-ebaz/docs/pinmap.md`.

Pins are PL IOs. Only the signals of the Phase 1 design (EMIO SPI0, I2C0 and GPIO) exist in the bitstream:
everything else is display-only. SPI and I2C are hardware controllers in the PS, wired to their pins in the
bitstream, so those pins can not be turned into GPIO (the backend has no pin mux, `can_mux` is False).
GPIO numbers are offsets on the Zynq gpiochip: EMIO line n is 54 + n (CE = 60, LD = 61). EMIO 0..5 (DATA2-14..19, since 2026-12-01 DATA2-13 instead of DATA2-18)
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

# Port names of the Phase 1 design (pins.toml) by pin number. Since the new adapter board (2026-12-01) the ADF4351 SPI,
# lock detect, CE and I2C are on the short connector: the balls of DATA3 plus L20 and L17 of DATA2.
DATA2_SIGNALS: Dict[int, str] = {
    18: "adf4351_clk", 20: "i2c_scl",
    13: "pe4302_v[4]", 14: "pe4302_v[0]", 15: "pe4302_v[1]", 16: "pe4302_v[2]", 17: "pe4302_v[3]", 19: "pe4302_v[5]",
}
DATA3_SIGNALS: Dict[int, str] = {
    5: "adf4351_dat", 6: "adf4351_le", 7: "i2c_sda", 8: "adf4351_ld", 19: "adf4351_ce",
}

# DATA2 balls of the adapter's LEDs and fifth key (Linux EMIO GPIO, not constrained in the default bitstream).
DATA2_ADAPTER: Dict[int, str] = {5: "led[0]", 7: "led[2]", 8: "led[1]", 9: "keys[4]"}

# DATA1 is the AD9226 module (Phase 4, built only with the ADC pads): 12 data bits, OTR and the clock, in the order of
# the long header (row 1 left, row 1 right, ...).
DATA1_ROLES: Dict[int, str] = {
    5: "adc_d[1]", 6: "adc_d[0]", 7: "adc_d[3]", 8: "adc_d[2]", 9: "adc_d[4]", 11: "adc_d[5]", 13: "adc_d[7]",
    14: "adc_d[6]", 15: "adc_d[9]", 16: "adc_d[8]", 17: "adc_d[11]", 18: "adc_d[10]", 19: "adc_clk", 20: "adc_otr",
}

# DATA3 pins that the adapter's display and keys occupy (Linux: PS SPI1 and EMIO GPIO), by pin number.
DATA3_ADAPTER: Dict[int, str] = {
    9: "lcd_res", 11: "lcd_sda", 13: "lcd_dc", 14: "lcd_scl", 15: "keys[1]", 16: "lcd_cs", 17: "keys[2]",
    18: "keys[0]", 20: "keys[3]",
}

SUPPLY = {1: ("VCC in (5 to 12 V)", "power"), 2: ("VCC in (5 to 12 V)", "power"), 3: ("GND", "gnd"),
          4: ("GND", "gnd"), 10: ("NC", "special"), 12: ("GND", "gnd")}   # pin 10: not connected on the EBAZ (3.3 V on the new adapter)

# EMIO line n of the Zynq gpiochip is 54 + n. LD is input only; CE is an output (tri-stated at boot).
EMIO_GPIO = {"SYN_CE": 60, "SYN_LD": 61}
SPARE_EMIO = {14: 54, 15: 55, 16: 56, 17: 57, 13: 58, 19: 59}     # DATA2 pin -> gpiochip offset (EMIO 0..5)

PIN_NOTES = {
    "DATA3.8": "pulled down inside the FPGA, so a missing cable reads unlocked",
    "DATA3.7": "pulled up inside the FPGA",
    "DATA2.20": "pulled up inside the FPGA",
    "DATA3.19": "tri-stated until software drives it; the ADF4351 module's CE is normally strapped high",
    "DATA2.5": "LED1 of the adapter (EMIO GPIO 10), not in the default bitstream's constraints",
    "DATA2.8": "LED2 of the adapter (EMIO GPIO 11), not in the default bitstream's constraints",
    "DATA2.7": "LED3 of the adapter (EMIO GPIO 12), not in the default bitstream's constraints",
    "DATA2.9": "KEY5 of the adapter (EMIO GPIO 17, active low), not in the default bitstream's constraints",
}
for _n, _gpio in SPARE_EMIO.items():
    PIN_NOTES[f"DATA2.{_n}"] = (f"spare EMIO GPIO {_gpio - 54}, tri-stated at boot. Was a PE4302 input until 2026-11-25: "
                                "take any old wire to the PE4302 off before driving it")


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
                if signal:
                    name, kind = f"{ball}  {signal}", "free"
                elif header == "DATA1":
                    name, kind = f"{ball}  {DATA1_ROLES[number]} (AD9226, later)", "special"
                elif header == "DATA2" and number in DATA2_ADAPTER:
                    name, kind = f"{ball}  {DATA2_ADAPTER[number]} (adapter, Linux)", "special"
                elif header == "DATA3" and number in DATA3_ADAPTER:
                    name, kind = f"{ball}  {DATA3_ADAPTER[number]} (adapter, Linux)", "special"
                elif header == "DATA2":
                    name, kind = f"{ball}  spare", "special"
                else:
                    name, kind = f"{ball}  PL IO, spare", "special"
            gpio = EMIO_GPIO.get(net["id"]) if net else None
            if header == "DATA2" and number in SPARE_EMIO:
                name, kind, gpio = f"{BALLS[header][number]}  spare EMIO {SPARE_EMIO[number] - 54}", "free", SPARE_EMIO[number]
            if net is not None:
                access, category = _access(kind, net), _category(kind, net)
            elif header == "DATA2" and number in SPARE_EMIO:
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
    ("reserved", "AD9226 later / NC / spare"),
)

# DATA3 leftmost: most control wires (five of eight) are on it and run left to the boards; the two on DATA2 (clock, SCL)
# pass the DATA3 block. DATA1 (AD9226, later) is rightmost.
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
