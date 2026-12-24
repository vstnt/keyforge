"""Tests for keyforge.keys (key catalog/escaping) and keyforge.model (validation/conflicts/warnings)."""

from __future__ import annotations

import unittest

from tests._helpers import all_types_config, all_types_rules, make_config  # noqa: F401  (sys.path bootstrap)

from keyforge import keys, model
from keyforge.keys import (
    describe_key,
    describe_shortcut,
    escape_ahk_string,
    format_key_down_up,
    format_send_expression,
    is_valid_key,
    normalize_key,
    normalize_modifiers,
    sanitize_comment,
)
from keyforge.model import (
    analyze_warnings,
    default_config,
    get_active_profile,
    normalize_app_filter,
    normalize_config,
    normalize_profile,
    normalize_rule,
)


class NormalizeKeyTests(unittest.TestCase):
    def test_named_keys_case_insensitive_and_aliases(self) -> None:
        cases = {
            "numpadins": "NumpadIns", "NUMPADCLEAR": "NumpadClear", "esc": "Escape", "Return": "Enter",
            "bs": "Backspace", "del": "Delete", "ins": "Insert", "pageup": "PgUp", "pagedown": "PgDn",
            "f1": "F1", "F24": "F24", "lalt": "LAlt", "LCTRL": "LControl", "lcontrol": "LControl", "rctrl": "RControl", "ctrl": "Control", "media_play_pause": "Media_Play_Pause",
            "  Tab  ": "Tab", "xbutton2": "XButton2", "numpad0": "Numpad0", "NumpadDot": "NumpadDot",
        }
        for raw, expected in cases.items():
            with self.subTest(raw=raw):
                self.assertEqual(normalize_key(raw), expected)

    def test_single_char_keys_lowercased(self) -> None:
        for raw, expected in {"A": "a", "z": "z", "0": "0", "/": "/", "\\": "\\", "'": "'", "[": "[",
                              "]": "]", "=": "=", "-": "-", ",": ",", ".": "."}.items():
            with self.subTest(raw=raw):
                self.assertEqual(normalize_key(raw), expected)

    def test_scan_codes_abnt2(self) -> None:
        for raw in ("SC027", "sc027", "Sc056", "SC073", "sc07e"):
            with self.subTest(raw=raw):
                self.assertEqual(normalize_key(raw), raw.upper())
        self.assertEqual(normalize_key("vk41"), "VK41")
        self.assertEqual(normalize_key("VK41SC01E"), "VK41SC01E")
        self.assertEqual(describe_key("SC027"), "Ç (SC027)")
        self.assertEqual(describe_key("SC056"), "\\ | (ABNT2)")
        self.assertEqual(describe_key("SC073"), "/ ? (ABNT2)")

    def test_invalid_scan_codes_rejected(self) -> None:
        for raw in ("SC27", "SC0277", "SCXYZ", "VK4", "VK411", "VK41SC1"):
            with self.subTest(raw=raw):
                self.assertRaises(ValueError, normalize_key, raw)

    def test_injection_and_invalid_characters_rejected(self) -> None:
        bad = [
            "", "   ", '"', 'a"', "F\n1", "F\r1", "a\tb", "F1\n;", "F1;", ":", "F1::", "Numpad`",
            "Send(\"x\")", "a b", "+", "^", "!", "#", "{", "}", "{Enter}", "ç", "é", "Ctrl+C",
            "NumpadIns::Run(\"calc\")", "UnknownKey", "F25", "\x00", "a\x07",
        ]
        for raw in bad:
            with self.subTest(raw=raw):
                self.assertRaises(ValueError, normalize_key, raw)
                self.assertFalse(is_valid_key(raw))

    def test_semicolon_and_backtick_physical_keys_supported_and_escaped(self) -> None:
        self.assertEqual(normalize_key(";"), ";")
        self.assertEqual(normalize_key("`"), "`")
        self.assertEqual(keys.format_hotkey_key(";"), "`;")
        self.assertEqual(keys.format_hotkey_key("`"), "`")
        self.assertEqual(format_send_expression(";"), "`;")
        self.assertEqual(format_send_expression("`"), "``")
        self.assertEqual(format_key_down_up(";"), ("{`; down}", "{`; up}"))
        self.assertEqual(format_key_down_up("`"), ("{`` down}", "{`` up}"))

    def test_surrounding_whitespace_trimmed_before_validation(self) -> None:
        # Leading/trailing whitespace (incl. newline) is stripped and only the clean name is ever emitted.
        self.assertEqual(normalize_key(" F1\r\n"), "F1")
        self.assertEqual(normalize_key("\tsc027\n"), "SC027")

    def test_non_string_rejected(self) -> None:
        for raw in (None, 5, ["F1"], {"k": 1}):
            with self.subTest(raw=raw):
                self.assertRaises(ValueError, normalize_key, raw)  # type: ignore[arg-type]

    def test_normalize_modifiers_order_dedupe_aliases(self) -> None:
        self.assertEqual(normalize_modifiers(["win", "shift", "alt", "ctrl"]), ["ctrl", "alt", "shift", "win"])
        self.assertEqual(normalize_modifiers(["Control", "LCtrl", "rctrl"]), ["ctrl"])
        self.assertEqual(normalize_modifiers(["LAlt", "RShift", "super", "meta"]), ["alt", "shift", "win"])
        self.assertEqual(normalize_modifiers(None), [])
        self.assertEqual(normalize_modifiers([]), [])
        for bad in (["hyper"], ["ctrl", "^"], [1]):
            with self.subTest(bad=bad):
                self.assertRaises(ValueError, normalize_modifiers, bad)


class EscapingTests(unittest.TestCase):
    def test_escape_ahk_string(self) -> None:
        self.assertEqual(escape_ahk_string('a"b'), 'a`"b')
        self.assertEqual(escape_ahk_string("a`b"), "a``b")
        self.assertEqual(escape_ahk_string('`"'), '```"')  # backtick escaped before quote
        self.assertEqual(escape_ahk_string("l1\nl2"), "l1`nl2")
        self.assertEqual(escape_ahk_string("l1\r\nl2"), "l1`nl2")
        self.assertEqual(escape_ahk_string("l1\rl2"), "l1`rl2")
        self.assertEqual(escape_ahk_string("a\tb"), "a`tb")
        self.assertEqual(escape_ahk_string("{+^!#} ç"), "{+^!#} ç")

    def test_escape_semicolon_after_whitespace(self) -> None:
        # AutoHotkey v2 treats ' ;' as a comment start even inside "..." (confirmed with /validate);
        # it must be emitted as ' `;'.
        out = escape_ahk_string("{+^!#} ; ç")
        self.assertNotIn(" ;", out)
        self.assertIn("`;", out)

    def test_escaped_string_never_contains_bare_quote_or_newline(self) -> None:
        payload = 'x"); Run("calc.exe"); y := ("\n\rMsgBox()`'
        out = escape_ahk_string(payload)
        self.assertNotIn("\n", out)
        self.assertNotIn("\r", out)
        # Every '"' must be preceded by an odd number of backticks
        for idx, ch in enumerate(out):
            if ch == '"':
                n = 0
                j = idx - 1
                while j >= 0 and out[j] == "`":
                    n += 1
                    j -= 1
                self.assertEqual(n % 2, 1, f"aspas sem escape na posição {idx}: {out!r}")

    def test_sanitize_comment_single_line(self) -> None:
        self.assertEqual(sanitize_comment("a\r\nb\nc"), "a b c")
        self.assertEqual(sanitize_comment(None), "")  # type: ignore[arg-type]
        self.assertEqual(sanitize_comment("  x  "), "x")

    def test_format_send_expression_modifiers(self) -> None:
        self.assertEqual(format_send_expression("c", ["ctrl"]), "^c")
        self.assertEqual(format_send_expression("v", ["win"]), "#v")
        self.assertEqual(format_send_expression("Enter", ["shift"]), "+{Enter}")
        self.assertEqual(format_send_expression("Tab", ["alt"]), "!{Tab}")
        self.assertEqual(format_send_expression("s", ["win", "shift", "alt", "ctrl"]), "^!+#s")
        self.assertEqual(format_send_expression("Backspace"), "{Backspace}")
        self.assertEqual(format_send_expression("SC027", ["ctrl"]), "^{SC027}")
        self.assertEqual(format_send_expression("A"), "a")

    def test_format_send_expression_punctuation(self) -> None:
        for key in ("/", "\\", "'", "[", "]", "=", "-", ",", "."):
            with self.subTest(key=key):
                self.assertEqual(format_send_expression(key), key)
                self.assertEqual(format_send_expression(key, ["ctrl"]), "^" + key)

    def test_format_send_expression_send_symbols_never_reach_output_raw(self) -> None:
        # '+', '^', '!', '#', '{', '}' and '"' are rejected outright (fail-closed); '`' and ';' are safely escaped.
        for sym in ("+", "^", "!", "#", "{", "}", '"'):
            with self.subTest(sym=sym):
                self.assertRaises(ValueError, format_send_expression, sym)
        self.assertEqual(format_send_expression("`"), "``")
        self.assertEqual(format_send_expression(";"), "`;")
        # The escape table itself is correct for when such characters are emitted.
        self.assertEqual(keys.SEND_SPECIAL_CHARS,
                         {"+": "{+}", "^": "{^}", "!": "{!}", "#": "{#}", "{": "{{}", "}": "{}}"})

    def test_format_key_down_up(self) -> None:
        self.assertEqual(format_key_down_up("lalt"), ("{LAlt down}", "{LAlt up}"))
        self.assertEqual(format_key_down_up("SC027"), ("{SC027 down}", "{SC027 up}"))
        self.assertEqual(format_key_down_up("`"), ("{`` down}", "{`` up}"))
        self.assertEqual(format_key_down_up(";"), ("{`; down}", "{`; up}"))

    def test_describe(self) -> None:
        self.assertEqual(describe_key("numpadclear"), "Num 5 (Clear)")
        self.assertEqual(describe_key("a"), "A")
        self.assertEqual(describe_key("F5"), "F5")
        self.assertEqual(describe_key("??bad"), "??bad")
        self.assertEqual(describe_shortcut("c", ["shift", "ctrl"]), "Ctrl+Shift+C")


class RuleValidationTests(unittest.TestCase):
    def test_send(self) -> None:
        r = normalize_rule({"trigger": "numpadend", "type": "SEND", "targetKey": "C", "modifiers": ["Control"]})
        self.assertEqual(r["trigger"], "NumpadEnd")
        self.assertEqual(r["type"], "send")
        self.assertEqual(r["targetKey"], "c")
        self.assertEqual(r["modifiers"], ["ctrl"])
        self.assertTrue(r["enabled"])
        self.assertEqual(r["appFilter"], "")
        self.assertTrue(r["id"].startswith("rule_"))
        self.assertRaises(ValueError, normalize_rule, {"trigger": "F1", "type": "send", "targetKey": ""})
        self.assertRaises(ValueError, normalize_rule, {"trigger": "F1", "type": "send", "targetKey": "c", "modifiers": ["x"]})

    def test_type_defaults_to_send_and_unknown_type_rejected(self) -> None:
        self.assertEqual(normalize_rule({"trigger": "F1", "targetKey": "a"})["type"], "send")
        self.assertRaises(ValueError, normalize_rule, {"trigger": "F1", "type": "macro", "targetKey": "a"})
        self.assertRaises(ValueError, normalize_rule, "not a dict")  # type: ignore[arg-type]
        self.assertRaises(ValueError, normalize_rule, {"trigger": "F\n1", "type": "disabled"})
        self.assertEqual(normalize_rule({"trigger": "F1\n", "type": "disabled"})["trigger"], "F1")

    def test_remap(self) -> None:
        r = normalize_rule({"trigger": "sc027", "type": "remap", "targetKey": "sc056", "modifiers": ["ctrl"]})
        self.assertEqual((r["trigger"], r["targetKey"]), ("SC027", "SC056"))
        self.assertNotIn("modifiers", r)
        self.assertRaises(ValueError, normalize_rule, {"trigger": "F1", "type": "remap", "targetKey": "Bogus"})

    def test_text(self) -> None:
        r = normalize_rule({"trigger": "F1", "type": "text", "text": 'a"b\nc'})
        self.assertEqual(r["text"], 'a"b\nc')
        self.assertRaises(ValueError, normalize_rule, {"trigger": "F1", "type": "text", "text": ""})
        self.assertRaises(ValueError, normalize_rule, {"trigger": "F1", "type": "text", "text": "x" * 2001})
        self.assertEqual(len(normalize_rule({"trigger": "F1", "type": "text", "text": "x" * 2000})["text"]), 2000)

    def test_special(self) -> None:
        for special in ("AltTab", "ShiftAltTab", "Media_Play_Pause", "SnippingTool", "EmojiPicker"):
            with self.subTest(special=special):
                self.assertEqual(normalize_rule({"trigger": "F2", "type": "special", "special": special})["special"], special)
        self.assertRaises(ValueError, normalize_rule, {"trigger": "F2", "type": "special", "special": "Run"})
        self.assertRaises(ValueError, normalize_rule, {"trigger": "F2", "type": "special", "special": "alttab"})

    def test_disabled(self) -> None:
        r = normalize_rule({"trigger": "F9", "type": "disabled", "targetKey": "ignored"})
        self.assertEqual(r["type"], "disabled")
        self.assertNotIn("targetKey", r)

    def test_label_notes_truncated(self) -> None:
        r = normalize_rule({"trigger": "F9", "type": "disabled", "label": "L" * 200, "notes": "N" * 500})
        self.assertEqual(len(r["label"]), 80)
        self.assertEqual(len(r["notes"]), 240)

    def test_app_filter(self) -> None:
        self.assertEqual(normalize_app_filter(" Code.exe "), "Code.exe")
        self.assertEqual(normalize_app_filter("My App-2_x.exe"), "My App-2_x.exe")
        self.assertEqual(normalize_app_filter(None), "")
        self.assertEqual(normalize_app_filter(""), "")
        for bad in ('Code.exe")', "a\nb", "a;b", "a:b", "C:\\x.exe", "a`b", "x" * 121, "ahk_exe*", "ç.exe"):
            with self.subTest(bad=bad):
                self.assertRaises(ValueError, normalize_app_filter, bad)
                self.assertRaises(ValueError, normalize_rule, {"trigger": "F1", "type": "disabled", "appFilter": bad})


class HybridValidationTests(unittest.TestCase):
    def base(self, **kw):
        rule = {"trigger": "NumpadClear", "type": "hybrid"}
        rule.update(kw)
        return rule

    def test_hold_key(self) -> None:
        r = normalize_rule(self.base(soloMode="hold_key", holdKey="lalt"))
        self.assertEqual(r["holdKey"], "LAlt")
        self.assertEqual(r["tapTargetKey"], "")
        self.assertEqual(r["tapModifiers"], [])
        self.assertEqual(r["combos"], [])
        self.assertFalse(r["passthrough"])
        self.assertRaises(ValueError, normalize_rule, self.base(soloMode="hold_key"))

    def test_default_solo_mode_is_hold_key(self) -> None:
        self.assertEqual(normalize_rule(self.base(holdKey="LAlt"))["soloMode"], "hold_key")

    def test_tap_send(self) -> None:
        r = normalize_rule(self.base(soloMode="tap_send", tapTargetKey="Enter", tapModifiers=["shift"], holdKey="LAlt"))
        self.assertEqual((r["tapTargetKey"], r["tapModifiers"], r["holdKey"]), ("Enter", ["shift"], ""))
        self.assertRaises(ValueError, normalize_rule, self.base(soloMode="tap_send"))

    def test_tap_and_hold_and_hold_ms_bounds(self) -> None:
        ok = dict(soloMode="tap_and_hold", tapTargetKey="Escape", holdKey="LCtrl")
        self.assertEqual(normalize_rule(self.base(**ok))["holdMs"], 200)
        self.assertEqual(normalize_rule(self.base(**ok, holdMs=80))["holdMs"], 80)
        self.assertEqual(normalize_rule(self.base(**ok, holdMs="2000"))["holdMs"], 2000)
        for bad in (79, 2001, "abc", None, -1):
            with self.subTest(holdMs=bad):
                self.assertRaises(ValueError, normalize_rule, self.base(**ok, holdMs=bad))
        self.assertRaises(ValueError, normalize_rule, self.base(soloMode="tap_and_hold", tapTargetKey="Escape"))
        self.assertRaises(ValueError, normalize_rule, self.base(soloMode="tap_and_hold", holdKey="LCtrl"))

    def test_combo_only(self) -> None:
        self.assertRaises(ValueError, normalize_rule, self.base(soloMode="combo_only"))
        r = normalize_rule(self.base(soloMode="combo_only", passthrough=True,
                                     combos=[{"withKey": "NumpadLeft", "actionType": "special", "special": "AltTab"}]))
        self.assertTrue(r["passthrough"])
        self.assertEqual(r["holdKey"], "")
        self.assertEqual(r["combos"][0]["withKey"], "NumpadLeft")
        self.assertTrue(r["combos"][0]["id"].startswith("cmb_"))

    def test_invalid_solo_mode(self) -> None:
        self.assertRaises(ValueError, normalize_rule, self.base(soloMode="double_tap", holdKey="LAlt"))

    def test_combo_validation(self) -> None:
        def mk(*combos):
            return self.base(soloMode="hold_key", holdKey="LAlt", combos=list(combos))

        good = normalize_rule(mk(
            {"withKey": "numpadleft", "actionType": "send", "targetKey": "Tab", "modifiers": ["alt"]},
            {"withKey": "NumpadUp", "actionType": "text", "text": "oi"},
            {"withKey": "NumpadDown", "actionType": "disabled"},
            {"withKey": "NumpadRight", "actionType": "special", "special": "Volume_Up"},
        ))
        self.assertEqual([c["actionType"] for c in good["combos"]], ["send", "text", "disabled", "special"])
        self.assertEqual(good["combos"][0]["withKey"], "NumpadLeft")
        self.assertEqual(good["combos"][0]["modifiers"], ["alt"])

        bad_cases = {
            "same key": mk({"withKey": "NumpadClear", "actionType": "disabled"}),
            "duplicate withKey": mk({"withKey": "NumpadLeft", "actionType": "disabled"},
                                    {"withKey": "numpadleft", "actionType": "disabled"}),
            "remap not allowed": mk({"withKey": "NumpadLeft", "actionType": "remap", "targetKey": "a"}),
            "empty text": mk({"withKey": "NumpadLeft", "actionType": "text", "text": ""}),
            "long text": mk({"withKey": "NumpadLeft", "actionType": "text", "text": "x" * 2001}),
            "bad special": mk({"withKey": "NumpadLeft", "actionType": "special", "special": "Nope"}),
            "bad withKey": mk({"withKey": "Numpad\"Left", "actionType": "disabled"}),
            "not dict": mk("NumpadLeft"),
        }
        for name, rule in bad_cases.items():
            with self.subTest(name=name):
                self.assertRaises(ValueError, normalize_rule, rule)
        self.assertRaises(ValueError, normalize_rule, self.base(soloMode="hold_key", holdKey="LAlt", combos="x"))


class ConflictTests(unittest.TestCase):
    def prof(self, *rules):
        return {"id": "p", "name": "P", "rules": list(rules)}

    def test_duplicate_active_same_scope_rejected(self) -> None:
        a = {"trigger": "F1", "type": "disabled"}
        b = {"trigger": "f1", "type": "send", "targetKey": "a"}
        with self.assertRaises(ValueError) as ctx:
            normalize_profile(self.prof(a, b))
        self.assertIn("Conflito", str(ctx.exception))
        self.assertIn("Global", str(ctx.exception))

    def test_duplicate_active_same_app_case_insensitive_rejected(self) -> None:
        a = {"trigger": "F1", "type": "disabled", "appFilter": "Code.exe"}
        b = {"trigger": "F1", "type": "disabled", "appFilter": "code.EXE"}
        with self.assertRaises(ValueError) as ctx:
            normalize_profile(self.prof(a, b))
        self.assertIn("code.exe", str(ctx.exception).lower())

    def test_allowed_non_conflicts(self) -> None:
        p = normalize_profile(self.prof(
            {"trigger": "F1", "type": "disabled"},
            {"trigger": "F1", "type": "disabled", "appFilter": "Code.exe"},
            {"trigger": "F1", "type": "send", "targetKey": "a", "enabled": False},
            {"trigger": "F1", "type": "send", "targetKey": "b", "enabled": False},
        ))
        self.assertEqual(len(p["rules"]), 4)

    def test_hybrid_counts_for_conflicts(self) -> None:
        with self.assertRaises(ValueError):
            normalize_profile(self.prof(
                {"trigger": "NumpadClear", "type": "hybrid", "holdKey": "LAlt"},
                {"trigger": "NumpadClear", "type": "disabled"},
            ))


class ConfigTests(unittest.TestCase):
    def test_default_config_is_valid(self) -> None:
        cfg = default_config("C:/x.ahk")
        norm = normalize_config(cfg)
        self.assertEqual(norm["settings"]["ahkOutputPath"], "C:/x.ahk")
        self.assertEqual(norm["profiles"][0]["rules"], [])
        self.assertEqual(get_active_profile(norm)["id"], "default")

    def test_normalize_config_fallbacks(self) -> None:
        raw = {
            "activeProfileId": "missing",
            "settings": {"layout": "weird", "theme": "neon", "numLockView": "ON", "startWithWindows": 0},
            "profiles": [{"id": "a", "name": "", "rules": []}, {"id": "a", "name": "B" * 100, "rules": []}],
        }
        n = normalize_config(raw, default_output_path="D:/out.ahk")
        self.assertEqual(n["activeProfileId"], "a")
        self.assertEqual(n["settings"]["layout"], "abnt2_full")
        self.assertEqual(n["settings"]["theme"], "dark")
        self.assertEqual(n["settings"]["numLockView"], "on")
        self.assertFalse(n["settings"]["startWithWindows"])
        self.assertEqual(n["settings"]["ahkOutputPath"], "D:/out.ahk")
        self.assertEqual(n["profiles"][0]["name"], "Perfil Principal")
        self.assertNotEqual(n["profiles"][1]["id"], "a")  # duplicate profile id regenerated
        self.assertEqual(len(n["profiles"][1]["name"]), 60)

    def test_invalid_configs(self) -> None:
        for raw in (None, [], {}, {"profiles": []}, {"profiles": "x"}, {"profiles": [{"rules": "x"}]}, {"profiles": ["x"]}):
            with self.subTest(raw=raw):
                self.assertRaises(ValueError, normalize_config, raw)  # type: ignore[arg-type]

    def test_all_types_fixture_is_valid(self) -> None:
        n = normalize_config(all_types_config())
        self.assertEqual(len(n["profiles"][0]["rules"]), len(all_types_rules()))
        self.assertEqual({r["type"] for r in n["profiles"][0]["rules"]}, model.VALID_RULE_TYPES)
        self.assertEqual({r.get("soloMode") for r in n["profiles"][0]["rules"] if r["type"] == "hybrid"},
                         model.VALID_HYBRID_SOLO_MODES)

    def test_get_active_profile_fallback(self) -> None:
        cfg = {"activeProfileId": "zzz", "profiles": [{"id": "a"}, {"id": "b"}]}
        self.assertEqual(get_active_profile(cfg)["id"], "a")

    def test_clone_config_is_deep(self) -> None:
        cfg = all_types_config()
        c = model.clone_config(cfg)
        c["profiles"][0]["rules"][0]["trigger"] = "F1"
        self.assertEqual(cfg["profiles"][0]["rules"][0]["trigger"], "NumpadIns")


class WarningTests(unittest.TestCase):
    def test_tap_and_hold_with_combos_warns(self) -> None:
        rule = normalize_rule({"id": "x", "trigger": "CapsLock", "type": "hybrid", "soloMode": "tap_and_hold",
                               "tapTargetKey": "Escape", "holdKey": "LCtrl",
                               "combos": [{"withKey": "a", "actionType": "disabled"}]})
        w = analyze_warnings({"rules": [rule]})
        self.assertEqual(len(w), 1)
        self.assertEqual((w[0]["ruleId"], w[0]["level"]), ("x", "warning"))

    def test_tap_and_hold_without_combos_no_warning(self) -> None:
        rule = normalize_rule({"trigger": "CapsLock", "type": "hybrid", "soloMode": "tap_and_hold",
                               "tapTargetKey": "Escape", "holdKey": "LCtrl"})
        self.assertEqual(analyze_warnings({"rules": [rule]}), [])

    def test_alttab_combo_with_app_filter_info(self) -> None:
        rule = normalize_rule({"id": "h", "trigger": "NumpadClear", "type": "hybrid", "holdKey": "LAlt",
                               "appFilter": "Code.exe",
                               "combos": [{"withKey": "NumpadLeft", "actionType": "special", "special": "AltTab"}]})
        w = analyze_warnings({"rules": [rule]})
        self.assertEqual([x["level"] for x in w], ["info", "info"])
        self.assertTrue(any("Code.exe" in x["message"] for x in w))

    def test_special_alttab_rule_info(self) -> None:
        rule = normalize_rule({"id": "s", "trigger": "F2", "type": "special", "special": "AltTab"})
        w = analyze_warnings({"rules": [rule]})
        self.assertEqual([x["level"] for x in w], ["info"])
        media = normalize_rule({"trigger": "F3", "type": "special", "special": "Media_Next"})
        self.assertEqual(analyze_warnings({"rules": [media]}), [])

    def test_disabled_rules_ignored(self) -> None:
        rule = normalize_rule({"trigger": "F2", "type": "special", "special": "AltTab", "enabled": False})
        self.assertEqual(analyze_warnings({"rules": [rule]}), [])

    def test_example_profile_has_expected_info_advisory_only(self) -> None:
        from tests._helpers import load_example

        n = normalize_config(load_example())
        w = analyze_warnings(get_active_profile(n))
        self.assertEqual([x["level"] for x in w], ["info"])
        self.assertEqual(w[0]["ruleId"], "ex_clear")

    def test_security_ahk_output_path_and_wheel_prefix_and_aliases(self) -> None:
        for bad_path in (r"C:\Temp\evil.cmd", r"C:\Windows\win.ini", "script.bat", "x.ahk\x00.cmd", r"C:\x\evil.cmd:s.ahk", "foo:bar.ahk"):
            with self.subTest(bad_path=bad_path):
                with self.assertRaises(ValueError):
                    normalize_config({"settings": {"ahkOutputPath": bad_path}, "profiles": [{"name": "P", "rules": []}]})
        with self.assertRaises(ValueError):
            normalize_rule({
                "trigger": "WheelUp", "type": "hybrid", "soloMode": "combo_only",
                "combos": [{"withKey": "F1", "actionType": "disabled"}],
            })
        with self.assertRaises(ValueError):
            normalize_config({
                "profiles": [{
                    "name": "P",
                    "rules": [
                        {"trigger": "LCtrl", "type": "disabled"},
                        {"trigger": "LControl", "type": "disabled"},
                    ],
                }]
            })
        with self.assertRaises(ValueError):
            normalize_rule({"trigger": "F1", "type": "text", "text": "abc\x00def"})


if __name__ == "__main__":
    unittest.main()
