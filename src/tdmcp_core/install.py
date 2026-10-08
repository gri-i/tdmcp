"""Install tdmcp into TouchDesigner itself, so it runs in every project without a component in the .toe.

TouchDesigner builds its interface (/ui) from ui.tox inside the application at every start, and on macOS
opening another project starts a new TD process. A small loader COMP written into that ui.tox therefore
runs whenever TD starts: its Execute DAT reads ~/.tdmcp/install.json, finds the code folder for this TD
build and calls tdmcp_core.boot.start(), which builds the tdmcp component inside /ui. Nothing is saved into
projects; settings live in ~/.tdmcp/settings.json.

The loader is kept small and stable so a new tdmcp version does not need ui.tox written again: only the
code folder changes. Before ui.tox is first written, the original is kept next to it
(ui.tox.tdmcp-original); uninstalling puts it back.

Plain Python except write_loader / remove_loader / install / uninstall, which need TouchDesigner."""

import json
import os
import shutil
import subprocess

LOADER_NAME = "tdmcp_loader"
LOADER_VERSION = 1
BACKUP_SUFFIX = ".tdmcp-original"
CODE_PARTS = ("src", "td", "agent", "skills", "bootstrap.py")

# The loader's Execute DAT. It must work with any tdmcp version: read the install file, put the code on
# sys.path, hand over to boot.start(). Errors go to the textport and never stop TD from starting.
LOADER_TEXT = '''"""tdmcp loader (version %d), written into TouchDesigner's ui.tox by tdmcp's installer.
At every TD start it loads tdmcp from the folder in ~/.tdmcp/install.json. Remove it with tdmcp's
Settings > Uninstall, or put back ui.tox.tdmcp-original next to ui.tox."""

def onStart():
    import json, os, sys
    try:
        path = os.path.join(os.path.expanduser('~'), '.tdmcp', 'install.json')
        with open(path, encoding='utf-8') as fh:
            builds = json.load(fh).get('builds') or {}
        entry = builds.get(str(app.build))
        if not entry:
            return
        code = entry['code']
        src = os.path.join(code, 'src')
        if src not in sys.path:
            sys.path.insert(0, src)
        import tdmcp_core.boot as boot
        boot.start(code, me.parent().parent())
    except Exception as exc:
        print('tdmcp loader: %%s' %% exc)
''' % LOADER_VERSION


# -- files ----------------------------------------------------------------------------------------

def home():
    return os.path.join(os.path.expanduser("~"), ".tdmcp")


def install_file(where=None):
    return os.path.join(where or home(), "install.json")


def read(where=None):
    try:
        with open(install_file(where), encoding="utf-8") as fh:
            data = json.load(fh)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def write(data, where=None):
    path = install_file(where)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".part"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=1)
    os.replace(tmp, path)


def entry(build, where=None):
    """{'code': folder, 'version': ..., 'dev': bool} for this TD build, or None."""
    return (read(where).get("builds") or {}).get(str(build))


def remember(build, code, version, dev, where=None):
    data = read(where)
    builds = data.setdefault("builds", {})
    builds[str(build)] = {"code": code, "version": version, "dev": bool(dev)}
    write(data, where)


def forget(build, where=None):
    data = read(where)
    if (data.get("builds") or {}).pop(str(build), None) is not None:
        write(data, where)
        return True
    return False


def app_code_folder(version, where=None):
    return os.path.join(where or home(), "app", version)


def copy_code(source, version, where=None):
    """A copy of the code (src, td, agent, skills, bootstrap.py) in ~/.tdmcp/app/<version>, so the
    installed tdmcp does not depend on a cache folder or a project. Returns the folder."""
    target = app_code_folder(version, where)
    tmp = target + ".part"
    shutil.rmtree(tmp, ignore_errors=True)
    os.makedirs(tmp)
    for part in CODE_PARTS:
        path = os.path.join(source, part)
        if os.path.isdir(path):
            shutil.copytree(path, os.path.join(tmp, part),
                            ignore=shutil.ignore_patterns("__pycache__", "*.pyc", ".*"))
        elif os.path.isfile(path):
            shutil.copy2(path, os.path.join(tmp, part))
    if not os.path.isfile(os.path.join(tmp, "src", "tdmcp_core", "__init__.py")):
        shutil.rmtree(tmp, ignore_errors=True)
        raise FileNotFoundError("tdmcp: no code to install in %s" % source)
    shutil.rmtree(target, ignore_errors=True)
    os.replace(tmp, target)
    return target


def ui_tox(install_folder):
    """ui.tox of a TouchDesigner installation (app.installFolder)."""
    mac = os.path.join(install_folder, "Contents", "Resources", "tfs", "Config", "System", "ui.tox")
    win = os.path.join(install_folder, "Config", "System", "ui.tox")
    return mac if os.path.isfile(mac) or not os.path.isfile(win) else win


def keep_original(path):
    """Copy ui.tox aside once, before tdmcp first writes it."""
    backup = path + BACKUP_SUFFIX
    if not os.path.exists(backup):
        apply([("copy", path, backup)])
    return backup


# -- changing files in the TouchDesigner installation ---------------------------------------------------
# On macOS the app belongs to the user. On Windows it is in C:\Program Files, which needs administrator
# rights: then all the steps go to one elevated PowerShell (one UAC prompt).

def _do(step):
    kind, a = step[0], step[1]
    if kind == "copy":
        shutil.copy2(a, step[2])
    elif kind == "delete" and os.path.exists(a):
        os.remove(a)


def elevated_script(steps):
    """PowerShell for the steps, stopping at the first failure."""
    quote = lambda text: "'" + str(text).replace("'", "''") + "'"  # noqa: E731
    lines = ["$ErrorActionPreference = 'Stop'"]
    for step in steps:
        if step[0] == "copy":
            lines.append("Copy-Item -LiteralPath %s -Destination %s -Force" % (quote(step[1]), quote(step[2])))
        elif step[0] == "delete":
            lines.append("if (Test-Path -LiteralPath %s) { Remove-Item -LiteralPath %s -Force }" % (
                quote(step[1]), quote(step[1])))
    return "\r\n".join(lines) + "\r\n"


def done(steps):
    """Whether the steps took effect (an elevated run reports nothing back)."""
    for step in steps:
        if step[0] == "copy":
            if not os.path.isfile(step[2]) or os.path.getsize(step[1]) != os.path.getsize(step[2]):
                return False
        elif step[0] == "delete" and os.path.exists(step[1]):
            return False
    return True


def run_elevated(steps, runner=None):
    script = os.path.join(home(), "elevated.ps1")
    os.makedirs(os.path.dirname(script), exist_ok=True)
    with open(script, "w", encoding="utf-8-sig") as fh:
        fh.write(elevated_script(steps))
    command = ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command",
               "Start-Process powershell -Verb RunAs -Wait -WindowStyle Hidden -ArgumentList "
               "'-NoProfile','-ExecutionPolicy','Bypass','-File','\"%s\"'" % script.replace("'", "''")]
    (runner or (lambda cmd: subprocess.run(cmd, capture_output=True, timeout=300)))(command)
    if not done(steps):
        raise PermissionError("Windows did not allow the change (the administrator prompt was declined?)")


def apply(steps, nt=None, runner=None):
    """[("copy", src, dst) | ("delete", path)] in order; on Windows, when a step is refused, all the
    remaining ones run elevated."""
    nt = os.name == "nt" if nt is None else nt
    for index, step in enumerate(steps):
        try:
            _do(step)
        except PermissionError:
            if not nt:
                raise
            run_elevated(steps[index:], runner)
            return "elevated"
    return "direct"


# -- inside TouchDesigner -----------------------------------------------------------------------------

def write_loader(td, path):
    """Put the loader COMP into ui.tox (a copy of it is loaded with cooking off, changed and saved;
    the running interface is not touched)."""
    work = td.op("/").create(td.baseCOMP, "tdmcp_install_work")
    work.allowCooking = False
    stage = os.path.join(home(), "staging", "ui.tox")  # saved here, then copied into the installation
    os.makedirs(os.path.dirname(stage), exist_ok=True)
    try:
        ui_copy = work.loadTox(path)
        old = ui_copy.op(LOADER_NAME)
        if old is not None:
            old.destroy()
        loader = ui_copy.create(td.baseCOMP, LOADER_NAME)
        loader.nodeX, loader.nodeY = 0, -600
        loader.comment = "tdmcp loader: starts tdmcp in every project (see ~/.tdmcp/install.json)"
        dat = loader.create(td.executeDAT, "start")
        dat.text = LOADER_TEXT
        for flag in ("start", "active"):
            if hasattr(dat.par, flag):
                setattr(dat.par, flag, True)
        for flag in ("create", "framestart", "frameend"):
            if hasattr(dat.par, flag):
                setattr(dat.par, flag, False)
        ui_copy.save(stage)
    finally:
        work.destroy()
    steps = [] if os.path.exists(path + BACKUP_SUFFIX) else [("copy", path, path + BACKUP_SUFFIX)]
    apply(steps + [("copy", stage, path)])


def remove_loader(td, path):
    """Put the original ui.tox back (or, without it, take the loader out of the current one)."""
    backup = path + BACKUP_SUFFIX
    if os.path.isfile(backup):
        apply([("copy", backup, path), ("delete", backup)])
        return "TouchDesigner's original ui.tox is back"
    work = td.op("/").create(td.baseCOMP, "tdmcp_install_work")
    work.allowCooking = False
    try:
        ui_copy = work.loadTox(path)
        old = ui_copy.op(LOADER_NAME)
        if old is None:
            return "no tdmcp loader in ui.tox"
        old.destroy()
        stage = os.path.join(home(), "staging", "ui.tox")
        os.makedirs(os.path.dirname(stage), exist_ok=True)
        ui_copy.save(stage)
        apply([("copy", stage, path)])
        return "tdmcp loader removed from ui.tox"
    finally:
        work.destroy()


# -- the flows: offer, install from a component, uninstall -------------------------------------------

def is_dev_repo(path, where=None):
    """A working copy (used where it is), not a release's unpacked cache or an installed copy."""
    if not path or not os.path.isfile(os.path.join(path, "bootstrap.py")):
        return False
    inside = os.path.abspath(where or home()) + os.sep
    return not os.path.abspath(path).startswith(inside)


def offer(comp, state, repo):
    """A tdmcp component saved in a project, in a TD where tdmcp is not installed: ask once per TD process
    whether to install it into TouchDesigner. Called from the heartbeat."""
    import td
    if state.get("install_offered") or str(comp.path).startswith("/ui/") or td.op("/ui/tdmcp") is not None:
        return
    state["install_offered"] = True
    if entry(td.app.build) is not None:
        return  # installed: the loader starts it with the next TD start
    td.run("import tdmcp_core.install as i; i.ask(op(%r), %r)" % (comp.path, repo), delayFrames=30)


def ask(comp, repo):
    import td
    from . import VERSION
    choice = td.ui.messageBox(
        "tdmcp %s" % VERSION,
        "Install tdmcp into TouchDesigner %s?\n\nIt then starts with TouchDesigner in every project, "
        "and nothing of it is saved in your .toe files. Settings > Uninstall takes it out again." % td.app.build,
        buttons=["Not now", "Install"])
    if choice == 1:
        message = install_from(comp, repo)
        td.ui.status = "tdmcp: " + message.splitlines()[0]
        td.ui.messageBox("tdmcp", message, buttons=["OK"])


def install_from(comp, repo):
    """Install from a component: a development repo is used where it is, a release's code is copied to
    ~/.tdmcp/app/<version>. The loader goes into this TD's ui.tox, the installed tdmcp starts at once
    in /ui and the component in the project is switched off (a dropped release .tox is removed)."""
    import td
    from . import VERSION, boot
    try:
        dev = is_dev_repo(repo)
        code = repo if dev else copy_code(repo, VERSION)
        path = ui_tox(td.app.installFolder)
        write_loader(td, path)
        remember(td.app.build, code, VERSION, dev)
        installed = boot.build(code)
        if installed is None:
            return "tdmcp: the loader is in place, but tdmcp did not start; the textport says why"
        embedded = comp.op("code") is not None
        if embedded and not dev:
            td.run("o = op(%r)\nif o is not None: o.destroy()" % comp.path, delayFrames=5)
        return ("tdmcp %s is installed into TouchDesigner %s.\nIt starts with TD in every project; "
                "settings are in ~/.tdmcp/settings.json.%s" % (
                    VERSION, td.app.build,
                    "" if embedded else "\nThe tdmcp component in this project is switched off."))
    except Exception as exc:
        import traceback
        print("tdmcp install failed:\n" + traceback.format_exc())
        return "tdmcp could not be installed: %s" % exc


def uninstall_here():
    """Take tdmcp out of this TD: the original ui.tox back, the install entry gone, the component in
    /ui removed on the next frame."""
    import td
    message = remove_loader(td, ui_tox(td.app.installFolder))
    forget(td.app.build)
    td.run("o = op('/ui/tdmcp')\nif o is not None: o.destroy()", delayFrames=5)
    return "tdmcp removed from TouchDesigner %s: %s" % (td.app.build, message)
