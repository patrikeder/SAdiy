# Handover for a new session L (2026-12-05)

Read this, then `vbw-tasks-L.md`. `CLAUDE.md` and memory load by themselves. Replace this file at the next handover.

## Where things are
- Register map 2.3 works on the board. L2 is measured and recorded; the default waits are 100 / 50 us since then.
- Work in `/media/patrik/Workspaces/uC/SAdiy-linux` (branch `linux`); the main checkout only gets `--no-ff` merges.
  The partner session is called **RTL** (formerly "R") and works in `../SAdiy-rtl`; find it with ListAgents.
- Tests: 1187 passed.
- RTL's docs (IIR dropped, 2.2 board record, `handover-R.md`) are on main (73dcb33).
- Commit, merge and push only on the user's word in this session (skill `lane-commit-merge-push`).

## Step 5, parallel down-converters: done
- R3 and L5 pass the board check (2026-12-05, `ebaz-pl-measurements.md`), also with 50 sweeps per figure.
- After a deploy with a new bitstream and no power cycle, `./fpga.sh --force` (plain `./fpga.sh` keeps the loaded one).

## Python time per point: done
- Array operations: about 9 to 11 us per point on the board (before 73 to 85). `ebaz-pl-measurements.md`.
- The fix of the equal-but-new point list came after the board run (not run on the board).
- Left, small: Python about 4 ms fixed per sweep, `OffloadResult.from_result_words` (RTL's `platform.py`), read-back
  about 5 us per word. Next step: the user's choice.

## Step 6, FFT mode: software done, board check open (2026-12-06)
- R4 (map 2.4) is on main (39311d6); main's `zynq-ebaz/build/fpga/` holds the 2.4 bitstream (md5 ca5569d6...), copied on
  the user's word in RTL's session, not deployed. 2.3 files: `../SAdiy-rtl/zynq-ebaz/build/fpga_adc_map2.3_ddc4/`.
- L6: `fft_plan.py`, `reg_offload.set_fft`, FFT path in `IfSweep`, `[ad9226] fft` (off by default), `sweepd`, GUI
  checkbox. Model tests only.
- Next: user's board run (deploy from main after this is merged, then on the board
  `./stop.sh; ./fpga.sh --force && . ./env.sh && sudo env PYTHONPATH="$PYTHONPATH" python3
  zynq-ebaz/sw/tools/pl_fft_check.py --mhz 100`). Record the result; then decide whether `fft` goes on by default.

## Decided
- IIR video filter (R2 / L4) is dropped (2026-12-05). VBW stays the sum.

## Still open
- GUI buttons "Start / Stop sweep on board" (committed): not tried on the board. Needs `ssh-copy-id petalinux@<ebaz-ip>`
  once. Check: start after a reboot connects; the sweep survives closing the GUI (`./status.sh`); Stop ends it (during
  the bitstream load it needs a second press).
- Bench: level flatness over frequency, PE4302 steps, over-range, wide spans and auto-range; supply of the PE4302 and
  of the changed I2C adapter.

## How the user wants it
- Put the finding in the first line, clearly marked.
- No installs without asking; no agents unless asked.

## Commands

    cd /media/patrik/Workspaces/uC/SAdiy-linux && . ../SAdiy/.venv/bin/activate
    PYTHONPATH=src:zynq-ebaz/sw QT_QPA_PLATFORM=offscreen python -m pytest -q
    PYTHONPATH=src python tools/gen_diagrams.py      # git status must not change
