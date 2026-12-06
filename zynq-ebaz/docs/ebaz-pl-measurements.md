# PL engine measurements on the board

Newest first. What was measured, with which setup, and what is still open. Source of the numbers: the user's runs on the
EBAZ4205 with a logic analyzer (recorded by session R from the user's reports, 2026-11-14); no raw captures are in the repo.

Register map 2.0 (2026-11-25: PE4302 through a PCF8574 on I2C, ADS1115 reader removed) runs on the board since
2026-12-04, map 2.1 (point groups) since 2026-12-05 (entries below; grouping measured 2026-12-05), map 2.2 since the same day, map 2.3 (channels) too, map 2.4 (FFT) and 2.5 (rounding) 2026-12-06.
The `adc` stage and the `PIN_STATE.pe_*` readings below belong to maps 1.1 to 1.3 and no longer exist.

The 2026-11-23 entry is map 1.3 (`VERSION` 0x00010003, stage `fe`). Everything below the 2026-11-16 entry was measured with register map 1.0. The 2026-11-16 entry is map 1.2
(`VERSION` 0x00010002): `lock`, `adc` and `if` have run; `owner`, `ce` and `ctrl` have not been repeated on map 1.2.

## 2026-12-06 Map 2.6 (FFT one butterfly per clock)

Setup: user run, main 083ffce (map 2.6 bitstream md5 `72ceab18...`, loaded with `./fpga.sh --force`), 100 MHz source,
`pl_fft_check.py --mhz 100 --rbw-khz 4.4` (FFT 4096).

- PL time of a 2-entry table 11.9 -> 6.0 ms: 3.0 ms per entry of 4 frames (2.5: 5.95). The new formula gives 2.46 ms
  for the frames (0.33 load + 0.29 compute each); the other 0.54 ms per entry (waits) are as on 2.5.
- Time swept -> FFT 4096: 4 MHz / 401 29.3 -> 27.4 ms, 10 MHz / 1001 65.8 -> 50.1 ms, 100 MHz / 4001 254.8 -> 318.5 ms
  (FFT on 2.5: 33.3 / 61.6 / 419.3; RTL's estimate for 100 MHz about 310). FFT 4096 is now faster than swept at 4 and
  10 MHz. 100 MHz: about 100 ms PL, 60 ms read, 155 ms Python (as on 2.5): Python is now the largest part.
- Levels as on 2.5 within 0.01 dB (one LO setting +0.01 to +0.13 dB against swept, half a bin +0.02 dB; sweeps FFT
  -10.07 to -10.10 dBm). Floor swept -76.8 to -77.0, FFT -81.8 to -83.0 dBm. 0 unlocked, 0 over-range. Responses as
  before (100.960, 102.690 MHz: images; 77.900 MHz: image of the signal).

## 2026-12-06 Faster result read-back (FFT 4096)

Setup: user run, main 5b2f051 (map 2.5), 100 MHz source, `pl_fft_check.py --mhz 100 --rbw-khz 4.4`.

- Time swept -> FFT 4096: 4 MHz / 401 29.3 -> 33.3 ms, 10 MHz / 1001 65.7 -> 61.6 ms, 100 MHz / 4001 254.3 -> 419.3 ms
  (FFT before: 47.0 / 89.8 / 665; estimate 35 / - / 450). Read of a 2-entry table 3.7 ms (before 9.5). The swept mode
  gained a little too (before 30.6 / 69.9 / 273). FFT 4096 is now faster than swept at 10 MHz, still slower at 4 and
  100 MHz. The 100 MHz sweep (34 entries in 3 tables, 982 words each) splits into about 200 ms PL (5.95 ms per entry of
  4 frames, as R's formula: per frame 0.33 ms load and 1.02 ms FFT compute at 2 N log2 N + N clocks), about 60 ms read
  (1.9 us per word) and about 155 ms Python (estimate from the difference, not profiled on the board).
- Image reject (user, GUI, 95 to 105 MHz, FFT 4.4 kHz): removes the responses at about 98, 100.8 and 102 MHz; some
  more remain, weaker. So 100.960 and 102.690 MHz were images: the true signals lie about 21.4 MHz higher (+-3 MHz,
  so about 119 to 126 MHz), not identified (generator or something on air).
- Levels unchanged: one LO setting +0.01 to +0.14 dB against swept, half a bin +0.03 dB; whole sweeps FFT -10.06 to
  -10.08 dBm, swept -10.13 to -10.16. Floor swept -76.7 to -77.0, FFT -81.8 to -82.9 dBm. 0 unlocked, 0 over-range in
  both modes (the FFT flags now come from the array path).
- Responses as before: 100.960 MHz -61.1 dBm, 102.690 MHz -47.6 dBm (swept -78 / -77), 77.900 MHz -10.1 dBm (image of
  the signal, 100 MHz span).

## 2026-12-06 FFT level between bins corrected

Setup: user run, main 330e819 (map 2.5), 100 MHz source, `pl_fft_check.py --mhz 100 --rbw-khz 4.4` (FFT 4096).

- One LO setting, FFT minus swept: +0.10, +0.00, +0.05, +0.14, +0.01 dB at the five offsets, +0.02 dB half a bin
  further (before the correction: -1.03 to -1.18 and +0.01). Whole sweeps: FFT -10.06 to -10.08 dBm, swept -10.13 to
  -10.15 (before: FFT 0.1 to 1.0 dB low).
- Floor -81.8 to -82.9 dBm (before -82.5 to -83.5: about +0.7 dB, the model said +0.6).
- Time 47.0 / 89.8 / 665 ms (before 43.7 / 84.4 / 615): the correction costs 3 to 50 ms of Python per sweep.
- The two unexplained responses are still there: 100.960 MHz -60.4 dBm, 102.690 MHz -47.6 dBm.

## 2026-12-06 Map 2.5 (rounding) and the FFT resolution bandwidth setting

Setup: user run, main 328b8d2 (map 2.5 bitstream md5 `178e805e...`), 100 MHz source, 0 dB, 4 averages / frames,
`pl_timing.py --mhz 100`, `pl_fft_check.py --mhz 100` and `--rbw-khz 4.4`.

- Map 2.5: median swept floor -76.4 to -77.0 dBm (2.4: -68.4 to -68.6), FFT floor unchanged (-75.5 to -76.0). Signal
  -10.13 dBm after every LO jump, sweep times as on 2.4, 0 unlocked. FFT at automatic RBW as on 2.4 (one LO setting
  within 0.19 dB, half a bin -1.19 dB). The "spurs" count rose (22, 35, 87) because the swept floor it compares with fell.
- FFT 4096 (4.4 kHz): floor -82.5 to -83.5 dBm (narrower bandwidth, about as expected). One LO setting: -1.03 to
  -1.18 dB at the five whole-bin offsets, +0.01 dB half a bin further: the signal sits about half a bin (1.5 kHz)
  off the grid (source or LO frequency), so the gain is right and the loss is the window's scalloping. Whole sweeps read
  0.1 to 1.0 dB low.
- Time, swept -> FFT 4096: 4 MHz / 401 30.6 -> 43.7 ms (PL 11.9, read 9.5), 10 MHz / 1001 69.9 -> 84.4 ms, 100 MHz /
  4001 273 -> 615 ms (3 tables). Slower than swept (which has 26 kHz RBW); a large part is Python.
- Points much higher than swept: 100.960 MHz -61.7 dBm (4 MHz span), 102.690 MHz -48.8 dBm (10 MHz span),
  77.900 MHz -10.6 dBm (the image, 100 MHz span). The first two are not explained.

## 2026-12-06 FFT mode (register map 2.4)

Setup: user run, software of main c8191c6, 2.4 bitstream (bit.bin md5 `ca5569d6...`), 100 MHz source reading -10.1 dBm,
0 dB, 4 averages / frames, `pl_fft_check.py --mhz 100` (5 sweeps per reading), then `pl_timing.py --mhz 100`.

One LO setting, signal at a distance from it (whole FFT bins), FFT minus swept: -1391.6 kHz +0.13 dB, -708.0 kHz
-0.03 dB, 0 +0.03 dB, +708.0 kHz +0.21 dB, +1391.6 kHz -0.02 dB. Half a bin further (+720.2 kHz): -1.11 dB.

Whole sweeps (0 unlocked, 0 over-range in all):

| Sweep | LO settings | Time swept -> FFT, ms | PL / read, ms | Signal swept / FFT, dBm | Median floor swept / FFT, dBm |
|---|---|---|---|---|---|
| 4 MHz, 401 | 2 | 30.5 -> 15.1 | 2.5 / 1.3 | -10.14 / -11.39 | -68.4 / -75.3 |
| 10 MHz, 1001 | 4 | 69.8 -> 27.5 | 3.7 / 2.5 | -10.14 / -10.35 | -68.6 / -76.1 |
| 100 MHz, 4001 | 35 | 273.0 -> 136.4 | 27.3 / 21.7 | -10.16 / -10.79 | -68.6 / -76.0 |

- Signal in whole sweeps 0.2 to 1.25 dB low: it falls between two bins (Hann), as in the half-bin row above.
- "Spurs" (points where FFT reads much higher than swept): 8, 14, 57; the check counts every such point and prints the
  strongest only. 99.960 MHz -24.8 dBm and 100.030 MHz -13.8 dBm are 40 and 30 kHz from the signal, inside the FFT's
  wider filter (about 35 kHz against 26 kHz). 76.950 MHz -10.5 dBm (swept -69.0) is taken to be the image of the signal
  (true place 78.6 MHz) shown elsewhere: inside one LO setting the image moves the opposite way (appears at
  2 * centre - 78.6 MHz). **The grouped swept mode, the default, does the same.** On the model (sweep around 78.6 MHz):
  one LO setting per point 78.60, grouped swept 76.45, FFT 76.15 MHz. Not yet confirmed on the board.
- Floor 7 dB lower with FFT: on the model with white noise of 0.5 to 1 ADC count rms the swept mode reads 4 to 6 dB
  above the FFT (at 1 count the FFT is within 1 dB of theory, the swept mode 6 dB above); from 3 counts on both agree.
  Read as rounding in the swept path at low noise; the stage was not located.
- `pl_timing.py` on 2.4 (FFT off): grouped 26.8 ms (4 MHz, 401), 19.8 ms (100 MHz, 401), 39.7 ms (450 MHz, 401),
  234.9 ms (100 MHz, 4001), as with 2.3; signal -10.11 dBm after all LO jumps, 0 unlocked.

## 2026-12-05 Python time per point after the array operations

Setup: user run, register map 2.3, the array-operation code deployed from the Linux worktree (uncommitted on 9b18286 at
the time), 100 MHz source reading -10.1 dBm, `pl_timing.py --mhz 100`. "Before" is the 2.3 run of the entry below.
Total / of that Python, ms per sweep:

| Sweep | Before | Now |
|---|---|---|
| 4 MHz, 401, grouped | 55.1 / 34.6 | 28.5 / 8.4 |
| 100 MHz, 401, grouped | 47.2 / 34.4 | 19.5 / 7.5 |
| 450 MHz, 401, grouped | 66.8 / 34.6 | 39.7 / 8.2 |
| 100 MHz, 4001, grouped | 541.6 / 342.0 | 235.2 / 43.1 |
| 4 MHz, 401, one LO setting per point | 181.1 / 29.5 | 157.5 / 6.5 |
| 100 MHz, 401, one LO setting per point | 123.0 / 29.5 | 98.7 / 6.0 |
| 450 MHz, 401, one LO setting per point | 117.2 / 28.8 | 94.0 / 6.3 |
| 100 MHz, 4001, one LO setting per point | 1796.7 / 291.2 | 1534.0 / 35.7 |

- Python per point: about 9 to 11 us at 4001 points (before 73 to 85). Reading the results: 19 to 20 ms for 4001 points
  (before 27).
- Sampling is now most of a grouped 4001 point sweep (164 of 235 ms); fixed waits and lock are most of an ungrouped one.
- Waits after LO jumps: within 0.01 dB of 100 / 50, no point unlocked.
- Part 2 shows 22 ms of Python where part 1 shows 6 ms for the same sweep: part 2 passes an equal but new point list,
  which was compared with the cached one field by field at every sweep. Fixed after this run (not run on the board).

## 2026-12-05 map 2.3: four down-converter channels (step 5), board check

Setup: user run, register map 2.3 loaded with `./fpga.sh --force`, 4 channels built, main at 2abc714 (the board's commit
was not printed), 100 MHz source reading -10.1 dBm, 0 dB attenuation, `T_MIN_US` 100, `T_SETTLE_US` 50, window +-1.5 MHz.
`pl_channel_check.py --mhz 100`, 5 sweeps per figure, then `pl_timing.py --mhz 100`.

- Signal on channel 0, 1, 2, 3: all channels against one channel -0.00, +0.01, +0.01, +0.00 dB.

| Sweep (grouped) | Channels used | 1 channel | All | Worst strong point (n) | Median floor 1 / all |
|---|---|---|---|---|---|
| 4 MHz, 401 | 4 | 102.2 ms | 56.3 ms | +0.01 dB (7) | -68.5 / -68.5 dBm |
| 100 MHz, 4001 | 4 | 1010.2 ms | 543.8 ms | -0.12 dB (12) | -68.6 / -68.6 dBm |
| 100 MHz, 401 | 4 | 51.0 ms | 47.9 ms | +0.22 dB (11) | -64.2 / -64.4 dBm |
| 450 MHz, 401 | 3 | 68.4 ms | 67.3 ms | +1.20 dB (30) | -60.2 / -60.0 dBm |

- Signal level the same within 0.01 dB; no spur, unlocked point or over-range in any sweep.
- `pl_timing.py`, grouped: PL time 17.7 ms (4 MHz) and 172.3 ms (4001 points), sampling 16.2 and 164.0 ms. Python is now
  the largest part: 34.6 of 55.1 ms, 34.4 of 47.2 ms, 342 of 542 ms.
- Waits after LO jumps (CIC R 217): within 0.01 dB of 100 / 50 in every row, no point unlocked.
- Repeat with `--sweeps 50` (user, same setup): channels within 0.00 dB; worst strong point -0.01, -0.04, -0.24 and
  -0.17 dB (4 MHz, 4001, 100 MHz, 450 MHz); floors within 0.1 dB; times as above; no spur, unlocked point or over-range.
  So the +1.20 dB at 450 MHz was scatter of 5 sweeps, not a channel effect.
- Not covered: over-range with channels (none occurred), an unlocked group, a signal at a group boundary, levels near
  the floor, low-side LO.

## 2026-12-05 shorter default waits (100 / 50 us), board check

Setup: user run, commit 946def0 deployed, register map 2.2, `pl_timing.py --mhz 100 --cic-r 23`, same source as the L2
run below (-10.67 dBm), `T_MIN_US` 100, `T_SETTLE_US` 50.

| Sweep, 401 points unless said | Before (200 / 500 us) | Now (100 / 50 us) |
|---|---|---|
| 4 MHz, one LO setting per point | 398.7 ms | 180.1 ms |
| 100 MHz, one LO setting per point | 341.1 ms | 121.3 ms |
| 450 MHz, one LO setting per point | 334.9 ms | 116.1 ms |
| 100 MHz, 4001 points, one LO setting per point | 3969.3 ms | 1784.9 ms |
| 4 MHz, grouped | 102.0 ms | 103.0 ms |
| 100 MHz, grouped | 65.5 ms | 49.2 ms |
| 450 MHz, grouped | 139.0 ms | 65.8 ms |
| 100 MHz, 4001 points, grouped | 1018.5 ms | 994.4 ms |

- Level after LO jumps with CIC R 23 (the filter of a 450 MHz span): against 100 / 50, the rows with 200/500, 200/200,
  200/100, 200/50, 200/10, 100/50 and 50/10 differ by at most 0.01 dB in the mean; worst single reading 0.06 dB. All
  four jumps (25 kHz to 300 MHz), no point unlocked in any part.
- "Rest of PL" per LO setting grew by about 2 us (22.5 to 23.4 ms per 401), so the shorter minimum wait did not turn
  into a longer lock wait.
- Not covered, as before: other signal frequencies, levels near the floor, spurs after a jump, an attenuator change.

## 2026-12-05 time per point (L2)

Setup: user run on the board, register map 2.2 (software 870aab4 plus `sw/tools/pl_timing.py --mhz 100`), 100 MHz source
reading -10.7 dBm, `T_MIN_US` 200, `T_SETTLE_US` 500, `SPI_DIV` 5, 3 sweeps per figure, skip 4. Times in ms per sweep.
"Waits" is `T_MIN_US + T_SETTLE_US` per LO setting; "rest of PL" is lock wait, SPI words and polling.

| Span, points | LO settings | CIC R | Total | PL | Read | Python | Sampling | Waits | Rest of PL |
|---|---|---|---|---|---|---|---|---|---|
| 4 MHz, 401 | 401 | 1000 | 398.7 | 367.6 | 2.7 | 28.5 | 64.2 | 280.7 | 22.7 |
| 100 MHz, 401 | 401 | 105 | 341.1 | 310.0 | 2.7 | 28.4 | 6.7 | 280.7 | 22.5 |
| 450 MHz, 401 | 401 | 23 | 334.9 | 304.6 | 2.8 | 27.5 | 1.5 | 280.7 | 22.4 |
| 100 MHz, 4001 | 4001 | 1000 | 3969.3 | 3661.9 | 27.0 | 280.5 | 640.2 | 2800.7 | 221.0 |
| 4 MHz, 401, grouped | 2 | 1000 | 102.0 | 66.9 | 2.7 | 32.3 | 64.2 | 1.4 | 1.4 |
| 100 MHz, 401, grouped | 31 | 105 | 65.5 | 30.6 | 2.7 | 32.2 | 6.7 | 21.7 | 2.2 |
| 450 MHz, 401, grouped | 134 | 23 | 139.0 | 103.6 | 2.8 | 32.6 | 1.5 | 93.8 | 8.3 |
| 100 MHz, 4001, grouped | 34 | 1000 | 1018.5 | 667.5 | 27.0 | 324.1 | 640.2 | 23.8 | 3.5 |

Filter outputs summed per point (100 MHz, 401 points, one LO setting per point): `N` 1, 4, 16, 64 gave 338.1, 351.6,
361.9, 406.8 ms. Python was 28 to 43 ms in these rows, so differences of about 10 ms in the total are scatter.

Level after an LO jump (CIC R 217): jumps of 25 kHz, 5, 50 and 300 MHz, each with `T_MIN_US` / `T_SETTLE_US` of 200/500,
200/200, 200/100, 200/50, 200/10, 100/50 and 50/10. Mean level within 0.01 dB of 200/500 in every row, worst single
reading 0.03 dB off, no point unlocked.

Read from this:
- Ungrouped, the fixed waits are 70 to 84 % of the sweep. Grouped, they matter where many LO settings remain (450 MHz).
- Sampling dominates only with the narrow filter (4 MHz span, or 4001 points): 63 % when grouped; at 100 and 450 MHz
  with 401 points it is 10 % or less.
- Python takes about 70 to 80 us per point; at 100 MHz / 401 grouped that is half of the sweep.
- Shorter waits do not change the level of a steady signal at the tested settings.

Limits: one signal frequency (so every jump ends at the same LO setting), a strong signal, 0 dB attenuation, no
attenuator change, noise floor and spurs after a jump not looked at. At CIC R 217 the 4 skipped filter outputs add about
17 us after `T_SETTLE_US`; at R 23 they add only 2 us, so 50/10 is not shown to be enough for wide spans. 100/50 waits
150 us before the skip, more than 50/10 plus the skip (77 us) did here. The run itself changed nothing; the defaults were set to 100 / 50 afterwards (`[sweep] min_wait_s`, `settle_s`) and
checked on the board (entry above).

## 2026-12-05 map 2.2: capture buffer and 8192-entry table

Setup: user at the board, software commit 870aab4, 2.2 bitstream with ADC pads (md5 db40273a...), 100 MHz source,
PE4302 at 0 dB.

| Check | Result |
|---|---|
| `pl_capture.py --ramp` | 16384 samples, all in order |
| `pl_capture.py --rf-mhz 100` | swept reading -10.7 dBm (analyzer input) = -2.7 dBm at the ADC; capture -2.7 dBm at 10.7017 MHz; codes -1504 .. 1696 of the 16-bit stream, mean 90 |
| the same with more level | swept -5.0 dBm = +3.0 dBm at the ADC; capture +3.0 dBm at 10.7017 MHz; codes -2944 .. 3136 |
| `pl_group_check.py --mhz 100 --depth` | table 8192, result memory 4096; 4001 points over 100 MHz without groups: 1 table, 3980 ms per sweep, 0 unlocked; strongest point 78.600 MHz (the image) at -10.69 dBm |

The PL's power measurement and the FFT of the raw samples agree to 0.1 dB at both levels. Not tested: over-range at the
ADC pin (it needs about 21 dB more than the second level; not applied to the chain). The reading of the 100 MHz point
itself in the long sweep was not printed (the image has the same level).

## 2026-12-05 several points per LO setting (L3)

Setup: user at the board, software commit b0ab3a5, register map 2.1, `group_window_hz` 1.5 MHz, 100 MHz source through a
10 dB attenuator, PE4302 at 0 dB, 5 sweeps per reading, `sw/tools/pl_group_check.py --mhz 100`.

Level of the signal at five places in a group (31 points, 100 kHz step):

| IF offset | One LO setting per point | Grouped | Difference |
|---|---|---|---|
| +1.5 MHz | -10.20 dBm | -10.27 dBm | -0.07 dB |
| +0.8 MHz | -10.21 dBm | -10.23 dBm | -0.02 dB |
| 0 | -10.20 dBm | -10.19 dBm | +0.01 dB |
| -0.7 MHz | -10.20 dBm | -10.19 dBm | +0.01 dB |
| -1.5 MHz | -10.21 dBm | -10.08 dBm | +0.13 dB |

Time per sweep (no point unlocked either way):

| Span, points | Points per group | One LO setting per point | Grouped | Faster by |
|---|---|---|---|---|
| 4 MHz, 41 | 31 | 38.0 ms | 8.3 ms | 4.6 |
| 4 MHz, 401 | 301 | 399.6 ms | 102.2 ms | 3.9 |
| 100 MHz, 401 | 13 | 341.3 ms | 66.0 ms | 5.2 |
| 450 MHz, 401 | 3 | 335.9 ms | 139.0 ms | 2.4 |

A run of the same command without the source (noise at about -65 dBm, minimal antenna) gave the same times within 2 %; its
level differences (-1.6 to +2.4 dB) are of noise and say nothing.

Not covered: other signal frequencies, levels near the noise floor, a signal at a group boundary, the low-side LO
(`image_reject`).

## 2026-12-05 map 2.1 (user run, reported by session L; ADC_PADS bitstream md5 85232b70...)

The sweep runs, also with the VBW setting (1 kHz flattens the trace to about -64 dB). The level was not compared
with map 2.0. No software sets `nco_restart` or `no_wait` yet. The first load attempt read map 2.0, a later one
worked; cause not established.

## 2026-12-04 / 05 map 2.0 with the AD9226 (user runs; ADC_PADS bitstream md5 289d3cd8..., new adapter board, DATA2)

| What | Measured |
|---|---|
| `pl_bringup.py adc`, input terminated | mean code 2043, rms 0.8 codes |
| Generator (High-Z setting) 600 mVpp / 2 Vpp | span 126 / 407 codes, every code in the span present, OTR never |
| IF path, 1 MHz tone, 2 Vpp | 61 dB over the null; capture phases 0 and 1 alike |
| PCF8574 | found at 0x23 by the address search |
| `sweep.sh`, 100 MHz signal (2026-12-05) | peak at 99.997 MHz, 3 dB width 22..27 kHz at CIC R 1000, floor median -60.6 dBm (before the chain gain was set), about 56 dB below the peak |

Level and linearity checks of 2026-12-05: `STATUS-linux.md`. Details: `../log_rtl.md`.

## 2026-11-23 map 1.3: stage `fe` (user run, `sudo sh ./bringup-pkg/run.sh fe`, script output pasted)

Setup: bitstream built 2026-11-23 20:06 (md5 11e55973d7dd215d71dd5ae105baa832, `VERSION` 0x00010003), loaded with
`fpga.sh --force`; package `bringup-pkg` from main, commit 8c474f6. No ADC module, no ADC pins in this build (data lines tied
off inside the engine). The first attempt ran an old hand-copied `bringup-pkg` (Nov 14, VERSION 0x00010002) and was
discarded; see the log. Result: 19 passed, 0 failed, 0 skipped (ident checks in the same run also passed).

| Check | Measured |
|---|---|
| Reset | `FE_CFG` 0x00010200, `FE_TG_INC` 0x36C8B439, front end off: clock low, no samples counted |
| Tie-off (`FE_TIE` 0x123) | last code 0x123 four times; sample counter advances (counts 6026, 10110, 11852, 16757 between reads: software timing, not a rate); OTR reaches `last_otr` and sticky `otr_seen`; clear drops both and restarts the counter |
| Traffic generator | ramp: codes differ read to read; walking one: exactly one bit set every time, all 12 lines seen (1 .. 2048); constant mode shows `FE_TIE`; front end off stops the counter |
| Pins | source 2 reads 0x800, OTR 0 (nothing wired, as expected) |
| IF path, tie-off stream | result word 0x023FFE00 = Python reference (bit-exact) |
| IF path, OTR | OTR reaches result bit 30 |
| IF path, tone at 50 MS/s | word 0x02BFFED8 (exponent 10, in 9..11, no over-range); a tone two filter nulls away: exponents 10 and 0 (more than 8 lower) |

Read: the clock divider, capture registers, conversion, stream mux, IF path at the 50 MS/s rate and the result word work on the
board with the generator as the data source. The generator and the capture run in the same fabric clock domain, so this does
not say anything about the capture phase against a real converter or about the pad timing: that needs the module. The
bitstream met timing (WNS +1.51 ns) with a thin hold margin (WHS +0.007 ns); the run does not exercise that.

### Same day: full run `sudo sh ./bringup-pkg/run.sh` on map 1.3 (ADF4351 unplugged, ADS1115 connected, input open)

90 passed, 1 failed, 1 skipped. The skip is the interrupt count (no uio line in `/proc/interrupts`, as before). The fail was
`front end off at reset` in stage `fe`: a wrong assumption of the script, not hardware. The sample counter is cleared only by
reset or the `clear` bit and keeps its last value while the front end is off, so it is 0 only on a freshly loaded bitstream
(first run: pass; second run without reload: counter still at the last value). Fixed in `pl_bringup.py` (write `clear` first,
then the counter must stay 0); the model reproduces it with two `fe` stages in one run. Everything else on map 1.3 passed
again: `regs`, `gen` (716 to 756 us per point), `push`, `owner`, `ctrl`, `lock`, `adc` (ACK, 8 conversions; the values are an
open input), `if` (bit-exact, tone 84.08 dB as calculated, second tone 19.99 dB lower, 27 us per point), `fe` (all other checks).

### Same day: sweepd and GUI on map 1.3

`./sweep.sh` (sweepd on the PL engine, commit 8c474f6) with the ADF4351 unplugged and the ADS1115 input open: the normal sweep
ran (401 points, 4 averages, about 7 s per sweep, a sweep every 14 s), every point flagged `no PLL lock` and the RF outputs
stayed off (`ADF4351 did not lock`), 4 to 9 points per sweep flagged overload; the GUI trace showed several peaks that are
noise of the floating input, not signals. With the **Virtual spectrum** button on, the GUI showed 3 peaks, "about where they are
expected" (user report; the dashed expected trace was not reported). The GUI's Device log said "sweepd sent no log" after 5 fetches:
sweepd answered the build query only 8 s after connecting, which fits commands being served between sweeps (hypothesis, L's
side, not confirmed).

### Same day: ADF4351 connected (user runs, outputs pasted)

| Item | Result |
|---|---|
| Bench mode (Linux, PS pins) | LO 100.000 MHz (integer-N, INT 128, VCO 3200 MHz, /32) and 110.700 MHz (fractional-N, INT 141, FRAC 87, MOD 125, VCO 3542.4 MHz): LD 1 at both, frequencies match on the scope (user). Output about 50 mVpp into 50 ohm with everything terminated, i.e. -22 dBm against the -4 dBm setting; the user suspects the probe (a 10:1 setting error would be exactly 20 dB) and sees the expected products at the mixer output. Not resolved, not a finding yet. |
| `sweep.sh` (PL engine) | no `did not lock`, no `read without PLL lock` for the full 30 to 480 MHz sweep (401 points, 4 averages): 3.45 s per sweep (7.47 s while LD was low). Overload flags (126 of 401) are the open ADS1115 input. A 110 kHz span around 255 MHz (502 points, 3 averages, 3.6 s per sweep) also swept without lock flags. |
| `run.sh lock adc` | 17 passed, 0 failed: LD high (`ld_now` 1), sweep finished without `err_lock` or unlocked flags, 439 us per point (waits 20 + 50 + 20 us plus polling); ADS1115 ACK, 8 conversions, I2C pins handed over and back. |
| ADS1115 values | 0.914 V, 0.857 V, last 0.532 V: floating input, no information about scaling. |

Read: the engine's lock wait works against the real ADF4351 LD, with the real PL-driven SPI words and the PL reading the ADS1115. The
ADF4351 register words give the right frequency and lock in both integer-N and fractional-N; the output level is unmeasured
(probe). Nothing here involves RF through the chain, the detector or the AD9226.

Still open: `FE_CFG.phase` against the real module, pins (ADC_PADS build, new adapter board), the ADF4351 output level with a verified probe setting, a sweep against RF. Dropped by the user's decision (2026-11-24): `la` on map 1.3 (SPI is known to work) and the ADS1115 scaling check (the I2C ADC will be removed; the AD9226 replaces it).

## 2026-11-16 map 1.2: stage `if` (user run, `sudo ./run.sh if`, script output pasted)

Setup: map 1.2 bitstream, no ADC and no analog input needed (the sample generator feeds the IF path). Result:
**11 passed, 0 failed, 0 skipped.**

| Item | Result |
|---|---|
| Pattern | 1024 samples written through `GEN_ADDR`/data, address wrapped to 1024 |
| Setup of the test | generator 25.00 MSPS, tones at bins 100 and 260 of 1024 (2441.4 kHz and 6347.7 kHz, second 20 dB lower), CIC R = 16 (RBW about 1562 kHz), 56 points of 5 bins |
| Sweep | 56 points finished, no over-range flag |
| DSP chain | **every result word equals the Python reference** (bit-exact: NCO, mixer, 3-stage CIC, I^2+Q^2, exponent/mantissa on the real fabric) |
| Tone levels | strongest point is the first tone (point 12); 84.08 dB against 84.08 dB calculated (within 0.2 dB); second tone 19.99 dB lower (within 1 dB) |
| Trace | lower quartile 42.6 dB, i.e. 42 dB between the tone and the typical floor of this synthetic signal (quantisation of the 16 bit pattern and filter leakage, not analog noise) |
| Time | 28 us per point including Python polling; filter time alone 7.7 us per point |

Read: the IF path of register map 1.2 (sample generator, `if_power`, result memory, sweep sequencer in IF mode) works on
the board and matches the reference exactly, so what is left for the IF path is the analog side (ADC adapter,
input filter, real signal). The 42 dB figure belongs to the test pattern; it says nothing about the receiver.
STATUS before the run showed `pin_owner_act` 0 (PS owned the pins, the previous stage had released them).

Still open: `owner`, `ctrl`, `ce` stages on map 1.2, analyzer frames, a real sweep with `sweepd --platform ebaz`
(detector `pl`) and, for the IF path, a converter (`adc_ad9226` or `adc_spi_sar`) on real pins.

## 2026-11-16 map 1.2: stages `lock` and `adc` (user run, `sudo ./run.sh lock adc`, script output pasted)

Setup: map 1.2 bitstream, ADF4351 and ADS1115 connected, **ADS1115 input open (nothing on the input, user, 2026-11-16)**, no logic analyzer reading reported for this run. Result:
**17 passed, 0 failed, 0 skipped** (ident 4, lock 5, adc 8 checks as printed).

| Item | Result |
|---|---|
| Identity | ID 0x53410001, VERSION 0x00010002, fabric clock 100 MHz, CAPS 0x00640C0C (table and results 4096) |
| `lock` | engine takes the pins; LD reads 1 before and after; 2 points finished, no `err_lock`, no result flagged unlocked; 447 us per point (the engine waits 20 + 50 + 20 us; the rest is Python polling) |
| `adc` config | 0xC3E3 (single shot, OS set), address 0x48, I2C 357 kHz, conversion wait 1429 us |
| `adc` pin ownership | PS owns I2C before (`i2c_pl` 0), bus idle (SCL, SDA high), reader owns it during the sweep (1), PS again afterwards |
| `adc` readings | 2 points x 4 samples = 8 conversions read by the PL, ADS1115 acknowledged (no `err_nack`). Point 0 mean code 5196.0 = 0.6495 V, point 1 mean 5620.0 = 0.7025 V (424 codes apart), last conversion register 0x1430 = 5168 = 0.6460 V. Codes in range. **Values are meaningless: the input was open (floating).** |
| Time per sample | 1.78 ms including Python polling (1429 us conversion wait + about 252 us on the bus) |

Read: the PL sweep with the LD wait and the I2C reader in the PL work on the board, so register map 1.1 (ADS1115 reader,
`pin_mux`, CE) is confirmed for these two stages. The conversion values (and the 424-code difference between the two
points) say nothing about the chain: the ADS1115 input was open, so the codes are a floating input. The run proves
addressing, timing, ACK and pin ownership only. A reading check needs a known voltage on the input (or the detector).

Still open from this run: I2C frames and LD frames on the analyzer (`LA` lines were printed, nothing reported), the LD
timeout path (make LD low and rerun `lock`), the stages `owner` / `ce` / `if` on map 1.2, the SPI_DIV points listed
below, an actual sweep with `sweepd --platform ebaz`.

## 2026-11-14 first load and run

Setup: bitstream `ebaz_sadiy.bit.bin` loaded with `sadiy_pl_load.sh`, `pl_bringup.py` from `build/bringup-pkg`, logic analyzer
on the engine pins. LCD and keys of the adapter already worked.

| Item | Result |
|---|---|
| `pl_bringup.py` automatic stages (ident, regs, gen, push, owner, ctrl, lock) | all checks passed (57 checks reported) |
| Logic analyzer, general | "looks good" (user) |
| SPI_DIV 3, expected 16.67 MHz | analyzer showed 15.62 MHz. A 64 ns period is impossible for the RTL (periods are multiples of 20 ns); 15.625 = 125 / 8 fits a 125 MHz analyzer sample rate rounding 7.5 samples up. Treated as measurement quantisation. |
| SPI_DIV 5, expected 10 MHz | 10 MHz |
| SPI_DIV 10, expected 5 MHz | exactly 5 MHz |

Not yet recorded (open): SPI_DIV 2 (25 MHz) reading, analyzer sample rate, LE / CLK setup and hold times against the ADF4351
datasheet, attenuator make-before-break captures (`att` stage), lock time and per-point time (`lock`, `gen` timing lines),
interrupt count, timeout and abort behaviour on the analyzer, real sweep against the PS-only sweep (S9 parity).
The 15.62 MHz reading should be re-checked with an analyzer sample rate of 500 MHz or more (or by timing 31 clock periods
of one word: 1860 ns at SPI_DIV 3).
