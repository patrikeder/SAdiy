# Tasks for session R (RTL). Written by R only. Plan: `vbw-plan.md`

States: open / in work / done / blocked.

## R1 Several points per LO step (state: done: on the board)
- Table word 1, free bits: bit 6 `nco_restart` (this point uses `IF_NCO.inc`, not previous + step), bit 7
  `no_wait` (go from SPI straight to SAMPLE: no `T_MIN_US`, lock wait or `T_SETTLE_US`).
- `no_wait` is only valid with `spi_en = 0` and `att_en = 0`; otherwise it is ignored.
- `if_power.first` becomes `point_count == 0` or `nco_restart`.
- `unlocked` stays 0 for a `no_wait` point (software copies it from the first point of the group).
- Map 2.1, `CAPS` bit; `TableEntry` in `platform.py`, model, vectors, `rtl-spec.md` sections 6 and 8c.
- Done when: `test.sh` passes; flags 0 give bit-identical results; `tb_sweep` / `tb_if` cover a group with a
  negative step (high-side injection) and a restart; check that software of map 2.0 still accepts 2.1.
- Board (user, 2026-12-05, reported by L): the 2.1 bitstream runs, and so does the grouping with L3's software: levels
  within 0.13 dB of one LO setting per point at five IF offsets, sweeps 2.4 to 5.2 times faster, 0 unlocked
  (`ebaz-pl-measurements.md`). Not covered: a signal at a group boundary, levels near the floor, low-side LO. The first
  load attempt of the bitstream read 2.0, a later one worked; cause not established.

## R2 IIR video filter (state: dropped, user 2026-12-05: "stop and remove IIR if it makes thinks worse")
- New register: video mode (0 = sum as today, 1 = IIR) and `k` (0..15).
- IIR: `y` = first kept output, then `y += (p - y) >>> k` for the rest of the `N_AVG` outputs; the state is
  cleared at every point. Keep enough guard bits. Result in the same mantissa / exponent format; software then
  takes `n = 1`.
- Reference in `ifpath.py` first, then RTL, bit-exact in `tb_if`.
- Report the settling: `N_AVG` of about `5 * 2^k` or more is needed. Expect little gain over the sum in a
  stepped sweep.
- Prepared 2026-12-05: `rtl/dsp/video_iir.sv`, `if_power_x.sv`, `dspref.video_iir_ref`, `tb_dsp_ifx`.
- Why dropped: for the same `N_AVG` (same time per point) the IIR result scatters **more** than the sum, because it
  averages only about 2^(k+1) filter outputs (`dspref.video_iir_ref` on independent random power values: relative
  spread about 1.6 times the sum's at `N_AVG` = 5 * 2^k, 2 times at 10 * 2^k). The integration was started and taken
  out again before any commit; the engine and the register map stay at 2.2.

## R3 Parallel down-converter channels (state: in work: module tested, not integrated)
- `K` channels (parameter; propose 2 or 4 from the synthesis result), channel `n` at `inc + n * ch_step`.
- One `measure` entry gives `K` result words in channel order; `POINT_COUNT` advances by `K`; over-range per
  channel. `IF_NCO_STEP` is the advance per entry.
- Registers: number of active channels, `ch_step`; `K` readable in `CAPS`. 1 active channel = today.
- Squarers and accumulators may be time-shared after the decimation.
- Report LUT / DSP / BRAM / WNS for K = 2 and 4.
- Prepared 2026-12-05 (user's go for the code): `rtl/dsp/ddc_bank.sv`, `dspref.ddc_ref`, `tb_dsp_ddc`. Out of context:
  K = 2 3538 LUT, 8 DSP, 2 BRAM, WNS +0.68 ns; K = 4 7102 LUT, 16 DSP, 4 BRAM, +0.64 ns (today's `if_power` 1498 LUT).
  `K` for the bitstream is open: it wants the L2 numbers.

## R4 FFT mode (state: in work: module tested, not integrated)
- Export I / Q from `if_power` (`yi`, `yq`, `v5`), shift left by 4, feed `fft_r2`, power with `iq_power`,
  accumulate `N_AVG` frames per bin in BRAM (this is the VBW in FFT mode).
- Registers: enable, `logn`, `hann`, first bin, number of bins. Bins go to consecutive result words, in
  ascending frequency or with the order documented. `CAPS` gives the largest `logn` built.
- The CIC must keep running between frames (today `if_power` stops after `n_out`). `s_ready` is low while a frame
  is computed: each frame is made of contiguous samples, samples in between are dropped.
- `rtl-spec.md` documents bin order, scaling to input amplitude and the time per point. See `dsp-modules.md`,
  "What the integration still needs" (FIR is not part of this task).
- Done when: bit-exact against `fft_ref` through `sadiy_top`; BRAM and timing reported.
- Prepared 2026-12-05: `rtl/dsp/fft_mode.sv`, `dspref.fft_mode_ref`, `tb_dsp_fftmode` (with `if_power_x` in front, not
  through `sadiy_top`). 918 LUT, 14 BRAM tiles, 8 DSP, WNS +1.77 ns. The power sum is exact, `iq_power` is not used.

## Questions / notes for L
- 2026-12-05, **register map 2.2** (user's go for the integration, relayed by L; agreed in messages): capture first,
  with the 8192 entry sweep table in the same bitstream; `RESULT_AW` stays 12 until a point stores several words.
  Interface: `rtl-spec.md` 8e; `FEATURES` bit 4 `capture`; `PlModel` has it (a capture completes at once). L confirmed
  that the names match its tool. R2's `FEATURES` bit stays 1. **Board (user,
  2026-12-05, reported by L, `ebaz-pl-measurements.md`):** passed. Ramp 16384 samples in order; capture and swept reading
  agree to 0.1 dB at two levels; `CAPS` 8192 / 4096, 4001 points without groups in one table, 0 unlocked. Not tested:
  over-range at the ADC pin; the long sweep's reading at the 100 MHz point was not printed.
- 2.2 bitstream (ADC pads): `build/fpga_adc_map2.2/` in the R worktree, bit.bin md5 `db40273a...`.
- 2026-12-05: also prepared, not integrated (user): a raw ADC capture buffer (`adc_capture`; at integration it needs new
  registers and a script to read and show the samples) and proof that table 8192 / results 16384 work (`tb_depth`; the
  software reads the depths from `CAPS`).
- 2026-12-05: R2 .. R4 are prepared as standalone modules; integration is one step per board test (user). Interfaces
  and the proposed registers: `dsp-modules.md`, "Modules of the VBW plan". Nothing is allocated in `regmap.toml` yet.
- R1 interface (2026-12-05): `CAPS` has no free bit, so features are announced in a new register `FEATURES` (0x07C),
  bit 0 = `point_group`. A map 2.0 core reads 0 there. `nco_restart` counts on the `measure` entry of a point.
- `sw/tools/ebaz_pl_probe.py` wants the exact map version: with 2.1 software the deployed bitstream must be 2.1 too,
  or `fpga.sh` / `sweep.sh` stop. Your file, your decision. Answered by L: it stays strict.
- R1 bitstream (ADC pads, map 2.1): `build/fpga_adc_map2.1/` in the R worktree, bit.bin md5 `85232b70...`.
