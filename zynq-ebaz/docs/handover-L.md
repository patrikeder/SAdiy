# Handover for a new session L (2026-12-05)

Read this, then `vbw-tasks-L.md`. `CLAUDE.md` and memory load by themselves. Replace this file at the next handover.

## Where things are
- Register map 2.2 works on the board. The L2 script and this handover are committed and on main.
- Work in `/media/patrik/Workspaces/uC/SAdiy-linux` (branch `linux`); the main checkout only gets `--no-ff` merges.
  R (RTL) works in `../SAdiy-rtl`; find that session with ListAgents (was `sadiy-99`).
- Tests: 1122 passed.
- R reported uncommitted docs of its own (IIR dropped, 2.2 board record); check whether they are on main yet.
- Commit, merge and push only on the user's word in this session (skill `lane-commit-merge-push`).

## Next step: L2, waiting for the user's board run
Copy one file; no deploy needed (the board runs the 870aab4 software with the 2.2 bitstream):

    scp /media/patrik/Workspaces/uC/SAdiy-linux/zynq-ebaz/sw/tools/pl_timing.py petalinux@<ebaz-ip>:sadiy/zynq-ebaz/sw/tools/

On the board, with the 100 MHz source connected:

    cd ~/sadiy && ./stop.sh; ./fpga.sh && . ./env.sh
    sudo env PYTHONPATH="$PYTHONPATH" python3 zynq-ebaz/sw/tools/pl_timing.py --mhz 100

Then: evaluate the pasted output, record it in `docs/ebaz-pl-measurements.md`, close L2.
- Expectation (not measured): the fixed waits (T_MIN_US 200 + T_SETTLE_US 500 per LO setting; `[sweep] settle_s`)
  dominate an ungrouped sweep. Part 3 shows how short they can be.
- The L2 figures feed the decision between parallel down-converters (R3) and FFT.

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
