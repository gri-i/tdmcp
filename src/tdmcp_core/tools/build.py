"""build_network: create, set up, wire and lay out a whole network in one call (one undo step)."""

import re

from ..registry import ToolError
from .common import clip, destroy, one_line, resolve_comp, show, undo_block
from .edit import _free_input, check_name
from .inspect import type_info
from .layout import arrange, free_origin, move
from .pars import apply_flags, apply_spec, check_flags, check_spec, substitute

ID = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
NODE_KEYS = {"id", "type", "name", "pars", "flags", "comment", "text", "code", "x", "y"}
CONN_KEYS = {"from", "to", "output", "input", "comp"}


def _parse_connection(item):
    """[from, to], [from, to, input] or {from, to, output, input, comp} -> dict."""
    if isinstance(item, list) and len(item) in (2, 3):
        conn = {"from": item[0], "to": item[1]}
        if len(item) == 3:
            conn["input"] = item[2]
        return conn
    if isinstance(item, dict) and {"from", "to"} <= set(item) and set(item) <= CONN_KEYS:
        return dict(item)
    raise ToolError("connection must be [from, to], [from, to, input] or {from, to, output, input, comp}: %r"
                    % (item,))


class Plan:
    def __init__(self, env, parent, nodes, connections, replace):
        self.env = env
        self.parent = parent
        self.nodes = nodes
        self.connections = [_parse_connection(c) for c in connections or []]
        self.replace = replace
        self.problems = []
        self.replaced = []
        self.ids = {}

    def check(self):
        names = set()
        for index, node in enumerate(self.nodes):
            if not isinstance(node, dict):
                self.problems.append("node %d is not an object" % index)
                continue
            self._check_node(index, node, names)
        for conn in self.connections:
            for end in ("from", "to"):
                if self._endpoint(conn[end], check_only=True) is None:
                    self.problems.append("connection %s -> %s: no node or operator '%s'" % (
                        conn["from"], conn["to"], conn[end]))
            for key in ("output", "input"):
                value = conn.get(key)
                if value is not None and (not isinstance(value, int) or isinstance(value, bool) or value < 0):
                    self.problems.append("connection %s -> %s: %s must be a number >= 0" % (
                        conn["from"], conn["to"], key))
        if self.problems:
            raise ToolError("nothing changed:\n" + "\n".join("  " + p for p in self.problems))

    def _check_node(self, index, node, names):
        extra = sorted(set(node) - NODE_KEYS)
        label = node.get("id") or "node %d" % index
        if extra:
            self.problems.append("%s: unknown key(s) %s; keys: %s" % (label, ", ".join(extra), ", ".join(sorted(NODE_KEYS))))
        node_id = node.get("id")
        if not isinstance(node_id, str) or not ID.match(node_id):
            self.problems.append("%s: id must look like 'noise' or 'feedback_1'" % label)
            return
        if node_id in self.ids:
            self.problems.append("%s: id used twice" % node_id)
            return
        self.ids[node_id] = node
        name = node.get("name") or node_id
        try:
            check_name(name)
        except ToolError as exc:
            self.problems.append("%s: %s" % (node_id, exc))
        if name in names:
            self.problems.append("%s: name '%s' used twice" % (node_id, name))
        names.add(name)
        existing = self.parent.op(name)
        if existing is not None:
            if self.replace:
                self.replaced.append(existing)
            else:
                self.problems.append("%s: %s already exists (replace=true rebuilds it)" % (node_id, existing.path))
        if ("x" in node) != ("y" in node):
            self.problems.append("%s: give both x and y, or neither" % node_id)
        try:
            infos, groups, flags = type_info(self.env, node.get("type") or "")
        except ToolError as exc:
            self.problems.append("%s: %s" % (node_id, exc))
            return
        for par, spec in (node.get("pars") or {}).items():
            problem = check_spec(node_id, par, spec, infos, groups)
            if problem:
                self.problems.append(problem)
        self.problems.extend(check_flags(node_id, flags, node.get("flags")))
        if "text" in node and not str(node["type"]).endswith("DAT"):
            self.problems.append("%s: text is for DATs; a %s takes code: {\"pixeldat\": \"...\"}" % (
                node_id, node["type"]))
        for par, code in (node.get("code") or {}).items():
            info = infos.get(par)
            if info is None or info.style != "DAT":
                dat_pars = sorted(n for n, i in infos.items() if i.style == "DAT")
                self.problems.append("%s: code goes to a DAT parameter; %s has: %s" % (
                    node_id, node["type"], ", ".join(dat_pars) or "none"))
            elif not isinstance(code, str):
                self.problems.append("%s: code for %s must be a string" % (node_id, par))

    def _endpoint(self, ref, check_only=False, refs=None):
        if not isinstance(ref, str):
            return None
        if refs is not None and ref in refs:
            return refs[ref]
        if ref in self.ids:
            return self.ids[ref] if check_only else None
        target = self.env.op(ref) if ref.startswith("/") else self.parent.op(ref)
        if target is not None and any(target.path == r.path for r in self.replaced):
            return None  # about to be rebuilt; refer to it by its node id
        return target

    def describe(self):
        lines = ["plan for %s (dry run, nothing changed):" % self.parent.path]
        for node in self.nodes:
            name = node.get("name") or node["id"]
            bits = []
            if node.get("pars"):
                bits.append("pars " + ", ".join(node["pars"]))
            if node.get("flags"):
                bits.append("flags " + ", ".join(node["flags"]))
            if node.get("text") is not None:
                bits.append("text %d lines" % len(node["text"].splitlines()))
            if node.get("code"):
                bits.append("code " + ", ".join(node["code"]))
            lines.append("  create %s %s%s" % (name, node["type"], (": " + "; ".join(bits)) if bits else ""))
        for old in self.replaced:
            lines.append("  replace existing %s (%s)" % (old.path, old.OPType))
        for conn in self.connections:
            lines.append("  wire %s -> %s%s" % (conn["from"], conn["to"],
                                                 (" input %d" % conn["input"]) if conn.get("input") is not None else ""))
        return "\n".join(lines)


def build_network(env, nodes, connections=None, parent=None, replace=False, dry_run=False, navigate=True):
    parent_op = resolve_comp(env, parent)
    if not nodes:
        raise ToolError("nodes is empty")
    plan = Plan(env, parent_op, nodes, connections, replace)
    plan.check()
    if dry_run:
        return plan.describe()

    refs, done = {}, []
    step = "start"
    with undo_block(env, "build_network"):
        try:
            for old in plan.replaced:
                step = "removing " + old.path
                destroy(old)
            left, top = free_origin(parent_op)
            for node in nodes:
                step = "creating " + node["id"]
                refs[node["id"]] = parent_op.create(env.optype(node["type"]), node.get("name") or node["id"])
            for node in nodes:
                made = refs[node["id"]]
                step = "setting up " + node["id"]
                if node.get("text") is not None:
                    made.text = substitute(node["text"], refs)
                for par, code in (node.get("code") or {}).items():
                    dat = getattr(made.par, par).eval()
                    if dat is None:
                        raise ToolError("%s.%s points to no DAT" % (made.name, par))
                    dat.text = substitute(code, refs)
                changes = [apply_spec(env, made, n, s, refs) for n, s in (node.get("pars") or {}).items()]
                changes.extend(apply_flags(made, node.get("flags")))
                if node.get("comment"):
                    made.comment = node["comment"]
                done.append((node, made, changes))
            wired = []
            for conn in plan.connections:
                step = "wiring %s -> %s" % (conn["from"], conn["to"])
                src = plan._endpoint(conn["from"], refs=refs)
                dst = plan._endpoint(conn["to"], refs=refs)
                side = "COMPConnectors" if conn.get("comp") else "Connectors"
                ins = list(getattr(dst, "input" + side))
                outs = list(getattr(src, "output" + side))
                index = conn.get("input")
                if index is None:
                    index = _free_input(ins)
                if index >= len(ins) or conn.get("output", 0) >= len(outs):
                    raise ToolError("%s has %d input(s), %s has %d output(s)" % (dst.name, len(ins), src.name, len(outs)))
                ins[index].connect(outs[conn.get("output", 0)])
                wired.append("%s -> %s:%d" % (src.name, dst.name, index))
            step = "laying out"
            auto = [refs[n["id"]] for n in nodes if "x" not in n]
            arrange(auto, left, top)
            for node in nodes:
                if "x" in node:
                    move(refs[node["id"]], node["x"], node["y"])
        except Exception as exc:
            raise ToolError("build_network stopped while %s: %s\nwhat was done so far is one undo step: "
                            "undo_last reverts it" % (step, exc))

    lines = ["built %d operator(s) in %s, one undo step:" % (len(done), parent_op.path)]
    for node, made, changes in done:
        set_names = [c.split(":")[0] for c in changes]
        lines.append("  %s %s%s" % (made.name, made.OPType, (" — " + ", ".join(set_names)) if set_names else ""))
    if plan.replaced:
        lines.append("replaced: " + ", ".join(o.name for o in plan.replaced))
    if wired:
        lines.append("wired: " + ", ".join(wired))
    for _node, made, _changes in done:
        try:
            errors = made.errors()
        except Exception:
            errors = ""
        if errors:
            lines.append("errors now: %s: %s" % (made.name, one_line(errors)))
    if navigate:
        line = show(env, [made for _n, made, _c in done])
        if line:
            lines.append(line)
    lines.append("next: get_errors on %s, then screenshot_top on the output" % parent_op.path)
    return clip("\n".join(lines))


NODE_HELP = (
    "nodes: [{id, type, name?, pars?, flags?, comment?, text? (DAT content), code? ({\"pixeldat\": \"...\"}: "
    "text for the DAT a parameter points to, e.g. a GLSL TOP's shader), x?, y?}]. $id in values, expressions, "
    "text and code becomes that node's path. connections: [[\"noise\", \"level\"], [\"a\", \"comp\", 1], "
    "{\"from\", \"to\", \"output\", \"input\", \"comp\"}]; ends are node ids or existing operators."
)


def register(reg):
    reg.tool(
        "build_network",
        "Create, set up, wire and lay out several operators in one call and one undo step, placed in free "
        "space and shown in the user's editor. Everything is checked first (types, parameter names, menu "
        "entries, name clashes); a problem changes nothing. dry_run=true returns the plan only: use it when "
        "the user wants a plan first. replace=true rebuilds operators whose names exist. " + NODE_HELP,
        properties={
            "nodes": {"type": "array", "items": {"type": "object"}},
            "connections": {"type": "array"},
            "parent": {"type": "string", "description": "COMP to build in. Default: *here."},
            "replace": {"type": "boolean", "default": False},
            "dry_run": {"type": "boolean", "default": False},
            "navigate": {"type": "boolean", "default": True},
        },
        required=("nodes",),
        read_only=False,
    )(build_network)
