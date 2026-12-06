# Architecture

## Process model

```
 sweepd (one process, real-time priority)          clients (any number, any host)
 +----------------------------------------+        +----------------------------+
 | SweepEngine, per point:                |  PUB   | sa_gui / cli_client        |
 |   tune -> settle -> lock detect ->     | -----> |  "sweep": dBm + flags      |
 |   n ADC reads -> median -> cal -> flags|        |  "log": errors, warnings   |
 | PE4302 (I2C) ADF4351 (SPI) ADC         |  REP   | plot, markers, hold,       |
 | log ring (last 500 records)            | <----- | Device log (Advanced tab)  |
 +----------------------------------------+        | set / run / stop / log     |
        |                                           +----------------------------+
        +--> stderr / journald: -v, -vv (trace) for ssh
```

- The GPIO / SPI control and the ADC reads run in `sweepd`, a separate process from any UI. This is the "secondary thread" requirement done with a process, because Python's GIL would otherwise couple plotting to SPI timing.
- On the BBB or the EBAZ4205 the viewer runs on another machine (`--host <board-ip>`). On the RPi it can run locally on the monitor. Same code every way.
- Frames are ZeroMQ parts on topic `sweep`: a JSON header, float32 dBm values and one flag byte per point (`server/protocol.py`). The flag part is optional and additive, so older readers ignore it and `VERSION` stays 1.
- Log records go out on the same PUB socket under topic `log`, one JSON part each (see Logging below).
- Commands (REQ/REP, JSON): `set` (start_hz, stop_hz, points, atten_db, auto_atten, averages), `run`, `stop`, `status`, `log` (the records sweepd kept, after a given number), and the `bench_*` commands (below; full list in `server/protocol.py`). `set` is rejected when the range lies outside `[rf] rf_min_hz .. rf_max_hz`, because the LO plan would fail below the ADF4351 minimum. `status` returns the settings, the running state, the `limits` (rf_min_hz, rf_max_hz, points_max), which the GUI adopts on connect, `last_error`, `log_seq` and `last_sweep` (the counts of the last sweep: unlocked, overload, at floor, outlier points).
- The GUI (`ui/sa_gui.py`, see `gui.md`) is one such client. It can also start `sweepd --sim` as a child process for development on a PC.

## Layering

`hal` (pins, buses) <- `drivers` (PE4302 through a PCF8574, ADF4351, on-chip ADC) <- `core` (sweep, cal, plan) <- `server` <- `ui`.
`pinmap.py` (the BBB map and the shared `NETS` table), `pinmap_ebaz.py` (EBAZ4205) and `platforms.py` (`get(name)`) sit beside them: plain data with no dependencies, read by `server`, `ui` and `tools/gen_diagrams.py`. `drivers/synth_ce.py` is the ADF4351 chip enable (see Bench mode). So does `logs.py` (levels, ring buffer, standard library only), used by `server` and `ui`.
Only `hal` touches the OS. Everything above runs against fakes and the simulator on a PC.
Inside `ui`, everything that is not drawing lives in `sa_core.py` and `log_core.py` (no Qt, unit-tested); `sa_gui.py` is the thin Qt layer, `sweep_client.py` the ZeroMQ side and `sim_runner.py` the simulator launcher.

## Per-point handling (`core/sweep.py`)

What only the board side can do, and what the GUI therefore never has to guess. This is the point loop of `core/sweep.py` as
it runs on the BBB and in the simulator; on the EBAZ4205 the PL engine does the per-point work (next section). Per point,
after `tune` and the settle time:

1. **Lock detect.** `SYN_LD` is read (a short wait, then one more tune, then give up). A point that never locks gets the flag *unlocked* and stays out of auto-ranging. Without a lock source the sweep is not gated, and `sweepd` says so once.
2. **Robust read.** The ADC drivers give the n samples (`read_samples`), and the point is their **median** (`[sweep] combine`: median, trimmed or mean; with fewer than 3 samples all are the mean). One I2C glitch or noisy conversion no longer moves the point. A sample more than `outlier_db` from the result flags the point *outlier rejected*.
3. **Rails.** A point at or above `[detector] max_dbm` is flagged *overload* (not trusted), at or below `floor_dbm` *at floor* (only an upper bound).

4. **Image rejection (optional, `image_reject`).** The low IF puts an image 21.4 MHz (2 IF) below every signal. With the option on, `run_rejecting()` sweeps twice, with the LO above and below the signal, and keeps the lower reading per point. A tone appears at the same place in both sweeps, its image moves from 2 IF below (high-side LO) to 2 IF above (low-side LO), so the image drops out; two tones exactly 2 IF apart are kept too. It takes twice as long. Points whose opposite LO is out of range (low-side LO below the ADF4351 minimum of 34.375 MHz, so RF below about 45.1 MHz; high-side LO above the AD831 limit of 500 MHz) keep their image and get the flag *image not suppressed*. If one side was unlocked, the other side's reading is used and flagged the same way. The simulator models both sides, so it shows the effect; the real mixer's behaviour with a low-side LO is **not verified**.

`SweepEngine.run()` returns the dBm values; `last_flags` and `last_stats` hold the flags and counts of that sweep. `sweepd` sends the flags with the frame, reports a lasting fault once and then at most every 10 s with the number of sweeps in between (and again when it is gone), and puts the counts in `status`. If a sweep raises (SPI, I2C or GPIO error), `sweepd` logs it, puts the attenuator to maximum and the RF outputs off, stops sweeping and stays up, so the GUI can read why and bench mode still works.

What stays in the GUI: trace modes, markers, peak search, smoothing, dB/div. They are stateful and reversible, and the GUI always gets the cleanest calibrated single sweep. The GUI marks the flagged points on the trace and names the flags at a marker. With an analog detector after the mixer (the BBB's plan) the RBW is the analog IF filter and can not be narrowed afterwards; on the EBAZ4205 the IF is digitized and the RBW is set in the PL.

## The PL sweep engine (EBAZ4205)

On the EBAZ4205 `SweepEngine` hands each sweep to the PL (`zynq-ebaz/sw/sadiy_ebaz/`, `offload.run_points`): Python
precomputes a table of ADF4351 words, attenuator settings and per-entry flags, uploads it, starts the engine and reads
the result words back; the PL writes the synthesizer and the PCF8574, waits for lock, and measures. Details:
`zynq-ebaz/docs/rtl-spec.md` (the engine) and `zynq-ebaz/rtl/regmap/regmap.md` (registers).

- **IF path:** AD9226 at 50 MS/s -> NCO and mixer at the 10.7 MHz IF -> 3-stage CIC (its width is the RBW, `[ad9226]
  cic_r`, `"auto"` = about the point spacing, 26 kHz to 3.3 MHz) -> I^2 + Q^2 summed over `N_AVG` outputs (the VBW).
  Python turns the sums into dBm at the ADC input (`full_scale_dbm`) and adds `chain_gain_db`.
- **Faster narrow-step sweeps:** several points per LO setting (the NCO steps inside +-1.5 MHz of the IF, `group_window_hz`),
  four down-converter channels in parallel (`channels`), and an FFT mode (`fft`, off by default) that takes a block of
  bins per LO setting.
- **Flags:** *unlocked* from the engine's lock wait (the first point of a group speaks for the group), *overload* from the
  ADC's over-range or saturation in the filter (`last_overrange`), and the auto-range levels of `[ad9226]`.
- **Versions:** the software checks the bitstream's register map version and refuses any other; software and bitstream
  move together (now map 2.5).

## Logging

- **Levels:** error, warning, info, debug, trace. Trace (every point, every SPI word) is for ssh only and never enters the ring or the network.
- **On the board:** `python -m sadiy.server.sweepd -v` (debug), `-vv` (trace), `-q` (warning), or `--log-level`, or `[log] level` in the config; the default is info. It goes to stderr; under systemd that is the journal (`journalctl -u sweepd -f` over ssh), the low-level channel.
- **Ring:** the last `[log] ring_lines` records (500), numbered, kept in the daemon; routine lines are dropped before warnings and errors. Identical records within `dedup_s` fold into one followed by "repeated N more times".
- **To clients:** every record from debug up is published live on topic `log`. The `log` command returns what the daemon kept after a sequence number, so a client fills in what it missed (on connect, or after a gap in the numbers). `boot` identifies one run of the daemon: after a restart the numbers start again and the GUI shows a marker line.
- **What gets logged:** start-up and mode, settings changes, run and stop, refused commands, sweep summaries and faults (see above), a failed sweep with its error, bench open and close, lease expiry, RF output changes, pattern runs, and every hardware error with its traceback (on stderr; the ring has the one-line form). Nothing is logged per point above trace, so logging cannot slow the sweep.
- **GUI:** the Device log in the Advanced tab (`gui.md`), with its own level box, and a count of unread warnings and errors on the tab and in the status bar. Terminal clients: `python -m sadiy.ui.cli_client --log-level warning`.

## Bench mode

Direct pin control for wiring tests on the BBB or the EBAZ4205 (`server/bench.py`, GUI side in `gui.md`). The platform (`--platform`, `[platform] name`, default ebaz since 2026-12-02) selects the pin map; `status` and `bench_open` return it, and a pin of the other board is refused. The EBAZ4205 has no pin mux (SPI and I2C are wired to the PS in the bitstream, no AIN0). On its hardware `--bench-only` uses `sadiy_ebaz/ps_backend.py` (Linux owns the pins; when bench mode opens it hands them back from the PL engine if needed), while `sweepd` without `--bench-only` sweeps through the PL engine, which owns the pins, so there is no bench mode next to a sweep there.

- **Where it runs:** inside `sweepd`, not in a separate daemon. `sweepd` must stay the only process that touches the hardware, and one process makes exclusivity with sweeping a plain check instead of a lock between daemons. `bench_*` commands are refused while a sweep runs and `run` is refused while bench mode is open. `sweepd --bench-only` runs it on the BBB before `build_hw_engine` exists; `--sim` gives it the fake backend.
- **Rules live in the daemon, not the GUI**, so every client gets them. What a pin may do comes from `pinmap.py`:

| Pins | Access |
|---|---|
| Wired to a board input: SYN_CLK / DATA / LE, SYN_CE, I2C_SCL / SDA | drive after `confirm: true`; without it the reply has `needs_confirm` |
| ATT_V1..V6 | not SBC pins: outputs of the PCF8574. Set them with `bench_atten`, or by name in a pattern (after a confirm) |
| SYN_LD, AIN0..6 | input-only |
| Other free GPIO | needs `expert: true` |
| Power, ground, eMMC, HDMI, reset, GNDA_ADC, VDD_ADC | display-only |

- **Attenuator:** `bench_atten` writes the PCF8574 (`drivers/pe4302.py`, `PE4302Pcf8574`) and reads the port back; a difference is reported as a warning (missing pull-up or short) and in `status` as `att_ok`. While an I2C pin is driven as GPIO the expander cannot be reached: attenuator commands are refused then, and the last value is written again when both pins are back on the bus.
- **RF outputs:** a raw R4 that enables an output is refused. Outputs turn on only through `bench_rf` or `bench_synth` (the Synth tab: plan, outputs off, R5..R0, wait for LD, then the output if asked, with its own confirm every time and never above the AD831's 500 MHz), after an R0 was sent in the session and LD reads high. While an output is on, raw SPI words other than an R4 that turns it off are refused, and so is using the SPI pins as GPIO.
- **Safe state:** PE4302 at maximum attenuation, outputs off, every other line an input or back on its bus. It is restored on `bench_close`, on any hardware error, on daemon exit and when the client's lease runs out (no bench command for `bench.lease_s`, 5 s by default), which covers a crashed GUI or a lost network. A pattern also returns its lines to safe when it ends.
- **Bus pins as GPIO:** where the image has `config-pin` (the Trixie image does not; the request is then refused), SPI and I2C pins change function with it, and go back when a bus command needs them or the mode closes. Clocking SPI lines by hand can latch junk into the ADF4351, so an outputs-off R4 is sent as soon as they are back on SPI.
- **Patterns** are built by `patterns.from_spec` from a JSON spec, by the GUI for the preview and CSV and by the daemon for the run, so the preview is what runs. The daemon sends steps in 10 ms slices between command polls, so stop always gets through. It does not catch up when it falls behind: it reports the measured rate. The rate limits in `hal/base.py` (about 3000 sysfs writes/s, 1000 SPI words/s) are estimates, not measured on a BBB.

## Frequency plan

- IF 10.7 MHz, high-side injection: LO = RF + 10.7 MHz. RF range about 25 to 489 MHz (ADF4351 minimum 34.375 MHz via /64, AD831 LO maximum 500 MHz).
- Low IF means an image 21.4 MHz above each RF (it shows 21.4 MHz lower on the sweep axis). The simulator reproduces this. The optional image rejection (two sweeps, see "Per-point handling") removes it above about 45 MHz. With several points per LO setting or the FFT mode (EBAZ4205) the image moves the other way inside one LO setting and shows at another frequency (`docs/gui.md`).
- The ADF4351 divider is always the lowest that keeps the VCO at or above 2200 MHz, so the VCO stays in 2200 to 4400 MHz. FRAC / MOD come from the best rational approximation with MOD <= 4095.

## Points versus RBW

The sweep samples the response of the IF filter, so the step must be no larger than about RBW / 2 or narrow signals read low. Example seen in the simulator: 401 points over 30 to 480 MHz (1.1 MHz step) with a 230 kHz RBW read a -30 dBm tone at -41.5 dBm. Rule: points >= 2 * span / RBW. A full 450 MHz span at 230 kHz RBW needs about 3900 points, which is the practical limit of `sweepd` (4001). Narrower spans are cheap. On the EBAZ4205 `cic_r = "auto"` keeps the RBW at about the point spacing, so this holds by itself between 26 kHz and 3.3 MHz spacing.

## Level plan (amp numbers are seller claims, measure them)

**Status 2026-12-06.** On the EBAZ4205 the IF is digitized and sweeps work on the board: one 30 MHz low-pass and a fixed attenuator in front of an AD9226 module (level plan, anti-alias analysis and open points: `zynq-ebaz/docs/adc-module.md`). The gain from the RF input to the ADC input is +8 dB, measured at 100 MHz only. Full scale is 24 dBm at the module input. The noise floor at 26 kHz RBW is about -76.5 dBm at the RF input (register map 2.5; FFT mode about the same, lower with a narrower FFT RBW). This path has its own flag and auto-range levels (`[ad9226] floor_dbm`, `max_dbm`, `target_dbm`, at the ADC input), not checked on the board.

The figures below describe the original analog chain with a detector after the mixer. The AD8318 module is dead and no replacement is bought; the BBB has no detector.

- Net gain input to detector at 0 dB attenuation about 22 dB (amp 31, PE4302 1.5, IF filter 6, LPF about 1.5). Detector window -58 to -1 dBm maps to about -80 to -23 dBm at the input.
- The amp compresses at about -19.5 dBm at the input with 0 dB attenuation. Auto-ranging aims the sweep peak at -15 dBm at the detector (`core/sweep.py: next_atten_db`). Check that this keeps the amp and the AD831 below compression, and lower the target if not.
- Thermal floor in a 230 kHz RBW is about -117 dBm with the claimed amp noise figure. The detector floor (about -80 dBm) limits sensitivity until the IF gain stage is added.

## Decisions

| Decision | Why |
|---|---|
| Process, not thread, for acquisition | GIL; also gives remote viewing from the board for free |
| ZeroMQ PUB/SUB + REQ/REP | simple, multi-client, works across hosts |
| Precompute all sweep points and PLL words | keeps the inner loop to tune, settle, read |
| Median of the reads, lock gating and per-point flags on the board | only the board sees lock detect and the raw samples; the GUI keeps the reversible, stateful processing |
| Per-point work in the PL on the EBAZ4205 (table in, result words out) | the AD9226's 50 MS/s can only be filtered in the PL; SPI, lock wait and sampling keep exact timing there, and Python only plans the table and converts whole sweeps |
| Image rejection as two sweeps, lower reading kept, off by default | the ghost can not be told from a signal in one sweep; the cost is twice the sweep time and it needs a low-side LO, so it is a switch |
| Flags as an optional fourth frame part, not a new protocol version | older GUIs and the terminal client keep working |
| Log as a second PUB topic plus a `log` command, with a numbered ring | live and cheap, and a late or lossy client can still fill in what it missed |
| Per-sweep and per-fault log lines throttled, per-point lines only at trace | a fault that recurs on every point must not flood the ring, the network or the sweep time |
| No PRU for now | see "Time per point and the PRUs" below |
| PE4302 behind a PCF8574 on I2C (2026-11-25, user decision), make-before-break byte order, safe default | the module has no serial interface; the expander replaces six SBC lines with the I2C bus. All six lines change in one byte; where stages switch both in and out, the first byte of the transaction adds the new ones, so no step is less attenuating than min(old, new). The module has 10 kohm pull-downs, against which neither the PCF8574's weak high nor a level shifter's 10 kohm pull-up is enough, so 2.2 kohm pull-ups are required; they also give 31.5 dB from power-up. P3 is the backlight of the LCD adapter board the expander sits on |
| GUI as a client with its own simulator launcher | the same GUI runs on a PC against the simulator, on the RPi locally and on a PC against the BBB; sim parameters go through a temporary TOML override (`[sim]` section), so `sweepd` has no GUI-specific code |
| ADS1115 removed (2026-11-25, user decision) | the detector of the next chain is the AD9226 on the EBAZ4205's PL. The BBB keeps only its on-chip AIN0 (through a 0.751 divider, 1.8 V maximum), read in bench mode or with `[adc] kind = "bbb_iio"`; the EBAZ4205 has no ADC in bench mode. This replaces the earlier decision of one external ADC on every platform |
| Bench mode inside `sweepd` | one owner of the hardware; exclusivity with sweeping without any locking |
| One pin map source per platform (`pinmap.py` with the `NETS` table, `pinmap_ebaz.py`) | netlist, diagrams, daemon rules and the clickable board can not disagree; the EBAZ balls are checked against `zynq-ebaz/rtl/vivado/pins.toml` by a test |
| ADF4351 CE is Linux's, not part of a sweep (`SynthCe`) | it is set once before the registers are written; low powers the chip down and loses the registers, so the driver flags `needs_reprogram`. On the EBAZ4205 CE goes through the PL pin mux (register map 1.1): while the engine owns the pins (`STATUS.pin_owner_act`) it drives CE (`ADF_PINS.ce`) and Linux writes are remembered but ignored |
| Python first, native later | only if the measured per-point time says so (`native/`) |
| Simulator in the repo | whole stack testable without the hardware |

## Time per point and the PRUs (BBB)

On the EBAZ4205 the times are measured: `zynq-ebaz/docs/ebaz-pl-measurements.md`. For the BBB: estimates from the code and `config/default.toml`, **not measured on a BBB**; measure them once `build_hw_engine` runs (the per-point split: tune, settle, ADC, CPU idle).

- The ADC path would be AIN0 through IIO (the only ADC the BBB has left; its read time is unmeasured, and there is no detector). On the EBAZ4205 the PL does the per-point work and the ADC is the AD9226.
- An attenuator change is one I2C transaction of one or two bytes, about 0.3 ms at 100 kHz. It happens between sweeps (auto-ranging), not per point.
- AIN0 has 12 bits over 1.8 V (about 0.44 mV, about 0.024 dB through the divider at 24.5 mV/dB). Check with the standard deviation of 100 reads at a fixed frequency how many reads per point are worth it.
- The floor under any ADC is PLL lock plus the detector's RC (1 kohm, 100 nF: about 0.1 ms, so about 0.6 ms to settle to 0.1 dB after a 40 dB step), so about 1 ms per point.
- The CPU is idle most of the time in this loop and the numpy work per sweep is below a millisecond, so neither the filtering above nor the frame size (16 kB for 4001 points) loads the BBB.
- **PRUs.** They would remove syscall overhead and jitter (about 0.3 to 0.5 ms per point), only worth it with a fast ADC. They have no SPI, I2C or ADC peripheral, no FPU and 8 kB of program memory. The ADF4351 SPI (P9.17, 18, 22) and I2C2 (P9.19, 20) are not PRU pins, and the adapter board is made, so a PRU could only bit-bang them as GPIO. So: no PRU. The order of measures is the on-chip ADC through the IIO buffer, then the `native/` extension, and a PRU sweep sequencer only after a board respin with SPI on PRU pins and a fast ADC. Zero-span (time-domain) mode would be the other use; the IIO buffer covers it without a PRU. The PRU pin names for P9 are from memory: verify before a respin.
