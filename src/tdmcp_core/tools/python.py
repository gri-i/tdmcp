"""exec_python: run agent code inside TouchDesigner, as one undo step."""

import ast
import contextlib
import io
import traceback

from ..env import td_module
from ..registry import ToolError, text_result
from .common import clip, current_network


class HereOp:
    """op() for agent code: relative paths resolve against *here, not against tdmcp."""

    def __init__(self, env, here):
        self._env = env
        self._here = here

    def __call__(self, path):
        if isinstance(path, str) and not path.startswith("/") and self._here is not None:
            return self._here.op(path)
        return self._env.op(path)

    def __getattr__(self, name):  # op.TDJSON and other op shortcuts
        return getattr(self._env.op, name)


def _show(value):
    if hasattr(value, "path") and hasattr(value, "OPType"):
        return "%s (%s)" % (value.path, value.OPType)
    if isinstance(value, (list, tuple)) and value and all(hasattr(v, "path") for v in value):
        return "[%s]" % ", ".join(v.path for v in value)
    return repr(value)


def namespace(env):
    here = current_network(env)
    current = getattr(here, "currentChild", None) if here is not None else None
    selected = list(getattr(here, "selectedChildren", []) or []) if here is not None else []
    td = td_module()
    ns = {k: v for k, v in vars(td).items() if not k.startswith("_")} if td is not None else {}
    if td is not None:
        ns["td"] = td
    ns.update(env.td_globals)
    ns.pop("parent", None)  # would point at the tdmcp component, not at the user's network
    ns.update(op=HereOp(env, here), here=here, me=here, this=current, selected=selected)
    ns["__name__"] = "tdmcp_agent"
    return ns


def exec_python(env, code):
    if not env.config.get("exec_python", False):
        raise ToolError("Python execution is switched off: tdmcp component, parameter 'Allow Python execution'")
    try:
        tree = ast.parse(code, mode="exec")
    except SyntaxError as exc:
        raise ToolError("syntax error at line %s: %s" % (exc.lineno, exc.msg))

    last = None
    if tree.body and isinstance(tree.body[-1], ast.Expr):
        last = ast.Expression(tree.body.pop().value)

    ns = namespace(env)
    out = io.StringIO()
    undo = getattr(env.ui, "undo", None)
    in_block = False
    result = None
    failure = None
    try:
        if undo is not None:
            undo.startBlock("tdmcp: exec_python")
            in_block = True
        with contextlib.redirect_stdout(out):
            exec(compile(tree, "<agent>", "exec"), ns)
            if last is not None:
                result = eval(compile(last, "<agent>", "eval"), ns)
    except Exception as exc:
        # Keep the agent's own frames and what they called; drop tdmcp's.
        tb = exc.__traceback__
        while tb is not None and tb.tb_frame.f_code.co_filename != "<agent>":
            tb = tb.tb_next
        failure = "".join(traceback.format_exception(type(exc), exc, tb)).rstrip()
    finally:
        if in_block:
            undo.endBlock()

    parts = []
    printed = out.getvalue().rstrip("\n")
    if printed:
        parts.append("stdout:\n" + printed)
    if failure:
        parts.append(failure)
        return text_result(clip("\n".join(parts)), is_error=True)
    if result is not None:
        parts.append("result: " + _show(result))
    return clip("\n".join(parts) or "ok (no output)")


def register(reg):
    reg.tool(
        "exec_python",
        "Run Python inside TouchDesigner with the full TD API. The whole run is one undo step. "
        "Predefined: op() resolves relative paths against *here; here (the open network), this (current op), "
        "selected (selected ops). print() output and the value of the last expression are returned. "
        "Prefer the specific tools when one fits; use this for multi-step logic.",
        properties={"code": {"type": "string", "description": "Python code to run."}},
        required=("code",),
        read_only=False,
    )(exec_python)
