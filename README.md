# Camera Ping Checker

Windows tool for checking a list of IP cameras. Open the CSV exported by
**Hikvision SADP**, **Bosch Configuration Manager** or **AXIS Device Manager**.
The app pings every camera and colours each row by the result.

| Colour | Status | Meaning |
|---|---|---|
| 🟢 green | Up | 4 of 4 pings answered |
| 🟠 orange | Unstable | 1 to 3 pings answered (packet loss) |
| 🔴 red | Down | no answer |
| ⚪ grey | Invalid IP | IP cell empty or not a valid IPv4 |
| 🔵 blue | Pinging | waiting for the result |

## Download

Get `CameraPingChecker.exe` from the [Releases](../../releases) page. No install needed.
Windows SmartScreen may warn on first run: click **More info**, then **Run anyway**.

## Use

1. Export the camera list as CSV:
   - **SADP**: tick the devices, then click **Export**.
   - **Bosch Configuration Manager**: open **Table View**, then export as `.csv`.
   - **AXIS Device Manager**: choose **Export device list**.
2. Open the CSV in the app (or drag it onto the window). Pinging starts by itself.
3. Click a row to see:
   - copy IP, and open the camera's web page (double-click a row does the same)
   - the RTSP URL for that vendor
   - whether your PC is in the camera's subnet, and which IP to add if not
4. Click a colour button to show only those cameras. Use **Export Excel** to save a coloured report.

The IP and MAC columns are detected automatically. If the wrong column is
picked, choose the right one in the **IP column** list.

The app only reads and pings. It never logs in to cameras and never changes their settings.

## Run from source (Windows or Linux)

```bash
python -m venv .venv
.venv/bin/pip install -r requirements.txt   # Windows: .venv\Scripts\pip
.venv/bin/python main.py
```

Tests: `pip install pytest && python -m pytest`

## Build the exe

GitHub Actions builds it on a Windows runner: open **Actions > Build Windows exe > Run workflow**.
To attach the exe to a release, push a tag:

```bash
git tag v1.0.0 && git push origin v1.0.0
```
