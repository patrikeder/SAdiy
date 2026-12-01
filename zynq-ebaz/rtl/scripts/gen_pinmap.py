#!/usr/bin/env python3
"""Pin map report of the EBAZ4205 design: docs/pinmap.md (table) and docs/pinmap.svg (picture).

Sources (read only):
  rtl/fpga/constraints/data2_pins.xdc   pins that are constrained in the build (= "in use")
  rtl/fpga/constraints/eth.xdc          Ethernet PHY pins (board fixed)
  rtl/fpga/constraints/adapter_ui.xdc   display, keys, LEDs of the former HelloFPGA adapter board
  pins.toml of session L                names, connector pins and notes; entries with active = false are "planned"
  rtl/fpga/ps7_config.tcl               MIO use (SD card, console UART)
  rtl/fpga/clg400_pins.csv              package table (bank, I/O name, site, package delay), from dump_package.tcl
Output: docs/pinmap.md, docs/pinmap.svg (connectors), docs/pinmap-fpga.svg (ball map of the package),
        docs/pinmap-adapter.svg (the new adapter board: long header and short connector, what is where)
Usage: python3 gen_pinmap.py [--check]
"""
import csv
import os
import re
import sys
import tomllib
from pathlib import Path

RTL = Path(__file__).resolve().parents[1]
EBAZ = RTL.parent
OUT_MD, OUT_SVG = EBAZ / "docs/pinmap.md", EBAZ / "docs/pinmap.svg"
OUT_BALLS = EBAZ / "docs/pinmap-fpga.svg"
OUT_ADAPTER = EBAZ / "docs/pinmap-adapter.svg"


def find_pins_toml():
    """PINS_TOML=<file> overrides (e.g. L's worktree while its pins.toml is not merged)."""
    if os.environ.get("PINS_TOML"):
        return Path(os.environ["PINS_TOML"])
    for p in (RTL / "vivado/pins.toml", EBAZ.parent.parent / "SAdiy-linux/zynq-ebaz/rtl/vivado/pins.toml"):
        if p.exists():
            return p
    sys.exit("pins.toml not found")


def package():
    """{ball: (bank, io function, site)} for xc7z010clg400."""
    with open(RTL / "fpga/clg400_pins.csv") as f:
        return {r["ball"]: (r["bank"], r["function"], r["site"]) for r in csv.DictReader(f)}


def delays():
    """{ball: (min ps, max ps)} package delay from Vivado's package pin properties (blank in the CSV -> missing)."""
    out = {}
    with open(RTL / "fpga/clg400_pins.csv") as f:
        for r in csv.DictReader(f):
            if r.get("max_delay_ps"):
                out[r["ball"]] = (float(r["min_delay_ps"]), float(r["max_delay_ps"]))
    return out


def used_balls():
    """{port name: ball} from the XDC files of the build."""
    d = {}
    for f in ("constraints/data2_pins.xdc", "constraints/eth.xdc", "constraints/adapter_ui.xdc"):
        for line in (RTL / "fpga" / f).read_text().splitlines():
            if line.lstrip().startswith("#"):
                continue                       # commented-out constraints are not in the build
            m = re.search(r"PACKAGE_PIN (\w+).*get_ports \{?([\w\[\]]+)\}?\]", line)
            if m:
                d[m.group(2)] = m.group(1)
    return d


ADAPTER_PREFIX = ("lcd_", "keys", "led")
ADAPTER_FUNC = ("display, keys, LEDs (Linux)", "#00838f")
FUNC = {  # signal prefix -> (function, colour)
    "adf4351": ("ADF4351 synthesiser", "#2f6fdb"),
    "pe4302": ("spare GPIO (was PE4302)", "#e07b00"),      # port names pe4302_v[n] stay (top level, XDC)
    "i2c": ("I2C: PCF8574 for the PE4302", "#2a9d4b"),
    "adc": ("AD9226 (SADIY_ADC_PADS build)", "#6a3d9a"),
    "spare": ("spare", "#c8c8c8"),
}


def func_of(name):
    if name.startswith(ADAPTER_PREFIX):
        return ADAPTER_FUNC
    for k, v in FUNC.items():
        if name.startswith(k):
            return v
    return ("other", "#999")


def load():
    toml = tomllib.loads(find_pins_toml().read_text())
    used = used_balls()
    rows = []
    for s in toml["signal"]:
        port = s["name"]
        rows.append(dict(conn=s["connector"], pin=int(s["pin"]), name=port, ball=s["ball"], dir=s["dir"],
                         note=s.get("note", ""), used=port in used and used[port] == s["ball"],
                         planned=not s.get("active", False)))
        want = CONN_BALLS[s["connector"]].get(int(s["pin"]))
        if want != s["ball"]:
            sys.exit(f"{port}: pins.toml says {s['connector']}-{s['pin']} = {s['ball']}, the long header table says {want}")
    return rows


def fixed_balls():
    """Ethernet ports and their balls, from eth.xdc."""
    return sorted(((b, p) for p, b in used_balls().items() if p.startswith(("ENET0", "enet0"))),
                  key=lambda t: t[0])


ADAPTER_NOTE = {"lcd_cs": "LCD_PIN CS", "lcd_dc": "LCD_PIN DC", "lcd_scl": "LCD_PIN SCL", "lcd_sda": "LCD_PIN SDA",
                "lcd_res": "LCD_PIN RES", "keys[0]": "KEY1", "keys[1]": "KEY2", "keys[2]": "KEY3",
                "keys[3]": "KEY4", "keys[4]": "KEY5", "led[0]": "LED1", "led[1]": "LED2", "led[2]": "LED3"}


def adapter_balls():
    """(ball, port) of the former adapter's display, keys and LEDs, from adapter_ui.xdc."""
    return sorted(((b, p) for p, b in used_balls().items() if p.startswith(ADAPTER_PREFIX)),
                  key=lambda t: (t[1].split("[")[0], t[1]))


# ---- the new adapter board (user photo docs/20261201_223227.heic, 2026-12-01) ----
# Long header, 2x24: the pins 5..20 of DATA1, DATA2 and DATA3 one after the other, 8 rows each. A row is (even pin on the
# left, odd pin on the right) as the silk says; pin 10 is 3.3 V and pin 12 GND on that board (the EBAZ's own pin 10 is NC).
# The balls are the ones of src/sadiy/pinmap_ebaz.BALLS (session L); load() checks them against pins.toml.
CONN_BALLS = {
    "DATA1": {5: "A20", 6: "H16", 7: "B19", 8: "B20", 9: "C20", 11: "H17", 13: "D20", 14: "D18", 15: "H18",
              16: "D19", 17: "F20", 18: "E19", 19: "F19", 20: "K17"},
    "DATA2": {5: "G20", 6: "J18", 7: "G19", 8: "H20", 9: "J19", 11: "K18", 13: "K19", 14: "J20", 15: "L16",
              16: "L19", 17: "M18", 18: "L20", 19: "M20", 20: "L17"},
    "DATA3": {5: "M19", 6: "N20", 7: "P18", 8: "M17", 9: "N17", 11: "P20", 13: "R18", 14: "R19", 15: "P19",
              16: "T20", 17: "U20", 18: "T19", 19: "V20", 20: "U19"},
}
ROW_PINS = [(6, 5), (8, 7), (10, 9), (12, 11), (14, 13), (16, 15), (18, 17), (20, 19)]
LONG_POWER = {10: "3V3", 12: "GND"}
# Short connector, 2x9 socket at the board edge. Column = (lower row = odd pins, pin 1 is marked on the board and is
# 3.3 V; upper row = even pins). The silk of column 3 (upper row) reads P19 but must be P18: P19 is in column 7 and the
# long header says P18 next to M17.
SHORT = [("3V3", "GND"), ("L20", "M19"), ("L17", "P18"), ("N20", "N17"), ("M17", "P20"), ("R19", "R18"),
         ("T20", "P19"), ("T19", "U20"), ("U19", "V20")]
ADC_ORDER = [f"adc_d[{i}]" for i in range(12)] + ["adc_otr", "adc_clk"]
# What moved on 2026-12-01 (old ball -> new ball), for the "what changed" table.
MOVED = [("adf4351_clk", "G20", "L20"), ("adf4351_dat", "G19", "M19"), ("adf4351_le", "H20", "N20"),
         ("adf4351_ld", "J19", "M17"), ("adf4351_ce", "K19", "V20"), ("i2c_sda", "K18", "P18"),
         ("pe4302_v[4]", "L20", "K19"), ("led[0]", "H18", "G20"), ("led[1]", "K17", "H20"), ("led[2]", "E19", "G19"),
         ("keys[4]", "V20", "J19")]


def label_of(name):
    """Short text for a port name in the pictures."""
    if name is None:
        return "free"
    if name.startswith("pe4302_v"):
        return f"spare GPIO {name[9:-1]}"
    if name.startswith("adc_d["):
        return f"AD9226 D{name[6:-1]}"
    if name == "adc_otr":
        return "AD9226 OTR"
    if name == "adc_clk":
        return "AD9226 CLK"
    if name.startswith("keys["):
        return f"KEY{int(name[5:-1]) + 1}"
    if name.startswith("led["):
        return f"LED{int(name[4:-1]) + 1}"
    if name == "spare_d2_6":
        return "spare (J18)"
    return name


FIXED = [  # board-fixed functions: (group, signal, ball or MIO, note)
    ("Ethernet PHY (MII on EMIO)", "phy clk 25 MHz (FCLK1)", "U18", "out"),
    ("Ethernet PHY (MII on EMIO)", "MDC / MDIO", "W15 / Y14", "out / inout"),
    ("Ethernet PHY (MII on EMIO)", "RX_CLK, RX_DV, RX_ER", "U14, W16, G17", "in"),
    ("Ethernet PHY (MII on EMIO)", "RXD[3:0]", "Y17, V17, V16, Y16", "in"),
    ("Ethernet PHY (MII on EMIO)", "TX_CLK, TX_EN", "U15, W19", "in / out"),
    ("Ethernet PHY (MII on EMIO)", "TXD[3:0]", "Y19, V18, Y18, W18", "out"),
    ("Display, keys, LEDs (Linux)", "LCD CS, DC, SCL, SDA, RES", "T20 R18 R19 P20 N17", "out"),
    ("Display, keys, LEDs (Linux)", "KEY1..KEY4, KEY5", "T19 P19 U20 U19, J19", "in"),
    ("Display, keys, LEDs (Linux)", "LED1..LED3", "G20 H20 G19", "out"),
    ("PS MIO (fixed pins)", "SD card (TF) SD0", "MIO 40..45", "boot"),
    ("PS MIO (fixed pins)", "console UART1 (J7)", "MIO 24..25", "115200"),
]


def port_by_ball(rows):
    return {r["ball"]: r["name"] for r in rows}


def new_board_md(rows, pk):
    """The sections about the new adapter board."""
    pb = port_by_ball(rows)
    dl = delays()
    status = {r["ball"]: ("in use" if r["used"] else "planned" if r["planned"] else "not constrained") for r in rows}

    def sig(ball):
        if ball in ("3V3", "GND"):
            return ball
        n = pb.get(ball)
        return f"`{n}`" if n else "free"

    def dly(ball):
        return f"{dl[ball][1]:.1f}" if ball in dl else ""

    L = ["", "## The new adapter board: long header and short connector", "",
         "The user's new adapter board (photo `docs/20261201_223227.heic`, 2026-12-01) replaces the HelloFPGA board. "
         "Its **long header** (2x24) carries the pins 5..20 of DATA1, DATA2 and DATA3 one connector after the other, "
         "three blocks of eight rows. In every row the even pin is the left one and the odd pin the right one, and "
         "pins 10 and 12 are 3.3 V and GND (the silk). Its **short connector** (2x9 socket at the board edge, pin 1 = "
         "3.3 V marked on the board) carries the 14 balls of DATA3 and L20 / L17 of DATA2: those 16 balls are on both "
         "connectors. The silk reads P19 in column 3 of the short connector, which must be P18 (P19 is in column 7 and "
         "the long header says P18 next to M17). The board also has an HDMI socket, four LEDs, four keys with a "
         "`LED_KEY` pin header, a 5 V input with a 3.3 V regulator and a switch; how those are wired to FPGA balls "
         "is not known from the photo (check with a meter before trusting any ball of the long header).", "",
         "Allocation (user wish 2026-12-01: ADC data together and straight on the long header, SPI and I2C on the "
         "short connector, the rest of the long header for expansion):", "",
         "- **DATA1 block (rows 1..8, bank 35) = the AD9226**: 14 signals in one block, in bit order, nothing else "
         "constrained on those balls.",
         "- **Short connector = control**: ADF4351 SPI and lock detect, I2C, CE. The display and KEY1..KEY4 stay on "
         "the balls they had, so they are on the short connector too.",
         "- **DATA2 block = spare GPIO, LEDs and KEY5**; J18 (`spare_d2_6`) and K18 are unconstrained and free.",
         "- Apart from the table \"What moved\" below no ball changed: the display, KEY1..KEY4 and the other spare "
         "GPIO keep theirs.", "",
         "### Long header, row by row", "",
         "| Row | Connector | Left pin | Ball | Signal | Right pin | Ball | Signal | Bank (left / right) |",
         "|---|---|---|---|---|---|---|---|---|"]
    row = 0
    for conn in ("DATA1", "DATA2", "DATA3"):
        for left, right in ROW_PINS:
            row += 1
            lb = LONG_POWER.get(left) or CONN_BALLS[conn][left]
            rb = CONN_BALLS[conn][right]
            lbank = "" if lb in ("3V3", "GND") else pk[lb][0]
            L.append(f"| {row} | {conn} | {left} | {lb} | {sig(lb)} | {right} | {rb} | {sig(rb)} | "
                     f"{lbank} / {pk[rb][0]} |")
    L += ["", "### Short connector (2x9)", "",
          "Pin 1 is 3.3 V (marked on the board), odd pins are the lower row, even pins the upper row of the photo "
          "(numbering as usual for a 2xN header; the silk only labels the signals).", "",
          "| Column | Pin (lower row) | Ball | Signal | Pin (upper row) | Ball | Signal |", "|---|---|---|---|---|---|---|"]
    for c, (lo, up) in enumerate(SHORT, 1):
        L.append(f"| {c} | {2 * c - 1} | {lo} | {sig(lo)} | {2 * c} | {up} | {sig(up)} |")
    L += ["", "Control signals: ADF4351 clock and data in column 2, I2C clock and data in column 3 (one column each), "
          "latch enable in column 4 and lock detect in column 5 (lower row), CE in column 9 (upper row). The ADF4351 "
          "module takes CE, LE, CLK, LD and DAT; PDR and CE are normally strapped high on it, so the CE wire is optional.", "",
          "### What moved on 2026-12-01", "",
          "| Signal | Old ball | New ball | New place |", "|---|---|---|---|"]
    where = {}
    for conn, d in CONN_BALLS.items():
        for pin, ball in d.items():
            where[ball] = f"{conn}-{pin}"
    for name, old, new in MOVED:
        L.append(f"| `{name}` | {old} ({where[old]}) | {new} ({where[new]}) | "
                 f"{'short connector' if new in {x for pair in SHORT for x in pair} else 'long header, DATA2 block'} |")
    L += ["", "The AD9226 pins (`adc_d[0..11]`, `adc_otr`, `adc_clk`) moved to DATA1 as the next table says (they were "
          "not in a bitstream). Only the balls changed: the EMIO numbers, the PS7 configuration and the boot image "
          "stay as they are, so the new bitstream is the only thing that has to be loaded.", ""]

    # AD9226 block
    L += ["### The AD9226 block (DATA1, long header rows 1..8)", "",
          "Built only with `SADIY_ADC_PADS=1` (constraints `rtl/fpga/constraints/adc_pins.xdc`); the default bitstream "
          "has no ADC pins and its front end runs on the tie-off or the traffic generator. Package delay = Vivado's "
          "`MAX_DELAY` of the package pin (femtoseconds in the 7 series database, read as ps); it is the flight time "
          "inside the chip package, not the board.", "",
          "| Signal | Ball | Header row, side | Connector pin | Bank | I/O name | Package delay (ps, max) |",
          "|---|---|---|---|---|---|---|"]
    side = {}
    row = 0
    for left, right in ROW_PINS:
        row += 1
        side[CONN_BALLS["DATA1"][right]] = (row, "right", right)
        if left not in LONG_POWER:
            side[CONN_BALLS["DATA1"][left]] = (row, "left", left)
    rb_ = {r["name"]: r for r in rows}
    data_delays = []
    for n in ADC_ORDER:
        b = rb_[n]["ball"]
        r_, sd, pin = side[b]
        L.append(f"| `{n}` | {b} | {r_} {sd} | DATA1-{pin} | {pk[b][0]} | {pk[b][1]} | {dly(b)} |")
        if n.startswith("adc_d["):
            data_delays.append(dl[b][1])
    allb = [dl[rb_[n]["ball"]][1] for n in ADC_ORDER]
    L += ["",
          f"Reading the 14 balls in the order of the header (row 1 left, row 1 right, row 2 left, ... , skipping the "
          f"3.3 V and GND positions) gives D0, D1, ... D11, OTR, CLK, so a cable that follows the module's header follows "
          f"this order as long as the module does (its pin table is still open, `adc-module.md`). "
          f"The balance: the twelve data balls have a package delay of {min(data_delays):.1f} to {max(data_delays):.1f} ps, "
          f"a spread of {max(data_delays) - min(data_delays):.1f} ps (the whole block {min(allb):.1f} to {max(allb):.1f} ps). "
          f"The worst ball, K17, carries OTR, which is only a flag. The sample period is 20 ns, so the spread is "
          f"{(max(data_delays) - min(data_delays)) / 200:.2f} % of it, and `FE_CFG.phase` absorbs any fixed offset. "
          "Each data pad has its own register in the I/O cell (`adc_d_q`, `adc_otr_q` in `ebaz_sadiy_top.sv`, IOB), so the "
          "pad-to-register path is the same short one on every line whatever the routing; the register behind the source "
          "mux of `adc_fe` could not be packed that way (Vivado refused it with 13 critical warnings in the first "
          "ADC_PADS build). It costs one clock of latency against sources 0 and 1, which `FE_CFG.phase` absorbs. "
          "Putting OTR and the clock on the two worst balls of the block and the data on the rest would save "
          "about 3.6 ps more and break the straight order, which was judged the worse trade. What the traces of the "
          "EBAZ and the adapter add is not known and is not matched.", "",
          "Why DATA1: it is the only block of the long header with 14 signals in one bank and eight consecutive rows "
          "that holds nothing else; DATA2 has L20 and L17 on the short connector (control signals), DATA3 is the short "
          "connector. Package delay per ball of the whole header: see the ball map `pinmap-fpga.svg` and "
          "`rtl/fpga/clg400_pins.csv`.", "",
          "**To check before wiring the module:** (1) continuity of each DATA1 ball on the long header to the "
          "adapter's HDMI socket (on the former adapter eight of these balls were the HDMI pairs; this board has an "
          "HDMI socket, too, with eight SMD resistors beside it); a wired HDMI path only adds a stub, but it must not "
          "reach a plug with a sink behind it; (2) the module's own header order; (3) 5 V and GND for the module from "
          "the adapter or a separate supply, never from the 3.3 V pin of the header (row 3).", ""]

    # former adapter functions
    L += ["### Display, keys, LEDs (of the former HelloFPGA adapter, ports unchanged)", "",
          "Constrained in `rtl/fpga/constraints/adapter_ui.xdc`. Keys and LEDs are EMIO GPIO for Linux (keys 13..17, "
          "active low with pull-up; LEDs 10..12, polarity not verified), no PL logic. The LCD (ST7789) also belongs "
          "to Linux: SCL / SDA / CS = PS SPI1 on EMIO, DC / RES = EMIO GPIO 8 / 9 (Linux lines 62 / 63); no PL logic. "
          "See `lcd-st7789.md`. The new board has LEDs and keys of its own, but their wiring to FPGA balls is not "
          "known, so these ports only act on the balls below when the user wires them there.", "",
          "| Former adapter silk | FPGA ball | Where on the new board | Bank | I/O name | Port | Dir |",
          "|---|---|---|---|---|---|---|"]
    for ball, port in adapter_balls():
        conn_pin = where[ball]
        shortcol = next((i for i, pair in enumerate(SHORT, 1) if ball in pair), None)
        place = f"short connector column {shortcol}, {conn_pin}" if shortcol else f"long header, {conn_pin}"
        L.append(f"| {ADAPTER_NOTE.get(port, '')} | {ball} | {place} | {pk[ball][0]} | {pk[ball][1]} | `{port}` | "
                 f"{'in' if port.startswith('keys') else 'out'} |")
    L += ["", "LED1..LED3 and KEY5 moved (table above): H18, K17, E19 and V20 belong to the AD9226 block and the "
          "ADF4351's CE now. The former adapter's UART header (H16 / H17), buzzer (D18) and HDMI pairs "
          "(D19 D20 C20 B20 B19 A20 F19 F20) are no longer on any constrained pad.", ""]
    return L


def md(rows):
    L = ["# Pin map (generated by rtl/scripts/gen_pinmap.py, do not edit)", "",
         "Reference: EBAZ4205 (XC7Z010-CLG400), expansion connectors DATA1..3 (2.0 mm, 2x10). All I/O LVCMOS33, "
         "series 22 ohm on the board. Master list: `rtl/vivado/pins.toml` (session L). "
         "\"In use\" = constrained in the current bitstream. The user's new adapter board (long header and short "
         "connector, section below) has been the target since 2026-12-01.", "",
         "## Expansion connectors", "",
         "| Connector pin | FPGA ball | Bank | I/O name | Signal | Dir | Function | Status | EMIO / note |",
         "|---|---|---|---|---|---|---|---|---|"]
    pk = package()
    for r in sorted(rows, key=lambda r: (r["conn"], r["pin"])):
        L.append(f"| {r['conn']}-{r['pin']} | {r['ball']} | {pk[r['ball']][0]} | {pk[r['ball']][1]} | "
                 f"`{r['name']}` | {r['dir']} | {func_of(r['name'])[0]} | "
                 f"{'in use' if r['used'] else 'planned' if r['planned'] else 'NOT constrained'} | {r['note']} |")
    L += ["", "Supply / ground per the plan: pins 1-2 of every connector are supply (5..12 V, never wire to a "
          "peripheral), 3-4 and 12 GND, 10 NC. DATA3 only carries the adapter's keys and display (see below).", "",
          "## Board-fixed pins, one line each", "",
          "| FPGA ball / pin | Bank | I/O name | Signal | Group |", "|---|---|---|---|---|"]
    for ball, port in fixed_balls():
        bank, fn, _ = pk[ball]
        L.append(f"| {ball} | {bank} | {fn} | `{port}` | Ethernet PHY (MII on EMIO) |")
    for mio, what in [(24, "UART1 TX/RX (console, J7)"), (25, "UART1 TX/RX (console, J7)")] + \
            [(n, "SD0 (boot card)") for n in range(40, 46)]:
        for ball, (bank, fn, _) in pk.items():
            if fn.startswith(f"PS_MIO{mio}_"):
                L.append(f"| {ball} | {bank} | {fn} | MIO {mio} | {what} |")
    L += ["", "Bank 34 and 35 are the PL I/O banks (3.3 V here); banks 500 and 501 are the PS MIO banks. "
          "Package ball map: `pinmap-fpga.svg`.", ""]
    L += new_board_md(rows, pk)
    L += ["", "## PE4302 through a PCF8574 (I2C)", "",
          "The attenuator is on a PCF8574 port expander (an I2C-to-LCD adapter board) on `i2c_scl` (DATA2-20, ball L17, "
          "short connector pin 5) and `i2c_sda` (DATA3-7, ball P18, short connector pin 6), address 0x25 (A1 jumper closed on the board in use; a PCF8574A answers at "
          "0x38..0x3F; `[attenuator] pcf8574_address`). Register map: `ATT_I2C`, `ATT_STAT`.",
          "", "| PCF8574 | P0 | P1 | P2 | P3 | P4 | P5 | P6 | P7 |", "|---|---|---|---|---|---|---|---|---|",
          "| Connected to | V1 (0.5 dB) | V2 (1 dB) | V3 (2 dB) | LCD backlight LED | V4 (4 dB) | V5 (8 dB) | "
          "V6 (16 dB) | spare |", "",
          "- Each of V1..V6 needs a 2.2 kohm pull-up to 3.3 V at the PE4302: the PCF8574 drives high only weakly "
          "(about 100 uA) and the PE4302 module has 10 kohm pull-downs. A high must measure 2.3 to 3.6 V.",
          "- The PCF8574 board runs on 5 V (it did not work at 3.3 V) behind a level shifter that carries SDA, SCL "
          "and V1..V6. The EBAZ side of SDA / SCL must stay at 3.3 V: the FPGA pins are not 5 V tolerant.",
          "- DATA2-14..19 (J20 L16 L19 M18 L20 M20) carried V1..V6 until 2026-11-25. The six ports are spare GPIO now "
          "(EMIO 0..5, names `pe4302_v[n]`) on J20 L16 L19 M18 K19 M20 since 2026-12-01 (L20 is the ADF4351 clock now); "
          "do not drive them while old attenuator wires are still connected.", ""]
    L += ["", "## EMIO line map (Linux GPIO line = 54 + n on the Zynq gpiochip)", "",
          "| n | Signal | n | Signal |", "|---|---|---|---|"]
    emio = [f"spare GPIO {i} (`pe4302_v[{i}]`)" for i in range(6)] + ["adf4351_ce", "adf4351_ld"]
    second = ["lcd_dc (display)", "lcd_res (display)", "led[0] (LED)", "led[1] (LED)",
              "led[2] (LED)", "keys[0] (KEY1, active low)", "keys[1] (KEY2, active low)",
              "keys[2] (KEY3, active low)", "keys[3] (KEY4, active low)", "keys[4] (KEY5, active low)"]
    L += [f"| {i} | {emio[i]} | {i + 8} | {second[i]} |" for i in range(8)]
    L += [f"| | | {i + 8} | {second[i]} |" for i in range(8, 10)]
    L += ["", "`adf4351_ce` and the I2C pins pass the engine's pin mux: while the engine owns the pins CE follows "
          "`ADF_PINS.ce` and the I2C bus is the engine's, which drives the PE4302 through the PCF8574 (register map 2.0). "
          "Linux must not use I2C0 in that time.", "",
          "Also on EMIO: SPI0 (SCLK, MOSI, SS0 = LE), SPI1 (display: SCLK, MOSI, SS0) and I2C0 (SCL, SDA), "
          "see the tables above.", ""]
    return "\n".join(L)


# ------------------------------------------------------------------ SVG
def svg(rows):
    by = {(r["conn"], r["pin"]): r for r in rows}
    W, H = 1560, 820
    o = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" font-family="Helvetica,Arial,sans-serif" '
         f'font-size="12">',
         '<title>EBAZ4205 pin map</title>',
         f'<rect width="{W}" height="{H}" fill="#fff"/>',
         '<text x="20" y="30" font-size="20" font-weight="bold">EBAZ4205 pin map (current bitstream)</text>',
         '<text x="20" y="50" fill="#555">XC7Z010-CLG400, I/O LVCMOS33, 22 ohm series on the board. '
         'Pin numbering of the 2x10 headers: row n holds pins 2n-1 | 2n (the new adapter board\'s silk shows the even pin on the left).</text>',
         # board
         '<rect x="20" y="70" width="1120" height="730" rx="14" fill="#1f7a4d" stroke="#0f4a2d" stroke-width="3"/>',
         '<text x="580" y="98" text-anchor="middle" fill="#dff5e6" font-size="14" font-weight="bold">'
         'EBAZ4205 (top view, schematic arrangement)</text>',
         '<rect x="500" y="640" width="160" height="60" rx="6" fill="#16603b" stroke="#0f4a2d"/>',
         '<text x="580" y="665" text-anchor="middle" fill="#dff5e6">Zynq XC7Z010</text>',
         '<text x="580" y="683" text-anchor="middle" fill="#dff5e6" font-size="11">PS: SD, UART1, EMIO</text>']
    # connectors
    cols = {"DATA1": 60, "DATA2": 420, "DATA3": 780}
    top = 150
    rh = 44
    for conn, x0 in cols.items():
        o.append(f'<rect x="{x0 + 82}" y="{top - 28}" width="76" height="{rh * 10 + 20}" rx="5" fill="#222"/>')
        o.append(f'<text x="{x0 + 120}" y="{top - 36}" text-anchor="middle" fill="#fff" font-weight="bold" '
                 f'font-size="15">{conn}</text>')
        for n in range(10):
            y = top + n * rh
            for side, pin in (("L", 2 * n + 1), ("R", 2 * n + 2)):
                r = by.get((conn, pin))
                cx = x0 + 102 if side == "L" else x0 + 138
                if r:
                    col = func_of(r["name"])[1]
                    dash = ' stroke-dasharray="3 2"' if not r["used"] else ""
                    fill = "#fff" if not r["used"] else col
                    pc = col if not r["used"] else "#fff"
                else:
                    col, dash, fill, pc = "#777", "", "#d9d9d9", "#222"
                o.append(f'<circle cx="{cx}" cy="{y}" r="13" fill="{fill}" stroke="{col}" stroke-width="2"{dash}/>')
                o.append(f'<text x="{cx}" y="{y + 4}" text-anchor="middle" font-size="11" font-weight="bold" '
                         f'fill="{pc if r else "#222"}">{pin}</text>')
                if r:
                    nm = r["name"]
                    lab = f'{nm}  [{r["ball"]}]'
                    tx = x0 + 82 - 10 if side == "L" else x0 + 158 + 10
                    anchor = "end" if side == "L" else "start"
                    o.append(f'<text x="{tx}" y="{y + 4}" text-anchor="{anchor}" font-size="11" fill="#fff">'
                             f'{lab}</text>')
                else:
                    tx = x0 + 82 - 10 if side == "L" else x0 + 158 + 10
                    anchor = "end" if side == "L" else "start"
                    txt = {1: "supply", 2: "supply", 3: "GND", 4: "GND", 12: "GND", 10: "NC (adapter: 3.3 V)"}.get(pin, "free")
                    o.append(f'<text x="{tx}" y="{y + 4}" text-anchor="{anchor}" font-size="11" '
                             f'fill="#bfe3cb">{txt}</text>')
    # legend + fixed pins panel
    px = 1180
    o.append(f'<text x="{px}" y="100" font-size="14" font-weight="bold">Legend</text>')
    y = 122
    for k, (name, col) in list(FUNC.items()) + [("adapter", ADAPTER_FUNC)]:
        if k == "spare":
            continue
        planned = k in ("adc",)
        fill = "#fff" if planned else col
        d = ' stroke-dasharray="3 2"' if planned else ""
        o.append(f'<circle cx="{px + 8}" cy="{y - 4}" r="8" fill="{fill}" stroke="{col}" stroke-width="2"{d}/>')
        o.append(f'<text x="{px + 24}" y="{y}">{name}</text>')
        y += 24
    o.append(f'<circle cx="{px + 8}" cy="{y - 4}" r="8" fill="#d9d9d9" stroke="#777" stroke-width="2"/>')
    o.append(f'<text x="{px + 24}" y="{y}">supply / GND / NC / free</text>')
    y += 24
    o.append(f'<text x="{px}" y="{y}" fill="#555" font-size="11">Dashed outline = in pins.toml, not constrained '
             f'in the default bitstream.</text>')
    y += 44
    o.append(f'<text x="{px}" y="{y}" font-size="14" font-weight="bold">Board-fixed pins</text>')
    y += 22
    group = None
    for g, sig, ball, d in FIXED:
        if g != group:
            group = g
            o.append(f'<text x="{px}" y="{y}" font-weight="bold" fill="#333">{g}</text>')
            y += 18
        o.append(f'<text x="{px + 8}" y="{y}" font-size="11">{sig}</text>')
        o.append(f'<text x="{px + 322}" y="{y}" font-size="11" text-anchor="end" fill="#333">{ball}</text>')
        y += 17
    y += 22
    o.append(f'<text x="{px}" y="{y}" font-size="14" font-weight="bold">EMIO GPIO lines (Linux 54 + n)</text>')
    y += 20
    for n, nm in enumerate(["spare (pe4302_v[0..5])", "", "", "", "", "", "adf4351_ce", "adf4351_ld", "lcd_dc",
                            "lcd_res", "led[0..2] = n 10..12", "keys[0..4] = n 13..17"]):
        if nm:
            lab = {0: "n = 0..5", 6: "n = 6", 7: "n = 7", 8: "n = 8", 9: "n = 9", 10: "n = 10..12", 11: "n = 13..17"}[n]
            o.append(f'<text x="{px + 8}" y="{y}" font-size="11">{lab}</text>')
            o.append(f'<text x="{px + 322}" y="{y}" font-size="11" text-anchor="end">{nm}</text>')
            y += 17
    o.append("</svg>")
    return "\n".join(o)


def ball_svg(rows):
    pk = package()
    used = used_balls()
    sig = {}                                    # ball -> (label, colour)
    for r in rows:
        if r["used"]:
            sig[r["ball"]] = (r["name"].replace("adf4351_", "adf_").replace("pe4302_v", "gpio"), func_of(r["name"])[1])
    for ball, port in fixed_balls():
        sig[ball] = (port.replace("ENET0_GMII_", "").replace("enet0_mdio_mdio_io", "mdio").replace("enet0_mdio_", "")
                                .replace("enet0_", "").replace("_0", ""), "#8a4fbf")
    for ball, (bank, fn, _) in pk.items():          # PS MIO balls used for the boot card and the console
        m = re.match(r"PS_MIO(\d+)_", fn)
        if m and int(m.group(1)) in (24, 25, 40, 41, 42, 43, 44, 45):
            sig[ball] = (("UART1 " if int(m.group(1)) < 30 else "SD0 ") + m.group(1), "#8c6d00")
    for ball, port in adapter_balls():
        sig[ball] = (port.replace("lcd_", "lcd ").replace("keys", "key").replace("led", "led"), "#00838f")
    planned = {r["ball"]: r["name"].replace("adf4351_", "adf_") for r in rows if r["planned"]}
    letters = sorted({b[0] for b in pk if re.fullmatch(r"[A-Z]\d+", b)})
    cw, ch, x0, y0 = 62, 44, 56, 90
    W, H = x0 + 20 * cw + 320, y0 + len(letters) * ch + 40
    o = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" font-family="Helvetica,Arial,sans-serif">',
         '<title>XC7Z010-CLG400 ball map</title>', f'<rect width="{W}" height="{H}" fill="#fff"/>',
         '<text x="20" y="28" font-size="20" font-weight="bold">XC7Z010-CLG400: balls used by the design</text>',
         '<text x="20" y="48" font-size="12" fill="#555">Top view, ball A1 at the top left. Label = signal, small text = '
         'ball and bank. Grey grid = ball exists (PL bank 34 / 35 light blue, PS banks 500/501 light yellow, '
         'power and config white).</text>']
    for c in range(1, 21):
        o.append(f'<text x="{x0 + (c - 1) * cw + cw / 2}" y="{y0 - 8}" text-anchor="middle" font-size="12" '
                 f'font-weight="bold">{c}</text>')
    for i, L in enumerate(letters):
        o.append(f'<text x="{x0 - 10}" y="{y0 + i * ch + ch / 2 + 4}" text-anchor="end" font-size="12" '
                 f'font-weight="bold">{L}</text>')
        for c in range(1, 21):
            ball = f"{L}{c}"
            x, y = x0 + (c - 1) * cw, y0 + i * ch
            if ball not in pk:
                o.append(f'<rect x="{x + 1}" y="{y + 1}" width="{cw - 2}" height="{ch - 2}" fill="#f4f4f4"/>')
                continue
            bank = pk[ball][0]
            fill = {"34": "#e3f0fb", "35": "#e3f0fb", "500": "#fdf6d8", "501": "#fdf6d8", "502": "#fdf6d8"}.get(bank,
                                                                                                           "#fff")
            stroke, txt, dash = "#bbb", "", ""
            if ball in sig:
                txt, col = sig[ball]
                fill, stroke = col, col
            elif ball in planned:
                txt, stroke, dash = planned[ball], "#6b6b6b", ' stroke-dasharray="3 2"'
            o.append(f'<rect x="{x + 1}" y="{y + 1}" width="{cw - 2}" height="{ch - 2}" rx="3" fill="{fill}" '
                     f'stroke="{stroke}" stroke-width="{2 if ball in sig or ball in planned else 1}"{dash}/>')
            tcol = "#fff" if ball in sig else "#222"
            o.append(f'<text x="{x + cw / 2}" y="{y + 17}" text-anchor="middle" font-size="11" font-weight="bold" '
                     f'fill="{tcol if ball in sig else "#222"}">{txt[:11]}</text>')
            o.append(f'<text x="{x + cw / 2}" y="{y + 33}" text-anchor="middle" font-size="9" '
                     f'fill="{"#fff" if ball in sig else "#666"}">{ball} · {bank}</text>')
    lx, ly = x0 + 20 * cw + 24, y0
    o.append(f'<text x="{lx}" y="{ly}" font-size="14" font-weight="bold">Legend</text>')
    items = [(c, n, "") for n, c in [(v[0], v[1]) for v in FUNC.values() if v[0] not in ("AD9226 (SADIY_ADC_PADS build)", "spare")]]
    items += [("#8a4fbf", "Ethernet PHY (board)", ""), ("#00838f", "Display, keys, LEDs (Linux)", ""),
              ("#8c6d00", "PS MIO: SD0 boot card, UART1 console", ""),
              ("#fff", "planned, not constrained", "d")]
    for k, (col, name, d) in enumerate(items):
        yy = ly + 24 + k * 24
        dash = ' stroke-dasharray="3 2"' if d else ""
        stroke = "#6b6b6b" if d else col
        o.append(f'<rect x="{lx}" y="{yy - 12}" width="20" height="16" rx="3" fill="{col}" stroke="{stroke}" '
                 f'stroke-width="2"/><text x="{lx + 28}" y="{yy}" font-size="12">{name}</text>')
    o.append("</svg>")
    return "\n".join(o)


def adapter_svg(rows):
    pk = package()
    dl = delays()
    pb = port_by_ball(rows)
    rbn = {r["name"]: r for r in rows}
    W, H = 1560, 1140
    o = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" font-family="Helvetica,Arial,sans-serif">',
         '<title>New adapter board pinout</title>', f'<rect width="{W}" height="{H}" fill="#fff"/>',
         '<text x="20" y="30" font-size="20" font-weight="bold">Pinout with the new adapter board: long header and short '
         'connector</text>',
         '<text x="20" y="50" fill="#555" font-size="12">Top view as in the photo of 2026-12-01. Text: signal, then FPGA '
         'ball, bank and package delay (ps). Dashed = not constrained in the default bitstream.</text>',
         '<rect x="20" y="70" width="900" height="924" rx="16" fill="#1c1c1c" stroke="#000" stroke-width="3"/>']
    colour = {"adf4351": FUNC["adf4351"][1], "i2c": FUNC["i2c"][1], "pe4302": FUNC["pe4302"][1], "adc": FUNC["adc"][1]}

    def col_of(ball):
        if ball in ("3V3", "GND"):
            return "#c0392b" if ball == "3V3" else "#777"
        n = pb.get(ball)
        if n is None:
            return "#9a9a9a"
        return func_of(n)[1]

    def dashed(ball):
        n = pb.get(ball)
        if ball in ("3V3", "GND"):
            return False
        return n is None or not rbn[n]["used"]

    def dot(cx, cy, ball, txt="", r=12):
        c = col_of(ball)
        d = ' stroke-dasharray="3 2"' if dashed(ball) else ""
        fill = "#1c1c1c" if dashed(ball) else c
        o.append(f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="{fill}" stroke="{c}" stroke-width="2"{d}/>')
        if txt:
            o.append(f'<text x="{cx}" y="{cy + 4}" text-anchor="middle" font-size="10" font-weight="bold" '
                     f'fill="#fff">{txt}</text>')

    def lab(x, y, ball, anchor):
        if ball in ("3V3", "GND"):
            o.append(f'<text x="{x}" y="{y + 4}" text-anchor="{anchor}" font-size="12" font-weight="bold" '
                     f'fill="#ddd">{"3.3 V" if ball == "3V3" else "GND"}</text>')
            return
        n = pb.get(ball)
        o.append(f'<text x="{x}" y="{y - 1}" text-anchor="{anchor}" font-size="12" font-weight="bold" '
                 f'fill="{"#fff" if n else "#bbb"}">{label_of(n)}</text>')
        # "BALL · bank N" exactly: the GUI (bench_core.adapter_regions) finds the clickable pins by this text, with the
        # signal name directly above it. The package delay is a separate text further out.
        o.append(f'<text x="{x}" y="{y + 11}" text-anchor="{anchor}" font-size="9" fill="#9ad">{ball} · bank '
                 f'{pk[ball][0]}</text>')
        if ball in dl:
            o.append(f'<text x="{x + (-84 if anchor == "end" else 84)}" y="{y + 11}" text-anchor="{anchor}" '
                     f'font-size="9" fill="#789">{dl[ball][1]:.0f} ps</text>')

    # EBAZ side
    o.append('<text x="40" y="100" fill="#bbb" font-size="11">The EBAZ4205 plugs into DATA1, DATA2 and DATA3 of the '
             'adapter.</text>')
    # long header
    cxl, cxr, y0, dy, gap = 480, 524, 150, 31, 20
    o.append(f'<rect x="{cxl - 24}" y="{y0 - 22}" width="{cxr - cxl + 48}" height="{24 * dy + 2 * gap + 14}" rx="5" '
             f'fill="#000" stroke="#aaa"/>')
    o.append(f'<text x="{(cxl + cxr) // 2}" y="{y0 - 34}" text-anchor="middle" fill="#fff" font-size="14" '
             f'font-weight="bold">Long header 2x24</text>')
    blocks = (("DATA1", "AD9226 block", "#6a3d9a"), ("DATA2", "spare GPIO, LEDs, KEY5; L20 / L17 control", "#e07b00"),
              ("DATA3", "display, keys; control (short connector)", "#00838f"))
    i = 0
    for bi, (conn, note, bc) in enumerate(blocks):
        ytop = y0 + (bi * 8) * dy + bi * gap - 16
        o.append(f'<rect x="40" y="{ytop}" width="6" height="{8 * dy - 2}" fill="{bc}"/>')
        o.append(f'<text x="56" y="{ytop + 14}" fill="#fff" font-size="13" font-weight="bold">{conn}</text>')
        o.append(f'<text x="56" y="{ytop + 29}" fill="#bbb" font-size="10">{note}</text>')
        o.append(f'<text x="56" y="{ytop + 43}" fill="#bbb" font-size="10">pins 5..20, rows {bi * 8 + 1}..{bi * 8 + 8}</text>')
        for left, right in ROW_PINS:
            y = y0 + i * dy + bi * gap
            i += 1
            lb = LONG_POWER.get(left) or CONN_BALLS[conn][left]
            rb = CONN_BALLS[conn][right]
            o.append(f'<text x="{cxl - 150}" y="{y + 4}" fill="#666" font-size="9" text-anchor="end">{i}</text>')
            dot(cxl, y, lb, str(left))
            dot(cxr, y, rb, str(right))
            lab(cxl - 32, y, lb, "end")
            lab(cxr + 32, y, rb, "start")
    # short connector
    sx0, sy_up, sy_lo = 990, 300, 342
    o.append('<text x="975" y="95" font-size="16" font-weight="bold">Short connector 2x9 (control)</text>')
    o.append('<text x="975" y="113" font-size="11" fill="#555">Pin 1 = 3.3 V (marked on the board). Columns left to right, '
             'upper row = even pins.</text>')
    o.append('<rect x="950" y="125" width="590" height="410" rx="14" fill="#1c1c1c" stroke="#000" stroke-width="3"/>')
    o.append(f'<rect x="{sx0 - 24}" y="{sy_up - 20}" width="{9 * 62 + 4}" height="{sy_lo - sy_up + 40}" rx="5" '
             f'fill="#000" stroke="#aaa"/>')
    for c, (lo, up) in enumerate(SHORT):
        x = sx0 + c * 62
        for ball, y, pin in ((up, sy_up, 2 * c + 2), (lo, sy_lo, 2 * c + 1)):
            dot(x, y, ball, str(pin), 11)
        # name above the upper row (rotated), ball below the lower row
        n = pb.get(up)
        nm = "GND" if up == "GND" else label_of(n)
        o.append(f'<text transform="translate({x + 4},{sy_up - 26}) rotate(-90)" font-size="12" font-weight="bold" '
                 f'fill="{"#fff" if (n or up == "GND") else "#999"}">{nm if up != "GND" else ""}{"  (" + up + ")" if up != "GND" else "GND"}</text>')
        n2 = pb.get(lo)
        nm2 = "3.3 V" if lo == "3V3" else label_of(n2)
        o.append(f'<text transform="translate({x + 4},{sy_lo + 24}) rotate(90)" font-size="12" font-weight="bold" '
                 f'fill="{"#fff" if (n2 or lo == "3V3") else "#999"}">{nm2}  ({lo})</text>')
    # the short connector is a shorter rectangle: pad the picture with notes
    # legend
    px, y = 975, 580
    o.append(f'<text x="{px}" y="{y}" font-size="16" font-weight="bold">Legend</text>')
    y += 24
    items = [(FUNC["adf4351"][1], "ADF4351 synthesiser (SPI, LD, CE)", 0), (FUNC["i2c"][1], "I2C: PCF8574 for the PE4302", 0),
             (FUNC["pe4302"][1], "spare GPIO (was PE4302)", 0), (FUNC["adc"][1], "AD9226 (SADIY_ADC_PADS build, dashed)", 1),
             (ADAPTER_FUNC[1], "display, keys, LEDs (Linux)", 0), ("#9a9a9a", "free ball", 1)]
    for c, tx, d in items:
        dd = ' stroke-dasharray="3 2"' if d else ""
        o.append(f'<circle cx="{px + 8}" cy="{y - 4}" r="8" fill="{"#fff" if d else c}" stroke="{c}" stroke-width="2"{dd}/>')
        o.append(f'<text x="{px + 24}" y="{y}" font-size="12">{tx}</text>')
        y += 22
    # AD9226 table
    y += 14
    o.append(f'<text x="{px}" y="{y}" font-size="16" font-weight="bold">AD9226 on DATA1 (rows 1..8, bank 35)</text>')
    y += 20
    data = []
    for n in ADC_ORDER:
        b = rbn[n]["ball"]
        data.append((n, b))
    for i2, (n, b) in enumerate(data):
        x = px + (i2 % 2) * 300
        yy = y + (i2 // 2) * 19
        o.append(f'<text x="{x}" y="{yy}" font-size="12" font-weight="bold" fill="#6a3d9a">{label_of(n)}</text>'
                 f'<text x="{x + 92}" y="{yy}" font-size="12">{b}</text>'
                 f'<text x="{x + 132}" y="{yy}" font-size="12" fill="#444">{dl[b][1]:.1f} ps</text>')
    yy = y + 7 * 19 + 14
    dd_ = [dl[rbn[n]["ball"]][1] for n in ADC_ORDER if n.startswith("adc_d[")]
    for ln in (f"Data balls: {min(dd_):.1f} .. {max(dd_):.1f} ps package delay, spread {max(dd_) - min(dd_):.1f} ps "
               f"(0.14 % of 20 ns).",
               "Read the header row by row (left, right, skipping 3.3 V / GND): D0 .. D11, OTR, CLK.",
               "OTR sits on the worst ball of the block (K17, 87.9 ps).",
               "Check first: continuity from these balls to the board's HDMI socket,",
               "and the module's own header order (open, docs/adc-module.md)."):
        o.append(f'<text x="{px}" y="{yy}" font-size="11" fill="#555">{ln}</text>')
        yy += 16
    # what moved
    yy += 14
    o.append(f'<text x="{px}" y="{yy}" font-size="16" font-weight="bold">Moved on 2026-12-01</text>')
    yy += 20
    for i2, (n, old, new) in enumerate(MOVED):
        x = px + (i2 % 2) * 300
        y2 = yy + (i2 // 2) * 17
        o.append(f'<text x="{x}" y="{y2}" font-size="11"><tspan font-weight="bold">{label_of(n)}</tspan>  {old} to {new}</text>')
    o.append("</svg>")
    return "\n".join(o)


def main():
    rows = load()
    files = {OUT_MD: md(rows), OUT_SVG: svg(rows), OUT_BALLS: ball_svg(rows), OUT_ADAPTER: adapter_svg(rows)}
    if "--check" in sys.argv:
        bad = [p.name for p, t in files.items() if not p.exists() or p.read_text() != t]
        if bad:
            sys.exit("out of date: " + ", ".join(bad))
        print("pinmap files are current")
        return
    for p, t in files.items():
        p.write_text(t)
        print("wrote", p)


if __name__ == "__main__":
    main()
