"""Data model, validation, normalization, and conflict analysis for KeyForge configs."""

from __future__ import annotations

import copy
import re
import uuid
from datetime import datetime, timezone
from typing import Any

from .keys import (
    ALL_SPECIAL_ACTIONS,
    ALTTAB_ACTIONS,
    normalize_key,
    normalize_modifiers,
)

SCHEMA_VERSION = 1
VALID_RULE_TYPES = {"send", "remap", "hybrid", "text", "special", "disabled"}
VALID_HYBRID_SOLO_MODES = {"hold_key", "tap_send", "tap_and_hold", "combo_only"}
VALID_COMBO_ACTION_TYPES = {"send", "text", "special", "disabled"}
VALID_LAYOUTS = {"abnt2_full", "ansi_full", "compact_75", "numpad_focus"}
VALID_THEMES = {"dark", "light"}

# Strict allowlist for Windows executable filter in #HotIf WinActive("ahk_exe ...")
APP_FILTER_RE = re.compile(r"^[A-Za-z0-9._\- ]{1,120}$")

# Keys that AHK v2 rejects as custom combination (`&`) prefix keys
UNSUPPORTED_COMBO_PREFIX_KEYS = {"WheelUp", "WheelDown", "WheelLeft", "WheelRight"}


def _reject_nul(text: str, field_name: str) -> str:
    if "\x00" in text:
        raise ValueError(f"{field_name} contém caractere nulo proibido.")
    return text


def normalize_ahk_output_path(raw: Any) -> str:
    """Validate ahkOutputPath so KeyForge only reads/writes regular .ahk files (no NTFS ADS)."""
    if raw is None:
        return ""
    text = _reject_nul(str(raw).strip(), "Caminho do arquivo .ahk")
    if not text:
        return ""
    if any(ch in text for ch in "\r\n\t"):
        raise ValueError("Caminho do arquivo .ahk contém quebras de linha ou tabulações.")
    # Reject NTFS Alternate Data Streams (colon outside Windows drive prefix like C:\)
    rest_after_drive = text[2:] if (len(text) >= 2 and text[0].isalpha() and text[1] == ":") else text
    if ":" in rest_after_drive:
        raise ValueError("Caminho do arquivo .ahk contém ':' inválido (fluxo alternativo NTFS não permitido).")
    if not text.lower().endswith(".ahk"):
        raise ValueError("O caminho do script deve terminar com a extensão .ahk.")
    return text


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _new_id(prefix: str = "rule") -> str:
    return f"{prefix}_{uuid.uuid4().hex[:8]}"


def normalize_app_filter(app_filter: Any) -> str:
    if app_filter is None:
        return ""
    text = str(app_filter).strip()
    if not text:
        return ""
    if not APP_FILTER_RE.match(text):
        raise ValueError(
            f"Filtro de aplicativo inválido: {text!r}. Use apenas nome do executável (ex.: Code.exe)."
        )
    return text


def normalize_combo(combo: dict[str, Any], trigger: str) -> dict[str, Any]:
    if not isinstance(combo, dict):
        raise ValueError("Combo híbrido inválido.")
    with_key = normalize_key(combo.get("withKey", ""))
    if with_key == trigger:
        raise ValueError(f"Combo inválido: tecla parceira não pode ser igual à tecla base ({trigger}).")

    action_type = str(combo.get("actionType", "send")).strip().lower()
    if action_type not in VALID_COMBO_ACTION_TYPES:
        raise ValueError(f"Tipo de ação do combo inválido: {action_type!r}")

    out: dict[str, Any] = {
        "id": str(combo.get("id") or _new_id("cmb")).strip(),
        "withKey": with_key,
        "actionType": action_type,
        "label": _reject_nul(str(combo.get("label") or "").strip()[:80], "Rótulo do combo"),
    }

    if action_type == "send":
        out["targetKey"] = normalize_key(combo.get("targetKey", ""))
        out["modifiers"] = normalize_modifiers(combo.get("modifiers"))
    elif action_type == "text":
        text = _reject_nul(str(combo.get("text", "")), "Texto do combo")
        if not text:
            raise ValueError("Texto do combo não pode estar vazio.")
        if len(text) > 2000:
            raise ValueError("Texto do combo excede 2000 caracteres.")
        out["text"] = text
    elif action_type == "special":
        special = str(combo.get("special", "")).strip()
        if special not in ALL_SPECIAL_ACTIONS:
            raise ValueError(f"Ação especial desconhecida no combo: {special!r}")
        out["special"] = special
    # disabled needs no extra fields

    return out


def normalize_rule(rule: dict[str, Any]) -> dict[str, Any]:
    """Validate and return a canonical normalized rule dictionary."""
    if not isinstance(rule, dict):
        raise ValueError("Regra inválida: esperado objeto JSON.")

    trigger = normalize_key(rule.get("trigger", ""))
    rule_type = str(rule.get("type", "send")).strip().lower()
    if rule_type not in VALID_RULE_TYPES:
        raise ValueError(f"Tipo de regra inválido: {rule_type!r}")

    app_filter = normalize_app_filter(rule.get("appFilter"))
    enabled = bool(rule.get("enabled", True))
    label = _reject_nul(str(rule.get("label") or "").strip()[:80], "Rótulo da regra")
    notes = _reject_nul(str(rule.get("notes") or "").strip()[:240], "Notas da regra")
    rule_id = str(rule.get("id") or _new_id("rule")).strip()

    out: dict[str, Any] = {
        "id": rule_id,
        "trigger": trigger,
        "type": rule_type,
        "enabled": enabled,
        "appFilter": app_filter,
        "label": label,
        "notes": notes,
    }

    if rule_type == "send":
        out["targetKey"] = normalize_key(rule.get("targetKey", ""))
        out["modifiers"] = normalize_modifiers(rule.get("modifiers"))
    elif rule_type == "remap":
        out["targetKey"] = normalize_key(rule.get("targetKey", ""))
    elif rule_type == "text":
        text = _reject_nul(str(rule.get("text", "")), "Texto da regra")
        if not text:
            raise ValueError("Texto da regra não pode estar vazio.")
        if len(text) > 2000:
            raise ValueError("Texto da regra excede 2000 caracteres.")
        out["text"] = text
    elif rule_type == "special":
        special = str(rule.get("special", "")).strip()
        if special not in ALL_SPECIAL_ACTIONS:
            raise ValueError(f"Ação especial desconhecida: {special!r}")
        out["special"] = special
    elif rule_type == "disabled":
        pass
    elif rule_type == "hybrid":
        solo_mode = str(rule.get("soloMode", "hold_key")).strip().lower()
        if solo_mode not in VALID_HYBRID_SOLO_MODES:
            raise ValueError(f"Modo solo da tecla híbrida inválido: {solo_mode!r}")

        raw_combos = rule.get("combos") or []
        if not isinstance(raw_combos, list):
            raise ValueError("Lista de combos da tecla híbrida inválida.")

        if raw_combos and trigger in UNSUPPORTED_COMBO_PREFIX_KEYS:
            raise ValueError(
                f"AutoHotkey v2 não suporta {trigger} como tecla prefixo de combinações ('&')."
            )

        combos: list[dict[str, Any]] = []
        seen_with: set[str] = set()
        for raw_combo in raw_combos:
            c = normalize_combo(raw_combo, trigger)
            if c["withKey"] in seen_with:
                raise ValueError(
                    f"Combo duplicado em {trigger}: {trigger} + {c['withKey']} aparece mais de uma vez."
                )
            seen_with.add(c["withKey"])
            combos.append(c)

        out["soloMode"] = solo_mode
        out["combos"] = combos
        out["passthrough"] = bool(rule.get("passthrough", False))

        if solo_mode in ("hold_key", "tap_and_hold"):
            hold_key = normalize_key(rule.get("holdKey", ""))
            out["holdKey"] = hold_key
        else:
            out["holdKey"] = ""

        if solo_mode in ("tap_send", "tap_and_hold"):
            out["tapTargetKey"] = normalize_key(rule.get("tapTargetKey", ""))
            out["tapModifiers"] = normalize_modifiers(rule.get("tapModifiers"))
        else:
            out["tapTargetKey"] = ""
            out["tapModifiers"] = []

        if solo_mode == "tap_and_hold":
            hold_ms_raw = rule.get("holdMs", 200)
            try:
                hold_ms = int(hold_ms_raw)
            except (TypeError, ValueError) as exc:
                raise ValueError("Tempo de segurar (ms) inválido.") from exc
            if hold_ms < 80 or hold_ms > 2000:
                raise ValueError("Tempo de segurar (ms) deve estar entre 80 e 2000 ms.")
            out["holdMs"] = hold_ms
        else:
            out["holdMs"] = 200

        if solo_mode == "combo_only" and not combos:
            raise ValueError(
                f"Tecla híbrida {trigger} no modo 'Somente combos' precisa de pelo menos um combo."
            )

    return out


def normalize_profile(profile: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(profile, dict):
        raise ValueError("Perfil inválido.")
    pid = str(profile.get("id") or _new_id("prof")).strip()
    name = _reject_nul(str(profile.get("name") or "Perfil Principal").strip()[:60], "Nome do perfil")
    if not name:
        name = "Perfil Principal"
    description = _reject_nul(str(profile.get("description") or "").strip()[:200], "Descrição do perfil")
    raw_rules = profile.get("rules") or []
    if not isinstance(raw_rules, list):
        raise ValueError("Lista de regras do perfil inválida.")

    rules = [normalize_rule(r) for r in raw_rules]

    # Enforce uniqueness of (trigger, appFilter) among enabled/all rules?
    # Allow disabled duplicates only if different id, reject duplicate active (trigger, appFilter).
    seen_active: set[tuple[str, str]] = set()
    for r in rules:
        if r["enabled"]:
            key = (r["trigger"].lower(), r["appFilter"].lower())
            if key in seen_active:
                scope = f" no app {r['appFilter']}" if r["appFilter"] else " (Global)"
                raise ValueError(
                    f"Conflito: já existe outra regra ativa para {r['trigger']}{scope}."
                )
            seen_active.add(key)

    return {
        "id": pid,
        "name": name,
        "description": description,
        "rules": rules,
    }


def default_config(ahk_output_path: str = "") -> dict[str, Any]:
    """Return an empty starter config (clean for open-source users)."""
    return {
        "schemaVersion": SCHEMA_VERSION,
        "updatedAt": utc_now_iso(),
        "activeProfileId": "default",
        "settings": {
            "layout": "abnt2_full",
            "theme": "dark",
            "numLockView": "off",
            "ahkOutputPath": ahk_output_path,
            "startWithWindows": True,
            "trayOpensEditor": True,
        },
        "profiles": [
            {
                "id": "default",
                "name": "Principal",
                "description": "Perfil padrão de remapeamentos",
                "rules": [],
            }
        ],
    }


def normalize_config(raw: dict[str, Any], default_output_path: str = "") -> dict[str, Any]:
    """Validate and normalize a full KeyForge configuration."""
    if not isinstance(raw, dict):
        raise ValueError("Configuração inválida: esperado objeto JSON.")

    raw_profiles = raw.get("profiles")
    if not isinstance(raw_profiles, list) or not raw_profiles:
        raise ValueError("A configuração precisa conter ao menos um perfil.")

    profiles: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    for rp in raw_profiles:
        p = normalize_profile(rp)
        if p["id"] in seen_ids:
            p["id"] = _new_id("prof")
        seen_ids.add(p["id"])
        profiles.append(p)

    active_id = str(raw.get("activeProfileId") or profiles[0]["id"]).strip()
    if active_id not in seen_ids:
        active_id = profiles[0]["id"]

    raw_settings = raw.get("settings") if isinstance(raw.get("settings"), dict) else {}
    layout = str(raw_settings.get("layout", "abnt2_full")).strip()
    if layout not in VALID_LAYOUTS:
        layout = "abnt2_full"

    theme = str(raw_settings.get("theme", "dark")).strip()
    if theme not in VALID_THEMES:
        theme = "dark"

    numlock_view = str(raw_settings.get("numLockView", "off")).strip().lower()
    if numlock_view not in ("off", "on"):
        numlock_view = "off"

    ahk_out = normalize_ahk_output_path(raw_settings.get("ahkOutputPath") or default_output_path)

    return {
        "schemaVersion": SCHEMA_VERSION,
        "updatedAt": utc_now_iso(),
        "activeProfileId": active_id,
        "settings": {
            "layout": layout,
            "theme": theme,
            "numLockView": numlock_view,
            "ahkOutputPath": ahk_out,
            "startWithWindows": bool(raw_settings.get("startWithWindows", True)),
            "trayOpensEditor": bool(raw_settings.get("trayOpensEditor", True)),
        },
        "profiles": profiles,
    }


def get_active_profile(config: dict[str, Any]) -> dict[str, Any]:
    active_id = config.get("activeProfileId")
    for p in config.get("profiles", []):
        if p.get("id") == active_id:
            return p
    return config["profiles"][0]


def analyze_warnings(profile: dict[str, Any]) -> list[dict[str, str]]:
    """Return non-fatal advisory warnings about AHK v2 behavior for a profile."""
    warnings: list[dict[str, str]] = []
    enabled_rules = [r for r in profile.get("rules", []) if r.get("enabled", True)]

    for rule in enabled_rules:
        trigger = rule["trigger"]
        rtype = rule["type"]
        if rtype == "hybrid":
            combos = rule.get("combos", [])
            solo_mode = rule.get("soloMode")
            if combos and solo_mode in ("hold_key", "tap_and_hold"):
                warnings.append(
                    {
                        "ruleId": rule["id"],
                        "level": "warning" if solo_mode == "tap_and_hold" else "info",
                        "message": (
                            f"{trigger}: no AutoHotkey v2, teclas usadas como prefixo de combos ('&') disparam a ação solo ao soltar a tecla "
                            "(comportamento compatível com combos AltTab, porém sem segurar o modificador enquanto pressionada)."
                        ),
                    }
                )
            if rule.get("appFilter") and any(
                c.get("actionType") == "special" and c.get("special") in ALTTAB_ACTIONS
                for c in combos
            ):
                warnings.append(
                    {
                        "ruleId": rule["id"],
                        "level": "info",
                        "message": (
                            f"{trigger}: ações AltTab em combinação com filtro de aplicativo ({rule['appFilter']}) "
                            "só ativam quando aquele aplicativo está em foco."
                        ),
                    }
                )
        if rtype == "special" and rule.get("special") in ALTTAB_ACTIONS:
            warnings.append(
                {
                    "ruleId": rule["id"],
                    "level": "info",
                    "message": (
                        f"{trigger}: {rule['special']} funciona melhor dentro de uma Tecla Híbrida (ex.: Tecla Base + {trigger}), "
                        "pois manter a tecla base segurada mantém a janela do Alt+Tab aberta."
                    ),
                }
            )

    return warnings


def clone_config(config: dict[str, Any]) -> dict[str, Any]:
    return copy.deepcopy(config)
