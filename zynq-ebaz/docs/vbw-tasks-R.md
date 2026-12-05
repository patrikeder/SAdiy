# Tasks for session R (RTL). Written by R only. Plan: `vbw-plan.md`

States: open / in work / done / blocked.

## R1 Several points per LO step (state: done: merged; bitstream runs on the board, grouping only simulated)
- Table word 1, free bits: bit 6 `nco_restart` (this point uses `IF_NCO.inc`, not previous + step), bit 7
  `no_wait` (go from SPI straight to SAMPLE: no `T_MIN_US`, lock wait or `T_SETTLE_US`).
- `no_wait` is only valid with `spi_en = 0` and `att_en = 0`; otherwise it is ignored.
- `if_power.first` becomes `point_count == 0` or `nco_restart`.
- `unlocked` stays 0 for a `no_wait` point (software copies it from the first point of the group).
- Map 2.1, `CAPS` bit; `TableEntry` in `platform.py`, model, vectors, `rtl-spec.md` sections 6 and 8c.
- Done when: `test.sh` passes; flags 0 give bit-identical results; `tb_sweep` / `tb_if` cover a group with a
  negative step (high-side injection) and a restart; check that software of map 2.0 still accepts 2.1.
- Board (user, 2026-12-05, reported by L): the 2.1 bitstream runs, the sweep with VBW works. Level not compared with
  2.0. No software sets the new flags yet (L3), so only the path with grouping off has run. The first load attempt
  read 2.0, a later one worked; cause not established.

## R2 IIR video filter (state: open)
- New register: video mode (0 = sum as today, 1 = IIR) and `k` (0..15).
- IIR: `y` = first kept output, then `y += (p - y) >>> k` for the rest of the `N_AVG` outputs; the state is
  cleared at every point. Keep enough guard bits. Result in the same mantissa / exponent format; software then
  takes `n = 1`.
- Reference in `ifpath.py` first, then RTL, bit-exact in `tb_if`.
- Report the settling: `N_AVG` of about `5 * 2^k` or more is needed. Expect little gain over the sum in a
  stepped sweep.

## R3 Parallel down-converter channels (state: open, start only after the user's go)
- `K` channels (parameter; propose 2 or 4 from the synthesis result), channel `n` at `inc + n * ch_step`.
- One `measure` entry gives `K` result words in channel order; `POINT_COUNT` advances by `K`; over-range per
  channel. `IF_NCO_STEP` is the advance per entry.
- Registers: number of active channels, `ch_step`; `K` readable in `CAPS`. 1 active channel = today.
- Squarers and accumulators may be time-shared after the decimation.
- Report LUT / DSP / BRAM / WNS for K = 2 and 4.

## R4 FFT mode (state: open)
- Export I / Q from `if_power` (`yi`, `yq`, `v5`), shift left by 4, feed `fft_r2`, power with `iq_power`,
  accumulate `N_AVG` frames per bin in BRAM (this is the VBW in FFT mode).
- Registers: enable, `logn`, `hann`, first bin, number of bins. Bins go to consecutive result words, in
  ascending frequency or with the order documented. `CAPS` gives the largest `logn` built.
- The CIC must keep running between frames (today `if_power` stops after `n_out`). `s_ready` is low while a frame
  is computed: each frame is made of contiguous samples, samples in between are dropped.
- `rtl-spec.md` documents bin order, scaling to input amplitude and the time per point. See `dsp-modules.md`,
  "What the integration still needs" (FIR is not part of this task).
- Done when: bit-exact against `fft_ref` through `sadiy_top`; BRAM and timing reported.

## Questions / notes for L
- R1 interface (2026-12-05): `CAPS` has no free bit, so features are announced in a new register `FEATURES` (0x07C),
  bit 0 = `point_group`. A map 2.0 core reads 0 there. `nco_restart` counts on the `measure` entry of a point.
- `sw/tools/ebaz_pl_probe.py` wants the exact map version: with 2.1 software the deployed bitstream must be 2.1 too,
  or `fpga.sh` / `sweep.sh` stop. Your file, your decision. Answered by L: it stays strict.
- R1 bitstream (ADC pads, map 2.1): `build/fpga_adc_map2.1/` in the R worktree, bit.bin md5 `85232b70...`.
