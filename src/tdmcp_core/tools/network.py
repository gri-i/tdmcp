"""list_ops: compact view of a network."""

from .common import clip, describe_inputs, flags, is_ours, is_system, resolve

MAX_LINES = 400


def _line(env, operator, indent):
    parts = ["  " * indent + operator.name, operator.OPType]
    marks = flags(operator)
    if is_ours(env, operator):
        marks.append("tdmcp-plugin")
    if marks:
        parts.append("[%s]" % ",".join(marks))
    inputs = describe_inputs(operator)
    if inputs:
        parts.append("<- " + ", ".join(inputs))
    return " ".join(parts)


def list_ops(env, path=None, depth=0, type=None, include_system=False):
    target = resolve(env, path)
    if not getattr(target, "isCOMP", False):
        target = target.parent()
    needle = (type or "").lower()
    lines = [target.path]
    hidden = 0

    def walk(comp, level):
        nonlocal hidden
        for child in sorted(comp.children, key=lambda o: o.name.lower()):
            if not include_system and is_system(child.path):
                continue
            if len(lines) > MAX_LINES:
                hidden += 1
                continue
            if not needle or needle in child.OPType.lower():
                lines.append(_line(env, child, level))
            if level < depth and getattr(child, "isCOMP", False) and not is_ours(env, child):
                walk(child, level + 1)

    walk(target, 0)
    if len(lines) == 1:
        lines.append("(empty)" if not needle else "(no operators of type '%s')" % type)
    if hidden:
        lines.append("… %d more operators not shown; narrow with path, depth or type" % hidden)
    return clip("\n".join(lines))


def register(reg):
    reg.tool(
        "list_ops",
        "List operators in a network as compact text: one line per operator with name, type, flags "
        "(bypass, locked, !cook, err, warn, ch:N children) and its inputs after '<-'. "
        "Without path it lists the network the user is looking at (*here).",
        properties={
            "path": {"type": "string", "description": "COMP path, absolute or relative to *here. Default: *here."},
            "depth": {"type": "integer", "minimum": 0, "maximum": 3, "default": 0,
                      "description": "How many levels of child COMPs to expand."},
            "type": {"type": "string", "description": "Only show operators whose type contains this text, e.g. 'TOP' or 'noise'."},
            "include_system": {"type": "boolean", "default": False,
                               "description": "Also show /local, /sys, /ui, /perform."},
        },
    )(list_ops)
