"""Importer for existing AutoHotkey v2 remapping scripts into KeyForge rules."""

from __future__ import annotations

import re
from typing import Any

from .keys import (
    ALL_SPECIAL_ACTIONS,
    ALTTAB_ACTIONS,
    SPECIAL_SEND_ACTIONS,
    SYMBOL_TO_MODIFIER,
    is_valid_key,
    normalize_key,
)
from .model import normalize_app_filter, normalize_rule

# Reverse map from exact Send("...") expression to special action (only for clear media/system keys)
_SEND_TO_SPECIAL = {
    send_expr.lower(): name
    for name, (_, send_expr) in SPECIAL_SEND_ACTIONS.items()
    if send_expr.startswith("{")
}

HOTIF_APP_RE = re.compile(r'^#HotIf\s+WinActive\(\s*"ahk_exe\s+([^"]+)"\s*\)\s*$', re.IGNORECASE)
HOTIF_RESET_RE = re.compile(r"^#HotIf\s*$", re.IGNORECASE)

# Single-line combo: NumpadClear & NumpadLeft::AltTab
COMBO_LINE_RE = re.compile(r"^(~?)([^\s&]+)\s*&\s*([^\s:]+)::(.*)$")
# Single-line hotkey: NumpadEnd::Send("^c")
SINGLE_LINE_RE = re.compile(r"^([^\s:&]+)::(.*)$")
# Block hotkey start: NumpadClear::
BLOCK_START_RE = re.compile(r"^([^\s:&]+)::\s*$")

SEND_CALL_RE = re.compile(r'^Send\(\s*"((?:[^"`]|`.)*)"\s*\)$', re.IGNORECASE)
SENDTEXT_CALL_RE = re.compile(r'^SendText\(\s*"((?:[^"`]|`.)*)"\s*\)$', re.IGNORECASE)
KEYWAIT_CALL_RE = re.compile(r'^KeyWait\(\s*"((?:[^"`]|`.)*)"(?:\s*,\s*"([^"]*)")?\s*\)$', re.IGNORECASE)
IF_NOT_KEYWAIT_RE = re.compile(r'^if\s+!KeyWait\(\s*"((?:[^"`]|`.)*)"\s*,\s*"T([0-9]+(?:\.[0-9]+)?)"\s*\)$', re.IGNORECASE)


def _unescape_hotkey_key(raw: str) -> str:
    """Unescape AHK v2 hotkey left-hand side escapes like '`;'."""
    if raw == "`;":
        return ";"
    return raw


def _strip_inline_comment(code: str) -> tuple[str, str]:
    """Split AHK v2 inline comment `; ...` outside double quotes."""
    in_quotes = False
    i = 0
    while i < len(code):
        ch = code[i]
        if ch == "`" and in_quotes and i + 1 < len(code):
            i += 2
            continue
        if ch == '"':
            in_quotes = not in_quotes
        elif ch == ";" and not in_quotes:
            if i == 0 or code[i - 1].isspace():
                return code[:i].strip(), code[i + 1 :].strip()
        i += 1
    return code.strip(), ""


def _unescape_ahk_string(raw: str) -> str:
    """Unescape AHK v2 double-quoted string escapes."""
    out: list[str] = []
    i = 0
    while i < len(raw):
        if raw[i] == "`" and i + 1 < len(raw):
            nxt = raw[i + 1]
            if nxt == "n":
                out.append("\n")
            elif nxt == "r":
                out.append("\r")
            elif nxt == "t":
                out.append("\t")
            else:
                out.append(nxt)
            i += 2
        else:
            out.append(raw[i])
            i += 1
    return "".join(out)


def _parse_send_expr(expr: str) -> tuple[str, list[str]] | None:
    """Parse AHK v2 Send expression like '^c', '+{Enter}', '{Backspace}', '#v' into (targetKey, modifiers)."""
    s = expr.strip()
    if not s:
        return None

    mods: list[str] = []
    i = 0
    while i < len(s) and s[i] in SYMBOL_TO_MODIFIER:
        m = SYMBOL_TO_MODIFIER[s[i]]
        if m not in mods:
            mods.append(m)
        i += 1

    rest = s[i:]
    if not rest:
        return None

    # Braced key like {Backspace}, {Delete}, {+}, {{}
    if rest.startswith("{") and rest.endswith("}"):
        inner = rest[1:-1]
        if inner in ("+", "^", "!", "#", "{", "}"):
            return inner, mods
        if is_valid_key(inner):
            return normalize_key(inner), mods
        return None

    # Single literal key
    if len(rest) == 1 and is_valid_key(rest):
        return normalize_key(rest), mods

    return None


def _parse_action(rhs: str, label: str = "") -> dict[str, Any] | None:
    """Parse right-hand side of a hotkey into an action dict."""
    code = rhs.strip()
    if not code:
        return None

    if code.lower() == "return":
        return {"actionType": "disabled", "label": label}

    if code in ALTTAB_ACTIONS:
        return {"actionType": "special", "special": code, "label": label}

    m_send = SEND_CALL_RE.match(code)
    if m_send:
        raw_expr = _unescape_ahk_string(m_send.group(1))
        if raw_expr.lower() in _SEND_TO_SPECIAL:
            return {"actionType": "special", "special": _SEND_TO_SPECIAL[raw_expr.lower()], "label": label}
        parsed = _parse_send_expr(raw_expr)
        if parsed:
            target_key, mods = parsed
            return {
                "actionType": "send",
                "targetKey": target_key,
                "modifiers": mods,
                "label": label,
            }
        return None

    m_text = SENDTEXT_CALL_RE.match(code)
    if m_text:
        return {
            "actionType": "text",
            "text": _unescape_ahk_string(m_text.group(1)),
            "label": label,
        }

    if is_valid_key(_unescape_hotkey_key(code)):
        return {
            "actionType": "remap",
            "targetKey": normalize_key(_unescape_hotkey_key(code)),
            "label": label,
        }

    return None


def _parse_hold_block(block_lines: list[str], trigger: str) -> str | None:
    """Detect pattern: Send('{Key down}'), KeyWait('trigger'), Send('{Key up}')."""
    cleaned = []
    for line in block_lines:
        code, _ = _strip_inline_comment(line)
        if code:
            cleaned.append(code)
    if len(cleaned) != 3:
        return None

    m1 = SEND_CALL_RE.match(cleaned[0])
    m2 = KEYWAIT_CALL_RE.match(cleaned[1])
    m3 = SEND_CALL_RE.match(cleaned[2])
    if not (m1 and m2 and m3):
        return None

    down_re = re.match(r"^\{([^\s}]+)\s+down\}$", _unescape_ahk_string(m1.group(1)), re.IGNORECASE)
    up_re = re.match(r"^\{([^\s}]+)\s+up\}$", _unescape_ahk_string(m3.group(1)), re.IGNORECASE)
    if not (down_re and up_re):
        return None

    hold_down = down_re.group(1)
    hold_up = up_re.group(1)
    wait_key = _unescape_ahk_string(m2.group(1))
    if hold_down.lower() != hold_up.lower():
        return None
    if not is_valid_key(hold_down):
        return None
    if wait_key.lower() != trigger.lower():
        return None

    return normalize_key(hold_down)


def _parse_tap_and_hold_block(block_lines: list[str], trigger: str) -> dict[str, Any] | None:
    """Detect KeyForge tap_and_hold block: if !KeyWait(trigger, 'T0.2') { hold } else { tap }."""
    cleaned: list[str] = []
    for line in block_lines:
        code, _ = _strip_inline_comment(line)
        if code and code not in ("{", "}"):
            cleaned.append(code)

    # Expected statements: if !KeyWait(...), Send(down), KeyWait(trigger), Send(up), else, Send(tap)
    if len(cleaned) != 6:
        return None

    m_if = IF_NOT_KEYWAIT_RE.match(cleaned[0])
    if not m_if:
        return None
    if _unescape_ahk_string(m_if.group(1)).lower() != trigger.lower():
        return None
    if cleaned[4].lower() != "else":
        return None

    hold_key = _parse_hold_block(cleaned[1:4], trigger)
    if not hold_key:
        return None

    m_tap = SEND_CALL_RE.match(cleaned[5])
    if not m_tap:
        return None
    parsed_tap = _parse_send_expr(_unescape_ahk_string(m_tap.group(1)))
    if not parsed_tap:
        return None

    tap_key, tap_mods = parsed_tap
    hold_ms = max(80, min(2000, int(round(float(m_if.group(2)) * 1000))))
    return {
        "holdKey": hold_key,
        "tapTargetKey": tap_key,
        "tapModifiers": tap_mods,
        "holdMs": hold_ms,
    }


KEYFORGE_GENERATED_FUNCS = (
    "KeyForge_SetupTray(",
    "KeyForge_OpenEditor(",
    "KeyForge_ToggleSuspend(",
    "KeyForge_IPC(",
)


def import_ahk_text(ahk_text: str) -> dict[str, Any]:
    """Parse an AHK v2 script and return {'rules': [...], 'skipped': [...]}."""
    # Split strictly on AHK v2 line endings (CRLF, LF, CR) — not Unicode separators like U+2028.
    lines = re.split(r"\r\n|\n|\r", ahk_text.lstrip("\ufeff"))
    rules_by_scope_key: dict[tuple[str, str], dict[str, Any]] = {}
    rule_order: list[tuple[str, str]] = []
    combos_by_scope_key: dict[tuple[str, str], list[dict[str, Any]]] = {}
    passthrough_by_scope_key: dict[tuple[str, str], bool] = {}
    skipped: list[str] = []

    current_app = ""
    i = 0
    in_helper_func = False
    brace_depth = 0

    while i < len(lines):
        raw_line = lines[i]
        stripped = raw_line.strip()

        # Skip helper functions generated by KeyForge itself
        if in_helper_func:
            brace_depth += stripped.count("{") - stripped.count("}")
            if brace_depth <= 0:
                in_helper_func = False
                brace_depth = 0
            i += 1
            continue

        if stripped.startswith(KEYFORGE_GENERATED_FUNCS) and "{" in stripped:
            in_helper_func = True
            brace_depth = stripped.count("{") - stripped.count("}")
            if brace_depth <= 0:
                in_helper_func = False
            i += 1
            continue

        if not stripped or stripped.startswith(";") or stripped.startswith("#Requires") or stripped.startswith("#SingleInstance"):
            i += 1
            continue

        if (
            stripped.startswith('A_IconTip := "KeyForge')
            or stripped.startswith("KeyForge_Editor :=")
            or stripped == "KeyForge_SetupTray()"
            or stripped == "OnMessage(0x5555, KeyForge_IPC)"
        ):
            i += 1
            continue

        # #HotIf scope tracking
        m_hotif = HOTIF_APP_RE.match(stripped)
        if m_hotif:
            try:
                current_app = normalize_app_filter(m_hotif.group(1))
            except ValueError:
                current_app = ""
                skipped.append(f"Linha {i + 1}: filtro #HotIf ignorado ({stripped})")
            i += 1
            continue

        if HOTIF_RESET_RE.match(stripped):
            current_app = ""
            i += 1
            continue

        if stripped.lower().startswith("#hotif"):
            current_app = ""
            skipped.append(f"Linha {i + 1}: #HotIf customizado não suportado ({stripped})")
            i += 1
            continue

        code, comment = _strip_inline_comment(stripped)
        if not code:
            i += 1
            continue

        # Check block hotkey: Trigger::\n{\n ... \n}
        m_block = BLOCK_START_RE.match(code)
        if m_block and is_valid_key(_unescape_hotkey_key(m_block.group(1))):
            trigger = normalize_key(_unescape_hotkey_key(m_block.group(1)))
            # Find opening '{'
            j = i + 1
            while j < len(lines) and not lines[j].strip():
                j += 1
            if j < len(lines) and lines[j].strip().startswith("{"):
                depth = 0
                block_body: list[str] = []
                k = j
                while k < len(lines):
                    ln = lines[k]
                    depth += ln.count("{") - ln.count("}")
                    if k > j and depth > 0:
                        block_body.append(ln)
                    elif k == j:
                        after_open = ln.split("{", 1)[1].strip()
                        if after_open and after_open != "}":
                            block_body.append(after_open)
                    if depth <= 0:
                        break
                    k += 1

                hold_key = _parse_hold_block(block_body, trigger)
                tap_hold = None if hold_key else _parse_tap_and_hold_block(block_body, trigger)
                if hold_key:
                    sk = (trigger.lower(), current_app.lower())
                    if sk not in rule_order:
                        rule_order.append(sk)
                    rules_by_scope_key[sk] = {
                        "trigger": trigger,
                        "type": "hybrid",
                        "soloMode": "hold_key",
                        "holdKey": hold_key,
                        "combos": [],
                        "appFilter": current_app,
                        "label": comment,
                        "enabled": True,
                    }
                elif tap_hold:
                    sk = (trigger.lower(), current_app.lower())
                    if sk not in rule_order:
                        rule_order.append(sk)
                    rules_by_scope_key[sk] = {
                        "trigger": trigger,
                        "type": "hybrid",
                        "soloMode": "tap_and_hold",
                        "holdKey": tap_hold["holdKey"],
                        "tapTargetKey": tap_hold["tapTargetKey"],
                        "tapModifiers": tap_hold["tapModifiers"],
                        "holdMs": tap_hold["holdMs"],
                        "combos": [],
                        "appFilter": current_app,
                        "label": comment,
                        "enabled": True,
                    }
                else:
                    skipped.append(f"Linha {i + 1}: bloco customizado em {trigger}:: não reconhecido automaticamente")
                i = k + 1
                continue

        # Check combo line: Trigger & WithKey::Action
        m_combo = COMBO_LINE_RE.match(code)
        if m_combo:
            tilde, raw_t, raw_w, rhs = m_combo.groups()
            ut, uw = _unescape_hotkey_key(raw_t), _unescape_hotkey_key(raw_w)
            if is_valid_key(ut) and is_valid_key(uw):
                trigger = normalize_key(ut)
                with_key = normalize_key(uw)
                parsed = _parse_action(rhs, comment)
                if parsed and parsed["actionType"] != "remap":
                    sk = (trigger.lower(), current_app.lower())
                    if sk not in combos_by_scope_key:
                        combos_by_scope_key[sk] = []
                    combo_item = {"withKey": with_key, **parsed}
                    combos_by_scope_key[sk].append(combo_item)
                    if tilde == "~":
                        passthrough_by_scope_key[sk] = True
                    if sk not in rule_order:
                        rule_order.append(sk)
                    i += 1
                    continue
                if parsed and parsed["actionType"] == "remap":
                    # Convert combo remap into Send({target})
                    sk = (trigger.lower(), current_app.lower())
                    combos_by_scope_key.setdefault(sk, []).append(
                        {
                            "withKey": with_key,
                            "actionType": "send",
                            "targetKey": parsed["targetKey"],
                            "modifiers": [],
                            "label": comment,
                        }
                    )
                    if tilde == "~":
                        passthrough_by_scope_key[sk] = True
                    if sk not in rule_order:
                        rule_order.append(sk)
                    i += 1
                    continue

        # Check single-line hotkey: Trigger::Action
        m_single = SINGLE_LINE_RE.match(code)
        if m_single:
            raw_t, rhs = m_single.groups()
            ut = _unescape_hotkey_key(raw_t)
            if is_valid_key(ut):
                trigger = normalize_key(ut)
                parsed = _parse_action(rhs, comment)
                if parsed:
                    sk = (trigger.lower(), current_app.lower())
                    if sk not in rule_order:
                        rule_order.append(sk)
                    atype = parsed["actionType"]
                    rule_obj: dict[str, Any] = {
                        "trigger": trigger,
                        "type": atype,
                        "appFilter": current_app,
                        "label": comment,
                        "enabled": True,
                    }
                    if atype == "send":
                        rule_obj["targetKey"] = parsed["targetKey"]
                        rule_obj["modifiers"] = parsed["modifiers"]
                    elif atype == "remap":
                        rule_obj["targetKey"] = parsed["targetKey"]
                    elif atype == "text":
                        rule_obj["text"] = parsed["text"]
                    elif atype == "special":
                        rule_obj["special"] = parsed["special"]
                    rules_by_scope_key[sk] = rule_obj
                    i += 1
                    continue

        skipped.append(f"Linha {i + 1}: {stripped}")
        i += 1

    # Merge combos into their base rules (converting to hybrid if needed)
    final_rules: list[dict[str, Any]] = []
    for sk in rule_order:
        base = rules_by_scope_key.get(sk)
        combos = combos_by_scope_key.get(sk, [])
        passthrough = passthrough_by_scope_key.get(sk, False)

        if combos:
            if base is None:
                # Combo-only key
                # Recover canonical trigger case from first matching key
                # Wait: store canonical trigger separately? We can get it from rules or combos:
                # Let's normalize sk[0] back to canonical via normalize_key!
                trigger = normalize_key(sk[0])
                base = {
                    "trigger": trigger,
                    "type": "hybrid",
                    "soloMode": "combo_only",
                    "passthrough": passthrough,
                    "combos": combos,
                    "appFilter": sk[1],
                    "label": "",
                    "enabled": True,
                }
            elif base["type"] == "hybrid":
                base["combos"] = combos
            elif base["type"] == "send":
                base = {
                    "trigger": base["trigger"],
                    "type": "hybrid",
                    "soloMode": "tap_send",
                    "tapTargetKey": base["targetKey"],
                    "tapModifiers": base["modifiers"],
                    "combos": combos,
                    "appFilter": base["appFilter"],
                    "label": base.get("label", ""),
                    "enabled": True,
                }
            elif base["type"] == "disabled":
                base = {
                    "trigger": base["trigger"],
                    "type": "hybrid",
                    "soloMode": "combo_only",
                    "passthrough": False,
                    "combos": combos,
                    "appFilter": base["appFilter"],
                    "label": base.get("label", ""),
                    "enabled": True,
                }
            else:
                skipped.append(
                    f"Combos de {base['trigger']} ignorados por incompatibilidade com tipo {base['type']}."
                )

        if base is not None:
            try:
                final_rules.append(normalize_rule(base))
            except ValueError as exc:
                skipped.append(f"Regra ignorada ({base.get('trigger')}): {exc}")

    return {"rules": final_rules, "skipped": skipped}
