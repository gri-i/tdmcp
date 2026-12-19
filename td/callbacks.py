"""tdmcp: Web Server DAT callbacks.

This Text DAT is synced to td/callbacks.py in the repo. It only bridges
TouchDesigner to the tdmcp_core package and reloads that package whenever its
files change, so code edits apply without touching TD.
"""

# Names TouchDesigner puts into every DAT script (op, ui, ParMode, operator
# classes...), captured before this module adds its own.
_TD_NAMES = [name for name in globals() if not name.startswith("__")]

import json
import os
import sys
import time
import traceback

PACKAGE = "tdmcp_core"
RESCAN_SECONDS = 0.5
LOG_ROWS = 200
BRIDGE = 2  # bump when the shape of the state below changes

# TD re-runs this module whenever the DAT cooks (with Sync to File on, that is
# every request), so module globals do not survive between requests. The state
# lives on `sys` instead, and the TD names are kept from the first, clean run.
_state = sys.__dict__.setdefault("_tdmcp_bridge", {})
if _state.get("bridge") != BRIDGE:
    _state.clear()
    _state.update(bridge=BRIDGE, server=None, stamp=None, checked=0.0, td_names=_TD_NAMES)
_TD_NAMES = _state["td_names"]


def _repo():
    """Where the code comes from: the Repo folder in development, else the code embedded in the
    component (release .tox), unpacked once into a cache folder on this machine."""
    comp = parent()
    repo = comp.par.Repo.eval() if hasattr(comp.par, "Repo") else ""
    if repo and os.path.isdir(os.path.join(repo, "src", PACKAGE)):
        return repo
    code = comp.op("code")
    if code is None or code.op("manifest") is None:
        raise FileNotFoundError("tdmcp: package not found, check the Repo folder parameter: %s" % repo)
    return _unpack(code)


def _unpack(code):
    """Write the embedded files into ~/.tdmcp/cache/<hash>/ (once per distinct code) and return it."""
    import hashlib

    rows = [(code.op(r[0].val), r[1].val) for r in code.op("manifest").rows()[1:]]
    digest = hashlib.sha1()
    for dat, rel in rows:
        digest.update(rel.encode("utf-8") + b"\0" + dat.text.encode("utf-8"))
    target = os.path.join(os.path.expanduser("~"), ".tdmcp", "cache", digest.hexdigest()[:12])
    if _state.get("unpacked") == target and os.path.isdir(target):
        return target
    if not os.path.isfile(os.path.join(target, "src", PACKAGE, "__init__.py")):
        tmp = target + ".part"
        for dat, rel in rows:
            path = os.path.join(tmp, *rel.split("/"))
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(dat.text)
        if os.path.isdir(target):
            import shutil
            shutil.rmtree(target, ignore_errors=True)
        os.replace(tmp, target)
    _state["unpacked"] = target
    return target


def _is_dev():
    comp = parent()
    repo = comp.par.Repo.eval() if hasattr(comp.par, "Repo") else ""
    return bool(repo) and os.path.isdir(os.path.join(repo, "src", PACKAGE))


def _scan(repo):
    """Latest modification time of the package and the agent instructions."""
    latest = 0.0
    for sub in (os.path.join(repo, "src", PACKAGE), os.path.join(repo, "agent")):
        for dirpath, _dirs, files in os.walk(sub):
            for name in files:
                if name.endswith((".py", ".md")):
                    try:
                        latest = max(latest, os.path.getmtime(os.path.join(dirpath, name)))
                    except OSError:
                        pass
    return latest


def _instructions(repo):
    try:
        with open(os.path.join(repo, "agent", "instructions.md"), encoding="utf-8") as fh:
            return fh.read()
    except OSError:
        return ""


def _server():
    now = time.monotonic()
    if _state["server"] is not None and now - _state["checked"] < RESCAN_SECONDS:
        return _state["server"]
    _state["checked"] = now
    repo = _repo()
    src = os.path.join(repo, "src")
    stamp = _scan(repo)
    if _state["server"] is not None and stamp == _state["stamp"] and _state.get("src") == src:
        return _state["server"]

    # Point imports at this repo only, even if the Repo parameter changed.
    previous = _state.get("src")
    if previous and previous != src and previous in sys.path:
        sys.path.remove(previous)
    if src in sys.path:
        sys.path.remove(src)
    sys.path.insert(0, src)
    _state["src"] = src
    for name in list(sys.modules):
        if name == PACKAGE or name.startswith(PACKAGE + "."):
            del sys.modules[name]
    import tdmcp_core.server as server_module

    _state["server"] = server_module.Server(_instructions(repo), capture_console=True)
    _state["repo"] = repo
    comp = parent()
    if hasattr(comp.par, "Version"):
        import tdmcp_core
        if comp.par.Version.eval() != tdmcp_core.VERSION:
            comp.par.Version = tdmcp_core.VERSION
    _state["stamp"] = stamp
    if _state.get("loaded"):
        print("tdmcp: code reloaded")
    _state["loaded"] = True
    return _state["server"]


def _log(kind, name, ms, status):
    table = op("log")
    if table is not None:
        table.appendRow([time.strftime("%H:%M:%S"), kind, name, "%.1f" % ms, status])
        while table.numRows > LOG_ROWS + 1:
            table.deleteRow(1)
    comp = parent()
    if hasattr(comp.par, "Requests"):
        comp.par.Requests = comp.par.Requests.eval() + 1
    if status != "ok" and hasattr(comp.par, "Lasterror"):
        comp.par.Lasterror = "%s %s %s: %s" % (time.strftime("%H:%M:%S"), kind, name, status)
    failed = status != "ok"
    if failed != _state.get("last_failed", False):
        _state["last_failed"] = failed
        _frog()


def _frog():
    """Colour and tooltip of the frog button in TD's top bar."""
    comp = parent()
    try:
        import tdmcp_core
        import tdmcp_core.launcher.toolbar as toolbar
        import tdmcp_core.instances as instances
        state, tip = toolbar.status(
            bool(comp.par.Active.eval()) if hasattr(comp.par, "Active") else True,
            comp.par.Claudecode.eval() if hasattr(comp.par, "Claudecode") else "",
            tdmcp_core.VERSION, instances.listen_port(comp), _state.get("last_failed", False),
            extra=instances.summary())
        toolbar.update(state, tip)
    except Exception:
        print("tdmcp toolbar error:\n" + traceback.format_exc())


def refresh_status():
    """Show in the component whether Claude Code knows this server."""
    comp = parent()
    if not hasattr(comp.par, "Claudecode"):
        return
    try:
        _server()
        import tdmcp_core.claude_link as link
        comp.par.Claudecode = link.describe(int(comp.par.Port.eval()))
    except Exception as exc:
        comp.par.Claudecode = "status unknown: %s" % exc
    _frog()


def setting_changed(par):
    """A setting on the Tdmcp page changed: the installed tdmcp (in /ui) keeps it in ~/.tdmcp."""
    if par.name == "Port":
        refresh_status()
    comp = parent()
    if str(comp.path).startswith("/ui/"):
        try:
            _server()
            import tdmcp_core.settings as settings
            settings.save(comp)
        except Exception:
            print("tdmcp settings error:\n" + traceback.format_exc())


def _defer():
    """A tdmcp saved in the project, while the installed one runs in /ui: leave keys to that one."""
    comp = parent()
    return not str(comp.path).startswith("/ui/") and op("/ui/tdmcp") is not None


def open_launcher():
    """The frog button in TD's top bar."""
    try:
        _server()
        import tdmcp_core.launcher.bridge as launcher_bridge
        launcher_bridge.open_launcher(_env(), _state)
    except Exception:
        print("tdmcp launcher error:\n" + traceback.format_exc())


def handle_key(info, source="keys"):
    """Every key press in TD (from the keys DATs): the launcher hotkey, launcher keys, copy paths."""
    if _defer():
        return
    _ensure_instances()  # a second TD whose server never started still gets its port sorted out
    try:
        _server()
        import tdmcp_core.launcher.bridge as launcher_bridge
        launcher_bridge.handle_key(_env(), info, _state, source)
    except Exception:
        print("tdmcp launcher error:\n" + traceback.format_exc())


def handle_pulse(name):
    """Connect / Disconnect buttons of the component."""
    comp = parent()
    try:
        _server()
        import tdmcp_core.claude_link as link
        if name == "Connect":
            message = link.connect(int(comp.par.Port.eval()), repo=_state.get("repo"))
        elif name == "Disconnect":
            message = link.disconnect()
        elif name == "Update":
            import tdmcp_core.updater as updater
            message = updater.pulse_update(comp, repo=_state.get("repo"))
        else:
            return
    except Exception as exc:
        message = "%s failed: %s" % (name.lower(), exc)
        if hasattr(comp.par, "Lasterror"):
            comp.par.Lasterror = "%s %s" % (time.strftime("%H:%M:%S"), message)
    print("tdmcp: " + message)
    try:
        ui.status = "tdmcp: " + message
    except Exception:
        pass
    refresh_status()


def _ensure_instances():
    """Listening port, Web Server DAT and ticker for several TouchDesigners (older components)."""
    comp = parent()
    if hasattr(comp.par, "Listenport") and comp.op("ticker") is not None:
        return
    try:
        _server()
        import tdmcp_core.instances as instances
        instances.ensure(comp, os.path.join(_state.get("repo") or "", "td", "ticker.py"), dev=_is_dev())
    except Exception:
        print("tdmcp instances setup error:\n" + traceback.format_exc())


def _env():
    import tdmcp_core.env as env_module
    import tdmcp_core.instances as instances

    comp = parent()
    config = {
        "port": instances.listen_port(comp),
        "base_port": int(comp.par.Port.eval()),
        "local_only": bool(comp.par.Localonly.eval()),
        "exec_python": bool(comp.par.Execpython.eval()),
        "repo": _state.get("repo") or "",  # where the code was loaded from (a cache folder in a release)
        "dev": _is_dev(),
    }
    scope = globals()
    return env_module.Env(
        op=op, ui=ui, app=app, project=project, PaneType=PaneType,
        root=comp, config=config, log=_log,
        td_globals={name: scope[name] for name in _TD_NAMES if name in scope},
        absTime=scope.get("absTime"), families=scope.get("families"),
    )


def onHTTPRequest(webServerDAT, request, response):
    _ensure_instances()
    try:
        server = _server()
        return server.handle_http(request, response, _env())
    except Exception as exc:
        tb = traceback.format_exc()
        print("tdmcp error:\n" + tb)
        comp = parent()
        if hasattr(comp.par, "Lasterror"):
            comp.par.Lasterror = "%s server error: %s" % (time.strftime("%H:%M:%S"), exc)
        _state["server"] = None  # reload on the next request
        response["statusCode"] = 500
        response["statusReason"] = "Internal Server Error"
        response["Content-Type"] = "application/json"
        response["data"] = json.dumps({"error": tb[-3000:]})
        return response


def onServerStart(webServerDAT):
    print("tdmcp: listening on http://127.0.0.1:%s/mcp" % webServerDAT.par.port.eval())
    refresh_status()
    try:  # the launcher's keys, panel and window, for components made before stage 6
        _server()
        from tdmcp_core.trace import mark, skipped
        mark("server start %s" % parent().path)
        import tdmcp_core.launcher.ui as launcher_ui
        env = _env()
        launcher_ui.ensure(env, parent(), launcher_ui.keys_file(env))
        mark("launcher ui ensured")
        import tdmcp_core.launcher.toolbar as toolbar
        if not skipped("frog"):
            toolbar.install(parent())
            mark("frog installed")
    except Exception:
        print("tdmcp launcher setup error:\n" + traceback.format_exc())
    _ensure_instances()
    _frog()
    try:
        from tdmcp_core.trace import mark
        mark("server start done")
    except Exception:
        pass


def onServerStop(webServerDAT):
    print("tdmcp: server stopped")
    _frog()


def onWebSocketOpen(webServerDAT, client, uri):
    return


def onWebSocketClose(webServerDAT, client):
    return


def onWebSocketReceiveText(webServerDAT, client, data):
    return


def onWebSocketReceiveBinary(webServerDAT, client, data):
    return


def onWebSocketReceivePing(webServerDAT, client, data):
    return


def onWebSocketReceivePong(webServerDAT, client, data):
    return
