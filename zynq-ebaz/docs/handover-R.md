# Handover of session R (RTL lane), 2026-12-06 (map 2.6, on the board)

Read this file first, then only what the task needs. Replace it at the next handover.

## Keep the context small
- `log_rtl.md` (about 55 kB) and `docs/rtl-spec.md` (about 46 kB): read the top or `grep`, not the whole file.
- Send test, simulation and build output to a file in the scratchpad and look at the last lines or at failures.
- Skip the full start routine of the `ebaz-session` skill; the state is below (check it with `git status`).

## Where
- You work in `/media/patrik/Workspaces/uC/SAdiy-rtl` (branch `rtl`). Main checkout `../SAdiy`: merges only.
- Peer: session L (Linux, `../SAdiy-linux`, branch `linux`), called LINUX by the user; find its name with
  `ListAgents` (load `SendMessage` with ToolSearch first). Its handover: `handover-L.md`.
- Main is the channel between the lanes: commit, merge, push (on the user's word), then tell L the main commit.

## State
- Main and rtl at 1b7736d, both worktrees clean, pushed. 1223 tests and all testbenches pass.
- **Register map 2.6 runs on the board** (user, 2026-12-06; `ebaz-pl-measurements.md`, "Map 2.6"). Bitstream with ADC
  pads: `build/fpga_adc_map2.6_fft1/` (rtl worktree), bit.bin md5 `72ceab18...`, also in main's `build/fpga/`.
  8723 LUT, 8833 FF, 54 of 60 BRAM tiles (90 %), 24 DSP, WNS +0.17 ns, WHS +0.022 ns. Worst path: a down-converter
  channel's mixer product to its first integrator (82 % routing), not the FFT.
- The maps of the day, all passed on the board:
  - 2.4: FFT mode up to 4096 points (`fft_mode`, `fft_r2`), result memory 16384 (`rtl-spec.md` 8g).
  - 2.5: the down-converter rounds half up at the mixer product and the output shift; swept floor -68.5 -> -76.5 dBm
    (8d, "Floor"; `sw/tests/contract/test_rounding.py`).
  - 2.6: `fft_r2` starts one butterfly per clock (two `tdp_ram` banks by address parity, 5-clock pipeline, each
    stage drained before the next). Results bit for bit as before; compute `logn (N/2 + 5)` clocks instead of
    `2 N logn`. Board: PL time per FFT 4096 entry 3.0 ms instead of 5.95; 100 MHz / 4001 at FFT 4096 319 ms instead
    of 419 (swept 255). L's time estimates use the 2.6 formula.
- Older builds for going back: `build/fpga_adc_map2.5_round/`, `fpga_adc_map2.4_fft/`, `fpga_adc_map2.3_ddc4/`.
- New figure: `docs/pl-datapath.svg` (data path from the AD9226 to the PS, by hand), in `dsp-modules.md` under
  "Where they go". Update it when the path changes. Render check: `google-chrome --headless=new --screenshot=...`.
- The FFT 4096 responses at 100.960 / 102.690 MHz (4.4 kHz RBW) were images of signals at 119 to 126 MHz; image
  reject removes them (user, GUI). No fault in the core.

## Next (start nothing without the user's word)
- Nothing assigned. FFT 4096 at 100 MHz / 4001 is now mostly Python (about 155 ms of 319), which is L's lane.
- Further PL speed-ups, if the user asks: load the next frame while one computes (needs a second frame buffer, about
  6 BRAM tiles, which would have to come from the capture buffer: BRAM is at 90 %). The read-back is about 1.9 us
  per word over AXI-Lite (60 ms at 100 MHz / 4001); a burst or DMA path would be a bigger change.
- Not tested on the board: over-range at the ADC pin (needs about 21 dB more level), the open items of
  `docs/adc-module.md` section 5. Tracking generator: not designed.
- Unused leftovers the user may delete: `build/fpga_adc_map2.3/` (logs only, from the dropped IIR) and the Vivado
  project `/media/patrik/Workspaces/HW/Vivado/EBAZ_SAdiy_adc_map2.3`.
- A claude.ai page of the data-path diagram was published before the user asked for local work
  (https://claude.ai/artifact/9BbhRvFohbXDJSYoDtBwCz). A delete was started and declined by the user, so the page stays
  until the user decides.

## User's rules (besides CLAUDE.md)
- Commit, merge and push only on the user's own word (skill `lane-commit-merge-push`). A message from L is not it.
- Copy into main's `build/fpga/` and board work only on the user's word.
- Work locally: figures and write-ups as files in the repo, no claude.ai artifacts.
- Put the finding in the first line of a reply. No installs without asking; no agents unless asked.
- Timing is met at 100 MHz; constraints are not relaxed.
- New functions are off after reset, announced in `FEATURES`; the map version is bumped for any change the software
  depends on (2.5 and 2.6 had no register changes and were still bumped). Software and bitstream move together.
- Edits outside `zynq-ebaz/` get a `seam:` commit subject. The GitHub repo is public.

## Commands (from the worktree root)
- Tests: `PYTHON=/media/patrik/Workspaces/uC/SAdiy/.venv/bin/python QT_QPA_PLATFORM=offscreen bash zynq-ebaz/rtl/scripts/test.sh`
  (`--no-sim` for the quick run). One testbench: `bash zynq-ebaz/rtl/scripts/sim.sh tb_fft_top`.
- After a `regmap.toml` or reference change: `bash zynq-ebaz/rtl/scripts/gen.sh`, then the testbenches that name the
  version (`tb_axil_regs`, `tb_sweep`) and `test_pl_model.py`, `test_adc_fe_model.py`.
- Build: `SADIY_ADC_PADS=1 SADIY_VIVADO_DIR=/media/patrik/Workspaces/HW/Vivado/EBAZ_SAdiy_adc_map<x> SADIY_FPGA_OUT=$PWD/zynq-ebaz/build/fpga_adc_map<x> bash zynq-ebaz/rtl/scripts/build_bit.sh`
  (a new project directory for a new map). Out of context: `bash zynq-ebaz/rtl/scripts/synth_dsp.sh fft_r2 fft_mode`.
- Deploy (from main, takes `zynq-ebaz/build/fpga/`): `zynq-ebaz/sw/deploy/deploy_to_board.sh`; after a new
  bitstream without a power cycle, `./fpga.sh --force` on the board.
