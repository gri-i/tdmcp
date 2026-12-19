"""get_op, describe_op_type, find_ops: what operators are and how they are set."""

import difflib
import re

from ..env import td_module
from ..registry import ToolError
from .common import (
    clip, current_network, describe_inputs, describe_par, family, flags, fmt_value,
    is_changed, is_hidden, is_pulse, page_name, problem_lines, resolve, resolve_many, walk,
)

MAX_PAR_LINES = 300
TYPE_NAME = re.compile(r"^[A-Za-z][A-Za-z0-9]*$")
_type_cache = {}
_info_cache = {}  # type name -> (par infos, par groups, flags) of a fresh operator


# -- get_op ----------------------------------------------------------------

def _info_line(operator):
    fam = family(operator)
    try:
        if fam == "TOP":
            return "image: %dx%d" % (operator.width, operator.height)
        if fam == "CHOP":
            names = [c.name for c in operator.chans()][:20]
            more = " …" if operator.numChans > 20 else ""
            return "channels: %d x %d samples @ %s/s: %s%s" % (
                operator.numChans, operator.numSamples, fmt_value(operator.rate), ", ".join(names), more)
        if fam == "DAT":
            if getattr(operator, "isTable", False):
                return "table: %d rows x %d cols" % (operator.numRows, operator.numCols)
            return "text: %d lines" % len(operator.text.splitlines())
        if fam in ("SOP", "POP"):
            points = getattr(operator, "numPoints", "?")
            prims = getattr(operator, "numPrims", "?")
            if isinstance(prims, int) and prims < 0:  # 2025.32460: -1 when a POP mixes prim types
                prims = "?"
            return "geometry: %s points, %s prims" % (points, prims)
        if fam == "COMP":
            return "children: %d" % len(operator.children)
    except Exception as exc:
        return "info unavailable: %s" % exc
    return None


def _op_block(operator, all_pars):
    lines = ["%s %s%s" % (operator.path, operator.OPType,
                          (" [%s]" % ",".join(flags(operator))) if flags(operator) else "")]
    inputs = describe_inputs(operator)
    outputs = [o.name for o in getattr(operator, "outputs", [])]
    if inputs or outputs:
        lines.append("inputs: %s   outputs: %s" % (", ".join(inputs) or "-", ", ".join(outputs) or "-"))
    docked = [d.name for d in getattr(operator, "docked", [])]
    if docked:
        lines.append("docked: %s" % ", ".join(docked))
    info = _info_line(operator)
    if info:
        lines.append(info)
    comment = getattr(operator, "comment", "")
    if comment:
        lines.append("comment: %s" % comment)
    lines.extend(problem_lines(operator))

    pars = [p for p in operator.pars() if not is_hidden(p)]
    if all_pars:
        chosen = pars
        lines.append("pars (all %d):" % len(pars))
    else:
        chosen = [p for p in pars if is_changed(p) and not is_pulse(p)]
        lines.append("pars (changed %d of %d):" % (len(chosen), len(pars)) if chosen
                     else "pars: all at defaults (%d)" % len(pars))
    page = None
    for count, par in enumerate(chosen):
        if count >= MAX_PAR_LINES:
            lines.append("  … %d more; ask for fewer operators" % (len(chosen) - count))
            break
        if all_pars and page_name(par) != page:
            page = page_name(par)
            lines.append(" page %s:" % page)
        custom = " (custom)" if getattr(par, "isCustom", False) else ""
        lines.append("  " + describe_par(par) + custom)
    return "\n".join(lines)


def get_op(env, path=None, paths=None, all_pars=False):
    operators = resolve_many(env, path, paths)
    return clip("\n\n".join(_op_block(o, all_pars) for o in operators))


# -- describe_op_type ------------------------------------------------------

def _known_types(env):
    names = set()
    families = env.families or {}
    for members in getattr(families, "values", lambda: [])():
        for cls in members:
            names.add(getattr(cls, "__name__", str(cls)))
    if not names:
        suffixes = ("TOP", "CHOP", "SOP", "DAT", "COMP", "MAT", "POP")
        names = {k for k in env.td_globals if k.endswith(suffixes) and k[:1].islower()}
        td = td_module()
        if td is not None:
            names |= {k for k in vars(td) if k.endswith(suffixes) and k[:1].islower()}
    return names


def _scratch(env):
    scratch = env.root.op("scratch")
    if scratch is None:
        scratch = env.root.create(env.optype("baseCOMP") or "baseCOMP", "scratch")
        scratch.nodeX, scratch.nodeY = 0, -300
        scratch.comment = "tdmcp: temporary operators for describe_op_type"
    scratch.allowCooking = False  # probes must not open devices, ports or files
    return scratch


MENU_STYLES = ("Menu", "StrMenu")
HELP_LIMIT = 500


def _par_line(par, detailed):
    style = str(getattr(par, "style", ""))
    bits = ["%s" % par.name, style]
    if detailed:
        bits.append("label %r" % getattr(par, "label", ""))
    bits.append("default %s" % fmt_value(par.default))
    menu = list(getattr(par, "menuNames", []) or []) if style in MENU_STYLES else []
    if menu:
        shown = menu if detailed else menu[:24]
        bits.append("[%s%s]" % ("|".join(shown), "|…" if len(menu) > len(shown) else ""))
    low = getattr(par, "min", None) if getattr(par, "clampMin", False) else None
    high = getattr(par, "max", None) if getattr(par, "clampMax", False) else None
    if low is not None and high is not None:
        bits.append("range %s..%s" % (fmt_value(low), fmt_value(high)))
    elif low is not None:
        bits.append("min %s" % fmt_value(low))
    elif high is not None:
        bits.append("max %s" % fmt_value(high))
    line = "  " + "  ".join(bits)
    if detailed:
        help_text = " ".join(str(getattr(par, "help", "") or "").split())
        if help_text:
            if len(help_text) > HELP_LIMIT:
                help_text = help_text[:HELP_LIMIT] + "…"
            line += "\n    " + help_text
    return line


def describe_op_type(env, type, pars=None):
    if not TYPE_NAME.match(type or ""):
        raise ToolError("type must look like 'noiseTOP' or 'lfoCHOP'")
    cls = env.optype(type)
    if cls is None:
        close = difflib.get_close_matches(type, sorted(_known_types(env)), n=6, cutoff=0.5)
        hint = ("; did you mean: %s" % ", ".join(close)) if close else ""
        raise ToolError("unknown operator type '%s'%s" % (type, hint))
    key = (type, tuple(pars or ()))
    if key in _type_cache:
        return _type_cache[key]

    probe = _scratch(env).create(cls, "probe")
    try:
        all_pars = [p for p in probe.pars() if not is_hidden(p)]
        wanted = set(pars or ())
        if wanted:
            missing = wanted - {p.name for p in all_pars}
            if missing:
                names = sorted(p.name for p in all_pars)
                hints = {m: difflib.get_close_matches(m, names, n=3) for m in missing}
                raise ToolError("no such parameter(s): %s" % "; ".join(
                    "%s (close: %s)" % (m, ", ".join(h) or "none") for m, h in sorted(hints.items())))
            chosen = [p for p in all_pars if p.name in wanted]
        else:
            chosen = all_pars
        pages = []
        for par in chosen:
            if page_name(par) not in pages:
                pages.append(page_name(par))
        lines = ["%s — %d parameters, pages: %s" % (type, len(all_pars), ", ".join(pages))]
        page = None
        for par in chosen:
            if page_name(par) != page:
                page = page_name(par)
                lines.append("page %s:" % page)
            lines.append(_par_line(par, detailed=bool(wanted)))
        text = clip("\n".join(lines))
    finally:
        for docked in list(getattr(probe, "docked", [])):
            docked.destroy()
        probe.destroy()
    _type_cache[key] = text
    return text


def type_info(env, type):
    """Parameter infos, parameter groups and flags of a fresh operator of a type (cached)."""
    from .pars import available_flags, describe_pars

    if type in _info_cache:
        return _info_cache[type]
    cls = env.optype(type) if TYPE_NAME.match(type or "") else None
    if cls is None:
        close = difflib.get_close_matches(type or "", sorted(_known_types(env)), n=6, cutoff=0.5)
        hint = ("; did you mean: %s" % ", ".join(close)) if close else ""
        raise ToolError("unknown operator type '%s'%s" % (type, hint))
    probe = _scratch(env).create(cls, "probe")
    try:
        infos, groups = describe_pars(probe)
        result = (infos, groups, available_flags(probe))
    finally:
        for docked in list(getattr(probe, "docked", [])):
            docked.destroy()
        probe.destroy()
    _info_cache[type] = result
    return result


# -- find_ops --------------------------------------------------------------

def find_ops(env, name=None, type=None, root=None, max_results=50, max_depth=None):
    if not name and not type:
        raise ToolError("give name, type or both")
    base = resolve(env, root, default_to_here=False) if root else (env.op("/project1") or env.op("/"))
    name_l, type_l = (name or "").lower(), (type or "").lower()
    found = []
    total = 0
    for operator in walk(env, base, max_depth=max_depth):
        if name_l and name_l not in operator.name.lower():
            continue
        if type_l and type_l not in operator.OPType.lower():
            continue
        total += 1
        if len(found) < max_results:
            marks = flags(operator)
            found.append("%s\t%s%s" % (operator.path, operator.OPType, ("\t" + ",".join(marks)) if marks else ""))
    if not found:
        return "no operators match under %s" % base.path
    tail = "\n… %d more; raise max_results or narrow root" % (total - len(found)) if total > len(found) else ""
    return clip("%d found under %s\n" % (total, base.path) + "\n".join(found) + tail)


def register(reg):
    reg.tool(
        "get_op",
        "Inspect operators: flags, inputs/outputs, docked ops, resolution/channels/rows, errors, and "
        "parameters. By default only parameters that differ from defaults (value, expression, export or bind); "
        "all_pars=true lists every parameter by page. Without path/paths it inspects *this (the current op).",
        properties={
            "path": {"type": "string", "description": "Operator path, absolute or relative to *here."},
            "paths": {"type": "array", "items": {"type": "string"}, "description": "Several operators at once."},
            "all_pars": {"type": "boolean", "default": False, "description": "List every parameter, not only changed ones."},
        },
    )(get_op)
    reg.tool(
        "describe_op_type",
        "Real parameter names of an operator type in this TouchDesigner build: name, style, default, menu "
        "entries, range. Call it before setting parameters on a type you have not inspected: parameter names "
        "from memory are often wrong. Pass pars for labels and help text of specific parameters.",
        properties={
            "type": {"type": "string", "description": "Operator type, e.g. 'noiseTOP', 'audiospectrumCHOP', 'glslTOP'."},
            "pars": {"type": "array", "items": {"type": "string"}, "description": "Only these parameters, with details."},
        },
        required=("type",),
    )(describe_op_type)
    reg.tool(
        "find_ops",
        "Find operators by name and/or type (case-insensitive substrings) under a root. Returns path, type, flags.",
        properties={
            "name": {"type": "string", "description": "Substring of the operator name."},
            "type": {"type": "string", "description": "Substring of the type, e.g. 'glsl', 'TOP', 'audiodeviceinCHOP'."},
            "root": {"type": "string", "description": "Where to search. Default /project1."},
            "max_results": {"type": "integer", "minimum": 1, "maximum": 500, "default": 50},
            "max_depth": {"type": "integer", "minimum": 1, "maximum": 50},
        },
    )(find_ops)
