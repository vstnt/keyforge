/* KeyForge Studio Frontend Application */

(() => {
  "use strict";

  const TOKEN = document.querySelector('meta[name="keyforge-token"]')?.getAttribute("content") || "";

  const state = {
    config: null,
    configPath: "",
    status: null,
    warnings: [],
    catalog: { specialActions: {}, altTabActions: {}, keyLabels: {}, modifierLabels: {} },
    selectedKey: null,
    selectedRuleId: null,
    dirty: false,
    hoveredHybridPartners: new Set(),
    draftCombos: [],
  };

  // --- API Helpers ---
  async function apiGet(path) {
    const res = await fetch(path, { cache: "no-store" });
    const data = await res.json();
    if (!res.ok) throw new Error(data.error || `Erro HTTP ${res.status}`);
    return data;
  }

  async function apiPost(path, body = {}) {
    const res = await fetch(path, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "X-KeyForge-Token": TOKEN,
      },
      body: JSON.stringify(body),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.error || `Erro HTTP ${res.status}`);
    return data;
  }

  // --- Toast notifications ---
  function toast(message, type = "info") {
    const container = document.getElementById("toastContainer");
    const el = document.createElement("div");
    el.className = `toast ${type}`;
    el.textContent = message;
    container.appendChild(el);
    setTimeout(() => {
      el.style.opacity = "0";
      el.style.transform = "translateY(8px)";
      el.style.transition = "all 0.2s ease";
      setTimeout(() => el.remove(), 220);
    }, 3400);
  }

  // --- Profile & Rule Lookups ---
  function activeProfile() {
    if (!state.config) return null;
    return state.config.profiles.find((p) => p.id === state.config.activeProfileId) || state.config.profiles[0];
  }

  function rulesForKey(keyCode) {
    const prof = activeProfile();
    if (!prof) return [];
    const low = keyCode.toLowerCase();
    return prof.rules.filter((r) => r.trigger.toLowerCase() === low);
  }

  function primaryRuleForKey(keyCode) {
    const matches = rulesForKey(keyCode);
    if (!matches.length) return null;
    return matches.find((r) => r.enabled && !r.appFilter) || matches.find((r) => r.enabled) || matches[0];
  }

  function keyLabel(code) {
    if (!code) return "";
    return state.catalog.keyLabels?.[code] || (code.length === 1 ? code.toUpperCase() : code);
  }

  function formatShortcutShort(targetKey, mods = []) {
    const m = (mods || []).map((x) => state.catalog.modifierLabels?.[x] || x);
    m.push(keyLabel(targetKey));
    return m.join("+");
  }

  const COMPACT_KEY_BADGES = {
    Backspace: "Bksp",
    Delete: "Del",
    Insert: "Ins",
    Escape: "Esc",
    Space: "Space",
    Enter: "Ent",
    "Shift+Enter": "⇧Ent",
    LAlt: "Alt",
    RAlt: "AltGr",
    LControl: "Ctrl",
    RControl: "Ctrl",
    LShift: "Shift",
    RShift: "Shift",
    LWin: "Win",
    RWin: "Win",
  };

  function compactKeyText(code) {
    if (!code) return "";
    if (COMPACT_KEY_BADGES[code]) return COMPACT_KEY_BADGES[code];
    return code.length === 1 ? code.toUpperCase() : code;
  }

  function compactShortcutBadge(targetKey, mods = []) {
    const modShort = { ctrl: "^", alt: "!", shift: "⇧", win: "⊞" };
    if (mods && mods.length === 1 && targetKey.length === 1) {
      const m = state.catalog.modifierLabels?.[mods[0]] || mods[0];
      return `${m}+${targetKey.toUpperCase()}`;
    }
    const prefix = (mods || []).map((x) => modShort[x] || x).join("");
    return prefix + compactKeyText(targetKey);
  }

  function shortBadgeForRule(rule) {
    if (!rule) return "";
    if (rule.label) {
      const compactLabel = COMPACT_KEY_BADGES[rule.label] || rule.label;
      if (rule.type === "hybrid" && rule.combos?.length) {
        return `${compactLabel}⚡${rule.combos.length}`;
      }
      return compactLabel;
    }
    switch (rule.type) {
      case "send":
        return compactShortcutBadge(rule.targetKey, rule.modifiers);
      case "remap":
        return `→${compactKeyText(rule.targetKey)}`;
      case "text":
        return `"${rule.text.slice(0, 7)}${rule.text.length > 7 ? "…" : ""}"`;
      case "special":
        return rule.special;
      case "disabled":
        return "OFF";
      case "hybrid": {
        const count = rule.combos?.length || 0;
        const solo =
          rule.soloMode === "hold_key"
            ? compactKeyText(rule.holdKey)
            : rule.soloMode === "tap_send"
            ? compactShortcutBadge(rule.tapTargetKey, rule.tapModifiers)
            : rule.soloMode === "tap_and_hold"
            ? `${compactKeyText(rule.tapTargetKey)}/${compactKeyText(rule.holdKey)}`
            : "Combo";
        return count > 0 ? `${solo}·${count}` : solo;
      }
      default:
        return rule.type;
    }
  }

  function fullDescriptionForRule(rule) {
    switch (rule.type) {
      case "send":
        return formatShortcutShort(rule.targetKey, rule.modifiers);
      case "remap":
        return `Remap nativo → ${keyLabel(rule.targetKey)}`;
      case "text":
        return `Texto: "${rule.text.slice(0, 36)}${rule.text.length > 36 ? "…" : ""}"`;
      case "special":
        return state.catalog.specialActions?.[rule.special] || rule.special;
      case "disabled":
        return "Tecla desativada";
      case "hybrid": {
        const soloDesc =
          rule.soloMode === "hold_key"
            ? `Segurar ${keyLabel(rule.holdKey)}`
            : rule.soloMode === "tap_send"
            ? `Toque → ${formatShortcutShort(rule.tapTargetKey, rule.tapModifiers)}`
            : rule.soloMode === "tap_and_hold"
            ? `Toque → ${formatShortcutShort(rule.tapTargetKey, rule.tapModifiers)} | Segurar → ${keyLabel(rule.holdKey)}`
            : rule.passthrough
            ? "Combos (mantém tecla)"
            : "Somente combos";
        const combosDesc = (rule.combos || [])
          .map((c) => {
            const act =
              c.actionType === "special"
                ? c.special
                : c.actionType === "send"
                ? formatShortcutShort(c.targetKey, c.modifiers)
                : c.actionType === "text"
                ? `"${c.text.slice(0, 12)}"`
                : "Desativar";
            return `+${keyLabel(c.withKey)}→${act}`;
          })
          .join(", ");
        return combosDesc ? `${soloDesc} · ${combosDesc}` : soloDesc;
      }
      default:
        return "";
    }
  }

  function setDirty(flag) {
    state.dirty = !!flag;
    document.getElementById("dirtyDot").classList.toggle("hidden", !state.dirty);
    document.getElementById("btnDiscard").classList.toggle("hidden", !state.dirty);
  }

  // --- Persist config with automatic rollback on API failure ---
  async function persistConfig({ markDirty = true } = {}) {
    const res = await apiPost("/api/config", { config: state.config });
    state.config = res.config;
    state.warnings = res.warnings || [];
    if (typeof res.hasPendingChanges === "boolean") {
      setDirty(res.hasPendingChanges);
    } else if (markDirty) {
      setDirty(true);
    }
    renderAll();
  }

  async function mutateAndPersist(mutator, { markDirty = true, onSuccess = null } = {}) {
    const snapshot = JSON.parse(JSON.stringify(state.config));
    try {
      mutator(state.config);
      await persistConfig({ markDirty });
      if (onSuccess) onSuccess();
      return true;
    } catch (err) {
      state.config = snapshot;
      renderAll();
      toast(err.message, "error");
      return false;
    }
  }

  function restoreSelectedPartners() {
    const activeCard = document.querySelector("#ruleTypeGrid .type-card.active");
    if (state.selectedKey && activeCard && activeCard.dataset.type === "hybrid") {
      highlightPartners(state.draftCombos.map((c) => c.withKey).filter(Boolean));
      return;
    }
    const selRule = getSelectedRule();
    if (selRule && selRule.type === "hybrid") {
      highlightPartners((selRule.combos || []).map((c) => c.withKey));
    } else {
      highlightPartners([]);
    }
  }

  // --- Keyboard Rendering ---
  function createKeycapElement(keyCode, legend, sub, w, isMod, altStateCode = null) {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "keycap";
    btn.style.setProperty("--w", w);
    btn.dataset.key = keyCode;
    if (isMod) btn.classList.add("key-mod");

    const rule = primaryRuleForKey(keyCode);
    if (rule) {
      btn.classList.add(`mapped-${rule.type}`);
      if (!rule.enabled) btn.classList.add("rule-inactive");
    }

    if (state.selectedKey && state.selectedKey.toLowerCase() === keyCode.toLowerCase()) {
      btn.classList.add("selected");
    }

    if (state.hoveredHybridPartners.has(keyCode.toLowerCase())) {
      btn.classList.add("combo-partner");
    }

    const top = document.createElement("div");
    top.className = "keycap-top";

    const legSpan = document.createElement("span");
    legSpan.className = "keycap-legend";
    legSpan.textContent = legend;
    top.appendChild(legSpan);

    // Check if opposite NumLock state has a rule
    if (altStateCode && altStateCode !== keyCode && primaryRuleForKey(altStateCode)) {
      const dot = document.createElement("span");
      dot.className = "alt-state-dot";
      dot.title = `Possui regra no outro estado do NumLock (${altStateCode})`;
      top.appendChild(dot);
    } else if (sub) {
      const subSpan = document.createElement("span");
      subSpan.className = "keycap-sub";
      subSpan.textContent = sub;
      top.appendChild(subSpan);
    }

    btn.appendChild(top);

    if (rule) {
      const badge = document.createElement("span");
      badge.className = "keycap-badge";
      badge.textContent = shortBadgeForRule(rule);
      btn.appendChild(badge);
      btn.title = `${keyCode}: ${fullDescriptionForRule(rule)}`;
    } else {
      btn.title = `${keyCode} (${keyLabel(keyCode)}) — clique para mapear`;
    }

    btn.addEventListener("click", () => selectKey(keyCode));

    if (rule && rule.type === "hybrid" && rule.combos?.length) {
      btn.addEventListener("mouseenter", () => {
        highlightPartners(rule.combos.map((c) => c.withKey));
      });
      btn.addEventListener("mouseleave", () => {
        restoreSelectedPartners();
      });
    }

    return btn;
  }

  function highlightPartners(keys) {
    state.hoveredHybridPartners = new Set((keys || []).map((k) => k.toLowerCase()));
    document.querySelectorAll(".keycap").forEach((el) => {
      const k = (el.dataset.key || "").toLowerCase();
      el.classList.toggle("combo-partner", state.hoveredHybridPartners.has(k));
    });
  }

  function renderKeyboard() {
    const container = document.getElementById("keyboardContainer");
    container.innerHTML = "";

    const layoutId = state.config.settings.layout || "abnt2_full";
    const numLock = state.config.settings.numLockView || "off";
    const def = window.KEYFORGE_LAYOUTS[layoutId] || window.KEYFORGE_LAYOUTS.abnt2_full;

    container.classList.toggle("numpad-focus-mode", layoutId === "numpad_focus");
    container.classList.toggle("layout-compact", layoutId === "compact_75");

    const visibleKeys = new Set();

    // Main block
    if (def.main) {
      const block = document.createElement("div");
      block.className = "kb-block";
      def.main.forEach((row, rIdx) => {
        const rowEl = document.createElement("div");
        rowEl.className = "kb-row" + (rIdx === 1 ? " kb-row-gap-top" : "");
        row.forEach((item) => {
          if (item.spacer) {
            const sp = document.createElement("div");
            sp.className = "kb-spacer";
            sp.style.width = `calc(var(--u) * ${item.w} + var(--gap) * (${item.w} - 1))`;
            rowEl.appendChild(sp);
          } else {
            visibleKeys.add(item.code.toLowerCase());
            rowEl.appendChild(createKeycapElement(item.code, item.label, item.sub || "", item.w, !!item.mod));
          }
        });
        block.appendChild(rowEl);
      });
      container.appendChild(block);
    }

    // Nav cluster
    if (def.nav) {
      const block = document.createElement("div");
      block.className = "kb-block";
      def.nav.forEach((row, rIdx) => {
        const rowEl = document.createElement("div");
        rowEl.className = "kb-row" + (rIdx === 1 ? " kb-row-gap-top" : "");
        row.forEach((item) => {
          if (item.spacer) {
            const sp = document.createElement("div");
            sp.className = "kb-spacer";
            sp.style.width = `calc(var(--u) * ${item.w} + var(--gap) * (${item.w} - 1))`;
            rowEl.appendChild(sp);
          } else {
            visibleKeys.add(item.code.toLowerCase());
            rowEl.appendChild(createKeycapElement(item.code, item.label, "", item.w, !!item.mod));
          }
        });
        block.appendChild(rowEl);
      });
      container.appendChild(block);
    }

    // Numpad Grid
    if (def.numpad) {
      const grid = document.createElement("div");
      grid.className = "numpad-grid";
      def.numpad.forEach((nk) => {
        const code = numLock === "off" ? nk.off : nk.on;
        const altCode = numLock === "off" ? nk.on : nk.off;
        const label = numLock === "off" ? nk.labelOff : nk.labelOn;
        const sub = numLock === "off" ? nk.subOff || "" : "";
        visibleKeys.add(code.toLowerCase());
        const el = createKeycapElement(code, label, sub, 1, !!nk.mod, altCode);
        if (nk.colSpan) el.style.gridColumn = `span ${nk.colSpan}`;
        if (nk.rowSpan) el.style.gridRow = `span ${nk.rowSpan}`;
        grid.appendChild(el);
      });
      container.appendChild(grid);
    }

    // Focus Extras strip
    if (def.extras) {
      const block = document.createElement("div");
      block.className = "kb-block";
      def.extras.forEach((row) => {
        const rowEl = document.createElement("div");
        rowEl.className = "kb-row";
        row.forEach((item) => {
          visibleKeys.add(item.code.toLowerCase());
          rowEl.appendChild(createKeycapElement(item.code, item.label, "", item.w, !!item.mod));
        });
        block.appendChild(rowEl);
      });
      container.appendChild(block);
    }

    // Off-layout mapped keys tray
    const prof = activeProfile();
    const offTray = document.getElementById("offLayoutTray");
    const offKeysEl = document.getElementById("offLayoutKeys");
    offKeysEl.innerHTML = "";
    const offRules = (prof?.rules || []).filter((r) => !visibleKeys.has(r.trigger.toLowerCase()));
    if (offRules.length) {
      offTray.classList.remove("hidden");
      offRules.forEach((r) => {
        const chip = document.createElement("button");
        chip.type = "button";
        chip.className = "off-key-chip";
        const tag = document.createElement("span");
        tag.className = "kbd-tag";
        tag.textContent = r.trigger;
        const desc = document.createElement("span");
        desc.textContent = shortBadgeForRule(r);
        chip.append(tag, desc);
        chip.addEventListener("click", () => selectKey(r.trigger, r.id));
        offKeysEl.appendChild(chip);
      });
    } else {
      offTray.classList.add("hidden");
    }

    // Highlight partners of selected hybrid (respecting unsaved draftCombos)
    if (state.selectedKey) {
      restoreSelectedPartners();
    }
  }

  // --- Rules List Rendering ---
  function renderRulesList() {
    const prof = activeProfile();
    const rules = prof?.rules || [];
    const q = (document.getElementById("rulesSearch").value || "").trim().toLowerCase();

    document.getElementById("rulesCountBadge").textContent = String(rules.length);

    const listEl = document.getElementById("rulesList");
    listEl.innerHTML = "";

    const filtered = rules.filter((r) => {
      if (!q) return true;
      const hay = `${r.trigger} ${keyLabel(r.trigger)} ${r.label} ${r.appFilter} ${fullDescriptionForRule(r)}`.toLowerCase();
      return hay.includes(q);
    });

    if (!filtered.length) {
      const empty = document.createElement("div");
      empty.className = "rules-empty-row";
      empty.textContent = rules.length
        ? "Nenhuma regra corresponde ao filtro."
        : "Nenhuma regra cadastrada neste perfil ainda. Clique numa tecla acima para começar!";
      listEl.appendChild(empty);
      return;
    }

    const typeNames = {
      send: "Atalho",
      hybrid: "Híbrida",
      remap: "Remap",
      text: "Texto",
      special: "Especial",
      disabled: "Off",
    };

    filtered.forEach((r) => {
      const row = document.createElement("div");
      row.className = "rule-row";
      if (!r.enabled) row.classList.add("disabled-row");
      if (state.selectedRuleId === r.id) row.classList.add("active-row");

      const col1 = document.createElement("div");
      col1.className = "rule-trigger-col";
      const kbd = document.createElement("span");
      kbd.className = "kbd-tag";
      kbd.textContent = r.trigger;
      col1.appendChild(kbd);

      const col2 = document.createElement("div");
      col2.className = "rule-summary-col";
      const pill = document.createElement("span");
      pill.className = `type-pill ${r.type}`;
      pill.textContent = typeNames[r.type] || r.type;
      const text = document.createElement("span");
      text.textContent = fullDescriptionForRule(r);
      col2.append(pill, text);
      if (r.appFilter) {
        const app = document.createElement("span");
        app.className = "app-pill";
        app.textContent = r.appFilter;
        col2.appendChild(app);
      }

      const col3 = document.createElement("div");
      const toggleBtn = document.createElement("button");
      toggleBtn.type = "button";
      toggleBtn.className = "btn btn-ghost btn-xs";
      toggleBtn.textContent = r.enabled ? "Ativa" : "Inativa";
      toggleBtn.addEventListener("click", async (ev) => {
        ev.stopPropagation();
        const targetId = r.id;
        const nextEnabled = !r.enabled;
        const ok = await mutateAndPersist((cfg) => {
          const p = cfg.profiles.find((x) => x.id === cfg.activeProfileId) || cfg.profiles[0];
          const found = p.rules.find((x) => x.id === targetId);
          if (found) found.enabled = nextEnabled;
        });
        if (ok && state.selectedRuleId === targetId) {
          document.getElementById("fieldEnabled").checked = nextEnabled;
        }
      });
      col3.appendChild(toggleBtn);

      row.append(col1, col2, col3);
      row.addEventListener("click", () => selectKey(r.trigger, r.id));
      listEl.appendChild(row);
    });
  }

  function renderWarnings() {
    const box = document.getElementById("warningsBox");
    box.innerHTML = "";
    // Show only real warnings on the main stage; keep info notes unobtrusively inside the rule inspector
    const urgent = state.warnings.filter((w) => w.level === "warning");
    if (!urgent.length) {
      box.classList.add("hidden");
    } else {
      box.classList.remove("hidden");
      urgent.forEach((w) => {
        const div = document.createElement("div");
        div.textContent = `⚠ ${w.message}`;
        box.appendChild(div);
      });
    }

    const hintsBox = document.getElementById("inspRuleHints");
    if (hintsBox) {
      hintsBox.innerHTML = "";
      const ruleHints = state.selectedRuleId
        ? state.warnings.filter((w) => w.ruleId === state.selectedRuleId)
        : [];
      if (!ruleHints.length) {
        hintsBox.classList.add("hidden");
      } else {
        hintsBox.classList.remove("hidden");
        ruleHints.forEach((w) => {
          const div = document.createElement("div");
          div.textContent = `ℹ ${w.message}`;
          hintsBox.appendChild(div);
        });
      }
    }
  }

  function renderStatusOnly() {
    const st = state.status;
    const pill = document.getElementById("ahkStatusPill");
    const text = document.getElementById("ahkStatusText");
    const pauseBtn = document.getElementById("btnTogglePause");
    const legacyBanner = document.getElementById("legacyBanner");

    pill.className = "status-pill";
    if (!st) {
      text.textContent = "Verificando...";
      pauseBtn.disabled = true;
    } else if (!st.ahkInstalled) {
      pill.classList.add("status-stopped");
      text.textContent = "AHK v2 não instalado";
      pauseBtn.disabled = true;
    } else if (!st.running) {
      pill.classList.add("status-stopped");
      text.textContent = "Parado";
      pauseBtn.disabled = !st.scriptExists;
      pauseBtn.textContent = "▶ Iniciar";
    } else if (st.paused) {
      pill.classList.add("status-paused");
      text.textContent = "Pausado";
      pauseBtn.disabled = false;
      pauseBtn.textContent = "Retomar";
    } else {
      pill.classList.add("status-active");
      text.textContent = st.ipcSupported ? "Ativo (AHK v2)" : "Ativo (script antigo)";
      pauseBtn.disabled = !st.ipcSupported;
      pauseBtn.textContent = "Pausar";
    }

    legacyBanner.classList.toggle("hidden", !(st && st.legacyStartupCopyExists));
  }

  function renderTopbar() {
    // Profiles select
    const sel = document.getElementById("profileSelect");
    sel.innerHTML = "";
    state.config.profiles.forEach((p) => {
      const opt = document.createElement("option");
      opt.value = p.id;
      opt.textContent = `${p.name} (${p.rules.length})`;
      if (p.id === state.config.activeProfileId) opt.selected = true;
      sel.appendChild(opt);
    });

    // Layout & NumLock active buttons
    const layout = state.config.settings.layout || "abnt2_full";
    document.querySelectorAll("#layoutSwitcher .seg-btn").forEach((b) => {
      b.classList.toggle("active", b.dataset.layout === layout);
    });
    const numLock = state.config.settings.numLockView || "off";
    document.querySelectorAll("#numLockSwitcher .seg-btn").forEach((b) => {
      b.classList.toggle("active", b.dataset.numlock === numLock);
    });

    // Theme
    const theme = state.config.settings.theme || "dark";
    document.documentElement.setAttribute("data-theme", theme);
    document.getElementById("btnThemeToggle").textContent = theme === "dark" ? "☀" : "☾";

    renderStatusOnly();
  }

  function renderKeyRulesBar() {
    const bar = document.getElementById("keyRulesBar");
    const tabs = document.getElementById("keyRulesTabs");
    if (!state.selectedKey) {
      bar.classList.add("hidden");
      return;
    }
    const matches = rulesForKey(state.selectedKey);
    if (!matches.length) {
      bar.classList.add("hidden");
      return;
    }
    bar.classList.remove("hidden");
    tabs.innerHTML = "";
    matches.forEach((r) => {
      const t = document.createElement("button");
      t.type = "button";
      t.className = "key-rule-tab" + (r.id === state.selectedRuleId ? " active" : "");
      t.textContent = r.appFilter ? r.appFilter : "Global";
      if (!r.enabled) t.textContent += " (off)";
      t.addEventListener("click", () => selectKey(state.selectedKey, r.id));
      tabs.appendChild(t);
    });
  }

  function renderAll() {
    if (!state.config) return;
    renderTopbar();
    renderKeyboard();
    renderRulesList();
    renderWarnings();
    if (state.selectedKey) {
      renderKeyRulesBar();
    }
  }

  // --- Inspector Logic ---
  function getSelectedRule() {
    const prof = activeProfile();
    if (!prof || !state.selectedKey || !state.selectedRuleId) return null;
    return prof.rules.find((r) => r.id === state.selectedRuleId) || null;
  }

  function setModButtons(containerId, mods = []) {
    const set = new Set(mods || []);
    document.querySelectorAll(`#${containerId} .mod-btn`).forEach((b) => {
      b.classList.toggle("active", set.has(b.dataset.mod));
    });
  }

  function getModButtons(containerId) {
    return Array.from(document.querySelectorAll(`#${containerId} .mod-btn.active`)).map((b) => b.dataset.mod);
  }

  function setActiveRuleType(type) {
    document.querySelectorAll("#ruleTypeGrid .type-card").forEach((c) => {
      c.classList.toggle("active", c.dataset.type === type);
    });
    const map = {
      send: "secSend",
      remap: "secRemap",
      text: "secText",
      special: "secSpecial",
      disabled: "secDisabled",
      hybrid: "secHybrid",
    };
    Object.entries(map).forEach(([t, id]) => {
      document.getElementById(id).classList.toggle("hidden", t !== type);
    });
  }

  function updateHybridSoloVisibility() {
    const mode = document.getElementById("hybridSoloMode").value;
    document.getElementById("hybridHoldWrap").classList.toggle("hidden", !(mode === "hold_key" || mode === "tap_and_hold"));
    document.getElementById("hybridTapWrap").classList.toggle("hidden", !(mode === "tap_send" || mode === "tap_and_hold"));
    document.getElementById("hybridHoldMsWrap").classList.toggle("hidden", mode !== "tap_and_hold");
    document.getElementById("hybridPassthroughWrap").classList.toggle("hidden", mode !== "combo_only");
  }

  function renderHybridCombos() {
    const list = document.getElementById("hybridCombosList");
    list.innerHTML = "";

    if (!state.draftCombos.length) {
      const p = document.createElement("div");
      p.className = "field-hint";
      p.textContent = "Nenhum combo ainda. Clique em '+ Combo' (ex.: + NumpadLeft → AltTab).";
      list.appendChild(p);
      highlightPartners([]);
      return;
    }

    state.draftCombos.forEach((combo, idx) => {
      const card = document.createElement("div");
      card.className = "combo-card";

      const top = document.createElement("div");
      top.className = "combo-card-top";
      const pref = document.createElement("span");
      pref.className = "combo-prefix-tag";
      pref.textContent = `${state.selectedKey} +`;
      const rmBtn = document.createElement("button");
      rmBtn.type = "button";
      rmBtn.className = "btn btn-danger-ghost btn-xs";
      rmBtn.textContent = "✕";
      rmBtn.title = "Remover combo";
      rmBtn.addEventListener("click", () => {
        state.draftCombos.splice(idx, 1);
        renderHybridCombos();
      });
      top.append(pref, rmBtn);

      // With key row
      const withRow = document.createElement("div");
      withRow.className = "input-with-btn";
      const withInput = document.createElement("input");
      withInput.type = "text";
      withInput.className = "input";
      withInput.setAttribute("list", "ahkKeysList");
      withInput.placeholder = "Tecla parceira (ex.: NumpadLeft)";
      withInput.value = combo.withKey || "";
      withInput.addEventListener("input", () => {
        combo.withKey = withInput.value.trim();
        highlightPartners(state.draftCombos.map((c) => c.withKey).filter(Boolean));
      });
      const capBtn = document.createElement("button");
      capBtn.type = "button";
      capBtn.className = "btn btn-ghost btn-sm";
      capBtn.textContent = "⌨";
      capBtn.title = "Capturar tecla parceira";
      capBtn.addEventListener("click", async () => {
        const captured = await runKeyCapture();
        if (captured) {
          combo.withKey = captured;
          withInput.value = captured;
          highlightPartners(state.draftCombos.map((c) => c.withKey).filter(Boolean));
        }
      });
      withRow.append(withInput, capBtn);

      // Action type selector
      const actSel = document.createElement("select");
      actSel.className = "input";
      [
        ["special", "Ação especial (AltTab, Mídia, Sistema)"],
        ["send", "Enviar atalho / tecla"],
        ["text", "Enviar texto literal"],
        ["disabled", "Bloquear combinação"],
      ].forEach(([val, lbl]) => {
        const o = document.createElement("option");
        o.value = val;
        o.textContent = lbl;
        if (combo.actionType === val) o.selected = true;
        actSel.appendChild(o);
      });
      actSel.addEventListener("change", () => {
        combo.actionType = actSel.value;
        if (combo.actionType === "special" && !combo.special) combo.special = "AltTab";
        if (combo.actionType === "send" && !combo.modifiers) combo.modifiers = [];
        renderHybridCombos();
      });

      card.append(top, withRow, actSel);

      // Action detail controls
      if (combo.actionType === "special") {
        const spSel = document.createElement("select");
        spSel.className = "input";
        Object.entries(state.catalog.specialActions || {}).forEach(([k, v]) => {
          const o = document.createElement("option");
          o.value = k;
          o.textContent = `${k} — ${v}`;
          if (combo.special === k) o.selected = true;
          spSel.appendChild(o);
        });
        spSel.addEventListener("change", () => {
          combo.special = spSel.value;
        });
        card.appendChild(spSel);
      } else if (combo.actionType === "send") {
        const modsRow = document.createElement("div");
        modsRow.className = "mod-row";
        const activeMods = new Set(combo.modifiers || []);
        ["ctrl", "alt", "shift", "win"].forEach((m) => {
          const mb = document.createElement("button");
          mb.type = "button";
          mb.className = "mod-btn" + (activeMods.has(m) ? " active" : "");
          mb.textContent = state.catalog.modifierLabels?.[m] || m;
          mb.addEventListener("click", () => {
            if (activeMods.has(m)) activeMods.delete(m);
            else activeMods.add(m);
            combo.modifiers = Array.from(activeMods);
            mb.classList.toggle("active");
          });
          modsRow.appendChild(mb);
        });
        const tRow = document.createElement("div");
        tRow.className = "input-with-btn";
        const tInp = document.createElement("input");
        tInp.type = "text";
        tInp.className = "input";
        tInp.setAttribute("list", "ahkKeysList");
        tInp.placeholder = "Tecla destino (ex.: Tab, c, Left)";
        tInp.value = combo.targetKey || "";
        tInp.addEventListener("input", () => {
          combo.targetKey = tInp.value.trim();
        });
        const tCap = document.createElement("button");
        tCap.type = "button";
        tCap.className = "btn btn-ghost btn-sm";
        tCap.textContent = "⌨";
        tCap.addEventListener("click", async () => {
          const cKey = await runKeyCapture();
          if (cKey) {
            combo.targetKey = cKey;
            tInp.value = cKey;
          }
        });
        tRow.append(tInp, tCap);
        card.append(modsRow, tRow);
      } else if (combo.actionType === "text") {
        const txt = document.createElement("input");
        txt.type = "text";
        txt.className = "input";
        txt.placeholder = "Texto a digitar";
        txt.value = combo.text || "";
        txt.addEventListener("input", () => {
          combo.text = txt.value;
        });
        card.appendChild(txt);
      }

      list.appendChild(card);
    });

    highlightPartners(state.draftCombos.map((c) => c.withKey).filter(Boolean));
  }

  function selectKey(keyCode, ruleId = null, { createNew = false } = {}) {
    state.selectedKey = keyCode;
    const rule = createNew
      ? null
      : ruleId
      ? activeProfile()?.rules.find((r) => r.id === ruleId) || null
      : primaryRuleForKey(keyCode);
    state.selectedRuleId = rule ? rule.id : null;

    document.getElementById("inspectorEmpty").classList.add("hidden");
    document.getElementById("ruleForm").classList.remove("hidden");

    document.getElementById("inspKeyCode").textContent = keyCode;
    document.getElementById("inspKeyLabel").textContent = keyLabel(keyCode);
    document.getElementById("btnDeleteRule").classList.toggle("hidden", !rule);
    renderKeyRulesBar();

    // Populate form
    document.getElementById("fieldEnabled").checked = rule ? !!rule.enabled : true;
    document.getElementById("fieldLabel").value = rule?.label || "";
    document.getElementById("fieldAppFilter").value = rule?.appFilter || "";
    document.getElementById("fieldNotes").value = rule?.notes || "";

    const type = rule?.type || "send";
    setActiveRuleType(type);

    // Send defaults
    setModButtons("sendMods", rule?.type === "send" ? rule.modifiers : []);
    document.getElementById("sendTargetKey").value = rule?.type === "send" ? rule.targetKey || "" : "";

    // Remap defaults
    document.getElementById("remapTargetKey").value = rule?.type === "remap" ? rule.targetKey || "" : "";

    // Text defaults
    document.getElementById("textPayload").value = rule?.type === "text" ? rule.text || "" : "";

    // Special defaults
    document.getElementById("specialAction").value =
      rule?.type === "special" ? rule.special : "Media_Play_Pause";

    // Hybrid defaults
    document.getElementById("hybridSoloMode").value = rule?.type === "hybrid" ? rule.soloMode : "hold_key";
    document.getElementById("hybridHoldKey").value = rule?.type === "hybrid" ? rule.holdKey || "LAlt" : "LAlt";
    setModButtons("hybridTapMods", rule?.type === "hybrid" ? rule.tapModifiers : []);
    document.getElementById("hybridTapKey").value = rule?.type === "hybrid" ? rule.tapTargetKey || "" : "";
    document.getElementById("hybridHoldMs").value = rule?.type === "hybrid" ? rule.holdMs || 200 : 200;
    document.getElementById("hybridPassthrough").checked = rule?.type === "hybrid" ? !!rule.passthrough : false;
    state.draftCombos = rule?.type === "hybrid" ? JSON.parse(JSON.stringify(rule.combos || [])) : [];

    updateHybridSoloVisibility();
    renderHybridCombos();
    renderKeyboard();
    renderRulesList();
    renderWarnings();
  }

  function clearSelection() {
    state.selectedKey = null;
    state.selectedRuleId = null;
    state.draftCombos = [];
    highlightPartners([]);
    document.getElementById("ruleForm").classList.add("hidden");
    document.getElementById("inspectorEmpty").classList.remove("hidden");
    renderKeyboard();
    renderRulesList();
  }

  function buildRuleFromForm() {
    const activeCard = document.querySelector("#ruleTypeGrid .type-card.active");
    const type = activeCard ? activeCard.dataset.type : "send";

    const rule = {
      id: state.selectedRuleId || `rule_${Date.now().toString(36)}`,
      trigger: state.selectedKey,
      type,
      enabled: document.getElementById("fieldEnabled").checked,
      label: document.getElementById("fieldLabel").value.trim(),
      appFilter: document.getElementById("fieldAppFilter").value.trim(),
      notes: document.getElementById("fieldNotes").value.trim(),
    };

    if (type === "send") {
      rule.targetKey = document.getElementById("sendTargetKey").value.trim();
      rule.modifiers = getModButtons("sendMods");
    } else if (type === "remap") {
      rule.targetKey = document.getElementById("remapTargetKey").value.trim();
    } else if (type === "text") {
      rule.text = document.getElementById("textPayload").value;
    } else if (type === "special") {
      rule.special = document.getElementById("specialAction").value;
    } else if (type === "hybrid") {
      rule.soloMode = document.getElementById("hybridSoloMode").value;
      rule.holdKey = document.getElementById("hybridHoldKey").value.trim();
      rule.tapTargetKey = document.getElementById("hybridTapKey").value.trim();
      rule.tapModifiers = getModButtons("hybridTapMods");
      rule.holdMs = Number(document.getElementById("hybridHoldMs").value) || 200;
      rule.passthrough = document.getElementById("hybridPassthrough").checked;
      rule.combos = state.draftCombos;
    }

    return rule;
  }

  // --- Physical Key Capture ---
  async function runKeyCapture() {
    const overlay = document.getElementById("captureOverlay");
    overlay.classList.remove("hidden");
    try {
      const res = await apiPost("/api/capture-key", { timeout: 10 });
      if (res.captured && res.key) {
        toast(`Tecla capturada: ${res.key}`, "success");
        return res.key;
      }
      if (res.reason === "timeout") {
        toast("Tempo esgotado sem tecla pressionada.", "warning");
      } else {
        toast(`Tecla não reconhecida (${res.rawKey || res.sc || "?"}).`, "warning");
      }
      return null;
    } catch (err) {
      toast(err.message, "error");
      return null;
    } finally {
      overlay.classList.add("hidden");
    }
  }

  // --- Modals ---
  function openModal(id) {
    document.getElementById(id).classList.remove("hidden");
  }
  function closeModal(id) {
    document.getElementById(id).classList.add("hidden");
  }

  function renderProfilesManager() {
    const list = document.getElementById("profilesManagerList");
    list.innerHTML = "";
    state.config.profiles.forEach((p) => {
      const row = document.createElement("div");
      row.className = "profile-item" + (p.id === state.config.activeProfileId ? " is-active" : "");

      const left = document.createElement("div");
      const title = document.createElement("div");
      title.style.fontWeight = "700";
      title.textContent = p.name;
      const sub = document.createElement("div");
      sub.className = "modal-sub";
      sub.textContent = `${p.rules.length} regra(s)`;
      left.append(title, sub);

      const actions = document.createElement("div");
      actions.className = "button-row-wrap";

      if (p.id !== state.config.activeProfileId) {
        const useBtn = document.createElement("button");
        useBtn.className = "btn btn-accent-soft btn-xs";
        useBtn.textContent = "Ativar";
        useBtn.addEventListener("click", async () => {
          const ok = await mutateAndPersist((cfg) => {
            cfg.activeProfileId = p.id;
          });
          if (ok) {
            clearSelection();
            renderProfilesManager();
          }
        });
        actions.appendChild(useBtn);
      }

      const dupBtn = document.createElement("button");
      dupBtn.className = "btn btn-ghost btn-xs";
      dupBtn.textContent = "Duplicar";
      dupBtn.addEventListener("click", async () => {
        const ok = await mutateAndPersist(
          (cfg) => {
            const copy = JSON.parse(JSON.stringify(p));
            copy.id = `prof_${Date.now().toString(36)}`;
            copy.name = `${p.name} (cópia)`;
            cfg.profiles.push(copy);
          },
          { markDirty: false }
        );
        if (ok) {
          renderProfilesManager();
          toast("Perfil duplicado.", "success");
        }
      });
      actions.appendChild(dupBtn);

      if (state.config.profiles.length > 1) {
        const delBtn = document.createElement("button");
        delBtn.className = "btn btn-danger-ghost btn-xs";
        delBtn.textContent = "Excluir";
        delBtn.addEventListener("click", async () => {
          if (!window.confirm(`Excluir o perfil "${p.name}" e todas as suas ${p.rules.length} regra(s)?`)) {
            return;
          }
          const wasActive = state.config.activeProfileId === p.id;
          const ok = await mutateAndPersist((cfg) => {
            cfg.profiles = cfg.profiles.filter((x) => x.id !== p.id);
            if (cfg.activeProfileId === p.id) {
              cfg.activeProfileId = cfg.profiles[0].id;
            }
          });
          if (ok) {
            if (wasActive) clearSelection();
            renderProfilesManager();
            toast("Perfil excluído.", "info");
          }
        });
        actions.appendChild(delBtn);
      }

      row.append(left, actions);
      list.appendChild(row);
    });
  }

  // --- Wire Events ---
  function bindEvents() {
    // Modal close buttons
    document.querySelectorAll("[data-close-modal]").forEach((btn) => {
      btn.addEventListener("click", () => closeModal(btn.dataset.closeModal));
    });
    document.querySelectorAll(".modal-backdrop").forEach((bd) => {
      bd.addEventListener("click", (e) => {
        if (e.target === bd) bd.classList.add("hidden");
      });
    });

    // Layout switcher
    document.querySelectorAll("#layoutSwitcher .seg-btn").forEach((btn) => {
      btn.addEventListener("click", async () => {
        await mutateAndPersist((cfg) => {
          cfg.settings.layout = btn.dataset.layout;
        }, { markDirty: false });
      });
    });

    // NumLock switcher
    document.querySelectorAll("#numLockSwitcher .seg-btn").forEach((btn) => {
      btn.addEventListener("click", async () => {
        await mutateAndPersist((cfg) => {
          cfg.settings.numLockView = btn.dataset.numlock;
        }, { markDirty: false });
      });
    });

    // Theme toggle
    document.getElementById("btnThemeToggle").addEventListener("click", async () => {
      await mutateAndPersist((cfg) => {
        cfg.settings.theme = cfg.settings.theme === "dark" ? "light" : "dark";
      }, { markDirty: false });
    });

    // Profile dropdown
    document.getElementById("profileSelect").addEventListener("change", async (e) => {
      const nextId = e.target.value;
      const ok = await mutateAndPersist((cfg) => {
        cfg.activeProfileId = nextId;
      });
      if (ok) {
        clearSelection();
        toast(`Perfil selecionado: ${activeProfile().name}`, "info");
      }
    });

    // Manage profiles
    document.getElementById("btnManageProfiles").addEventListener("click", () => {
      renderProfilesManager();
      openModal("modalProfiles");
    });

    document.getElementById("btnCreateProfile").addEventListener("click", async () => {
      const inp = document.getElementById("newProfileName");
      const name = inp.value.trim();
      if (!name) return toast("Digite um nome para o perfil.", "warning");
      const newProf = {
        id: `prof_${Date.now().toString(36)}`,
        name,
        description: "",
        rules: [],
      };
      const ok = await mutateAndPersist((cfg) => {
        cfg.profiles.push(newProf);
        cfg.activeProfileId = newProf.id;
      });
      if (ok) {
        inp.value = "";
        clearSelection();
        renderProfilesManager();
        toast(`Perfil "${name}" criado.`, "success");
      }
    });

    // New additional rule on currently selected key (e.g. app-scoped)
    document.getElementById("btnNewRuleOnKey").addEventListener("click", () => {
      if (!state.selectedKey) return;
      selectKey(state.selectedKey, null, { createNew: true });
      document.getElementById("fieldAppFilter").focus();
      toast(`Nova regra em ${state.selectedKey}: informe um filtro de aplicativo (ex.: Code.exe) se já existir regra Global.`, "info");
    });

    // Pause / Resume / Start AHK
    document.getElementById("btnTogglePause").addEventListener("click", async () => {
      try {
        if (!state.status?.running) {
          const res = await apiPost("/api/start", {});
          state.status = res.status;
          renderStatusOnly();
          toast(res.status?.running ? "Remapeamentos iniciados!" : "Não foi possível iniciar o AutoHotkey v2.", res.status?.running ? "success" : "warning");
          return;
        }
        const nextPaused = !state.status?.paused;
        const res = await apiPost("/api/pause", { paused: nextPaused });
        state.status = res.status;
        renderStatusOnly();
        toast(nextPaused ? "Remapeamentos pausados." : "Remapeamentos retomados!", "info");
      } catch (err) {
        toast(err.message, "error");
      }
    });

    // Apply & Reload
    async function runApply(cleanLegacy = false) {
      const btn = document.getElementById("btnApply");
      btn.disabled = true;
      try {
        const res = await apiPost("/api/apply", {
          config: state.config,
          cleanLegacyStartupCopy: cleanLegacy,
        });
        state.config = res.config;
        state.status = res.status;
        state.warnings = res.warnings || [];
        setDirty(false);
        renderAll();
        if (res.legacyStopped === false) {
          toast(
            "Script aplicado, mas não foi possível encerrar a instância antiga do Startup automaticamente. Feche-a pela bandeja.",
            "warning"
          );
        } else {
          toast(
            cleanLegacy && res.legacyRemoved
              ? "Aplicado, recarregado e Startup unificado!"
              : "Script validado, salvo e recarregado no AutoHotkey v2!",
            "success"
          );
        }
      } catch (err) {
        toast(err.message, "error");
      } finally {
        btn.disabled = false;
      }
    }

    document.getElementById("btnApply").addEventListener("click", () => {
      let cleanLegacy = false;
      if (state.status?.legacyStartupCopyExists) {
        cleanLegacy = window.confirm(
          "Existe uma cópia antiga de remapeamentos.ahk na pasta Inicializar do Windows.\n\n" +
            "Deseja fazer backup e unificar agora para evitar conflito no próximo login?"
        );
      }
      runApply(cleanLegacy);
    });
    document.getElementById("btnFixLegacy").addEventListener("click", () => runApply(true));

    // Discard pending unapplied changes
    document.getElementById("btnDiscard").addEventListener("click", async () => {
      if (
        !window.confirm(
          "Descartar todas as alterações não aplicadas e voltar ao último estado aplicado no AutoHotkey?"
        )
      ) {
        return;
      }
      try {
        const res = await apiPost("/api/discard", {});
        state.config = res.config;
        state.warnings = res.warnings || [];
        setDirty(!!res.hasPendingChanges);
        clearSelection();
        renderAll();
        toast("Alterações descartadas. Estado restaurado para o último aplicado.", "info");
      } catch (err) {
        toast(err.message, "error");
      }
    });

    // Preview AHK
    async function openPreview(validate = false) {
      try {
        const res = await apiPost("/api/preview", { config: state.config, validate });
        document.getElementById("ahkPreviewCode").textContent = res.code;
        const badge = document.getElementById("previewValidationBadge");
        if (res.validation) {
          if (res.validation.skipped) {
            badge.textContent = `⚠ Validação ignorada: ${res.validation.error}`;
          } else if (res.validation.valid) {
            badge.textContent = "✅ Sintaxe validada pelo AutoHotkey64.exe";
          } else {
            badge.textContent = `❌ Erro de sintaxe: ${res.validation.error}`;
          }
        } else {
          badge.textContent = "Visualização ao vivo do script que será gerado";
        }
        openModal("modalPreview");
      } catch (err) {
        toast(err.message, "error");
      }
    }

    document.getElementById("btnPreviewAhk").addEventListener("click", () => openPreview(false));
    document.getElementById("btnValidateAhk").addEventListener("click", () => openPreview(true));
    document.getElementById("btnCopyAhk").addEventListener("click", async () => {
      const text = document.getElementById("ahkPreviewCode").textContent;
      await navigator.clipboard.writeText(text);
      toast("Script copiado para a área de transferência.", "success");
    });
    document.getElementById("btnDownloadAhk").addEventListener("click", () => {
      const text = document.getElementById("ahkPreviewCode").textContent;
      const blob = new Blob([text], { type: "text/plain;charset=utf-8" });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = "remapeamentos.ahk";
      a.click();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
      toast("Arquivo remapeamentos.ahk baixado!", "success");
    });

    // Capture & Edit key
    async function captureAndSelect() {
      const key = await runKeyCapture();
      if (key) selectKey(key);
    }
    document.getElementById("btnCaptureAndEdit").addEventListener("click", captureAndSelect);
    document.getElementById("btnEmptyCapture").addEventListener("click", captureAndSelect);

    // Custom key modal
    document.getElementById("btnAddCustomKey").addEventListener("click", () => {
      document.getElementById("customKeyInput").value = "";
      openModal("modalCustomKey");
      document.getElementById("customKeyInput").focus();
    });
    document.querySelectorAll("[data-custom-pick]").forEach((btn) => {
      btn.addEventListener("click", () => {
        document.getElementById("customKeyInput").value = btn.dataset.customPick;
      });
    });
    document.getElementById("btnConfirmCustomKey").addEventListener("click", () => {
      const key = document.getElementById("customKeyInput").value.trim();
      if (!key) return toast("Informe ou capture uma tecla.", "warning");
      closeModal("modalCustomKey");
      selectKey(key);
    });

    // Capture buttons targeting specific inputs
    document.querySelectorAll("[data-capture-target]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const key = await runKeyCapture();
        if (key) {
          document.getElementById(btn.dataset.captureTarget).value = key;
        }
      });
    });

    // Rule type cards
    document.querySelectorAll("#ruleTypeGrid .type-card").forEach((card) => {
      card.addEventListener("click", () => setActiveRuleType(card.dataset.type));
    });

    // Modifier toggles
    document.querySelectorAll("#sendMods .mod-btn, #hybridTapMods .mod-btn").forEach((btn) => {
      btn.addEventListener("click", () => btn.classList.toggle("active"));
    });

    // Quick presets
    document.querySelectorAll(".preset-chips .chip[data-preset-key]").forEach((chip) => {
      chip.addEventListener("click", () => {
        const mods = chip.dataset.presetMods ? chip.dataset.presetMods.split(",") : [];
        setModButtons("sendMods", mods);
        document.getElementById("sendTargetKey").value = chip.dataset.presetKey;
      });
    });

    // Hybrid solo mode change
    document.getElementById("hybridSoloMode").addEventListener("change", updateHybridSoloVisibility);

    // Add combo
    document.getElementById("btnAddCombo").addEventListener("click", () => {
      state.draftCombos.push({
        id: `cmb_${Date.now().toString(36)}`,
        withKey: "",
        actionType: "special",
        special: "AltTab",
        label: "",
      });
      renderHybridCombos();
    });

    // Save rule form
    document.getElementById("ruleForm").addEventListener("submit", async (e) => {
      e.preventDefault();
      if (!state.selectedKey) return;
      const prof = activeProfile();
      const prevRules = JSON.parse(JSON.stringify(prof.rules));

      try {
        const newRule = buildRuleFromForm();
        const existingIdx = prof.rules.findIndex((r) => r.id === state.selectedRuleId);
        if (existingIdx >= 0) {
          prof.rules[existingIdx] = newRule;
        } else {
          prof.rules.push(newRule);
        }
        await persistConfig({ markDirty: true });
        state.selectedRuleId = newRule.id;
        selectKey(newRule.trigger, newRule.id);
        toast(`Regra salva em ${newRule.trigger}. Clique em "Aplicar e Recarregar" para ativar.`, "success");
      } catch (err) {
        prof.rules = prevRules;
        toast(err.message, "error");
      }
    });

    // Delete rule
    document.getElementById("btnDeleteRule").addEventListener("click", async () => {
      const prof = activeProfile();
      if (!prof || !state.selectedRuleId) return;
      if (!window.confirm(`Remover esta regra da tecla ${state.selectedKey}?`)) return;
      const targetId = state.selectedRuleId;
      const ok = await mutateAndPersist((cfg) => {
        const p = cfg.profiles.find((x) => x.id === cfg.activeProfileId) || cfg.profiles[0];
        p.rules = p.rules.filter((r) => r.id !== targetId);
      });
      if (ok) {
        selectKey(state.selectedKey);
        toast("Regra removida.", "info");
      }
    });

    // Rules search
    document.getElementById("rulesSearch").addEventListener("input", renderRulesList);

    // Settings Modal
    document.getElementById("btnSettings").addEventListener("click", () => {
      document.getElementById("settingAhkPath").value = state.config.settings.ahkOutputPath || "";
      document.getElementById("settingStartWithWindows").checked = !!state.config.settings.startWithWindows;
      document.getElementById("settingTrayOpensEditor").checked = !!state.config.settings.trayOpensEditor;
      document.getElementById("settingsMetaInfo").textContent =
        `Configuração salva em: ${state.configPath}\nAutoHotkey v2: ${state.status?.ahkExe || "não encontrado"}`;
      openModal("modalSettings");
    });

    document.getElementById("btnSaveSettings").addEventListener("click", async () => {
      const prevCfg = JSON.parse(JSON.stringify(state.config));
      const newPath = document.getElementById("settingAhkPath").value.trim();
      const startWin = document.getElementById("settingStartWithWindows").checked;
      const trayEd = document.getElementById("settingTrayOpensEditor").checked;
      const ok = await mutateAndPersist((cfg) => {
        cfg.settings.ahkOutputPath = newPath;
        cfg.settings.startWithWindows = prevCfg.settings.startWithWindows;
        cfg.settings.trayOpensEditor = trayEd;
      });
      if (!ok) return;
      try {
        const res = await apiPost("/api/startup", { enabled: startWin });
        if (res.config) state.config = res.config;
        if (res.status) state.status = res.status;
        renderAll();
        closeModal("modalSettings");
        toast("Ajustes salvos.", "success");
      } catch (err) {
        // Restore previous config if startup shortcut failed
        try {
          await apiPost("/api/config", { config: prevCfg });
          state.config = prevCfg;
        } catch (_) {}
        renderAll();
        toast(err.message, "error");
      }
    });

    // Export JSON
    document.getElementById("btnExportJson").addEventListener("click", () => {
      const blob = new Blob([JSON.stringify(state.config, null, 2)], { type: "application/json" });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = "keyforge-config.json";
      a.click();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
      toast("Arquivo keyforge-config.json exportado!", "success");
    });

    // Import JSON
    document.getElementById("inputImportJson").addEventListener("change", async (e) => {
      const file = e.target.files?.[0];
      if (!file) return;
      try {
        const text = await file.text();
        const parsed = JSON.parse(text);
        if (!window.confirm("Importar este arquivo JSON substituirá todos os perfis e regras atuais. Deseja continuar?")) {
          return;
        }
        // Preserve this machine's AHK output path even if imported JSON omits settings
        const currentOut = state.config.settings.ahkOutputPath;
        if (!parsed.settings || typeof parsed.settings !== "object") {
          parsed.settings = { ...state.config.settings };
        }
        if (currentOut) parsed.settings.ahkOutputPath = currentOut;
        const res = await apiPost("/api/config", { config: parsed });
        state.config = res.config;
        state.warnings = res.warnings || [];
        setDirty(true);
        clearSelection();
        renderAll();
        closeModal("modalSettings");
        toast("Configuração JSON importada! Clique em Aplicar e Recarregar.", "success");
      } catch (err) {
        toast(`Erro ao importar JSON: ${err.message}`, "error");
      } finally {
        e.target.value = "";
      }
    });

    // Import AHK modal triggers
    function openImportAhkModal() {
      closeModal("modalSettings");
      document.getElementById("importAhkReport").textContent = "";
      openModal("modalImportAhk");
    }
    document.getElementById("btnOpenImportAhk").addEventListener("click", openImportAhkModal);
    document.getElementById("btnImportAhkQuick").addEventListener("click", openImportAhkModal);
    document.getElementById("btnEmptyImport").addEventListener("click", openImportAhkModal);

    document.getElementById("btnLoadCurrentAhkFile").addEventListener("click", async () => {
      try {
        const res = await apiPost("/api/import-ahk", { fromCurrentFile: true });
        applyImportedRules(res);
      } catch (err) {
        toast(err.message, "error");
      }
    });

    document.getElementById("inputImportAhkFile").addEventListener("change", async (e) => {
      const file = e.target.files?.[0];
      if (!file) return;
      document.getElementById("importAhkTextarea").value = await file.text();
      e.target.value = "";
    });

    document.getElementById("btnRunImportAhk").addEventListener("click", async () => {
      const text = document.getElementById("importAhkTextarea").value;
      if (!text.trim()) return toast("Cole ou carregue um script .ahk primeiro.", "warning");
      try {
        const res = await apiPost("/api/import-ahk", { text });
        applyImportedRules(res);
      } catch (err) {
        toast(err.message, "error");
      }
    });
  }

  async function applyImportedRules(res) {
    const prof = activeProfile();
    const replaceAll = document.getElementById("importReplaceAll").checked;
    if (replaceAll && prof.rules.length > 0) {
      if (!window.confirm(`Substituir todas as ${prof.rules.length} regra(s) atuais do perfil "${prof.name}"?`)) {
        return;
      }
    }
    const ok = await mutateAndPersist((cfg) => {
      const p = cfg.profiles.find((x) => x.id === cfg.activeProfileId) || cfg.profiles[0];
      if (replaceAll) {
        p.rules = res.rules;
      } else {
        const existingKeys = new Set(p.rules.map((r) => `${r.trigger.toLowerCase()}|${r.appFilter.toLowerCase()}`));
        for (const r of res.rules) {
          const k = `${r.trigger.toLowerCase()}|${r.appFilter.toLowerCase()}`;
          if (!existingKeys.has(k)) p.rules.push(r);
        }
      }
    });
    if (!ok) return;
    clearSelection();
    const report = document.getElementById("importAhkReport");
    report.textContent = `Importadas ${res.rules.length} regra(s).` + (res.skipped?.length ? ` Ignoradas: ${res.skipped.length}.` : "");
    toast(`Importadas ${res.rules.length} regra(s) com sucesso!`, "success");
    if (!res.skipped?.length) closeModal("modalImportAhk");
  }

  // --- SSE Lifecycle & Auto-Shutdown ---
  function startLifecycleStream() {
    const es = new EventSource(`/api/events?token=${encodeURIComponent(TOKEN)}`);
    es.onerror = () => {
      // Normal when server closes
    };
    window.addEventListener("beforeunload", () => {
      es.close();
      try {
        const blob = new Blob([JSON.stringify({ token: TOKEN })], { type: "application/json" });
        navigator.sendBeacon("/api/shutdown", blob);
      } catch (_) {}
    });
  }

  // --- Bootstrap ---
  async function init() {
    // Populate shared key datalist
    const dl = document.getElementById("ahkKeysList");
    (window.KEYFORGE_LAYOUTS?.ALL_SUGGESTED_KEYS || []).forEach((k) => {
      const opt = document.createElement("option");
      opt.value = k;
      dl.appendChild(opt);
    });

    bindEvents();
    startLifecycleStream();

    try {
      const data = await apiGet("/api/state");
      state.config = data.config;
      state.configPath = data.configPath;
      state.status = data.status;
      state.warnings = data.warnings || [];
      state.catalog = data.catalog || state.catalog;
      setDirty(!!data.hasPendingChanges);

      // Populate special actions select
      const spSel = document.getElementById("specialAction");
      spSel.innerHTML = "";
      Object.entries(state.catalog.specialActions || {}).forEach(([k, v]) => {
        const opt = document.createElement("option");
        opt.value = k;
        opt.textContent = `${v} (${k})`;
        spSel.appendChild(opt);
      });

      renderAll();

      // Poll live AHK status every 6s without rebuilding #profileSelect
      setInterval(async () => {
        try {
          const s = await apiGet("/api/status");
          state.status = s.status;
          renderStatusOnly();
        } catch (_) {}
      }, 6000);
    } catch (err) {
      toast(`Erro ao iniciar KeyForge: ${err.message}`, "error");
    }
  }

  init();
})();
