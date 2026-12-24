"""Tests for keyforge.server against a real KeyForgeHTTPServer on an ephemeral localhost port."""

from __future__ import annotations

import http.client
import json
import re
import tempfile
import threading
import unittest
import uuid
from pathlib import Path

from tests._helpers import REAL_REMAPEAMENTOS_AHK, ahk_available, all_types_config, load_example

from keyforge import __version__
from keyforge.server import MAX_BODY_BYTES, ConfigStore, KeyForgeHTTPServer


class ServerTestBase(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.cfg_path = self.tmp / "config.json"
        # Unique file name: ahk_runtime also matches running AutoHotkey windows by file name only, so a generic
        # name like 'remapeamentos.ahk' would match (and IPC-message) the user's real running script.
        self.ahk_path = self.tmp / f"kf-test-{uuid.uuid4().hex[:10]}.ahk"
        self.store = ConfigStore(path=self.cfg_path, default_ahk_path=self.ahk_path)
        self.server = KeyForgeHTTPServer(("127.0.0.1", 0), self.store, auto_shutdown=False)
        self.port = self.server.server_address[1]
        self.token = self.server.session_token
        self.thread = threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
        self.thread.start()

    def tearDown(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=5)
        self._tmp.cleanup()

    def request(self, method: str, path: str, *, body=None, headers=None, raw_body: bytes | None = None):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=15)
        try:
            hdrs = dict(headers or {})
            data = raw_body
            if body is not None:
                data = json.dumps(body).encode("utf-8")
                hdrs.setdefault("Content-Type", "application/json")
            conn.request(method, path, body=data, headers=hdrs)
            resp = conn.getresponse()
            payload = resp.read()
            return resp.status, dict(resp.getheaders()), payload
        finally:
            conn.close()

    def get_json(self, path: str, **kw):
        status, headers, payload = self.request("GET", path, **kw)
        return status, json.loads(payload.decode("utf-8"))

    def post_json(self, path: str, body=None, *, token: str | None = "__default__", headers=None, raw_body=None):
        hdrs = dict(headers or {})
        if token == "__default__":
            token = self.token
        if token is not None:
            hdrs["X-KeyForge-Token"] = token
        status, _, payload = self.request("POST", path, body=body, headers=hdrs, raw_body=raw_body)
        return status, json.loads(payload.decode("utf-8"))


class StaticAndStateTests(ServerTestBase):
    def test_get_index_injects_token(self) -> None:
        status, headers, payload = self.request("GET", "/")
        self.assertEqual(status, 200)
        self.assertTrue(headers["Content-Type"].startswith("text/html"))
        self.assertEqual(headers.get("Cache-Control"), "no-store")
        self.assertEqual(headers.get("X-Content-Type-Options"), "nosniff")
        html = payload.decode("utf-8")
        self.assertNotIn("__KEYFORGE_TOKEN__", html)
        m = re.search(r'<meta name="keyforge-token" content="([^"]+)">', html)
        self.assertIsNotNone(m)
        self.assertEqual(m.group(1), self.token)

    def test_static_assets_content_types(self) -> None:
        for path, ctype in (("/app.js", "application/javascript"), ("/styles.css", "text/css"),
                            ("/favicon.svg", "image/svg+xml"), ("/index.html", "text/html")):
            with self.subTest(path=path):
                status, headers, _ = self.request("GET", path)
                self.assertEqual(status, 200)
                self.assertTrue(headers["Content-Type"].startswith(ctype))

    def test_missing_static_404(self) -> None:
        status, _, _ = self.request("GET", "/nao-existe.js")
        self.assertEqual(status, 404)

    def test_unknown_api_404(self) -> None:
        status, data = self.get_json("/api/nope")
        self.assertEqual(status, 404)
        self.assertIn("error", data)

    def test_path_traversal_blocked(self) -> None:
        for path in ("/../run.py", "/../keyforge/server.py", "/..\\run.py", "/../../README.md",
                     "//C:/Windows/win.ini", "/C:/Windows/win.ini", "/ui/../../run.py"):
            with self.subTest(path=path):
                status, _, payload = self.request("GET", path)
                self.assertIn(status, (403, 404), path)
                self.assertNotIn(b"def main", payload)
                self.assertNotIn(b"[fonts]", payload)
        status, _, _ = self.request("GET", "/../run.py")
        self.assertEqual(status, 403)

    def test_encoded_traversal_not_decoded(self) -> None:
        status, _, payload = self.request("GET", "/%2e%2e/run.py")
        self.assertEqual(status, 404)
        self.assertNotIn(b"def main", payload)

    def test_api_state(self) -> None:
        status, data = self.get_json("/api/state")
        self.assertEqual(status, 200)
        self.assertEqual(data["version"], __version__)
        self.assertEqual(data["configPath"], str(self.cfg_path))
        self.assertEqual(data["config"]["settings"]["ahkOutputPath"], str(self.ahk_path))
        self.assertEqual(data["config"]["profiles"][0]["rules"], [])
        self.assertEqual(data["warnings"], [])
        self.assertIn("AltTab", data["catalog"]["specialActions"])
        self.assertIn("SC027", data["catalog"]["keyLabels"])
        st = data["status"]
        self.assertFalse(st["running"])
        self.assertFalse(st["scriptExists"])
        self.assertEqual(Path(st["scriptPath"]), self.ahk_path.resolve())
        self.assertTrue(self.cfg_path.is_file())

    def test_api_status(self) -> None:
        status, data = self.get_json("/api/status")
        self.assertEqual(status, 200)
        self.assertFalse(data["status"]["running"])

    def test_localhost_host_allowed(self) -> None:
        status, _ = self.get_json("/api/state", headers={"Host": f"localhost:{self.port}"})
        self.assertEqual(status, 200)

    def test_sse_ready_event_requires_token_and_csp_on_static(self) -> None:
        # Without token -> 403
        status, _, _ = self.request("GET", "/api/events")
        self.assertEqual(status, 403)
        # Static response includes CSP header
        st_idx, hdrs_idx, _ = self.request("GET", "/")
        self.assertEqual(st_idx, 200)
        self.assertIn("default-src 'self'", hdrs_idx.get("Content-Security-Policy", ""))
        # With valid token -> 200 SSE
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        try:
            conn.request("GET", f"/api/events?token={self.token}")
            resp = conn.getresponse()
            self.assertEqual(resp.status, 200)
            self.assertTrue(resp.getheader("Content-Type").startswith("text/event-stream"))
            self.assertEqual(resp.fp.readline(), b"event: ready\n")
            self.assertEqual(resp.fp.readline(), b"data: ok\n")
        finally:
            conn.close()

    def test_non_ascii_token_returns_403_not_typeerror(self) -> None:
        status, data = self.post_json("/api/shutdown", {"token": "éé"}, token=None)
        self.assertEqual(status, 403)
        self.assertIn("Token", data["error"])
        status2, data2 = self.post_json("/api/preview", {}, token="éé".encode("utf-8").decode("latin-1"))
        self.assertEqual(status2, 403)
        self.assertIn("Token", data2["error"])

    def test_two_sse_clients_closing_one_keeps_server_alive(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            st = ConfigStore(path=Path(d) / "c.json", default_ahk_path=Path(d) / "k.ahk")
            srv = KeyForgeHTTPServer(("127.0.0.1", 0), st, auto_shutdown=True, shutdown_grace_seconds=0.25, startup_timeout_seconds=10.0, sse_ping_seconds=0.1)
            port = srv.server_address[1]
            t = threading.Thread(target=srv.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
            t.start()
            c1 = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
            c2 = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
            try:
                c1.request("GET", f"/api/events?token={srv.session_token}")
                r1 = c1.getresponse()
                self.assertEqual(r1.fp.readline(), b"event: ready\n")
                c2.request("GET", f"/api/events?token={srv.session_token}")
                r2 = c2.getresponse()
                self.assertEqual(r2.fp.readline(), b"event: ready\n")

                # Close window 1 (both response & connection) + send beacon (like browser beforeunload)
                r1.close()
                c1.close()
                cb = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
                cb.request("POST", "/api/shutdown", body=json.dumps({"token": srv.session_token}).encode("utf-8"),
                           headers={"Content-Type": "application/json"})
                self.assertEqual(cb.getresponse().status, 200)
                cb.close()

                # Wait longer than grace: server MUST stay alive because window 2 is open
                import time
                time.sleep(0.5)
                self.assertFalse(srv._shutting_down)
                self.assertEqual(srv._active_sse, 1)

                # Now close window 2: server must shut down cleanly after grace
                r2.close()
                c2.close()
                t.join(timeout=3.0)
                self.assertFalse(t.is_alive())
            finally:
                c2.close()
                srv.shutdown()
                srv.server_close()
                t.join(timeout=5)

    def test_startup_idle_timeout_stops_orphan_server(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            st = ConfigStore(path=Path(d) / "c.json", default_ahk_path=Path(d) / "k.ahk")
            srv = KeyForgeHTTPServer(("127.0.0.1", 0), st, auto_shutdown=True, shutdown_grace_seconds=0.1, startup_timeout_seconds=0.2)
            t = threading.Thread(target=srv.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
            t.start()
            t.join(timeout=3.0)
            srv.server_close()
            self.assertFalse(t.is_alive())


class OriginHostTests(ServerTestBase):
    BAD_HOSTS = ["evil.com", "127.0.0.1:1", "127.0.0.1.evil.com", "localhost"]
    BAD_ORIGINS = ["http://evil.com", "null", "https://127.0.0.1:{port}", "http://127.0.0.1:1", "http://localhost.evil.com:{port}"]

    def test_bad_host_rejected_on_get(self) -> None:
        for host in self.BAD_HOSTS:
            for path in ("/", "/api/state", "/api/status", "/api/events"):
                with self.subTest(host=host, path=path):
                    status, _, _ = self.request("GET", path, headers={"Host": host})
                    self.assertEqual(status, 403)

    def test_bad_origin_rejected_on_get(self) -> None:
        for origin in self.BAD_ORIGINS:
            with self.subTest(origin=origin):
                status, _, _ = self.request("GET", "/api/state", headers={"Origin": origin.format(port=self.port)})
                self.assertEqual(status, 403)

    def test_bad_host_or_origin_rejected_on_post_even_with_token(self) -> None:
        for host in self.BAD_HOSTS:
            with self.subTest(host=host):
                status, _ = self.post_json("/api/preview", None, headers={"Host": host})
                self.assertEqual(status, 403)
        for origin in self.BAD_ORIGINS:
            with self.subTest(origin=origin):
                status, _ = self.post_json("/api/preview", None, headers={"Origin": origin.format(port=self.port)})
                self.assertEqual(status, 403)

    def test_good_origin_accepted(self) -> None:
        for origin in (f"http://127.0.0.1:{self.port}", f"http://localhost:{self.port}"):
            with self.subTest(origin=origin):
                status, _ = self.post_json("/api/preview", {}, headers={"Origin": origin})
                self.assertEqual(status, 200)


class CsrfTests(ServerTestBase):
    ENDPOINTS = ["/api/config", "/api/preview", "/api/apply", "/api/pause", "/api/startup",
                 "/api/capture-key", "/api/import-ahk", "/api/unknown"]

    def test_missing_token_rejected_everywhere(self) -> None:
        before = self.cfg_path.read_bytes()
        for ep in self.ENDPOINTS:
            with self.subTest(ep=ep):
                status, data = self.post_json(ep, None, token=None)
                self.assertEqual(status, 403)
                self.assertIn("Token", data["error"])
        self.assertEqual(self.cfg_path.read_bytes(), before)

    def test_missing_token_with_large_body_never_processed(self) -> None:
        # The server answers 403 without draining the body; on Windows the client may then see a TCP reset
        # instead of the 403. Either way the request must not be processed.
        before = self.cfg_path.read_bytes()
        for ep in ("/api/config", "/api/apply", "/api/startup"):
            with self.subTest(ep=ep):
                try:
                    status, _ = self.post_json(ep, {"config": all_types_config()}, token=None)
                    self.assertEqual(status, 403)
                except (ConnectionError, http.client.HTTPException):
                    pass
        self.assertEqual(self.cfg_path.read_bytes(), before)
        self.assertFalse(self.ahk_path.exists())

    def test_wrong_token_rejected(self) -> None:
        for tok in ("", "x", self.token + "x", self.token.upper() if self.token.upper() != self.token else "zz"):
            with self.subTest(tok=tok):
                status, _ = self.post_json("/api/config", None, token=tok)
                self.assertEqual(status, 403)

    def test_shutdown_beacon_requires_token(self) -> None:
        status, _ = self.post_json("/api/shutdown", None, token=None, raw_body=b'{"token": "bad"}',
                                   headers={"Content-Type": "application/json"})
        self.assertEqual(status, 403)
        status, data = self.post_json("/api/shutdown", {"token": self.token}, token=None)
        self.assertEqual((status, data), (200, {"ok": True}))
        status, _ = self.post_json("/api/shutdown", None, headers={"Host": "evil.com"})
        self.assertEqual(status, 403)


class PostApiTests(ServerTestBase):
    def test_post_config_saves_and_persists(self) -> None:
        cfg = all_types_config()
        status, data = self.post_json("/api/config", {"config": cfg})
        self.assertEqual(status, 200)
        self.assertTrue(data["ok"])
        saved_rules = data["config"]["profiles"][0]["rules"]
        self.assertEqual(len(saved_rules), len(cfg["profiles"][0]["rules"]))
        self.assertEqual(data["config"]["settings"]["ahkOutputPath"], str(self.ahk_path))
        on_disk = json.loads(self.cfg_path.read_text(encoding="utf-8"))
        self.assertEqual(on_disk["profiles"][0]["rules"], saved_rules)
        # new store instance reloads the same config
        again = ConfigStore(path=self.cfg_path, default_ahk_path=self.ahk_path).get()
        self.assertEqual(again["profiles"][0]["rules"], saved_rules)
        status, state = self.get_json("/api/state")
        self.assertEqual(state["config"]["profiles"][0]["rules"], saved_rules)

    def test_post_config_bare_body_accepted(self) -> None:
        status, data = self.post_json("/api/config", load_example())
        self.assertEqual(status, 200)
        self.assertEqual(data["config"]["activeProfileId"], "example-numpad")

    def test_post_config_returns_warnings(self) -> None:
        cfg = all_types_config()
        cfg["profiles"][0]["rules"].append({"id": "w", "trigger": "Pause", "type": "special", "special": "AltTab"})
        status, data = self.post_json("/api/config", {"config": cfg})
        self.assertEqual(status, 200)
        self.assertTrue(any(w["ruleId"] == "w" for w in data["warnings"]))

    def test_post_config_invalid_rejected_and_not_persisted(self) -> None:
        before = self.cfg_path.read_bytes()
        bad_cfgs = [
            {"profiles": []},
            {"profiles": [{"rules": [{"trigger": "F1", "type": "disabled"}, {"trigger": "F1", "type": "disabled"}]}]},
            {"profiles": [{"rules": [{"trigger": "F1", "type": "text", "text": ""}]}]},
            {"profiles": [{"rules": [{"trigger": 'F1"', "type": "disabled"}]}]},
            {"profiles": [{"rules": [{"trigger": "F1", "type": "disabled", "appFilter": 'x")'}]}]},
        ]
        for cfg in bad_cfgs:
            with self.subTest(cfg=cfg):
                status, data = self.post_json("/api/config", {"config": cfg})
                self.assertEqual(status, 400)
                self.assertIn("error", data)
        self.assertEqual(self.cfg_path.read_bytes(), before)

    def test_bad_bodies(self) -> None:
        status, data = self.post_json("/api/config", raw_body=b"{not json", headers={"Content-Type": "application/json"})
        self.assertEqual(status, 400)
        self.assertIn("JSON", data["error"])
        status, data = self.post_json("/api/config", raw_body=b"[1,2]", headers={"Content-Type": "application/json"})
        self.assertEqual(status, 400)
        # header only (no body bytes), so the early 400 is not raced by a TCP reset on unread data
        status, data = self.post_json("/api/config", None,
                                      headers={"Content-Length": str(MAX_BODY_BYTES + 1)})
        self.assertEqual(status, 400)
        self.assertIn("limite", data["error"])

    def test_preview_from_body_and_from_store(self) -> None:
        status, data = self.post_json("/api/preview", {"config": load_example()})
        self.assertEqual(status, 200)
        self.assertIn("#Requires AutoHotkey v2.0", data["code"])
        self.assertIn('NumpadEnd::Send("^c") ; Copiar', data["code"])
        self.assertIsNone(data["validation"])
        self.assertEqual([w["level"] for w in data["warnings"]], ["info"])
        # store untouched by preview
        self.assertEqual(self.store.get()["profiles"][0]["rules"], [])
        status, data = self.post_json("/api/preview", {})
        self.assertEqual(status, 200)
        self.assertIn("; Nenhuma regra ativa neste perfil.", data["code"])

    def test_preview_invalid_config(self) -> None:
        status, data = self.post_json("/api/preview", {"config": {"profiles": [{"rules": [{"trigger": "F1;"}]}]}})
        self.assertEqual(status, 400)

    @unittest.skipUnless(ahk_available(), "AutoHotkey v2 não instalado")
    def test_preview_with_real_ahk_validation(self) -> None:
        status, data = self.post_json("/api/preview", {"config": all_types_config(), "validate": True})
        self.assertEqual(status, 200)
        self.assertEqual(data["validation"], {"valid": True, "skipped": False, "error": ""}, data["validation"])

    @unittest.skipUnless(ahk_available(), "AutoHotkey v2 não instalado")
    def test_preview_with_real_ahk_validation_example(self) -> None:
        status, data = self.post_json("/api/preview", {"config": load_example(), "validate": True})
        self.assertEqual(status, 200)
        self.assertEqual(data["validation"], {"valid": True, "skipped": False, "error": ""}, data["validation"])

    def test_import_ahk_text(self) -> None:
        status, data = self.post_json("/api/import-ahk", {"text": REAL_REMAPEAMENTOS_AHK})
        self.assertEqual(status, 200)
        self.assertTrue(data["ok"])
        self.assertEqual(len(data["rules"]), 13)
        self.assertEqual(data["skipped"], [])
        clear = [r for r in data["rules"] if r["trigger"] == "NumpadClear"][0]
        self.assertEqual((clear["type"], clear["holdKey"]), ("hybrid", "LAlt"))

    def test_import_ahk_from_current_file(self) -> None:
        status, data = self.post_json("/api/import-ahk", {"fromCurrentFile": True})
        self.assertEqual(status, 400)  # file does not exist yet
        self.ahk_path.write_text(REAL_REMAPEAMENTOS_AHK, encoding="utf-8")
        status, data = self.post_json("/api/import-ahk", {"fromCurrentFile": True})
        self.assertEqual(status, 200)
        self.assertEqual(len(data["rules"]), 13)

    def test_import_ahk_empty_rejected(self) -> None:
        for body in ({}, {"text": ""}, {"text": "   "}, {"text": 123}):
            with self.subTest(body=body):
                status, _ = self.post_json("/api/import-ahk", body)
                self.assertEqual(status, 400)

    def test_discard_reverts_unapplied_changes_and_preserves_ui_prefs(self) -> None:
        # Initially in sync
        _, st0 = self.get_json("/api/state")
        self.assertFalse(st0["hasPendingChanges"])
        # Save an edit + change UI theme to light
        cfg = load_example()
        cfg["settings"]["theme"] = "light"
        cfg["settings"]["layout"] = "compact_75"
        status, data = self.post_json("/api/config", {"config": cfg})
        self.assertEqual(status, 200)
        self.assertTrue(data["hasPendingChanges"])
        # Discard without token rejected (CSRF)
        st_bad, _ = self.post_json("/api/discard", {}, token=None)
        self.assertEqual(st_bad, 403)
        # Discard with token restores applied rules (empty) while keeping theme/layout!
        status, disc = self.post_json("/api/discard", {})
        self.assertEqual(status, 200)
        self.assertTrue(disc["ok"])
        self.assertFalse(disc["hasPendingChanges"])
        self.assertEqual(disc["config"]["profiles"][0]["rules"], [])
        self.assertEqual(disc["config"]["settings"]["theme"], "light")
        self.assertEqual(disc["config"]["settings"]["layout"], "compact_75")
        # Marking applied clears pending changes
        self.post_json("/api/config", {"config": cfg})
        self.assertTrue(self.store.has_pending_changes())
        self.store.mark_applied()
        self.assertFalse(self.store.has_pending_changes())

    def test_unknown_post_endpoint_404(self) -> None:
        status, _ = self.post_json("/api/nope", {})
        self.assertEqual(status, 404)

    def test_pause_without_running_script_returns_422(self) -> None:
        status, data = self.post_json("/api/pause", {"paused": True})
        self.assertEqual(status, 422)
        self.assertIn("não está em execução", data["error"])


class ConfigStoreTests(unittest.TestCase):
    def test_corrupted_config_backed_up_and_reset(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "config.json"
            p.write_text("{corrupted1", encoding="utf-8")
            store = ConfigStore(path=p, default_ahk_path=Path(d) / "x.ahk")
            corrupted_files = list(Path(d).glob("config.corrupted-*.json"))
            self.assertEqual(len(corrupted_files), 1)
            self.assertEqual(corrupted_files[0].read_text(encoding="utf-8"), "{corrupted1")
            self.assertEqual(store.get()["profiles"][0]["rules"], [])
            self.assertTrue(p.is_file())
            # Second corruption must NOT overwrite the first backup
            p.write_text("{corrupted2", encoding="utf-8")
            ConfigStore(path=p, default_ahk_path=Path(d) / "x.ahk")
            corrupted_files_2 = list(Path(d).glob("config.corrupted-*.json"))
            self.assertEqual(len(corrupted_files_2), 2)
            self.assertEqual({f.read_text(encoding="utf-8") for f in corrupted_files_2}, {"{corrupted1", "{corrupted2"})

    def test_transient_permission_error_not_treated_as_corruption(self) -> None:
        from unittest import mock

        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "config.json"
            p.write_text('{"profiles":[{"name":"MEU","rules":[]}]}', encoding="utf-8")
            with mock.patch.object(Path, "read_bytes", side_effect=PermissionError("locked")):
                with self.assertRaises(PermissionError):
                    ConfigStore(path=p, default_ahk_path=Path(d) / "x.ahk")
            self.assertTrue(p.is_file())
            self.assertEqual(list(Path(d).glob("config.corrupted-*.json")), [])

    def test_bad_utf8_and_type_error_backed_up_and_reset(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "config.json"
            p.write_bytes(b"\xff\xfe\x80\x81")
            store = ConfigStore(path=p, default_ahk_path=Path(d) / "x.ahk")
            self.assertEqual(len(list(Path(d).glob("config.corrupted-*.json"))), 1)
            self.assertEqual(store.get()["profiles"][0]["rules"], [])
            # Structural TypeError (e.g. modifiers=5)
            p.write_text('{"profiles":[{"name":"P","rules":[{"trigger":"F1","type":"send","targetKey":"a","modifiers":5}]}]}', encoding="utf-8")
            store2 = ConfigStore(path=p, default_ahk_path=Path(d) / "x.ahk")
            self.assertEqual(len(list(Path(d).glob("config.corrupted-*.json"))), 2)
            self.assertEqual(store2.get()["profiles"][0]["rules"], [])

    def test_get_returns_copy(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            store = ConfigStore(path=Path(d) / "c.json", default_ahk_path=Path(d) / "x.ahk")
            cfg = store.get()
            cfg["profiles"][0]["name"] = "mutated"
            self.assertNotEqual(store.get()["profiles"][0]["name"], "mutated")

    def test_save_invalid_keeps_previous(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "c.json"
            store = ConfigStore(path=p, default_ahk_path=Path(d) / "x.ahk")
            store.save(load_example())
            before = p.read_bytes()
            with self.assertRaises(ValueError):
                store.save({"profiles": []})
            self.assertEqual(p.read_bytes(), before)
            self.assertEqual(store.get()["activeProfileId"], "example-numpad")
            self.assertEqual([f.name for f in Path(d).iterdir() if f.name.startswith(".cfg-")], [])


if __name__ == "__main__":
    unittest.main()
