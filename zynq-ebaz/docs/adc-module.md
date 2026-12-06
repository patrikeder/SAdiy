# AD9226 module and the IF filter in front of it

State 2026-12-06: the module is wired to DATA2 and **the sweep with it works on the board** (register map 2.5; the chain
has one 30 MHz low-pass and fixed attenuators; `chain_gain_db` = +8 dB measured at 100 MHz only). Board results:
`ebaz-pl-measurements.md`; open points in section 5. User decision: the IF digitizer is the AD9226 module
below; the log detector (AD8310 / AD8318) is not bought. The module's data in section 1 come from the seller's listing
(images in `adc-module/`, the listing text could not be fetched automatically). Items marked **check** still need
measuring; sections 2, 3 and 3a are the plan as it was made, not the chain as built.

## 1. The module (listing, "AD9226_01")

| Item | Listing says | Note |
|---|---|---|
| ADC | AD9226, 12 bit, 65 MSPS maximum | 13 parallel data lines: D0..D11 and over-range (OTR) |
| Input | 1 channel, SMA (and an XH2.54 socket), 50 ohm, range 10 Vpp (+-5 V) | 10 Vpp into 50 ohm is about +24 dBm full scale. The plan's "about 8.4 dB attenuation" came from another project; 10 Vpp against the ADC's 2 V range would be about 14 dB. **check** |
| Analog bandwidth | -3 dB at 320 MHz | the ADC sees (and aliases) everything the mixer delivers up to that, so a filter in front is needed |
| Reference | internal 2 V | |
| Supply | 5 V DC, 4.75 to 5.25 V (screw terminal or header) | an on-board regulator (photo: 3V3 pads, U5) makes 3.3 V |
| Logic level | 3.3 V | answers user task U2 (DRVDD = 3.3 V) as far as the listing goes. **check** with a DMM on the module's 3V3 net |
| Clock | none mentioned, no oscillator visible on the photo | the FPGA supplies it (CLK pin of the header); the example is Verilog for a Cyclone board |
| Header | 2.54 mm, GND, +5 V, data, CLK | the pin labels are not legible on the photo. **Need:** a close-up or the seller's pin table before the cable to the new adapter board is made |
| Coupling | not stated | **check** (AC or DC coupled; decides whether a bias path is needed after a bandpass; a low-pass passes DC) |
| Size, weight | 54 x 37 x 23 mm, 16 g | |

Files: `adc-module/ad9226-module-photo.png` (board), `adc-module/ad9226-listing-parameters.png` (listing table; the
user's original `docs/ADC_param.png` is an AVIF file with a .png name and does not open in every viewer).

## 2. Level plan (estimates)

- Full scale about +24 dBm at the module input (listing). With the chain gain of about 26 dB (amp 31, PE4302 1.5,
  LPF 1.5, mixer about 0, IF filter 1.5 instead of the 6 of the ceramic filter) full scale is about -2 dBm at the RF
  input at 0 dB attenuation, which matches the old detector window. No IF amp is needed to start.
- **The amp limits the top first** (session L, `docs/architecture.md`): the 30 dB amp compresses at about -19.5 dBm at
  the RF input, about 17 dB below the ADC's full scale of about -2 dBm. The usable top of the range is therefore the
  amp's compression point, not the ADC; the old auto-range target (-15 dBm at the detector) has to be restated for
  the ADC (a level at the ADC input well below full scale, e.g. 10 to 20 dB under, so that the amp stays linear).
  PE4302 attenuation ahead of the amp (as in the existing sweep) is what protects both.
- Quantization noise (70 dB SNR over fs/2 = 25 MHz at 50 MS/s) is about -90 dBm in 1 kHz at the module input, so
  about -115 dBm at the RF input; the chain's noise figure (about -104 dBm with 10 dB NF) will dominate. Measure it.
- Over-range: OTR goes into the result word (bit 30) as for the existing IF path.
- **Measured** (2026-12-06, map 2.5, `ebaz-pl-measurements.md`): noise floor about -76.5 dBm at the RF input at 26 kHz RBW
  (swept), about -83 dBm at 4.4 kHz (FFT mode); a 100 MHz signal of -10.1 dBm reads within about 0.2 dB swept and FFT.

## 3. Sample rate and the anti-alias filter

The IF is 10.7 MHz. Anything at fs - 10.7 MHz (and fs + 10.7, ...) folds onto it; the DDC window is about +-1.5 MHz.
The only low-pass module on offer (listing: 7th order Chebyshev type I, 1 dB ripple, SMA, 50 ohm, up to 70 dB
stopband, insertion loss 1 to 2 dB typical, 3 dB maximum) has a 30 MHz cutoff. Ideal attenuation of such a filter
(real ones are limited to about 70 dB by parasitics) over the fold band fs - 10.7 +- 1.5 MHz:

| fs | fold band | one module | two modules in series | note |
|---|---|---|---|---|
| 25 MS/s | 11.8 to 14.8 MHz | 0 dB | 0 dB | useless: the low-pass does nothing below 30 MHz |
| 40 MS/s | 27.8 to 30.8 MHz | 1 to 4 dB | 2 dB | useless |
| 50 MS/s | 37.8 to 40.8 MHz | 31 to 38 dB | about 62 dB | divide-by-2 of the 100 MHz fabric clock |
| 65 MS/s | 52.8 to 55.8 MHz | 59 to 63 dB | far more | needs its own clock (MMCM, e.g. 100/2 x 13 / 10) and a clock-domain crossing into the engine |

Consequences:
- **50 MS/s is the minimum** with this filter. One module alone leaves ghost responses at about -31 to -38 dBc for
  a strong signal 28.6 MHz away from the tuned frequency (RF = LO - 10.7 -+ 28.6 MHz).
- **Decision for the first build** (as built since 2026-12-05: **one** 30 MHz module, so 31 to 38 dB ideal, see above):
  50 MS/s, two 30 MHz modules in series (SMA-SMA adapter), about 62 dB ideal.
  Passband ripple of up to 2 dB at 10.7 MHz is fixed and is removed by calibration (flatness over the window). A
  home-made 5th-order bandpass at 10.7 MHz, about 3 MHz wide (T37-6 or T50-6 toroids, C0G capacitors), would
  also limit the total power reaching the ADC and is the upgrade if the low-pass proves too weak or overloads.
- The same idea as the image rejection can remove what is left: sweep once more at a different sample rate (alias
  responses move, wanted ones do not) and take the minimum. Costs a second sweep; not planned.
- The IF path at 50 MS/s is simulated since the front end exists (`tb_if`: tone through the front end at `div` 2,
  bit-exact tie-off). The CIC ratio doubles for the same RBW (R = 64 at 50 MS/s about R = 32 at 25 MS/s).

### 3a. A 10 MHz low-pass module in front of the ADC (user, 2026-12-01)

**Superseded 2026-12-04 (user):** this module is replaced by a 30 MHz low-pass; the IF stays at 10.7 MHz. Fixed attenuators
were added at the RF input and at the ADC input (values not recorded here). As of 2026-12-05 the chain has **one** 30 MHz
low-pass, not the two in series planned above.

The user added a 10 MHz low-pass module before the ADC and can add one more 30 MHz module if needed. The module's type is
not recorded; the ideal numbers below assume the same class as the 30 MHz one (7th order Chebyshev, 1 dB ripple, cutoff =
ripple edge; if the 10 MHz is the -3 dB point the values are about 2.5 dB worse at 10.7 MHz). Ideal attenuation, real modules
stop at about 70 dB:

| frequency | 10 MHz module | one 30 MHz module | meaning |
|---|---|---|---|
| 9.2 MHz (low edge of the DDC window at IF 10.7) | 0.9 dB | 0.7 dB | |
| **10.7 MHz (the IF)** | **11 dB** | 0.3 dB | the IF sits above the cutoff |
| 12.2 MHz (high edge of the window) | 28 dB | 0 dB | 27 dB tilt across the +-1.5 MHz window |
| 11.8 .. 14.8 MHz (fold band at 25 MS/s) | 24 .. 46 dB | 0 dB | |
| 27.8 .. 30.8 MHz (fold band at 40 MS/s) | 70 dB (real) | 1 .. 4 dB | |
| 37.8 .. 40.8 MHz (fold band at 50 MS/s) | 70 dB (real) | 31 .. 38 dB | |

- **Alias protection is no longer the problem:** the 10 MHz module alone gives about 70 dB at the 50 MS/s fold band, more
  than the two 30 MHz modules (about 62 dB). An additional 30 MHz module would add nothing there.
- **The IF is.** The IF is 10.7 MHz because of the ceramic filter that is no longer in the design, and the DDC window
  (+-1.5 MHz) would sit on the steep edge of the 10 MHz module: about 11 dB loss at the IF and a 27 dB slope across
  the window, which flatness calibration can only partly take out and which costs dynamic range at the high edge.
  Options: (1) lower the IF to about 5..7 MHz (`[rf] if_hz`, the LO presets and `IF_NCO` follow; the window then
  stays in the flat part: 4 MHz +-1.5 MHz is below the cutoff, and the fold band at 50 MS/s stays far away); the
  image of the low-IF mixer is then 2 x IF = 10..14 MHz from the wanted signal instead of 21.4 MHz, which only matters
  for `image_reject` and strong signals close to the tuned frequency; (2) keep 10.7 MHz and use the 30 MHz modules only
  (the 10 MHz module out); (3) measure the module's real response at 9..13 MHz first (signal generator or the
  ADF4351 into the module, scope on the output). Nothing is decided; no software or RTL setting was changed.

## 4. The new adapter board and the pins (2026-12-01, order changed 2026-12-02, moved to DATA2 on 2026-12-03)

The user's new adapter board (photo `docs/20261201_223227.heic`) replaces the HelloFPGA board and the "adapter v2" that
this section used to ask for. Its long header carries DATA1, DATA2 and DATA3 (pins 5..20) one after the other; the AD9226
block is **DATA2, rows 9..16, bank 35** (it was DATA1, rows 1..8, until 2026-12-03: the carrier's HDMI socket ties A20 B19 B20 C20
D19 D20 F19 F20 to 3.3 V with 49.9 ohm, and E19 was measured terminated too, so seven data bits read 1 whatever the module sent and
the clock pad idled at 1.5 V; those nine balls are not used by any signal now). Everything about the board, the balls and the reasoning is in `pinmap.md`
(section "The new adapter board") and `pinmap-adapter.svg`; the constraint file is `rtl/fpga/constraints/adc_pins.xdc`.

| Header row | Left | Right |
|---|---|---|
| 1 | J18 D0 | G20 CLK |
| 2 | H20 D2 | G19 D1 |
| 3 | 3.3 V | J19 D3 |
| 4 | GND | K18 D4 |
| 5 | J20 D6 | K19 D5 |
| 6 | L19 D8 | L16 D7 |
| 7 | L20 D10 | M18 D9 |
| 8 | L17 OTR | M20 D11 |

(DATA2 pins 6, 5 | 8, 7 | 10, 9 | 12, 11 | 14, 13 | 16, 15 | 18, 17 | 20, 19: the same pin numbers as the first version on DATA1, so the
wire block moves from long-header rows 1..8 to rows 9..16 unchanged. L20 and L17 are also on the short connector (columns 2 and 3,
lower row): leave those two sockets unwired.)

The rows are the pairs of the module's own header P2 (photo `docs/20261202_000500.heic`, read from the silk): P2 is
2 x 10 with +5V, GND on one end and GND on the other, and between them the pairs D0 | CLK, D2 | D1, D4 | D3, D6 | D5,
D8 | D7, D10 | D9, OTR | D11 (first signal on the row that also carries the even bits). The first version of the map ran D0..D11,
OTR, CLK through the rows, which put CLK at the far end, away from D0 / D1 where the module has it (user, 2026-12-02).
- **Order and balance:** the module's pairs row by row (CLK next to D0 and D1, as on the module); the left column carries
  D0 D2 D6 D8 D10 OTR, the right one CLK D1 D3 D4 D5 D7 D9 D11 (D4 is the one even bit on the right: the left column has only
  six free balls, and the pair D4 | D3 is split by the 3.3 V / GND rows); one bank; nothing else is
  constrained on these balls (the former adapter's LEDs, keys and display are gone from the pin map; its UART header, buzzer and HDMI are not on
  the new board's constrained pads). Package delay of the data balls 58.2 to 132.3 ps (spread 74.1 ps,
  0.37 % of the 20 ns period; the DATA2 balls are farther from the die centre than DATA1's 51.2 to 76.2 ps), OTR on L17 (90.3 ps), CLK on G20 (61.3 ps). Board traces are not known and not matched;
  `FE_CFG.phase` absorbs fixed offsets. Each data pad has its own register in the I/O cell (`adc_d_q`, `adc_otr_q` in
  `ebaz_sadiy_top.sv`, ADC_PADS builds only): the same short pad-to-register path on every line, one clock more latency than
  the tie-off and generator sources (the first register of `adc_ad9226` sits behind the source mux and cannot be packed
  into the I/O cell).
- **Module header:** read from the photo's silk (2026-12-02); if a wire turns out to be on another pin, change only
  `adc_pins.xdc` and `pins.toml` (and `pinmap_ebaz.py` of session L). With a mirrored plug the pairs stay in their rows and only
  swap sides. Check D0 / CLK with a meter before the first power-up.
- **Check before wiring:** with the board off, the resistance of each DATA2 ball on the long header to the 3.3 V pin and to GND
  (the test that found the HDMI resistors: 49.9 ohm to 3.3 V); nothing below some hundred kohm on any of the 14. Nothing with a
  sink may be plugged into the HDMI socket. 5 V and GND for the module (wide enough for a few hundred mA, filtered) come from the adapter's 5 V
  input or a separate supply, not from the 3.3 V of the header's row 3; the 3.3 V logic comes from the module itself.
- Series resistors on the data lines near the FPGA of 33 to 100 ohm, 33 to 47 ohm on `adc_clk` at the FPGA, would be
  better than the 22 ohm of the EBAZ board alone; the new adapter board has none on the long header as far as the photo
  shows. Keep the cable between adapter and module short; sample delay is adjustable in the `adc_ad9226` module
  (constant latency of 7 clock periods is not corrected).
- Since register map 2.0 (2026-11-25) the PE4302 hangs on a PCF8574 on the I2C bus; the control signals (ADF4351 SPI,
  lock detect, CE, I2C) are on the new board's short connector, so the long header is free for the ADC and expansion.

## 5. Open points

Settled on the board (2026-12-04 / 05): the module's header order (read from its silk), the pins in a `SADIY_ADC_PADS=1`
build, clock, capture and data lines (`pl_bringup.py adc`, 11 / 11; every code present in a span of 408), the sweep.

1. Order of D8, D9, D10: needs more than about 1.3 Vpp at the module input (a span past code 256 around mid scale
   exercises D8; D10 needs about 3 Vpp). **User at the bench**
2. Input impedance (the listing says 50 ohm): the full scale of `full_scale_dbm` and every dBm value assume it. Coupling
   and the 3V3 net are not measured either. **User at the bench**
3. OTR: never driven high on purpose (the flag was seen once, in a 1 kHz run). **User at the bench**
4. Capture phase at 10.7 MHz: phases 0 and 1 read the same at 1 MHz; `[ad9226] phase` = 1 is not confirmed at the IF.
5. Level over frequency and the attenuator's steps are not calibrated (L, `STATUS-linux.md`).
6. What load the AD831 IF port wants (datasheet or module photo). **Open**
7. `ebaz4205-zynq-plan.md` appendix E still says "the module attenuates its input by about 8.4 dB" and
   "DRVDD = 3.3 V to check"; this file has the newer facts.

## 6. What is built (register map 1.3, 2026-11-23)

The front end as first built. What came after it (down-conversion channels, capture buffer, FFT mode, rounding):
`rtl-spec.md` sections 8c to 8g.

The engine has an ADC front end (`rtl/src/adc_fe.sv`, `rtl-spec.md` section 8d, registers `FE_CFG`, `FE_TIE`,
`FE_TG_INC`, `FE_STAT`; `VERSION` >= 0x00010003 tells software it exists). It runs without the module and without
pins, so the whole path can be tested before the module is wired:

| `FE_CFG.src` | Data lines | Use |
|---|---|---|
| 0 | tie-off (`FE_TIE`) | constant stream: bit-exact IF path result, OTR path |
| 1 | traffic generator: ramp / walking one / tone / constant | clock, capture, conversion, data-line order (walking one), IF path at 50 MS/s |
| 2 | pins (`adc_d`, `adc_otr`) | the module; needs a build with `SADIY_ADC_PADS=1` and the module wired to DATA2 (section 4) |

The board runs a build with `SADIY_ADC_PADS=1`. Pins in the default build: none for the ADC (data lines tied to 0x800, no `adc_clk` pad). `adc_pins.xdc` has the
14 DATA2 balls of pins.toml in the pairs of the module's header (section 4); it is not used by the default build.

Use on the board (after loading the 1.3 bitstream): `./run.sh fe` runs the checks above automatically (no module
needed). To look at the generator in the GUI: the virtual spectrum of session L still uses the sample generator;
the front end is read through `FE_STAT` and the IF path (`FE_CFG.src = 1, tg_mode = 2`, `DET_CFG.mode = 1`,
`DET_CFG.src = 2`, `IF_NCO` = `FE_TG_INC`).
