# Contributing

Thanks for taking a look. This is a personal hardware-and-software project, so contributions are welcome but scope is intentionally narrow.

## Before you start

- Open an issue first for anything larger than a bug fix. The project targets one specific hardware setup (RK3566 + 10.1" 1280 × 800 touchscreen + GM65 scanner), so features that only make sense on other hardware may not fit.
- The board is the single source of truth. Any change that moves data ownership to the Windows host needs a strong reason.

## Development setup

| Component | Requirements |
| --- | --- |
| `board/` | Ubuntu 22.04 ARM64 or any Linux with Python 3.10, PyQt5, BlueZ |
| `desktop/` | Windows, C++17, CMake 3.21+, Ninja, Qt 6.8.3, MinGW 13.1 |
| `studio/` | Windows, Conda env named `PyQt`, Python 3.9 |

Adjust toolchain paths in `desktop/CMakePresets.json` and `desktop/CMakeLists.txt` before building on a new machine.

## Running tests

Board-side tests run against temporary databases and never touch real data:

```sh
cd ~/LabDesk
python3 test_lab.py
python3 test_batch.py
python3 test_web.py
python3 test_sync.py
python3 test_themes.py
```

Windows host self-test:

```powershell
runtime\LabDesk.exe --self-test --preview
```

If you change sync, storage or auth logic, add or extend a test rather than relying on manual verification.

## Code style

The existing code is compact: short lines, minimal comments, Chinese docstrings and comments. Please match the surrounding style rather than reformatting files.

- **Board (`board/`)**: Python, PyQt5. UI uses fixed pixel coordinates for 1280 × 800. All dialogs go through `desk.dialog`.
- **Desktop (`desktop/`)**: C++17, Qt Widgets, header-heavy layout. Threads stay in `monitor.h`.
- **Studio (`studio/`)**: Python, PyQt5, no build step beyond PyInstaller.

## What must never be committed

- Pairing credentials, access codes, API keys, SSH private keys, `studio/keys/`
- Real databases (`*.db`) or personal component inventory files
- Voice models (`voice/`)
- Runtime and build output (`runtime/`, `build/`, `dist/`)

`config/` and `studio/keys/` are already in `.gitignore`. If you add a new config file, add it there too.

## Hardware changes

3D-printed parts live in `hardware/`, as print-ready STEP, 3MF and STL files.

- Keep parts in millimetres and document print settings (layer height, walls, infill, material).
- The STEP, 3MF and STL exports are independent; changing one does not update the others. Re-export after editing.
- `hardware/screen-mount/` also carries third-party models the mount is designed around. Do not modify those in place — add your own files instead.
- Note clearly in the README whether a change has been physically test-printed. Geometry checks alone are not a substitute.

## Pull requests

- Keep one logical change per PR.
- Describe what you tested and on which hardware. "Verified on a real RK3566" and "only checked in simulation" are both fine — just say which.
- Update the relevant doc under `docs/` when behaviour changes.
- By contributing, you agree that your work is licensed under GPL-3.0, the same terms as the rest of the project.
