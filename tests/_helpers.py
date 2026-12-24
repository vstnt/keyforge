"""Shared fixtures for the KeyForge test suite."""

from __future__ import annotations

import copy
import json
import os
import sys
from pathlib import Path
from typing import Any

KEYFORGE_ROOT = Path(__file__).resolve().parent.parent
if str(KEYFORGE_ROOT) not in sys.path:
    sys.path.insert(0, str(KEYFORGE_ROOT))

EXAMPLES_DIR = KEYFORGE_ROOT / "examples"
SCRIPTS_DIR = KEYFORGE_ROOT / "scripts"
UI_DIR = KEYFORGE_ROOT / "ui"

# Byte-for-byte copy (CRLF normalized) of the user's real Documents\AutoHotkey\remapeamentos.ahk
# as of 2026-12-24: 14 hotkey definitions (13 single-line + 1 combo) plus the hold block.
REAL_REMAPEAMENTOS_AHK = """#Requires AutoHotkey v2.0
#SingleInstance Force

; Numpad remaps

NumpadIns::Send("#v")            ; Win+V
; NumpadDel stays unchanged
NumpadEnd::Send("^c")            ; Ctrl+C
NumpadDown::Send("^v")           ; Ctrl+V
NumpadPgDn::Send("^z")           ; Ctrl+Z
NumpadRight::Send("{Backspace}") ; Backspace
NumpadHome::Send("^y")           ; Ctrl+Y
NumpadUp::Send("{Space}")        ; Space
NumpadPgUp::Send("{Delete}")     ; Delete
NumpadSub::Send("^a")            ; Ctrl+A
NumpadAdd::Send("+{Enter}")      ; Shift+Enter

; Extra remaps
F12::Send("{Delete}")

; Left alone = Tab
NumpadLeft::Send("{Tab}")

; Clear + Left = Alt+Tab
NumpadClear & NumpadLeft::AltTab

; Clear alone = Left Alt while held
NumpadClear::
{
    Send("{LAlt down}")
    KeyWait("NumpadClear")
    Send("{LAlt up}")
}
""".replace("\n", "\r\n")

# Tricky text payload: AHK escape chars, quotes, braces, Send symbols, ';', newline, tab, unicode.
TRICKY_TEXT = 'Olá "mundo" `crase` {chaves} +^!# ; ponto-e-vírgula & x::y\nlinha 2\tTab ç ã'


def load_example(name: str = "numpad-productivity.json") -> dict[str, Any]:
    return json.loads((EXAMPLES_DIR / name).read_text(encoding="utf-8"))


def make_config(rules: list[dict[str, Any]], *, name: str = "Teste", tray: bool = True) -> dict[str, Any]:
    return {
        "schemaVersion": 1,
        "activeProfileId": "p1",
        "settings": {"layout": "abnt2_full", "theme": "dark", "trayOpensEditor": tray},
        "profiles": [{"id": "p1", "name": name, "rules": copy.deepcopy(rules)}],
    }


def all_types_rules() -> list[dict[str, Any]]:
    """Every rule type, every hybrid solo mode, ABNT2 scan codes, #HotIf scopes and special chars."""
    return [
        # --- send (incl. ABNT2 scan codes and Send special chars) ---
        {"id": "r_send", "trigger": "NumpadIns", "type": "send", "targetKey": "v", "modifiers": ["win"], "label": "Histórico"},
        {"id": "r_sc073", "trigger": "SC073", "type": "send", "targetKey": "/", "modifiers": ["shift", "ctrl"], "label": "Ctrl+Shift+/"},
        {"id": "r_sc056", "trigger": "SC056", "type": "send", "targetKey": "\\", "modifiers": ["alt"], "label": "Alt+Barra"},
        {"id": "r_quote", "trigger": "F5", "type": "send", "targetKey": "'", "modifiers": [], "label": "Aspas simples"},
        {"id": "r_brack", "trigger": "F6", "type": "send", "targetKey": "[", "modifiers": ["ctrl"], "label": "Ctrl+["},
        {"id": "r_allmods", "trigger": "F7", "type": "send", "targetKey": "=", "modifiers": ["win", "alt", "shift", "ctrl"], "label": "Todos os mods"},
        {"id": "r_comma", "trigger": "F8", "type": "send", "targetKey": ",", "modifiers": ["shift"], "label": "Shift+Vírgula"},
        # --- remap ---
        {"id": "r_remap_sc", "trigger": "SC027", "type": "remap", "targetKey": "SC056", "label": "Ç vira barra"},
        {"id": "r_remap", "trigger": "ScrollLock", "type": "remap", "targetKey": "Pause", "label": "Scroll vira Pause"},
        # --- text ---
        {"id": "r_text", "trigger": "F1", "type": "text", "text": TRICKY_TEXT, "label": "Texto difícil"},
        # --- special ---
        {"id": "r_alttab", "trigger": "F2", "type": "special", "special": "ShiftAltTab", "label": "Voltar janela"},
        {"id": "r_media", "trigger": "F3", "type": "special", "special": "Media_Play_Pause", "label": "Play"},
        {"id": "r_volume", "trigger": "F4", "type": "special", "special": "Volume_Up", "label": "Volume +"},
        # --- disabled ---
        {"id": "r_off", "trigger": "F9", "type": "disabled", "label": "F9 desligado"},
        # --- hybrid: hold_key with every combo action type ---
        {
            "id": "r_hold", "trigger": "NumpadClear", "type": "hybrid", "soloMode": "hold_key", "holdKey": "LAlt",
            "label": "Alt / combos",
            "combos": [
                {"withKey": "NumpadLeft", "actionType": "special", "special": "AltTab", "label": "Alt+Tab"},
                {"withKey": "NumpadRight", "actionType": "send", "targetKey": "Tab", "modifiers": ["ctrl"], "label": "Ctrl+Tab"},
                {"withKey": "NumpadUp", "actionType": "text", "text": 'oi "x" `y`', "label": "Texto"},
                {"withKey": "NumpadDown", "actionType": "disabled", "label": "Nada"},
                {"withKey": "NumpadHome", "actionType": "special", "special": "Media_Next", "label": "Próxima"},
            ],
        },
        # --- hybrid: tap_send ---
        {
            "id": "r_tap", "trigger": "NumpadMult", "type": "hybrid", "soloMode": "tap_send",
            "tapTargetKey": "Enter", "tapModifiers": ["shift"],
            "combos": [{"withKey": "NumpadDiv", "actionType": "send", "targetKey": "c", "modifiers": ["ctrl"], "label": "Copiar"}],
        },
        # --- hybrid: tap_and_hold (global; scan-code variant lives in the Code.exe scope below) ---
        {
            "id": "r_tah", "trigger": "CapsLock", "type": "hybrid", "soloMode": "tap_and_hold",
            "tapTargetKey": "Escape", "tapModifiers": [], "holdKey": "LCtrl", "holdMs": 180,
        },
        # --- hybrid: combo_only without passthrough ---
        {
            "id": "r_co", "trigger": "F10", "type": "hybrid", "soloMode": "combo_only", "passthrough": False,
            "combos": [{"withKey": "F11", "actionType": "send", "targetKey": "s", "modifiers": ["ctrl"], "label": "Salvar"}],
        },
        # --- hybrid: combo_only with passthrough ---
        {
            "id": "r_cop", "trigger": "Insert", "type": "hybrid", "soloMode": "combo_only", "passthrough": True,
            "combos": [{"withKey": "Home", "actionType": "special", "special": "Media_Prev", "label": "Anterior"}],
        },
        # --- app-scoped (#HotIf WinActive) ---
        {"id": "a_code_send", "trigger": "F12", "type": "send", "targetKey": "/", "modifiers": ["ctrl"], "appFilter": "Code.exe", "label": "Comentar"},
        {"id": "a_code_text", "trigger": "F1", "type": "text", "text": "console.log(\"{x}\");", "appFilter": "Code.exe", "label": "Log"},
        {
            "id": "a_code_tah", "trigger": "SC073", "type": "hybrid", "soloMode": "tap_and_hold", "appFilter": "Code.exe",
            "tapTargetKey": "/", "tapModifiers": ["ctrl"], "holdKey": "RShift", "holdMs": 1000,
        },
        {"id": "a_space_remap", "trigger": "NumpadSub", "type": "remap", "targetKey": "-", "appFilter": "My App.exe", "label": "Menos"},
    ]


def all_types_config() -> dict[str, Any]:
    return make_config(all_types_rules(), name='Perfil "Completo" ç')


SEMANTIC_FIELDS = (
    "trigger", "type", "appFilter", "targetKey", "modifiers", "text", "special",
    "soloMode", "holdKey", "tapTargetKey", "tapModifiers", "holdMs", "passthrough",
)


def semantic(rule: dict[str, Any]) -> dict[str, Any]:
    """Behavior-relevant fields of a normalized rule (drops ids, notes, labels)."""
    out = {k: rule[k] for k in SEMANTIC_FIELDS if k in rule}
    if rule.get("type") == "hybrid":
        out["combos"] = [
            {k: c[k] for k in ("withKey", "actionType", "targetKey", "modifiers", "text", "special") if k in c}
            for c in rule.get("combos", [])
        ]
    return out


def ahk_available() -> bool:
    from keyforge.paths import find_autohotkey_v2

    return find_autohotkey_v2() is not None


def code_part(line: str) -> str:
    """Code portion of a generated AHK line (before a ' ; ' comment, ignoring full-line comments)."""
    s = line.strip()
    if s.startswith(";"):
        return ""
    in_q = False
    i = 0
    while i < len(s):
        ch = s[i]
        if ch == "`" and in_q:
            i += 2
            continue
        if ch == '"':
            in_q = not in_q
        elif ch == ";" and not in_q and (i == 0 or s[i - 1].isspace()):
            return s[:i]
        i += 1
    return s


__all__ = [
    "KEYFORGE_ROOT", "EXAMPLES_DIR", "SCRIPTS_DIR", "UI_DIR", "REAL_REMAPEAMENTOS_AHK", "TRICKY_TEXT",
    "load_example", "make_config", "all_types_rules", "all_types_config", "semantic", "ahk_available",
    "code_part", "os",
]
