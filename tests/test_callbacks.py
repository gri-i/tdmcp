"""Run td/callbacks.py the way the Web Server DAT does, with fake TD globals."""

import json
import os
import shutil
import sys
import tempfile
import time
import unittest

from fake_td import FakeOP, PaneType, make_world

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))


class FakePar:
    def __init__(self, value):
        self.value = value

    def eval(self):
        return self.value


class FakeTable:
    def __init__(self):
        self.rows = [["time", "kind", "name", "ms", "status"]]

    @property
    def numRows(self):
        return len(self.rows)

    def appendRow(self, row):
        self.rows.append(row)

    def deleteRow(self, index):
        del self.rows[index]


class CallbacksTests(unittest.TestCase):
    def setUp(self):
        sys.__dict__.pop("_tdmcp_bridge", None)
        # A copy of the repo, so the test can edit files to trigger a reload.
        self.tmp = tempfile.mkdtemp()
        for sub in ("src", "agent", "td"):
            shutil.copytree(os.path.join(REPO, sub), os.path.join(self.tmp, sub),
                            ignore=shutil.ignore_patterns("__pycache__"))
        env = make_world()
        comp = env.root
        comp.par = type("Pars", (), {})()
        comp.par.Repo = FakePar(self.tmp)
        comp.par.Port = FakePar(40500)
        comp.par.Localonly = FakePar(True)
        comp.par.Execpython = FakePar(True)
        self.table = FakeTable()
        self.ns = {
            "parent": lambda: comp,
            "op": lambda path: self.table if path == "log" else env.op(path),
            "ui": env.ui, "app": env.app, "project": env.project, "PaneType": PaneType,
            "__name__": "callbacks",
        }
        self.run_module()

    def run_module(self):
        """Execute callbacks.py in the same namespace, as TD does on every cook of the DAT."""
        with open(os.path.join(self.tmp, "td", "callbacks.py"), encoding="utf-8") as fh:
            exec(compile(fh.read(), "callbacks", "exec"), self.ns)

    def tearDown(self):
        # the bridge imported tdmcp_core from the copy: forget it, so later tests import the real one
        src = os.path.join(self.tmp, "src")
        while src in sys.path:
            sys.path.remove(src)
        for name, module in list(sys.modules.items()):
            if (getattr(module, "__file__", None) or "").startswith(self.tmp):
                del sys.modules[name]
        shutil.rmtree(self.tmp, ignore_errors=True)
        sys.__dict__.pop("_tdmcp_bridge", None)

    def request(self, payload):
        req = {"method": "POST", "uri": "/mcp", "clientAddress": "127.0.0.1:5555", "data": json.dumps(payload)}
        return self.ns["onHTTPRequest"](None, req, {})

    def test_initialize_and_call(self):
        resp = self.request({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})
        self.assertEqual(resp["statusCode"], 200, resp)
        body = json.loads(resp["data"])
        self.assertIn("get_context", body["result"]["instructions"])
        resp = self.request({"jsonrpc": "2.0", "id": 2, "method": "tools/call",
                             "params": {"name": "get_context", "arguments": {}}})
        text = json.loads(resp["data"])["result"]["content"][0]["text"]
        self.assertIn("*here (network): /project1", text)
        self.assertEqual(self.table.rows[-1][2], "get_context")

    def test_state_survives_module_rerun(self):
        self.request({"jsonrpc": "2.0", "id": 1, "method": "ping"})
        first = self.ns["_state"]["server"]
        self.run_module()  # TD recompiles the DAT; globals now hold our own names too
        self.request({"jsonrpc": "2.0", "id": 2, "method": "ping"})
        self.assertIs(self.ns["_state"]["server"], first)
        self.assertNotIn("json", self.ns["_TD_NAMES"])
        self.assertIn("op", self.ns["_TD_NAMES"])

    def test_hot_reload(self):
        self.request({"jsonrpc": "2.0", "id": 1, "method": "ping"})
        first = self.ns["_state"]["server"]
        path = os.path.join(self.tmp, "agent", "instructions.md")
        with open(path, "a", encoding="utf-8") as fh:
            fh.write("\nreloaded marker\n")
        later = time.time() + 5
        os.utime(path, (later, later))
        self.ns["_state"]["checked"] = 0.0
        resp = self.request({"jsonrpc": "2.0", "id": 2, "method": "initialize", "params": {}})
        self.assertIsNot(self.ns["_state"]["server"], first)
        self.assertIn("reloaded marker", json.loads(resp["data"])["result"]["instructions"])

    def test_status_parameters_and_buttons(self):
        comp = self.ns["parent"]()
        comp.par.Requests = FakePar(0)
        comp.par.Lasterror = ""
        comp.par.Claudecode = ""
        self.request({"jsonrpc": "2.0", "id": 1, "method": "ping"})
        self.assertEqual(comp.par.Requests.eval(), 0)  # ping is not a logged tool call
        self.request({"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "get_context"}})
        self.assertEqual(comp.par.Requests, 1)
        import tdmcp_core.claude_link as link
        saved = link.connect, link.describe
        try:
            link.connect = lambda port, repo=None: "connected: test %d" % port
            link.describe = lambda port: "Claude Code: connected (test)"
            self.ns["ui"].status = ""
            self.ns["handle_pulse"]("Connect")
            self.assertEqual(self.ns["ui"].status, "tdmcp: connected: test 40500")
            self.assertEqual(comp.par.Claudecode, "Claude Code: connected (test)")
            link.connect = lambda port, repo=None: 1 / 0
            self.ns["handle_pulse"]("Connect")
            self.assertIn("connect failed: division by zero", comp.par.Lasterror)
        finally:
            link.connect, link.describe = saved

    def test_embedded_code_is_unpacked_and_served(self):
        """A release .tox has no Repo folder: the code comes from DATs inside the component."""
        ns = {"TDMCP_BUILD_ONLY": True}
        with open(os.path.join(REPO, "bootstrap.py"), encoding="utf-8") as fh:
            exec(compile(fh.read(), "bootstrap", "exec"), ns)
        files = ns["_tdmcp_files"](REPO)
        self.assertIn("src/tdmcp_core/server.py", [rel for rel, _ in files])
        self.assertIn("agent/hints/glsl.md", [rel for rel, _ in files])

        class Cell:
            def __init__(self, val):
                self.val = val

        class Dat:
            def __init__(self, text):
                self.text = text

        dats = {"f%03d" % i: Dat(text) for i, (_rel, text) in enumerate(files)}
        rows = [[Cell("dat"), Cell("path")]] + [[Cell("f%03d" % i), Cell(rel)] for i, (rel, _t) in enumerate(files)]
        manifest = type("Manifest", (), {"rows": lambda self: rows})()
        code = type("Code", (), {"op": lambda self, name: manifest if name == "manifest" else dats.get(name)})()
        comp = self.ns["parent"]()
        comp.par.Repo = FakePar("")
        real_op = comp.op
        comp.op = lambda name: code if name == "code" else real_op(name)
        home = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, home, True)
        saved_home = os.environ.get("HOME")
        saved_profile = os.environ.get("USERPROFILE")
        os.environ["HOME"] = home
        os.environ["USERPROFILE"] = home  # Windows: expanduser reads USERPROFILE
        try:
            self.ns["_state"]["server"] = None
            resp = self.request({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})
            self.assertEqual(resp["statusCode"], 200, resp)
            self.assertIn("get_hints", json.loads(resp["data"])["result"]["instructions"])
            unpacked = self.ns["_state"]["repo"]
            self.assertTrue(unpacked.startswith(os.path.join(home, ".tdmcp", "cache")))
            self.assertTrue(os.path.isfile(os.path.join(unpacked, "agent", "hints", "audio.md")))
            self.assertFalse(self.ns["_is_dev"]())
        finally:
            if saved_profile is None:
                os.environ.pop("USERPROFILE", None)
            else:
                os.environ["USERPROFILE"] = saved_profile
            if saved_home is None:
                del os.environ["HOME"]
            else:
                os.environ["HOME"] = saved_home

    def test_crash_returns_500_and_resets(self):
        self.ns["parent"]().par.Repo = FakePar("/nonexistent/repo")
        self.ns["_state"]["server"] = None
        resp = self.request({"jsonrpc": "2.0", "id": 1, "method": "ping"})
        self.assertEqual(resp["statusCode"], 500)
        self.assertIsNone(self.ns["_state"]["server"])


if __name__ == "__main__":
    unittest.main()
