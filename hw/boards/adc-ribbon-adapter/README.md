# EBAZ adapter v4: ADC, LO, tracking generator, I2C (2026-12-29)

Plugs with J1 (2x24 socket, underside) onto the long 2x24 header of the existing EBAZ adapter.
The short 2x9 connector is no longer used for these signals (same FPGA balls: leave it empty).
All connectors sit on the **underside** and hang free behind the EBAZ adapter; solder them from
the top and cut the tails short. **Not built, not measured.**

| Ref | Goes to | Cable | Pins |
|---|---|---|---|
| J2 | AD9226 P2 | 2x10 ribbon, 1:1 | as P2 |
| J4 | ADF4351 LO | 2x5 ribbon, 1:1 | 1 GND, 2 3V3 (from the module), 3 CE, 4 GND, 5 LE, 6 DAT, 7 CLK, 8 MUX (open), 9 LD, 10 PDR |
| J5 | ADF4351 TG | 2x5 ribbon, 1:1 | as J4 |
| J6 | I2C board | 4 jumper wires | 1 GND, 2 3V3, 3 SDA, 4 SCL |

| Signal | LO (J4) | TG (J5) |
|---|---|---|
| CLK | P20 | P20 |
| DAT | M19 | M19 |
| LE | N20 | T20 |
| LD | M17 | R19 |
| CE | V20 | pulled up on this board |
| PDR | pulled up on this board | R18 |

I2C: SDA P18, SCL N17. ADC: DATA2 as in `zynq-ebaz/rtl/vivado/pins.toml`.

The tracking generator balls follow `zynq-ebaz/docs/tracking-generator.md` (branch
`claude/project-thread-wc0i9b`), where they are a **proposal**. RTL and software for the tracking
generator do not exist; with today's bitstream it stays muted (R9 holds LE high, R10 holds PDR low).

## Probe points (top side)

Each serial line has a pair of bare SMD pads at 2.54 mm, round = signal, square = GND, for probing
with a short ground spring. GND pads are solidly connected with two vias each. The signal pads sit
in line with the trace near the module connector (no stub), after the 33 ohm series resistor where
there is one.

| Lines | Signal / GND pads |
|---|---|
| LO: CLK, DAT, LE | TP1/2, TP3/4, TP5/6 |
| TG: CLK, DAT, LE | TP7/8, TP9/10, TP11/12 |
| I2C: SCL, SDA | TP13/14, TP15/16 |

The ADC lines, LD, CE and PDR have none.

## Parts

| Ref | Part |
|---|---|
| J1 | socket strip 2x24, 2.54 mm, at most 8.5 mm high, underside |
| J2 | box header 2x10, right angle, underside |
| J4, J5 | box header 2x5, right angle, underside |
| J6 | pin header 1x4, right angle, underside |
| J3 | optional 1x2 (underside): 5 V to J2 pins 1/2 |
| R1..R5 | 33 ohm 0805 (series: ADC clock, CLK and DAT per synthesizer) |
| R6, R8 | 10 k (CE high) |
| R7 | 1 k (LO PDR high) |
| R9 | 4k7 (TG LE high) |
| R10 | 10 k (TG PDR low) |
| C1 | 100 nF 0805 |

Board: 2 layers, 28.5 x 98.5 mm, 1.6 mm. Fabrication data in `gerber/`.

## Before power-up

1. J1 row 1 (square pad) is at H16 / A20, the HDMI end.
2. Red wire on pin 1: on the AD9226 the "+5V" pad, on the ADF4351 the "GND" pad next to "3V3".
3. Feed the ADF4351 modules with 5 V through their DC jacks; their 3V3 header pin is an output.
4. J6 supplies 3.3 V. The earlier PCF8574 board needed 5 V behind a level shifter and the supply of
   the present one is not recorded. Never connect 5 V to SDA or SCL. Check its pin order.
5. Tracking generator: measure T20, R19 and R18 against 3V3 and GND with power off; check whether the
   module pulls PDR up (R10 has to win).

## Enclosure and STL

`adc_ribbon_adapter.stl` (from `make_stl.py`) is the board with box-shaped connector bodies of
nominal size, for checking the fit. Calculated from estimated dimensions, the top ends at about
59.8 mm of the 60.9 mm available in the 10 inch case. Measure the height of the long header first.

## Checks

KiCad 7.0.11 DRC: no unconnected items; only library table warnings. Nets checked against `pins.toml`, `pinmap.md` and the schematic.
