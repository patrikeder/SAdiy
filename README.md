# SAdiy: DIY swept spectrum analyzer

A swept low-IF spectrum analyzer built from ready-made RF modules. The main controller board is the EBAZ4205 (Zynq-7010, Linux on the PS, optional sweep engine in the PL; its part is in [zynq-ebaz/](zynq-ebaz/README.md)); the BeagleBone Black (BBB), the original controller, is only a backup. Both run the same `sweepd`. On the EBAZ4205 it sweeps real RF signals (since 2026-12-05), with the IF digitized by an AD9226; it also runs on a PC against a simulated RF chain. What is measured and what is still open: [Status](#status).

The code is Python. C++ or Rust comes in only if a measured time per point demands it (`native/`).

## Signal chain

As running on the EBAZ4205:

```
RF in -> fixed att -> PE4302 -> 30 dB amp -> AD831 mixer -> 30 MHz LPF (one) -> fixed att -> AD9226 (12 bit, 50 MS/s)
                                                  ^
ADF4351 (LO = RF + 10.7 MHz) ---------------------+

AD9226 -> PL: IF path (10.7 MHz down-conversion, CIC = RBW) -> PS: sweepd -> ZeroMQ -> GUI on the PC
```

- **Range:** 30 to 480 MHz by default (`config/default.toml`). The AD831 LO limit puts the ceiling at about 489 MHz.
- **RBW:** set digitally by the CIC filter in the PL. With `cic_r = "auto"` the 3 dB width follows the point spacing, about 26 kHz to 3.3 MHz.
- **Level:** `chain_gain_db` = +8 dB, measured at 100 MHz only (about +-1 dB). Measure again after any change in the chain.
- **Image:** the low IF puts an image 21.4 MHz above each RF, so every signal also shows a copy 21.4 MHz lower on the sweep axis. The optional **Image reject** setting (two sweeps per trace with the LO on both sides, lower reading kept) removes it above about 45 MHz at twice the sweep time.
- **Attenuator:** the PE4302 runs on 3.3 V and is set through a PCF8574 port expander on I2C: P0..P2 = V1..V3, P4..P6 = V4..V6, address found by search. The I2C adapter has been changed (2026-12-05); [hw/boards/pe4302.md](hw/boards/pe4302.md) still describes the earlier one.
- **Alias protection:** with one 30 MHz low-pass the ideal attenuation at the fold band (about 37.8 to 40.8 MHz) is 31 to 38 dB, so a strong signal can show up as a weak ghost.
- **Not fitted yet:** input low-pass (about 500 MHz), LO low-pass and pad, DC block / ESD protection: see [hw/todo-parts.md](hw/todo-parts.md).
- **Analog detector branch:** the AD8318 module is dead and no replacement is bought. The BBB has no PL and so has no detector at the moment.

Digital IF details: [zynq-ebaz/docs/adc-module.md](zynq-ebaz/docs/adc-module.md).

## Quick start (EBAZ4205)

```bash
sh zynq-ebaz/sw/deploy/deploy_to_board.sh <ebaz-ip>   # on the PC: code and bitstream to the board
ssh petalinux@<ebaz-ip>
cd ~/sadiy && ./sweep.sh                              # on the board: sweep with the PL engine
sh zynq-ebaz/sw/pc/gui.sh <ebaz-ip>                   # on the PC: GUI, then press Run
```

Details and the other board scripts: [docs/how-to-start.md](docs/how-to-start.md).

## Quick start (PC, no hardware)

```bash
python3 -m venv .venv && . .venv/bin/activate
pip install -e .[dev,ui]      # ui adds PyQtGraph and PyQt5, only needed for the GUI
pytest
```

On a Raspberry Pi (aarch64) PyPI has no PyQt5 wheel, so use the Debian packages and a venv that can see them:

```bash
sudo apt install python3-pyqt5 python3-pyqtgraph python3-zmq python3-numpy    # python3-pyqt6 works too
python3 -m venv --system-site-packages .venv && . .venv/bin/activate
pip install -e . --no-deps
```

Only the steps to start the server on a board and the GUI on the PC: [docs/how-to-start.md](docs/how-to-start.md).

Run the spectrum analyzer GUI. It starts its own simulated hardware, and its Pins tab drives a fake board:

```bash
python -m sadiy.ui.sa_gui --sim
```

Or run the daemon and a terminal client separately:

```bash
python -m sadiy.server.sweepd --sim &      # publishes on tcp 5556, takes commands on tcp 5557
python -m sadiy.ui.cli_client --count 5    # prints the peak of each sweep
python -m sadiy.ui.cli_client --log-level warning   # also what sweepd reports: its history, then live
```

Both boards are selectable in `sweepd` and the tools (default `ebaz` since 2026-12-02): `--platform ebaz|bbb` (or `[platform] name` in the config). The GUI shows the EBAZ4205 only (the BeagleBone was removed from it on 2026-12-02: no selector, no `--platform` option; see [docs/gui.md](docs/gui.md)).

Bring-up helpers that need no hardware:

```bash
python tools/bringup.py pe4302-pattern --db 16 --from-db 15.5   # V1..V6 write order, for a logic analyzer
python tools/bringup.py pll --mhz 110.7                         # divider, INT, FRAC, MOD
python tools/bringup.py --platform ebaz synth-ce off --dry-run  # ADF4351 CE (on|off|release|read); on a board without --dry-run
```

Run from a project checkout: the config is read from `config/default.toml` next to `src/`.

## On the BBB

There is no installer or package for the BBB any more (removed 2026-12-01, user decision: not useful with the AD9226 on the EBAZ4205); copy a checkout to it by hand and start `sweepd` there. Sweeping on real hardware is not written yet, so for now the daemon runs in bench mode only:

```bash
cd /opt/sadiy && sudo PYTHONPATH=src python3 -m sadiy.server.sweepd --bench-only --config /etc/sadiy/local.toml   # on the BBB
python -m sadiy.ui.sa_gui --host <board-ip> --connect   # on the PC
```

The GUI's **Pins** tab then gives wiring tests over the network:

- a clickable drawing of the EBAZ4205 connectors (and the adapter board) with the boards, and live pin levels
- raw access to the ADF4351 and the PE4302 (through the PCF8574)
- check patterns with a preview and CSV export, to compare with a logic analyzer capture

The daemon enforces the safety rules: the attenuator starts at 31.5 dB, RF outputs stay off until the PLL is locked, and all lines return to a safe state if the client disappears. See [docs/gui.md](docs/gui.md).

**Messages from the daemon.** `sweepd` logs at five levels. The default (info) goes to stderr, which is the journal under systemd: `journalctl -u sweepd -f` over ssh. `-v` is debug, `-vv` adds trace (every point and SPI word, ssh only), `-q` is warning; `[log] level` in the config does the same. Errors, warnings, info and debug also reach the GUI, in the Device log on the Advanced tab, with a count of unread problems on the tab. See "Logging" in [docs/architecture.md](docs/architecture.md).

## How it fits together

```
 sweepd (one process, on the board)             clients (any number, any host)
 +-----------------------------------+          +---------------------------+
 | sweep engine or bench mode        |   PUB    | sa_gui / cli_client       |
 | EBAZ4205: PL engine, AD9226 IF    | -------> |  sweeps: dBm + flags      |
 | ADF4351 (SPI)                     |          |  log: errors, warnings    |
 | PE4302 via PCF8574 (I2C)          |   REP    | plot, markers, Pins,      |
 | log ring                          | <------- | Device log                |
 +-----------------------------------+          | commands (JSON)           |
        +--> stderr / journal (ssh)             +---------------------------+
```

`sweepd` is the only process that touches the hardware. Clients talk to it over ZeroMQ: sweep frames and log records on port 5556, JSON commands on port 5557. The board does the per-point work (on the EBAZ4205 in the PL) and flags points it does not trust; the GUI keeps the trace modes, markers and peak search. Code layers as `hal` -> `drivers` -> `core` -> `server` -> `ui`, and only `hal` and the EBAZ backends (`zynq-ebaz/sw/`) touch the hardware, so the rest runs on a PC against fakes and the simulator. Details and the design decisions are in [docs/architecture.md](docs/architecture.md).

## Repository layout

| Path | What |
|---|---|
| `src/sadiy/pinmap.py`, `pinmap_ebaz.py`, `platforms.py` | the pin maps (BBB P8/P9, EBAZ4205 DATA1/2/3): nets, GPIO numbers, what each pin may do, and the layout of the drawn board; `platforms.get(name)` picks one. Read by the diagram generator, the daemon and the GUI |
| `src/sadiy/hal/` | SPI, GPIO, I2C and ADC abstraction: Linux backends and recording fakes |
| `src/sadiy/drivers/` | PE4302 and the PCF8574 it hangs on, ADF4351 (and its chip enable, `synth_ce.py`), on-chip ADC drivers |
| `src/sadiy/core/` | frequency plan, detector model, calibration, sweep engine with lock gating, median and flags (no hardware access) |
| `src/sadiy/server/` | `sweepd` daemon, wire protocol, bench mode |
| `src/sadiy/logs.py` | log levels, the numbered ring buffer the GUI fetches from, repeat folding; standard library only |
| `src/sadiy/ui/` | terminal client and GUI (`sa_gui.py`, `bench_tab.py`); logic without Qt is in `sa_core.py`, `bench_core.py` and `log_core.py`. `qt_client.py` is an old skeleton |
| `src/sadiy/sim.py` | simulated RF chain |
| `src/sadiy/patterns.py` | pin patterns and SPI frames, for logic analyzer comparison |
| `config/` | TOML configuration; values marked VERIFY need checking on the real boards |
| `hw/` | wiring, diagrams, netlist, per-board notes, test points, missing parts, adapter board (KiCad) |
| `docs/` | architecture, bring-up plans, GUI manual, `handoff.md` (starting on another PC) |
| `zynq-ebaz/` | EBAZ4205 port: Linux side (`sw/`), FPGA sweep engine (`rtl/`), PetaLinux notes, plan and status files (`docs/`); start with its README |
| `sna/` | second project: a scalar network analyzer reusing the same chain |
| `tools/` | bring-up and calibration helpers, `gen_diagrams.py` |
| `tests/` | pytest suite, runs on a PC; GUI tests run offscreen and are skipped without the GUI packages |
| `native/` | placeholder for C++ or Rust |

`hw/netlist.md` and `hw/diagrams/` are generated. To change them, edit `src/sadiy/pinmap.py` or `tools/gen_diagrams.py` and run `python tools/gen_diagrams.py`.

## Hardware documentation

| Document | What |
|---|---|
| [zynq-ebaz/docs/pinmap.md](zynq-ebaz/docs/pinmap.md) | EBAZ4205 connectors DATA1/2/3: what is wired where (figures: `hw/diagrams/ebaz-*.svg`) |
| [hw/netlist.md](hw/netlist.md) | every signal, strap and supply pin |
| [hw/boards/sbc-adapter/README.md](hw/boards/sbc-adapter/README.md) | adapter board that carries the modules on the BBB |
| [hw/as-built.md](hw/as-built.md) | what is really on the bench |
| [docs/bringup.md](docs/bringup.md) | staged bring-up plan with pass criteria |

The adapter board has no Raspberry Pi connector any more; it carries the modules on the BBB or, for the port, on the EBAZ4205. The Raspberry Pi wiring notes and software paths are still in the repo but are no longer developed.

## Status

State 2026-12-06: all functions are in place and work on the EBAZ4205 (register map 2.6). **Calibration is open.**

| Part | State |
|---|---|
| Sweep on real hardware (PL engine, AD9226), GUI over the network, attenuator, bench mode | works |
| VBW setting for the AD9226 sweep | works on the board (2026-12-05) |
| Several points per LO setting (faster narrow-step sweeps) | works on the board: within 0.13 dB of one LO setting per point at 100 MHz, 2.4 to 5 times faster |
| Raw ADC capture (map 2.2) and a sweep table of 8192 entries | works on the board: test ramp read back in order, a tone reads the same from the raw samples and the sweep, 4001 points in one table; the ADC's over-range pin not tested |
| Four parallel down-converter channels (map 2.3, faster narrow-step sweeps) | work on the board: narrow-step sweeps about 1.8 times faster, same level on every channel; wide spans gain little |
| FFT mode for a point spacing of 100 kHz or less (map 2.4) | runs on the board: 2 to 2.5 times faster than the swept mode; the level between two bins is corrected in software (on the board within 0.14 dB of swept); off by default. Its RBW setting (`fft_rbw_hz`, GUI "FFT RBW", down to about 4.4 kHz) runs on the board. Since map 2.6 the FFT computes one butterfly per clock: half the PL time per entry |
| Noise floor of the swept mode (map 2.5) | the down-converter rounds instead of truncating since 2026-12-06: the swept floor fell from about -68.5 to -76.5 dBm at 26 kHz RBW, as low as the FFT's |
| Start / stop the sweep on the board from the GUI (over ssh) | tested on a PC against a fake board; not tried on the EBAZ4205 |
| Level calibration | open: `chain_gain_db` set at 100 MHz only (about +-1 dB), flatness over frequency not established |
| BeagleBone Black (backup) | bench mode only, tested on the fake backend; real sweeping not written, no detector |
| SNA ([sna/](sna/README.md)) | planned, not written |

Details: [zynq-ebaz/docs/STATUS-linux.md](zynq-ebaz/docs/STATUS-linux.md) and [zynq-ebaz/log_rtl.md](zynq-ebaz/log_rtl.md).
