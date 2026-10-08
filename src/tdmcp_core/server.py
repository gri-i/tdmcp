"""HTTP layer: turns a Web Server DAT request dict into a response dict."""

import json
import uuid

from . import MIN_BUILD, SERVER_NAME, VERSION
from . import guard, instances
from .protocol import PARSE_ERROR, Protocol, error_response
from .tools import build_registry

MCP_PATH = "/mcp"


def header(request, name):
    """Case-insensitive header lookup; the Web Server DAT keeps senders' casing."""
    if name in request:
        return request[name]
    lower = name.lower()
    for key, value in request.items():
        if isinstance(key, str) and key.lower() == lower:
            return value
    return None


def body_text(request):
    data = request.get("data")
    if data is None:
        return ""
    if isinstance(data, (bytes, bytearray)):
        return bytes(data).decode("utf-8", errors="replace")
    return str(data)


def parse_build(app):
    """TD reports version '2025' and build '33230'; some builds report the full string."""
    version = str(getattr(app, "version", "") or "")
    build = str(getattr(app, "build", "") or "")
    full = build if "." in build else ("%s.%s" % (version, build) if version and build else build or version)
    try:
        major, minor = full.split(".")[:2]
        return full, (int(major), int(minor))
    except ValueError:
        return full, None


class Server:
    def __init__(self, instructions="", capture_console=False):
        self.registry = build_registry()
        self.protocol = Protocol(self.registry, instructions)
        self.sessions = set()
        if capture_console:
            from . import console
            console.install()

    # -- responses ---------------------------------------------------------

    @staticmethod
    def _reply(response, code, reason, payload=None, content_type="application/json"):
        response["statusCode"] = code
        response["statusReason"] = reason
        if payload is None:
            response["data"] = ""
        else:
            response["data"] = payload if isinstance(payload, str) else json.dumps(payload, ensure_ascii=False)
            response["Content-Type"] = content_type
        return response

    # -- entry point -------------------------------------------------------

    def handle_http(self, request, response, env):
        instances.ensure_once(env)  # ticker and Listenport, also for components with an older callbacks DAT
        if getattr(env.root, "path", None) and "repo" in env.config:
            instances.heartbeat(env.root)  # also while TD is not cooking frames (power off, paused, in the back)
        method = str(request.get("method", "")).upper()
        path = str(request.get("uri", "/")).split("?", 1)[0] or "/"

        if env.config.get("local_only", True) and not guard.is_local_client(request.get("clientAddress")):
            return self._reply(response, 403, "Forbidden", {"error": "tdmcp accepts local connections only"})
        if not guard.origin_allowed(header(request, "Origin")):
            return self._reply(response, 403, "Forbidden", {"error": "foreign Origin refused"})

        if path in ("/", "/status"):
            if method != "GET":
                return self._reply(response, 405, "Method Not Allowed", {"error": "use GET"})
            status = self.status(env)
            pars = request.get("pars") or {}
            if "echo" in str(request.get("uri", "")) or (isinstance(pars, dict) and "echo" in pars):
                status["request_keys"] = sorted(k for k in request if isinstance(k, str))
            return self._reply(response, 200, "OK", status)

        if path != MCP_PATH:
            return self._reply(response, 404, "Not Found", {"error": "use POST %s" % MCP_PATH})

        if method == "DELETE":
            self.sessions.discard(header(request, "Mcp-Session-Id"))
            return self._reply(response, 200, "OK")
        if method != "POST":
            response["Allow"] = "POST, DELETE"
            return self._reply(response, 405, "Method Not Allowed", {"error": "streaming is not supported; use POST"})

        try:
            from .tools.common import undo_floor
            undo_floor(env, record=True)  # before any tool can add steps: protects the step that made tdmcp
        except Exception:
            pass

        try:
            message = json.loads(body_text(request))
        except ValueError as exc:
            return self._reply(response, 400, "Bad Request", error_response(None, PARSE_ERROR, "invalid JSON: %s" % exc))

        if isinstance(message, list):  # JSON-RPC batch (older protocol versions)
            replies = [r for r in (self.protocol.handle(m, env) for m in message) if r is not None]
            if not replies:
                return self._reply(response, 202, "Accepted")
            return self._reply(response, 200, "OK", replies)

        reply = self.protocol.handle(message, env)
        if isinstance(message, dict) and message.get("method") == "initialize" and reply and "result" in reply:
            session = uuid.uuid4().hex
            self.sessions.add(session)
            response["Mcp-Session-Id"] = session
            log = getattr(env, "log", None)
            if log is not None:
                log("initialize", "", 0.0, "ok")
        if reply is None:
            return self._reply(response, 202, "Accepted")
        return self._reply(response, 200, "OK", reply)

    def status(self, env):
        full, parsed = parse_build(env.app)
        status = {
            "name": SERVER_NAME,
            "version": VERSION,
            "mcp": "POST %s" % MCP_PATH,
            "port": env.config.get("port"),
            "project": getattr(env.project, "name", None),
            "td_build": full,
            "tools": self.registry.names(),
            "instance": instances.INSTANCE_ID,
            "base_port": env.config.get("base_port", env.config.get("port")),
        }
        if parsed is not None and parsed < MIN_BUILD:
            status["warning"] = "TouchDesigner %s is older than the supported minimum %d.%d" % ((full,) + MIN_BUILD)
        return status
