# Wiring overview

- SBC pin maps and wiring order: BBB: columns of [netlist.md](netlist.md) (wiring-bbb.md removed 2026-12-02), EBAZ4205: [../zynq-ebaz/docs/pinmap.md](../zynq-ebaz/docs/pinmap.md), [wiring-rpi.md](wiring-rpi.md) (no longer developed). Net list: [netlist.md](netlist.md).
- Diagrams and board hierarchy: [hierarchy.md](hierarchy.md).
- This page: RF cabling between the boards (EBAZ4205 chain as the user described it on 2026-12-05).

## RF cabling

Keep every RF link a short coax (SMA), 50 ohm. Mark each cable with its name.

| Cable | From | To | Notes |
|---|---|---|---|
| RF_IN | RF input connector | fixed attenuator | value not recorded. DC block + ESD not fitted (TODO): PE4302 ports must see 0 V DC or a DC block |
| RF_1 | fixed attenuator | PE4302 RF1 | |
| RF_2 | PE4302 RF2 | 30 dB amp in | 500 MHz LPF not fitted (TODO) belongs here: the amp is wideband to 2 GHz |
| RF_4 | 30 dB amp out | AD831 RF in | |
| LO_1 | ADF4351 RFOUT | AD831 LO in | LO LPF + pad not fitted (TODO); about -10 dBm wanted; unused output terminated in 50 ohm |
| IF_1 | AD831 IF out | IF low-pass 30 MHz (one module) | digital IF branch; check what load the AD831 IF port wants |
| IF_2 | low-pass | fixed attenuator | value not recorded. One filter: ideally 31 to 38 dB at the alias band at 50 MS/s |
| IF_3 | fixed attenuator | AD9226 module SMA in | 50 ohm, 10 Vpp full scale (about +24 dBm, from the listing); coupling AC or DC not known yet |
| ADC_BUS | AD9226 module header | new adapter board (DATA2, 14 signals) | 12 data lines + OTR in, clock out; short cable, series resistors on the adapter (`../zynq-ebaz/docs/adc-module.md` section 4) |
| IF_A | AD831 IF out | 10.7 MHz IF filter, IF amp, detector RF in | **analog branch, optional**: the AD8318 module is dead and not replaced |
| DET | detector VOUT | RC + clamp (1k, 100 nF) on the adapter board | analog branch, only with a working detector; short and away from the LO and RF cables |
| ADC | RC + clamp | BBB AIN0 through a divider (the ADS1115 was removed) | analog branch |

## Practical rules

- One ground star point near the SBC. RF coax shields also connect the boards, so avoid extra ground loops.
- Keep the LO and IF cables apart from the AD9226 data cable (and from the detector output wire, if a detector is ever fitted).
- Fill in each board's connector and test points in `boards/*.md` as you inspect the PCBs.
