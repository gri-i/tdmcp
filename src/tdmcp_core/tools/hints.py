"""get_hints: short, checked notes on generative techniques, served from agent/hints/*.md.

Kept in the server (not only in a Claude Code skill) so any MCP client gets them."""

import os

from ..registry import ToolError

HINTS_DIR = os.path.normpath(os.path.join(os.path.dirname(__file__), "..", "..", "..", "agent", "hints"))
ORDER = ("basics", "feedback", "noise", "glsl", "pops", "instancing", "audio")


def _topics():
    try:
        names = sorted(f[:-3] for f in os.listdir(HINTS_DIR) if f.endswith(".md"))
    except OSError:
        return []
    return sorted(names, key=lambda n: (ORDER.index(n) if n in ORDER else len(ORDER), n))


def _read(topic):
    with open(os.path.join(HINTS_DIR, topic + ".md"), encoding="utf-8") as fh:
        return fh.read()


def get_hints(env, topic=None):
    topics = _topics()
    if not topics:
        raise ToolError("no hints found in %s" % HINTS_DIR)
    if not topic:
        lines = ["topics (get_hints topic=...):"]
        for name in topics:
            first = _read(name).splitlines()[0].lstrip("# ").strip()
            lines.append("- " + first)
        return "\n".join(lines)
    wanted = [t.strip().lower() for t in topic.split(",") if t.strip()]
    missing = [t for t in wanted if t not in topics]
    if missing:
        raise ToolError("no topic %s; topics: %s" % (", ".join(missing), ", ".join(topics)))
    return "\n\n".join(_read(t).rstrip() for t in wanted)


def register(reg):
    reg.tool(
        "get_hints",
        "Checked notes for generative work in this TD build: basics, feedback, noise, glsl, pops, instancing, "
        "audio — operator types, real parameter names, values that look good, traps. Read the topic before "
        "building something in it; several topics at once: 'glsl,audio'. Without topic it lists them.",
        properties={"topic": {"type": "string", "description": "Topic name, or several separated by commas."}},
    )(get_hints)
