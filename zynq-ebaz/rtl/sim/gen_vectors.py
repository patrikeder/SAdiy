#!/usr/bin/env python3
"""Golden vectors for the SystemVerilog testbenches, from the Python drivers and the PL model.

Writes plain text files for $readmemh into `vectors/` (one hex value per line, fixed width, no comments in the
data) and `vectors/README.md` that describes every file. Deterministic. `--check` writes nothing and exits 1 when
a file on disk differs from what would be written.

    python zynq-ebaz/rtl/sim/gen_vectors.py [--check]
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Dict, List

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
sys.path[:0] = [str(REPO / "src"), str(REPO / "zynq-ebaz" / "sw")]

from sadiy.core.freqplan import build_sweep                      # noqa: E402
from sadiy.drivers.adf4351 import Adf4351, Outputs, Output      # noqa: E402
from sadiy.drivers.pe4302 import DEFAULT_WEIGHTS_DB, STEP_DB, PE4302  # noqa: E402
from sadiy.hal.fake import FakeGpio, FakeSpi, PinLog            # noqa: E402

from sadiy_ebaz.ebaz_pl_model import PlModel                     # noqa: E402
from sadiy_ebaz import ifpath                                    # noqa: E402
from sadiy_ebaz.platform import build_table                      # noqa: E402
from sadiy_ebaz.regmap_toml import OFFSET, REGS                  # noqa: E402

VECTORS = HERE / "vectors"
PFD_HZ = 25e6
IF_HZ = 10.7e6
STEPS = [int(round(w / STEP_DB)) for w in DEFAULT_WEIGHTS_DB]
CORNER_WORDS = (0x00000000, 0xFFFFFFFF, 0xAAAAAAAA, 0x55555555, 0x80000001)

SCENARIO = dict(start_hz=50e6, stop_hz=450e6, points=24, n_avg=4, det_base=0x0100, att_pins=0x15,
                unlocked_indices=(5, 17))


def hexlines(values, digits: int) -> str:
    return "".join(f"{v:0{digits}X}\n" for v in values)


def make_synth() -> Adf4351:
    """The synthesiser as sweepd configures it: main output on at -4 dBm. Nothing is sent anywhere real."""
    synth = Adf4351(FakeSpi(), pfd_hz=PFD_HZ)
    synth.set_outputs(Outputs(main=Output(True, -4)))
    return synth


def sweep_points(start_hz: float, stop_hz: float, n: int):
    return build_sweep(start_hz, stop_hz, n, IF_HZ, "high", PFD_HZ)


# ---- spi_words ---------------------------------------------------------------------------------------------
def spi_words() -> List[int]:
    synth = make_synth()
    words: List[int] = []
    for pt in sweep_points(30e6, 480e6, 16):
        words += synth.registers(pt.pll)
    return words + list(CORNER_WORDS)


# ---- make-before-break -------------------------------------------------------------------------------------
def code_of_levels(levels: int, active_high: bool) -> int:
    """Attenuation code (0.5 dB units) whose pin levels are `levels`."""
    on_mask = levels if active_high else ~levels & 0x3F
    return sum(step for i, step in enumerate(STEPS) if on_mask >> i & 1)


def mbb_table(active_high: bool) -> List[int]:
    """{old, new, make} per transition, make taken from the writes of the real PE4302 driver: the state after
    its 'turning on' writes and before its first 'turning off' write."""
    log = PinLog()
    lines = [FakeGpio(f"V{i + 1}", log) for i in range(6)]
    dev = PE4302(lines, DEFAULT_WEIGHTS_DB, active_high)
    out = []
    for old in range(64):
        for new in range(64):
            dev.set_attenuation(code_of_levels(old, active_high) * STEP_DB)
            assert sum(ln.level << i for i, ln in enumerate(lines)) == old
            log.events.clear()
            dev.set_attenuation(code_of_levels(new, active_high) * STEP_DB)
            state, make, seen_off = old, None, False
            for name, level in log.events:
                bit = 1 << (int(name[1:]) - 1)                # "V3" -> line 2
                is_on = bool(level) == active_high
                if not is_on and not seen_off:
                    make, seen_off = state, True
                assert not (is_on and seen_off), "a turning-on write came after a turning-off write"
                state = state & ~bit | (bit if level else 0)
            assert state == new
            out.append((old << 12) | (new << 6) | (state if make is None else make))
    return out


# ---- complete sweep scenario -------------------------------------------------------------------------------
def scenario() -> Dict[str, List[int]]:
    sc = SCENARIO
    synth = make_synth()
    table = build_table(sweep_points(sc["start_hz"], sc["stop_hz"], sc["points"]), synth, sc["att_pins"])
    model = PlModel()
    bad = set(sc["unlocked_indices"])
    model.lock_model = lambda index, word: index not in bad
    w = lambda name, value: model.write(OFFSET[name], value)          # noqa: E731
    w("DET_CFG", 1)
    w("DET_TEST", sc["det_base"])
    w("N_AVG", sc["n_avg"])
    w("CTRL", REGS["CTRL"].fields["pin_owner"].mask)
    w("TABLE_ADDR", 0)
    for e in table:
        w("TABLE_W0", e.w0())
        w("TABLE_W1", e.w1())
    w("N_ENTRIES", len(table))
    w("CTRL", REGS["CTRL"].fields["pin_owner"].mask | REGS["CTRL"].fields["start"].mask)
    status = model.read(OFFSET["STATUS"])
    done, busy = REGS["STATUS"].fields["done"], REGS["STATUS"].fields["busy"]
    assert done.get(status) and not busy.get(status), "scenario sweep did not finish"
    count = model.read(OFFSET["POINT_COUNT"])
    w("RESULT_ADDR", 0)
    results = [model.read(OFFSET["RESULT_DATA"]) for _ in range(count)]
    assert count == sc["points"]
    return {
        "table": [e.w1() << 32 | e.w0() for e in table],
        "spi": list(model.spi_words),
        "result": results,
        "unlock": [int(i in bad) for i in range(count)],
        "meta": [len(table), count, sc["n_avg"], sc["det_base"], sc["att_pins"], len(model.spi_words)],
    }


README = """# Golden vectors

Generated by `zynq-ebaz/rtl/sim/gen_vectors.py` (run `rtl/scripts/gen.sh`; never edit by hand). Plain text for
`$readmemh`: one hex value per line, fixed width, upper case, no `0x`. `gen_vectors.py --check` (and the pytest
`rtl/tests/test_gen_vectors.py`) fail when these files are not current.

| File | Lines | Width | Content |
|---|---|---|---|
| `spi_words.hex` | 101 | 8 digits | ADF4351 register words, `Adf4351.registers()` (write order R5..R0, all six) for 16 points 30..480 MHz (high-side LO, IF 10.7 MHz, PFD 25 MHz), main output on at -4 dBm; then the corner words `00000000`, `FFFFFFFF`, `AAAAAAAA`, `55555555`, `80000001` |
| `spi_words.cnt` | 1 | 8 digits | number of words in `spi_words.hex` |
| `mbb_high.hex` | 4096 | 5 digits | `{{old[5:0], new[5:0], make[5:0]}}` (18 bit), index `old*64+new`, PIN LEVEL masks (bit i = line i), PE4302 active high. `make` is the pin state the real `PE4302` driver shows after its turning-on writes and before its turning-off writes. Rule: `make = old | new` |
| `mbb_low.hex` | 4096 | 5 digits | the same for active low (a low pin switches the stage in). Rule: `make = old & new` |
| `sweep_table.hex` | {n_entries} | 16 digits | table of the scenario below, `{{w1, w0}}` (64 bit, `w0` the SPI word, `w1` the flags of rtl-spec.md section 5) |
| `sweep_spi.hex` | {n_spi} | 8 digits | SPI words the engine must send, in order |
| `sweep_result.hex` | {n_results} | 8 digits | result words the engine must store, in order |
| `sweep_unlock.hex` | {n_results} | 1 digit | per result index: `1` = the testbench's lock model must time out for that point, `0` = lock |
| `sweep_meta.hex` | 6 | 8 digits | n_entries, n_results, n_avg, det_base, att_pins, number of SPI words |

`if<k>_pattern.hex` (generator samples, 16 bit), `if<k>_meta.hex` (pattern length, R, shift, skip, N_AVG, first
NCO increment, increment step, entries, `DDC.n_ch`, `DDC_CH_STEP`), `if<k>_flags.hex` (table word 1 per entry) and
`if<k>_result.hex` (result words, one per running channel and entry) are IF path scenarios: the PL model
(`sadiy_ebaz.dspref.ddc_ref`) with the generator as the stream, `GEN_CFG.sync = 1`, a digital NCO sweep.
`fftt<k>_*` are the same for FFT mode through `sadiy_top` (`tb_fft_top`; `sadiy_ebaz.dspref.fft_entry_ref`): meta is
pattern length, R, shift, skip, frames, first NCO increment, step, entries, `FFT.logn`, `FFT.hann`, `FFT_BINS.first`,
`FFT_BINS.n`, number of words, over-range.
`../../src/nco_rom.sv` (the sine table) is written by the same script.

Scenario of `sweep_*`: produced by `PlModel` with `DET_CFG.src = 1`, `DET_TEST.base = 0x{det_base:04X}`,
`N_AVG = {n_avg}`, all timing registers at their reset values, `stop_on_err = 0`, `PE4302.manual` at its reset
value, `pin_owner = 1`. Table from `build_table()` for {points} points {start:g}..{stop:g} MHz (IF 10.7 MHz, high-side
LO), `att_pins = 0x{att_pins:02X}` on the first entry, main output on at -4 dBm. Lock fails (timeout, result
bit 31 set) for result indices {unlocked}; every other point locks. A result sum is `N_AVG * ((base + (index & 255)) & 0xFFFF)`.
"""


# ---- IF path ----------------------------------------------------------------------------------------------
NCO_ROM_SV = "../../src/nco_rom.sv"          # generated RTL, relative to vectors/

IF_SCENARIOS = (     # pattern length, tones (cycles, amplitude), noise, R, skip, n_avg, first NCO bin, bin step, points
    dict(n=256, tones=((40, 20000.0), (90, 1500.0)), noise=0.0, r=8, skip=4, n_avg=4, bin0=30, dbin=5, points=14),
    dict(n=1000, tones=((125, 9000.0),), noise=300.0, r=50, skip=3, n_avg=3, bin0=110, dbin=10, points=4),
    dict(n=64, tones=((8, 32767.0),), noise=0.0, r=4, skip=4, n_avg=2, bin0=8, dbin=0, points=2, shift=0),
    # point groups (map 2.1): NCO restarts every 4 points, negative step (high-side injection), no_wait in a group
    dict(n=256, tones=((40, 20000.0), (23, 6000.0)), noise=0.0, r=8, skip=4, n_avg=4, bin0=44, dbin=-6, points=12,
         group=4),
    # down-converter channels (map 2.3): `points` are table entries, each stores one word per running channel.
    # Fewer channels than built, a contiguous digital sweep (the entry step is channels * channel spacing)
    dict(n=256, tones=((40, 20000.0), (23, 6000.0)), noise=200.0, r=8, skip=4, n_avg=4, bin0=20, dbin=15, points=4,
         ch=3, dch=5),
    # four channels in point groups with a negative spacing (high-side injection)
    dict(n=256, tones=((40, 20000.0), (23, 6000.0)), noise=0.0, r=8, skip=4, n_avg=3, bin0=47, dbin=-16, points=6,
         group=3, ch=4, dch=-4),
    # more channels asked than built (9 -> 4); only channel 1 sits on the full-scale tone and saturates
    dict(n=64, tones=((8, 32767.0),), noise=0.0, r=16, skip=4, n_avg=2, bin0=2, dbin=0, points=2, shift=8,
         ch=9, dch=6),
)

W1_MEASURE, W1_SKIP_LOCK, W1_NCO_RESTART, W1_NO_WAIT = 1 << 10, 1 << 11, 1 << 6, 1 << 7


def if_flags(points: int, group: int) -> List[int]:
    """Table word 1 per point. group = 0: every point `measure, skip_lock`. Otherwise the first point of a group
    restarts the NCO and the others have `no_wait` without skip_lock: a core that ignored it would wait for lock."""
    if not group:
        return [W1_MEASURE | W1_SKIP_LOCK] * points
    return [W1_MEASURE | (W1_SKIP_LOCK | W1_NCO_RESTART if i % group == 0 else W1_NO_WAIT) for i in range(points)]


def nco_rom_sv() -> str:
    rom = ifpath.nco_rom()
    lines = ["// generated by rtl/sim/gen_vectors.py from sadiy_ebaz.ifpath.nco_rom(), do not edit.",
             "// Sine table of the NCO: rom[i] = round(32767 sin(2 pi i / 2048)); registered read, two ports.",
             "`default_nettype none", "module nco_rom (", "  input  wire logic               clk,",
             "  input  wire logic [10:0]        addr_s,", "  input  wire logic [10:0]        addr_c,",
             "  output      logic signed [15:0] sin,", "  output      logic signed [15:0] cos", ");",
             '  (* rom_style = "block" *) logic [15:0] rom [0:2047];', "  initial begin"]
    lines += [f"    rom[{i}] = 16'h{v & 0xFFFF:04X};" for i, v in enumerate(rom)]
    lines += ["  end", "  always_ff @(posedge clk) begin", "    sin <= $signed(rom[addr_s]);",
              "    cos <= $signed(rom[addr_c]);", "  end", "endmodule", "`default_nettype wire", ""]
    return "\n".join(lines)


def if_scenarios() -> Dict[str, str]:
    """Per scenario k: if<k>_pattern.hex, if<k>_meta.hex (len, r, shift, skip, n_avg, inc0, step, points,
    DDC.n_ch, DDC_CH_STEP), if<k>_result.hex (result words with the over-range bit, from the PL model through its
    registers: per entry one word per running channel)."""
    files = {}
    for k, sc in enumerate(IF_SCENARIOS):
        pat = ifpath.make_pattern(sc["n"], sc["tones"], sc["noise"], seed=k + 1)
        shift = sc.get("shift", ifpath.shift_for(sc["r"]))
        inc0 = ifpath.inc_for(sc["bin0"] / sc["n"], 1.0)
        step = ifpath.inc_for(sc["dbin"] / sc["n"], 1.0)
        m = PlModel()
        w = lambda name, v: m.write(OFFSET[name], v)  # noqa: E731
        w("GEN_ADDR", 0)
        for v in pat:
            w("GEN_DATA", v & 0xFFFF)
        w("GEN_CFG", REGS["GEN_CFG"].fields["enable"].put(1) | REGS["GEN_CFG"].fields["sync"].put(1)
          | REGS["GEN_CFG"].fields["len_m1"].put(len(pat) - 1) | 1)
        w("DET_CFG", REGS["DET_CFG"].fields["mode"].put(1) | REGS["DET_CFG"].fields["stream"].put(1))
        w("IF_NCO", inc0)
        w("IF_NCO_STEP", step)
        n_ch, ch_step = sc.get("ch", 1), ifpath.inc_for(sc.get("dch", 0) / sc["n"], 1.0)
        w("DDC", REGS["DDC"].fields["n_ch"].put(n_ch))
        w("DDC_CH_STEP", ch_step)
        w("IF_CIC", REGS["IF_CIC"].fields["r"].put(sc["r"]) | REGS["IF_CIC"].fields["shift"].put(shift)
          | REGS["IF_CIC"].fields["skip"].put(sc["skip"]))
        w("N_AVG", sc["n_avg"])
        w("CTRL", REGS["CTRL"].fields["pin_owner"].put(1))
        w("TABLE_ADDR", 0)
        flags = if_flags(sc["points"], sc.get("group", 0))
        for w1 in flags:
            w("TABLE_W0", 0)
            w("TABLE_W1", w1)
        w("N_ENTRIES", sc["points"])
        w("CTRL", REGS["CTRL"].fields["pin_owner"].put(1) | 1)
        w("RESULT_ADDR", 0)
        res = [m.read(OFFSET["RESULT_DATA"]) for _ in range(m.read(OFFSET["POINT_COUNT"]))]
        assert len(res) == sc["points"] * min(n_ch, m.ddc_k)
        if k == 6:                                        # over-range is per channel
            assert [v >> ifpath.OVR_BIT & 1 for v in res[:4]] == [0, 1, 0, 0], [hex(v) for v in res]
        files[f"if{k}_pattern.hex"] = hexlines([v & 0xFFFF for v in pat], 4)
        files[f"if{k}_meta.hex"] = hexlines([len(pat), sc["r"], shift, sc["skip"], sc["n_avg"], inc0, step,
                                             sc["points"], n_ch, ch_step], 8)
        files[f"if{k}_result.hex"] = hexlines(res, 8)
        files[f"if{k}_flags.hex"] = hexlines(flags, 3)
    return files


# FFT mode through sadiy_top (tb_fft_top, result memory of 128 words there). `bin0`, `dbin` as above: NCO position
# and step per entry in cycles per pattern. `logn_reg` is what is written to FFT.logn (the engine limits it).
FFT_SCENARIOS = (
    # a point group with a digital NCO step, a window around the NCO frequency
    dict(n=256, tones=((44, 20000.0), (57, 3000.0)), r=8, bin0=40, dbin=5, entries=3, group=3, logn_reg=6, first=56,
         n_bins=16),
    # Hann window, all bins (FFT_BINS.n = 0)
    dict(n=256, tones=((44, 20000.0), (23, 6000.0)), noise=200.0, r=10, bin0=40, entries=1, logn_reg=6, hann=1),
    # a window that wraps, two entries
    dict(n=256, tones=((44, 20000.0), (35, 6000.0)), noise=100.0, r=8, bin0=40, entries=2, logn_reg=8, first=250,
         n_bins=20),
    # several frames: the filter output is constant (the pattern period divides R), so dropped outputs change nothing
    dict(n=8, tones=((2, 20000.0),), r=8, bin0=2, entries=2, logn_reg=5, hann=1, frames=5, first=28, n_bins=8),
    # saturation: the over-range bit on every word
    dict(n=64, tones=((9, 32767.0),), r=16, shift=0, bin0=8, entries=1, logn_reg=4),
    # logn below 2 acts as 2
    dict(n=64, tones=((9, 20000.0),), r=4, bin0=8, entries=1, logn_reg=0),
    # logn above 12 acts as 12; the filter at R = 1
    dict(n=256, tones=((44, 20000.0),), r=1, bin0=40, entries=1, logn_reg=15, first=4046, n_bins=100),
    # R = 4, 512 points, a window as the software plans it
    dict(n=256, tones=((44, 20000.0), (38, 2000.0)), noise=100.0, r=4, bin0=40, entries=1, logn_reg=9, hann=1,
         first=452, n_bins=120),
)


def fft_scenarios() -> Dict[str, str]:
    """Per scenario k: fftt<k>_pattern.hex, fftt<k>_meta.hex (len, r, shift, skip, frames, inc0, step, entries,
    FFT.logn, FFT.hann, FFT_BINS.first, FFT_BINS.n, words, over-range), fftt<k>_flags.hex, fftt<k>_result.hex."""
    files = {}
    for k, sc in enumerate(FFT_SCENARIOS):
        pat = ifpath.make_pattern(sc["n"], sc["tones"], sc.get("noise", 0.0), seed=k + 11)
        shift = sc.get("shift", ifpath.shift_for(sc["r"]))
        inc0 = ifpath.inc_for(sc["bin0"] / sc["n"], 1.0)
        step = ifpath.inc_for(sc.get("dbin", 0) / sc["n"], 1.0)
        frames, hann = sc.get("frames", 1), sc.get("hann", 0)
        first, n_bins, skip = sc.get("first", 0), sc.get("n_bins", 0), 4
        m = PlModel()
        w = lambda name, v: m.write(OFFSET[name], v)  # noqa: E731
        w("GEN_ADDR", 0)
        for v in pat:
            w("GEN_DATA", v & 0xFFFF)
        w("GEN_CFG", REGS["GEN_CFG"].fields["enable"].put(1) | REGS["GEN_CFG"].fields["sync"].put(1)
          | REGS["GEN_CFG"].fields["len_m1"].put(len(pat) - 1) | 1)
        w("DET_CFG", REGS["DET_CFG"].fields["mode"].put(1) | REGS["DET_CFG"].fields["stream"].put(1))
        w("IF_NCO", inc0)
        w("IF_NCO_STEP", step)
        w("IF_CIC", REGS["IF_CIC"].fields["r"].put(sc["r"]) | REGS["IF_CIC"].fields["shift"].put(shift)
          | REGS["IF_CIC"].fields["skip"].put(skip))
        w("FFT", REGS["FFT"].fields["enable"].put(1) | REGS["FFT"].fields["hann"].put(hann)
          | REGS["FFT"].fields["logn"].put(sc["logn_reg"]))
        w("FFT_BINS", REGS["FFT_BINS"].fields["first"].put(first) | REGS["FFT_BINS"].fields["n"].put(n_bins))
        w("N_AVG", frames)
        w("CTRL", REGS["CTRL"].fields["pin_owner"].put(1))
        w("TABLE_ADDR", 0)
        flags = if_flags(sc["entries"], sc.get("group", 0))
        for w1 in flags:
            w("TABLE_W0", 0)
            w("TABLE_W1", w1)
        w("N_ENTRIES", sc["entries"])
        w("CTRL", REGS["CTRL"].fields["pin_owner"].put(1) | 1)
        w("RESULT_ADDR", 0)
        res = [m.read(OFFSET["RESULT_DATA"]) for _ in range(m.read(OFFSET["POINT_COUNT"]))]
        logn = min(max(2, sc["logn_reg"]), 12)
        assert len(res) == sc["entries"] * (n_bins or 1 << logn)
        ovr = res[0] >> ifpath.OVR_BIT & 1
        assert ovr == (1 if k == 4 else 0), (k, ovr)
        files[f"fftt{k}_pattern.hex"] = hexlines([v & 0xFFFF for v in pat], 4)
        files[f"fftt{k}_meta.hex"] = hexlines([len(pat), sc["r"], shift, skip, frames, inc0, step, sc["entries"],
                                               sc["logn_reg"], hann, first, n_bins, len(res), ovr], 8)
        files[f"fftt{k}_result.hex"] = hexlines(res, 8)
        files[f"fftt{k}_flags.hex"] = hexlines(flags, 3)
    return files


def build_files() -> Dict[str, str]:
    words = spi_words()
    sc = scenario()
    files = {
        "spi_words.hex": hexlines(words, 8),
        "spi_words.cnt": hexlines([len(words)], 8),
        "mbb_high.hex": hexlines(mbb_table(True), 5),
        "mbb_low.hex": hexlines(mbb_table(False), 5),
        "sweep_table.hex": hexlines(sc["table"], 16),
        "sweep_spi.hex": hexlines(sc["spi"], 8),
        "sweep_result.hex": hexlines(sc["result"], 8),
        "sweep_unlock.hex": hexlines(sc["unlock"], 1),
        "sweep_meta.hex": hexlines(sc["meta"], 8),
    }
    files.update(if_scenarios())
    files.update(fft_scenarios())
    files[NCO_ROM_SV] = nco_rom_sv()
    s = SCENARIO
    files["README.md"] = README.format(
        n_entries=len(sc["table"]), n_spi=len(sc["spi"]), n_results=len(sc["result"]), det_base=s["det_base"],
        n_avg=s["n_avg"], points=s["points"], start=s["start_hz"] / 1e6, stop=s["stop_hz"] / 1e6,
        att_pins=s["att_pins"], unlocked=", ".join(str(i) for i in s["unlocked_indices"]))
    return files


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--check", action="store_true", help="write nothing; exit 1 if files on disk differ")
    args = ap.parse_args(argv)
    files = build_files()
    if args.check:
        stale = [n for n, text in files.items()
                 if not (VECTORS / n).exists() or (VECTORS / n).read_text() != text]
        if stale:
            print("vectors out of date: " + ", ".join(stale), file=sys.stderr)
            return 1
        print(f"vectors current ({len(files)} files)")
        return 0
    VECTORS.mkdir(parents=True, exist_ok=True)
    for name, text in files.items():
        (VECTORS / name).write_text(text)
    print(f"wrote {len(files)} files to {VECTORS}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
