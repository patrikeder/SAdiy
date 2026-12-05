# Handover of session R (RTL lane), 2026-12-06 (map 2.4)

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
- **Register map 2.4 (R4: FFT mode up to 4096 points, result memory 16384) is integrated, simulated and built; not run
  on the board** (`rtl-spec.md` 8g). Check `git status` / `git log` for whether it is committed and on main.
- Bitstream with ADC pads: `build/fpga_adc_map2.4_fft/` (rtl worktree), bit.bin md5 `ca5569d6...`; WNS +0.94 ns;
  8611 LUT, 8576 FF, 53.5 of 60 BRAM tiles, 24 DSP. Not copied to `build/fpga/` of main.
- **On the board runs 2.3** (four channels, passed; bit.bin md5 `a3374007...`, `build/fpga_adc_map2.3_ddc4/` and main's
  `build/fpga/`).
- One test of LINUX fails with 2.4 (`test_ramp_test.py::test_main_fill_uses_the_whole_memory`); LINUX has the fix.

## Next (start nothing without the user's word)
- Board test of 2.4 with LINUX's L6 (software and bitstream must both be 2.4).
- Not tested on the board: over-range at the ADC pin (needs about 21 dB more level), the long sweep's reading at the
  100 MHz point, the open items of `docs/adc-module.md` section 5. Tracking generator: not designed.
- Block RAM is at 89 %: anything that needs memory has to take it from the capture buffer or the result memory.
- Unused leftovers the user may delete: `build/fpga_adc_map2.3/` (logs only, from the dropped IIR) and the Vivado
  project `/media/patrik/Workspaces/HW/Vivado/EBAZ_SAdiy_adc_map2.3`.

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
