"""Save the results to a colour-coded Excel file."""

from __future__ import annotations

from datetime import datetime

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter

from .csvparse import Camera, CameraList
from .pinger import PingResult, Status

STATUS_COLORS = {  # hex RGB, shared with the GUI
    Status.UP: "C8F7C5",
    Status.UNSTABLE: "FFE0B2",
    Status.DOWN: "FFCDD2",
    Status.INVALID: "E0E0E0",
    Status.PENDING: "BBDEFB",
    Status.NOT_RUN: "FFFFFF",
}

RESULT_HEADERS = ["Status", "Replies", "Avg ms", "Checked at", "IP", "MAC", "Vendor"]


def export_xlsx(
    path: str,
    cams: CameraList,
    results: list[PingResult],
    checked_at: list[datetime | None],
) -> None:
    wb = Workbook()
    ws = wb.active
    ws.title = "Cameras"

    original = list(cams.headers)
    ws.append(RESULT_HEADERS + original)
    for cell in ws[1]:
        cell.font = Font(bold=True)

    for cam, res, ts in zip(cams.cameras, results, checked_at):
        cam: Camera
        ws.append(
            [
                res.status.value,
                res.replies_text,
                res.avg_ms,
                ts.strftime("%Y-%m-%d %H:%M:%S") if ts else "",
                cam.ip or cam.raw_ip,
                cam.mac or "",
                cam.vendor,
            ]
            + [cam.row.get(h, "") for h in original]
        )
        fill = PatternFill("solid", fgColor=STATUS_COLORS[res.status])
        for cell in ws[ws.max_row]:
            cell.fill = fill

    ws.freeze_panes = "A2"
    ws.auto_filter.ref = ws.dimensions
    for i, column in enumerate(ws.columns, start=1):
        width = max(len(str(c.value or "")) for c in column)
        ws.column_dimensions[get_column_letter(i)].width = min(max(10, width + 2), 50)

    wb.save(path)
