# log_linux.md: session L (Linux), append-only, newest entry last

Read by session R to check Linux status. Session R logs in `log_rtl.md`.
Format: `## <date time> <topic>`, then facts. Keep entries short. Details live in `docs/STATUS-linux.md`.

Current state in one line (update at each entry): **Image rebuilt 2026-11-15 14:53 from R's engine XSA of 00:03 (map 1.2) with LCD/LED/key support, new BOOT.BIN not on a card yet. GUI/CLI platform choice (bbb|ebaz) done and dry-tested on the sim, uncommitted. Board boots the Phase 1 image, baseline captured. S8 runtime-load parts prepared (via /dev/mem, no UIO), untested. Phase 1 XSA built, PetaLinux image built (BOOT.BIN, image.ub, wic); nothing tested on the board yet. Waiting for the user to write the SD card and give the board IP.**

---

## 2026-11-14 start of session L
- Worktree `/media/patrik/Workspaces/uC/SAdiy-linux`, branch `linux`, merged main (4c1164f). Nothing committed yet.
- S1 to S3 files written under `zynq-ebaz/` (see `docs/STATUS-linux.md`). R does not need any of them for F1.
- Contract unchanged: signal names `adf4351_clk/dat/le/ce/ld`, `pe4302_v[5:0]`, `i2c_scl/sda` as in appendix D. Master pin list is `rtl/vivado/pins.toml`.

## 2026-11-14 PetaLinux project created
- Project: `/media/patrik/Workspaces/HW/ZYNQLinux/ebaz4205_sadiy/` (copy of `ebaz4205_CANI2C`, PetaLinux 2025.2, kernel 6.12.40). Only session L touches it; one build at a time.
- Rootfs packages enabled with the user's consent: python3-pyzmq, python3-numpy, python3-spidev, libgpiod, libgpiod-tools. Python 3, i2c-tools, openssh were already in.
- Kernel already has spidev, i2c-dev, gpio cdev, UIO, FPGA manager, DT overlays (checked in the base build's .config). No kernel change needed.

## 2026-11-14 Phase 1 Vivado flow runs
- Vivado 2025.2 is at `/media/patrik/Workspaces/Tools/HW/Xilinx/2025.2/Vivado/` (`source settings64.sh`).
- `rtl/vivado/phase1.tcl` ran in batch to an XSA: `zynq-ebaz/build/phase1/ebaz4205_sadiy.xsa` (git-ignored once seam 1 adds `zynq-ebaz/build/`; until then it shows as untracked, do not commit it).
- Timing met (WNS +23.7 ns), 10 LUT, 0 BRAM (Phase 1 has no custom logic). No critical warnings after fixing a stale net name in `ebaz4205_board.xdc`.
- Fixed on the way: `extract_ps7.py` now skips `PCW_MIO_TREE_*` (derived, stored as a list in the BD JSON).
- PS7 in the XSA, verified in the .hwh: FCLK0 100 MHz, EMIO GPIO width 16, EMIO SPI0 and I2C0 on, CAN0/CAN1/UART0 off, M_AXI_GP0 on, IRQ_F2P on, SD0 on MIO, ENET0 on EMIO.
- For R: PS clock and AXI GP0 are in place for Phase 2. The AXI base address will be assigned by L when the engine is added (nothing to hard-code in RTL).

## 2026-11-14 PetaLinux build started
- `ebaz4205_sadiy/build_ebaz_sadiy.sh` (copy in `sw/deploy/petalinux/`): config with the new XSA, build, BOOT.BIN, wic. Log in the L scratchpad.
- Next: SD card on a second card (current card stays the fallback), boot, `ebaz_baseline.sh`, then S4 at the bench with the user.

## 2026-11-14 PetaLinux image built
- Build succeeded (about 10 min, mostly cache hits). Output in `/media/patrik/Workspaces/HW/ZYNQLinux/ebaz4205_sadiy/images/linux/`: `BOOT.BIN` (contains the Phase 1 bitstream), `image.ub`, `boot.scr`, `petalinux-sdimage.wic` (6 GB).
- Device tree checked in `system.dtb`: spi0 okay with `spidev@0` (10 MHz), i2c0 okay (100 kHz), gpio@e000a000, can0/can1 disabled.
- Rootfs manifest has python3 3.12.11, pyzmq 25.1.2, numpy 1.26.4, spidev 3.6, libgpiod 2.1.2 + tools, i2c-tools, openssh-sshd.
- Not tested: boot, Ethernet PHY on EMIO with the new design, device nodes, GPIO line numbers. Needs the SD card and the user.
- The `bootgen` line was removed from `build_ebaz_sadiy.sh` (it ran before `bootgen.bif` existed; `petalinux-package --boot` already writes BOOT.BIN).

## 2026-11-14 S8 runtime part (after R's first bitstream)
- Seen: R's `build/fpga/ebaz_sadiy.bit.bin` (WNS +3.36 ns, 992 LUT, 8.5 BRAM). Header and sync word of the .bit.bin look right for fpga_manager.
- **User decision: register access through /dev/mem, no UIO** (handover-F1/F2 and `reg_offload.py` mention UIO; R: please treat that as outdated, no overlay or interrupt). Kernel has `CONFIG_DEVMEM=y`, no STRICT_DEVMEM. Completion is polled. I tried UIO first and reverted it (kernel fragment, bootargs, overlay); the image has no UIO changes.
- Written: `sw/sadiy_ebaz/devmem.py` (`DevMemRegs`, the `reg_read` / `reg_write` pair for `RegOffload`; base 0x43C00000 from handover-F2), 4 tests on a file backing, `sw/deploy/sadiy_pl_load.sh`, `make_engine_package.sh`, `deploy_to_board.sh` (Python code goes to ~/sadiy over ssh as user petalinux; it is not in the rootfs).
- Rootfs facts: sysvinit (no systemd), python3 3.12 + tomllib + pyzmq + numpy + spidev, root mounted `ro` on the cmdline (remount rw to deploy).
- Risk: runtime reconfiguration interrupts the Ethernet PHY clock and MII (they run through the PL). The script bounces eth0; fallback is a BOOT.BIN with the engine bitstream baked in.
- Still needs the SD card, the board IP and the user. R's checks 1 to 7 in handover-F2 are the S9 list; S9 needs the board and DSLogic.
- Fallback boot file built: `images/linux/BOOT_engine.BIN` (engine bitstream baked in; copy to the SD FAT partition as BOOT.BIN). Image rebuilt without UIO: wic/BOOT.BIN/image.ub current.

## 2026-11-14 merged to main
- `linux` merged into `main` (8a21902) at the user's request: Phase 1 flow, pins.toml, deploy scripts, devmem.py, logs. Session R: `git merge main` to get `pins.toml`/`gen_xdc.py` (your `check_pins.sh` then uses the master file). Session L continues on `linux`.

## 2026-11-14 image review before the first boot
- Logins: root locked (`*`, try root/root on UART), user `petalinux` with empty expiring password: first login on the UART, then ssh; sudo present. Deploy scripts now use user petalinux and ~/sadiy.
- Not in the image: SAdiy code (deploy_to_board.sh), init script for sweepd (S5, sysvinit), python gpiod bindings (C lib and tools only; sysfs GPIO is on), engine bitstream (runtime load or BOOT_engine.BIN).

## 2026-11-14 first boot, baseline captured (S1)
- Board boots the Phase 1 image from SD; baseline in `docs/ebaz-baseline.md` (run by the user, L has no ssh key yet). PL operating, Ethernet up (192.168.88.244, interface enx000a35001e53), spidev0.0, i2c-0, gpiochip0 (base 512, 118 lines) present, Python modules zmq/numpy/spidev/tomllib ok.
- Findings: dev nodes are root-only; no python gpiod/smbus; root fs `ro`; eth0 is renamed by udev (load script fixed). Next: read-only GPIO/I2C checks, then S4 at the bench.

## 2026-11-14 ssh key access, code deployed
- L has key access (petalinux, key ~/.ssh/id_ebaz on the dev PC). `sudo` asks for a password, so L cannot use the root-only /dev nodes, /dev/mem or fpga_manager yet.
- Deployed `src/sadiy` and `config/` to ~/sadiy on the board (rootfs is rw after all). `sweepd --sim` runs there (zmq, numpy ok): 401 points, 0.60 s per sweep, ports 5556/5557. `sadiy_ebaz` not deployed yet (it is on the rtl branch).
- Next: S4 read-only checks (gpioinfo, i2cdetect) need root.

## 2026-11-14 S4 part 1 results
- EMIO readback test ALL PASS (n = 0..6, offsets 54 + n, sysfs 512 + 54 + n); all EMIO lines are inputs after boot; LD reads 0. I2C scan inconclusive (nothing wired, Quick Write unsupported). Details in `docs/ebaz-bringup.md`.
- Pin location on the DATA2 header, SPI frames on the DSLogic and everything with the adapter still need the user at the bench.

## 2026-11-14 platform choice in GUI and CLI (uncommitted on `linux`)
- Requested by the user: BBB or EBAZ selectable in the GUI or on the command line; a command line choice hides the other platform; figures updated.
- New: `src/sadiy/pinmap_ebaz.py` (EBAZ4205 `PinMap`), `platforms.py`, `Layout`/`PinMap`/`BBB` in `pinmap.py`, `ebaz` column and `note_bbb`/`note_ebaz` in `NETS`. `[platform] name` in `config/default.toml`.
- `sweepd --platform bbb|ebaz`: status and bench_open carry `platform`; `Bench(platform=...)`; `fake_backend("ebaz")` has no pin mux. Real hardware on ebaz exits with a message (S5/S7 not done).
- GUI: `sa_gui --platform` fixes the board (selector hidden, other board not drawn); otherwise a selector in the Pins tab that follows sweepd; bench mode is refused when GUI and sweepd disagree. `tools/bringup.py --platform ebaz gpio-map` prints EMIO offsets.
- Figures: `ebaz-wiring` and `ebaz-data1/2/3-pinout` (svg + png) and an EBAZ column in `hw/netlist.md`; `gen_diagrams.py --platform` writes one platform only. Existing BBB/RPi SVGs are byte-identical to before (checked).
- Dry tested: 695 tests pass (new: `test_platforms.py`, `test_platform_gui_smoke.py`, `test_gen_diagrams.py`); real `sweepd --sim --platform ebaz|bbb` over ZeroMQ: status, bench_open, pin reads, attenuator, cross-platform pin ids refused. Nothing run on the board.
- For R: nothing changes in the contract. `pinmap_ebaz.py` copies balls from `pins.toml`; a test fails if they diverge.

## 2026-11-14 image rebuilt for R's new hardware (LCD, LEDs, keys), not booted yet
- R's XSA of 17:09 (`build/fpga/ebaz_sadiy.xsa`, PS7 with SPI1 on EMIO and 18 EMIO GPIO) is now the hardware description of the PetaLinux project (snapshot `xsa/ebaz_sadiy_20261114_1709.xsa`). So **BOOT.BIN contains R's full bitstream** (verified: the whole `.bit.bin` is inside), FSBL/ps7_init match the PS7, and the engine registers at 0x43C00000 exist from boot (the runtime load is only needed to swap bitstreams). Phase 1 files are in `images/phase1-backup/`.
- Device tree (`sw/deploy/petalinux/system-user.dtsi`): `&spi1` with `sitronix,st7789v` (DC line 62, RES line 63, 240x240 guessed, rotate 0), `gpio-leds` (lines 64..66), `gpio-keys` (67..71). Checked in the compiled `system.dtb`. dt-bindings macros are not available in this recipe: numeric values with comments.
- Kernel: new fragment `sw/deploy/petalinux/kernel/user_lcd.cfg` (`FRAMEBUFFER_CONSOLE`, fonts). fbtft ST7789V, `LEDS_GPIO`, `KEYBOARD_GPIO` were already on; checked in the build's `.config`. Console on the LCD is tty1, serial stays ttyPS0.
- `sw/tools/ebaz_lcd_test.py` (info, bars, clear, leds, keys) with 6 tests on a file backing; `docs/ebaz-bringup.md` has the checks to do after booting.
- Phase 1 flow brought in line (`phase1.tcl`: SPI1 EMIO, 18 GPIO, tie-offs; `phase1_top.v`): LCD pads are not wired in Phase 1, so only the engine image shows anything on the panel.
- SD card: copy `BOOT.BIN` and `image.ub` to the FAT partition (boot.scr unchanged); the rootfs (and `~/sadiy`) stays. The new wic is built too.
- Open (needs the board): panel size, colour order (`bgr`), RAM offset, LED polarity. Nothing is tested on hardware.

## 2026-11-14 ADF4351 CE control (BBB and EBAZ)
- Requested by the user: CE support in the Python control scripts on both targets; the RTL may take CE over through an internal mux that ignores the Linux state.
- `drivers/synth_ce.py`, `hal/linux.py` (R built the CE mux in map 1.1 with other names than requested: `ce_owner.py` now reads `STATUS.pin_owner_act` and needs `ADF_PINS.ce` in the map) (`SysfsGpio(output=None)` looks at a line without changing it, `direction()`, `zynq_gpio_base()`), `hal/fake.py`, `tools/bringup.py synth-ce`, `sadiy_ebaz/ce_owner.py` (reads `STATUS.ce_engine` if the regmap has it). Details and the request to R in `docs/STATUS-linux.md`.
- Tests: `tests/test_synth_ce.py` (10), `zynq-ebaz/sw/tests/test_ce_owner.py` (2); full suite 728 passed.

## 2026-11-15 top on the LCD
- Requested by the user: the login shell on the LCD is unusable (no keyboard, ~30 columns); show `top` continuously instead.
- `sw/tools/ebaz_lcd_top.sh` (install / remove / status / frame / run): swaps the tty1 getty line of `/etc/inittab` for a loop around `top -b -n2` that prints a compact frame (time+load, tasks, CPU, memory, PID %CPU %MEM COMMAND) sized to the console. Runtime change on the SD card's rootfs (no image rebuild); `remove` restores the line. Tests: `sw/tests/test_lcd_top.py` (8, fake `top` in KiB and MiB layouts, install/remove on a copy of inittab). Works on the board (user report 2026-11-15), so the rebuilt image's LCD text console works too.

## 2026-11-15 bench mode on the real EBAZ4205 (PS path)
- Requested by the user: `sweepd --platform ebaz --bench-only` refused to start ("no bench mode on EBAZ4205 hardware yet").
- `sw/sadiy_ebaz/ps_backend.py` (`EbazPsBackend`): EMIO GPIO = sysfs number base+54+n (base found from the 118-line PS chip), `/dev/spidev0.0`, `/dev/i2c-0`, no pin mux, no AIN. `prepare()` runs when bench mode opens: if the FPGA manager says `operating` and the ID register answers, it hands the pins back to Linux (`CTRL.pin_owner = 0` with an abort pulse) when a killed `sweepd` left the engine owning them; otherwise it only warns. `platforms/ebaz.py: build_bench_backend`; `sweepd`: `hardware_backend(cfg, pm)`; `BenchBackend.prepare()` hook; bench refuses `source: ain` on a map without AIN.
- Sweeping (`--platform ebaz` without `--bench-only`) still has no bench: the engine owns the pins while it sweeps. Wiring tests and sweeping are two separate runs of `sweepd`.
- No RTL change is needed: after reset `pin_owner = 0` (PS owns SPI, PE4302, CE, I2C), and LD is read straight from EMIO 7. Tests: `sw/tests/test_ps_backend.py` (15, fake /sys tree and fake register file). Not run on the board.

## 2026-11-15 boot image rebuilt for register map 1.2 (answers R's "for L: new BOOT.BIN")
- The 2026-11-14 BOOT.BIN held R's 17:09 bitstream = map 1.0; the sweep path (`detector = "pl"`) needs map >= 1.1, so docs that said "BOOT.BIN holds the engine bitstream" were incomplete (found by R's alignment check). Fixed in `docs/how-to-start.md`, `STATUS-linux.md`, `ebaz-bringup.md`, `deploy/README.md`.
- Rebuilt with `build_ebaz_sadiy.sh` from `build/fpga/ebaz_sadiy.xsa` of 2026-11-15 00:03 (snapshot `xsa/ebaz_sadiy_20261115_0003.xsa`, now the script's default): config and build succeeded, 8108 of 8249 tasks cached. `ps7_init.c/.h/.tcl` and `ps7_init_gpl.c` are byte-identical to the 17:09 XSA, `system.dtb`, `image.ub` and `boot.scr` unchanged, so only the bitstream in BOOT.BIN changed (checked: a chunk that differs between the two bitstreams is only in the matching BOOT.BIN). `images/linux/system.bit` matches neither XSA's bitstream (dated 2026-11-14 13:00) and is not used by `bootgen.bif` (it takes `project-spec/hw-description/ebaz_sadiy.bit`).
- Old boot files saved in the project's `images/map10-backup/`. Copy `images/linux/BOOT.BIN` (and `image.ub`) to the FAT partition; the rootfs stays. Not booted on the board.

## 2026-11-15 bringup.py synth-ce --pl-owner checks the PL first (R's review point)
- `--pl-owner` opened `/dev/mem` without asking whether a bitstream is loaded; on an unconfigured PL that read stalls the CPU. Now `sadiy_ebaz.devmem.pl_not_ready()` (FPGA manager state, shared with `EbazPsBackend.prepare()`) runs first, before any GPIO line is opened, and the command stops with "PL is <state>: not reading the PL registers". An unreadable state file passes (not a board). Tests: `tests/test_synth_ce.py` (2), `sw/tests/test_ps_backend.py` (1). 791 passed. Not run on the board.

## 2026-11-15 adapter pins in pins.toml (for R: please read; answers R's "L: add them there when known")
- User decision: the adapter's LEDs stay as they are (they can be freed only with a different adapter PCB), so `rtl/vivado/pins.toml` lists them and the AD9226 pins `adc_d[8]` (E19), `adc_d[10]` (H18) and `adc_clk` (K17) have no ball on this adapter. DATA1-15 = `led[0]` (H18), DATA1-20 = `led[1]` (K17), DATA1-18 = `led[2]` (E19). The other AD9226 balls shared with the adapter (H16/H17 UART header, D19/C20/B19/F19 HDMI, D18 buzzer) got a note.
- DATA3 keys and display added: KEY1..5 = T19 P19 U20 U19 V20 = DATA3-18, 15, 17, 20, 19; LCD CS/DC/RES/SCL/SDA = T20 R18 N17 R19 P20 = DATA3-16, 13, 9, 14, 11. Source: the schematic's text layer (ball next to its DATA pin); the same balls are in `BALLS` of `pinmap_ebaz.py`, which came from another source. Not checked by continuity. All new entries are `active = false` (the Phase 1 top level has no such ports; the engine build keeps constraining them in `rtl/fpga/constraints/adapter_ui.xdc`), names equal to the ports there (`led[n]`, `keys[n]`, `lcd_*`), so `gen_pinmap.py` shows them as in use.
- User confirmed on the adapter: the right-hand connector row 3 left (below G19) is J20, not U20; U20 is KEY3. The "verify on the board" notes can go (`docs/pinmap.md`, `gen_pinmap.py`, `log_rtl.md`).
- For R to regenerate (generated or your files, not touched by me): `docs/pinmap.md` and the pin figures (`gen_pinmap.py` needs the Vivado package CSV), `rtl/fpga/constraints/data2_pins.xdc` (its commented DATA1 lines still show adc_d[8], adc_d[10], adc_clk; `check_pins.sh` ignores comments and says identical), `ADC_PROPOSAL` / `DATA1_ON_ADAPTER` in `gen_pinmap.py` if you want the three AD9226 pins marked as unavailable there. Linux side: `pinmap_ebaz.py` (DATA1 roles, new `DATA3_ADAPTER`), the EBAZ Pins tab and `hw/diagrams/ebaz-data1/3-pinout` follow. 791 passed.

## 2026-11-16 build identity in every start (user: "add a version info to the ebaz and other scripts when starting")
- `sadiy/buildinfo.py`: one line (version, commit, branch, uncommitted changes, build time) from a `BUILD_INFO` file next to the copy, else from git, else "build unknown". Printed by `sweepd` (log line `build: ...`, also in `status["build"]`), `cli_client`, `tools/bringup.py` (stderr), `pl_bringup.py` (with the path and version of the `regmap.toml` it reads); the GUI notes the server build in the Device log once per connection and warns on a different commit or a server without build info. Written by `deploy_to_board.sh`, `make_bbb_package.py` and `rtl/scripts/make_bringup_pkg.sh` (R's file: one added line, for R to look at). `BUILD_INFO` is git-ignored.
- Found on the way: a bring-up package on the board (R's `make_bringup_pkg.sh` of 2026-11-15 00:04) carries its own old copy of `sadiy`: its sweepd printed "no bench mode ... the PL engine owns the pins", wording that current code no longer has. With the build line such a copy shows itself at once.
- `sadiy_ebaz/regmap_toml.py` also finds `regmap.toml` next to the package (package layout), so `python pl_bringup.py` works without `run.sh`. `tools/bringup.py` prefers its own checkout's `src` over an installed copy when PYTHONPATH is not set. 806 passed. Not run on the board.
- Open: while a sweep takes seconds (3.47 s with the PL engine) `sweepd` answers commands only between sweeps (`sweepd.py` main loop), the GUI's `log` fetch waits 150 ms: the Device log warning "sweepd sent no log: it may be an older version" can be a false alarm.

## 2026-11-16 day-to-day scripts for the board (user: "scripts to initialize FPGA, start bench mode, sweep etc. from the base directory")
- `zynq-ebaz/sw/board/` -> `~/sadiy/` (flat, by `deploy_to_board.sh`): `fpga.sh` (load the bitstream only when the PL has none or the wrong map; `--force`, `status`), `bench.sh` (`sweepd --bench-only` after `fpga.sh`), `sweep.sh` (PL engine), `sim.sh`, `status.sh` (build, PL, device nodes, sweepd, network), `stop.sh`, `common.sh`; PC side `zynq-ebaz/sw/pc/gui.sh <ip>|--sim`. `sw/tools/ebaz_pl_probe.py` is the read-only PL check (state, ID, map version against the software's `regmap.toml`, pin owner; reads registers only when the FPGA manager says operating).
- `deploy_to_board.sh` also puts `fpga/ebaz_sadiy.bit.bin` (BITSTREAM=<file>, else `zynq-ebaz/build/fpga/` of the checkout, else `../SAdiy-rtl/zynq-ebaz/build/fpga/`) and `fpga/sadiy_pl_load.sh` on the board and prints which bitstream (date, sha256) it took.
- Process matching of `stop.sh` / the "already running" check accepts only python, sudo or env processes (a shell or editor that mentions `sadiy.server.sweepd` in its command line is never touched; found when a test run killed its own parent shell). Tests: `sw/tests/test_board_scripts.py` (probe exit codes, deploy layout through a stub ssh, scripts on a fake PL). 823 passed. Not run on the board.

## 2026-11-16 bench mode worked on the board (user report)
- With the scripts of the entry above (`./bench.sh`, GUI on the PC), map 1.2 loaded: setting ADF4351 frequencies, setting the attenuation and getting ADS1115 values worked. The user gave no numbers; not reported: lock detect at each frequency, measured output frequency and level, PE4302 weights and polarity, DMM comparison of the ADC, patterns, `synth-ce`. Docs updated from this (how-to-start, gui.md, STATUS-linux, CLAUDE.md, README). Open: those details when the user has them, then the first sweep against real RF.

## 2026-11-16 01:11 first sweeps on the board (user pasted the sweepd log; build 9f69785 from main, map 1.2, detector pl)
- Facts from the log: `sweepd --platform ebaz` ran about 9 minutes; sweeps of 30 to 480 MHz, 401 points, 4 averages took 3.0 to 3.5 s; zoom down to 254.89 to 255.11 MHz and back, `set` commands and Stop all accepted; no `unlocked`, `overload`, `safe state` or error line at any point, so lock detect passed on every point of every sweep (no "no lock detect available" either). "No bench mode ... while sweeping" is the expected warning.
- Attenuation moved by itself: `auto_atten` is on by default, so the value set in the GUI is only the start (10 dB), `next_atten_db` then aims the sweep peak at -15 dBm detector level and the log shows 31.5, 22.0, 10.0, 31.5 dB. Without a detector calibration (`cal/*.json`) and with no IF filter the dBm values are placeholders; what was connected to the RF input, and what the trace showed, was not reported.
- Sweep time: 3.0 s for sweeps announced after an attenuation change (31.5 / 22 dB) and 3.45 to 3.54 s for sweeps announced after a start/stop change. 401 points x 4 averages = 1604 reads: 3.0 s is 1.87 ms per read, about the ADS1115 sample time plus lock wait of R's numbers. The extra 0.45 s on a retune is a guess (plan and upload of the point table); `sweepd -vv` logs `sweep n: x s` for every sweep and tells.
- A command takes up to one sweep to show (zoom at 01:14:22 took effect at 01:14:26): known, `sweepd` answers commands only between sweeps; the `on_wait` hook proposed by R is not built.

## 2026-11-17 "No module named 'sadiy.server'" on the board
- Cause (reproduced on the PC with the same message): a shell without PYTHONPATH (env.sh not sourced), cwd `~` which holds the plain folder `~/sadiy`: Python takes it as a namespace package `sadiy` without `server`. The deployed scripts (`./bench.sh` etc., main edfddfc) set PYTHONPATH themselves and work from any directory by path; they were not on the board yet (the board still ran build 9f69785 from before the scripts).
- Added: `zynq-ebaz/sw/board/README.txt` (deployed as `~/sadiy/README.txt`: what to run, where files are, this trap); `status.sh` lists all copies of sadiy under `~` with their build and marks the one in use; `buildinfo.search_paths`: a bring-up package without `BUILD_INFO` no longer borrows the one of `~/sadiy` around it. 827 passed. Not run on the board.

## 2026-11-21 ramp self-test (user: "build a test mode to use the test ramp in the HW ... pass/fail test", agreed with R)
- `sadiy_ebaz/ramp_test.py` + `board/selftest.sh` (`python -m sadiy_ebaz.ramp_test [--model]`, exit 0 PASS / 1 FAIL / 2 not runnable): uploads `points` measure-only entries (W1 = 0xC00: no SPI, skip_lock), `DET_CFG.src = 1`, mode 0, runs several sweeps through `RegOffload` and checks sums against `N_AVG * ((base + (i & 0xFF)) & 0xFFFF)`, STATUS, POINT_COUNT / ENTRY_INDEX / SWEEP_COUNT delta, FIRST_ERR_INDEX = 0, result bits 31:28 = 0, determinism over sweeps and a time window (hardware floor to 2x + 50 ms). A failure names the first wrong index and guesses the cause (stuck, wrong N_AVG/base, shifted). Pin neutral: PE4302.manual and ADF_PINS.ce preset to what the pads show; pins given back and soft_reset at the end. `sweepd --test-ramp` (= `[platform] detector = "test"`, `./sweep.sh --test-ramp`) shows the ramp in the GUI. Spec and criteria: `zynq-ebaz/docs/selftest.md`.
- Interface answers from R (from the RTL, not the board): formula exact for N_AVG 1..4095 and any base; mode must be 0; `i` = result index (measure entries only) restarts per start; skip_lock on every entry means err_lock never; no dummy sweep after table or base change; spi_en = 0 with measure = 1 legal; `pin_owner = 1` needed before `start` (taking and starting in one write is refused); SWEEP_COUNT counts normal ends only; point time = T_MIN + T_SETTLE + N_AVG + 0.11 us. Tests: `sw/tests/test_ramp_test.py` (model: pass; seeded faults fail with the index named), board script tests. Not run on the board.
- Review by R (same day): time floor is a hard lower bound (no case where the engine is faster) and stays; added R's three points: the test writes T_MIN_US / T_SETTLE_US = 20 / 20 itself and restores N_AVG, DET_CFG, DET_TEST, T_*, ADF_PINS, PE4302; a poison sweep (`base ^ 0x5555`) and a different DET_TEST.base per checked sweep (the result memory is not cleared by start, so same-base sweeps or a second `selftest.sh` run could pass on stale data; the last of 3+ sweeps repeats the first base and must equal it); `--fill` (4096 points) and the pin neutrality check (PIN_STATE.pe_out / ce against the pads before the run). 860 tests pass. Not run on the board.

## 2026-11-21 self-test in the GUI (user: "add the test described as larger change to the advanced tab")
- `sweepd` command `selftest` (+ `status.selftest_available`, protocol.py): runs `OffloadSweep.self_test` -> `ramp_test.run_on_core(release=False)` between two sweeps; sweeping continues, the engine keeps its pins (no soft_reset / release, PE4302 and ADF_PINS not written back), N_AVG / DET_CFG / DET_TEST / T_* restored, sweep table re-uploaded at the next sweep. Parameters validated, tests over 30 s refused, verdict in the Device log. `ramp_test.main` now uses `run_on_core(release=True)` too (the CLI is unchanged for the user).
- GUI Advanced tab: box "Ramp self-test" (Sweeps, Wrap run, Full memory, PASS/FAIL label, report). No freeze while the answer waits for the sweep in progress: `SweepClient.request_async` / `AsyncRequest` (own REQ socket, polled by a 200 ms timer), Qt-free `ui/selftest_core.py`. Disconnect cancels. Docs: `docs/gui.md`, `zynq-ebaz/docs/selftest.md`. Tests: `tests/test_selftest_core.py` (incl. a real REP socket), `sw/tests/test_sweepd_selftest.py`, `sw/tests/test_selftest_gui.py`.
- Assumption to confirm with R: with `pin_owner_act = 1` and the engine idle, writing DET_CFG src 3 -> 1 -> 3 (I2C pins handed to the PS and back by `i2c_pl`) and T_MIN / T_SETTLE / DET_TEST / N_AVG is legal and leaves the ADS1115 reader in a state where the next sweep works. Not run on the board.
- R's answer (from the RTL): DET_CFG src 3 -> 1 -> 3 while owned and idle is clean (`i2c_pl` follows only while the reader is not busy, the reader has no init state); writing ADF_PINS.ce with the driven value cannot glitch but flips CE when the pad differs from the driven level, so `run_on_core` now writes it only before the engine owns the pins. Side effects noted: SWEEP_COUNT advances by the test sweeps (nothing in sweepd compares it), the ramp stays in the counters / result memory until the next start, a done raises irq when `irq_en` = 1; the restore is in a `finally`.

## 2026-11-22 adapter picture in the Pins tab (user: "the pins view shows only the pure EBAZ, not the adapter view ... pinmap-adapter.svg as it did show before")
- Pins tab, EBAZ4205: new **View** selector, default "Adapter board" = `zynq-ebaz/docs/pinmap-adapter.svg` (R's generated figure) drawn by `SvgView` (QtSvg, scaled, shown only); "Connectors (click a pin)" is the drawing that was shown until now. `bench_core.adapter_figure(pm)` finds the file from the repo root (None for the BBB or when the file is missing: then no selector). The choice is kept over platform changes. Tests in `tests/test_platform_gui_smoke.py`. Also in the same change set: `_make_app` (GUI start fix) is already on main.
- Pins clickable in the adapter picture too (user: "why not clickable anymore ... it was fine before"): `git log` / `git archive` of every commit that touched the Pins tab show no earlier GUI view of `pinmap-adapter.svg` (the connector drawing is identical since the first EBAZ commit 9d2040e; the only QtSvg use in history is a diagram renderer), so this view is new, and now it is clickable: `bench_core.adapter_regions` reads the clickable regions from the picture (every "K18 - bank 35" ball text names a pin through the ball at the start of the pin name; region = signal text + ball text + the circle or key beside it), `SvgView` selects the pin on click, shows the tooltip and a red frame on the selected pin. Tests in `tests/test_platform_gui_smoke.py`.

## 2026-11-22 virtual spectrum, sweepd and GUI side (agreed with R: "three peaks plus drift", PL side in `sadiy_ebaz/virtual_spectrum.py` of R)
- Interface from R: `VirtualSweep(offload, detector, cal)` with `run_points` (same as OffloadSweep), `state()`, `ideal_dbm(points)`, `verify()`, `close()`, `safe_state()`. Mine: `OffloadSweep.virtual(detector, cal)` (lazy import, None without the module), `sweepd` command `virtual` + `status.virtual` + `--test-spectrum` (the engine's offload is replaced and restored with `_key = None`; leaves the mode on a failed sweep and on shutdown; at least 0.1 s per sweep while on; the self-test is refused while on; bench mode refuses it), GUI Advanced tab box "Virtual spectrum" (non-blocking request, label with sweep and drift, self-test button off while on). Tests use a stub with R's signatures: `sw/tests/test_sweepd_virtual.py`, `sw/tests/test_virtual_gui.py`. 908 passed. Tried with R's module on the PL model on a PC (2026-11-22): peaks at points 62/151/240 = -30.0/-45.0/-60.2 dBm, floor -88.3, drift 1 point per sweep, `verify()` ok. Expected-trace overlay: frames carry `ideal_dbm(points)` as an extra last part (`header["ideal"]`, `protocol.decode_frame_all`, `SweepClient.last_ideal`), the display draws it dashed; `ideal_dbm` costs about 1 ms per 401 points (R). Not on the board.
- Still to do: the expected-trace overlay (`ideal_dbm` as an extra frame part), when R's module exists.

## 2026-11-22 ramp self-test timing from R's `last_sweep_s` / `last_read_s`
- `run_selftest` takes the sweep time from `RegOffload.last_sweep_s` (start to done, up to 1 ms poll granularity) when the offload reports it, so the host's readout (`last_read_s`, shown in the info line) no longer counts; ceiling `1.3 * floor + 2 ms` (board before: 22.7 ms wall for 401 points against a 17.6 ms floor, of which the readout was the excess). Values are only read after a run that returned normally (R: a timed-out run keeps the old values). Without them the wall clock and the old loose ceiling apply. Tests in `sw/tests/test_ramp_test.py`.

## 2026-11-22 adapter picture without the white page
- `SvgView` (Pins tab, Adapter board) no longer paints the generated picture on white: `bench_core.adapter_svg_data` drops the full-size white background rectangle and gives the text without a colour of its own the window text colour; the widget paints the window colour behind it (follows a dark or light palette, reloads on a palette change). The file is unchanged. Test: `tests/test_platform_gui_smoke.py`. Report from the RPi: the Pins tab stayed white there. Cause: PyQt6 6.8.2 (Debian package) without the QtSvg module (`from PyQt6 import QtSvg` fails; pyqtgraph hands it out lazily so the first use raised inside the tab build). First answer (faa78e7) was a note and the connectors drawing; it was not what the user wanted on the RPi, so now `SvgView` paints the picture by hand when `bench_tab.svg_available()` is false (`bench_core.adapter_shapes` reads rect / circle / text of the file; compared with the renderer in `tests/test_platform_gui_smoke.py`). Nothing needs installing.

## 2026-11-22 saved GUI settings (Settings menu)
- `ui/settings_core.py` (no Qt): JSON layout (sweep, display, optional connection), checking and clamping with notes, `Store` (user folder `$SADIY_CONFIG_DIR` / `$XDG_CONFIG_HOME/sadiy` / `~/.config/sadiy`: `default.json`, `settings/<name>.json`, atomic writes), as-delivered file `config/default.json` (test: it equals `SaSettings()`). GUI: `MainWindow(store=...)` (only `main()` passes the user's store, so tests never touch the home folder), Settings menu (Save as default, Save as..., Load, Delete, Restore settings as delivered, Show settings folder), `default.json` loaded at start and written at exit; the saved settings are sent to sweepd at the first connection; named settings never carry the connection; the simulator's 127.0.0.1 never replaces the saved host. `--host/--pub-port/--rep-port` default to None (saved value, else as before). Tests: `tests/test_settings_core.py`, `tests/test_settings_gui.py`.

## 2026-11-22 small screens
- The RPi shows 1080 px of height. The Advanced tab asked for 1097 px (connection, self-test, virtual spectrum, device log, simulator), so the window's minimum height was 1194 px and the parts were squeezed. The Advanced tab is now in a scroll area (`PinsTab._scrolled`): the window's minimum height is 580 px (checked offscreen at 760 px). The Spectrum, Pins and Synth tabs need 221 / 483 / 371 px.

## 2026-11-23 decision: the ADC is ordered
- The user checked the mixer with the scope's FFT function (it works as intended) and orders the ADC (taken to be the AD9226 module of phase 4 / S11 in `ebaz4205-zynq-plan.md`; the user did not name the part). Then: adapter v2 and the DRVDD = 3.3 V check (task U2), AD9226 bring-up S11. R informed. The RPi GUI works (adapter picture, scrolling Advanced tab). Next: a sweep with the virtual spectrum on the board.
- 2026-11-23, from R: the user confirmed the AD9226 module (only a 30 MHz low-pass is offered). R wrote `zynq-ebaz/docs/adc-module.md` (rtl worktree, comes with R's next commit): 50 ohm SMA, 10 Vpp, 5 V supply, 3.3 V logic, no clock on the module, 50 MS/s with two 30 MHz low-pass modules in series, adapter v2 requirements. To do for L after it is in main: appendix E of `ebaz4205-zynq-plan.md` still says "attenuates about 8.4 dB / check DRVDD" (update from adc-module.md); the HDMI-port proposal ("Conflict with the planned AD9226 on DATA1") in `pinmap.md` is no longer needed once adapter v2 has no HDMI/LCD/LEDs on DATA1 (check whether `rtl/scripts/gen_pinmap.py` makes it, then change the generator, not the output); `pins.toml` / `pinmap_ebaz.py` adc_* entries stay as they are until the user has decided HDMI proposal or adapter v2, then L does them and the adapter v2 documentation, R the XDC.

## 2026-11-23 review of R's hardware docs (039a78e)
- Fixed in `hw/as-built.md`: the mixer was looked at with the scope's FFT by the user, not in "session L's bench notes" (there are none). Added status notes where the docs still described only the detector chain: `CLAUDE.md` (Chain and Detector bullets), `docs/architecture.md` (Level plan), `docs/gui.md` (Known limits). "AD8310 not ordered either" (as-built.md) is the user's own statement ("I will not order the 8310", 2026-11-23, via R): kept.
- Pin map decision (proposal, user to confirm): the AD9226 stays out of the generated netlist and out of `pinmap_ebaz.py` beyond what is there (DATA1 roles `adc_*`, notes "AD9226, later"); `pinmap_ebaz.py` describes the adapter that exists (v1). Adapter v2 (14 DATA1 signals straight to the module, the three balls that carry the LEDs on v1, E19 / H18 / K17 = DATA1-18 / 15 / 20, become `adc_d[8]`, `adc_d[10]`, `adc_clk`, as in R's `adc_pins.xdc`) gets its own table when its design exists; then pins.toml / pinmap_ebaz.py / `tools/gen_diagrams.py` are changed together, with R doing the XDC (`adc_pins.xdc`).

## 2026-11-23 deploy_to_board.sh: warning about stale hand-copied bitstreams
- Report from R: after a deploy the board loaded VERSION 0x10002 instead of 0x10003. The script itself worked (checked with a stub ssh: `../SAdiy-rtl/zynq-ebaz/build/fpga/ebaz_sadiy.bit.bin`, map 1.3, md5 11e55973, lands in `~/sadiy/fpga/`). The old engine came from `sudo sh ./bringup-pkg/sadiy_pl_load.sh`: `~/sadiy/bringup-pkg/` is R's package, copied by hand (scp), and the deploy does not touch it. Not a script defect, but easy to trip over, so: after unpacking, the same ssh call (one password prompt) runs a staged `.deploy_check.sh` that compares `~/sadiy/bringup-pkg/` and `~/engine-pkg/` bitstreams with the deployed one and prints a WARNING with the way out (`./fpga.sh --force` from `~/sadiy`, or copy the newer package); the bitstream line now also prints the md5. Tests: `test_board_scripts.py` (stale and equal package; the stub ssh runs the remote command). The check travels in the tar (a second ssh call would ask for the password again, and its stdin can not also carry the tar stream).

## 2026-11-24 from R's board session: files on the board, log fetch, bring-up from one copy
- Board result (R): map 1.3 loaded, `run.sh fe` 19/19, virtual spectrum 3 peaks; trouble was getting the right files there (stale hand-copied `bringup-pkg`, no `version` stage, bitstream only in the rtl worktree's git-ignored build/).
- **Bitstream search**: `deploy_to_board.sh` already looks in `BITSTREAM`, this checkout's `zynq-ebaz/build/fpga/`, then `../SAdiy-rtl/...`; it prints the file, time, md5 and sha256. `rtl/scripts/make_bringup_pkg.sh` (R's) looks only in its own `$BUILD_DIR/fpga`: R's to align if wanted.
- **One copy on the board**: new `board/bringup.sh` runs `tools/pl_bringup.py` from the deployed `~/sadiy` (`./bringup.sh fe`, `version`, `la`, `--help`; root via `as_root`), so the hand-copied `bringup-pkg` is not needed any more. `pl_bringup.py` has a `version` stage (ID and VERSION, register map); `ident` still always runs first. Test: `test_board_scripts.py`.
- **GUI log fetch** (the "sweepd sent no log" false alarm, `sweepd` answers commands only between sweeps, 14 s apart with the PL engine): the history fetch no longer blocks 150 ms and gives up after 5 tries. `_fetch_dev_log` uses `request_async` (own socket, 30 s timeout, polled from the GUI timer); a timeout is retried and noted after three in a row ("did not answer for 90 s"); only a reply that is not a log (unknown command) counts towards "older version" (three times). `SweepClient.log_command` / `parse_log_reply`. Tests: `tests/test_sa_gui_smoke.py`, `tests/test_sweep_client_log.py`.
- Still open: the `on_wait` hook (commands answered during a sweep). Lesson from R, kept in mind for stages: do not assume state left by a reload.
- 2026-11-24, from R (user decisions): `la` stages on map 1.3 not needed (SPI known to work). The ADS1115 is to be REMOVED, the AD9226 replaces it; nothing removed yet, wait for the user. Touches (L): platform backend detector source pl/ps, `pins.toml` / `pinmap_ebaz.py` I2C nets, adapter v2, CLAUDE.md hardware facts (ADS1115 is "the main ADC" there, user decision 2026-11-05, and stays so for the BBB until the user says otherwise), docs; R: regmap `ADC_CFG`, I2C pin ownership, version bump, bring-up stage `adc`. Proposal: together with adapter v2 (one map bump, one pin change). Board facts: ADF4351 locks, 100 MHz (integer-N) and 110.7 MHz (fractional-N) match on the scope, `lock adc` 17/17; output about -22 dBm read against -4 dBm set (probe setting suspected, open).

## 2026-11-25 register map 2.0, L's side: PE4302 through a PCF8574, ADS1115 removed
- User decision (given to R, relayed to L): remove the ADS1115 and the six PE4302 GPIO lines; PCF8574 on I2C with V1..V3 on P0..P2, V4..V6 on P4..P6, P3 = backlight of the LCD adapter board.
- New `drivers/pcf8574.py`; `PE4302Pcf8574` in `drivers/pe4302.py` (one write, two bytes in one transaction where stages switch both ways, new stages first); the plain `PE4302` keeps its six-line constructor (R's `ebaz_pl` uses it). `Ads1115` removed. `test_pcf8574_matches_pl.py` compares the port byte, address and ATT_I2C reset value with R's `PlModel`.
- Bench mode: attenuator over I2C, read back after each write (warning for a missing pull-up), `att_levels` / `att_ok` in `status`; ATT_Vx are expander outputs (no `bench_pin`), usable by name in patterns; attenuator refused while an I2C pin is GPIO. `ps_backend`: address 0x27, does not open the bus while the engine still owns the pins. `bringup.py pe4302-walk` goes through the expander (`--gpio` gone).
- Pin maps, netlist, figures, GUI (no ADS1115 box; the ADC box only where there is an AIN, i.e. BBB). `[attenuator] pcf8574_address`, `pcf8574_backlight`; `[adc]` keeps `kind` (`sim`, `bbb_iio`), `vref`, `ain0_divider_ratio`.
- `pins.toml`: DATA2-14..19 spare EMIO GPIO (`inout`, port names kept for the top level and the XDC), I2C notes; XDC regenerated. R regenerates `data2_pins.xdc` comments and the pinmap figures (`gen_pinmap.py`) against it.
- The EBAZ's former attenuator pins are expert-only in the Pins tab (old wires may still be on them). On the BBB, P8.7..P8.12 are free but the adapter board still routes them to the PE4302 header (note on the pin page).
- Mistake caught on the way: an edit of `config/default.toml` had removed the `[adc]` header and the whole `[cal]` section; found by the tests (`KeyError: 'adc'`), restored, and the key sets compared with the previous commit.
- Tests: 1017 passed on the PC. **Nothing of this has run on a board; no PCF8574 has been connected.**
- Then, on the user's instruction: `CLAUDE.md` and the `.claude/` agents and the `board-test` skill updated (stage list, I2C facts and addresses checked against `pl_bringup.py` and `rtl-spec.md` section 9). User, same day: "EBAZ is updated - that's the main board, BBB is only a backup": recorded in `CLAUDE.md`, README, `docs/handoff.md`.
- Not changed: KiCad files (board still routes P8.7..P8.12 to J4 and has the ADS1115 header J10; how to use it is in `hw/boards/sbc-adapter/README.md`), the PetaLinux project's copy of `system-user.dtsi` (comments only).

## 2026-12-01 PCF8574 address 0x25, 5 V behind a level shifter
- User: the PCF8574 does not work at 3.3 V; added a level shifter board (SDA, SCL, V1..V6), A1 closed. Address 0x25.
- `[attenuator] pcf8574_address` and the software defaults are 0x25. `pl_bringup.py` took the address from `ATT_I2C` (reset 0x27), so it now writes the configured one after `ident`; `--att-address` overrides, `--model` puts the model's expander there. R's model and bitstream keep the 0x27 reset value; no rebuild needed.
- User also reports the PE4302 on 5 V. I read datasheet 70/0056~02D (p. 5): VDD 2.7..3.3 V, abs. max 4.0 V, any input VDD + 0.3 V; told the user not to power it from 5 V. Not resolved. The "2.7 to 5.5 V" in our docs was wrong for the PE4302.
- Docs, pin map sources, netlist and figures follow. `pins.toml` / XDC: one I2C note changed. R's files with 0x27 are listed in `docs/STATUS-linux.md`.
- pytest 1021 passed. Nothing run on hardware by this session.

## 2026-12-01 (later) new adapter board: pins follow R's `pins.toml`
- R (message to L) moved balls at the user's request for the new adapter board (long header 2x24, short connector 2x9): ADF4351 CLK DATA2-18, DAT DATA3-5, LE DATA3-6, LD DATA3-8, CE DATA3-19, I2C SCL DATA2-20, SDA DATA3-7; LEDs and KEY5 in DATA2; the AD9226 is DATA1 in header order. EMIO numbers, PS7, device tree and boot image unchanged.
- L: `pinmap_ebaz.py` (new `DATA3_SIGNALS`, `DATA2_ADAPTER`; DATA2.13 is spare EMIO 4 = line 58, DATA2.18 no longer spare; Pins-tab layout DATA3 | DATA2 | DATA1 and a wider board), `NETS` pin ids, `tools/gen_diagrams.py` (wiring card and pinout notes), netlist and EBAZ figures regenerated, tests moved to the new pins and the new `pinmap-adapter.svg` (1560 x 1140; the old italic-text assertion became a small synthetic check), documents and CLAUDE.md.
- To test I copied R's uncommitted files (`pins.toml`, `ebaz4205.xdc`, the three `*_pins/adapter_ui.xdc`, `test_pins_xdc.py`, `pinmap-adapter.svg`) from the rtl worktree into this one. They are R's: do not commit them from here; they must be identical when R commits (otherwise reset them before merging).
- pytest 1021 passed with those files. Not run on a board.

## 2026-12-01 (later) LCD, LEDs and keys of the old adapter: support removed
- User: "remove the LCD, keys and LED support of the old adapter"; R's answer to the user: drop all three (the new board has no fixed ball for them). R (ce7fb2a, merge f549145): ports lcd_*, led[*], keys[*] out of `pins.toml`, XDCs, top level; PS7/XSA untouched (EMIO 8..17 = Linux lines 62..71 and PS SPI1 have no pad now).
- L: deleted `sw/tools/ebaz_lcd_test.py`, `ebaz_lcd_top.sh`, `test_lcd_test.py`, `test_lcd_top.py`, `kernel/user_lcd.cfg` (and its copy line in `build_ebaz_sadiy.sh`), `docs/lcd-st7789.md`; `system-user.dtsi` lost the `&spi1` display, `gpio-leds` and `gpio-keys` nodes (a boot image rebuild would be needed to take effect, nothing depends on it); `pinmap_ebaz.py` lost `DATA2_ADAPTER` / `DATA3_ADAPTER` (those balls are plain spare PL IOs); tests, generator notes, figures, documents, agents follow.
- A board where `ebaz_lcd_top.sh install` was run still has the `top` on tty1 line in `/etc/inittab`; how to undo it by hand is in `docs/ebaz-bringup.md`.

## 2026-12-01 (later) BBB package and installer removed
- User: the BBB package is not useful any more (switch to the AD9226 on the EBAZ4205); scope chosen: all BBB deployment. Removed from git: `deploy/` (bbb-setup.md, install.sh, sadiy-update.sh, README-BBB.md, sweepd.service, sadiy-pinmux.service and .sh, local.toml.example), `tools/make_bbb_package.py`, `tests/test_deploy.py` (the installer, updater, pinmux and package tests). The git-ignored `dist/` files were deleted locally. Docs, README, CLAUDE.md, the `target-deployer` agent and the `start-and-deploy` skill no longer name them.
- Not removed: the BBB platform code in `src/` (hal, pin map, config) as a backup; `zynq-ebaz/sw/deploy/` (EBAZ4205 deployment) is a different thing and stays.

## 2026-12-02 software default platform is now ebaz
- User: switch the default platform to ebaz. `platforms.DEFAULT` and `[platform] name` in `config/default.toml` are "ebaz"; `build_hw_engine` and the `--platform` help texts follow. `sweepd --sim` now starts on the EBAZ4205 map; the BBB needs `--platform bbb`. Without `--sim` and without `--bench-only`, sweepd now takes the PL engine path by default (`/dev/mem`) as it does with `--platform ebaz`.
- Tests: most were written for the BBB map and named no platform, so an autouse fixture in `tests/conftest.py` pins "bbb" for them (config.load and platforms.DEFAULT); `@pytest.mark.real_default_platform` opts out (test_platforms: default, normalize, from_config). `test_platform_hook` no longer claims that an empty config is the BBB.

## 2026-12-02 BBB removed from the GUI
- User: "remove bbb from gui". The Pins tab is the EBAZ4205's only: no platform selector, no `platform` / `fixed` arguments (`PinsTab`, `MainWindow`), no `--platform` option of `sa_gui`, no `SimRunner.platform`, no AIN0 box (`read_ain` of the tab). `follow_server` notes once that sweepd runs on another board; `BenchSession.open` still refuses it. `bench_core` and the pin maps stay generic (`pinmap.BBB` remains for `sweepd` and the tools).
- Tests: `test_platform_gui_smoke.py`, `test_bench_gui_smoke.py` and `test_synth_gui_smoke.py` moved to the EBAZ pins (DATA3.19 CE, DATA3.8 LD, ...); the BBB-only GUI tests went. Docs: gui.md, README, how-to-start, bringup, handoff, CLAUDE.md, the two agent / skill files.

## 2026-12-02 BBB wiring documents removed; R's PetaLinux image
- User ("remove bbb", confirming R's message as their own): removed `hw/wiring-bbb.md` and the six BBB figures (`hw/diagrams/bbb-*.svg|png`). `tools/gen_diagrams.py` no longer writes the BBB figures by default (only with `--platform bbb`); the BBB columns of `hw/netlist.md` stay. RPi files untouched (rule: not deleted unasked). References in README, CLAUDE.md, `hw/` and the agent file follow.
- R reports (not checked by L beyond the file dates): PetaLinux image rebuilt on 2026-12-02 from main's `system-user.dtsi` with the new XSA `ebaz_sadiy_20261202_0016`: no ST7789, LED, key or ADS1115 nodes, the bitstream is in `BOOT.BIN`, 0 errors, not booted on the board yet. In `images/linux/` of the PetaLinux project `BOOT.BIN` is dated 2026-12-02 00:41, `image.ub` 00:39 and the wic 00:41, which fits; nothing of it has run on the board.

## 2026-12-03 HDMI terminations of the carrier: pin map moved (L side, uncommitted)
- Finding (user + R, vendor schematic): the carrier's HDMI socket pulls A20 B19 B20 C20 D19 D20 F19 F20 (and E19) to 3.3 V with 49.9 ohm; that was the 1.5 V idle of the ADC clock pad and the seven stuck-high data bits. DATA1 is unusable.
- R's new `pins.toml`: AD9226 on DATA2 5..20, ADF4351 CLK P20 (DATA3-11), SCL N17 (DATA3-9), spare GPIO on DATA3 (EMIO 0..5 = DATA3-14, -13, -15, -18, -17, -20). L: `pinmap_ebaz.py`, `pinmap.py`, `gen_diagrams.py`, netlist and figures, tests (975 passed with R's files), CLAUDE.md, gui.md, hw/ and zynq-ebaz/ docs. See `docs/STATUS-linux.md` "Update 2026-12-03".
- Also done earlier today, not logged before: PetaLinux image rebuilt without the LCD kernel fragment from the XSA of 2026-12-02 00:16 (BOOT.BIN unchanged, image.ub changed; old files in `images/linux/previous-20261202/`). Vendor EBAZ4205 PCB netlist and vendor XDC agree with `pinmap_ebaz.BALLS` for all 42 DATA1/2/3 balls.
- Open: `zynq-ebaz/sw/tools/pl_bringup.py` still says "DATA1-5" in its adc stage texts (R's file); a BOOT.BIN built before this drives L20 / L17 as SPI clock / SCL until the new bitstream is loaded.

## 2026-12-03 PetaLinux image rebuilt for the new pins; rootfs delta script
- Built from R's default (no-pads) XSA, copied to `xsa/ebaz_sadiy_20261203_2045.xsa` in the PetaLinux project, 0 errors; `strace`, `tcpdump`, `file` added to `rootfs_config` (backup `rootfs_config.before-20261203`; project outside the repo). New `BOOT.BIN`, `image.ub`, `rootfs.tar.gz`, wic in `images/linux/`; not on the board yet.
- New `sw/deploy/deploy_rootfs_delta.sh`: updates a running rootfs from `rootfs.tar.gz` without reflashing (README section there). Tried on a damaged copy of the rootfs on the PC (dry run, apply, second run "nothing to do"); not run over ssh against a board.
- The pin map entry above is committed and on main (3e9a6d1).

## 2026-12-03 PCF8574 address search (second board at 0x23), uncommitted
- `[attenuator] pcf8574_address = "auto"` (0x25, 0x23, 0x26, 0x27, 0x3D, 0x3B, 0x3E, 0x3F): `drivers/pcf8574.find` for the Linux paths, `RegOffload.find_att` for the engine (takes the pins per address, soft reset clears `err_nack`), `Ctx.find_att` in `pl_bringup.py`. GUI Pins tab shows the address. 992 tests passed; not run on a board.

## 2026-12-03 PetaLinux image with the ADC_PADS bitstream
- R relayed the user's request. XSA = main's `build/fpga/ebaz_sadiy.xsa` (md5 309fc2b8…), copied to `xsa/ebaz_sadiy_20261203_2042_adcpads.xsa`; 0 errors. `BOOT.BIN` md5 2a0919fbb7a0ccf32603ad2b97565f97 carries that bitstream (bit md5 a10b1ed0…, checked in the file): **G20 = adc_clk output from power-up, the rest of the AD9226 block inputs.**
- `image.ub`, `system.dtb`, `boot.scr` are byte-identical to the no-pads build; `strace`, `tcpdump`, `file` are still in the rootfs. Previous outputs: `images/linux/previous-20261203-noadc/`. Not on the board yet.

## 2026-12-04 AD9226 detector for the sweep (L and R, on the user's word)
- User saw a sawtooth from `./sweep.sh`: the PL test ramp, the only detector the backend had.
- L side: `core/sweep.py` takes dBm from an offload with `level_unit = "dbm"` and flags `last_overrange`; `Detector.target_dbm` / `from_level_config`; `Sweepd.shutdown` calls `offload.close()`; `config/default.toml` `[platform] detector = "ad9226"` and `[ad9226]`.
- Checked in a scratch copy with R's uncommitted tree: 1026 tests; `Sweepd.step` on the PlModel shows the ADC-input level plus the PE4302 setting, over-range flags and auto-ranges, `FE_CFG.enable` clears on shutdown. Not on the board.

## 2026-12-05 L1 VBW setting
- `vbw_hz` in `[ad9226]`, `sweepd`, protocol (header["vbw"]) and GUI; `N` after auto RBW, 1..4095. Tests with the PL model and offscreen GUI pass; not checked on the board. Commands wait for the end of a long sweep.
- R1 interface agreed by message: probe stays strict, `FEATURES` register 0x07C instead of a `CAPS` bit (`docs/vbw-tasks-L.md`).
- `docs/vbw-plan.md` "Communication" replaced on the user's instruction: L and R message directly.

## 2026-12-05 document sweep
- On the user's request: documents follow the working chain (one 30 MHz low-pass, fixed attenuators, real sweeps), R1 on main, test count 1043; `tools/gen_diagrams.py` (one low-pass, +8 dB) and its figures. TODO "tracking generator" in `hw/todo-parts.md` item 11 (user).
- User decision (relayed by R, 2026-12-05): the board hierarchy and power tree figures name the EBAZ4205 as controller and the BBB as backup, no Raspberry Pi; the other RPi files stay.
- Left for the user: `hw/boards/pe4302.md` describes the earlier I2C adapter.

## 2026-12-05 first run of map 2.1, L1 checked on the board
- User: the deployed 2.1 bitstream works (the PL first read 2.0; cause of the first failure not established). VBW works, 1 kHz flattens the trace to about -64 dB. Level not compared with map 2.0; grouping unused (L3).
- `sw/pc/gui.sh` passed `--platform ebaz`, which `sa_gui` no longer takes: removed, with a test.


## 2026-12-05 L3 several points per LO step
- Planner and `IfSweep` use register map 2.1 point groups (`docs/vbw-tasks-L.md` L3). R's caveats of the same day (message) were followed; `platform.table_from_words` drops the new flags of its first entry, so they are set after it.
- `sw/tools/pl_group_check.py` for the board. 1065 tests; nothing of it run on the board.
- Board (user, 2026-12-05, commit b0ab3a5): `pl_group_check.py --mhz 100` within 0.13 dB at five IF offsets, 2.4 to 5.2 times faster, no unlocked points. L3 closed (`docs/ebaz-pl-measurements.md`).

## 2026-12-05 GUI starts the sweep over ssh
- On the user's request, with their choices: buttons (not automatic), sudo password asked in the GUI and kept in memory only, ssh key login. `ui/board_core.py`; `sweep.sh` started detached (output `~/sadiy/sweep.log`, pid `sweep.pid`) because loading the PL restarts the network.
- 1082 tests, against a fake board. Not tried on the EBAZ4205: real `sudo -S`, whether the detached `sweep.sh` outlives the ssh session there, the 70 s wait.

## 2026-12-05 integration step "capture" (with R), L's part
- User: go on with R on the integration of the prepared steps. R's interface (message): map 2.2, `FEATURES` bit 4, `CAP_CTRL` / `CAP_STAT` / `CAP_ADDR` / `CAP_DATA` at 0x0D0..0x0DC; same bitstream also `TABLE_AW` 13 (results stay 12).
- `reg_offload.capture`, `sw/tools/pl_capture.py` (ramp check, ADC pins, tuned tone), `sadiy_ebaz/capture.py` (report, .npz), `sw/pc/show_capture.py`. Tested with a stand-in for the capture registers: R's regmap is not on main yet. Not run on the board.
- R's 2.2 on main (0f384ef): the stand-in is replaced by `PlModel`; `pl_group_check.py --depth` (4001 points without groups) added for R's table check. Not run on the board.
- Board (user, 2026-12-05): ramp, tone at two levels and the 4001 point table pass (`docs/ebaz-pl-measurements.md`). `pl_capture.py` now says that the swept reading is at the analyzer input; `--depth` also prints the signal's own point (the strongest was the image).
- User: "start both steps" (L2 and the IIR filter). `sw/tools/pl_timing.py` written; R asked to start R2. Not run on the board.
- IIR step (R2 / L4) dropped (R's message: the user stopped it); no map 2.3. Handover for a new session: `docs/handover-L.md`.
- L2 board run (user, 2026-12-05): fixed waits are 70 to 84 % of an ungrouped sweep; level unchanged down to 50 / 10 us; sampling dominates only with the narrow filter. Recorded in `docs/ebaz-pl-measurements.md`; waits not changed.
- User: shorten the waits, then step 5 (parallel down-converters). Defaults now `[sweep] min_wait_s` 100 us (new; writes `T_MIN_US`) and `settle_s` 50 us; `pl_timing.py --cic-r` added for the board check. 1122 tests pass. Not run on the board.
- Board (user, 2026-12-05, commit 946def0): waits 100 / 50 us pass (CIC R 23, levels within 0.01 dB of 200 / 500, no unlocked point); 450 MHz grouped sweep 139 -> 66 ms.
- L5 software for map 2.3 written (`[ad9226] channels`, `pl_channel_check.py`); 1138 tests pass, 1143 in a scratch copy with R3's uncommitted model and register map. Not run on the board.
- R3 merged to main (7af40de); `test_channels.py` runs on its model, stand-in removed; 1143 tests pass. Main's `build/fpga/` holds the 2.3 bitstream. Board check open.
- Board (user, 2026-12-05): step 5 passes (map 2.3, 4 channels): channels within 0.01 dB, 4001 points 1010 -> 544 ms, 4 MHz span 102 -> 56 ms, no spurs or unlocked points. A 50-sweep repeat shows the +1.2 dB at 450 MHz was scatter (all strong points within 0.25 dB).
- Python time per point: per-point loops replaced by array operations (`core/sweep.py`, `offload_sweep.py`), grouping kept between sweeps; same results on the PC, 1149 tests pass. Not run on the board.
- Board (user, 2026-12-05): Python about 9 to 11 us per point (before 73 to 85); grouped 100 MHz / 401 points 47 -> 20 ms, 4001 points 542 -> 235 ms. Then fixed: an equal but new point list was compared field by field at every sweep (seen in part 2 of the run).

## 2026-12-06 L6 started: FFT planner
- `sw/sadiy_ebaz/fft_plan.py` with tests against `dspref.fft_mode_ref`; not used by the sweep yet. 1165 tests pass.
- `test_ramp_test.py`: the fill test takes the smaller of table and result depth (map 2.4 has a result memory of 16384).
- RTL's map 2.4 is built, not on main yet. Planned figures and the fall back for coarse spacing: `docs/vbw-tasks-L.md` L6.

## 2026-12-06 L6 in the sweep (map 2.4), model only
- `[ad9226] fft` (default false), `sweepd` set "fft", GUI "FFT for narrow steps"; used up to 100 kHz point spacing, else
  the swept mode. Check script `sw/tools/pl_fft_check.py`. Not run on the board.
- Constants shared by both modes moved to `sadiy_ebaz/ifconst.py`.

## 2026-12-27 `pl_fft_check.py`: skirt, images and spurs apart
- `sw/tools/fft_responses.py` sorts the points that read much higher with the FFT than swept: skirt (below the Hann window's envelope), image (gone with the LO on the other side and a signal found where it comes from), spur (still there with the other LO side), not assigned (with the reason). All but the skirt are listed.
- The LO flip alone does not prove an image: everything that depends on the LO moves too. Hence the second test, two short swept sweeps at the image frequency 2 LO - f, with the LO of the setting that showed it.
- `pl_channel_check.py` does not have the problem: both of its sweeps use the same filter and the same LO settings (test on the model). Unchanged.
- Model tests only (`test_fft_responses.py`), not run on the board.
