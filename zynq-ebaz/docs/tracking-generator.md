# Tracking generator with a second ADF4351: design draft

Draft of 2026-12-27 for `hw/todo-parts.md` item 11. **Nothing of it is built, simulated or measured**; no RTL, software or pin file was changed. Based on main at 2b8de5b (register map 2.6). Paths below are relative to the repo root. Decided and open points: section 12.

Marks: **[A]** = assumption, to be checked. **[calc]** = calculated for this draft from repo code or figures, not measured. Everything else names its source. ADF4351 datasheet facts are from ADI's PDF (section 13).

## 1. Result in short

- **It fits.** One free ball, one new table bit, two gates for LE, one register bit. Estimated cost: half a BRAM tile (54 -> 54.5 of 60). The BRAM is not the obstacle; the timing margin of the 2.6 build (WNS +0.17 ns) is the thing to watch.
- **LE2 on T20 (DATA3-16)** (proposed, the pins are not decided), the only unused ball of the short connector. Lock detect 2 on R19 (DATA3-14), a hardware RF-off line on R18 (DATA3-13); both are spare GPIO today.
- **Table word 1 bit 12 = "this SPI word goes to the second chip"**, as session R proposed. Per point: TG words first, then the LO words, whose R0 carries `measure`. Both PLLs settle at the same time.
- **Point groups, parallel channels and FFT are off in tracking mode.** They measure several RF frequencies at one LO setting, but the generator is at only one of them.
- **Sweep time about 160 ms for 401 points** at 26 kHz RBW, or about 110 ms at 120 kHz [calc]. The second chip's SPI words cost only 5 to 6 us per point; losing the groups is what costs time.
- **Common 25 MHz reference is needed** for narrow RBW. A first test at wide RBW works without it.
- **20 dB pad to start**: about -24 dBm at the DUT, about 52 dB dynamic range over the measured floor [calc].

## 2. Principle

```
 25 MHz ---+--> ADF4351 #1 (LO):  f + 10.7 MHz ---------------> AD831 LO
           |
           +--> ADF4351 #2 (TG):  f --> 20 dB pad --> [ DUT ] --> analyzer RF input --> ... --> AD9226 --> PL
```

The LO is at RF + IF (`[rf] injection = "high"`, `if_hz` = 10.7 MHz), the generator at RF. The receiver sees the generator's fundamental through the DUT at every point. The result is S21 magnitude only; there is no phase.

Range: 34.375 MHz (`freqplan.OUT_MIN_HZ`) to 480 MHz (`rf_max_hz`, set by the AD831's LO limit). `rf_min_hz` is 30 MHz, so **tracking mode has to start at 35 MHz**.

The alternative in `sna/` (LO directly into a broadband detector, up to 4.4 GHz) is blocked: it has no detector (`sna/README.md`). This design uses the working receiver instead.

## 3. Pins (proposal, not decided)

`T20` (DATA3-16, bank 34, short connector pin 13) is listed as free in `zynq-ebaz/docs/pinmap.md`. DATA2 is full (AD9226). DATA1 must not be used: nine balls are terminated or measured as such, and the other five are loaded on the vendor carrier.

| Signal | Ball | Connector pin | Short connector | Today | Linux side |
|---|---|---|---|---|---|
| `adf4351_le2` (required) | **T20** | DATA3-16 | pin 13 | free | select line, EMIO 8 (below) |
| `adf4351_ld2` (recommended) | **R19** | DATA3-14 | pin 11 | spare GPIO, EMIO 0 | reads EMIO 0 as today |
| `adf4351_pdr2` (recommended) | **R18** | DATA3-13 | pin 12 | spare GPIO, EMIO 1 | drives EMIO 1 as today |
| CLK, DAT | P20, M19 | DATA3-11, -5 | pins 10, 4 | shared with chip 1 | PS SPI0, unchanged |
| CE of chip 2 | none | | | strap high at the module | |

After this, four spare GPIO remain: P19, T19, U20, U19.

**LE2 while Linux owns the pins.** Three ways:

| Option | How | Verdict |
|---|---|---|
| a. Select line | EMIO 8 steers the PS chip select: 0 = LE1 follows it and LE2 stays high, 1 = the other way round | **recommended**: spidev is used unchanged; the EMIO width is already 18 and line 8 has no pad, so PS7, device tree and boot image stay |
| b. LE2 as plain GPIO | Linux toggles the level around a transfer | the transfer also pulses LE1, so chip 1 loads the word too, unless SPI runs without chip select |
| c. SPI0 SS1 through EMIO | second spidev device | changes PS7, device tree and boot image |

The select must change only while the PS SPI is idle. It has to read 0 while the line is undriven: `sel = emio_tri_o[8] & ~emio_tri_t[8]`.

**PDR2.** The module's `PDR` pin is the RF power-down: low mutes the outputs (`hw/boards/adf4351.md`, datasheet). With a pull-down at the module, the generator stays silent until Linux raises the line, also during boot and with no bitstream loaded. It needs **no RTL**: EMIO 0..5 go straight to the pads whoever owns the engine's pins. The module may have its own pull-up; measure first [A].

**LD2.** Without it a generator that did not lock looks like a deep notch in the DUT. The pad needs the FPGA pull-down, as `adf4351_ld` has, so that a missing cable reads "unlocked".

**Wiring**
- Pull-up of about 4.7 kohm from LE2 to 3.3 V at the module. Before the new bitstream is loaded T20 is not driven, and if LE2 rises after CLK / DAT traffic the chip loads whatever is in its shift register. Check with a meter that the idle level is a clear high [A].
- CLK and DAT go to two modules from single sockets, so a short Y cable is needed. The EBAZ has 22 ohm in series on each line. Check the edges at both modules with the scope.
- The idle chip sees CLK and DAT with LE high. The ADF4351 loads a register on the rising edge of LE, so the traffic alone changes nothing (as read from the datasheet; confirm at first light).
- Before wiring: T20, R19 and R18 against 3.3 V and GND with the board off. T20 went to the LCD on the former adapter; the new board is not recorded.

## 4. Table bit and block RAM

The table stores 44 of 64 bits: `{w1[11:0], w0[31:0]}` (`TBL_DW` in `zynq-ebaz/rtl/src/sadiy_top.sv`). Bits 0..11 of word 1 are all used (`rtl-spec.md` section 5), so bit 12 is the first free one, but it is not stored today.

**What wider entries cost.** The 8192-entry table takes 11 tiles (`dsp-modules.md`, trial build), i.e. eleven RAMB36 as 8K x 4: exactly 44 bits. One more bit needs one more RAMB18 (8K x 2): **+0.5 tile, and a 46th bit comes free**. Total 54.5 of 60 tiles, 91 % [calc]. Vivado may map it differently, so the build has to confirm it.

| Option | Entry | BRAM [calc] | For | Against |
|---|---|---|---|---|
| **A. Bit 12 = `chip`** | 46 bits stored, bit 13 reserved | +0.5 tile | one flag, one meaning; any entry can address either chip | new routing at 90 % fill |
| B. Reuse a flag | 44 bits: `nco_restart` (bit 6) with `spi_en` and without `measure` = second chip | 0 | no RAM change; bit 6 has no meaning today without `measure` | double meaning of a bit; a TG word can never carry `measure` (not needed here) |
| C. Table 4096 deep | 46 bits | about -5 tiles | frees RAM | 4001-point sweeps split again; reverses map 2.2 |

**Recommendation: A.** Fallback is B, if the full build with A misses timing. Both look the same to the rest of the software, because only `TableEntry.w1()` knows the encoding.

**Old bitstreams are the trap:** a core up to map 2.6 ignores bit 12 and would send the generator's word to the **LO chip**. The software must refuse tracking unless the feature bit (section 5) is set.

## 5. Register map 2.7 (proposal)

| Register | Change |
|---|---|
| `TABLE_W1` bit 12 | `chip`: with `spi_en`, 0 = LO chip, 1 = second chip. 0 gives the behaviour of 2.6 |
| `FEATURES` bit 5 | `synth2`: the second chip select is built |
| `ADF_PINS` bit 1 | `ld2_en`, reset 0: the lock wait needs both lock detects |
| `PIN_STATE` bits 16, 17 | `ld2`, `le2` (read-only) |

Minor version, off after reset, as every function since 2.1. `CTRL`, `STATUS` and the result word stay as they are. With `ld2_en` = 1, result bit 31 means "at least one PLL not locked"; `PIN_STATE` shows the level of both. A per-chip flag could later use result bit 28 or 29, which are reserved.

RTL behaviour:

- `le1 = le | chip` and `le2 = le | ~chip`, registered. `chip` is taken over with the word at `start` and held until `busy` ends, so an abort or `soft_reset` in the middle of a word cannot move LE to the other chip.
- `ld = ld1 & (ld2 | ~ld2_en)` goes into the present lock wait, including `T_LOCK_STABLE_US` and the timeout. LD2 gets its own two-stage synchroniser.
- Both LE lines go through `pin_mux`, idle high, and obey rule 4 of `rtl-spec.md` section 1 (no edge on a change of owner).
- Rules 1 and 2 stay: the PL only transports words, and the R4 words decide whether an output is on.

## 6. Sweep sequence and time

One point:

```
[TG: changed words] [TG: R0]  [LO: changed words] [LO: R0 + measure]   T_MIN  lock (both)  T_SETTLE  sample  store
```

The LO's R0 is last, so the existing `measure` entry stays as it is and `T_MIN_US` starts after both chips were written. The band selection of the ADF4351 takes 10 PFD cycles times the band select divider: 80 us at 25 MHz with the driver's divider of 200. The TG starts it slightly earlier than the LO, so `T_MIN_US` = 100 covers both.

**Extra time per LO step**

| Part | Time | Basis |
|---|---|---|
| SPI words of the TG | 4.9 to 5.9 us (1.4 to 1.7 words of 3.35 us) | [calc] `table_from_words` on the TG's plans, `SPI_DIV` 5 |
| Fixed waits | 0 | shared by both PLLs |
| Lock wait | 0 if the TG locks no later than the LO | [A] same module type and loop filter |

**Whole sweeps.** The measured columns are board times of map 2.3 with 100 / 50 us waits (`ebaz-pl-measurements.md`). The tracking column is [calc]: the ungrouped time plus the TG words.

| Span / points | Grouped, measured | One LO setting per point, measured | Tracking, same RBW |
|---|---|---|---|
| 4 MHz / 401 | 28.5 ms | 157.5 ms | about 160 ms |
| 100 MHz / 401 | 19.5 ms | 98.7 ms | about 101 ms |
| 450 MHz / 401 | 39.7 ms | 94.0 ms | about 96 ms |
| 100 MHz / 4001 | 235 ms | 1534 ms | about 1.55 s, plus table uploads |

**RBW does not have to follow the point spacing here.** `cic_r = "auto"` widens the filter so that no unknown signal is lost between points. The generator sits exactly on the point, so a narrow filter is right even for a 445 MHz span and gives a lower floor. Proposal: a setting of its own, default R = 1000 (26 kHz):

| CIC R | RBW | Sampling per point (4 skipped + 4) | 450 MHz / 401 [calc] |
|---|---|---|---|
| 217 | 120 kHz | 35 us | about 110 ms |
| 1000 | 26 kHz | 160 us | about 160 ms |

**Table size.** Two chips need more entries [calc]:

| Sweep | LO + TG, plans as today | Both with MOD fixed at 4095 |
|---|---|---|
| 35 to 480 MHz, 401 | 1393 | 856 |
| 50 to 150 MHz, 4001 | 11472 | 8267 |
| 35 to 480 MHz, 4001 | 14999 | 8056 |

Up to about 2000 points one table (8192) is enough. Above that the sweep splits, which `plan_chunks` already handles, but a split sweep uploads every table at every sweep; that cost has not been measured. A fixed MOD saves R1 writes at a frequency error below 400 Hz. It is an optional later step, because it changes the LO's fractional spurs too.

**Narrow DUTs.** A crystal filter needs time to settle at each step. `T_SETTLE_US` (`[sweep] settle_s`) has to go up for it; 50 us was only checked for a steady signal.

## 7. Point groups, channels, FFT

All three get their speed from measuring several RF frequencies during one LO setting (`rtl-spec.md` 8f, 8g, section 5). At that moment the generator is at one frequency, so every other point would read noise.

| Function | In tracking mode | Why |
|---|---|---|
| Point groups | off | the other points of the group have no stimulus |
| 4 channels | `n_ch` = 1 | the same |
| FFT mode | off | only one bin holds the generator |
| `image_reject` | off by default | the generator puts nothing on the image frequency. Useful only if a strong outside signal enters through the DUT |
| `vbw_hz`, averages | as today | work per point |
| Auto attenuation | off, fixed value | the thru reference belongs to one attenuator setting |

**Option looked at: keep the LO fixed and step only the TG inside a group.** Each step still writes the TG's R0, which starts its band selection and needs the same waits. As the LO settles in parallel anyway, nothing is saved, and the IF response over +-1.5 MHz would enter the result. Not recommended.

The RTL needs no interlock: software simply does not generate such tables. The normal spectrum mode keeps all its speed.

## 8. Common 25 MHz reference

Each module has its own 25.000 MHz oscillator and an SMA `MCLK` input (`hw/boards/adf4351.md`). With separate oscillators the IF error is the RF times the difference of the two: 20 ppm at 480 MHz is 9.6 kHz, 100 ppm is 48 kHz [calc]. The tolerance of these oscillators is not recorded.

With one reference this error cancels. What remains is the rounding of the two PLL plans: at most 82 Hz in five checked sweeps [calc], negligible at 26 kHz RBW.

| Option | For | Against |
|---|---|---|
| **A. Oscillator of board 1 feeds `MCLK` of board 2** | no new part | tap on the LO board; the driver may be too weak, then add a buffer |
| B. One external 25 MHz oscillator with a two-way buffer into both `MCLK` | clean and symmetrical; could later be a TCXO | new parts, both boards modified |
| C. Two outputs of an SI5351 | quick test | its jitter goes straight into the LO; not for normal use |
| D. Separate oscillators | nothing to modify, good for first light | only for RBW well above the frequency error; drifts |
| E. 25 MHz from the FPGA | no part | PLL jitter and fabric noise in the reference: not recommended |

**Decision (user, 2026-12-27): in the medium term the generator's `MCLK` is derived from the LO's ADF4351 board, i.e. option A.** Until then D serves for the first test (RBW 120 kHz or wider). B stays only as the way out if the tap disturbs the LO.

For A and B the on-board oscillator of a module fed from outside has to be disconnected, or two drivers work against each other. How `MCLK` and the oscillator are joined on this board is **not known** [A]; trace it first. The ADF4351 wants 0.7 V p-p up to AVDD at `REFIN`, AC coupled. Keep the reference cable short: it is also a path for crosstalk between the two boards.

## 9. Output pad and levels

The pad sets a defined source impedance (20 dB pad: at least 40 dB return loss towards the DUT, whatever the ADF4351 does [calc]) and keeps the amplifier out of compression.

| ADF4351 setting | Pad | At the DUT | Range above -76.5 dBm floor |
|---|---|---|---|
| -4 dBm | 20 dB | -24 dBm | 52 dB |
| -4 dBm | 30 dB | -34 dBm | 42 dB |
| +5 dBm | 30 dB | -25 dBm | 51 dB |
| +5 dBm | 20 dB | -15 dBm | 61 dB, only with enough attenuation |

Floor: swept, 26 kHz RBW, 0 dB attenuation, map 2.5 (`ebaz-pl-measurements.md`). Attenuation set for the thru raises the floor dB for dB.

- **Upper limit: the amplifier, not the ADC.** With 31 dB gain and +10 dBm output P1dB (seller's figures) it compresses at about -21 dBm at its input. A thru at -24 dBm is just below that even without the fixed attenuator. ADC full scale is at about +16 dBm at the analyzer input.
- **Recommendation: 20 dB pad, -4 dBm.** Pads of 10 and 20 dB are at hand (`STATUS-linux.md`, 2026-12-05). For a DUT with gain use 30 dB.
- **Open contradiction:** the scope once showed about -22 dBm at the -4 dBm setting (`ebaz-pl-measurements.md`, bench run; probe setting suspected, not resolved). If it is real, all levels above are 18 dB lower. Measure the output first.
- Terminate the unused one of `AOUT+` / `AOUT-` with 50 ohm.

**Crosstalk will probably limit the range before the noise does** [A]. The generator is on the receive frequency, so whatever bypasses the DUT (supply, reference cable, open boards) adds directly. Shielding of the generator and its own supply filter matter more than another 10 dB of level. Measure it with both ports terminated.

**Harmonics.** The generator's third harmonic is only about 10 dB down (datasheet, divided output). Combinations of TG and LO harmonics hit the IF or its ADC alias at a few fixed points, e.g. 42.8 MHz (3 x LO, 4 x TG), 50.0 MHz (LO, 2 x TG, alias 39.3 MHz) and 53.5 MHz (4 x LO, 5 x TG) [calc]. A high-pass DUT can show false responses there. Remedy: a low-pass on the generator.

### What the enclosure has to provide

A separate session works on the enclosure. **User, 2026-12-27: everything on this list is already provided in it.** Its drawings were not available for this draft, so positions and dimensions are not checked here. Requirements from the generator's side:

- Room for a second ADF4351 module, in a **shielded compartment of its own**, apart from the LO board and above all from the analyzer's RF input, attenuator and amplifier.
- One more SMA on the panel, `TG OUT`, as far from `RF IN` as practical. The 20 dB pad sits inside, between module and panel, and should be reachable for a change to 30 dB.
- A short coax path from the LO board to the generator's `MCLK` SMA through the compartment wall, with the shield bonded to the wall on both sides. LO and generator are therefore best placed as neighbours.
- 5 V for the second module through its own filter (feedthrough capacitor or ferrite) at the wall. Its current has not been measured.
- Feedthrough for CLK, DAT, LE2, LD2, PDR2 and GND, near the EBAZ4205's short connector.
- A 50 ohm terminator on the unused `AOUT` fits inside. Both modules are warm (linear regulators): leave a heat path through the wall or floor.

## 10. Software

**Configuration (proposal)**

```toml
[tracking]
enable = false            # second ADF4351 fitted and wired; false: it is never written
out_power_dbm = -4
pad_db = 20               # only for the level shown at the DUT
cic_r = 1000              # filter in tracking mode (26 kHz)
wait_lock = true          # LD2 wired
```

**Switching on**, same rule as for the LO: PDR2 low, write R5..R0 to chip 2 with outputs off, raise PDR2, wait for LD2, only then R4 with the output on. **Off** (mode left, stop, error, shutdown): R4 with outputs off, then PDR2 low. If `enable` is false or `FEATURES.synth2` is missing, the mode is refused with a clear message.

**Frequency plan:** plan the TG for `LO f_actual - IF`, not for the nominal RF, so that the rounding of the LO does not add to that of the TG.

**Thru calibration**

1. Connect the generator's cable end straight to the analyzer's input cable, fix the attenuator, average about 16 sweeps, store as reference.
2. Insert the DUT. Shown: `S21(f) = P(f) - P_thru(f)` in dB.

- This removes level flatness of both chips, pad, cables, amplifier, mixer and filter together. The unknown flatness of the chain (only 100 MHz is calibrated) does not matter here.
- It does **not** remove mismatch between DUT and ports, crosstalk or compression.
- Stored with the reference: frequency grid, attenuation, TG power, CIC R, averages, date. Interpolate inside the stored range, never extrapolate; on the same grid no interpolation is needed.
- Different power: refuse. Different attenuation: warn, because the PE4302 steps have not been measured. Different RBW: warn.
- Refuse a thru with unlocked or overloaded points, or with points less than 20 dB above the floor (points without a cable connected look like that).
- Optional second reading with both ports terminated: drawn as the isolation limit, not subtracted.

**Where it lives.** Not in `core/cal.py`: that is the absolute gain of the analyzer and stays valid without a generator.

| Option | For | Against |
|---|---|---|
| **A. Pure module `core/thru.py`, applied in the client** | fits the rule that trace maths stay in the GUI; frames stay in dBm; no protocol change for the result | the reference is on the PC, not the board |
| B. `sweepd` normalises | every client sees the same | frames change unit; daemon keeps more state |

**Decision (user, 2026-12-27): A, in the GUI**, file `cal/thru.json` (already covered by `.gitignore`).

## 11. Steps per lane

Order: hardware check, R1 to R3, L1 and L2 (against the model), R4, L3, first light, L4, common reference, L5.

**Hardware (user)**
1. The second module (same version as the LO's, it is there): check 25 MHz oscillator, `MCLK`, `PDR`, level at -4 dBm into 50 ohm.
2. Meter check of T20, R19, R18; Y cable for CLK / DAT, pull-up on LE2, pull-down on PDR2; pad and terminator.
3. After first light: `MCLK` from the LO board (section 8), enclosure compartment (section 9).

**RTL (session R)**
- **R1 Spec first:** `rtl-spec.md` sections 3, 5, 6, 7, 9; `regmap.toml` for 2.7.
- **R2 RTL:** `sadiy_top` (`TBL_DW` 46, LD2), `sweep_seq` (chip bit, wider `tbl_rdata`), `adf4351_spi` or its wrapper (LE steering), `pin_mux` (LE2, select), `ebaz_sadiy_top.sv` (T20, EMIO 8, LD2 tap on R19).
- **R3 Model and tests:** `ebaz_pl_model.py`, vectors, `tb_sweep`, `tb_adf4351_spi`. Cases: words reach only the chip addressed; chip bit 0 is bit-identical to 2.6; abort and `soft_reset` in a word; each LD missing in turn; owner change without an edge on LE1 or LE2; PS select in both positions.
- **R4 Build** with `SADIY_ADC_PADS=1`. Done when WNS and WHS are positive without relaxed constraints and BRAM is reported. If not after two attempts: encoding B.

**Linux (session L)**
- **L1 Pins:** `pins.toml` (master, L's file), `pinmap_ebaz.py`, `pinmap.py`, then regenerate netlist and figures. `test_pins_xdc.py` and `test_platforms.py` expect the present spare GPIO names. Together with R's XDC in one merge.
- **L2 Table:** `TableEntry.chip`, an interleaving table builder with a last-word memory **per chip**, `plan_chunks` counting both, `send_words(chip)`, feature check, `estimated_s`.
- **L3 Second synthesizer:** a second `Adf4351` on a `PlSpi` for chip 2, on / off sequence, `safe_state` and shutdown for both chips; bench mode with the select line.
- **L4 Mode:** `IfSweep` without groups, channels and FFT, own `cic_r`; `sweepd` setting `tracking` with range limit; `freqplan` for the TG; simulator with a DUT curve.
- **L5 Thru:** `core/thru.py` with tests, then GUI (mode switch, "Store thru", dB axis, isolation line) and terminal client.

Changes outside `zynq-ebaz/` are `seam:` commits. Software and bitstream go to the board together.

**Board tests, in this order**

| Test | Passes when |
|---|---|
| Logic analyzer on CLK, DAT, LE1, LE2 | every word pulses exactly one LE; no edge at owner change |
| Bench mode, chip 2 alone | LD2 high, frequency right, LO unchanged |
| LO sweep with the TG off | levels and times as on 2.6 |
| Cable as DUT, TG on | 0 unlocked; level about -24 dBm; the same with longer `T_MIN_US` and `T_SETTLE_US` |
| Pull the LD2 cable | points flagged unlocked |
| 10 dB pad as DUT after a thru | -10 dB within the pad's tolerance over 35 to 480 MHz |
| Both ports terminated | gives the isolation limit, recorded |

## 12. Decisions and open points

**Decided (user, 2026-12-27)**

| Question | Decision |
|---|---|
| Reference | medium term from the LO's ADF4351 board (option A, section 8); separate oscillators only for the first test |
| Thru calibration | in the GUI (section 10, option A) |
| Second ADF4351 module | is there, same version as the LO's (`2019_1_v1.4`) |
| Enclosure | already provides everything listed in section 9 |

**Open, to be decided by the user**

| # | Question | Recommendation |
|---|---|---|
| 1 | Balls: LE2 = T20, LD2 = R19, PDR2 = R18? **Blocks the RTL and pin steps** | yes; costs two spare GPIO |
| 2 | Lock detect 2 and hardware RF-off, or only LE2? | both |
| 3 | Table encoding | bit 12; reuse of bit 6 only if timing fails |
| 4 | Pad | 20 dB at -4 dBm |

**Open, to be measured or looked up**

- [ ] How `MCLK` and the on-board oscillator are joined on the module, and whether `PDR` has a pull-up
- [ ] Real output level at the -4 dBm setting (-22 dBm was seen once, section 9)
- [ ] What loads T20, R19 and R18 on the new adapter board
- [ ] Lock time of the second module
- [ ] Values of the two fixed attenuators
- [ ] Isolation with both ports terminated, once the generator runs

## 13. Sources

- Repo: `CLAUDE.md`, `hw/todo-parts.md` item 11, `hw/boards/adf4351.md`, `hw/boards/amp.md`, `config/default.toml`, `src/sadiy/core/freqplan.py`, `src/sadiy/drivers/adf4351.py`; under `zynq-ebaz/`: `docs/handover-R.md`, `docs/rtl-spec.md` sections 1, 3 to 7, 8d to 9, `docs/pinmap.md`, `docs/dsp-modules.md`, `docs/ebaz-pl-measurements.md`, `docs/STATUS-linux.md`, `rtl/vivado/pins.toml`, `rtl/src/{sadiy_top,sweep_seq,adf4351_spi,pin_mux}.sv`, `rtl/fpga/ebaz_sadiy_top.sv`, `sw/sadiy_ebaz/{platform,offload_sweep,reg_offload}.py`.
- ADF4351 datasheet: https://wcm-cce.cldnet.analog.com/media/en/technical-documentation/data-sheets/ADF4351.pdf (REFIN, output range and power, harmonics, LE, band selection, PDBRF).
- Block RAM widths: AMD UG473, 7 Series Memory Resources, https://www.fdi.ucm.es/profesor/mendias/das/docs/ug473_7Series_Memory_Resources.pdf (copy).
- The [calc] figures come from throwaway scripts that call the repo's `build_sweep`, `plan_pll`, `Adf4351.registers` and `table_from_words`.
