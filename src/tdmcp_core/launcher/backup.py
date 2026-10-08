"""Autosave: every few minutes, when something changed, /project1 is saved as a .tox into the Backup
folder next to the project, keeping the newest ones. A .toe cannot be copied from inside TouchDesigner
without the open project becoming that copy (project.save is Save As), so the backup is the network
itself: open a new project and drop the .tox in to bring it back."""

import os
import time

KEEP = 20
TAG = "_tdmcp_"


def folder(project_folder):
    return os.path.join(project_folder, "Backup")


def name_for(project_name, when=None):
    stem = project_name[:-4] if project_name.endswith(".toe") else project_name
    return "%s%s%s.tox" % (stem, TAG, time.strftime("%Y%m%d-%H%M%S", time.localtime(when)))


def prune(where, keep=KEEP):
    try:
        mine = sorted(f for f in os.listdir(where) if TAG in f and f.endswith(".tox"))
    except OSError:
        return []
    gone = mine[:-keep] if len(mine) > keep else []
    for name in gone:
        try:
            os.remove(os.path.join(where, name))
        except OSError:
            pass
    return gone


def due(state, minutes, changes, now=None):
    """Whether to save now. state keeps the last save's time and change signature between calls."""
    now = time.time() if now is None else now
    if minutes <= 0:
        return False
    if "since" not in state:  # do not save the moment TD starts: count from here
        state["since"], state["changes"] = now, changes
        return False
    if changes == state.get("changes"):
        return False
    return now - state["since"] >= minutes * 60


def save(comp_project1, project_folder, project_name, state, changes, now=None):
    where = folder(project_folder)
    os.makedirs(where, exist_ok=True)
    path = os.path.join(where, name_for(project_name, now))
    comp_project1.save(path)
    state["since"], state["changes"] = (time.time() if now is None else now), changes
    prune(where)
    return path


def tick(comp, state):
    """Called from the heartbeat. Autosave parameter: minutes, 0 = off."""
    import td  # only inside TouchDesigner
    minutes = int(comp.par.Autosave.eval()) if hasattr(comp.par, "Autosave") else 10
    undo = list(getattr(td.ui.undo, "undoStack", None) or [])
    changes = (len(undo), str(undo[0]) if undo else "")
    if not due(state, minutes, changes):
        return None
    target = td.op("/project1")
    if target is None or not td.project.folder:
        return None
    return save(target, str(td.project.folder), str(td.project.name), state, changes)
