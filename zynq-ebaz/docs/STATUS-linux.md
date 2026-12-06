# STATUS (session L, Linux) - 2026-11-14

> **State 2026-12-06:** the updates below end on 2026-12-05. The later work (VBW plan, register maps 2.1 to 2.5, all on
> the board) is in `handover-L.md`, `vbw-tasks-L.md` and the board results in `ebaz-pl-measurements.md`.

## Update 2026-12-05: the AD9226 sweep works on the board (newest)
- User bench: swept a 100 MHz signal, "It works". Trace `trace-20261205-000839_100M.csv` (main checkout, not in git; 98..102 MHz, 736 points, 5.4 kHz step, att 0 dB): peak -4.4 dBm at 99.997 MHz (-20 dB points centred on 100.000 MHz), -3 dB width 22..27 kHz (CIC R 1000 gives 26 kHz), floor median -60.6 dBm (model -61), about 56 dB below the peak.
- Level (user, same day): `chain_gain_db` = +8.0 in `config/default.toml`. SI5351 through a 10 dB pad; scope (1 MΩ, 50 Ω terminator at a T, 50 cm from the pad's T) -14 dBV, GUI -2.3 dBm with gain 0. Direct reading gives +8.7 dB; the ~15 pF of the scope input makes it read about 1..1.6 dB low (estimate), hence 7..8. A reading without terminator is not usable (open line near a quarter wave). With the new value on the board the same setup shows -10.3 dBm (as expected; this checks that the setting is applied, not its accuracy).
- Linearity (user, same day): the 10 dB pad replaced by a 20 dB one gives -21.3 dBm (frequency not stated; before -10.3 at 100 MHz, -11.6 at 50 MHz): 9.7..11 dB for 10 dB, no sign of compression at this level.
- 50 MHz: -11.6 dBm with the 10 dB pad, scope as at 100 MHz. The scope hookup (T, 50 cm, ~15 pF) is frequency dependent by an estimated 2 dB, so flatness is not established; measure without T pieces (pad, cable, 50 Ω at the scope input).
- Open: level at other frequencies, OTR / over-range, filter and auto-range at wide spans, attenuator.

## Update 2026-12-04: AD9226 detector for the sweep (with R), not run on the board then
- Cause of the user's sawtooth: `sweepd` only had the engine's test ramp as detector. New: `[platform] detector = "ad9226"` (now in `config/default.toml`; `--test-ramp` still forces "test"), settings in `[ad9226]`.
- L: an offload with `level_unit = "dbm"` / `last_overrange` (core/sweep.py), `Detector.from_level_config`, auto-range target per detector, `Sweepd.shutdown` closes the engine. R: `sadiy_ebaz` (front end, IF path, `cic_r = "auto"`). Combined tree: 1026 tests, end-to-end on the PL model.
- User bench: the 10 MHz low-pass is replaced by a 30 MHz one; fixed attenuators on the RF input and the ADC input (values not told).
- Open: `chain_gain_db` not measured (dBm are ADC-input levels plus the PE4302 setting), 50 ohm full scale, capture phase at 10.7 MHz, nothing of this run on the board.

## Update 2026-12-03: second PCF8574 board at 0x23, address search; image with the ADC pads
- User: another PCF8574 board with A2 closed (0x23). `[attenuator] pcf8574_address` is now `"auto"`: 0x25, 0x23, 0x26, 0x27, then 0x3D, 0x3B, 0x3E, 0x3F, first that answers. Linux paths probe with a one-byte read; the PL path takes the pins once per address and reads `ATT_STAT.err_nack` (`RegOffload.find_att`, no RTL or register change). The Pins tab's PE4302 box shows the address. Tests only, no board.
- Image: `BOOT.BIN` (md5 2a0919fb…) now holds the ADC_PADS bitstream (G20 = adc_clk output from power-up, rest of the AD9226 block inputs); `image.ub` unchanged. Not on the board yet.
- For R: `pl_bringup.py` searches too (`configured_att_addresses`, `Ctx.find_att`). Your `rtl-spec.md` section 9, the `ATT_I2C.addr` doc in `regmap.toml` , a comment in `make_bringup_pkg.sh` and the attenuator paragraph that `gen_pinmap.py` writes into `docs/pinmap.md` still say the board is at 0x25.

## Update 2026-12-03 (latest): the HDMI terminations of the carrier; pins moved again
- **Finding (user, bench; L and R agreed with the schematic and the photos):** the carrier's HDMI socket ties A20 B19 B20 C20 D19 D20 F19 F20 (and, measured, E19) to 3.3 V with 49.9 ohm. On the AD9226 block (DATA1) this pulled seven data bits high whatever the module sent (codes 0xFFE and 0xBAF) and the clock pad A20 idled at 1.5 V. Also on the carrier (vendor schematic, R): H16 / H17 = CH340 UART, D18 = buzzer transistor, H18 / K17 / E19 = LEDs through 2 kohm, so **DATA1 carries nothing any more**.
- R moved the signals in `rtl/vivado/pins.toml`: AD9226 = DATA2 pins 5..20 (same pin numbers and row order as before), ADF4351 CLK L20 -> P20 (DATA3-11), I2C SCL L17 -> N17 (DATA3-9), spare GPIO `pe4302_v[0..5]` to DATA3 R19 R18 P19 T19 U20 U19 (DATA3-14, -13, -15, -18, -17, -20). New bitstream needed; EMIO numbers, device tree and boot image unchanged (a BOOT.BIN built earlier still drives L20 / L17 as SPI clock / SCL until the new bitstream is loaded).
- L side: `pinmap_ebaz.py` (`DATA2_SIGNALS` = the 14 AD9226 names, `DATA3_SIGNALS` + `SPARE_EMIO` on DATA3, `DATA1_ROLES` empty, `HDMI_BALLS`), `pinmap.py` (SYN_CLK DATA3.11, I2C_SCL DATA3.9), `tools/gen_diagrams.py`, `hw/netlist.md` and the EBAZ figures, the tests (`test_platforms.py` also checks that no port uses an HDMI-terminated ball), CLAUDE.md, docs/gui.md and the hw/ documents.
- User action: re-wire the short connector (ADF4351 CLK to column 5 upper row = P20, SCL to column 4 upper row = N17), move the AD9226 ribbon from long-header rows 1..8 to rows 9..16, leave the short-connector sockets of L20 and L17 unwired, tie the ADF4351 PDR to its 3V3 pin and power the module from its 5 V jack (not through its 3V3 pin). Check with a meter that the DATA3 balls used (N17, P20, R18, R19, P19, T19, U20, U19) carry no load on the user's board (vendor carrier: LCD on N17 P20 R18 R19 T20, keys with 10 kohm pull-up on T19 P19 U20 U19 V20).

## Update 2026-12-02: DATA1 order follows the ADC module's header
- R (7b303d9, c68f19b): the 14 DATA1 balls are the same, only permuted so that they follow the module's header P2 (photo `docs/20261202_000500.heic`): DATA1-5 adc_clk, -6 d0, -7 d1, ... -19 d11, -20 otr. L: `DATA1_ROLES` in `pinmap_ebaz.py`, the DATA1 pinout figure and note, `hw/boards/ad9226-module.md`, the 10 MHz low-pass mention (user added one before the ADC; not decided how it is used).

## Update 2026-12-01 (latest): LCD, LEDs and keys of the old adapter removed
- User decision. Removed: the LCD / LED / key tools and tests, the device-tree nodes, the kernel fragment, the pin map entries; R took the ports out of `pins.toml`, the XDCs and the top level (new bitstream, no boot image change). Details in `log_linux.md`; how to undo `ebaz_lcd_top.sh install` on a board: `docs/ebaz-bringup.md`.

## Update 2026-12-01 (later): new adapter board, pins moved (newest)
- User's new adapter board (photo `docs/20261201_223227.heic`): R moved the balls in `rtl/vivado/pins.toml` (long header 2x24 = DATA1/2/3 pins 5..20 in a row, short connector 2x9 = the DATA3 balls plus L20 and L17); wiring table in `zynq-ebaz/docs/pinmap.md`, section "The new adapter board".
- L side done (uncommitted at the time of writing): `pinmap_ebaz.py` (`DATA2_SIGNALS`, new `DATA3_SIGNALS`, `DATA2_ADAPTER`, `DATA1_ROLES`, `DATA3_ADAPTER`, `SPARE_EMIO` incl. DATA2.13 = EMIO 4, notes, layout with DATA3 on the left), the `ebaz` pin ids of SYN_CLK / DATA / LE / LD / CE and I2C_SDA in `pinmap.py`, `tools/gen_diagrams.py` (wiring card, pinout notes), `hw/netlist.md` and the EBAZ diagrams, the tests (`test_platforms.py`, `test_platform_gui_smoke.py` for the new `pinmap-adapter.svg` 1560 x 1140, `test_gen_diagrams.py`, `test_synth_ce.py`) and the documents that named the old pins.
- Now: ADF4351 CLK = DATA2-18 (L20), DAT = DATA3-5 (M19), LE = DATA3-6 (N20), LD = DATA3-8 (M17), CE = DATA3-19 (V20), I2C SCL = DATA2-20 (L17), SDA = DATA3-7 (P18). No EMIO number, device tree or boot image changed: a new bitstream is the only thing to load, and the user re-wires the ADF4351 and the PCF8574 to the short connector.
- Open (R): whether the board's HDMI, LED and key parts load any ball is unknown; the AD9226 module's header order was unknown then and is read from the user's photo since 2026-12-02 (DATA1 order changed, see below). The two lanes have to be merged together (main is red in between, because `tests/test_platforms.py` compares `pins.toml` with `pinmap_ebaz.py`).

## Update 2026-12-01: PCF8574 at 0x25, on 5 V behind a level shifter (newest)
- User: this PCF8574 does not work at 3.3 V, so it runs on 5 V with a level shifter board on SDA, SCL and V1..V6; A1 is closed, address **0x25**. This replaces the 3.3 V supply and 0x27 in the block below.
- Software: default address 0x25; `pl_bringup.py` now writes the configured address into `ATT_I2C` (new option `--att-address`). The bitstream still resets to 0x27 and does not need a rebuild.
- **Open, resolve before powering:** the user reports the PE4302 on 5 V too. Datasheet 70/0056~02D: supply 2.7 to 3.3 V, absolute maximum 4.0 V, inputs up to VDD + 0.3 V.
- For R (R's files, not changed): `regmap.toml` reset of `ATT_I2C.addr` and its text, `tb_att.sv`, `rtl-spec.md`, `gen_pinmap.py` / `pinmap.md`, `gen_blockdiagram.py`, the comment in `make_bringup_pkg.sh`, `data2_pins.xdc` (one note in `pins.toml` / the XDC changed, so `check_pins.sh` differs until the snapshot follows).

## Update 2026-11-25: register map 2.0, PE4302 through a PCF8574, ADS1115 removed
- User decision (relayed by R): the ADS1115 and the six PE4302 GPIO lines are removed; the PE4302 is driven by a PCF8574 on I2C (P0..P2 = V1..V3, P4..P6 = V4..V6, P3 = backlight, 0x27). R: PL engine and register map 2.0 (on `main`). L: drivers, bench mode, `ps_backend`, tools, pin maps and figures, GUI, `pins.toml` (notes; port names unchanged), documents, tests. **Nothing of it has run on the board.**
- `pins.toml` changed (announced here as its header asks): DATA2-14..19 are spare EMIO GPIO (`inout`, port names `pe4302_v[0..5]` kept), notes of the two I2C pins. The PCB files are untouched.
- At the bench: PCF8574 board on 3.3 V, 2.2 kohm pull-ups on V1..V6, old attenuator wires off DATA2-14..19, a map 2.x bitstream (the deployed software refuses 1.x). `/dev/i2c-0` must not be used while the engine owns the pins (`ps_backend` refuses).
- Not mirrored: the comments in `sw/deploy/petalinux/system-user.dtsi` changed; the copy in the PetaLinux project still has the old comments (no functional difference, no rebuild needed).

Branch `linux`, worktree `../SAdiy-linux`; everything below is committed on `main` (CE control, `4beac24`). The newer updates further down take precedence over this block.

## Done
- Ramp self-test (2026-11-21): `~/sadiy/selftest.sh` runs the PL sweep path with the engine's test ramp and gives PASS/FAIL; spec, criteria and the answers of R in `docs/selftest.md`. Not run on the board yet: first run is `./selftest.sh --wrap` (exit 0 = PASS).
- PetaLinux project `/media/patrik/Workspaces/HW/ZYNQLinux/ebaz4205_sadiy/` (not in git; mirrored files in `sw/deploy/petalinux/`). Image built three times; the first (Phase 1) booted on the board on 2026-11-14 (`ebaz-baseline.md`: kernel 6.12.40, Ethernet 100 Mbit, Python with zmq, numpy, spidev).
- S1: `sw/tools/ebaz_baseline.sh` RAN (result in `docs/ebaz-baseline.md`).
- S2: `rtl/vivado/pins.toml`, `gen_xdc.py`, constraints (generated). Tests: `sw/tests/test_pins_xdc.py`. Schematic check: DATA2 consistent; DATA1-13 mismatch (D19 vs D20) to resolve before Phase 4.
- S3: Vivado Phase 1 flow ran (XSA ok, WNS +23.7 ns); image built. Phase 1 files kept in `images/phase1-backup/`.
- S4 (partly): EMIO readback of V1..V6 and CE passes, LD reads 0 with nothing connected (`docs/ebaz-bringup.md`).
- Python deploy: `sw/deploy/deploy_to_board.sh` (sadiy, sadiy_ebaz, `tools/bringup.py`, `sw/tools`); not run yet.

## Next (needs the user at the board or bench)
1. (LCD, LEDs and keys: support removed 2026-12-01, see `docs/ebaz-bringup.md`.)
2. S4 rest: pin locations on DATA2, SPI frames on the logic analyzer, adapter connected, `synth-ce`, PCF8574 and PE4302 walk, ADF4351 at 100 MHz.
3. Then S5 (`ebaz-ps` backend, sysvinit script for `sweepd`) and S7 (`ebaz-pl`, `/dev/mem` registers).

## Blockers / questions to R
- None open. (The CE mux asked for below was built by R in register map 1.1, with `pin_owner_act` as the owner bit and `ADF_PINS.ce` as the engine's level; `ce_owner.py` follows that.)

## Update 2026-11-14: platform choice in GUI and CLI
- Done (uncommitted): `sweepd --platform`, GUI Pins tab selector or `sa_gui --platform` (other board hidden), `pinmap_ebaz.py`, EBAZ figures and netlist column, tests. Details in `log_linux.md`.
- Superseded by the 2026-11-15 updates below: R's PL backend sweeps on the real board and `--bench-only` gives Linux the pins; neither has run on the board.

## Update 2026-11-14 (evening): image for R's new hardware
- Image rebuilt from R's engine XSA (SPI1 EMIO, 18 EMIO GPIO). (It had the ST7789 LCD, 3 LEDs and 5 keys in the device tree and the framebuffer console in the kernel; removed from the repo's files 2026-12-01.) BOOT.BIN (rebuilt 2026-11-15 14:53 from R's XSA of 2026-11-15 00:03) holds the engine bitstream of register map 1.2; the card of 2026-11-14 had map 1.0 (no ADS1115 reader, no CE / I2C mux), with which only `--bench-only` and detector `ps` / `test` work. Not booted yet. Details in `log_linux.md` and `docs/ebaz-bringup.md`.

## Update 2026-11-15: bench mode on the real board
- `sweepd --platform ebaz --bench-only` now works on the board (Pins tab, raw ADF4351 / PE4302 / ADS1115 access, patterns) with Linux owning the pins: `sw/sadiy_ebaz/ps_backend.py`. It hands the pins back from the PL engine if needed. No RTL change required. Run on the board 2026-11-16 (user report, map 1.2 loaded): setting ADF4351 frequencies, setting the attenuation and getting ADS1115 values worked. Not reported individually: lock detect per frequency, PE4302 weights and polarity, patterns, CE. While `sweepd` sweeps (`--platform ebaz` without `--bench-only`) there is still no bench mode.

## Update 2026-11-14 (late): ADF4351 CE control from Linux, BBB and EBAZ
- Done: `drivers/synth_ce.py` (`SynthCe`: on / off / release / status, flags that the chip lost its registers after a power-down), `python tools/bringup.py [--platform ebaz] synth-ce on|off|release|read [--dry-run] [--pl-owner]` (BBB P9.27, EBAZ DATA3.19 = EMIO 6 = Linux line 60), `sadiy_ebaz/ce_owner.py`, 12 new tests. Dry-run only; nothing run on a board.
- CE is Linux's today (`adf4351_ce` goes straight from EMIO 6 to the pad, `rtl-spec.md`). The user wants the PL able to take it over through an internal mux, with the Linux EMIO state ignored while it does.
- **For R (superseded 2026-11-15, R built the mux in map 1.1 under other names; see the bench update below):** if you add the mux (`ce_pad = engine_owns_ce ? engine_ce : emio_ce`), add a read-only bit **`STATUS.ce_engine`** to `regmap.toml` (1 = the engine's CE reaches the pad). `ce_owner.py` looks for exactly that name; without it Python reports "Linux always". Keep the IOBUF reading the pad, so `emio_tri_i[6]` stays the pad level. Boot default must stay "Linux owns, EMIO tri-stated" (the adapter holds CE high). Say in `rtl-spec.md` whether the owner follows `pin_owner` or has its own bit, and whether the engine drives CE high only during a sweep or all the time.
- Not done: `sweepd` hardware backends do not call `SynthCe` yet (S5/S7); the bench's Pins tab drives CE as an ordinary pin (it knows nothing of the PL owner).
