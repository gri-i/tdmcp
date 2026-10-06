"""Launcher state: the tool stack, the query, the selection, and what the window shows."""

from .tools import Root

ROWS = 12
MODIFIERS = {"ctrl", "lctrl", "rctrl", "shift", "lshift", "rshift", "alt", "lalt", "ralt", "cmd", "lcmd", "rcmd",
             "capslock", "fn"}
ENTER = {"enter", "return", "kpenter", "numpadenter"}


class Launcher:
    def __init__(self):
        self.reset()

    def reset(self):
        self.stack = [Root()]
        self.query = ""
        self.index = 0
        self.top = 0
        self.items = []
        self.message = ""
        self.dirty = True

    @property
    def tool(self):
        return self.stack[-1]

    def refresh(self, env):
        try:
            self.items = self.tool.items(env, self.query)
        except Exception as exc:  # a broken tool must not take the window down
            self.items = []
            self.message = "error: %s" % exc
        self.index = min(self.index, max(0, len(self.items) - 1))
        self.dirty = False

    def current(self):
        return self.items[self.index] if self.items else None

    def _apply(self, env, outcome):
        if outcome is None:
            return None
        if outcome.message:
            self.message = outcome.message
        if outcome.push is not None:
            self.stack.append(outcome.push)
            self.query, self.index, self.top = "", 0, 0
            self.dirty = True
        if outcome.clear:
            self.query, self.index, self.top = "", 0, 0
            self.dirty = True
        if outcome.refresh:
            self.dirty = True
        return "close" if outcome.close else None

    def key(self, env, key, char="", ctrl=False, cmd=False, shift=False, alt=False):
        """Handle one key press. Returns 'close' when the window should close."""
        key = (key or "").lower()
        if key in MODIFIERS:
            return None
        if self.dirty:
            self.refresh(env)
        result = None
        if key in ("esc", "escape"):
            return "close"
        if key == "up":
            self._move(env, -1)
        elif key == "down":
            self._move(env, 1)
        elif key == "pageup":
            self._move(env, -ROWS)
        elif key == "pagedown":
            self._move(env, ROWS)
        elif key in ENTER:
            self.message = ""
            result = self._apply(env, self.tool.run(env, self.current(), self.query))
        elif key == "right":
            if not self.tool.side(env, 1) and len(self.stack) == 1:
                result = self._apply(env, self.tool.run(env, self.current(), self.query))
            else:
                self.dirty = True
        elif key == "left":
            if not self.tool.side(env, -1):
                self._back()
            else:
                self.dirty = True
        elif key in ("backspace", "delete") and (ctrl or cmd):
            self._apply(env, self.tool.delete(env, self.current()))
        elif key == "backspace":
            if self.query:
                self.query = self.query[:-1]
                self.index = self.top = 0
                self.dirty = True
            else:
                self._back()
        elif key == "v" and (ctrl or cmd):
            pasted = (getattr(env.ui, "clipboard", "") or "").splitlines()
            self._type(pasted[0] if pasted else "")
        elif char and len(char) == 1 and char.isprintable() and not (ctrl or cmd):
            self._type(char.replace("\xa0", " "))
        if self.dirty:
            self.refresh(env)
        return result

    def _type(self, text):
        if text:
            self.query += text
            self.index = self.top = 0
            self.message = ""
            self.dirty = True

    def _back(self):
        if len(self.stack) > 1:
            self.stack.pop()
            self.query, self.index, self.top = "", 0, 0
            self.message = ""
            self.dirty = True

    def _move(self, env, step):
        if not self.items:
            return
        self.index = max(0, min(len(self.items) - 1, self.index + step))
        item = self.current()
        if item is not None:
            try:
                self.tool.browse(env, item)
            except Exception as exc:
                self.message = "error: %s" % exc

    def view(self):
        """What the window shows: heading, query line, up to ROWS rows, footer."""
        if self.index < self.top:
            self.top = self.index
        elif self.index >= self.top + ROWS:
            self.top = self.index - ROWS + 1
        rows = []
        for offset, item in enumerate(self.items[self.top:self.top + ROWS]):
            rows.append((item.label, item.detail, self.top + offset == self.index))
        count = len(self.items)
        crumbs = " › ".join(t.heading() for t in self.stack)
        footer = self.message or self.tool.hint
        if count > ROWS:
            footer = "%d of %d · %s" % (self.index + 1, count, footer)
        return {"heading": crumbs, "query": self.query, "rows": rows, "footer": footer}
