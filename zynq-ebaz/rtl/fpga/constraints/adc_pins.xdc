# AD9226 module pads: adc_clk (output), adc_d[11:0] and adc_otr (inputs). NOT part of the normal build.
# Added by create_project.tcl only with SADIY_ADC_PADS=1 (which also defines ADC_PADS in the top, so the ports exist).
#
# Status 2026-12-03: MOVED FROM DATA1 TO DATA2 (the HDMI balls of the carrier are terminated), NOT VERIFIED ON THE BOARD. The balls
# are the AD9226 assignment of rtl/vivado/pins.toml (session L's master; session R changed it at the user's request, see pinmap.md).
#
# Why not DATA1: the carrier's HDMI socket ties the balls A20 B19 B20 C20 D19 D20 F19 F20 (four TMDS pairs) to 3.3 V with 49.9 ohm
# (eight resistors beside the socket; E19 was measured terminated, too). On the first bench run seven data bits read 1 whatever the
# module sent (its low arrives as 2.2..2.5 V through the module's 100 ohm series resistor) and the clock pad idled at 1.5 V. These nine
# balls are not used by any signal now (rtl/vivado/gen_xdc.py refuses them).
#
# The new board's long header carries DATA2 as its rows 9..16 (row = even pin | odd pin; the silk of rows 3 and 4 gives 3.3 V and
# GND on the left). The module's own header P2 (photo docs/20261202_000500.heic, 2 x 10) has its pins in pairs D0|CLK, D2|D1, D4|D3,
# D6|D5, D8|D7, D10|D9, OTR|D11 (+5V, GND, ..., GND at the ends); the adapter rows follow those pairs, with the same pin numbers as
# the first version on DATA1 (so the wire block moves from rows 1..8 to rows 9..16 unchanged):
#
#     row   left (even pin)   right (odd pin)    module P2 row
#      1    J18  D0            G20  CLK           D0  | CLK
#      2    H20  D2            G19  D1            D2  | D1
#      3    3.3 V              J19  D3            (D4 | D3: the pair is split by the power rows)
#      4    GND                K18  D4
#      5    J20  D6            K19  D5            D6  | D5
#      6    L19  D8            L16  D7            D8  | D7
#      7    L20  D10           M18  D9            D10 | D9
#      8    L17  OTR           M20  D11           OTR | D11
#
# So CLK sits next to D0 and D1 as on the module, the even bits and OTR are in the left column, CLK and the odd bits in the
# right one, and D4 (an even bit) is the one signal that has to go to the right column because the left column has only six
# free balls. The module's power pins (+5V, GND) are not on this header: 5 V from its own terminal block, GND from a GND pin
# of the adapter (row 4 left); never the 3.3 V pin of row 3. All 14 balls are in bank 35 (3.3 V); no other function is
# constrained on them in this build (the former spare GPIO and the SPI clock / SCL moved to DATA3).
#
# Balance: the package delay (flight time inside the chip package, the MAX_DELAY property of the package pin in Vivado, a
# 7 series value in femtoseconds, read here as ps) of the twelve data balls is 58.2 .. 132.3 ps (J18 74.9, H20 58.2, G19 64.3,
# J19 87.0, K18 85.0, J20 59.8, K19 84.2, L19 105.4, L16 87.4, L20 107.1, M18 130.7, M20 132.3), a spread of 74.1 ps (DATA1 had
# 25.0 ps; the DATA2 balls are simply farther from the die centre). CLK is on G20 (61.3 ps), an output whose fixed offset
# FE_CFG.phase covers, OTR on L17 (90.3 ps) is only a flag. The sample period is 20 ns, so the spread is 0.37 % of it, and each pad
# has its own register in the I/O cell (IOB), so the pad-to-register path is the same short one on every line. Putting M18 and M20
# on CLK and OTR would cut the spread to 48.9 ps, but would break the module's row order; not worth it. What the traces of the
# EBAZ4205 and the adapter add is not known and not matched. Per ball: docs/pinmap.md. On the bench: walking one (FE_CFG.src 1)
# first, then the module's data lines.
#
# The EBAZ board puts 22 ohm in every DATA line; keep the cable to the module short (3.3 V logic, 50 MS/s).
set_property -dict {PACKAGE_PIN G20 IOSTANDARD LVCMOS33 DRIVE 8 SLEW FAST} [get_ports adc_clk]; # DATA2-5  row 1 right
set_property -dict {PACKAGE_PIN J18 IOSTANDARD LVCMOS33} [get_ports {adc_d[0]}]         ; # DATA2-6  row 1 left
set_property -dict {PACKAGE_PIN G19 IOSTANDARD LVCMOS33} [get_ports {adc_d[1]}]         ; # DATA2-7  row 2 right
set_property -dict {PACKAGE_PIN H20 IOSTANDARD LVCMOS33} [get_ports {adc_d[2]}]         ; # DATA2-8  row 2 left
set_property -dict {PACKAGE_PIN J19 IOSTANDARD LVCMOS33} [get_ports {adc_d[3]}]         ; # DATA2-9  row 3 right
set_property -dict {PACKAGE_PIN K18 IOSTANDARD LVCMOS33} [get_ports {adc_d[4]}]         ; # DATA2-11 row 4 right
set_property -dict {PACKAGE_PIN K19 IOSTANDARD LVCMOS33} [get_ports {adc_d[5]}]         ; # DATA2-13 row 5 right
set_property -dict {PACKAGE_PIN J20 IOSTANDARD LVCMOS33} [get_ports {adc_d[6]}]         ; # DATA2-14 row 5 left
set_property -dict {PACKAGE_PIN L16 IOSTANDARD LVCMOS33} [get_ports {adc_d[7]}]         ; # DATA2-15 row 6 right
set_property -dict {PACKAGE_PIN L19 IOSTANDARD LVCMOS33} [get_ports {adc_d[8]}]         ; # DATA2-16 row 6 left
set_property -dict {PACKAGE_PIN M18 IOSTANDARD LVCMOS33} [get_ports {adc_d[9]}]         ; # DATA2-17 row 7 right
set_property -dict {PACKAGE_PIN L20 IOSTANDARD LVCMOS33} [get_ports {adc_d[10]}]        ; # DATA2-18 row 7 left
set_property -dict {PACKAGE_PIN M20 IOSTANDARD LVCMOS33} [get_ports {adc_d[11]}]        ; # DATA2-19 row 8 right
set_property -dict {PACKAGE_PIN L17 IOSTANDARD LVCMOS33} [get_ports adc_otr]            ; # DATA2-20 row 8 left

# Timing: adc_clk is made in fabric as data (a register of the 100 MHz clock divided by FE_CFG.div) and the data
# lines are taken with a software-chosen phase (FE_CFG.phase), so there is no fixed clock relation for STA to check.
# False paths are the honest constraint (the same reasoning as in timing.xdc for the SPI clock); the capture
# phase is verified on the bench with the traffic generator and the module (docs/adc-module.md).
set_false_path -to   [get_ports adc_clk]
set_false_path -from [get_ports {adc_d[*] adc_otr}]
# The pad input registers of ebaz_sadiy_top.sv (adc_d_q, adc_otr_q) carry (* IOB = "TRUE" *) and sit in the I/O cells: a
# fixed, short pad-to-register path on every line. (The first version of this file asked for IOB on the first register
# of adc_ad9226, which has the source mux of adc_fe in front of it: Vivado rejects that, 13 critical warnings.)
set_property IOB TRUE [get_cells -quiet {adc_d_q_reg[*] adc_otr_q_reg}]
