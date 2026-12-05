"""Start and stop the sweep on the EBAZ4205 over ssh (no Qt).

The GUI runs the system's `ssh` with key login only (`BatchMode`: it can not ask for anything) and passes the board's
sudo password on stdin to `sudo -S`; it is never on a command line and never saved. The commands use the scripts the
deploy puts in `~/sadiy` (`sweep.sh`, which runs `fpga.sh` itself, and `stop.sh`).

`sweep.sh` is started detached, with its output in `~/sadiy/sweep.log`: loading a bitstream restarts the board's network
interface, and the sweep must survive a stalled or dropped ssh session as well as the end of the GUI.
"""
from __future__ import annotations

import re
import subprocess
import threading
from dataclasses import dataclass
from typing import List, Optional, Sequence

DEFAULT_USER = "petalinux"
JOB_TIMEOUT_S = 60.0
LOG_LINES = 30

_NAME_OK = re.compile(r"^[A-Za-z0-9_][A-Za-z0-9_.\-]*$")        # no leading '-': ssh would read it as an option
_HOST_OK = re.compile(r"^[A-Za-z0-9_][A-Za-z0-9_.\-:%]*$")      # ':' and '%' for IPv6 addresses
LOCAL_HOSTS = ("localhost", "::1")

_HOME = 'cd "$HOME/sadiy" 2>/dev/null && [ -x ./sweep.sh ] || { echo SADIY-NODEPLOY; exit 3; }\n'

# stdin: the sudo password. Nothing is started while a sweepd, or a sweep.sh still loading the PL, is there.
START_CMD = _HOME + """\
pids=$(SADIY_HOME=$PWD; . ./common.sh; sweepd_pids)
old=$(cat sweep.pid 2>/dev/null)
if [ -n "$old" ] && grep -q sweep.sh "/proc/$old/cmdline" 2>/dev/null; then pids="$pids $old"; fi
if [ -n "$(echo $pids)" ]; then echo SADIY-RUNNING; exit 0; fi
sudo -S -p '' sh -c 'trap "" HUP; ./sweep.sh >sweep.log 2>&1 </dev/null & echo $! >sweep.pid' && echo SADIY-STARTED
"""

# no password: is the started sweep.sh still there, and what did it say
CHECK_CMD = _HOME + f"""\
p=$(cat sweep.pid 2>/dev/null)
if [ -n "$p" ] && [ -d "/proc/$p" ]; then echo SADIY-ALIVE; else echo SADIY-DEAD; fi
tail -n {LOG_LINES} sweep.log 2>/dev/null
"""

# stdin: the sudo password
STOP_CMD = _HOME + "sudo -S -p '' ./stop.sh\n"


class BoardError(ValueError):
    """Why the board can not be reached or did not do it; the text is for the status bar."""


def check_target(host: str, user: str) -> str:
    """`user@host` for ssh, or BoardError."""
    host, user = (host or "").strip(), (user or "").strip()
    if not host or host in LOCAL_HOSTS or host.startswith("127."):
        raise BoardError("enter the board's address as sweepd host first")
    if not _HOST_OK.match(host):
        raise BoardError(f"{host!r} is not a usable host name or address")
    if not _NAME_OK.match(user):
        raise BoardError(f"{user!r} is not a usable login name")
    return f"{user}@{host}"


def ssh_argv(target: str, command: str, ssh: Sequence[str] = ("ssh",)) -> List[str]:
    return [*ssh, "-o", "BatchMode=yes", "-o", "ConnectTimeout=8", "-o", "ServerAliveInterval=5",
            "-o", "ServerAliveCountMax=4", target, command]


@dataclass(frozen=True)
class Result:
    returncode: Optional[int]       # None: ssh did not finish in time (or could not be started)
    output: str

    def has(self, marker: str) -> bool:
        return marker in self.output.split()

    def lines(self) -> List[str]:
        """The output without the markers."""
        return [ln for ln in self.output.splitlines() if ln.strip() and not ln.startswith("SADIY-")]


def bad_password(r: Result) -> bool:
    text = r.output.lower()
    return r.returncode != 0 and any(s in text for s in
                                     ("incorrect password", "sorry, try again", "a password is required",
                                      "no password was provided"))


def failure_text(r: Result, target: str) -> str:
    """Why a command failed, with what to do about it."""
    if r.returncode is None:
        return f"ssh to {target} did not finish: {r.output.strip() or 'timed out'}"
    if r.has("SADIY-NODEPLOY"):
        return "no ~/sadiy/sweep.sh on the board: deploy first (zynq-ebaz/sw/deploy/deploy_to_board.sh <ip>)"
    if r.returncode == 255:
        if "Host key verification failed" in r.output:
            return f"ssh does not trust the host key of the board yet or it changed: log in once by hand (ssh {target})"
        if "Permission denied" in r.output:
            return f"ssh key login refused: run once on this PC: ssh-copy-id {target}"
        return f"ssh to {target} failed: {r.lines()[-1] if r.lines() else 'no connection'}"
    if bad_password(r):
        return "sudo on the board refused the password"
    return f"the board answered with an error ({r.returncode}): {r.lines()[-1] if r.lines() else 'no output'}"


class SshJob:
    """One ssh command in the background; `poll` it from the GUI timer."""

    def __init__(self, argv: Sequence[str], stdin_text: str = "", timeout_s: float = JOB_TIMEOUT_S) -> None:
        self._result: Optional[Result] = None
        try:
            self._proc: Optional[subprocess.Popen] = subprocess.Popen(
                list(argv), stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                text=True, errors="replace", start_new_session=True)     # no controlling terminal to ask on
        except OSError as exc:
            self._proc = None
            self._result = Result(None, f"could not run {argv[0]}: {exc}")
            return
        self._thread = threading.Thread(target=self._run, args=(self._proc, stdin_text, timeout_s), daemon=True)
        self._thread.start()

    def _run(self, proc: subprocess.Popen, stdin_text: str, timeout_s: float) -> None:
        try:
            out, _ = proc.communicate(stdin_text, timeout=timeout_s)
            self._result = Result(proc.returncode, out or "")
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.communicate()
            self._result = Result(None, f"timed out after {timeout_s:g} s")

    def poll(self) -> Optional[Result]:
        return self._result

    def cancel(self) -> None:
        """End the local ssh. What it already started on the board goes on."""
        if self._proc is not None and self._proc.poll() is None:
            self._proc.kill()
