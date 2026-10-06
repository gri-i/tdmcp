"""Hotkeys as text: 'alt+space', 'ctrl+shift+k', 'cmd+k'. cmd is the Mac command key."""

import os

MODIFIERS = ("ctrl", "cmd", "alt", "shift")
# Alt+Space opens the window menu on Windows, so the default differs there.
DEFAULT = "ctrl+shift+space" if os.name == "nt" else "alt+space"


def effective(text):
    """The hotkey a parameter value stands for: empty means the platform default."""
    return (text or "").strip() or DEFAULT
ALIASES = {"option": "alt", "opt": "alt", "command": "cmd", "control": "ctrl", "esc": "escape",
           "return": "enter", "del": "delete"}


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


def matches(spec, key, mods):
    want_key, want_mods = spec
    key = ALIASES.get((key or "").lower(), (key or "").lower())
    return key == want_key and mods == want_mods
