"""Checking and applying parameter specs, flags and $id references (set_pars, create_op, build_network).

A parameter spec is one of:
  5, 0.5, true, 'random', '/project1/noise1'   constant value (menus take a name, a label or an index)
  [1280, 720]                                  values of a parameter group such as 'resolution' or 't'
  {"expr": "absTime.seconds*0.1"}              expression
  {"bind": "op('ctrl').par.Speed"}             bind
  {"value": 3}                                 constant value, same as the bare value
  {"pulse": true}                              press a pulse parameter
  {"default": true}                            back to the default value
Everything is checked before anything changes, so a typo changes nothing.
"""

import difflib
import re

from ..registry import ToolError
from .common import fmt_value, par_mode

SPEC_KEYS = ("expr", "bind", "value", "pulse", "default")
FLAG_NAMES = ("bypass", "lock", "display", "render", "viewer", "allowCooking", "expose")
MENU_STYLES = ("Menu", "StrMenu")
REF = re.compile(r"\$([A-Za-z_][A-Za-z0-9_]*)")


class ParInfo:
    """What checking needs to know about one parameter; built from a live Par."""

    def __init__(self, par):
        self.name = par.name
        self.style = str(getattr(par, "style", ""))
        self.menu = list(getattr(par, "menuNames", []) or []) if self.style in MENU_STYLES else []
        self.labels = list(getattr(par, "menuLabels", []) or []) if self.style in MENU_STYLES else []
        group = getattr(par, "parGroup", None)
        self.group = getattr(group, "name", None)


def describe_pars(operator):
    """{name: ParInfo} and {group name: [par names]} of a live operator."""
    infos, groups = {}, {}
    for par in operator.pars():
        info = ParInfo(par)
        infos[info.name] = info
        if info.group and info.group != info.name:
            groups.setdefault(info.group, []).append(info.name)
    return infos, {g: names for g, names in groups.items() if len(names) > 1}


def substitute(text, refs):
    """Replace $id with the path of the operator built for that id; other $words stay."""
    if not refs or not isinstance(text, str) or "$" not in text:
        return text
    return REF.sub(lambda m: refs[m.group(1)].path if m.group(1) in refs else m.group(0), text)


def _menu_value(info, value):
    """The menu entry name for a name, label or index, or None."""
    if isinstance(value, bool):
        return None
    if isinstance(value, int) and 0 <= value < len(info.menu):
        return info.menu[value]
    if value in info.menu:
        return value
    if value in info.labels:
        return info.menu[info.labels.index(value)]
    lowered = {str(name).lower(): name for name in info.menu}
    return lowered.get(str(value).lower())


def check_spec(owner, name, spec, infos, groups):
    """Return a problem description, or None when the spec can be applied."""
    if isinstance(spec, list):
        if name not in groups:
            if name in infos:
                return "%s: %s takes one value, not a list" % (owner, name)
            return _unknown(owner, name, infos, groups)
        if len(spec) != len(groups[name]):
            return "%s: %s has %d values (%s)" % (owner, name, len(groups[name]), ", ".join(groups[name]))
        return None
    if name not in infos:
        return _unknown(owner, name, infos, groups)
    info = infos[name]
    if isinstance(spec, dict):
        keys = [k for k in spec if k in SPEC_KEYS]
        extra = sorted(set(spec) - set(SPEC_KEYS))
        if extra or len(keys) != 1:
            return "%s: %s spec must have exactly one of %s" % (owner, name, ", ".join(SPEC_KEYS))
        key = keys[0]
        if key in ("expr", "bind") and not isinstance(spec[key], str):
            return "%s: %s %s must be a string" % (owner, name, key)
        if key == "pulse" and info.style not in ("Pulse", "Momentary"):
            return "%s: %s is a %s parameter, not a pulse" % (owner, name, info.style)
        if key != "value":
            return None
        spec = spec["value"]
    if info.style == "Menu" and _menu_value(info, spec) is None:
        shown = ", ".join(info.menu[:40]) + (" …" if len(info.menu) > 40 else "")
        return "%s: %s has no entry %r; entries: %s" % (owner, name, spec, shown)
    if info.style in ("Pulse", "Momentary") and spec is not True:
        return "%s: %s is a pulse; use true or {\"pulse\": true}" % (owner, name)
    return None


def _unknown(owner, name, infos, groups):
    names = sorted(set(infos) | set(groups))
    close = difflib.get_close_matches(name, names, n=4, cutoff=0.6)
    return "%s: no parameter '%s'%s" % (owner, name, ("; close: " + ", ".join(close)) if close else "")


def check_flags(owner, operator_flags, flags_spec):
    problems = []
    for key, value in (flags_spec or {}).items():
        if key not in FLAG_NAMES:
            problems.append("%s: unknown flag '%s'; flags: %s" % (owner, key, ", ".join(FLAG_NAMES)))
        elif not isinstance(value, bool):
            problems.append("%s: flag %s must be true or false" % (owner, key))
        elif operator_flags is not None and key not in operator_flags:
            problems.append("%s: this operator has no %s flag" % (owner, key))
    return problems


def available_flags(operator):
    return {name for name in FLAG_NAMES if hasattr(operator, name)}


def raise_problems(problems):
    if problems:
        raise ToolError("nothing changed:\n" + "\n".join("  " + p for p in problems))


def apply_spec(env, operator, name, spec, refs=None):
    """Apply one checked spec; return 'name: before -> after'."""
    if isinstance(spec, list):
        group = getattr(operator.parGroup, name)
        before = tuple(group.val)
        group.val = tuple(substitute(v, refs) for v in spec)
        return "%s: %s -> %s" % (name, fmt_value(before), fmt_value(tuple(group.val)))

    par = getattr(operator.par, name)
    before = _show(par)
    modes = env.lookup("ParMode")
    if isinstance(spec, dict):
        key, value = next((k, spec[k]) for k in SPEC_KEYS if k in spec)
    else:
        key, value = "value", spec
    if key == "expr":
        par.expr = substitute(value, refs)
        if modes is not None:
            par.mode = modes.EXPRESSION
    elif key == "bind":
        par.bindExpr = substitute(value, refs)
        if modes is not None:
            par.mode = modes.BIND
    elif key == "pulse" or (key == "value" and str(getattr(par, "style", "")) in ("Pulse", "Momentary")):
        _press(par)
        return "%s: pulsed" % name
    elif key == "default":
        par.reset()
    else:
        info = ParInfo(par)
        if info.style == "Menu":
            value = _menu_value(info, value)
        par.val = substitute(value, refs)
        if modes is not None and par_mode(par) != "CONSTANT":
            par.mode = modes.CONSTANT
    return "%s: %s -> %s" % (name, before, _show(par))


def _press(par):
    """Press a pulse or momentary parameter.

    A Momentary parameter is on only while it is held: TouchDesigner 2025.32460 (and every
    older build) drops a bare .pulse() within the same frame, so it must stay on for one
    frame. 2025.33070 made the plain call work, and frames=1 is still valid there."""
    if str(getattr(par, "style", "")) == "Momentary":
        par.pulse(frames=1)
    else:
        par.pulse()


def _show(par):
    mode = par_mode(par)
    if mode == "EXPRESSION":
        return "expr %s" % par.expr
    if mode == "BIND":
        return "bind %s" % getattr(par, "bindExpr", "")
    return fmt_value(par.val)


def apply_flags(operator, flags_spec):
    changes = []
    for key, value in (flags_spec or {}).items():
        if getattr(operator, key) != value:
            setattr(operator, key, value)
            changes.append("%s %s" % (key, "on" if value else "off"))
    return changes
