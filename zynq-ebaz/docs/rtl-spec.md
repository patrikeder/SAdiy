# SAdiy PL sweep engine: specification

Owner: session R (RTL lane). This is the reference for the RTL in `zynq-ebaz/rtl/`, for the Python model
`zynq-ebaz/sw/sadiy_ebaz/ebaz_pl_model.py` and for the `ebaz-pl` backend (S7). It replaces appendices A and B of
`ebaz4205-zynq-plan.md` (their drafts were reviewed here; differences are listed in section 11).
When RTL, model and this text disagree, this text wins: fix the code, or change the text first and say so in
`zynq-ebaz/log_rtl.md`.

Written so that a later session (Sonnet) can maintain the RTL without the history. Section 12 is the how-to.

## 1. Purpose and limits

The Zynq PL takes over the per-point timing of a sweep: write the ADF4351, wait for lock, let the signal
settle, measure (with the AD9226: down-convert the IF and sum the power of N filter outputs, or take FFT bins), store
the result. Python on the PS prepares everything and reads the results.

State of this document: register map 2.6 (2026-12-06: the FFT starts one butterfly per clock instead of one per
4 clocks, section 8g; same results, no register changes; **passed on the board the same day**: an FFT 4096 entry
takes 3.0 ms of PL time instead of 5.95), on top of 2.5 (the same day: the
down-converter rounds half up instead of down, section 8d, floor; no register changes; **passed on the board the
same day**), on top of 2.4 (the same day: FFT mode, section 8g; result memory 16384 words; **passed on the board the
same day**), on top of 2.3 (2026-12-05: parallel down-converter channels, section 8f; **passed on the board the
same day**), 2.2 (the same day: capture buffer, section 8e; sweep table 8192
entries) and 2.1 (the same day: `FEATURES`, point groups, section 6). The PE4302 is driven through a PCF8574 I2C port expander
(section 9; user decision 2026-11-25: no direct GPIO to the PE4302, no ADS1115). The detector samples come from the
PS (push), a test generator or a sample stream (8b); the stream can also go through the IF path (8c). The stream can come from the ADC front end for the AD9226 module (8d, map 1.3: clock, capture, tie-off
and traffic generator, pins only in a special build). Standalone modules that are not in the engine (FIR,
SPI ADC adapter) are in `dsp-modules.md`. What has run on the board: `ebaz-pl-measurements.md` (maps 1.0 to 1.3, and map 2.0
with the AD9226 since 2026-12-04, map 2.1 since 2026-12-05 point groups measured the same day; map 2.2 since the same day: capture and the
8192 entry table checked; map 2.3 since the same day: four channels checked; over-range at the ADC pin not tested).

Rules that must survive every change:

1. **The PL only transports words.** Every ADF4351 register word is packed by `src/sadiy/drivers/adf4351.py`
   and uploaded in a table. The RTL never builds, modifies or repeats a register word on its own.
2. **RF outputs.** The RTL sends nothing by itself: not at reset, not when taking the pins, not on abort.
   Whether an RF output is on is decided only by the R4 words Python puts into the table.
3. **Attenuator is safe by default.** At power-up the PCF8574 holds all ports high, and the engine's value
   (`ATT_STAT.levels`) resets to the same 0x3F: all stages in (31.5 dB) for an active-high module. Taking the pins
   sends `PE4302.manual` (reset 0x3F) as one byte; `RegOffload.acquire_pins()` first sets it to the levels the
   engine sent last. Every change made by the engine that switches a stage out is make-before-break (section 9).
   The engine cannot read the PCF8574 back: what Linux wrote to it while the PS owned the bus is not known to it.
4. **Pin ownership changes only while idle**, and changing it produces no edge on LE or CLK.
5. No vendor IP inside `rtl/src/` (plain SystemVerilog, inferred block RAM). Vendor IP lives only in the block
   design (`rtl/fpga/`).

## 2. Files

| Path (under `zynq-ebaz/`) | Content | Edited by hand |
|---|---|---|
| `rtl/regmap/regmap.toml` | register map, single source | yes |
| `rtl/regmap/gen_regs.py` | generator | yes |
| `rtl/regmap/axil_regs.sv`, `regs.py`, `regs.h`, `regmap.md` | generated | no |
| `rtl/src/sadiy_top.sv` | top of the engine (no pads, no vendor cells) | yes |
| `rtl/src/sweep_seq.sv` | sequencer FSM | yes |
| `rtl/src/adf4351_spi.sv` | 32-bit SPI writer | yes |
| `rtl/src/pcf8574_att.sv` | PE4302 through the PCF8574: port mapping, make-before-break in one I2C transaction (9) | yes |
| `rtl/src/i2c_wr.sv` | I2C write master (address + 1 or 2 bytes), used by `pcf8574_att` | yes |
| `rtl/src/det_sampler.sv` | sample source select and accumulator | yes |
| `rtl/src/sample_gen.sv` | sample generator: pattern RAM played as a sample stream, in place of an ADC | yes |
| `rtl/dsp/ddc_bank.sv`, `rtl/dsp/if_power_x.sv` | IF path: `DDC_K` channels of NCO, mixer, CIC, power detector (8c, 8f) | yes |
| `rtl/dsp/fft_mode.sv`, `fft_r2.sv`, `fft_twiddle_rom.sv`, `tdp_ram.sv` | FFT mode: frames of channel 0's filter outputs, power per bin summed over the frames (8g) | yes (the ROM: `gen_dsp.py`) |
| `rtl/src/if_power.sv` | one channel as in the engine up to map 2.2; not instantiated any more, kept as the reference of `tb_dsp_ifx` | yes |
| `rtl/src/adc_fe.sv` | ADC front end for the AD9226 module: clock, capture (`rtl/dsp/adc_ad9226.sv`), tie-off / traffic generator / pins as the source of the data lines (8d) | yes |
| `rtl/src/nco_rom.sv` | sine table of the NCO | no: `gen_vectors.py` |
| `sw/sadiy_ebaz/ifpath.py` | bit-exact Python reference of the IF path, test patterns, result decoding | yes |
| `rtl/src/pin_mux.sv` | PS / engine pin owner | yes |
| `rtl/src/sdp_ram.sv` | inferred simple dual port RAM | yes |
| `rtl/sim/tb_*.sv` | self-checking testbenches | yes |
| `rtl/sim/gen_vectors.py`, `rtl/sim/vectors/*.hex` | golden vectors from the Python drivers and the model | generator yes, vectors no |
| `rtl/fpga/` | Vivado project scripts, block design Tcl, board top `ebaz_sadiy_top.sv`, constraints | yes |
| `rtl/scripts/` | `gen.sh`, `sim.sh`, `test.sh`, `create_project.sh`, `build_bit.sh` | yes |
| `sw/sadiy_ebaz/ebaz_pl_model.py` | Python model of the register behaviour | yes |
| `rtl/dsp/`, `docs/dsp-modules.md` | standalone modules for later (FFT, FIR, bin power, SPI ADC adapter, the VBW plan modules); `adc_ad9226.sv` is in the build through `adc_fe`, `adc_capture.sv` in `sadiy_top` (8e) | yes |

Block diagram of the whole design: `docs/blockdiagram.svg`, generated by `rtl/scripts/gen_blockdiagram.py`
(hand-laid-out; edit the script when ports, pins, EMIO lines or modules change, `--check` tests it). Left to right:
devices outside the FPGA, pads with FPGA pins and EMIO line numbers, the engine with every instance, the block
design (PS7, AXI protocol converter, reset). Dashed frames are the Verilog hierarchy; every wire is named.

The Vivado project itself is generated into `/media/patrik/Workspaces/HW/Vivado/EBAZ_SAdiy` (not in git).

## 3. Top level `sadiy_top`

One clock (`clk`, FCLK0, 100 MHz), synchronous active-low reset `resetn`.

```
module sadiy_top #(
  parameter int TABLE_AW  = 13,          // table depth 2^TABLE_AW entries of 64 bit
  parameter int RESULT_AW = 14,          // result depth 2^RESULT_AW words of 32 bit
  parameter int DDC_K     = 4,           // down-converter channels of the IF path (section 8f)
  parameter int CAPTURE_AW = 14,         // capture buffer 2^CAPTURE_AW samples (section 8e)
  parameter int CLK_HZ    = 100_000_000
) (
  input  logic        clk, resetn,
  // AXI4-Lite slave, 32 bit data, 12 bit address
  input  logic [11:0] s_axil_awaddr,  input  logic s_axil_awvalid, output logic s_axil_awready,
  input  logic [31:0] s_axil_wdata,   input  logic [3:0] s_axil_wstrb,
  input  logic        s_axil_wvalid,  output logic s_axil_wready,
  output logic [1:0]  s_axil_bresp,   output logic s_axil_bvalid,  input  logic s_axil_bready,
  input  logic [11:0] s_axil_araddr,  input  logic s_axil_arvalid, output logic s_axil_arready,
  output logic [31:0] s_axil_rdata,   output logic [1:0] s_axil_rresp,
  output logic        s_axil_rvalid,  input  logic s_axil_rready,
  output logic        irq,
  // PS side (EMIO): SPI0, CE, I2C0 (EMIO GPIO 0..5 no longer reach the engine: map 2.0)
  input  logic        emio_adf_clk, emio_adf_dat, emio_adf_le,
  input  logic        emio_ce_o, emio_ce_t,                 // EMIO GPIO 6 (CE)
  input  logic        emio_scl_o, emio_scl_t, emio_sda_o, emio_sda_t,   // PS I2C0
  output logic        emio_scl_i, emio_sda_i,
  // pins (pads and IOBUFs are in rtl/fpga/ebaz_sadiy_top.sv)
  output logic        adf4351_clk, adf4351_dat, adf4351_le,
  input  logic        adf4351_ld,
  output logic        adf4351_ce_o, adf4351_ce_t,  input logic adf4351_ce_i,
  output logic        i2c_scl_o, i2c_scl_t,        input logic i2c_scl_i,   // PCF8574 bus (open drain)
  output logic        i2c_sda_o, i2c_sda_t,        input logic i2c_sda_i,
  // sample stream of an ADC adapter (section 8b); tie valid to 0 until one exists
  input  logic        det_ext_valid,
  input  logic [15:0] det_ext_data,   // two's complement
  input  logic        det_ext_ovr
);
```

EMIO GPIO 8..17 (the EMIO width is 18) were the LCD (`lcd_dc` 8, `lcd_res` 9), LEDs (10..12) and keys (13..17) of the
former HelloFPGA adapter EBAZ4205_ZJB05. The user's new adapter board of 2026-12-01 has none of them on a ball (its LEDs
and keys end at a `LED_KEY` header), and only functions of the new board are mapped (user, 2026-12-01), so the top has no
ports for them any more and `pins.toml` / the XDCs do not list them. The PS7 is unchanged (EMIO width 18, PS SPI1 on EMIO,
so the boot image stays): lines 8..17 and SPI1 have no pad, their outputs are unconnected and `emio_tri_i[17:8]` reads 1.
Linux does not use them (session L removed the LCD, LED and key support). The AD9226 block is DATA2 (long header rows
9..16 of the new board; DATA1's balls include the carrier's terminated HDMI eight), see `pinmap.md`.

Not routed through `sadiy_top` (the board top wires them straight between EMIO and the pads): lock detect to
the PS (EMIO GPIO 7, in parallel to `adf4351_ld`), Ethernet. Since register
map 1.1 `adf4351_ce` (EMIO GPIO 6) and I2C0 go through the pin mux of `sadiy_top` (section 9). EMIO GPIO 0..5 were
the PE4302 lines up to map 1.3; since map 2.0 the board top wires them straight to the former PE4302 balls as spare
GPIO (the PE4302 is on the PCF8574). This is the same EMIO line map as the Phase 1 design of session L, so the PS7
configuration and the boot image stay as they are.

## 4. Registers

`rtl/regmap/regmap.md` (generated) lists offsets and fields; `regmap.toml` holds the per-register wording.
AXI4-Lite, 32-bit words, 4 KiB address space, base address `0x43C0_0000` in the block design (Python gets
it from its configuration, default `devmem.DEFAULT_BASE`; access is through /dev/mem, not UIO). Writes are full words, `WSTRB` is ignored. Unknown
addresses read 0 and ignore writes; the response is always OKAY.

**Optional functions** (from map 2.1) are announced in `FEATURES` (0x07C), one bit each: bit 0 `point_group`, bit 4
`capture` (map 2.2), bit 2 `channels` (map 2.3, section 8f; bit 1 stays unused: the video IIR was dropped), bit 3
`fft` (map 2.4, section 8g). An older
core reads 0 there, so software uses a function only when its bit is set. Every such function is off unless a table
flag or register asks for it; without that, results are those of map 2.0. A new minor version is not a new major:
map 2.0 software accepts a 2.1 core (it checks the major only). The board probe `ebaz_pl_probe.py` is stricter on
purpose: it wants the version of the deployed `regmap.toml`, so `fpga.sh` loads the deployed bitstream otherwise.

### Generated module `axil_regs` (port rules)

For a register `FOO` with field `bar` the port is `foo_bar`:

- `rw` field: `output logic [w-1:0] foo_bar` (storage inside, reset value from the TOML)
- `ro` field: `input logic [w-1:0] foo_bar`
- `const` field: no port
- `w1p` field: `output logic foo_bar`, high for one clock when a 1 is written
- register with `wr_strobe = true` (not ext): additionally `output logic foo_wr`, high for one clock on every
  write, in the clock in which the new `rw` values appear (used by `PE4302`).
- register with `ext = true`: `output logic foo_wr` (one clock, write data on the shared
  `output logic [31:0] reg_wdata` in the same clock), `output logic foo_rd` (one clock), and
  `input logic [31:0] foo_rdata`, which is sampled in the clock in which `foo_rd` is high.

Bus timing as generated: when `awvalid` and `wvalid` are both seen and no response is pending, `awready` and
`wready` are high for one clock (T0). In the next clock (T1) the new `rw` value, the `w1p` pulse or `foo_wr`
strobe, `reg_wdata` and `bvalid` all appear together, so logic that sees `ctrl_start` already sees the other
CTRL bits of the same write. A read: `arready` and `foo_rd` are high for one clock, the data is sampled at
the end of it, `rvalid` follows. No combinational path from an AXI input to an AXI output.

## 5. Sweep table and results

Table entry, 64 bit, written as two words (`TABLE_W0`, then `TABLE_W1`, which commits and increments
`TABLE_ADDR`):

| Bits | Name | Meaning |
|---|---|---|
| W0 31:0 | word | SPI word for the ADF4351, sent MSB first |
| W1 5:0 | att | PE4302 levels V1..V6, bit 0 = V1 (levels, not dB: Python applies weights and polarity), sent to the PCF8574 |
| W1 6 | nco_restart | with `measure`, IF path: this point uses `IF_NCO.inc` (map 2.1) |
| W1 7 | no_wait | with `measure`: sample at once; ignored with `spi_en` or `att_en` (map 2.1) |
| W1 8 | spi_en | send `word` |
| W1 9 | att_en | apply `att` (make-before-break) before the SPI word |
| W1 10 | measure | after the SPI word take one measurement and store one result |
| W1 11 | skip_lock | with `measure`: skip the lock wait |

One sweep executes entries `0 .. N_ENTRIES-1` in order. A point of the sweep is a run of entries that ends
with a `measure` entry; Python sends only the register words that changed since the previous point (R0 always,
last, because it starts the VCO band selection), so most points are one or two entries. An entry with neither
`spi_en`, `att_en` nor `measure` is a no-op.

**Point group** (map 2.1): several points at one LO setting. The first point of the group is a normal point (changed
SPI words, `measure` on the last) with `nco_restart` on that `measure` entry. Every further point is one entry with
`measure | no_wait` (no SPI word, no attenuator change); its NCO increment is the previous one plus
`IF_NCO_STEP.step`. With high-side injection (IF = LO - RF) the step is negative (two's complement). A `no_wait`
point is never flagged unlocked: software copies the flag of the group's first point to the others, and must not
split a group over two tables (the first entry of a table has no LO setting of its own).

Result word, 32 bit. One per `measure` entry, or with the IF path one per running channel of each `measure` entry
(section 8f); index = order of the `measure` entries, then of the channels:

| Bits | Name | Meaning |
|---|---|---|
| 27:0 | sum | video path: sum of N_AVG unsigned 16-bit samples. IF path: `{exp[5:0], mant[21:0]}` of the power sum (section 8c) |
| 29:28 | 0 | reserved |
| 30 | ovr | IF path only: over-range of the stream or saturation in this point |
| 31 | unlocked | lock detect timed out; the sum was still taken |

Read back: write `RESULT_ADDR`, then read `RESULT_DATA` repeatedly (auto-increment).
Python median / outlier handling does not exist in the PL; an offloaded sweep returns sums (mean).

## 6. Sequencer (`sweep_seq`)

`STATUS.state` encoding: 0 IDLE, 1 FETCH, 2 ATT, 3 SPI, 4 WAIT_MIN, 5 WAIT_LOCK, 6 SETTLE, 7 SAMPLE, 8 STORE,
9 NEXT.

```
IDLE  --start--> FETCH (entry 0)          start is refused (err_table, done) if N_ENTRIES == 0,
                                          N_ENTRIES > 2^TABLE_AW, or the engine did not own the pins
                                          before this write (pin_owner and start in one write: the
                                          pins are taken, the start is refused)
FETCH : read the entry (2 clocks: synchronous RAM)
ATT   : if att_en: pins = make(old, att); wait T_ATT_GAP_CYC; pins = att; wait T_ATT_GAP_CYC
SPI   : if spi_en: send word (section 7)
        if not measure -> NEXT
        if no_wait and not spi_en and not att_en -> SAMPLE (map 2.1: no minimum wait, lock wait or settle;
                                          the point is not flagged unlocked)
WAIT_MIN  : T_MIN_US
WAIT_LOCK : skipped if skip_lock. Locked when LD was high for T_LOCK_STABLE_US in a row (0 = the first
            clock with LD high). Timeout after T_LOCK_TIMEOUT_US in this state: the point is flagged
            (result bit 31, STATUS.err_lock, FIRST_ERR_INDEX on the first one). With CTRL.stop_on_err the
            sweep ends here (no result stored for this point), otherwise it goes on.
SETTLE    : T_SETTLE_US
SAMPLE    : sum N_AVG samples from the selected source (section 8); STATUS.wait_sample = 1
STORE     : result[POINT_COUNT] = {unlocked, ovr, 2'b0, sum}; POINT_COUNT += 1; one clock per result word of the
            measurement (1, the running channels of the IF path: 8f, or the bins of FFT mode: 8g).
            If the result memory is already full: err_table, the sweep ends (words already stored stay).
NEXT      : entry += 1; entry == N_ENTRIES -> IDLE with done = 1, SWEEP_COUNT += 1; else FETCH
```

- All microsecond times count `CLK_HZ / 1e6` clocks per unit, restarted when the state is entered (no free
  running tick, so the timing is identical from sweep to sweep). A time of N takes N x 100 + 1 clocks.
- `start` is latched: if an attenuator change from `PE4302.manual` or a pin owner change is still in
  progress, the sweep begins when that is finished. `STATUS.busy` is high from the `start` write on.
- `abort` is honoured in every state except in the middle of an SPI word, of an attenuator change or of the result
  words of one measurement, which finish first (so an abort never leaves a part of an entry's words). Then: IDLE, `done = 1`, `aborted = 1`, no result for the unfinished point, the attenuator stays
  at their last value, the synthesiser is not touched.
- `soft_reset` returns the sequencer to IDLE and clears `done`, `err_lock`, `aborted`, `err_table`,
  `POINT_COUNT`, `FIRST_ERR_INDEX`, `ENTRY_INDEX`, `SWEEP_COUNT`. In one CTRL write it wins over the other
  pulses. An SPI word or attenuator change that is in progress
  finishes on its own (a word is never cut short: a rising LE on a partial word would load garbage into the
  ADF4351). Not touched: configuration registers, the tables, the result memory, the pin owner and the
  attenuator.
- `start` clears `done`, `err_lock`, `aborted`, `err_table`, `POINT_COUNT`, `FIRST_ERR_INDEX`. It is ignored
  while busy, and a refused start clears the same things before it sets `err_table` and `done`. While busy,
  `TABLE_ADDR` and `TABLE_W1` writes are ignored (`TABLE_W0` is plain storage); other register writes are not
  blocked (do not change timing registers during a sweep).
- `stop_on_err` and `abort` leave `ENTRY_INDEX` at the entry that was running and do not count in
  `SWEEP_COUNT`. Table and result indices beyond the depth wrap (the address is truncated).
- `irq = CTRL.irq_en & STATUS.done` (level). `done` is cleared by `irq_ack`, `start`, `soft_reset`.
- There is no watchdog on SAMPLE: with source 0 the PS decides the pace. Recovery is `abort`.

## 7. ADF4351 SPI writer (`adf4351_spi`)

Mode 0, MSB first, 32 bits, LE is the frame signal (low during the word, the rising edge loads the ADF4351).
`H` = `SPI_DIV` clocks (minimum 2). Idle: CLK low, LE high, DAT low.

```
LE  ‾‾‾\_______________________________ ... ______________/‾‾‾‾‾‾‾‾
CLK ________/‾‾‾\___/‾‾‾\___/‾‾‾\___    ...  /‾‾‾\___________________
DAT ----<  b31  ><  b30  ><  b29  >     ... <  b0   >________________
       |<-H->|<-H->|<-H->|                         |<-H->|<-- 2H -->| busy ends
```

LE falls and b31 is put out together; after H the first rising edge; DAT changes on falling edges; after the
last falling edge H later LE rises; busy ends 2 H after that. A word takes 67 H (3.35 us at the reset value,
10 MHz). The ADF4351 needs 10 ns setup, 25 ns clock high / low and 20 ns LE width: any H >= 3 at 100 MHz is
inside; H = 2 is 20 ns per half period and is outside the datasheet value, do not use it on hardware.

## 8. Detector samples (`det_sampler`)

A sample is a 16-bit unsigned code with a valid strobe. Source per `DET_CFG.src`:

| src | Source | Use |
|---|---|---|
| 0 | each write of `DET_PUSH` | samples written by the PS (bring-up, unit tests) |
| 1 | test generator: `(DET_TEST.base + (result_index & 0xFF)) & 0xFFFF`, one sample every microsecond | simulation and HIL timing tests without an ADC |
| 2 | the sample stream selected by `DET_CFG.stream` (section 8b); a negative sample counts as 0 | a fast detector ADC on the `det_ext` port, or the generator in its place |
| 3 | same as 2 | was the ADS1115 reader up to register map 1.3 (section 8a) |

Samples count only in SAMPLE; anything arriving in another state is dropped. `N_AVG = 0` is treated as 1.

## 8a. ADS1115 reader (removed in register map 2.0)

Maps 1.1 to 1.3 had an I2C master that read an ADS1115 as detector source 3 (`ADC_CFG`, `ADC_I2C_DIV`,
`ADC_T_CONV_US`, `ADC_STAT` at 0x080..0x08C; measured on the board 2026-11-16). The user removed the ADS1115
(2026-11-25): the detector of the real chain will be the IF path behind the AD9226 front end (8c, 8d). Its bit
timing lives on in `i2c_wr` (section 9). `DET_CFG.src = 3` now selects the same as 2.

## 8b. Sample stream format and the generator (`sample_gen`, register map 1.2)

One format for every fast ADC, so that the signal path does not depend on the ADC that is fitted later:

```
valid        one clock per sample, any rate up to one sample per clk (100 MSPS)
data[15:0]   two's complement, left justified: full scale = +/-32767
ovr          the ADC reports over-range for this sample
```

An ADC adapter is a small module in the board top that converts to this and drives `det_ext_*`:

| ADC | Conversion |
|---|---|
| AD9226 (12 bit parallel, offset binary) | `data = (code - 2048) << 4`, `ovr = OTR`; its sample clock must be derived from `clk` (or cross with a FIFO). Module facts, filter and sample-rate decision (50 MS/s): `adc-module.md` |
| SPI SAR ADC (16 bit, unipolar) | `data = code >> 1` (0 .. 32767) |

`DET_CFG.stream` selects the stream: 0 = `det_ext_*`, 1 = the generator. `DET_CFG.mode` selects what is done
with it: 0 = video path (`src = 2`: sum of N_AVG samples, for a detector ADC), 1 = IF path (section 8c).

Generator: a RAM of 4096 samples that software fills (`GEN_ADDR`, `GEN_DATA`) and the PL plays cyclically,
one sample every `GEN_CFG.div` clocks, from index 0 to `len_m1`. No waveform logic in the PL: software
computes tones, noise or a recorded signal (`ifpath.make_pattern`; whole cycles per pattern make the wrap
continuous). With `GEN_CFG.sync = 1` the playback restarts at sample 0 in the first clock of every SAMPLE
state, so results repeat exactly and equal the Python reference; with 0 it free-runs like an ADC.

## 8c. IF path (`ddc_bank` / `if_power_x`, `DET_CFG.mode = 1`, register map 1.2)

Per measured point, in SAMPLE (this is one channel; section 8f for several):

```
stream -> x * cos, x * sin (NCO, 2048-entry sine table, phase starts at 0)       >> 15, half up (2.5)
       -> 3 integrators at the sample rate -> take every R-th -> 3 combs           (CIC, gain R^3, 64 bit)
       -> >> IF_CIC.shift, half up (2.5), saturate to 18 bit signed
       -> I^2 + Q^2
       -> drop the first IF_CIC.skip outputs, sum the next N_AVG
       -> result word: bits 21:0 mantissa, 27:22 exponent (sum = mantissa << exponent, truncated),
          bit 30 = over-range (stream `ovr` or saturation after the shift), bit 31 = unlocked
```

- NCO increment: `IF_NCO.inc` for the first point of a sweep and for every point with the table flag
  `nco_restart`, otherwise the previous increment plus `IF_NCO_STEP.step`. Step 0 = a fixed IF for all points (normal swept operation: the LO moves). A non-zero step sweeps
  digitally inside the IF window without moving the LO.
- Resolution bandwidth: the CIC response, first null at `fs / R`, noise bandwidth about `fs / R`. R = 1 ..
  65535. Software converts the sum to power: `sum / N_AVG`, then dB; a tone of peak amplitude A at the
  filter centre gives `(A / 2 * R^3 / 2^shift)^2` (`ifpath.tone_power`). Choose `shift` about
  `3 log2(R) - 1` (`ifpath.shift_for`), so a full-scale tone uses a quarter of the 18-bit range.
- Time per point: `(skip + N_AVG) * R` samples. The filter is cleared and the NCO phase set to 0 at the start
  of every point, so `skip` must be at least 3 (the CIC needs 3 outputs to fill).
- Fully pipelined, one sample per clock. Arithmetic is exactly `ifpath.if_power_ref` (Python): `tb_if` and the
  bring-up stage `if` compare result words bit for bit.
- Not built: FIR shaping after the CIC (the CIC has a sinc^3 shape, not a flat RBW filter), log in the PL
  (done in software), DC removal. The log and the calibration to dBm belong to software.

## 8d. ADC front end (`adc_fe`, register map 1.3)

The AD9226 module (`adc-module.md`) is connected through `adc_fe` (rtl/src/adc_fe.sv), which wraps the converter
`adc_ad9226` (rtl/dsp, now part of the build): it makes the ADC clock from `clk`, takes the data lines with two input
registers at a software-chosen phase and converts to the stream of 8b (`data = (code - 2048) << 4`, `ovr = OTR`).

Source for the data lines (`FE_CFG.src`), so that everything behind the pins can be tested while the pin mapping is
open:

| src | Data lines | Needs |
|---|---|---|
| 0 | tie-off: `FE_TIE.code`, `FE_TIE.otr` (reset 0x800 = mid scale) | nothing |
| 1 | traffic generator, one code per ADC clock (`FE_CFG.tg_mode`) | nothing |
| 2, 3 | the `adc_d[11:0]` / `adc_otr` pins | a build with `ADC_PADS` and the module |

Traffic generator modes: 0 ramp 0..4095 (OTR on code 4095), 1 walking one (`1 << (n mod 12)`: swapped or stuck
data lines show at once), 2 tone (`FE_TG_INC`, full scale, from the sine ROM of the IF path; reset 10.7 MHz at
50 MS/s), 3 constant `FE_TIE.code`. The generator advances on the rising edge of `adc_clk` and shows the new code two
clocks later, like an ADC output; it free-runs (the IF path result of a tone is not bit-exact against the model,
a tie-off is).

`FE_CFG.enable = 1` starts the clock (`div` clocks per period, reset 2 = 50 MS/s) and makes the front end the
stream when `DET_CFG.stream = 0` (the stream port `det_ext_*` of other adapters is then not used; the generator of
8b with `DET_CFG.stream = 1` keeps priority). `FE_STAT` shows the last raw code, the last and the sticky OTR and a
16-bit sample counter (a 50 MS/s counter wraps every 1.3 ms: use it as "changes between reads"). With the IF path
(`DET_CFG.mode = 1`, `src = 2`) set `IF_NCO` to the tone increment of the signal to see it, as with the generator.

Pins: in `ebaz_sadiy_top.sv` the ports `adc_clk`, `adc_d[11:0]`, `adc_otr` exist only with `ADC_PADS` (build with
`SADIY_ADC_PADS=1`, constraints `rtl/fpga/constraints/adc_pins.xdc`, DATA2 balls of pins.toml in the pairs of the
module's header P2 (CLK next to D0 / D1) on the new adapter board, `pinmap.md`). Without it the data lines are tied to 0x800 / 0 and `adc_clk` has no pad: sources 0 and 1 work in
every build, source 2 reads the tie. The capture phase is verified on the bench against the module's output
transition (`adc_ad9226.sv`); each data pad has a register in the I/O cell (`adc_d_q`, `adc_otr_q` in the board top,
ADC_PADS builds only; one clock more latency than sources 0 and 1, absorbed by `FE_CFG.phase`).

Verification: `tb_adc_fe` (module level: clock off, spacing at div 2..7, tie-off, OTR sticky, clear, two's
complement, ramp / walking one / tone against the sine table / constant, pin source against a behavioural AD9226 with
X during the output transition, all phases, src 3 = 2); `tb_if` (front end through the engine: tie-off result
bit-exact, OTR in result bit 30, tone strength); `tb_axil_regs` (FE registers); `test_adc_fe_model.py` (model);
`pl_bringup.py fe` (on the board and against the model).

### Sweeping with the AD9226 (`[platform] detector = "ad9226"`, `offload_sweep.IfSweep`)

Software only, on an `ADC_PADS` bitstream. Written at the start of every sweep (the self-test and the virtual spectrum
change them): `FE_CFG` = enable, src 2, `div`, `phase` (0x00010205 at 50 MS/s); `DET_CFG` = mode 1, src 2, stream 0
(0x12); `IF_NCO` and `IF_NCO_STEP` = increment of `[rf] if_hz` and 0, or, with point groups, as below; `IF_CIC` =
`cic_r`, `shift_for(cic_r) - 1`, `skip` (`[ad9226]`). `N_AVG` counts filter outputs; a point takes
`(skip + N_AVG) * cic_r / fs`, after the settling if it has one.

**Point groups** (`group_points`, task L3; on the board since 2026-12-05, `ebaz-pl-measurements.md`). Used when `FEATURES.point_group` is set,
`[ad9226] group_window_hz` is not 0 (1.5 MHz in `config/default.toml`) and the point spacing is at most twice the
window. A group has up to `floor(2 * window / step) + 1` points (fewer if a table or the result memory cannot hold
them) and one LO setting, `first RF + side * if0` (`side` = +1 with the LO above the signal):
`if0 = if_hz + side * (size - 1) * step / 2` is `IF_NCO`, `-side * step` is `IF_NCO_STEP`. The IF of a full group is
centred on `if_hz`. The first point of a group has `nco_restart` on its `measure` entry, every further point is one
`measure | no_wait` entry (section 5). The group's first point supplies the `unlocked` flag of all of them. The level
of the analog chain against the IF offset is not calibrated.

The resolution bandwidth is the 3 dB width of the filter, `0.523 * fs / cic_r`. `cic_r = "auto"` (default) takes it
about equal to the point spacing, `R = round(0.523 * fs / step)` within 8 .. 1000 (3.3 MHz .. 26 kHz at 50 MS/s;
single point 217): a signal midway between two points then reads about 3 dB low. A step wider than 3.3 MHz leaves
gaps. A wider filter has more noise.

Level in dBm at the module input = `10 log10(S / N_AVG / tone_power(32768, cic_r, shift)) + full_scale_dbm`, with `S`
the power sum of the result word and 24 dBm for the module's listed 10 Vpp into 50 ohm (the 50 ohm is not verified).
Over-range = result bit 30. The ADC clock is stopped by `close()` / `safe_state()`.

**Floor of the filter's own arithmetic:** up to map 2.4 the mixer product (`>> 15`) and the output shift rounded down.
That leaves a DC offset in I / Q behind the mixer, the same at every NCO frequency, which no narrower filter removes:
about -61 dBm at the module input (-87 dBFS from the mixer, plus the output step) with an ADC that idles off mid scale.
With `PlModel`, 1 count rms, offset 7.3 counts, 26 kHz: -60.8 dBm, against -68.8 without any reduction of the word
length. The board's swept floor of -68.4 to -68.6 dBm at the analyzer input (2026-12-06, 8 dB chain gain) fits it; in
FFT mode it was in the bins at the NCO frequency only. **Map 2.5 rounds half up in both places** (-68.1 dBm in the same
model case; `sw/tests/contract/test_rounding.py`); built (8621 LUT, 8630 FF, WNS +0.49 ns, 24 DSP). On the board (2026-12-06) the swept floor fell to -76.4 to
-77.0 dBm at the analyzer input, about the FFT's (-75.5 to -76.0). Level figures measured before 2.5 near the
floor include the offset.

## 8e. Capture buffer (`adc_capture`, register map 2.2)

Raw samples of the sample stream into block RAM (16384 words), for looking at what the ADC delivers: spectrum, level,
clipping, spurs. It listens to the stream that `DET_CFG.stream` selects (0: the ADC front end while `FE_CFG.enable`,
else the `det_ext` port; 1: the generator), before any processing. `DET_CFG.mode` and `src`, the pin owner and the
sequencer have no part in it: a capture may run beside a sweep and changes nothing in it.

| Register | Bits | Meaning |
|---|---|---|
| `CAP_CTRL` 0x0D0 | `arm` 0 (w1p), `clear` 1 (w1p), `len` 30:16 | `arm` starts a capture with the `len` of the same write (also while one runs: it starts over); `len` 0 or above the depth: the whole buffer. `clear` abandons; with `arm` in one write `clear` wins |
| `CAP_STAT` 0x0D4 | `busy` 0, `done` 1, `ovr_seen` 2, `depth_aw` 11:8, `count` 30:16 | state; `ovr_seen`: a stored sample had over-range; the buffer holds `2^depth_aw` samples |
| `CAP_ADDR` 0x0D8 | `index` 15:0 | index of the next `CAP_DATA` read, +1 per read |
| `CAP_DATA` 0x0DC | `sample` 11:0, `ovr` 12 | upper 12 bits of the 16-bit stream sample (two's complement), over-range |

- Every sample after the write of `arm` is stored in the order it comes: no trigger, no decimation. 16384 samples are
  328 us at 50 MS/s. The sample in the clock of the `arm` pulse is not taken.
- For the AD9226 module (offset binary, `FE_CFG.twos` = 0) `sample` is the ADC code with bit 11 inverted: the code is
  `sample ^ 0x800`, the stream value `sample * 16` (signed).
- Words below `count` may be read while the capture runs. Words at `count` and above are left from earlier captures.
- Without samples (front end off and no generator) the capture stays `busy`: software needs a timeout, then `clear`.
- `soft_reset` does what `clear` does. The memory keeps its content.
- With the generator and `GEN_CFG.sync` = 1 a sweep restarts the pattern at every point, also inside a capture.
- Python: `sadiy_ebaz.dspref.capture_ref` / `capture_decode`; `PlModel` completes a capture at once, from sample 0 of
  the selected stream.

## 8f. Down-converter channels (`ddc_bank`, register map 2.3)

`DDC_K` complete copies of the IF path of 8c on the same sample stream (4 in the bitstream, `DDC.k`). `DDC.n_ch` of them
run (reset 1; 0 acts as 1, more than `k` as `k`). Every measured entry then gives `n_ch` result words:

- Channel `c` runs at the NCO increment of the entry plus `c * DDC_CH_STEP.step` (two's complement). The entry's
  increment is the one of 8c: `IF_NCO.inc` on the first point and on `nco_restart`, else the previous one plus
  `IF_NCO_STEP.step`, which is therefore the advance per **entry** (`n_ch * step` when channels and entries make one
  contiguous digital sweep).
- The words are stored in channel order. `POINT_COUNT` and the result index advance by `n_ch`; `FIRST_ERR_INDEX` is
  the first word of the entry that timed out; bit 31 (unlocked) is set on all words of that entry, bit 30
  (over-range) per channel.
- All channels use the same `IF_CIC`, `N_AVG` and samples, so the time per entry is that of one channel plus
  `n_ch - 1` clocks of storing.
- The video path (`DET_CFG.mode = 0`) gives one word per entry whatever `n_ch` says.
- Do not write `DDC` or `DDC_CH_STEP` while a sweep runs.
- With `n_ch = 1` every result word is that of map 2.2.
- Software that has fewer points left than channels discards the surplus words; they still take room in the result
  memory (8192 words in 2.3, 16384 since map 2.4).
- Python: `sadiy_ebaz.dspref.ddc_ref`; `PlModel(ddc_k=4)` stores the words as the engine does.
- Full build with ADC pads (K = 4, 2026-12-05): 7604 LUT (43 %), 8027 FF, 32 BRAM tiles, 16 DSP, WNS +0.53 ns,
  WHS +0.012 ns, 0 critical warnings (2.2: 2979 LUT, 25 BRAM tiles, 4 DSP, WNS +1.83 ns). The longest path is routing:
  one control signal inside a channel (`b_v`, fan-out about 400).

## 8g. FFT mode (`fft_mode`, register map 2.4)

With `DET_CFG.mode = 1` and `FFT.enable = 1` a measured entry gives a piece of spectrum instead of one power value:
channel 0 of the IF path runs without stopping, its filter outputs (rate fs / `IF_CIC.r`) go in frames of
N = 2^`FFT.logn` into `fft_r2`, and the power of every bin of a window is summed over `N_AVG` frames.

- `FFT.logn` 2 .. 12 (`FFT.logn_max`; smaller acts as 2, larger as 12). `FFT.hann` selects the Hann window.
- `FFT_BINS`: word `i` of an entry is bin `(first + i) mod N`, `i` = 0 .. `n` - 1 (`n` = 0 or above N: all N bins).
  Bins are in **ascending IF frequency**: bin `k` lies `k * fs / (R * N)` above the NCO frequency, bins above N / 2
  below it. (`sadiy_top` swaps I and Q at the FFT input for this: the mixer puts a tone above the NCO frequency at a
  negative baseband frequency.) So `first = N - n / 2` is the window centred on the NCO frequency.
- The `n` words are stored as the words of channels are (8f): `POINT_COUNT` advances by `n`; over-range (bit 30) and
  unlocked (bit 31) are the same on all words of the entry; `FIRST_ERR_INDEX` is the entry's first word; an abort never
  leaves a part of an entry, a full result memory can.
- `IF_SKIP` filter outputs are dropped once per entry, before the first frame. The filter then runs on; outputs that
  arrive while a frame is computed are dropped, so every frame is made of contiguous outputs.
- The NCO of an entry is that of 8c (`IF_NCO.inc` on the first point and on `nco_restart`, else previous +
  `IF_NCO_STEP`); software keeps the step at 0 or moves it as it likes. The other channels do not run; `DDC` is ignored.
- `DET_CFG.mode = 0` ignores `FFT`. With `FFT.enable = 0` (reset) all results are those of map 2.3.
- Do not write `FFT`, `FFT_BINS` or `N_AVG` while a sweep runs.
- Word: `{exp, mant}` as in 8c, of the exact sum over the frames of `re^2 + im^2`. A tone of peak amplitude A (16-bit
  stream codes) at a bin centre, `d` cycles per ADC sample from the NCO frequency, gives
  `N_AVG * (16 * A/2 * R^3 / 2^shift * droop)^2`, `droop = |sin(pi d R) / (R sin(pi d))|^3`; with the Hann window that
  divided by 4. (Checked against the bit-exact reference within 0.001 dB.)
- Time per entry: the waits, then `IF_SKIP * R / fs + N_AVG * (N * R / fs + (logn (N / 2 + 5) + N) / 100 MHz)
  + n / 100 MHz` and a few clocks (map 2.6; maps 2.4 and 2.5 computed for `2 N logn` clocks instead of
  `logn (N / 2 + 5)`). Example: N = 512, R = 4, 4 frames, 50 MS/s: about 0.31 ms (0.58 ms before 2.6).
- Python: `sadiy_ebaz.dspref.fft_entry_ref`; `PlModel(fft_logn_max=12)` stores the words, but does not drop outputs
  between frames (bit exact with several frames only when the filter outputs repeat every frame).
- Full build with ADC pads (2026-12-06): 8611 LUT (49 %), 8576 FF, 53.5 of 60 BRAM tiles (89 %), 24 DSP, WNS +0.94 ns,
  WHS +0.057 ns, 0 critical warnings. Longest path: `FFT_BINS.n` to the sequencer's state (the word count compare).
- Map 2.6 build (2026-12-06, one butterfly per clock): 8723 LUT, 8833 FF, 54 BRAM tiles (90 %), 24 DSP, WNS +0.17 ns,
  WHS +0.022 ns, 0 critical warnings. Longest path: a down-converter channel's mixer product to its first integrator
  (82 % routing; the FFT is not among the worst paths).

## 9. PE4302 through the PCF8574 (`pcf8574_att`, `i2c_wr`) and pin owner (`pin_mux`)

Register map 2.0 (user decision 2026-11-25): the PE4302 has no FPGA pins. Its inputs V1..V6 hang on a PCF8574
I2C port expander (the board is an I2C-to-LCD adapter) on the same I2C bus (`i2c_scl` / `i2c_sda`) the PS uses:

| PCF8574 port | P0 | P1 | P2 | P3 | P4 | P5 | P6 | P7 |
|---|---|---|---|---|---|---|---|---|
| signal | V1 (0.5 dB) | V2 | V3 | backlight LED (`ATT_I2C.p3`) | V4 | V5 | V6 (16 dB) | spare (`ATT_I2C.p7`) |

`ATT_I2C.addr` is the address. It resets to 0x27, and the boards in use answer elsewhere (**0x25** with A1 closed,
0x23 with A2 closed), so every program that lets the engine use the bus writes the address first (`ebaz_pl.py`,
`pl_bringup.py`). `[attenuator] pcf8574_address` is `"auto"` by default (or one fixed address): the software then
tries 0x25, 0x23, 0x26, 0x27 and the PCF8574A addresses 0x3D, 0x3B, 0x3E, 0x3F and takes the first that
acknowledges. The engine can only write, so `reg_offload.find_att` does this per address: release the pins,
`soft_reset` (clears `err_nack`), take the pins (one byte) and read `ATT_STAT.err_nack`; no RTL support is
involved, and it is only done while no sweep runs. `ATT_I2C_DIV` the quarter bit period (reset 250 = 100 kHz, the
PCF8574 maximum). The PCF8574 takes a byte at its acknowledge, so a transaction `S addr+W b0 b1 P` puts `b0` on
the ports for one byte time (9 SCL periods, 90 us at 100 kHz) and then `b1`.

Make-before-break: `make = old | new` for `PE4302.active_high = 1`, `old & new` for 0. If `make != new` (a stage
switches out) the transaction carries `make` then `new`; otherwise (only stages switch in) only `new`. Then
`T_ATT_GAP_CYC` clocks of hold. The intermediate state therefore never has less attenuation than the lower of the
two settings (`tb_att` checks the bytes on the bus, `contract/test_pl_model.py` all 64 x 64 transitions in the
model against `drivers/pe4302.py`). A transaction at 100 kHz takes 0.2 ms (one byte) or 0.29 ms (two); the
sequencer's ATT state waits for it, so only entries with `att_en` cost this time.

The quasi-bidirectional PCF8574 ports drive high only weakly (about 100 uA); the PE4302 module has 10 kohm
pull-downs on its inputs, so each V line at the PE4302 needs a pull-up to 3.3 V (2.2 kohm as on the adapter);
a high must measure 2.3 to 3.6 V. The expander did not work at 3.3 V (user, 2026-12-01): it runs on **5 V behind
a level shifter board** that carries SDA, SCL and V1..V6 (type not recorded). The FPGA side of SDA / SCL must stay
at 3.3 V: the pins are not 5 V tolerant.

Who changes the engine's value: (a) a table entry with `att_en` (also when the value is unchanged: one byte);
(b) a write of `PE4302` while the engine owns the pins and is idle, if `manual` differs from `ATT_STAT.levels`
(a `start` written meanwhile waits for it); a write at any other time only stores the value; (c) taking
ownership sends `PE4302.manual` as one byte. After a sweep the attenuator stays at the last table value.
`ATT_STAT`: `levels` (V1..V6 of the last transaction), `byte` (its last port byte), `err_nack` (sticky: the
PCF8574 did not acknowledge, the attenuation may be wrong; cleared by `start` and `soft_reset`), `busy`, `count`.
A NACK ends the transaction with a STOP right after the address; `levels` follows anyway.

Pin owner: `STATUS.pin_owner_act` follows `CTRL.pin_owner` only while the sequencer is idle and no SPI word
or attenuator transaction is running.

| Pin | owner 0 (PS) | owner 1 (engine) |
|---|---|---|
| `adf4351_clk/dat/le` | `emio_adf_*` | SPI writer |
| `adf4351_ce` | EMIO GPIO 6 (`emio_ce_o / _t`) | `ADF_PINS.ce`, driven |
| `i2c_scl`, `i2c_sda` | PS I2C0 | the engine's I2C master (PCF8574) |

`PIN_STATE.i2c_pl` = `pin_owner_act`: the engine has the I2C bus whenever it owns the pins. While it has it the
PS controller sees both lines high (an idle bus); a PS transfer in that time fails with no acknowledge and does
not reach the pads. Software must not switch while a PS transfer runs. `PIN_STATE` also shows the pad levels of
CE, SCL and SDA. The former PE4302 balls (DATA2-14..19) are plain EMIO GPIO 0..5 in the board top (on J20 L16 L19 M18 K19 M20 since
2026-12-01: L20 is the ADF4351 clock now); the engine does not touch them.

A `CTRL.pin_owner` write during a sweep is remembered and takes effect when the sweep has ended.
The outputs of the mux are registered (one clock of delay on the PS path, irrelevant at 10 MHz SPI). Both
owners idle with LE high and CLK low, so a switch makes no edge as long as the PS SPI is idle too: software
must not switch during a PS transfer. `PIN_STATE` shows the pins after the mux.

Software sequence for an offloaded sweep (S7): configure `ATT_I2C`; write `PE4302.manual` = the wanted levels;
set `pin_owner` (sends them); upload the table (its R4 words carry the output state Python wants); `start`; wait
for `done`; read results; check `ATT_STAT.err_nack`. The PCF8574 keeps its levels when the pins go back to the PS.
`err_nack` is set only at the end of a transaction: after taking the pins or writing `PE4302.manual`, wait for
`ATT_STAT.busy` = 0 before reading it (`busy` is up from the clock that sets `pin_owner_act`).

## 10. Verification

| Testbench | Checks |
|---|---|
| `tb_axil_regs` | reset values, rw / ro / const / w1p / ext behaviour, bus handshakes |
| `tb_adf4351_spi` | bit stream of every word in `spi_words.hex` decoded as an ADF4351 would; frame shape; divider values |
| `tb_att` | `sadiy_top` with a behavioural PCF8574 on the pads: I2C hand-over PS / engine, the byte sent when the pins are taken, increase = one byte, decrease = make then final in one transaction (make held one byte, SCL count), port mapping and P3 / P7, active-low make, sweep entries before their SPI word, wrong address (NACK, STOP right after the address, `err_nack` until `start`), divider, no transaction while the PS owns the pins, CE through `ADF_PINS` |
| `tb_if` | generator and IF path through `sadiy_top`: channel scenarios (3 of 4 channels; 4 in point groups with a negative spacing; 9 asked, over-range in one channel only; the video path still one word); a sweep in point groups (`nco_restart`, negative step, `no_wait`), three NCO sweeps against `if<k>_result.hex` from the Python reference, bit for bit (one sample per clock and slower, saturation and the over-range bit, repeatability); video path from the generator; the `det_ext` port as the stream; the ADC front end as the stream (tie-off bit-exact, OTR, tone) |
| `tb_ddc_top` | channels through `sadiy_top` (8f), against 1-channel sweeps of the engine itself, with an 8 word result memory: order and `POINT_COUNT`; memory full in the middle of an entry's words, and exactly full; abort at every clock around the storing (none of an entry's words or all); soft reset between them; unlocked on all words of an entry and `FIRST_ERR_INDEX` |
| `tb_fft_top` | FFT mode through `sadiy_top` (8g), against `fftt<k>` vectors from the Python reference, 128 word result memory: window, wrapping window, all bins, Hann, point group with NCO step, 5 frames, over-range, `logn` limited, R = 1 and 4; memory exactly full and full inside an entry; abort and soft reset while sampling and around the stored words; unlocked on all words; FFT off again = channel words as before; video path unaffected |
| `tb_adc_fe` | `adc_fe` alone: clock off / spacing, tie-off, OTR, clear, two's complement, generator modes against the sine table, pin source against a behavioural AD9226 (all phases, X in the transition) |
| `tb_cap` | the capture buffer through `sadiy_top` (8e): `FEATURES`, `CAPS`, `CAP_STAT`; the `det_ext` port sample for sample with over-range, reading while busy, whole buffer (16384 words read back), `len`; the generator; the front end's ramp; clear, soft reset, no stream; a sweep beside a capture gives the same results |
| `tb_depth` | `sadiy_top` with `TABLE_AW` 13 (as built) and `RESULT_AW` 14 (larger than built): `CAPS`; 8192 entries accepted, 8193 refused; every entry its own SPI word and result; the upper half of the result memory and the stop at its end. Fails when an address is cut to 12 bits (table read or write, result write), the result read to 13, or the table limit stays 4096 |
| `tb_sweep` | `sadiy_top` through AXI: table upload, full sweep with a behavioural lock model, SPI words and results against `sweep_*.hex`; lock timeout with and without stop_on_err; abort; PS push source; pin owner; refused start; `no_wait` entries (no waiting state, no flag) and `no_wait` ignored with an SPI word or attenuator change |

The testbenches were checked by breaking the RTL on purpose (lost lock flag, ignored stop_on_err / abort,
table write while busy, wrong sample count, break-before-make, lost SPI bit, owner change during a sweep):
each of these makes a testbench fail. Repeat such a check when you add a feature and its test.
For the PCF8574 path (2026-11-25): P3 / P4 swapped, no make byte, active-low ignored, engine always owning the
bus, NACK not reported, bytes sent after a NACK; each makes `tb_att` fail. For the IF path: wrong cosine offset, mixer shift, comb delay,
skip count, NCO step; each makes `tb_if` fail (a phase increment error of 1 LSB does not: it is below the
resolution of the sine table in these runs).
For point groups (2026-12-05): `nco_restart` not wired (`tb_if` fails), `no_wait` accepted with `spi_en` / `att_en`
(`tb_sweep`), `no_wait` ignored (both).
For the capture wiring (2026-12-05, `tb_cap`): `len` not wired, soft reset not clearing, no auto-increment,
`CAP_ADDR` write ignored, stream selection ignored, over-range or count not wired, wrong depth or feature bit, table
depth still 12: each makes `tb_cap` fail.

For the channels (2026-12-05): abort accepted between the words, only one word stored, `rd_ch` stuck at 0 (each
makes `tb_ddc_top` fail); over-range always from channel 0 (`tb_if` fails; `tb_dsp_ddc` does not see it).

For FFT mode (2026-12-06): no alignment register before `det_sum`, I and Q not swapped, the abort check on 4 bits of
the word counter, `logn` not limited, over-range lost, always one frame (each makes `tb_fft_top` fail). Not limiting the
channels in FFT mode survives: it changes no result.

RTL files carry no `timescale`; `sim.sh` passes `-timescale 1ns/1ps` to xelab.

Every testbench prints `TB PASS` or `TB FAIL: <reason>` and ends with `$finish`. `rtl/scripts/sim.sh` runs
them in xsim and fails on anything else. The same vectors are produced from the Python model, so model and
RTL are checked against each other.

## 11. Differences to the plan (appendices A, B, contract in 1a)

- Table entries are generic SPI words with flags instead of "R0 plus resend-shadow bits". Reason:
  `Adf4351.registers()` changes R1 (MOD, prescaler), R2 / R3 (integer mode) and R4 (divider) between points;
  shadow registers in the PL could not follow that without knowing register contents. So `SHADOW_R1..R5` and
  `CTRL.send_init` do not exist.
- Table and results are reached through address / data registers instead of windows at 0x1000 / 0x4000: the
  core fits one 4 KiB page and the depth is a parameter (default 8192 entries since map 2.2, 4096 results).
- `N_POINTS` became `N_ENTRIES`; the number of points is `POINT_COUNT`.
- Result words carry the per-point lock flag in bit 31.
- Agreed with the Python model on 2026-11-14 (the model's readings are listed in `handover-F1.md`): the points
  above on refused start, table writes while busy, soft reset and the `PE4302` write are the result.
- Added: `DET_CFG`, `DET_TEST`, `DET_PUSH` (PS-fed samples make Phase 2 measure with the ADS1115), `CAPS`,
  `PE4302.active_high`, `CTRL.stop_on_err`, `CTRL.irq_ack`.
- Up to map 1.3 `sadiy_top` had `_o / _t / _i` triples for the PE4302 pins; map 2.0 removed the pins.
- Register map 1.1 (2026-11-14, user request "no software in the measurement loop"): the ADS1115 reader in the
  PL as source 3 (the plan's S10 named an SPI ADC that does not exist on the board; source 2 stays free for it),
  `ADC_*` registers, `ADF_PINS.ce`, CE and I2C through the pin mux, more `PIN_STATE` bits. With these a
  platform needs only the registers: `sw/sadiy_ebaz/platforms/ebaz_pl.py` (no spidev, GPIO or I2C device).
- Register map 1.2 (2026-11-15, user request: build the fast path before an ADC adapter exists): one sample
  stream format for every ADC (8b), a software-filled generator in place of the ADC, and the IF path (8c) as
  a second detector mode. The plan's Stage B FFT and FIR filters are not part of it.
- Register map 2.0 (2026-11-25, user decision): ADS1115 reader and the direct PE4302 pins removed; the PE4302 goes
  through a PCF8574 on I2C (`ATT_I2C`, `ATT_I2C_DIV`, `ATT_STAT` at 0x080..0x088), `PIN_STATE.pe_*` removed,
  `i2c_pl` = pin owner, `DET_CFG.src = 3` = 2. Major version because software of map 1.x would misuse it.
- Register map 2.1 (2026-12-05, user request, plan `vbw-plan.md` task R1): table flags `nco_restart` and `no_wait`
  for several points per LO step, announced in the new register `FEATURES` (the plan said a `CAPS` bit; `CAPS` has
  none free).
- Register map 2.2 (2026-12-05, user's go for the integration, relayed by session L): the capture buffer (`CAP_*`,
  `FEATURES.capture`, 8e) and a sweep table of 8192 entries (`CAPS`; a 4001 point sweep without point groups needs
  5600 to 6800). The result memory stays at 4096 until a point stores several words.
- Register map 2.3 (2026-12-05, step 5 of `vbw-plan.md`): four down-converter channels (`DDC`, `DDC_CH_STEP`,
  `FEATURES` bit 2, 8f); result memory 8192. The IIR video filter of the plan was dropped and its code removed.
- Register map 2.4 (2026-12-06, step 6): FFT mode up to 4096 points (`FFT`, `FFT_BINS`, `FEATURES` bit 3, 8g);
  result memory 16384.
- Register map 2.5 (2026-12-06, user request after the board's floor reading): the down-converter rounds half up at
  the mixer product and the output shift (8d, "Floor"); no register changes.
- Register map 2.6 (2026-12-06, user request after the FFT 4096 board timing): `fft_r2` starts one butterfly per
  clock (two memory banks by address parity, 5-clock pipeline), so an FFT frame computes about 4 times faster;
  results bit for bit the same, no register changes. The version is raised because the software's time estimates
  depend on it.
- Session R also owns the Vivado project for the engine (`rtl/fpga/`, user decision 2026-11-14). Session L's
  `rtl/vivado/` (Phase 1, `pins.toml`) is untouched and stays the master for pin locations.

## 12. How to change things (for the maintaining session)

Always: edit, `rtl/scripts/test.sh` (generators, pytest, all testbenches), then `rtl/scripts/build_bit.sh` if
the change must go to hardware, then add a dated entry to `zynq-ebaz/log_rtl.md`.

- **New or changed register**: edit `regmap.toml` (bump `[map] version` and the `VERSION` reset value if
  software must notice), run `rtl/scripts/gen.sh`, connect the new port in `sadiy_top.sv`, mirror the
  behaviour in `ebaz_pl_model.py`, describe it in this file, extend `tb_sweep` or `tb_axil_regs`.
- **New sequencer step**: add the state at the end of the encoding (do not renumber), describe it in
  section 6 first, mirror in the model, regenerate vectors (`gen.sh`), extend `tb_sweep`.
- **New ADC**: write an adapter module that outputs the sample stream of section 8b (`valid`, signed
  `data[15:0]`, `ovr`), instantiate it in `ebaz_sadiy_top.sv` and connect it to `det_ext_*`; add its pins to session L's
  `pins.toml` (ask L, via the log). `sadiy_top` does not change.
- The SPI and I2C pads are false paths in `rtl/fpga/constraints/timing.xdc` (slow signals, DAT changes
  half a bit away from the sampling edge). If the SPI is ever run faster than 10 MHz, put the three output
  registers of `pin_mux` into the IOBs instead.
- **Timing fails** (`build_bit.sh` reports WNS < 0): do not relax constraints. Report the path in the log;
  typical fix is one more register stage on the failing path. If two attempts fail, write an escalation
  (plan, section 1).
- Do not: add vendor primitives to `rtl/src/`, drive pins from anywhere but `pin_mux`, make the RTL emit an
  SPI word that is not in the table, change the reset value of `PE4302.manual` (or of `ATT_STAT.levels`) or the idle levels of LE / CLK.
