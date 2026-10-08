"""Glue between TD's Keyboard In DAT and the Launcher; called from td/callbacks.py for every key press."""

from .. import claude_link
from . import hotkey, ui
from .core import Launcher
from .td_context import TDContext

COPY_PATHS = ("c", frozenset({"cmd", "shift"}))
COPY_PATHS_WIN = ("c", frozenset({"ctrl", "shift"}))


def _status(env, message):
    print("tdmcp: " + message)
    try:
        env.ui.status = "tdmcp: " + message
    except Exception:
        pass


def open_launcher(env, state, win=None, mode="root"):
    """Open the launcher at its root page (the hotkey, the frog button in TD's top bar) or at one tool."""
    comp = env.root
    win = win or ui.ensure(env, comp, ui.keys_file(env))
    context = TDContext(env, claude_link)
    launcher = Launcher(context)
    if mode != "root":
        launcher.enter_mode(mode)
    elif context.first_open():  # the very first time: how to start, once
        launcher.open_help("start", back=("root", "", 0, 0))
    state["launcher"] = launcher
    ui.render(comp, launcher.view())
    win.par.winopen.pulse()
    ui.focus(comp)  # takes the keyboard as soon as it can, trying again for a few frames


def _warn_once(env, state, key, message):
    if state.get(key) != message:
        state[key] = message
        _status(env, message)


def hotkeys(env, state):
    """[(parameter, mode, parsed hotkey)] of the launcher and its tools that are on; wrong values warn once."""
    comp = env.root
    found = []
    for par_name, mode, label, _mac, _win in hotkey.TOOLS:
        par = getattr(comp.par, par_name, None)
        text = par.eval() if par is not None else ""
        warning = "hotkey_warning" if par_name == "Hotkey" else "hotkey_warning_" + par_name
        try:
            spec = hotkey.spec_for(text, par_name)
        except ValueError as exc:
            _warn_once(env, state, warning, "%s hotkey: %s" % (label.lower(), exc))
            continue
        state.pop(warning, None)
        if spec is not None:
            found.append((par_name, mode, spec))
    return found


def _check_clash(env, state, par_name, spec):
    clash = hotkey.conflict(spec)
    key = "hotkey_clash" if par_name == "Hotkey" else "hotkey_clash_" + par_name
    if clash is None:
        state.pop(key, None)
        return
    label = hotkey.PARS[par_name][1]
    par = getattr(env.root.par, par_name, None)
    value = hotkey.effective(par.eval() if par is not None else "", par_name)
    _warn_once(env, state, key, "%s hotkey %s is also TouchDesigner's %s, which takes the keyboard; set another "
                                "in %s" % (label.lower(), value, clash, "Launcher hotkey" if par_name == "Hotkey"
                                           else label + " hotkey"))


def handle_click(env, state, button, v):
    """A click in the launcher window: lselect selects the row, rselect lists the row's actions."""
    launcher = state.get("launcher")
    row = ui.row_at(v)
    if launcher is None or row is None or not launcher.select_visible(row):
        return
    if button == "rselect":
        launcher.open_actions()
    ui.render(env.root, launcher.view())


def handle_key(env, info, state, source="keys"):
    """info: TD's KeyboardInDATInfo (key, character, ctrl, cmd, alt, shift, state).

    source: "keys" (TD's main window) or "keys_launcher" (the launcher window)."""
    comp = env.root
    from .. import instances
    instances.ensure_once(env)  # a second TD whose server shares a port still gets its own sorted out
    win = ui.ensure(env, comp, ui.keys_file(env))
    mods = hotkey.pressed_mods(ctrl=info.ctrl, cmd=getattr(info, "cmd", False), alt=info.alt, shift=info.shift)
    launcher = state.get("launcher")
    is_open = bool(getattr(win, "isOpen", False))

    if is_open and launcher is not None:
        if source != "keys_launcher":
            return  # the main window still has the keyboard; its keys are not meant for the launcher
        if mods:  # a tool's hotkey while the launcher is open switches to that tool
            for par_name, mode, spec in hotkeys(env, state):
                if hotkey.matches(spec, info.key, mods):
                    if mode == "root":
                        launcher.open()
                    else:
                        launcher.enter_mode(mode)
                    ui.render(comp, launcher.view())
                    return
        close = launcher.key(info.key, getattr(info, "character", ""), ctrl=info.ctrl,
                             cmd=getattr(info, "cmd", False), alt=info.alt, shift=info.shift)
        if close:
            win.par.winclose.pulse()
            state["launcher"] = None
        else:
            ui.render(comp, launcher.view())
        return

    for par_name, mode, spec in hotkeys(env, state):
        if hotkey.matches(spec, info.key, mods):
            _check_clash(env, state, par_name, spec)  # once per value; the launcher still opens
            open_launcher(env, state, win, mode)
            return
    if hotkey.matches(COPY_PATHS, info.key, mods) or hotkey.matches(COPY_PATHS_WIN, info.key, mods):
        _status(env, TDContext(env).copy_paths())
