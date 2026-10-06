"""Copy of TouchDesigner's console output (print and script errors) in a ring buffer.

TD has no Python API to read the Textport, so we wrap sys.stdout and
sys.stderr: everything is still written to the Textport, and every line is
also kept here for read_textport and get_errors.

The buffer and the wrappers live on the `sys` module, so they survive the hot
reload of tdmcp_core and are never installed twice.
"""

import collections
import sys
import time

MAX_LINES = 3000
_ATTR = "_tdmcp_console"


class ConsoleBuffer:
    def __init__(self, max_lines=MAX_LINES):
        self.lines = collections.deque(maxlen=max_lines)  # (time, stream, text)
        self._partial = {}
        self.cleared_at = time.time()

    def add(self, stream, text):
        if not text:
            return
        pending = self._partial.get(stream, "") + text
        parts = pending.split("\n")
        self._partial[stream] = parts.pop()
        now = time.time()
        for part in parts:
            self.lines.append((now, stream, part.rstrip("\r")))

    def tail(self, count):
        items = list(self.lines)
        for stream, rest in self._partial.items():
            if rest:
                items.append((time.time(), stream, rest))
        return items[-count:] if count else items

    def clear(self):
        self.lines.clear()
        self._partial.clear()
        self.cleared_at = time.time()


class _Tee:
    _tdmcp_tee = True

    def __init__(self, inner, buffer, stream):
        self._inner = inner
        self._buffer = buffer
        self._stream = stream

    def write(self, text):
        try:
            self._buffer.add(self._stream, text)
        except Exception:
            pass
        return self._inner.write(text)

    def __getattr__(self, name):
        return getattr(self._inner, name)


def install():
    """Wrap stdout and stderr once per TD process; return the shared buffer."""
    buffer = getattr(sys, _ATTR, None)
    if buffer is None:
        buffer = ConsoleBuffer()
        setattr(sys, _ATTR, buffer)
    for name in ("stdout", "stderr"):
        current = getattr(sys, name)
        if current is not None and not getattr(current, "_tdmcp_tee", False):
            setattr(sys, name, _Tee(current, buffer, name))
    return buffer


def get_buffer():
    return getattr(sys, _ATTR, None)


def tracebacks(entries):
    """Group Python tracebacks found in console lines.

    Returns [(message, location, count)], most frequent first. `location` is
    the last 'File ..., line N, in ...' line of each traceback.
    """
    groups = collections.OrderedDict()
    current = None
    for _ts, _stream, text in entries:
        if text.startswith("Traceback (most recent call last)"):
            current = {"location": "", "message": None}
            continue
        if current is None:
            continue
        stripped = text.strip()
        if text.startswith("  File ") or text.startswith('File "'):
            current["location"] = stripped
        elif text.startswith((" ", "\t")) or not stripped:
            continue
        else:
            key = (stripped, current["location"])
            groups[key] = groups.get(key, 0) + 1
            current = None
    ranked = sorted(groups.items(), key=lambda item: -item[1])
    return [(message, location, count) for (message, location), count in ranked]
