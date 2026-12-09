"""GUI checks run off-screen: open real-shaped files, wait for real pings,
read the banner, walk the guided tour and check the error dialogs."""

import os
import time
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest  # noqa: E402
from PySide6.QtCore import QSettings  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

import camera_ping.app as appmod  # noqa: E402
from camera_ping.pinger import Status  # noqa: E402

D = Path(__file__).parent / "fixtures" / "realistic"
qapp = QApplication.instance() or QApplication([])


def wait_for(cond, timeout=60):
    end = time.time() + timeout
    while time.time() < end:
        qapp.processEvents()
        if cond():
            return True
        time.sleep(0.05)
    return False


@pytest.fixture
def win(tmp_path, monkeypatch):
    problems = []
    monkeypatch.setattr(appmod, "show_problem", lambda _p, title, msg, hint="", *a, **k: problems.append((title, msg, hint)))
    w = appmod.MainWindow(first_run_tour=False)
    w.settings = QSettings(str(tmp_path / "settings.ini"), QSettings.IniFormat)
    w.problems = problems
    w.show()
    yield w
    w.close()


def test_welcome_page_first(win):
    assert win.stack.currentIndex() == 0
    assert not win.act_export.isEnabled()


def test_open_sadp_ping_and_banner(win):
    win.load_file(str(D / "sadp_export.csv"))
    assert win.stack.currentIndex() == 1
    assert "sadp_export.csv" in win.file_label.text() and "5 cameras" in win.file_label.text()
    assert wait_for(lambda: win.model.counts()[Status.PENDING] == 0)
    counts = win.model.counts()
    assert counts[Status.UP] >= 3  # 127.0.0.1 / .2 / .4
    assert counts[Status.DOWN] >= 1  # 192.0.2.33
    assert "Finished at" in win.banner.text()
    assert win.problems == []


def test_bad_files_show_clear_messages(win, tmp_path):
    win.load_file(str(D / "empty.csv"))
    win.load_file(str(D / "header_only.csv"))
    win.load_file(str(tmp_path / "missing.csv"))
    win.load_file(str(tmp_path))
    titles = [p[0] for p in win.problems]
    assert titles == ["The file is empty", "No cameras in the file", "File not found", "This is a folder"]
    assert all(p[2] for p in win.problems)  # every message says what to do
    assert win.stack.currentIndex() == 0  # nothing loaded


def test_no_ip_header_asks_user(win, monkeypatch):
    # The values reveal the IP column, so no question is needed here...
    win.load_file(str(D / "no_ip_header.csv"))
    assert win.model.cams.ip_column == "Box"
    # ...and picking a column without IPs gives a clear message, no pinging.
    win.cmb_ip.setCurrentText("Camera")
    win._ip_column_picked(0)
    assert win.problems and win.problems[-1][0] == "No IP addresses found"
    assert win.model.counts()[Status.INVALID] == 2
    assert "Nothing was pinged" in win.banner.text()


def test_ask_ip_column_dialog(win, monkeypatch):
    from camera_ping.csvparse import parse_text
    cams = parse_text("Camera,Where\nCam 1,Gate\n", "x.csv")
    assert cams.ip_column is None
    monkeypatch.setattr(appmod.QInputDialog, "getItem", lambda *a, **k: ("", False))
    win._show_list(cams, ping_now=True)
    assert "no IP column is chosen" in win.banner.text()


def test_tour_with_demo_and_restore(win):
    win.load_file(str(D / "axis_device_manager_export.csv"))
    assert wait_for(lambda: win.model.counts()[Status.PENDING] == 0)
    before = [r.status for r in win.model.results]

    win.start_tour()
    tour = win._tour
    assert win.demo_mode and len(win.model.cams.cameras) == 12
    for i in range(len(tour.steps)):
        tour.go(i)
        qapp.processEvents()
        assert tour.bubble.isVisible()
        b = tour.bubble.geometry()
        assert win.rect().contains(b), f"bubble off-screen on step {i + 1}"
    assert win.model.counts()[Status.PENDING] == 0  # step 6 finished the demo
    tour.btn_next.click()  # Finish
    assert win._tour is None and not win.demo_mode
    assert Path(win.model.cams.path).name == "axis_device_manager_export.csv"
    assert [r.status for r in win.model.results] == before
    assert win.settings.value("tour_done", type=bool)


def test_tour_without_file_returns_to_welcome(win):
    win.start_tour()
    win._tour.btn_skip.click()
    assert win.stack.currentIndex() == 0 and win.model.cams is None
