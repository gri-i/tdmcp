"""Helpers shared by tools: current network, path resolution, compact flags."""

import contextlib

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


def resolve_many(env, path=None, paths=None):
    """Operators named by path/paths, or *this when neither is given."""
    if paths:
        return [resolve(env, p) for p in paths]
    if path:
        return [resolve(env, path)]
    here = current_network(env)
    current = getattr(here, "currentChild", None) if here is not None else None
    if current is None:
        raise ToolError("no operator given and none is current in the network editor")
    return [current]


def walk(env, root, include_system=False, max_depth=None):
    """All operators under root (not root itself), skipping system networks and tdmcp."""
    stack = [(child, 1) for child in reversed(list(root.children))]
    while stack:
        operator, depth = stack.pop()
        if (not include_system and is_system(operator.path)) or is_ours(env, operator):
            continue
        yield operator
        if getattr(operator, "isCOMP", False) and (max_depth is None or depth < max_depth):
            stack.extend((child, depth + 1) for child in reversed(list(operator.children)))


def family(operator):
    fam = getattr(operator, "family", None)
    if fam:
        return str(fam)
    optype = operator.OPType
    for suffix in ("COMP", "CHOP", "TOP", "SOP", "DAT", "MAT", "POP"):
        if optype.endswith(suffix):
            return suffix
    return ""


def par_mode(par):
    """'CONSTANT', 'EXPRESSION', 'EXPORT' or 'BIND'."""
    mode = getattr(par, "mode", None)
    name = getattr(mode, "name", None) or str(mode)
    return name.split(".")[-1].upper()


def fmt_value(value, limit=200):
    if isinstance(value, float):
        text = ("%.6g" % value)
    elif isinstance(value, str):
        text = repr(value)
    elif hasattr(value, "path") and not isinstance(value, (list, tuple)):
        text = value.path  # an OP reference
    else:
        text = repr(value)
    if len(text) > limit:
        text = text[:limit] + "…"
    return text


def describe_par(par):
    """One line: 'name = value', with the expression, export or bind shown."""
    mode = par_mode(par)
    if mode == "EXPRESSION":
        try:
            evaluated = fmt_value(par.eval())
        except Exception as exc:
            evaluated = "ERROR %s" % exc
        return "%s = expr %s -> %s" % (par.name, par.expr, evaluated)
    if mode == "BIND":
        return "%s = bind %s" % (par.name, getattr(par, "bindExpr", ""))
    if mode == "EXPORT":
        source = getattr(par, "exportOP", None)
        return "%s = export from %s" % (par.name, source.path if source is not None else "?")
    return "%s = %s" % (par.name, fmt_value(par.val))


def one_line(text):
    """TD error text spans several lines ('..., line 1, in <module>', 'Context: ...'); keep it on one."""
    parts = []
    for raw in str(text or "").splitlines():
        part = raw.strip()
        if not part:
            continue
        if parts and part.startswith(","):
            parts[-1] += part
        else:
            parts.append(part)
    return " | ".join(parts)


def compile_errors(operator):
    """ERROR lines from the info DAT docked to a GLSL operator: TD itself only says 'has compile errors'."""
    for docked in getattr(operator, "docked", []) or []:
        if getattr(docked, "OPType", "") == "infoDAT":
            try:
                text = docked.text
            except Exception:
                return []
            return [line.strip() for line in text.splitlines()
                    if line.strip().startswith("ERROR") and "compilation errors" not in line]
    return []


def problem_lines(operator, indent=""):
    """'errors: ...' and 'warnings: ...' of an operator, with GLSL compile errors spelled out."""
    lines = []
    for label, getter in (("errors", "errors"), ("warnings", "warnings")):
        try:
            text = getattr(operator, getter)()
        except Exception:
            text = ""
        if text:
            lines.append("%s%s: %s" % (indent, label, one_line(text)))
            if "compile error" in text:
                lines.extend("%s  %s" % (indent, line) for line in compile_errors(operator))
    return lines


def page_name(par):
    return getattr(getattr(par, "page", None), "name", "") or ""


def is_hidden(par):
    """Internal parameters with no page, such as 'pageindex'."""
    return not page_name(par)


def is_changed(par):
    flag = getattr(par, "isDefault", None)
    if flag is not None:
        return not flag
    return par_mode(par) != "CONSTANT" or par.val != par.default


def is_pulse(par):
    return str(getattr(par, "style", "")) in ("Pulse", "Momentary")


# -- editing helpers ---------------------------------------------------------

@contextlib.contextmanager
def undo_block(env, name):
    """Everything inside is one step of TouchDesigner's undo (Ctrl+Z)."""
    undo = getattr(env.ui, "undo", None)
    if undo is None:
        yield
        return
    undo.startBlock("tdmcp: " + name)
    try:
        yield
    finally:
        undo.endBlock()


_FLOOR = "_tdmcp_undo_floor"


def undo_floor(env, record=False):
    """How many undo steps at the bottom of TD's stack are older than this tdmcp component's server.

    One of them may be the step that created the component (dropping the .tox, running bootstrap), and
    undoing that from inside a request destroys the server while it answers and can crash TD. The count
    is kept on sys per component (it survives code reloads, not a TD restart). record=True (every
    request) starts it the first time; it shrinks when the user undoes into those steps by hand."""
    import sys
    undo = getattr(env.ui, "undo", None)
    root = env.root
    if undo is None or root is None:
        return 0
    size = len(list(getattr(undo, "undoStack", None) or []))
    key = (root.path, getattr(root, "id", None))
    floors = sys.__dict__.setdefault(_FLOOR, {})
    if key not in floors:
        if not record:
            return 0
        floors[key] = size
    floors[key] = min(floors[key], size)
    return floors[key]


def resolve_comp(env, path):
    """A COMP to work in: path, or *here."""
    target = resolve(env, path)
    if not getattr(target, "isCOMP", False):
        raise ToolError("%s is a %s, not a COMP" % (target.path, target.OPType))
    return target


def destroy(operator):
    """Destroy an operator together with the DATs docked to it (a GLSL TOP's shaders...)."""
    for docked in list(getattr(operator, "docked", []) or []):
        try:
            docked.destroy()
        except Exception:
            pass
    operator.destroy()


def show(env, operators, select=True):
    """Point the user's network editor at operators: open their network, select and frame them.

    Returns a line for the tool result, or '' when there is no network editor."""
    operators = [o for o in operators if o is not None]
    pane = current_pane(env)
    if pane is None or not operators:
        return ""
    network = operators[0].parent()
    try:
        if pane.owner is None or pane.owner.path != network.path:
            pane.owner = network
        if select:
            for child in network.children:
                if getattr(child, "selected", False):
                    child.selected = False
            for operator in operators:
                operator.selected = True
            operators[-1].current = True
        if len(operators) == 1:
            pane.home(zoom=False, op=operators[0])
        else:
            pane.homeSelected(zoom=True)
    except Exception as exc:
        return "editor: could not show %s (%s)" % (network.path, exc)
    return "editor: showing %s" % network.path
