"""End-to-end checks on files shaped like real SADP / Bosch / Axis exports,
with REAL pings: 127.0.0.x always answers (loopback), 192.0.2.x (TEST-NET-1,
RFC 5737) never answers. Runs on Linux and on the Windows CI runner."""

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from openpyxl import Workbook, load_workbook

from camera_ping.csvparse import FileProblem, load_csv, set_ip_column
from camera_ping.export import export_xlsx
from camera_ping.pinger import Status, ping

D = Path(__file__).parent / "fixtures" / "realistic"


def ping_all(cams):
    with ThreadPoolExecutor(32) as ex:
        return list(ex.map(lambda c: ping(c.ip), cams.cameras))


def expected(ip):
    if ip is None:
        return Status.INVALID
    if ip.startswith("127."):
        return Status.UP
    if ip.startswith("192.0.2."):
        return Status.DOWN
    return None  # e.g. 192.168.1.64 may exist on the tester's own LAN


@pytest.mark.parametrize(
    "name,vendor,ip_col,mac_col,n",
    [
        ("sadp_export.csv", "Hikvision", "IPv4 Address", "MAC Address", 5),
        ("sadp_resaved_by_excel_arabic.csv", "Hikvision", "IPv4 Address", "MAC Address", 3),
        ("bosch_config_manager_export.csv", "Bosch", "URL", "MAC address", 3),
        ("axis_device_manager_export.csv", "Axis", "Address", "MAC address", 3),
    ],
)
def test_end_to_end(name, vendor, ip_col, mac_col, n, tmp_path):
    cams = load_csv(D / name)
    assert (cams.ip_column, cams.mac_column, len(cams.cameras)) == (ip_col, mac_col, n)
    assert {c.vendor for c in cams.cameras} == {vendor}
    assert all(c.mac for c in cams.cameras)

    results = ping_all(cams)
    for cam, res in zip(cams.cameras, results):
        want = expected(cam.ip) if cam.ip else Status.INVALID
        if want is not None:
            assert res.status == want, (cam.ip, res)
        if res.status == Status.UP:
            assert res.replies == 4 and res.avg_ms is not None

    out = tmp_path / "report.xlsx"
    export_xlsx(str(out), cams, results, [None] * n)
    ws = load_workbook(out).active
    assert ws.max_row == n + 1
    assert [c.value for c in ws[1]][:5] == ["Status", "Replies", "Avg ms", "Checked at", "IP"]


def test_details_from_real_files():
    sadp = load_csv(D / "sadp_export.csv").cameras
    assert sadp[1].http_port == 8080 and sadp[0].subnet_mask == "255.0.0.0"
    assert sadp[2].model == "DS-2DE4425IW-DE(T5)"
    arabic = load_csv(D / "sadp_resaved_by_excel_arabic.csv")
    assert arabic.encoding == "cp1256" and arabic.delimiter == ";"
    assert arabic.cameras[0].row["الموقع"] == "البوابة الرئيسية"
    assert arabic.cameras[2].ip is None
    bosch = load_csv(D / "bosch_config_manager_export.csv").cameras
    assert bosch[0].name == "Main gate, north" and bosch[1].ip == "127.0.0.5"
    axis = load_csv(D / "axis_device_manager_export.csv").cameras
    assert axis[0].mac == "AC:CC:8E:F0:00:01" and axis[0].name == "Reception"


def test_no_ip_header_found_by_values_then_user_choice():
    cams = load_csv(D / "no_ip_header.csv")
    assert cams.ip_column == "Box"  # found from the values
    set_ip_column(cams, "Camera")
    assert all(c.ip is None for c in cams.cameras)


@pytest.mark.parametrize("name,title", [("empty.csv", "The file is empty"),
                                        ("header_only.csv", "No cameras in the file")])
def test_bad_files(name, title):
    with pytest.raises(FileProblem) as e:
        load_csv(D / name)
    assert e.value.title == title and e.value.message


def test_xlsx_given_instead_of_csv(tmp_path):
    p = tmp_path / "cameras.csv"  # wrong extension on purpose
    wb = Workbook()
    wb.active.append(["IPv4 Address"])
    wb.save(p)
    with pytest.raises(FileProblem) as e:
        load_csv(p)
    assert "Excel" in e.value.title and "Save As" in e.value.hint


def test_pdf_and_binary(tmp_path):
    (tmp_path / "a.pdf").write_bytes(b"%PDF-1.7 ...")
    (tmp_path / "b.bin").write_bytes(b"\x01\x00\x02\x00" * 50)
    for name in ("a.pdf", "b.bin"):
        with pytest.raises(FileProblem):
            load_csv(tmp_path / name)


def test_big_list_200_cameras(tmp_path):
    lines = ["Device Type,IPv4 Address,MAC Address"]
    for i in range(200):
        lines.append(f"DS-2CD2143G2-I,127.0.{i // 250}.{i % 250 + 1},bc-ba-c2-00-{i // 256:02x}-{i % 256:02x}")
    p = tmp_path / "big.csv"
    p.write_text("\n".join(lines))
    cams = load_csv(p)
    assert len(cams.cameras) == 200
    assert all(r.status == Status.UP for r in ping_all(cams))
