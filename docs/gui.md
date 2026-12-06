# Spectrum analyzer GUI

Steps to start the server and the GUI: [how-to-start.md](how-to-start.md).

```
pip install -e .[ui]                      # PyQtGraph + PyQt5 (pyzmq is a core dependency)
python -m sadiy.ui.sa_gui --sim           # start simulated hardware here and connect to it
python -m sadiy.ui.sa_gui --host <ebaz-ip> --connect   # view a sweepd running on the EBAZ4205
sadiy-gui --sim                           # same, after `pip install -e .`
```

On aarch64 (Raspberry Pi) PyPI has no PyQt5 wheel and pip would try to build it from source. Install `python3-pyqt5` (or `python3-pyqt6`, the GUI runs on Qt5 and Qt6) plus `python3-pyqtgraph python3-zmq python3-numpy` with apt, create the venv with `--system-site-packages` and run `pip install -e . --no-deps` (see the README quick start).

The GUI is a client of `sweepd` (ZeroMQ, see `architecture.md`). It never touches SPI / GPIO. Closing it also stops a simulator it started.

## Spectrum tab

Black display, 10 x 10 graticule, yellow trace A, blue stored trace B, red markers. Info line above the display (reference level, attenuation, RBW, scale, points, sweep time), start / center-span / stop under it, marker readout at the bottom. Controls on the right:

| Group | What |
|---|---|
| Frequency | center, span, start, stop in MHz; Full span, Span ÷2, Span ×2. Entries are clamped to the limits sweepd reports (30 to 480 MHz by default); center is clamped given the span, as on a bench analyzer |
| Amplitude | reference level and dB/div (display only), attenuator Auto or manual in 0.5 dB steps (sent to sweepd), Auto scale fits level and scale to the trace |
| Sweep | Run, Stop, Single; points; averages (per point, in sweepd); **VBW** (video bandwidth, off or a value: EBAZ4205 with the AD9226 only, see below); "Points = 2·span/RBW"; **Image reject (2 sweeps)**; **FFT for narrow steps** with its **FFT RBW** (EBAZ4205, see below) |
| Trace | Clear/Write, Max hold, Min hold, Average, View (freeze), Blank; Clear; Store B and Show B |
| Marker | M1, M2 with delta; Peak, Next (next lower peak), Pk ← / Pk →; M→Center, M→Ref; Track peak. Click the display to put M1, Shift+click for M2 |

A marker keeps its frequency when the span changes and disappears when it leaves the screen.

**Small screens.** Every tab fits a window of about 600 px height; the Advanced tab, the longest, scrolls when the window is lower than its content (on a 1080 px display the window used to be forced to 1194 px).

**VBW.** On the EBAZ4205 with the AD9226 each point is the sum of `N` outputs of the IF filter. With VBW *off*, `N` is the Averages setting. With a value, `N = ceil(0.443 * fs / (R * VBW))`, limited to 1..4095, where `R` is the CIC decimation in use (from the point spacing while `cic_r = "auto"`), and Averages is not used. The line under the control shows what the last sweep did: effective VBW, `N`, time per point `(skip + N) * R / fs`, sampling time per sweep (with parallel down-converter channels, `[ad9226] channels`, several points are sampled at once), and a note when `N` hit a limit. The 0.443 rule is approximate. VBW changes the noise on the trace, not the noise floor's mean level or the resolution bandwidth. Long sweeps: `sweepd` answers commands only between sweeps, so Stop and other changes wait for the sweep to end (a warning is logged above 5 s per sweep), and the GUI may report no reply although the command arrives. With other sources (simulator, virtual spectrum, ramp) VBW has no effect.

**FFT for narrow steps.** On the EBAZ4205 with the AD9226 and a bitstream of register map 2.4 or later (setting `[ad9226] fft`, off by default). With a point spacing of 100 kHz or less the PL takes a block of frequency bins at every LO setting (+- 1.5 MHz around the IF) instead of one point per measurement, and each point shows the strongest bin within half a spacing. Wider spacing, another detector or an older bitstream sweep as before; the line under VBW says which was used (`FFT 512, RBW ...`). **FFT RBW** (`[ad9226] fft_rbw_hz`) sets the resolution bandwidth of this mode only: 141, 70, 35, 18, 8.8 or 4.4 kHz (frames of 128 to 4096), or Auto: about the point spacing, not below 35 kHz (a number in `[ad9226] cic_r` asks for its width instead). Narrower shows more detail and takes longer; where the point spacing is wider than the bins, each point still shows the strongest bin near it. Averages and VBW count FFT frames, and the level of a signal between two bins is corrected for the Hann window's dip of up to 1.4 dB (this raises the noise floor by about 0.6 dB at the narrowest RBW). The filter droop is corrected; the level against the IF is otherwise not calibrated. An image of a strong signal is shown at the wrong frequency, as with several points per LO setting (below). Runs on the board (2026-12-06, 2 to 2.5 times faster than swept); check: `zynq-ebaz/sw/tools/pl_fft_check.py`.

**Several points per LO setting.** On the EBAZ4205 with the AD9226 and a bitstream of register map 2.1 or later, points closer together than the window share one LO setting: the LO sits at the centre of the group, the PL's NCO follows the points within the IF +- `[ad9226] group_window_hz` (default 1.5 MHz, 0 = off), and only the first point of a group waits for the synthesiser. Narrow-step sweeps get faster; a step wider than the window changes nothing. The log says how many points share a setting. Levels are not corrected for the chain's response against the IF, and an image of a strong signal does not sit at a fixed distance inside a group. There is no GUI control. Checked on the board at 100 MHz (2026-12-05): within 0.13 dB of one LO setting per point, sweeps 2.4 to 5 times faster (`zynq-ebaz/sw/tools/pl_group_check.py`, numbers in `zynq-ebaz/docs/ebaz-pl-measurements.md`).

**Saved settings (Settings menu).** The GUI remembers what you set. The settings are the frequencies, points, averages, VBW, attenuation (and Auto), image reject, reference level, dB/div and the trace mode; as `default.json` in the settings folder the GUI also keeps the host, ports and ssh login of the connection. The folder is `$SADIY_CONFIG_DIR`, else `$XDG_CONFIG_HOME/sadiy`, else `~/.config/sadiy` (the menu item *Show settings folder* names it). It is per PC and not in the repository.
- **At the start** the GUI loads `default.json` (the first time there is none: the settings as delivered). A host or port given on the command line wins over the saved connection. When you connect the first time, the saved settings are sent to `sweepd` (it was told what it measures); a later reconnect adopts what `sweepd` has, as before. On a first start nothing is sent.
- **At exit** `default.json` is written. *Save as default* does it at once. While the GUI is connected to the simulator it started, the saved host stays.
- **Save as...** stores the setup under a name (letters, digits, space and `_ . - + ( )`) in `settings/<name>.json` of the folder; **Load** lists the saved names and applies one to the controls and, when connected, to `sweepd`; **Delete** removes one after asking. Named settings hold the measurement setup only, so loading one never changes the host.
- **Restore settings as delivered** takes the values of `config/default.json` of the repository (never written by the program; the built-in values are the fallback), applies them and makes them the next start's `default.json`. Named settings stay.
- Values that are not usable (a frequency outside the range, 5000 points, an unknown trace mode) are clamped or replaced and named in the status bar; a damaged `default.json` is reported in the device log and the as-delivered values are used. Files are JSON, written whole or not at all (`ui/settings_core.py` has the layout).

**Flagged points.** `sweepd` marks points it does not trust (see "Per-point handling" in `architecture.md`). Points read without PLL lock, and points in overload (on the EBAZ4205: the ADC's over-range or `[ad9226] max_dbm`), get a red × on the trace. In Max hold, Min hold and Average a point stays marked if it was bad in any sweep since the trace was cleared. The marker readout names every flag of its point in brackets: `[unlocked]`, `[overload]`, `[at floor]` (only an upper bound) or `[outlier rejected]`. A `sweepd` that sends no flags (older version) simply shows none.

The status bar warns when the step is larger than RBW/2 (narrow signals read low, see "Points versus RBW" in `architecture.md`). With the default 401 points over 30 to 480 MHz it shows up at once. Use "Points = 2·span/RBW" or a narrower span.

## Pins tab

**Board.** The tab draws the EBAZ4205 (connectors DATA3, DATA2, DATA1; pin ids like `DATA3.14`). The BeagleBone Black was removed from the GUI on 2026-12-02 (user decision): there is no platform selector and no `--platform` option. If the `sweepd` it connects to runs on another platform, the GUI says so once and bench mode is refused.

For wiring tests on the EBAZ4205. Everything goes through `sweepd`, so it works from a PC against a remote board. With `--sim` it drives a fake board; the top of the tab says SIMULATED.

### Using it on the EBAZ4205

Status: **the Pins tab works on the real EBAZ4205 only with `sweepd --platform ebaz --bench-only`** (Linux owns the pins: PS GPIO, `/dev/spidev0.0`, `/dev/i2c-0`; run on the board 2026-11-16 with the old attenuator wiring: ADF4351 frequency setting, PE4302 attenuation and ADC readings worked; bench mode and the attenuator through the PCF8574 are reported working in the README status of 2026-12-05). While `sweepd --platform ebaz` sweeps through the PL engine there is no bench mode, because the engine owns the pins: wiring tests and sweeping are two separate runs of `sweepd`. On the board (as root, `. ~/sadiy/env.sh` first):

```
sudo env PYTHONPATH=$PYTHONPATH python3 -m sadiy.server.sweepd --platform ebaz --bench-only      # on the board
python -m sadiy.ui.sa_gui --host <ebaz-ip> --connect                                                  # on the PC
```

Without the board:

```
python -m sadiy.ui.sa_gui --sim                                  # the EBAZ board drawing against a simulated sweepd (try the whole tab)
python -m sadiy.server.sweepd --sim --platform ebaz &            # the same without a GUI, then
python -m sadiy.ui.sa_gui --host 127.0.0.1 --connect
python tools/bringup.py --platform ebaz gpio-map                 # DATA3 pin, EMIO number and Linux GPIO number of every net
```

Other scripts that run on the board: `zynq-ebaz/sw/tools/ebaz_s4_readonly.sh` and `ebaz_s4_readback.sh` (EMIO and pad levels), and the checklist in `zynq-ebaz/docs/ebaz-bringup.md`. Deployment to the board: `zynq-ebaz/sw/deploy/README.md`. The EBAZ's address is the one on its Ethernet port.

What is particular to the EBAZ4205, all visible in the tab:

- A **View** selector (EBAZ4205 only) switches the left part between the **Adapter board** (default: the picture `zynq-ebaz/docs/pinmap-adapter.svg` made by `rtl/scripts/gen_pinmap.py`: the board's parts and its connectors with the signals, FPGA ball and bank for each; re-read from the file at each start of the GUI; drawn on the window's own colours, not on a white page: the file's white background is left out and its plain text takes the window's text colour; pins are clickable here too: a click on a circle or label selects the pin, as in the connectors view, the selected one gets a red frame, and the regions are read from the picture itself, so a regenerated picture keeps working) and the **Connectors** drawing described next, where pins are clicked. Power and ground pins and NC have no region there; choose those in the connectors view. Without the file (a GUI started away from the checkout) the connectors drawing is shown and the selector is hidden. Qt's SVG module is not needed: without it (a PyQt6 on Raspberry Pi OS has none unless `python3-pyqt6.qtsvg` is installed) the same picture is painted by hand from the shapes in the file (`bench_core.adapter_shapes`), looking almost the same. The BeagleBone has no such picture.
- The drawing shows DATA3 (the signals of the adapter's short connector and the spare GPIO), DATA2 (AD9226, shown only) and DATA1 (no signal: the carrier's HDMI terminations; shown only); pins without a net can not be driven here with lines to the PCF8574 and the ADF4351. There is no AIN0 and no on-chip ADC, so the Raw access page has no ADC box.
- No pin mux: SPI (DATA3.11, DATA3.5, .6) and I2C (DATA3.9, DATA3.7) are wired to the PS in the bitstream, so they can not be driven as GPIO and **Back to bus** is not needed. SYN_CE (DATA3.19) and lock detect (DATA3.8, read only) are EMIO GPIO and work as on the BBB. The former PE4302 pins DATA3.14, .13, .15, .18, .17 and .20 are spare EMIO GPIO.
- Pin ids are `DATA<n>.<pin>`; the pin page shows the FPGA ball in the name, `GPIO: EMIO n (Linux line 54 + n)` and the adapter pin it goes to.
- **Expert** unlocks only the six spare EMIO pins DATA3.14, .13, .15, .18, .17 and .20 (do not drive them while old attenuator wires are still connected). Every other connector pin without a net is display-only.

**Enter bench mode** takes over the pins, after asking to stop a running sweep. All lines start safe: PE4302 at 31.5 dB, RF outputs off. **Leave bench mode** returns to the safe state, and so do disconnecting, closing the window, a hardware error, or 5 s without contact with the GUI. Press Run afterwards to sweep again; Run is refused while bench mode is on.

**The board** is coloured by function. Dots show live levels (yellow = 1, dark = 0, grey = not known, for example a pin on its SPI bus). Click a pin or a board row to select it.

**Pin page:** net, board pin, GPIO (EMIO number and Linux line), notes, and Drive 0 / Drive 1 / Input / Read / Back to bus.

| Pin | What you can do |
|---|---|
| Wired to a board input | drive, after a confirm the first time per pin |
| Lock detect, ADC inputs | read only |
| Free GPIO (EBAZ: the six spare EMIO pins DATA3.13, .14, .15, .17, .18 and .20) | locked until **Expert** is ticked |
| Spare PL IOs without a net, power, ground, NC | nothing, display only |

On the BBB, SPI and I2C pins can be driven as GPIO for a wiring check where the image has `config-pin`; otherwise (and always on the EBAZ4205) they stay on their bus and the request is refused (check them with hardware SPI frames and an I2C read instead). This switches their mux with `config-pin`, and they return to the bus when a raw command needs them or with **Back to bus**.

**Raw access page:**

- **ADF4351:** send any 32-bit word in hex, one of R5..R0, or all six in order. The boxes check each word's address bits. `python tools/bringup.py pll --mhz <f>` prints the six words for a frequency; compare them with ADI's software before the first RF test. A word that enables an RF output is refused. To turn one on: send the registers, wait for LD = 1, tick the output, press Apply.
- **PE4302 (through the PCF8574):** set a dB value or V1..V6. The expander's address is searched when bench mode opens (`[attenuator] pcf8574_address = "auto"`: 0x25, 0x23, 0x26, 0x27, then the PCF8574A's 0x3D, 0x3B, 0x3E, 0x3F); the box title shows the one found. The driver writes the port in one I2C transaction (two bytes where stages switch both in and out: new stages in first) and the page shows the bytes and the lines that changed. **Raw: one byte (wiring test)** writes exactly the ticked levels in one byte; the attenuation can dip during the change. The port is read back after each write: if a pin does not follow, a warning names the lines (each V line needs a 2.2 kohm pull-up to 3.3 V; check the level shifter too). The attenuator is not available while an I2C pin is driven as GPIO.
- There is no ADC box: the EBAZ4205 has no ADC in bench mode (the BeagleBone's AIN0 box left with the BBB).

**Patterns page:** walking one or zero, square wave on one pin, binary counter, PE4302 stage by stage (one out: never below 15.5 dB; one in: goes down to 0.5 dB), repeated ADF4351 frame. The signals ATT_V1..V6 in the pin list are the PCF8574's outputs: each step that changes them is one I2C write, and they cannot be mixed with I2C pins driven as GPIO. A logic analyzer sees them on the PCF8574's pins or the PE4302 header.

- The preview updates as you change things and warns when the pattern takes the attenuator low. Keep RF off the input then.
- **Run** once or in a loop, **Stop** at any time. Afterwards the lines go back to safe.
- **Export CSV** writes the line levels after each edge, to compare with a DSLogic capture. It gives edge order, not timing.
- **Rates:** Python on sysfs GPIO (BBB; the EBAZ numbers will differ and are not measured) manages roughly a few kHz at best, fewer steps/s when a step changes several lines. The figure in the preview is an estimate, not measured on a BBB. While running, the page shows the measured rate. Expect jitter: Linux is not real time here. A square wave's frequency is half the step rate. For the ADF4351 frame the step rate is the word rate, and the SPI clock itself is much faster.

**Tested only on the fake backend.** Unverified on a real BBB or EBAZ4205 (the EBAZ pin locations and EMIO numbers are still to be probed at the bench): the pin map, pin multiplexing and `config-pin` mode names, PE4302 weights and polarity, the PCF8574 (address, bus number, pull-ups, never run with a real one), SPI device number, and the rate estimates. See `bringup.md` stage 0.

## Synth tab

Sets the ADF4351 to a preset LO frequency or to your own, and shows what it was told. It uses bench mode (same switch as the Pins tab, so a running sweep is stopped after asking; leaving returns the board to the safe state). The buttons work only while bench mode is on. The frequency is the **LO** (the ADF4351 output), not the RF input: for the default 10.7 MHz IF with the LO above the signal, LO = RF + 10.7 MHz.

| Preset | LO | Why |
|---|---|---|
| 100 MHz CW (first light) | 100 MHz | the bring-up test frequency, integer-N (VCO 3.2 GHz / 32): the easiest lock to see |
| LO for a 100 MHz / 250 MHz signal | 110.7 / 260.7 MHz | where a sweep puts the LO for the two simulated tones; fractional-N, so it exercises FRAC / MOD |
| Sweep start / center / stop | 40.7 / 265.7 / 490.7 MHz | the LO over the full-span sweep (30 to 480 MHz RF), the stop is near the AD831's 500 MHz limit |
| Image check | 89.3 MHz | the LO on the other side of 100 MHz that image rejection uses |

The list follows what `sweepd` reports (RF range, IF, injection, PFD), so another IF in the config changes it; presets the ADF4351 or the mixer can not do are left out. Selecting one fills **Frequency** and **Output power** (-4, -1, +2, +5 dBm), which can be edited. The line below shows how the chip would make it (integer or fractional-N, INT, FRAC / MOD, VCO and divider) before anything is sent.

**Apply** does what the daemon's `bench_synth` does in one step: outputs off, write R5 to R0, wait up to 0.2 s for lock detect. The main output (RFOUTA) turns on only if **Turn the main output on after lock** is ticked (off by default) and the PLL locked; it asks for a confirm every time. An unlocked PLL leaves the output off and says so in the status bar and the device log. Above 500 MHz the output is refused, the PLL can still be programmed to look at it elsewhere. **RF off** always works. The first Apply per bench session also asks the usual SPI confirm.

**Readback.** The ADF4351 can not be read back on this wiring: the adapter leaves the MUX header pin unwired and R2 sets MUXOUT to three-state, so there is nothing to read it with (and the datasheet's MUXOUT options, which are not checked here, are for signals such as the R and N divider outputs, not for reading registers). So the readback is the words last written in this session, decoded the way the chip reads them (frequency = (INT + FRAC / MOD) x PFD / divider, prescaler, main and aux output and power), plus the live LD pin. It shows what the chip was told, not what it does: LD is the only measurement. Raw words from the Pins tab show up too. The same line is in the **status bar** on every tab, for example `LO 110.700000 MHz   LD 1   RF main -4 dBm`. Outside bench mode it asks `sweepd` for its status about every 1.5 s (5 s when it does not answer) and shows the LO of the last point tuned while sweeping: `LO 150.700 MHz (sweeping)   LD 1`. Nothing is shown when not connected, or `LO not programmed` right after entering bench mode (only the outputs-off R4 was written).

**Tested only on the fake backend**, like the Pins tab: the register words themselves are unverified against ADI's software (see `CLAUDE.md`, "Not done yet"). First light with this tab replaces sending the six words by hand: compare the words in the readback with ADI's software, then apply "100 MHz CW".

## Advanced tab

- **Connection**: host and the two ports. On connect the GUI reads sweepd's settings and limits and adopts them (so it shows what a remote BBB is doing). Commands that sweepd rejects show its error in the status bar.
- **Start / Stop sweep on board** (EBAZ4205, over ssh): **Start** logs in to the *sweepd host* as the **ssh login** (default `petalinux`, saved with the connection), starts `~/sadiy/sweep.sh` there (which runs `fpga.sh`, so it loads the bitstream if needed) and connects; it waits about 70 s for `sweepd` to answer and asks the board now and then whether `sweep.sh` is still there, so a failed start shows its last line, with the rest in the Device log. If a `sweepd` (also one in bench mode) runs already, nothing is started and the GUI just connects. **Stop** runs `~/sadiy/stop.sh` and disconnects. The sweep is started detached: it keeps running when the GUI closes, and its output is in `~/sadiy/sweep.log` on the board.
  - **One-time setup on the PC:** the login is by ssh key only, so run `ssh-copy-id petalinux@<ebaz-ip>` once (first `ssh-keygen -t ed25519` if there is no key yet; a key with a passphrase needs `ssh-agent`). A reflashed rootfs needs it again.
  - **sudo password:** the GUI asks for it at the first Start or Stop, keeps it in memory until it closes (a refused one is forgotten) and passes it to `sudo -S` over ssh. It is never saved, logged or put on a command line. Nothing on the board is changed for this.
  - Pressed Stop while the bitstream was still loading, `stop.sh` finds no `sweepd` yet and it starts afterwards: press Stop again.
  - Tested against a fake board on the PC only (`tests/test_board_core.py`, `tests/test_board_gui.py`); not tried on the EBAZ4205.
- **Ramp self-test** (EBAZ4205 PL engine only): the button asks `sweepd` to run the engine's own test ramp and check the results against known values (no RF, no ADC, no synthesiser writes; criteria in `zynq-ebaz/docs/selftest.md`). `sweepd` answers commands between two sweeps, so the test starts when the sweep in progress ends (up to a few seconds), sweeping pauses for about a second and then goes on by itself; the engine keeps its pins and the sweep table is sent again. The line next to the button shows **PASS** (green) or **FAIL** (red) with the number of checks, and the box below lists every failed check (first wrong index, likely cause) or one line per sweep. Options: **Sweeps** (1 to 20 checked sweeps, each with another test base; a poison sweep comes first), **Wrap run** (a second run with N_AVG 1, base 0xFFF0), **Full memory** (4096 points). The button stays off, with the reason next to it, when `sweepd` has no such engine (`--sim`, `--bench-only`, BeagleBone); the GUI waits for the answer without freezing and a disconnect cancels it. `sweepd` also writes the verdict into the Device log (`self-test PASS` / `self-test FAIL`). The command is `selftest` (see `server/protocol.py`, `status.selftest_available`); the same test runs without the GUI as `~/sadiy/selftest.sh` (sweepd stopped).
- **Virtual spectrum** (EBAZ4205 PL engine, needs the module `sadiy_ebaz/virtual_spectrum.py` of the RTL lane): the button replaces the real sweep by one made inside the PL: its sample generator plays three tones, the IF path (NCO, mixer, CIC, power) steps over the points, and the normal chain shows the result as a spectrum with peaks at 100, 200 and 300 MHz of the displayed axis (-30, -45 and -60 dBm) on a noise floor of about -90 dBm, drifting slowly back and forth with new noise every sweep (sweeps are kept at least 0.1 s apart, so the drift takes a few seconds). It checks the whole chain from the table to the GUI without any RF around it; the label shows `VIRTUAL SPECTRUM, not RF` with the sweep number and the drift, and the status bar says so. While it runs every frame carries the expected trace (noise-free, before detector clipping, so it stays at the floor level where the measured trace shows the floor flag) and the display draws it as a dashed grey line under trace A: measured and expected must agree on the peaks. The button also waits for the sweep in progress and does not freeze the GUI. It is off while the self-test runs and refused in bench mode; a failed sweep or stopping `sweepd` switches it off and the real sweep (table uploaded again) takes over. `sweepd --platform ebaz --test-spectrum` starts in this mode. The command is `virtual` (`server/protocol.py`).
- **Device log**: what `sweepd` reports, plus the GUI's own notes (connecting, connection problems, and every warning that the status bar showed). Records come live from the daemon, and on connect the GUI also fetches what the daemon kept before, so the box is complete after a reconnect or a late start. Lines are coloured by level (red error, amber warning, grey debug). Controls: **Show** is the lowest level listed (Error, Warning, Info, Debug; the default is Info; changing it re-lists everything kept, up to 2000 lines), **Pause** stops adding lines but keeps them (they appear when unticked), **Clear**, **Save…** (all lines with the date, to `captures/` by default). While you are on another tab, the Advanced tab title and the status bar count unread warnings and errors, for example `Advanced (1 error, 2 warnings)`; the status-bar count jumps to the tab when clicked, and an error also shows in the status bar. A daemon restart shows as a marker line. Per-point and per-SPI-word detail (trace) never reaches the GUI: start `sweepd` with `-vv` and read it over ssh with `journalctl -u sweepd -f`. A `sweepd` without a log (older version) shows a note after a few tries.
- **Simulated hardware**: starts `python -m sadiy.server.sweepd --sim` as a separate process on this PC, bound to 127.0.0.1 on the ports above. Parameters: sweep period, input noise floor, simulated RBW, up to four test tones (frequency, level, on/off). They are applied when the simulator starts; stop and start it to change them. "Connect after start" connects automatically. The process output shows in the log box.
- **Analyzer**: RBW used for the display and the points rule (follows the simulated RBW when the simulator starts), frequency limits, peak threshold above the median, number of sweeps in Average mode, GUI poll interval.
- **Data**: save the trace as CSV (`freq_hz,level_dbm`), save a screenshot as PNG. Both default to `captures/`, which is git-ignored.

## Files

| File | Role |
|---|---|
| `ui/sa_gui.py` | Qt window (PyQtGraph display, controls, tabs) |
| `ui/sa_core.py` | axis, settings clamping, trace modes, peak search, markers, CSV: no Qt, unit-tested |
| `ui/board_core.py` | Start / Stop sweep on the board: the remote commands, the background ssh job, what its output means: no Qt, unit-tested |
| `ui/settings_core.py` | saved settings: layout of the JSON, checking and clamping, the settings folder, named settings, the as-delivered file `config/default.json`: no Qt, unit-tested |
| `ui/log_core.py` | the Device log's state: numbered, duplicate-free records, gap and restart detection, unread counters, levels: no Qt, unit-tested |
| `ui/bench_tab.py` | the Pins tab: board drawing and controls |
| `ui/synth_tab.py` | the Synth tab: presets, frequency and power, the readback (uses the Pins tab's bench session) |
| `ui/synth_core.py` | presets from sweepd's status, plan preview, readback texts: no Qt, unit-tested |
| `ui/bench_core.py` | bench session, the shapes of the adapter picture, confirm memory, input parsing, pattern preview, board layout and hit test (all take a `pinmap.PinMap`; they are generic, the GUI passes the EBAZ4205's): no Qt, unit-tested |
| `pinmap.py`, `pinmap_ebaz.py`, `platforms.py` | the pin maps (`pinmap.BBB`, `pinmap_ebaz.EBAZ`) and `platforms.get(name)`; the layout of the drawn board is part of the map |
| `ui/sweep_client.py` | ZeroMQ SUB (newest frame only, all log records, flags of the last frame) and REQ with short timeouts, `fetch_log` |
| `ui/sim_runner.py` | starts / stops `sweepd --sim`, writes the temporary TOML override, keeps the log |
| `tests/test_sa_gui_smoke.py`, `tests/test_bench_gui_smoke.py`, `tests/test_synth_gui_smoke.py`, `tests/test_platform_gui_smoke.py` | build the window offscreen, feed frames and flags, drive the Pins tab and the Device log, run the simulator end to end; skipped without PyQt5 / pyqtgraph |
| `tests/test_settings_core.py`, `tests/test_settings_gui.py` | the settings files and the Settings menu (offscreen, with a temporary folder) |
| `tests/test_log_core.py`, `tests/test_sweep_client_log.py` | log buffer logic; the client against real ZeroMQ sockets on localhost |

## Known limits

- There is no RBW command. In the simulator the RBW is fixed (`[sim] rbw_hz`); with the AD9226 it follows the point spacing (`[ad9226] cic_r`). The RBW box is only for the display and the points rule.
- Real signals are measured only on the EBAZ4205 with the AD9226 (`[platform] detector = "ad9226"`, the default; works on the board since 2026-12-05; `[ad9226] chain_gain_db` was measured at 100 MHz only). Otherwise the sources are the simulator, the Virtual spectrum and the ramp self-test; the BBB has no detector.
- Reference level and dB/div do not change the attenuator: auto-ranging keeps the sweep peak at a target level (`core/sweep.py`; on the EBAZ4205 `[ad9226] target_dbm`, 12 dBm at the ADC input; with the analog detector -15 dBm), same as before.
- A command with no answer blocks the window for up to 0.5 s (the REQ timeout). Sync after connecting uses 0.15 s tries.
- The low-IF image 21.4 MHz away shows up as a second copy of every signal (also in the simulator) unless **Image reject** is ticked: `sweepd` then sweeps twice with the LO above and below and keeps the lower reading, so a trace takes twice as long and the info line shows `IMG REJ`. Points below about 45 MHz can not be done that way and keep their image (flag `[image not suppressed]` at a marker; the daemon logs where suppression starts). Not verified on the real mixer.
- Peak search treats a rising plateau as a peak at its first point; harmless on real traces.
- The Device log keeps 2000 lines in the GUI and the daemon 500; older ones are gone. A fetch (on connect, after a gap) blocks the window for up to 0.15 s when the daemon is slow.
- Log lines of a simulator the GUI started also appear in the simulator's own process box under "Simulated hardware", because that box shows the child's stderr.
