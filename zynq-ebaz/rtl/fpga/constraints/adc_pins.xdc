# AD9226 module pads: adc_clk (output), adc_d[11:0] and adc_otr (inputs). NOT part of the normal build.
# Added by create_project.tcl only with SADIY_ADC_PADS=1 (which also defines ADC_PADS in the top, so the ports exist).
#
# Status 2026-12-02: MAPPED TO THE NEW ADAPTER BOARD AND TO THE MODULE'S HEADER, NOT VERIFIED ON THE BOARD. The balls are the
# DATA1 assignment of rtl/vivado/pins.toml (session L's master; session R changed it at the user's request, see pinmap.md).
# The new board's long header carries DATA1 as its rows 1..8 (row = even pin | odd pin; the silk of rows 3 and 4 gives
# 3.3 V and GND on the left). The module's own header P2 (photo docs/20261202_000500.heic, 2 x 10) has its pins in pairs
# D0|CLK, D2|D1, D4|D3, D6|D5, D8|D7, D10|D9, OTR|D11 (+5V, GND, ..., GND at the ends); the adapter rows follow those pairs:
#
#     row   left (even pin)   right (odd pin)    module P2 row
#      1    H16  D0            A20  CLK           D0  | CLK
#      2    B20  D2            B19  D1            D2  | D1
#      3    3.3 V              C20  D3            (D4 | D3: the pair is split by the power rows)
#      4    GND                H17  D4
#      5    D18  D6            D20  D5            D6  | D5
#      6    D19  D8            H18  D7            D8  | D7
#      7    E19  D10           F20  D9            D10 | D9
#      8    K17  OTR           F19  D11           OTR | D11
#
# So CLK sits next to D0 and D1 as on the module, the even bits and OTR are in the left column, CLK and the odd bits in the
# right one, and D4 (an even bit) is the one signal that has to go to the right column because the left column has only six
# free balls. The module's power pins (+5V, GND) are not on this header: 5 V from its own terminal block, GND from a GND pin
# of the adapter (row 4 left); never the 3.3 V pin of row 3. All 14 balls are in bank 35 (3.3 V) and no other function is
# constrained on them.
#
# Balance: the package delay (flight time inside the chip package, the MAX_DELAY property of the package pin in
# Vivado, a 7 series value in femtoseconds, read here as ps) of the twelve data balls is 51.2 .. 76.2 ps, a spread of
# 25.0 ps; the worst ball of the block, K17 (87.9 ps), carries OTR, which is only a flag, and CLK is on A20 (79.8 ps), an
# output whose fixed offset FE_CFG.phase covers. The sample period is 20 ns, so the spread is 0.12 % of it. What the traces
# of the EBAZ4205 and the adapter add is not known and not matched. Per ball: docs/pinmap.md. On the bench: walking one
# (FE_CFG.src 1) first, then the module's data lines.
#
# The EBAZ board puts 22 ohm in every DATA line; keep the cable to the module short (3.3 V logic, 50 MS/s).
set_property -dict {PACKAGE_PIN A20 IOSTANDARD LVCMOS33 DRIVE 8 SLEW FAST} [get_ports adc_clk]   ; # DATA1-5  row 1 right
set_property -dict {PACKAGE_PIN H16 IOSTANDARD LVCMOS33} [get_ports {adc_d[0]}]    ; # DATA1-6  row 1 left
set_property -dict {PACKAGE_PIN B19 IOSTANDARD LVCMOS33} [get_ports {adc_d[1]}]    ; # DATA1-7  row 2 right
set_property -dict {PACKAGE_PIN B20 IOSTANDARD LVCMOS33} [get_ports {adc_d[2]}]    ; # DATA1-8  row 2 left
set_property -dict {PACKAGE_PIN C20 IOSTANDARD LVCMOS33} [get_ports {adc_d[3]}]    ; # DATA1-9  row 3 right
set_property -dict {PACKAGE_PIN H17 IOSTANDARD LVCMOS33} [get_ports {adc_d[4]}]    ; # DATA1-11 row 4 right
set_property -dict {PACKAGE_PIN D20 IOSTANDARD LVCMOS33} [get_ports {adc_d[5]}]    ; # DATA1-13 row 5 right
set_property -dict {PACKAGE_PIN D18 IOSTANDARD LVCMOS33} [get_ports {adc_d[6]}]    ; # DATA1-14 row 5 left
set_property -dict {PACKAGE_PIN H18 IOSTANDARD LVCMOS33} [get_ports {adc_d[7]}]    ; # DATA1-15 row 6 right
set_property -dict {PACKAGE_PIN D19 IOSTANDARD LVCMOS33} [get_ports {adc_d[8]}]    ; # DATA1-16 row 6 left
set_property -dict {PACKAGE_PIN F20 IOSTANDARD LVCMOS33} [get_ports {adc_d[9]}]    ; # DATA1-17 row 7 right
set_property -dict {PACKAGE_PIN E19 IOSTANDARD LVCMOS33} [get_ports {adc_d[10]}]   ; # DATA1-18 row 7 left
set_property -dict {PACKAGE_PIN F19 IOSTANDARD LVCMOS33} [get_ports {adc_d[11]}]   ; # DATA1-19 row 8 right
set_property -dict {PACKAGE_PIN K17 IOSTANDARD LVCMOS33} [get_ports adc_otr]       ; # DATA1-20 row 8 left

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
