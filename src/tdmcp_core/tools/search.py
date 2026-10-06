"""search: text in DAT code, parameter expressions and string parameters."""

import re
import time

from ..registry import ToolError
from .common import clip, family, is_changed, par_mode, resolve, walk

STRING_STYLES = {"Str", "File", "FileSave", "Folder", "OP", "COMP", "OBJ", "PanelCOMP",
                 "TOP", "CHOP", "SOP", "DAT", "MAT", "POP", "Python"}
MENU_STYLES = {"Menu", "StrMenu"}
TIME_BUDGET = 2.0  # seconds; the search runs on TouchDesigner's main thread


def parse_query(query):
    """'foo "bar baz"' -> ['foo', 'bar baz']: words are OR-ed, quotes keep phrases."""
    terms = [a or b for a, b in re.findall(r'"([^"]+)"|(\S+)', query or "")]
    if not terms:
        raise ToolError("empty query")
    return terms


def _matcher(terms, case_sensitive):
    flags = 0 if case_sensitive else re.IGNORECASE
    pattern = re.compile("|".join(re.escape(t) for t in terms), flags)
    return pattern.search


def _searchable(par):
    """String-like parameters; menus only when changed, or every op would match 'linear'."""
    style = str(getattr(par, "style", ""))
    if style in MENU_STYLES:
        return is_changed(par)
    return style in STRING_STYLES


def search(env, query, scope="all", root=None, max_results=50, context=0, case_sensitive=False,
           count_only=False):
    terms = parse_query(query)
    hit = _matcher(terms, case_sensitive)
    base = resolve(env, root, default_to_here=False) if root else (env.op("/project1") or env.op("/"))
    want_code = scope in ("all", "code")
    want_expr = scope in ("all", "expressions")
    want_pars = scope in ("all", "parameters")

    results = []
    count = 0
    started = time.perf_counter()
    stopped = False

    def add(line):
        nonlocal count
        count += 1
        if not count_only and len(results) < max_results:
            results.append(line)

    for operator in walk(env, base):
        if time.perf_counter() - started > TIME_BUDGET:
            stopped = True
            break
        if want_code and family(operator) == "DAT":
            try:
                lines = operator.text.splitlines()
            except Exception:
                lines = []
            for index, line in enumerate(lines):
                if hit(line):
                    if context:
                        lo, hi = max(0, index - context), min(len(lines), index + context + 1)
                        snippet = "\n".join("    %d| %s" % (n + 1, lines[n]) for n in range(lo, hi))
                        add("%s:%d [code]\n%s" % (operator.path, index + 1, snippet))
                    else:
                        add("%s:%d [code] %s" % (operator.path, index + 1, line.strip()[:200]))
        if want_expr or want_pars:
            for par in operator.pars():
                mode = par_mode(par)
                if want_expr and mode == "EXPRESSION" and hit(par.expr or ""):
                    add("%s [expr] %s = %s" % (operator.path, par.name, par.expr))
                elif want_expr and mode == "BIND" and hit(getattr(par, "bindExpr", "") or ""):
                    add("%s [bind] %s = %s" % (operator.path, par.name, par.bindExpr))
                elif want_pars and mode == "CONSTANT" and _searchable(par):
                    value = par.val
                    text = value.path if hasattr(value, "path") else str(value)
                    if text and hit(text):
                        add("%s [par] %s = %r" % (operator.path, par.name, text[:200]))

    note = ""
    if stopped:
        note = "\n… stopped after %.0f s; narrow root or scope for a complete result" % TIME_BUDGET
    if count_only:
        return "%d matches under %s%s" % (count, base.path, note)
    if not results:
        return "no matches for %s under %s%s" % (" | ".join(terms), base.path, note)
    more = "\n… %d more matches; raise max_results or narrow root" % (count - len(results)) if count > len(results) else ""
    return clip("%d matches under %s\n" % (count, base.path) + "\n".join(results) + more + note)


def register(reg):
    reg.tool(
        "search",
        "Search text in DAT code, parameter expressions (and binds) and parameter values (strings, paths, "
        "OP references, changed menu entries). Words are OR-ed; "
        "wrap a phrase in double quotes for an exact match. Returns path:line for code, par name for expressions "
        "and parameters. Use count_only to check quickly whether something is referenced anywhere.",
        properties={
            "query": {"type": "string", "description": "Words or \"exact phrase\"."},
            "scope": {"type": "string", "enum": ["all", "code", "expressions", "parameters"], "default": "all"},
            "root": {"type": "string", "description": "Where to search. Default /project1."},
            "max_results": {"type": "integer", "minimum": 1, "maximum": 500, "default": 50},
            "context": {"type": "integer", "minimum": 0, "maximum": 10, "default": 0,
                        "description": "Lines of code to show around each code match."},
            "case_sensitive": {"type": "boolean", "default": False},
            "count_only": {"type": "boolean", "default": False},
        },
        required=("query",),
    )(search)
