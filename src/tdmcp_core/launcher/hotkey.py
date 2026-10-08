"""Hotkeys as text: 'alt+space', 'ctrl+shift+k', 'cmd+k'. cmd is the Mac command key."""

import os

MODIFIERS = ("ctrl", "cmd", "alt", "shift")
OFF = "off"
ALIASES = {"option": "alt", "opt": "alt", "command": "cmd", "control": "ctrl", "esc": "escape",
           "return": "enter", "del": "delete"}

# The launcher and the tools with a hotkey of their own: (parameter, launcher mode, label, macOS default,
# Windows default). An empty parameter means the default, "off" means no hotkey. macOS: alt plus a letter
# is mostly TD's Dialogs menu, so a second modifier. Windows: Alt+Space opens the window menu, and TD's
# own Windows shortcuts are not checked yet, so the tools start without one there.
TOOLS = (
    ("Hotkey", "root", "Launcher", "alt+shift+k", "ctrl+shift+space"),
    ("Hotkeycreate", "create", "Create OP", "alt+shift+n", OFF),
    ("Hotkeysearchop", "search_op", "Search OP", "alt+shift+f", OFF),
    ("Hotkeysearchcode", "search_code", "Search Code", "alt+shift+g", OFF),
    ("Hotkeylocal", "local", "Local", "alt+shift+l", OFF),
    ("Hotkeychanges", "changes", "Changes", OFF, OFF),
    ("Hotkeytab", "create", "Create OP (2nd)", "shift+tab", "shift+tab"),  # Tab itself stays TD's own dialog
)
PARS = {par: (mode, label, mac, win) for par, mode, label, mac, win in TOOLS}

# TouchDesigner's own menu shortcuts (macOS menus of 2025 builds; cmd is ctrl on Windows). A launcher
# hotkey on one of them also runs the menu item: alt+k opened the Key Manager over the launcher, and the
# dialog took the keyboard.
TD_SHORTCUTS = {
    "cmd+p": "File > Create Project Folder", "cmd+n": "File > New", "cmd+o": "File > Open",
    "cmd+w": "File > Close", "cmd+s": "File > Save", "cmd+shift+s": "File > Save As",
    "cmd+i": "File > Import File", "alt+s": "Edit > Search/Replace", "cmd+z": "Edit > Undo",
    "cmd+shift+z": "Edit > Redo", "cmd+x": "Edit > Cut", "cmd+c": "Edit > Copy", "cmd+v": "Edit > Paste",
    "alt+shift+cmd+v": "Edit > Paste and Match Style", "cmd+a": "Edit > Select All",
    "alt+f": "Dialogs > Finder", "alt+t": "Dialogs > Textport and DATs", "alt+y": "Dialogs > Performance Monitor",
    "alt+w": "Dialogs > Window Placement", "alt+l": "Dialogs > Palette Browser",
    "alt+d": "Dialogs > MIDI Device Mapper", "alt+c": "Dialogs > Console", "alt+k": "Dialogs > Key Manager",
    "alt+cmd+t": "View > Show Toolbar", "cmd+m": "Window > Minimize",
}


def default_for(par="Hotkey", windows=None):
    windows = (os.name == "nt") if windows is None else windows
    _mode, _label, mac, win = PARS[par]
    return win if windows else mac


DEFAULT = default_for("Hotkey")


def effective(text, par="Hotkey"):
    """The hotkey a parameter value stands for: empty means the default, 'off' none."""
    return (text or "").strip().lower() or default_for(par)


def spec_for(text, par="Hotkey"):
    """Parsed hotkey of a parameter value, or None when it is off. Raises ValueError for nonsense."""
    value = effective(text, par)
    return None if value == OFF else parse(value)


def parse(text):
    """'Alt + Space' -> ('space', frozenset({'alt'})); raises ValueError for nonsense."""
    parts = [ALIASES.get(p.strip().lower(), p.strip().lower()) for p in (text or "").replace(" ", "").split("+")]
    parts = [p for p in parts if p]
    mods = frozenset(p for p in parts if p in MODIFIERS)
    keys = [p for p in parts if p not in MODIFIERS]
    if len(keys) != 1:
        raise ValueError("a hotkey is modifiers plus one key, e.g. alt+space or ctrl+shift+k: %r" % text)
    if not mods:
        raise ValueError("a hotkey needs ctrl, cmd, alt or shift, or it fires while typing: %r" % text)
    return keys[0], mods


def pressed_mods(ctrl=False, cmd=False, alt=False, shift=False):
    return frozenset(name for name, on in (("ctrl", ctrl), ("cmd", cmd), ("alt", alt), ("shift", shift)) if on)


def conflict(spec, windows=None):
    """The TouchDesigner menu item a parsed hotkey also triggers, or None."""
    windows = (os.name == "nt") if windows is None else windows
    for text, item in TD_SHORTCUTS.items():
        key, mods = parse(text)
        if windows:
            mods = frozenset("ctrl" if m == "cmd" else m for m in mods)
        if (key, mods) == spec:
            return item
    return None


def matches(spec, key, mods):
    if spec is None:
        return False
    want_key, want_mods = spec
    key = ALIASES.get((key or "").lower(), (key or "").lower())
    return key == want_key and mods == want_mods
