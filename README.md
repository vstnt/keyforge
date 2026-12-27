<div align="center">

<img src="ui/favicon.svg" alt="KeyForge Logo" width="76" height="76" />

# KeyForge

**A modern, lightweight, portable visual keyboard remapper built on top of AutoHotkey v2.**

[![Windows 10/11](https://img.shields.io/badge/Windows-10%20%7C%2011-0078D6?style=flat-square&logo=windows&logoColor=white)](https://www.microsoft.com/windows)
[![AutoHotkey v2](https://img.shields.io/badge/Engine-AutoHotkey%20v2-334455?style=flat-square)](https://www.autohotkey.com/)
[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B%20(stdlib%20only)-3776AB?style=flat-square&logo=python&logoColor=white)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/License-MIT-22c55e?style=flat-square)](LICENSE)

[Versão em português](README.pt-BR.md)

</div>

---

## Why KeyForge?

Off-the-shelf Windows keyboard remappers tend to fall into one of two extremes:
- **Too limited** (1:1 Registry swaps with no compound shortcuts or combos), or
- **Heavy / unstable** on certain laptops, or closed-source/paid.

Meanwhile, **AutoHotkey v2** is rock-solid and featherweight — it just lacks a practical visual interface for inspecting and editing your bindings.

**KeyForge** bridges the gap, keeping the best of both worlds:

```mermaid
flowchart LR
    UI["KeyForge Visual Studio\n(opens on demand · no zombie processes)"]
    CFG["config.json\n(profiles + applied snapshot)"]
    VAL["AutoHotkey64.exe /validate\n(mandatory validation)"]
    AHK["remapeamentos.ahk\n(lightweight background engine + tray + IPC)"]

    UI <-->|"Localhost HTTP + CSRF token"| CFG
    CFG -->|"Generates clean script"| VAL
    VAL -->|"Backup + atomic write"| AHK
    AHK -.->|"Tray double-click"| UI
```

When you close the KeyForge window, **no Python process stays running in the background** — only your pure `remapeamentos.ahk` script running in AutoHotkey v2 (< 5 MB RAM).

---

## Features

### Interactive, portable visual keyboard
- **4 one-click layouts:** `ABNT2 100%` (including `Ç`, `´`, `[`, `]`, `~`, `\`, `/`), `US / ANSI`, `Laptop / 75%`, and `Numpad Focus`.
- **Auto-fit with zero horizontal scroll:** keys scale dynamically to the actual window size.
- **NumLock OFF / ON:** toggle the Numpad view (`NumpadIns`..`NumpadClear` vs. `Numpad0`..`Numpad9`), with a status indicator whenever a key has a rule configured for the opposite state.
- **Any keyboard, today or tomorrow:** beyond the rendered keys, **Capture Key** and **+ Extra Key** support `F13`–`F24`, media keys, side mouse buttons (`XButton1`/`XButton2`), and ScanCodes (`SC027`, `SC056`, `SC073`, `SC07E`, etc.).
- **Dark and light themes** with verified contrast (WCAG AA).

### 6 behavior types (including Hybrid Keys)
1. **Shortcut (`send`):** key combinations such as `Ctrl+C`, `Win+V`, `Shift+Enter`, `Ctrl+Enter`, `Delete`, `Backspace`, and `Tab`.
2. **⚡ Hybrid Key (`hybrid`):** generalize layers and combos to *any* key on the keyboard (e.g., `Numpad 5`, `CapsLock`, `Space`):
   - **Hold key (`hold_key`)** + combos (`BaseKey + Partner` → `AltTab`, `ShiftAltTab`, shortcut, text, or block)
   - **Single tap (`tap_send`)** + combos
   - **Tap vs. hold (`tap_and_hold`)** with a configurable threshold (`80`–`2000 ms`)
   - **Combo-only prefix (`combo_only`)** with an optional *passthrough* (`~`)
   - Hovering over or editing a hybrid key highlights all of its partner keys on the keyboard.
3. **Native remap (`remap`):** 1:1 remap (`CapsLock::LControl`) preserving modifiers.
4. **Text (`text`):** sends literal snippets via `SendText(...)` with safe escaping.
5. **Special (`special`):** `AltTab`, `ShiftAltTab`, media, volume, navigation, screenshot capture, clipboard history, and more.
6. **Disable (`disabled`):** blocks unwanted keys (`Insert`, `CapsLock`, etc.).

### Safe editing and runtime workflow
- **True physical key capture (`scripts/capture_key.ahk`):** temporarily suspends active remappings over IPC, captures the exact physical key via AutoHotkey v2's `InputHook` (including `NumpadClear`, `F12`, `Alt`, `Win`, and ScanCodes), and automatically resumes.
- **Multiple rules per key:** combine a Global rule with per-application overrides (`#HotIf WinActive("ahk_exe Code.exe")`) on the same key.
- **Multiple profiles:** create, switch, duplicate, and delete profiles (e.g., office, travel laptop, audio editing, gaming).
- **Apply, Start, Pause, and Discard:**
  - Validates every generated script with `AutoHotkey64.exe /validate /ErrorStdOut=UTF-8` before touching the active file.
  - Atomic writes + up to **15 timestamped backups** of the `.ahk` file in `backups/`.
  - **Discard button:** rolls back unapplied edits to the last applied snapshot (`config.applied.json`) without losing your theme or layout settings.
  - **Tray menu + live IPC:** double-clicking the AutoHotkey tray icon opens KeyForge; pause/resume stays synced in real time.
  - **Clean startup:** manages a single shortcut (`KeyForge Remapeamentos.lnk`) in the Windows Startup folder and detects/consolidates legacy duplicate copies.

---

## Prerequisites

- **Windows 10 or Windows 11**
- **Python 3.10+** *(standard library only — zero `pip install`)*
- **AutoHotkey v2** (`AutoHotkey64.exe` or `AutoHotkey32.exe`)

Quick install via `winget`:

```powershell
winget install Python.Python.3.13
winget install AutoHotkey.AutoHotkey
```

> The editor opens in a dedicated tabless window using Microsoft Edge (`--app`) with an isolated profile. If Edge is unavailable, it falls back to your default browser.

---

## Quick Start

### 1. Clone the repository
```powershell
git clone https://github.com/vstnt/keyforge.git
cd keyforge
```

### 2. Create a Start Menu shortcut (`instalar.ps1`)
```powershell
.\instalar.ps1
```

With a Desktop shortcut and immediate launch:
```powershell
.\instalar.ps1 -CriarAtalhoDesktop -AbrirAgora
```

### 3. Launch directly (without installing shortcuts)
- **Silent launch (no console window):** double-click `KeyForge.vbs`.
- **From the terminal:** `python run.py`.

### 4. Take it to another machine (Portability)
- **Via JSON:** use **Settings → Export JSON** / **Import JSON** to move all profiles and rules to another machine (the local `.ahk` path is preserved automatically).
- **From an existing `.ahk` script:** import any AutoHotkey v2 script through the UI (**Import .ahk**) or via CLI (`python run.py --import-ahk your-script.ahk --apply`).
- **Portable mode (USB drive / synced folder):** create an empty `keyforge.portable` file (stores `config.json` and `backups/` in `./data/`) or place `keyforge.config.json` next to `run.py` (stores `backups/` in `./data/`). When set, `KEYFORGE_DATA_DIR` takes precedence over portable mode.
- **Ready-to-use example:** see [examples/numpad-productivity.json](examples/numpad-productivity.json).

---

## CLI Usage

```powershell
# Open the desktop editor (reuses an already running instance, if any)
python run.py

# Run the local server on a fixed port without opening a window
python run.py --port 8765 --no-browser --no-auto-shutdown

# Import an AutoHotkey v2 .ahk script into the active profile and apply/reload immediately
python run.py --import-ahk .\my-script.ahk --apply

# Regenerate, validate, and reload the active script only
python run.py --apply

# Apply and consolidate legacy duplicate copies in the Startup folder (with prior backup)
python run.py --apply --clean-legacy-startup
```

### Optional environment variables

| Variable | Purpose |
|---|---|
| `KEYFORGE_DATA_DIR` | Custom directory for `config.json`, `config.applied.json`, and `backups/` |
| `KEYFORGE_AHK_PATH` | Default path for the generated `.ahk` script |
| `KEYFORGE_AHK_EXE` | Explicit path to `AutoHotkey64.exe` |
| `KEYFORGE_DEBUG` | Enables local server HTTP logs in the console |

---

## Project Structure

```text
keyforge/
├── run.py                          # Desktop launcher and CLI
├── KeyForge.vbs                    # Silent launcher (no console flash)
├── instalar.ps1                    # Portable Windows shortcut installer
├── LICENSE                         # MIT License
├── keyforge/
│   ├── __init__.py                 # Package version
│   ├── keys.py                     # Canonical AHK v2 key catalog, allowlists, and safe escaping
│   ├── model.py                    # Schema, conflict validation, hybrid rules, and warnings
│   ├── generator.py                # Deterministic AutoHotkey v2 generator + tray + IPC
│   ├── importer.py                 # AHK v2 script importer (BOM, #HotIf, hybrid blocks)
│   ├── ahk_runtime.py              # /validate, detached execution, IPC, backups, Startup .lnk, and capture
│   ├── paths.py                    # Portable path discovery (including OneDrive Documents)
│   └── server.py                   # Hardened local HTTP server (REST + SSE + applied snapshot)
├── ui/
│   ├── index.html                  # Main UI and modals
│   ├── styles.css                  # Mechanical Studio theme (dark/light, WCAG AA, auto-fit)
│   ├── layouts.js                  # ABNT2 100%, US/ANSI, Laptop 75%, and Numpad Focus layouts
│   ├── app.js                      # State, hybrid editor, physical capture, and rollback
│   ├── favicon.svg                 # Vector window icon
│   └── keyforge.ico                # Multi-resolution icon (Start Menu and Windows tray)
├── scripts/
│   └── capture_key.ahk             # AHK v2 helper for single physical key capture
├── examples/
│   └── numpad-productivity.json    # Importable sample profile
└── tests/                          # Full unittest suite (195 tests, including real AHK /validate)
```

---

## Testing

```powershell
# Run the full test suite (stdlib unittest + real validation with AutoHotkey64.exe /validate)
python -B -m unittest discover -s tests -t . -v

# UI JavaScript syntax check (optional, requires Node.js)
node --check ui/layouts.js
node --check ui/app.js
```

---

## Security

- Local HTTP server bound strictly to `127.0.0.1` on an ephemeral port, enforcing `Host` and `Origin` validation plus a per-session CSRF token (`X-KeyForge-Token`, and `?token=` for SSE verified via `secrets.compare_digest` over UTF-8 bytes).
- Restrictive `Content-Security-Policy` header and path-traversal protection on static asset delivery.
- Strict allowlists for keys, modifiers, executable names (`#HotIf WinActive`), and `.ahk` file extensions (blocking NTFS alternate data streams containing `:`), paired with full string escaping and mandatory pre-flight validation via `AutoHotkey64.exe /validate`.

---

## License

Distributed under the **MIT** License. See [LICENSE](LICENSE) for details.
