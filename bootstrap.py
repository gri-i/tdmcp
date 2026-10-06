"""Create the tdmcp component in the open TouchDesigner project.

Run once in the Textport (Dialogs > Textport and DATs), as one line:

    TDMCP_REPO = '/path/to/tdmcp'; exec(open(TDMCP_REPO + '/bootstrap.py').read())

Running it again rebuilds the component from scratch.
"""

import os

DEFAULT_PORT = 40500


def _tdmcp_bootstrap(repo):
    repo = os.path.abspath(os.path.expanduser(repo))
    callbacks_file = os.path.join(repo, "td", "callbacks.py")
    if not os.path.isfile(callbacks_file) or not os.path.isfile(os.path.join(repo, "td", "parexec.py")):
        raise FileNotFoundError("tdmcp: not a tdmcp repo: %s" % repo)

    host = op("/project1") or op("/")
    old = host.op("tdmcp")
    port = DEFAULT_PORT
    if old is not None:
        if hasattr(old.par, "Port"):
            port = int(old.par.Port.eval())
        old.destroy()

    comp = host.create(baseCOMP, "tdmcp")
    comp.nodeX, comp.nodeY = -800, 300
    comp.color = (0.12, 0.32, 0.5)
    comp.comment = "tdmcp: MCP server for Claude Code"

    page = comp.appendCustomPage("Tdmcp")
    active = page.appendToggle("Active", label="Server active")[0]
    active.default = True
    active.val = True
    port_par = page.appendInt("Port", label="Port")[0]
    port_par.min, port_par.max = 1024, 65535
    port_par.clampMin = port_par.clampMax = True
    port_par.default = DEFAULT_PORT
    port_par.val = port
    local = page.appendToggle("Localonly", label="Local only")[0]
    local.default = True
    local.val = True
    py = page.appendToggle("Execpython", label="Allow Python execution")[0]
    py.default = True
    py.val = True
    repo_par = page.appendFolder("Repo", label="Repo folder")[0]
    repo_par.val = repo
    page.appendPulse("Connect", label="Connect Claude Code")
    page.appendPulse("Disconnect", label="Disconnect Claude Code")
    for name, label in (("Claudecode", "Claude Code"), ("Lasterror", "Last error")):
        status = page.appendStr(name, label=label)[0]
        status.readOnly = True
    requests = page.appendInt("Requests", label="Requests")[0]
    requests.readOnly = True

    callbacks = comp.create(textDAT, "callbacks")
    callbacks.nodeX, callbacks.nodeY = 0, 0
    callbacks.par.file = callbacks_file
    if hasattr(callbacks.par, "syncfile"):
        callbacks.par.syncfile = True
    else:
        callbacks.text = open(callbacks_file, encoding="utf-8").read()

    parexec = comp.create(parameterexecuteDAT, "parexec")
    parexec.nodeX, parexec.nodeY = 0, -300
    parexec.par.file = os.path.join(repo, "td", "parexec.py")
    if hasattr(parexec.par, "syncfile"):
        parexec.par.syncfile = True
    parexec.par.op = comp.path
    parexec.par.pars = "Connect Disconnect Port"
    for flag in ("valuechange", "onpulse"):
        if hasattr(parexec.par, flag):
            setattr(parexec.par, flag, True)

    log = comp.create(tableDAT, "log")
    log.nodeX, log.nodeY = 0, -150
    log.clear()
    log.appendRow(["time", "kind", "name", "ms", "status"])

    server = comp.create(webserverDAT, "webserver")
    server.nodeX, server.nodeY = 200, 0
    for docked in list(getattr(server, "docked", [])):
        docked.destroy()  # TD adds its own callbacks DAT; ours is the synced one
    server.par.callbacks = callbacks.name
    server.par.port.expr = "parent().par.Port"
    if hasattr(server.par, "localaddress"):
        server.par.localaddress.expr = "'127.0.0.1' if parent().par.Localonly else ''"
    server.par.active.expr = "parent().par.Active"

    print("tdmcp: component created at %s, MCP endpoint http://127.0.0.1:%d/mcp" % (comp.path, port))
    return comp


if not globals().get("TDMCP_REPO"):
    raise NameError("tdmcp: set TDMCP_REPO to the repo folder before running bootstrap.py")
_tdmcp_bootstrap(TDMCP_REPO)
