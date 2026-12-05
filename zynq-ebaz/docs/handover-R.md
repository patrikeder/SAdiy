# Handover of session R (RTL lane), 2026-12-05

## Keep the context small
- Read this file, then only what the task needs. `log_rtl.md` (53 kB) and `docs/rtl-spec.md` (45 kB): read the top or
  `grep`, not the whole file.
- Send test, simulation and build output to a file in the scratchpad and look at the last lines or at failures.
- Skip the full start routine of the `ebaz-session` skill; the state is below (check it with `git status`).

## Where
- You work in `/media/patrik/Workspaces/uC/SAdiy-rtl` (branch `rtl`). Main checkout `../SAdiy`: merges only.
- Peer: session L (Linux, `../SAdiy-linux`, branch `linux`), called LINUX by the user (2026-12-05); find its name with
  `ListAgents`. Its handover: `handover-L.md`.

## State
- The 2.2 board record and the dropping of R2 are committed and on main (2026-12-05).
- **Register map 2.2 is built, deployed to main and passed on the board** (capture buffer 16384 samples, sweep table
  8192). Bitstream: `build/fpga_adc_map2.2/` (rtl worktree) and `build/fpga/` (main), bit.bin md5 `db40273a...`;
  WNS +1.83 ns; 2979 LUT, 3246 FF, 25 BRAM tiles, 4 DSP.
- **R2 (IIR video filter) is dropped** (user: "stop and remove IIR if it makes thinks worse"). Taken out before any
  commit; L was told. The user has the closing report.
- After the removal `rtl/scripts/test.sh --no-sim` passed. Simulations not rerun: no RTL file differs from `4571c18`.
- LINUX's L2 script (`sw/tools/pl_timing.py`) is on main; its run on the board is open (`vbw-tasks-L.md`).

## Next (start nothing without the user's word)
- R3 (parallel down-converters) or R4 (FFT): both prepared and tested standalone, not integrated
  (`docs/vbw-tasks-R.md`). Before R3 starts, both sessions report L's L2 timing numbers and the resource figures to
  the user (`docs/vbw-plan.md`). They solve the same problem in two ways.
- Not tested on the board: over-range at the ADC pin (needs about 21 dB more level), the long sweep's reading at the
  100 MHz point, the open items of `docs/adc-module.md` section 5. Tracking generator: not designed.
- Open question to the user: delete the unused IIR code too? (`rtl/dsp/video_iir.sv` and the IIR part of
  `if_power_x.sv`, on which `ddc_bank.sv` is built and which feeds `fft_mode.sv`.) Recommendation: keep.
- Unused leftovers the user may delete: `build/fpga_adc_map2.3/` (logs only) and the Vivado project
  `/media/patrik/Workspaces/HW/Vivado/EBAZ_SAdiy_adc_map2.3`.

## User's rules (besides CLAUDE.md)
- Commit, merge and push only on the user's own word (skill `lane-commit-merge-push`). A message from L is not it.
- Prepared modules go into the engine only together with the board test of that step.
- Timing is met at 100 MHz; constraints are not relaxed.
- `vbw-plan.md`, "Interface rules": new functions off after reset, announced in `FEATURES`, map version bumped.
  `ebaz_pl_probe.py` wants the exact version, so software and bitstream move together.
- Edits outside `zynq-ebaz/` get a `seam:` commit subject. The GitHub repo is public.

## Commands (from the worktree root)
- Tests: `PYTHON=/media/patrik/Workspaces/uC/SAdiy/.venv/bin/python QT_QPA_PLATFORM=offscreen bash zynq-ebaz/rtl/scripts/test.sh`
  (`--no-sim` for the quick run).
- Build: `SADIY_ADC_PADS=1 SADIY_VIVADO_DIR=<project dir> SADIY_FPGA_OUT=<out dir> bash zynq-ebaz/rtl/scripts/build_bit.sh`.
  A new source file needs a new project directory.
- Deploy (from main, takes `zynq-ebaz/build/fpga/`): `zynq-ebaz/sw/deploy/deploy_to_board.sh`.
