# SAdiy: DIY swept spectrum analyzer

A swept low-IF spectrum analyzer built from ready-made RF modules. The main controller board is the EBAZ4205 (Zynq-7010, Linux on the PS, optional sweep engine in the PL; its part is in [zynq-ebaz/](zynq-ebaz/README.md)); the BeagleBone Black (BBB), the original controller, is only a backup. Both run the same `sweepd`. The software runs on a PC today against a simulated RF chain. It has not run on the real RF hardware yet: see [Status](#status).

The code is Python. C++ or Rust comes in only if a measured time per point demands it (`native/`).

## Signal chain

Planned:

```
RF in -> DC block/ESD -> PE4302 -> 500 MHz LPF -> 30 dB amp -> AD831 mixer -> 10.7 MHz IF filter -> IF amp -> log detector -> ADC -> BBB
                                                                  ^
ADF4351 (LO = RF + 10.7 MHz) -> LPF + pad -----------------------+
```

The log detector end of this chain is the original plan; the AD8318 module is dead and no replacement is bought. On the EBAZ4205 the IF is digitized instead:

```
AD831 IF out -> 30 MHz LPF module x2 (in series) -> AD9226 module (12 bit, 50 MS/s) -> PL: IF path (10.7 MHz down-conversion, CIC = RBW) -> PS -> sweepd
```

Facts and open points of the digital branch: [zynq-ebaz/docs/adc-module.md](zynq-ebaz/docs/adc-module.md). The BBB has no PL and cannot use it.

Built so far: PE4302, amp, AD831, ADF4351 (the detector module is dead). Ordered: AD9226 module. The missing stages are listed in priority order in [hw/todo-parts.md](hw/todo-parts.md).

- **Range:** 30 to 480 MHz by default (`config/default.toml`). The AD831 LO limit puts the ceiling at about 489 MHz.
- **Image:** the low IF puts an image 21.4 MHz above each RF, so every signal also shows a copy 21.4 MHz lower on the sweep axis. The optional **Image reject** setting (two sweeps per trace with the LO on both sides, lower reading kept) removes it above about 45 MHz at twice the sweep time; tested in the simulator only.
- **ADC:** on the EBAZ4205 the AD9226 module (parallel, 50 MS/s) feeds the PL IF path. The BBB has only its on-chip AIN0, behind a divider, for the analog path (the detector is dead for now). The ADS1115 of the earlier design was removed on 2026-11-25.
- **Attenuator:** the PE4302 is set through a PCF8574 port expander on I2C (an LCD backpack board): P0..P2 = V1..V3, P4..P6 = V4..V6, P3 = the board's backlight, default address 0x25 (A1 jumper closed). The expander runs on 5 V behind a level shifter for SDA, SCL and V1..V6. Each V line at the PE4302 needs a 2.2 kohm pull-up to 3.3 V, and the PE4302 itself must not be powered from 5 V (datasheet maximum 4.0 V). See [hw/boards/pe4302.md](hw/boards/pe4302.md).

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

Both boards are selectable: `--platform bbb|ebaz` (or `[platform] name` in the config) on `sweepd`, the GUI and the tools. The GUI's Pins tab has a platform selector; with `--platform` the other board is not shown (see [docs/gui.md](docs/gui.md)).

Bring-up helpers that need no hardware:

```bash
python tools/bringup.py pe4302-pattern --db 16 --from-db 15.5   # V1..V6 write order, for a logic analyzer
python tools/bringup.py pll --mhz 110.7                         # divider, INT, FRAC, MOD
python tools/bringup.py --platform ebaz synth-ce off --dry-run  # ADF4351 CE (on|off|release|read); on a board without --dry-run
```

Run from a project checkout: the config is read from `config/default.toml` next to `src/`.

## On the BBB

Setup is in [deploy/bbb-setup.md](deploy/bbb-setup.md), including first install and updates without internet: `python tools/make_bbb_package.py` builds the package in `dist/`, and `deploy/sadiy-update.sh` updates an existing installation from it. Sweeping on real hardware is not written yet, so for now the daemon runs in bench mode only:

```bash
cd /opt/sadiy && sudo PYTHONPATH=src python3 -m sadiy.server.sweepd --bench-only --config /etc/sadiy/local.toml   # on the BBB
python -m sadiy.ui.sa_gui --host <bbb-ip> --connect   # on the PC
```

The GUI's **Pins** tab then gives wiring tests over the network:

- a clickable drawing of P8 and P9 with the boards, and live pin levels
- raw access to the ADF4351, the PE4302 (through the PCF8574) and, on the BBB, the on-chip ADC
- check patterns with a preview and CSV export, to compare with a logic analyzer capture

The daemon enforces the safety rules: the attenuator starts at 31.5 dB, RF outputs stay off until the PLL is locked, and all lines return to a safe state if the client disappears. See [docs/gui.md](docs/gui.md).

**Messages from the daemon.** `sweepd` logs at five levels. The default (info) goes to stderr, which is the journal under systemd: `journalctl -u sweepd -f` over ssh. `-v` is debug, `-vv` adds trace (every point and SPI word, ssh only), `-q` is warning; `[log] level` in the config does the same. Errors, warnings, info and debug also reach the GUI, in the Device log on the Advanced tab, with a count of unread problems on the tab. See "Logging" in [docs/architecture.md](docs/architecture.md).

## How it fits together

```
 sweepd (one process, on the BBB)               clients (any number, any host)
 +-----------------------------------+          +---------------------------+
 | sweep engine or bench mode        |   PUB    | sa_gui / cli_client       |
 | lock detect, median, flags, cal   | -------> |  sweeps: dBm + flags      |
 | ADF4351 (SPI) AIN0 (IIO)          |          |  log: errors, warnings    |
 | PE4302 via PCF8574 (I2C)          |   REP    | plot, markers, Pins,      |
 | log ring                          | <------- | Device log                |
 +-----------------------------------+          | commands (JSON)           |
        +--> stderr / journald (ssh)             +---------------------------+
```

`sweepd` is the only process that touches the hardware. Clients talk to it over ZeroMQ: sweep frames and log records on port 5556, JSON commands on port 5557. The BBB does the per-point work (lock detect, median of the reads, calibration, flags for points it does not trust); the GUI keeps the trace modes, markers and peak search. Code layers as `hal` -> `drivers` -> `core` -> `server` -> `ui`, and only `hal` touches the OS, so everything above it runs on a PC against fakes and the simulator. Details and the design decisions are in [docs/architecture.md](docs/architecture.md).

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
| `deploy/` | BBB setup notes, systemd units, install, update and pin mode scripts, example local config |
| `zynq-ebaz/` | EBAZ4205 port: Linux side (`sw/`), FPGA sweep engine (`rtl/`), PetaLinux notes, plan and status files (`docs/`); start with its README |
| `sna/` | second project: a scalar network analyzer reusing the same chain |
| `tools/` | bring-up and calibration helpers, `gen_diagrams.py`, `make_bbb_package.py` |
| `dist/` | BBB packages built by `make_bbb_package.py`; not in git |
| `tests/` | pytest suite, runs on a PC; GUI tests run offscreen and are skipped without the GUI packages |
| `native/` | placeholder for C++ or Rust |

`hw/netlist.md` and `hw/diagrams/` are generated. To change them, edit `src/sadiy/pinmap.py` or `tools/gen_diagrams.py` and run `python tools/gen_diagrams.py`.

## Hardware documentation

| Document | What |
|---|---|
| [hw/wiring-bbb.md](hw/wiring-bbb.md) | BBB wiring, wiring order, power-on checks |
| [zynq-ebaz/docs/pinmap.md](zynq-ebaz/docs/pinmap.md) | EBAZ4205 connectors DATA1/2/3: what is wired where (figures: `hw/diagrams/ebaz-*.svg`) |
| [hw/netlist.md](hw/netlist.md) | every signal, strap and supply pin |
| [hw/boards/sbc-adapter/README.md](hw/boards/sbc-adapter/README.md) | adapter board that carries the modules on the BBB |
| [hw/as-built.md](hw/as-built.md) | what is really on the bench |
| [docs/bringup.md](docs/bringup.md) | staged bring-up plan with pass criteria |

The adapter board has no Raspberry Pi connector any more; it carries the modules on the BBB or, for the port, on the EBAZ4205. The Raspberry Pi wiring notes and software paths are still in the repo but are no longer developed.

## Status

| Part | State |
|---|---|
| Frequency plan and PLL math, detector model, calibration, auto-ranging | done, tested |
| Sweep engine, `sweepd`, protocol, terminal client, simulator | done, tested against the simulator |
| Per-point lock gating, median of the reads, flags (unlocked, overload, at floor, outlier) | done, tested with fakes and the simulator; thresholds (`max_dbm`, `floor_dbm`, `outlier_db`) not yet checked on the real detector, and the lock line is not read from a real GPIO until `build_hw_engine` exists |
| Image rejection (two sweeps, opposite LO side, lower reading kept) | done, tested against the simulator; the real mixer with a low-side LO is not verified |
| Logging on the BBB (levels, journald, ring, `log` command) and the GUI Device log | done, tested; never run on a real BBB |
| Spectrum analyzer GUI | done, smoke-tested offscreen against the simulator; not yet used with real hardware or on a real display |
| PE4302 driver | done, tested with fakes; weights and polarity not yet confirmed on the module (`pe4302-walk`) |
| PE4302 through the PCF8574 (2026-11-25) | driver, bench mode, GUI and PL engine done, tested with fakes, models and simulation only; **never run with a real expander**. The ADS1115 was removed |
| Bench mode (Pins tab) | done, **tested on the fake backend only**; the Linux backend has never run on a BBB |
| ADF4351 register packing | R0..R5 written and unit-tested for field positions; **not yet checked against the datasheet text or ADI's software** |
| Sweeping on real hardware (`build_hw_engine`) | **not written** for the BBB; the EBAZ4205 has a PL-engine backend (`sadiy_ebaz.platforms.ebaz_pl`, register access) that is untested on the board |
| Platform choice BBB / EBAZ4205 (`--platform`, GUI selector, pin maps, figures) | done, tested on the fake backend and the simulator; `sweepd --platform ebaz --bench-only` gives the Pins tab the real board (Linux owns the pins; worked on the board 2026-11-16 with the old attenuator wiring: ADF4351 frequencies, attenuation, ADC values) |
| EBAZ4205 port (`zynq-ebaz/`) | image boots, EMIO readback checked at the bench (2026-11-14); LCD, LEDs and keys image built but not booted; PL sweep engine written and simulated, not run on the board; see `zynq-ebaz/docs/STATUS-linux.md` and `log_rtl.md` |
| ADF4351 chip enable from Linux (`drivers/synth_ce.py`, `bringup.py synth-ce`) | done, tested with fakes; never run on a board. A PL mux that takes CE over is only a request to the RTL lane so far |
| GPIO backend | sysfs; moves to libgpiod once the image is fixed |

Unverified on a real BBB: the pin map, pin multiplexing and `config-pin` modes, and the SPI and I2C device numbers. Unverified on the EBAZ4205: which signal sits on which DATA2 pin (to be probed with a DMM or the logic analyzer), the adapter connected, SPI frames, I2C.
