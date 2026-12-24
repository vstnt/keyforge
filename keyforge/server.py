"""Hardened localhost HTTP server & REST API for KeyForge desktop editor."""

from __future__ import annotations

import json
import mimetypes
import os
import secrets
import tempfile
import threading
import time
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

from . import __version__
from .ahk_runtime import (
    apply_and_reload,
    capture_physical_key,
    ensure_startup_shortcut,
    get_ahk_status,
    set_paused,
    start_ahk_script,
    validate_ahk_code,
)
from .generator import generate_ahk
from .importer import import_ahk_text
from .keys import ALL_SPECIAL_ACTIONS, ALTTAB_ACTIONS, KEY_DISPLAY_LABELS, MODIFIER_LABELS
from .model import (
    analyze_warnings,
    default_config,
    get_active_profile,
    normalize_config,
)
from .paths import (
    config_path,
    default_ahk_output_path,
    launcher_vbs_path,
    ui_dir,
)

MAX_BODY_BYTES = 512 * 1024  # 512 KB


def _effective_snapshot(cfg: dict[str, Any]) -> dict[str, Any]:
    """Compare only AHK-relevant config fields (ignoring updatedAt and pure UI view prefs)."""
    st = cfg.get("settings") or {}
    return {
        "activeProfileId": cfg.get("activeProfileId"),
        "profiles": cfg.get("profiles"),
        "settings": {
            "ahkOutputPath": st.get("ahkOutputPath", ""),
            "startWithWindows": bool(st.get("startWithWindows", True)),
            "trayOpensEditor": bool(st.get("trayOpensEditor", True)),
        },
    }


class ConfigStore:
    """Thread-safe atomic JSON configuration persistence with last-applied snapshot for Discard."""

    def __init__(self, path: Path | None = None, default_ahk_path: Path | None = None) -> None:
        self.path = path or config_path()
        self.applied_path = self.path.with_name(f"{self.path.stem}.applied.json")
        self.default_ahk_path = str(default_ahk_path or default_ahk_output_path())
        self._lock = threading.Lock()
        self._config = self._load_or_init()
        self._applied_config = self._load_or_seed_applied()

    def _load_or_init(self) -> dict[str, Any]:
        if self.path.is_file():
            # Let transient I/O errors (e.g. PermissionError) propagate instead of renaming a valid file.
            raw_bytes = self.path.read_bytes()
            try:
                raw_text = raw_bytes.decode("utf-8-sig")
                raw = json.loads(raw_text)
                return normalize_config(raw, default_output_path=self.default_ahk_path)
            except (UnicodeDecodeError, json.JSONDecodeError, ValueError, TypeError, RecursionError):
                # Preserve invalid/corrupted file with unique timestamped name before resetting
                stamp = time.strftime("%Y%m%d-%H%M%S")
                bad = self.path.with_name(f"{self.path.stem}.corrupted-{stamp}.json")
                counter = 1
                while bad.exists():
                    bad = self.path.with_name(f"{self.path.stem}.corrupted-{stamp}-{counter}.json")
                    counter += 1
                self.path.replace(bad)
        cfg = normalize_config(default_config(self.default_ahk_path), default_output_path=self.default_ahk_path)
        self._write_atomic(cfg, self.path)
        return cfg

    def _load_or_seed_applied(self) -> dict[str, Any]:
        if self.applied_path.is_file():
            try:
                raw = json.loads(self.applied_path.read_bytes().decode("utf-8-sig"))
                return normalize_config(raw, default_output_path=self.default_ahk_path)
            except Exception:
                pass
        # Seed baseline snapshot from current config so Discard works cleanly on first session
        baseline = json.loads(json.dumps(self._config))
        try:
            self._write_atomic(baseline, self.applied_path)
        except OSError:
            pass
        return baseline

    def _write_atomic(self, cfg: dict[str, Any], dest: Path | None = None) -> None:
        target = dest or self.path
        target.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(prefix=".cfg-", suffix=".json", dir=str(target.parent))
        try:
            with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
                json.dump(cfg, f, ensure_ascii=False, indent=2)
                f.write("\n")
            os.replace(tmp, target)
        except Exception:
            try:
                os.unlink(tmp)
            except OSError:
                pass
            raise

    def get(self) -> dict[str, Any]:
        with self._lock:
            return json.loads(json.dumps(self._config))

    def has_pending_changes(self) -> bool:
        with self._lock:
            return _effective_snapshot(self._config) != _effective_snapshot(self._applied_config)

    def save(self, raw_cfg: dict[str, Any]) -> dict[str, Any]:
        norm = normalize_config(raw_cfg, default_output_path=self.default_ahk_path)
        with self._lock:
            self._write_atomic(norm, self.path)
            self._config = norm
            return json.loads(json.dumps(self._config))

    def mark_applied(self, cfg: dict[str, Any] | None = None) -> None:
        with self._lock:
            snap = json.loads(json.dumps(cfg if cfg is not None else self._config))
            self._write_atomic(snap, self.applied_path)
            self._applied_config = snap

    def discard_changes(self) -> dict[str, Any]:
        """Revert profiles and AHK settings back to the last applied snapshot, preserving UI view prefs."""
        with self._lock:
            restored = json.loads(json.dumps(self._applied_config))
            # Preserve current UI preferences (layout, theme, numLockView)
            cur_st = self._config.get("settings") or {}
            rest_st = restored.setdefault("settings", {})
            for ui_key in ("layout", "theme", "numLockView"):
                if ui_key in cur_st:
                    rest_st[ui_key] = cur_st[ui_key]
            norm = normalize_config(restored, default_output_path=self.default_ahk_path)
            self._write_atomic(norm, self.path)
            self._config = norm
            return json.loads(json.dumps(self._config))


class KeyForgeHTTPServer(ThreadingHTTPServer):
    allow_reuse_address = True
    daemon_threads = True

    def __init__(
        self,
        server_address: tuple[str, int],
        store: ConfigStore,
        *,
        auto_shutdown: bool = True,
        shutdown_grace_seconds: float = 4.0,
        startup_timeout_seconds: float = 45.0,
        sse_ping_seconds: float = 1.0,
    ) -> None:
        self.store = store
        self.session_token = secrets.token_urlsafe(24)
        self.auto_shutdown = auto_shutdown
        self.shutdown_grace_seconds = shutdown_grace_seconds
        self.startup_timeout_seconds = startup_timeout_seconds
        self.sse_ping_seconds = sse_ping_seconds
        self._clients_lock = threading.Lock()
        self._active_sse = 0
        self._had_client = False
        self._shutdown_timer: threading.Timer | None = None
        self._shutting_down = False
        super().__init__(server_address, KeyForgeHandler)
        if self.auto_shutdown and self.startup_timeout_seconds > 0:
            self._shutdown_timer = threading.Timer(self.startup_timeout_seconds, self._maybe_shutdown)
            self._shutdown_timer.daemon = True
            self._shutdown_timer.start()

    def client_connected(self) -> None:
        with self._clients_lock:
            self._active_sse += 1
            self._had_client = True
            if self._shutdown_timer is not None:
                self._shutdown_timer.cancel()
                self._shutdown_timer = None

    def client_disconnected(self) -> None:
        with self._clients_lock:
            self._active_sse = max(0, self._active_sse - 1)
            if self.auto_shutdown and self._had_client and self._active_sse == 0 and not self._shutting_down:
                self._shutdown_timer = threading.Timer(self.shutdown_grace_seconds, self._maybe_shutdown)
                self._shutdown_timer.daemon = True
                self._shutdown_timer.start()

    def request_shutdown(self) -> None:
        with self._clients_lock:
            if not self._shutting_down:
                self._shutting_down = True
                t = threading.Thread(target=self.shutdown, daemon=True)
                t.start()

    def _maybe_shutdown(self) -> None:
        with self._clients_lock:
            if self._active_sse == 0 and not self._shutting_down:
                self._shutting_down = True
                t = threading.Thread(target=self.shutdown, daemon=True)
                t.start()


class KeyForgeHandler(BaseHTTPRequestHandler):
    server: KeyForgeHTTPServer

    def log_message(self, format: str, *args: Any) -> None:
        # Suppress noisy console logs in desktop app mode unless DEBUG is set
        if os.environ.get("KEYFORGE_DEBUG"):
            super().log_message(format, *args)

    def _token_matches(self, token: str) -> bool:
        if not isinstance(token, str) or not token:
            return False
        return secrets.compare_digest(token.encode("utf-8"), self.server.session_token.encode("utf-8"))

    def _allowed_origin(self) -> bool:
        port = self.server.server_address[1]
        expected_hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}
        host = (self.headers.get("Host") or "").strip().lower()
        if not host or host not in expected_hosts:
            return False
        origin = (self.headers.get("Origin") or "").strip().lower()
        if origin and origin not in {f"http://127.0.0.1:{port}", f"http://localhost:{port}"}:
            return False
        return True

    def _check_csrf(self) -> bool:
        if not self._allowed_origin():
            return False
        token = (self.headers.get("X-KeyForge-Token") or "").strip()
        return self._token_matches(token)

    def _drain_small_body(self) -> None:
        """Read and discard small unread request bodies before rejecting to avoid TCP RST on Windows."""
        clen_raw = self.headers.get("Content-Length")
        if not clen_raw:
            return
        try:
            clen = int(clen_raw)
        except ValueError:
            return
        if 0 < clen <= 65536:
            try:
                self.rfile.read(clen)
            except OSError:
                pass

    def _send_json(self, payload: Any, status: int = HTTPStatus.OK) -> None:
        raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(raw)

    def _read_json_body(self) -> dict[str, Any]:
        clen_raw = self.headers.get("Content-Length")
        if not clen_raw:
            return {}
        try:
            clen = int(clen_raw)
        except ValueError as exc:
            raise ValueError("Content-Length inválido.") from exc
        if clen < 0 or clen > MAX_BODY_BYTES:
            raise ValueError("Corpo da requisição excede o limite permitido.")
        if clen == 0:
            return {}
        raw = self.rfile.read(clen)
        try:
            data = json.loads(raw.decode("utf-8"))
        except Exception as exc:
            raise ValueError("JSON inválido.") from exc
        if not isinstance(data, dict):
            raise ValueError("Esperado objeto JSON.")
        return data

    def _serve_static(self, rel_path: str) -> None:
        if not self._allowed_origin():
            self._send_json({"error": "Host não autorizado."}, HTTPStatus.FORBIDDEN)
            return

        root = ui_dir().resolve()
        clean = "index.html" if rel_path in ("", "/") else rel_path.lstrip("/")
        target = (root / clean).resolve()

        # Prevent path traversal
        try:
            target.relative_to(root)
        except ValueError:
            self._send_json({"error": "Caminho inválido."}, HTTPStatus.FORBIDDEN)
            return

        if not target.is_file():
            self._send_json({"error": "Arquivo não encontrado."}, HTTPStatus.NOT_FOUND)
            return

        ctype, _ = mimetypes.guess_type(str(target))
        if target.suffix == ".js":
            ctype = "application/javascript; charset=utf-8"
        elif target.suffix == ".css":
            ctype = "text/css; charset=utf-8"
        elif target.suffix == ".html":
            ctype = "text/html; charset=utf-8"
        elif target.suffix == ".svg":
            ctype = "image/svg+xml"
        else:
            ctype = ctype or "application/octet-stream"

        data = target.read_bytes()
        if target.name == "index.html":
            # Inject per-session CSRF token into index.html meta tag
            html = data.decode("utf-8").replace("__KEYFORGE_TOKEN__", self.server.session_token)
            data = html.encode("utf-8")

        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self'; object-src 'none'; base-uri 'self'; frame-ancestors 'none'",
        )
        self.end_headers()
        self.wfile.write(data)

    def _handle_sse(self, query: str) -> None:
        if not self._allowed_origin():
            self._send_json({"error": "Origem não autorizada."}, HTTPStatus.FORBIDDEN)
            return
        qs = parse_qs(query)
        token = (qs.get("token") or [""])[0].strip()
        if not self._token_matches(token):
            self._send_json({"error": "Token de sessão inválido ou ausente."}, HTTPStatus.FORBIDDEN)
            return

        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
        self.send_header("Cache-Control", "no-cache")
        self.send_header("Connection", "keep-alive")
        self.end_headers()

        self.close_connection = True
        self.server.client_connected()
        try:
            self.wfile.write(b"event: ready\ndata: ok\n\n")
            self.wfile.flush()
            while not self.server._shutting_down:
                time.sleep(self.server.sse_ping_seconds)
                self.wfile.write(b": ping\n\n")
                self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, OSError):
            pass
        finally:
            self.server.client_disconnected()

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path

        if path == "/api/events":
            self._handle_sse(parsed.query)
            return

        if path == "/api/state":
            if not self._allowed_origin():
                self._send_json({"error": "Host não autorizado."}, HTTPStatus.FORBIDDEN)
                return
            cfg = self.server.store.get()
            profile = get_active_profile(cfg)
            ahk_path = Path(cfg["settings"]["ahkOutputPath"]) if cfg["settings"].get("ahkOutputPath") else None
            self._send_json(
                {
                    "version": __version__,
                    "config": cfg,
                    "configPath": str(self.server.store.path),
                    "hasPendingChanges": self.server.store.has_pending_changes(),
                    "warnings": analyze_warnings(profile),
                    "status": get_ahk_status(ahk_path),
                    "catalog": {
                        "specialActions": ALL_SPECIAL_ACTIONS,
                        "altTabActions": ALTTAB_ACTIONS,
                        "keyLabels": KEY_DISPLAY_LABELS,
                        "modifierLabels": MODIFIER_LABELS,
                    },
                }
            )
            return

        if path == "/api/status":
            if not self._allowed_origin():
                self._send_json({"error": "Host não autorizado."}, HTTPStatus.FORBIDDEN)
                return
            cfg = self.server.store.get()
            ahk_path = Path(cfg["settings"]["ahkOutputPath"]) if cfg["settings"].get("ahkOutputPath") else None
            self._send_json({"status": get_ahk_status(ahk_path)})
            return

        if path.startswith("/api/"):
            self._send_json({"error": "Endpoint não encontrado."}, HTTPStatus.NOT_FOUND)
            return

        self._serve_static(path)

    def do_POST(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path

        # Shutdown beacon acknowledges close; SSE disconnect owns the single client_disconnected() decrement.
        if path == "/api/shutdown":
            if not self._allowed_origin():
                self._drain_small_body()
                self._send_json({"error": "Origem não autorizada."}, HTTPStatus.FORBIDDEN)
                return
            token = (self.headers.get("X-KeyForge-Token") or "").strip()
            if not token:
                try:
                    body = self._read_json_body()
                    token = str(body.get("token", ""))
                except ValueError:
                    token = ""
            if not self._token_matches(token):
                self._send_json({"error": "Token inválido."}, HTTPStatus.FORBIDDEN)
                return
            self._send_json({"ok": True})
            return

        if not self._check_csrf():
            self._drain_small_body()
            self._send_json({"error": "Token de sessão inválido ou ausente."}, HTTPStatus.FORBIDDEN)
            return

        try:
            body = self._read_json_body()

            if path == "/api/config":
                saved = self.server.store.save(body.get("config", body))
                profile = get_active_profile(saved)
                self._send_json(
                    {
                        "ok": True,
                        "config": saved,
                        "hasPendingChanges": self.server.store.has_pending_changes(),
                        "warnings": analyze_warnings(profile),
                    }
                )
                return

            if path == "/api/discard":
                restored = self.server.store.discard_changes()
                profile = get_active_profile(restored)
                self._send_json(
                    {
                        "ok": True,
                        "config": restored,
                        "hasPendingChanges": self.server.store.has_pending_changes(),
                        "warnings": analyze_warnings(profile),
                    }
                )
                return

            if path == "/api/preview":
                cfg = body.get("config") or self.server.store.get()
                norm = normalize_config(cfg, default_output_path=self.server.store.default_ahk_path)
                launcher = str(launcher_vbs_path()) if launcher_vbs_path().is_file() else ""
                code = generate_ahk(norm, editor_launcher_path=launcher)
                validation = validate_ahk_code(code) if body.get("validate", False) else None
                self._send_json(
                    {
                        "ok": True,
                        "code": code,
                        "warnings": analyze_warnings(get_active_profile(norm)),
                        "validation": validation,
                    }
                )
                return

            if path == "/api/apply":
                cfg_in = body.get("config")
                saved = self.server.store.save(cfg_in) if cfg_in is not None else self.server.store.get()
                res = apply_and_reload(
                    saved,
                    clean_legacy_startup_copy=bool(body.get("cleanLegacyStartupCopy", False)),
                )
                self.server.store.mark_applied(saved)
                self._send_json(
                    {
                        **res,
                        "config": saved,
                        "hasPendingChanges": False,
                        "warnings": analyze_warnings(get_active_profile(saved)),
                    }
                )
                return

            if path == "/api/pause":
                cfg = self.server.store.get()
                ahk_path = Path(cfg["settings"]["ahkOutputPath"]) if cfg["settings"].get("ahkOutputPath") else None
                paused = bool(body.get("paused", True))
                st = set_paused(paused, ahk_path)
                self._send_json({"ok": True, "status": st})
                return

            if path == "/api/start":
                cfg = self.server.store.get()
                ahk_path = Path(cfg["settings"]["ahkOutputPath"]) if cfg["settings"].get("ahkOutputPath") else None
                st = start_ahk_script(ahk_path)
                self._send_json({"ok": True, "status": st})
                return

            if path == "/api/startup":
                cfg = self.server.store.get()
                enabled = bool(body.get("enabled", True))
                ahk_path = Path(cfg["settings"]["ahkOutputPath"])
                # Apply Startup shortcut FIRST; only persist setting if shortcut succeeded
                res = ensure_startup_shortcut(ahk_path, enabled=enabled)
                cfg["settings"]["startWithWindows"] = enabled
                saved = self.server.store.save(cfg)
                self._send_json({"ok": True, "startup": res, "config": saved, "status": get_ahk_status(ahk_path)})
                return

            if path == "/api/capture-key":
                cfg = self.server.store.get()
                ahk_path = Path(cfg["settings"]["ahkOutputPath"]) if cfg["settings"].get("ahkOutputPath") else None
                timeout = int(body.get("timeout", 10))
                res = capture_physical_key(timeout_seconds=timeout, script_path=ahk_path)
                self._send_json({"ok": True, **res})
                return

            if path == "/api/import-ahk":
                ahk_text = body.get("text")
                if not ahk_text and body.get("fromCurrentFile"):
                    cfg = self.server.store.get()
                    ahk_raw = cfg["settings"]["ahkOutputPath"]
                    ahk_path = Path(ahk_raw)
                    rest = ahk_raw[2:] if (len(ahk_raw) >= 2 and ahk_raw[0].isalpha() and ahk_raw[1] == ":") else ahk_raw
                    if ":" in rest or ahk_path.suffix.lower() != ".ahk":
                        raise ValueError("Apenas arquivos regulares .ahk podem ser importados do disco.")
                    if not ahk_path.is_file():
                        raise ValueError(f"Arquivo AHK não encontrado em {ahk_path}")
                    ahk_text = ahk_path.read_text(encoding="utf-8-sig", errors="replace")
                if not isinstance(ahk_text, str) or not ahk_text.strip():
                    raise ValueError("Envie o conteúdo de um script .ahk válido.")
                result = import_ahk_text(ahk_text)
                self._send_json({"ok": True, **result})
                return

            self._send_json({"error": "Endpoint não encontrado."}, HTTPStatus.NOT_FOUND)
        except ValueError as exc:
            self._send_json({"error": str(exc)}, HTTPStatus.BAD_REQUEST)
        except RuntimeError as exc:
            self._send_json({"error": str(exc)}, HTTPStatus.UNPROCESSABLE_ENTITY)
        except Exception as exc:
            self._send_json({"error": f"Erro interno: {exc}"}, HTTPStatus.INTERNAL_SERVER_ERROR)
