"""AutoHotkey v2 runtime integration: validation, IPC pause/resume, atomic apply, Startup .lnk, key capture."""

from __future__ import annotations

import ctypes
import ctypes.wintypes
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from datetime import datetime
from pathlib import Path
from typing import Any

from .generator import KEYFORGE_IPC_MSG, generate_ahk
from .keys import is_valid_key, normalize_key
from .paths import (
    backups_dir,
    capture_script_path,
    default_ahk_output_path,
    find_autohotkey_v2,
    launcher_vbs_path,
    startup_dir,
)

STARTUP_SHORTCUT_NAME = "KeyForge Remapeamentos.lnk"
MAX_BACKUPS = 15

# Win32 constants for SendMessageTimeoutW and detached process launch
SMTO_ABORTIFHUNG = 0x0002
CREATE_NO_WINDOW = 0x08000000
DETACHED_PROCESS = 0x00000008
CREATE_NEW_PROCESS_GROUP = 0x00000200
CREATE_BREAKAWAY_FROM_JOB = 0x01000000


def _launch_detached_ahk(ahk_exe: Path, script_path: Path) -> None:
    """Launch AutoHotkey v2 completely detached so closing the editor/shell never kills active remaps."""
    cmd = [str(ahk_exe), str(script_path)]
    if sys.platform != "win32":
        subprocess.Popen(cmd, cwd=str(script_path.parent), start_new_session=True)
        return

    base_flags = DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP | CREATE_NO_WINDOW
    try:
        subprocess.Popen(
            cmd,
            cwd=str(script_path.parent),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            close_fds=True,
            creationflags=base_flags | CREATE_BREAKAWAY_FROM_JOB,
        )
    except OSError:
        # Some restricted Job Objects disallow BREAKAWAY; fall back cleanly to detached group
        subprocess.Popen(
            cmd,
            cwd=str(script_path.parent),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            close_fds=True,
            creationflags=base_flags,
        )


def start_ahk_script(script_path: Path | None = None) -> dict[str, Any]:
    """Start (or reload) an existing .ahk script detached in AutoHotkey v2."""
    target = (script_path or default_ahk_output_path()).resolve()
    _ensure_ahk_extension(target)
    if not target.is_file():
        raise RuntimeError(f"Script ainda não existe em {target}. Clique em 'Aplicar e Recarregar'.")
    ahk_exe = find_autohotkey_v2()
    if ahk_exe is None:
        raise RuntimeError("AutoHotkey v2 não encontrado neste computador.")
    _launch_detached_ahk(ahk_exe, target)
    for _ in range(20):
        time.sleep(0.1)
        st = get_ahk_status(target)
        if st["running"]:
            return st
    return get_ahk_status(target)


def _find_script_hwnd(script_path: Path, *, fallback_paths: list[Path] | None = None) -> tuple[int | None, int | None]:
    """Find hidden AutoHotkey main window HWND and PID matching the exact resolved script path."""
    if sys.platform != "win32":
        return None, None

    user32 = ctypes.windll.user32
    target_norm = str(script_path.resolve()).lower()
    fallback_norms = [str(p.resolve()).lower() for p in (fallback_paths or [])]

    found_exact: list[tuple[int, int]] = []
    found_fallback: list[tuple[int, int]] = []

    EnumWindowsProc = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.wintypes.HWND, ctypes.wintypes.LPARAM)

    def callback(hwnd: int, _lparam: int) -> bool:
        cls_buf = ctypes.create_unicode_buffer(64)
        user32.GetClassNameW(hwnd, cls_buf, 64)
        if cls_buf.value != "AutoHotkey":
            return True
        title_buf = ctypes.create_unicode_buffer(512)
        user32.GetWindowTextW(hwnd, title_buf, 512)
        title = title_buf.value.lower()
        pid = ctypes.wintypes.DWORD(0)
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))

        if title.startswith(target_norm + " - autohotkey") or title == target_norm:
            found_exact.append((hwnd, pid.value))
        else:
            for fb in fallback_norms:
                if title.startswith(fb + " - autohotkey") or title == fb:
                    found_fallback.append((hwnd, pid.value))
                    break
        return True

    user32.EnumWindows(EnumWindowsProc(callback), 0)
    if found_exact:
        return found_exact[0]
    if found_fallback:
        return found_fallback[0]
    return None, None


def _send_ipc(hwnd: int, wparam: int) -> int | None:
    """Send KeyForge IPC message to the running AHK script window."""
    if sys.platform != "win32":
        return None
    user32 = ctypes.windll.user32
    result = ctypes.c_size_t(0)
    ok = user32.SendMessageTimeoutW(
        ctypes.wintypes.HWND(hwnd),
        ctypes.c_uint(KEYFORGE_IPC_MSG),
        ctypes.wintypes.WPARAM(wparam),
        ctypes.wintypes.LPARAM(0),
        ctypes.c_uint(SMTO_ABORTIFHUNG),
        ctypes.c_uint(1500),
        ctypes.byref(result),
    )
    if not ok:
        return None
    return int(result.value)


def get_ahk_status(script_path: Path | None = None) -> dict[str, Any]:
    """Inspect AutoHotkey v2 installation, live script process, pause state, and Startup state."""
    ahk_exe = find_autohotkey_v2()
    target = (script_path or default_ahk_output_path()).resolve()
    sdir = startup_dir()
    lnk_path = sdir / STARTUP_SHORTCUT_NAME
    legacy_copy = sdir / target.name
    has_legacy = legacy_copy.is_file() and legacy_copy.resolve() != target

    hwnd, pid = _find_script_hwnd(target, fallback_paths=[legacy_copy] if has_legacy else None)

    running = hwnd is not None
    paused = False
    ipc_supported = False
    if hwnd is not None:
        resp = _send_ipc(hwnd, 0)
        if resp == 10:
            ipc_supported = True
            paused = False
        elif resp == 11:
            ipc_supported = True
            paused = True

    return {
        "ahkInstalled": ahk_exe is not None,
        "ahkExe": str(ahk_exe) if ahk_exe else "",
        "scriptPath": str(target),
        "scriptExists": target.is_file(),
        "running": running,
        "pid": pid,
        "paused": paused,
        "ipcSupported": ipc_supported,
        "startupShortcutExists": lnk_path.is_file(),
        "startupShortcutPath": str(lnk_path),
        "legacyStartupCopyExists": has_legacy,
        "legacyStartupCopyPath": str(legacy_copy),
    }


def _legacy_startup_fallback(target: Path) -> list[Path] | None:
    legacy_copy = startup_dir() / target.name
    if legacy_copy.is_file() and legacy_copy.resolve() != target.resolve():
        return [legacy_copy]
    return None


def _ensure_ahk_extension(path: Path) -> None:
    s = str(path)
    rest = s[2:] if (len(s) >= 2 and s[0].isalpha() and s[1] == ":") else s
    if ":" in rest or path.suffix.lower() != ".ahk":
        raise ValueError(f"Caminho inválido (esperado arquivo regular .ahk): {path}")


def set_paused(paused: bool, script_path: Path | None = None) -> dict[str, Any]:
    """Pause or resume hotkeys on the live KeyForge-generated AHK script via IPC."""
    target = (script_path or default_ahk_output_path()).resolve()
    hwnd, _ = _find_script_hwnd(target, fallback_paths=_legacy_startup_fallback(target))
    if hwnd is None:
        raise RuntimeError("O script AutoHotkey não está em execução no momento.")
    resp = _send_ipc(hwnd, 1 if paused else 2)
    if resp not in (10, 11):
        raise RuntimeError(
            "O script em execução ainda não tem suporte a pausa via KeyForge. Clique em 'Aplicar e Recarregar' primeiro."
        )
    return get_ahk_status(target)


def validate_ahk_code(ahk_code: str) -> dict[str, Any]:
    """Validate AHK v2 syntax using AutoHotkey64.exe /validate /ErrorStdOut=UTF-8."""
    ahk_exe = find_autohotkey_v2()
    if ahk_exe is None:
        return {
            "valid": False,
            "skipped": True,
            "error": "AutoHotkey v2 não encontrado neste computador.",
        }

    tmp_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".ahk", encoding="utf-8", delete=False, newline="\n"
        ) as f:
            f.write(ahk_code)
            tmp_path = Path(f.name)

        proc = subprocess.run(
            [str(ahk_exe), "/validate", "/ErrorStdOut=UTF-8", str(tmp_path)],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=10,
            creationflags=CREATE_NO_WINDOW if sys.platform == "win32" else 0,
        )
        output = (proc.stdout or "") + (proc.stderr or "")
        if proc.returncode == 0:
            return {"valid": True, "skipped": False, "error": ""}
        return {
            "valid": False,
            "skipped": False,
            "error": output.strip() or f"AutoHotkey retornou código {proc.returncode}.",
        }
    finally:
        if tmp_path and tmp_path.exists():
            try:
                tmp_path.unlink()
            except OSError:
                pass


def backup_existing_script(script_path: Path) -> Path | None:
    """Create a unique timestamped backup of script_path if it exists, pruning old backups."""
    if not script_path.is_file():
        return None
    bdir = backups_dir()
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    dest = bdir / f"{script_path.stem}-{stamp}.ahk"
    counter = 1
    while dest.exists():
        dest = bdir / f"{script_path.stem}-{stamp}-{counter}.ahk"
        counter += 1
    shutil.copy2(script_path, dest)

    # Prune old backups
    backups = sorted(bdir.glob(f"{script_path.stem}-*.ahk"), key=lambda p: p.stat().st_mtime_ns, reverse=True)
    for old in backups[MAX_BACKUPS:]:
        try:
            old.unlink()
        except OSError:
            pass
    return dest


def _stop_legacy_startup_instance(legacy_path: Path) -> bool:
    """Terminate an old AHK instance running the legacy duplicate file in Startup and verify exit."""
    if sys.platform != "win32":
        return True
    hwnd, pid = _find_script_hwnd(legacy_path)
    if hwnd is None:
        return True
    # Ask nicely with WM_CLOSE (0x0010), then verify exit up to 1.2s
    ctypes.windll.user32.PostMessageW(ctypes.wintypes.HWND(hwnd), 0x0010, 0, 0)
    for _ in range(12):
        time.sleep(0.1)
        still_hwnd, _ = _find_script_hwnd(legacy_path)
        if still_hwnd is None:
            return True
    # Last resort: terminate only that exact PID if WM_CLOSE was ignored
    if pid:
        PROCESS_TERMINATE = 0x0001
        handle = ctypes.windll.kernel32.OpenProcess(PROCESS_TERMINATE, False, int(pid))
        if handle:
            try:
                ctypes.windll.kernel32.TerminateProcess(handle, 0)
            finally:
                ctypes.windll.kernel32.CloseHandle(handle)
            time.sleep(0.15)
    still_hwnd, _ = _find_script_hwnd(legacy_path)
    return still_hwnd is None


def ensure_startup_shortcut(script_path: Path, enabled: bool = True) -> dict[str, Any]:
    """Create or remove a clean .lnk shortcut in Windows Startup pointing to script_path."""
    if sys.platform != "win32":
        return {"ok": False, "reason": "Startup .lnk disponível apenas no Windows."}

    _ensure_ahk_extension(script_path)
    sdir = startup_dir()
    sdir.mkdir(parents=True, exist_ok=True)
    lnk_path = sdir / STARTUP_SHORTCUT_NAME

    if not enabled:
        if lnk_path.exists():
            lnk_path.unlink()
        return {"ok": True, "enabled": False, "path": str(lnk_path)}

    ahk_exe = find_autohotkey_v2()
    target_path = str(ahk_exe) if ahk_exe else str(script_path)
    arguments = f'"{script_path}"' if ahk_exe else ""

    # Use PowerShell WScript.Shell safely via environment variables (zero string injection!)
    ps_script = (
        "$ws = New-Object -ComObject WScript.Shell; "
        "$sc = $ws.CreateShortcut($env:KF_LNK); "
        "$sc.TargetPath = $env:KF_TARGET; "
        "$sc.Arguments = $env:KF_ARGS; "
        "$sc.WorkingDirectory = $env:KF_WORKDIR; "
        "$sc.Description = 'KeyForge AutoHotkey v2 Remaps'; "
        "$sc.Save()"
    )
    env = os.environ.copy()
    env["KF_LNK"] = str(lnk_path)
    env["KF_TARGET"] = target_path
    env["KF_ARGS"] = arguments
    env["KF_WORKDIR"] = str(script_path.parent)

    proc = subprocess.run(
        ["powershell", "-NoProfile", "-NonInteractive", "-Command", ps_script],
        capture_output=True,
        text=True,
        env=env,
        timeout=10,
        creationflags=CREATE_NO_WINDOW,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"Falha ao criar atalho no Startup: {proc.stderr.strip()}")
    return {"ok": True, "enabled": True, "path": str(lnk_path)}


def apply_and_reload(
    config: dict[str, Any],
    *,
    clean_legacy_startup_copy: bool = False,
) -> dict[str, Any]:
    """Generate, validate with AHK v2, back up, atomically write, and relaunch remapeamentos.ahk."""
    out_raw = config.get("settings", {}).get("ahkOutputPath") or str(default_ahk_output_path())
    script_path = Path(out_raw).expanduser().resolve()
    _ensure_ahk_extension(script_path)
    script_path.parent.mkdir(parents=True, exist_ok=True)

    launcher = str(launcher_vbs_path()) if launcher_vbs_path().is_file() else ""
    ahk_code = generate_ahk(config, editor_launcher_path=launcher)

    validation = validate_ahk_code(ahk_code)
    if not validation["valid"]:
        raise RuntimeError(f"Erro de validação do AutoHotkey v2: {validation['error']}")

    backup_path = backup_existing_script(script_path)

    # Atomic write in same folder
    fd, tmp_name = tempfile.mkstemp(prefix=".keyforge-", suffix=".ahk", dir=str(script_path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
            f.write(ahk_code)
        os.replace(tmp_name, script_path)
    except Exception:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise

    # Always stop a conflicting legacy Startup instance when launching the canonical script;
    # only delete the legacy file from disk when clean_legacy_startup_copy=True.
    legacy_removed = False
    legacy_stopped = True
    legacy_copy = startup_dir() / script_path.name
    if legacy_copy.is_file() and legacy_copy.resolve() != script_path:
        legacy_stopped = bool(_stop_legacy_startup_instance(legacy_copy))
        if clean_legacy_startup_copy:
            backup_existing_script(legacy_copy)
            try:
                legacy_copy.unlink()
                legacy_removed = True
            except OSError:
                legacy_removed = False

    # Sync Startup shortcut
    start_with_windows = bool(config.get("settings", {}).get("startWithWindows", True))
    if sys.platform == "win32":
        ensure_startup_shortcut(script_path, enabled=start_with_windows)

    legacy_startup_conflict = bool(
        legacy_copy.is_file() and legacy_copy.resolve() != script_path
    )

    # Relaunch AutoHotkey v2 detached (SingleInstance Force smoothly replaces the running instance)
    ahk_exe = find_autohotkey_v2()
    if ahk_exe is None:
        raise RuntimeError("Script salvo, mas AutoHotkey v2 não foi encontrado para recarregar.")

    _launch_detached_ahk(ahk_exe, script_path)

    # Wait briefly for the new script HWND to register IPC
    for _ in range(20):
        time.sleep(0.1)
        st = get_ahk_status(script_path)
        if st["running"] and st["ipcSupported"]:
            return {
                "ok": True,
                "scriptPath": str(script_path),
                "backupPath": str(backup_path) if backup_path else "",
                "legacyRemoved": legacy_removed,
                "legacyStopped": legacy_stopped,
                "legacyStartupConflict": legacy_startup_conflict,
                "status": st,
            }

    return {
        "ok": True,
        "scriptPath": str(script_path),
        "backupPath": str(backup_path) if backup_path else "",
        "legacyRemoved": legacy_removed,
        "legacyStopped": legacy_stopped,
        "legacyStartupConflict": legacy_startup_conflict,
        "status": get_ahk_status(script_path),
    }


def capture_physical_key(timeout_seconds: int = 10, script_path: Path | None = None) -> dict[str, Any]:
    """Capture a single physical key via AHK v2 InputHook while temporarily suspending active remaps."""
    ahk_exe = find_autohotkey_v2()
    if ahk_exe is None:
        raise RuntimeError("AutoHotkey v2 não encontrado para captura física de tecla.")

    cap_script = capture_script_path()
    if not cap_script.is_file():
        raise RuntimeError(f"Script de captura não encontrado: {cap_script}")

    target = (script_path or default_ahk_output_path()).resolve()
    hwnd, _ = _find_script_hwnd(target, fallback_paths=_legacy_startup_fallback(target))
    was_active_and_suspended = False

    # Temporarily suspend active remaps so physical key is captured verbatim
    if hwnd is not None:
        st_before = _send_ipc(hwnd, 0)
        if st_before == 10:
            _send_ipc(hwnd, 1)
            was_active_and_suspended = True

    fd, out_name = tempfile.mkstemp(prefix="kf-cap-", suffix=".json")
    os.close(fd)
    out_path = Path(out_name)

    try:
        proc = subprocess.run(
            [str(ahk_exe), str(cap_script), str(out_path), str(max(2, min(timeout_seconds, 20)))],
            capture_output=True,
            text=True,
            timeout=timeout_seconds + 5,
            creationflags=CREATE_NO_WINDOW if sys.platform == "win32" else 0,
        )
        if proc.returncode != 0 or not out_path.is_file():
            raise RuntimeError("Falha ao capturar tecla pelo AutoHotkey v2.")

        raw = out_path.read_text(encoding="utf-8").strip()
        if not raw:
            return {"captured": False, "reason": "timeout"}

        data = json.loads(raw)
        if data.get("status") != "ok":
            return {"captured": False, "reason": data.get("status", "timeout")}

        key_raw = str(data.get("key", "")).strip()
        sc_hex = str(data.get("sc", "")).strip()

        # Prefer canonical AHK key name if valid; fallback to scan code (great for ABNT2 Ç, /, \)
        chosen = ""
        if is_valid_key(key_raw):
            chosen = normalize_key(key_raw)
        elif sc_hex and is_valid_key(sc_hex):
            chosen = normalize_key(sc_hex)

        if not chosen:
            return {
                "captured": False,
                "reason": "unsupported",
                "rawKey": key_raw,
                "sc": sc_hex,
            }

        return {
            "captured": True,
            "key": chosen,
            "rawKey": key_raw,
            "vk": data.get("vk", ""),
            "sc": sc_hex,
        }
    finally:
        if was_active_and_suspended and hwnd is not None:
            _send_ipc(hwnd, 2)
        try:
            out_path.unlink(missing_ok=True)
        except OSError:
            pass
