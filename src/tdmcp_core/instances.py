"""Several TouchDesigners, one Claude Code.

The TD on the base port (Port, 40500) is the hub: Claude Code is registered there. Every TD with tdmcp
writes a small file about itself into ~/.tdmcp/instances (port, project, build, process, heartbeat) and
reads the others'. TouchDesigner's Web Server DAT shares a port it finds taken instead of failing (two TDs
on 40500 both listen, one gets every request), so a busy port cannot be seen by binding it: when two TDs
claim the same port, the one that started later moves to the next free port (40501...). When the hub
closes, the next TD takes the base port over and Claude Code keeps its address.

Every tool takes an optional `instance` (port, project name or build); the hub sends such a call on to
that TD over HTTP and returns its answer. Without one, the call runs on the hub. A ticker (td/ticker.py,
an Execute DAT) calls tick() every couple of seconds."""

import json
import os
import sys
import time
import urllib.request
import uuid

SPAN = 10                 # the base port and the nine after it
STALE_SECONDS = 10.0      # a TD whose file was not refreshed for this long is gone
FORWARD_TIMEOUT = 120.0

STATE = sys.__dict__.setdefault("_tdmcp_instances", {})
INSTANCE_ID = STATE.setdefault("id", uuid.uuid4().hex)  # one per TD process, survives code reloads
STARTED = STATE.setdefault("started", time.time())


def folder():
    return os.path.join(os.path.expanduser("~"), ".tdmcp", "instances")


def _pid_alive_nt(pid):
    """Check whether a Windows PID is running without calling os.kill(pid, 0), which sends CTRL_C_EVENT."""
    import ctypes
    PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
    STILL_ACTIVE = 259
    ERROR_ACCESS_DENIED = 5
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.OpenProcess.argtypes = [ctypes.c_uint32, ctypes.c_int, ctypes.c_uint32]
    kernel32.OpenProcess.restype = ctypes.c_void_p
    kernel32.GetExitCodeProcess.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint32)]
    kernel32.GetExitCodeProcess.restype = ctypes.c_int
    kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
    kernel32.CloseHandle.restype = ctypes.c_int
    handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    if not handle:
        return ctypes.get_last_error() == ERROR_ACCESS_DENIED
    try:
        code = ctypes.c_uint32()
        if not kernel32.GetExitCodeProcess(handle, ctypes.byref(code)):
            return False
        return code.value == STILL_ACTIVE
    finally:
        kernel32.CloseHandle(handle)


def pid_alive(pid):
    try:
        pid = int(pid)
    except (ValueError, TypeError):
        return False
    if pid <= 0:
        return False
    if pid == os.getpid():
        return True
    if os.name == "nt":
        return _pid_alive_nt(pid)
    try:
        os.kill(pid, 0)
        return True
    except PermissionError:
        return True
    except OSError:
        return False


def base_port(comp):
    return int(comp.par.Port.eval())


def listen_port(comp):
    """The port this TD's server is on: Listenport when tdmcp moved it, else the base port."""
    moved = int(comp.par.Listenport.eval()) if hasattr(comp.par, "Listenport") else 0
    return moved or base_port(comp)


def label(status):
    """'NewProject.1 · 2025.32820'."""
    name = str(status.get("project") or "?")
    if name.endswith(".toe"):
        name = name[:-4]
    return "%s · %s" % (name, status.get("td_build") or "?")


# -- the component -------------------------------------------------------------------------------------

def ensure(comp, ticker_file=None, dev=False):
    """Listenport parameter, the Web Server DAT listening on it and the ticker (components made before
    stage 9). ticker_file: td/ticker.py; followed in development, copied in a release."""
    if not hasattr(comp.par, "Listenport"):
        page = next((p for p in comp.customPages if p.name == "Tdmcp"), None) or comp.appendCustomPage("Tdmcp")
        made = page.appendInt("Listenport", label="Listening on (auto, 0 = Port)")[0]
        made.default = made.val = 0
    server = comp.op("webserver")
    want = "parent().par.Listenport or parent().par.Port"
    if server is not None and server.par.port.expr != want:
        server.par.port.expr = want
    if ticker_file and comp.op("ticker") is None:
        import td  # only inside TouchDesigner
        ticker = comp.create(td.executeDAT, "ticker")
        ticker.nodeX, ticker.nodeY = 600, -300
        if dev:
            ticker.par.file = ticker_file
            ticker.par.syncfile = True
        else:
            with open(ticker_file, encoding="utf-8") as fh:
                ticker.text = fh.read()
        for name in ("framestart", "active"):
            if hasattr(ticker.par, name):
                setattr(ticker.par, name, True)


def set_listen(comp, port):
    comp.par.Listenport = 0 if port == base_port(comp) else port


def read_all(where=None, now=None, alive=pid_alive):
    """Live TDs from the instance files, oldest start first; stale files are removed."""
    where = where or folder()
    now = time.time() if now is None else now
    found = []
    try:
        names = os.listdir(where)
    except OSError:
        return found
    for name in names:
        if not name.endswith(".json"):
            continue
        path = os.path.join(where, name)
        try:
            with open(path, encoding="utf-8") as fh:
                data = json.load(fh)
        except (OSError, ValueError):
            continue
        if now - float(data.get("heartbeat", 0)) > STALE_SECONDS or not alive(data.get("pid")):
            try:
                os.remove(path)
            except OSError:
                pass
            continue
        found.append(data)
    found.sort(key=lambda d: (float(d.get("started", 0)), d.get("instance", "")))
    return found


def write_own(info, port, base, where=None, now=None):
    where = where or folder()
    os.makedirs(where, exist_ok=True)
    data = dict(info, instance=INSTANCE_ID, pid=os.getpid(), port=port, base=base, started=STARTED,
                heartbeat=time.time() if now is None else now, name="tdmcp")
    path = os.path.join(where, INSTANCE_ID + ".json")
    tmp = path + ".part"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(data, fh)
    os.replace(tmp, path)
    return data


def remove_own(where=None):
    try:
        os.remove(os.path.join(where or folder(), INSTANCE_ID + ".json"))
    except OSError:
        pass


def tick(comp, info, where=None, now=None, alive=pid_alive):
    """One step. info: {project, td_build}. Returns a message when this TD changed port, else None."""
    base, listen = base_port(comp), listen_port(comp)
    others = [d for d in read_all(where, now, alive) if d.get("instance") != INSTANCE_ID]
    taken = {int(d.get("port", 0)) for d in others}
    message = None
    rival = next((d for d in others if int(d.get("port", 0)) == listen), None)
    older = rival is not None and (float(rival.get("started", 0)), rival.get("instance", "")) < (STARTED, INSTANCE_ID)
    if older:
        new = next((p for p in range(base + 1, base + SPAN) if p not in taken), None)
        if new is not None:
            set_listen(comp, new)
            message = "port %d belongs to %s (started earlier); this TouchDesigner listens on %d" % (
                listen, label(rival), new)
    elif listen != base and base not in taken:
        set_listen(comp, base)
        message = "port %d is free again: this TouchDesigner is the hub now" % base
    me = write_own(info, listen_port(comp), base, where, now)
    STATE["others"], STATE["me"], STATE["base"], STATE["listen"] = others, me, base, listen_port(comp)
    return message


def ensure_once(env):
    """ensure() from the package itself (an HTTP request, a key press): components whose callbacks DAT
    predates stage 9 never call it. Once per component and TD process."""
    comp = getattr(env, "root", None)
    config = getattr(env, "config", None) or {}
    if comp is None or "repo" not in config:  # not inside a real component (tests, fakes)
        return
    key = "ensured:%s" % getattr(comp, "path", id(comp))
    if STATE.get(key):
        return
    STATE[key] = True
    repo = config.get("repo") or ""
    try:
        ensure(comp, os.path.join(repo, "td", "ticker.py") if repo else None, dev=bool(config.get("dev")))
    except Exception as exc:
        print("tdmcp: instances setup failed: %s" % exc)


def heartbeat(comp, every=2.0):
    """What the ticker calls: tick() every couple of seconds, the frog's tooltip when the picture changes.
    Needs only TouchDesigner's td module, not the callbacks DAT."""
    now = time.monotonic()
    if now - STATE.get("beat", 0.0) < every:
        return
    STATE["beat"] = now
    try:
        import td  # only inside TouchDesigner
        from .server import parse_build
        before = summary()
        from .trace import mark
        mark("heartbeat")
        message = tick(comp, {"project": td.project.name, "td_build": parse_build(td.app)[0]})
        mark("heartbeat: tick")
        try:
            from .launcher import library, places
            journal = os.path.join(library.folder_of(comp), library.JOURNAL)
            library.migrate(places.recent_file(), journal)
            library.remember(journal, os.path.join(str(td.project.folder), str(td.project.name)),
                             parse_build(td.app)[0])
        except Exception:
            pass
        try:
            from .launcher import backup
            saved = backup.tick(comp, STATE.setdefault("backup", {}))
            if saved:
                print("tdmcp: autosaved /project1 to %s" % saved)
        except Exception as exc:
            if not STATE.get("backup_error"):
                STATE["backup_error"] = True
                print("tdmcp: autosave failed: %s" % exc)
        try:
            from . import boot, install
            if boot.is_app_level(comp):
                name = str(td.project.name)
                if STATE.get("project_seen") != name:  # Windows keeps the process when another project opens
                    STATE["project_seen"] = name
                    quiet = boot.quiet_project_copies(td.op("/"), comp)
                    if quiet:
                        print("tdmcp: switched off the tdmcp saved in this project (%s)" % ", ".join(quiet))
            else:
                repo = sys.__dict__.get("_tdmcp_bridge", {}).get("repo") or ""
                if repo:
                    install.offer(comp, STATE, repo)
        except Exception as exc:
            if not STATE.get("install_error"):
                STATE["install_error"] = True
                print("tdmcp: install check failed: %s" % exc)
        if message:
            print("tdmcp: " + message)
        mark("heartbeat: journal, backup")
        if message or summary() != before:
            refresh_frog(comp)
            mark("heartbeat: frog")
        STATE.pop("beat_error", None)
    except Exception:
        if not STATE.get("beat_error"):  # once, not every two seconds
            import traceback
            STATE["beat_error"] = True
            print("tdmcp instances error:\n" + traceback.format_exc())


def refresh_frog(comp):
    from . import VERSION
    from .launcher import toolbar
    par = comp.par
    state, tip = toolbar.status(
        bool(par.Active.eval()) if hasattr(par, "Active") else True,
        par.Claudecode.eval() if hasattr(par, "Claudecode") else "",
        VERSION, listen_port(comp), False, extra=summary())
    toolbar.update(state, tip)


def known():
    """TouchDesigners seen on the last tick, this one included: [{port, instance, label, project, build, hub,
    me}], by port."""
    base = STATE.get("base")
    rows = list(STATE.get("others") or [])
    if STATE.get("me"):
        rows.append(STATE["me"])
    found = []
    for data in sorted(rows, key=lambda d: int(d.get("port", 0))):
        port = int(data.get("port", 0))
        found.append({
            "port": port, "instance": data.get("instance"), "label": label(data),
            "project": data.get("project"), "build": data.get("td_build"),
            "hub": port == base, "me": data.get("instance") == INSTANCE_ID,
        })
    return found


def summary():
    """Lines for the frog's tooltip and Settings: how many TDs, which one is the hub."""
    found = known()
    if len(found) < 2:
        return []
    lines = ["TouchDesigners: %d" % len(found)]
    for item in found:
        lines.append("%s %d %s%s" % ("hub" if item["hub"] else "   ", item["port"], item["label"],
                                     " (this one)" if item["me"] else ""))
    return lines


# -- choosing and forwarding -------------------------------------------------------------------------

class InstanceError(Exception):
    pass


def resolve(text, found=None):
    """An instance by port, project name or build ('40501', 'dev', '32820')."""
    found = known() if found is None else found
    if not found:
        raise InstanceError("no other TouchDesigner with tdmcp is known yet; list_instances shows them")
    text = str(text).strip()
    if text.isdigit():
        exact = [i for i in found if i["port"] == int(text)]
        if exact:
            return exact[0]
    low = text.lower()
    matches = [i for i in found if low in i["label"].lower()]
    if len(matches) == 1:
        return matches[0]
    choices = "; ".join("%d: %s" % (i["port"], i["label"]) for i in found)
    if not matches:
        raise InstanceError("no TouchDesigner matches %r; known: %s" % (text, choices))
    raise InstanceError("%r matches several TouchDesigners; use the port: %s" % (text, choices))


def forward(port, tool, arguments, opener=None):
    """Run a tool on another TD and return its MCP result."""
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                       "params": {"name": tool, "arguments": arguments}}).encode("utf-8")
    request = urllib.request.Request("http://127.0.0.1:%d/mcp" % port, data=body,
                                     headers={"Content-Type": "application/json"})
    opener = opener or (lambda req: urllib.request.urlopen(req, timeout=FORWARD_TIMEOUT))
    try:
        with opener(request) as response:
            reply = json.load(response)
    except Exception as exc:
        raise InstanceError("TouchDesigner on port %d did not answer: %s" % (port, exc))
    if "error" in reply:
        raise InstanceError("TouchDesigner on port %d: %s" % (port, reply["error"].get("message")))
    return reply["result"]


def describe():
    """Text of list_instances."""
    found = known()
    if len(found) < 2:
        return "only this TouchDesigner runs tdmcp (port %s)" % STATE.get("listen", "?")
    lines = ["port   role  TouchDesigner (project · build)"]
    for item in found:
        lines.append("%-6d %-5s %s%s" % (item["port"], "hub" if item["hub"] else "", item["label"],
                                         "  <- this one" if item["me"] else ""))
    lines.append("Calls go to the hub unless they name another: instance = port, project name or build.")
    return "\n".join(lines)
