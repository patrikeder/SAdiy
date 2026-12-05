# Handover for a new session L (2026-12-05)

Read this, then `vbw-tasks-L.md`. `CLAUDE.md` and memory load by themselves. Replace this file at the next handover.

## Where things are
- Register map 2.3 works on the board. L2 is measured and recorded; the default waits are 100 / 50 us since then.
- Work in `/media/patrik/Workspaces/uC/SAdiy-linux` (branch `linux`); the main checkout only gets `--no-ff` merges.
  The partner session is called **RTL** (formerly "R") and works in `../SAdiy-rtl`; find it with ListAgents.
- Tests: 1143 passed.
- RTL's docs (IIR dropped, 2.2 board record, `handover-R.md`) are on main (73dcb33).
- Commit, merge and push only on the user's word in this session (skill `lane-commit-merge-push`).

## Step 5, parallel down-converters: done
- R3 and L5 pass the board check (2026-12-05, `ebaz-pl-measurements.md`), also with 50 sweeps per figure.
- After a deploy with a new bitstream and no power cycle, `./fpga.sh --force` (plain `./fpga.sh` keeps the loaded one).
- Next step: the user's choice, none started. Python time per point (about 85 us) is now the largest part.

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
