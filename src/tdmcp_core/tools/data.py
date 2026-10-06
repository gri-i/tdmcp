"""read_dat, read_chop, read_textport, clear_textport: the data inside operators and TD's console."""

import time

from .. import console
from ..registry import ToolError
from .common import clip, family, fmt_value, resolve


def _require(env, path, fam):
    operator = resolve(env, path)
    if family(operator) != fam:
        raise ToolError("%s is a %s, not a %s" % (operator.path, operator.OPType, fam))
    return operator


def read_dat(env, path, start_line=None, end_line=None):
    dat = _require(env, path, "DAT")
    lines = dat.text.splitlines()
    total = len(lines)
    first = max(1, start_line or 1)
    last = min(total, end_line or total)
    if getattr(dat, "isTable", False):
        head = "%s table %d rows x %d cols (tab-separated)" % (dat.path, dat.numRows, dat.numCols)
    else:
        head = "%s text, %d lines" % (dat.path, total)
    if total == 0:
        return head + "\n(empty)"
    if first > last:
        raise ToolError("lines %d..%d are outside 1..%d" % (first, last, total))
    if first != 1 or last != total:
        head += ", showing %d-%d" % (first, last)
    body = "\n".join("%d| %s" % (n, lines[n - 1]) for n in range(first, last + 1))
    return clip(head + "\n" + body)


def read_chop(env, path, channels=None, start=None, end=None, max_samples=100):
    chop = _require(env, path, "CHOP")
    chans = list(chop.chans())
    if channels:
        wanted = set(channels)
        missing = wanted - {c.name for c in chans}
        if missing:
            raise ToolError("no channel(s) %s; available: %s" % (
                ", ".join(sorted(missing)), ", ".join(c.name for c in chans[:50])))
        chans = [c for c in chans if c.name in wanted]
    lines = ["%s %d channels x %d samples @ %s/s" % (chop.path, chop.numChans, chop.numSamples, fmt_value(chop.rate))]
    for chan in chans[:64]:
        vals = list(chan.vals)
        lo = start or 0
        hi = len(vals) if end is None else min(len(vals), end + 1)
        vals = vals[lo:hi]
        note = ""
        if len(vals) > max_samples:
            step = len(vals) / float(max_samples)
            vals = [vals[int(i * step)] for i in range(max_samples)]
            note = " (every %.1fth sample)" % step
        shown = " ".join("%.4g" % v for v in vals)
        lines.append("%s [%d..%d]%s: %s" % (chan.name, lo, hi - 1, note, shown))
    if len(chans) > 64:
        lines.append("… %d more channels; pass channels to pick" % (len(chans) - 64))
    return clip("\n".join(lines))


def read_textport(env, lines=50, contains=None):
    buffer = console.get_buffer()
    if buffer is None:
        return "console capture is not running"
    items = buffer.tail(0)
    if contains:
        needle = contains.lower()
        items = [item for item in items if needle in item[2].lower()]
    items = items[-lines:]
    if not items:
        return "console is empty since %s" % time.strftime("%H:%M:%S", time.localtime(buffer.cleared_at))
    out = []
    for stamp, stream, text in items:
        mark = "!" if stream == "stderr" else " "
        out.append("%s%s %s" % (time.strftime("%H:%M:%S", time.localtime(stamp)), mark, text))
    return clip("\n".join(out))


def clear_textport(env):
    buffer = console.get_buffer()
    if buffer is None:
        return "console capture is not running"
    buffer.clear()
    return "console buffer cleared (TouchDesigner's own Textport is untouched)"


def register(reg):
    reg.tool(
        "read_dat",
        "Text of a DAT with line numbers, or a table DAT as tab-separated rows. Use start_line/end_line for long DATs.",
        properties={
            "path": {"type": "string"},
            "start_line": {"type": "integer", "minimum": 1},
            "end_line": {"type": "integer", "minimum": 1},
        },
        required=("path",),
    )(read_dat)
    reg.tool(
        "read_chop",
        "Sample values of CHOP channels. Long channels are thinned to max_samples evenly spaced values.",
        properties={
            "path": {"type": "string"},
            "channels": {"type": "array", "items": {"type": "string"}, "description": "Channel names. Default: all."},
            "start": {"type": "integer", "minimum": 0, "description": "First sample index."},
            "end": {"type": "integer", "minimum": 0, "description": "Last sample index, inclusive."},
            "max_samples": {"type": "integer", "minimum": 1, "maximum": 2000, "default": 100},
        },
        required=("path",),
    )(read_chop)
    reg.tool(
        "read_textport",
        "Recent lines of TouchDesigner's console (print output and script errors) captured by tdmcp since it "
        "started. Lines from stderr are marked with '!'.",
        properties={
            "lines": {"type": "integer", "minimum": 1, "maximum": 2000, "default": 50},
            "contains": {"type": "string", "description": "Only lines containing this text."},
        },
    )(read_textport)
    reg.tool(
        "clear_textport",
        "Clear tdmcp's copy of the console, so the next read_textport or get_errors shows only new output.",
        read_only=False,
    )(clear_textport)
