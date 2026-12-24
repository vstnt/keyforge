"""Deterministic, injection-safe AutoHotkey v2 script generator for KeyForge."""

from __future__ import annotations

from collections import OrderedDict
from typing import Any

from .keys import (
    ALTTAB_ACTIONS,
    SPECIAL_SEND_ACTIONS,
    describe_key,
    describe_shortcut,
    escape_ahk_string,
    format_hotkey_key,
    format_key_down_up,
    format_send_expression,
    normalize_key,
    sanitize_comment,
)
from .model import get_active_profile, normalize_config

KEYFORGE_IPC_MSG = 0x5555


def _render_combo_line(trigger_lhs: str, combo: dict[str, Any]) -> str:
    with_lhs = format_hotkey_key(combo["withKey"])
    action_type = combo["actionType"]
    label_part = f" ; {sanitize_comment(combo['label'])}" if combo.get("label") else ""

    if action_type == "special":
        special = combo["special"]
        if special in ALTTAB_ACTIONS:
            return f"{trigger_lhs} & {with_lhs}::{special}{label_part}"
        _, send_expr = SPECIAL_SEND_ACTIONS[special]
        return f'{trigger_lhs} & {with_lhs}::Send("{send_expr}"){label_part}'

    if action_type == "send":
        expr = format_send_expression(combo["targetKey"], combo.get("modifiers"))
        desc = combo.get("label") or describe_shortcut(combo["targetKey"], combo.get("modifiers"))
        return f'{trigger_lhs} & {with_lhs}::Send("{expr}") ; {sanitize_comment(desc)}'

    if action_type == "text":
        escaped = escape_ahk_string(combo["text"])
        return f'{trigger_lhs} & {with_lhs}::SendText("{escaped}"){label_part}'

    if action_type == "disabled":
        return f"{trigger_lhs} & {with_lhs}::return{label_part}"

    raise ValueError(f"Tipo de combo não suportado: {action_type!r}")


def _render_rule(rule: dict[str, Any]) -> list[str]:
    trigger = normalize_key(rule["trigger"])
    trigger_lhs = format_hotkey_key(trigger)
    trigger_str = escape_ahk_string(trigger)
    rtype = rule["type"]
    label = sanitize_comment(rule.get("label", ""))
    notes = sanitize_comment(rule.get("notes", ""))
    lines: list[str] = []

    if notes:
        lines.append(f"; {notes}")

    if rtype == "send":
        expr = format_send_expression(rule["targetKey"], rule.get("modifiers"))
        desc = label or describe_shortcut(rule["targetKey"], rule.get("modifiers"))
        lines.append(f'{trigger_lhs}::Send("{expr}") ; {desc}')
        return lines

    if rtype == "remap":
        target = format_hotkey_key(rule["targetKey"])
        desc = label or f"{describe_key(trigger)} -> {describe_key(rule['targetKey'])} (remap nativo)"
        lines.append(f"{trigger_lhs}::{target} ; {desc}")
        return lines

    if rtype == "text":
        escaped = escape_ahk_string(rule["text"])
        desc = label or "Enviar texto"
        lines.append(f'{trigger_lhs}::SendText("{escaped}") ; {desc}')
        return lines

    if rtype == "special":
        special = rule["special"]
        if special in ALTTAB_ACTIONS:
            desc = label or ALTTAB_ACTIONS[special]
            lines.append(f"{trigger_lhs}::{special} ; {desc}")
        else:
            default_desc, send_expr = SPECIAL_SEND_ACTIONS[special]
            desc = label or default_desc
            lines.append(f'{trigger_lhs}::Send("{send_expr}") ; {desc}')
        return lines

    if rtype == "disabled":
        desc = label or f"Desativar {describe_key(trigger)}"
        lines.append(f"{trigger_lhs}::return ; {desc}")
        return lines

    if rtype == "hybrid":
        solo_mode = rule["soloMode"]
        combos = rule.get("combos", [])
        passthrough = bool(rule.get("passthrough", False))

        header_desc = label or f"Tecla híbrida ({describe_key(trigger)})"
        lines.append(f"; [Híbrida] {header_desc}")

        # Emit combinations first (using ~ prefix only if combo_only + passthrough)
        prefix_trigger = f"~{trigger_lhs}" if (solo_mode == "combo_only" and passthrough) else trigger_lhs
        for combo in combos:
            lines.append(_render_combo_line(prefix_trigger, combo))

        # Emit solo behavior
        if solo_mode == "hold_key":
            hold_key = normalize_key(rule["holdKey"])
            down_expr, up_expr = format_key_down_up(hold_key)
            lines.extend(
                [
                    f"; Sozinha: segurar {describe_key(hold_key)}",
                    f"{trigger_lhs}::",
                    "{",
                    f'    Send("{down_expr}")',
                    f'    KeyWait("{trigger_str}")',
                    f'    Send("{up_expr}")',
                    "}",
                ]
            )
        elif solo_mode == "tap_send":
            expr = format_send_expression(rule["tapTargetKey"], rule.get("tapModifiers"))
            tap_desc = describe_shortcut(rule["tapTargetKey"], rule.get("tapModifiers"))
            lines.append(f'{trigger_lhs}::Send("{expr}") ; Sozinha (toque): {tap_desc}')
        elif solo_mode == "tap_and_hold":
            hold_key = normalize_key(rule["holdKey"])
            down_expr, up_expr = format_key_down_up(hold_key)
            tap_expr = format_send_expression(rule["tapTargetKey"], rule.get("tapModifiers"))
            hold_sec = f"{int(rule.get('holdMs', 200)) / 1000:.3f}".rstrip("0").rstrip(".")
            if "." not in hold_sec:
                hold_sec += ".0"
            lines.extend(
                [
                    f"; Sozinha: toque rápido -> {describe_shortcut(rule['tapTargetKey'], rule.get('tapModifiers'))} | segurar ({rule.get('holdMs', 200)}ms) -> {describe_key(hold_key)}",
                    f"{trigger_lhs}::",
                    "{",
                    f'    if !KeyWait("{trigger_str}", "T{hold_sec}")',
                    "    {",
                    f'        Send("{down_expr}")',
                    f'        KeyWait("{trigger_str}")',
                    f'        Send("{up_expr}")',
                    "    }",
                    "    else",
                    "    {",
                    f'        Send("{tap_expr}")',
                    "    }",
                    "}",
                ]
            )
        elif solo_mode == "combo_only":
            if not passthrough:
                lines.append(f"{trigger_lhs}::return ; Somente prefixo de combos")
        return lines

    raise ValueError(f"Tipo de regra não suportado: {rtype!r}")


def generate_ahk(
    config: dict[str, Any],
    *,
    editor_launcher_path: str = "",
    profile_id: str | None = None,
) -> str:
    """Generate a clean, standalone AutoHotkey v2 script from a validated KeyForge config."""
    norm = normalize_config(config)
    if profile_id:
        profile = next((p for p in norm["profiles"] if p["id"] == profile_id), None)
        if profile is None:
            raise ValueError(f"Perfil não encontrado: {profile_id!r}")
    else:
        profile = get_active_profile(norm)

    settings = norm["settings"]
    tray_opens_editor = bool(settings.get("trayOpensEditor", True))
    safe_profile_name = sanitize_comment(profile["name"])
    escaped_profile_tip = escape_ahk_string(f"KeyForge · {profile['name']}")
    escaped_launcher = escape_ahk_string(editor_launcher_path) if (tray_opens_editor and editor_launcher_path) else ""

    lines: list[str] = [
        "#Requires AutoHotkey v2.0",
        "#SingleInstance Force",
        "",
        "; ============================================================================",
        f"; Gerado por KeyForge · Perfil: {safe_profile_name}",
        "; Edite visualmente pelo KeyForge ou diretamente aqui (importável de volta).",
        "; ============================================================================",
        "",
        f'A_IconTip := "{escaped_profile_tip}"',
        f'KeyForge_Editor := "{escaped_launcher}"',
        "",
        "KeyForge_SetupTray()",
        f"OnMessage({hex(KEYFORGE_IPC_MSG)}, KeyForge_IPC)",
        "",
        "KeyForge_SetupTray() {",
        "    global KeyForge_Editor",
        "    if (KeyForge_Editor != \"\") {",
        '        SplitPath(KeyForge_Editor, , &kfDir)',
        '        kfIco := kfDir "\\ui\\keyforge.ico"',
        "        if FileExist(kfIco)",
        "            TraySetIcon(kfIco)",
        "    }",
        "    A_TrayMenu.Delete()",
        '    if (KeyForge_Editor != "") {',
        '        A_TrayMenu.Add("Abrir Editor Visual (KeyForge)", KeyForge_OpenEditor)',
        "        A_TrayMenu.Add()",
        '        A_TrayMenu.Default := "Abrir Editor Visual (KeyForge)"',
        "    }",
        '    A_TrayMenu.Add("Pausar / Retomar Remapeamentos", KeyForge_ToggleSuspend)',
        '    A_TrayMenu.Add("Recarregar Script", (*) => Reload())',
        "    A_TrayMenu.Add()",
        '    A_TrayMenu.Add("Sair", (*) => ExitApp())',
        "}",
        "",
        "KeyForge_OpenEditor(*) {",
        "    global KeyForge_Editor",
        '    if (KeyForge_Editor != "" && FileExist(KeyForge_Editor))',
        '        Run(\'wscript.exe "\' KeyForge_Editor \'"\')',
        "    else",
        '        MsgBox("Editor KeyForge não encontrado em:`n" KeyForge_Editor, "KeyForge", "Icon!")',
        "}",
        "",
        "KeyForge_ToggleSuspend(*) {",
        "    Suspend(-1)",
        "}",
        "",
        "KeyForge_IPC(wParam, lParam, msg, hwnd) {",
        "    if (wParam = 1)",
        "        Suspend(true)",
        "    else if (wParam = 2)",
        "        Suspend(false)",
        "    return A_IsSuspended ? 11 : 10",
        "}",
        "",
    ]

    enabled_rules = [r for r in profile["rules"] if r.get("enabled", True)]
    if not enabled_rules:
        lines.append("; Nenhuma regra ativa neste perfil.")
        lines.append("")
        return "\n".join(lines)

    # Group rules by appFilter (global first, then per-app groups preserving order)
    grouped: OrderedDict[str, list[dict[str, Any]]] = OrderedDict()
    grouped[""] = []
    for rule in enabled_rules:
        af = rule.get("appFilter", "")
        if af not in grouped:
            grouped[af] = []
        grouped[af].append(rule)

    # Emit global rules
    global_rules = grouped.pop("", [])
    if global_rules:
        lines.append("; --- Regras Globais ---")
        lines.append("")
        for rule in global_rules:
            lines.extend(_render_rule(rule))
            lines.append("")

    # Emit app-scoped rules
    for app_exe, app_rules in grouped.items():
        if not app_rules:
            continue
        escaped_exe = escape_ahk_string(app_exe)
        lines.append(f"; --- Somente em {sanitize_comment(app_exe)} ---")
        lines.append(f'#HotIf WinActive("ahk_exe {escaped_exe}")')
        lines.append("")
        for rule in app_rules:
            lines.extend(_render_rule(rule))
            lines.append("")
        lines.append("#HotIf")
        lines.append("")

    return "\n".join(lines).rstrip() + "\n"
