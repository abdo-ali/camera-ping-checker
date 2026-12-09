"""Main window: camera table coloured by ping result, details panel, export."""

from __future__ import annotations

import ipaddress
import sys
import traceback
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import (
    QAbstractTableModel,
    QModelIndex,
    QObject,
    QRunnable,
    QSettings,
    QSortFilterProxyModel,
    Qt,
    QThreadPool,
    QTimer,
    QUrl,
    Signal,
)
from PySide6.QtGui import QAction, QColor, QDesktopServices, QGuiApplication, QKeySequence, QShortcut
from PySide6.QtNetwork import QAbstractSocket, QNetworkInterface
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSplitter,
    QStackedWidget,
    QTableView,
    QTableWidget,
    QTableWidgetItem,
    QToolBar,
    QVBoxLayout,
    QWidget,
)

from . import __version__
from .access import LocalAddress, check_subnet, rtsp_urls, web_url
from .csvparse import CameraList, FileProblem, load_csv, set_ip_column
from .demo import demo_list, demo_result
from .export import STATUS_COLORS, export_xlsx
from .pinger import PING_COUNT, PingResult, Status, ping
from .tour import TourOverlay, TourStep

MAX_PARALLEL = 32
REPEAT_SECONDS = 60
SORT_ROLE = Qt.UserRole + 1

STATUS_ORDER = {
    Status.DOWN: 0,
    Status.UNSTABLE: 1,
    Status.INVALID: 2,
    Status.PENDING: 3,
    Status.NOT_RUN: 4,
    Status.UP: 5,
}
STATUS_ICON = {
    Status.UP: "🟢",
    Status.UNSTABLE: "🟠",
    Status.DOWN: "🔴",
    Status.INVALID: "⚪",
    Status.PENDING: "🔵",
    Status.NOT_RUN: "",
}
STATUS_HELP = {
    Status.UP: "All 4 pings answered: the camera is reachable.",
    Status.UNSTABLE: "Only some pings answered (packet loss). Check the cable, switch port or link.",
    Status.DOWN: "No answer to 4 pings. The camera may be off, unplugged, in another subnet, "
    "or blocking ping. Click the row to see the network check.",
    Status.INVALID: "The IP cell in the file is empty or not a valid IPv4 address, so it was not pinged.",
    Status.PENDING: "Waiting for the ping result…",
    Status.NOT_RUN: "Not checked yet.",
}
FIXED_COLUMNS = ["Status", "Replies", "Avg ms", "IP", "MAC", "Vendor"]


# ---------------------------------------------------------------- ping jobs
class _Emitter(QObject):
    done = Signal(int, int, int, object)  # file_id, row, generation, PingResult


class PingJob(QRunnable):
    def __init__(self, emitter: _Emitter, file_id: int, row: int, gen: int, ip: str | None):
        super().__init__()
        self.emitter, self.file_id, self.row, self.gen, self.ip = emitter, file_id, row, gen, ip

    def run(self) -> None:
        self.emitter.done.emit(self.file_id, self.row, self.gen, ping(self.ip))


# -------------------------------------------------------------------- model
class CameraModel(QAbstractTableModel):
    def __init__(self) -> None:
        super().__init__()
        self.cams: CameraList | None = None
        self.results: list[PingResult] = []
        self.checked: list[datetime | None] = []
        self.gens: list[int] = []
        self.extra: list[str] = []

    def load(self, cams: CameraList) -> None:
        self.beginResetModel()
        self.cams = cams
        n = len(cams.cameras)
        self.results = [PingResult(Status.NOT_RUN) for _ in range(n)]
        self.checked = [None] * n
        self.gens = [0] * n
        self._set_extra()
        self.endResetModel()

    def clear(self) -> None:
        self.beginResetModel()
        self.cams, self.results, self.checked, self.gens, self.extra = None, [], [], [], []
        self.endResetModel()

    def _set_extra(self) -> None:
        skip = {self.cams.ip_column, self.cams.mac_column}
        self.extra = [h for h in self.cams.headers if h not in skip]

    def ip_column_changed(self) -> None:
        self.beginResetModel()
        self._set_extra()
        self.endResetModel()

    # Qt API
    def rowCount(self, parent=QModelIndex()) -> int:
        return 0 if parent.isValid() or not self.cams else len(self.cams.cameras)

    def columnCount(self, parent=QModelIndex()) -> int:
        return 0 if parent.isValid() or not self.cams else len(FIXED_COLUMNS) + len(self.extra)

    def headerData(self, section, orientation, role=Qt.DisplayRole):
        if role == Qt.DisplayRole and orientation == Qt.Horizontal:
            if section < len(FIXED_COLUMNS):
                return FIXED_COLUMNS[section]
            name = self.extra[section - len(FIXED_COLUMNS)]
            # e.g. SADP/Axis "Status" = state at export time, not our ping result
            return f"{name} (file)" if name in FIXED_COLUMNS else name
        if role == Qt.DisplayRole and orientation == Qt.Vertical:
            return section + 1
        return None

    def data(self, index: QModelIndex, role=Qt.DisplayRole):
        if not index.isValid() or not self.cams:
            return None
        r, c = index.row(), index.column()
        cam, res = self.cams.cameras[r], self.results[r]

        if role == Qt.BackgroundRole:
            return QColor("#" + STATUS_COLORS[res.status])
        if role == Qt.ForegroundRole:
            return QColor("#000000")  # readable on the light colours in dark mode too

        if role == SORT_ROLE:
            if c == 0:
                return STATUS_ORDER[res.status]
            if c == 1:
                return res.replies if res.replies_text else -1
            if c == 2:
                return res.avg_ms if res.avg_ms is not None else float("inf")
            if c == 3:
                return int(ipaddress.IPv4Address(cam.ip)) if cam.ip else -1
            role = Qt.DisplayRole

        if role == Qt.ToolTipRole and c == 0:
            return STATUS_HELP[res.status]
        if role in (Qt.DisplayRole, Qt.ToolTipRole):
            if c == 0:
                return f"{STATUS_ICON[res.status]} {res.status.value}".strip()
            if c == 1:
                return res.replies_text
            if c == 2:
                return "" if res.avg_ms is None else f"{res.avg_ms:g}"
            if c == 3:
                return cam.ip or (f"invalid: {cam.raw_ip}" if cam.raw_ip else "(empty)")
            if c == 4:
                return cam.mac or ""
            if c == 5:
                return cam.vendor
            return cam.row.get(self.extra[c - len(FIXED_COLUMNS)], "")
        return None

    def set_result(self, row: int, gen: int, result: PingResult) -> None:
        if row >= len(self.results) or self.gens[row] != gen:
            return  # stale result from an older round
        self.results[row] = result
        if result.status != Status.PENDING:
            self.checked[row] = datetime.now()
        self.dataChanged.emit(self.index(row, 0), self.index(row, self.columnCount() - 1))

    def counts(self) -> dict[Status, int]:
        out = {s: 0 for s in Status}
        for r in self.results:
            out[r.status] += 1
        return out


class FilterProxy(QSortFilterProxyModel):
    def __init__(self) -> None:
        super().__init__()
        self.status_filter: Status | None = None
        self.text = ""
        self.setSortRole(SORT_ROLE)

    def _refilter(self, change) -> None:
        if hasattr(self, "beginFilterChange"):  # Qt 6.9+
            self.beginFilterChange()
            change()
            self.endFilterChange()
        else:
            change()
            self.invalidateFilter()

    def set_status(self, status: Status | None) -> None:
        self._refilter(lambda: setattr(self, "status_filter", status))

    def set_text(self, text: str) -> None:
        self._refilter(lambda: setattr(self, "text", text.strip().lower()))

    def filterAcceptsRow(self, source_row: int, source_parent: QModelIndex) -> bool:
        model: CameraModel = self.sourceModel()
        if not model.cams:
            return False
        if self.status_filter is not None and model.results[source_row].status != self.status_filter:
            return False
        if self.text:
            cam = model.cams.cameras[source_row]
            hay = " ".join([cam.ip or cam.raw_ip, cam.mac or "", cam.vendor, *cam.row.values()]).lower()
            return self.text in hay
        return True


# ----------------------------------------------------------- details panel
def local_addresses() -> list[LocalAddress]:
    out = []
    for iface in QNetworkInterface.allInterfaces():
        flags = iface.flags()
        if not (flags & QNetworkInterface.IsUp) or flags & QNetworkInterface.IsLoopBack:
            continue
        for entry in iface.addressEntries():
            ip = entry.ip()
            if ip.protocol() != QAbstractSocket.IPv4Protocol:
                continue
            prefix = entry.prefixLength()
            out.append(LocalAddress(iface.humanReadableName(), ip.toString(), prefix if prefix >= 0 else 24))
    return out


class DetailsPanel(QScrollArea):
    def __init__(self) -> None:
        super().__init__()
        self.setWidgetResizable(True)
        self.setMinimumWidth(340)
        body = QWidget()
        self.setWidget(body)
        lay = QVBoxLayout(body)

        self.title = QLabel("Select a camera")
        self.title.setStyleSheet("font-size: 15px; font-weight: bold;")
        self.title.setWordWrap(True)
        lay.addWidget(self.title)

        form = QFormLayout()
        self.f_status, self.f_ip, self.f_mac = QLabel(), QLabel(), QLabel()
        self.f_vendor, self.f_model, self.f_port = QLabel(), QLabel(), QLabel()
        for lbl in (self.f_status, self.f_ip, self.f_mac, self.f_vendor, self.f_model, self.f_port):
            lbl.setTextInteractionFlags(Qt.TextSelectableByMouse)
        form.addRow("Status:", self.f_status)
        form.addRow("IP:", self.f_ip)
        form.addRow("MAC:", self.f_mac)
        form.addRow("Vendor:", self.f_vendor)
        form.addRow("Model:", self.f_model)
        form.addRow("HTTP port:", self.f_port)
        lay.addLayout(form)

        row = QHBoxLayout()
        self.btn_copy_ip = QPushButton("Copy IP")
        self.btn_web = QPushButton("Open web page")
        row.addWidget(self.btn_copy_ip)
        row.addWidget(self.btn_web)
        lay.addLayout(row)
        self.btn_copy_ip.clicked.connect(lambda: self._copy(self._ip))
        self.btn_web.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(self._web)))

        self.rtsp_box = QGroupBox("RTSP stream (needs camera username/password)")
        self.rtsp_lay = QVBoxLayout(self.rtsp_box)
        lay.addWidget(self.rtsp_box)

        net_box = QGroupBox("Network check")
        net_lay = QVBoxLayout(net_box)
        self.subnet = QLabel()
        self.subnet.setWordWrap(True)
        self.subnet.setTextInteractionFlags(Qt.TextSelectableByMouse)
        net_lay.addWidget(self.subnet)
        lay.addWidget(net_box)

        all_box = QGroupBox("All fields from the file")
        all_lay = QVBoxLayout(all_box)
        self.fields = QTableWidget(0, 2)
        self.fields.setHorizontalHeaderLabels(["Field", "Value"])
        self.fields.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        self.fields.verticalHeader().setVisible(False)
        self.fields.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.fields.setMinimumHeight(200)
        all_lay.addWidget(self.fields)
        lay.addWidget(all_box)
        lay.addStretch()

        self._ip, self._web = "", ""
        self.show_camera(None, None)

    @staticmethod
    def _copy(text: str) -> None:
        if text:
            QGuiApplication.clipboard().setText(text)

    def show_camera(self, cam, res: PingResult | None) -> None:
        enabled = cam is not None and cam.ip is not None
        self.btn_copy_ip.setEnabled(enabled)
        self.btn_web.setEnabled(enabled)
        while self.rtsp_lay.count():
            w = self.rtsp_lay.takeAt(0).widget()
            if w:
                w.deleteLater()

        if cam is None:
            self.title.setText("Select a camera")
            for lbl in (self.f_status, self.f_ip, self.f_mac, self.f_vendor, self.f_model, self.f_port):
                lbl.setText("")
            self.subnet.setText("")
            self.fields.setRowCount(0)
            return

        self.title.setText(cam.name or cam.model or cam.ip or "Camera")
        extra = f" ({res.replies_text}, avg {res.avg_ms:g} ms)" if res and res.avg_ms is not None else (
            f" ({res.replies_text})" if res and res.replies_text else "")
        self.f_status.setText(f"{STATUS_ICON[res.status]} {res.status.value}{extra}" if res else "")
        self.f_ip.setText(cam.ip or f"invalid: {cam.raw_ip!r}")
        self.f_mac.setText(cam.mac or "-")
        self.f_vendor.setText(cam.vendor)
        self.f_model.setText(cam.model or "-")
        self.f_port.setText(str(cam.http_port))

        self.fields.setRowCount(len(cam.row))
        for i, (k, v) in enumerate(cam.row.items()):
            self.fields.setItem(i, 0, QTableWidgetItem(k))
            self.fields.setItem(i, 1, QTableWidgetItem(v))
        self.fields.resizeColumnToContents(0)

        if not cam.ip:
            self._ip, self._web = "", ""
            self.subnet.setText("No valid IP in the file for this camera.")
            self.subnet.setStyleSheet("color: #666;")
            return

        self._ip, self._web = cam.ip, web_url(cam.ip, cam.http_port)
        self.btn_web.setToolTip(self._web)
        for vendor, url in rtsp_urls(cam.ip, cam.vendor):
            w = QWidget()
            h = QHBoxLayout(w)
            h.setContentsMargins(0, 0, 0, 0)
            if cam.vendor not in ("Hikvision", "Axis", "Bosch"):
                h.addWidget(QLabel(f"{vendor}:"))
            edit = QLineEdit(url)
            edit.setReadOnly(True)
            edit.setCursorPosition(0)
            btn = QPushButton("Copy")
            btn.clicked.connect(lambda _=False, u=url: self._copy(u))
            h.addWidget(edit)
            h.addWidget(btn)
            self.rtsp_lay.addWidget(w)

        reachable = res is not None and res.status in (Status.UP, Status.UNSTABLE)
        check = check_subnet(cam.ip, cam.subnet_mask, local_addresses(), reachable)
        self.subnet.setText(("✅ " if check.same_subnet else "⚠️ ") + check.message)
        self.subnet.setStyleSheet("color: #1b5e20;" if check.same_subnet else "color: #b26a00;")


# --------------------------------------------------------------- help texts
GITHUB_URL = "https://github.com/abdo-ali/camera-ping-checker"

LEGEND_HTML = (
    "<table cellspacing='4'>"
    + "".join(
        f"<tr><td style='background:#{STATUS_COLORS[s]}; padding:3px 8px;'>"
        f"{STATUS_ICON[s]} <b>{s.value}</b></td><td>{STATUS_HELP[s]}</td></tr>"
        for s in (Status.UP, Status.UNSTABLE, Status.DOWN, Status.INVALID, Status.PENDING)
    )
    + "</table>"
)

FORMATS_HTML = """
<p><b>File type:</b> CSV text file (<code>.csv</code> or <code>.txt</code>).</p>
<p><b>Where to get it:</b></p>
<ul>
<li><b>Hikvision SADP</b>: tick the devices, click <b>Export</b>, then <b>Confirm</b>.</li>
<li><b>Bosch Configuration Manager</b>: <b>Table View</b>, then export the table as .csv.</li>
<li><b>AXIS Device Manager</b>: <b>Export device list</b> (.csv).</li>
</ul>
<p><b>What the file needs:</b> a header row and a column with the camera IP addresses
(for example <code>IPv4 Address</code>, <code>IP</code>, <code>URL</code>).
A MAC column is used when present. Columns can be separated by comma <code>,</code>,
semicolon <code>;</code> or Tab.</p>
<p><b>Not accepted:</b> Excel workbooks (<code>.xlsx</code>, <code>.xls</code>) and PDF.
In Excel use <i>File &gt; Save As &gt; CSV UTF-8</i> first.</p>
"""


def show_problem(parent, title: str, message: str, hint: str = "", details: str = "",
                 icon=QMessageBox.Warning) -> None:
    """Error dialog: what happened (bold), what to do, technical details hidden."""
    box = QMessageBox(icon, title, f"<b>{message}</b>", QMessageBox.Ok, parent)
    if hint:
        box.setInformativeText(f"<b>What to do:</b> {hint}")
    if details:
        box.setDetailedText(details)
    box.exec()


# -------------------------------------------------------------- main window
class MainWindow(QMainWindow):
    def __init__(self, first_run_tour: bool = True) -> None:
        super().__init__()
        self.setWindowTitle(f"Camera Ping Checker {__version__}")
        self.resize(1300, 760)
        self.setAcceptDrops(True)
        self.settings = QSettings("CameraPingChecker", "CameraPingChecker")

        self.file_id = 0
        self.round_total = 0
        self.demo_mode = False
        self._ping_error_shown = False
        self._tour: TourOverlay | None = None
        self._before_tour = None

        self.pool = QThreadPool()
        self.pool.setMaxThreadCount(MAX_PARALLEL)
        self.emitter = _Emitter()
        self.emitter.done.connect(self._on_ping_done)

        self.model = CameraModel()
        self.proxy = FilterProxy()
        self.proxy.setSourceModel(self.model)

        self._build_actions()
        self._build_menu()
        self._build_toolbar()
        self._build_body()

        self.timer = QTimer(self)
        self.timer.setInterval(REPEAT_SECONDS * 1000)
        self.timer.timeout.connect(self._auto_repeat)

        self._update_counts()
        self._set_enabled(False)

        if first_run_tour and not self.settings.value("tour_done", False, type=bool):
            QTimer.singleShot(400, self.start_tour)

    # ------------------------------------------------------------- building
    def _build_actions(self) -> None:
        def act(text, tip, slot, shortcut=None):
            a = QAction(text, self)
            a.setToolTip(tip)
            a.setStatusTip(tip)
            a.triggered.connect(slot)
            if shortcut:
                a.setShortcut(shortcut)
            return a

        self.act_open = act("📂 Open CSV", "Open the camera list exported from SADP, Bosch "
                            "Configuration Manager or AXIS Device Manager (Ctrl+O)",
                            self.open_dialog, QKeySequence.Open)
        self.act_all = act("🔄 Re-ping all", "Ping every camera again (F5)", self.ping_all, "F5")
        self.act_sel = act("Re-ping selected", "Ping only the selected rows again, "
                           "for example after fixing a camera", self.ping_selected)
        self.act_export = act("📊 Export Excel", "Save the results as a colour-coded Excel file",
                              self.export_dialog, "Ctrl+S")
        self.act_tour = act("❓ Guided tour", "Show how the app works, using demo data", self.start_tour, "F1")
        self.act_formats = act("Accepted file formats", "Which files can be opened", self.show_formats)
        self.act_legend = act("What do the colours mean?", "Colour legend", self.show_legend)
        self.act_about = act("About", "Version and project page", self.show_about)
        self.act_quit = act("Quit", "Close the app", self.close, QKeySequence.Quit)

    def _build_menu(self) -> None:
        m = self.menuBar().addMenu("&File")
        for a in (self.act_open, self.act_export):
            m.addAction(a)
        m.addSeparator()
        m.addAction(self.act_quit)
        m = self.menuBar().addMenu("&Ping")
        m.addAction(self.act_all)
        m.addAction(self.act_sel)
        m = self.menuBar().addMenu("&Help")
        for a in (self.act_tour, self.act_formats, self.act_legend):
            m.addAction(a)
        m.addSeparator()
        m.addAction(self.act_about)

    def _build_toolbar(self) -> None:
        tb = self.toolbar = QToolBar("Main")
        tb.setMovable(False)
        self.addToolBar(tb)
        tb.addAction(self.act_open)
        tb.addSeparator()
        tb.addAction(self.act_all)
        tb.addAction(self.act_sel)
        self.chk_repeat = QCheckBox(f"Repeat every {REPEAT_SECONDS}s")
        self.chk_repeat.setToolTip("Ping all cameras again every minute, "
                                   "useful while you wait for a camera to come back")
        self.chk_repeat.toggled.connect(lambda on: self.timer.start() if on else self.timer.stop())
        tb.addWidget(self.chk_repeat)
        tb.addSeparator()
        tb.addAction(self.act_export)
        tb.addSeparator()
        self.ip_box = QWidget()
        h = QHBoxLayout(self.ip_box)
        h.setContentsMargins(4, 0, 4, 0)
        h.addWidget(QLabel("IP column:"))
        self.cmb_ip = QComboBox()
        self.cmb_ip.setMinimumWidth(160)
        self.cmb_ip.setToolTip("The column that holds the camera IP addresses. Found automatically; "
                               "change it if the wrong column was picked.")
        self.cmb_ip.activated.connect(self._ip_column_picked)
        h.addWidget(self.cmb_ip)
        tb.addWidget(self.ip_box)
        spacer = QWidget()
        spacer.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        tb.addWidget(spacer)
        tb.addAction(self.act_tour)

    def _build_welcome(self) -> QWidget:
        page = QWidget()
        outer = QVBoxLayout(page)
        outer.addStretch()
        card = QFrame()
        card.setObjectName("card")
        card.setMaximumWidth(760)
        card.setStyleSheet("#card { background: palette(base); border: 1px solid #bbb; border-radius: 12px; }")
        lay = QVBoxLayout(card)
        lay.setContentsMargins(32, 24, 32, 24)
        title = QLabel("Check which IP cameras are online")
        title.setStyleSheet("font-size: 22px; font-weight: bold;")
        lay.addWidget(title)
        steps = QLabel(
            "<ol style='margin-left:-20px; line-height:150%'>"
            "<li><b>Export your camera list as CSV</b> from Hikvision SADP, Bosch Configuration "
            "Manager or AXIS Device Manager.</li>"
            "<li><b>Open it here</b> with the button below, or drag the file onto this window.</li>"
            f"<li><b>Wait a few seconds.</b> Every camera is pinged {PING_COUNT} times and its row "
            "is coloured:</li></ol>"
        )
        steps.setWordWrap(True)
        lay.addWidget(steps)
        legend = QLabel(LEGEND_HTML)
        legend.setWordWrap(True)
        lay.addWidget(legend)
        lay.addSpacing(8)
        lay.addWidget(QLabel("<li style='list-style:none'>4. <b>Click a camera</b> to copy its IP, open its "
                             "web page, get its RTSP link and check your network settings.</li>"))
        lay.addSpacing(12)
        row = QHBoxLayout()
        b_open = QPushButton("📂  Open CSV file…")
        b_open.setStyleSheet("background:#1565c0; color:white; font-size:15px; font-weight:bold; padding:10px 22px;")
        b_open.clicked.connect(self.open_dialog)
        b_tour = QPushButton("▶  Take the guided tour")
        b_tour.setStyleSheet("font-size:15px; padding:10px 22px;")
        b_tour.clicked.connect(self.start_tour)
        row.addWidget(b_open)
        row.addWidget(b_tour)
        row.addStretch()
        lay.addLayout(row)
        note = QLabel("Accepted: <b>.csv</b> files with a column of IP addresses (comma or semicolon "
                      "separated). Excel <b>.xlsx</b> must be saved as CSV first. "
                      "<a href='formats'>More about file formats</a>")
        note.setWordWrap(True)
        note.setStyleSheet("color:#555;")
        note.linkActivated.connect(lambda _l: self.show_formats())
        lay.addWidget(note)
        h = QHBoxLayout()
        h.addStretch()
        h.addWidget(card)
        h.addStretch()
        outer.addLayout(h)
        outer.addStretch()
        return page

    def _build_results(self) -> QWidget:
        page = QWidget()
        v = QVBoxLayout(page)

        bar = QHBoxLayout()
        self.filter_bar = QWidget()
        fb = QHBoxLayout(self.filter_bar)
        fb.setContentsMargins(0, 0, 0, 0)
        self.filter_btns: dict[Status | None, QPushButton] = {}
        for status in (None, Status.UP, Status.UNSTABLE, Status.DOWN, Status.INVALID, Status.PENDING):
            btn = QPushButton()
            btn.setCheckable(True)
            btn.setAutoExclusive(True)
            color = "#FFFFFF" if status is None else "#" + STATUS_COLORS[status]
            btn.setStyleSheet(
                f"QPushButton {{ background: {color}; color: black; border: 1px solid #999;"
                f" border-radius: 4px; padding: 4px 10px; }}"
                f"QPushButton:checked {{ border: 2px solid #1565c0; font-weight: bold; }}"
            )
            btn.setToolTip("Show all cameras" if status is None
                           else f"Show only '{status.value}' cameras. {STATUS_HELP[status]}")
            btn.clicked.connect(lambda _=False, s=status: self.proxy.set_status(s))
            fb.addWidget(btn)
            self.filter_btns[status] = btn
        self.filter_btns[None].setChecked(True)
        bar.addWidget(self.filter_bar)
        bar.addStretch()
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search IP, MAC, name, model…")
        self.search.setClearButtonEnabled(True)
        self.search.setMinimumWidth(260)
        self.search.textChanged.connect(self.proxy.set_text)
        bar.addWidget(self.search)
        v.addLayout(bar)

        self.banner = QLabel()
        self.banner.setWordWrap(True)
        self.banner.setTextFormat(Qt.RichText)
        self.banner.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Maximum)
        v.addWidget(self.banner)

        split = QSplitter(Qt.Horizontal)
        self.table = QTableView()
        self.table.setModel(self.proxy)
        self.table.setSortingEnabled(True)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.verticalHeader().setDefaultSectionSize(24)
        self.table.selectionModel().currentRowChanged.connect(lambda *_: self._refresh_details())
        self.table.doubleClicked.connect(self._open_web_for_index)
        QShortcut(QKeySequence.Copy, self.table, activated=self.copy_selected_ips)
        split.addWidget(self.table)

        self.details = DetailsPanel()
        split.addWidget(self.details)
        split.setStretchFactor(0, 3)
        split.setStretchFactor(1, 1)
        v.addWidget(split, 1)
        return page

    def _build_body(self) -> None:
        self.stack = QStackedWidget()
        self.stack.addWidget(self._build_welcome())
        self.stack.addWidget(self._build_results())
        self.setCentralWidget(self.stack)

        self.file_label = QLabel("No file loaded")
        self.statusBar().addWidget(self.file_label, 1)
        self.progress = QProgressBar()
        self.progress.setMaximumWidth(220)
        self.progress.setFormat("%v / %m pinged")
        self.progress.hide()
        self.statusBar().addPermanentWidget(self.progress)

    def _set_enabled(self, on: bool) -> None:
        for a in (self.act_all, self.act_sel, self.act_export):
            a.setEnabled(on)
        self.cmb_ip.setEnabled(on)

    def _set_banner(self, html: str, kind: str = "info") -> None:
        colors = {
            "info": ("#e3f2fd", "#0d47a1"),
            "ok": ("#e8f5e9", "#1b5e20"),
            "warn": ("#fff3e0", "#8a4b00"),
            "demo": ("#ede7f6", "#4527a0"),
        }
        bg, fg = colors[kind]
        self.banner.setStyleSheet(f"background:{bg}; color:{fg}; border-radius:6px; padding:7px 10px;")
        self.banner.setText(html)
        self.banner.setVisible(bool(html))

    # --------------------------------------------------------- file loading
    def open_dialog(self) -> None:
        if self._tour:
            return
        path, _ = QFileDialog.getOpenFileName(
            self, "Open camera list (CSV)", "", "CSV files (*.csv *.txt);;All files (*)"
        )
        if path:
            self.load_file(path)

    def dragEnterEvent(self, event) -> None:
        if event.mimeData().hasUrls() and not self._tour:
            event.acceptProposedAction()

    def dropEvent(self, event) -> None:
        files = [u.toLocalFile() for u in event.mimeData().urls() if u.isLocalFile()]
        if not files:
            show_problem(self, "Cannot open this", "Only files from your computer can be dropped here.",
                         "Drag the .csv file from File Explorer.")
            return
        if len(files) > 1:
            self.statusBar().showMessage(f"{len(files)} files dropped: opening the first one only", 6000)
        self.load_file(files[0])

    def load_file(self, path: str) -> None:
        p = Path(path)
        try:
            if p.is_dir():
                raise FileProblem("This is a folder", f"\"{p.name}\" is a folder, not a file.",
                                  "Open the .csv file inside it.")
            cams = load_csv(p)
        except FileProblem as e:
            show_problem(self, e.title, e.message, e.hint, f"File: {p}")
            return
        except FileNotFoundError:
            show_problem(self, "File not found", f"\"{p.name}\" does not exist any more.",
                         "It may have been moved, renamed or deleted. Open it again from its new place.",
                         f"File: {p}")
            return
        except PermissionError as e:
            show_problem(self, "Cannot open the file",
                         "Windows did not allow reading this file.",
                         "It is probably open in another program (for example Excel). "
                         "Close it there and try again. If it is on a network drive, copy it to your PC first.",
                         f"File: {p}\n{e}")
            return
        except OSError as e:
            show_problem(self, "Cannot read the file", "The file could not be read from the disk.",
                         "Copy the file to your Desktop and open it from there.", f"File: {p}\n{e}")
            return
        except Exception:  # unexpected bug: still explain, keep the details
            show_problem(self, "Unexpected problem",
                         "Something went wrong while reading this file.",
                         f"Check that it is a CSV export. If it is, please report it at {GITHUB_URL}/issues "
                         "with the first lines of the file (replace real IPs).",
                         f"File: {p}\n\n{traceback.format_exc()}", QMessageBox.Critical)
            return
        self.demo_mode = False
        self._show_list(cams, ping_now=True)

    def _show_list(self, cams: CameraList, ping_now: bool) -> None:
        self.file_id += 1
        self.pool.clear()
        self.round_total = 0
        self.proxy.set_status(None)
        self.filter_btns[None].setChecked(True)
        self.search.clear()
        self.model.load(cams)
        self.stack.setCurrentIndex(1)
        self._set_enabled(True)
        self.cmb_ip.clear()
        self.cmb_ip.addItems(cams.headers)
        self.cmb_ip.setCurrentIndex(cams.headers.index(cams.ip_column) if cams.ip_column else -1)
        self.table.resizeColumnsToContents()
        self._update_file_label()
        self._update_counts()
        self.details.show_camera(None, None)
        self._set_banner("")
        if not ping_now:
            return
        if not cams.ip_column and not self._ask_ip_column():
            return
        if self._check_ip_values():
            self.ping_all()

    def _ask_ip_column(self) -> bool:
        cams = self.model.cams
        items = []
        for h in cams.headers:
            example = next((c.row.get(h) for c in cams.cameras if c.row.get(h)), "")
            items.append(f"{h}   (e.g. {example[:30]})" if example else h)
        choice, ok = QInputDialog.getItem(
            self, "Which column has the IP addresses?",
            "The column with the camera IP addresses was not found automatically.\n"
            "Choose the column that holds addresses like 192.168.1.64:",
            items, 0, False,
        )
        if not ok:
            self._set_banner("⚠️ <b>Nothing was pinged:</b> no IP column is chosen. "
                             "Pick it from the <b>IP column</b> list in the toolbar.", "warn")
            return False
        col = cams.headers[items.index(choice)]
        set_ip_column(cams, col)
        self.cmb_ip.setCurrentIndex(cams.headers.index(col))
        self.model.ip_column_changed()
        self._update_file_label()
        return True

    def _check_ip_values(self) -> bool:
        cams = self.model.cams
        valid = sum(1 for c in cams.cameras if c.ip)
        if valid:
            return True
        example = next((c.raw_ip for c in cams.cameras if c.raw_ip), "")
        show_problem(
            self, "No IP addresses found",
            f"The column \"{cams.ip_column}\" has no valid IPv4 addresses"
            + (f" (example value: \"{example}\")." if example else " (all cells are empty)."),
            "Choose the column that holds addresses like 192.168.1.64 from the "
            "<b>IP column</b> list in the toolbar.",
        )
        for r in range(len(cams.cameras)):
            self.model.set_result(r, self.model.gens[r], PingResult(Status.INVALID))
        self._update_counts()
        self._set_banner("⚠️ <b>Nothing was pinged:</b> the chosen IP column has no valid addresses. "
                         "Pick another one from the <b>IP column</b> list.", "warn")
        return False

    def _ip_column_picked(self, _index: int) -> None:
        col = self.cmb_ip.currentText()
        if not self.model.cams or not col or col == self.model.cams.ip_column:
            return
        set_ip_column(self.model.cams, col)
        self.file_id += 1  # ignore results for the old column
        self.pool.clear()
        self.model.ip_column_changed()
        self.table.resizeColumnsToContents()
        self._update_file_label()
        if self.demo_mode:
            return
        if self._check_ip_values():
            self.ping_all()

    def _update_file_label(self) -> None:
        c = self.model.cams
        if not c:
            self.file_label.setText("No file loaded")
            return
        self.file_label.setText(
            f"📄 {Path(c.path).name}  |  {len(c.cameras)} cameras  |  vendor: {c.vendor}  |  "
            f"IP column: {c.ip_column or 'not chosen'}  |  MAC column: {c.mac_column or 'not found'}  |  "
            f"separator '{c.delimiter}'  |  {c.encoding}"
        )

    # -------------------------------------------------------------- pinging
    def _start(self, rows: list[int]) -> None:
        if not self.model.cams or self.demo_mode:
            return
        if not self.model.cams.ip_column and not (self._ask_ip_column() and self._check_ip_values()):
            return
        for r in rows:
            cam = self.model.cams.cameras[r]
            self.model.gens[r] += 1
            gen = self.model.gens[r]
            if not cam.ip:
                self.model.set_result(r, gen, PingResult(Status.INVALID))
                continue
            self.model.set_result(r, gen, PingResult(Status.PENDING))
            self.pool.start(PingJob(self.emitter, self.file_id, r, gen, cam.ip))
        self.round_total = self.model.counts()[Status.PENDING]
        self._update_counts()
        self._refresh_details()

    def ping_all(self) -> None:
        if self.model.cams:
            self.pool.clear()  # drop queued jobs; their rows get a new generation
            self._start(list(range(len(self.model.cams.cameras))))

    def ping_selected(self) -> None:
        rows = sorted({self.proxy.mapToSource(i).row() for i in self.table.selectionModel().selectedRows()})
        if not rows:
            self.statusBar().showMessage("Select one or more rows first (click a row; Ctrl+click for more).", 5000)
            return
        self._start(rows)

    def _auto_repeat(self) -> None:
        if self.model.cams and not self.demo_mode and self.model.counts()[Status.PENDING] == 0:
            self.ping_all()

    def _on_ping_done(self, file_id: int, row: int, gen: int, result: PingResult) -> None:
        if file_id != self.file_id:
            return
        self.model.set_result(row, gen, result)
        self._update_counts()
        if result.error and not self._ping_error_shown:
            self._ping_error_shown = True
            show_problem(self, "Ping could not run", result.error,
                         "The app uses the ping command built into Windows (ping.exe). Check that "
                         "security software does not block it, then click Re-ping all.",
                         icon=QMessageBox.Critical)
        cur = self.table.currentIndex()
        if cur.isValid() and self.proxy.mapToSource(cur).row() == row:
            self._refresh_details()

    def _update_counts(self) -> None:
        counts = self.model.counts()
        total = len(self.model.results)
        self.filter_btns[None].setText(f"All {total}")
        for s, btn in self.filter_btns.items():
            if s is not None:
                btn.setText(f"{STATUS_ICON[s]} {s.value} {counts[s]}")
        if self.demo_mode or not self.model.cams:
            self.progress.hide()
            return

        pending = counts[Status.PENDING]
        if pending and self.round_total:
            done = self.round_total - pending
            self.progress.setMaximum(self.round_total)
            self.progress.setValue(done)
            self.progress.show()
            self._set_banner(
                f"⏳ <b>Pinging… {done} of {self.round_total} done.</b> Each camera gets {PING_COUNT} pings; "
                "rows turn green, orange or red as the results arrive.", "info")
        elif self.round_total:
            self.progress.hide()
            self._set_banner(*self.summary_banner(counts))

    @staticmethod
    def summary_banner(counts: dict[Status, int], at: datetime | None = None) -> tuple[str, str]:
        at = at or datetime.now()
        up, uns, down, inv = (counts[Status.UP], counts[Status.UNSTABLE],
                              counts[Status.DOWN], counts[Status.INVALID])
        parts = [f"🟢 {up} up", f"🟠 {uns} unstable", f"🔴 {down} down"]
        if inv:
            parts.append(f"⚪ {inv} invalid IP")
        text = f"✔ <b>Finished at {at:%H:%M}:</b> " + " · ".join(parts) + ". "
        tips = []
        if down:
            tips.append("<b>Red</b> cameras did not answer: click one to see the network check.")
        if uns:
            tips.append("<b>Orange</b> cameras lose packets: check their cable or switch port.")
        if inv:
            tips.append("<b>Grey</b> rows have no valid IP in the file.")
        if not tips:
            tips.append("All cameras answered.")
        tips.append("Click a row for details, or <b>Export Excel</b> to save a report.")
        return text + " ".join(tips), ("warn" if down or uns else "ok")

    # ------------------------------------------------------ selection actions
    def _current_row(self) -> int | None:
        cur = self.table.currentIndex()
        return self.proxy.mapToSource(cur).row() if cur.isValid() else None

    def _refresh_details(self) -> None:
        r = self._current_row()
        if r is None or not self.model.cams:
            self.details.show_camera(None, None)
        else:
            self.details.show_camera(self.model.cams.cameras[r], self.model.results[r])

    def _open_web_for_index(self, index: QModelIndex) -> None:
        cam = self.model.cams.cameras[self.proxy.mapToSource(index).row()]
        if cam.ip:
            QDesktopServices.openUrl(QUrl(web_url(cam.ip, cam.http_port)))
        else:
            self.statusBar().showMessage("This row has no valid IP address, so there is no web page to open.", 5000)

    def select_ip(self, ip: str) -> None:
        for prow in range(self.proxy.rowCount()):
            src = self.proxy.mapToSource(self.proxy.index(prow, 0)).row()
            if self.model.cams.cameras[src].ip == ip:
                self.table.selectRow(prow)
                self.table.scrollTo(self.proxy.index(prow, 0))
                return

    def copy_selected_ips(self) -> None:
        rows = sorted({self.proxy.mapToSource(i).row() for i in self.table.selectionModel().selectedRows()})
        ips = [self.model.cams.cameras[r].ip for r in rows if self.model.cams.cameras[r].ip]
        if ips:
            QGuiApplication.clipboard().setText("\n".join(ips))
            self.statusBar().showMessage(f"Copied {len(ips)} IP address(es)", 3000)

    # ---------------------------------------------------------------- export
    def export_dialog(self) -> None:
        if not self.model.cams:
            return
        if self.model.counts()[Status.PENDING]:
            if QMessageBox.question(
                self, "Pinging is not finished",
                "Some cameras are still being pinged. Their status will be saved as \"Pinging\".\n\n"
                "Export anyway?") != QMessageBox.Yes:
                return
        default = f"camera_ping_{datetime.now():%Y%m%d_%H%M}.xlsx"
        start = default if self.demo_mode else str(Path(self.model.cams.path).with_name(default))
        path, _ = QFileDialog.getSaveFileName(self, "Save Excel report", start, "Excel workbook (*.xlsx)")
        if not path:
            return
        if not path.lower().endswith(".xlsx"):
            path += ".xlsx"
        try:
            export_xlsx(path, self.model.cams, self.model.results, self.model.checked)
        except PermissionError as e:
            show_problem(self, "Could not save the report",
                         f"\"{Path(path).name}\" could not be written.",
                         "The file is probably open in Excel, or the folder is read-only. "
                         "Close it in Excel, or save with another name or in another folder.",
                         f"File: {path}\n{e}")
            return
        except OSError as e:
            show_problem(self, "Could not save the report", "The file could not be written to the disk.",
                         "Choose another folder (for example Desktop or Documents) and try again.",
                         f"File: {path}\n{e}")
            return
        box = QMessageBox(QMessageBox.Information, "Report saved",
                          f"<b>The Excel report was saved.</b><br><br>{path}", QMessageBox.NoButton, self)
        open_btn = box.addButton("Open report", QMessageBox.AcceptRole)
        folder_btn = box.addButton("Open folder", QMessageBox.ActionRole)
        box.addButton(QMessageBox.Close)
        box.exec()
        if box.clickedButton() is open_btn:
            QDesktopServices.openUrl(QUrl.fromLocalFile(path))
        elif box.clickedButton() is folder_btn:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(Path(path).parent)))

    # ------------------------------------------------------------------ help
    def show_formats(self) -> None:
        QMessageBox.information(self, "Accepted file formats", FORMATS_HTML)

    def show_legend(self) -> None:
        QMessageBox.information(self, "What do the colours mean?",
                                f"<p>Every camera is pinged {PING_COUNT} times:</p>{LEGEND_HTML}")

    def show_about(self) -> None:
        QMessageBox.about(
            self, "About Camera Ping Checker",
            f"<b>Camera Ping Checker {__version__}</b><br><br>"
            "Pings IP cameras listed in CSV exports from Hikvision SADP, Bosch Configuration "
            "Manager and AXIS Device Manager.<br>It only reads and pings: it never logs in to "
            f"cameras or changes them.<br><br><a href='{GITHUB_URL}'>{GITHUB_URL}</a><br>MIT License",
        )

    # ------------------------------------------------------------------ tour
    def _demo_load(self) -> None:
        self.demo_mode = True
        self._show_list(demo_list(), ping_now=False)
        m = self.model
        now = datetime.now()
        for row, cam in enumerate(m.cams.cameras):
            res = demo_result(cam.ip)
            m.set_result(row, m.gens[row], res)
            m.checked[row] = now if res.status not in (Status.PENDING, Status.INVALID) else None
        self._update_counts()
        self.table.resizeColumnsToContents()
        self.file_label.setText("🎓 DEMO DATA (built-in example, not your file)  |  12 cameras  |  "
                                "vendor: Hikvision  |  IP column: IPv4 Address  |  MAC column: MAC Address")
        self._set_banner("🎓 <b>Demo data:</b> 12 made-up cameras with example results. "
                         "Your own file will look like this.", "demo")

    def _demo_finish_pinging(self) -> None:
        m = self.model
        for row, res in enumerate(m.results):
            if res.status == Status.PENDING:
                m.set_result(row, m.gens[row], PingResult(Status.UP, 4, 4, 2.0))
                m.checked[row] = datetime.now()
        self._update_counts()
        self._set_banner(*self.summary_banner(m.counts()))

    def start_tour(self) -> None:
        if self._tour:
            return
        self.timer.stop()
        self.chk_repeat.setChecked(False)
        if self.model.cams and not self.demo_mode:
            m = self.model
            self._before_tour = (m.cams, list(m.results), list(m.checked), self.file_id)
        else:
            self._before_tour = None
        self._demo_load()

        tb = self.toolbar.widgetForAction
        steps = [
            TourStep("Welcome to Camera Ping Checker",
                     "This app tells you <b>which IP cameras are online</b>.<br><br>"
                     "You give it the camera list exported from <b>Hikvision SADP</b>, <b>Bosch "
                     "Configuration Manager</b> or <b>AXIS Device Manager</b>. It pings every camera "
                     "and colours each row, so you can see the result at a glance.<br><br>"
                     "This tour uses <b>built-in demo data</b> (12 made-up cameras). "
                     "Use <b>Next</b> / <b>Back</b> or the arrow keys."),
            TourStep("1 · Add your camera list",
                     "Click <b>Open CSV</b> (or press <b>Ctrl+O</b>), or drag the file onto the window.<br><br>"
                     "<b>File type:</b> a <b>.csv</b> file, the one that SADP, Bosch Configuration Manager "
                     "or AXIS Device Manager exports. It must have a column with the camera IP addresses. "
                     "Comma or semicolon separators both work.<br><br>"
                     "<b>Not accepted:</b> Excel .xlsx / .xls. Save them as CSV first "
                     "(Excel: File &gt; Save As &gt; CSV UTF-8).",
                     lambda: tb(self.act_open)),
            TourStep("2 · Check what was read",
                     "After opening, this bar shows the file name, the number of cameras, the vendor "
                     "and which columns were used for the <b>IP</b> and the <b>MAC</b> address.<br><br>"
                     "If the number of cameras is not what you expect, check the export.",
                     lambda: self.file_label),
            TourStep("3 · The IP column",
                     "The column with the IP addresses is found automatically.<br><br>If the wrong one "
                     "was used (for example the gateway), choose the right column here. "
                     "The cameras are then pinged again.",
                     lambda: self.ip_box),
            TourStep("4 · Pinging starts by itself",
                     f"Each camera gets <b>{PING_COUNT} pings</b> (1 second timeout each). {MAX_PARALLEL} "
                     "cameras are checked at the same time, so 200 cameras take about 30 seconds.<br><br>"
                     "<b>Status</b> = result · <b>Replies</b> = answered pings out of 4 · "
                     "<b>Avg ms</b> = response time. Then come all the columns from your file.<br>"
                     "Hover a status to see what it means. Click a column header to sort.",
                     lambda: self.table),
            TourStep("5 · Read the colours",
                     LEGEND_HTML + "<br>The numbers count the cameras in each colour. "
                     "<b>Click a colour</b> to show only those cameras; <b>All</b> shows everything.",
                     lambda: self.filter_bar),
            TourStep("6 · When it finishes",
                     "This bar shows how far the ping is, and then the result: how many cameras are up, "
                     "unstable or down, and <b>what to check next</b>.<br><br>"
                     "The <b>🔵 Pinging</b> counter drops to 0 when everything is checked.",
                     lambda: self.banner, self._demo_finish_pinging),
            TourStep("7 · Click a camera to reach it",
                     "The panel shows the selected camera:<br>"
                     "• <b>Copy IP</b> and <b>Open web page</b> (double-clicking a row does the same)<br>"
                     "• <b>RTSP link</b> for VLC, in the vendor's format<br>"
                     "• <b>Network check</b>: whether your PC is in the camera's subnet. If not, it "
                     "tells you which IP range to add to your network adapter. This is the most common "
                     "reason a camera cannot be reached.<br><br><b>Ctrl+C</b> copies the IPs of the selected rows.",
                     lambda: self.details, lambda: self.select_ip("192.168.1.64")),
            TourStep("8 · Check again",
                     "<b>Re-ping all</b> (F5) checks every camera again.<br>"
                     "<b>Re-ping selected</b> checks only the rows you selected, for example after fixing "
                     f"one camera.<br><b>Repeat every {REPEAT_SECONDS}s</b> keeps checking by itself, useful "
                     "while you wait for a camera to come back.",
                     lambda: tb(self.act_all)),
            TourStep("9 · Save a report",
                     "<b>Export Excel</b> saves a .xlsx file with the same colours: the status, replies, "
                     "response time, the time it was checked, and every column from your file.",
                     lambda: tb(self.act_export)),
            TourStep("You are ready",
                     "Next: export your camera list as CSV and open it with <b>Open CSV</b>.<br><br>"
                     "You can run this tour again any time from <b>Help &gt; Guided tour</b> (F1). "
                     "<b>Help &gt; Accepted file formats</b> explains which files work.<br><br>"
                     "The demo data is removed when you click <b>Finish</b>."),
        ]
        self._tour = TourOverlay(self, steps, self._end_tour)

    def _end_tour(self, _completed: bool) -> None:
        self._tour = None
        self.settings.setValue("tour_done", True)
        self.demo_mode = False
        before, self._before_tour = self._before_tour, None
        self.table.clearSelection()
        if before:
            cams, results, checked, _fid = before
            self._show_list(cams, ping_now=False)
            m = self.model
            # rows that were still pinging when the tour started are not finished
            m.results = [PingResult(Status.NOT_RUN) if r.status == Status.PENDING else r for r in results]
            m.checked = checked
            m.layoutChanged.emit()
            self._update_counts()
            self._set_banner("Your file is back. Results are from before the tour; "
                             "click <b>Re-ping all</b> to check again.", "info")
        else:
            self.file_id += 1
            self.model.clear()
            self.stack.setCurrentIndex(0)
            self._set_enabled(False)
            self.cmb_ip.clear()
            self._update_file_label()
            self._update_counts()

    def closeEvent(self, event) -> None:
        self.timer.stop()
        self.file_id += 1
        self.pool.clear()
        super().closeEvent(event)


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("Camera Ping Checker")
    app.setStyle("Fusion")
    win = MainWindow(first_run_tour=len(sys.argv) <= 1)
    win.show()
    if len(sys.argv) > 1:
        win.load_file(sys.argv[1])
    return app.exec()
