"""Tests for keyforge.generator (AutoHotkey v2 script generation)."""

from __future__ import annotations

import re
import unittest

from tests._helpers import TRICKY_TEXT, all_types_config, code_part, load_example, make_config

from keyforge.generator import KEYFORGE_IPC_MSG, generate_ahk
from keyforge.keys import escape_ahk_string


def gen(rules, **kw) -> str:
    return generate_ahk(make_config(rules), **kw)


def lines_of(code: str) -> list[str]:
    return code.splitlines()


class HeaderAndTrayTests(unittest.TestCase):
    def test_header_tray_and_ipc(self) -> None:
        code = gen([], editor_launcher_path=r"C:\KF\KeyForge.vbs")
        ls = lines_of(code)
        self.assertEqual(ls[0], "#Requires AutoHotkey v2.0")
        self.assertEqual(ls[1], "#SingleInstance Force")
        self.assertEqual(KEYFORGE_IPC_MSG, 0x5555)
        self.assertIn("OnMessage(0x5555, KeyForge_IPC)", ls)
        self.assertIn("KeyForge_SetupTray()", ls)
        self.assertIn("KeyForge_IPC(wParam, lParam, msg, hwnd) {", ls)
        self.assertIn("    return A_IsSuspended ? 11 : 10", ls)
        self.assertIn("    A_TrayMenu.Delete()", ls)
        self.assertIn('    A_TrayMenu.Add("Pausar / Retomar Remapeamentos", KeyForge_ToggleSuspend)', ls)
        self.assertIn('    A_TrayMenu.Add("Sair", (*) => ExitApp())', ls)
        self.assertIn('KeyForge_Editor := "C:\\KF\\KeyForge.vbs"', ls)
        self.assertIn('A_IconTip := "KeyForge · Teste"', ls)
        self.assertIn("; Nenhuma regra ativa neste perfil.", ls)
        self.assertTrue(code.endswith("\n"))

    def test_tray_opens_editor_disabled_clears_launcher(self) -> None:
        code = generate_ahk(make_config([], tray=False), editor_launcher_path=r"C:\KF\KeyForge.vbs")
        self.assertIn('KeyForge_Editor := ""', lines_of(code))

    def test_launcher_path_escaped(self) -> None:
        code = gen([], editor_launcher_path='C:\\we"ird`dir\\KeyForge.vbs')
        self.assertIn('KeyForge_Editor := "C:\\we`"ird``dir\\KeyForge.vbs"', lines_of(code))

    def test_profile_selection(self) -> None:
        cfg = make_config([{"trigger": "F1", "type": "disabled"}])
        cfg["profiles"].append({"id": "p2", "name": "Outro", "rules": [{"trigger": "F2", "type": "disabled"}]})
        self.assertIn("F1::return", generate_ahk(cfg))
        other = generate_ahk(cfg, profile_id="p2")
        self.assertIn("F2::return", other)
        self.assertNotIn("F1::return", other)
        self.assertRaises(ValueError, generate_ahk, cfg, profile_id="nope")

    def test_deterministic(self) -> None:
        cfg = all_types_config()
        self.assertEqual(generate_ahk(cfg), generate_ahk(cfg))

    def test_disabled_rules_not_emitted(self) -> None:
        code = gen([{"trigger": "F1", "type": "send", "targetKey": "a", "enabled": False}])
        self.assertNotIn("F1::", code)
        self.assertIn("; Nenhuma regra ativa neste perfil.", code)

    def test_invalid_config_rejected(self) -> None:
        self.assertRaises(ValueError, gen, [{"trigger": "F1;", "type": "disabled"}])
        self.assertRaises(ValueError, gen, [{"trigger": "F1", "type": "disabled"}, {"trigger": "F1", "type": "disabled"}])


class SimpleRuleTypesTests(unittest.TestCase):
    def test_send(self) -> None:
        ls = lines_of(gen([
            {"trigger": "NumpadIns", "type": "send", "targetKey": "v", "modifiers": ["win"], "label": "Histórico"},
            {"trigger": "NumpadAdd", "type": "send", "targetKey": "Enter", "modifiers": ["shift"]},
            {"trigger": "SC073", "type": "send", "targetKey": "/", "modifiers": ["ctrl", "shift"]},
            {"trigger": "SC056", "type": "send", "targetKey": "\\", "modifiers": ["alt"]},
            {"trigger": "F5", "type": "send", "targetKey": "'"},
            {"trigger": "F7", "type": "send", "targetKey": "=", "modifiers": ["win", "alt", "shift", "ctrl"]},
        ]))
        self.assertIn('NumpadIns::Send("#v") ; Histórico', ls)
        self.assertIn('NumpadAdd::Send("+{Enter}") ; Shift+Enter', ls)
        self.assertIn('SC073::Send("^+/") ; Ctrl+Shift+/', ls)
        self.assertIn('SC056::Send("!\\") ; Alt+\\', ls)
        self.assertIn('F5::Send("\'") ; \'', ls)
        self.assertIn('F7::Send("^!+#=") ; Ctrl+Alt+Shift+Win+=', ls)

    def test_remap(self) -> None:
        ls = lines_of(gen([
            {"trigger": "SC027", "type": "remap", "targetKey": "SC056"},
            {"trigger": "ScrollLock", "type": "remap", "targetKey": "Pause", "label": "SL"},
        ]))
        self.assertIn("SC027::SC056 ; Ç (SC027) -> \\ | (ABNT2) (remap nativo)", ls)
        self.assertIn("ScrollLock::Pause ; SL", ls)

    def test_text(self) -> None:
        ls = lines_of(gen([
            {"trigger": "F1", "type": "text", "text": TRICKY_TEXT, "label": "T"},
            {"trigger": "F2", "type": "text", "text": "simples"},
        ]))
        self.assertIn(f'F1::SendText("{escape_ahk_string(TRICKY_TEXT)}") ; T', ls)
        self.assertIn('F2::SendText("simples") ; Enviar texto', ls)
        # multi-line text stays on a single generated line
        self.assertEqual(sum(1 for line in ls if line.startswith("F1::")), 1)
        self.assertFalse(any(line.startswith("linha 2") for line in ls))

    def test_special(self) -> None:
        ls = lines_of(gen([
            {"trigger": "F2", "type": "special", "special": "AltTab"},
            {"trigger": "F3", "type": "special", "special": "ShiftAltTab", "label": "Voltar"},
            {"trigger": "F4", "type": "special", "special": "Media_Play_Pause"},
            {"trigger": "F6", "type": "special", "special": "SnippingTool"},
            {"trigger": "F8", "type": "special", "special": "EmojiPicker"},
        ]))
        self.assertIn("F2::AltTab ; Alt+Tab (Avançar janelas)", ls)
        self.assertIn("F3::ShiftAltTab ; Voltar", ls)
        self.assertIn('F4::Send("{Media_Play_Pause}") ; Play / Pause', ls)
        self.assertIn('F6::Send("#+s") ; Ferramenta de Captura (Win+Shift+S)', ls)
        self.assertIn('F8::Send("#.") ; Painel de Emojis (Win+.)', ls)

    def test_disabled(self) -> None:
        ls = lines_of(gen([{"trigger": "F9", "type": "disabled"}, {"trigger": "NumpadIns", "type": "disabled", "label": "x"}]))
        self.assertIn("F9::return ; Desativar F9", ls)
        self.assertIn("NumpadIns::return ; x", ls)

    def test_notes_emitted_as_comment(self) -> None:
        ls = lines_of(gen([{"trigger": "F9", "type": "disabled", "notes": "minha nota"}]))
        idx = ls.index("; minha nota")
        self.assertTrue(ls[idx + 1].startswith("F9::return"))


class HybridTests(unittest.TestCase):
    COMBOS = [
        {"withKey": "NumpadLeft", "actionType": "special", "special": "AltTab", "label": "Alt+Tab"},
        {"withKey": "NumpadRight", "actionType": "send", "targetKey": "Tab", "modifiers": ["ctrl"]},
        {"withKey": "NumpadUp", "actionType": "text", "text": 'oi "x"', "label": "Txt"},
        {"withKey": "NumpadDown", "actionType": "disabled"},
        {"withKey": "NumpadHome", "actionType": "special", "special": "Volume_Mute"},
    ]

    def test_hold_key_with_multiple_combos(self) -> None:
        ls = lines_of(gen([{"trigger": "NumpadClear", "type": "hybrid", "soloMode": "hold_key", "holdKey": "LAlt",
                            "label": "Alt5", "combos": self.COMBOS}]))
        i = ls.index("; [Híbrida] Alt5")
        self.assertEqual(ls[i + 1:i + 6], [
            "NumpadClear & NumpadLeft::AltTab ; Alt+Tab",
            'NumpadClear & NumpadRight::Send("^{Tab}") ; Ctrl+Tab',
            'NumpadClear & NumpadUp::SendText("oi `"x`"") ; Txt',
            "NumpadClear & NumpadDown::return",
            'NumpadClear & NumpadHome::Send("{Volume_Mute}")',
        ])
        self.assertEqual(ls[i + 6:i + 13], [
            "; Sozinha: segurar Alt Esq",
            "NumpadClear::",
            "{",
            '    Send("{LAlt down}")',
            '    KeyWait("NumpadClear")',
            '    Send("{LAlt up}")',
            "}",
        ])

    def test_hold_key_without_combos(self) -> None:
        ls = lines_of(gen([{"trigger": "SC027", "type": "hybrid", "soloMode": "hold_key", "holdKey": "RCtrl"}]))
        self.assertIn("; [Híbrida] Tecla híbrida (Ç (SC027))", ls)
        self.assertIn('    KeyWait("SC027")', ls)
        self.assertFalse(any(" & " in line for line in ls))

    def test_tap_send(self) -> None:
        ls = lines_of(gen([{"trigger": "NumpadMult", "type": "hybrid", "soloMode": "tap_send",
                            "tapTargetKey": "Enter", "tapModifiers": ["shift"],
                            "combos": [{"withKey": "NumpadDiv", "actionType": "send", "targetKey": "c", "modifiers": ["ctrl"]}]}]))
        self.assertIn('NumpadMult & NumpadDiv::Send("^c") ; Ctrl+C', ls)
        self.assertIn('NumpadMult::Send("+{Enter}") ; Sozinha (toque): Shift+Enter', ls)
        self.assertLess(ls.index('NumpadMult & NumpadDiv::Send("^c") ; Ctrl+C'),
                        ls.index('NumpadMult::Send("+{Enter}") ; Sozinha (toque): Shift+Enter'))

    def test_tap_and_hold(self) -> None:
        ls = lines_of(gen([{"trigger": "CapsLock", "type": "hybrid", "soloMode": "tap_and_hold",
                            "tapTargetKey": "Escape", "holdKey": "LCtrl", "holdMs": 180}]))
        i = ls.index("CapsLock::")
        self.assertEqual(ls[i:i + 13], [
            "CapsLock::",
            "{",
            '    if !KeyWait("CapsLock", "T0.18")',
            "    {",
            '        Send("{LControl down}")',
            '        KeyWait("CapsLock")',
            '        Send("{LControl up}")',
            "    }",
            "    else",
            "    {",
            '        Send("{Escape}")',
            "    }",
            "}",
        ])
        self.assertIn("; Sozinha: toque rápido -> Esc | segurar (180ms) -> Ctrl Esq", ls)

    def test_tap_and_hold_timeout_formatting(self) -> None:
        for ms, expected in ((80, "T0.08"), (200, "T0.2"), (1000, "T1.0"), (1250, "T1.25"), (2000, "T2.0")):
            with self.subTest(ms=ms):
                code = gen([{"trigger": "SC073", "type": "hybrid", "soloMode": "tap_and_hold", "tapTargetKey": "/",
                             "tapModifiers": ["ctrl"], "holdKey": "RShift", "holdMs": ms}])
                self.assertIn(f'    if !KeyWait("SC073", "{expected}")', lines_of(code))
                self.assertIn('        Send("^/")', lines_of(code))

    def test_combo_only_without_passthrough(self) -> None:
        ls = lines_of(gen([{"trigger": "F10", "type": "hybrid", "soloMode": "combo_only",
                            "combos": [{"withKey": "F11", "actionType": "send", "targetKey": "s", "modifiers": ["ctrl"]}]}]))
        self.assertIn('F10 & F11::Send("^s") ; Ctrl+S', ls)
        self.assertIn("F10::return ; Somente prefixo de combos", ls)
        self.assertFalse(any(line.startswith("~") for line in ls))

    def test_combo_only_with_passthrough(self) -> None:
        ls = lines_of(gen([{"trigger": "Insert", "type": "hybrid", "soloMode": "combo_only", "passthrough": True,
                            "combos": self.COMBOS[:2]}]))
        self.assertIn("~Insert & NumpadLeft::AltTab ; Alt+Tab", ls)
        self.assertIn('~Insert & NumpadRight::Send("^{Tab}") ; Ctrl+Tab', ls)
        self.assertFalse(any(line.startswith("Insert::") for line in ls))

    def test_passthrough_ignored_outside_combo_only(self) -> None:
        ls = lines_of(gen([{"trigger": "NumpadClear", "type": "hybrid", "soloMode": "hold_key", "holdKey": "LAlt",
                            "passthrough": True, "combos": self.COMBOS[:1]}]))
        self.assertIn("NumpadClear & NumpadLeft::AltTab ; Alt+Tab", ls)
        self.assertFalse(any(line.startswith("~") for line in ls))


class HotIfGroupingTests(unittest.TestCase):
    def test_grouping(self) -> None:
        code = gen([
            {"trigger": "F12", "type": "send", "targetKey": "/", "modifiers": ["ctrl"], "appFilter": "Code.exe"},
            {"trigger": "F1", "type": "disabled"},
            {"trigger": "F2", "type": "disabled", "appFilter": "My App.exe"},
            {"trigger": "F3", "type": "disabled", "appFilter": "Code.exe"},
            {"trigger": "F4", "type": "disabled"},
        ])
        ls = lines_of(code)
        g = ls.index("; --- Regras Globais ---")
        c = ls.index('#HotIf WinActive("ahk_exe Code.exe")')
        m = ls.index('#HotIf WinActive("ahk_exe My App.exe")')
        self.assertLess(g, c)
        self.assertLess(c, m)
        self.assertIn("; --- Somente em Code.exe ---", ls)
        # globals before any #HotIf
        self.assertLess(ls.index("F1::return ; Desativar F1"), c)
        self.assertLess(ls.index("F4::return ; Desativar F4"), c)
        # Code.exe group contains F12 and F3, closed by #HotIf before My App group
        between = ls[c:m]
        self.assertTrue(any(line.startswith("F12::") for line in between))
        self.assertTrue(any(line.startswith("F3::") for line in between))
        self.assertIn("#HotIf", between)
        # each WinActive block is closed
        self.assertEqual(sum(1 for line in ls if line.startswith("#HotIf WinActive")), 2)
        self.assertEqual(sum(1 for line in ls if line == "#HotIf"), 2)
        self.assertEqual(ls[-1], "#HotIf")

    def test_only_app_rules_no_global_header(self) -> None:
        ls = lines_of(gen([{"trigger": "F1", "type": "disabled", "appFilter": "Code.exe"}]))
        self.assertNotIn("; --- Regras Globais ---", ls)
        self.assertIn('#HotIf WinActive("ahk_exe Code.exe")', ls)

    def test_example_numpad_productivity(self) -> None:
        ls = lines_of(generate_ahk(load_example()))
        for expected in (
            'NumpadIns::Send("#v") ; Histórico Win+V',
            'NumpadEnd::Send("^c") ; Copiar',
            "NumpadClear & NumpadLeft::AltTab ; Alt+Tab",
            '    Send("{LAlt down}")',
            "; Segurar sozinho age como Alt esquerdo; 5 + 4 alterna janelas",
        ):
            with self.subTest(expected=expected):
                self.assertIn(expected, ls)
        self.assertIn("; Gerado por KeyForge · Perfil: Numpad Produtividade (Exemplo)", ls)


class InjectionTests(unittest.TestCase):
    MARK = "PWNED_MARKER"

    def assert_marker_only_in_comments_or_strings(self, code: str) -> None:
        for line in lines_of(code):
            if self.MARK not in line:
                continue
            cp = code_part(line)
            if self.MARK in cp:
                # allowed only inside a properly escaped string literal
                inside = re.findall(r'"((?:[^"`]|`.)*)"', cp)
                self.assertTrue(any(self.MARK in s for s in inside), f"marcador em código executável: {line!r}")

    def test_label_and_notes_cannot_inject(self) -> None:
        evil = f'x\nRun("calc.exe") ; {self.MARK}\r\nMsgBox("{self.MARK}")'
        code = gen([
            {"trigger": "F1", "type": "send", "targetKey": "a", "label": evil, "notes": evil},
            {"trigger": "F2", "type": "remap", "targetKey": "b", "label": evil},
            {"trigger": "F3", "type": "disabled", "label": evil, "notes": evil},
            {"trigger": "F4", "type": "special", "special": "AltTab", "label": evil},
            {"trigger": "F5", "type": "hybrid", "soloMode": "hold_key", "holdKey": "LAlt", "label": evil, "notes": evil,
             "combos": [{"withKey": "F6", "actionType": "send", "targetKey": "c", "label": evil},
                        {"withKey": "F7", "actionType": "special", "special": "AltTab", "label": evil}]},
        ])
        self.assert_no_injected_statement(code)
        self.assert_marker_only_in_comments_or_strings(code)

    def assert_no_injected_statement(self, code: str) -> None:
        # The only legitimate Run(/MsgBox( statements are the tray helper's own lines.
        for line in lines_of(code):
            s = line.lstrip()
            if s.startswith(("Run(", "MsgBox(")):
                self.assertNotIn(self.MARK, line)
                self.assertNotIn("calc.exe", line)

    def test_text_cannot_break_out_of_string(self) -> None:
        evil = f'"); Run("calc.exe"); x := ("{self.MARK}\n}}\nRun("{self.MARK}")'
        code = gen([
            {"trigger": "F1", "type": "text", "text": evil},
            {"trigger": "F2", "type": "hybrid", "soloMode": "combo_only",
             "combos": [{"withKey": "F3", "actionType": "text", "text": evil}]},
        ])
        self.assertIn(f'F1::SendText("{escape_ahk_string(evil)}")', code)
        self.assertNotIn('"); Run("calc.exe")', code)
        for line in lines_of(code):
            self.assertFalse(line.lstrip().startswith(("Run(", "}")) and self.MARK in line, line)
        self.assert_marker_only_in_comments_or_strings(code)

    def test_app_filter_injection_rejected(self) -> None:
        for bad in ('Code.exe") || Run("calc', "Code.exe\n#HotIf", 'a"b.exe', "x`n.exe"):
            with self.subTest(bad=bad):
                self.assertRaises(ValueError, gen, [{"trigger": "F1", "type": "disabled", "appFilter": bad}])

    def test_profile_name_cannot_inject(self) -> None:
        cfg = make_config([{"trigger": "F1", "type": "disabled"}], name=f'P"\nRun("{self.MARK}")')
        code = generate_ahk(cfg)
        self.assert_no_injected_statement(code)
        self.assertIn('A_IconTip := "KeyForge · P`"`nRun(`"', code)
        self.assert_marker_only_in_comments_or_strings(code)

    def test_semicolon_after_space_escaped_in_strings(self) -> None:
        # AutoHotkey v2 starts a comment at ' ;' even inside a quoted string, so it must be emitted as ' `;'.
        code = gen([{"trigger": "F1", "type": "text", "text": "a ; b"},
                    {"trigger": "F2", "type": "hybrid", "soloMode": "combo_only",
                     "combos": [{"withKey": "F3", "actionType": "text", "text": "c ; d"}]}])
        self.assertIn('F1::SendText("a `; b")', code)
        self.assertIn('F2 & F3::SendText("c `; d")', code)

    def test_trigger_and_target_injection_rejected(self) -> None:
        for rule in (
            {"trigger": 'F1::Run("calc")', "type": "disabled"},
            {"trigger": "F1", "type": "send", "targetKey": '"){Enter}'},
            {"trigger": "F1", "type": "remap", "targetKey": "a\nRun"},
            {"trigger": "F1", "type": "hybrid", "holdKey": "LAlt}"},
            {"trigger": "F1", "type": "hybrid", "soloMode": "tap_send", "tapTargetKey": "a;b"},
            {"trigger": "F1", "type": "special", "special": 'AltTab\nRun("x")'},
        ):
            with self.subTest(rule=rule):
                self.assertRaises(ValueError, gen, [rule])


class FullConfigTests(unittest.TestCase):
    def test_all_types_render(self) -> None:
        code = generate_ahk(all_types_config())
        ls = lines_of(code)
        for expected in (
            'NumpadIns::Send("#v") ; Histórico',
            "SC027::SC056 ; Ç vira barra",
            "F2::ShiftAltTab ; Voltar janela",
            "F9::return ; F9 desligado",
            "NumpadClear::",
            "CapsLock::",
            "F10::return ; Somente prefixo de combos",
            "~Insert & Home::Send(\"{Media_Prev}\") ; Anterior",
            '#HotIf WinActive("ahk_exe Code.exe")',
            '#HotIf WinActive("ahk_exe My App.exe")',
            '    if !KeyWait("SC073", "T1.0")',
            "NumpadSub::- ; Menos",
        ):
            with self.subTest(expected=expected):
                self.assertIn(expected, ls)
        # ';' not preceded by whitespace may be emitted raw or as '`;' (both valid AHK v2)
        self.assertTrue(any(line in ('F1::SendText("console.log(`"{x}`");") ; Log',
                                     'F1::SendText("console.log(`"{x}`")`;") ; Log') for line in ls))


if __name__ == "__main__":
    unittest.main()
