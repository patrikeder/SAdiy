# Simulation: RF input to the engine's result word

The chain of the EBAZ4205 build in two simulators:

```
RF generator - coax - fixed att - coax - PE4302 - coax - 30 dB amp - coax - AD831 - coax - 30 MHz LPF - coax -
fixed att - coax - AD9226 input                                        ^                        |
                              LO generator (ADF4351) - coax -----------+                        |
                                                                                                v
   rf_chain.cir (ngspice)  ->  ADC codes at 50 MS/s  ->  tb_chain.sv (sadiy_top in Verilator)  ->  dBm
```

Needs ngspice (tried with 44.2), Verilator (5.032) and the project's `.venv`. Run from the project root:

```bash
.venv/bin/python hw/sim/run_chain.py              # both, about 15 s
.venv/bin/python hw/sim/run_chain.py --no-spice   # engine only, on the last ngspice waveforms
.venv/bin/python hw/sim/run_chain.py --vcd        # also out/tb_chain_<RF>.vcd for GTKWave (about 28 MB each)
cd hw/sim && mkdir -p out && ngspice -b rf_chain.cir     # analog part alone
```

| File | What |
|---|---|
| `rf_chain.cir` | the analog chain; every assumed value is a `.param` at the top |
| `tb_chain.sv` | the unchanged `sadiy_top`, programmed over AXI, with the samples on `adc_d` / `adc_otr` |
| `run_chain.py` | runs both, models the ADC, records the register writes of `IfSweep`, converts the result as `sweepd` does |
| `out/` (not in git) | waveforms, `adc_waveform.svg`, `adc_spectrum.svg`, logs, the Verilator build |

## Cases and results

LO fixed at 110.7 MHz, RF generator -20 dBm, CIC R = 64 (about 409 kHz RBW), 16 outputs.

| RF | What it shows | At the ADC input | GUI would read |
|---|---|---|---|
| 100 MHz | wanted signal | -12.0 dBm | -20.0 dBm |
| 121.4 MHz | image (LO + IF): nothing in the chain rejects it | -12.0 dBm | -20.0 dBm |
| 71.4 MHz | alias ghost: IF 39.3 MHz folds to 10.7 MHz at 50 MS/s | -45.3 dBm | -53.3 dBm |

The engine's result word equals `sadiy_ebaz.ifpath.if_power_ref` on the samples it accepted, bit for bit, in all
three cases. The -20.0 dBm of the first row is **not** a confirmation of the hardware: the mixer gain is fitted so
that the chain has the measured +8 dB, and the software subtracts those 8 dB again.

## What is assumed

| Value | In the netlist | Source |
|---|---|---|
| Fixed attenuators | 10 dB + 10 dB | **not recorded** |
| Cable lengths | 2 to 30 cm, RG316 | **not measured** |
| AD831 conversion gain | -0.14 dB | fitted to the +8 dB chain gain |
| AD831 LO / RF leakage into the IF | -30 dB | assumed |
| Amplifier gain, output P1dB | 31 dB, +10 dBm | seller's claims |
| Low-pass | ideal 7th order Chebyshev, 1 dB ripple, inductor Q 40 | listing; Q assumed |
| AD9226 input | 50 ohm, 10 Vpp full scale, 0.6 LSB rms noise | listing; noise assumed |

Put measured values into the `.param` lines and the levels follow.

## Limits

- The modules are behavioural: a soft limiter for the P1dB of the amplifier and the mixer, no noise figure, no
  intermodulation data, no frequency dependence of gain or port impedance. No noise floor can be read from it.
- The low-pass is ideal, so LO leakage at the ADC comes out near -150 dBm. A real module stops at about 70 dB.
- Cables are lossless, 8 LC sections each. ngspice's `T` element stalls with these behavioural sources.
- The ADF4351 is a fundamental plus 2nd and 3rd harmonic: no phase noise, no reference spurs.
- One LO frequency per run. SPI, lock detect, the attenuator's I2C and sweeping are not simulated.
- The 500 samples (10 us, whole periods of every tone) are played cyclically, so the noise repeats too.

## Qucs-S schematic

[qucs/rf_chain_prj/](qucs/rf_chain_prj/) is the analog chain as a Qucs-S project (made with 26.2.0, simulator
Ngspice). Open `rf_chain.sch` with *File > Open*, or the folder with *Project > Open Project*, and press F2.

- `rf_chain.sch` is the chain; `coax`, `pad`, `pe4302`, `amp`, `ad831` and `lpf30.sch` are its blocks, with their
  values as parameters on the top sheet. Signal frequencies and levels are in the `.PARAM` box.
- It is a second copy of the circuit: a change in `rf_chain.cir` has to be made here too, and the other way round.
  `run_chain.py` uses `rf_chain.cir` only.
- Its `*_dbm` values are half the peak-to-peak voltage, so they are right for one clean tone only. `rf_chain.cir`
  measures the wanted frequency alone.
- At 100 MHz both give the same levels (-20.0 dBm at the input, -12.0 dBm at the ADC), from a run in the Qucs-S GUI
  (2026-12-20). The top sheet also has an FFT simulation (FFT1, 500 MHz, 10 kHz steps), added by the user; no diagram
  shows its result yet.
- In a behavioural source, put a parameter expression used as a divisor in parentheses, `x/({a/b})`: ngspice pastes
  `{...}` in as text there.

## Co-simulation

The two simulators run one after the other. Nothing the engine does during a measurement changes the analog circuit,
so a lock-step run would give the same samples. It would matter for a closed loop, for example auto-ranging
(attenuator changes between sweeps) or lock and settling after an LO step.

ngspice can do it (XSPICE `d_cosim`): `ngspice vlnggen <file>.v` compiled `adc_ad9226` into a shared library here.
It was not run inside a transient. Open for that: the source has to be named `*.v` (the script ignores `.sv`), and
`d_cosim` connects single digital pins, so the whole engine would need a wrapper that does the AXI register writes
itself, plus a 100 MHz clock and ADC bridges in the netlist.
