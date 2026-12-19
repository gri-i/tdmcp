"""Launcher state machine: modes, query, items, selection, keys. No TouchDesigner imports here.

Keys: up/down select, enter run, right go deeper, left back (in Create OP: switch family), esc close,
backspace edits the query (on an empty query it goes back), cmd/ctrl+delete (press twice) removes a library
item, forgets a Create OP default or clears the Changes list. Typing filters the list; in Create OP a
query starting with '=' saves the selected operator's settings as its type's default. Typing on the root
page searches everything at once (tools, operator types, operators, the library, Changes). Tab (or a
right click on a row) lists what can be done with the selected row; Tab or left goes back. '?' on an
empty line opens the help for the tool at hand; Settings → Help lists every topic."""

import os

from . import help_text
from .match import FAMILIES, family_of, rank

VISIBLE = 12
ROOT_ITEMS = (
    ("create", "Create OP", "a de ou → audiodeviceout"),
    ("search_op", "Search OP", "name - type"),
    ("search_code", "Search Code", "text in DATs"),
    ("local", "Local", ".tox library"),
    ("locations", "Locations", "saved views, +name saves"),
    ("recent", "Recent Projects", ".toe you opened"),
    ("palette", "Palette", "Derivative's palette"),
    ("changes", "Changes", "what the agent changed"),
    ("copy_paths", "Copy paths", "selection → clipboard"),
    ("settings", "Settings", "server, hotkeys, AI clients"),
)
TITLES = {key: title for key, title, _ in ROOT_ITEMS}
TITLES["help"] = "Help"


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
        self.saved = None        # where Tab came from: (mode, query, index, top)
        self.actions = []        # (label, key) for the row Tab was pressed on
        self.target = None       # (kind, object) of that row
        self.help_topic = None   # help: the topic being read
        self.help_back = None    # a topic opened with '?': where ← goes (mode, query, index, top)
        self.list_back = None    # the list of topics opened with '?': where ← goes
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
        if item is not None and item.value is not None and self.mode in ("search_op", "search_code", "changes"):
            target = item.value[0] if self.mode == "search_code" else item.value
            self.ctx.navigate(target)

    # -- items per mode ----------------------------------------------------------------

    def _items_root(self):
        items = [Item(title, text, key) for key, title, text in ROOT_ITEMS]
        if not self.query:
            return items
        found = rank(items, self.query, key=lambda i: i.label)
        found += [Item(n, "Create OP · %s" % family_of(n), ("create_type", n))
                  for n in rank(sorted(self.ctx.op_types()), self.query, limit=5)]
        operators = []
        for operator in self.ctx.walk(self.ctx.project_root()):
            operators.append(operator)
            if len(operators) >= 5000:
                break
        found += [Item(o.path, "operator · %s" % o.OPType, ("goto", o))
                  for o in rank(operators, self.query, key=lambda o: o.name, limit=8)]
        found += [Item(os.path.splitext(os.path.basename(f))[0], "Local · tox", ("load", f))
                  for f in rank(self.ctx.library(), self.query,
                                key=lambda f: os.path.splitext(os.path.basename(f))[0], limit=3)]
        lang = self.help_lang()
        topics = [(t, help_text.title(t, lang)) for t in help_text.topic_ids()] + [(None, "Help"), (None, "Справка")]
        found += [Item(name if tid else "Help", "Help", ("help", tid))
                  for tid, name in rank(topics, self.query, key=lambda t: t[1], limit=2)]
        changed = [r for r in self.ctx.changes() if r.get("op") is not None]
        found += [Item(r["path"], "Changes · %s" % r["action"], ("goto", r["op"]))
                  for r in rank(changed, self.query, key=lambda r: r["path"].rsplit("/", 1)[-1], limit=3)]
        return found

    def _items_locations(self):
        if self.query.startswith("+"):
            name = self.query[1:].strip()
            if not name:
                return [Item("type a name after +", "", None)]
            return [Item("save this view as %s" % name, "Enter", ("save_location", name))]
        items = [Item(r["name"], r["network"], r) for r in self.ctx.locations()]
        return rank(items, self.query, key=lambda i: i.label) if self.query else items

    def _items_recent(self):
        items = []
        for row in self.ctx.recent():
            known = row.get("detail") or ""
            label = os.path.basename(row["path"])
            if row.get("other"):
                label += " · other computer"
            if row["exists"]:
                detail = known or os.path.dirname(row["path"])
            elif row.get("other"):  # the right column is narrow: time, computer, whether it is here
                short = " · ".join(p for p in (known.split(" · ")[:2] if known else []))
                state = "found here" if row.get("moved") else "not here"
                detail = short + " · " + state if short else state
            elif row.get("moved"):
                detail = "moved → %s" % os.path.dirname(row["moved"])
            else:
                detail = "missing"
            items.append(Item(label, detail, row))
        return rank(items, self.query, key=lambda i: i.label) if self.query else items

    def _items_palette(self):
        items = [Item(name, category, path) for name, category, path in self.ctx.palette()]
        return rank(items, self.query, key=lambda i: i.label) if self.query else items

    def help_lang(self):
        reader = getattr(self.ctx, "help_lang", None)
        return help_text.lang_of(reader() if reader else "")

    def _items_help(self):
        lang = self.help_lang()
        if not self.query:
            return [Item(help_text.title(t, lang), "", ("topic", t, 0)) for t in help_text.topic_ids()]
        items = []
        for tid, index, text in help_text.search(self.query, lang):
            if index is None:
                items.append(Item(text, "", ("topic", tid, 0)))
            else:
                short = text if len(text) <= 56 else text[:55].rstrip() + "…"  # the topic sits on the right
                items.append(Item(short, help_text.title(tid, lang), ("topic", tid, index)))
        return items

    def _items_help_topic(self):
        rows = []
        for line in help_text.lines(self.help_topic, self.help_lang()):
            rows += [Item(row, "", None) for row in help_text.wrap(line)]
        return rows

    def open_help(self, topic=None, line=0, back=None):
        """The list of topics (topic None) or one topic, scrolled to its line'th line. back: the state '?'
        was pressed in, to return to with ←."""
        if topic is None:
            self.list_back = back
            self.enter_mode("help")
            return
        self.help_back = back
        self.help_topic = topic
        self.enter_mode("help_topic")
        row = sum(len(help_text.wrap(l)) for l in help_text.lines(topic, self.help_lang())[:line])
        self.index = min(row, max(len(self.items) - 1, 0))
        self._scroll()

    def _items_actions(self):
        return [Item(label, "", key) for label, key in self.actions]

    def _items_create(self):
        if self.query.startswith("="):
            return self._items_defaults()
        names = self.ctx.op_types()
        if self.family:
            names = [n for n in names if family_of(n) == FAMILIES[self.family - 1]]
        saved = self.ctx.default_types()
        return [Item(n, family_of(n) + (" · own default" if n in saved else ""), n)
                for n in rank(sorted(names), self.query, limit=100)]

    def _items_defaults(self):
        items = []
        chosen = self.ctx.selected()
        if chosen is None:
            items.append(Item("select an operator set up the way you like, then type =", "", None))
        else:
            items.append(Item("save %s as the default for %s" % (chosen.path, chosen.OPType), "Enter",
                              ("save_default", chosen)))
        for name in sorted(self.ctx.default_types()):
            items.append(Item("forget the default for %s" % name, "Enter", ("forget_default", name)))
        return items

    def _items_changes(self):
        rows = self.ctx.changes()
        items = [Item(r["path"], "%s %s" % (r["action"], r["time"][11:16]) if r["op"] is not None
                      else "%s %s · gone" % (r["action"], r["time"][11:16]), r["op"]) for r in rows]
        if self.query:
            items = rank(items, self.query, key=lambda i: i.label)
        return items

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
        lang = self.help_lang()
        items = [Item("Help", "Enter, or ? in any tool", "Help")]
        items += [Item(label, value, key) for key, label, value in self.ctx.settings()]
        items.append(Item("Help language", help_text.LANG_NAMES[lang], "Helplang"))
        if self.query and 0 <= self.index < len(items):
            items[self.index].detail = "→ " + self.query
        return items

    # -- keys ------------------------------------------------------------------------

    def key(self, name, char="", ctrl=False, cmd=False, alt=False, shift=False):
        """Handle one key press. Returns True when the window should close."""
        name = (name or "").lower()
        if name in ("esc", "escape"):
            return True
        if name == "tab":
            if self.mode == "actions":
                self._back()
            else:
                self.open_actions()
            return False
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
        elif char == "?" and not self.query and self.mode not in ("help", "help_topic") and not (ctrl or cmd):
            self.open_help(help_text.FOR_MODE.get(self.mode), back=(self.mode, self.query, self.index, self.top))
        elif char and len(char) == 1 and char.isprintable() and not (ctrl or cmd) and self.mode != "help_topic":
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
        if self.mode in ("help", "help_topic"):
            back = self.help_back if self.mode == "help_topic" else self.list_back
            self.help_back = None
            if self.mode == "help":
                self.list_back = None
            if back is not None:
                mode, query, index, top = back
                self.mode, self.query, self.confirm, self.message = mode, query, None, ""
                self.refresh()
                self.index, self.top = min(index, max(len(self.items) - 1, 0)), top
            else:
                self.enter_mode("help" if self.mode == "help_topic" else "settings")
            return
        if self.mode == "actions":
            mode, query, index, top = self.saved
            self.mode, self.query, self.confirm = mode, query, None
            self.refresh()
            self.index, self.top = min(index, max(len(self.items) - 1, 0)), top
            return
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
        if self.mode in ("root", "help") and item is not None:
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
        if self.mode == "actions":
            return self._run_action(item.value) if item is not None else False
        if self.mode == "help_topic":
            return False
        if self.mode == "help":
            if item is not None:
                _kind, topic, line = item.value
                self.open_help(topic, line)  # ← comes back to the list
            return False
        if self.mode == "root":
            if item is None:
                return False
            if isinstance(item.value, tuple) and item.value[0] == "help":
                self.open_help(item.value[1], back=("root", self.query, self.index, self.top))
                return False
            if isinstance(item.value, tuple):
                kind, target = item.value
                if kind == "create_type":
                    self.message = self.ctx.create(target) or ""
                elif kind == "goto":
                    self.ctx.navigate(target)
                elif kind == "load":
                    self.ctx.load_tox(target)
                return True
            if item.value == "copy_paths":
                self.message = self.ctx.copy_paths()
                return False
            self.enter_mode(item.value)
            return False
        if item is None or item.value is None:
            if self.mode == "changes" and item is not None:
                self.message = "%s is gone (deleted or renamed)" % item.label
            return False
        if self.mode == "create":
            if isinstance(item.value, tuple):
                action, target = item.value
                self.message = (self.ctx.save_default(target) if action == "save_default"
                                else self.ctx.forget_default(target))
                self.query = ""
                self.refresh()
                return False
            self.message = self.ctx.create(item.value) or ""
            return True
        if self.mode in ("search_op", "changes"):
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
        if self.mode == "locations":
            if isinstance(item.value, tuple):
                self.message = self.ctx.save_location(item.value[1])
                self.query = ""
                self.refresh()
                return False
            self.message = self.ctx.go_location(item.value) or ""
            return not self.message
        if self.mode == "recent":
            target = item.value["path"] if item.value["exists"] else item.value.get("moved")
            if not target:
                where = " (it was on %s)" % item.value["machine"] if item.value.get("other") else ""
                self.message = "%s is not on this computer%s, and no file with its name was found" % (
                    item.label, where) if where else \
                    "%s is not where it was, and no file with its name was found" % item.label
                return False
            self.ctx.open_project(target)
            return True
        if self.mode == "palette":
            self.ctx.load_palette(item.value)
            return True
        if self.mode == "settings" and item.value == "Help":
            self.open_help()
            return False
        if self.mode == "settings" and item.value == "Helplang":
            setter = getattr(self.ctx, "set_help_lang", None)
            other = help_text.LANGS[(help_text.LANGS.index(self.help_lang()) + 1) % len(help_text.LANGS)]
            self.message = setter(other) if setter else ""
            self.refresh(keep=True)
            return False
        if self.mode == "settings" and item.value == "Libraryfolder" and not self.query.strip() \
                and not self.ctx.library_pending():
            self.ctx.choose_library()  # the folder dialog, once the launcher is out of the way
            return True
        if self.mode == "settings":
            self.message = self.ctx.change_setting(item.value, self.query)
            self.query = ""
            self.refresh(keep=True)
        return False

    # -- actions on a row (Tab, right click) -------------------------------------------------

    def select_visible(self, row):
        """A click on the row'th visible line selects it."""
        position = self.top + row
        if 0 <= row < VISIBLE and position < len(self.items):
            self.index = position
            self._follow()
            return True
        return False

    def _target_of(self, item):
        """(kind, object) of a row: 'op', 'dat', 'tox' or 'type', or None."""
        if item is None or item.value is None:
            return None
        value = item.value
        if isinstance(value, tuple) and value and value[0] in ("goto", "create_type", "load"):
            return {"goto": "op", "create_type": "type", "load": "tox"}[value[0]], value[1]
        if self.mode == "search_code" and isinstance(value, tuple):
            return "dat", value
        if self.mode in ("search_op", "changes") and hasattr(value, "path"):
            return "op", value
        if self.mode == "local" and isinstance(value, str):
            return "tox", value
        if self.mode == "create" and isinstance(value, str):
            return "type", value
        return None

    def open_actions(self):
        target = self._target_of(self.current)
        if target is None:
            self.message = "nothing to do with this row"
            return
        kind, obj = target
        if kind == "op":
            actions = [("Go to", "goto"), ("Copy path", "copy"), ("Open parameters", "params")]
        elif kind == "dat":
            actions = [("Open the DAT", "open"), ("Go to", "goto"), ("Copy path", "copy")]
        elif kind == "tox":
            actions = [("Insert", "insert"), ("Show in Finder / Explorer", "reveal"), ("Delete", "delete")]
        else:
            actions = [("Create", "create"), ("Save the selected operator as its default", "save_default")]
            if obj in self.ctx.default_types():
                actions.append(("Forget its default", "forget"))
        self.saved = (self.mode, self.query, self.index, self.top)
        self.actions, self.target = actions, target
        self.mode, self.query, self.index, self.top, self.confirm, self.message = "actions", "", 0, 0, None, ""
        self.refresh()

    def _run_action(self, key):
        """Returns True when the window should close."""
        kind, obj = self.target
        operator = obj[0] if kind == "dat" else obj
        if key == "goto":
            self.ctx.navigate(operator)
            return True
        if key == "open":
            self.ctx.open_dat(*obj)
            return True
        if key == "params":
            self.ctx.open_params(operator)
            return True
        if key == "insert":
            self.ctx.load_tox(obj)
            return True
        if key == "create":
            self.message = self.ctx.create(obj) or ""
            return True
        if key == "delete" and self.confirm != obj:
            self.confirm = obj
            self.message = "press Enter again to delete %s" % os.path.basename(obj)
            return False
        if key == "copy":
            message = self.ctx.copy_text(operator.path)
        elif key == "reveal":
            message = self.ctx.reveal(obj)
        elif key == "delete":
            message = self.ctx.delete_tox(obj)
        elif key == "save_default":
            chosen = self.ctx.selected()
            if chosen is None or chosen.OPType != obj:
                message = "select a %s set up the way you like first" % obj
            else:
                message = self.ctx.save_default(chosen)
        elif key == "forget":
            message = self.ctx.forget_default(obj)
        else:
            message = ""
        self._back()
        self.message = message
        return False

    def _delete(self):
        """cmd/ctrl+delete, pressed twice: delete a library file, forget a default, clear Changes."""
        item = self.current
        if self.mode == "changes":
            target, ask = "changes", "press cmd/ctrl+delete again to clear the whole Changes list"
        elif self.mode == "create" and item is not None and isinstance(item.value, str) \
                and item.value in self.ctx.default_types():
            target, ask = ("forget", item.value), "press cmd/ctrl+delete again to forget the default for %s" % item.value
        elif self.mode == "local" and item is not None and isinstance(item.value, str):
            target, ask = item.value, "press cmd/ctrl+delete again to delete %s" % item.label
        elif self.mode == "locations" and item is not None and isinstance(item.value, dict):
            target, ask = ("location", item.value["name"]), "press cmd/ctrl+delete again to forget %s" % item.label
        else:
            return
        if self.confirm != target:
            self.confirm = target
            self.message = ask
            return
        self.confirm = None
        if target == "changes":
            self.message = self.ctx.clear_changes()
        elif isinstance(target, tuple) and target[0] == "location":
            self.message = self.ctx.delete_location(target[1])
        elif isinstance(target, tuple):
            self.message = self.ctx.forget_default(target[1])
        else:
            self.message = self.ctx.delete_tox(target)
        self.refresh(keep=True)

    # -- what the window shows ---------------------------------------------------------

    def _family(self, item):
        """The operator family a row stands for (its colour), or '' for rows that are not operators."""
        value = item.value
        if isinstance(value, tuple) and len(value) == 2:
            kind, target = value
            if kind in ("create_type", "forget_default") and isinstance(target, str):
                return family_of(target)
            if kind in ("goto", "save_default") and hasattr(target, "OPType"):
                return family_of(target.OPType)
            if self.mode == "search_code" and hasattr(kind, "OPType"):
                return family_of(kind.OPType)
            return ""
        if self.mode == "create" and isinstance(value, str):
            return family_of(value)
        if self.mode in ("search_op", "changes") and hasattr(value, "OPType"):
            return family_of(value.OPType)
        return ""

    def view(self):
        """Everything the window draws: prompt, query, rows (label, detail, selected), footer."""
        title = "tdmcp" if self.mode == "root" else TITLES.get(self.mode, self.mode)
        if self.mode == "actions" and self.target is not None:
            kind, obj = self.target
            name = obj[0].path if kind == "dat" else getattr(obj, "path", None) or os.path.basename(str(obj))
            title = "Actions · " + os.path.basename(name.rstrip("/")) if "/" in name else "Actions · " + name
        if self.mode == "help_topic":
            title = "Help · " + help_text.title(self.help_topic, self.help_lang())
        if self.mode == "create":
            title += " · " + ("all" if not self.family else FAMILIES[self.family - 1])
        if self.mode == "search_op" and self.search_roots:
            title += " · " + self.search_roots[-1].path
        rows = []
        for offset in range(VISIBLE):
            position = self.top + offset
            if position < len(self.items):
                item = self.items[position]
                rows.append((item.label, item.detail, position == self.index, self._family(item)))
            else:
                rows.append(("", "", False, ""))
        hints = {
            "root": "type to search everything · ↑↓ choose · Enter open · Tab actions · ? help · Esc close",
            "help": "type to search the help · Enter open · ← back · Esc close",
            "help_topic": "↑↓ scroll · ← back · Esc close",
            "actions": "↑↓ choose · Enter do it · Tab or ← back",
            "create": "pieces: a de ou · ←→ family · Enter create, click to place · = saves a default",
            "search_op": "name - type · ↑↓ the editor follows · → into a COMP · ← back",
            "search_code": "type text · ↑↓ the editor follows · Enter opens the DAT",
            "local": "Enter inserts · +name saves the selection · cmd/ctrl+delete deletes",
            "locations": "+name saves this view · Enter goes there · cmd/ctrl+delete twice forgets",
            "recent": "Enter opens it here (TD asks about unsaved changes)",
            "palette": "Enter inserts, then click to place",
            "changes": "↑↓ the editor follows · Enter go · cmd/ctrl+delete twice clears the list",
            "settings": "Enter toggles or runs; port, hotkey: type the value (off, default) first, then Enter",
        }
        empty = "Claude has not changed anything yet" if self.mode == "changes" and not self.query else "nothing found"
        count = "%d of %d" % (self.index + 1, len(self.items)) if self.items else empty
        return {
            "title_family": FAMILIES[self.family - 1] if self.mode == "create" and self.family else "",
            "title": title,
            "query": self.query,
            "rows": rows,
            "footer": self.message or "%s   %s" % (count, hints.get(self.mode, "")),
        }
