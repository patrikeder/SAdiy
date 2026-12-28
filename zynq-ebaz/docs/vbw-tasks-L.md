# Tasks for session L (Linux, scripts, GUI). Written by L only. Plan: `vbw-plan.md`

States: open / in work / done / blocked.

## L1 VBW setting, no RTL change (state: done)
- New setting `vbw_hz` (default off = today's "Averages"): `[ad9226]` in `config/default.toml`, `sweepd` settable
  and in `status`, `protocol.py`, `sa_core.py` (also saved settings), GUI control with off / value.
- `IfSweep` computes it **after** auto RBW: `N = ceil(0.443 * fs / (cic_r * vbw_hz))`, limited to 1..4095.
- Report back and show in the GUI: effective VBW, `N`, and time per point `(skip + N) * cic_r / fs`. Say when the
  limit was hit.
- Check the run timeout and the self-test / virtual spectrum paths with large `N`.
- Done when: tests with the PL model and the offscreen GUI pass; user checks the noise trace on the board.
- Done 2026-12-05: `vbw_hz` (0 = off) in `[ad9226]`, `sweepd` set / status / frame header "vbw", GUI "VBW" control
  and readout, saved settings. `IfSweep` / `vbw_count` compute `N` after auto RBW. Run timeout already scales with `N`
  (accumulator of `if_power` is wide enough for 4095). Self-test and virtual spectrum do not use VBW.
- Board check (user, 2026-12-05, map 2.1 bitstream): VBW works; 1 kHz flattens the trace to about -64 dB.
- Limit found: `sweepd` answers commands only between sweeps, so with large `N` Stop and settings wait for the
  sweep end and the GUI may show "no reply" (warning in the log above 5 s per sweep). Not changed.

## L2 Time per point (state: done)
- Script in `sw/tools/`: sweep time against points, `N`, `cic_r` and the `T_*` registers; separate retune / lock /
  settle from sampling and from Python overhead. Result in `docs/ebaz-pl-measurements.md`.

- Script `sw/tools/pl_timing.py [--mhz 100]` (2026-12-05, tested on the PL model): sweep times split into PL, read back,
  Python, sampling and fixed waits; effect of `N`; level after LO jumps with shorter `T_MIN_US` / `T_SETTLE_US`.
- Board run (user, 2026-12-05): fixed waits are 70 to 84 % of an ungrouped sweep; a steady signal reads the same down to
  50 / 10 us; sampling dominates only with the narrow filter. Numbers and limits in `docs/ebaz-pl-measurements.md`.
- 2026-12-05 (user's yes): default waits 100 / 50 us (`[sweep] min_wait_s`, new, and `settle_s`); passed on the board (user, 2026-12-05).
  Open, not started: Python time per point.

## L3 Several points per LO step (state: done)
- Planner: LO at the centre of a group of `m` points inside an IF window (config, start with +-1.5 MHz). With
  high-side injection `IF = LO - RF`, so the NCO step is negative; low side flips the sign (image reject).
- First entry of a group: SPI word, normal wait, `nco_restart`. Others: `spi_en = 0`, `no_wait`.
- `plan_chunks` must not split a group; copy the `unlocked` flag to the whole group; auto-ranging unchanged.
- Setting to switch it off. Hook for a level correction against IF offset (values come with calibration).
- Done when: PL model tests pass; on the board a 100 MHz tone reads the same as without grouping (state the
  difference), and the time per sweep is reported.

- Done 2026-12-05: `offload_sweep.group_points` and `IfSweep` (`[ad9226] group_window_hz`, half width, default
  1.5 MHz in `default.toml`, 0 or missing = off), gated on `FEATURES.point_group`; every group start has
  `nco_restart`; `plan_chunks(sizes=)` keeps a group in one table; `unlocked` copied; both LO sides; correction hook
  `IfSweep.if_response`. Model: grouped and ungrouped agree within 0.03 dB down to 38 dB below a tone.
- Board check (user, 2026-12-05, `sw/tools/pl_group_check.py --mhz 100`): grouped reads within 0.13 dB of one LO setting
  per point at five IF offsets; sweeps 2.4 to 5.2 times faster, no unlocked points. Numbers in
  `docs/ebaz-pl-measurements.md`. Grouping stays on by default.

## Capture buffer and 8192-entry table (map 2.2; first steps of R's integration table) (state: done)
- Software done: `RegOffload.capture`, `sw/tools/pl_capture.py`, `sadiy_ebaz/capture.py` (report, `.npz`),
  `sw/pc/show_capture.py`, `pl_group_check.py --depth`. Tested on the PL model.
- Board (user, 2026-12-05): ramp in order; tone through the chain reads the same from the capture and from the sweep
  (0.1 dB) at two levels; 4001 points run as one table. Over-range at the ADC pin not tested. Numbers in
  `docs/ebaz-pl-measurements.md`.
- Copy a capture to the PC with `scp` and look at it: `python zynq-ebaz/sw/pc/show_capture.py <file>`.

## L4 IIR video filter in script and GUI (state: dropped, user 2026-12-05)
- Dropped together with R2 (user to R: stop and remove IIR if it makes things worse; relayed by R). It does: on noise,
  at the same time per point, it scatters more than the VBW sum (about 1.6x at N = 5*2^k, 2x at 10*2^k).
- No map 2.3, no `IF_VIDEO`, no `FEATURES.video_iir`; nothing was written in this lane. VBW stays the sum of L1.

## L5 Parallel down-converters (state: done: on the board)
- Planner uses `K` points per entry, result unpacking, register setup, chunk limits. Fall back to 1 channel.
- Done in software (2026-12-05, against RTL's map 2.3 messages): `[ad9226] channels` (default 4, 1 = off); inside a point
  group `min(channels, k, group size)` channels, one entry per that many points, surplus words dropped, result memory
  limit counted in words; `DDC.n_ch` set back to 1 after every sweep and at start (all other users of the IF path expect
  one word per entry). Without the `FEATURES.channels` bit nothing changes. Ungrouped sweeps use one channel.
- Tests: `test_channels.py`, on RTL's model of map 2.3.
- Board (user, 2026-12-05, `ebaz-pl-measurements.md`): passed. All 4 channels within 0.01 dB; 4 MHz / 401 points
  102 -> 56 ms, 4001 points 1010 -> 544 ms; wide spans gain little; no unlocked point or spur. With 50 sweeps
  every strong point is within 0.25 dB (the +1.2 dB of the 5-sweep run at 450 MHz was scatter).

## Python time per point (state: done: on the board)
- After L5 the largest part of a grouped sweep (34.6 of 55.1 ms, 342 of 542 ms for 4001 points).
- `SweepEngine` evaluates offload results as arrays, `IfSweep` converts them to dBm as arrays and keeps the grouping
  between sweeps. On the PC: levels, flags, counts and auto-range peak identical to before (random results, 20848
  points); PC profile about 4 times less time per point at 4001 points, 2.7 times at 401 grouped.
- Board (user, 2026-12-05, `ebaz-pl-measurements.md`): about 9 to 11 us per point at 4001 points (before 73 to 85);
  grouped 100 MHz / 401 points 47 -> 20 ms, 4001 points 542 -> 235 ms.
- After that run: equal point lists made of new objects no longer cost a field-by-field comparison at every sweep.

## L6 FFT mode (state: runs on the board 2026-12-06, off by default; open: level between bins, images)
- Board (user, 2026-12-06, `ebaz-pl-measurements.md`): one LO setting within 0.21 dB of swept at five offsets; whole
  sweeps 2.0 to 2.5 times faster (273 -> 136 ms at 100 MHz / 4001); 0 unlocked; normal sweep unchanged on 2.4.
- `fft_rbw_hz` / GUI "FFT RBW" (2026-12-06, user's wish: automatic stops at 512 and hides detail): FFT mode only, 0 = auto.
  `pl_fft_check.py --rbw-khz`. On the board 2026-12-06: works, 4096 slower than swept (Python).
- 2026-12-06: the level between bins is corrected (`fft_plan.scallop_corrected`, from the ratio of the peak and its
  stronger neighbour; model: within 0.05 dB at any position, noise floor +0.6 dB at 4096). Board 2026-12-06: within 0.14 dB of swept at 4096, floor +0.7 dB.
- Open (before that fix): signal reads up to 1.25 dB low between bins; an image of a strong signal is shown at the wrong frequency (the
  grouped swept mode too, since L3); `pl_fft_check.py` counted the signal's skirt and images as "spurs" (lists them apart since 2026-12-27).
- 2026-12-06, in the sweep: `reg_offload.set_fft`, `IfSweep(fft=)` (`[ad9226] fft`, default off; used up to 100 kHz point
  spacing, window +-1.5 MHz, R 4, Hann, frames = Averages or from the VBW), `sweepd` set / status "fft", GUI checkbox
  "FFT for narrow steps", saved settings. Tests: `test_fft_sweep.py`, on R's model of map 2.4, both LO sides.
- Board check: `sw/tools/pl_fft_check.py --mhz 100` (level at five places in the window against the swept mode and
  half a bin off; whole sweeps: time, floor, spurs). The default is the user's decision.
- 2026-12-06, `sadiy_ebaz/fft_plan.py` (`test_fft_plan.py`, against `dspref.fft_mode_ref`): LO settings, words per
  point (strongest bin within half a point spacing), CIC droop, level scaling, time per entry, frames for a VBW.
  (State of that day, before the sweep used it.)
- Planned for the board sweeps (4 frames; PL by R's time formula with 205 us waits assumed, read-back 5 us per word;
  Python not included): 4 MHz / 401: 2 LO settings, 1.5 + 1.2 ms; 100 MHz / 4001: 35, 27 + 21 ms; 100 MHz / 401: 45,
  12 + 3 ms; 450 MHz / 401: 401, 104 + 28 ms. So FFT mode should fall back to the swept mode for coarse spacing: no
  gain at 100 MHz / 401 (the estimate below said a little) and clearly slower at 450 MHz / 401.
- Estimated gain, not measured (basis: grouped board times of 2.3, 512 bins, CIC R 4, about 4 frames): 100 MHz / 4001
  points 235 -> 50..60 ms; 4 MHz / 401 28.5 -> about 10 ms; 100 MHz / 401 little; 450 MHz / 401 none.
- Detector mode FFT in config, `sweepd` and GUI: LO steps by the usable span of a frame, bins stitched into the
  trace. RBW from the FFT (Hann: about `1.5 * fs / (cic_r * 2^logn)`); the point grid follows the bins.
- Correct the CIC droop across the used bins; limit the bins to the usable window; VBW = frames averaged.
- GUI shows the mode, RBW, VBW and sweep time.

## L7 Documents (state: open, with each task)
`docs/gui.md`, `docs/how-to-start.md`, README status table.

## Questions / notes for R
- 2026-12-05, answer to R's interface message on R1: `ebaz_pl_probe.py` **stays strict** (version must equal the
  software's). `fpga.sh` then loads the deployed bitstream when the PL holds another one (e.g. the boot image's 2.0).
  So "handover ready" of R1 includes a built 2.1 bitstream.
- L3 / L4 use R's read-only `FEATURES` register (0x07C, bit 0 point_group; the IIR bit is not used, L4 dropped) as the switch, not a `CAPS`
  bit as `vbw-plan.md` says. `configure_if` must then write `IF_NCO_STEP`.
- Open (L): `deploy_to_board.sh` takes `zynq-ebaz/build/fpga/ebaz_sadiy.bit.bin` of the checkout it runs from before
  R's worktree build; an old file there would be deployed instead of R's new one (main's holds the 2.1 build since R's
  R1 handover of 2026-12-05). Use
  `BITSTREAM=<file>` until this is changed.
- 2026-12-05, user TODO (`hw/todo-parts.md` item 11): a second ADF4351 as tracking generator needs an LE select per table
  entry. R's answer by message: W1 bit 12 = word for the second chip, table RAM widens from 44 bit; second LE through the
  pin mux, own LD if waited for. Not designed; needs the user's go and a free ball.
- 2026-12-05, requirements for R4 sent to R by message: CIC R down to 4 in free run (third-order CIC over +-1.5 MHz:
  R 4 droop 0.6 dB, alias at the window edge -50 dB; R 8: 2.5 dB and -30 dB); one measure entry per LO setting with
  `n_bins` words, unlocked / over-range per word, NCO fixed, channel 0; ascending IF order; `IF_SKIP` once per entry;
  scaling and time per entry documented; off after reset, `FEATURES` bit, largest `logn` readable; `PlModel` support.
- 2026-12-05, R's answer (proposal until it is in `regmap.toml`): map 2.4, `FEATURES` bit 3 `fft`; `FFT` 0x0E8 {enable
  [0], hann [1], logn [7:4] rw; logn_max [11:8] ro}; `FFT_BINS` 0x0EC {first [11:0], n [28:16]}; frames = `N_AVG`;
  points 1..5 and 7 of the list above accepted. L answered: the layout is fine and `logn` 10 (1024) is enough (12.2 kHz
  bins at R 4); the largest frame is the user's choice in R's session.
- 2026-12-05, R started R4 on the user's word: largest frame 4096 (`logn` 12), `result_aw` 14 (user's choice); register
  layout as proposed, names and bits to be confirmed when `regmap.toml` and the model are done.

