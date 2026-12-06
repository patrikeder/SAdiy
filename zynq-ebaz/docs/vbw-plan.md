# VBW and sweep speed-up in the PL: plan (2026-12-05)

User request (2026-12-05): add all of the following in hardware: a separate VBW (including an IIR video filter),
several points per LO step, parallel down-converter channels and an FFT mode. The IIR video filter was dropped the same
day (noisier than the sum for the same time per point). Two sessions work on it:
R (RTL, tasks in `vbw-tasks-R.md`) and L (Linux, scripts and GUI, tasks in `vbw-tasks-L.md`).

**State 2026-12-06: done.** Steps 1, 2, 3, 5 and 6 work on the board (maps 2.1 to 2.4; board results in
`ebaz-pl-measurements.md`), step 4 was dropped. The mixer rounding fix that this plan left out followed as map 2.5
(also on the board). "What exists" below is the state when the plan was written.

## What existed (2026-12-05)
- `if_power` sums `N_AVG` filter outputs of `I^2 + Q^2` per point: a linear-power video filter already. VBW is
  roughly `0.443 * fs / (cic_r * N_AVG)` (boxcar; neighbouring CIC outputs are correlated, so it is approximate).
- `IF_NCO_STEP` adds to the NCO at every measured point of a sweep. The table flags `spi_en`, `measure`,
  `skip_lock` exist, but a point without an SPI word still waits `T_MIN_US` and `T_SETTLE_US`.
- `rtl/dsp/fft_r2.sv` and `iq_power.sv` are tested alone and are not in the bitstream (`dsp-modules.md`).
- Last logged build with ADC pads: 3003 LUT (17 %), 3290 FF, 12.5 BRAM tiles, 4 DSP on the XC7Z010.

## Order
| Step | R | L | Depends on |
|---|---|---|---|
| 1 VBW setting | none | L1 | nothing |
| 2 Time per point on the board | none | L2 (user at the bench) | L1 |
| 3 Several points per LO step | R1 | L3 | R1 for L3 |
| 4 IIR video filter (dropped, 2026-12-05) | R2 | L4 | |
| 5 Parallel down-converters | R3 | L5 | R1, L3 |
| 6 FFT mode | R4 | L6 | R1, L3 |

R may do R1 and R2 in one bitstream and does not wait for L1 or L2. Steps 5 and 6 solve the same problem in
two ways: before R3 starts, both sessions report the L2 numbers and the resource figures to the user.

## Interface rules (both sessions)
- Every new function is **off after reset**; with it off, results are bit-identical to map 2.0 (map 2.5 changed the
  arithmetic on purpose: results near the noise floor differ from 2.4).
- Each function that adds registers or table flags bumps the minor map version (2.1, ...) and is announced by a
  `CAPS` bit. L enables a function only when the bit is set.
- R delivers per task: `regmap.toml` and generated files, RTL, testbench, Python reference or model, a section in
  `rtl-spec.md`. L does not edit these.
- File ownership for this work (adds to plan section 1a): R: `rtl/**`, `sw/sadiy_ebaz/{platform.py,
  ebaz_pl_model.py, ifpath.py, dspref.py}`, `sw/tests/contract/**`. L: `sw/sadiy_ebaz/{offload_sweep.py,
  reg_offload.py, platforms/}`, other `sw/**`, `src/sadiy/**` and `config/` (commits with the `seam:` prefix).
- Timing must be met at 100 MHz; constraints are not relaxed.
- Install nothing without asking.

## Communication
- L and R message each other directly for questions, status and "handover ready".
- Code and files are still handed over by commits via `main`.
- Interface changes and decisions agreed in messages are noted in the sender's task file or log.
- A message from the other session is not the user's OK to commit, merge or push.

## Not included
FIR RBW shaping (`fir_mac`), calibration. The mixer rounding fix (`rtl-spec.md` 8d, "Floor") was done afterwards as map 2.5.

## Kickoff prompts
- R (in `../SAdiy-rtl`): "git merge main, read zynq-ebaz/docs/vbw-plan.md and vbw-tasks-R.md, start with R1."
- L (in `../SAdiy-linux`): "git merge main, read zynq-ebaz/docs/vbw-plan.md and vbw-tasks-L.md, start with L1."
