#!/usr/bin/env python3
"""Bring-up test of the PL sweep engine on the board (register level), with hints for the logic analyzer.

Run ON THE EBAZ4205 after the bitstream is loaded (an AXI access to an unconfigured PL stalls the CPU):

    python3 pl_bringup.py                      # automatic stages: ident regs gen push owner ctrl lock att if fe
    python3 pl_bringup.py ident gen            # chosen stages only
    python3 pl_bringup.py spi                  # stage for the logic analyzer (it asks before each capture)
    python3 pl_bringup.py --model              # same code against the PlModel on a PC (self test, no board)

Stages
  ident  ID / VERSION / CAPS                                   (stops the run when the core is not ours)
  regs   read / write back of the configuration registers, TABLE_ADDR, RESULT_ADDR
  gen    sweep with the test generator (no RF): results = N_AVG * (DET_TEST + index), counters, timing
  push   sweep fed by DET_PUSH (samples written by the PS), samples pushed while idle are dropped
  owner  pin owner switching (SPI pins, CE, I2C bus), refused starts (owner and start in one write, N_ENTRIES = 0,
         too many)
  ctrl   abort while waiting for samples, soft_reset, irq_ack, interrupt count
  lock   lock wait: timeout flags when LD is low, no flags when LD is high, stop_on_err
  att    PE4302 through the PCF8574 on I2C (register map 2.0): the engine takes the bus, the PCF8574 answers,
         level changes make-before-break; logic analyzer hints for SCL / SDA. FAILs without a PCF8574 on the bus.
  if     IF fast path with the sample generator: a pattern with two tones is loaded, the NCO sweeps across it,
         every result word is compared with the Python reference (bit-exact) and the peaks are checked
  fe     ADC front end (map 1.3): tie-off, traffic generator, the IF path behind it
  adc    (not in auto) the AD9226 module on the pins (FE_CFG.src = 2, bitstream built with SADIY_ADC_PADS=1): clock, data lines,
         stuck bits, OTR; with --tone-hz also a tone through the IF path at every capture phase (takes the pins: one I2C
         write to the PCF8574). Part without --tone-hz needs no pin ownership and no I2C.
  ce     (not in auto) ADF4351 CE pin through ADF_PINS.ce: drives CE low for a moment
  spi    (LA)  ADF4351 SPI frames at several SPI_DIV values: CLK, DAT, LE

Safety: the SPI words of these tests have control bits 111, which is no ADF4351 register, so a connected
ADF4351 should ignore them. Still unplug it or hold CE low for the first run. RF outputs are never enabled
here. The engine is given the pins at 31.5 dB (all stages in, the same level as the pull-ups) and the pins
go back to the PS at the end of every stage.

Exit code 0 when no check failed, 1 when a check failed, 2 when the core was not found.
Written by session R. The register names and fields come from regmap.toml (`sadiy_ebaz.regmap_toml`).
"""
from __future__ import annotations

import argparse
import os
import re
import sys
import time
from pathlib import Path
from typing import Callable, Dict, List, Optional, Sequence, Tuple

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))   # zynq-ebaz/sw (or set PYTHONPATH on the board)

from sadiy_ebaz.platform import TableEntry  # noqa: E402
from sadiy_ebaz.regmap_toml import REGS  # noqa: E402

DEFAULT_BASE = 0x43C00000
ID_MAGIC = 0x53410001
SRC_PUSH, SRC_TEST = 0, 1
ALL_IN = 0x3F                                        # PE4302 levels V1..V6: every stage in (31.5 dB)
MAP_MAJOR = 2                                        # register map 2.0: PCF8574 attenuator, no ADS1115 reader
SAFE_WORDS = [0xA5A5A5A7, 0x5A5A5A5F, 0x00000007, 0xFFFFFFFF]   # control bits 111: no ADF4351 register
AUTO = ["ident", "regs", "gen", "push", "owner", "ctrl", "lock", "att", "if", "fe"]
LA_STAGES = ["spi"]


def configured_att_addresses(option: Optional[int] = None) -> Tuple[int, ...]:
    """The PCF8574 addresses to try: --att-address, else `[attenuator] pcf8574_address` of the configuration next to
    the deployed code ("auto" = search); without that file (bring-up package) the search."""
    from sadiy import config
    from sadiy.drivers.pcf8574 import addresses
    if option is not None:
        return addresses(option)
    try:
        return addresses(config.load().get("attenuator", {}).get("pcf8574_address"))
    except OSError:
        return addresses(None)


def port_byte(levels: int, p3: int = 1, p7: int = 1) -> int:
    """PCF8574 port byte of V1..V6: P0..P2 = V1..V3, P3 = backlight, P4..P6 = V4..V6, P7 spare."""
    return (p7 << 7) | ((levels >> 3 & 7) << 4) | (p3 << 3) | (levels & 7)


# ------------------------------------------------------------------------------------------------ helpers
class Report:
    def __init__(self) -> None:
        self.passed = 0
        self.failed = 0
        self.skipped = 0

    def check(self, name: str, ok: bool, detail: str = "") -> bool:
        self.passed += bool(ok)
        self.failed += not ok
        print(f"  {'PASS' if ok else 'FAIL'}  {name}" + (f"   ({detail})" if detail else ""))
        return bool(ok)

    def info(self, text: str) -> None:
        print(f"  info  {text}")

    def la(self, text: str) -> None:
        print(f"  LA    {text}")

    def skip(self, text: str) -> None:
        self.skipped += 1
        print(f"  SKIP  {text}")


class Regs:
    """Register access by name; `rd` / `wr` are the 32-bit accessors of DevMemRegs or PlModel."""

    def __init__(self, rd: Callable[[int], int], wr: Callable[[int, int], None]) -> None:
        self._rd, self._wr = rd, wr

    def rd(self, name: str) -> int:
        return self._rd(REGS[name].offset)

    def wr(self, name: str, value: int) -> None:
        self._wr(REGS[name].offset, value & 0xFFFFFFFF)

    def get(self, reg: str, fld: str) -> int:
        return REGS[reg].fields[fld].get(self.rd(reg))

    def put(self, reg: str, fld: str, value: int) -> None:
        f = REGS[reg].fields[fld]
        self.wr(reg, (self.rd(reg) & ~f.mask) | f.put(value))

    def status(self) -> Dict[str, int]:
        word = self.rd("STATUS")
        return {n: f.get(word) for n, f in REGS["STATUS"].fields.items()}

    def ctrl(self, *, start: int = 0, abort: int = 0, soft_reset: int = 0, irq_ack: int = 0, **levels: int) -> None:
        """One CTRL write: the level bits keep their value unless given, the pulse bits are as given."""
        f = REGS["CTRL"].fields
        cur = self.rd("CTRL")
        v = 0
        for n in ("irq_en", "pin_owner", "stop_on_err"):
            v |= f[n].put(levels.get(n, f[n].get(cur)))
        for n, val in (("start", start), ("abort", abort), ("soft_reset", soft_reset), ("irq_ack", irq_ack)):
            v |= f[n].put(val)
        self.wr("CTRL", v)


class Ctx:
    def __init__(self, r: Regs, rep: Report, args: argparse.Namespace, model=None) -> None:
        self.r, self.rep, self.args, self.model = r, rep, args, model
        self.core_ok = False                    # set by the ident stage; nothing else writes before that
        self.att_searched = False

    @property
    def real(self) -> bool:
        return self.model is None

    # -- engine handling
    def reset(self) -> None:
        self.r.ctrl(soft_reset=1)

    def find_att(self) -> None:
        """Once per run, when several PCF8574 addresses are possible: take the pins with each of them until one is
        acknowledged and leave ATT_I2C.addr there (on the first one when none answers). The pins end up released."""
        candidates = configured_att_addresses(self.args.att_address)
        if self.att_searched or len(candidates) == 1 or self.r.rd("VERSION") >> 16 < 2:
            return
        self.att_searched = True
        self.r.put("PE4302", "manual", ALL_IN)
        found = None
        for address in candidates:
            self.release_pins()
            self.reset()                        # clears the sticky ATT_STAT.err_nack
            self.r.put("ATT_I2C", "addr", address)
            self.r.ctrl(pin_owner=1)
            if self.wait_att() and not self.r.get("ATT_STAT", "err_nack"):
                found = address
                break
        self.release_pins()
        self.reset()
        if found is None:
            self.r.put("ATT_I2C", "addr", candidates[0])
            self.rep.info("no PCF8574 answers at " + ", ".join(f"0x{a:02X}" for a in candidates))
        else:
            self.rep.info(f"PCF8574 found at 0x{found:02X}")

    def take_pins(self) -> bool:
        self.find_att()
        self.r.put("PE4302", "manual", ALL_IN)
        self.r.ctrl(pin_owner=1)
        return bool(self.r.status()["pin_owner_act"])

    def release_pins(self) -> None:
        self.wait_att()
        self.r.ctrl(pin_owner=0)

    def wait_att(self, timeout: float = 0.1) -> bool:
        """Wait until the attenuator transaction (I2C to the PCF8574) is done."""
        t0 = time.monotonic()
        while time.monotonic() - t0 < timeout:
            if not self.r.get("ATT_STAT", "busy"):
                return True
            time.sleep(0.0005)
        return False

    def upload(self, entries: Sequence[TableEntry]) -> bool:
        r = self.r
        r.wr("TABLE_ADDR", 0)
        for e in entries:
            r.wr("TABLE_W0", e.w0())
            r.wr("TABLE_W1", e.w1())
        r.wr("N_ENTRIES", len(entries))
        return r.rd("TABLE_ADDR") == len(entries)

    def wait_done(self, timeout: float = 5.0) -> bool:
        t0 = time.monotonic()
        while time.monotonic() - t0 < timeout:
            s = self.r.status()
            if s["done"] and not s["busy"]:
                return True
            time.sleep(0.0005)
        return False

    def sweep(self, entries: Sequence[TableEntry], timeout: float = 5.0):
        """Upload, start, wait. Returns (finished, seconds)."""
        if not self.upload(entries):
            return False, 0.0
        t0 = time.monotonic()
        self.r.ctrl(start=1)
        ok = self.wait_done(timeout)
        return ok, time.monotonic() - t0

    def results(self, n: int) -> List[int]:
        self.r.wr("RESULT_ADDR", 0)
        return [self.r.rd("RESULT_DATA") for _ in range(n)]

    def pause(self, text: str) -> None:
        print(f"  >>>   {text}")
        if not self.args.no_prompt and sys.stdin.isatty():
            input("        press Enter to continue ")


def points(n: int, words: Sequence[int], **flags) -> List[TableEntry]:
    return [TableEntry(word=words[i % len(words)], spi_en=True, measure=True, **flags) for i in range(n)]


class Saved:
    """Save registers, restore them on exit."""

    def __init__(self, r: Regs, names: Sequence[str]) -> None:
        self.r, self.names = r, list(names)

    def __enter__(self) -> "Saved":
        self.vals = {n: self.r.rd(n) for n in self.names}
        return self

    def __exit__(self, *exc) -> None:
        for n, v in self.vals.items():
            self.r.wr(n, v)


def irq_count() -> Optional[int]:
    """Sum of the interrupt counts of /proc/interrupts lines that look like the engine (uio / sadiy), or None."""
    try:
        text = Path("/proc/interrupts").read_text()
    except OSError:
        return None
    total, found = 0, False
    for line in text.splitlines():
        if re.search(r"uio|sadiy|sweep", line, re.I):
            found = True
            total += sum(int(x) for x in line.split(":", 1)[1].split() if x.isdigit())
    return total if found else None


# ------------------------------------------------------------------------------------------------ stages
def stage_ident(c: Ctx) -> None:
    r, rep = c.r, c.rep
    magic, version = r.rd("ID"), r.rd("VERSION")
    if not rep.check("ID = 0x53410001", magic == ID_MAGIC, f"read 0x{magic:08X}"):
        print("The core is not there (bitstream not loaded, wrong base address, or a stale one). Stopping.")
        raise SystemExit(2)
    c.core_ok = True
    rep.check(f"VERSION major = {MAP_MAJOR}", version >> 16 == MAP_MAJOR, f"read 0x{version:08X}"
              + ("" if version >> 16 == MAP_MAJOR else ": the bitstream and this script do not match"))
    caps = r.rd("CAPS")
    clk, raw, taw = r.get("CAPS", "clk_mhz"), r.get("CAPS", "result_aw"), r.get("CAPS", "table_aw")
    rep.info(f"CAPS = 0x{caps:08X}: clk {clk} MHz, table 2^{taw} = {1 << taw} entries, results 2^{raw} = {1 << raw}")
    rep.check("fabric clock = 100 MHz (the microsecond timing assumes it)", clk == 100, f"{clk} MHz")
    if version >> 16 == MAP_MAJOR:
        # ATT_I2C resets to the bitstream's address; the engine writes the PCF8574 whenever it takes the pins
        r.put("ATT_I2C", "addr", configured_att_addresses(c.args.att_address)[0])     # searched when the pins are used
    st = r.status()
    rep.info("STATUS = " + ", ".join(f"{k}={v}" for k, v in st.items()))
    rep.info(f"PE4302 reg = 0x{r.rd('PE4302'):08X} (active_high={r.get('PE4302', 'active_high')}), "
             f"ATT_I2C = 0x{r.rd('ATT_I2C'):08X}, ATT_STAT = 0x{r.rd('ATT_STAT'):08X}, PIN_STATE = 0x{r.rd('PIN_STATE'):08X}")


def stage_version(c: Ctx) -> None:
    """Only what is loaded: ID and VERSION (also printed by sadiy_pl_load.sh, fpga.sh and status.sh). Not part of 'auto'. 'ident' always runs first."""
    magic, version = c.r.rd("ID"), c.r.rd("VERSION")
    c.rep.info(f"ID = 0x{magic:08X}, VERSION = 0x{version:08X} (register map {version >> 16}.{version & 0xFFFF})")
    if magic != ID_MAGIC:
        print("The core is not there (bitstream not loaded, wrong base address, or a stale one).")
        raise SystemExit(2)


def stage_regs(c: Ctx) -> None:
    r, rep = c.r, c.rep
    c.reset()
    names = ["N_ENTRIES", "N_AVG", "SPI_DIV", "T_ATT_GAP_CYC", "T_MIN_US", "T_LOCK_STABLE_US", "T_LOCK_TIMEOUT_US",
             "T_SETTLE_US", "DET_CFG", "DET_TEST"]
    with Saved(r, names):
        for n in names:
            mask = sum(f.mask for f in REGS[n].fields.values() if f.access == "rw")
            ok = True
            for pat in (0x2AAAAAAA, 0x15555555, 0):
                r.wr(n, pat & mask)
                got = r.rd(n)
                ok &= got == pat & mask
            rep.check(f"{n} writes read back (mask 0x{mask:X})", ok)
    r.wr("ID", 0)
    rep.check("ID is read-only", r.rd("ID") == ID_MAGIC)
    r.wr("TABLE_ADDR", 0)
    for _ in range(3):
        r.wr("TABLE_W0", 0)
        r.wr("TABLE_W1", 0)
    rep.check("TABLE_ADDR counts the TABLE_W1 writes", r.rd("TABLE_ADDR") == 3, f"{r.rd('TABLE_ADDR')}")
    r.wr("TABLE_ADDR", 0)
    rep.check("TABLE_ADDR can be set back", r.rd("TABLE_ADDR") == 0)
    r.wr("RESULT_ADDR", 5)
    rep.check("RESULT_ADDR write / read", r.rd("RESULT_ADDR") == 5)
    r.wr("RESULT_ADDR", 0)


def stage_gen(c: Ctx) -> None:
    r, rep = c.r, c.rep
    n_pts = c.args.points
    rep.info("SPI words go to the ADF4351 pins now (control bits 111); unplug it or hold CE low on the first run")
    c.reset()
    with Saved(r, ["N_AVG", "DET_CFG", "DET_TEST", "SPI_DIV"]):
        try:
            if not rep.check("engine takes the pins (pin_owner_act)", c.take_pins()):
                return
            r.put("DET_CFG", "src", SRC_TEST)
            for n_avg, base, sweep_no in ((4, 1000, 1), (1, 0xFFF0, 2)):
                r.wr("N_AVG", n_avg)
                r.wr("DET_TEST", base)
                ok, dt = c.sweep(points(n_pts, SAFE_WORDS, skip_lock=True))
                tag = f"sweep {sweep_no} (N_AVG={n_avg}, base=0x{base:X}, {n_pts} points)"
                if not rep.check(f"{tag}: finished", ok):
                    r.ctrl(abort=1)
                    continue
                s = r.status()
                rep.check(f"{tag}: no error flags", not (s["err_lock"] or s["err_table"] or s["aborted"]), str(s))
                rep.check(f"{tag}: POINT_COUNT = {n_pts}", r.rd("POINT_COUNT") == n_pts, f"{r.rd('POINT_COUNT')}")
                rep.check(f"{tag}: ENTRY_INDEX = {n_pts}", r.rd("ENTRY_INDEX") == n_pts)
                rep.check(f"{tag}: SWEEP_COUNT = {sweep_no}", r.rd("SWEEP_COUNT") == sweep_no, f"{r.rd('SWEEP_COUNT')}")
                got = c.results(n_pts)
                want = [n_avg * ((base + (i & 0xFF)) & 0xFFFF) for i in range(n_pts)]
                rep.check(f"{tag}: results = N_AVG * (DET_TEST + index)", got == want,
                          "" if got == want else f"got {got[:4]}.. want {want[:4]}..")
                if c.real:
                    per = r.rd("T_MIN_US") + r.rd("T_SETTLE_US")
                    floor = n_pts * per * 1e-6
                    rep.check(f"{tag}: not faster than T_MIN + T_SETTLE", dt >= 0.9 * floor,
                              f"{dt * 1e3:.2f} ms for {n_pts} points, waits alone {floor * 1e3:.2f} ms")
                    rep.info(f"{tag}: {dt / n_pts * 1e6:.0f} us per point incl. Python polling (waits: {per} us)")
        finally:
            c.release_pins()
            c.reset()
    rep.la("CLK / DAT / LE: one 32-bit frame per point, words " + ", ".join(f"0x{w:08X}" for w in SAFE_WORDS))


def stage_push(c: Ctx) -> None:
    r, rep = c.r, c.rep
    k, n_avg, n_pts = 1234, 3, 3
    c.reset()
    with Saved(r, ["N_AVG", "DET_CFG"]):
        try:
            if not rep.check("engine takes the pins", c.take_pins()):
                return
            r.put("DET_CFG", "src", SRC_PUSH)
            r.wr("N_AVG", n_avg)
            for _ in range(5):
                r.wr("DET_PUSH", 0xFFFF)                     # idle: these must be dropped
            if not c.upload(points(n_pts, SAFE_WORDS, skip_lock=True)):
                rep.check("table upload", False)
                return
            r.ctrl(start=1)
            t0, pushed = time.monotonic(), 0
            while time.monotonic() - t0 < 5.0:
                s = r.status()
                if s["done"] and not s["busy"]:
                    break
                if s["wait_sample"]:
                    r.wr("DET_PUSH", k)
                    pushed += 1
            ok = r.status()["done"]
            rep.check("sweep finished with PS-pushed samples", ok)
            if not ok:
                r.ctrl(abort=1)
                return
            got = c.results(n_pts)
            rep.check(f"every sum = N_AVG * {k} (idle pushes were dropped)", got == [n_avg * k] * n_pts,
                      f"got {got}")
            rep.info(f"{pushed} pushes for {n_pts * n_avg} counted samples (the rest arrived outside SAMPLE or in the "
                     "same SAMPLE as the last one and were dropped)")
        finally:
            c.release_pins()
            c.reset()


def stage_owner(c: Ctx) -> None:
    r, rep = c.r, c.rep
    c.reset()
    rep.la("capture clk, dat, le, i2c_scl, i2c_sda during this stage: no glitch may appear at any owner change")
    with Saved(r, ["N_ENTRIES"]):
        try:
            c.release_pins()
            rep.check("owner = PS: pin_owner_act = 0", r.status()["pin_owner_act"] == 0)
            rep.info(f"PS owns the pins: le/clk/dat = {r.get('PIN_STATE', 'le')}/{r.get('PIN_STATE', 'clk')}/"
                     f"{r.get('PIN_STATE', 'dat')}, i2c_pl = {r.get('PIN_STATE', 'i2c_pl')}")
            rep.check("PS has the I2C bus (i2c_pl = 0)", r.get("PIN_STATE", "i2c_pl") == 0)
            rep.check("owner = engine: pin_owner_act = 1", c.take_pins())
            rep.check("engine has the I2C bus (i2c_pl = 1)", r.get("PIN_STATE", "i2c_pl") == 1)
            c.wait_att()
            rep.check("attenuator at ALL IN (31.5 dB) after the take", r.get("ATT_STAT", "levels") == ALL_IN,
                      f"ATT_STAT.levels = 0x{r.get('ATT_STAT', 'levels'):02X}")
            rep.check("engine drives LE high, CLK low when idle", (r.get("PIN_STATE", "le"), r.get("PIN_STATE", "clk")) == (1, 0),
                      f"le={r.get('PIN_STATE', 'le')} clk={r.get('PIN_STATE', 'clk')}")
            c.release_pins()
            rep.check("back to PS: pin_owner_act = 0", r.status()["pin_owner_act"] == 0)

            # pin_owner and start in one write: the pins are taken, the start is refused
            c.reset()
            c.upload([TableEntry(word=SAFE_WORDS[0], spi_en=True)])
            r.ctrl(pin_owner=1, start=1)
            time.sleep(0.01)
            s = r.status()
            rep.check("pin_owner + start in one write: start refused (err_table, done, not busy)",
                      bool(s["err_table"] and s["done"] and not s["busy"]), str(s))
            rep.check("... and the pins were taken", s["pin_owner_act"] == 1)
            c.reset()
            c.release_pins()

            # N_ENTRIES = 0 and too many, with the engine owning the pins
            c.take_pins()
            for label, n in (("N_ENTRIES = 0", 0), ("N_ENTRIES = depth + 1", (1 << r.get("CAPS", "table_aw")) + 1)):
                c.reset()
                r.wr("N_ENTRIES", n)
                r.ctrl(start=1)
                time.sleep(0.01)
                s = r.status()
                rep.check(f"{label}: start refused (err_table, done, not busy)",
                          bool(s["err_table"] and s["done"] and not s["busy"]), str(s))
        finally:
            c.reset()
            c.release_pins()


def stage_ctrl(c: Ctx) -> None:
    r, rep = c.r, c.rep
    c.reset()
    with Saved(r, ["N_AVG", "DET_CFG", "N_ENTRIES"]):
        try:
            c.take_pins()
            # abort: with source PUSH and no pushes the sweep waits in SAMPLE
            r.put("DET_CFG", "src", SRC_PUSH)
            r.wr("N_AVG", 1)
            c.upload(points(1, SAFE_WORDS, skip_lock=True))
            r.ctrl(start=1)
            t0, waiting = time.monotonic(), False
            while time.monotonic() - t0 < 3.0:
                if r.status()["wait_sample"]:
                    waiting = True
                    break
            rep.check("sweep waits for samples (busy, wait_sample)", waiting and r.status()["busy"] == 1)
            r.ctrl(abort=1)
            c.wait_done(2.0)
            s = r.status()
            rep.check("abort: done, aborted, not busy, IDLE", bool(s["done"] and s["aborted"] and not s["busy"] and s["state"] == 0),
                      str(s))
            rep.check("abort: no result stored, SWEEP_COUNT not incremented",
                      r.rd("POINT_COUNT") == 0 and r.rd("SWEEP_COUNT") == 0)
            c.reset()
            s = r.status()
            rep.check("soft_reset clears done / aborted / err flags", not (s["done"] or s["aborted"] or s["err_lock"] or s["err_table"]), str(s))

            # irq_ack and the interrupt
            r.put("DET_CFG", "src", SRC_TEST)
            before = irq_count() if c.real else None
            r.ctrl(irq_en=1)
            ok, _ = c.sweep(points(2, SAFE_WORDS, skip_lock=True))
            rep.check("sweep with irq_en finished", ok)
            if before is not None:
                time.sleep(0.05)
                after = irq_count()
                rep.check("interrupt count of the engine increased", after is not None and after > before,
                          f"{before} -> {after}")
            else:
                rep.skip("interrupt count: no uio / sadiy line in /proc/interrupts (overlay loaded?) or running on the model")
            r.ctrl(irq_ack=1)
            rep.check("irq_ack clears done", r.status()["done"] == 0)
            r.ctrl(irq_en=0)
        finally:
            c.release_pins()
            c.reset()


def stage_lock(c: Ctx) -> None:
    r, rep = c.r, c.rep
    c.reset()
    names = ["N_AVG", "DET_CFG", "T_MIN_US", "T_LOCK_STABLE_US", "T_LOCK_TIMEOUT_US", "T_SETTLE_US"]
    with Saved(r, names):
        try:
            if not rep.check("engine takes the pins", c.take_pins()):
                return
            r.put("DET_CFG", "src", SRC_TEST)
            r.wr("N_AVG", 1)
            r.wr("T_MIN_US", 20)
            r.wr("T_LOCK_STABLE_US", 50)
            r.wr("T_LOCK_TIMEOUT_US", 2000)
            r.wr("T_SETTLE_US", 20)
            ld = r.status()["ld_now"]
            rep.info(f"lock detect reads {ld} (STATUS.ld_now, PIN_STATE.ld = {r.get('PIN_STATE', 'ld')})")
            rep.la("LD, LE, CLK, DAT: one frame per point, then LD must stay high 50 us (or time out after 2 ms)")
            entries = points(2, SAFE_WORDS)                       # no skip_lock: waits for LD
            if not ld:
                ok, dt = c.sweep(entries)
                rep.check("LD low: sweep finishes after the timeouts", ok)
                s = r.status()
                rep.check("LD low: err_lock set", bool(s["err_lock"]), str(s))
                rep.check("LD low: FIRST_ERR_INDEX = 0, 2 points stored", r.rd("FIRST_ERR_INDEX") == 0 and r.rd("POINT_COUNT") == 2)
                res = c.results(2)
                rep.check("LD low: both results flagged unlocked (bit 31)", all(w >> 31 for w in res),
                          ", ".join(f"0x{w:08X}" for w in res))
                if c.real:
                    rep.check("LD low: took at least 2 x the timeout", dt >= 0.9 * 2 * 2e-3, f"{dt * 1e3:.2f} ms")
                r.ctrl(stop_on_err=1)
                ok, _ = c.sweep(entries)
                s = r.status()
                rep.check("stop_on_err: sweep ends at the first timeout (done, err_lock, nothing stored)",
                          bool(ok and s["err_lock"] and r.rd("POINT_COUNT") == 0 and r.rd("ENTRY_INDEX") == 0), str(s))
                r.ctrl(stop_on_err=0)
            else:
                ok, dt = c.sweep(entries)
                rep.check("LD high: sweep finished", ok)
                s = r.status()
                rep.check("LD high: no err_lock, 2 points", not s["err_lock"] and r.rd("POINT_COUNT") == 2, str(s))
                res = c.results(2)
                rep.check("LD high: no result flagged unlocked", not any(w >> 31 for w in res))
                if c.real:
                    rep.info(f"LD high: {dt / 2 * 1e6:.0f} us per point (waits 20 + 50 + 20 us, plus Python polling)")
                rep.info("to test the timeout path, make LD low (ADF4351 CE low or unplugged) and run this stage again")
        finally:
            c.release_pins()
            c.reset()


def stage_if(c: Ctx) -> None:
    import math

    from sadiy_ebaz import ifpath

    r, rep = c.r, c.rep
    if r.rd("VERSION") < 0x00010002 or "IF_CIC" not in REGS:
        rep.skip("this bitstream has no IF path (register map before 1.2)")
        return
    n, tones, div = 1024, ((100, 16000.0), (260, 1600.0)), max(1, c.args.gen_div)
    cic_r, skip, n_avg, bin0, dbin, n_pts = 16, 4, 8, 40, 5, 56
    shift = ifpath.shift_for(cic_r)
    pat = ifpath.make_pattern(n, tones, noise_rms=20.0, seed=7)
    inc0, step = ifpath.inc_for(bin0 / n, 1.0), ifpath.inc_for(dbin / n, 1.0)
    f = {name: REGS[reg].fields[name] for reg, name in (("GEN_CFG", "enable"), ("GEN_CFG", "sync"),
                                                        ("GEN_CFG", "len_m1"), ("GEN_CFG", "div"))}
    c.reset()
    with Saved(r, ["N_AVG", "DET_CFG", "T_MIN_US", "T_SETTLE_US", "GEN_CFG", "IF_NCO", "IF_NCO_STEP", "IF_CIC"]):
        try:
            r.wr("GEN_CFG", 0)
            r.wr("GEN_ADDR", 0)
            for v in pat:
                r.wr("GEN_DATA", v & 0xFFFF)
            rep.check(f"pattern of {n} samples written (GEN_ADDR wrapped to {n & 0xFFF})", r.rd("GEN_ADDR") == n & 0xFFF)
            r.wr("GEN_CFG", f["enable"].put(1) | f["sync"].put(1) | f["len_m1"].put(n - 1) | f["div"].put(div))
            r.wr("DET_CFG", REGS["DET_CFG"].fields["mode"].put(1) | REGS["DET_CFG"].fields["stream"].put(1))
            r.wr("IF_NCO", inc0)
            r.wr("IF_NCO_STEP", step)
            cic = REGS["IF_CIC"].fields
            r.wr("IF_CIC", cic["r"].put(cic_r) | cic["shift"].put(shift) | cic["skip"].put(skip))
            r.wr("N_AVG", n_avg)
            r.wr("T_MIN_US", 5)
            r.wr("T_SETTLE_US", 5)
            if not rep.check("engine takes the pins", c.take_pins()):
                return
            fs = 100e6 / div
            rep.info(f"generator: {fs / 1e6:.2f} MSPS, tones at bins {tones[0][0]} and {tones[1][0]} of {n} "
                     f"({tones[0][0] * fs / n / 1e3:.1f} kHz, {tones[1][0] * fs / n / 1e3:.1f} kHz, second 20 dB lower); "
                     f"CIC R = {cic_r} (RBW about {fs / cic_r / 1e3:.0f} kHz), {n_pts} points of {dbin} bins")
            ok, dt = c.sweep([TableEntry(word=0, measure=True, skip_lock=True)] * n_pts, timeout=20.0)
            if not rep.check(f"IF sweep of {n_pts} points finished", ok):
                r.ctrl(abort=1)
                return
            got = c.results(n_pts)
            want = [ifpath.if_power_ref(pat, (inc0 + k * step) & 0xFFFFFFFF, cic_r, shift, skip, n_avg)
                    for k in range(n_pts)]
            wantw = [w | (int(o) << ifpath.OVR_BIT) for w, o in want]
            bad = [k for k in range(n_pts) if got[k] != wantw[k]]
            rep.check("every result word equals the Python reference (bit-exact DSP chain)", not bad,
                      "" if not bad else f"{len(bad)} differ, first at point {bad[0]}: 0x{got[bad[0]]:08X}, "
                                         f"reference 0x{wantw[bad[0]]:08X}")
            db = [10 * math.log10(max(1, ifpath.decode(w)[0]) / n_avg) for w in got]
            k1, k2 = (tones[0][0] - bin0) // dbin, (tones[1][0] - bin0) // dbin
            peak = max(range(n_pts), key=lambda k: db[k])
            rep.check(f"strongest point is the first tone (point {k1})", peak == k1, f"point {peak}")
            ref = 10 * math.log10(ifpath.tone_power(tones[0][1], cic_r, shift))
            rep.check("level of the first tone as calculated (within 0.2 dB)", abs(db[k1] - ref) < 0.2,
                      f"{db[k1]:.2f} dB, expected {ref:.2f} dB")
            rep.check("second tone 20 dB below the first (within 1 dB)", abs((db[k1] - db[k2]) - 20.0) < 1.0,
                      f"{db[k1] - db[k2]:.2f} dB")
            floor = sorted(db)[n_pts // 4]
            rep.info(f"first tone {db[k1]:.1f} dB, second {db[k2]:.1f} dB, lower quartile of the trace {floor:.1f} dB "
                     f"(dynamic range shown: {db[k1] - floor:.0f} dB)")
            rep.check("no over-range flag", not any(ifpath.decode(w)[1] for w in got))
            if c.real:
                per = (skip + n_avg) * cic_r * div * 10e-9
                rep.info(f"{dt / n_pts * 1e6:.0f} us per point incl. Python polling (filter time alone {per * 1e6:.1f} us)")
        finally:
            r.wr("GEN_CFG", 0)
            c.release_pins()
            c.reset()


def stage_fe(c: Ctx) -> None:
    """ADC front end (register map 1.3): clock, capture, tie-off, traffic generator and the IF path behind them.
    Needs no ADC and no pins: the data lines are the tie-off or the generator. The pins source is only reported."""
    from sadiy_ebaz import ifpath

    r, rep = c.r, c.rep
    if r.rd("VERSION") < 0x00010003 or "FE_CFG" not in REGS:
        rep.skip("this bitstream has no ADC front end (register map before 1.3)")
        return
    fe = REGS["FE_CFG"].fields

    def cfg(enable=1, src=0, tg_mode=0, twos=0, div=2, phase=1):
        r.wr("FE_CFG", fe["enable"].put(enable) | fe["src"].put(src) | fe["tg_mode"].put(tg_mode)
             | fe["twos"].put(twos) | fe["div"].put(div) | fe["phase"].put(phase))

    def stat(n=1):
        out = []
        for _ in range(n):
            w = r.rd("FE_STAT")
            f = REGS["FE_STAT"].fields
            out.append({k: f[k].get(w) for k in f})
        return out

    c.reset()
    w0 = r.rd("FE_CFG")                          # entry value; restored at exit with the clock off (a clock left on stays on)
    with Saved(r, ["FE_TIE", "FE_TG_INC", "DET_CFG", "N_AVG", "T_MIN_US", "T_SETTLE_US", "IF_NCO",
                   "IF_NCO_STEP", "IF_CIC"]):
        try:
            rep.info(f"FE_CFG at reset 0x{r.rd('FE_CFG'):08X} (expected 0x00010200: off, 50 MS/s, phase 1), "
                     f"FE_TG_INC 0x{r.rd('FE_TG_INC'):08X} (10.7 MHz at 50 MS/s)")
            # The counter keeps its last value while the front end is off (only reset and the clear bit zero it),
            # so after an earlier run it is not 0: clear it first, then it must stay 0 with the front end off.
            r.wr("FE_CFG", r.rd("FE_CFG") | 1 << fe["clear"].lsb)
            rep.check("front end off at reset (clock pin low, no samples counted)",
                      r.rd("FE_CFG") == 0x10200 and all(x["count"] == 0 for x in stat(3)))
            # ---- tie-off
            r.wr("FE_TIE", 0x123)
            cfg(src=0)
            s = stat(4)
            rep.check("tie-off: last code is FE_TIE.code", all(x["last_code"] == 0x123 for x in s[1:]),
                      f"{[hex(x['last_code']) for x in s]}")
            rep.check("tie-off: sample counter advances (clock runs, capture works)",
                      len({x["count"] for x in s}) > 1, f"counts {[x['count'] for x in s]}")
            r.wr("FE_TIE", 0x1_0123)
            time.sleep(0.001)
            s = stat(2)
            rep.check("tie-off OTR reaches last_otr and the sticky otr_seen", s[-1]["last_otr"] == 1 and s[-1]["otr_seen"] == 1)
            r.wr("FE_TIE", 0x123)
            r.wr("FE_CFG", r.rd("FE_CFG") | fe["clear"].put(1))
            time.sleep(0.001)
            s = stat(2)
            rep.check("clear drops otr_seen and the counter restarts", s[0]["otr_seen"] == 0 and s[0]["last_otr"] == 0,
                      f"{s[0]}")
            # ---- traffic generator
            cfg(src=1, tg_mode=0)
            s = stat(20)
            codes = [x["last_code"] for x in s]
            rep.check("ramp generator: codes change from read to read", len(set(codes)) > 10, f"{codes[:8]}")
            cfg(src=1, tg_mode=1)
            s = stat(40)
            rep.check("walking one: every code has exactly one bit set",
                      all(bin(x["last_code"]).count("1") == 1 for x in s[2:]), f"{[hex(x['last_code']) for x in s[2:10]]}")
            seen = {x["last_code"] for x in s}
            rep.check("walking one: several different data lines seen (no line stuck)", len(seen) >= 4, f"{sorted(seen)}")
            cfg(src=1, tg_mode=3)
            r.wr("FE_TIE", 0x5A5)
            time.sleep(0.001)
            rep.check("constant generator mode shows FE_TIE.code", stat(2)[-1]["last_code"] == 0x5A5)
            # ---- clock off: the counter stops
            cfg(enable=0)
            a, b = stat(2)
            rep.check("front end off: counter stops", a["count"] == b["count"])
            # ---- pins: reported only
            cfg(src=2)
            s = stat(3)[-1]
            rep.info(f"pins source: last code 0x{s['last_code']:03X}, OTR {s['last_otr']} (0x800 / 0 when the build has no ADC "
                     f"pads or no module is wired)")
            # ---- IF path behind the front end
            cic = REGS["IF_CIC"].fields
            det = REGS["DET_CFG"].fields
            if not rep.check("engine takes the pins", c.take_pins()):
                return
            r.wr("T_MIN_US", 5)
            r.wr("T_SETTLE_US", 5)
            r.wr("DET_CFG", det["mode"].put(1) | det["src"].put(2))
            r.wr("IF_NCO_STEP", 0)
            r.wr("N_AVG", 1)
            entries = [TableEntry(word=0, measure=True, skip_lock=True)]
            r.wr("FE_TIE", 0xC00)
            cfg(src=0)
            r.wr("IF_NCO", 0)
            r.wr("IF_CIC", cic["r"].put(4) | cic["shift"].put(5) | cic["skip"].put(4))
            ok, _ = c.sweep(entries, timeout=5.0)
            if not rep.check("IF sweep on the tie-off stream finished", ok):
                r.ctrl(abort=1)
                return
            want, _ = ifpath.if_power_ref([16384], 0, 4, 5, 4, 1)
            got = c.results(1)[0]
            rep.check("tie-off stream: result word equals the Python reference (bit-exact)", got & 0x0FFFFFFF == want,
                      f"0x{got:08X}, reference 0x{want:08X}")
            r.wr("FE_TIE", 0x1_0C00)
            ok, _ = c.sweep(entries, timeout=5.0)
            got = c.results(1)[0] if ok else 0
            rep.check("OTR of the front end reaches the result word (bit 30)", ok and got >> ifpath.OVR_BIT & 1 == 1)
            r.wr("FE_TIE", 0x800)
            cfg(src=1, tg_mode=2)
            inc = r.rd("FE_TG_INC")
            r.wr("IF_NCO", inc)
            r.wr("IF_CIC", cic["r"].put(64) | cic["shift"].put(16) | cic["skip"].put(4))
            ok, _ = c.sweep(entries, timeout=5.0)
            on = c.results(1)[0] if ok else 0
            r.wr("IF_NCO", (inc + (1 << 27)) & 0xFFFFFFFF)
            ok2, _ = c.sweep(entries, timeout=5.0)
            off = c.results(1)[0] if ok2 else 0
            e_on, e_off = on >> 22 & 0x3F, off >> 22 & 0x3F
            rep.check("tone generator at the NCO frequency: strong, no over-range (exponent 9..11)",
                      ok and 9 <= e_on <= 11 and not on >> ifpath.OVR_BIT & 1, f"word 0x{on:08X}")
            rep.check("tone two filter nulls (fs / R) away: at least 8 powers of two lower",
                      ok2 and e_off <= e_on - 8, f"exponents {e_on} and {e_off}")
        finally:
            r.wr("FE_CFG", w0 & ~fe["enable"].put(1))
            c.release_pins()
            c.reset()


def stage_adc(c: Ctx) -> None:
    """The AD9226 module on the pins (FE_CFG.src = 2; needs the SADIY_ADC_PADS=1 bitstream and the module on DATA2).
    Part A reads FE_STAT only: no pin ownership, so no I2C traffic. Part B (only with --tone-hz) takes the pins, which makes
    the engine write the PE4302 byte to the PCF8574 once (NACKed when no expander is wired), and measures a tone
    through the IF path at every capture phase."""
    import math
    from sadiy_ebaz import ifpath

    r, rep, a = c.r, c.rep, c.args
    if r.rd("VERSION") < 0x00010003 or "FE_CFG" not in REGS:
        rep.skip("this bitstream has no ADC front end (register map before 1.3)")
        return
    fe, st = REGS["FE_CFG"].fields, REGS["FE_STAT"].fields
    div = max(2, a.adc_div)
    fs = 100e6 / div
    phase = min(max(a.adc_phase, 0), div - 1)

    def cfg(enable=1, src=2, ph=None):
        r.wr("FE_CFG", fe["enable"].put(enable) | fe["src"].put(src) | fe["div"].put(div)
             | fe["phase"].put(phase if ph is None else ph))

    def stat() -> Dict[str, int]:
        w = r.rd("FE_STAT")
        return {k: st[k].get(w) for k in st}

    owned = False
    c.reset()                                   # soft reset does not touch FE_CFG: a clock left on by an earlier run stays on
    w0 = r.rd("FE_CFG")
    n0 = [stat()["count"] for _ in range(2)]
    rep.info(f"FE_CFG at entry 0x{w0:08X}: adc_clk " + ("ON (enable = 1: left running by an earlier run? the pad then averages about 1.6 V on a DMM)"
             if w0 & 1 else "off (pad driven low)") + (f"; sample counter {n0[0]} -> {n0[1]}" if w0 & 1 else ""))
    with Saved(r, ["FE_TIE", "DET_CFG", "N_AVG", "T_MIN_US", "T_SETTLE_US", "IF_NCO", "IF_NCO_STEP", "IF_CIC"]):
        try:
            rep.info(f"ADC clock {fs / 1e6:.3g} MS/s (div {div}), capture phase {phase}; module input: a signal, not an open input")
            # ---- part A: the data lines
            cfg(ph=phase)
            r.wr("FE_CFG", r.rd("FE_CFG") | fe["clear"].put(1))
            s1 = stat()
            time.sleep(0.001)
            s2 = stat()
            rep.check("ADC clock runs: the sample counter advances", s1["count"] != s2["count"],
                      f"counts {s1['count']}, {s2['count']}")
            from collections import Counter
            hist, otr = Counter(), 0
            ones = [0] * 12
            c0 = stat()["count"]
            t0 = time.monotonic()
            if a.adc_hold > 0:
                rep.info(f"HOLD: adc_clk runs for {a.adc_hold:g} s with FE_CFG.src = 2: probe it now (module header, next to D0; "
                         f"adapter DATA2-5)")
            n = 0
            while True:
                s = stat()
                x = s["last_code"]
                hist[x] += 1
                otr |= s["last_otr"] | s["otr_seen"]
                n += 1
                for b in range(12):
                    ones[b] += x >> b & 1
                if a.adc_hold > 0:
                    if time.monotonic() - t0 >= a.adc_hold or n >= 4_000_000:
                        break
                elif n >= max(16, a.adc_reads):
                    break
            dt = time.monotonic() - t0
            c1 = stat()["count"]
            # The counter is the fabric's own: it proves that the clock generator ran during the reads (en = 1, div, phase),
            # not that the adc_clk pad toggles (DATA2-5, the scope shows that).
            rep.check("ADC clock ran while the codes were read (sample counter advanced over the reads)",
                      (c1 - c0) & 0xFFFF != 0, f"count {c0} -> {c1} (mod 65536), {n} reads in {dt:.2f} s")
            lo, hi = min(hist), max(hist)
            mean = sum(k * v for k, v in hist.items()) / n
            std = math.sqrt(sum(v * (k - mean) ** 2 for k, v in hist.items()) / n)
            seen1 = seen0 = 0
            for k in hist:
                seen1 |= k
                seen0 |= ~k & 0xFFF
            toggle = seen1 & seen0
            span = hi - lo
            rep.info(f"{n} reads: min 0x{lo:03X} max 0x{hi:03X} mean {mean:.1f} rms {std:.1f} codes, span {span}, "
                     f"toggling bits 0x{toggle:03X}, OTR {'seen' if otr else 'never'}; {len(hist)} distinct codes")
            for b in range(11, -1, -1):
                tag = "constant 1" if ones[b] == n else "constant 0" if ones[b] == 0 else "toggles"
                rep.info(f"D{b:<2} (adc_d[{b}]): min {int(ones[b] == n)} max {int(ones[b] > 0)}, {100.0 * ones[b] / n:5.1f} % ones, {tag}")
            bins = [0] * 16
            for k, v in hist.items():
                bins[k >> 8] += v
            top = max(bins)
            rep.info("code histogram (16 bins of 256 codes, empty bins left out):")
            for k, v in enumerate(bins):
                if v:
                    rep.info(f"  0x{k * 256:03X}..0x{k * 256 + 255:03X} {'#' * max(1, round(40 * v / top))} {v}")
            common = hist.most_common(5)
            rep.info("most common codes: " + ", ".join(f"0x{k:03X} x{v}" for k, v in common))
            if not rep.check("data lines change (module powered and wired, input not open)", span > 0,
                             f"constant code 0x{lo:03X}: " + ("the no-pads fallback (0x800, OTR 0): no pads in this bitstream or no module on DATA2"
                             if lo == 0x800 and not otr else
                             "input saturated or open, module not clocked or not powered, or the lines are stuck: look at adc_clk (DATA2-5) and D0..D11 with the scope")):
                return
            rep.info(f"offset: mean {mean:.0f} against mid scale 2048 ({mean - 2048:+.0f} codes; the module is offset binary)")
            if span >= a.min_span:
                k = max(0, span.bit_length() - 2)
                need = (1 << k) - 1
                rep.check(f"no stuck data line: bits 0..{k - 1} all toggle", toggle & need == need,
                          f"toggling 0x{toggle:03X}, missing 0x{need & ~toggle:03X}" if toggle & need != need else "")
            else:
                rep.info(f"span {span} < --min-span {a.min_span}: stuck-line check skipped (apply a larger signal)")
            rep.check("OTR clear while the signal is well inside the range", not otr or span >= 3800,
                      f"OTR set with a span of {span} codes: OTR line wrong or floating?" if otr and span < 3800 else "")
            # ---- part B: a tone through the IF path, every capture phase
            if not a.tone_hz:
                rep.info("capture phase scan skipped: apply a tone below fs/2 (module input) and run with --tone-hz <Hz>")
                return
            if not 0 < a.tone_hz < fs / 2:
                rep.check(f"--tone-hz {a.tone_hz:g} below fs/2 = {fs / 2e6:g} MHz", False)
                return
            rep.info("taking the pins: the engine writes the PE4302 byte to the PCF8574 once (NACK when none is wired)")
            owned = c.take_pins()
            if not rep.check("engine takes the pins", owned):
                return
            cic, det = REGS["IF_CIC"].fields, REGS["DET_CFG"].fields
            rr = 64
            r.wr("T_MIN_US", 5)
            r.wr("T_SETTLE_US", 5)
            r.wr("DET_CFG", det["mode"].put(1) | det["src"].put(2))
            r.wr("IF_NCO_STEP", 0)
            r.wr("N_AVG", 4)
            r.wr("IF_CIC", cic["r"].put(rr) | cic["shift"].put(ifpath.shift_for(rr)) | cic["skip"].put(4))
            inc = ifpath.inc_for(a.tone_hz, fs)
            off = (inc + (1 << 27)) & 0xFFFFFFFF                       # two filter nulls (fs / 32) away
            entries = [TableEntry(word=0, measure=True, skip_lock=True)]

            def power(nco: int):
                r.wr("IF_NCO", nco)
                ok, _ = c.sweep(entries, timeout=5.0)
                if not ok:
                    r.ctrl(abort=1)
                    return None
                word = c.results(1)[0]
                p, ovr, _unlocked = ifpath.decode(word)
                return 10 * math.log10(max(p, 1)), ovr

            rows = []
            for ph in range(div):
                cfg(ph=ph)
                on, nul = power(inc), power(off)
                if on is None or nul is None:
                    rep.check(f"IF sweep at capture phase {ph} finished", False)
                    return
                rows.append((ph, on[0], nul[0], on[1] or nul[1]))
                rep.info(f"phase {ph}: tone {on[0]:.1f} dB, null {nul[0]:.1f} dB, ratio {on[0] - nul[0]:.1f} dB"
                         + ("  OVER-RANGE" if on[1] else ""))
            good = [x for x in rows if not x[3]] or rows
            best = max(good, key=lambda x: x[1] - x[2])
            rep.check(f"tone at {a.tone_hz / 1e6:g} MHz reaches the IF path (best phase {best[0]}: tone at least 20 dB above the null)",
                      best[1] - best[2] >= 20.0, f"{best[1] - best[2]:.1f} dB")
            rep.check("no over-range at the best phase (otherwise lower the input level)", not best[3])
            ref = next(x for x in rows if x[0] == min(phase, div - 1))
            rep.info(f"best capture phase {best[0]} (tone/null {best[1] - best[2]:.1f} dB); the one in use, {ref[0]}, gives "
                     f"{ref[1] - ref[2]:.1f} dB. Set FE_CFG.phase to the best one, away from the module's output transition.")
        finally:
            r.wr("FE_CFG", w0 & ~fe["enable"].put(1))           # the entry configuration, but the clock off whatever it was
            rep.info("FE_CFG.enable cleared at exit: adc_clk pad driven low")
            if owned:
                c.release_pins()
            c.reset()


def stage_ce(c: Ctx) -> None:
    r, rep = c.r, c.rep
    if "ADF_PINS" not in REGS or r.rd("VERSION") < 0x00010001:
        rep.skip("this bitstream has no ADF_PINS register (register map 1.0)")
        return
    c.reset()
    rep.info("CE goes low for a moment: the ADF4351 powers down and loses lock. If CE is jumpered high on the "
             "adapter the pin cannot follow (read-back stays 1): remove the jumper to control CE.")
    try:
        r.wr("ADF_PINS", 1)
        c.take_pins()
        rep.check("ADF_PINS.ce = 1: pin high", r.get("PIN_STATE", "ce") == 1)
        r.wr("ADF_PINS", 0)
        time.sleep(0.01)
        rep.check("ADF_PINS.ce = 0: pin low", r.get("PIN_STATE", "ce") == 0)
        rep.info(f"lock detect with CE low: {r.status()['ld_now']}")
        r.wr("ADF_PINS", 1)
        time.sleep(0.01)
        rep.check("ADF_PINS.ce = 1 again: pin high", r.get("PIN_STATE", "ce") == 1)
    finally:
        r.wr("ADF_PINS", 1)
        c.release_pins()
        c.reset()


def stage_spi(c: Ctx) -> None:
    r, rep = c.r, c.rep
    divs = [int(x) for x in c.args.div.split(",")]
    words = [int(x, 0) for x in c.args.words.split(",")] if c.args.words else SAFE_WORDS
    rep.info("words: " + ", ".join(f"0x{w:08X}" for w in words) + "; first word MSB first = " + format(words[0], "032b"))
    c.reset()
    with Saved(r, ["SPI_DIV"]):
        try:
            if not rep.check("engine takes the pins", c.take_pins()):
                return
            for div in divs:
                r.wr("SPI_DIV", div)
                eff = max(div, 2)
                f_mhz = 100.0 / (2 * eff)
                c.pause(f"SPI_DIV = {div}: arm the LA (trigger on LE or CLK), sample >= 100 MHz")
                for _ in range(c.args.repeat):
                    ok, _ = c.sweep([TableEntry(word=w, spi_en=True) for w in words])
                    s = r.status()
                    rep.check(f"SPI_DIV {div}: {len(words)} words sent, sweep finished",
                              bool(ok and r.rd("ENTRY_INDEX") == len(words) and r.rd("POINT_COUNT") == 0), str(s))
                    time.sleep(0.002)
                rep.la(f"SPI_DIV {div}: CLK = {f_mhz:.2f} MHz (period {2 * eff * 10} ns), word = 32 clocks = "
                       f"{32 * 2 * eff * 10 / 1000:.2f} us; DAT stable at the rising CLK edge, MSB first; "
                       "LE low during the whole word, one LE pulse after the last clock (>= 20 ns, datasheet)")
        finally:
            c.release_pins()
            c.reset()


def stage_att(c: Ctx) -> None:
    """PE4302 through the PCF8574 (register map 2.0)."""
    r, rep = c.r, c.rep
    if r.rd("VERSION") >> 16 < 2 or "ATT_I2C" not in REGS:
        rep.skip("this bitstream drives the PE4302 pins directly (register map 1.x): no PCF8574")
        return
    levels = [int(x, 0) for x in c.args.att_levels.split(",")]
    c.find_att()
    c.reset()
    try:
        addr, p3, p7 = r.get("ATT_I2C", "addr"), r.get("ATT_I2C", "p3"), r.get("ATT_I2C", "p7")
        div = max(4, r.get("ATT_I2C_DIV", "div"))
        active_high = r.get("PE4302", "active_high")
        pb = lambda v: port_byte(v, p3, p7)  # noqa: E731
        rep.info(f"PCF8574 at 0x{addr:02X}, P3 (backlight) = {p3}, P7 = {p7}, I2C {100e3 / (4 * div):.0f} kHz; "
                 f"P0..P2 = V1..V3, P4..P6 = V4..V6; active_high = {active_high}")
        rep.check("PS has the I2C bus before (i2c_pl = 0)", r.get("PIN_STATE", "i2c_pl") == 0)
        rep.check("bus idle: SCL and SDA high", (r.get("PIN_STATE", "scl"), r.get("PIN_STATE", "sda")) == (1, 1),
                  f"scl={r.get('PIN_STATE', 'scl')} sda={r.get('PIN_STATE', 'sda')} (pull-ups? level shifter powered on both sides?)")
        count0 = r.get("ATT_STAT", "count")
        rep.la(f"i2c_scl / i2c_sda: taking the pins sends S {addr << 1:02X} {pb(ALL_IN):02X} P")
        if not rep.check("engine takes the pins and the bus", c.take_pins()):
            return
        rep.check("attenuator transaction finished", c.wait_att())
        rep.check("the engine has the I2C bus (i2c_pl = 1)", r.get("PIN_STATE", "i2c_pl") == 1)
        rep.check("taking the pins sent one transaction", (r.get("ATT_STAT", "count") - count0) & 0xFF == 1,
                  f"ATT_STAT.count {count0} -> {r.get('ATT_STAT', 'count')}")
        nack = r.get("ATT_STAT", "err_nack")
        rep.check(f"the PCF8574 answers at 0x{addr:02X} (no err_nack)", nack == 0,
                  "no answer: SDA / SCL wiring and level shifter, supplies, A0..A2 (--att-address; a PCF8574A is 0x38..0x3F), pull-ups"
                  if nack else "")
        cur = ALL_IN
        for new in levels + [ALL_IN]:
            make = (cur | new) if active_high else (cur & new)
            ok, _ = c.sweep([TableEntry(word=0, att=new, att_en=True)])
            c.wait_att()
            lv, byte, nack = r.get("ATT_STAT", "levels"), r.get("ATT_STAT", "byte"), r.get("ATT_STAT", "err_nack")
            rep.check(f"0x{cur:02X} -> 0x{new:02X}: done, ATT_STAT.levels = 0x{new:02X}, byte 0x{pb(new):02X}, ACK",
                      ok and lv == new and byte == pb(new) and not nack,
                      f"levels 0x{lv:02X}, byte 0x{byte:02X}, err_nack {nack}")
            if make != new:
                rep.la(f"0x{cur:02X} -> 0x{new:02X}: S {addr << 1:02X} {pb(make):02X} {pb(new):02X} P "
                       "(make state held one byte, attenuation never below the lower of old and new)")
            else:
                rep.la(f"0x{cur:02X} -> 0x{new:02X}: S {addr << 1:02X} {pb(new):02X} P (stages only switched in)")
            cur = new
    finally:
        c.release_pins()
        c.reset()
    rep.check("I2C bus back with the PS (i2c_pl = 0)", r.get("PIN_STATE", "i2c_pl") == 0)


STAGES = {"version": stage_version, "ident": stage_ident, "regs": stage_regs, "gen": stage_gen, "push": stage_push, "owner": stage_owner,
          "ctrl": stage_ctrl, "lock": stage_lock, "if": stage_if, "fe": stage_fe, "adc": stage_adc, "ce": stage_ce,
          "spi": stage_spi,
          "att": stage_att}


# ------------------------------------------------------------------------------------------------ main
def _banner() -> None:
    """Which copy of the software this is, and which register map file it reads (a stale package is the usual surprise)."""
    try:
        from sadiy import buildinfo
        what = buildinfo.describe()
    except ImportError:
        what = "sadiy build unknown"
    try:
        from sadiy_ebaz import regmap_toml
        path = os.environ.get("SADIY_REGMAP_TOML") or regmap_toml.DEFAULT_PATH
        v = regmap_toml.map_version(path)
        what += f"; regmap.toml {v >> 16}.{v & 0xFFFF} ({path})"
    except (ImportError, OSError, KeyError):
        pass
    print(f"pl_bringup: {what}")


def make_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0],
                                epilog="Stages: " + " ".join(STAGES) + "; 'auto' = " + " ".join(AUTO)
                                + "; 'la' = " + " ".join(LA_STAGES) + "; 'all' = everything.")
    p.add_argument("stages", nargs="*", help="stages to run (default: auto)")
    p.add_argument("--base", type=lambda x: int(x, 0), default=DEFAULT_BASE, help="register base address (0x43C00000)")
    p.add_argument("--model", action="store_true", help="run against the PlModel (no board)")
    p.add_argument("--points", type=int, default=16, help="points in the gen stage (16)")
    p.add_argument("--div", default="2,3,5,10", help="SPI_DIV values of the spi stage (2,3,5,10)")
    p.add_argument("--words", default="", help="SPI words of the spi stage, comma separated (control bits 111 set)")
    p.add_argument("--repeat", type=int, default=3, help="repetitions per SPI_DIV in the spi stage (3)")
    p.add_argument("--att-address", type=lambda x: int(x, 0), default=None,
                   help="PCF8574 address (default: [attenuator] pcf8574_address of the config; \"auto\" searches)")
    p.add_argument("--att-levels", default="0x00,0x20,0x01,0x1F", help="PE4302 level sequence of the att stage")
    p.add_argument("--gen-div", type=int, default=4, help="clocks per generator sample in the if stage (4 = 25 MSPS)")
    p.add_argument("--adc-div", type=int, default=2, help="FE_CFG.div of the adc stage (2 = 50 MS/s; a larger div gives more capture phases)")
    p.add_argument("--adc-phase", type=int, default=1, help="FE_CFG.phase of the adc stage's data check (1 = reset value)")
    p.add_argument("--adc-reads", type=int, default=4000, help="FE_STAT reads of the adc stage (4000)")
    p.add_argument("--adc-hold", type=float, default=0.0, help="adc stage: read for this many seconds instead of --adc-reads, so adc_clk can be probed (0 = off)")
    p.add_argument("--min-span", type=int, default=64, help="smallest code span for the adc stage's stuck-line check (64)")
    p.add_argument("--tone-hz", type=float, default=0.0, help="frequency of the tone at the module input: adc stage measures it per capture phase")
    p.add_argument("--no-prompt", action="store_true", help="do not wait for Enter before the LA captures")
    return p


def run(argv: Optional[Sequence[str]] = None, model=None) -> int:
    args = make_parser().parse_args(argv)
    _banner()
    names: List[str] = []
    for s in args.stages or ["auto"]:
        names += AUTO if s == "auto" else LA_STAGES if s == "la" else AUTO + LA_STAGES if s == "all" else [s]
    bad = [n for n in names if n not in STAGES]
    if bad:
        print("unknown stage:", ", ".join(bad))
        return 2
    if "ident" not in names:
        names.insert(0, "ident")                      # always: nothing else makes sense without it
    if args.model and model is None:
        from sadiy_ebaz.ebaz_pl_model import PlModel
        model = PlModel()
        model.pcf_address = configured_att_addresses(args.att_address)[0]
        model.lock_model = lambda idx, word, m=model: bool(m.ld_now)
    if model is not None:
        regs = Regs(model.read, model.write)
        close = lambda: None  # noqa: E731
    else:
        from sadiy_ebaz.devmem import DevMemRegs
        dm = DevMemRegs(args.base)
        regs, close = Regs(dm.read, dm.write), dm.close
    rep = Report()
    ctx = Ctx(regs, rep, args, model)
    try:
        for n in names:
            print(f"== {n}")
            STAGES[n](ctx)
    except SystemExit as e:
        return int(e.code or 0)
    finally:
        if ctx.core_ok:
            try:
                ctx.release_pins()
            except Exception:
                pass
        close()
    print(f"\n{rep.passed} passed, {rep.failed} failed, {rep.skipped} skipped")
    return 1 if rep.failed else 0


if __name__ == "__main__":
    sys.exit(run())
