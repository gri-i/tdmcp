"""Helpers shared by tools: current network, path resolution, compact flags."""

from ..registry import ToolError

SYSTEM_PATHS = ("/local", "/sys", "/ui", "/perform")
MAX_CHARS = 60000


def network_panes(env):
    panes = []
    pane_type = getattr(env.PaneType, "NETWORKEDITOR", None) if env.PaneType is not None else None
    for pane in env.ui.panes:
        if pane_type is None or pane.type == pane_type:
            panes.append(pane)
    return panes


def current_pane(env):
    """The network editor the user is looking at (*here), or None."""
    panes = network_panes(env)
    if not panes:
        return None
    current = getattr(env.ui.panes, "current", None)
    if current is not None:
        for pane in panes:
            if pane.id == current.id:
                return pane
    return panes[0]


def current_network(env):
    pane = current_pane(env)
    return pane.owner if pane is not None else None


def resolve(env, path, default_to_here=True):
    """Absolute path, path relative to *here, or *here itself when path is empty."""
    here = current_network(env)
    if not path:
        if default_to_here and here is not None:
            return here
        target = env.op("/project1") or env.op("/")
        if target is None:
            raise ToolError("no network is open and /project1 does not exist")
        return target
    if path.startswith("/"):
        target = env.op(path)
    elif here is not None:
        target = here.op(path)
    else:
        target = env.op("/project1/" + path)
    if target is None:
        raise ToolError("operator not found: %s" % path)
    return target


def is_system(op_path):
    return any(op_path == p or op_path.startswith(p + "/") for p in SYSTEM_PATHS)


def is_ours(env, operator):
    root = env.root
    return root is not None and operator.path == root.path


def flags(operator):
    out = []
    if getattr(operator, "bypass", False):
        out.append("bypass")
    if getattr(operator, "lock", False):
        out.append("locked")
    if getattr(operator, "isCOMP", False):
        if getattr(operator, "allowCooking", True) is False:
            out.append("!cook")
        out.append("ch:%d" % len(operator.children))
    try:
        if operator.errors():
            out.append("err")
        elif operator.warnings():
            out.append("warn")
    except Exception:
        pass
    return out


def describe_inputs(operator):
    names = []
    parent = operator.parent()
    for src in operator.inputs:
        if src is None:
            names.append("-")
        elif parent is not None and src.parent() is not None and src.parent().path == parent.path:
            names.append(src.name)
        else:
            names.append(src.path)
    return names


def clip(text, limit=MAX_CHARS):
    if len(text) <= limit:
        return text
    return text[:limit] + "\n… truncated %d characters" % (len(text) - limit)
