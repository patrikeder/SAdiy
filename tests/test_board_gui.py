"""The GUI's "Start / Stop sweep on board" buttons (offscreen), against the fake board of test_board_core."""
import json
import os
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest  # noqa: E402

pytest.importorskip("zmq")
pg = pytest.importorskip("pyqtgraph")
pytest.importorskip("pyqtgraph.Qt.QtWidgets")

from sadiy.ui import sa_gui  # noqa: E402
from sadiy.ui import settings_core as sc  # noqa: E402

from test_board_core import PASSWORD, _script, board  # noqa: E402,F401  (board is a fixture)


@pytest.fixture(scope="module")
def app():
    return pg.mkQApp("sadiy-test")


@pytest.fixture
def gui(app, board, tmp_path, monkeypatch):
    """A window whose ssh is the fake board's; `answers` decides whether sweepd answers, `asked` counts the dialogs."""
    win = sa_gui.MainWindow(store=sc.Store(tmp_path / "cfg"))
    win.ssh_command = board.ssh
    win.host_edit.setText("board.test")
    win.password = PASSWORD
    win.asked = []
    win.answers = False
    win._ask_password = lambda target: win.asked.append(target) or win.password

    def sync(timeout_ms=500):
        win.synced = win.answers
        return win.answers

    monkeypatch.setattr(win, "_sync_from_server", sync)
    yield win
    win.close()


def run_until(app, condition, seconds=15.0):
    end = time.monotonic() + seconds
    while not condition():
        assert time.monotonic() < end, "the GUI did not get there"
        app.processEvents()
        time.sleep(0.01)


def log_text(win):
    return "\n".join(e.msg for e in win.dev_log.entries)


def test_start_asks_once_connects_and_stop_disconnects(app, gui, board):
    gui.board_start()
    run_until(app, lambda: "waiting for sweepd" in gui.board_label.text())
    assert gui.client.connected and not gui.synced
    run_until(app, lambda: (board.dir / "running").exists())
    gui.answers = True
    run_until(app, lambda: "sweepd is running on the board" in gui.board_label.text())
    assert gui.synced and gui.asked == ["petalinux@board.test"]

    gui.board_stop()
    run_until(app, lambda: gui.board_label.text() == "stopped sweepd")
    assert not gui.client.connected and len(gui.asked) == 1                  # the password was kept
    assert not (board.dir / "running").exists()
    gui.save_default()
    assert PASSWORD not in gui.store.default_path.read_text() and PASSWORD not in log_text(gui)


def test_a_refused_password_is_forgotten(app, gui):
    gui.password = "wrong"
    gui.board_start()
    run_until(app, lambda: "refused the password" in gui.board_label.text())
    assert gui._board_password is None and not gui.client.connected and gui.board_start_btn.isEnabled()
    gui.board_start()
    run_until(app, lambda: len(gui.asked) == 2 and gui._board_job is None)


def test_cancel_in_the_password_dialog_does_nothing(app, gui, board):
    gui.password = None
    gui.board_start()
    assert gui._board_job is None and not (board.dir / "sweep.log").exists() and not gui.client.connected


def test_sweep_sh_ending_on_the_board_is_reported_with_its_last_line(app, gui, board, monkeypatch):
    _script(board.dir / "sweep.sh", 'echo "fpga.sh: no bitstream"; exit 1\n')
    monkeypatch.setattr(sa_gui, "BOARD_CHECK_TRIES", 2)
    gui.board_start()
    run_until(app, lambda: "sweep.sh ended on the board" in gui.board_label.text())
    assert "fpga.sh: no bitstream" in gui.board_label.text() and "no bitstream" in log_text(gui)


def test_without_a_board_address_nothing_is_asked(app, gui):
    gui.host_edit.setText("127.0.0.1")
    gui.board_start()
    gui.board_stop()
    assert "enter the board's address" in gui.board_label.text() and not gui.asked and gui._board_job is None


def test_the_ssh_login_is_saved_with_the_connection(app, gui, tmp_path):
    gui.ssh_user_edit.setText("root")
    gui.save_default()
    assert json.loads(gui.store.default_path.read_text())["connection"]["ssh_user"] == "root"
    again = sa_gui.MainWindow(store=gui.store)
    try:
        assert again.ssh_user_edit.text() == "root"
    finally:
        again.close()


def test_start_while_connected_to_a_running_sweepd_keeps_the_connection(app, gui, board):
    gui.board_start()
    run_until(app, lambda: (board.dir / "running").exists())
    gui.answers = True
    run_until(app, lambda: gui.synced)
    gui.client.disconnect = lambda: pytest.fail("the connection was dropped")
    gui.board_start()
    run_until(app, lambda: "running already" in gui.board_label.text())
    del gui.client.disconnect
