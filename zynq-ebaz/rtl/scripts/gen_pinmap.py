#!/usr/bin/env python3
"""Pin map report of the EBAZ4205 design: docs/pinmap.md (table) and docs/pinmap.svg (picture).

Sources (read only):
  rtl/fpga/constraints/data2_pins.xdc   pins that are constrained in the build (= "in use")
  rtl/fpga/constraints/adc_pins.xdc     the AD9226 pins (SADIY_ADC_PADS=1 build, the one the board runs)
  rtl/fpga/constraints/eth.xdc          Ethernet PHY pins (board fixed)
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
sys.path.insert(0, str(RTL / "vivado"))
import gen_xdc                                    # FORBIDDEN_BALLS: the carrier's HDMI balls (49.9 ohm to 3.3 V) and E19
HDMI = gen_xdc.FORBIDDEN_BALLS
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
    # adc_pins.xdc: only with SADIY_ADC_PADS=1, the build the board runs (the AD9226 is wired)
    for f in ("constraints/data2_pins.xdc", "constraints/eth.xdc", "constraints/adc_pins.xdc"):
        for line in (RTL / "fpga" / f).read_text().splitlines():
            if line.lstrip().startswith("#"):
                continue                       # commented-out constraints are not in the build
            m = re.search(r"PACKAGE_PIN (\w+).*get_ports \{?([\w\[\]]+)\}?\]", line)
            if m:
                d[m.group(2)] = m.group(1)
    return d


FUNC = {  # signal prefix -> (function, colour)
    "adf4351": ("ADF4351 synthesiser", "#2f6fdb"),
    "pe4302": ("spare GPIO (was PE4302)", "#e07b00"),      # port names pe4302_v[n] stay (top level, XDC)
    "i2c": ("I2C: PCF8574 for the PE4302", "#2a9d4b"),
    "adc": ("AD9226 (SADIY_ADC_PADS build)", "#6a3d9a"),
    "spare": ("spare", "#c8c8c8"),
}


def status_of(r):
    if r["used"]:
        return "in use (ADC_PADS build)" if r["name"].startswith("adc") else "in use"
    return "planned" if r["planned"] else "not constrained"


def func_of(name):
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
# The AD9226 module's own header P2 (photo docs/20261202_000500.heic) is 2 x 10: +5V, GND, then the pairs below, GND. The
# adapter rows follow those pairs (CLK next to D0 and D1 as on the module). ADC_ORDER = the 14 signals in header order
# (row 1 left, row 1 right, row 2 left, ..., skipping the power positions).
def label_of_adc(n):
    return {"adc_clk": "CLK", "adc_otr": "OTR"}.get(n) or "D" + n[6:-1]


MODULE_ROWS = [("adc_d[0]", "adc_clk"), ("adc_d[2]", "adc_d[1]"), ("adc_d[4]", "adc_d[3]"), ("adc_d[6]", "adc_d[5]"),
               ("adc_d[8]", "adc_d[7]"), ("adc_d[10]", "adc_d[9]"), ("adc_otr", "adc_d[11]")]
ADC_ORDER = ["adc_d[0]", "adc_clk", "adc_d[2]", "adc_d[1]", "adc_d[3]", "adc_d[4]", "adc_d[6]", "adc_d[5]", "adc_d[8]",
             "adc_d[7]", "adc_d[10]", "adc_d[9]", "adc_otr", "adc_d[11]"]
MODULE_PAIR = {n: f"{label_of_adc(a)} / {label_of_adc(b)}" for a, b in MODULE_ROWS for n in (a, b)}
# What moved on 2026-12-01 (old ball -> new ball), for the "what changed" table.
MOVED = [("adf4351_clk", "G20", "L20"), ("adf4351_dat", "G19", "M19"), ("adf4351_le", "H20", "N20"),
         ("adf4351_ld", "J19", "M17"), ("adf4351_ce", "K19", "V20"), ("i2c_sda", "K18", "P18"),
         ("pe4302_v[4]", "L20", "K19")]
# What moved on 2026-12-03 (the carrier's HDMI balls are terminated to 3.3 V; the AD9226 block went from DATA1 to DATA2).
MOVED_1203 = [("adf4351_clk", "L20", "P20"), ("i2c_scl", "L17", "N17"),
              ("pe4302_v[0]", "J20", "R19"), ("pe4302_v[1]", "L16", "R18"), ("pe4302_v[2]", "L19", "P19"),
              ("pe4302_v[3]", "M18", "T19"), ("pe4302_v[4]", "K19", "U20"), ("pe4302_v[5]", "M20", "U19"),
              ("adc_clk", "A20", "G20"), ("adc_d[0]", "H16", "J18"), ("adc_d[1]", "B19", "G19"), ("adc_d[2]", "B20", "H20"),
              ("adc_d[3]", "C20", "J19"), ("adc_d[4]", "H17", "K18"), ("adc_d[5]", "D20", "K19"), ("adc_d[6]", "D18", "J20"),
              ("adc_d[7]", "H18", "L16"), ("adc_d[8]", "D19", "L19"), ("adc_d[9]", "F20", "M18"), ("adc_d[10]", "E19", "L20"),
              ("adc_d[11]", "F19", "M20"), ("adc_otr", "K17", "L17")]
# Functions of the former HelloFPGA adapter that the new board does not have on a ball: dropped from pins.toml.
REMOVED = [("display (LCD CS, DC, SCL, SDA, RES)", "T20 R18 R19 P20 N17"), ("KEY1..KEY4", "T19 P19 U20 U19"),
           ("KEY5", "J19 (V20 before)"), ("LED1..LED3", "G20 H20 G19 (H18 K17 E19 before)")]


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
    ("PS MIO (fixed pins)", "SD card (TF) SD0", "MIO 40..45", "boot"),
    ("PS MIO (fixed pins)", "console UART1 (J7)", "MIO 24..25", "115200"),
]


def port_by_ball(rows):
    return {r["ball"]: r["name"] for r in rows}


def new_board_md(rows, pk):
    """The sections about the new adapter board."""
    pb = port_by_ball(rows)
    dl = delays()
    status = {r["ball"]: status_of(r) for r in rows}

    def sig(ball):
        if ball in ("3V3", "GND"):
            return ball
        n = pb.get(ball)
        if ball in HDMI:
            return f"**unused** ({HDMI[ball]}, 49.9 ohm to 3.3 V)"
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
         "**The HDMI balls are terminated (user finding 2026-12-03).** The socket on the carrier ties eight balls to 3.3 V with "
         "49.9 ohm each (the eight SMD resistors beside it; the schematic of the HelloFPGA carrier, `EBAZ4205_tutorial/documents/"
         "adapter/adapter_board_SCH.pdf`, has them as R1..R8): A20 B19 B20 C20 D19 D20 F19 F20, which are the four differential pairs "
         "A20 / B19 (`IO_L2N` / `IO_L2P`), B20 / C20 (`L1N` / `L1P`), D20 / D19 (`L4N` / `L4P`) and F20 / F19 (`L15N` / `L15P`) of bank 35; "
         "E19 (`L5N`) was measured terminated, too. A driven low from the AD9226 (through its 100 ohm series resistor) then arrives "
         "as 2.2 to 2.5 V, above the LVCMOS33 VIH, so seven of the twelve data bits read 1 whatever the module sent, and the clock "
         "pad idled at 1.5 V (the FPGA's low in a divider with the 49.9 ohm). **These nine balls carry no signal any more** "
         "(`gen_xdc.py` refuses them, `tests/test_pins_xdc.py` checks it). The remaining DATA1 balls (H16 H17 D18 H18 K17) are loaded "
         "by a UART chip, a buzzer and LEDs on the vendor carrier and stay free.", "",
         "Allocation (2026-12-03; user wish of 2026-12-01 kept: ADC data together and straight on the long header, SPI and I2C "
         "on the short connector):", "",
         "- **DATA2 block (long header rows 9..16, bank 35) = the AD9226**: 14 signals in one block, with the same pin numbers and the same "
         "row-by-row order as the first version on DATA1, so the wire block just moves down eight rows; nothing else constrained "
         "on those balls.",
         "- **DATA3 = control and spare GPIO, on the short connector** (it carries all 14 balls of DATA3): ADF4351 SPI "
         "(`adf4351_clk` on P20 now), lock detect, CE and I2C (`i2c_scl` on N17 now, next to SDA on P18); the six spare GPIO "
         "(names `pe4302_v[n]`) are on R19 R18 P19 T19 U20 U19. L20 and L17 are on the short connector too but are AD9226 balls "
         "now: leave those two sockets unwired.",
         "- **DATA1 carries nothing** (the HDMI eight, E19 and five loaded balls).",
         "- Only functions that exist on the new board are mapped (user, 2026-12-01): the former adapter's display, "
         "LEDs and keys are gone from the pin map (table \"Dropped\" below).", "",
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
    L += ["", "Control signals (2026-12-03): ADF4351 data in column 2 (upper row), I2C data in column 3 (upper row) and I2C clock in "
          "column 4 (upper row, next to SDA), latch enable in column 4 (lower row), lock detect in column 5 (lower row) and the "
          "SPI clock in column 5 (upper row), CE in column 9 (upper row). Columns 2 and 3 lower row (L20, L17) are AD9226 balls: "
          "do not wire them here. The ADF4351 module takes CE, LE, CLK, LD and DAT; PDR must be high (tie it to the module's 3V3 pin, "
          "CE is normally strapped high, so its wire is optional).", "",
          "### What moved on 2026-12-03", "",
          "| Signal | Old ball | New ball | New place |", "|---|---|---|---|"]
    where = {}
    for conn, d in CONN_BALLS.items():
        for pin, ball in d.items():
            where[ball] = f"{conn}-{pin}"
    for name, old, new in MOVED_1203:
        L.append(f"| `{name}` | {old} ({where[old]}) | {new} ({where[new]}) | "
                 f"{'AD9226 block, long header DATA2' if name.startswith('adc_') else 'DATA3, short connector'} |")
    L += ["", "No Linux-side number changes (EMIO lines, device tree, boot image): only the pads of the SPI clock, the I2C clock and "
          "the six spare GPIO changed, so a new bitstream is needed; a `BOOT.BIN` built before 2026-12-03 still drives L20 "
          "(SPI clock) and holds the old pads until the new bitstream is loaded at runtime.", "",
          "### What moved on 2026-12-01", "",
          "| Signal | Old ball | New ball | New place |", "|---|---|---|---|"]
    for name, old, new in MOVED:
        L.append(f"| `{name}` | {old} ({where[old]}) | {new} ({where[new]}) | "
                 f"{'short connector' if new in {x for pair in SHORT for x in pair} else 'long header, DATA2 block'} |")
    L += ["", "The AD9226 pins (`adc_d[0..11]`, `adc_otr`, `adc_clk`) were first on DATA1 (2026-12-02) and are on DATA2 since 2026-12-03 "
          "(next table; they were not in a hardware bitstream before). Only the balls changed: the EMIO numbers, the PS7 configuration "
          "and the boot image stay as they are, so the new bitstream is the only thing that has to be loaded.", ""]

    # AD9226 block
    L += ["### The AD9226 block (DATA2, long header rows 9..16)", "",
          "Built only with `SADIY_ADC_PADS=1` (constraints `rtl/fpga/constraints/adc_pins.xdc`); the default bitstream "
          "has no ADC pins and its front end runs on the tie-off or the traffic generator. Package delay = Vivado's "
          "`MAX_DELAY` of the package pin (femtoseconds in the 7 series database, read as ps); it is the flight time "
          "inside the chip package, not the board.", "",
          "| Signal | Module P2 row | Ball | Header row, side | Connector pin | Bank | I/O name | Package delay (ps, max) |",
          "|---|---|---|---|---|---|---|---|"]
    side = {}
    row = 0
    for left, right in ROW_PINS:
        row += 1
        side[CONN_BALLS["DATA2"][right]] = (row, "right", right)
        if left not in LONG_POWER:
            side[CONN_BALLS["DATA2"][left]] = (row, "left", left)
    rb_ = {r["name"]: r for r in rows}
    data_delays = []
    for n in ADC_ORDER:
        b = rb_[n]["ball"]
        r_, sd, pin = side[b]
        L.append(f"| `{n}` | {MODULE_PAIR[n]} | {b} | {r_} {sd} | DATA2-{pin} | {pk[b][0]} | {pk[b][1]} | {dly(b)} |")
        if n.startswith("adc_d["):
            data_delays.append(dl[b][1])
    allb = [dl[rb_[n]["ball"]][1] for n in ADC_ORDER]
    L += ["",
          f"Reading the 14 balls in the order of the header (row 1 left, row 1 right, row 2 left, ... , skipping the "
          f"3.3 V and GND positions) gives D0, CLK, D2, D1, D3, D4, D6, D5, D8, D7, D10, D9, OTR, D11: the rows are the pairs "
          f"of the module's own header P2 (photo `docs/20261202_000500.heic`: D0 | CLK, D2 | D1, D4 | D3, D6 | D5, D8 | D7, "
          f"D10 | D9, OTR | D11), so CLK sits next to D0 and D1 as on the module. The left (even pin) column carries D0 D2 D6 D8 "
          f"D10 OTR, the right one CLK D1 D3 D4 D5 D7 D9 D11; D4 is the one even bit in the right column, because the left "
          f"column has only six free balls and its pair D4 | D3 is split by the 3.3 V / GND rows (row 3 and 4). "
          f"The balance: the twelve data balls have a package delay of {min(data_delays):.1f} to {max(data_delays):.1f} ps, "
          f"a spread of {max(data_delays) - min(data_delays):.1f} ps (the whole block {min(allb):.1f} to {max(allb):.1f} ps). "
          f"The two worst balls are M18 and M20 (the far end of the block), carrying D9 and D11; putting them on CLK and OTR would cut the "
          f"spread to 48.9 ps but break the module's row order, which is not worth it. The sample period is 20 ns, so the spread is "
          f"{(max(data_delays) - min(data_delays)) / 200:.2f} % of it, and `FE_CFG.phase` absorbs any fixed offset. "
          "Each data pad has its own register in the I/O cell (`adc_d_q`, `adc_otr_q` in `ebaz_sadiy_top.sv`, IOB), so the "
          "pad-to-register path is the same short one on every line whatever the routing; the register behind the source "
          "mux of `adc_fe` could not be packed that way (Vivado refused it with 13 critical warnings in the first "
          "ADC_PADS build). It costs one clock of latency against sources 0 and 1, which `FE_CFG.phase` absorbs. "
          "The clock output is on G20 (61.3 ps), its fixed offset is covered by `FE_CFG.phase` like all others. What the "
          "traces of the EBAZ and the adapter add is not known and is not matched. The module's power pins (+5V, GND) are not "
          "on this header: 5 V from its terminal block, GND from a GND pin of the adapter, never the 3.3 V pin.", "",
          "Why DATA2: DATA1's balls are the HDMI eight (terminated to 3.3 V), E19 (measured terminated) and five that the vendor carrier "
          "loads with a UART chip, a buzzer and LEDs, so no block of the long header is left with 14 clean balls in one bank except "
          "DATA2 (all of bank 35). Its balls L20 and L17 were the SPI and I2C clocks; those two moved to DATA3 (the control block). "
          "Package delay per ball of the whole header: see the ball map `pinmap-fpga.svg` and `rtl/fpga/clg400_pins.csv`.", "",
          "**Check before wiring or rewiring the module:** (1) with the board off, resistance of each DATA2 ball on the long header to the 3.3 V pin "
          "and to GND (the same test that found the HDMI resistors): nothing below some hundred kohm on any of the 14, and the same for N17 "
          "and P20 of DATA3 (on the vendor carrier they go to the LCD connector only); (2) the module's header P2 is read from the photo "
          "of 2026-12-02 (silk only; check D0 / CLK with a meter before the first power-up) and the adapter's 3.3 V (pin 10) must "
          "not reach any P2 pin; (3) 5 V for the module from its terminal block or a separate supply, GND from an adapter GND pin (row 4 "
          "left), never from the 3.3 V pin of the header (row 3).", ""]

    # dropped functions of the former adapter
    L += ["### Dropped: display, keys, LEDs of the former HelloFPGA adapter", "",
          "The new board has no LCD and no fifth key, and its four LEDs and four keys end at the `LED_KEY` pin header "
          "(8 pins), not at fixed FPGA balls. The user decided on 2026-12-01 to map only what the new board brings, so "
          "these ports (`lcd_*`, `led[0..2]`, `keys[0..4]`) are no longer in `pins.toml`, in any constraint file or at "
          "the top level; their balls are free. EMIO GPIO 8..17 and PS SPI1 stay in the PS7 configuration (the boot "
          "image is unchanged) and have no pad: outputs go nowhere, inputs read 1. When the new board's LEDs or keys "
          "are wired to balls, those balls are chosen then and added to `pins.toml` (never one of the HDMI balls or E19: see "
          "above). The former adapter's UART header (H16 / H17) and buzzer (D18) are on no constrained pad "
          "either.", "",
          "| Dropped function | Balls it had |", "|---|---|"]
    L += [f"| {n} | {b} |" for n, b in REMOVED]
    L += [""]
    return L


def md(rows):
    L = ["# Pin map (generated by rtl/scripts/gen_pinmap.py, do not edit)", "",
         "Reference: EBAZ4205 (XC7Z010-CLG400), expansion connectors DATA1..3 (2.0 mm, 2x10). All I/O LVCMOS33, "
         "series 22 ohm on the board. Master list: `rtl/vivado/pins.toml` (session L). "
         "\"In use\" = constrained in the bitstream; the AD9226 pins only in a `SADIY_ADC_PADS=1` build. The user's new adapter board (long header and short "
         "connector, section below) has been the target since 2026-12-01.", "",
         "## Expansion connectors", "",
         "| Connector pin | FPGA ball | Bank | I/O name | Signal | Dir | Function | Status | EMIO / note |",
         "|---|---|---|---|---|---|---|---|---|"]
    pk = package()
    for r in sorted(rows, key=lambda r: (r["conn"], r["pin"])):
        L.append(f"| {r['conn']}-{r['pin']} | {r['ball']} | {pk[r['ball']][0]} | {pk[r['ball']][1]} | "
                 f"`{r['name']}` | {r['dir']} | {func_of(r['name'])[0]} | "
                 f"{status_of(r)} | {r['note']} |")
    L += ["", "Supply / ground per the plan: pins 1-2 of every connector are supply (5..12 V, never wire to a "
          "peripheral), 3-4 and 12 GND, 10 NC. DATA3 carries the ADF4351 / I2C control signals of the short connector (see below).", "",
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
          "The attenuator is on a PCF8574 port expander (an I2C-to-LCD adapter board) on `i2c_scl` (DATA3-9, ball N17, "
          "short connector pin 8) and `i2c_sda` (DATA3-7, ball P18, short connector pin 6), address searched by the software (`[attenuator] pcf8574_address = \"auto\"`; 0x25 with A1 "
          "closed, 0x23 with A2 closed; a PCF8574A answers at 0x38..0x3F). Register map: `ATT_I2C`, `ATT_STAT`.",
          "", "| PCF8574 | P0 | P1 | P2 | P3 | P4 | P5 | P6 | P7 |", "|---|---|---|---|---|---|---|---|---|",
          "| Connected to | V1 (0.5 dB) | V2 (1 dB) | V3 (2 dB) | LCD backlight LED | V4 (4 dB) | V5 (8 dB) | "
          "V6 (16 dB) | spare |", "",
          "- Each of V1..V6 needs a 2.2 kohm pull-up to 3.3 V at the PE4302: the PCF8574 drives high only weakly "
          "(about 100 uA) and the PE4302 module has 10 kohm pull-downs. A high must measure 2.3 to 3.6 V.",
          "- The PCF8574 board runs on 5 V (it did not work at 3.3 V) behind a level shifter that carries SDA, SCL "
          "and V1..V6. The EBAZ side of SDA / SCL must stay at 3.3 V: the FPGA pins are not 5 V tolerant.",
          "- DATA2-14..19 (J20 L16 L19 M18 L20 M20) carried V1..V6 until 2026-11-25. The six ports are spare GPIO now "
          "(EMIO 0..5, names `pe4302_v[n]`): on J20 L16 L19 M18 K19 M20 from 2026-12-01 and, since 2026-12-03 (DATA2 is the AD9226 "
          "block), on the DATA3 balls R19 R18 P19 T19 U20 U19; do not drive them while old attenuator wires are still connected.", ""]
    L += ["", "## EMIO line map (Linux GPIO line = 54 + n on the Zynq gpiochip)", "",
          "| n | Signal |", "|---|---|"]
    emio = [f"spare GPIO {i} (`pe4302_v[{i}]`)" for i in range(6)] + ["adf4351_ce", "adf4351_ld"]
    L += [f"| {i} | {emio[i]} |" for i in range(8)]
    L += ["| 8..17 | no pad (former adapter display, LEDs and keys; PS7 unchanged, inputs read 1) |"]
    L += ["", "`adf4351_ce` and the I2C pins pass the engine's pin mux: while the engine owns the pins CE follows "
          "`ADF_PINS.ce` and the I2C bus is the engine's, which drives the PE4302 through the PCF8574 (register map 2.0). "
          "Linux must not use I2C0 in that time.", "",
          "Also on EMIO: SPI0 (SCLK, MOSI, SS0 = LE), SPI1 (no pad since 2026-12-01) and I2C0 (SCL, SDA), "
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
                    ball_ = CONN_BALLS[conn].get(pin)
                    if ball_ in HDMI:
                        txt = f"unused, 49.9R [{ball_}]"          # the full reason is in pinmap.md
                    o.append(f'<text x="{tx}" y="{y + 4}" text-anchor="{anchor}" font-size="11" '
                             f'fill="#bfe3cb">{txt}</text>')
    # legend + fixed pins panel
    px = 1180
    o.append(f'<text x="{px}" y="100" font-size="14" font-weight="bold">Legend</text>')
    y = 122
    for k, (name, col) in FUNC.items():
        if k == "spare":
            continue
        planned = any(func_of(r["name"])[0] == name and not r["used"] for r in rows)
        fill = "#fff" if planned else col
        d = ' stroke-dasharray="3 2"' if planned else ""
        o.append(f'<circle cx="{px + 8}" cy="{y - 4}" r="8" fill="{fill}" stroke="{col}" stroke-width="2"{d}/>')
        o.append(f'<text x="{px + 24}" y="{y}">{name}</text>')
        y += 24
    o.append(f'<circle cx="{px + 8}" cy="{y - 4}" r="8" fill="#d9d9d9" stroke="#777" stroke-width="2"/>')
    o.append(f'<text x="{px + 24}" y="{y}">supply / GND / NC / free</text>')
    y += 24
    o.append(f'<text x="{px}" y="{y}" fill="#555" font-size="11">AD9226 pins: constrained only in a '
             f'SADIY_ADC_PADS=1 build.</text>')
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
    for n, nm in enumerate(["spare (pe4302_v[0..5])", "", "", "", "", "", "adf4351_ce", "adf4351_ld", "no pad"]):
        if nm:
            lab = {0: "n = 0..5", 6: "n = 6", 7: "n = 7", 8: "n = 8..17"}[n]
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
    planned = {r["ball"]: r["name"].replace("adf4351_", "adf_") for r in rows if r["planned"] and not r["used"]}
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
            elif ball in HDMI:
                txt, stroke, fill = "HDMI", "#c0392b", "#f6d5d1"
            elif ball in planned:
                txt, stroke, dash = planned[ball], "#6b6b6b", ' stroke-dasharray="3 2"'
            o.append(f'<rect x="{x + 1}" y="{y + 1}" width="{cw - 2}" height="{ch - 2}" rx="3" fill="{fill}" '
                     f'stroke="{stroke}" stroke-width="{2 if ball in sig or ball in planned or ball in HDMI else 1}"{dash}/>')
            tcol = "#fff" if ball in sig else "#222"
            o.append(f'<text x="{x + cw / 2}" y="{y + 17}" text-anchor="middle" font-size="11" font-weight="bold" '
                     f'fill="{tcol if ball in sig else "#222"}">{txt[:11]}</text>')
            o.append(f'<text x="{x + cw / 2}" y="{y + 33}" text-anchor="middle" font-size="9" '
                     f'fill="{"#fff" if ball in sig else "#666"}">{ball} · {bank}</text>')
    lx, ly = x0 + 20 * cw + 24, y0
    o.append(f'<text x="{lx}" y="{ly}" font-size="14" font-weight="bold">Legend</text>')
    items = [(c, n, "") for n, c in [(v[0], v[1]) for v in FUNC.values() if v[0] != "spare"]]
    items += [("#f6d5d1", "HDMI / terminated to 3.3 V: unused", ""), ("#8a4fbf", "Ethernet PHY (board)", ""),
              ("#8c6d00", "PS MIO: SD0 boot card, UART1 console", ""),
              *([("#fff", "planned, not constrained", "d")] if planned else [])]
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
         'ball, bank and package delay (ps). AD9226 pins: SADIY_ADC_PADS=1 build. Dashed = free or unused.</text>',
         '<rect x="20" y="70" width="900" height="924" rx="16" fill="#1c1c1c" stroke="#000" stroke-width="3"/>']
    colour = {"adf4351": FUNC["adf4351"][1], "i2c": FUNC["i2c"][1], "pe4302": FUNC["pe4302"][1], "adc": FUNC["adc"][1]}

    def col_of(ball):
        if ball in ("3V3", "GND"):
            return "#c0392b" if ball == "3V3" else "#777"
        if ball in HDMI:
            return "#c0392b"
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
        shown = f"unused: {HDMI[ball]}, 49.9R" if ball in HDMI else label_of(n)
        o.append(f'<text x="{x}" y="{y - 1}" text-anchor="{anchor}" font-size="12" font-weight="bold" '
                 f'fill="{"#f1948a" if ball in HDMI else "#fff" if n else "#bbb"}">{shown}</text>')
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
    blocks = (("DATA1", "HDMI eight + E19: unused", "#c0392b"), ("DATA2", "AD9226 block (rows 9..16)", "#6a3d9a"),
              ("DATA3", "control + spare GPIO (short connector)", "#2f6fdb"))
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
             (FUNC["pe4302"][1], "spare GPIO (was PE4302)", 0), (FUNC["adc"][1], "AD9226 (SADIY_ADC_PADS build)", 0),
             ("#9a9a9a", "free ball", 1)]
    for c, tx, d in items:
        dd = ' stroke-dasharray="3 2"' if d else ""
        o.append(f'<circle cx="{px + 8}" cy="{y - 4}" r="8" fill="{"#fff" if d else c}" stroke="{c}" stroke-width="2"{dd}/>')
        o.append(f'<text x="{px + 24}" y="{y}" font-size="12">{tx}</text>')
        y += 22
    # AD9226 table
    y += 14
    o.append(f'<text x="{px}" y="{y}" font-size="16" font-weight="bold">AD9226 on DATA2 (rows 9..16, bank 35)</text>')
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
               f"({(max(dd_) - min(dd_)) / 200:.2f} % of 20 ns).",
               "Rows = pairs of the module's header P2 (photo of 2026-12-02):",
               "D0|CLK  D2|D1  D4|D3 (split by 3.3 V / GND)  D6|D5  D8|D7  D10|D9  OTR|D11",
               "Worst balls: M18 / M20 (130.7 / 132.3 ps, D9 and D11); CLK on G20 (61.3 ps).",
               "Check first: resistance of each DATA2 ball to 3.3 V / GND (HDMI resistors were 49.9 ohm);",
               "module 5 V from its own terminal, GND to an adapter GND pin; L20 / L17 sockets of the short connector stay unwired."):
        o.append(f'<text x="{px}" y="{yy}" font-size="11" fill="#555">{ln}</text>')
        yy += 16
    # what moved
    yy += 14
    o.append(f'<text x="{px}" y="{yy}" font-size="16" font-weight="bold">Moved on 2026-12-03 (HDMI balls terminated)</text>')
    yy += 20
    short_moves = [m for m in MOVED_1203 if not m[0].startswith("adc_")]
    for i2, (n, old, new) in enumerate(short_moves):
        x = px + (i2 % 2) * 300
        y2 = yy + (i2 // 2) * 17
        o.append(f'<text x="{x}" y="{y2}" font-size="11" font-weight="bold">{label_of(n)}</text>'
                 f'<text x="{x + 100}" y="{y2}" font-size="11">{old} to {new}</text>')
    y2 = yy + ((len(short_moves) + 1) // 2) * 17 + 4
    o.append(f'<text x="{px}" y="{y2}" font-size="11">AD9226 block: DATA1 rows 1..8 to DATA2 rows 9..16, same pin numbers.</text>')
    y2 += 16
    o.append(f'<text x="{px}" y="{y2}" font-size="11" fill="#555">Dropped (no ball on this board): display, LEDs, keys.</text>')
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
