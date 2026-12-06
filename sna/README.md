# SNA: scalar network analyzer (second project in SAdiy)

Second project next to the DIY spectrum analyzer (`../src`, `../hw`, ...). It reuses the same RF chain and the same SBC code, but needs neither the AD831 mixer, nor an IF filter, nor the 500 MHz low-pass.

## What it measures
S21 magnitude of a DUT from 35 MHz to 4.4 GHz (ADF4351 range; the detector is spec'd to 8 GHz).

## Signal path
ADF4351 -> 6 dB pad -> PE4302 -> [DUT] -> detector -> ADC -> SBC

## Reuse from the spectrum analyzer
- Drivers: `../src/sadiy/drivers` (PE4302 through a PCF8574, ADF4351 register packing open; the ADS1115 was removed on 2026-11-25, so the SNA has no ADC chosen yet: the BBB's AIN0 or another)
- Sweep engine, `sweepd`, ZeroMQ protocol, terminal client, simulator
- Calibration table format (`../cal`)
- New in this project: SNA mode in `freqplan` (LO = RF directly, no IF) and thru normalisation in `cal`

## Files
- `bringup-plan.md`: signal path, calibration, software tasks, timeline, done criteria

## Status
Planned 2026-11-01. The shared parts listed above exist for the spectrum analyzer; the SNA mode itself (`freqplan` LO = RF, thru normalisation) is not written.

**Blocked on a detector (2026-12-06):** this path needs a broadband detector after the DUT. The AD8318 module is dead and
no replacement is bought (2026-11-23), and the AD9226 of the spectrum analyzer only sees the IF behind a 30 MHz low-pass,
so it cannot take the detector's place for a 35 MHz to 4.4 GHz stimulus. A tracking generator for the spectrum analyzer
(`../hw/todo-parts.md` item 11) is the noted alternative.
