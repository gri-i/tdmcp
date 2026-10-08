import json
import unittest

from fake_td import make_world

from tdmcp_core import guard
from tdmcp_core.protocol import Protocol
from tdmcp_core.registry import Registry, Tool, ToolError, validate
from tdmcp_core.server import Server, parse_build


def rpc(method, params=None, msg_id=1):
    msg = {"jsonrpc": "2.0", "method": method}
    if params is not None:
        msg["params"] = params
    if msg_id is not None:
        msg["id"] = msg_id
    return msg


def post(server, env, payload, client="127.0.0.1:50123", **headers):
    request = {"method": "POST", "uri": "/mcp", "clientAddress": client,
               "data": payload if isinstance(payload, str) else json.dumps(payload)}
    request.update(headers)
    return server.handle_http(request, {}, env)


class GuardTests(unittest.TestCase):
    def test_hosts(self):
        self.assertEqual(guard.host_of_address("127.0.0.1:5000"), "127.0.0.1")
        self.assertEqual(guard.host_of_address("[::1]:5000"), "::1")
        self.assertEqual(guard.host_of_address("::1"), "::1")
        self.assertTrue(guard.is_local_client("127.0.0.1:1"))
        self.assertFalse(guard.is_local_client("192.168.1.20:1"))

    def test_origin(self):
        self.assertTrue(guard.origin_allowed(None))
        self.assertTrue(guard.origin_allowed("http://localhost:3000"))
        self.assertFalse(guard.origin_allowed("https://evil.example"))
        self.assertFalse(guard.origin_allowed("null"))


class RegistryTests(unittest.TestCase):
    def setUp(self):
        self.tool = Tool("t", "d", lambda env, **kw: "ok", properties={
            "n": {"type": "integer", "minimum": 0, "default": 2},
            "flag": {"type": "boolean"},
            "mode": {"type": "string", "enum": ["a", "b"]},
        }, required=("mode",))

    def test_defaults_and_coercion(self):
        self.assertEqual(validate(self.tool, {"mode": "a"}), {"n": 2, "flag": None, "mode": "a"})
        self.assertEqual(validate(self.tool, {"mode": "a", "n": 3.0})["n"], 3)

    def test_rejects(self):
        for args, needle in (({}, "missing"), ({"mode": "c"}, "one of"), ({"mode": "a", "x": 1}, "unknown"),
                             ({"mode": "a", "n": True}, "integer"), ({"mode": "a", "n": -1}, ">=")):
            with self.assertRaises(ToolError) as ctx:
                validate(self.tool, args)
            self.assertIn(needle, str(ctx.exception))

    def test_tool_exception_becomes_error_result(self):
        reg = Registry()

        def boom(env):
            raise RuntimeError("kaput")

        reg.add(Tool("boom", "d", boom))
        result = reg.call("boom", {}, make_world())
        self.assertTrue(result["isError"])
        self.assertIn("kaput", result["content"][0]["text"])


class ProtocolTests(unittest.TestCase):
    def setUp(self):
        self.env = make_world()
        self.proto = Server("hello agent").protocol

    def test_initialize_negotiates_version(self):
        res = self.proto.handle(rpc("initialize", {"protocolVersion": "2025-03-26"}), self.env)["result"]
        self.assertEqual(res["protocolVersion"], "2025-03-26")
        self.assertEqual(res["instructions"], "hello agent")
        res = self.proto.handle(rpc("initialize", {"protocolVersion": "1999-01-01"}), self.env)["result"]
        self.assertEqual(res["protocolVersion"], "2025-06-18")

    def test_notifications_and_ping(self):
        self.assertIsNone(self.proto.handle(rpc("notifications/initialized", msg_id=None), self.env))
        self.assertEqual(self.proto.handle(rpc("ping"), self.env)["result"], {})

    def test_unknown_method_and_tool(self):
        self.assertEqual(self.proto.handle(rpc("nope"), self.env)["error"]["code"], -32601)
        err = self.proto.handle(rpc("tools/call", {"name": "nope"}), self.env)["error"]
        self.assertEqual(err["code"], -32602)
        self.assertIn("get_context", err["message"])

    def test_tools_list(self):
        names = [t["name"] for t in self.proto.handle(rpc("tools/list"), self.env)["result"]["tools"]]
        self.assertEqual(names, [
            "get_context", "list_instances", "list_ops", "get_op", "describe_op_type", "find_ops", "search", "get_errors",
            "perf_top", "read_dat", "read_chop", "read_textport", "clear_textport", "screenshot_top", "snapshot",
            "get_hints", "create_op", "set_pars", "connect", "disconnect", "delete_ops", "set_dat_text", "navigate_to",
            "reinit_extension", "undo_last", "build_network", "layout", "insert_recipe", "exec_python"])
        read_only = {t["name"]: t["annotations"]["readOnlyHint"]
                     for t in self.proto.handle(rpc("tools/list"), self.env)["result"]["tools"]}
        self.assertFalse(read_only["exec_python"])
        self.assertTrue(read_only["get_op"])

    def test_bad_arguments_are_tool_errors(self):
        res = self.proto.handle(rpc("tools/call", {"name": "list_ops", "arguments": {"depth": 9}}), self.env)["result"]
        self.assertTrue(res["isError"])
        self.assertIn("<= 3", res["content"][0]["text"])


class HttpTests(unittest.TestCase):
    def setUp(self):
        self.env = make_world()
        self.server = Server()

    def test_remote_client_refused(self):
        resp = post(self.server, self.env, rpc("ping"), client="10.0.0.5:4000")
        self.assertEqual(resp["statusCode"], 403)

    def test_remote_allowed_when_local_only_off(self):
        self.env.config["local_only"] = False
        resp = post(self.server, self.env, rpc("ping"), client="10.0.0.5:4000")
        self.assertEqual(resp["statusCode"], 200)

    def test_foreign_origin_refused(self):
        resp = post(self.server, self.env, rpc("ping"), Origin="https://evil.example")
        self.assertEqual(resp["statusCode"], 403)

    def test_status_and_methods(self):
        resp = self.server.handle_http({"method": "GET", "uri": "/", "clientAddress": "127.0.0.1:1"}, {}, self.env)
        status = json.loads(resp["data"])
        self.assertEqual(status["td_build"], "2025.33230")
        self.assertEqual(status["port"], 40500)
        self.assertNotIn("warning", status)
        resp = self.server.handle_http({"method": "GET", "uri": "/mcp", "clientAddress": "127.0.0.1:1"}, {}, self.env)
        self.assertEqual(resp["statusCode"], 405)

    def test_status_echo_from_pars(self):
        # TD passes the query string in 'pars', not in 'uri'.
        request = {"method": "GET", "uri": "/", "pars": {"echo": ""}, "clientAddress": "127.0.0.1:1"}
        status = json.loads(self.server.handle_http(request, {}, self.env)["data"])
        self.assertIn("pars", status["request_keys"])

    def test_initialize_sets_session_and_logs(self):
        resp = post(self.server, self.env, rpc("initialize", {"protocolVersion": "2025-06-18"}))
        self.assertEqual(resp["statusCode"], 200)
        self.assertEqual(resp["Content-Type"], "application/json")
        self.assertIn("Mcp-Session-Id", resp)
        self.assertEqual(self.env.logged[-1][0], "initialize")

    def test_session_from_before_a_restart_still_works(self):
        # After TD restarts, Claude Code keeps sending the old session id; the server must not refuse it.
        fresh = Server()
        resp = post(fresh, self.env, rpc("tools/list"), **{"Mcp-Session-Id": "id-from-before-restart"})
        self.assertEqual(resp["statusCode"], 200)
        self.assertIn("tools", json.loads(resp["data"])["result"])

    def test_notification_is_accepted(self):
        resp = post(self.server, self.env, rpc("notifications/initialized", msg_id=None))
        self.assertEqual(resp["statusCode"], 202)
        self.assertEqual(resp["data"], "")

    def test_bad_json_and_bytes_body(self):
        self.assertEqual(post(self.server, self.env, "{not json")["statusCode"], 400)
        request = {"method": "POST", "uri": "/mcp", "clientAddress": "127.0.0.1:1",
                   "data": json.dumps(rpc("ping")).encode()}
        self.assertEqual(self.server.handle_http(request, {}, self.env)["statusCode"], 200)

    def test_old_build_warning(self):
        self.env.app.build = "31550"
        self.assertEqual(parse_build(self.env.app), ("2025.31550", (2025, 31550)))
        self.assertIn("warning", self.server.status(self.env))


class ToolTests(unittest.TestCase):
    def setUp(self):
        self.env = make_world()
        self.server = Server()

    def call(self, name, **args):
        res = self.server.registry.call(name, args, self.env)
        return res["content"][0]["text"], res["isError"]

    def test_get_context(self):
        text, err = self.call("get_context")
        self.assertFalse(err)
        self.assertIn("*here (network): /project1", text)
        self.assertIn("*this (current op): /project1/blur1 (blurTOP)", text)
        self.assertIn("*these (selected, 2): /project1/noise1 (noiseTOP), /project1/blur1 (blurTOP)", text)
        self.assertIn("other network editors: /project1/base1", text)
        self.assertIn("touchdesigner: 2025.33230", text)
        self.assertEqual(self.env.logged[-1][1:4:2], ("get_context", "ok"))

    def test_list_ops_here(self):
        text, err = self.call("list_ops")
        lines = text.splitlines()
        self.assertEqual(lines[0], "/project1")
        self.assertIn("blur1 blurTOP [err] <- noise1", lines)
        self.assertIn("null1 nullTOP <- blur1", lines)
        self.assertIn("tdmcp baseCOMP [ch:0,tdmcp-plugin]", lines)

    def test_list_ops_depth_type_and_root(self):
        text, _ = self.call("list_ops", depth=1)
        self.assertIn("  lfo1 lfoCHOP", text.splitlines())
        text, _ = self.call("list_ops", type="CHOP", depth=1)
        self.assertNotIn("noise1", text)
        text, _ = self.call("list_ops", path="/")
        self.assertNotIn("sys", text)
        text, _ = self.call("list_ops", path="/", include_system=True)
        self.assertIn("sys baseCOMP [ch:0]", text.splitlines())

    def test_list_ops_relative_and_missing(self):
        text, _ = self.call("list_ops", path="base1")
        self.assertEqual(text.splitlines()[0], "/project1/base1")
        text, err = self.call("list_ops", path="nothing")
        self.assertTrue(err)
        self.assertIn("operator not found: nothing", text)


if __name__ == "__main__":
    unittest.main()
