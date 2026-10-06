"""Changing the project: create_op, set_pars, connect, disconnect, delete_ops, set_dat_text,
navigate_to, reinit_extension, undo_last. Every call that changes something is one undo step."""

import sys

from ..registry import ToolError
from .common import (
    clip, current_pane, describe_inputs, destroy, family, problem_lines, resolve, resolve_comp, resolve_many,
    show, undo_block, undo_floor,
)
from .inspect import type_info
from .layout import free_origin, move
from .pars import (
    apply_flags, apply_spec, available_flags, check_flags, check_spec, describe_pars, raise_problems,
)

NAME_CHARS = set("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_")


def check_name(name):
    if not name or not set(name) <= NAME_CHARS or name[0].isdigit():
        raise ToolError("operator names use letters, digits and _, and do not start with a digit: %r" % name)


# -- set_pars ----------------------------------------------------------------

def _check_edit(operator, pars, flags):
    infos, groups = describe_pars(operator)
    problems = []
    for name, spec in (pars or {}).items():
        problem = check_spec(operator.name, name, spec, infos, groups)
        if problem:
            problems.append(problem)
    problems.extend(check_flags(operator.name, available_flags(operator), flags))
    return problems


def _apply_edit(env, operator, pars, flags, comment=None, refs=None):
    changes = [apply_spec(env, operator, name, spec, refs) for name, spec in (pars or {}).items()]
    changes.extend(apply_flags(operator, flags))
    if comment is not None and comment != getattr(operator, "comment", ""):
        operator.comment = comment
        changes.append("comment set")
    return changes


def set_pars(env, path=None, paths=None, pars=None, flags=None, comment=None, ops=None):
    if ops:
        if path or paths or pars or flags or comment is not None:
            raise ToolError("use either ops, or path/paths with pars/flags/comment")
        jobs = []
        for item in ops:
            if not isinstance(item, dict) or "path" not in item:
                raise ToolError("each entry of ops needs a path")
            extra = sorted(set(item) - {"path", "pars", "flags", "comment"})
            if extra:
                raise ToolError("unknown key(s) in ops entry: %s" % ", ".join(extra))
            jobs.append((resolve(env, item["path"]), item.get("pars"), item.get("flags"), item.get("comment")))
    else:
        if not (pars or flags or comment is not None):
            raise ToolError("nothing to set: give pars, flags or comment")
        jobs = [(o, pars, flags, comment) for o in resolve_many(env, path, paths)]

    problems = []
    for operator, job_pars, job_flags, _comment in jobs:
        problems.extend(_check_edit(operator, job_pars, job_flags))
    raise_problems(problems)

    lines = []
    with undo_block(env, "set_pars"):
        for operator, job_pars, job_flags, job_comment in jobs:
            changes = _apply_edit(env, operator, job_pars, job_flags, job_comment)
            lines.append("%s: %s" % (operator.path, "; ".join(changes) or "no change"))
    return clip("\n".join(lines))


# -- create_op -----------------------------------------------------------------

def create_op(env, type, name=None, parent=None, pars=None, flags=None, comment=None, input=None,
              output=None, x=None, y=None, navigate=True):
    parent_op = resolve_comp(env, parent)
    if name:
        check_name(name)
    infos, groups, op_flags = type_info(env, type)
    problems = [p for p in (check_spec(type, n, s, infos, groups) for n, s in (pars or {}).items()) if p]
    problems.extend(check_flags(type, op_flags, flags))
    source = resolve(env, input) if input else None
    target = resolve(env, output) if output else None
    raise_problems(problems)
    if (x is None) != (y is None):
        raise ToolError("give both x and y, or neither")

    lines = []
    with undo_block(env, "create_op"):
        if x is None:
            x, top = free_origin(parent_op)
        cls = env.optype(type)
        made = parent_op.create(cls, name) if name else parent_op.create(cls)
        if y is None:
            y = top - (getattr(made, "nodeHeight", 0) or 90)
        move(made, x, y)
        renamed = " (%s was taken)" % name if name and made.name != name else ""
        lines.append("created %s (%s)%s" % (made.path, made.OPType, renamed))
        changes = _apply_edit(env, made, pars, flags, comment)
        if changes:
            lines.append("set: " + "; ".join(changes))
        if target is not None:
            # input and output already wired together: put the new operator into that wire
            fed = [i for i, c in enumerate(target.inputConnectors)
                   if source is not None and any(x.owner.path == source.path for x in c.connections)]
            index = fed[0] if fed else _free_input(target.inputConnectors)
        if source is not None:
            made.inputConnectors[0].connect(source)
            lines.append("input: %s -> %s" % (source.name, made.name))
        if target is not None:
            target.inputConnectors[index].connect(made)
            lines.append("output: %s -> %s input %d%s" % (
                made.name, target.name, index, " (inserted into the %s wire)" % source.name if fed else ""))
    errors = _errors(made)
    if errors:
        lines.append(errors)
    if navigate:
        line = show(env, [made])
        if line:
            lines.append(line)
    return "\n".join(lines)


def _errors(operator):
    try:
        text = operator.errors()
    except Exception:
        return ""
    return "\n".join(problem_lines(operator)) if text else ""


# -- connect / disconnect --------------------------------------------------------

def _free_input(connectors):
    for index, connector in enumerate(connectors):
        if not connector.connections:
            return index
    return len(connectors) - 1


def _connectors(operator, side, comp):
    attr = ("%sCOMPConnectors" if comp else "%sConnectors") % side
    connectors = list(getattr(operator, attr, []) or [])
    if not connectors:
        kind = "COMP " if comp else ""
        raise ToolError("%s (%s) has no %s%s connectors" % (operator.path, operator.OPType, kind, side))
    return connectors


def connect(env, source, target, output=0, input=None, comp=False):
    src = resolve(env, source)
    dst = resolve(env, target)
    outs = _connectors(src, "output", comp)
    ins = _connectors(dst, "input", comp)
    if output >= len(outs):
        raise ToolError("%s has %d output(s)" % (src.name, len(outs)))
    index = _free_input(ins) if input is None else input
    if index >= len(ins):
        raise ToolError("%s has %d input(s) free to connect (0..%d)" % (dst.name, len(ins), len(ins) - 1))
    replaced = [c.owner.name for c in ins[index].connections] if ins[index].connections else []
    with undo_block(env, "connect"):
        try:
            ins[index].connect(outs[output])
        except Exception as exc:
            raise ToolError("TouchDesigner refused %s -> %s: %s" % (src.path, dst.path, exc))
    note = " (replaced %s)" % ", ".join(replaced) if replaced and replaced != [src.name] else ""
    return "%s -> %s input %d%s\ninputs of %s now: %s" % (
        src.name, dst.name, index, note, dst.name, ", ".join(describe_inputs(dst)) or "-")


def disconnect(env, target, input=None, source=None, comp=False):
    dst = resolve(env, target)
    ins = _connectors(dst, "input", comp)
    if input is not None:
        if input >= len(ins):
            raise ToolError("%s has %d input(s)" % (dst.name, len(ins)))
        chosen = [input]
    elif source:
        src = resolve(env, source)
        chosen = [i for i, c in enumerate(ins) if any(x.owner.path == src.path for x in c.connections)]
        if not chosen:
            raise ToolError("%s is not wired into %s" % (src.path, dst.path))
    else:
        raise ToolError("give input (index) or source (operator)")
    with undo_block(env, "disconnect"):
        for index in sorted(chosen, reverse=True):
            ins[index].disconnect()
    return "disconnected input(s) %s of %s\ninputs now: %s" % (
        ", ".join(map(str, sorted(chosen))), dst.path, ", ".join(describe_inputs(dst)) or "-")


# -- delete_ops ------------------------------------------------------------------

def delete_ops(env, path=None, paths=None):
    operators = resolve_many(env, path, paths) if (path or paths) else None
    if not operators:
        raise ToolError("give path or paths")
    gone = []
    with undo_block(env, "delete_ops"):
        for operator in operators:
            label = "%s (%s)" % (operator.path, operator.OPType)
            destroy(operator)
            gone.append(label)
    return "deleted %d: %s\nundo_last brings them back" % (len(gone), ", ".join(gone))


# -- set_dat_text ----------------------------------------------------------------

HISTORY_DEPTH = 20


def _history(dat):
    """Earlier texts of a DAT, newest last. TD's undo does not cover text set from Python, so we keep them;
    on sys, so they survive the hot reload of this package."""
    store = sys.__dict__.setdefault("_tdmcp_dat_history", {})
    return store.setdefault(dat.path, [])


def set_dat_text(env, path, text=None, find=None, replace=None, append=None, all=False, restore=False):
    dat = resolve(env, path)
    if family(dat) != "DAT":
        raise ToolError("%s is a %s, not a DAT" % (dat.path, dat.OPType))
    modes = [m for m, v in (("text", text), ("find", find), ("append", append), ("restore", restore or None))
             if v is not None]
    if len(modes) != 1:
        raise ToolError("give exactly one of: text (whole content), find + replace, append, restore")
    old = dat.text
    history = _history(dat)
    if restore:
        if not history:
            raise ToolError("no earlier text of %s is kept (only edits made by set_dat_text in this TD session)"
                            % dat.path)
        new, note = history.pop(), "restored the text before the last set_dat_text"
    elif text is not None:
        new, note = text, "replaced the whole text"
    elif append is not None:
        joiner = "" if not old or old.endswith("\n") else "\n"
        new, note = old + joiner + append, "appended %d line(s)" % len(append.splitlines())
    else:
        if replace is None:
            raise ToolError("find needs replace (use \"\" to delete the fragment)")
        count = old.count(find)
        if count == 0:
            raise ToolError("fragment not found in %s; read_dat shows the current text" % dat.path)
        if count > 1 and not all:
            raise ToolError("fragment occurs %d times in %s; make it longer to be unique, or all=true" % (
                count, dat.path))
        line = old[:old.index(find)].count("\n") + 1
        new = old.replace(find, replace) if all else old.replace(find, replace, 1)
        note = "replaced %d occurrence(s), first at line %d" % (count if all else 1, line)
    if not restore:
        history.append(old)
        del history[:-HISTORY_DEPTH]
    dat.text = new
    lines = ["%s: %s; %d lines now (was %d)" % (dat.path, note, len(new.splitlines()), len(old.splitlines()))]
    owner = getattr(dat, "dock", None)
    if owner is not None:  # a shader or callbacks DAT: cook the owner now, so its errors show at once
        try:
            owner.cook(force=True)
        except Exception:
            pass
        problems = problem_lines(owner)
        if problems:
            lines.append("%s after the change:" % owner.path)
            lines.extend("  " + p for p in problems)
        elif str(owner.OPType).startswith("glsl"):
            lines.append("%s compiled without errors" % owner.path)
    lines.append("TD's undo does not cover DAT text: set_dat_text restore=true brings back the previous text")
    return "\n".join(lines)


# -- navigate_to, reinit_extension, undo_last -----------------------------------------

def navigate_to(env, path, enter=False):
    target = resolve(env, path)
    if enter:
        if not getattr(target, "isCOMP", False):
            raise ToolError("%s is not a COMP; enter only opens COMPs" % target.path)
        pane = current_pane(env)
        if pane is None:
            return "no network editor is open"
        pane.owner = target
        pane.home(zoom=True)
        return "editor: showing %s" % target.path
    return show(env, [target]) or "no network editor is open"


def reinit_extension(env, path):
    comp = resolve_comp(env, path)
    with undo_block(env, "reinit_extension"):
        if hasattr(comp, "initializeExtensions"):
            comp.initializeExtensions()
        else:
            comp.par.reinitextensions.pulse()
    names = [type(e).__name__ for e in (getattr(comp, "extensions", None) or []) if e is not None]
    lines = ["re-initialized extensions of %s: %s" % (comp.path, ", ".join(names) or "none")]
    errors = _errors(comp)
    if errors:
        lines.append(errors)
    return "\n".join(lines)


# TD records these on its own after a change (docked nodes re-settle), so they would hide the real step.
COSMETIC_STEPS = ("Move Node",)


def undo_last(env, steps=1, redo=False):
    undo = env.ui.undo

    def top(stack_name):
        names = list(getattr(undo, stack_name) or [])
        return str(names[0]) if names else None

    def depth():
        return len(list(getattr(undo, "undoStack", None) or []))

    floor = 0 if redo else undo_floor(env)
    done, blocked = [], None
    for _ in range(steps):
        if not redo and depth() - floor <= 0 and top("undoStack") is not None:
            names = [str(n) for n in undo.undoStack]
            blocked = next((n for n in names if n not in COSMETIC_STEPS), names[0])
            break
        if redo:
            name = top("redoStack")
            if name is None:
                break
            undo.redo()
            done.append(name)
            while top("redoStack") in COSMETIC_STEPS:  # the node moves that came with it
                undo.redo()
        else:
            name = top("undoStack")
            while name in COSMETIC_STEPS and depth() > 1 and depth() - floor > 1:
                undo.undo()  # fold node moves into the step before them
                name = top("undoStack")
            if name is None:
                break
            undo.undo()
            done.append(name)
    lines = []
    if done:
        lines.append("%s: %s" % ("redone" if redo else "undone", "; ".join(done)))
    if blocked is not None:
        lines.append("stopped before '%s': that step is older than tdmcp's server in this session and may be the "
                     "one that added tdmcp itself; undoing it from here could remove the server mid-call and crash "
                     "TouchDesigner. Ask the user to undo it in TD by hand (Cmd/Ctrl+Z) if they want it." % blocked)
    if not lines:
        return "nothing to %s" % ("redo" if redo else "undo")
    return "\n".join(lines)


# -- registration ----------------------------------------------------------------------

PAR_SPEC_HELP = (
    "Values: 5, true, 'random' (menus take a name, label or index), [1280, 720] for a group such as "
    "resolution or t; {\"expr\": \"...\"}, {\"bind\": \"...\"}, {\"pulse\": true}, {\"default\": true}. "
)
FLAGS_SCHEMA = {"type": "object", "description": "bypass, lock, display, render, viewer, allowCooking, expose: "
                                                 "true/false."}


def register(reg):
    reg.tool(
        "create_op",
        "Create one operator in the free space right of the network and show it in the user's editor. "
        "Optionally set parameters, wire input (op feeding the new one) and output (op the new one feeds). "
        "Call describe_op_type first for parameter names. For more than two operators use build_network. "
        + PAR_SPEC_HELP,
        properties={
            "type": {"type": "string", "description": "Operator type, e.g. 'noiseTOP', 'glslTOP', 'lfoCHOP'."},
            "name": {"type": "string", "description": "Name; TD adds a number when taken."},
            "parent": {"type": "string", "description": "COMP to create in. Default: *here."},
            "pars": {"type": "object", "description": "Parameter name -> value or spec."},
            "flags": FLAGS_SCHEMA,
            "comment": {"type": "string"},
            "input": {"type": "string", "description": "Operator to wire into the new one's first input."},
            "output": {"type": "string", "description": "Operator the new one feeds: into the wire from input when "
                                                         "they are already wired, else its first free input."},
            "x": {"type": "integer"},
            "y": {"type": "integer"},
            "navigate": {"type": "boolean", "default": True},
        },
        required=("type",),
        read_only=False,
    )(create_op)
    reg.tool(
        "set_pars",
        "Set parameters, flags or the comment of operators, one undo step. Every name is checked before "
        "anything changes; a wrong name or menu entry changes nothing and lists close names. "
        "Same settings for path/paths, or per-operator settings in ops. " + PAR_SPEC_HELP,
        properties={
            "path": {"type": "string"},
            "paths": {"type": "array", "items": {"type": "string"}},
            "pars": {"type": "object", "description": "Parameter name -> value or spec."},
            "flags": FLAGS_SCHEMA,
            "comment": {"type": "string"},
            "ops": {"type": "array", "items": {"type": "object"},
                    "description": "[{path, pars, flags, comment}, ...] for different settings per operator."},
        },
        read_only=False,
    )(set_pars)
    reg.tool(
        "connect",
        "Wire source's output into target's input (default: target's first free input; an occupied input is "
        "replaced). comp=true uses COMP connectors.",
        properties={
            "source": {"type": "string"},
            "target": {"type": "string"},
            "output": {"type": "integer", "minimum": 0, "default": 0},
            "input": {"type": "integer", "minimum": 0},
            "comp": {"type": "boolean", "default": False},
        },
        required=("source", "target"),
        read_only=False,
    )(connect)
    reg.tool(
        "disconnect",
        "Unwire an input of target: by index (input) or whatever comes from source.",
        properties={
            "target": {"type": "string"},
            "input": {"type": "integer", "minimum": 0},
            "source": {"type": "string"},
            "comp": {"type": "boolean", "default": False},
        },
        required=("target",),
        read_only=False,
    )(disconnect)
    reg.tool(
        "delete_ops",
        "Delete operators (with their docked DATs) as one undo step; undo_last brings them back.",
        properties={
            "path": {"type": "string"},
            "paths": {"type": "array", "items": {"type": "string"}},
        },
        read_only=False,
    )(delete_ops)
    reg.tool(
        "set_dat_text",
        "Write a DAT: the whole text, a find/replace of an exact fragment (must be unique unless all=true), "
        "or append. For shaders and scripts; a GLSL TOP's code lives in its docked DATs (name_pixel...): "
        "the GLSL operator is cooked at once and its compile errors returned. TD's undo does not cover DAT "
        "text: restore=true brings back the text before the previous set_dat_text.",
        properties={
            "path": {"type": "string"},
            "text": {"type": "string", "description": "New whole text."},
            "find": {"type": "string", "description": "Exact fragment to replace."},
            "replace": {"type": "string"},
            "append": {"type": "string"},
            "all": {"type": "boolean", "default": False},
            "restore": {"type": "boolean", "default": False},
        },
        required=("path",),
        read_only=False,
    )(set_dat_text)
    reg.tool(
        "navigate_to",
        "Show an operator in the user's network editor: open its network, select it, centre it. enter=true "
        "opens a COMP itself. create_op and build_network do this on their own.",
        properties={
            "path": {"type": "string"},
            "enter": {"type": "boolean", "default": False},
        },
        required=("path",),
        read_only=False,
    )(navigate_to)
    reg.tool(
        "reinit_extension",
        "Re-initialize the Python extensions of a COMP after editing their code; reports errors.",
        properties={"path": {"type": "string"}},
        required=("path",),
        read_only=False,
    )(reinit_extension)
    reg.tool(
        "undo_last",
        "Undo the last step(s) in TouchDesigner, whoever made them (the user or tdmcp); redo=true redoes. "
        "Node moves TD records on its own are folded into the step before them. Returns the step names. "
        "DAT text is not in TD's undo: use set_dat_text restore=true.",
        properties={
            "steps": {"type": "integer", "minimum": 1, "maximum": 20, "default": 1},
            "redo": {"type": "boolean", "default": False},
        },
        read_only=False,
    )(undo_last)
