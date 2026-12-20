#!/usr/bin/env python3
"""RF input -> ADC (ngspice, rf_chain.cir) -> PL sweep engine (Verilator, tb_chain.sv) -> the level sweepd would report.

    python hw/sim/run_chain.py              # both simulations
    python hw/sim/run_chain.py --no-spice   # reuse out/adc_* of the last ngspice run
    python hw/sim/run_chain.py --vcd        # also out/tb_chain_<case>.vcd for GTKWave

The signal only goes one way (nothing in the engine changes the analog circuit during a measurement), so running the
two simulators one after the other gives the same result as a lock-step co-simulation.
The register writes come from the real `IfSweep` / `RegOffload` of sadiy_ebaz, recorded against its PL model, and the
result word is turned into dBm by the same code, so the last column is what the GUI would show.
"""
from __future__ import annotations

import argparse
import logging
import re
import subprocess
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
OUT = HERE / "out"
RTL = REPO / "zynq-ebaz" / "rtl"
sys.path[:0] = [str(REPO / "src"), str(REPO / "zynq-ebaz" / "sw")]

from sadiy_ebaz import ifpath                                   # noqa: E402
from sadiy_ebaz.ebaz_pl_model import PlModel                    # noqa: E402
from sadiy_ebaz.offload_sweep import IfSweep                    # noqa: E402
from sadiy_ebaz.platform import TableEntry                      # noqa: E402
from sadiy_ebaz.reg_offload import RegOffload                   # noqa: E402

CASES = (("100e6", "wanted, RF 100 MHz"), ("121.4e6", "image, RF 121.4 MHz"), ("71.4e6", "alias ghost, RF 71.4 MHz"))
FS_HZ, IF_HZ = 50e6, 10.7e6
FULL_SCALE_V = 5.0              # AD9226 module input, 10 Vpp (listing)
FULL_SCALE_DBM = 24.0           # [ad9226] full_scale_dbm
CHAIN_GAIN_DB = 8.0             # [ad9226] chain_gain_db
NOISE_LSB = 0.6                 # rms noise of the converter, also dithers the quantisation (assumed)
DT = 0.1e-9                     # time step of the ngspice output
RF_DBM = -20.0                  # .param prf of rf_chain.cir


def run(cmd: list, **kw) -> str:
    p = subprocess.run(cmd, cwd=HERE, capture_output=True, text=True, **kw)
    if p.returncode:
        sys.exit(f"{cmd[0]} failed:\n{p.stdout[-3000:]}\n{p.stderr[-3000:]}")
    return p.stdout + p.stderr


def adc_codes(name: str) -> np.ndarray:
    """The ngspice waveform at the module input -> {otr, code} at FS_HZ, offset binary."""
    v = np.loadtxt(OUT / f"adc_{name}", usecols=1)
    step = round(1.0 / FS_HZ / DT)
    v = v[:100_000:step]                                        # exactly 10 us: whole periods of every tone
    x = v / FULL_SCALE_V * 2048.0 + 2048.0 + np.random.default_rng(1).normal(0.0, NOISE_LSB, v.size)
    code = np.round(x).astype(int)
    otr = (code < 0) | (code > 4095)
    return np.clip(code, 0, 4095) | (otr.astype(int) << 12)


def record_writes(cic_r: int, n_avg: int):
    """(sweep object, register writes) of one measured point as the software programs it."""
    model, writes = PlModel(), []

    def write(offset: int, value: int) -> None:
        writes.append((offset, value))
        model.write(offset, value)

    offload = RegOffload(model.read, write)
    logging.getLogger("sadiy_ebaz").setLevel(logging.CRITICAL)     # the model has no ADC pins: check_adc complains
    logging.getLogger("sadiy").setLevel(logging.CRITICAL)
    sweep = IfSweep(offload, None, if_hz=IF_HZ, cic_r=cic_r, full_scale_dbm=FULL_SCALE_DBM)
    offload.upload([TableEntry(word=0, measure=True, skip_lock=True)])
    offload.acquire_pins()
    offload._wr(0x010, 1)                                       # N_ENTRIES, N_AVG, CTRL.start: RegOffload.run
    offload._wr(0x014, n_avg)                                   # without its wait for the result
    offload._pulse("start")
    return sweep, writes


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--no-spice", action="store_true")
    ap.add_argument("--vcd", action="store_true")
    ap.add_argument("--cic-r", type=int, default=64, help="CIC decimation (the RBW)")
    ap.add_argument("--n-avg", type=int, default=16, help="filter outputs summed")
    a = ap.parse_args()
    OUT.mkdir(exist_ok=True)

    if not a.no_spice:
        log = run(["ngspice", "-b", "rf_chain.cir"])
        (OUT / "ngspice.log").write_text(log)
        table = [ln for ln in log.splitlines() if re.match(r"===|  \S", ln) and "Reference" not in ln
                 and re.search(r"===|port|input|low-pass|PE4302|amplifier", ln)]
        if not table:
            sys.exit(f"ngspice printed no levels, see {OUT / 'ngspice.log'}")
        print("\n".join(table))

    sweep, writes = record_writes(a.cic_r, a.n_avg)
    (OUT / "writes.hex").write_text("".join(f"{o:03x}{v & 0xFFFFFFFF:08x}\n" for o, v in writes))
    srcs = sorted(RTL.glob("src/*.sv")) + sorted(RTL.glob("dsp/*.sv")) + [RTL / "regmap" / "axil_regs.sv"]
    run(["verilator", "--binary", "--timing", "--trace", "-j", "0", "-Wno-fatal", "--top-module", "tb_chain",
         "-Mdir", str(OUT / "obj"), "-o", "tb_chain", *map(str, srcs), "tb_chain.sv"])

    print(f"\n=== PL engine (Verilator): CIC R = {a.cic_r}, RBW about {sweep.width_hz / 1e3:.0f} kHz, "
          f"{a.n_avg} outputs ===")
    print(f"  {'case':26s} {'result word':>11s} {'= reference':>11s} {'at ADC':>9s} {'GUI reads':>10s} {'error':>7s}")
    bad = False
    for name, title in CASES:
        (OUT / "codes.hex").write_text("".join(f"{c:04x}\n" for c in adc_codes(name)))
        out = run([str(OUT / "obj" / "tb_chain")] + (["+vcd"] if a.vcd else []))
        m = re.search(r"RESULT ([0-9a-f]{8})", out)
        if not m:
            sys.exit(f"the testbench gave no result:\n{out[-3000:]}")
        if a.vcd:
            (OUT / "tb_chain.vcd").replace(OUT / f"tb_chain_{name}.vcd")
        word = int(m[1], 16)
        total, ovr, unlocked = ifpath.decode(word)
        samples = [int(s) for s in (OUT / "accepted.txt").read_text().split()]
        ref, _ = ifpath.if_power_ref(samples, ifpath.inc_for(IF_HZ, FS_HZ), sweep.cic_r, sweep.shift,
                                     sweep._setup["cic_skip"], a.n_avg)
        same = (word & 0x0FFF_FFFF) == ref
        bad |= not same or unlocked
        dbm = sweep.level_dbm(total, a.n_avg)
        gui = dbm - CHAIN_GAIN_DB
        print(f"  {title:26s} {word:>11x} {'yes' if same else 'NO':>11s} {dbm:9.2f} {gui:10.2f} {gui - RF_DBM:+7.2f}"
              + ("  OVER-RANGE" if ovr else ""))
    print(f"  (dBm; 'GUI reads' is referred to the RF input, the generator is at {RF_DBM:g} dBm)")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
