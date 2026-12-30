# Working from another PC (session handoff)

**One machine works on the project at a time.** The GitHub repository (`origin`, `https://github.com/patrikeder/SAdiy.git`) is the single source of truth. Nothing that matters may live only on one PC: not in the working tree, not in `captures/` or `cal/*.json`, and not in Claude Code's local memory.

## Leaving a machine

1. Run the tests: `QT_QPA_PLATFORM=offscreen pytest -q` (all pass at last check, see the State section).
2. Commit what is wanted and `git push`. Check with `git status` and `git log origin/main..` that nothing is left behind.
3. Measurements are git-ignored on purpose (`captures/`, `*.csv`, `*.sr`, `cal/*.json`). If a measurement should travel, copy it by hand, or for a small per-board file such as `cal/gain.json` use `git add -f cal/gain.json`.
4. Write down what is open in the State section below (and tick or note the bring-up boxes in `docs/bringup*.md`), so the next session starts from the page and not from a guess.

## Arriving on a machine

1. `git clone https://github.com/patrikeder/SAdiy.git`, or `git pull` in an existing clone. Check `git status` and `git log -3`.
2. Python 3.9 or newer (developed on 3.13). Setting up the environment installs software, so run it yourself, or let Claude Code ask you first (`CLAUDE.md`, Rules):
   ```bash
   python3 -m venv .venv && . .venv/bin/activate
   pip install -e .[dev,ui]
   ```
   On aarch64 (Raspberry Pi) or when the distribution packages are preferred, use the Debian packages and a venv that can see them: see the README quick start. On the BBB the daemon needs only numpy, pyzmq, spidev and i2c-tools; the GUI runs on a PC.
3. `QT_QPA_PLATFORM=offscreen pytest -q`. GUI tests are skipped when PyQt5 or pyqtgraph are missing.
4. Start Claude Code in the repository root. It reads `CLAUDE.md` by itself. A good first message: "Read docs/handoff.md and the README status table, then continue with <task>."
5. To talk to the BBB from this PC: `python -m sadiy.ui.sa_gui --host <bbb-ip> --connect` (the GUI shows the EBAZ4205 pins only since 2026-12-02). The BBB's address and user are not in the repository. The BBB keeps its own `/etc/sadiy/local.toml` (bus numbers and so on). There is no package or installer for the BBB any more (removed 2026-12-01, user decision); new code is copied to it by hand.

The scripts and notes assume Linux. `.gitattributes` keeps the shell scripts and units on LF line endings, so a clone on another OS still works for editing and tests; the BBB side has not been tried from Windows or macOS.

## What is not in the repository

- **Claude Code's memory** (`~/.claude/projects/<folder>/memory/`) is per machine, and was empty. Durable facts and decisions belong in `CLAUDE.md` or `docs/`, not only in memory.
- **The design review and the claude.ai Project "DIY Spectrum analyzer"** are not in the repo; the facts that matter are summarised in `CLAUDE.md`. Open the Project on claude.ai from the same account if more is needed.
- **Git-ignored local files:** `.venv/`, `captures/`, `cal/*.json`, `*.csv`, `*.sr`, KiCad's local state (`*.kicad_prl`, backups), `.claude/settings.local.json`. Hardware, instruments, the BBB image and the board photos (`hw/photos`, which are tracked) are the only physical context; the bench itself is where it is.
- **No credentials** are needed or stored anywhere in the project.

## Optional: shared Claude Code permissions

No `.claude/settings.json` is committed. If the same prompts should be skipped or enforced on every PC, add one yourself (a session may not write its own permission settings). For example, to run tests and read-only git without asking, and to ask before any install, as `CLAUDE.md` requires:

```json
{
  "permissions": {
    "allow": ["Bash(pytest *)", "Bash(python -m pytest *)", "Bash(git status *)", "Bash(git diff *)", "Bash(git log *)"],
    "ask": ["Bash(pip install *)", "Bash(pip3 install *)", "Bash(apt *)", "Bash(sudo apt *)", "Bash(npm install *)"]
  }
}
```

## State at last handoff (2026-12-06)

Update this section at the end of every session. Details live in the README status table, `CLAUDE.md` ("Not done yet") and `zynq-ebaz/docs/STATUS-linux.md`, so this is only the pointer.

- **2026-12-29, branch `claude/ebaz-adapter-v3`:** adapter PCB from the EBAZ adapter's long header to AD9226, both ADF4351 and the I2C board (`hw/boards/adc-ribbon-adapter/`), with an STL; signal + GND probe pads on the ADF4351 SPI and I2C lines (v4). Not built; tests not run (no Python package code changed).
- **Tests:** 1223 passed on 2026-12-06 (Linux, `QT_QPA_PLATFORM=offscreen`); `tools/gen_diagrams.py` output current. `zynq-ebaz/docs/pinmap.md` needs Vivado's package table and can only be checked on the RTL machine.
- **Main board:** EBAZ4205; the BBB is only a backup. **The sweep works on the board** (user, 2026-12-05): real RF through the AD9226, GUI over the network, attenuator, bench mode.
- **Chain:** fixed attenuator -> PE4302 -> 30 dB amp -> AD831 -> one 30 MHz low-pass -> fixed attenuator -> AD9226. Register map 2.6 runs on the board. Main's `build/fpga/` (not in git) holds the 2.6 build (bit.bin md5 `72ceab18...`); older builds are in `../SAdiy-rtl/zynq-ebaz/build/fpga_adc_map2.*/`. A new machine has no bitstream until it is built again (`zynq-ebaz/rtl/scripts/build_bit.sh` with `SADIY_ADC_PADS=1`) or copied.
- **Done (VBW plan, `zynq-ebaz/docs/vbw-plan.md`), all on the board:** VBW setting; several points per LO setting (map 2.1,
  on by default); raw ADC capture and a table of 8192 (2.2); four parallel down-converter channels (2.3); FFT mode with its
  own RBW setting (2.4, off by default); rounding in the down-converter, which lowered the swept floor by about 8 dB (2.5); the FFT
  one butterfly per clock, which halved its PL time (2.6).
  The IIR video filter was dropped. Python takes about 10 us per point.
- **Open:** images show at the wrong frequency with several points per LO setting and in FFT mode (`image_reject` removes
  them on the model, not tried on the board); the GUI buttons that start / stop the sweep on the board over ssh are not
  tried on the board. Idea noted, not started: a tracking generator (`hw/todo-parts.md` item 11).
- **Two worktrees** next to the main checkout (`../SAdiy-linux`, `../SAdiy-rtl`); a new machine needs both. The PetaLinux project (`/media/patrik/Workspaces/HW/ZYNQLinux/ebaz4205_sadiy/`) is not in git, only its mirrored files (`zynq-ebaz/sw/deploy/petalinux/`).
- **Open on the bench:** level flatness over frequency (measure without T pieces); PE4302 steps; over-range, wide spans, auto-range. **Check:** the supply of the PE4302 (3.3 V; 4.0 V absolute maximum) and of the changed I2C adapter, which is not recorded.
- **BBB:** bench mode only, tested on the fake backend; `build_hw_engine` is not written. ADF4351 registers `R0..R5` are not checked against ADI's evaluation software.
