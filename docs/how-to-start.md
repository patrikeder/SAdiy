# How to start

Only the steps. Two programs: the server `sweepd` runs on the target (EBAZ4205 or BBB) and the GUI runs on the PC. Details: [gui.md](gui.md), [architecture.md](architecture.md). Bench mode on the EBAZ4205 has worked on the board (2026-11-16, user report: setting ADF4351 frequencies, setting the attenuation, reading ADC values; that was with the old attenuator wiring). Since 2026-12-05 the EBAZ4205 sweeps real RF through the AD9226, with the attenuator in use; levels are checked roughly at 100 MHz only. Where a step is untested on a board it says so.

## 0. Once on the PC

```bash
cd SAdiy
python3 -m venv .venv && . .venv/bin/activate      # installs software: ask first, see CLAUDE.md
pip install -e .[dev,ui]
```

## A. Try it with no hardware (PC only)

```bash
. .venv/bin/activate
python -m sadiy.ui.sa_gui --sim                    # starts a simulated server and connects to it
```

## B. EBAZ4205: server on the board, GUI on the PC

**1. Put the code and the bitstream on the board** (PC, from the checkout; user `petalinux`):

```bash
sh zynq-ebaz/sw/deploy/deploy_to_board.sh <ebaz-ip>          # BITSTREAM=<ebaz_sadiy.bit.bin> to choose the bitstream
```

It prints which bitstream it found (default: `zynq-ebaz/build/fpga/` of this checkout, else the RTL worktree next to it) and puts the day-to-day scripts into `~/sadiy`.

**The short way (on the board, from `~/sadiy`):**

```bash
./status.sh      # software build, PL state and map version, device nodes, running sweepd, network. Read-only
./fpga.sh        # load the bitstream if the PL has none or the wrong one (--force: load again)
./bench.sh       # bench mode: checks the PL, then sweepd --bench-only (Pins and Synth tabs; no sweeping)
./sweep.sh       # sweeping with the PL engine (register map 2.x; no bench mode in this run)
./selftest.sh    # pass/fail test of the PL sweep path with the engine's test ramp (no RF; ./sweep.sh --test-ramp shows it in the GUI)
./sim.sh         # simulated chain, no hardware, no root
./stop.sh        # stop a running sweepd (lines go back to safe)
```
and on the PC `sh zynq-ebaz/sw/pc/gui.sh <ebaz-ip>` (or `--sim`). `bench.sh` and `sweep.sh` run `fpga.sh` first and stop with a message when the PL is not ready; `fpga.sh` restarts the network interface for a few seconds when it loads (an ssh session may stall). The steps below are what the scripts do. `~/sadiy/README.txt` on the board says what is where. Typing `python3 -m sadiy.server.sweepd` by hand needs `. ~/sadiy/env.sh` first: without PYTHONPATH, from `~` the folder `~/sadiy` is found as an empty package and the error is `No module named 'sadiy.server'`. `./status.sh` lists every copy of the software under `~` with its build (old bring-up packages carry their own, not updated by the deploy).

**From the GUI instead of steps 2 and 3:** start the GUI, enter the board's address in the **Advanced** tab and press **Start sweep on board** (it runs `sweep.sh` over ssh and connects; once before, on the PC: `ssh-copy-id petalinux@<ebaz-ip>`; details in [gui.md](gui.md)). Not tried on the board yet.

**2. Start the server** (on the board, over ssh):

```bash
ssh petalinux@<ebaz-ip>
. ~/sadiy/env.sh                                   # sets PYTHONPATH; without it: ModuleNotFoundError: No module named 'sadiy'
sudo env PYTHONPATH=$PYTHONPATH python3 -m sadiy.server.sweepd --platform ebaz      # the PL sweep engine, needs root for /dev/mem
```

- Wiring tests (Pins tab, raw ADF4351 / PE4302 access, patterns; no sweeping): `--platform ebaz --bench-only` instead; Linux owns the pins then and hands them back from the PL engine if a killed server left them. Sweeping and bench mode are separate runs.
- Without the hardware: `--sim --platform ebaz` instead (simulated chain, no root needed).
- Stop with Ctrl-C. Messages: `-v` for more, `-q` for less.
- Which build runs: `sweepd` logs `build: sadiy 0.1.0, commit 9b446a2 (linux, ...)` right after its start line, `status` carries it, the GUI writes it into the Device log when it connects (and warns when GUI and server are different commits), and `bringup.py`, `pl_bringup.py` and `cli_client` print it when they start. `deploy_to_board.sh`, `make_bbb_package.py` and `make_bringup_pkg.sh` record it in a `BUILD_INFO` file next to the copy; "build unknown" means a copy without it. A bring-up package made earlier (`~/sadiy/bringup-pkg`) is its own copy of the code and is not updated by `deploy_to_board.sh`: compare its line with the checkout's (`python -m sadiy.buildinfo`).
- Bench mode (Pins tab) is not available while the server sweeps ("this sweepd has no bench backend"): the PL engine owns the pins. Restart with `--bench-only` for wiring tests; checklist for the attenuator and lock: `zynq-ebaz/docs/bench-test-adc-att-lock.md`.
- The server listens on tcp 5556 (sweeps) and 5557 (commands).
- Bitstream: the software needs the **register map version it was written for** (now 2.6) and refuses any other, so deploy code and bitstream together from one commit. `deploy_to_board.sh` copies a bitstream along and `fpga.sh` (run by `sweep.sh` and `bench.sh`) loads it when the PL holds none or another one, so the SD card's `BOOT.BIN` does not have to be current. A real sweep needs a bitstream built with the ADC pins (`SADIY_ADC_PADS=1`); the default build ties the ADC data off.

**3. Start the GUI** (PC):

```bash
. .venv/bin/activate
python -m sadiy.ui.sa_gui --host <ebaz-ip> --connect      # or: sh zynq-ebaz/sw/pc/gui.sh <ebaz-ip>
```

Press **Run** on the Spectrum tab (sweeping server), or open the **Pins** tab and **Enter bench mode** (`--bench-only` server). Without a GUI: `python -m sadiy.ui.cli_client --host <ebaz-ip> --count 5`.

## C. BeagleBone Black: server on the board, GUI on the PC

Sweeping on the BBB is not written yet, so the server runs in bench mode (Pins tab) only.

**1. Server** (on the BBB, code copied there by hand: the package and installer were removed 2026-12-01):

```bash
cd /opt/sadiy && sudo PYTHONPATH=src python3 -m sadiy.server.sweepd --bench-only --config /etc/sadiy/local.toml
```

There is no systemd service any more (removed 2026-12-01 with the BBB package); start it by hand.

**2. GUI** (PC):

```bash
. .venv/bin/activate
python -m sadiy.ui.sa_gui --host <board-ip> --connect
```

## If it does not connect

- GUI window: Advanced tab, Connection: host and ports (5556, 5557) must match the server's.
- `ModuleNotFoundError: No module named 'sadiy'` on a board: run `. ~/sadiy/env.sh` first, or use `python3 tools/bringup.py ...` from `~/sadiy` (it finds `src` itself).
- The GUI only knows the EBAZ4205: a `sweepd` on another platform gets a note in the status bar and bench mode is refused.
- Port already in use: another `sweepd` is running (`pgrep -af sweepd`).
