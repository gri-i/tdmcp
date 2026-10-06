"""Launcher state machine: modes, query, items, selection, keys. No TouchDesigner imports here.

Keys: up/down select, enter run, right go deeper, left back (in Create OP: switch family), esc close,
backspace edits the query (on an empty query it goes back), cmd/ctrl+delete removes a library item
(press twice). Typing filters the list."""

import os

from .match import FAMILIES, family_of, rank

VISIBLE = 12
ROOT_ITEMS = (
    ("create", "Create OP", "a de ou → audiodeviceout"),
    ("search_op", "Search OP", "name - type"),
    ("search_code", "Search Code", "text in DATs"),
    ("local", "Local", ".tox library"),
    ("copy_paths", "Copy paths", "selection → clipboard"),
    ("settings", "Settings", "server, hotkey, Claude Code"),
)
TITLES = {key: title for key, title, _ in ROOT_ITEMS}


class Item:
    def __init__(self, label, detail="", value=None):
        self.label = label
        self.detail = detail
        self.value = value


class Launcher:
    def __init__(self, ctx):
        self.ctx = ctx
        self.mode = "root"
        self.query = ""
        self.items = []
        self.index = 0
        self.top = 0
        self.family = 0          # Create OP filter: 0 = all, else FAMILIES[family - 1]
        self.search_roots = []   # Search OP: COMPs entered with right arrow
        self.message = ""
        self.confirm = None      # library file waiting for a second delete press
        # Search OP looks in the network that was open when the launcher opened; the editor following
        # the results must not move the search along with it.
        self.base = ctx.network()
        self.refresh()

    # -- state ------------------------------------------------------------------------

    def open(self):
        self.mode, self.query, self.search_roots, self.confirm, self.message = "root", "", [], None, ""
        self.refresh()

    def enter_mode(self, mode):
        self.mode, self.query, self.index, self.top, self.confirm, self.message = mode, "", 0, 0, None, ""
        self.refresh()

    @property
    def current(self):
        return self.items[self.index] if 0 <= self.index < len(self.items) else None

    def refresh(self, keep=False):
        self.items = getattr(self, "_items_" + self.mode)()
        if not keep:
            self.index, self.top = 0, 0
        self.index = min(self.index, max(len(self.items) - 1, 0))
        self._scroll()
        self._follow()

    def _scroll(self):
        if self.index < self.top:
            self.top = self.index
        elif self.index >= self.top + VISIBLE:
            self.top = self.index - VISIBLE + 1

    def _follow(self):
        """Search modes: the network editor shows the selected result while browsing."""
        item = self.current
        if item is not None and item.value is not None and self.mode in ("search_op", "search_code"):
            target = item.value[0] if self.mode == "search_code" else item.value
            self.ctx.navigate(target)

    # -- items per mode ----------------------------------------------------------------

    def _items_root(self):
        items = [Item(title, text, key) for key, title, text in ROOT_ITEMS]
        return rank(items, self.query, key=lambda i: i.label) if self.query else items

    def _items_create(self):
        names = self.ctx.op_types()
        if self.family:
            names = [n for n in names if family_of(n) == FAMILIES[self.family - 1]]
        return [Item(n, family_of(n), n) for n in rank(sorted(names), self.query, limit=100)]

    def _items_search_op(self):
        root = self.search_roots[-1] if self.search_roots else self.base
        name_part, _, type_part = self.query.partition(" - ")
        name_part, type_part = name_part.strip().lower(), type_part.strip().lower()
        found = []
        for operator in self.ctx.walk(root):
            if name_part and name_part not in operator.name.lower():
                continue
            if type_part and type_part not in operator.OPType.lower():
                continue
            found.append(operator)
            if len(found) >= 300:
                break
        prefix = len(root.path.rstrip("/")) + 1
        return [Item(o.path[prefix:], o.OPType, o) for o in found]

    def _items_search_code(self):
        text = self.query.strip().lower()
        if len(text) < 2:
            return [Item("type at least two characters", "", None)] if text else []
        hits = []
        for dat in self.ctx.walk(self.ctx.project_root()):
            if family_of(dat.OPType) != "DAT":
                continue
            try:
                lines = dat.text.splitlines()
            except Exception:
                continue
            for number, line in enumerate(lines, 1):
                if text in line.lower():
                    hits.append(Item("%s:%d  %s" % (dat.path, number, line.strip()[:80]), dat.OPType,
                                     (dat, number)))
                    if len(hits) >= 300:
                        return hits
        return hits

    def _items_local(self):
        if self.query.startswith("+"):
            name = self.query[1:].strip()
            selected = self.ctx.selected()
            if not selected:
                return [Item("select an operator to save", "", None)]
            label = "save %s as %s.tox" % (selected.path, name) if name else "type a name after +"
            return [Item(label, "Enter", ("save", name) if name else None)]
        files = self.ctx.library()
        names = rank(files, self.query, key=lambda f: os.path.splitext(os.path.basename(f))[0])
        return [Item(os.path.splitext(os.path.basename(f))[0], "tox", f) for f in names]

    def _items_copy_paths(self):
        return []

    def _items_settings(self):
        items = [Item(label, value, key) for key, label, value in self.ctx.settings()]
        if self.query and 0 <= self.index < len(items):
            items[self.index].detail = "→ " + self.query
        return items

    # -- keys ------------------------------------------------------------------------

    def key(self, name, char="", ctrl=False, cmd=False, alt=False, shift=False):
        """Handle one key press. Returns True when the window should close."""
        name = (name or "").lower()
        if name in ("esc", "escape"):
            return True
        if name == "up":
            self._move(-1)
        elif name == "down":
            self._move(1)
        elif name in ("pageup", "pagedown"):
            self._move(-VISIBLE if name == "pageup" else VISIBLE)
        elif name == "right":
            return self._right()
        elif name == "left":
            self._left()
        elif name in ("enter", "return", "numpadenter"):
            return self._enter()
        elif name in ("backspace", "delete") and (ctrl or cmd):
            self._delete()
        elif name == "backspace":
            if self.query:
                self.query = self.query[:-1]
                self.refresh(keep=self.mode == "settings")
            elif self.mode != "root":
                self._back()
        elif char and len(char) == 1 and char.isprintable() and not (ctrl or cmd):
            self.query += char
            self.confirm = None
            self.refresh(keep=self.mode == "settings")  # in Settings typing is a value, not a filter
        return False

    def _move(self, step):
        if self.items:
            self.index = max(0, min(len(self.items) - 1, self.index + step))
            self._scroll()
            self._follow()

    def _back(self):
        if self.mode == "search_op" and self.search_roots:
            self.search_roots.pop()
            self.query = ""
            self.refresh()
        else:
            self.enter_mode("root")

    def _left(self):
        if self.mode == "create":
            self.family = (self.family - 1) % (len(FAMILIES) + 1)
            self.refresh()
        elif self.mode != "root":
            self._back()

    def _right(self):
        item = self.current
        if self.mode == "root" and item is not None:
            return self._enter()
        if self.mode == "create":
            self.family = (self.family + 1) % (len(FAMILIES) + 1)
            self.refresh()
        elif self.mode == "search_op" and item is not None and getattr(item.value, "isCOMP", False):
            self.search_roots.append(item.value)
            self.query = ""
            self.refresh()
        return False

    def _enter(self):
        item = self.current
        if self.mode == "root":
            if item is None:
                return False
            if item.value == "copy_paths":
                self.message = self.ctx.copy_paths()
                return False
            self.enter_mode(item.value)
            return False
        if item is None or item.value is None:
            return False
        if self.mode == "create":
            self.ctx.create(item.value)
            return True
        if self.mode == "search_op":
            self.ctx.navigate(item.value)
            return True
        if self.mode == "search_code":
            self.ctx.open_dat(*item.value)
            return True
        if self.mode == "local":
            if isinstance(item.value, tuple):
                self.message = self.ctx.save_tox(item.value[1])
                self.query = ""
                self.refresh()
                return False
            self.ctx.load_tox(item.value)
            return True
        if self.mode == "settings":
            self.message = self.ctx.change_setting(item.value, self.query)
            self.query = ""
            self.refresh(keep=True)
        return False

    def _delete(self):
        item = self.current
        if self.mode != "local" or item is None or not isinstance(item.value, str):
            return
        if self.confirm != item.value:
            self.confirm = item.value
            self.message = "press cmd/ctrl+delete again to delete %s" % item.label
            return
        self.message = self.ctx.delete_tox(item.value)
        self.confirm = None
        self.refresh(keep=True)

    # -- what the window shows ---------------------------------------------------------

    def view(self):
        """Everything the window draws: prompt, query, rows (label, detail, selected), footer."""
        title = "tdmcp" if self.mode == "root" else TITLES.get(self.mode, self.mode)
        if self.mode == "create":
            title += " · " + ("all" if not self.family else FAMILIES[self.family - 1])
        if self.mode == "search_op" and self.search_roots:
            title += " · " + self.search_roots[-1].path
        rows = []
        for offset in range(VISIBLE):
            position = self.top + offset
            if position < len(self.items):
                item = self.items[position]
                rows.append((item.label, item.detail, position == self.index))
            else:
                rows.append(("", "", False))
        hints = {
            "root": "↑↓ choose · Enter open · Esc close",
            "create": "type pieces: a de ou · ←→ family · Enter create, then click to place",
            "search_op": "name - type · ↑↓ the editor follows · → into a COMP · ← back",
            "search_code": "type text · ↑↓ the editor follows · Enter opens the DAT",
            "local": "Enter inserts · +name saves the selection · cmd/ctrl+delete deletes",
            "settings": "Enter toggles or runs; for port or hotkey type the value first, then Enter",
        }
        count = "%d of %d" % (self.index + 1, len(self.items)) if self.items else "nothing found"
        return {
            "title": title,
            "query": self.query,
            "rows": rows,
            "footer": self.message or "%s   %s" % (count, hints.get(self.mode, "")),
        }
