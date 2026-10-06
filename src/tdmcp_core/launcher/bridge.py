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


def open_launcher(env, state, win=None):
    """Open the launcher at its root page (the hotkey, the frog button in TD's top bar)."""
    comp = env.root
    win = win or ui.ensure(env, comp, ui.keys_file(env))
    launcher = Launcher(TDContext(env, claude_link))
    state["launcher"] = launcher
    ui.render(comp, launcher.view())
    win.par.winopen.pulse()
    # the window exists only from the next frame on; then take focus away from the network editor
    env.lookup("run")("import tdmcp_core.launcher.ui as u; u.focus(op(%r))" % comp.path, delayFrames=1)


def handle_key(env, info, state, source="keys"):
    """info: TD's KeyboardInDATInfo (key, character, ctrl, cmd, alt, shift, state).

    source: "keys" (TD's main window) or "keys_launcher" (the launcher window)."""
    comp = env.root
    win = ui.ensure(env, comp, ui.keys_file(env))
    mods = hotkey.pressed_mods(ctrl=info.ctrl, cmd=getattr(info, "cmd", False), alt=info.alt, shift=info.shift)
    launcher = state.get("launcher")
    is_open = bool(getattr(win, "isOpen", False))

    if is_open and launcher is not None:
        if source != "keys_launcher":
            return  # the main window still has the keyboard; its keys are not meant for the launcher
        close = launcher.key(info.key, getattr(info, "character", ""), ctrl=info.ctrl,
                             cmd=getattr(info, "cmd", False), alt=info.alt, shift=info.shift)
        if close:
            win.par.winclose.pulse()
            state["launcher"] = None
        else:
            ui.render(comp, launcher.view())
        return

    try:
        spec = hotkey.parse(hotkey.effective(comp.par.Hotkey.eval()))
    except ValueError as exc:
        message = "launcher hotkey: %s" % exc
        if state.get("hotkey_warning") != message:  # once per wrong value, not on every key press
            state["hotkey_warning"] = message
            _status(env, message)
        return
    state.pop("hotkey_warning", None)
    if hotkey.matches(spec, info.key, mods):
        open_launcher(env, state, win)
    elif hotkey.matches(COPY_PATHS, info.key, mods) or hotkey.matches(COPY_PATHS_WIN, info.key, mods):
        _status(env, TDContext(env).copy_paths())
