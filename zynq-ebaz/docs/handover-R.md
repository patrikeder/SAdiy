# Handover of session R (RTL lane), 2026-12-05 (map 2.3)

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
- **Register map 2.3 (R3: four parallel down-converter channels, result memory 8192) is integrated, simulated and
  built; not run on the board** (`rtl-spec.md` 8f). The IIR parts are removed. Check `git status` / `git log` for
  whether it is committed and on main.
- Bitstream with ADC pads: `build/fpga_adc_map2.3_ddc4/` (rtl worktree), bit.bin md5 `a3374007...`; WNS +0.53 ns,
  WHS +0.012 ns; 7604 LUT, 8027 FF, 32 BRAM tiles, 16 DSP. Not copied to `build/fpga/` of main (deploy takes that).
- Four tests of LINUX fail with 2.3 because the result memory is 8192 (`vbw-tasks-R.md`, note on 2.3). LINUX knows;
  their fix and L5 belong to LINUX. When 2.3 was committed, their fix was
  written but not yet on main.
- **On the board runs 2.2** (bit.bin md5 `db40273a...`, `build/fpga_adc_map2.2/` and main's `build/fpga/`).

## Next (start nothing without the user's word)
- Board test of 2.3, together with LINUX's L5 (software and bitstream must both be 2.3): 1 channel as before, the same
  tone read by every channel, sweep time and spurs with 4 channels.
- R4 (FFT): prepared and tested standalone, not integrated (`docs/vbw-tasks-R.md`); would take `RESULT_AW` 14.
- Not tested on the board: over-range at the ADC pin (needs about 21 dB more level), the long sweep's reading at the
  100 MHz point, the open items of `docs/adc-module.md` section 5. Tracking generator: not designed.
- Unused leftovers the user may delete: `build/fpga_adc_map2.3/` (logs only, from the dropped IIR) and the Vivado
  project `/media/patrik/Workspaces/HW/Vivado/EBAZ_SAdiy_adc_map2.3`. The 2.3 build's project is
  `.../Vivado/EBAZ_SAdiy_adc_map2.3_ddc`.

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
