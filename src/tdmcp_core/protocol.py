"""MCP over JSON-RPC 2.0: initialize, ping, tools/list, tools/call."""

from . import SERVER_NAME, VERSION
from .registry import UnknownTool, text_result

SUPPORTED_VERSIONS = ("2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05")
DEFAULT_VERSION = "2025-06-18"

PARSE_ERROR = -32700
INVALID_REQUEST = -32600
METHOD_NOT_FOUND = -32601
INVALID_PARAMS = -32602
INTERNAL_ERROR = -32603

INSTANCE_ARG = {
    "type": ["string", "integer"],
    "description": "Which TouchDesigner runs this call when several are open: its port, project name or build "
                   "(list_instances). Leave it out for the hub.",
}


def error_response(msg_id, code, message):
    return {"jsonrpc": "2.0", "id": msg_id, "error": {"code": code, "message": message}}


def ok_response(msg_id, result):
    return {"jsonrpc": "2.0", "id": msg_id, "result": result}


class Protocol:
    def __init__(self, registry, instructions=""):
        self.registry = registry
        self.instructions = instructions

    def handle(self, msg, env):
        """Handle one JSON-RPC message. Returns a response dict, or None for notifications."""
        if not isinstance(msg, dict) or msg.get("jsonrpc") != "2.0":
            return error_response(None, INVALID_REQUEST, "expected a JSON-RPC 2.0 object")
        method = msg.get("method")
        msg_id = msg.get("id")
        is_notification = "id" not in msg

        if not isinstance(method, str):
            # A response sent by the client (we never send requests) or garbage.
            return None if is_notification else error_response(msg_id, INVALID_REQUEST, "missing method")

        if method.startswith("notifications/"):
            return None

        params = msg.get("params") or {}
        if not isinstance(params, dict):
            return error_response(msg_id, INVALID_PARAMS, "params must be an object")

        try:
            if method == "initialize":
                result = self._initialize(params)
            elif method == "ping":
                result = {}
            elif method == "tools/list":
                result = {"tools": self._tools()}
            elif method == "tools/call":
                name = params.get("name")
                if not isinstance(name, str):
                    return error_response(msg_id, INVALID_PARAMS, "tools/call needs a tool name")
                arguments, target = params.get("arguments"), None
                if isinstance(arguments, dict) and "instance" in arguments:
                    arguments = dict(arguments)
                    target = arguments.pop("instance")
                try:
                    result = self._elsewhere(name, arguments, target)
                    if result is None:
                        result = self.registry.call(name, arguments, env)
                except UnknownTool:
                    known = ", ".join(self.registry.names())
                    return error_response(msg_id, INVALID_PARAMS, "unknown tool '%s'; available: %s" % (name, known))
            else:
                return None if is_notification else error_response(msg_id, METHOD_NOT_FOUND, "method not found: %s" % method)
        except Exception as exc:
            return error_response(msg_id, INTERNAL_ERROR, "%s: %s" % (type(exc).__name__, exc))

        return None if is_notification else ok_response(msg_id, result)

    def _tools(self):
        """Every tool, with the optional instance argument added."""
        tools = []
        for tool in self.registry.list():
            schema = dict(tool["inputSchema"])
            schema["properties"] = dict(schema.get("properties") or {}, instance=INSTANCE_ARG)
            tools.append(dict(tool, inputSchema=schema))
        return tools

    def _elsewhere(self, name, arguments, target):
        """The result from another TouchDesigner when the call names one, else None (run it here)."""
        if target is None or str(target).strip() == "":
            return None
        from . import instances
        try:
            chosen = instances.resolve(target)
            if chosen["me"]:
                return None
            return instances.forward(chosen["port"], name, arguments or {})
        except instances.InstanceError as exc:
            return text_result("Error: %s" % exc, is_error=True)

    def _initialize(self, params):
        asked = params.get("protocolVersion")
        version = asked if asked in SUPPORTED_VERSIONS else DEFAULT_VERSION
        result = {
            "protocolVersion": version,
            "capabilities": {"tools": {"listChanged": False}},
            "serverInfo": {"name": SERVER_NAME, "version": VERSION},
        }
        if self.instructions:
            result["instructions"] = self.instructions
        return result
