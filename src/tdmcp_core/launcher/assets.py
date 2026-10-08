"""Files a library .tox needs: Local copies them into library/assets when it saves a COMP, and points the
COMP's file parameters at the copies, so the .tox works where the library goes (it is synced through a
cloud drive). One shared folder: a file several .tox use is kept once; a different file with the same
name gets a short content hash in its name. On insert, parameters that point into another machine's
library/assets are pointed at this machine's."""

import hashlib
import os
import shutil

FILE_STYLES = ("File",)        # FileSave parameters are outputs; Folder parameters are left alone
MARK = "/library/assets/"


def _digest(path):
    h = hashlib.sha1()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def store(path, folder):
    """Copy a file into the assets folder (once) and return the copy's path."""
    os.makedirs(folder, exist_ok=True)
    name = os.path.basename(path)
    target = os.path.join(folder, name)
    if os.path.exists(target):
        if _digest(target) == _digest(path):
            return target
        stem, ext = os.path.splitext(name)
        target = os.path.join(folder, "%s_%s%s" % (stem, _digest(path)[:8], ext))
        if os.path.exists(target):
            return target
    shutil.copy2(path, target)
    return target


def _file_pars(comp):
    from ..tools.common import par_mode
    for operator in [comp] + list(comp.findChildren()):
        for par in operator.pars():
            if str(getattr(par, "style", "")) in FILE_STYLES and not getattr(par, "readOnly", False):
                yield operator, par, par_mode(par)


def collect(comp, folder):
    """Copy the files the COMP's file parameters use into folder and point the parameters there.

    Returns (copied, skipped): copied [(operator path, par name, file name)], skipped [(…, reason)]."""
    folder = os.path.abspath(folder)
    copied, skipped = [], []
    for operator, par, mode in _file_pars(comp):
        value = str(par.val or "").strip()
        if not value:
            continue
        if mode != "CONSTANT":
            skipped.append((operator.path, par.name, "an expression decides the file"))
            continue
        path = os.path.abspath(os.path.expanduser(value))
        if path.startswith(folder + os.sep):
            continue
        if not os.path.isfile(path):
            skipped.append((operator.path, par.name, "not found: %s" % value))
            continue
        copy = store(path, folder)
        par.val = copy.replace(os.sep, "/")
        copied.append((operator.path, par.name, os.path.basename(copy)))
    return copied, skipped


def relink(comp, folder):
    """Parameters pointing at library/assets of another machine (or a moved library) -> this folder."""
    fixed = []
    for operator, par, mode in _file_pars(comp):
        value = str(par.val or "").replace("\\", "/")
        if mode != "CONSTANT" or MARK not in value or os.path.isfile(value):
            continue
        here = os.path.join(folder, value.split(MARK, 1)[1])
        if os.path.isfile(here):
            par.val = here.replace(os.sep, "/")
            fixed.append((operator.path, par.name))
    return fixed
