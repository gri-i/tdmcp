"""The launcher window inside the tdmcp component: built on demand, redrawn from Launcher.view().

Layout (panel units, y grows upward): title + query on top, a green accent line, 12 rows, a footer.
Dark background, green accent."""

import os

from . import colors as family_colors
from . import hotkey as hotkeys
from .core import VISIBLE

WIDTH = 720
QUERY_H = 52
ROW_H = 30
FOOTER_H = 30
HEIGHT = QUERY_H + 2 + VISIBLE * ROW_H + FOOTER_H
TITLE_W = 230
PREVIEW_W, PREVIEW_H = 256, 144
DETAIL_W = 260

BG = (0.075, 0.078, 0.082)
FIELD_BG = (0.105, 0.11, 0.115)
TEXT = (0.88, 0.89, 0.9)
DIM = (0.52, 0.55, 0.57)
ACCENT = (0.24, 0.86, 0.5)          # green
SELECTED_BG = (0.07, 0.27, 0.15)
SELECTED_TEXT = (0.72, 1.0, 0.82)
FONTS = ("Helvetica Neue", "Segoe UI", "Arial", "Verdana")
FOCUS_FRAMES = 60           # stop trying to take the keyboard after about a second


def _rgb(par_prefix, comp, color):
    for channel, value in zip("rgb", color):
        setattr(comp.par, par_prefix + channel, value)


def _text(td, parent, name, x, y, w, h, size=15, align="left", color=TEXT, bg=None, pad=14):
    t = parent.create(td.textCOMP, name)
    t.par.x, t.par.y, t.par.w, t.par.h = x, y, w, h
    t.par.alignx, t.par.aligny = align, "center"
    t.par.fontsize = size
    t.par.textpaddingl = t.par.textpaddingr = pad
    font = next((f for f in FONTS if f in t.par.font.menuNames), None)
    if font:
        t.par.font = font
    _rgb("fontcolor", t, color)
    if bg is not None:
        _rgb("bgcolor", t, bg)
        t.par.bgalpha = 1
    else:
        t.par.bgalpha = 0
    t.par.text = ""
    return t


def ensure(env, comp, keys_file):
    """Create whatever is missing: Hotkey parameter, Keyboard In DAT, panel, window. Returns the window."""
    import td  # only inside TouchDesigner

    for name, _mode, label, _mac, _win in hotkeys.TOOLS:
        if not hasattr(comp.par, name):  # empty: the default (alt+shift+k... on macOS); off: none
            page = next((p for p in comp.customPages if p.name == "Tdmcp"), None) or comp.appendCustomPage("Tdmcp")
            made = page.appendStr(name, label="%s hotkey" % label)[0]
            made.default = made.val = ""

    if not hasattr(comp.par, "Autosave"):  # minutes between backups of /project1, 0 = off
        page = next((p for p in comp.customPages if p.name == "Tdmcp"), None) or comp.appendCustomPage("Tdmcp")
        made = page.appendInt("Autosave", label="Autosave every (min, 0 = off)")[0]
        made.min, made.max, made.clampMin = 0, 600, True
        made.default = made.val = 10
    wheel = comp.op("wheel")
    if wheel is None:  # alt + wheel over a parameter changes it
        wheel = comp.create(td.mouseinCHOP, "wheel")
        wheel.nodeX, wheel.nodeY = 1000, -150
        if hasattr(wheel.par, "posxname"):
            wheel.par.posxname = wheel.par.posyname = ""
        watcher = comp.create(td.chopexecuteDAT, "wheel_exec")
        watcher.nodeX, watcher.nodeY = 1000, -300
        watcher.text = WHEEL_SCRIPT
        watcher.par.chop = wheel.name
        watcher.par.valuechange = True
    if wheel.par.wheel.eval() != "wheel":  # the parameter is the wheel channel's name
        wheel.par.wheel = "wheel"
    if comp.op("keys") is None:
        callbacks = comp.create(td.textDAT, "keys_callbacks")
        callbacks.nodeX, callbacks.nodeY = 200, -300
        if env.config.get("dev"):  # development: follow the file in the repo
            callbacks.par.file = keys_file
            callbacks.par.syncfile = True
        else:  # release: the text itself, the unpacked cache folder may be cleaned up
            with open(keys_file, encoding="utf-8") as fh:
                callbacks.text = fh.read()
        keys = comp.create(td.keyboardinDAT, "keys")
        keys.nodeX, keys.nodeY = 200, -150
        for docked in list(keys.docked):
            docked.destroy()  # TD's own callbacks DAT; ours is synced to td/keys.py
        keys.par.callbacks = callbacks.name

    panel = comp.op("launcher")
    if panel is None:
        panel = comp.create(td.containerCOMP, "launcher")
        panel.nodeX, panel.nodeY = 400, -150
        panel.par.w, panel.par.h = WIDTH, HEIGHT
        _rgb("bgcolor", panel, BG)
        panel.par.bgalpha = 1
        top = HEIGHT - QUERY_H
        _text(td, panel, "ui_title", 0, top, TITLE_W, QUERY_H, size=15, color=ACCENT, bg=FIELD_BG, pad=18)
        _text(td, panel, "ui_query", TITLE_W, top, WIDTH - TITLE_W, QUERY_H, size=20, bg=FIELD_BG, pad=8)
        line = panel.create(td.containerCOMP, "ui_accent")
        line.par.x, line.par.y, line.par.w, line.par.h = 0, top - 2, WIDTH, 2
        _rgb("bgcolor", line, ACCENT)
        line.par.bgalpha = 1
        for i in range(VISIBLE):
            y = top - 2 - (i + 1) * ROW_H
            _text(td, panel, "row%d" % i, 0, y, WIDTH, ROW_H, size=15, bg=BG)
            _text(td, panel, "det%d" % i, WIDTH - DETAIL_W, y, DETAIL_W, ROW_H, size=12, align="right", color=DIM)
        _text(td, panel, "ui_footer", 0, 0, WIDTH, FOOTER_H, size=12, color=DIM, bg=FIELD_BG)
    for i in range(VISIBLE):
        det = panel.op("det%d" % i)
        if det is not None and det.par.layer.eval() < 1:
            det.par.layer = 1  # draw the detail column over its row's background
    if panel.op("ui_preview") is None:  # Locations: the selected view's output TOP, live
        source = panel.create(td.selectTOP, "preview_src")
        source.nodeX, source.nodeY = 800, 0
        preview = panel.create(td.containerCOMP, "ui_preview")
        preview.par.w, preview.par.h = PREVIEW_W, PREVIEW_H
        preview.par.x = WIDTH - PREVIEW_W - 12
        preview.par.y = HEIGHT - QUERY_H - 2 - PREVIEW_H - 12
        preview.par.top = source.name
        preview.par.topfill = "fill"
        preview.par.display = False
        if hasattr(preview.par, "layer"):
            preview.par.layer = 2
    if comp.op("mouse_launcher") is None:  # left click selects a row, right click lists its actions
        mouse = comp.create(td.panelexecuteDAT, "mouse_launcher")
        mouse.nodeX, mouse.nodeY = 400, -450
        mouse.text = MOUSE_SCRIPT
        mouse.par.panels = panel.path
        mouse.par.panelvalue = "lselect rselect"
        mouse.par.offtoon = True
    if comp.op("keys_launcher") is None:
        # A Keyboard In DAT with no panels hears TD's main window only; this one hears the launcher.
        keys = comp.create(td.keyboardinDAT, "keys_launcher")
        keys.nodeX, keys.nodeY = 400, -300
        for docked in list(keys.docked):
            docked.destroy()
        keys.par.callbacks = "keys_callbacks"
        keys.par.panels = panel.path

    win = comp.op("launcher_win")
    if win is None:
        win = comp.create(td.windowCOMP, "launcher_win")
        win.nodeX, win.nodeY = 600, -150
        win.par.winop = panel.path
        win.par.title = "tdmcp"
        win.par.size = "custom"
        win.par.winw, win.par.winh = WIDTH, HEIGHT
        win.par.borders = False
        win.par.alwaysontop = True
        win.par.justifyoffsetto = "primarydisplay"
        win.par.justifyh = win.par.justifyv = "center"
    return win


WHEEL_SCRIPT = '''"""tdmcp: alt + mouse wheel over a parameter (made by tdmcp_core.launcher.ui)."""


def onValueChange(channel, sampleIndex, val, prev):
    if channel.name == "wheel" and val != prev:
        import tdmcp_core.launcher.wheel as wheel
        wheel.turn(parent(), val - prev)
    return
'''


MOUSE_SCRIPT = '''"""tdmcp: clicks in the launcher window (made by tdmcp_core.launcher.ui)."""


def onOffToOn(panelValue):
    bridge = op("callbacks").module
    import tdmcp_core.launcher.bridge as launcher_bridge
    launcher_bridge.handle_click(bridge._env(), bridge._state, panelValue.name, panelValue.owner.panel.v)
'''


def row_at(v):
    """The visible row under a click at panel height v (0 bottom .. 1 top), or None."""
    y = v * HEIGHT
    top = HEIGHT - QUERY_H - 2
    if y >= top or y < FOOTER_H:
        return None
    row = int((top - y) // ROW_H)
    return row if 0 <= row < VISIBLE else None


def render(comp, view):
    panel = comp.op("launcher")
    if panel is None:
        return
    title = panel.op("ui_title")
    title.par.text = view["title"]
    tinted = family_colors.title(view.get("title_family") or "")
    _rgb("bgcolor", title, tinted or FIELD_BG)
    _rgb("fontcolor", title, TEXT if tinted else ACCENT)
    panel.op("ui_query").par.text = view["query"] + "▏"
    for i, (label, detail, selected, *rest) in enumerate(view["rows"]):
        row, det = panel.op("row%d" % i), panel.op("det%d" % i)
        row.par.text = label
        det.par.text = detail
        shade = family_colors.row(rest[0] if rest else "", selected)
        if shade is not None:  # an operator: its family's colour, as in TD's OP menu
            background, text, detail_color = shade
        else:
            background = SELECTED_BG if selected else BG
            text = SELECTED_TEXT if selected else TEXT
            detail_color = ACCENT if selected else DIM
        _rgb("bgcolor", row, background)
        _rgb("fontcolor", row, text)
        _rgb("fontcolor", det, detail_color)
    panel.op("ui_footer").par.text = view["footer"]
    preview, source = panel.op("ui_preview"), panel.op("preview_src")
    if preview is not None and source is not None:
        path = view.get("preview")
        source.par.top = path or ""
        preview.par.display = bool(path)


def has_focus(panel):
    try:
        return bool(panel.panel.focusselect.val)
    except Exception:
        return False


def focus(comp, frames=FOCUS_FRAMES):
    """Give the launcher panel the keyboard; runs again each frame until the panel has it.

    TD hands keys to the panel with the focus, and opening the window does not give it: on macOS
    setForeground() returns False and changes nothing, so typing went nowhere until a click.
    setFocus() does what the click did, and from then on the focused panel takes every key, the network
    editor behind gets none. It is taken at once: waiting for the hotkey's modifiers to be released let
    the first keys reach the network editor. The cost, checked live: a key pressed within about 0.1 s of
    the hotkey, while alt/shift are still on their way up, can be dropped by TD (never sent elsewhere).
    No text field takes the focus:
    a focused field would swallow keys before the Keyboard In DAT sees them and log every keystroke
    into TD's undo."""
    import td  # only inside TouchDesigner

    win, panel = comp.op("launcher_win"), comp.op("launcher")
    if win is None or panel is None or frames <= 0:
        return

    def again():
        td.run("import tdmcp_core.launcher.ui as u; u.focus(op(%r), %d)" % (comp.path, frames - 1), delayFrames=1)

    if not getattr(win, "isOpen", False):
        again()  # open within the same frame on the builds checked; wait in case it is not
        return
    if has_focus(panel):
        return
    win.setForeground()  # brings it forward where the OS allows; harmless where it does not
    panel.setFocus()
    again()  # check on the next frame, and set it again if it did not take


def keys_file(env):
    return os.path.join(env.config.get("repo") or env.root.par.Repo.eval(), "td", "keys.py")
