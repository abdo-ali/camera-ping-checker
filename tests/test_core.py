from datetime import datetime
from pathlib import Path

import pytest
from openpyxl import load_workbook

from camera_ping.access import LocalAddress, check_subnet, rtsp_urls, web_url
from camera_ping.csvparse import load_csv, normalise_mac, parse_text, set_ip_column
from camera_ping.export import STATUS_COLORS, export_xlsx
from camera_ping.pinger import (
    PingResult,
    Status,
    parse_unix_output,
    parse_windows_output,
    ping,
    status_for,
)

FIX = Path(__file__).parent / "fixtures"


# ---------------------------------------------------------------- CSV parsing
def test_sadp():
    cl = load_csv(FIX / "sadp_sample.csv")
    assert cl.vendor == "Hikvision"
    assert cl.ip_column == "IPv4 Address"  # not "IPv4 Gateway"
    assert cl.mac_column == "MAC Address"
    c0, c1, c2 = cl.cameras
    assert (c0.ip, c0.mac, c0.http_port) == ("10.16.5.19", "C0:56:E3:00:00:01", 80)
    assert c1.http_port == 8080
    assert c2.http_port == 80  # "N/A" -> default
    assert c0.subnet_mask == "255.255.255.0"
    assert c0.vendor == "Hikvision"
    assert c0.model == "DS-2CD2143G2-I"


def test_bosch_semicolon_and_url_column():
    cl = load_csv(FIX / "bosch_semicolon.csv")
    assert cl.delimiter == ";"
    assert cl.ip_column == "URL"
    ips = [c.ip for c in cl.cameras]
    assert ips == ["172.20.0.11", "172.20.0.12", None]
    assert cl.cameras[0].vendor == "Bosch"  # from FLEXIDOME model
    assert cl.cameras[0].mac == "00:07:5F:00:00:11"
    assert cl.cameras[0].name == "Gate cam"


def test_axis_mac_sn():
    cl = load_csv(FIX / "axis_acc.csv")
    assert cl.vendor == "Axis"
    assert cl.ip_column == "IP"
    assert cl.mac_column == "Mac/Sn"
    assert cl.cameras[0].mac == "AC:CC:8E:00:00:21"
    assert cl.cameras[0].name == "Main entrance"


def test_utf16_and_title_line(tmp_path):
    text = "Total number of online devices: 1\nDevice Type,IPv4 Address,MAC Address\nDS-2CD1,10.0.0.9,aa-bb-cc-dd-ee-ff\n"
    p = tmp_path / "x.csv"
    p.write_bytes(text.encode("utf-16"))
    cl = load_csv(p)
    assert cl.encoding == "utf-16"
    assert cl.cameras[0].ip == "10.0.0.9"
    assert cl.cameras[0].mac == "AA:BB:CC:DD:EE:FF"


def test_excel_guarded_cells_and_arabic_cp1256(tmp_path):
    text = 'الاسم,IP Address\r\nكاميرا 1,="10.1.1.5"\r\nكاميرا 2,\t10.1.1.6\r\n'
    p = tmp_path / "a.csv"
    p.write_bytes(text.encode("cp1256"))
    cl = load_csv(p)
    assert [c.ip for c in cl.cameras] == ["10.1.1.5", "10.1.1.6"]
    assert cl.cameras[0].row["الاسم"] == "كاميرا 1"


def test_unknown_headers_fallback_and_manual_pick():
    cl = parse_text("a,b,c\nx,10.0.0.1,1\ny,10.0.0.2,2\n")
    assert cl.ip_column == "b"
    set_ip_column(cl, "a")
    assert cl.cameras[0].ip is None
    set_ip_column(cl, "b")
    assert cl.cameras[1].ip == "10.0.0.2"


def test_invalid_ip_values():
    cl = parse_text("IP\n300.1.1.1\nabc\n0.0.0.0\n10.0.0.1\n")
    assert [c.ip for c in cl.cameras] == [None, None, None, "10.0.0.1"]


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("aa:bb:cc:dd:ee:ff", "AA:BB:CC:DD:EE:FF"),
        ("AABB.CCDD.EEFF", "AA:BB:CC:DD:EE:FF"),
        ("ACCC8E123456", "AC:CC:8E:12:34:56"),
        ("not a mac", None),
    ],
)
def test_normalise_mac(raw, expected):
    assert normalise_mac(raw) == expected


# -------------------------------------------------------------- ping parsing
WIN_EN = b"""
Pinging 10.0.0.5 with 32 bytes of data:
Reply from 10.0.0.5: bytes=32 time=3ms TTL=64
Reply from 10.0.0.5: bytes=32 time<1ms TTL=64
Request timed out.
Reply from 10.0.0.1: Destination host unreachable.
"""
# Arabic Windows output in the console code page (cp720)
WIN_AR = (
    "الرد من 10.0.0.5: البايتات=32 الوقت=12 مللي ثانية TTL=64\r\n"
    "الرد من 10.0.0.5: البايتات=32 الوقت<1 مللي ثانية TTL=64\r\n"
).encode("cp720")
LINUX = b"""PING 10.0.0.5 (10.0.0.5) 56(84) bytes of data.
64 bytes from 10.0.0.5: icmp_seq=1 ttl=64 time=0.420 ms
64 bytes from 10.0.0.5: icmp_seq=2 ttl=64 time=0.580 ms
"""


def test_windows_english():
    assert parse_windows_output(WIN_EN) == (2, [3.0, 1.0])


def test_windows_arabic():
    assert parse_windows_output(WIN_AR) == (2, [12.0, 1.0])


def test_windows_ttl_expired_is_not_reply():
    assert parse_windows_output(b"Reply from 10.0.0.1: TTL expired in transit.") == (0, [])


def test_linux():
    assert parse_unix_output(LINUX) == (2, [0.42, 0.58])


def test_status_for():
    assert status_for(4, 4) == Status.UP
    assert status_for(2, 4) == Status.UNSTABLE
    assert status_for(0, 4) == Status.DOWN


def test_ping_real_loopback_and_invalid():
    assert ping("127.0.0.1", count=2).status == Status.UP
    assert ping(None).status == Status.INVALID


# -------------------------------------------------------------------- access
def test_urls():
    assert web_url("10.0.0.1", 80) == "http://10.0.0.1"
    assert web_url("10.0.0.1", 8080) == "http://10.0.0.1:8080"
    assert rtsp_urls("10.0.0.1", "Axis") == [("Axis", "rtsp://10.0.0.1/axis-media/media.amp")]
    assert len(rtsp_urls("10.0.0.1", "Unknown")) == 3


def test_subnet_check():
    local = [LocalAddress("Ethernet", "192.168.1.10", 24)]
    assert check_subnet("192.168.1.64", None, local).same_subnet
    bad = check_subnet("10.16.5.19", "255.255.255.0", local)
    assert not bad.same_subnet and "10.16.5.0/24" in bad.message
    routed = check_subnet("10.16.5.19", None, local, reachable=True)
    assert "router" in routed.message


# -------------------------------------------------------------------- export
def test_export_xlsx(tmp_path):
    cl = load_csv(FIX / "sadp_sample.csv")
    results = [PingResult(Status.UP, 4, 4, 1.5), PingResult(Status.UNSTABLE, 2, 4, 3.0), PingResult(Status.DOWN)]
    out = tmp_path / "r.xlsx"
    export_xlsx(str(out), cl, results, [datetime(2026, 12, 9, 10, 0)] * 3)
    ws = load_workbook(out).active
    assert ws["A1"].value == "Status" and ws["E2"].value == "10.16.5.19"
    assert ws["B3"].value == "2/4"
    assert ws["A4"].fill.fgColor.rgb.endswith(STATUS_COLORS[Status.DOWN])
    assert ws.max_row == 4
