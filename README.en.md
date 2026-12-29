# LabDesk · Electronics Lab Desk Terminal

[中文](README.md) | **English**

LabDesk is a toolkit for electronics workbenches. The RK3566 touchscreen handles stock-in, part lookup, circuit calculations, document viewing, and reminders. The Windows app syncs data and sends documents. The standalone Studio app edits and runs code on the board.

The system has three parts:

| Component | Runs on | Stack | Responsibility |
| --- | --- | --- | --- |
| **Board** | RK3566 dev board (Ubuntu 22.04 ARM64) | Python 3.10 + PyQt5 | Touch UI, SQLite data hub, Bluetooth/HTTP services, component web app |
| **Desktop** | Windows x64 | C++17 + Qt 6 Widgets | Collects PC metrics, syncs music, edits schedules, pushes settings and themes to the board |
| **Studio** | Windows x64 | Python 3.9 + PyQt5 | Remote board development over SSH / Bluetooth / serial, single-file run and file management |

The board is the single source of truth. When Windows is off or disconnected, the touchscreen and the web UI keep working on their own.

![The board running the home screen](docs/photos/device-home.jpg)

![Desktop overview and music](docs/screenshots/desktop-overview.png)

| Board home | Workbench | Daily assistant |
| --- | --- | --- |
| ![](docs/screenshots/board-home.png) | ![](docs/screenshots/board-bench.png) | ![](docs/screenshots/board-daily.png) |

| Voice assistant | Device status | Component web UI |
| --- | --- | --- |
| ![](docs/photos/voice-assistant.jpg) | ![](docs/screenshots/board-device-status.png) | ![](docs/screenshots/web-inventory-desktop.png) |

**Studio development terminal**

![Studio development terminal](docs/screenshots/studio-terminal.png)

> Screenshots are from the current UI; some use sample data. See [docs/screenshots/](docs/screenshots/) for more.

## Features

### Component records and web access

- **Scan to stock in**: a GM65 scanner reads LCSC QR codes, matches existing records and appends stock-in history. Continuous batch scanning is supported.
- **Web management**: browse from a phone or PC browser, filter by drawer location, search, inspect details, delete. Login uses a 4–12 digit access code.
- **Automatic datasheet enrichment**: a background job pulls images, specs and datasheets from LCSC, accepts only official HTTPS domains, and caps PDFs at 80 MiB.
- **Voice part lookup**: say things like "ten K resistor" or "zero six zero three, one hundred nanofarad" in Chinese. The parser fixes homophones and spoken numerals, then infers category, parameters and package before searching.
- **Manual stock-in and history** are available on the touchscreen and web interface. Batch scanning skips duplicate labels and supports pausing or switching drawers. Records show the latest stock-in quantity and retain earlier entries in the history.

### Workbench and document transfer

- Open Workbench from the board's bottom bar or the Experiment scene. It has three tabs for electronics tools, part lookup, and documents.
- Offline tools include resistor color bands, SMD resistor and capacitor markings, LED series resistance, and HEX/BIN/DEC/ASCII conversion. The voltage divider recommends resistor values from input and target voltages, or calculates output from the upper and lower resistances. Use a result to find matching parts and drawer locations.
- Touchscreen, web, and voice searches share matching rules for part type, model, value, and package.
- Send PDF, PNG/JPG, TXT, and Markdown files from Windows over a reachable LAN or Bluetooth. Transfers support resuming. The board can pan and zoom images and PDFs, and page through PDFs using `poppler-utils`. The Markdown viewer renders documents and loads referenced web images into memory on demand when online.

### Daily assistant

- **Pomodoro**: multiple focus profiles, accurate to the second. Water and stand-up reminders that fall due during focus are deferred and merged into the break.
- **Calendar and schedule**: Gregorian and lunar dates, holidays, countdowns, daily focus totals. Schedules and to-dos sync between both ends.
- **Offline edits and reminders**. Windows queues changes to schedules and to-dos and syncs on reconnect. Users can resolve conflicting versions. The board groups overdue reminders from offline edits. Windows shows silent pop-ups in the lower-right corner and skips them while a foreground app is fullscreen.
- **Life reminders**: independent switches for water and movement, night do-not-disturb, adjustable alert volume.
- **Voice assistant**: long-press the home pet to ask about weather, inventory, machine readings, or to start a pomodoro. Speech recognition runs on-device by default and audio never leaves the board; DeepSeek API is optional. Deleting schedules and sensitive settings requires on-screen confirmation.

### Dual-machine monitoring

- **Windows**: CPU, memory, GPU, GPU temperature, network throughput, plus QQ Music playback state and cover art.
- **RK3566**: CPU, GPU, real NPU load (read from rknpu debugfs, not the devfreq load that always reads 100%), memory, temperature.
- Curves keep the last 60 samples; tap a card for details.
- Select Bluetooth-first, Bluetooth-only, or LAN for Windows sync. Play, pause, and skip QQ Music tracks from the board. Adjust Windows system volume and board speaker volume separately.

### Adaptive home screen and scenes

- The home screen shows PC metrics, today's schedule, recent stock-in entries, or a focus countdown according to connection and focus state and time of day. The daily briefing summarizes weather and appointments.
- Switch among Work, Experiment, Rest, and Sleep. The display settings provide manual brightness by default, with optional automatic dimming, timed screen-off, and touch-to-wake.
- The pixel pet reacts to PC load, focus, nighttime, weather, and successful scans. Tap it for electronics tips or reminders. The board also tracks interactions and achievements.

### Themes and pets

- Five built-in themes and five built-in pets are read-only. You can create your own and upload them to the board.
- Custom items support overwrite, single-step undo, and restore to the original image. Built-in items are protected server-side.
- New themes import as `theme.json` + `background.png`. See the [theme guide](docs/新建风格指南.md).

### Studio remote development

- Connect over network SSH or a dedicated Bluetooth RFCOMM channel. The themed board dialog shows the connection source and an eight-character verification code and rejects the request after 60 seconds. Studio checks the board's pinned SSH host key and stores a separate encrypted client key on each Windows PC.
- Use tabbed terminals with Tab completion, upload and download files, and edit with syntax highlighting, search, and replace. Run or stop Python, shell, and single-file C or C++ programs, view output, and choose whether a job keeps running after disconnect.
- New SSH terminals and launched scripts can target the RK display at `:0` or run headless. Debug serial provides a raw command console.

## Repository layout

```text
LabDesk-OpenSource/
├── board/              Board-side PyQt5 UI, web app, database logic, systemd units
├── desktop/            Windows Qt/C++ host app source and CMake config
├── studio/             Standalone PyQt5 dev terminal and packaging script
├── hardware/
│   ├── gm65-scanner/   GM65 scanner enclosure + deep-slot desk stand (STEP / 3MF)
│   └── screen-mount/   Dual-axis mount for the 10.1" screen + the MakerWorld models it uses (STL / 3MF)
├── theme-example/      Importable theme sample (theme.json + background.png)
├── config.example/     Templates for pairing credentials and board address
├── docs/               User guide, implementation notes, art guides, screenshots, photos, audio previews
├── release/            Windows x64 release package
└── tests live in board/  21 board-side test scripts
```

## Quick start

### 1. Board (RK3566)

The screen is an LCSC 10.1-inch touchscreen. The enclosure models will be published on MakerWorld later, including the enclosure for the GM65 scanner module.

The system is based on an image built from the Taishan Pi SDK: <https://github.com/CmST0us/tspi-linux-sdk>

So it needs the Ubuntu 22.04 ARM64 image I rebuilt myself. The main changes are retuned CPU, GPU, NPU and DDR frequencies, plus a virtual serial port and the CH340 serial driver.

System image (Baidu Netdisk, extraction code `j8cf`): [update-tspi-rk3566-user-v10-ext39-panfrost-linux-ubuntu--20261228-215508.img](https://pan.baidu.com/s/1_0C4X6nbCErs_cd2vz2OqA?pwd=j8cf)

Both the username and the password are `neons`.

```sh
# Copy the whole board/ directory to the board, then from its parent:
cd board
sh install.sh
```

The script installs into `~/LabDesk`, installs dependencies, and configures desktop autostart, BlueZ, OpenSSH and the Studio user service. Log back into the graphical desktop to start LabDesk. It is safe to re-run for upgrades: existing `data/`, `voice/` and `~/.ssh/authorized_keys` are preserved.

A fresh install starts with an empty component library. Add parts from the touchscreen or web interface. Updates preserve the existing database. See [Manual board configuration](#4-manual-board-configuration) and the [implementation notes](docs/实现方案.md) for manual deployment, voice models, and onboard Bluetooth firmware.

### 2. Desktop host (Windows)

Download and extract the [Windows x64 release](release/LabDesk-Windows-x64.zip), then run `runtime/LabDesk.exe`. It includes Studio and empty configuration templates. Generate pairing credentials on your own device using the [release instructions](release/使用说明.md).

**Build from source** requires C++17, CMake 3.21+, Ninja, Qt 6.8.3 (Widgets / SerialPort / Network) and MinGW 13.1:

```powershell
Set-Location desktop
# First adjust the Qt, compiler and Ninja paths in CMakePresets.json and CMakeLists.txt
cmake --preset qt-mingw
cmake --build --preset qt-mingw
```

Output lands in `desktop/build/`, and `windeployqt` runs automatically to collect the Qt runtime.

### 3. Studio dev terminal

```powershell
Set-Location studio
conda activate PyQt          # Python 3.9 + PyQt5 environment
python -m pip install -r requirements.txt
python studio.py             # or ./build.ps1 to produce dist/LabDeskStudio
```

Before the first connection, fill in the board user and address in `studio/board.json`, and the verified board SSH host key in `studio/hosts`.

### 4. Manual board configuration

`install.sh` covers most of this. The sections below are for optional or troubleshooting cases.

<details>
<summary>Base dependencies</summary>

```sh
sudo apt update
sudo apt install python3 python3-pyqt5 python3-requests python3-psutil \
  python3-serial python3-pil python3-dbus python3-gi bluez dbus \
  fonts-noto-cjk x11-xserver-utils rsync
```

| Optional | Purpose |
| --- | --- |
| `poppler-utils` | PDF preview in the workbench (`pdftoppm`) |
| `alsa-utils`, `pulseaudio-utils` | Mic recording, reminder playback, volume control |
| `openssh-server`, `python3-cryptography` | Studio board-side dev connection |
| `gcc`, `g++` | Studio compiles single-file C/C++ on the board |
| `avahi-daemon`, `avahi-utils` | Publish a `.local` LAN name |

</details>

<details>
<summary>Web UI, host sync and scanner</summary>

| Entry | How to configure |
| --- | --- |
| Component web UI | Open `http://<board-ip>:8765/` on the same trusted LAN and log in with the access code from the board's Settings page |
| Windows sync | Pair the board in Windows, run the host app and pick the outgoing Bluetooth COM port. The board registers SPP channel 12 while running |
| GM65 scanner | USB virtual serial port, 115200 8N1. The board user must be in the `dialout` group |

Host pairing credential: run `cd ~/LabDesk && python3 -c 'from core import get; print(get("monitor"))'` on the board and save that one line to `config/monitor.key` on Windows. It is independent of the web access code and the Studio SSH key.

</details>

<details>
<summary>Local speech (optional)</summary>

Models live in `~/LabDesk/voice/` and are not distributed with this repository:

- `sherpa-onnx-paraformer-zh-small-2024-03-09/` (~82 MB, default, audio stays on device)
- `vosk-model-small-cn-0.22` (offline fallback)
- `speech/usr/bin/espeak-ng` (local TTS; keep the bundled language data and shared libraries)

ARM64 dependencies: sherpa-onnx 2.0.4, vosk 0.3.45, lunar_python 1.5.0.

</details>

<details>
<summary>Enable the Studio connection service</summary>

```sh
sudo systemctl enable --now ssh
mkdir -p "$HOME/.config/systemd/user"
install -m 644 "$HOME/LabDesk/labdesk-terminal.service" "$HOME/.config/systemd/user/"
systemctl --user daemon-reload
systemctl --user enable --now labdesk-terminal.service
```

Keep the graphical session logged in so the board can display the connection prompt.

</details>

### 5. Configuration templates

Copy what you need from [config.example/](config.example/) into a top-level `config/` directory and fill in real values. `config/` is excluded by `.gitignore`.

## Hardware

| Item | Notes |
| --- | --- |
| Dev board | RK3566, Ubuntu 22.04 ARM64, 10.1" 1280 × 800 touchscreen |
| Scanner | GM65, USB virtual serial 115200 8N1, host-command triggered |
| Bluetooth | On-board controller with BlueZ; A2DP audio sink + SPP data channel |
| Microphone | On-board, ALSA `plughw:0,0`, mono 16 kHz S16_LE |

3D-printed parts (PLA, millimetres):

- **[GM65 scanner enclosure](hardware/gm65-scanner/)**: four M2 screws, with a 30° deep-slot desk stand.
- **[Dual-axis screen mount](hardware/screen-mount/)**: ±30° tilt and yaw, each locked by a hand knob, fits an existing pegboard clamp.

![GM65 scanner enclosure and deep-slot stand](docs/photos/gm65-enclosure.jpg)

The parts ship as print-ready STEP, 3MF and STL files, in millimetres, and open in any common CAD tool or slicer. `hardware/screen-mount/` also carries the third-party models the mount is designed around: `TSP_Screen.3mf` (the 10.1" panel) and `泰山派+HUB外壳_v17.3mf` (board and hub enclosure).

## Testing

The 21 board-side test scripts use temporary databases and cover stock-in, scanning, web auth, themes, sync and the voice assistant:

```sh
cd ~/LabDesk
python3 test_lab.py          # stock-in
python3 test_batch.py        # continuous scanning
python3 test_web.py          # web sessions
python3 test_sync.py         # two-way sync
python3 test_themes.py       # themes and appearance
python3 test_assistant.py    # voice assistant (mocked API, no quota spent)
```

Windows host self-test:

```powershell
runtime\LabDesk.exe --self-test --preview   # writes check.txt, preview.png, settings.png
runtime\LabDesk.exe --link-check            # quit the tray instance first
```

## Documentation

Most documentation is written in Chinese.

| Document | Contents |
| --- | --- |
| [使用与排障手册](docs/使用与排障手册.md) | Feature walkthroughs, Bluetooth / audio / sleep troubleshooting |
| [实现方案](docs/实现方案.md) | Architecture, data flow, protocols, deployment, testing and rollback |
| [美术交接指南](docs/美术交接指南.md) | Background and pet asset specs, UI keep-out zones, prompts |
| [新建风格指南](docs/新建风格指南.md) | `theme.json` format and import flow |
| [Daily assistant and monitoring](docs/实现方案.md#日常助手与综合监控) | Reminders, sync, and speech dependencies |
| [Studio 使用说明](studio/使用说明.md) | Dev terminal connection and operation |
| [发布版使用说明](release/使用说明.md) | Release package configuration |

## Security notes

- The web UI, LAN monitoring and appearance upload all use **plain HTTP**. Use them on a trusted LAN only, and never expose port 80 or 8765 to the internet.
- The board is the data hub: the database, access code, pairing credentials and API keys live only there. Back up the whole `data/` directory before upgrading.
- Studio keys are DPAPI-encrypted per Windows user and stored in `keys/` next to the executable. Use the original release package on a new machine; do not copy `keys/`.
- If you enable the DeepSeek API for the voice assistant, recordings and question text are sent to DeepSeek. Never speak your keys aloud.

## Third-party components and license

This project is released under the [GNU GPL v3.0](LICENSE). Bundled third-party components:

| Component | License | Location |
| --- | --- | --- |
| jsQR | Apache-2.0 | `board/jsQR.js`, `board/LICENSE-jsQR.txt` |
| pinyin-data (mozillazg) | MIT | `board/py.json`, `board/LICENSE-pinyin.txt` |
| Qt 6, PyQt5, PyInstaller and runtime libraries | Respective licenses | Distributed in the release package only |

The three alert sounds in `board/sounds/` ship with the repository (original melody pre-mixed with TTS; MP3 previews in `docs/audio-preview/`). Check your TTS engine's terms before redistributing, or replace them with your own audio. The app falls back to the system notification sound when they are missing.

Weather data comes from the China National Meteorological Center (city table in `board/weather_cities.json`), falling back to Open-Meteo; auto-location uses ipwho.is. Component data comes from public LCSC pages.
