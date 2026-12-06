# RTL lane log (session R)

Worktree `/media/patrik/Workspaces/uC/SAdiy-rtl`, branch `rtl`. Newest entry first. Session L writes
`zynq-ebaz/log_linux.md` in its own worktree. Spec for everything below: `zynq-ebaz/docs/rtl-spec.md`.

## Notes for session L (read this part)

- **User decision 2026-11-14:** session R builds the FPGA hardware for the engine. R's Vivado scripts are in
  `zynq-ebaz/rtl/fpga/` and generate the project `/media/patrik/Workspaces/HW/Vivado/EBAZ_SAdiy`. Your
  `zynq-ebaz/rtl/vivado/**` (Phase 1, `pins.toml`, `gen_xdc.py`) is not touched and `pins.toml` stays the pin
  master. This takes S8's Vivado part from you; the runtime bitstream load and the UIO device tree stay yours.
- PS7 settings and EMIO line map are the same in both designs (`check_ps7.sh`: identical, 2026-11-25): GPIO 0..5
  former PE4302 lines (spare since map 2.0), 6 CE, 7 LD, 8 / 9 LCD, 10..12 LEDs, 13..17 keys, SPI0, SPI1 (LCD), I2C0, ENET0 MII, FCLK0 100 MHz,
  FCLK1 25 MHz. A newer engine bitstream loads at runtime on the current image. AXI-lite base of the engine: `0x43C0_0000`, 4 KiB, on M_AXI_GP0;
  interrupt on IRQ_F2P[0].
- The register map differs from plan appendix A / B (generic SPI word table, indirect table / result access,
  PS-pushed detector samples). See `docs/rtl-spec.md` section 11. Current map: 2.0 (`rtl/regmap/regmap.md`).
- **Map 2.0 (2026-11-25):** PE4302 through a PCF8574 on I2C (user decision), ADS1115 reader removed. Your side:
  see the 2026-11-25 entry below ("for L").
- `sweepd --platform ebaz` on hardware uses `sw/sadiy_ebaz/platforms/ebaz_pl.py` (registers through /dev/mem).
  Register access is /dev/mem, no UIO (your decision of 2026-11-14); older text that says UIO is outdated.

## State in one line

**2026-12-05: the AD9226 sweep works on the board, now with the register map 2.1 bitstream (ADC pads). Point groups (VBW plan task R1 with L3) work on the board: 2.4 to 5.2 times faster sweeps, levels within 0.13 dB. Register map 2.2 (capture buffer, table 8192) runs on the board since the same day. R2 (IIR video filter) is dropped. Register map 2.3 (four parallel down-converter channels) runs on the board since the same day; map 2.4 (FFT mode) runs on the board since 2026-12-06; map 2.5 (the down-converter rounds half up) since the same day; map 2.6 (FFT one butterfly per clock) since the same day; see `docs/vbw-tasks-R.md`.**

## 2026-12-06 FFT one butterfly per clock, register map 2.6

- **Board (user, recorded by L, main 1892116): PL time per FFT 4096 entry 3.0 ms instead of 5.95 (frames 2.46 ms by
  the formula, the rest waits as on 2.5); levels within 0.01 dB of 2.5; 100 MHz / 4001 at FFT 4096 318.5 ms instead
  of 419.3 (swept 254.8), now mostly Python; 0 unlocked, 0 over-range.** Passed.


- L's board timing of FFT 4096 (map 2.5): compute was 1.02 ms of each 1.35 ms frame, 4 clocks per butterfly with
  nothing overlapped. The user chose "one butterfly per clock".
- `fft_r2`: memory in two banks by address parity (the two operands of a butterfly are always in different banks),
  each bank one read and one write per clock; 5-clock pipeline (operands, products, twiddled b, results, write); each
  stage waits those 5 clocks before the next reads. Arithmetic unchanged: results bit for bit as before.
- Compute per frame `logn (N / 2 + 5)` clocks instead of `2 N logn`: 4096 points 0.25 ms instead of 0.98 ms.
- For L: version 2.6 (software and bitstream together); I changed your `sw/tests/test_adc_fe_model.py` (version).
  Your time estimates still use `2 N logn` (`fft_plan.entry_seconds`, `reg_offload` timeout): on 2.6 they are now
  too long, which is safe; the new formula is in `rtl-spec.md` 8g.
- `tb_fft_top`: the abort-while-sampling delays are now spread over the measured sampling time of an entry (fixed
  delays up to 12000 clocks ran past the faster entry). Breaking the drain (one clock short), the output bank or the
  load bank fails `tb_dsp_fft` and `tb_fft_top`.
- Full test passed (1223 and all testbenches).
- Build with ADC pads: 8723 LUT (+102), 8833 FF (+203), 54 BRAM (+0.5), 24 DSP, WNS +0.17 ns, WHS +0.022 ns, 0
  critical warnings; longest path now channel 3's mixer product to its first integrator (82 % routing), not the FFT.
  `build/fpga_adc_map2.6_fft1/`, bit.bin md5 `72ceab18...`. Out of context: `fft_r2` 970 LUT, 471 FF, 8 tiles,
  +1.01 ns.

## 2026-12-06 Down-converter rounds half up, register map 2.5

- **Board (user, recorded by L): swept floor -76.4 to -77.0 dBm (2.4: -68.4 to -68.6), FFT floor unchanged, signal
  -10.13 dBm, sweep times as on 2.4, 0 unlocked.** Passed.

- The board's swept floor was 7 dB above the FFT's (L's measurement; the user asked for the cause, then for the fix).
- Cause: the mixer product `>>> 15` and the output `>>> shift` rounded down, a DC offset behind the mixer that passes
  the filter at every NCO frequency. `rtl-spec.md` 8d had noted the mixer part earlier ("not done").
- Fix: `+ 2^14` with the product, `+ half` of an output step in the last comb stage; same latency. Reference and
  vectors likewise; new test `sw/tests/contract/test_rounding.py`. Hard-coded DC results changed (16383 -> 16384).
- For L: version 2.5 (software and bitstream together); I changed your `sw/tests/test_adc_fe_model.py` (version, DC
  constant). Result words differ from 2.4 near the floor; signals well above it do not.
- Full test passed (1190 and all testbenches); removing either rounding step fails `tb_if`, `tb_dsp_ifx`, `tb_dsp_ddc`.
- Build with ADC pads: 8621 LUT (+10), 8630 FF (+54), 53.5 BRAM, 24 DSP, WNS +0.49 ns, WHS +0.026 ns, 0 critical
  warnings; longest path unchanged in place (`FFT_BINS.n` to the sequencer state). `build/fpga_adc_map2.5_round/`,
  bit.bin md5 `178e805e...`.

## 2026-12-06 R4: FFT mode, register map 2.4 (simulated and built)

- The user chose step 6 (in L's session, confirmed here), largest frame 4096.
- Channel 0 of `ddc_bank` runs freely into `fft_mode`; a measured entry stores `FFT_BINS.n` words, summed over `N_AVG`
  frames. `sweep_seq` counts up to 8191 words per entry. `RESULT_AW` 14. New: `FFT`, `FFT_BINS`, `FEATURES` bit 3.
  Interface: `rtl-spec.md` 8g.
- Found by the model test: the bins came out mirrored (the mixer takes `x * e^{+j}`); I and Q are swapped at the FFT
  input, so bins are in ascending IF frequency.
- Verification: new `tb_fft_top` with 8 vector scenarios and directed cases; six deliberate faults caught, one
  (channels not limited in FFT mode) has no effect on results.
- Build (ADC pads): 8611 LUT, 8576 FF, 53.5 BRAM tiles, 24 DSP, WNS +0.94 ns, WHS +0.057 ns, 0 critical warnings;
  bit.bin md5 `ca5569d6...`, `build/fpga_adc_map2.4_fft/`.
- For L: the 2.4 note in `docs/vbw-tasks-R.md`.

## 2026-12-05 map 2.3 passed on the board

- User's run, reported by L (`docs/ebaz-pl-measurements.md`): the 4 channels agree with one channel within 0.01 dB;
  grouped sweeps with a narrow point spacing about 1.8 times faster, wide spans almost unchanged; no unlocked point,
  over-range or spur. The PL time of 4001 points is now 172 ms of 544 ms: Python is the larger part.
- The +1.2 dB worst strong point at 450 MHz of the first run was scatter (user's repeat with 50 sweeps: channels
  within 0.00 dB, worst strong point -0.24 dB over all four sweep kinds). Nothing open from step 5.

## 2026-12-05 R3: parallel down-converter channels, register map 2.3 (simulated and built)

- The user chose step 5 (relayed by L). IIR parts removed first (user): `video_iir.sv` deleted, `if_power_x`,
  `dspref`, vectors and testbenches without it; the cases without the filter gave bit-identical vectors.
- `u_if` is now `ddc_bank` with `K` = 4; `sweep_seq` stores one word per running channel, one per clock. An abort is
  not taken between the words of one entry; a full result memory can leave a partial entry. `RESULT_AW` 13.
- New: `DDC` (`n_ch`, `k`), `DDC_CH_STEP`, `FEATURES` bit 2, `VERSION` 2.3. Interface: `rtl-spec.md` 8f.
- Verification: `tb_if` scenarios with channels, new `tb_ddc_top` (order, memory full, abort at every clock around
  storing, soft reset, unlocked flags); deliberate faults caught: abort between words, only one word stored, channel
  select stuck, over-range of the wrong channel (`tb_if` only).
- Build (ADC pads): 7604 LUT, 8027 FF, 32 BRAM tiles, 16 DSP, WNS +0.53 ns, WHS +0.012 ns, 0 critical warnings;
  bit.bin md5 `a3374007...`, `build/fpga_adc_map2.3_ddc4/`.
- For L: see the 2.3 note in `docs/vbw-tasks-R.md` (names, and four of your tests that expect 4096 results).

## 2026-12-05 R2, the IIR video filter, dropped

- The user had said "start both" to session L (relayed); integration of R2 as map 2.3 was started in the worktree.
- Then, to R: "stop and remove IIR if it makes thinks worse". It does: for the same `N_AVG` the IIR result scatters
  more than the sum (about 1.6 times the relative spread at `N_AVG` = 5 * 2^k, 2 times at 10 * 2^k; reference model on
  independent random power values).
- The 2.3 build was stopped and every change of the integration taken out; nothing of it was committed. Engine, register
  map and bitstream stay at 2.2. `video_iir.sv` and `if_power_x.sv` remain standalone in `rtl/dsp/` (not in the build;
  `ddc_bank` is built from `if_power_x`).

## 2026-12-05 Map 2.2 on the board (user, reported by L)

- Numbers: `docs/ebaz-pl-measurements.md`. Passed: ramp 16384 samples in order; capture of the tone agrees with the
  swept reading to 0.1 dB at -2.7 and +3.0 dBm at the ADC, line at 10.7017 MHz; `CAPS` 8192 / 4096; 4001 points without
  groups in one table, 3980 ms, 0 unlocked.
- Not tested: over-range at the ADC pin (about 21 dB more level needed); the long sweep's reading at the 100 MHz point.

## 2026-12-05 Register map 2.2: capture buffer and the 8192 entry table in the engine (built before the board test)

- Go: the user told session L to go on with the integration of the prepared steps together with R (relayed by L's
  message). Step "capture" first, with the larger table; agreed with L. Commit / merge wait for the user's word.
- Engine: `u_cap` (`adc_capture`, 16384 samples) on the selected sample stream; `CAP_CTRL`, `CAP_STAT`, `CAP_ADDR`,
  `CAP_DATA` at 0x0D0 .. 0x0DC, `FEATURES` bit 4 `capture`, VERSION 0x00020002; `TABLE_AW` default 13. Result memory
  unchanged. `rtl-spec.md` 8e. `PlModel` models it (capture complete at once); its default table depth is 13 too.
- `dsp/adc_capture.sv` is in `create_project.tcl`: **older Vivado projects do not list it**, so this build has its own
  project `EBAZ_SAdiy_adc_map2.2`.
- Tests: new `tb_cap` (through `sadiy_top`), model tests, `tb_axil_regs` / `tb_sweep` for 2.2; all 16 testbenches,
  pytest and lint pass; 10 deliberate wiring faults each make `tb_cap` fail.
- Build (ADC pads): `build/fpga_adc_map2.2/`, bit.bin md5 `db40273a7373f360146f9fdb90cb33b1`; WNS +1.83 ns, WHS +0.020 ns,
  0 critical warnings; 2979 LUT (2.1: 2886), 3246 FF, 25 BRAM tiles (12.5), 4 DSP.
- Software of map 2.2 and this bitstream go together (`ebaz_pl_probe.py` wants the exact version). Main's
  `build/fpga/` held the 2.1 build until the handover of the same day.
- Board test as planned (result: entry above): `CAPS` 13 / 12; L's capture tool on the front end's ramp (every word the one before + 1, OTR at code
  4095), then on the ADC pins (tone, OTR with too much level); a 4001 point sweep with `group_window_hz` 0 in one table.

## 2026-12-05 Capture buffer and larger memories prepared, not integrated

- User: "add all suggestions to the rtl and retest" (result memory 16384, sweep table 8192, raw ADC capture). Kept to
  the rule of the entry below: the engine's defaults and the register map are unchanged.
- `rtl/dsp/adc_capture.sv` (16384 x 12 bit + over-range, 6.5 BRAM tiles, 15 LUT, WNS +5.26 ns), `dspref.capture_ref` /
  `capture_decode`, `tb_dsp_capture`. `tb_depth` runs `sadiy_top` with `TABLE_AW` 13 / `RESULT_AW` 14.
- Trial build with 13 / 14 and ADC pads in a scratch copy: WNS +1.85 ns, WHS +0.029 ns, 2892 LUT, 30 BRAM tiles,
  0 critical warnings. Nothing deployed.
- 11 deliberate faults caught (`dsp-modules.md`, `rtl-spec.md` section 10). 1071 tests, lint, 15 testbenches pass.

## 2026-12-05 Modules of R2 .. R4 prepared, not integrated

- User: "prepare the code for all teh planned modules, do test them, but only integrate alongside the testing on the
  board". New in `rtl/dsp/` (not part of the bitstream build): `video_iir`, `if_power_x`, `ddc_bank`, `fft_mode`;
  `rtl/src`, the register map and the engine are untouched. `ifpath.if_power_ref` now runs on `ifpath.iq_outputs`
  (golden vectors unchanged).
- Testbenches `tb_dsp_ifx`, `tb_dsp_ddc`, `tb_dsp_fftmode`; 14 deliberate faults all caught. 1070 tests, lint and the
  13 testbenches pass.
- Out of context all meet 100 MHz; figures and the integration steps in `docs/dsp-modules.md`.

## 2026-12-05 Map 2.1 bitstream on the board (user, reported by L)

- The bitstream of the R1 entry below (`build/fpga_adc_map2.1/`) runs; the sweep with L's VBW setting works with it
  (`STATUS-linux.md`, `docs/vbw-tasks-L.md` L1).
- Not shown by it: point groups (no software sets `nco_restart` / `no_wait` before L3), level against map 2.0.
- The first load attempt read map 2.0 and a later one worked. Cause not established.

## 2026-12-05 R1: several points per LO step (register map 2.1; not on the board at that time)

- Table word 1: bit 6 `nco_restart` (this point takes `IF_NCO.inc`), bit 7 `no_wait` (SPI -> SAMPLE; ignored with `spi_en`
  or `att_en`; never flagged unlocked). `CAPS` has no free bit: new register `FEATURES` (0x07C), bit 0 `point_group`.
  `TableEntry`, `PlModel`, vectors (`if3_*`: groups of 4 with a negative NCO step, `if<k>_flags.hex`), `rtl-spec.md`
  sections 4, 5, 6, 8c, 10, 11.
- Flags 0: the earlier golden result vectors are unchanged. `test.sh` passes (1043 tests, lint, 10 testbenches, with
  L's L1 merged). Broken on purpose: `nco_restart` unwired (`tb_if` fails), `no_wait` taken with `spi_en` / `att_en`
  (`tb_sweep`), `no_wait` ignored (both).
- Build with ADC pads (project `EBAZ_SAdiy_adc`): WNS +1.68 ns, WHS +0.032 ns, 2886 LUT, 3177 FF, 12.5 BRAM tiles,
  4 DSP, 0 critical warnings. `build/fpga_adc_map2.1/`, bit.bin md5 `85232b705442c16909561d88f8aa8cb4`.
- Map 2.0 software accepts 2.1 (major check only, read in the code); `ebaz_pl_probe.py` wants the exact version (L: stays
  so). The boot image still holds 2.0, so `fpga.sh` loads the deployed file after a power cycle.
- No gain in sweep time until L3 builds the groups.

## 2026-12-05 First AD9226 sweep on the board works

- **Board (user: "It works"), `sweepd` with detector "ad9226", 100 MHz signal:** sweep 98..102 MHz, 736 points, step 5442 Hz,
  PE4302 0 dB (trace `trace-20261205-000839_100M.csv` in the main checkout, git-ignored). Peak -4.4 dBm at 99.997 MHz, the
  -20 dB points centred on 100.000 MHz; 3 dB width 27 kHz (auto `cic_r` 1000 at this step: 26.2 kHz), -20 dB 65 kHz; floor
  median -60.6 dBm (model at R 1000: -61 dBm), about 56 dB under the peak, nothing else clearly above the noise.
- Not shown by it: level accuracy (`chain_gain_db` is 0, source level not recorded), other frequencies and filter widths.

## 2026-12-04 AD9226 on the board; sweep detector "ad9226" written (not run on the board)

- **Board (user, `pl_bringup.py adc`, BOOT.BIN with the ADC_PADS bitstream, new pin map):** terminated input mean 2043,
  rms 0.8 codes. 1 MHz on a High-Z generator: 600 mVpp -> span 126, 2 Vpp -> span 407, every code in the span present,
  IF path tone 61 dB over the null, 11 / 11. Full scale about 10 Vpp **if** the module input is 50 ohm (scope check open).
  PCF8574 found at 0x23. Open: order of D8..D10 (needs about 6 Vpp), OTR line never driven high on purpose (flag seen
  once in a 1 kHz run, clear since). The sweep showed the PL test ramp only: the backend had no ADC detector.
- **Software (user: build it, with L):** `[platform] detector = "ad9226"` -> `offload_sweep.IfSweep` (levels in dBm at the
  module input, `last_overrange`, registers written every sweep, clock off on `close` / `safe_state`, log error for a
  front end without pads or without data). `OffloadResult.overrange`, `RegOffload.configure_if` / `fe_codes`, IF-mode
  timeout estimate, virtual spectrum returns dBm there. `tests/test_if_sweep.py`; `rtl-spec.md` section 8d.
  L's side: `Detector.from_level_config`, `level_unit` in `core/sweep.py`, `[ad9226]` config, `close` at sweepd stop.
- Bench change (user): the 10 MHz low-pass before the ADC is replaced by a 30 MHz one (IF stays 10.7 MHz).

## 2026-12-03 Documents follow L's PCF8574 address search; adapter photos committed

- `[attenuator] pcf8574_address` is `"auto"` now (L, main `b43f218`): `rtl-spec.md` section 9, the `ATT_I2C.addr` text of the
  register map, the pin map paragraph and the block diagram say so. Text only: no RTL, register or bitstream change.
- `docs/adapter/`: seven photos of the new carrier board and its wiring (user, 2026-12-02; no GPS coordinates in the metadata).
- The boot image now holds the ADC_PADS bitstream (L, `log_linux.md`), so the AD9226 can stay wired across power cycles.
  Not on the board yet.

## 2026-12-03 HDMI balls terminated: AD9226 block moved from DATA1 to DATA2, SPI clock and SCL to DATA3

- **Finding (user):** the 1.5 V idle level on `adc_clk` (A20) and the constant AD9226 data have one cause: the carrier's HDMI socket
  terminates its eight TMDS balls A20 B19 B20 C20 D19 D20 F19 F20 (the four differential pairs L2N/L2P, L1N/L1P, L4N/L4P, L15N/L15P of
  bank 35) with 49.9 ohm to 3.3 V, and E19 measured terminated too. Vendor schematic of the carrier (`EBAZ4205_tutorial/documents/
  adapter/adapter_board_SCH.pdf`): R1..R8 = 49.9 ohm to 3.3 V; on the user's board the eight SMD resistors beside the socket read
  "49R9" (R15, R8 legible). A module low (100 ohm series + driver) against 49.9 ohm to 3.3 V is 2.2..2.5 V = above VIH, so 7 of 12 data
  bits read 1 in both runs (0xFFE, 0xBAF); the clock pad's low in the same divider is 1.5..1.8 V. The vendor schematic also loads the
  other DATA1 balls: E19 K17 H18 = LEDs (2k), D18 = buzzer transistor (2k), H16 / H17 = CH340 UART.
- **New map (pins.toml, session L's master, changed at the user's request):** AD9226 block = DATA2 pins 5..20, long header rows 9..16
  (G20 clk, J18 D0, G19 D1, H20 D2, J19 D3, K18 D4, K19 D5, J20 D6, L16 D7, L19 D8, M18 D9, L20 D10, M20 D11, L17 OTR; same pin numbers
  and row order as before, so the wire block moves down eight rows), all in bank 35. `adf4351_clk` L20 -> P20 (DATA3-11),
  `i2c_scl` L17 -> N17 (DATA3-9, next to SDA P18). The six spare GPIO `pe4302_v[0..5]` moved from DATA2 to DATA3: R19 R18 P19 T19 U20
  U19 (EMIO 0..5 unchanged). `spare_d2_6` is gone. DATA1 carries nothing. `gen_xdc.py` refuses the nine terminated balls
  (`FORBIDDEN_BALLS`), `test_pins_xdc.py` checks it. Data-ball package delays 58.2..132.3 ps (spread 74.1 ps = 0.37 % of 20 ns; DATA1 had
  25 ps), CLK G20 61.3 ps, OTR L17 90.3 ps. Regenerated: `pinmap.md`, the three pin SVGs, `blockdiagram.svg`, `ebaz4205.xdc`,
  the `data2_pins.xdc` snapshot; `adc_pins.xdc` rewritten; `adc-module.md` section 4 and `rtl-spec.md` updated.
- **Needs:** a new bitstream (SPI clock, SCL, spare GPIO and ADC pads changed; the default build too), nothing in Linux numbering. A
  `BOOT.BIN` built before this still drives L20 as the SPI clock and L17 as SCL until the new bitstream is loaded at runtime (a short
  contention with the module's D10 / OTR outputs at boot; rebuild the image for a clean boot).
- **Open on the board:** resistance (board off) of each DATA2 ball and of N17, P20 to 3.3 V and GND; PDR of the ADF4351 module to its 3V3
  pin; ADF4351 module powered from its 5 V jack, not through the 3V3 pin (not proven to be the lock problem).

## 2026-12-02 `adc` stage in pl_bringup.py (module on the pins)

- `./run.sh adc`: with `FE_CFG.src` = 2 it reads `FE_STAT` `--adc-reads` times (4000): the clock counter must advance over the reads
  (the fabric's clock generator, not the pad), then min / max / mean / rms, and per data line D11..D0 the share of ones and
  "constant 0 / constant 1 / toggles"; checks: data lines change (a constant code is explained: 0x800 with OTR 0 is the no-pads
  fallback), no stuck bit below the signal's size (needs a span of `--min-span` codes), OTR clear for a small signal. No pin
  ownership, so no I2C traffic. `--tone-hz F` adds the capture-phase scan: the engine takes the pins (ONE I2C write to the PCF8574,
  NACKed when none is wired; `take_pins` always does this: the claim of the same day that `fe` causes no I2C was wrong, its IF part does),
  and per phase 0..div-1 measures the tone and a null (NCO + fs/32) through the IF path (CIC 64): tone at least 20 dB over the null,
  no over-range, best phase reported. `--adc-div` gives more phases at a lower sample rate. Not in `auto`.
- Later the same day: `--adc-hold S` keeps reading for S seconds (capture a moving signal, cap 4 M reads); per-bit table shows min/max/share of ones;
  an entry line says whether the ADC clock was already on (`FE_CFG` at entry). `fe` and `adc` clear `FE_CFG.enable` at exit and restore the rest of the
  entry value (a clock left running showed as ~1.5 V DC on the adapter's adc_clk pin, a 50 MHz square wave's average).
- Model tests (`test_pl_bringup.py`, 9 new + clock-left-on / hold): no module, tone, stuck bit, small signal, OTR, over-range, tone above fs/2, div 4,
  no pin ownership without `--tone-hz`. Not run on the board.
- First bench reading (user's `fe` run, ADC_PADS bitstream 7b29e3fb): pins source last code 0xFFE, OTR 0: the pads are live; what 0xFFE
  means (saturated or open input, D0 low, no clock at the module) is for the `adc` stage and the scope to tell.

## 2026-12-02 bitstream into main's build dir, PetaLinux image rebuilt

- Default bitstream (no ADC pads, WNS +1.78 ns, WHS +0.024 ns, 2878 LUT, 0 critical warnings; md5 `438e32dd...`) copied to
  main's `zynq-ebaz/build/fpga/`; the old map 2.0 bit.bin is in `zynq-ebaz/build/fpga_prev_map2.0/`. Not run on the board.
  The AD9226 pins need the opt-in `SADIY_ADC_PADS=1` build (verified: WNS +2.03 ns, WHS +0.014 ns), not shipped.
- The PetaLinux image was from 2026-11-15 (old device tree with ADS1115, LCD, LEDs, keys). Rebuilt from main's
  `system-user.dtsi` and the new XSA (`xsa/ebaz_sadiy_20261202_0016.xsa` in the project): 0 errors; the whole bit.bin is
  inside BOOT.BIN; no st7789 / gpio-leds / gpio-keys / ads1115 in the dtb. Not booted yet. SD card: copy `BOOT.BIN` and
  `image.ub` to the FAT partition (rootfs stays).
- Main after L's merge `64a7e43`: 961 tests passed, all generators `--check` current, `check_pins` identical, `test.sh` ALL PASSED.

## 2026-12-02 AD9226 pins follow the module's own header (CLK next to D0 / D1)

User: the CLK position was bad; photo of the ADC board `docs/20261202_000500.heic` shows its header P2 (2 x 10: +5V, GND, pairs
D0|CLK, D2|D1, D4|D3, D6|D5, D8|D7, D10|D9, OTR|D11, GND) with CLK next to D0 / D1, while my map had CLK at the far end.
- New DATA1 balls (pin): CLK A20 (5), D0 H16 (6), D1 B19 (7), D2 B20 (8), D3 C20 (9), D4 H17 (11), D5 D20 (13), D6 D18 (14),
  D7 H18 (15), D8 D19 (16), D9 F20 (17), D10 E19 (18), D11 F19 (19), OTR K17 (20). Same 14 balls as before, only permuted.
  Rows follow the module's pairs; D4 | D3 is split by the adapter's 3.3 V / GND rows (rows 3, 4); left column D0 D2 D6 D8 D10 OTR,
  right column CLK D1 D3 D4 D5 D7 D9 D11.
- Balance: data balls 51.2 .. 76.2 ps (25.0 ps, was 28.6), CLK on A20 (79.8 ps), OTR K17 (87.9 ps).
- `pins.toml`, `ebaz4205.xdc`, snapshot, `adc_pins.xdc`, `gen_pinmap.py` (ADC_ORDER, MODULE_ROWS, new table column "Module P2 row"),
  `pinmap.md`, `pinmap-adapter.svg`, `adc-module.md` section 4, `rtl-spec.md`. The default bitstream is unchanged (no ADC pads in it).
- For L: `pinmap_ebaz.py` (DATA1 balls of the adc signals), `tests/test_platforms.py` follows pins.toml, `hw/boards/ad9226-module.md`
  ("the module's header order is still open": it is read from the photo now), `hw/` figures if they show DATA1 names.
- Assumption: the silk read from the photo, not checked with a meter; a mirrored plug swaps the sides but keeps the rows.

## 2026-12-01 display, LEDs and keys dropped from the pin map (PL / pin side; for L: software side)

User: "Keeping LED, KEYs and display didn't make sense, only map the functions on the new adapter" (answer to my question:
drop all three). Done by R, in this order of the rule "commit, merge, push, then inform L" (main is the channel):
- `pins.toml`: `lcd_*` (5), `led[0..2]`, `keys[0..4]` removed (41 -> 28 signals: 14 AD9226 + 8 control + 6 spare GPIO).
  `ebaz4205.xdc` regenerated, `data2_pins.xdc` snapshot refreshed (`check_pins.sh` identical),
  `fpga/constraints/adapter_ui.xdc` deleted, `create_project.tcl` no longer adds it.
- Top (`ebaz_sadiy_top.sv`): ports `keys`, `led`, `lcd_*` removed. **PS7 / XSA untouched** (`check_ps7.sh`): EMIO width 18 and
  PS SPI1 on EMIO stay, so the boot image does not change. Dead EMIO lines: **8 (lcd_dc), 9 (lcd_res), 10..12 (LEDs), 13..17
  (keys)** and the whole PS SPI1 channel: outputs unconnected, `emio_tri_i[17:8]` tied to 1 (a key reads "not pressed").
  Linux GPIO lines 62..71 therefore exist but do nothing.
- `gen_pinmap.py` / `gen_blockdiagram.py` and all generated pictures and `pinmap.md` follow (new section "Dropped", EMIO table
  "8..17 no pad"); `rtl-spec.md`, `adc-module.md`, plan note updated.
- Build (default, no ADC pads): WNS +1.778 ns, WHS +0.024 ns, 2878 LUT (16.35 %), 0 critical warnings, `ebaz_sadiy.bit.bin` md5
  `438e32dd...`; `check_ps7.sh` IDENTICAL; xsim 10/10, lint clean. pytest: 2 failures, both L's tests (old pin picture).
- The new board's own 4 LEDs and 4 keys end at its `LED_KEY` header; when the user wires them to balls, those balls are chosen
  then and added to `pins.toml`.
- Left to L (its files): `pinmap_ebaz.py`, tests (`test_platforms.py`, `test_platform_gui_smoke.py`), GUI picture, `hw/`
  figures, device tree LCD / LED / key nodes (L already removed them: that is a boot image change on L's side only), `ebaz-bringup.md`
  sections about the LCD (lines about `ebaz_lcd_*`), `lcd-st7789.md` (L deleted it; no link to it is left on R's side).

## 2026-12-01 pins for the new adapter board (user request, photo `docs/20261201_223227.heic`)

User: map the ADC pins to the new board "in a timing and pinning nice way (balanced timing, still pins next to each other)",
move SPI and I2C to the short connector, keep the long header for ADC data and expansion, update RTL, SVGs and documents,
then tell L to update the software.

- **The board** (from the photo): long header 2x24 = DATA1/2/3 pins 5..20 one after the other (row = even pin left, odd pin
  right; pin 10 = 3.3 V, pin 12 = GND on the board), short connector 2x9 = the 14 DATA3 balls plus L20 and L17, pin 1 = 3.3 V.
  Silk of column 3 reads P19, must be P18. The board also has an HDMI socket, 4 LEDs, 4 keys and a `LED_KEY` header; their
  wiring to FPGA balls is not known (to check with a meter).
- **New map** (`rtl/vivado/pins.toml`, L's file, edited by R at the user's request; `ebaz4205.xdc` regenerated, snapshot and
  `adapter_ui.xdc` / `adc_pins.xdc` follow): AD9226 = DATA1 = long header rows 1..8, bit order along the header (D0 H16, D1 A20,
  D2 B20, D3 B19, D4 C20, D5 H17, D6 D18, D7 D20, D8 D19, D9 H18, D10 E19, D11 F20, OTR K17, CLK F19); control on the short
  connector (ADF4351 clk L20, dat M19, le N20, ld M17, ce V20; I2C scl L17 (unchanged), sda P18); spare GPIO 4 moved L20 -> K19;
  LED1..3 H18 K17 E19 -> G20 H20 G19; KEY5 V20 -> J19. Display and KEY1..KEY4 unchanged. EMIO numbers, PS7 and boot image
  unchanged: only the bitstream has to be loaded.
- **Balance**: package delay per ball from Vivado (`MAX_DELAY` of the package pin, femtoseconds read as ps), now columns
  `min_delay_ps,max_delay_ps` of `rtl/fpga/clg400_pins.csv` (`dump_package.tcl`). Data balls 51.2 .. 79.8 ps (28.6 ps, 0.14 % of
  20 ns), OTR on the worst ball K17 (87.9 ps). Moving OTR/CLK to the extremes would save 3.6 ps and break the straight order: not done.
  Board traces unknown, not matched.
- **Found and fixed on the way**: the first ADC_PADS build ever run (it was only prepared) gave 13 critical warnings: the IOB property
  on `u_fe/u_adc/p1_reg` is impossible because `adc_fe` puts the source mux between pad and register. The top now has one input
  register per data pad (`adc_d_q`, `adc_otr_q`, `(* IOB = "TRUE" *)`, ADC_PADS only); all 13 are ILOGIC input flops in the routed
  design; one clock more latency than sources 0 and 1 (absorbed by `FE_CFG.phase`). Not simulated (the board top has no
  testbench); the default build does not contain it.
- **Pictures and tables**: `gen_pinmap.py` now draws the new board (`pinmap-adapter.svg`: long header with package delays, short
  connector, AD9226 table, moved signals), the HelloFPGA adapter drawing and the HDMI proposal are gone. The ball text keeps the
  form "BALL . bank N" with the signal name above it: `src/sadiy/ui/bench_core.adapter_regions` (session L's GUI) reads the picture.
  `pinmap.md` has the long header row by row, the short connector, what moved, the AD9226 table.
- Verified: `gen_xdc --check`, `gen_pinmap --check`, `gen_blockdiagram --check`, `check_pins.sh` identical; default build WNS +0.54 ns,
  WHS +0.04 ns, 2882 LUT (16.4 %), 3166 FF, 12.5 BRAM tiles, 4 DSP, 0 critical warnings, `ebaz_sadiy.bit.bin` md5 16f2c384ef41b5d406f33d7d3ba0506d
  (built twice, bit-identical; the 20:14 bitstream of map 2.0 was 5e61bd8b..., so the pins really changed it), `check_ps7.sh` identical; ADC_PADS build (with the input registers) WNS +1.81 ns,
  WHS +0.02 ns, 0 critical warnings; 5 tests of session L's files fail until L follows (listed below).
- **For L**: `src/sadiy/pinmap_ebaz.py` (`DATA2_SIGNALS`, `DATA1_ROLES`, `DATA3_ADAPTER`, `SPARE_EMIO`, the `NETS` pin ids of SYN_*
  and I2C_*, notes), `tests/test_platforms.py::test_ebaz_pin_map_agrees_with_pins_toml`, the four adapter-picture tests in
  `tests/test_platform_gui_smoke.py` (picture is 1560 x 1140 now, new coordinates), `hw/netlist.md` and the diagrams, the repo-wide
  documents that name the old balls or "adapter v2" (CLAUDE.md, `hw/`, `docs/`). R changed one L test: `zynq-ebaz/sw/tests/test_pins_xdc.py`
  (pe4302_v[4] is DATA2-13 now).
- Not done: nothing is tested on the board; the module's header order is still unknown; whether HDMI, LED or key parts load the DATA1 balls
  is not known; the default bitstream has no ADC pads.

## 2026-12-01 PCF8574 at 0x25, on 5 V behind a level shifter (user facts, relayed by L, on main as 99acb36)

Text only, no RTL logic or reset value changed, no new bitstream: `ATT_I2C.addr` still resets to 0x27 and software
writes the configured address. Updated: `rtl-spec.md` section 9, the `ATT_I2C.addr` doc string in `regmap.toml`,
`gen_pinmap.py` / `pinmap*.{md,svg}`, `gen_blockdiagram.py` / `blockdiagram.svg`, the `data2_pins.xdc` snapshot (one
comment), a comment in `make_bringup_pkg.sh`. `ebaz_pl_model.py` keeps 0x27. Open (L told the user): the PE4302
module was reported on 5 V; per L's reading of datasheet 70/0056~02D the supply's absolute maximum is 4.0 V.

## 2026-11-25 register map 2.0: PE4302 through a PCF8574, ADS1115 removed (user decision)

User: "Remove ADS1115 and the direct GPIO connection to PE4302 ... replaced with a PCF8574 on I2C (so keep the I2C
interface) ... V1 to P0, V2 to P1, V3 to P2, V4 to P4, V5 to P5 and V6 to P6 ... P3 is used for a LED backlight".

- RTL: `pcf8574_att.sv` (port mapping, make-before-break as one transaction `S addr+W make final P`, one byte when
  only stages switch in, `T_ATT_GAP_CYC` hold after it) and `i2c_wr.sv` (write master, bit timing of the old ADS1115
  reader) replace `pe4302_mbb.sv` and `ads1115_reader.sv`. The engine owns the I2C bus whenever it owns the pins
  (`PIN_STATE.i2c_pl` = `pin_owner_act`). `sweep_seq` unchanged. The former PE4302 balls are spare EMIO GPIO 0..5 in
  the board top (pins.toml unchanged, PS7 unchanged: `check_ps7.sh` IDENTICAL).
- Register map 2.0 (`VERSION` 0x00020000): `ADC_CFG / ADC_I2C_DIV / ADC_T_CONV_US / ADC_STAT` gone; new `ATT_I2C`
  (addr 0x27, p3 = backlight 1, p7 1), `ATT_I2C_DIV` (250 = 100 kHz, PCF8574 maximum), `ATT_STAT` (levels, byte,
  err_nack, busy, count); `PIN_STATE.pe_in / pe_out / pe_t` gone; `DET_CFG.src = 3` = 2. Major bump: map 1.x software
  would write ADS1115 registers into the attenuator's.
- Tests: `tb_att` replaces `tb_adc` and `tb_pe4302_mbb` (behavioural PCF8574 on the pads); six mutants (P3 / P4 swap,
  no make byte, active low ignored, engine always on the bus, NACK not reported, bytes after a NACK) each fail it.
  `tb_sweep`, `tb_if`, `tb_axil_regs` adapted; all xsim testbenches pass. Model: PCF8574 transactions (`att_bytes`,
  `pcf_address`), the 64 x 64 MBB contract test now expects one byte where make = new. pytest 1007 passed.
- Software (R's part): `reg_offload` (major 2, `configure_att`, `att_status`, `set_att_pins` waits for the
  transaction, `acquire_pins` sends the last sent levels), `ebaz_pl` (detector "test" only: "pl" / "ps" refused with
  a message; PCF8574 address from `[attenuator] pcf8574_address`, NACK logged), `fake_pl`, `ramp_test`,
  `pl_bringup` (stage `att` automatic, stage `adc` removed, version gates compare the whole version).
- After the commit, on L's request (merged before L's part, which was not committed yet): `data2_pins.xdc` snapshot = L's regenerated XDC (comments only
  differ), `gen_pinmap.py` labels and a PCF8574 wiring section, `pinmap*.svg / .md` regenerated **from L's
  `pins.toml`**, so `gen_pinmap.py --check` and `check_pins.sh` pass in this worktree only once L's part is merged
  (until then: `PINS_TOML=<L's pins.toml>`). L's `test_platform_gui_smoke.py` passed 21/21 on a copy of L's tree with
  the new adapter picture (shape counts unchanged). `fake_pl` no longer reads `[adc] ads1115_full_scale_v`.
- Fix before the commit: `ebaz_pl` read `err_nack` right after taking the pins, before the transaction had ended, so a
  missing PCF8574 would not have been reported on the board (the model finishes at once). New `RegOffload.wait_att`;
  a NACK during a sweep is now logged too (once). Two tests with a delayed `ATT_STAT` / unplugged PCF8574.
- Bitstream 2026-11-25 20:14: WNS +1.68 ns, WHS +0.061 ns, LUT 2886 (16.4 %), FF 3166 (9.0 %), BRAM 12.5 tiles,
  DSP 4, 0 critical warnings. Docs: `rtl-spec.md` (sections 1, 2, 3, 8, 8a, 9, 10, 11), `blockdiagram.svg`,
  `selftest.md`, `adc-module.md` (balls freed for adapter v2), `ebaz-pl-measurements.md` (note).
- Rebuilt 2026-11-25 21:26 after xsim passed (project recreated; sources differ from the 20:14 build in XDC / tcl
  comments only): `.bit.bin` byte-identical (md5 `5e61bd8b70779d0437920a6ccdb65bdf`), same WNS / WHS / utilisation,
  slices 1024 / 4400 (23 %), 0 critical warnings, PS7 identical. Map 2.0.
- Hardware notes for the user: the PCF8574 drives high only weakly (about 100 uA), and the PE4302 module has 10 kohm
  pull-downs, so every V line needs a pull-up to 3.3 V (2.2 kohm as on the adapter). Power the PCF8574 board from 3.3 V:
  its SDA / SCL pull-ups go to its supply and the FPGA pins are 3.3 V only. A PCF8574A board answers at 0x38..0x3F.
- **For L:** bench mode / `ps_backend` must write the PE4302 through the PCF8574 on I2C0 (`/dev/i2c-0`, address
  0x27, port byte P0..P2 = V1..V3, P3 = backlight, P4..P6 = V4..V6, P7) instead of EMIO GPIO 0..5, and must not use
  I2C0 while the engine owns the pins; the ADS1115 driver, `[adc]` ADS1115 settings, detector "pl" / "ps" are gone on
  the EBAZ; `pins.toml` / `pinmap_ebaz.py` / `gen_diagrams.py` / netlist: PE4302 nets now on the PCF8574, DATA2-14..19
  free; `[attenuator] pcf8574_address` and `pcf8574_backlight` belong in `config/default.toml`; GUI Pins tab, docs.

## 2026-11-24 first board run of map 1.3, ADF4351 connected (details: `docs/ebaz-pl-measurements.md`)

- Stage `fe` 19/19; full `run.sh` 90 pass, 1 fail (script assumed a fresh bitstream: counter keeps its value, fixed in `pl_bringup.py`),
  1 skip (interrupt count). Virtual spectrum: 3 peaks about where expected. `lock adc` 17/17 with a real LD (439 us per point).
  The PL sweep with the ADF4351 locked ran without unlock flags; the ADF4351 words give the right frequency in integer-N and
  fractional-N (scope, user). Output level (50 mVpp) unresolved, probe suspected.
- **User decision 2026-11-24:** `la` on map 1.3 is not needed (SPI known to work), and the **I2C ADC (ADS1115) will be removed**;
  the AD9226 replaces it. Nothing was removed from the RTL or software yet: the ADS1115 reader (`ADC_CFG`, I2C pin ownership, stage
  `adc`, detector source `pl`) and the I2C pins on the adapter are still there. Removing it touches the register map and the
  platform backend (`detector source`), so it needs its own change (map bump) and agreement with session L.
- Process lesson: the board had an old hand-copied `bringup-pkg` (Nov 14); stages should not assume state left by a reload.

## 2026-11-23 ADC front end for the AD9226 at 50 MS/s, register map 1.3 (user request: prepare the setup, tie off or generate traffic until the pin mapping is clear)

`rtl/src/adc_fe.sv` wraps the standalone `adc_ad9226` (now in the build; `create_project.tcl` adds it) and chooses what
the data lines carry: tie-off (`FE_TIE`), a traffic generator (ramp, walking one, tone from the IF path's sine ROM,
constant), or the pins. `FE_CFG` (enable, src, twos, tg_mode, clear, div = 2 -> 50 MS/s, phase = 1), `FE_TIE`,
`FE_TG_INC` (10.7 MHz at 50 MS/s), `FE_STAT` (last code, OTR, sticky OTR, sample counter). `VERSION` 0x00010003 (no
CAPS bit: CAPS is full; software checks VERSION). The stream goes to the IF path / video path when `FE_CFG.enable` and
`DET_CFG.stream = 0`; the generator of 8b keeps priority. Pins: the ports `adc_clk` / `adc_d` / `adc_otr` exist only
with `ADC_PADS` (`SADIY_ADC_PADS=1` at project creation, `rtl/fpga/constraints/adc_pins.xdc` with the DATA1 balls of
pins.toml, valid only for adapter v2); the default build ties the data lines to 0x800. `sadiy_top` got three ports
(testbenches connect them). Tests: `tb_adc_fe` (new; four deliberate RTL breakages caught after the src 3 case was
added to the pin loop), `tb_if` (front end through the engine at 50 MS/s: tie-off bit-exact, OTR bit, tone),
`tb_axil_regs`, `test_adc_fe_model.py` (14; the model has the same sources; four breakages caught), `pl_bringup.py fe`
(19 checks against the model; part of `auto`). The model's `FE_STAT` counter advances 17 samples per read as a
stand-in for time; tone / ramp results of the hardware are free-running and not bit-exact against the model, the
tie-off is. Build 2026-11-23 (default build, no ADC pads): WNS +1.51 ns, WHS +0.007 ns (met, but a thin hold margin: watch it when
the pads are added), 3003 LUT (17 %), 3290 FF, 12.5 BRAM tiles, 4 DSP; `build/fpga/ebaz_sadiy.bit(.bin)` are the
map 1.3 bitstream, the bring-up package was NOT remade. Block diagram and rtl-spec 8d
updated. Not done: bring-up package remake (only when asked), run on the board, ADC_PADS build (needs adapter v2).
Also: `rtl/scripts/test.sh` lint now includes `dsp/adc_ad9226.sv` for `sadiy_top`; `test_adc_pins_xdc.py` checks
`adc_pins.xdc` against pins.toml.

## 2026-11-23 AD9226 module and IF filter recorded (user decision: AD9226 ordered, no AD8310)

New `docs/adc-module.md` with the facts from the listing (50 ohm SMA input, 10 Vpp, 5 V supply, 3.3 V logic,
320 MHz bandwidth, no clock on the module), the level plan, adapter v2 requirements and open checks. The only
low-pass offered is 30 MHz (7th order Chebyshev, 1 dB ripple): it does nothing at 25 or 40 MS/s, so the first build
uses 50 MS/s (divide-by-2) and two modules in series (about 62 dB over the fold band, ideal); 65 MS/s needs its own
clock. The 50 MS/s IF path is not yet simulated. `rtl-spec.md` points to the file; the plan's appendix E still has the
old 8.4 dB line (shared file, not edited).

## 2026-11-22 virtual spectrum: three peaks and drift from the engine itself (user request, built with L)

`sadiy_ebaz/virtual_spectrum.py`: `VirtualSweep(offload, detector, cal)` has the call of `OffloadSweep`
(`run_points`) so a SweepEngine takes it as `offload`. The generator plays 4096 samples (25 MS/s) with three tones
plus noise, the IF path steps its NCO over the points (IF_NCO_STEP), the table is measure-only entries (no SPI,
pins unchanged). The display shows peaks at 100 / 200 / 300 MHz of the points' axis at -30 / -45 / -60 dBm on a
-90 dBm floor (CIC R = 128: first null +-195 kHz); volts are built from the detector and cal objects so the normal
path shows exactly those levels. Per sweep the NCO window drifts by up to +-8 points (period 48 sweeps) and
`IF_CIC.skip` cycles through 4, 8, 12, 6, 10, 14 (new noise draw every sweep, peaks stay). `ideal_dbm()` is the
noise-free expected trace (overlay), `verify()` compares result words bit for bit with `ifpath.if_power_ref`,
`state()` gives sweep / drift / skip, `close()` restores DET_CFG, GEN_CFG, IF_NCO(_STEP), IF_CIC, T_MIN/T_SETTLE,
N_AVG (idempotent, never raises). Found while testing: `IF_CIC.skip` is 4 bits, so a skip of 16 or more silently wraps
(the first version used 16 and 20 and showed transients in the skirts); now refused with ValueError. Tests:
`tests/test_virtual_spectrum.py` (19, PL model; four deliberate breakages each fail 1 to 4 of them). Full suite 860
passed. Not run on the board. Expected time per sweep there: about 25 ms of hardware (mean skip 7.3: 60 us a
point) plus about 5 ms readout and the poll.

## 2026-11-22 ramp self-test passed on the board; `RegOffload.last_sweep_s` / `last_read_s`

L ran `selftest.sh --wrap -v` on the board (map 1.2): PASS, 191 of 191 checks. Time: 22.5 to 22.8 ms for 401
points, N_AVG 4, T_MIN = T_SETTLE = 20 us, against 17.7 ms from the point-time model. The difference is the host:
`RegOffload.run()` returns only after the result readout (401 x RESULT_DATA through /dev/mem, about 10 us each) and
`done` is seen at the next 1 ms poll; the sequencer adds only about 0.11 us per point (fabric clock 100 MHz,
checked by the SPI clock on the analyzer). `run()` now stores `last_sweep_s` (start write until done is seen) and
`last_read_s` (readout) so a test can check the hardware floor against the first only
(`tests/test_offload_timing.py`, 4 tests). Prediction to check on the board: `--fill` (4096 points) about 49 ms of
extra time if it is the readout.

## 2026-11-21 sweeps larger than the table run in chunks (user: "yes, do chunking with a test")

Problem seen on the target: a sweep needs more table entries than the core holds (4096; 4001 points = 6865
entries, about 3100 points is the limit for 30..480 MHz, less for narrow spans), so `upload` refused it.
`OffloadSweep.run_points` now splits such a sweep into runs of whole points (`plan_chunks`, uses the core's
`max_entries` and `max_points`), uploads and runs each, and returns one list: the caller sees one sweep
(`OffloadSweep.chunks` = number of runs of the last sweep). The first point of every run carries all six
register words (its table does not know what the run before sent), the PE4302 level is applied again at the
start of each run (same value, no change). A sweep that fits behaves as before (table uploaded once, cached); a
chunked sweep uploads every table at every sweep. SWEEP_COUNT counts one per run. A point that does not fit alone
raises ValueError. `platform.build_table` is now `point_words` + `table_from_words` (same output).
`tests/test_offload_chunking.py` (14 tests: planner, boundaries lose/repeat no point, result memory limit, equal to
the one-table result on the PL model, re-upload, plan cache, incomplete run); three deliberate breakages of the
planner fail 6, 7 and 0 (equivalent mutant: the upload guard exists twice) of them. Full suite 837 passed.
Not run on the board; the gap between runs (upload plus start, a few ms by estimate, not measured) is the cost.
`sweepd.py` `points_max: 4001` (session L's file) now holds for every span.

## 2026-11-21 block diagram redrawn with the Verilog hierarchy

`docs/blockdiagram.svg` (from `rtl/scripts/gen_blockdiagram.py`, rewritten) now shows the hierarchy as frames
(`ebaz_sadiy_top`, `u_engine : sadiy_top`, `u_bd : ebaz_sadiy_bd`, `u_if : if_power`), every engine instance
including the inline logic (synchronisers, I2C handover, selectors, irq gate) and the IF chain, and a 2 to 3 word
name on every wire, coloured by kind. Kept from the old drawing: devices outside the FPGA, FPGA pins, EMIO line
numbers, DDR/MIO note, "not built yet". No RTL change.

## 2026-11-16 bench mode on the board works with the map 1.2 engine (report from L, user gave no numbers)

- L reports (from the user): `sweepd --platform ebaz --bench-only` + GUI on the PC: ADF4351 frequencies, PE4302 attenuation
  and ADS1115 values all worked; the pins came back to Linux as expected. Engine needed no change. Not reported yet: lock
  detect per frequency, output frequency and level, PE4302 weights and polarity, DMM comparison of the ADC, `synth-ce`.
- L's main is edfddfc (823 tests): board scripts in `zynq-ebaz/sw/board/`, `sw/tools/ebaz_pl_probe.py`, `sadiy/buildinfo.py`
  (BUILD_INFO via `make_bringup_pkg.sh`), `deploy_to_board.sh` also copies the bitstream. Still to do on R's side when
  the user says so: `git merge main` in SAdiy-rtl and remake the bring-up package. `on_wait` hook: waits for the user.
- User, same day: ADF4351 output frequencies match what was set (no numbers given); output levels not measured yet, expected
  "not far off".
- Nothing committed for this entry.

## 2026-11-16 map 1.2 on the board: stage `if` passes (11/11), DSP chain bit-exact

- `sudo ./run.sh if`: 11 passed, 0 failed. 56 points of the IF sweep (generator 25 MSPS, two tones, CIC R = 16) equal the
  Python reference word for word; first tone 84.08 dB (calculated 84.08), second 19.99 dB lower, no over-range flag; 28 us
  per point incl. Python polling (7.7 us filter time). The 42 dB trace range belongs to the synthetic pattern.
- Open: `owner` / `ctrl` / `ce` on map 1.2, LA frames, `sweepd --platform ebaz`, a converter on real pins. Details in
  `docs/ebaz-pl-measurements.md`. Nothing committed for this entry.

## 2026-11-16 first run of map 1.2 on the board: `lock` and `adc` pass (17/17)

- User ran `sudo ./run.sh lock adc` on the board (VERSION 0x00010002): 17 passed, 0 failed. LD wait 447 us per point
  incl. Python polling; the ADS1115 reader in the PL took 8 conversions, 1.78 ms per sample, no NACK, pin ownership
  switches correctly (`i2c_pl` 0 / 1 / 0). Details and the open points in `docs/ebaz-pl-measurements.md`.
- The ADS1115 input was open, so the codes (and the 424-code difference between the two points) mean nothing; the run
  proves I2C addressing, timing, ACK and ownership only. Check values with a known voltage on the input.
- Open: `if`, `owner`, `ce` on map 1.2; LA
  frames; LD timeout path; `sweepd --platform ebaz` on the engine. Nothing committed for this entry.

## 2026-11-15 adapter pins from L's pins.toml (not merged yet), AD9226 pins stay a proposal

- L's `pins.toml` (worktree `SAdiy-linux`, uncommitted when read) lists the adapter LEDs as `led[0..2]` (H18, K17,
  E19), keys and display as DATA3 entries, and notes the AD9226 balls shared with the adapter. User decision: the
  LEDs stay, so `adc_d[8]`, `adc_d[10]` and `adc_clk` have no DATA1 ball on this adapter. The user will probably
  replace the adapter later; **ADC_PROPOSAL in `gen_pinmap.py` stays a proposal**, nothing about the LED/key/HDMI
  assignment is hard-wired beyond `adapter_ui.xdc` and the PS7/EMIO settings.
- Confirmed by the user: right connector row 3 left is **J20** (not U20; U20 is KEY3). The "verify" notes are gone from
  `gen_pinmap.py`; the older entries below still show them (history).
- `gen_pinmap.py` got `PINS_TOML=<file>` to read a pins.toml other than the worktree's (used with L's file until it is
  merged); text updated (DATA3 now mapped, LED decision, proposal not final). Regenerated `docs/pinmap.md` and
  `docs/pinmap.svg` (`--check`: current with L's file). The snapshot `rtl/fpga/constraints/data2_pins.xdc` is now a copy
  of L's generated `ebaz4205.xdc` (`check_pins.sh`: identical). `pinmap-fpga.svg` and `pinmap-adapter.svg` did not change.
- After L merges: run `gen_pinmap.py` without `PINS_TOML` (same output expected). Nothing committed.

## 2026-11-15 review of session L's bench mode (5128b56), merged (for L: one change in your file)

- Reviewed `ps_backend.py`, `ce_owner.py`, the `sweepd.py` / `bench.py` / `hal/base.py` changes: consistent with the
  RTL. `release_pl_pins` (pin_owner = 0 plus abort) is what the pin mux expects; the I2C pins follow within one
  ADS1115 transaction (a few hundred microseconds) because `i2c_pl` only changes while the reader is idle.
- Changed in `ce_owner.py` (+ test): the probe now asks the core's `VERSION` once. Your check used the software's
  regmap only, so with the map 1.0 bitstream of the first boot image and a newer checkout it reported "engine owns
  CE" although that bitstream has no CE mux.
- No RTL change needed. When the sweeping sweepd ends the engine keeps the pins on purpose (CE stays driven);
  documented in `handover-F2.md`.
- Your `tests/conftest.py` (collect GUI garbage) also cures the abort of the GUI smoke test I saw in this worktree.
- Checked: 788 pytest, lint, 10 of 10 testbenches.

## 2026-11-15 standalone DSP modules in `rtl/dsp/` (not in the bitstream)

- User: start the FFT and the RBW filter and other modules needed later, build and test them in isolation,
  document the interface. Done: `fft_r2` (4 .. 4096 points, Hann in the frequency domain), `fir_mac` (complex
  FIR, 64 taps, decimation), `iq_power` (bin power as mantissa / exponent), `adc_ad9226`, `adc_spi_sar`
  (ADC pins to the sample stream). Interfaces and the integration steps: `docs/dsp-modules.md`.
- Each has a bit-exact reference in `sw/sadiy_ebaz/dspref.py`, a testbench `rtl/sim/tb_dsp_*.sv` (vectors from
  `rtl/dsp/gen_dsp.py`, part of `gen.sh`) and an out-of-context build (`rtl/scripts/synth_dsp.sh`): all meet
  100 MHz (worst: FFT +1.60 ns); together about 1300 LUT, 8 BRAM tiles, 10 DSP. Five deliberate faults in FFT
  and FIR are caught.
- The engine and its bitstream are unchanged by this (commit 77c6d61 is what is on main). `sim.sh` compiles
  `dsp/*.sv` too; `test.sh` lints the five tops.
- Not done: integration (list in `dsp-modules.md`), the ADC adapters against real parts (SPI timing is from
  memory of the AD7685 class: verify), anything on the board.

## 2026-11-15 register map 1.2: sample stream format, generator, IF fast path (no ADC needed)

- User: build the fast path without the ADC adapter, with a signal format every ADC option converts to and a
  data generator fed by software. Done: stream format (valid, signed 16 bit, ovr; spec 8b), `sample_gen.sv`
  (4096-sample pattern RAM written by the PS), `if_power.sv` (NCO, mixer, 3-stage CIC by R, power sum as
  mantissa / exponent, over-range in result bit 30; spec 8c), `nco_rom.sv` (generated). `DET_CFG.mode / stream`,
  `GEN_*`, `IF_*` registers. `det_ext_data` is now two's complement and has `det_ext_ovr`.
- Python: `sw/sadiy_ebaz/ifpath.py` is the bit-exact reference; the PL model uses it; `tb_if` compares RTL and
  reference word for word (3 scenarios pass; 5 deliberate faults caught, a 1 LSB phase increment error is below
  the table resolution). Bring-up stage `if` does the same comparison on the board.
- Not done: sweepd does not use the IF path yet; no FFT, no FIR after the CIC; no ADC adapter (AD9226 pins are
  still open). Nothing of this has run on the board.

## 2026-11-14 register map 1.1: ADS1115 reader in the PL, CE, register-only sweepd platform (for L: read)

- User: implement what is missing so sweepd runs, and read the detector in the PL (no software in the loop), keep
  PS push for bring-up. First board run of map 1.0 before this: 57 checks passed (`docs/ebaz-pl-measurements.md`).
- RTL: `ads1115_reader.sv` (I2C master, single shot per sample) = `DET_CFG.src = 3`; `ADC_CFG`, `ADC_I2C_DIV`,
  `ADC_T_CONV_US`, `ADC_STAT`, `ADF_PINS.ce`; CE and the I2C pins now go through `pin_mux` (PS I2C0 keeps the
  bus unless the engine owns the pins and src = 3). VERSION = 0x00010001. Spec sections 8a and 9.
- Built: WNS +1.91 ns, 1172 LUT (6.7 %), 1374 FF (3.9 %), 8.5 BRAM tiles (14 %), 0 critical warnings.
  **PS7 unchanged**: the new `ebaz_sadiy.bit.bin` loads at runtime on the current image, or put the new XSA /
  bitstream into BOOT.BIN (L).
- Software: `sw/sadiy_ebaz/platforms/ebaz_pl.py` (+ alias `ebaz.py`), `RegOffload.send_words / read_detector /
  configure_adc / set_ce / estimated_s`, `OffloadSweep` re-uploads after single actions. `sweepd --platform ebaz`
  on hardware now starts this backend (was: exit). No bench mode on EBAZ hardware yet (bench = None).
  L: I changed `src/sadiy/server/sweepd.py` (main) and `tests/test_gen_diagrams.py` (the "refuses ebaz" test now
  checks a clean failure without the board). S5's PS-only backend is no longer needed for sweeps.
- Verified: `test.sh` (723 pytest, lint, 5 of 5 testbenches incl. new `tb_adc`; 4 deliberate RTL faults in the
  reader are caught). Not verified: anything of this on the board (I2C levels and timing with the real ADS1115,
  CE with the adapter's jumper, sweepd end to end).
- Board: `rtl/scripts/make_bringup_pkg.sh`, then `./run.sh adc`, then `./sweepd.sh`.

## 2026-11-14 board bring-up script (user connected board + logic analyzer)

- `sw/tools/pl_bringup.py` (stages ident regs gen push owner ctrl lock; spi att for the LA), packaged by
  `rtl/scripts/make_bringup_pkg.sh` into `build/bringup-pkg/` with `run.sh`. Tests: `sw/tests/test_pl_bringup.py`
  (correct model passes, wrong results / lock flags / foreign core are detected). Usage: `handover-F2.md`.
  Not run on the board yet. Results go into `docs/ebaz-pl-measurements.md`.

## 2026-11-14 adapter LCD (ST7789), keys, LEDs for Linux, no PL logic (for session L: action needed)

- User: the LCD is a Sitronix ST7789, Linux should drive it, PL resources not wanted. Done in `rtl/fpga/`: PS SPI1 on
  EMIO (SCLK, MOSI, SS0 -> pads R19, P20, T20), EMIO GPIO 8 = `lcd_dc` (R18), 9 = `lcd_res` (N17). Linux GPIO lines
  62 / 63 (54 + n). LUT count unchanged (993), timing met (WNS +2.99 ns), pins placed on the right balls.
- Same day, user: keys and LEDs also for Linux. Adapter LEDs = EMIO 10..12 (Linux lines 64..66, OBUFT), keys = EMIO
  13..17 (lines 67..71, raw active-low pad level); `adapter_ui.sv` removed, no PL logic. EMIO width 16 -> 18. LUT 996,
  WNS +2.87 ns, pins verified in the placed IO report.
- **PS7 now differs from your Phase 1 by four keys:** `PCW_SPI1_PERIPHERAL_ENABLE=1`, `PCW_SPI1_SPI1_IO=EMIO`,
  `PCW_GPIO_EMIO_GPIO_WIDTH=18`, `PCW_GPIO_EMIO_GPIO_IO=18`. `check_ps7.sh` reports exactly these. Your boot image (FSBL / ps7_init / device tree) needs the same change, plus
  SPI1_MISO_I = 0 and SPI1_SS_I = 1 tie-offs (and the GPIO_0 port 18 bits wide), then an XSA and PetaLinux rebuild. Details, device-tree snippet and
  risks (panel size / RAM offset unknown): `docs/lcd-st7789.md`. Not tested on the board.

## 2026-11-14 adapter board: display, keys, LEDs for the PL (for session L: please read)

- User photo `docs/20261114_134742.heic` (main checkout) = HelloFPGA adapter "EBAZ4205_ZJB05". Its right-hand 2x10
  connector carries all 14 DATA2 control balls plus M19, N20, P18, M17 (DATA3), GND and 3V3. Table:
  `docs/pinmap.md`. Row 3 left reads "U20" on the silk but must be J20 (U20 is KEY3): verify on the board.
- New in `rtl/fpga/`: `constraints/adapter_ui.xdc` (LCD CS T20, DC R18, SCL R19, SDA P20, RES N17 (later moved to PS SPI1 / EMIO, see above); KEY1..5 T19, P19,
  U20, U19, V20 with pull-up; LED1..3 H18, K17, E19), `adapter_ui.sv`, ports in `ebaz_sadiy_top.sv`. Not driven yet.
  Rebuilt: all 13 pins placed on these balls, timing unchanged (WNS +3.36 ns), 0 critical warnings.
- These pins are NOT in `rtl/vivado/pins.toml` (the DATA1..3 connector pin numbers are not known). L: add them there
  when known, or tell me to keep them in `adapter_ui.xdc`. Your Phase 1 design is unaffected.
- CONFLICT: with this adapter H18, K17, E19 (LEDs), H16 / H17 (UART header), D19, C20, B19, F19 (HDMI) and D18
  (buzzer) are wired on the adapter, and all are planned `adc_*` balls on DATA1. The AD9226 cannot use DATA1 on this
  adapter. Free balls on the right connector: J18, M19, N20, P18, M17.

## 2026-11-14 F1 + F2 finished

Done
- Spec `docs/rtl-spec.md` (behaviour, register rules, how to change things: section 12). Handovers:
  `docs/handover-F1.md` (Python contracts, for S5 / S7 / S13), `docs/handover-F2.md` (build, load, what to measure).
- Register map `rtl/regmap/regmap.toml` v1.0 and generator `gen_regs.py` -> `axil_regs.sv`, `regs.py`, `regs.h`, `regmap.md`.
- RTL `rtl/src/`: `sadiy_top`, `sweep_seq`, `adf4351_spi`, `pe4302_mbb`, `det_sampler`, `pin_mux`, `sdp_ram`.
- Testbenches `rtl/sim/tb_*.sv` (4) and golden vectors from the Python drivers and model (`rtl/sim/vectors/`).
- Python (F1): `sw/sadiy_ebaz/` (contracts, `PlModel`, `RegOffload`, `OffloadSweep`, `platforms/fake_pl`), contract
  tests in `sw/tests/`, seam 1 in `core/sweep.py`, `server/sweepd.py`, `pyproject.toml`, `.gitignore`.
- Vivado: scripts in `rtl/fpga/`, project generated at `/media/patrik/Workspaces/HW/Vivado/EBAZ_SAdiy`.
  From EBAZ_extender only the PS7 settings and the Ethernet part (MII on EMIO, MDIO, 25 MHz PHY clock,
  constraints) were taken; no CAN, display, keys, LEDs, AXI GPIO or ILA.

Verified (run today)
- `rtl/scripts/test.sh`: generated files current, pytest 642 passed, verilator lint clean, xsim 4 of 4 testbenches pass.
  `tb_sweep` compares SPI words and results with the Python model's vectors. Breaking the RTL on purpose in
  9 ways made a testbench fail each time.
- `rtl/scripts/build_bit.sh`: WNS +3.36 ns, WHS +0.04 ns at 100 MHz; 992 LUT (5.6 %), 1181 FF (3.4 %),
  8.5 BRAM tiles (14 %), 0 DSP; 0 critical warnings. Outputs in `zynq-ebaz/build/fpga/` (git-ignored):
  `ebaz_sadiy.bit`, `ebaz_sadiy.bit.bin`, `ebaz_sadiy.xsa`, reports, `summary.txt`.
- `check_ps7.sh`: PS7 settings identical to L's Phase 1 (509 keys). `check_pins.sh`: pin snapshot identical to L's XDC.

Not verified
- Nothing has run on the board: runtime load of `ebaz_sadiy.bit.bin`, register access through UIO, the pins.
- ADF4351 timing on real hardware (SPI at 10 MHz, lock times). The timing register reset values are guesses.
- `Adf4351.registers()` contents are still unchecked against the datasheet (repo-wide open point, not RTL).

Open points / decisions for the user
- Merge: `git merge rtl` in the main checkout unblocks session L's S5 / S7 / S13 (sync point P1).
- L's `pins.toml` / XDC are not in this branch yet; the build uses a snapshot (`rtl/fpga/constraints/data2_pins.xdc`)
  until `linux` is merged, then the master file automatically.
- F3 (Stage B numerics) not started.

Scripts (`rtl/scripts/`, all take no arguments unless noted)
| Script | Does |
|---|---|
| `gen.sh [--check]` | regenerate register files and golden vectors (or check they are current) |
| `sim.sh [tb ...]` | xsim testbenches; `SIM_GUI=1 sim.sh tb_sweep` opens waveforms |
| `test.sh [--no-sim]` | gen check, pytest, lint, all testbenches |
| `create_project.sh [--force]` | create the Vivado project |
| `build_bit.sh` | synthesis to bitstream, `.bit.bin`, XSA, `summary.txt`; non-zero exit if timing fails |
| `check_pins.sh`, `check_ps7.sh` | compare pins / PS7 settings with session L's files |

## 2026-11-14 start
- Merged main (4c1164f) into `rtl` (fast-forward).
