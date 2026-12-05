"""Starting and stopping the sweep over ssh (board_core), against a fake board: the real remote command strings run in
sh with a temporary home, the real common.sh, and stand-ins for ssh, sudo, sweep.sh and stop.sh."""
import os
import stat
import subprocess
import time
from pathlib import Path

import pytest

from sadiy.ui import board_core as bc

COMMON = Path(__file__).resolve().parents[1] / "zynq-ebaz" / "sw" / "board" / "common.sh"
PASSWORD = "s3cret"


def _script(path: Path, text: str) -> None:
    path.write_text("#!/bin/sh\n" + text)
    path.chmod(path.stat().st_mode | stat.S_IXUSR)


@pytest.fixture
def board(tmp_path):
    """A fake board: `run(command, password)` sends a command through the fake ssh and returns the Result."""
    home, tools = tmp_path / "home", tmp_path / "tools"
    sadiy = home / "sadiy"
    sadiy.mkdir(parents=True)
    tools.mkdir()
    (sadiy / "common.sh").write_text(COMMON.read_text())
    # runs until stop.sh removes its flag file; says its argument line like the real one
    _script(sadiy / "sweep.sh", 'echo "starting sweepd with the PL engine"; touch running; '
                                'i=0; while [ -f running ] && [ $i -lt 100 ]; do sleep 0.1; i=$((i+1)); done; echo ended\n')
    _script(sadiy / "stop.sh", 'if [ -f running ]; then rm running; echo "stopped sweepd"; else echo "sweepd is not running"; fi\n')
    _script(tools / "sudo", '[ "$1 $2 $3" = "-S -p " ] || exit 9; shift 3; read -r pw\n'
                            f'[ "$pw" = "{PASSWORD}" ] || {{ echo "sudo: 1 incorrect password attempt" >&2; exit 1; }}\n'
                            'exec "$@"\n')
    # SADIY_PROC_PATTERN (a common.sh test hook): a sweepd running on this PC is not on the fake board
    _script(tools / "ssh", 'for last; do :; done\n'
                           f'HOME="{home}" PATH="{tools}:$PATH" SADIY_PROC_PATTERN=no-such-{tmp_path.name} exec sh -c "$last"\n')

    class Board:
        dir = sadiy
        ssh = (str(tools / "ssh"),)

        def run(self, command, password=None):
            job = bc.SshJob(bc.ssh_argv("petalinux@board.test", command, self.ssh),
                            "" if password is None else password + "\n", timeout_s=10)
            return wait(job)

    yield Board()
    (sadiy / "running").unlink(missing_ok=True)


def wait(job, seconds=15.0):
    end = time.monotonic() + seconds
    while job.poll() is None:
        assert time.monotonic() < end, "ssh job did not finish"
        time.sleep(0.02)
    return job.poll()


def _until(condition, seconds=5.0):
    end = time.monotonic() + seconds
    while not condition():
        assert time.monotonic() < end
        time.sleep(0.02)


def test_start_runs_sweep_sh_detached_with_its_output_in_a_log(board):
    r = board.run(bc.START_CMD, PASSWORD)
    assert r.returncode == 0 and r.has("SADIY-STARTED"), r.output           # back while sweep.sh still runs
    _until(lambda: (board.dir / "running").exists())
    check = board.run(bc.CHECK_CMD)
    assert check.has("SADIY-ALIVE") and "starting sweepd with the PL engine" in check.lines(), check.output
    assert PASSWORD not in r.output + check.output


def test_start_does_not_start_a_second_one(board):
    assert board.run(bc.START_CMD, PASSWORD).has("SADIY-STARTED")
    _until(lambda: (board.dir / "running").exists())
    pid = (board.dir / "sweep.pid").read_text()
    r = board.run(bc.START_CMD, PASSWORD)
    assert r.returncode == 0 and r.has("SADIY-RUNNING") and not r.has("SADIY-STARTED"), r.output
    assert (board.dir / "sweep.pid").read_text() == pid


def test_stop_and_the_check_afterwards(board):
    board.run(bc.START_CMD, PASSWORD)
    _until(lambda: (board.dir / "running").exists())
    r = board.run(bc.STOP_CMD, PASSWORD)
    assert r.returncode == 0 and r.lines() == ["stopped sweepd"], r.output
    _until(lambda: board.run(bc.CHECK_CMD).has("SADIY-DEAD"))
    assert board.run(bc.CHECK_CMD).lines()[-1] == "ended"


def test_a_wrong_sudo_password_starts_nothing(board):
    for command in (bc.START_CMD, bc.STOP_CMD):
        r = board.run(command, "wrong")
        assert bc.bad_password(r) and not r.has("SADIY-STARTED"), r.output
        assert bc.failure_text(r, "t") == "sudo on the board refused the password"
    assert not (board.dir / "sweep.log").exists()


def test_a_board_without_the_deploy_says_so(board):
    (board.dir / "sweep.sh").unlink()
    r = board.run(bc.START_CMD, PASSWORD)
    assert r.returncode == 3 and "deploy first" in bc.failure_text(r, "t")


def test_the_commands_are_valid_sh():
    for command in (bc.START_CMD, bc.CHECK_CMD, bc.STOP_CMD):
        subprocess.run(["sh", "-n", "-c", command], check=True)


def test_the_target_is_checked():
    assert bc.check_target(" 192.168.1.9 ", "petalinux") == "petalinux@192.168.1.9"
    assert bc.check_target("fe80::1%eth0", "root") == "root@fe80::1%eth0"
    for host in ("", "127.0.0.1", "localhost", "-oProxyCommand=x", "a b", "x;reboot"):
        with pytest.raises(bc.BoardError):
            bc.check_target(host, "petalinux")
    for user in ("", "-l", "a b", "a@b"):
        with pytest.raises(bc.BoardError):
            bc.check_target("board", user)


def test_ssh_never_asks_for_anything_itself():
    argv = bc.ssh_argv("u@h", "true")
    assert argv[0] == "ssh" and "BatchMode=yes" in argv and argv[-2:] == ["u@h", "true"]


def test_ssh_failures_say_what_to_do():
    def text(rc, output):
        return bc.failure_text(bc.Result(rc, output), "petalinux@h")

    assert "ssh-copy-id petalinux@h" in text(255, "petalinux@h: Permission denied (publickey,password).")
    assert "log in once by hand" in text(255, "Host key verification failed.")
    assert "No route to host" in text(255, "ssh: connect to host h port 22: No route to host")
    assert "did not finish" in text(None, "timed out after 60 s")


def test_a_job_that_hangs_or_can_not_start_ends_with_a_result():
    r = wait(bc.SshJob(["sh", "-c", "exec sleep 20"], timeout_s=0.2))
    assert r.returncode is None and "timed out" in r.output
    r = wait(bc.SshJob(["/no/such/ssh"]))
    assert r.returncode is None and "could not run" in r.output
