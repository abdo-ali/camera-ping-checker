# Camera Ping Checker

**Find out which IP cameras are online, without checking each one by hand.**

Export your camera list from **Hikvision SADP**, **Bosch Configuration Manager** or
**AXIS Device Manager**, then open it in this app. It reads every camera's IP and MAC,
pings all of them and colours each row by the result. You can tell which cameras work
from the colours alone. Click any camera to see how to reach it: its web page, its
RTSP stream URL, and whether your PC is on the same network.

![Main window](docs/screenshots/02_main.png)

> Windows 10/11 · single `.exe` · no install · read-only (it never logs in to or changes a camera)

[**⬇ Download CameraPingChecker.exe**](https://github.com/abdo-ali/camera-ping-checker/releases/latest/download/CameraPingChecker.exe)

---

## Contents

- [What it does](#what-it-does)
- [Download and install](#download-and-install)
- [Guided tour](#guided-tour)
- [What you need](#what-you-need)
- [Step-by-step use](#step-by-step-use)
- [Exporting the CSV from each tool](#exporting-the-csv-from-each-tool)
- [Colours and statuses](#colours-and-statuses)
- [The camera details panel](#the-camera-details-panel)
- [Excel report](#excel-report)
- [Keyboard and mouse shortcuts](#keyboard-and-mouse-shortcuts)
- [Supported CSV formats](#supported-csv-formats)
- [Error messages](#error-messages)
- [Troubleshooting](#troubleshooting)
- [Run from source / build it yourself](#run-from-source--build-it-yourself)
- [Project layout](#project-layout)
- [ملخص بالعربي](#ملخص-بالعربي)

---

## What it does

| Feature | Details |
|---|---|
| Reads camera lists | CSV exports from Hikvision SADP, Bosch Configuration Manager and AXIS Device Manager / AXIS Camera Station. Finds the IP and MAC columns by itself. |
| Pings every camera | 4 pings per camera, 1 second timeout each. Up to 32 cameras are pinged at once, so 200 cameras take about 30 seconds. |
| Colours every row | Green = up, orange = unstable, red = down, grey = bad IP in the file, blue = still pinging. |
| Shows how to reach a camera | Copy the IP, open the web page, copy the RTSP URL, and check whether your PC is in the camera's subnet (if not, it tells you which IP range to add). |
| Filters and search | Click a colour to show only those cameras. Search by IP, MAC, name or model. |
| Re-check | Re-ping all, re-ping the selected rows, or repeat every 60 seconds by itself. |
| Excel report | Saves a colour-coded `.xlsx` file with the result and every original column. |
| Guided tour | Walks you through every part of the window with built-in demo data. Opens on first start; run it again any time with `F1`. |
| Clear error messages | Each message says what went wrong and **what to do** (for example: "This is an Excel file, not CSV: save it as CSV UTF-8"). |

The app only **reads the file and sends ping**. It does not log in to cameras, store
passwords or change camera settings.

---

## Download and install

1. Download **[CameraPingChecker.exe](https://github.com/abdo-ali/camera-ping-checker/releases/latest/download/CameraPingChecker.exe)**
   (about 40 MB). All versions are on the [Releases page](https://github.com/abdo-ali/camera-ping-checker/releases).
2. Put it anywhere (Desktop, USB stick…) and double-click it.

There is no installer. Nothing else needs to be downloaded.

**First run:**
- **Windows SmartScreen** may show "Windows protected your PC" because the exe is not
  signed. Click **More info**, then **Run anyway**.
- The first start takes a few seconds. The single exe unpacks itself to a temp folder.

---

## Guided tour

The first time you start the app, a short tour (11 steps) explains how it works. It
darkens the window, lights up one part at a time and explains it. The tour uses
**built-in demo data** (12 made-up cameras), so you see every colour before you have a
file. Your own data is not touched: if a file was open, it comes back when the tour ends.

The tour covers:

1. What the app is for
2. **How to add the file**: Open CSV or drag and drop; which file type (CSV from SADP / Bosch / Axis); what is not accepted (Excel .xlsx)
3. **How to check what was read**: file name, number of cameras, vendor, IP and MAC columns in the bottom bar
4. Choosing a different IP column
5. **How pinging works**: 4 pings each, 32 at once, the table columns
6. **What the colours mean** and how to filter by colour
7. **What you see when it finishes**: the result bar with counts and what to check next
8. The camera panel: copy IP, web page, RTSP link, network check
9. Re-ping and auto-repeat
10. Excel report
11. What to do next

Use **Next / Back**, the arrow keys, or **Esc** to close. Run it again from
**Help > Guided tour** or with `F1`.

| Welcome | Adding the file |
|---|---|
| ![Tour: welcome](docs/screenshots/07_tour_welcome.png) | ![Tour: open file](docs/screenshots/08_tour_open_file.png) |
| **Colours** | **Camera panel** |
| ![Tour: colours](docs/screenshots/09_tour_colours.png) | ![Tour: details](docs/screenshots/10_tour_details.png) |

---

## What you need

| Needed | Why | Included? |
|---|---|---|
| Windows 10 or 11, 64-bit | Runs the exe | — |
| A camera list as CSV | Input file | Export it from SADP / Bosch / Axis ([how](#exporting-the-csv-from-each-tool)) |
| Network connection to the cameras | To ping them | — |
| `ping.exe` | Used for pinging | ✅ Built into Windows |
| Python, Qt, Excel libraries | Run the app | ✅ Bundled inside the exe |
| A web browser | "Open web page" button | ✅ Your default browser |
| Excel or LibreOffice Calc | To open the exported report | Optional |
| VLC (or any RTSP player) | To play the copied RTSP URL | Optional |

No administrator rights are needed.

---

## Step-by-step use

**1. Start the app.** The start screen explains the steps and the colours, with
buttons to open a file or take the tour. (The very first time, the guided tour opens by itself.)

![Start screen](docs/screenshots/01_start.png)

**2. Open the CSV.** Click **📂 Open CSV** (or press `Ctrl+O`), or drag the file onto the
window. Check the bottom bar: it shows the file name, the number of cameras, the vendor,
and which columns were used for the IP and MAC addresses.

Pinging starts by itself. While it runs, a blue bar above the table says
*"Pinging… 37 of 200 done"*, and a progress bar shows in the bottom-right corner. Rows
change colour as their results arrive.

**What you see when it finishes:** the bar changes to a summary, for example
*"✔ Finished at 10:41: 🟢 150 up · 🟠 5 unstable · 🔴 12 down · ⚪ 2 invalid IP"*. It also
says what to check next. The bar is green when every camera answered, and orange when
some did not.

**3. Read the colours.** Each row turns green, orange or red when its ping finishes.
Click the **Status** column header to sort, so problem cameras come first.

**4. Click a camera** to see its details on the right: copy IP, open web page, RTSP URL
and the network check. Double-clicking a row opens the camera's web page.

**5. Filter.** Click **🔴 Down** to see only the cameras that did not answer. Click **All**
to go back.

![Only the cameras that are down](docs/screenshots/05_filter_down.png)

**6. Re-check.**
- **🔄 Re-ping all** (`F5`): pings every camera again.
- **Re-ping selected**: pings only the selected rows. Use this after you fix one camera.
- **Repeat every 60s**: re-pings everything each minute until you untick it.

**7. Save a report.** Click **📊 Export Excel**.

---

## Exporting the CSV from each tool

| Tool | How to export |
|---|---|
| **Hikvision SADP** | Tick the devices (or tick the header box for all), click **Export**, choose a file name and folder, then **Confirm**. SADP saves a `.csv` file. |
| **Bosch Configuration Manager** | Open **Table View**, then click the export button on the navigation bar to save the table as `.csv`. The columns depend on the tab that is open. The tab with IP and MAC addresses is the most useful. |
| **AXIS Device Manager / AXIS Camera Station** | In the device list, use **Export device list** to save a `.csv`. (The small *AXIS IP Utility* cannot export.) |

Any other CSV also works if it has a column with IP addresses. See
[Supported CSV formats](#supported-csv-formats).

---

## Colours and statuses

| Colour | Status | Meaning | What to do |
|---|---|---|---|
| 🟢 Green | **Up** | 4 of 4 pings answered | Camera is reachable |
| 🟠 Orange | **Unstable** | 1 to 3 of 4 pings answered (packet loss) | Check the cable, PoE switch port or Wi-Fi link |
| 🔴 Red | **Down** | No answer | Camera is off, disconnected, in another subnet, or blocks ping |
| ⚪ Grey | **Invalid IP** | The IP cell in the file is empty or not a valid IPv4 | Fix the file, or pick another IP column |
| 🔵 Blue | **Pinging** | Waiting for the result | Wait a few seconds |

The table also shows **Replies** (for example `3/4`) and **Avg ms** (average response time).

> A camera's own **Status (file)** column (for example "Active" in SADP) shows its state
> *when you exported the file*. The coloured **Status** column is the live ping result.

---

## The camera details panel

Click a row to see:

- **Status, IP, MAC, vendor, model, HTTP port**
- **Copy IP**: copies the IP to the clipboard.
- **Open web page**: opens `http://IP` (or `http://IP:port` when the file has a different
  HTTP port) in your browser.
- **RTSP stream URL** for the vendor, with a Copy button. Paste it into VLC
  (*Media > Open Network Stream*). The camera will ask for its username and password.

  | Vendor | RTSP URL |
  |---|---|
  | Hikvision | `rtsp://IP:554/Streaming/Channels/101` |
  | Axis | `rtsp://IP/axis-media/media.amp` |
  | Bosch | `rtsp://IP/rtsp_tunnel` |

  If the vendor is unknown, all three are shown.
- **Network check**: compares the camera's IP with your PC's network adapters.

| Same subnet | Different subnet |
|---|---|
| ![Same subnet](docs/screenshots/03_details_same_subnet.png) | ![Different subnet](docs/screenshots/04_details_other_subnet.png) |

When your PC is not in the camera's subnet, the panel names the IP range to add to your
network adapter. In Windows: *Network Connections > your adapter > Properties > IPv4 >
Advanced > IP addresses > Add*. Pick an IP that no other device uses. This is the most
common reason a new camera (for example one still on the Hikvision default
`192.168.1.64`) cannot be reached.

- **All fields from the file**: every column of that row, as exported.

---

## Excel report

**📊 Export Excel** saves a `.xlsx` file. Each row has the same colour as in the app.

Columns: `Status`, `Replies`, `Avg ms`, `Checked at`, `IP`, `MAC`, `Vendor`, then every
column from the original CSV. The header row is frozen and has filters.

![Excel report](docs/screenshots/06_excel_export.png)

---

## Keyboard and mouse shortcuts

| Action | Shortcut |
|---|---|
| Open CSV | `Ctrl+O` or drag the file onto the window |
| Re-ping all | `F5` |
| Export Excel | `Ctrl+S` |
| Guided tour | `F1` |
| Copy IPs of the selected rows | `Ctrl+C` |
| Open the camera's web page | Double-click the row |
| Sort | Click a column header |
| Select several rows | `Ctrl`+click or `Shift`+click |

---

## Supported CSV formats

The app detects everything automatically and shows what it found in the status bar
(vendor, IP column, MAC column, delimiter, encoding).

| | Supported |
|---|---|
| Delimiter | `,` `;` or Tab (Excel in some regions saves with `;`) |
| Encoding | UTF-8 (with or without BOM), UTF-16, Windows-1256 (Arabic), Latin-1 |
| Title lines | Extra lines above the header row are skipped |
| IP column names | `IPv4 Address`, `IP Address`, `IP`, `Address`, `URL`, `ConnectionString`, `Host`… Gateway, subnet mask, DNS and IPv6 columns are ignored. |
| IP values | `10.0.0.5`, `https://10.0.0.5`, `10.0.0.5:80`, `="10.0.0.5"` |
| MAC column names | `MAC Address`, `MAC`, `Mac/Sn`, `Physical Address` |
| MAC values | `aa-bb-cc-dd-ee-ff`, `AA:BB:CC:DD:EE:FF`, `aabb.ccdd.eeff`, `AABBCCDDEEFF` (Axis serial = MAC) |
| Vendor | From the column names, and per row from the model (`DS-…` Hikvision, `AXIS …` Axis, `FLEXIDOME`/`AUTODOME`/`DINION`… Bosch) |

If the wrong IP column was picked, choose the right one in the **IP column** list in
the toolbar. The app then pings again.

Example files: [`tests/fixtures/`](tests/fixtures/).

---

## Error messages

Every message says **what happened** (in bold), then **what to do**. Technical details
(file path, system error) are under **Show Details…**.

![Example error message](docs/screenshots/11_error_excel.png)

| Message | When | What to do |
|---|---|---|
| **This is an Excel file, not CSV** | An `.xlsx` workbook was opened (even if renamed to `.csv`) | In Excel: *File > Save As > CSV UTF-8*, then open the new file |
| **This is an old Excel file, not CSV** | An `.xls` workbook | Same as above |
| **This is a PDF file, not CSV** / **This is not a text (CSV) file** | Wrong kind of file | Open the `.csv` that SADP / Bosch / Axis exported |
| **The file is empty** | The file has no content | Export again with the devices selected |
| **No cameras in the file** | Column names but no rows | Export again with the devices selected |
| **File not found** | The file was moved or deleted | Open it from its new place |
| **Cannot open the file** | The file is open in Excel, or access is denied | Close it in Excel; copy network files to your PC first |
| **This is a folder** | A folder was dropped on the window | Open the `.csv` file inside it |
| **Which column has the IP addresses?** | No IP column found | Choose the column from the list |
| **No IP addresses found** | The chosen column has no valid IPv4 | Pick another column in **IP column** |
| **Ping could not run** | `ping.exe` is blocked | Allow it in your security software, then **Re-ping all** |
| **Pinging is not finished** | Export while pinging | Wait, or export anyway (those rows are saved as "Pinging") |
| **Could not save the report** | The `.xlsx` is open in Excel, or the folder is read-only | Close it in Excel, or save with another name or folder |

---

## Troubleshooting

| Problem | Cause and fix |
|---|---|
| "Windows protected your PC" | The exe is not code-signed. Click **More info**, then **Run anyway**. |
| Antivirus blocks or deletes the exe | Some antivirus tools flag PyInstaller exes by mistake. Allow the file, or [run from source](#run-from-source--build-it-yourself). |
| Every camera is red | Your PC is not in the cameras' subnet (see the network check), the cable or VPN is down, or a firewall blocks ICMP. |
| Camera is red but its web page opens | The camera or a firewall blocks ping (ICMP). Some sites turn ICMP off. |
| "IP column not found" | The file has no column with known IP names. Pick it from the **IP column** list. |
| Arabic or other text looks broken | Save the CSV as *CSV UTF-8* from Excel and open it again. |
| Export fails | The target `.xlsx` is open in Excel. Close it, or save with another name. |

---

## Run from source / build it yourself

Needs **Python 3.10+**. Libraries (from [`requirements.txt`](requirements.txt)):
[`PySide6-Essentials`](https://pypi.org/project/PySide6-Essentials/) (Qt GUI) and
[`openpyxl`](https://pypi.org/project/openpyxl/) (Excel export).

**Windows**

```bat
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
.venv\Scripts\python main.py
```

**Linux (Ubuntu)**

```bash
sudo apt install python3-venv libxcb-cursor0
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python main.py
```

You can also pass a file to open: `python main.py cameras.csv`

**Tests**

```bash
.venv/bin/pip install pytest
.venv/bin/python -m pytest
```

38 tests. They also run on Windows in GitHub Actions before every build:

- **Parsing**: SADP, Bosch and Axis column sets; `,` and `;`; UTF-8, UTF-16 and Arabic
  Windows-1256 files; Excel-guarded cells; English and Arabic Windows ping output.
- **End to end with real pings**
  ([`tests/fixtures/realistic/`](tests/fixtures/realistic/)): files shaped like real exports
  (a SADP export, the same file re-saved by Excel on Arabic Windows, a Bosch Configuration
  Manager export, an AXIS Device Manager export). Their addresses are chosen so the
  result is known: `127.0.0.x` always answers, and `192.0.2.x` (a documentation range that is
  never routed) never answers. A 200-camera list is also pinged.
- **Bad files**: empty, header only, `.xlsx` renamed to `.csv`, PDF, binary, missing file, folder.
- **GUI (off-screen)**: open a file and wait for the real pings and the summary bar; error
  messages; choosing the IP column; walking the whole tour and getting your file back.

**Build the Windows exe**

- **On GitHub (no Windows PC needed):** open *Actions > Build Windows exe > Run workflow*.
  The exe appears as a downloadable artifact of that run. Pushing a tag such as `v1.1.0`
  also builds it and attaches it to a new release:

  ```bash
  git tag v1.1.0 && git push origin v1.1.0
  ```

- **On a Windows PC:**

  ```bat
  .venv\Scripts\pip install pyinstaller
  .venv\Scripts\pyinstaller --onefile --windowed --name CameraPingChecker main.py
  ```

  The result is `dist\CameraPingChecker.exe`.

**Screenshots** in this README are made from demo data (fake IPs) with:

```bash
QT_QPA_PLATFORM=offscreen .venv/bin/python tools/make_screenshots.py
```

---

## Project layout

```
main.py                      entry point
camera_ping/
  csvparse.py                read CSV, detect delimiter/encoding/columns/vendor
  pinger.py                  run ping, count replies by "TTL=" (works in any Windows language)
  demo.py                    built-in demo cameras used by the guided tour
  tour.py                    guided tour overlay
  access.py                  web URL, RTSP URLs, same-subnet check
  export.py                  coloured Excel export
  app.py                     PySide6 window
tests/                       pytest tests (parsing, real-ping end to end, GUI)
tests/fixtures/realistic/    fake files shaped like real SADP / Bosch / Axis exports
tools/make_screenshots.py    regenerates docs/screenshots
.github/workflows/           builds the Windows exe
```

> **Privacy:** `.gitignore` blocks `*.csv` and `*.xlsx` (except the fake samples in
> `tests/fixtures/`). Real camera lists hold site IPs, MACs and serial numbers. Do not
> commit them or attach them to public issues.

---

## ملخص بالعربي

**Camera Ping Checker** برنامج ويندوز بيعرّفك الكاميرات الشغالة من الواقعة. بتصدّر قائمة الكاميرات CSV من
**SADP** (هيكفيجن) أو **Bosch Configuration Manager** أو **AXIS Device Manager** وتفتحها فيه. البرنامج
بيطلّع الـ IP والـ MAC لكل كاميرا، ويعمل لكل واحدة 4 ping، ويلوّن الصف حسب النتيجة:

🟢 شغالة (4/4) · 🟠 غير مستقرة (1-3 من 4) · 🔴 مش شغالة (0) · ⚪ IP غلط في الملف · 🔵 جاري الفحص

لما تضغط على كاميرا يظهرلك: نسخ الـ IP، وفتح صفحة الكاميرا في المتصفح، ورابط RTSP حسب الشركة، وفحص هل جهازك على
نفس الـ subnet بتاعها. ولو مش على نفس الـ subnet، بيقولك تضيف IP من أنهي رينج على كارت الشبكة.

**التثبيت:** نزّل [`CameraPingChecker.exe`](https://github.com/abdo-ali/camera-ping-checker/releases/latest/download/CameraPingChecker.exe)
وشغّله على طول. مش محتاج تثبيت ولا Python ولا أي مكتبات، كله جوه الملف. لو ظهرت رسالة SmartScreen
اضغط *More info* وبعدين *Run anyway*.

**الجولة التعريفية:** أول مرة تفتح البرنامج بتظهر جولة من 11 خطوة على بيانات تجريبية. بتشرح إزاي تضيف الملف وإيه
نوعه، وإيه معنى الألوان، وهتشوف إيه لما الفحص يخلص. وتقدر ترجعلها في أي وقت بزرار `F1`. ورسائل الخطأ كلها
بتقول المشكلة إيه وتعمل إيه عشان تحلها.

**الاستخدام:** افتح ملف الـ CSV أو اسحبه على نافذة البرنامج، والفحص بيبدأ لوحده. اضغط على لون معين عشان يظهرلك
الكاميرات اللي بالحالة دي بس، واضغط **Export Excel** عشان تحفظ تقرير ملوّن.

البرنامج بيقرا الملف ويعمل ping بس. مش بيعمل login على الكاميرات ومش بيغيّر أي إعدادات فيها.

---

License: [MIT](LICENSE)
