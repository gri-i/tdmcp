"""Tool registry: names, JSON Schemas, argument validation and result shaping."""

import time
import traceback

_JSON_TYPES = {
    "string": str,
    "integer": int,
    "number": (int, float),
    "boolean": bool,
    "array": list,
    "object": dict,
}


class ToolError(Exception):
    """An error the agent should read and act on (bad path, bad argument...)."""


class UnknownTool(KeyError):
    pass


class Tool:
    def __init__(self, name, description, handler, properties=None, required=(), read_only=True):
        self.name = name
        self.description = description
        self.handler = handler
        self.properties = properties or {}
        self.required = tuple(required)
        self.read_only = read_only

    def schema(self):
        schema = {"type": "object", "properties": self.properties, "additionalProperties": False}
        if self.required:
            schema["required"] = list(self.required)
        return schema

    def describe(self):
        return {
            "name": self.name,
            "description": self.description,
            "inputSchema": self.schema(),
            "annotations": {"readOnlyHint": self.read_only},
        }


def _type_ok(value, expected):
    if expected is None:
        return True
    py = _JSON_TYPES.get(expected)
    if py is None:
        return True
    # bool is a subclass of int in Python; JSON keeps them apart.
    if expected in ("integer", "number") and isinstance(value, bool):
        return False
    if expected == "integer" and isinstance(value, float) and value.is_integer():
        return True
    return isinstance(value, py)


def validate(tool, args):
    """Return a clean copy of args with defaults applied, or raise ToolError."""
    if args is None:
        args = {}
    if not isinstance(args, dict):
        raise ToolError("arguments must be an object")
    unknown = sorted(set(args) - set(tool.properties))
    if unknown:
        allowed = ", ".join(sorted(tool.properties)) or "none"
        raise ToolError("unknown argument(s): %s; allowed: %s" % (", ".join(unknown), allowed))
    clean = {}
    for name, spec in tool.properties.items():
        if name in args and args[name] is not None:
            value = args[name]
            expected = spec.get("type")
            if not _type_ok(value, expected):
                raise ToolError("argument '%s' must be %s" % (name, expected))
            if expected == "integer" and isinstance(value, float):
                value = int(value)
            if "enum" in spec and value not in spec["enum"]:
                raise ToolError("argument '%s' must be one of: %s" % (name, ", ".join(map(str, spec["enum"]))))
            if "minimum" in spec and value < spec["minimum"]:
                raise ToolError("argument '%s' must be >= %s" % (name, spec["minimum"]))
            if "maximum" in spec and value > spec["maximum"]:
                raise ToolError("argument '%s' must be <= %s" % (name, spec["maximum"]))
            clean[name] = value
        elif name in tool.required:
            raise ToolError("missing required argument '%s'" % name)
        elif "default" in spec:
            clean[name] = spec["default"]
        else:
            clean[name] = None
    return clean


def text_result(text, is_error=False):
    return {"content": [{"type": "text", "text": text}], "isError": is_error}


def image_result(png_b64, caption=None):
    content = [{"type": "image", "data": png_b64, "mimeType": "image/png"}]
    if caption:
        content.append({"type": "text", "text": caption})
    return {"content": content, "isError": False}


def _watch(tool, env):
    """Snapshot before a write tool, for the launcher's Changes list; never stops the call."""
    if tool.read_only:
        return None
    try:
        from . import changes
        return changes.before(env, tool.name)
    except Exception:
        return None


def _record(tool, env, args, watched):
    try:
        from . import changes
        changes.after(env, tool.name, args, watched)
    except Exception:
        pass


class Registry:
    def __init__(self):
        self._tools = {}

    def add(self, tool):
        if tool.name in self._tools:
            raise ValueError("duplicate tool: %s" % tool.name)
        self._tools[tool.name] = tool

    def tool(self, name, description, properties=None, required=(), read_only=True):
        """Decorator form of add()."""
        def wrap(fn):
            self.add(Tool(name, description, fn, properties, required, read_only))
            return fn
        return wrap

    def names(self):
        return list(self._tools)

    def list(self):
        return [t.describe() for t in self._tools.values()]

    def call(self, name, args, env):
        tool = self._tools.get(name)
        if tool is None:
            raise UnknownTool(name)
        started = time.perf_counter()
        status = "ok"
        try:
            clean = validate(tool, args)
            watched = _watch(tool, env)
            out = tool.handler(env, **clean)
            result = out if isinstance(out, dict) and "content" in out else text_result(str(out))
            if result.get("isError"):
                status = "error"
            elif watched is not None:
                _record(tool, env, clean, watched)
            return result
        except ToolError as exc:
            status = "error"
            return text_result("Error: %s" % exc, is_error=True)
        except Exception as exc:  # a bug in a tool or an unexpected TD state
            status = "exception"
            tb = traceback.format_exc(limit=6)
            return text_result("Error: %s: %s\n%s" % (type(exc).__name__, exc, tb[-1500:]), is_error=True)
        finally:
            ms = (time.perf_counter() - started) * 1000.0
            log = getattr(env, "log", None)
            if log is not None:
                try:
                    log("tools/call", name, ms, status)
                except Exception:
                    pass
