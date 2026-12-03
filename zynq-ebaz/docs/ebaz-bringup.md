# EBAZ4205 bring-up (S4)

Status 2026-11-14: Phase 1 image boots (see `ebaz-baseline.md`); the EMIO readback below passed; the rebuilt image is not booted yet; the other electrical checks need the user at the bench.

## Known from the first boot (S1 baseline, 2026-11-14)
- Kernel 6.12.40, Zynq PS7, PL state `operating` (Phase 1 bitstream from BOOT.BIN), Ethernet 100 Mbit/full, IP 192.168.88.244.
- The network interface is `enx000a35001e53` (renamed from eth0 by udev), MAC 00:0a:35:00:1e:53.
- `/dev/spidev0.0`, `/dev/i2c-0`, `/dev/gpiochip0` exist, all `root` only (mode 600): use sudo or add a udev rule / group.
- GPIO: `zynq_gpio`, sysfs base 512, 118 lines (54 MIO + 64 EMIO). Expected EMIO line n at gpiochip0 offset 54 + n
  (sysfs number 512 + 54 + n); check with `gpioinfo`.
- Python 3.12.11 with zmq, numpy, spidev, tomllib; no gpiod or smbus module; `devmem`, i2c-tools, gpiod tools present.
- Root is mounted `ro` (mmcblk0p2 ext4).

## Checklist for the bench session
Do each step with the PE4302 at 31.5 dB (the PCF8574 just powered, V lines pulled up) before any RF is connected. Since 2026-11-25 the PE4302 sits behind a PCF8574 on I2C and the ADS1115 is gone (register map 2.0, a matching bitstream is needed); the detailed steps are in `bench-test-adc-att-lock.md`.

1. Boot the new image from the second SD card; `sh -s < sw/tools/ebaz_baseline.sh`. Expect
   `/dev/spidev0.0`, an I2C adapter, the Zynq gpiochip with 54+16 lines.
2. EMIO line numbering: with `gpioset`/libgpiod toggle line 54 + n and probe the adapter pin
   with a DMM or the DSLogic (n = 0..6 outputs, 7 input).
3. `python3 tools/bringup.py --platform ebaz pe4302-walk` (as root, `sweepd` stopped): one stage at a time through the PCF8574; check each V line with a DMM, the weights with a tone and the scope.
4. DSLogic on CLK, DAT, LE: `adf4351-pattern` frames decode as in `patterns.py`.
5. ADF4351 at 100 MHz on the MSO5354 (outputs off until enabled after lock).
6. The PCF8574 answers at 0x25 or 0x23, whichever board is fitted (`sudo i2cdetect -y -r 0`).
7. CE from software: `python3 tools/bringup.py --platform ebaz synth-ce read` (then `off` / `on` / `release`, with sudo -E; DMM on DATA3.19 / the CE header pin, J12 1-2 holds it high). After `off` then `on` the ADF4351 needs its registers again. Deploy the tools first with `sw/deploy/deploy_to_board.sh`.

Results go below (what was measured, instrument, date).

## Results, 2026-11-14 (nothing connected to DATA1/2/3; instruments: none)

Recorded with the wiring of that day: EMIO 0..5 were the PE4302 lines V1..V6 (spare GPIO since 2026-11-25), and an ADS1115 was planned.

Scripts: `sw/tools/ebaz_s4_readonly.sh`, `sw/tools/ebaz_s4_readback.sh`, run on the board with sudo; raw output was read from
`/tmp/s4_*.txt` on the board.

| Check | Result |
|---|---|
| EMIO direction after boot (DIRM_2, OEN_2) | 0x00000000: all EMIO lines are inputs, PE4302 and CE tri-stated. |
| Readback of EMIO n = 0..6 through sysfs (offset 512 + 54 + n) | **ALL PASS**: pad level, sysfs value, DIRM and OEN follow high and low for V1..V6 and CE. After the test DIRM_2 and OEN_2 are 0 again. |
| LD (n = 7) | 0 with nothing connected (pull-down in the XDC), as expected. |
| I2C bus 0 scan | Inconclusive and expected: nothing wired. The Cadence controller has no SMBus Quick Write, so `i2cdetect` skips 0x48 unless run as `-r`; use `i2cget -y 0 0x48 0x01 w` (expect 0x8583) once the ADS1115 is wired. |
| Pad levels of floating lines | Not meaningful. `gpioget` on 54..60 returned 1 and `devmem DATA_2_RO` returned 0 a moment apart; unexplained, most likely floating pads, repeat with the adapter connected. |

What this proves: line numbering 54 + n and the PL IOBUF path. What it does not prove: that each signal is on the right DATA2 pin
(needs a DMM or the DSLogic at the connector) and anything about the PE4302, ADF4351 or ADS1115.

## Still open (needs the user at the bench)
- Pin location: drive each line and probe the pins of the adapter's short connector (since 2026-12-01; before that G20 G19 H20 J19 K19 K18 L17 on DATA2; 2026-12-03: P20 CLK = DATA3-11, M19 DAT = DATA3-5, N20 LE = DATA3-6, M17 LD in = DATA3-8, V20 CE = DATA3-19, N17 SCL = DATA3-9, P18 SDA = DATA3-7, all on the adapter's short connector; the spare EMIO balls R19 R18 P19 T19 U20 U19 only with nothing wired to them).
- SPI frames from `/dev/spidev0.0` on the DSLogic (needs `adf4351-pattern`-style words; mode 0, 10 MHz, LE low for the whole word).
- With the adapter connected: CE pad level with its pull-up (expect 1), PCF8574 and PE4302 walk, ADF4351 at 100 MHz.


## Adapter LCD, LEDs and keys: support removed (2026-12-01)

User decision: the LCD, LEDs and keys of the former HelloFPGA adapter are no longer supported (the new adapter board has no
fixed ball for them). Removed from the Linux side: `sw/tools/ebaz_lcd_test.py`, `ebaz_lcd_top.sh` and their tests, the
`&spi1` display, `gpio-leds` and `gpio-keys` nodes of `system-user.dtsi`, the kernel fragment `user_lcd.cfg` and the pin
map entries. The old texts are in git history (`docs/lcd-st7789.md`, this section before 2026-12-01).

**If `ebaz_lcd_top.sh install` was run on a board** (2026-11-15, `top` on tty1): the board's `/etc/inittab` still has the
`ebaz_lcd_top run` line and `/usr/local/bin/ebaz_lcd_top` exists. The script that removes it is gone from the tree, so on
the board do by hand, as root, with the serial console or ssh:
`mount -o remount,rw /; cp /etc/inittab.sadiy-orig /etc/inittab; rm -f /usr/local/bin/ebaz_lcd_top; telinit q; mount -o remount,ro /`
(the original is kept as `/etc/inittab.sadiy-orig`; check with `grep tty1 /etc/inittab` that the getty line is back).
Until a new boot image is built the device tree on the card still has the old nodes; they do no harm.
