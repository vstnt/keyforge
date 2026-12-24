"""Portable path discovery for KeyForge (config, scripts, AutoHotkey v2, Startup)."""

from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path

APP_NAME = "KeyForge"
DEFAULT_SCRIPT_NAME = "remapeamentos.ahk"


def app_root() -> Path:
    """Directory containing the KeyForge codebase (tools/keyforge)."""
    return Path(__file__).resolve().parent.parent


def ui_dir() -> Path:
    return app_root() / "ui"


def scripts_dir() -> Path:
    return app_root() / "scripts"


def capture_script_path() -> Path:
    return scripts_dir() / "capture_key.ahk"


def launcher_vbs_path() -> Path:
    return app_root() / "KeyForge.vbs"


def is_portable_mode() -> bool:
    """Portable mode activates if keyforge.portable or keyforge.config.json sits next to run.py."""
    root = app_root()
    return (root / "keyforge.portable").exists() or (root / "keyforge.config.json").exists()


def data_dir() -> Path:
    """User data directory (%APPDATA%\\KeyForge or portable ./data)."""
    override = os.environ.get("KEYFORGE_DATA_DIR")
    if override:
        p = Path(override).expanduser().resolve()
        p.mkdir(parents=True, exist_ok=True)
        return p

    if is_portable_mode():
        p = app_root() / "data"
        p.mkdir(parents=True, exist_ok=True)
        return p

    appdata = os.environ.get("APPDATA")
    if appdata:
        p = Path(appdata) / APP_NAME
    else:
        p = Path.home() / ".config" / "keyforge"
    p.mkdir(parents=True, exist_ok=True)
    return p


def config_path() -> Path:
    if os.environ.get("KEYFORGE_DATA_DIR"):
        return data_dir() / "config.json"
    if is_portable_mode() and (app_root() / "keyforge.config.json").exists():
        return app_root() / "keyforge.config.json"
    return data_dir() / "config.json"


def backups_dir() -> Path:
    p = data_dir() / "backups"
    p.mkdir(parents=True, exist_ok=True)
    return p


def runtime_state_dir() -> Path:
    """Per-machine runtime state (instance lock, Edge app profile)."""
    local = os.environ.get("LOCALAPPDATA")
    if local:
        p = Path(local) / APP_NAME
    else:
        p = data_dir() / "runtime"
    p.mkdir(parents=True, exist_ok=True)
    return p


def _windows_documents_dir() -> Path:
    """Resolve real Windows Documents folder (including OneDrive redirection) via SHGetFolderPathW."""
    if sys.platform == "win32":
        try:
            import ctypes

            CSIDL_PERSONAL = 5
            SHGFP_TYPE_CURRENT = 0
            buf = ctypes.create_unicode_buffer(260)
            res = ctypes.windll.shell32.SHGetFolderPathW(None, CSIDL_PERSONAL, None, SHGFP_TYPE_CURRENT, buf)
            if res == 0 and buf.value:
                return Path(buf.value)
        except Exception:
            pass
    return Path.home() / "Documents"


def default_ahk_output_path() -> Path:
    """Default canonical output path for the generated AHK v2 script."""
    override = os.environ.get("KEYFORGE_AHK_PATH")
    if override:
        return Path(override).expanduser().resolve()
    docs = _windows_documents_dir() / "AutoHotkey"
    return docs / DEFAULT_SCRIPT_NAME


def startup_dir() -> Path:
    appdata = os.environ.get("APPDATA")
    if appdata:
        return Path(appdata) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup"
    return Path.home() / "AppData" / "Roaming" / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup"


def find_autohotkey_v2() -> Path | None:
    """Locate AutoHotkey v2 executable on Windows."""
    env_path = os.environ.get("KEYFORGE_AHK_EXE")
    if env_path:
        p = Path(env_path)
        if p.is_file():
            return p

    candidates = [
        Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "AutoHotkey" / "v2" / "AutoHotkey64.exe",
        Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "AutoHotkey" / "v2" / "AutoHotkey32.exe",
        Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")) / "AutoHotkey" / "v2" / "AutoHotkey64.exe",
        Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "AutoHotkey" / "v2" / "AutoHotkey64.exe",
        Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "AutoHotkey" / "AutoHotkey64.exe",
    ]
    for candidate in candidates:
        if candidate.is_file():
            return candidate

    for name in ("AutoHotkey64.exe", "AutoHotkeyv2.exe", "AutoHotkey.exe"):
        found = shutil.which(name)
        if found:
            return Path(found)
    return None


def find_edge_exe() -> Path | None:
    """Locate Microsoft Edge for frameless --app window launch."""
    candidates = [
        Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")) / "Microsoft" / "Edge" / "Application" / "msedge.exe",
        Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Microsoft" / "Edge" / "Application" / "msedge.exe",
        Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft" / "Edge" / "Application" / "msedge.exe",
    ]
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    found = shutil.which("msedge")
    return Path(found) if found else None


def find_pythonw_exe() -> Path:
    """Return pythonw.exe next to current Python if available, else current executable."""
    exe = Path(sys.executable)
    if exe.name.lower() == "python.exe":
        pw = exe.with_name("pythonw.exe")
        if pw.is_file():
            return pw
    return exe
