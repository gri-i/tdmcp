"""Create the tdmcp component in the open TouchDesigner project (development install).

Run once in the Textport (Dialogs > Textport and DATs), as one line:

    TDMCP_REPO = '/path/to/tdmcp'; exec(open(TDMCP_REPO + '/bootstrap.py').read())

The component then loads its code from that folder and reloads it whenever a file changes. Running it
again rebuilds the component from scratch. scripts/build_release.py uses the same function with
embed=True to make release/tdmcp.tox, which carries its code inside and needs no folder.
"""

import os

DEFAULT_PORT = 40500
EMBED_DIRS = (("src/tdmcp_core", (".py",)), ("agent", (".md",)), ("td", (".py",)), ("skills", (".md",)))
EMBED_FILES = ("bootstrap.py",)  # an installed tdmcp builds its component with it
WATCH = "Connect Disconnect Update Port Active Localonly Execpython Hotkey* Autosave Libraryfolder"  # settings.WATCH


def _tdmcp_version(repo):
    for line in open(os.path.join(repo, "src", "tdmcp_core", "__init__.py"), encoding="utf-8"):
        if line.startswith("VERSION"):
            return line.split("=", 1)[1].strip().strip("\"'")
    return "?"


def _tdmcp_files(repo):
    """(relative path, text) of every file the component needs to run without the repo."""
    files = []
    for folder, suffixes in EMBED_DIRS:
        for dirpath, dirnames, names in os.walk(os.path.join(repo, folder)):
            dirnames[:] = sorted(d for d in dirnames if not d.startswith((".", "__")))
            for name in sorted(names):
                if name.endswith(suffixes):
                    path = os.path.join(dirpath, name)
                    with open(path, encoding="utf-8") as fh:
                        files.append((os.path.relpath(path, repo).replace(os.sep, "/"), fh.read()))
    for name in EMBED_FILES:
        with open(os.path.join(repo, name), encoding="utf-8") as fh:
            files.append((name, fh.read()))
    return files


def _tdmcp_text_dat(comp, name, repo, rel, embed, x, y):
    dat = comp.create(textDAT, name)
    dat.nodeX, dat.nodeY = x, y
    path = os.path.join(repo, *rel.split("/"))
    if embed:
        with open(path, encoding="utf-8") as fh:
            dat.text = fh.read()
    else:
        dat.par.file = path
        dat.par.syncfile = True
    return dat


def _tdmcp_bootstrap(repo, host=None, embed=False, name="tdmcp"):
    repo = os.path.abspath(os.path.expanduser(repo))
    for rel in ("td/callbacks.py", "td/parexec.py", "td/keys.py", "td/ticker.py", "src/tdmcp_core/__init__.py"):
        if not os.path.isfile(os.path.join(repo, *rel.split("/"))):
            raise FileNotFoundError("tdmcp: not a tdmcp repo (missing %s): %s" % (rel, repo))
    version = _tdmcp_version(repo)

    host = host or op("/project1") or op("/")
    old = host.op(name)
    port = DEFAULT_PORT
    if old is not None:
        if hasattr(old.par, "Port"):
            port = int(old.par.Port.eval())
        old.destroy()

    comp = host.create(baseCOMP, name)
    comp.nodeX, comp.nodeY = -800, 300
    comp.color = (0.12, 0.32, 0.5)
    comp.comment = "tdmcp %s: MCP server for Claude Code and the launcher" % version

    page = comp.appendCustomPage("Tdmcp")
    active = page.appendToggle("Active", label="Server active")[0]
    active.default = active.val = True
    port_par = page.appendInt("Port", label="Port")[0]
    port_par.min, port_par.max = 1024, 65535
    port_par.clampMin = port_par.clampMax = True
    port_par.default = DEFAULT_PORT
    port_par.val = port
    listen = page.appendInt("Listenport", label="Listening on (auto, 0 = Port)")[0]
    listen.default = listen.val = 0  # another TD already on Port: tdmcp moves this one to the next free port
    local = page.appendToggle("Localonly", label="Local only")[0]
    local.default = local.val = True
    py = page.appendToggle("Execpython", label="Allow Python execution")[0]
    py.default = py.val = True
    hotkey = page.appendStr("Hotkey", label="Launcher hotkey")[0]
    hotkey.default = hotkey.val = ""  # empty: alt+shift+k on macOS, ctrl+shift+space on Windows
    repo_par = page.appendFolder("Repo", label="Repo folder (development)")[0]
    repo_par.val = "" if embed else repo
    page.appendPulse("Connect", label="Connect AI clients")
    page.appendPulse("Disconnect", label="Disconnect AI clients")
    page.appendPulse("Update", label="Check / update tdmcp")
    for par_name, label in (("Claudecode", "AI clients"), ("Lasterror", "Last error"), ("Version", "Version")):
        status = page.appendStr(par_name, label=label)[0]
        status.readOnly = True
    comp.par.Version.val = version
    requests = page.appendInt("Requests", label="Requests")[0]
    requests.readOnly = True

    callbacks = _tdmcp_text_dat(comp, "callbacks", repo, "td/callbacks.py", embed, 0, 0)
    parexec_text = _tdmcp_text_dat(comp, "parexec_text", repo, "td/parexec.py", embed, 0, -450)
    parexec = comp.create(parameterexecuteDAT, "parexec")
    parexec.nodeX, parexec.nodeY = 0, -300
    parexec.text = parexec_text.text
    if not embed:  # in development the DAT follows the file
        parexec.par.file = parexec_text.par.file.eval()
        parexec.par.syncfile = True
    parexec_text.destroy()
    parexec.par.op = comp.path
    parexec.par.pars = WATCH
    parexec.par.valuechange = parexec.par.onpulse = True

    ticker_text = _tdmcp_text_dat(comp, "ticker_text", repo, "td/ticker.py", embed, 600, -450)
    ticker = comp.create(executeDAT, "ticker")
    ticker.nodeX, ticker.nodeY = 600, -300
    ticker.text = ticker_text.text
    if not embed:
        ticker.par.file = ticker_text.par.file.eval()
        ticker.par.syncfile = True
    ticker_text.destroy()
    for flag in ("framestart", "active"):
        if hasattr(ticker.par, flag):
            setattr(ticker.par, flag, True)

    log = comp.create(tableDAT, "log")
    log.nodeX, log.nodeY = 0, -150
    log.clear()
    log.appendRow(["time", "kind", "name", "ms", "status"])

    if embed:  # the code itself, unpacked by the callbacks DAT into a cache folder on first use
        code = comp.create(baseCOMP, "code")
        code.nodeX, code.nodeY = 200, -450
        code.comment = "tdmcp %s source, unpacked on first use" % version
        manifest = code.create(tableDAT, "manifest")
        manifest.clear()
        manifest.appendRow(["dat", "path"])
        for index, (rel, text) in enumerate(_tdmcp_files(repo)):
            dat = code.create(textDAT, "f%03d" % index)
            dat.text = text
            dat.nodeX, dat.nodeY = (index % 10) * 160, -(index // 10) * 120
            manifest.appendRow([dat.name, rel])

    server = comp.create(webserverDAT, "webserver")
    server.nodeX, server.nodeY = 200, 0
    for docked in list(getattr(server, "docked", [])):
        docked.destroy()  # TD adds its own callbacks DAT; ours is the one above
    server.par.callbacks = callbacks.name
    server.par.port.expr = "parent().par.Listenport or parent().par.Port"
    if hasattr(server.par, "localaddress"):
        server.par.localaddress.expr = "'127.0.0.1' if parent().par.Localonly else ''"
    server.par.active.expr = "parent().par.Active"

    print("tdmcp %s: component created at %s (%s), MCP endpoint http://127.0.0.1:%d/mcp" % (
        version, comp.path, "embedded code" if embed else "code from " + repo, port))
    return comp


if globals().get("TDMCP_BUILD_ONLY"):
    pass  # scripts/build_release.py only wants the functions
elif not globals().get("TDMCP_REPO"):
    raise NameError("tdmcp: set TDMCP_REPO to the repo folder before running bootstrap.py")
else:
    _tdmcp_bootstrap(TDMCP_REPO)
