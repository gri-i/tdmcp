"""Create OP's own defaults. Typing '=' in Create OP saves the selected operator's settings for its type;
from then on the launcher creates that type with them. Only the launcher uses them: the agent's tools
create plain operators. One JSON file per type in ~/.tdmcp/defaults, shared by every project.

Saved: every built-in parameter that differs from TouchDesigner's default, as a value, an expression or
a bind (exports and custom parameters are left out), and the bypass, viewer and allowCooking flags.
Display and render flags are not saved: they depend on the network the operator lands in."""

import json
import os
import time

FLAGS = ("bypass", "viewer", "allowCooking")


def folder():
    return os.path.join(os.path.expanduser("~"), ".tdmcp", "defaults")


def _file(optype, where=None):
    return os.path.join(where or folder(), "%s.json" % optype)


def _plain(value):
    if hasattr(value, "path") and not isinstance(value, (str, list, tuple)):
        return value.path  # an operator reference
    if isinstance(value, (bool, int, float, str)) or value is None:
        return value
    return str(value)


def capture(operator):
    """The operator's settings that differ from TD's defaults: {type, from, saved, pars, flags}."""
    from ..tools.common import is_changed, is_hidden, is_pulse, par_mode
    pars = {}
    for par in operator.pars():
        if getattr(par, "isCustom", False) or getattr(par, "readOnly", False) or is_hidden(par) or is_pulse(par):
            continue
        if not is_changed(par):
            continue
        mode = par_mode(par)
        if mode == "EXPRESSION":
            pars[par.name] = {"expr": par.expr}
        elif mode == "BIND":
            pars[par.name] = {"bind": getattr(par, "bindExpr", "")}
        elif mode == "CONSTANT":
            pars[par.name] = _plain(par.val)
    flags = {name: bool(getattr(operator, name)) for name in FLAGS if hasattr(operator, name)}
    return {"type": str(operator.OPType), "from": operator.path, "saved": time.strftime("%Y-%m-%d %H:%M"),
            "pars": pars, "flags": flags}


def save(operator, where=None):
    data = capture(operator)
    path = _file(data["type"], where)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=1, ensure_ascii=False)
    return data


def load(optype, where=None):
    try:
        with open(_file(optype, where), encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return None


def forget(optype, where=None):
    try:
        os.remove(_file(optype, where))
        return True
    except OSError:
        return False


def saved_types(where=None):
    try:
        names = os.listdir(where or folder())
    except OSError:
        return set()
    return {n[:-5] for n in names if n.endswith(".json")}


def apply(env, operator, data):
    """Set the saved parameters and flags on a new operator; returns the names that did not take."""
    from ..tools.pars import apply_spec
    failed = []
    for name, spec in (data.get("pars") or {}).items():
        if not hasattr(operator.par, name):
            failed.append(name)
            continue
        try:
            apply_spec(env, operator, name, spec)
        except Exception:
            failed.append(name)
    for name, value in (data.get("flags") or {}).items():
        try:
            if hasattr(operator, name) and getattr(operator, name) != value:
                setattr(operator, name, value)
        except Exception:
            failed.append(name)
    return failed
