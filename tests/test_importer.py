"""Tests for keyforge.importer (AHK v2 -> KeyForge rules) and generator<->importer round-trips."""

from __future__ import annotations

import unittest

from tests._helpers import (
    REAL_REMAPEAMENTOS_AHK,
    TRICKY_TEXT,
    all_types_rules,
    load_example,
    make_config,
    semantic,
)

from keyforge.generator import generate_ahk
from keyforge.importer import import_ahk_text
from keyforge.model import get_active_profile, normalize_config


def roundtrip(rules, launcher: str = r"C:\Program Files (x86)\KF\KeyForge.vbs"):
    """Normalize rules, generate .ahk, reimport. Returns (original_normalized, imported, skipped, code)."""
    cfg = normalize_config(make_config(rules))
    original = get_active_profile(cfg)["rules"]
    code = generate_ahk(cfg, editor_launcher_path=launcher)
    res = import_ahk_text(code)
    return original, res["rules"], res["skipped"], code


def by_scope(rules):
    return {(r["trigger"], r["appFilter"]): r for r in rules}


class RealScriptImportTests(unittest.TestCase):
    """The user's real remapeamentos.ahk: 14 hotkey definitions -> 13 KeyForge rules
    (the `NumpadClear & NumpadLeft::AltTab` combo merges into the NumpadClear hold block)."""

    EXPECTED_SENDS = [
        ("NumpadIns", "v", ["win"], "Win+V"),
        ("NumpadEnd", "c", ["ctrl"], "Ctrl+C"),
        ("NumpadDown", "v", ["ctrl"], "Ctrl+V"),
        ("NumpadPgDn", "z", ["ctrl"], "Ctrl+Z"),
        ("NumpadRight", "Backspace", [], "Backspace"),
        ("NumpadHome", "y", ["ctrl"], "Ctrl+Y"),
        ("NumpadUp", "Space", [], "Space"),
        ("NumpadPgUp", "Delete", [], "Delete"),
        ("NumpadSub", "a", ["ctrl"], "Ctrl+A"),
        ("NumpadAdd", "Enter", ["shift"], "Shift+Enter"),
        ("F12", "Delete", [], ""),
        ("NumpadLeft", "Tab", [], ""),
    ]

    def setUp(self) -> None:
        self.res = import_ahk_text(REAL_REMAPEAMENTOS_AHK)
        self.rules = self.res["rules"]

    def test_nothing_skipped(self) -> None:
        self.assertEqual(self.res["skipped"], [])

    def test_rule_count_and_order(self) -> None:
        self.assertEqual(len(self.rules), 13)
        self.assertEqual([r["trigger"] for r in self.rules],
                         [t for t, *_ in self.EXPECTED_SENDS] + ["NumpadClear"])

    def test_all_twelve_send_rules(self) -> None:
        got = by_scope(self.rules)
        for trigger, target, mods, label in self.EXPECTED_SENDS:
            with self.subTest(trigger=trigger):
                r = got[(trigger, "")]
                self.assertEqual(r["type"], "send")
                self.assertEqual(r["targetKey"], target)
                self.assertEqual(r["modifiers"], mods)
                self.assertEqual(r["label"], label)
                self.assertTrue(r["enabled"])

    def test_combo_and_hold_block_merge_into_hybrid(self) -> None:
        r = by_scope(self.rules)[("NumpadClear", "")]
        self.assertEqual(r["type"], "hybrid")
        self.assertEqual(r["soloMode"], "hold_key")
        self.assertEqual(r["holdKey"], "LAlt")
        self.assertEqual(len(r["combos"]), 1)
        c = r["combos"][0]
        self.assertEqual((c["withKey"], c["actionType"], c["special"]), ("NumpadLeft", "special", "AltTab"))
        self.assertFalse(r["passthrough"])

    def test_imported_rules_form_valid_profile(self) -> None:
        cfg = normalize_config(make_config(self.rules))
        self.assertEqual(len(get_active_profile(cfg)["rules"]), 13)

    def test_real_script_roundtrip(self) -> None:
        original, imported, skipped, _ = roundtrip(self.rules)
        self.assertEqual(skipped, [])
        self.assertEqual([semantic(r) for r in imported], [semantic(r) for r in original])

    def test_lf_line_endings_equivalent(self) -> None:
        res = import_ahk_text(REAL_REMAPEAMENTOS_AHK.replace("\r\n", "\n"))
        self.assertEqual([semantic(r) for r in res["rules"]], [semantic(r) for r in self.rules])


class ImporterParsingTests(unittest.TestCase):
    def test_send_variants(self) -> None:
        res = import_ahk_text('\n'.join([
            'F1::Send("^+{Tab}")',
            'F2::Send("#{Tab}")',
            'F3::send( "!x" )',
            'F4::Send("{sc027}")',
            'F5::Send("^/")',
        ]))
        got = by_scope(res["rules"])
        self.assertEqual((got[("F1", "")]["targetKey"], got[("F1", "")]["modifiers"]), ("Tab", ["ctrl", "shift"]))
        f2 = got[("F2", "")]  # '#{Tab}' (TaskView) is deliberately not reverse-mapped -> plain send
        self.assertEqual((f2["type"], f2["targetKey"], f2["modifiers"]), ("send", "Tab", ["win"]))
        self.assertEqual((got[("F3", "")]["targetKey"], got[("F3", "")]["modifiers"]), ("x", ["alt"]))
        self.assertEqual(got[("F4", "")]["targetKey"], "SC027")
        self.assertEqual((got[("F5", "")]["targetKey"], got[("F5", "")]["modifiers"]), ("/", ["ctrl"]))

    def test_remap_text_special_disabled(self) -> None:
        res = import_ahk_text('\n'.join([
            "SC027::SC056 ; ç",
            'F1::SendText("a`"b`nc ; d") ; meu texto',
            "F2::ShiftAltTab",
            'F3::Send("{Media_Play_Pause}")',
            "F4::return",
            "F5::Return ; off",
        ]))
        got = by_scope(res["rules"])
        self.assertEqual((got[("SC027", "")]["type"], got[("SC027", "")]["targetKey"], got[("SC027", "")]["label"]),
                         ("remap", "SC056", "ç"))
        self.assertEqual((got[("F1", "")]["text"], got[("F1", "")]["label"]), ('a"b\nc ; d', "meu texto"))
        self.assertEqual(got[("F2", "")]["special"], "ShiftAltTab")
        self.assertEqual((got[("F3", "")]["type"], got[("F3", "")]["special"]), ("special", "Media_Play_Pause"))
        self.assertEqual(got[("F4", "")]["type"], "disabled")
        self.assertEqual(got[("F5", "")]["label"], "off")
        self.assertEqual(res["skipped"], [])

    def test_hotif_scopes(self) -> None:
        res = import_ahk_text('\n'.join([
            'F1::Send("a")',
            '#HotIf WinActive("ahk_exe Code.exe")',
            'F1::Send("b")',
            '#HotIf',
            '#HotIf WinActive( "ahk_exe My App.exe" )',
            'F1::Send("c")',
            '#HotIf',
            'F2::Send("d")',
        ]))
        got = by_scope(res["rules"])
        self.assertEqual(got[("F1", "")]["targetKey"], "a")
        self.assertEqual(got[("F1", "Code.exe")]["targetKey"], "b")
        self.assertEqual(got[("F1", "My App.exe")]["targetKey"], "c")
        self.assertEqual(got[("F2", "")]["appFilter"], "")

    def test_unsupported_hotif_and_invalid_app_filter_reported(self) -> None:
        res = import_ahk_text('\n'.join([
            '#HotIf WinActive("ahk_class Notepad")',
            'F1::Send("a")',
            '#HotIf WinActive("ahk_exe bad;name.exe")',
            'F2::Send("b")',
        ]))
        self.assertEqual(len(res["skipped"]), 2)
        self.assertTrue(all(r["appFilter"] == "" for r in res["rules"]))

    def test_unknown_lines_and_custom_blocks_skipped(self) -> None:
        res = import_ahk_text('\n'.join([
            "x := 1",
            "F1::MsgBox(\"hi\")",
            "F2::",
            "{",
            "    MsgBox(\"a\")",
            "}",
            "Bogus::Send(\"a\")",
            "F3::Send(\"a\")",
        ]))
        self.assertEqual([r["trigger"] for r in res["rules"]], ["F3"])
        self.assertEqual(len(res["skipped"]), 4)
        self.assertTrue(any("F2" in s and "bloco" in s for s in res["skipped"]))

    def test_combos_passthrough_and_merges(self) -> None:
        res = import_ahk_text('\n'.join([
            '~F10 & F11::Send("^s")',
            'F1 & F2::Send("^c")',
            'F1::Send("{Enter}")',
            'F3 & F4::SendText("x")',
            'F3::return',
            'F5 & F6::Tab',
        ]))
        got = by_scope(res["rules"])
        f10 = got[("F10", "")]
        self.assertEqual((f10["soloMode"], f10["passthrough"]), ("combo_only", True))
        f1 = got[("F1", "")]
        self.assertEqual((f1["type"], f1["soloMode"], f1["tapTargetKey"]), ("hybrid", "tap_send", "Enter"))
        f3 = got[("F3", "")]
        self.assertEqual((f3["soloMode"], f3["passthrough"], f3["combos"][0]["text"]), ("combo_only", False, "x"))
        f5 = got[("F5", "")]
        self.assertEqual((f5["combos"][0]["actionType"], f5["combos"][0]["targetKey"]), ("send", "Tab"))

    def test_combo_on_incompatible_base_reported(self) -> None:
        res = import_ahk_text('F1 & F2::Send("a")\nF1::SendText("t")')
        self.assertEqual(res["rules"][0]["type"], "text")
        self.assertTrue(any("ignorados" in s for s in res["skipped"]))

    def test_invalid_rule_after_merge_reported_not_raised(self) -> None:
        res = import_ahk_text('F1 & F2::Send("a")\nF1 & f2::Send("b")')  # duplicate combo
        self.assertEqual(res["rules"], [])
        self.assertTrue(any("Regra ignorada" in s for s in res["skipped"]))

    def test_later_definition_wins_same_scope(self) -> None:
        res = import_ahk_text('F1::Send("a")\nF1::Send("b")')
        self.assertEqual([r["targetKey"] for r in res["rules"]], ["b"])

    def test_injection_payload_never_becomes_rule(self) -> None:
        res = import_ahk_text('\n'.join([
            'F1::Run("calc.exe")',
            'F2::Send("a"), Run("calc.exe")',
            'F3"::Send("a")',
            '#HotIf WinActive("ahk_exe x.exe") || Run("calc")',
            'F4::Send("{Enter}{Run}")',
        ]))
        self.assertEqual(res["rules"], [])
        self.assertEqual(len(res["skipped"]), 5)

    def test_example_roundtrip(self) -> None:
        cfg = normalize_config(load_example())
        rules = get_active_profile(cfg)["rules"]
        original, imported, skipped, _ = roundtrip(rules)
        self.assertEqual(skipped, [])
        self.assertEqual([semantic(r) for r in imported], [semantic(r) for r in original])


class GeneratedRoundTripTests(unittest.TestCase):
    """Generate .ahk with KeyForge -> reimport -> every rule must come back intact."""

    def assert_roundtrip(self, rules, *, check_labels: bool = False):
        original, imported, skipped, code = roundtrip(rules)
        self.assertEqual(skipped, [], f"linhas ignoradas no reimport:\n{skipped}\n--- script ---\n{code}")
        self.assertEqual([semantic(r) for r in imported], [semantic(r) for r in original],
                         f"--- script ---\n{code}")
        if check_labels:
            self.assertEqual([r["label"] for r in imported], [r["label"] for r in original])
        return imported

    def rules_named(self, *ids):
        wanted = set(ids)
        return [r for r in all_types_rules() if r["id"] in wanted]

    def test_send_remap_text_special_disabled_with_labels(self) -> None:
        self.assert_roundtrip(self.rules_named(
            "r_send", "r_sc073", "r_sc056", "r_quote", "r_brack", "r_allmods", "r_comma",
            "r_remap_sc", "r_remap", "r_text", "r_alttab", "r_media", "r_volume", "r_off",
        ), check_labels=True)

    def test_sendtext_tricky_payload_intact(self) -> None:
        imported = self.assert_roundtrip([{"trigger": "F1", "type": "text", "text": TRICKY_TEXT, "label": "x"}])
        self.assertEqual(imported[0]["text"], TRICKY_TEXT)

    def test_hotif_scopes(self) -> None:
        self.assert_roundtrip(self.rules_named("r_send", "a_code_send", "a_code_text", "a_space_remap"), check_labels=True)

    def test_hybrid_hold_key_all_combo_types(self) -> None:
        self.assert_roundtrip(self.rules_named("r_hold"))

    def test_hybrid_tap_send(self) -> None:
        self.assert_roundtrip(self.rules_named("r_tap"))

    def test_hybrid_combo_only(self) -> None:
        self.assert_roundtrip(self.rules_named("r_co"))

    def test_hybrid_combo_only_passthrough(self) -> None:
        self.assert_roundtrip(self.rules_named("r_cop"))

    def test_hybrid_tap_and_hold(self) -> None:
        self.assert_roundtrip(self.rules_named("r_tah"))

    def test_hybrid_tap_and_hold_in_hotif_scope(self) -> None:
        self.assert_roundtrip(self.rules_named("a_code_tah"))

    def test_hybrid_tap_and_hold_with_combos(self) -> None:
        self.assert_roundtrip([{
            "trigger": "CapsLock", "type": "hybrid", "soloMode": "tap_and_hold", "tapTargetKey": "Escape",
            "holdKey": "LCtrl", "holdMs": 300,
            "combos": [{"withKey": "j", "actionType": "send", "targetKey": "Down"}],
        }])

    def test_full_config_roundtrip(self) -> None:
        self.assert_roundtrip(all_types_rules())


    def test_bom_utf8_and_custom_user_lines(self) -> None:
        script_bom = '\ufeffF1::Send("^c")\nOnMessage(0x9999, CustomHandler)\nA_IconTip := "Meu Script"\nKeyForge_Custom := 1\n'
        res = import_ahk_text(script_bom)
        self.assertEqual(len(res["rules"]), 1)
        self.assertEqual(res["rules"][0]["trigger"], "F1")
        # User-authored OnMessage / A_IconTip / KeyForge_Custom must be reported in skipped, not silently dropped
        self.assertEqual(len(res["skipped"]), 3)

    def test_unicode_line_separator_does_not_split_ahk_lines(self) -> None:
        script = 'F1::Send("^c") ; comment\u2028F1::return\n'
        res = import_ahk_text(script)
        self.assertEqual(len(res["rules"]), 1)
        self.assertEqual(res["rules"][0]["type"], "send")


if __name__ == "__main__":
    unittest.main()
