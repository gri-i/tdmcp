"""Locations, Recent Projects and Palette for the launcher. Plain Python: the TD glue is in td_context.

Locations are views of the network editor saved by name (network, position, zoom), kept in the tdmcp
component's storage, so they belong to the project. Each shows its network's output TOP as a live
preview. Recent Projects merges TouchDesigner's own list with tdmcp's journal (~/.tdmcp/recent.json,
written while a project is open); a file that is gone is looked for by name. Palette lists the .tox of
Derivative's palette."""

import json
import os
import subprocess
import time

RECENT_LIMIT = 50
LOCATIONS_KEY = "tdmcp_locations"


# -- locations -----------------------------------------------------------------------------------

def output_top(network):
    """The TOP that stands for a network: an Out TOP, else a Null TOP named like out/final, else the
    last TOP by position (the right end of the chain). None when there is no TOP."""
    tops = [c for c in getattr(network, "children", []) if str(getattr(c, "family", "")) == "TOP"
            or str(getattr(c, "OPType", "")).endswith("TOP")]
    if not tops:
        return None
    outs = [t for t in tops if str(t.OPType) == "outTOP"]
    if outs:
        return outs[0]
    named = [t for t in tops if str(t.OPType) == "nullTOP" and any(k in t.name.lower() for k in ("out", "final", "result"))]
    if named:
        return named[0]
    return max(tops, key=lambda t: (getattr(t, "nodeX", 0), -getattr(t, "nodeY", 0)))


def load_locations(comp):
    rows = comp.fetch(LOCATIONS_KEY, None, search=False) if hasattr(comp, "fetch") else getattr(comp, "_locations", None)
    return [dict(r) for r in (rows or [])]


def save_locations(comp, rows):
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
    return os.path.join(os.path.expanduser("~"), ".tdmcp", "recent.json")


def read_journal(path=None):
    try:
        with open(path or recent_file(), encoding="utf-8") as fh:
            data = json.load(fh)
        return [str(p) for p in data if isinstance(p, str)]
    except (OSError, ValueError):
        return []


def remember(project_path, path=None):
    """Put the open project at the top of the journal (only writes when it changes)."""
    if not project_path or not project_path.lower().endswith(".toe"):
        return False
    journal = read_journal(path)
    if journal and journal[0] == project_path:
        return False
    journal = [project_path] + [p for p in journal if p != project_path]
    target = path or recent_file()
    os.makedirs(os.path.dirname(target), exist_ok=True)
    with open(target, "w", encoding="utf-8") as fh:
        json.dump(journal[:RECENT_LIMIT], fh, ensure_ascii=False, indent=0)
    return True


def merged(td_recent, journal):
    """Newest first, each file once: TouchDesigner's list, then what only the journal knows."""
    out = []
    for path in list(td_recent or []) + list(journal or []):
        if path and path not in out:
            out.append(path)
    return out[:RECENT_LIMIT]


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
