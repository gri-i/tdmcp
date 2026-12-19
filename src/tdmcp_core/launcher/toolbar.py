"""The frog button in TouchDesigner's top bar: opens the launcher, shows the connection state.

It sits in the bar with the palette button, right before "Pane Layout". That bar is TD's own interface
(/ui), not the project, so the button is put back on every server start and hides itself when its tdmcp
component is gone. Nothing else in /ui is touched.
"""

import base64
import os

from . import frog_icons

BAR = "/ui/dialogs/bookmark_bar"
ROW = "emptypanel"          # the panel the bar's buttons hang off, left to right by alignorder
NAME = "tdmcp_frog"
ORDER = 1.5                 # divider is 1, the "Pane Layout" label 2
SIZE = (20, 18)             # the palette button's size
STATES = ("ok", "error", "off")


def icons_dir():
    return os.path.join(os.path.expanduser("~"), ".tdmcp", "icons")


def write_icons(folder=None):
    """The three PNGs on disk (a Movie File In TOP needs files). Rewritten only when they differ."""
    folder = folder or icons_dir()
    os.makedirs(folder, exist_ok=True)
    for state in STATES:
        data = base64.b64decode(frog_icons.PNG[state])
        path = os.path.join(folder, "frog_%s.png" % state)
        try:
            with open(path, "rb") as fh:
                if fh.read() == data:
                    continue
        except OSError:
            pass
        with open(path, "wb") as fh:
            fh.write(data)
    return folder


def status(active, claude_line, version, port, last_failed=False, extra=()):
    """(state, tooltip). ok: server on and an AI client connected to this port; off: server off;
    error: anything else (not connected, another port, the last request failed)."""
    raw = (claude_line or "").strip()
    bare = raw.split(": ", 1)[1] if raw.startswith(("Claude Code: ", "AI: ")) else raw
    display = raw if raw.startswith(("Claude Code: ", "AI: ")) else ("AI: %s" % (bare or "?"))
    if not active:
        return "off", "tdmcp %s — server off (port %s)\n%s" % (version, port, display)
    connected = bare.startswith("connected")
    state = "ok" if connected and not last_failed else "error"
    lines = ["tdmcp %s — port %s" % (version, port), display if raw else "AI: status unknown"]
    if last_failed:
        lines.append("last request failed: see Last error")
    lines.extend(extra)  # the other TouchDesigners, when there are any
    lines.append("click: launcher")
    return state, "\n".join(lines)


def install(comp, folder=None):
    """Create the button if missing (and repair it). Returns it, or None when TD has no such bar."""
    import td  # only inside TouchDesigner

    bar = td.op(BAR)
    row = bar.op(ROW) if bar is not None else None
    if row is None:
        return None
    folder = write_icons(folder)
    button = bar.op(NAME)
    if button is None:
        button = bar.create(td.containerCOMP, NAME)
        button.nodeX, button.nodeY = row.nodeX + 200, row.nodeY - 600
    button.par.w, button.par.h = SIZE
    button.par.alignorder = ORDER
    button.par.cursor = "linkselect"
    button.par.bgalpha = 0
    if not any(c.owner.path == row.path for c in button.inputCOMPConnectors[0].connections):
        button.inputCOMPConnectors[0].connect(row)

    state = button.op("state") or button.create(td.textDAT, "state")
    if not state.text.strip():
        state.text = "error"
    help_dat = button.op("help") or button.create(td.textDAT, "help")  # the panel's helpdat is ./help
    image = button.op("icon") or button.create(td.moviefileinTOP, "icon")
    image.par.file.expr = (
        "%r + '/frog_' + ('off' if not (op(%r) and op(%r).par.Active) else op('state').text.strip() or 'error') "
        "+ '.png'" % (folder.replace(os.sep, "/"), comp.path, comp.path))
    # an expression: a constant path is rewritten to a bare name when the project is saved, and a bare
    # name resolves next to the button, not inside it
    button.par.top.expr = "me.op('icon')"
    button.par.topfill = "best"
    button.par.topsmoothness = "mipmap"
    button.par.display.expr = "op(%r) is not None" % comp.path  # tdmcp deleted: the button goes quiet

    click = button.op("click") or button.create(td.panelexecuteDAT, "click")
    click.par.panelvalue = "lselect"
    click.par.offtoon = True
    click.text = (
        "def onOffToOn(panelValue):\n"
        "    comp = op(%r)\n"
        "    if comp is not None and comp.op('callbacks') is not None:\n"
        "        comp.op('callbacks').module.open_launcher()\n" % comp.path)
    help_dat.text = help_dat.text or "tdmcp"
    return button


def update(state, tooltip):
    """Set the frog's colour and tooltip; quiet when the button is not there."""
    import td

    button = td.op(BAR + "/" + NAME)
    if button is None:
        return
    if button.op("state") is not None and button.op("state").text.strip() != state:
        button.op("state").text = state
    if button.op("help") is not None and button.op("help").text != tooltip:
        button.op("help").text = tooltip


def remove():
    import td

    button = td.op(BAR + "/" + NAME)
    if button is not None:
        button.destroy()
