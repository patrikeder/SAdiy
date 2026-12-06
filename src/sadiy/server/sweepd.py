"""Sweep daemon: runs sweeps, publishes frames over ZeroMQ, accepts commands.

Run on a PC with the simulated chain:   python -m sadiy.server.sweepd --sim
It is a separate process from any UI, so plotting can never stall the SPI / GPIO timing.
"""
from __future__ import annotations

import argparse
import dataclasses
import importlib
import json
import logging
import os
import signal
import sys
import time
from typing import Optional

from .. import config as config_mod
from .. import buildinfo, logs, platforms
from ..core.cal import Cal
from ..core.detector import Detector
from ..core.freqplan import build_opposite_sweep, build_sweep
from ..core.sweep import SweepEngine, next_atten_db
from . import protocol
from .bench import Bench, fake_backend, linux_backend

log = logging.getLogger("sadiy.server.sweepd")      # not __name__: that is __main__ under python -m
SLOW_SWEEP_S = 5.0          # above this a sweep is reported as slow (commands wait for its end)

SETTABLE = ("start_hz", "stop_hz", "points", "atten_db", "auto_atten", "averages", "image_reject", "vbw_hz", "fft",
            "fft_rbw_hz")


def build_sim_engine(cfg: dict) -> SweepEngine:
    from ..sim import SimAdc, SimAtten, SimChain, SimSynth

    det = Detector.from_config(cfg["detector"])
    sim = cfg.get("sim", {})                     # optional [sim] section, see config/default.toml
    chain = SimChain(
        det,
        tones=[(float(f), float(p)) for f, p in sim.get("tones", ((100e6, -30.0), (250e6, -45.0)))],
        if_hz=cfg["rf"]["if_hz"],
        rbw_hz=float(sim.get("rbw_hz", 230e3)),
        gain_db=cfg["cal"]["default_gain_db"],
        noise_dbm_in=float(sim.get("noise_dbm_in", -100.0)),
    )
    sw = cfg["sweep"]
    return SweepEngine(
        SimSynth(chain, sim.get("unlock_ranges_hz", ())),
        SimAtten(chain),
        SimAdc(chain),
        det,
        Cal(default_gain_db=cfg["cal"]["default_gain_db"]),
        averages=sw["averages"],
        settle_s=0.0,
        sleep=lambda s: None,
        combine_method=sw.get("combine", "median"),
        outlier_db=float(sw.get("outlier_db", 3.0)),
        lock_retries=int(sw.get("lock_retries", 2)),
    )


def build_hw_engine(cfg: dict) -> SweepEngine:
    """Real hardware. `[platform] name` picks the platform: "bbb" (not wired yet) or a plugin module
    `sadiy_ebaz.platforms.<name>` (`-` becomes `_`) with a `build_engine(cfg)` function."""
    name = cfg.get("platform", {}).get("name", platforms.DEFAULT)
    if name == "bbb":
        raise NotImplementedError(
            "Hardware wiring is not implemented yet: needs Adf4351.registers() and the pin map "
            "(src/sadiy/pinmap.py). Use --sim until then."
        )
    return _platform_module(name).build_engine(cfg)


def _platform_module(name: str):
    module = f"sadiy_ebaz.platforms.{name.replace('-', '_')}"
    try:
        return importlib.import_module(module)
    except ModuleNotFoundError as exc:
        if exc.name not in (module, "sadiy_ebaz", "sadiy_ebaz.platforms"):
            raise
        raise RuntimeError(f"unknown platform {name!r}: expected a module {module} "
                           f"(is zynq-ebaz/sw on PYTHONPATH?)") from exc


def hardware_backend(cfg: dict, pm):
    """The bench backend of the real board: Linux on the BBB, the PS path of `sadiy_ebaz` on the EBAZ4205."""
    if pm.name == "bbb":
        return linux_backend(cfg)
    return _platform_module(pm.name).build_bench_backend(cfg)


class Sweepd:
    def __init__(self, cfg: dict, engine: Optional[SweepEngine], bench: Optional[Bench] = None,
                 ring: Optional[logs.RingLog] = None) -> None:
        self.cfg = cfg
        self.ring = ring            # what the `log` command serves; None: no records kept
        self.last_error = ""
        self.warn_every_s = 10.0    # a recurring sweep warning is repeated at most this often
        self._warned: dict = {}     # key -> [time of the last warning, sweeps since]
        self._lock_note = False
        self._announce = True       # the next sweep is logged at INFO (first after run or a settings change)
        self.engine = engine        # None: no sweep hardware yet, the daemon only offers bench mode
        self.bench = bench
        self.platform = platforms.from_config(cfg).name       # reported when there is no bench
        self.settings = {
            "start_hz": cfg["rf"]["rf_min_hz"],
            "stop_hz": cfg["rf"]["rf_max_hz"],
            "points": cfg["sweep"]["points"],
            "atten_db": 10.0,
            "auto_atten": True,
            "averages": cfg["sweep"]["averages"],
            "image_reject": bool(cfg["sweep"].get("image_reject", False)),
            "vbw_hz": float(cfg.get("ad9226", {}).get("vbw_hz", 0.0)),
            "fft": bool(cfg.get("ad9226", {}).get("fft", False)),
            "fft_rbw_hz": float(cfg.get("ad9226", {}).get("fft_rbw_hz", 0.0)),
        }
        self.running = engine is not None
        self._virtual = None            # the virtual spectrum replacing the engine's offload while it is on
        self._real_offload = None
        self.min_period_s = 0.0         # sweeps are kept at least this far apart (virtual spectrum: 0.1 s)
        self.seq = 0
        self._points = None
        self._key = None

    def handle_raw(self, raw: bytes) -> dict:
        """One command as received. Always returns a reply: a REQ client would wait for ever otherwise."""
        try:
            cmd = json.loads(raw)
        except ValueError:
            log.warning("command is not JSON, ignored")
            return {"ok": False, "error": "command is not JSON"}
        if not isinstance(cmd, dict):
            log.warning("command is not a JSON object, ignored")
            return {"ok": False, "error": "command must be a JSON object"}
        try:
            return self.apply(cmd)
        except Exception as exc:        # a bug must not leave the client waiting or kill the daemon
            log.error("command %r failed: %s", cmd.get("cmd"), exc, exc_info=True)
            self.last_error = f"command {cmd.get('cmd')!r} failed: {exc}"
            return {"ok": False, "error": self.last_error}

    def apply(self, cmd: dict) -> dict:
        reply = self._apply(cmd)
        if not reply.get("ok") and not (reply.get("needs_confirm") or reply.get("sweep_running")):
            if not str(cmd.get("cmd", "")).startswith(protocol.BENCH_PREFIX):   # bench logs its own
                log.warning("command %r refused: %s", cmd.get("cmd"), reply.get("error"))
        return reply

    def _apply(self, cmd: dict) -> dict:
        name = cmd.get("cmd")
        if isinstance(name, str) and name.startswith(protocol.BENCH_PREFIX):
            return self._bench_command(cmd)
        if name == "set":
            new = dict(self.settings)
            new.update({k: cmd[k] for k in SETTABLE if k in cmd})
            new["image_reject"] = bool(new["image_reject"])
            new["fft"] = bool(new["fft"])
            try:
                new["vbw_hz"] = float(new["vbw_hz"])
            except (TypeError, ValueError):
                return {"ok": False, "error": "vbw_hz must be a number (0 = off)"}
            if not 0.0 <= new["vbw_hz"] < float("inf"):
                return {"ok": False, "error": "vbw_hz must be 0 (off) or a positive number of Hz"}
            try:
                new["fft_rbw_hz"] = float(new["fft_rbw_hz"])
            except (TypeError, ValueError):
                return {"ok": False, "error": "fft_rbw_hz must be a number (0 = automatic)"}
            if not 0.0 <= new["fft_rbw_hz"] < float("inf"):
                return {"ok": False, "error": "fft_rbw_hz must be 0 (automatic) or a positive number of Hz"}
            if not new["start_hz"] < new["stop_hz"]:
                return {"ok": False, "error": "start_hz must be below stop_hz"}
            if not 2 <= int(new["points"]) <= 4001:
                return {"ok": False, "error": "points must be 2..4001"}
            rf = self.cfg["rf"]    # outside this range the LO plan raises and would kill the daemon
            if new["start_hz"] < rf["rf_min_hz"] or new["stop_hz"] > rf["rf_max_hz"]:
                return {
                    "ok": False,
                    "error": f"range must be within {rf['rf_min_hz'] / 1e6:g}..{rf['rf_max_hz'] / 1e6:g} MHz",
                }
            changed = {k: v for k, v in new.items() if self.settings.get(k) != v}
            self.settings = new
            if changed:
                log.info("settings: %s", ", ".join(f"{k}={v:g}" if isinstance(v, float) else f"{k}={v}"
                                                   for k, v in changed.items()))
                if set(changed) & {"start_hz", "stop_hz", "points", "averages", "image_reject", "vbw_hz", "fft",
                                   "fft_rbw_hz"}:
                    self._announce = True
            return {"ok": True, "settings": self.settings}
        if name == "run":
            if self.bench_active:
                return {"ok": False, "error": "bench mode is active: leave it before sweeping"}
            if self.engine is None:
                return {"ok": False, "error": "this sweepd has no sweep hardware (--bench-only)"}
            if not self.running:
                log.info("sweep started")
            self.running = True
            self._announce = True
            return {"ok": True}
        if name == "stop":
            if self.running:
                log.info("sweep stopped by a client")
            self.running = False
            return {"ok": True}
        if name == "selftest":
            return self._selftest(cmd)
        if name == "virtual":
            return self._virtual_command(cmd)
        if name == "log":
            if self.ring is None:
                return {"ok": True, "entries": [], "last_seq": 0, "boot": ""}
            try:
                entries = self.ring.entries(int(cmd.get("since", 0)), logs.parse_level(cmd.get("level", "debug")),
                                            int(cmd["limit"]) if cmd.get("limit") else None)
            except (ValueError, TypeError) as exc:
                return {"ok": False, "error": f"bad log request: {exc}"}
            return {"ok": True, "entries": [e.to_dict() for e in entries], "last_seq": self.ring.last_seq,
                    "boot": self.ring.boot}
        if name == "status":
            rf = self.cfg["rf"]
            return {
                "ok": True,
                "running": self.running,
                "seq": self.seq,
                "settings": self.settings,
                "bench": {"active": self.bench_active},
                "platform": self.bench.pm.name if self.bench is not None else self.platform,
                "build": buildinfo.info(),
                "selftest_available": self._selftest_fn() is not None,
                "virtual": self.virtual_status(),
                "vbw": self.vbw_status(),
                "last_error": self.last_error,
                "last_sweep": dataclasses.asdict(self.engine.last_stats) if self.engine is not None else None,
                "log_seq": self.ring.last_seq if self.ring is not None else 0,
                "limits": {"rf_min_hz": rf["rf_min_hz"], "rf_max_hz": rf["rf_max_hz"], "points_max": 4001},
                "lo": {"if_hz": rf["if_hz"], "injection": rf["injection"], "pfd_hz": self.cfg["synth"]["pfd_hz"],
                       "mod_max": self.cfg["synth"]["mod_max"]},
                "synth": self.synth_readback(),
            }
        return {"ok": False, "error": f"unknown command {name!r}"}

    def _vbw_source(self):
        """The engine's offload when it can set a video bandwidth (the AD9226 detector), else None."""
        offload = getattr(self.engine, "offload", None)
        return offload if hasattr(offload, "vbw_hz") else None

    def vbw_status(self) -> dict:
        source = self._vbw_source()
        has_fft = bool(getattr(getattr(source, "offload", None), "has_fft", False))
        return {"available": source is not None, "fft_available": has_fft, "last": getattr(source, "last_vbw", None)}

    def _selftest_fn(self):
        """The engine's ramp self-test (the PL sweep engine only), or None."""
        offload = getattr(self.engine, "offload", None) if self.engine is not None else None
        return getattr(offload, "self_test", None)

    def _selftest(self, cmd: dict) -> dict:
        """Ramp self-test of the PL engine: pass/fail against known values, see zynq-ebaz/docs/selftest.md. Runs
        between two sweeps (commands are only handled there), sweeping goes on afterwards."""
        if self._virtual is not None:
            return {"ok": False, "error": "the virtual spectrum is on: switch it off first (it owns the generator and DET_CFG)"}
        fn = self._selftest_fn()
        if fn is None:
            return {"ok": False, "error": "no ramp self-test here: it needs the EBAZ4205 PL sweep engine "
                                          "(sweepd --platform ebaz without --sim or --bench-only)"}
        try:
            points = int(cmd.get("points", 401))
            n_avg = int(cmd.get("n_avg", 4))
            base = int(cmd.get("base", 10000))
            sweeps = int(cmd.get("sweeps", 5))
            fill, wrap = bool(cmd.get("fill", False)), bool(cmd.get("wrap", False))
        except (TypeError, ValueError):
            return {"ok": False, "error": "selftest parameters must be numbers"}
        if not (2 <= points <= 4096 and 1 <= n_avg <= 4095 and 0 <= base <= 0xFFFF and 1 <= sweeps <= 20):
            return {"ok": False, "error": "selftest: points 2..4096, n_avg 1..4095, base 0..65535, sweeps 1..20"}
        runs = [(n_avg, base)] + ([(1, 0xFFF0)] if wrap else [])
        n_points = 4096 if fill else points
        est = sum((sweeps + 1) * n_points * (40 + a) * 1e-6 for a, _b in runs)      # T_MIN + T_SETTLE 20 us each
        if est > 30.0:
            return {"ok": False, "error": f"selftest would take about {est:.0f} s: use fewer points, sweeps or averages"}
        log.info("self-test started: %d points, N_AVG %d, base %d, %d sweeps%s%s (sweeping pauses for about %.1f s)",
                 n_points, n_avg, base, sweeps, ", wrap run" if wrap else "", ", full memory" if fill else "", est)
        t0 = time.monotonic()
        rep = fn(points=points, runs=runs, sweeps=sweeps, fill=fill)
        dt = time.monotonic() - t0
        self._announce = True
        failed = [c.line() for c in rep.failed]
        if rep.ok:
            log.info("self-test PASS: %d checks, %.2f s", len(rep.checks), dt)
        else:
            log.warning("self-test FAIL: %d of %d checks failed (%.2f s): %s", len(failed), len(rep.checks), dt,
                        "; ".join(failed[:3]))
        return {"ok": True, "passed": rep.ok, "checks": len(rep.checks), "failed": failed, "lines": rep.lines(),
                "seconds": round(dt, 3),
                "params": {"points": n_points, "n_avg": n_avg, "base": base, "sweeps": sweeps, "wrap": wrap, "fill": fill}}

    # ---- virtual spectrum: three peaks and a drift made by the PL's sample generator and IF path (sadiy_ebaz) -------------
    def _virtual_hook(self):
        offload = getattr(self.engine, "offload", None) if self.engine is not None else None
        if self._virtual is not None:
            offload = self._real_offload
        return getattr(offload, "virtual", None)

    def _virtual_ideal(self):
        """The noise-free expected trace of the virtual sweep just made (None when not virtual or it cannot say)."""
        if self._virtual is None:
            return None
        try:
            return self._virtual.ideal_dbm(self._points)
        except Exception as exc:        # the overlay is a nicety; the sweep must not fail because of it
            log.debug("virtual spectrum: no expected trace: %s", exc)
            return None

    def virtual_status(self) -> dict:
        state = None
        if self._virtual is not None:
            try:
                state = self._virtual.state()
            except Exception:           # status must never fail because of the generator
                state = None
        return {"available": self._virtual is not None or self._virtual_hook() is not None,
                "active": self._virtual is not None, "state": state}

    def _virtual_command(self, cmd: dict) -> dict:
        on = bool(cmd.get("on", True))
        if not on:
            if self._virtual is not None:
                self._leave_virtual("switched off by a client")
            return {"ok": True, "virtual": self.virtual_status()}
        if self._virtual is not None:
            return {"ok": True, "virtual": self.virtual_status()}
        hook = self._virtual_hook()
        if hook is None:
            return {"ok": False, "error": "no virtual spectrum here: it needs the EBAZ4205 PL sweep engine "
                                          "(sweepd --platform ebaz without --sim or --bench-only)"}
        if self.bench_active:
            return {"ok": False, "error": "bench mode is active: leave it first"}
        vs = hook(self.engine.detector, self.engine.cal)
        if vs is None:
            return {"ok": False, "error": "this build of the PL software has no virtual spectrum module"}
        self._real_offload, self.engine.offload, self._virtual = self.engine.offload, vs, vs
        self.min_period_s = 0.1
        self.running = True
        self._announce = True
        log.warning("virtual spectrum on: the trace is made by the PL's sample generator and IF path, not by RF "
                    "(peaks at 100, 200 and 300 MHz of the displayed axis, drifting)")
        return {"ok": True, "virtual": self.virtual_status()}

    def _leave_virtual(self, why: str) -> None:
        vs, self._virtual = self._virtual, None
        if vs is None:
            return
        try:
            vs.close()
        except Exception as exc:        # leaving must work even when the generator misbehaves
            log.warning("virtual spectrum: close failed: %s", exc)
        if self.engine is not None and self._real_offload is not None:
            self.engine.offload = self._real_offload
            if hasattr(self._real_offload, "_key"):
                self._real_offload._key = None          # the sweep table is uploaded again at the next sweep
        self._real_offload = None
        self.min_period_s = 0.0
        self._announce = True
        log.info("virtual spectrum off (%s): real sweeps again", why)

    def synth_readback(self) -> Optional[dict]:
        """The ADF4351 for `status`: the bench's view of it while bench mode is open (words written, lock detect),
        else the LO of the last sweep point when the engine's synth can say. None when nothing knows."""
        if self.bench_active:
            return self.bench.synth_state()
        reader = getattr(self.engine.synth, "readback", None) if self.engine is not None else None
        return reader() if reader is not None and self.running else None

    @property
    def bench_active(self) -> bool:
        return self.bench is not None and self.bench.active

    def _bench_command(self, cmd: dict) -> dict:
        if self.bench is None:
            return {"ok": False, "error": "this sweepd has no bench backend"}
        if self.running and cmd["cmd"] != "bench_status":    # sweeping and bench mode are exclusive
            return {"ok": False, "sweep_running": True, "error": "a sweep is running: stop it first"}
        return self.bench.handle(cmd)

    def service_bench(self) -> bool:
        """Between commands: lease check and pattern steps. True when a pattern is running."""
        if self.bench is None:
            return False
        self.bench.tick()
        if self.bench.pattern_running:
            self.bench.service()
            return True
        return False

    def shutdown(self) -> None:
        self._leave_virtual("sweepd is stopping")
        close = getattr(getattr(self.engine, "offload", None), "close", None)    # e.g. stops the ADC clock of the EBAZ
        if close is not None:
            try:
                close()
            except Exception as exc:        # the bench lines still have to go back to safe
                log.warning("closing the sweep engine failed: %s", exc)
        if self.bench is not None:
            self.bench.close("sweepd is stopping")

    def step(self):
        """Run one sweep and return the frame as a list of ZeroMQ parts."""
        st = self.settings
        key = (st["start_hz"], st["stop_hz"], int(st["points"]), bool(st["image_reject"]))
        if key != self._key:
            rf = self.cfg["rf"]
            self._points = build_sweep(
                st["start_hz"],
                st["stop_hz"],
                int(st["points"]),
                rf["if_hz"],
                rf["injection"],
                self.cfg["synth"]["pfd_hz"],
            )
            self._other = None
            if st["image_reject"]:
                self._other, self._have_other = build_opposite_sweep(
                    self._points, rf["if_hz"], rf["injection"], self.cfg["synth"]["pfd_hz"])
                missing = int((~self._have_other).sum())
                if missing:
                    first = self._points[int(self._have_other.argmax())].f_rf_hz if self._have_other.any() else None
                    log.info("image rejection: %d of %d points have no opposite-side LO (ADF4351 or AD831 limit)%s; "
                             "they keep their image and are flagged", missing, len(self._points),
                             "" if first is None else f", suppression starts at {first / 1e6:.3f} MHz")
            self._key = key
        self.engine.averages = int(st["averages"])
        video = self._vbw_source()
        if video is not None:
            video.vbw_hz = st["vbw_hz"]
            if hasattr(video, "fft_on"):
                video.fft_on = st["fft"]
                video.fft_rbw_hz = st["fft_rbw_hz"]
        if st["image_reject"]:
            p_dbm = self.engine.run_rejecting(self._points, self._other, self._have_other, st["atten_db"])
        else:
            p_dbm = self.engine.run(self._points, st["atten_db"])
        used_atten = self.engine.last_atten_db
        vbw = getattr(video, "last_vbw", None)
        if vbw is not None:             # the sampling time of the whole trace: image rejection sweeps twice
            n_points = len(self._points) + (len(self._other) if st["image_reject"] else 0)
            # (parallel channels sample several points at once: scale what the source reported for its last pass)
            per_point = vbw["sampling_s"] / vbw["points"] if vbw.get("points") else vbw["point_s"]
            vbw = video.last_vbw = dict(vbw, sampling_s=per_point * n_points, points=n_points)
        if st["auto_atten"]:
            st["atten_db"] = next_atten_db(self.engine.last_peak_det_dbm, used_atten,
                                           target_det_dbm=self.engine.detector.target_dbm)
        step_hz = (st["stop_hz"] - st["start_hz"]) / (int(st["points"]) - 1)
        frame = protocol.encode_frame(self.seq, st["start_hz"], step_hz, used_atten, p_dbm, self.engine.last_flags,
                                       image_reject=bool(st["image_reject"]), ideal=self._virtual_ideal(),
                                      vbw=vbw)
        self.seq += 1
        return frame

    def run_step(self):
        """`step()` as the main loop uses it: a failed sweep stops sweeping and is reported, the daemon
        stays up (so the GUI can read why, and bench mode still works). Returns the frame or None."""
        t0 = time.monotonic()
        try:
            frame = self.step()
        except Exception as exc:
            self.running = False
            self.last_error = f"sweep failed: {exc}"
            log.error("sweep failed, sweeping stopped: %s", exc, exc_info=True)
            for problem in self.engine.safe_state():
                log.warning("safe state after the failed sweep: %s", problem)
            self._leave_virtual("a sweep failed")
            return None
        dt = time.monotonic() - t0
        st = self.settings
        self._report(self.engine.last_stats, st)
        if self._announce:
            self._announce = False
            log.info("sweeping %.3f to %.3f MHz, %d points, %s%s: %.2f s per sweep, attenuation %.1f dB",
                     st["start_hz"] / 1e6, st["stop_hz"] / 1e6, int(st["points"]), self._video_text(),
                     ", image rejection on (two sweeps per trace)" if st["image_reject"] else "", dt,
                     self.engine.last_atten_db)
            if dt > SLOW_SWEEP_S:
                log.warning("a sweep takes %.1f s: commands (settings, Stop) are only answered between sweeps", dt)
        else:
            log.log(logs.TRACE, "sweep %d: %.3f s, attenuation %.1f dB", self.seq - 1, dt, self.engine.last_atten_db)
        return frame


    def _video_text(self) -> str:
        """How the last sweep averaged, for the log."""
        info = getattr(self._vbw_source(), "last_vbw", None)
        mode = ""
        if info and info.get("mode") == "fft":
            mode = f"FFT {info['fft_size']} ({info['lo_settings']} LO settings, RBW {info['rbw_hz'] / 1e3:.4g} kHz), "
        if not info or not info["vbw_hz"]:
            return mode + f"{int(self.settings['averages'])} {'frames' if mode else 'averages'}"
        limit = {"max": ", N at its maximum: wider than asked", "min": ", asked wider than one filter output"}
        return mode + (f"VBW {info['effective_hz'] / 1e3:.4g} kHz (asked {info['vbw_hz'] / 1e3:.4g} kHz, N {info['n_avg']}, "
                f"{info['point_s'] * 1e3:.3g} ms per point{limit.get(info['limit'], '')})")

    def _report(self, stats, st: dict) -> None:
        """What the last sweep found out about itself, as log lines. A fault that lasts is reported when it
        starts and then every `warn_every_s`, with the number of sweeps in between, and again when it is gone."""
        if not stats.lock_checked and not self._lock_note:
            self._lock_note = True
            log.info("no lock detect available: points are not gated on PLL lock")
        problems = {}
        if stats.unlocked:
            problems["unlocked"] = (
                f"{stats.unlocked} of {stats.points} points read without PLL lock, the first at "
                f"{stats.first_unlocked_hz / 1e6:.3f} MHz; they are flagged")
        if stats.overrange:
            hint = "auto-ranging adds attenuation" if st["auto_atten"] else "raise the attenuation"
            problems["overload"] = (f"detector overload on {stats.overrange} of {stats.points} points ({hint}); "
                                    "they are flagged")
        now = time.monotonic()
        for key, text in problems.items():
            entry = self._warned.get(key)
            if entry is None or now - entry[0] >= self.warn_every_s:
                more = f" (also in {entry[1]} sweeps since the last report)" if entry and entry[1] else ""
                log.warning("%s%s", text, more)
                self._warned[key] = [now, 0]
            else:
                entry[1] += 1
        for key in [k for k in self._warned if k not in problems]:
            log.info("%s", {"unlocked": "PLL lock is back on every point", "overload": "no detector overload"}[key])
            del self._warned[key]
        if stats.outliers:
            log.debug("%d points had a rejected sample", stats.outliers)
        if stats.retunes:
            log.debug("%d points needed a second tune to lock", stats.retunes)


def _try_realtime(priority: int = 10) -> None:
    try:
        os.sched_setscheduler(0, os.SCHED_FIFO, os.sched_param(priority))
    except (AttributeError, PermissionError, OSError):
        pass  # not fatal: run at normal priority


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--config", help="TOML file merged over config/default.toml")
    ap.add_argument("--sim", action="store_true", help="use the simulated RF chain")
    ap.add_argument("--bench-only", action="store_true",
                    help="no sweeps, only bench mode (real SPI / GPIO / ADCs unless --sim); works before build_hw_engine exists")
    ap.add_argument("--platform", choices=platforms.NAMES,
                    help="the board this runs on: ebaz (EBAZ4205, default) or bbb; default from [platform] name of the config")
    ap.add_argument("--rt", action="store_true", help="request SCHED_FIFO priority")
    ap.add_argument("--sweeps", type=int, default=0, help="stop after N sweeps (0 = run forever)")
    ap.add_argument("--test-spectrum", action="store_true",
                    help="EBAZ4205 PL engine: start with the virtual spectrum (three peaks and a drift made by the PL's "
                         "sample generator and IF path), to see the whole chain without RF; the GUI has a button")
    ap.add_argument("--test-ramp", action="store_true",
                    help="EBAZ4205 PL engine: take the detector samples from the engine's test ramp ([platform] detector "
                         "= test, base from det_test_base), to look at it in the GUI; the pass/fail run is selftest.sh")
    ap.add_argument(
        "--period", type=float, default=None,
        help="minimum seconds per sweep (default 0.1 with --sim, 0 on hardware)",
    )
    ap.add_argument("--log-level", choices=list(logs.LEVELS),
                    help="stderr verbosity, default from [log] level in the config (info). "
                         "trace logs every point and SPI word: for ssh only, it is never sent to the GUI")
    ap.add_argument("-v", "--verbose", action="count", default=0, help="-v is debug, -vv is trace")
    ap.add_argument("-q", "--quiet", action="count", default=0, help="-q is warning, -qq is error")
    args = ap.parse_args(argv)
    period = args.period if args.period is not None else (0.1 if args.sim else 0.0)

    cfg = config_mod.load(args.config)
    if args.platform:
        cfg.setdefault("platform", {})["name"] = args.platform
    if args.test_ramp:
        cfg.setdefault("platform", {})["detector"] = "test"
    pm = platforms.from_config(cfg)
    log_cfg = cfg.get("log", {})
    if args.log_level:
        level = logs.parse_level(args.log_level)
    else:
        level = logs.level_from_verbosity(args.verbose, args.quiet, str(log_cfg.get("level", "info")).lower())
    ring = logs.setup(level, ring=logs.RingLog(int(log_cfg.get("ring_lines", 500)),
                                               float(log_cfg.get("dedup_s", 5.0))))
    mode = "bench-only" if args.bench_only else "simulated chain" if args.sim else "hardware"
    log.info("sweepd starting: %s on %s, log level %s", mode, pm.label, logs.level_name(level))
    log.info("build: %s", buildinfo.describe())
    if args.test_ramp:
        log.warning("test ramp: the detector samples are the PL engine's test generator, not RF (sweeps show a ramp)")
    # EBAZ4205 hardware: the PL sweep engine does the sweeps through its registers (sadiy_ebaz.platforms.ebaz_pl)
    # and owns the pins while sweepd sweeps, so there is no bench mode next to it. `--bench-only` gives the pins
    # to Linux instead (sadiy_ebaz.ps_backend): wiring tests, with no sweeping.
    pl_hardware = pm.name != "bbb" and not args.sim and not args.bench_only
    if args.bench_only:
        engine = None
    elif pl_hardware:
        try:
            engine = build_hw_engine(cfg)
        except (RuntimeError, OSError) as exc:      # no package, no /dev/mem access, no bitstream, wrong core
            sys.exit(f"sweepd: cannot start the {pm.label} hardware backend: {exc}")
    else:
        engine = build_sim_engine(cfg) if args.sim else build_hw_engine(cfg)
    if pl_hardware:
        log.warning("no bench mode on %s hardware while sweeping: the PL engine owns the pins "
                    "(use --bench-only for wiring tests)", pm.label)
        bench = None
    else:
        try:
            backend = fake_backend(pm) if args.sim else hardware_backend(cfg, pm)
        except (RuntimeError, OSError, ImportError) as exc:
            sys.exit(f"sweepd: cannot start the {pm.label} bench backend: {exc}")
        bench = Bench(backend, cfg, platform=pm)
    daemon = Sweepd(cfg, engine, bench, ring)
    if args.test_spectrum:
        reply = daemon.apply({"cmd": "virtual", "on": True})
        if not reply.get("ok"):
            sys.exit(f"sweepd: --test-spectrum: {reply.get('error')}")
    if args.rt:
        _try_realtime()

    import zmq

    ctx = zmq.Context()
    pub = ctx.socket(zmq.PUB)
    pub.bind(cfg["server"]["pub"])
    rep = ctx.socket(zmq.REP)
    rep.bind(cfg["server"]["rep"])
    log.info("publishing on %s, commands on %s", cfg["server"]["pub"], cfg["server"]["rep"])

    def publish_log(entry) -> None:
        try:
            pub.send_multipart(protocol.encode_log(entry), flags=zmq.NOBLOCK)
        except zmq.ZMQError:
            pass                    # a full queue must never slow the sweep; the GUI backfills by `log`

    ring.add_listener(publish_log)

    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))   # so the finally below runs on systemctl stop
    done = 0
    try:
        while args.sweeps == 0 or done < args.sweeps:
            ring.flush()
            try:
                while True:  # drain pending commands between sweeps
                    raw = rep.recv(flags=zmq.NOBLOCK)
                    rep.send_json(daemon.handle_raw(raw))
            except zmq.Again:
                pass
            if daemon.service_bench():
                continue
            if daemon.running:
                t0 = time.monotonic()
                frame = daemon.run_step()
                if frame is None:
                    continue
                pub.send_multipart(frame)
                done += 1
                spare = max(period, daemon.min_period_s) - (time.monotonic() - t0)
                if spare > 0:
                    time.sleep(spare)
            else:
                rep.poll(50)     # idle: wake at once for a command
    finally:
        log.info("sweepd stopping")
        daemon.shutdown()        # lines back to the safe state, whatever ended the loop


if __name__ == "__main__":
    main()
