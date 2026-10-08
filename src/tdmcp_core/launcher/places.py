"""Locations, Recent Projects and Palette for the launcher. Plain Python: the TD glue is in td_context.

Locations are views of the network editor saved by name (network, position, zoom), kept in the tdmcp
component's storage, so they belong to the project. For Recent Projects (its journal is in library.py)
a file that is gone is looked for by name. Palette lists the .tox of Derivative's palette."""

import os
import subprocess
import time

LOCATIONS_KEY = "tdmcp_locations"


# -- locations -----------------------------------------------------------------------------------

def load_locations(comp):
    from ..boot import project_store
    comp = project_store(comp)
    rows = comp.fetch(LOCATIONS_KEY, None, search=False) if hasattr(comp, "fetch") else getattr(comp, "_locations", None)
    return [dict(r) for r in (rows or [])]


def save_locations(comp, rows):
    from ..boot import project_store
    comp = project_store(comp)
    if hasattr(comp, "store"):
        comp.store(LOCATIONS_KEY, rows)
    else:
        comp._locations = rows


def add_location(rows, name, network, x, y, zoom):
    rows = [r for r in rows if r["name"] != name]
    rows.append({"name": name, "network": network, "x": x, "y": y, "zoom": zoom,
                 "saved": time.strftime("%Y-%m-%d %H:%M")})
    return rows


# -- recent projects ---------------------------------------------------------------------------------

def recent_file():
    """tdmcp's journal before 1.4 (one per computer); library.migrate brings it into the library's."""
    return os.path.join(os.path.expanduser("~"), ".tdmcp", "recent.json")


def find_moved(path, runner=None):
    """Where a missing project went: files with the same name (Spotlight on macOS). [] when unknown."""
    name = os.path.basename(path)
    if os.name == "nt" or not name:
        return []
    runner = runner or (lambda cmd: subprocess.run(cmd, capture_output=True, text=True, timeout=2).stdout)
    try:
        out = runner(["mdfind", "-name", name])
    except Exception:
        return []
    return [line for line in out.splitlines() if os.path.basename(line) == name and os.path.isfile(line)][:3]


# -- palette -------------------------------------------------------------------------------------

def palette_items(folder):
    """[(name, category, path)] of every .tox under Derivative's palette folder."""
    items = []
    for dirpath, dirnames, names in os.walk(folder or ""):
        dirnames[:] = sorted(d for d in dirnames if not d.startswith("."))
        category = os.path.relpath(dirpath, folder).replace(os.sep, " / ")
        for name in sorted(names):
            if name.lower().endswith(".tox"):
                items.append((name[:-4], "" if category == "." else category, os.path.join(dirpath, name)))
    return items
