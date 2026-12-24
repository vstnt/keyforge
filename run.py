"""KeyForge desktop launcher and CLI entry point."""

from __future__ import annotations

import argparse
import json
import os
import socket
import subprocess
import sys
import threading
import time
import webbrowser
from pathlib import Path

from keyforge.ahk_runtime import apply_and_reload
from keyforge.importer import import_ahk_text
from keyforge.model import get_active_profile
from keyforge.paths import find_edge_exe, runtime_state_dir
from keyforge.server import ConfigStore, KeyForgeHTTPServer


def _instance_file() -> Path:
    return runtime_state_dir() / "instance.json"


def _is_port_open(port: int) -> bool:
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=0.3):
            return True
    except OSError:
        return False


def _read_running_instance_url() -> str | None:
    inst = _instance_file()
    if not inst.is_file():
        return None
    try:
        data = json.loads(inst.read_text(encoding="utf-8"))
        port = int(data.get("port", 0))
        if port > 0 and _is_port_open(port):
            return f"http://127.0.0.1:{port}/"
    except Exception:
        pass
    return None


def _write_instance_info(port: int) -> None:
    inst = _instance_file()
    inst.write_text(
        json.dumps({"port": port, "pid": os.getpid()}, indent=2),
        encoding="utf-8",
    )


def _clear_instance_info(port: int) -> None:
    inst = _instance_file()
    try:
        if inst.is_file():
            data = json.loads(inst.read_text(encoding="utf-8"))
            if int(data.get("port", 0)) == port:
                inst.unlink(missing_ok=True)
    except Exception:
        pass


def open_app_window(url: str) -> None:
    """Open KeyForge in a clean Edge --app desktop window (isolated profile), or fallback to default browser."""
    edge = find_edge_exe()
    if edge is not None:
        profile_dir = runtime_state_dir() / "edge-app-profile"
        profile_dir.mkdir(parents=True, exist_ok=True)
        cmd = [
            str(edge),
            f"--app={url}",
            f"--user-data-dir={profile_dir}",
            "--window-size=1400,880",
            "--no-first-run",
            "--no-default-browser-check",
            "--disable-extensions",
        ]
        try:
            subprocess.Popen(cmd)
            return
        except OSError:
            pass
    webbrowser.open(url)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="KeyForge — Editor Visual de Remapeamentos AutoHotkey v2")
    parser.add_argument("--port", type=int, default=0, help="Porta local (0 = porta livre automática)")
    parser.add_argument("--no-browser", action="store_true", help="Não abrir janela do aplicativo automaticamente")
    parser.add_argument("--no-auto-shutdown", action="store_true", help="Manter servidor aberto após fechar a janela")
    parser.add_argument("--import-ahk", type=str, default="", help="Importa um arquivo .ahk para o perfil ativo e sai")
    parser.add_argument("--apply", action="store_true", help="Gera, valida e recarrega o script AHK ativo e sai")
    parser.add_argument("--clean-legacy-startup", action="store_true", help="Remove cópia duplicada antiga no Startup ao aplicar")
    args = parser.parse_args(argv)

    store = ConfigStore()

    if args.import_ahk:
        src = Path(args.import_ahk).expanduser().resolve()
        if not src.is_file():
            print(f"Arquivo não encontrado: {src}", file=sys.stderr)
            return 1
        res = import_ahk_text(src.read_text(encoding="utf-8-sig", errors="replace"))
        cfg = store.get()
        prof = get_active_profile(cfg)
        prof["rules"] = res["rules"]
        store.save(cfg)
        print(f"Importadas {len(res['rules'])} regras de {src} (ignoradas: {len(res['skipped'])}).")
        if not args.apply:
            return 0

    if args.apply:
        cfg_now = store.get()
        res = apply_and_reload(cfg_now, clean_legacy_startup_copy=args.clean_legacy_startup)
        store.mark_applied(cfg_now)
        print(f"Script aplicado e recarregado: {res['scriptPath']}")
        return 0

    # Reuse already running KeyForge desktop server if open
    if args.port == 0 and not args.no_browser:
        existing_url = _read_running_instance_url()
        if existing_url:
            open_app_window(existing_url)
            return 0

    server = KeyForgeHTTPServer(
        ("127.0.0.1", args.port),
        store,
        auto_shutdown=not args.no_auto_shutdown,
        shutdown_grace_seconds=4.5,
    )
    actual_port = server.server_address[1]
    url = f"http://127.0.0.1:{actual_port}/"
    _write_instance_info(actual_port)

    if args.no_browser:
        print(f"KeyForge rodando em {url}", flush=True)
    else:
        def _launch() -> None:
            time.sleep(0.15)
            open_app_window(url)

        threading.Thread(target=_launch, daemon=True).start()

    try:
        server.serve_forever(poll_interval=0.4)
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        _clear_instance_info(actual_port)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
