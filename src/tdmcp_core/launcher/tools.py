"""The launcher's tools. Each lists items for the typed query and acts on the chosen one."""

import os
import shutil
import time

from ..tools.common import current_network, destroy, family, show, undo_block, walk
from ..tools.layout import free_origin, move, size
from .matching import fuzzy, rank

LIBRARY = os.path.normpath(os.path.join(os.path.dirname(__file__), "..", "..", "..", "library"))
FAMILIES = ("all", "TOP", "CHOP", "SOP", "POP", "DAT", "COMP", "MAT")
SEARCH_BUDGET = 0.25  # seconds; the launcher runs on TD's main thread


class Item:
    def __init__(self, label, detail="", data=None, kind=""):
        self.label, self.detail, self.data, self.kind = label, detail, data, kind


class Outcome:
    def __init__(self, close=False, message="", push=None, refresh=False, clear=False):
        self.close, self.message, self.push, self.refresh, self.clear = close, message, push, refresh, clear


class Tool:
    title = ""
    about = ""
    hint = "↑↓ choose · Enter run · ← back · Esc close"

    def heading(self):
        return self.title

    def items(self, env, query):
        return []

    def browse(self, env, item):
        """The selection moved onto item."""

    def run(self, env, item, query):
        return Outcome()

    def side(self, env, step):
        """← (-1) or → (+1) inside the tool; False when the tool does not use it."""
        return False

    def delete(self, env, item):
        return None


def place_new(here, made):
    """Right of the current operator when there is one, else in free space right of the network."""
    current = getattr(here, "currentChild", None)
    if current is not None and current.path != made.path:
        move(made, current.nodeX + size(current)[0] + 60, current.nodeY)
    else:
        x, top = free_origin(here, exclude=[made])
        move(made, x, top - size(made)[1])


# -- Create OP --------------------------------------------------------------------------

def op_types(env):
    names = set()
    families = env.families or {}
    for members in getattr(families, "values", lambda: [])():
        for cls in members:
            names.add(getattr(cls, "__name__", str(cls)))
    if not names:
        suffixes = tuple(f for f in FAMILIES if f != "all")
        names = {k for k in env.td_globals if k.endswith(suffixes) and k[:1].islower()}
    return sorted(names)


class CreateOp(Tool):
    title = "Create OP"
    about = "new operator by parts of its name: 'a de ou' -> audiodeviceoutCHOP"
    hint = "type parts of a name · ←→ family · Enter create · Esc close"

    def __init__(self):
        self.family = 0
        self._types = None

    def heading(self):
        return "Create OP · %s" % ("all families" if self.family == 0 else FAMILIES[self.family])

    def side(self, env, step):
        self.family = (self.family + step) % len(FAMILIES)
        return True

    def items(self, env, query):
        if self._types is None:
            self._types = op_types(env)
        wanted = FAMILIES[self.family]
        names = [n for n in self._types if wanted == "all" or n.endswith(wanted)]
        return [Item(n, next((f for f in FAMILIES[1:] if n.endswith(f)), ""), n) for n in rank(query, names)]

    def run(self, env, item, query):
        if item is None:
            return Outcome(message="no operator type matches")
        here = current_network(env)
        if here is None:
            return Outcome(message="no network editor is open")
        with undo_block(env, "launcher create"):
            made = here.create(env.optype(item.data))
            place_new(here, made)
        show(env, [made])
        return Outcome(close=True, message="created %s" % made.path)


# -- Search OP ---------------------------------------------------------------------------

class SearchOp(Tool):
    title = "Search OP"
    about = "operators here and deeper: 'name - type'"
    hint = "'name - type' · ↑↓ the editor follows · Enter go · Esc close"

    def items(self, env, query):
        here = current_network(env)
        if here is None:
            return []
        name_part, _sep, type_part = query.partition(" - ")
        found, started = [], time.perf_counter()
        for operator in walk(env, here):
            if time.perf_counter() - started > SEARCH_BUDGET:
                break
            name_score = fuzzy(name_part, operator.name)
            type_score = fuzzy(type_part, operator.OPType)
            if name_score is None or type_score is None:
                continue
            found.append((-(name_score + type_score), len(found), operator))
        found.sort(key=lambda f: (f[0], f[1]))
        base = here.path.rstrip("/") + "/"
        return [Item(o.path[len(base):] if o.path.startswith(base) else o.path, o.OPType, o)
                for _s, _i, o in found[:200]]

    def browse(self, env, item):
        show(env, [item.data])

    def run(self, env, item, query):
        if item is None:
            return Outcome(message="nothing found")
        show(env, [item.data])
        return Outcome(close=True, message="at %s" % item.data.path)


# -- Search Code -------------------------------------------------------------------------

class SearchCode(Tool):
    title = "Search Code"
    about = "text in every DAT of the project"
    hint = "2+ characters · ↑↓ the editor follows · Enter open the DAT · Esc close"

    def items(self, env, query):
        needle = query.strip().lower()
        if len(needle) < 2:
            return []
        root = env.op("/")
        hits, started = [], time.perf_counter()
        for operator in walk(env, root):
            if time.perf_counter() - started > SEARCH_BUDGET or len(hits) >= 200:
                break
            if family(operator) != "DAT":
                continue
            try:
                lines = operator.text.splitlines()
            except Exception:
                continue
            for number, line in enumerate(lines, 1):
                if needle in line.lower():
                    hits.append(Item("%s:%d" % (operator.path, number), line.strip()[:70], operator))
                    if len(hits) >= 200:
                        break
        return hits

    def browse(self, env, item):
        show(env, [item.data])

    def run(self, env, item, query):
        if item is None:
            return Outcome(message="no DAT contains that")
        show(env, [item.data])
        item.data.openViewer()
        return Outcome(close=True, message="opened %s" % item.label)


# -- Local (.tox library) ------------------------------------------------------------------

class Local(Tool):
    title = "Local"
    about = "your .tox library: Enter inserts, +name saves the selection"
    hint = "+name save selection · Enter insert · Cmd+Delete delete · Esc close"

    def __init__(self, folder=LIBRARY):
        self.folder = folder
        self.pending = None

    def items(self, env, query):
        if query.startswith("+"):
            name = query[1:].strip()
            if not name:
                return [Item("type a name after +", "", None, "help")]
            return [Item("save the selection as %s.tox" % safe_name(name), self.folder, safe_name(name), "save")]
        try:
            files = [f for f in os.listdir(self.folder) if f.endswith(".tox")]
        except OSError:
            files = []
        files.sort(key=lambda f: -os.path.getmtime(os.path.join(self.folder, f)))
        return [Item(f[:-4], time.strftime("%Y-%m-%d %H:%M", time.localtime(
            os.path.getmtime(os.path.join(self.folder, f)))), os.path.join(self.folder, f), "tox")
            for f in rank(query, files, key=lambda f: f[:-4])]

    def run(self, env, item, query):
        here = current_network(env)
        if item is None or item.kind == "help" or here is None:
            return Outcome(message="nothing to do")
        if item.kind == "save":
            return self._save(env, here, item.data)
        with undo_block(env, "launcher insert"):
            made = here.loadTox(item.data)
            place_new(here, made)
        show(env, [made])
        return Outcome(close=True, message="inserted %s" % made.path)

    def _save(self, env, here, name):
        chosen = list(getattr(here, "selectedChildren", []) or [])
        if not chosen:
            return Outcome(message="select operators to save first")
        os.makedirs(self.folder, exist_ok=True)
        path = os.path.join(self.folder, name + ".tox")
        if len(chosen) == 1 and getattr(chosen[0], "isCOMP", False):
            chosen[0].save(path)
        else:
            holder = here.create(env.optype("baseCOMP"), name)
            try:
                holder.copyOPs(chosen)
                holder.save(path)
            finally:
                destroy(holder)
        return Outcome(message="saved %s (%d operator(s))" % (os.path.basename(path), len(chosen)),
                       refresh=True, clear=True)

    def delete(self, env, item):
        if item is None or item.kind != "tox":
            return None
        if self.pending != item.data:
            self.pending = item.data
            return Outcome(message="Cmd+Delete again deletes %s (a copy stays in library/.trash)" % item.label)
        trash = os.path.join(self.folder, ".trash")
        os.makedirs(trash, exist_ok=True)
        shutil.move(item.data, os.path.join(trash, "%s-%s.tox" % (item.label, time.strftime("%Y%m%d-%H%M%S"))))
        self.pending = None
        return Outcome(message="deleted %s" % item.label, refresh=True)


def safe_name(name):
    keep = "".join(c if c.isalnum() or c in "_-" else "_" for c in name.strip())
    return keep or "untitled"


# -- Copy paths ------------------------------------------------------------------------------

def selected_paths(env):
    here = current_network(env)
    chosen = list(getattr(here, "selectedChildren", []) or []) if here is not None else []
    return [o.path for o in chosen]


def copy_paths(env):
    paths = selected_paths(env)
    if not paths:
        here = current_network(env)
        paths = [here.path] if here is not None else []
    text = ", ".join(paths)
    env.ui.clipboard = text
    return "copied %d path(s): %s" % (len(paths), text[:80])


class CopyPaths(Tool):
    title = "Copy paths"
    about = "paths of the selected operators to the clipboard (also Cmd+Shift+C)"

    def items(self, env, query):
        paths = selected_paths(env)
        here = current_network(env)
        label = ("copy %d selected: %s" % (len(paths), ", ".join(p.rsplit("/", 1)[-1] for p in paths)[:60])
                 if paths else "copy the path of *here: %s" % (here.path if here is not None else "-"))
        return [Item(label, "", None, "copy")]

    def run(self, env, item, query):
        return Outcome(close=True, message=copy_paths(env))


# -- Settings ------------------------------------------------------------------------------

SETTINGS = (("Active", "Server active", "toggle"), ("Localonly", "Local only", "toggle"),
            ("Execpython", "Allow Python execution", "toggle"), ("Port", "Port", "value"),
            ("Hotkey", "Launcher hotkey", "value"), ("Connect", "Connect Claude Code", "pulse"),
            ("Disconnect", "Disconnect Claude Code", "pulse"), ("", "All parameters…", "open"))


class Settings(Tool):
    title = "Settings"
    about = "server, Claude Code connection, hotkey"
    hint = "Enter toggle or open · Esc close"

    def items(self, env, query):
        comp = env.root
        rows = []
        for name, label, kind in SETTINGS:
            if name and not hasattr(comp.par, name):
                continue
            value = ""
            if kind == "toggle":
                value = "on" if getattr(comp.par, name).eval() else "off"
            elif kind == "value":
                value = str(getattr(comp.par, name).eval())
            rows.append(Item(label, value, name, kind))
        return [r for r in rows if fuzzy(query, r.label) is not None]

    def run(self, env, item, query):
        comp = env.root
        if item is None:
            return Outcome()
        if item.kind == "toggle":
            par = getattr(comp.par, item.data)
            par.val = not par.eval()
            return Outcome(message="%s %s" % (item.label, "on" if par.eval() else "off"), refresh=True)
        if item.kind == "pulse":
            getattr(comp.par, item.data).pulse()
            return Outcome(close=True, message="%s pressed" % item.label)
        comp.openParameters()
        return Outcome(close=True, message="parameters of %s" % comp.path)


# -- the root list ---------------------------------------------------------------------------

def all_tools():
    return [CreateOp(), SearchOp(), SearchCode(), Local(), CopyPaths(), Settings()]


class Root(Tool):
    title = "tdmcp"
    hint = "type to pick a tool · Enter or → open · Esc close"

    def __init__(self):
        self.tools = all_tools()

    def items(self, env, query):
        return [Item(t.title, t.about, t) for t in rank(query, self.tools, key=lambda t: t.title)]

    def run(self, env, item, query):
        if item is None:
            return Outcome()
        return Outcome(push=item.data, clear=True)
