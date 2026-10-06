"""Where operators go: free space to the right of a network, chains laid out left to right.

TouchDesigner's network y axis grows upward; nodeX/nodeY is a node's bottom-left corner.
"""

from ..registry import ToolError
from .common import is_ours, resolve_comp, resolve_many, show, undo_block

GAP_X = 60      # between columns of a chain
GAP_Y = 40      # between rows
FREE_GAP = 140  # between the existing network and new operators


def size(operator):
    return (getattr(operator, "nodeWidth", 0) or 130, getattr(operator, "nodeHeight", 0) or 90)


def is_docked(operator):
    return getattr(operator, "dock", None) is not None


def _below(operator):
    """How far the operator's docked DATs reach below it."""
    reach = 0
    for docked in getattr(operator, "docked", []) or []:
        reach = max(reach, operator.nodeY - docked.nodeY)
    return reach


def free_origin(parent, exclude=()):
    """Top-left corner of the free space to the right of everything in parent."""
    skip = {o.path for o in exclude}
    others = [c for c in parent.children if c.path not in skip]
    if not others:
        return 0, 0
    right = max(o.nodeX + size(o)[0] for o in others)
    top = max(o.nodeY + size(o)[1] for o in others)
    return right + FREE_GAP, top


def move(operator, x, y):
    """Move an operator; its docked DATs keep their place relative to it."""
    docked = [(d, d.nodeX, d.nodeY) for d in getattr(operator, "docked", []) or []]
    dx, dy = x - operator.nodeX, y - operator.nodeY
    operator.nodeX, operator.nodeY = x, y
    for d, old_x, old_y in docked:
        if (d.nodeX, d.nodeY) == (old_x, old_y):  # TD did not carry it along
            d.nodeX, d.nodeY = old_x + dx, old_y + dy


def _mean(values):
    return sum(values) / len(values) if values else float("inf")


def arrange(operators, left, top):
    """Lay operators out as chains: a column per step from the sources, wired left to right.

    Rows follow the wiring (each operator sits level with what feeds it), so wires do not cross more than
    they must; operators wired to nothing go last."""
    ops = [o for o in operators if not is_docked(o)]
    known = {o.path for o in ops}
    feeds = {o.path: [s for s in (getattr(o, "inputs", []) or []) if s is not None and s.path in known]
             for o in ops}
    consumers = {o.path: [] for o in ops}
    for o in ops:
        for src in feeds[o.path]:
            consumers[src.path].append(o)

    depth = {o.path: 0 for o in ops}
    for _ in range(len(ops)):  # longest path from a source; bounded, so a loop cannot hang
        changed = False
        for o in ops:
            for src in feeds[o.path]:
                if depth[o.path] < depth[src.path] + 1:
                    depth[o.path] = depth[src.path] + 1
                    changed = True
        if not changed:
            break
    reach = {o.path: 0 for o in ops}  # how long a chain hangs off each operator
    for _ in range(len(ops)):
        changed = False
        for o in ops:
            for c in consumers[o.path]:
                if reach[o.path] < reach[c.path] + 1:
                    reach[o.path] = reach[c.path] + 1
                    changed = True
        if not changed:
            break

    columns = {}
    for o in ops:
        columns.setdefault(depth[o.path], []).append(o)
    order = sorted(columns)
    rank = {}

    def settle(column, key):
        columns[column].sort(key=key)
        for index, o in enumerate(columns[column]):
            rank[o.path] = index

    def by_inputs(o):
        return _mean([rank[s.path] for s in feeds[o.path] if s.path in rank])

    settle(order[0], lambda o: (not consumers[o.path], -reach[o.path]))
    for column in order[1:]:
        settle(column, by_inputs)
    # second pass: sources level with what they feed, then everything after them again
    settle(order[0], lambda o: (not consumers[o.path], _mean([rank[c.path] for c in consumers[o.path]])))
    for column in order[1:]:
        settle(column, by_inputs)

    x = left
    for column in order:
        members = columns[column]
        y = top
        for o in members:
            width, height = size(o)
            move(o, x, y - height)
            y -= height + _below(o) + GAP_Y
        x += max(size(o)[0] for o in members) + GAP_X


def layout(env, path=None, paths=None, navigate=True):
    """Tool: lay out operators as chains, starting where the leftmost of them stands."""
    if paths:
        operators = resolve_many(env, None, paths)
        parent = operators[0].parent()
        if any(o.parent().path != parent.path for o in operators):
            raise ToolError("layout works on operators of one network at a time")
    elif path:
        parent = resolve_comp(env, path)
        operators = [c for c in parent.children if not is_docked(c) and not is_ours(env, c)]
    else:
        raise ToolError("give path (a COMP: lay out everything inside it) or paths (these operators)")
    if not operators:
        return "nothing to lay out in %s" % parent.path
    left = min(o.nodeX for o in operators)
    top = max(o.nodeY + size(o)[1] for o in operators)
    with undo_block(env, "layout"):
        arrange(operators, left, top)
    lines = ["laid out %d operators in %s" % (len(operators), parent.path)]
    if navigate:
        line = show(env, operators)
        if line:
            lines.append(line)
    return "\n".join(lines)


def register(reg):
    reg.tool(
        "layout",
        "Tidy operators into chains wired left to right (a column per step from the sources), starting where "
        "the leftmost of them stands. path = a COMP: everything inside it; paths = just these operators. "
        "One undo step.",
        properties={
            "path": {"type": "string", "description": "A COMP whose contents to lay out."},
            "paths": {"type": "array", "items": {"type": "string"}, "description": "Operators of one network."},
            "navigate": {"type": "boolean", "default": True, "description": "Show the result in the network editor."},
        },
        read_only=False,
    )(layout)
