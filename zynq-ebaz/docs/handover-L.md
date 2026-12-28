# Handover for a new session L (2026-12-05)

Read this, then `vbw-tasks-L.md`. `CLAUDE.md` and memory load by themselves. Replace this file at the next handover.

## Where things are
- Register map 2.3 works on the board. L2 is measured and recorded; the default waits are 100 / 50 us since then.
- Work in `/media/patrik/Workspaces/uC/SAdiy-linux` (branch `linux`); the main checkout only gets `--no-ff` merges.
  The partner session is called **RTL** (formerly "R") and works in `../SAdiy-rtl`; find it with ListAgents.
- Tests: 1223 passed.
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

## Step 6, FFT mode: runs on the board, two things open (2026-12-06)
- Map 2.4 and L6 are on main; `[ad9226] fft` stays off by default (user's call). Board numbers:
  `ebaz-pl-measurements.md`, 2026-12-06. 2.3 files to go back: `../SAdiy-rtl/zynq-ebaz/build/fpga_adc_map2.3_ddc4/`.
- `fft_rbw_hz` (GUI "FFT RBW", FFT mode only, up to 4096) and map 2.5 run on the board (2026-12-06); 4096 is slower than
  swept, much of it Python; two unexplained responses at 4.4 kHz (`ebaz-pl-measurements.md`).
- Open: (1) images are shown at the wrong frequency, in the grouped swept mode (default) too: confirm on the board
  (`group_window_hz = 0` puts them back). `image_reject` removes them on the model (2026-12-06: one LO per point,
  grouped, FFT; weak real tone under an image kept; nothing below 45.1 MHz RF, no low-side LO there; the table is
  uploaded again for each of the two sweeps). Not tried on the board.
  (2) FFT read up to 1.4 dB low between bins: corrected in software 2026-12-06, on the board within 0.14 dB of swept.
  (3) FFT 4096 is slower than swept, mostly Python (4 MHz / 401: 47 ms, of that 21 ms PL and read).
  2026-12-06: results read in one call and kept as arrays in FFT mode (PC: 9 -> 3 ms of software for 100 MHz /
  4001 at 4096). Board: 47 / 89.8 / 665 -> 33.3 / 61.6 / 419 ms (4 / 10 / 100 MHz); swept 29.3 / 65.7 / 254 ms.
  100 MHz split: PL about 200 ms (FFT compute 1.02 of 1.35 ms per frame; told RTL), read 60, Python about 155
  (not profiled on the board). `[ad9226] floor_dbm` -53 -> -85 (below the 2.5 floor).
  RTL's map 2.6 (main 083ffce, one butterfly per clock, 4096: 0.25 instead of 0.98 ms compute) answers this; the
  software's time estimates follow it (`fft_plan.compute_cycles`). Board 2026-12-06: 3.0 ms per entry (2.5: 5.95),
  FFT 27.4 / 50.1 / 318.5 ms against swept 29.3 / 65.8 / 254.8; levels unchanged. Python (about 155 ms at 100 MHz /
  4001) is now the largest part: profile on the board next. Handover for a separate optimisation session (Python,
  native code only for a large measured gain): `handover-opt.md`.
  (4) Two unexplained responses at 4.4 kHz: 100.960 MHz -60 dBm, 102.690 MHz -48 dBm (100 MHz source at -10 dBm).
  User, GUI: image reject removes them (and one at 98 MHz); they are images of signals at about 119 to 126 MHz.
  This also confirms (1) on the board for the FFT mode.
- `pl_fft_check.py` lists skirt, images, spurs and unassigned responses apart (2026-12-27, `sw/tools/fft_responses.py`;
  model only, not run on the board). It should name the signals behind 100.960 and 102.690 MHz.
- For RTL: swept mode reads high at about 1 ADC count of noise (model); R4's board test can be marked done by RTL.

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
