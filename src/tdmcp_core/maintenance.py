"""Reload tdmcp: the package from its folder, and the component's own scripts (callbacks, keys, parameter
buttons, ticker) from the same code. A component installed from an older .tox keeps the scripts it came
with even when its code is newer; this brings them up to date. DATs that follow a file are pointed at the
current folder (a moved repo), the others get the file's text."""

import os
import sys

SCRIPTS = (("callbacks", "td/callbacks.py"), ("keys_callbacks", "td/keys.py"), ("parexec", "td/parexec.py"),
           ("ticker", "td/ticker.py"))


def plan(comp, repo):
    """[(dat, file path, follows_file)] for the scripts this component has."""
    found = []
    for name, rel in SCRIPTS:
        dat = comp.op(name)
        path = os.path.join(repo, *rel.split("/"))
        if dat is not None and os.path.isfile(path):
            follows = bool(getattr(dat.par, "syncfile", None) and dat.par.syncfile.eval() and dat.par.file.eval())
            found.append((dat, path, follows))
    return found


def apply(jobs):
    for dat, path, follows in jobs:
        if follows:
            dat.par.file = path
        else:
            with open(path, encoding="utf-8") as fh:
                dat.text = fh.read()


def reload(env, run=None):
    """Schedule the update for the next frame (the callbacks DAT may be running right now) and make the
    next request reload the package. Returns a message."""
    repo = env.config.get("repo") or ""
    if not repo:
        return "nothing to reload from: the component has no code folder"
    jobs = plan(env.root, repo)
    bridge = sys.__dict__.get("_tdmcp_bridge")
    if isinstance(bridge, dict):
        bridge["server"] = None  # the next request loads the package again
        bridge["stamp"] = None
    if run is None:
        import td  # only inside TouchDesigner
        sys.__dict__["_tdmcp_reload_jobs"] = jobs
        td.run("import sys, tdmcp_core.maintenance as m; m.apply(sys.__dict__.pop('_tdmcp_reload_jobs', []))",
               delayFrames=1)
    else:
        run(lambda: apply(jobs))
    names = ", ".join(dat.name for dat, _path, _follows in jobs) or "none"
    return "reloaded tdmcp from %s; scripts updated: %s" % (repo, names)
