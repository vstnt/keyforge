"""Integration tests with the real AutoHotkey64.exe (/validate) plus keyforge.ahk_runtime and keyforge.paths units."""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import time
import unittest
import uuid
from pathlib import Path
from unittest import mock

from tests._helpers import (
    REAL_REMAPEAMENTOS_AHK,
    SCRIPTS_DIR,
    TRICKY_TEXT,
    ahk_available,
    all_types_config,
    load_example,
    make_config,
)

from keyforge import ahk_runtime, paths
from keyforge.generator import generate_ahk
from keyforge.importer import import_ahk_text
from keyforge.paths import find_autohotkey_v2

HAS_AHK = ahk_available()
LAUNCHER = str(paths.launcher_vbs_path())


def assert_valid(tc: unittest.TestCase, code: str) -> None:
    res = ahk_runtime.validate_ahk_code(code)
    tc.assertFalse(res["skipped"], res)
    tc.assertTrue(res["valid"], f"AutoHotkey /validate falhou:\n{res['error']}\n--- script ---\n{code}")


@unittest.skipUnless(HAS_AHK, "AutoHotkey v2 não instalado")
class RealAhkValidationTests(unittest.TestCase):
    def test_ahk_is_v2(self) -> None:
        exe = find_autohotkey_v2()
        self.assertIsNotNone(exe)
        self.assertTrue(Path(exe).is_file())

    def test_example_numpad_productivity(self) -> None:
        assert_valid(self, generate_ahk(load_example(), editor_launcher_path=LAUNCHER))

    def test_all_types_all_hybrid_modes_scancodes_hotif_specials(self) -> None:
        cfg = all_types_config()
        code = generate_ahk(cfg, editor_launcher_path=LAUNCHER)
        # sanity: the script really contains everything the brief asks for
        for needle in ("SC027::", "SC056::", "SC073::", "SC073::\n", '#HotIf WinActive("ahk_exe Code.exe")',
                       '#HotIf WinActive("ahk_exe My App.exe")', "SendText(", "~Insert & Home::",
                       "F10::return", 'KeyWait("CapsLock", "T0.18")', 'Send("^!+#=")', 'Send("!\\")'):
            with self.subTest(needle=needle):
                self.assertIn(needle, code)
        assert_valid(self, code)

    def test_all_types_without_semicolon_in_strings(self) -> None:
        """Same coverage as above minus ' ;' inside strings, isolating every other construct from that bug."""
        cfg = all_types_config()
        for r in cfg["profiles"][0]["rules"]:
            if r.get("text"):
                r["text"] = r["text"].replace(" ;", ";")
        cfg["profiles"][0]["name"] = 'Perfil "Completo" ç `x` {y}'
        code = generate_ahk(cfg, editor_launcher_path=LAUNCHER)
        self.assertNotIn(" ;", "".join(line.split(" ; ")[0] for line in code.splitlines() if "SendText" in line))
        assert_valid(self, code)

    def test_sendtext_semicolon_after_space(self) -> None:
        assert_valid(self, generate_ahk(make_config([{"trigger": "F1", "type": "text", "text": "a ; b"}])))

    def test_profile_name_semicolon_after_space(self) -> None:
        assert_valid(self, generate_ahk(make_config([], name="Casa ; trabalho")))

    def test_all_types_without_launcher_and_tray_disabled(self) -> None:
        cfg = all_types_config()
        cfg["settings"]["trayOpensEditor"] = False
        assert_valid(self, generate_ahk(cfg, editor_launcher_path=LAUNCHER))
        assert_valid(self, generate_ahk(all_types_config(), editor_launcher_path=""))

    def test_empty_profile(self) -> None:
        assert_valid(self, generate_ahk(make_config([])))

    def test_every_special_action(self) -> None:
        from keyforge.keys import ALL_SPECIAL_ACTIONS

        keys = [f"F{i}" for i in range(1, 25)] + [f"Numpad{i}" for i in range(10)]
        specials = sorted(ALL_SPECIAL_ACTIONS)
        self.assertLessEqual(len(specials), len(keys))
        rules = [{"trigger": k, "type": "special", "special": s} for k, s in zip(keys, specials)]
        assert_valid(self, generate_ahk(make_config(rules)))
        combos = [{"withKey": k, "actionType": "special", "special": s} for k, s in zip(keys, specials)]
        assert_valid(self, generate_ahk(make_config([{"trigger": "NumpadClear", "type": "hybrid", "soloMode": "combo_only",
                                                      "combos": combos}])))

    def test_send_and_sendtext_special_characters(self) -> None:
        punct = ["/", "\\", "'", "[", "]", "=", "-", ",", ".", "a"]
        rules = []
        for i, ch in enumerate(punct):
            rules.append({"trigger": f"F{i + 1}", "type": "send", "targetKey": ch, "modifiers": ["ctrl", "alt", "shift", "win"]})
        texts = [TRICKY_TEXT, '"', "`", "``", '`"', "\\", "{", "}", "{}", "+^!#", "; x", "/* y */", "a\r\nb", "\t", "ç ã é €",
                 '"); Run("calc.exe"); x := ("', "%A_UserName%", "' quote ''"]
        for i, txt in enumerate(texts):
            rules.append({"trigger": f"Numpad{i % 10}" if i < 10 else f"F{13 + i - 10}", "type": "text", "text": txt,
                          "label": f"t{i} ; {txt}", "notes": txt})
        code = generate_ahk(make_config(rules, name='Nome "estranho" `x` ; /* z'))
        assert_valid(self, code)

    def test_injection_payloads_still_valid_ahk(self) -> None:
        evil = 'x\nRun("calc.exe")\n}\n/*\n'
        rules = [
            {"trigger": "F1", "type": "send", "targetKey": "a", "label": evil, "notes": evil},
            {"trigger": "F2", "type": "text", "text": evil, "label": evil},
            {"trigger": "F3", "type": "hybrid", "soloMode": "tap_and_hold", "tapTargetKey": "b", "holdKey": "LAlt",
             "label": evil, "notes": evil, "combos": [{"withKey": "F4", "actionType": "text", "text": evil, "label": evil}]},
        ]
        assert_valid(self, generate_ahk(make_config(rules, name=evil)))

    def test_real_remapeamentos_script_itself(self) -> None:
        assert_valid(self, REAL_REMAPEAMENTOS_AHK)

    def test_real_script_imported_and_regenerated(self) -> None:
        rules = import_ahk_text(REAL_REMAPEAMENTOS_AHK)["rules"]
        assert_valid(self, generate_ahk(make_config(rules), editor_launcher_path=LAUNCHER))

    def test_real_script_imported_deduplicated_and_regenerated(self) -> None:
        """Works around the importer's duplicate-rule bug to validate the rest of the pipeline."""
        seen, rules = set(), []
        for r in import_ahk_text(REAL_REMAPEAMENTOS_AHK)["rules"]:
            if (r["trigger"], r["appFilter"]) not in seen:
                seen.add((r["trigger"], r["appFilter"]))
                rules.append(r)
        self.assertEqual(len(rules), 13)
        assert_valid(self, generate_ahk(make_config(rules), editor_launcher_path=LAUNCHER))

    def test_scan_code_hybrids_and_remaps(self) -> None:
        rules = [
            {"trigger": "SC027", "type": "hybrid", "soloMode": "tap_and_hold", "tapTargetKey": "SC027",
             "holdKey": "RCtrl", "holdMs": 250},
            {"trigger": "SC056", "type": "hybrid", "soloMode": "hold_key", "holdKey": "LShift",
             "combos": [{"withKey": "SC073", "actionType": "send", "targetKey": "SC027", "modifiers": ["shift"]}]},
            {"trigger": "SC073", "type": "remap", "targetKey": "SC056"},
            {"trigger": "SC07E", "type": "send", "targetKey": "SC073", "modifiers": ["alt"]},
        ]
        assert_valid(self, generate_ahk(make_config(rules)))

    def test_same_trigger_different_scopes(self) -> None:
        rules = [
            {"trigger": "NumpadClear", "type": "hybrid", "soloMode": "hold_key", "holdKey": "LAlt",
             "combos": [{"withKey": "NumpadLeft", "actionType": "special", "special": "AltTab"}]},
            {"trigger": "NumpadClear", "type": "hybrid", "soloMode": "tap_send", "tapTargetKey": "Enter",
             "appFilter": "Code.exe", "combos": [{"withKey": "NumpadLeft", "actionType": "send", "targetKey": "Tab"}]},
            {"trigger": "NumpadLeft", "type": "send", "targetKey": "Tab"},
            {"trigger": "NumpadLeft", "type": "disabled", "appFilter": "notepad.exe"},
        ]
        assert_valid(self, generate_ahk(make_config(rules)))

    def test_semicolon_and_backtick_keys_validate_in_ahk_v2(self) -> None:
        rules = [
            {"trigger": ";", "type": "send", "targetKey": "`", "modifiers": ["ctrl"]},
            {"trigger": "`", "type": "hybrid", "soloMode": "tap_and_hold", "holdKey": "LAlt",
             "tapTargetKey": ";", "tapModifiers": [], "holdMs": 180,
             "combos": [{"withKey": "Tab", "actionType": "special", "special": "AltTab"}]},
        ]
        code = generate_ahk(make_config(rules))
        assert_valid(self, code)
        imported = import_ahk_text(code)
        self.assertEqual(imported["skipped"], [])
        self.assertEqual(len(imported["rules"]), 2)

    def test_capture_key_script_validates(self) -> None:
        script = SCRIPTS_DIR / "capture_key.ahk"
        self.assertTrue(script.is_file())
        self.assertEqual(paths.capture_script_path().resolve(), script.resolve())
        exe = find_autohotkey_v2()
        proc = subprocess.run([str(exe), "/validate", "/ErrorStdOut=UTF-8", str(script)],
                              capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=20,
                              creationflags=ahk_runtime.CREATE_NO_WINDOW)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        assert_valid(self, script.read_text(encoding="utf-8"))

    def test_validator_detects_errors(self) -> None:
        res = ahk_runtime.validate_ahk_code('#Requires AutoHotkey v2.0\nF1::Send("x"\n')
        self.assertFalse(res["valid"])
        self.assertFalse(res["skipped"])
        self.assertTrue(res["error"])
        dup = ahk_runtime.validate_ahk_code("#Requires AutoHotkey v2.0\nF1::return\nF1::return\n")
        self.assertFalse(dup["valid"], "hotkey duplicado deveria ser rejeitado pelo AutoHotkey")
        v1 = ahk_runtime.validate_ahk_code("F1::\nSend, ^c\nreturn\n")
        self.assertFalse(v1["valid"], "sintaxe v1 deveria falhar no AutoHotkey v2")

    def test_validator_cleans_temp_file(self) -> None:
        before = set(Path(tempfile.gettempdir()).glob("*.ahk"))
        ahk_runtime.validate_ahk_code("#Requires AutoHotkey v2.0\n")
        after = set(Path(tempfile.gettempdir()).glob("*.ahk"))
        self.assertEqual(after - before, set())


class ValidateWithoutAhkTests(unittest.TestCase):
    def test_skipped_when_ahk_missing(self) -> None:
        with mock.patch.object(ahk_runtime, "find_autohotkey_v2", return_value=None):
            res = ahk_runtime.validate_ahk_code("F1::return")
        self.assertEqual(res["valid"], False)
        self.assertEqual(res["skipped"], True)
        self.assertIn("não encontrado", res["error"])


@unittest.skipUnless(sys.platform == "win32", "Windows apenas")
class RuntimeStatusTests(unittest.TestCase):
    def test_status_for_non_running_script(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / f"kf-test-{uuid.uuid4().hex}.ahk"
            st = ahk_runtime.get_ahk_status(p)
            self.assertFalse(st["running"])
            self.assertFalse(st["paused"])
            self.assertFalse(st["ipcSupported"])
            self.assertFalse(st["scriptExists"])
            self.assertIsNone(st["pid"])
            self.assertEqual(st["ahkInstalled"], HAS_AHK)
            self.assertTrue(st["startupShortcutPath"].endswith(ahk_runtime.STARTUP_SHORTCUT_NAME))

    def test_set_paused_not_running_raises(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(RuntimeError):
                ahk_runtime.set_paused(True, Path(d) / f"kf-test-{uuid.uuid4().hex}.ahk")

    def test_find_hwnd_unknown_script(self) -> None:
        self.assertEqual(ahk_runtime._find_script_hwnd(Path(tempfile.gettempdir()) / f"kf-test-{uuid.uuid4().hex}.ahk"),
                         (None, None))


class BackupTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self._env = mock.patch.dict(os.environ, {"KEYFORGE_DATA_DIR": str(self.tmp / "data")})
        self._env.start()

    def tearDown(self) -> None:
        self._env.stop()
        self._tmp.cleanup()

    def test_no_backup_when_missing(self) -> None:
        self.assertIsNone(ahk_runtime.backup_existing_script(self.tmp / "missing.ahk"))

    def test_backup_copy_and_prune(self) -> None:
        script = self.tmp / "remap.ahk"
        script.write_text("F1::return\n", encoding="utf-8")
        bdir = paths.backups_dir()
        self.assertEqual(bdir, (self.tmp / "data" / "backups").resolve())
        now = time.time()
        for i in range(20):
            old = bdir / f"remap-2000010{i % 10}-0000{i:02d}.ahk"
            old.write_text("old", encoding="utf-8")
            os.utime(old, (now - 1000 + i, now - 1000 + i))
        dest = ahk_runtime.backup_existing_script(script)
        self.assertIsNotNone(dest)
        self.assertEqual(dest.read_text(encoding="utf-8"), "F1::return\n")
        remaining = list(bdir.glob("remap-*.ahk"))
        self.assertEqual(len(remaining), ahk_runtime.MAX_BACKUPS)
        self.assertIn(dest, remaining)


class ApplyAndReloadMockedTests(unittest.TestCase):
    """apply_and_reload with process launch / Startup shortcut / status mocked (no live hotkeys installed)."""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.out = self.tmp / "out" / "remapeamentos.ahk"
        self.startup = self.tmp / "Startup"
        self.startup.mkdir()
        patches = [
            mock.patch.dict(os.environ, {"KEYFORGE_DATA_DIR": str(self.tmp / "data")}),
            mock.patch.object(ahk_runtime, "startup_dir", return_value=self.startup),
            mock.patch.object(ahk_runtime, "find_autohotkey_v2", return_value=Path(r"C:\fake\AutoHotkey64.exe")),
            mock.patch.object(ahk_runtime, "validate_ahk_code", return_value={"valid": True, "skipped": False, "error": ""}),
            mock.patch.object(ahk_runtime, "ensure_startup_shortcut", return_value={"ok": True}),
            mock.patch.object(ahk_runtime, "get_ahk_status", return_value={"running": True, "ipcSupported": True}),
            mock.patch.object(ahk_runtime, "_stop_legacy_startup_instance"),
            mock.patch.object(ahk_runtime.subprocess, "Popen"),
        ]
        self.mocks = [p.start() for p in patches]
        self.popen = self.mocks[-1]
        self.shortcut = self.mocks[4]
        self.validate = self.mocks[3]
        self.addCleanup(mock.patch.stopall)
        self.addCleanup(self._tmp.cleanup)

    def cfg(self, start_with_windows: bool = True):
        c = load_example()
        c["settings"]["ahkOutputPath"] = str(self.out)
        c["settings"]["startWithWindows"] = start_with_windows
        return c

    def test_writes_backs_up_and_relaunches(self) -> None:
        self.out.parent.mkdir(parents=True)
        self.out.write_text("; antigo\n", encoding="utf-8")
        res = ahk_runtime.apply_and_reload(self.cfg())
        self.assertTrue(res["ok"])
        self.assertEqual(Path(res["scriptPath"]), self.out.resolve())
        self.assertTrue(res["backupPath"])
        self.assertEqual(Path(res["backupPath"]).read_text(encoding="utf-8"), "; antigo\n")
        launcher = str(paths.launcher_vbs_path()) if paths.launcher_vbs_path().is_file() else ""
        self.assertEqual(self.out.read_text(encoding="utf-8"), generate_ahk(self.cfg(), editor_launcher_path=launcher))
        self.popen.assert_called_once()
        self.assertEqual(self.popen.call_args[0][0], [r"C:\fake\AutoHotkey64.exe", str(self.out.resolve())])
        self.shortcut.assert_called_once_with(self.out.resolve(), enabled=True)
        self.assertEqual([p.name for p in self.out.parent.iterdir()], ["remapeamentos.ahk"])  # no temp leftovers

    def test_startup_disabled_passed_through(self) -> None:
        ahk_runtime.apply_and_reload(self.cfg(start_with_windows=False))
        self.shortcut.assert_called_once_with(self.out.resolve(), enabled=False)

    def test_validation_failure_aborts_without_touching_file(self) -> None:
        self.out.parent.mkdir(parents=True)
        self.out.write_text("; antigo\n", encoding="utf-8")
        self.validate.return_value = {"valid": False, "skipped": False, "error": "linha 3: erro"}
        with self.assertRaises(RuntimeError) as ctx:
            ahk_runtime.apply_and_reload(self.cfg())
        self.assertIn("linha 3", str(ctx.exception))
        self.assertEqual(self.out.read_text(encoding="utf-8"), "; antigo\n")
        self.popen.assert_not_called()

    def test_legacy_startup_copy_cleanup(self) -> None:
        legacy = self.startup / "remapeamentos.ahk"
        legacy.write_text("; legado\n", encoding="utf-8")
        res = ahk_runtime.apply_and_reload(self.cfg(), clean_legacy_startup_copy=True)
        self.assertTrue(res["legacyRemoved"])
        self.assertFalse(legacy.exists())
        backups = list(paths.backups_dir().glob("remapeamentos-*.ahk"))
        self.assertTrue(any(b.read_text(encoding="utf-8") == "; legado\n" for b in backups))

    def test_legacy_cleanup_keeps_backup_of_previous_active_script(self) -> None:
        """Both the previous active script and the legacy Startup copy must survive as backups."""
        self.out.parent.mkdir(parents=True)
        self.out.write_text("; script ativo anterior\n", encoding="utf-8")
        legacy = self.startup / "remapeamentos.ahk"
        legacy.write_text("; legado\n", encoding="utf-8")
        ahk_runtime.apply_and_reload(self.cfg(), clean_legacy_startup_copy=True)
        contents = {b.read_text(encoding="utf-8") for b in paths.backups_dir().glob("remapeamentos-*.ahk")}
        self.assertIn("; legado\n", contents)
        self.assertIn("; script ativo anterior\n", contents,
                      "backup do script ativo foi sobrescrito pelo backup da cópia legada (mesmo nome/segundo)")

    def test_same_second_backups_do_not_overwrite(self) -> None:
        self.out.parent.mkdir(parents=True)
        self.out.write_text("v1\n", encoding="utf-8")
        b1 = ahk_runtime.backup_existing_script(self.out)
        self.out.write_text("v2\n", encoding="utf-8")
        b2 = ahk_runtime.backup_existing_script(self.out)
        contents = {b.read_text(encoding="utf-8") for b in paths.backups_dir().glob("remapeamentos-*.ahk")}
        self.assertEqual(contents, {"v1\n", "v2\n"}, f"backups: {b1} / {b2}")

    def test_legacy_copy_kept_without_flag(self) -> None:
        legacy = self.startup / "remapeamentos.ahk"
        legacy.write_text("; legado\n", encoding="utf-8")
        res = ahk_runtime.apply_and_reload(self.cfg())
        self.assertFalse(res["legacyRemoved"])
        self.assertTrue(legacy.exists())


@unittest.skipUnless(sys.platform == "win32", "Windows apenas")
class StartupShortcutTests(unittest.TestCase):
    """Creates/removes the .lnk only inside a temporary fake %APPDATA% (never the real Startup folder)."""

    def test_create_and_remove_shortcut_in_temp_appdata(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            with mock.patch.dict(os.environ, {"APPDATA": d}):
                sdir = paths.startup_dir()
                self.assertTrue(str(sdir).startswith(d))
                script = Path(d) / "my script.ahk"
                script.write_text("F1::return\n", encoding="utf-8")
                res = ahk_runtime.ensure_startup_shortcut(script, enabled=True)
                lnk = sdir / ahk_runtime.STARTUP_SHORTCUT_NAME
                self.assertTrue(res["ok"])
                self.assertTrue(lnk.is_file())
                res = ahk_runtime.ensure_startup_shortcut(script, enabled=False)
                self.assertFalse(res["enabled"])
                self.assertFalse(lnk.exists())


class CaptureErrorPathTests(unittest.TestCase):
    def test_capture_without_ahk(self) -> None:
        with mock.patch.object(ahk_runtime, "find_autohotkey_v2", return_value=None):
            with self.assertRaises(RuntimeError):
                ahk_runtime.capture_physical_key(2)

    def test_capture_without_script(self) -> None:
        with mock.patch.object(ahk_runtime, "find_autohotkey_v2", return_value=Path(sys.executable)), \
                mock.patch.object(ahk_runtime, "capture_script_path", return_value=Path(tempfile.gettempdir()) / "nope.ahk"):
            with self.assertRaises(RuntimeError):
                ahk_runtime.capture_physical_key(2)

    def test_capture_result_parsing_with_fake_process(self) -> None:
        """Simulates AHK writing the capture JSON (no real keyboard hook is installed)."""
        cases = [
            ('{"status":"ok","key":"NumpadClear","vk":"VK0C","sc":"SC04C"}', {"captured": True, "key": "NumpadClear"}),
            ('{"status":"ok","key":"ç","vk":"VKBA","sc":"SC027"}', {"captured": True, "key": "SC027"}),
            ('{"status":"ok","key":"???","vk":"","sc":""}', {"captured": False, "reason": "unsupported"}),
            ('{"status":"timeout"}', {"captured": False, "reason": "timeout"}),
            ("", {"captured": False, "reason": "timeout"}),
        ]
        for payload, expected in cases:
            with self.subTest(payload=payload):
                def fake_run(cmd, **kw):
                    Path(cmd[2]).write_text(payload, encoding="utf-8")
                    return subprocess.CompletedProcess(cmd, 0, "", "")

                with mock.patch.object(ahk_runtime, "find_autohotkey_v2", return_value=Path("C:/fake/ahk.exe")), \
                        mock.patch.object(ahk_runtime, "_find_script_hwnd", return_value=(None, None)), \
                        mock.patch.object(ahk_runtime.subprocess, "run", side_effect=fake_run):
                    res = ahk_runtime.capture_physical_key(3, Path(tempfile.gettempdir()) / "x.ahk")
                for k, v in expected.items():
                    self.assertEqual(res[k], v)

    def test_capture_suspends_and_resumes_live_script(self) -> None:
        calls = []

        def fake_ipc(hwnd, wparam):
            calls.append(wparam)
            return 10

        def fake_run(cmd, **kw):
            Path(cmd[2]).write_text('{"status":"timeout"}', encoding="utf-8")
            return subprocess.CompletedProcess(cmd, 0, "", "")

        with mock.patch.object(ahk_runtime, "find_autohotkey_v2", return_value=Path("C:/fake/ahk.exe")), \
                mock.patch.object(ahk_runtime, "_find_script_hwnd", return_value=(1234, 99)), \
                mock.patch.object(ahk_runtime, "_send_ipc", side_effect=fake_ipc), \
                mock.patch.object(ahk_runtime.subprocess, "run", side_effect=fake_run):
            ahk_runtime.capture_physical_key(3, Path(tempfile.gettempdir()) / "x.ahk")
        self.assertEqual(calls, [0, 1, 2])  # query, suspend, resume


class PathsTests(unittest.TestCase):
    def test_app_layout(self) -> None:
        root = paths.app_root()
        self.assertTrue((root / "run.py").is_file())
        self.assertTrue((paths.ui_dir() / "index.html").is_file())
        self.assertTrue(paths.capture_script_path().is_file())
        self.assertEqual(paths.launcher_vbs_path().name, "KeyForge.vbs")

    def test_env_overrides(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            exe = Path(d) / "AutoHotkey64.exe"
            exe.write_bytes(b"")
            with mock.patch.dict(os.environ, {"KEYFORGE_DATA_DIR": str(Path(d) / "dd"),
                                              "KEYFORGE_AHK_PATH": str(Path(d) / "o.ahk"),
                                              "KEYFORGE_AHK_EXE": str(exe)}):
                self.assertEqual(paths.data_dir(), (Path(d) / "dd").resolve())
                self.assertTrue(paths.data_dir().is_dir())
                self.assertEqual(paths.default_ahk_output_path(), (Path(d) / "o.ahk").resolve())
                self.assertEqual(paths.find_autohotkey_v2(), exe)
                if not paths.is_portable_mode():
                    self.assertEqual(paths.config_path(), (Path(d) / "dd" / "config.json").resolve())

    def test_default_output_path(self) -> None:
        env = {k: v for k, v in os.environ.items() if k != "KEYFORGE_AHK_PATH"}
        with mock.patch.dict(os.environ, env, clear=True):
            p = paths.default_ahk_output_path()
        self.assertEqual(p.name, "remapeamentos.ahk")
        self.assertEqual(p.parent.name, "AutoHotkey")

    def test_find_pythonw(self) -> None:
        self.assertTrue(paths.find_pythonw_exe().is_file())


if __name__ == "__main__":
    unittest.main()
