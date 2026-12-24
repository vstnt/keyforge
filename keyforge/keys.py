"""Canonical AutoHotkey v2 key catalog, validation allowlists, and Send escaping."""

from __future__ import annotations

import re

# Valid AHK v2 modifier tokens in normalized order
MODIFIER_ORDER = ("ctrl", "alt", "shift", "win")
MODIFIER_SYMBOLS = {
    "ctrl": "^",
    "alt": "!",
    "shift": "+",
    "win": "#",
}
MODIFIER_LABELS = {
    "ctrl": "Ctrl",
    "alt": "Alt",
    "shift": "Shift",
    "win": "Win",
}
SYMBOL_TO_MODIFIER = {v: k for k, v in MODIFIER_SYMBOLS.items()}

# Special AHK v2 Alt-Tab and system actions
ALTTAB_ACTIONS = {
    "AltTab": "Alt+Tab (Avançar janelas)",
    "ShiftAltTab": "Shift+Alt+Tab (Voltar janelas)",
    "AltTabMenu": "Abrir menu Alt+Tab",
    "AltTabAndMenu": "Abrir / avançar menu Alt+Tab",
    "AltTabMenuDismiss": "Fechar menu Alt+Tab",
}

SPECIAL_SEND_ACTIONS = {
    "Media_Play_Pause": ("Play / Pause", "{Media_Play_Pause}"),
    "Media_Next": ("Próxima faixa", "{Media_Next}"),
    "Media_Prev": ("Faixa anterior", "{Media_Prev}"),
    "Media_Stop": ("Parar mídia", "{Media_Stop}"),
    "Volume_Mute": ("Mudo / Desmutar", "{Volume_Mute}"),
    "Volume_Up": ("Aumentar volume", "{Volume_Up}"),
    "Volume_Down": ("Diminuir volume", "{Volume_Down}"),
    "Browser_Back": ("Voltar (Navegador)", "{Browser_Back}"),
    "Browser_Forward": ("Avançar (Navegador)", "{Browser_Forward}"),
    "Browser_Refresh": ("Atualizar página", "{Browser_Refresh}"),
    "Launch_App2": ("Abrir Calculadora", "{Launch_App2}"),
    "Launch_Media": ("Abrir Player de Mídia", "{Launch_Media}"),
    "PrintScreen": ("Print Screen", "{PrintScreen}"),
    "WinPrintScreen": ("Print Screen (Salvar)", "#{PrintScreen}"),
    "SnippingTool": ("Ferramenta de Captura (Win+Shift+S)", "#+s"),
    "TaskView": ("Visão de Tarefas (Win+Tab)", "#{Tab}"),
    "ShowDesktop": ("Mostrar Área de Trabalho (Win+D)", "#d"),
    "LockScreen": ("Bloquear tela (Win+L)", "#l"),
    "ClipboardHistory": ("Histórico da Área de Transferência (Win+V)", "#v"),
    "EmojiPicker": ("Painel de Emojis (Win+.)", "#."),
}

ALL_SPECIAL_ACTIONS = {**ALTTAB_ACTIONS, **{k: v[0] for k, v in SPECIAL_SEND_ACTIONS.items()}}

# Canonical named keys in AHK v2 (case-insensitive lookup -> canonical AHK v2 name)
NAMED_KEYS: dict[str, str] = {
    # Navigation & editing
    "escape": "Escape",
    "esc": "Escape",
    "tab": "Tab",
    "capslock": "CapsLock",
    "space": "Space",
    "backspace": "Backspace",
    "bs": "Backspace",
    "enter": "Enter",
    "return": "Enter",
    "insert": "Insert",
    "ins": "Insert",
    "delete": "Delete",
    "del": "Delete",
    "home": "Home",
    "end": "End",
    "pgup": "PgUp",
    "pageup": "PgUp",
    "pgdn": "PgDn",
    "pagedown": "PgDn",
    "up": "Up",
    "down": "Down",
    "left": "Left",
    "right": "Right",
    "printscreen": "PrintScreen",
    "scrolllock": "ScrollLock",
    "pause": "Pause",
    "appskey": "AppsKey",
    "numlock": "NumLock",
    # Modifiers (canonicalized so aliases like LCtrl/LControl never create duplicate triggers)
    "lshift": "LShift",
    "rshift": "RShift",
    "shift": "Shift",
    "lcontrol": "LControl",
    "lctrl": "LControl",
    "rcontrol": "RControl",
    "rctrl": "RControl",
    "control": "Control",
    "ctrl": "Control",
    "lalt": "LAlt",
    "ralt": "RAlt",
    "alt": "Alt",
    "lwin": "LWin",
    "rwin": "RWin",
    # Function keys F1..F24
    **{f"f{i}": f"F{i}" for i in range(1, 25)},
    # Numpad (NumLock ON)
    **{f"numpad{i}": f"Numpad{i}" for i in range(0, 10)},
    "numpaddot": "NumpadDot",
    # Numpad (NumLock OFF)
    "numpadins": "NumpadIns",
    "numpadend": "NumpadEnd",
    "numpaddown": "NumpadDown",
    "numpadpgdn": "NumpadPgDn",
    "numpadleft": "NumpadLeft",
    "numpadclear": "NumpadClear",
    "numpadright": "NumpadRight",
    "numpadhome": "NumpadHome",
    "numpadup": "NumpadUp",
    "numpadpgup": "NumpadPgUp",
    "numpaddel": "NumpadDel",
    # Numpad operators (both states)
    "numpaddiv": "NumpadDiv",
    "numpadmult": "NumpadMult",
    "numpadsub": "NumpadSub",
    "numpadadd": "NumpadAdd",
    "numpadenter": "NumpadEnter",
    # Media & Browser & Launch
    "browser_back": "Browser_Back",
    "browser_forward": "Browser_Forward",
    "browser_refresh": "Browser_Refresh",
    "browser_stop": "Browser_Stop",
    "browser_search": "Browser_Search",
    "browser_favorites": "Browser_Favorites",
    "browser_home": "Browser_Home",
    "volume_mute": "Volume_Mute",
    "volume_down": "Volume_Down",
    "volume_up": "Volume_Up",
    "media_next": "Media_Next",
    "media_prev": "Media_Prev",
    "media_stop": "Media_Stop",
    "media_play_pause": "Media_Play_Pause",
    "launch_mail": "Launch_Mail",
    "launch_media": "Launch_Media",
    "launch_app1": "Launch_App1",
    "launch_app2": "Launch_App2",
    # Mouse buttons
    "lbutton": "LButton",
    "rbutton": "RButton",
    "mbutton": "MButton",
    "xbutton1": "XButton1",
    "xbutton2": "XButton2",
    "wheelup": "WheelUp",
    "wheeldown": "WheelDown",
    "wheelleft": "WheelLeft",
    "wheelright": "WheelRight",
}

# Safe single-character keys allowed as triggers or Send targets
SINGLE_CHAR_KEYS = set("abcdefghijklmnopqrstuvwxyz0123456789-=[]\\;',./`")

# Scan code and Virtual Key patterns (e.g. SC027 for Ç, SC073 for ABNT2 /, SC056 for ABNT2 \)
SCAN_CODE_RE = re.compile(r"^SC[0-9A-Fa-f]{3}$")
VK_CODE_RE = re.compile(r"^VK[0-9A-Fa-f]{2}(?:SC[0-9A-Fa-f]{3})?$")

# Human-friendly labels in PT-BR for display in UI and generated comments
KEY_DISPLAY_LABELS: dict[str, str] = {
    "NumpadIns": "Num 0 (Ins)",
    "NumpadEnd": "Num 1 (End)",
    "NumpadDown": "Num 2 (↓)",
    "NumpadPgDn": "Num 3 (PgDn)",
    "NumpadLeft": "Num 4 (←)",
    "NumpadClear": "Num 5 (Clear)",
    "NumpadRight": "Num 6 (→)",
    "NumpadHome": "Num 7 (Home)",
    "NumpadUp": "Num 8 (↑)",
    "NumpadPgUp": "Num 9 (PgUp)",
    "NumpadDel": "Num . (Del)",
    "NumpadDot": "Num .",
    "NumpadDiv": "Num /",
    "NumpadMult": "Num *",
    "NumpadSub": "Num -",
    "NumpadAdd": "Num +",
    "NumpadEnter": "Num Enter",
    "Backspace": "Backspace",
    "Space": "Espaço",
    "Delete": "Delete",
    "Insert": "Insert",
    "Escape": "Esc",
    "LAlt": "Alt Esq",
    "RAlt": "Alt Dir",
    "LCtrl": "Ctrl Esq",
    "LControl": "Ctrl Esq",
    "RCtrl": "Ctrl Dir",
    "RControl": "Ctrl Dir",
    "LShift": "Shift Esq",
    "RShift": "Shift Dir",
    "LWin": "Win Esq",
    "RWin": "Win Dir",
    "AppsKey": "Menu",
    "PrintScreen": "PrtSc",
    "ScrollLock": "ScrLk",
    "SC027": "Ç (SC027)",
    "SC056": "\\ | (ABNT2)",
    "SC073": "/ ? (ABNT2)",
    "SC01A": "´ ` (ABNT2)",
    "SC01B": "[ { (ABNT2)",
    "SC028": "~ ^ (ABNT2)",
    "SC02B": "] } (ABNT2)",
    "SC029": "' \" (ABNT2)",
    "SC07E": "Num . (ABNT2)",
}

# Characters that have special meaning inside AHK v2 Send("...") strings
SEND_SPECIAL_CHARS = {
    "+": "{+}",
    "^": "{^}",
    "!": "{!}",
    "#": "{#}",
    "{": "{{}",
    "}": "{}}",
}


def normalize_key(key: str) -> str:
    """Validate and return the canonical AHK v2 key identifier, or raise ValueError."""
    if not isinstance(key, str):
        raise ValueError("Tecla inválida: esperado texto.")
    raw = key.strip()
    if not raw:
        raise ValueError("Tecla vazia.")

    # Reject whitespace, quotes, colons, or control characters (never valid key names)
    if any(ch in raw for ch in "\r\n\t\":"):
        raise ValueError(f"Tecla contém caracteres proibidos: {raw!r}")

    low = raw.lower()
    if low in NAMED_KEYS:
        return NAMED_KEYS[low]

    if len(raw) == 1 and low in SINGLE_CHAR_KEYS:
        return low

    upper = raw.upper()
    if SCAN_CODE_RE.match(upper) or VK_CODE_RE.match(upper):
        return upper

    raise ValueError(f"Nome de tecla AHK v2 não suportado ou inválido: {raw!r}")


def is_valid_key(key: str) -> bool:
    try:
        normalize_key(key)
        return True
    except ValueError:
        return False


def normalize_modifiers(modifiers: list[str] | tuple[str, ...] | None) -> list[str]:
    """Validate and deduplicate modifiers in canonical order."""
    if not modifiers:
        return []
    seen: set[str] = set()
    for mod in modifiers:
        if not isinstance(mod, str):
            raise ValueError(f"Modificador inválido: {mod!r}")
        m = mod.strip().lower()
        if m in ("control", "lctrl", "rctrl"):
            m = "ctrl"
        elif m in ("lalt", "ralt"):
            m = "alt"
        elif m in ("lshift", "rshift"):
            m = "shift"
        elif m in ("lwin", "rwin", "meta", "super"):
            m = "win"
        if m not in MODIFIER_SYMBOLS:
            raise ValueError(f"Modificador desconhecido: {mod!r}")
        seen.add(m)
    return [m for m in MODIFIER_ORDER if m in seen]


def escape_ahk_string(text: str) -> str:
    """Escape a Python string for safe inclusion inside AHK v2 double quotes."""
    # Order matters: backtick first! Escape ';' too because ' ;' starts an AHK v2 comment even in strings.
    out = text.replace("`", "``")
    out = out.replace('"', '`"')
    out = out.replace(";", "`;")
    out = out.replace("\r\n", "`n").replace("\n", "`n").replace("\r", "`r").replace("\t", "`t")
    return out


def format_hotkey_key(key: str) -> str:
    """Format a validated key for use on the left-hand side of an AHK v2 hotkey (`key::`)."""
    norm = normalize_key(key)
    if norm == ";":
        return "`;"
    return norm


def sanitize_comment(text: str) -> str:
    """Keep comment strictly single-line (including Unicode line breaks) so it can never break lines."""
    return re.sub(r"[\r\n\x0b\x0c\x1c-\x1e\x85\u2028\u2029]+", " ", str(text or "")).strip()


def format_send_expression(target_key: str, modifiers: list[str] | None = None) -> str:
    """Build the inner AHK v2 Send("...") string (already escaped for AHK quotes)."""
    key = normalize_key(target_key)
    mods = normalize_modifiers(modifiers)
    prefix = "".join(MODIFIER_SYMBOLS[m] for m in mods)

    if len(key) == 1:
        if key in SEND_SPECIAL_CHARS:
            body = SEND_SPECIAL_CHARS[key]
        elif key == "`":
            body = "``"
        elif key == ";":
            body = "`;"
        else:
            body = key
    else:
        body = f"{{{key}}}"

    return prefix + body


def format_key_down_up(key: str) -> tuple[str, str]:
    """Build Send expressions for holding down and releasing a key."""
    norm = normalize_key(key)
    if norm == "`":
        return "{`` down}", "{`` up}"
    if norm == ";":
        return "{`; down}", "{`; up}"
    return f"{{{norm} down}}", f"{{{norm} up}}"


def describe_key(key: str) -> str:
    """Human-friendly label for a canonical AHK key."""
    try:
        norm = normalize_key(key)
    except ValueError:
        return str(key)
    if norm in KEY_DISPLAY_LABELS:
        return KEY_DISPLAY_LABELS[norm]
    if len(norm) == 1:
        return norm.upper()
    return norm


def describe_shortcut(target_key: str, modifiers: list[str] | None = None) -> str:
    mods = normalize_modifiers(modifiers)
    parts = [MODIFIER_LABELS[m] for m in mods]
    parts.append(describe_key(target_key))
    return "+".join(parts)
