"""get_context: what the user is looking at right now (*here, *this, *these)."""

from .. import MIN_BUILD, VERSION
from .common import current_pane, network_panes


def _label(operator):
    return "%s (%s)" % (operator.path, operator.OPType)


def get_context(env):
    from ..server import parse_build  # avoid an import cycle at module load

    full, parsed = parse_build(env.app)
    lines = [
        "project: %s  folder: %s" % (getattr(env.project, "name", "?"), getattr(env.project, "folder", "?")),
        "touchdesigner: %s  os: %s" % (full, getattr(env.app, "osName", "?")),
        "tdmcp: %s  port: %s" % (VERSION, env.config.get("port")),
    ]
    if parsed is not None and parsed < MIN_BUILD:
        lines.append("warning: TouchDesigner %s is older than the supported %d.%d" % ((full,) + MIN_BUILD))
    from .. import instances
    others = [i for i in instances.known() if not i["me"]]
    if others:
        lines.append("other TouchDesigners: %s (list_instances; add instance to a call to work there)" % ", ".join(
            "%d %s" % (i["port"], i["label"]) for i in others))

    pane = current_pane(env)
    if pane is None:
        lines.append("*here: no network editor is open")
        return "\n".join(lines)

    here = pane.owner
    lines.append("*here (network): %s" % here.path)
    current = getattr(here, "currentChild", None)
    lines.append("*this (current op): %s" % (_label(current) if current is not None else "none"))
    selected = list(getattr(here, "selectedChildren", []) or [])
    if selected:
        lines.append("*these (selected, %d): %s" % (len(selected), ", ".join(_label(o) for o in selected[:50])))
        if len(selected) > 50:
            lines.append("… and %d more selected" % (len(selected) - 50))
    else:
        lines.append("*these (selected): none")

    others = [p.owner.path for p in network_panes(env) if p.id != pane.id]
    if others:
        lines.append("other network editors: %s" % ", ".join(others))
    return "\n".join(lines)


def register(reg):
    reg.tool(
        "get_context",
        "Call this first in every chat. Returns the open project, TouchDesigner build, the network the "
        "user is looking at (*here / *тут), the current operator (*this / *этот) and the selected "
        "operators (*these / *эти).",
    )(get_context)
