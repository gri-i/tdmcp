"""Settings of the tdmcp installed into TouchDesigner: its component lives in /ui, which is never saved,
so the values people set (server, port, hotkeys, autosave, library folder) are kept in
~/.tdmcp/settings.json and put back at every start. A tdmcp component saved in a project keeps its
settings in the project, as before, and does not use this file."""

import json
import os

FILE_NAME = "settings.json"
# custom parameters of the Tdmcp page that are the user's choices (not status, not automatic)
KEYS = ("Active", "Port", "Localonly", "Execpython", "Autosave", "Libraryfolder")
PREFIX = ("Hotkey",)
# the Parameter Execute DAT watches these (it saves on change)
WATCH = "Connect Disconnect Update Port Active Localonly Execpython Hotkey* Autosave Libraryfolder"


def path(where=None):
    return os.path.join(where or os.path.join(os.path.expanduser("~"), ".tdmcp"), FILE_NAME)


def wanted(name):
    return name in KEYS or name.startswith(PREFIX)


def load(where=None):
    try:
        with open(path(where), encoding="utf-8") as fh:
            data = json.load(fh)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def snapshot(comp):
    values = {}
    for par in getattr(comp, "customPars", []) or []:
        if wanted(par.name):
            values[par.name] = par.eval()
    return values


def save(comp, where=None):
    data = dict(load(where), **snapshot(comp))
    target = path(where)
    os.makedirs(os.path.dirname(target), exist_ok=True)
    tmp = target + ".part"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=1, sort_keys=True)
    os.replace(tmp, target)
    return data


def apply(comp, where=None):
    """Put saved values onto the parameters that exist now (some are created later, by the launcher:
    it calls this again then). Returns the names set."""
    done = []
    for name, value in load(where).items():
        par = getattr(comp.par, name, None) if wanted(name) else None
        if par is None:
            continue
        try:
            if par.eval() != value:
                par.val = value
            done.append(name)
        except Exception:
            pass
    return done
