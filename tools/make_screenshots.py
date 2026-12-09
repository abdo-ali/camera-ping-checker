"""Regenerate docs/screenshots/*.png with fixed demo data (no real network).

    QT_QPA_PLATFORM=offscreen python tools/make_screenshots.py

The ping results are set by hand so the pictures show every status and do
not depend on the network of the machine that runs this script.
"""

import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication  # noqa: E402

import camera_ping.app as appmod  # noqa: E402
from camera_ping.access import LocalAddress  # noqa: E402
from camera_ping.export import export_xlsx  # noqa: E402
from camera_ping.pinger import PingResult, Status  # noqa: E402

OUT = ROOT / "docs" / "screenshots"
DEMO = ROOT / "tests" / "fixtures" / "demo_sadp.csv"

# Pretend this PC is on the cameras' network.
appmod.local_addresses = lambda: [LocalAddress("Ethernet", "10.16.5.100", 24)]

RESULTS = {
    "10.16.5.11": PingResult(Status.UP, 4, 4, 1.0),
    "10.16.5.12": PingResult(Status.UP, 4, 4, 2.0),
    "10.16.5.13": PingResult(Status.UP, 4, 4, 1.0),
    "10.16.5.14": PingResult(Status.UNSTABLE, 2, 4, 38.0),
    "10.16.5.15": PingResult(Status.UP, 4, 4, 3.0),
    "10.16.5.16": PingResult(Status.DOWN, 0, 4),
    "10.16.5.17": PingResult(Status.UP, 4, 4, 1.0),
    "10.16.5.18": PingResult(Status.UNSTABLE, 3, 4, 12.5),
    "192.168.1.64": PingResult(Status.DOWN, 0, 4),
    "10.16.5.20": PingResult(Status.UP, 4, 4, 1.0),
    "10.16.5.21": PingResult(Status.PENDING),
}


def shot(widget, name):
    for _ in range(5):  # let layouts settle (word-wrapped labels need a few passes)
        QApplication.processEvents()
    widget.grab().save(str(OUT / name))
    print("saved", OUT / name)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    win = appmod.MainWindow()
    win.resize(1400, 720)
    win.show()

    shot(win, "01_start.png")

    win.ping_all = lambda: None  # do not ping for real
    win.load_file(str(DEMO))
    m = win.model
    now = datetime(2026, 12, 9, 10, 30)
    for row, cam in enumerate(m.cams.cameras):
        res = RESULTS.get(cam.ip, PingResult(Status.INVALID))
        m.set_result(row, m.gens[row], res)
        m.checked[row] = now if res.status not in (Status.PENDING, Status.INVALID) else None
    win._update_counts()
    win.table.resizeColumnsToContents()

    def select_ip(ip):
        for prow in range(win.proxy.rowCount()):
            src = win.proxy.mapToSource(win.proxy.index(prow, 0)).row()
            if m.cams.cameras[src].ip == ip:
                win.table.selectRow(prow)
                return

    select_ip("10.16.5.12")
    shot(win, "02_main.png")
    shot(win.details, "03_details_same_subnet.png")

    select_ip("192.168.1.64")
    shot(win.details, "04_details_other_subnet.png")

    win.filter_btns[Status.DOWN].click()
    win.table.clearSelection()
    shot(win, "05_filter_down.png")
    win.filter_btns[None].click()

    export_xlsx(str(OUT / "demo_export.xlsx"), m.cams, m.results, m.checked)
    win.close()


if __name__ == "__main__":
    main()
