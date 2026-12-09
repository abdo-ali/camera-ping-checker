"""Regenerate docs/screenshots/*.png from the built-in demo data (no real
network, no real file):

    QT_QPA_PLATFORM=offscreen python tools/make_screenshots.py
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from PySide6.QtCore import QSettings  # noqa: E402
from PySide6.QtWidgets import QApplication, QMessageBox  # noqa: E402

import camera_ping.app as appmod  # noqa: E402
from camera_ping.access import LocalAddress  # noqa: E402
from camera_ping.csvparse import SAVE_AS_CSV_HINT  # noqa: E402
from camera_ping.export import export_xlsx  # noqa: E402
from camera_ping.pinger import Status  # noqa: E402

OUT = ROOT / "docs" / "screenshots"

# Pretend this PC is on the demo cameras' network.
appmod.local_addresses = lambda: [LocalAddress("Ethernet", "10.16.5.100", 24)]


def settle():
    for _ in range(5):
        QApplication.processEvents()


def shot(widget, name):
    settle()
    widget.grab().save(str(OUT / name))
    print("saved", OUT / name)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    win = appmod.MainWindow(first_run_tour=False)
    win.settings = QSettings(str(OUT / "_tmp.ini"), QSettings.IniFormat)
    win.resize(1400, 760)
    win.show()
    shot(win, "01_start.png")

    # Results using the demo list (same data as the tour), pinging finished.
    win._demo_load()
    win._demo_finish_pinging()
    win.demo_mode = False
    win._update_file_label()
    m = win.model
    win.round_total = 12
    win._set_banner(*win.summary_banner(m.counts()))
    win.select_ip("10.16.5.12")
    shot(win, "02_main.png")
    shot(win.details, "03_details_same_subnet.png")
    win.select_ip("192.168.1.64")
    shot(win.details, "04_details_other_subnet.png")
    win.filter_btns[Status.DOWN].click()
    win.table.clearSelection()
    shot(win, "05_filter_down.png")
    win.filter_btns[None].click()
    export_xlsx(str(OUT / "demo_export.xlsx"), m.cams, m.results, m.checked)

    # Guided tour: a few steps.
    win.start_tour()
    for i, name in [(0, "07_tour_welcome.png"), (1, "08_tour_open_file.png"),
                    (5, "09_tour_colours.png"), (7, "10_tour_details.png")]:
        win._tour.go(i)
        shot(win, name)
    win._tour.finish(False)

    # A clear error message (Excel file given instead of CSV).
    box = QMessageBox(QMessageBox.Warning, "This is an Excel file, not CSV",
                      "<b>The file is an Excel workbook (.xlsx). The app reads CSV files only.</b>",
                      QMessageBox.Ok, win)
    box.setInformativeText(f"<b>What to do:</b> {SAVE_AS_CSV_HINT}")
    box.setDetailedText("File: C:/Users/me/Desktop/cameras.xlsx")
    box.show()
    shot(box, "11_error_excel.png")
    box.close()
    win.close()
    (OUT / "_tmp.ini").unlink(missing_ok=True)


if __name__ == "__main__":
    main()
