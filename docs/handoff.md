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

## State at last handoff (2026-12-05)

Update this section at the end of every session. Details live in the README status table, `CLAUDE.md` ("Not done yet") and `zynq-ebaz/docs/STATUS-linux.md`, so this is only the pointer.

- **Tests:** 1221 passed on 2026-12-06 (Linux, `QT_QPA_PLATFORM=offscreen`); `tools/gen_diagrams.py` output current. `zynq-ebaz/docs/pinmap.md` needs Vivado's package table and can only be checked on the RTL machine.
- **Main board:** EBAZ4205; the BBB is only a backup. **The sweep works on the board** (user, 2026-12-05): real RF through the AD9226, GUI over the network, attenuator, bench mode.
- **Chain:** fixed attenuator -> PE4302 -> 30 dB amp -> AD831 -> one 30 MHz low-pass -> fixed attenuator -> AD9226. It has run with the register map 2.1 bitstream with ADC pads; the level has not been compared with 2.0. Main's `build/fpga/` (not in git) holds the 2.3 build (4 channels, bit.bin md5 `a3374007...`), which works on the board; the older 2.2 build is in `../SAdiy-rtl/zynq-ebaz/build/fpga_adc_map2.2/`.
- **Work in progress:** VBW and sweep speed-up (`zynq-ebaz/docs/vbw-plan.md`). L1 (VBW setting) is done and works on the board. R1 (several points per LO step, map 2.1) is merged; L3 (the planner that uses it, on by default) is done and works on the board; L2 (time per point) is measured: fixed waits dominate ungrouped sweeps, the defaults are now 100 / 50 us and work on the board (`zynq-ebaz/docs/ebaz-pl-measurements.md`); the IIR filter (R2 / L4) is dropped; standalone modules for R2..R4 exist, not integrated (`zynq-ebaz/docs/dsp-modules.md`). Integration goes one step per board test: the raw ADC capture and the larger table (map 2.2) are done; step 5, parallel down-converters (R3 / L5, user 2026-12-05), is done and works on the board (map 2.3); Python time per point was then the largest part of a grouped sweep; the per-point loops are now array operations (on the board: about 10 us per point, before 73 to 85). The GUI buttons that start / stop the sweep on the board over ssh are written, not tried on the board. Idea noted, not started: a tracking generator (`hw/todo-parts.md` item 11).
- **Two worktrees** next to the main checkout (`../SAdiy-linux`, `../SAdiy-rtl`); a new machine needs both. The PetaLinux project (`/media/patrik/Workspaces/HW/ZYNQLinux/ebaz4205_sadiy/`) is not in git, only its mirrored files (`zynq-ebaz/sw/deploy/petalinux/`).
- **Open on the bench:** level flatness over frequency (measure without T pieces); PE4302 steps; over-range, wide spans, auto-range. **Check:** the supply of the PE4302 (3.3 V; 4.0 V absolute maximum) and of the changed I2C adapter, which is not recorded.
- **BBB:** bench mode only, tested on the fake backend; `build_hw_engine` is not written. ADF4351 registers `R0..R5` are not checked against ADI's evaluation software.
