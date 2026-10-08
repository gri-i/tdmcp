"""Several TouchDesigners, one Claude Code.

The first TD on the base port (Port, 40500) is the hub: Claude Code is registered there. Another TD with
tdmcp finds the base port taken and moves to the next free one (40501...); the hub sees it by asking each
port of the span for its status. Every tool takes an optional `instance` (port, project name or build);
the hub sends such a call on to that TD and returns its answer. Without one, the call runs on the hub.
When the hub closes, the next TD takes the base port over: Claude Code keeps its address.

A ticker (td/ticker.py, an Execute DAT) calls tick() every couple of seconds. Network work happens in a
worker thread (a TD answering its own status request needs its main thread free); its results are used
on the next tick. TouchDesigner objects are only touched on the main thread."""

import json
import socket
import sys
import threading
import time
import urllib.request
import uuid

SPAN = 10                 # the base port and the nine after it
TICK_SECONDS = 2.0
FORWARD_TIMEOUT = 120.0

STATE = sys.__dict__.setdefault("_tdmcp_instances", {})
INSTANCE_ID = STATE.setdefault("id", uuid.uuid4().hex)  # one per TD process, survives code reloads


# -- ports and status ----------------------------------------------------------------------------

def port_free(port):
    """Nobody listens on the port (checked the way the Web Server DAT binds: local and all addresses)."""
    for host in ("127.0.0.1", "0.0.0.0"):
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            sock.bind((host, port))
        except OSError:
            return False
        finally:
            sock.close()
    return True


def fetch_status(port, timeout=0.6):
    try:
        with urllib.request.urlopen("http://127.0.0.1:%d/" % port, timeout=timeout) as response:
            data = json.load(response)
        return data if isinstance(data, dict) else None
    except Exception:
        return None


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
    STATE["results"] = None  # the old picture is about the old port


def next_free(base, current, free=port_free):
    for port in range(base + 1, base + SPAN):
        if port != current and free(port):
            return port
    return None


# -- the tick ------------------------------------------------------------------------------------

def _probe_all(base, probe):
    STATE["results"] = {port: probe(port) for port in range(base, base + SPAN)}
    STATE["probed"] = time.monotonic()
    STATE["worker"] = None


def tick(comp, free=port_free, probe=fetch_status, spawn=None):
    """One step: leave a port another TD holds, take the base port over when it frees up, look around.

    Returns a message when this TD moved, else None."""
    base, listen = base_port(comp), listen_port(comp)
    results = STATE.get("results")
    message = None
    here = (results or {}).get(listen)
    if here and here.get("instance") not in (None, INSTANCE_ID):
        new = next_free(base, listen, free)
        if new is not None:
            set_listen(comp, new)
            message = "port %d belongs to %s; this TouchDesigner listens on %d" % (listen, label(here), new)
    elif listen != base and free(base):
        set_listen(comp, base)
        message = "port %d is free again: this TouchDesigner is the hub now" % base
    if message is None and STATE.get("worker") is None:
        if spawn is None:
            worker = threading.Thread(target=_probe_all, args=(base, probe), daemon=True)
            STATE["worker"] = worker
            worker.start()
        else:
            STATE["worker"] = "pending"
            spawn(lambda: _probe_all(base, probe))
    STATE["base"], STATE["listen"] = base, listen_port(comp)
    return message


def known():
    """TouchDesigners seen on the last look: [{port, instance, label, project, build, hub, me}]."""
    base = STATE.get("base")
    found = []
    for port, status in sorted((STATE.get("results") or {}).items()):
        if not status or status.get("name") != "tdmcp":
            continue
        found.append({
            "port": port, "instance": status.get("instance"), "label": label(status),
            "project": status.get("project"), "build": status.get("td_build"),
            "hub": port == base, "me": status.get("instance") == INSTANCE_ID,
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
