# Handover of session R (RTL lane), 2026-12-06 (map 2.6, on the board)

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
- **Register map 2.4 (R4: FFT mode up to 4096 points, result memory 16384) runs on the board** (user, 2026-12-06,
  recorded by LINUX: `ebaz-pl-measurements.md`, "2026-12-06 FFT mode"; `rtl-spec.md` 8g). Check `git status` / `git log` for whether it is committed and on main.
- Bitstream with ADC pads: `build/fpga_adc_map2.4_fft/` (rtl worktree), bit.bin md5 `ca5569d6...`; WNS +0.94 ns;
  8611 LUT, 8576 FF, 53.5 of 60 BRAM tiles, 24 DSP.
- **Board result 2.4:** FFT within 0.21 dB of swept at five offsets in one LO setting, half a bin off -1.11 dB, sweeps
  2.0 to 2.5 times faster, 0 unlocked / over-range, swept mode as on 2.3. 2.3 files: `build/fpga_adc_map2.3_ddc4/`.
- **Register map 2.5 (2026-12-06, user: "make the fix"): the down-converter rounds half up** at the mixer product and
  the output shift (`if_power_x`, `if_power`, `ifpath.iq_outputs`). Rounding down was a DC offset in I / Q and the
  swept floor of -68.5 dBm at the analyzer input (`rtl-spec.md` 8d). No register changes. **Passed on the board** (user,
  2026-12-06, `ebaz-pl-measurements.md`): swept floor -76.4 to -77.0 dBm (2.4: -68.4 to -68.6), FFT floor unchanged,
  signal -10.13 dBm, sweep times as on 2.4, 0 unlocked.
- Bitstream 2.5 with ADC pads: `build/fpga_adc_map2.5_round/` (rtl worktree), bit.bin md5 `178e805e...`; WNS +0.49 ns,
  WHS +0.026 ns; 8621 LUT, 8630 FF, 53.5 BRAM tiles, 24 DSP. In `build/fpga/` of main (user's word, 2026-12-06) and on the board.
  2.4 files: `build/fpga_adc_map2.4_fft/`.
- **Register map 2.6 (2026-12-06, user: "make one butterfly per clock"): `fft_r2` starts one butterfly per clock**
  (two memory banks by address parity, 5-clock pipeline); results bit for bit as before, compute per frame
  `logn (N / 2 + 5)` clocks instead of `2 N logn` (4096: 0.25 ms instead of 0.98). No register changes. Simulated
  (1223 and all testbenches) and built: `build/fpga_adc_map2.6_fft1/`, bit.bin md5 `72ceab18...`; 8723 LUT, 8833 FF,
  54 BRAM tiles, 24 DSP, WNS +0.17 ns (a down-converter path, not the FFT). In main's `build/fpga/` (user's word).
  **Passed on the board** (user, 2026-12-06, recorded by L: `ebaz-pl-measurements.md`, "Map 2.6"): PL time per FFT
  4096 entry 3.0 ms instead of 5.95, levels within 0.01 dB of 2.5, sweeps 4 / 10 / 100 MHz 27.4 / 50.1 / 318.5 ms
  (2.5: 33.3 / 61.6 / 419.3; swept 29.3 / 65.8 / 254.8). At 100 MHz / 4001 Python (about 155 ms) is now the largest
  part (L's lane). L's time estimates use the 2.6 formula (main 1892116). 2.5 files: `build/fpga_adc_map2.5_round/`.

## Next (start nothing without the user's word)
- Nothing assigned.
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
