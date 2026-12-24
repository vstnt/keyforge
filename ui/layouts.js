/* Keyboard layouts for KeyForge: ABNT2 100%, US/ANSI 100%, Compact 75% / Notebook, and Numpad Focus */

window.KEYFORGE_LAYOUTS = (() => {
  const k = (code, label, w = 1, extra = {}) => ({ code, label, w, ...extra });
  const sp = (w = 0.5) => ({ spacer: true, w });

  // Numpad definitions with paired NumLock OFF / ON canonical AHK v2 codes
  const NUMPAD_KEYS = [
    { off: "NumLock", on: "NumLock", labelOff: "Num", labelOn: "Num", mod: true },
    { off: "NumpadDiv", on: "NumpadDiv", labelOff: "/", labelOn: "/", mod: true },
    { off: "NumpadMult", on: "NumpadMult", labelOff: "*", labelOn: "*", mod: true },
    { off: "NumpadSub", on: "NumpadSub", labelOff: "-", labelOn: "-", mod: true },

    { off: "NumpadHome", on: "Numpad7", labelOff: "7", subOff: "Home", labelOn: "7" },
    { off: "NumpadUp", on: "Numpad8", labelOff: "8", subOff: "↑", labelOn: "8" },
    { off: "NumpadPgUp", on: "Numpad9", labelOff: "9", subOff: "PgUp", labelOn: "9" },
    { off: "NumpadAdd", on: "NumpadAdd", labelOff: "+", labelOn: "+", rowSpan: 2, mod: true },

    { off: "NumpadLeft", on: "Numpad4", labelOff: "4", subOff: "←", labelOn: "4" },
    { off: "NumpadClear", on: "Numpad5", labelOff: "5", subOff: "Clear", labelOn: "5" },
    { off: "NumpadRight", on: "Numpad6", labelOff: "6", subOff: "→", labelOn: "6" },

    { off: "NumpadEnd", on: "Numpad1", labelOff: "1", subOff: "End", labelOn: "1" },
    { off: "NumpadDown", on: "Numpad2", labelOff: "2", subOff: "↓", labelOn: "2" },
    { off: "NumpadPgDn", on: "Numpad3", labelOff: "3", subOff: "PgDn", labelOn: "3" },
    { off: "NumpadEnter", on: "NumpadEnter", labelOff: "Ent", labelOn: "Ent", rowSpan: 2, mod: true },

    { off: "NumpadIns", on: "Numpad0", labelOff: "0", subOff: "Ins", labelOn: "0", colSpan: 2 },
    { off: "NumpadDel", on: "NumpadDot", labelOff: ".", subOff: "Del", labelOn: "." },
  ];

  // Shared F-row (15u total)
  const F_ROW = [
    k("Escape", "Esc", 1, { mod: true }),
    sp(1),
    k("F1", "F1"), k("F2", "F2"), k("F3", "F3"), k("F4", "F4"),
    sp(0.5),
    k("F5", "F5"), k("F6", "F6"), k("F7", "F7"), k("F8", "F8"),
    sp(0.5),
    k("F9", "F9"), k("F10", "F10"), k("F11", "F11"), k("F12", "F12"),
  ];

  // Navigation cluster (3u wide)
  const NAV_ROWS = [
    [k("PrintScreen", "PrtSc", 1, { mod: true }), k("ScrollLock", "ScrLk", 1, { mod: true }), k("Pause", "Pause", 1, { mod: true })],
    [k("Insert", "Ins", 1, { mod: true }), k("Home", "Home", 1, { mod: true }), k("PgUp", "PgUp", 1, { mod: true })],
    [k("Delete", "Del", 1, { mod: true }), k("End", "End", 1, { mod: true }), k("PgDn", "PgDn", 1, { mod: true })],
    [sp(3)],
    [sp(1), k("Up", "↑", 1, { mod: true }), sp(1)],
    [k("Left", "←", 1, { mod: true }), k("Down", "↓", 1, { mod: true }), k("Right", "→", 1, { mod: true })],
  ];

  // Main alpha block — ABNT2 (PT-BR)
  const ABNT2_MAIN = [
    F_ROW,
    [
      k("SC029", "' \""), k("1", "1"), k("2", "2"), k("3", "3"), k("4", "4"), k("5", "5"),
      k("6", "6"), k("7", "7"), k("8", "8"), k("9", "9"), k("0", "0"), k("-", "- _"), k("=", "= +"),
      k("Backspace", "Backspace", 2, { mod: true }),
    ],
    [
      k("Tab", "Tab", 1.5, { mod: true }),
      k("q", "Q"), k("w", "W"), k("e", "E"), k("r", "R"), k("t", "T"), k("y", "Y"),
      k("u", "U"), k("i", "I"), k("o", "O"), k("p", "P"), k("SC01A", "´ `"), k("SC01B", "[ {"),
      k("Enter", "Enter", 1.5, { mod: true }),
    ],
    [
      k("CapsLock", "Caps", 1.75, { mod: true }),
      k("a", "A"), k("s", "S"), k("d", "D"), k("f", "F"), k("g", "G"), k("h", "H"),
      k("j", "J"), k("k", "K"), k("l", "L"), k("SC027", "Ç"), k("SC028", "~ ^"), k("SC02B", "] }"),
      k("Enter", "↵", 1.25, { mod: true, duplicateVisual: true }),
    ],
    [
      k("LShift", "Shift", 1.25, { mod: true }),
      k("SC056", "\\ |"),
      k("z", "Z"), k("x", "X"), k("c", "C"), k("v", "V"), k("b", "B"),
      k("n", "N"), k("m", "M"), k(",", ", <"), k(".", ". >"), k(";", "; :"), k("SC073", "/ ?"),
      k("RShift", "Shift", 1.75, { mod: true }),
    ],
    [
      k("LControl", "Ctrl", 1.25, { mod: true }),
      k("LWin", "Win", 1.25, { mod: true }),
      k("LAlt", "Alt", 1.25, { mod: true }),
      k("Space", "Espaço", 6.25),
      k("RAlt", "AltGr", 1.25, { mod: true }),
      k("RWin", "Win", 1.25, { mod: true }),
      k("AppsKey", "Menu", 1.25, { mod: true }),
      k("RControl", "Ctrl", 1.25, { mod: true }),
    ],
  ];

  // Main alpha block — US / ANSI
  const ANSI_MAIN = [
    F_ROW,
    [
      k("`", "` ~"), k("1", "1"), k("2", "2"), k("3", "3"), k("4", "4"), k("5", "5"),
      k("6", "6"), k("7", "7"), k("8", "8"), k("9", "9"), k("0", "0"), k("-", "- _"), k("=", "= +"),
      k("Backspace", "Backspace", 2, { mod: true }),
    ],
    [
      k("Tab", "Tab", 1.5, { mod: true }),
      k("q", "Q"), k("w", "W"), k("e", "E"), k("r", "R"), k("t", "T"), k("y", "Y"),
      k("u", "U"), k("i", "I"), k("o", "O"), k("p", "P"), k("[", "[ {"), k("]", "] }"),
      k("\\", "\\ |", 1.5),
    ],
    [
      k("CapsLock", "Caps", 1.75, { mod: true }),
      k("a", "A"), k("s", "S"), k("d", "D"), k("f", "F"), k("g", "G"), k("h", "H"),
      k("j", "J"), k("k", "K"), k("l", "L"), k(";", "; :"), k("'", "' \""),
      k("Enter", "Enter", 2.25, { mod: true }),
    ],
    [
      k("LShift", "Shift", 2.25, { mod: true }),
      k("z", "Z"), k("x", "X"), k("c", "C"), k("v", "V"), k("b", "B"),
      k("n", "N"), k("m", "M"), k(",", ", <"), k(".", ". >"), k("/", "/ ?"),
      k("RShift", "Shift", 2.75, { mod: true }),
    ],
    [
      k("LControl", "Ctrl", 1.25, { mod: true }),
      k("LWin", "Win", 1.25, { mod: true }),
      k("LAlt", "Alt", 1.25, { mod: true }),
      k("Space", "Space", 6.25),
      k("RAlt", "Alt", 1.25, { mod: true }),
      k("RWin", "Win", 1.25, { mod: true }),
      k("AppsKey", "Menu", 1.25, { mod: true }),
      k("RControl", "Ctrl", 1.25, { mod: true }),
    ],
  ];

  // Compact 75% / Notebook layout (16u wide)
  const COMPACT_MAIN = [
    [
      k("Escape", "Esc", 1, { mod: true }),
      k("F1", "F1"), k("F2", "F2"), k("F3", "F3"), k("F4", "F4"),
      k("F5", "F5"), k("F6", "F6"), k("F7", "F7"), k("F8", "F8"),
      k("F9", "F9"), k("F10", "F10"), k("F11", "F11"), k("F12", "F12"),
      k("PrintScreen", "PrtSc", 1, { mod: true }),
      k("Insert", "Ins", 1, { mod: true }),
      k("Delete", "Del", 1, { mod: true }),
    ],
    [
      k("`", "` ~"), k("1", "1"), k("2", "2"), k("3", "3"), k("4", "4"), k("5", "5"),
      k("6", "6"), k("7", "7"), k("8", "8"), k("9", "9"), k("0", "0"), k("-", "-"), k("=", "="),
      k("Backspace", "Bksp", 2, { mod: true }),
      k("Home", "Home", 1, { mod: true }),
    ],
    [
      k("Tab", "Tab", 1.5, { mod: true }),
      k("q", "Q"), k("w", "W"), k("e", "E"), k("r", "R"), k("t", "T"), k("y", "Y"),
      k("u", "U"), k("i", "I"), k("o", "O"), k("p", "P"), k("[", "["), k("]", "]"),
      k("\\", "\\", 1.5),
      k("PgUp", "PgUp", 1, { mod: true }),
    ],
    [
      k("CapsLock", "Caps", 1.75, { mod: true }),
      k("a", "A"), k("s", "S"), k("d", "D"), k("f", "F"), k("g", "G"), k("h", "H"),
      k("j", "J"), k("k", "K"), k("l", "L"), k(";", ";"), k("'", "'"),
      k("Enter", "Enter", 2.25, { mod: true }),
      k("PgDn", "PgDn", 1, { mod: true }),
    ],
    [
      k("LShift", "Shift", 2.25, { mod: true }),
      k("z", "Z"), k("x", "X"), k("c", "C"), k("v", "V"), k("b", "B"),
      k("n", "N"), k("m", "M"), k(",", ","), k(".", "."), k("/", "/"),
      k("RShift", "Shift", 1.75, { mod: true }),
      k("Up", "↑", 1, { mod: true }),
      k("End", "End", 1, { mod: true }),
    ],
    [
      k("LControl", "Ctrl", 1.25, { mod: true }),
      k("LWin", "Win", 1.25, { mod: true }),
      k("LAlt", "Alt", 1.25, { mod: true }),
      k("Space", "Espaço", 6.25),
      k("RAlt", "Alt", 1, { mod: true }),
      k("AppsKey", "Menu", 1, { mod: true }),
      k("RControl", "Ctrl", 1, { mod: true }),
      k("Left", "←", 1, { mod: true }),
      k("Down", "↓", 1, { mod: true }),
      k("Right", "→", 1, { mod: true }),
    ],
  ];

  // Focus Numpad side strip (frequently mapped companion keys like F12, CapsLock, Esc)
  const FOCUS_EXTRAS = [
    [k("F12", "F12", 1.25, { mod: true })],
    [k("CapsLock", "CapsLock", 1.25, { mod: true })],
    [k("Escape", "Esc", 1.25, { mod: true })],
    [k("Insert", "Insert", 1.25, { mod: true })],
    [k("AppsKey", "Menu", 1.25, { mod: true })],
  ];

  // Full list of suggestions for <datalist id="ahkKeysList">
  const ALL_SUGGESTED_KEYS = [
    "a","b","c","d","e","f","g","h","i","j","k","l","m","n","o","p","q","r","s","t","u","v","w","x","y","z",
    "0","1","2","3","4","5","6","7","8","9",
    "Space","Tab","Enter","Backspace","Delete","Insert","Escape","CapsLock","NumLock","ScrollLock","PrintScreen","Pause","AppsKey",
    "Up","Down","Left","Right","Home","End","PgUp","PgDn",
    "LAlt","RAlt","LControl","RControl","LShift","RShift","LWin","RWin",
    "F1","F2","F3","F4","F5","F6","F7","F8","F9","F10","F11","F12","F13","F14","F15","F16","F17","F18","F19","F20","F21","F22","F23","F24",
    "NumpadIns","NumpadEnd","NumpadDown","NumpadPgDn","NumpadLeft","NumpadClear","NumpadRight","NumpadHome","NumpadUp","NumpadPgUp","NumpadDel",
    "Numpad0","Numpad1","Numpad2","Numpad3","Numpad4","Numpad5","Numpad6","Numpad7","Numpad8","Numpad9","NumpadDot",
    "NumpadDiv","NumpadMult","NumpadSub","NumpadAdd","NumpadEnter",
    "Media_Play_Pause","Media_Next","Media_Prev","Media_Stop","Volume_Mute","Volume_Up","Volume_Down",
    "Browser_Back","Browser_Forward","Browser_Refresh","Launch_App2","Launch_Media",
    "XButton1","XButton2","MButton","WheelUp","WheelDown",
    "SC027","SC056","SC073","SC01A","SC01B","SC028","SC02B","SC029","SC07E",
  ];

  return {
    abnt2_full: { main: ABNT2_MAIN, nav: NAV_ROWS, numpad: NUMPAD_KEYS },
    ansi_full: { main: ANSI_MAIN, nav: NAV_ROWS, numpad: NUMPAD_KEYS },
    compact_75: { main: COMPACT_MAIN, nav: null, numpad: null },
    numpad_focus: { main: null, nav: null, numpad: NUMPAD_KEYS, extras: FOCUS_EXTRAS },
    ALL_SUGGESTED_KEYS,
  };
})();
