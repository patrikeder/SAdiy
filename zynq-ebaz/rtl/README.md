# zynq-ebaz/rtl

FPGA side of the EBAZ4205 port. Start with `../docs/rtl-spec.md` (what the logic does, section 12: how to change
it) and `../log_rtl.md` (state). `src/` (the engine, in the bitstream), `dsp/` (DSP modules, see
`../docs/dsp-modules.md`; in the bitstream: `adc_ad9226`, `adc_capture`, `if_power_x`, `ddc_bank`, `fft_mode`, `fft_r2`,
`fft_twiddle_rom`, `tdp_ram`; standalone only: `fir_mac`, `iq_power`, `adc_spi_sar`), `sim/`, `regmap/`, `fpga/`, `scripts/` belong to the RTL lane;
`vivado/` (Phase 1, `pins.toml`) belongs to the Linux lane.
`src/if_power.sv` is not instantiated any more (`ddc_bank` took its place in map 2.3); it stays as the reference that
`tb_dsp_ifx` runs `if_power_x` against, and gets the same arithmetic changes.

```
scripts/test.sh        # everything that needs no hardware
scripts/build_bit.sh   # bitstream, output in ../build/fpga/ (default build: no ADC pads)
scripts/synth_dsp.sh   # standalone DSP modules, out-of-context build, output in ../build/dsp/
scripts/make_bringup_pkg.sh   # what the board needs: bitstream, pl_bringup.py, sweepd launcher
python3 scripts/gen_blockdiagram.py   # ../docs/blockdiagram.svg (hand-laid-out: edit the script when the design changes)
python3 scripts/gen_pinmap.py         # ../docs/pinmap.md and the pin figures
```

The board runs a build **with the ADC pads** (the AD9226 is wired to DATA2). Its own project and output folder:

```
SADIY_ADC_PADS=1 SADIY_VIVADO_DIR=<..>/EBAZ_SAdiy_adc scripts/create_project.sh   # once
SADIY_VIVADO_DIR=<..>/EBAZ_SAdiy_adc SADIY_FPGA_OUT=<out> scripts/build_bit.sh
```

A project made before a source file was added does not list it (map 2.2 added `dsp/adc_capture.sv`, 2.3 and 2.4 more): make a new project
then (another `SADIY_VIVADO_DIR`).

`sw/deploy/deploy_to_board.sh` takes the bitstream from `build/fpga/` of the checkout it runs from: put the ADC pads build
there (main checkout), or name it with `BITSTREAM=<file>`.
