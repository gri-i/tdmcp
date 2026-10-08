"""Operators the agent created, changed or deleted, for the launcher's Changes list.

The registry watches every tool that changes the project: operators that appeared or disappeared
during the call (a snapshot before and after), plus the ones the tool names as its target (set_pars,
connect, set_dat_text...). The list lives in the tdmcp component's storage, so it is saved with the
project and stays until the user clears it (launcher > Changes, cmd/ctrl+delete twice)."""

import sys
import time

KEY = "tdmcp_changes"
LIMIT = 500
SKIP = frozenset({"navigate_to", "clear_textport"})  # write tools that change nothing in the network
TARGETS = {                                          # tool -> arguments naming the operators it changes
    "set_pars": ("path", "paths", "ops"),
    "connect": ("target",),
    "disconnect": ("target",),
    "set_dat_text": ("path",),
    "reinit_extension": ("path",),
}


def _key(operator):
    ident = getattr(operator, "id", None)
    return ident if ident is not None else id(operator)


def snapshot(env):
    """{key: (path, type)} of every operator outside the system networks and tdmcp."""
    from .tools.common import walk
    top = env.op("/")
    if top is None:
        return {}
    return {_key(o): (o.path, str(getattr(o, "OPType", ""))) for o in walk(env, top)}


def before(env, tool_name):
    """Called by the registry before a write tool runs; None when the call is not watched."""
    if tool_name in SKIP or getattr(env, "root", None) is None:
        return None
    return snapshot(env)


def _named(env, tool_name, args):
    from .tools.common import resolve
    names = []
    for arg in TARGETS.get(tool_name, ()):
        value = args.get(arg)
        if not value:
            continue
        if arg == "ops":
            names.extend(item.get("path") for item in value if isinstance(item, dict))
        elif isinstance(value, (list, tuple)):
            names.extend(value)
        else:
            names.append(value)
    found = []
    for name in names:
        try:
            operator = resolve(env, name)
        except Exception:
            continue
        found.append((operator.path, str(getattr(operator, "OPType", ""))))
    return found


def after(env, tool_name, args, earlier):
    """Called by the registry after a write tool succeeded."""
    now = snapshot(env)
    created = [now[k] for k in now if k not in earlier]
    deleted = [earlier[k] for k in earlier if k not in now]
    new_paths = {path for path, _ in created}
    entries = []
    for path, optype in deleted:
        entries.append(("replaced" if path in new_paths else "deleted", path, optype))
    gone = {path for path, _ in deleted}
    entries.extend(("created", path, optype) for path, optype in created if path not in gone)
    touched = {path for _, path, _ in entries}
    entries.extend(("changed", path, optype) for path, optype in _named(env, tool_name, args) if path not in touched)
    if entries:
        record(env, tool_name, entries)
    return entries


def record(env, tool_name, entries):
    rows = load(env)
    stamp = time.strftime("%Y-%m-%d %H:%M:%S")
    for action, path, optype in entries:
        old = next((r for r in rows if r["path"] == path), None)
        if old is not None:
            rows.remove(old)
            if old["action"] == "created" and action == "changed":
                action = "created"  # still the agent's own operator
        rows.append({"time": stamp, "action": action, "path": path, "type": optype, "tool": tool_name})
    save(env, rows[-LIMIT:])


def load(env):
    """Rows oldest first: {time, action, path, type, tool}."""
    from .boot import project_store
    root = project_store(env.root)
    if hasattr(root, "fetch"):
        rows = root.fetch(KEY, None, search=False)
    else:  # tests: no TD storage
        rows = sys.__dict__.setdefault("_tdmcp_changes", {}).get(root.path)
    return [dict(r) for r in (rows or [])]


def save(env, rows):
    from .boot import project_store
    root = project_store(env.root)
    if hasattr(root, "store"):
        root.store(KEY, rows)
    else:
        sys.__dict__.setdefault("_tdmcp_changes", {})[root.path] = rows


def clear(env):
    count = len(load(env))
    save(env, [])
    return count
