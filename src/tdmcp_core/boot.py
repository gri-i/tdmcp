"""Start tdmcp inside TouchDesigner's interface (/ui/tdmcp) when it is installed into TD (install.py).

The loader in ui.tox calls start() at every TD start. The component is built with bootstrap.py from the
installed code folder, its settings come from ~/.tdmcp/settings.json, and tdmcp components saved inside
the open project (development installs, a dropped release .tox) are switched off so only one server and
one launcher run."""

import os

NAME = "tdmcp"
# DATs inside a project copy that react on their own (keys, timers, mouse); switched off with the server
QUIET_DATS = ("keys", "keys_launcher", "ticker", "mouse_launcher", "wheel_exec", "parexec")


def is_app_level(comp):
    return str(getattr(comp, "path", "")).startswith("/ui/")


def project_store(comp):
    """Where project data (Locations, Changes) is kept: the component itself when it is saved in the
    project; for the installed one (in /ui, never saved) the project's /project1 (else the root)."""
    if not is_app_level(comp):
        return comp
    finder = getattr(comp, "op", None)
    root = finder("/project1") or finder("/") if finder else None
    return root or comp


def start(code, host=None):
    """From the loader: build the component a few frames later, when the interface is up."""
    import td  # only inside TouchDesigner
    td.run("import tdmcp_core.boot as b; b.build(%r)" % code, delayFrames=15)


def td_namespace():
    import td
    names = {name: getattr(td, name) for name in dir(td) if not name.startswith("__")}
    names["__name__"] = "tdmcp_bootstrap"
    return names


def build(code, host_path="/ui"):
    import td
    host = td.op(host_path)
    try:
        comp = host.op(NAME)
        repo = comp.par.Repo.eval() if comp is not None and hasattr(comp.par, "Repo") else None
        if comp is None or os.path.normpath(repo or "") != os.path.normpath(code):
            namespace = td_namespace()
            namespace["TDMCP_BUILD_ONLY"] = True
            path = os.path.join(code, "bootstrap.py")
            with open(path, encoding="utf-8") as fh:
                exec(compile(fh.read(), path, "exec"), namespace)
            comp = namespace["_tdmcp_bootstrap"](code, host=host, name=NAME)
            comp.nodeX, comp.nodeY = 0, -800
        from . import settings
        settings.apply(comp)
        quiet = quiet_project_copies(td.op("/"), comp)
        if quiet:
            print("tdmcp: switched off the tdmcp saved in this project (%s); the installed one runs" % ", ".join(quiet))
        return comp
    except Exception:
        import traceback
        print("tdmcp: could not start the installed tdmcp:\n" + traceback.format_exc())
        return None


def project_copies(root, keep=None):
    """tdmcp components saved inside the project (not in /ui, /sys)."""
    found = []
    for name in ("project1", "local", "perform"):
        top = root.op(name) if root is not None else None
        if top is None:
            continue
        for comp in [top] + list(top.findChildren(maxDepth=4) if hasattr(top, "findChildren") else []):
            if comp is keep or not getattr(comp, "isCOMP", False) or not hasattr(getattr(comp, "par", None), "Version"):
                continue
            if comp.op("webserver") is not None and comp.op("callbacks") is not None:
                found.append(comp)
    return found


def quiet(comp):
    """Switch a project copy off: its server and the DATs that react to keys, the mouse and time."""
    changed = False
    if hasattr(comp.par, "Active") and comp.par.Active.eval():
        comp.par.Active.val = False
        changed = True
    for name in QUIET_DATS:
        dat = comp.op(name)
        if dat is not None and hasattr(dat.par, "active") and dat.par.active.eval():
            dat.par.active.val = False
            changed = True
    return changed


def quiet_project_copies(root, keep=None):
    return [c.path for c in project_copies(root, keep) if quiet(c)]
