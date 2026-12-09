"""Read camera lists exported as CSV by Hikvision SADP, Bosch Configuration
Manager and AXIS Device Manager / Camera Station.

The exports differ in column names, delimiter (`,` or `;`), encoding and
sometimes in extra lines before the header, so everything here is detected
instead of assumed.
"""

from __future__ import annotations

import csv
import io
import ipaddress
import re
from dataclasses import dataclass, field
from pathlib import Path

IPV4_RE = re.compile(r"(?<![\d.])(\d{1,3}(?:\.\d{1,3}){3})(?![\d.])")
MAC_RE = re.compile(
    r"(?<![0-9A-Fa-f])"
    r"([0-9A-Fa-f]{2}(?:[:\-][0-9A-Fa-f]{2}){5}"  # aa:bb:cc:dd:ee:ff / aa-bb-...
    r"|[0-9A-Fa-f]{4}\.[0-9A-Fa-f]{4}\.[0-9A-Fa-f]{4}"  # aabb.ccdd.eeff
    r"|[0-9A-Fa-f]{12})"  # aabbccddeeff (Axis serial number)
    r"(?![0-9A-Fa-f])"
)

# Header aliases, compared after normalising (lower case, letters/digits only).
IP_ALIASES = [
    "ipv4address", "ipaddress", "ip", "ipv4", "address", "hostaddress",
    "networkaddress", "url", "connectionstring", "host",
]
MAC_ALIASES = ["macaddress", "mac", "macsn", "physicaladdress", "macaddr"]
HTTP_PORT_ALIASES = ["httpport", "webport"]
MODEL_ALIASES = ["devicetype", "model", "devicemodel", "type", "producttype", "product"]
NAME_ALIASES = ["name", "devicename", "cameraname", "upnpname", "hostname", "title"]
MASK_ALIASES = ["subnetmask", "ipv4subnetmask", "netmask", "mask"]
# Columns that hold IPs that are NOT the camera's own address.
NOT_CAMERA_IP = ("gateway", "mask", "subnet", "dns", "ipv6", "server", "edge")

ENCODINGS = ("utf-8-sig", "cp1256", "latin-1")


class FileProblem(Exception):
    """A file the app cannot use, with a message written for the user."""

    def __init__(self, title: str, message: str, hint: str = ""):
        super().__init__(f"{title}: {message}")
        self.title, self.message, self.hint = title, message, hint


SAVE_AS_CSV_HINT = (
    "Open it in Excel, then choose File > Save As > \"CSV UTF-8 (Comma delimited) (*.csv)\", "
    "and open the new .csv file here. Or export the list again from SADP, Bosch "
    "Configuration Manager or AXIS Device Manager as CSV."
)


def check_file_type(data: bytes) -> None:
    """Raise FileProblem for files that are clearly not a CSV text file."""
    if not data.strip(b" \t\r\n\x00\xef\xbb\xbf\xff\xfe"):
        raise FileProblem(
            "The file is empty",
            "This file has no content.",
            "Export the camera list again and make sure at least one device is selected "
            "(in SADP, tick the devices before clicking Export).",
        )
    if data.startswith(b"PK\x03\x04"):
        raise FileProblem(
            "This is an Excel file, not CSV",
            "The file is an Excel workbook (.xlsx). The app reads CSV files only.",
            SAVE_AS_CSV_HINT,
        )
    if data.startswith(b"\xd0\xcf\x11\xe0"):
        raise FileProblem(
            "This is an old Excel file, not CSV",
            "The file is an Excel 97-2003 workbook (.xls). The app reads CSV files only.",
            SAVE_AS_CSV_HINT,
        )
    if data.startswith(b"%PDF"):
        raise FileProblem(
            "This is a PDF file, not CSV",
            "PDF files cannot be read.",
            "Export the camera list as CSV from SADP, Bosch Configuration Manager or AXIS Device Manager.",
        )
    if not data.startswith((b"\xff\xfe", b"\xfe\xff")) and b"\x00" in data[:4096]:
        raise FileProblem(
            "This is not a text (CSV) file",
            "The file contains binary data, so it is not a CSV file.",
            "Choose the .csv file that SADP, Bosch Configuration Manager or AXIS Device Manager exported.",
        )


@dataclass
class Camera:
    row: dict[str, str]  # original columns, as in the file
    ip: str | None  # valid IPv4 or None
    raw_ip: str  # what the IP cell contained
    mac: str | None  # normalised AA:BB:CC:DD:EE:FF or None
    vendor: str  # "Hikvision" / "Axis" / "Bosch" / "Unknown"
    http_port: int = 80
    model: str = ""
    name: str = ""
    subnet_mask: str | None = None


@dataclass
class CameraList:
    path: str
    headers: list[str]
    ip_column: str | None
    mac_column: str | None
    vendor: str
    cameras: list[Camera] = field(default_factory=list)
    delimiter: str = ","
    encoding: str = "utf-8"


def normalise_header(h: str) -> str:
    return re.sub(r"[^a-z0-9]", "", h.lower())


def clean_cell(value: str | None) -> str:
    """Strip whitespace and the Excel guards exporters add: ="...", leading '."""
    if value is None:
        return ""
    v = value.strip().strip("\t")
    if v.startswith('="') and v.endswith('"'):
        v = v[2:-1]
    if v.startswith("'"):
        v = v[1:]
    return v.strip()


def extract_ipv4(value: str) -> str | None:
    for m in IPV4_RE.finditer(value or ""):
        try:
            ip = ipaddress.IPv4Address(m.group(1))
        except ValueError:
            continue
        if not ip.is_unspecified:
            return str(ip)
    return None


def normalise_mac(value: str) -> str | None:
    m = MAC_RE.search(value or "")
    if not m:
        return None
    hexdigits = re.sub(r"[^0-9A-Fa-f]", "", m.group(1)).upper()
    return ":".join(hexdigits[i : i + 2] for i in range(0, 12, 2))


def decode_bytes(data: bytes) -> tuple[str, str]:
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        return data.decode("utf-16"), "utf-16"
    for enc in ENCODINGS:
        try:
            return data.decode(enc), enc
        except UnicodeDecodeError:
            continue
    raise ValueError("Could not decode file")  # latin-1 never fails; safety net


def sniff_delimiter(text: str) -> str:
    sample = "\n".join(text.splitlines()[:20])
    counts = {d: sample.count(d) for d in (",", ";", "\t")}
    return max(counts, key=counts.get) if any(counts.values()) else ","


def _find_by_alias(headers: list[str], aliases: list[str]) -> str | None:
    norm = {h: normalise_header(h) for h in headers}
    for alias in aliases:  # alias order = priority
        for h, n in norm.items():
            if n == alias:
                return h
    return None


def _is_not_camera_ip(header: str) -> bool:
    n = normalise_header(header)
    return any(word in n for word in NOT_CAMERA_IP)


def detect_ip_column(headers: list[str], rows: list[dict[str, str]]) -> str | None:
    candidates = [h for h in headers if not _is_not_camera_ip(h)]
    col = _find_by_alias(candidates, IP_ALIASES)
    if col and any(extract_ipv4(r.get(col, "")) for r in rows):
        return col
    # Fallback: the column where most cells contain an IPv4.
    best, best_hits = None, 0
    for h in candidates:
        hits = sum(1 for r in rows if extract_ipv4(r.get(h, "")))
        if hits > best_hits:
            best, best_hits = h, hits
    return best or col


def detect_mac_column(headers: list[str], rows: list[dict[str, str]]) -> str | None:
    col = _find_by_alias(headers, MAC_ALIASES)
    if col:
        return col
    best, best_hits = None, 0
    for h in headers:
        hits = sum(1 for r in rows if normalise_mac(r.get(h, "")))
        if hits > best_hits:
            best, best_hits = h, hits
    # Require a clear majority so a random hex column is not taken as MAC.
    return best if rows and best_hits >= max(1, len(rows) // 2) else None


def detect_file_vendor(headers: list[str]) -> str:
    norm = {normalise_header(h) for h in headers}
    if {"macsn", "axisos"} & norm or any("axis" in n for n in norm):
        return "Axis"
    if {"deviceserialno", "ipv4gateway", "softwareversion"} & norm and "ipv4address" in norm:
        return "Hikvision"
    if {"connectionstring"} & norm or any("bosch" in n for n in norm):
        return "Bosch"
    return "Unknown"


BOSCH_MODEL_PREFIXES = (
    "AUTODOME", "FLEXIDOME", "DINION", "MIC", "NBN", "NBE", "NDE", "NDI", "NDV",
    "NDN", "NTI", "NUC", "NAI", "VIP", "VJT", "VG5", "BOSCH",
)
HIK_MODEL_PREFIXES = ("DS-", "IDS-", "HIKVISION")
AXIS_MODEL_PREFIXES = ("AXIS",)


def detect_row_vendor(model: str, file_vendor: str) -> str:
    m = (model or "").strip().upper()
    if m.startswith(HIK_MODEL_PREFIXES):
        return "Hikvision"
    if m.startswith(AXIS_MODEL_PREFIXES):
        return "Axis"
    if m.startswith(BOSCH_MODEL_PREFIXES):
        return "Bosch"
    return file_vendor


def _find_header_index(rows: list[list[str]]) -> int:
    """Index of the header line: the first of the first 15 lines that has a
    known IP column name. Some exports put a title or count line above it."""
    for i, row in enumerate(rows[:15]):
        norm = {normalise_header(c) for c in row}
        if norm & set(IP_ALIASES) or norm & set(MAC_ALIASES):
            return i
    for i, row in enumerate(rows[:15]):
        if sum(1 for c in row if c.strip()) >= 2:
            return i
    return 0


def parse_text(text: str, path: str = "", encoding: str = "utf-8") -> CameraList:
    delimiter = sniff_delimiter(text)
    raw_rows = list(csv.reader(io.StringIO(text), delimiter=delimiter))
    raw_rows = [r for r in raw_rows if any(c.strip() for c in r)]
    if not raw_rows:
        return CameraList(path, [], None, None, "Unknown", [], delimiter, encoding)

    hi = _find_header_index(raw_rows)
    headers: list[str] = []
    for i, h in enumerate(raw_rows[hi]):
        h = clean_cell(h) or f"Column {i + 1}"
        while h in headers:  # keep duplicate header names distinct
            h += " (2)"
        headers.append(h)

    rows: list[dict[str, str]] = []
    for r in raw_rows[hi + 1 :]:
        cells = [clean_cell(c) for c in r]
        cells += [""] * (len(headers) - len(cells))
        rows.append(dict(zip(headers, cells)))

    ip_col = detect_ip_column(headers, rows)
    mac_col = detect_mac_column(headers, rows)
    file_vendor = detect_file_vendor(headers)
    port_col = _find_by_alias(headers, HTTP_PORT_ALIASES)
    model_col = _find_by_alias(headers, MODEL_ALIASES)
    name_col = _find_by_alias(headers, NAME_ALIASES)
    mask_col = _find_by_alias(headers, MASK_ALIASES)

    cams: list[Camera] = []
    for row in rows:
        raw_ip = row.get(ip_col, "") if ip_col else ""
        port = 80
        if port_col:
            digits = re.sub(r"\D", "", row.get(port_col, ""))
            if digits and 0 < int(digits) < 65536:
                port = int(digits)
        model = row.get(model_col, "") if model_col else ""
        mask = extract_ipv4(row.get(mask_col, "")) if mask_col else None
        cams.append(
            Camera(
                row=row,
                ip=extract_ipv4(raw_ip),
                raw_ip=raw_ip,
                mac=normalise_mac(row.get(mac_col, "")) if mac_col else None,
                vendor=detect_row_vendor(model, file_vendor),
                http_port=port,
                model=model,
                name=row.get(name_col, "") if name_col else "",
                subnet_mask=mask,
            )
        )
    return CameraList(path, headers, ip_col, mac_col, file_vendor, cams, delimiter, encoding)


def set_ip_column(cams: CameraList, column: str) -> None:
    """Use another column as the camera IP (when the user picks it by hand)."""
    cams.ip_column = column
    for cam in cams.cameras:
        cam.raw_ip = cam.row.get(column, "")
        cam.ip = extract_ipv4(cam.raw_ip)


def load_csv(path: str | Path) -> CameraList:
    """Read a CSV file. Raises FileProblem (user-friendly) or OSError."""
    data = Path(path).read_bytes()
    check_file_type(data)
    text, enc = decode_bytes(data)
    cams = parse_text(text, str(path), enc)
    if not cams.headers:
        raise FileProblem("The file is empty", "No lines with data were found in the file.")
    if not cams.cameras:
        raise FileProblem(
            "No cameras in the file",
            "The file has column names but no camera rows under them.",
            "Export the list again and make sure the devices are selected before exporting.",
        )
    return cams
