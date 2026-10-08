"""Where Local's library lives, moving it, and the projects journal kept inside it.

The folder is the component's Library folder parameter (saved with the project); empty means library/ in
the repo while developing and Documents/tdmcp/library otherwise. A folder on a synced drive (Google Drive,
Dropbox) gives every machine the same library, and the same Recent Projects: the journal is
<library>/recent.json, one entry per project and computer with the time it was last open and the TD build.
Plain Python, no TouchDesigner."""

import json
import os
import platform
import shutil
import time

JOURNAL = "recent.json"
LIMIT = 100
REFRESH_SECONDS = 300      # the open project's time is written again at most this often
SKIP = (".trash",)         # not carried over when the library moves


# -- the folder ------------------------------------------------------------------------------------

def default_folder(dev_repo=""):
    if dev_repo:
        return os.path.join(dev_repo, "library")
    return os.path.join(os.path.expanduser("~"), "Documents", "tdmcp", "library")


def resolve(setting, dev_repo=""):
    """The library folder for a Library folder value ('' = the default)."""
    setting = (setting or "").strip()
    return os.path.abspath(os.path.expanduser(setting)) if setting else default_folder(dev_repo)


def dev_repo_of(comp):
    """The repo folder when the component loads its code from one (development), else ''."""
    repo = comp.par.Repo.eval() if hasattr(comp.par, "Repo") else ""
    return repo if repo and os.path.isdir(os.path.join(repo, "src", "tdmcp_core")) else ""


def folder_of(comp):
    setting = comp.par.Libraryfolder.eval() if hasattr(comp.par, "Libraryfolder") else ""
    return resolve(setting, dev_repo_of(comp))


def tox_files(folder):
    try:
        return sorted(f for f in os.listdir(folder) if f.lower().endswith(".tox"))
    except OSError:
        return []


def same_file(a, b):
    try:
        if os.path.getsize(a) != os.path.getsize(b):
            return False
        with open(a, "rb") as fa, open(b, "rb") as fb:
            while True:
                x, y = fa.read(1 << 20), fb.read(1 << 20)
                if x != y:
                    return False
                if not x:
                    return True
    except OSError:
        return False


def copy_library(old, new):
    """Copy the .tox, assets/ and the journal from old into new. A file new already has is kept: when
    it differs it is counted as a conflict (assets are found by name, so it cannot be renamed).
    Returns (tox copied, assets copied, conflicts)."""
    os.makedirs(new, exist_ok=True)
    tox = files = 0
    conflicts = []
    for dirpath, dirnames, names in os.walk(old):
        rel = os.path.relpath(dirpath, old)
        dirnames[:] = [d for d in dirnames if not (rel == "." and d in SKIP) and not d.startswith(".")]
        for name in names:
            if rel == "." and name == JOURNAL:
                continue
            if rel == "." and not name.lower().endswith(".tox"):
                continue
            source = os.path.join(dirpath, name)
            target = os.path.join(new, rel, name) if rel != "." else os.path.join(new, name)
            if os.path.exists(target):
                if not same_file(source, target):
                    conflicts.append(os.path.relpath(target, new))
                continue
            os.makedirs(os.path.dirname(target), exist_ok=True)
            shutil.copy2(source, target)
            if rel == ".":
                tox += 1
            else:
                files += 1
    merge_journals(os.path.join(old, JOURNAL), os.path.join(new, JOURNAL))
    return tox, files, conflicts


# -- the journal ----------------------------------------------------------------------------------

def machine_name():
    name = platform.node() or "this computer"
    return name[:-6] if name.endswith(".local") else name


def read(path):
    """[{path, machine, build, time}] newest first. Old journals (a list of paths) still read."""
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError):
        return []
    rows = []
    for item in data if isinstance(data, list) else []:
        if isinstance(item, str):
            rows.append({"path": item, "machine": "", "build": "", "time": 0})
        elif isinstance(item, dict) and isinstance(item.get("path"), str):
            rows.append({"path": item["path"], "machine": str(item.get("machine") or ""),
                         "build": str(item.get("build") or ""), "time": float(item.get("time") or 0)})
    rows.sort(key=lambda r: -r["time"])
    return rows


def write(path, rows):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".part"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(rows[:LIMIT], fh, ensure_ascii=False, indent=0)
    os.replace(tmp, path)


def remember(journal, project_path, build, machine=None, now=None):
    """The open project on top of the journal. Writes only when the entry is new or REFRESH_SECONDS old,
    so a synced folder is not touched every couple of seconds. Returns True when it wrote."""
    if not project_path or not project_path.lower().endswith(".toe"):
        return False
    machine = machine or machine_name()
    now = time.time() if now is None else now
    rows = read(journal)
    mine = next((r for r in rows if r["path"] == project_path and r["machine"] == machine), None)
    if mine is not None and mine["build"] == build and now - mine["time"] < REFRESH_SECONDS:
        return False
    rows = [r for r in rows if not (r["path"] == project_path and r["machine"] in (machine, ""))]
    rows.insert(0, {"path": project_path, "machine": machine, "build": build, "time": now})
    write(journal, rows)
    return True


def merge_journals(source, target):
    rows = {(r["path"], r["machine"]): r for r in read(target)}
    for r in read(source):
        key = (r["path"], r["machine"])
        if key not in rows or r["time"] > rows[key]["time"]:
            rows[key] = r
    if rows:
        write(target, sorted(rows.values(), key=lambda r: -r["time"]))


def migrate(old_journal, journal, machine=None):
    """Bring tdmcp's earlier per-computer journal (~/.tdmcp/recent.json, plain paths) in once."""
    if os.path.exists(journal) or not os.path.exists(old_journal):
        return False
    machine = machine or machine_name()
    rows = [dict(r, machine=r["machine"] or machine) for r in read(old_journal)]
    if rows:
        write(journal, rows)
    return bool(rows)


def when(seconds):
    """'08.10 11:50', '' for unknown."""
    return time.strftime("%d.%m %H:%M", time.localtime(seconds)) if seconds else ""


def detail(row, machine=None):
    """'08.10 11:50 · MacBook-Pro · 2025.32820' — the computer cut to fit the row."""
    who = row.get("machine") or ""
    if len(who) > 14:
        who = who[:13] + "…"
    return " · ".join(p for p in (when(row.get("time")), who, row.get("build") or "") if p)
