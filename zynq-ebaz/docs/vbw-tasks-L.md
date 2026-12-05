# Tasks for session L (Linux, scripts, GUI). Written by L only. Plan: `vbw-plan.md`

States: open / in work / done / blocked.

## L1 VBW setting, no RTL change (state: open)
- New setting `vbw_hz` (default off = today's "Averages"): `[ad9226]` in `config/default.toml`, `sweepd` settable
  and in `status`, `protocol.py`, `sa_core.py` (also saved settings), GUI control with off / value.
- `IfSweep` computes it **after** auto RBW: `N = ceil(0.443 * fs / (cic_r * vbw_hz))`, limited to 1..4095.
- Report back and show in the GUI: effective VBW, `N`, and time per point `(skip + N) * cic_r / fs`. Say when the
  limit was hit.
- Check the run timeout and the self-test / virtual spectrum paths with large `N`.
- Done when: tests with the PL model and the offscreen GUI pass; user checks the noise trace on the board.

## L2 Time per point (state: open, needs the user at the bench)
- Script in `sw/tools/`: sweep time against points, `N`, `cic_r` and the `T_*` registers; separate retune / lock /
  settle from sampling and from Python overhead. Result in `docs/ebaz-pl-measurements.md`.

## L3 Several points per LO step (state: open, after R1)
- Planner: LO at the centre of a group of `m` points inside an IF window (config, start with +-1.5 MHz). With
  high-side injection `IF = LO - RF`, so the NCO step is negative; low side flips the sign (image reject).
- First entry of a group: SPI word, normal wait, `nco_restart`. Others: `spi_en = 0`, `no_wait`.
- `plan_chunks` must not split a group; copy the `unlocked` flag to the whole group; auto-ranging unchanged.
- Setting to switch it off. Hook for a level correction against IF offset (values come with calibration).
- Done when: PL model tests pass; on the board a 100 MHz tone reads the same as without grouping (state the
  difference), and the time per sweep is reported.

## L4 IIR video filter in script and GUI (state: open, after R2)
- Video mode sum / IIR, `k` derived from the VBW setting (about `fs / cic_r * 2^-k / (2 pi)`), `N` large enough
  to settle. Off unless `CAPS` has the bit.

## L5 Parallel down-converters (state: open, after R3 and L3)
- Planner uses `K` points per entry, result unpacking, register setup, chunk limits. Fall back to 1 channel.

## L6 FFT mode (state: open, after R4)
- Detector mode FFT in config, `sweepd` and GUI: LO steps by the usable span of a frame, bins stitched into the
  trace. RBW from the FFT (Hann: about `1.5 * fs / (cic_r * 2^logn)`); the point grid follows the bins.
- Correct the CIC droop across the used bins; limit the bins to the usable window; VBW = frames averaged.
- GUI shows the mode, RBW, VBW and sweep time.

## L7 Documents (state: open, with each task)
`docs/gui.md`, `docs/how-to-start.md`, README status table.

## Questions / notes for R
(none yet)
