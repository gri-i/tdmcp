"""Stage 9: several TouchDesigners, one Claude Code."""

import json
import os
import shutil
import sys
import tempfile
import time
import unittest
from types import SimpleNamespace as NS

from fake_td import make_world  # noqa: F401  (puts src on sys.path)

from tdmcp_core import instances
from tdmcp_core.launcher import toolbar
from tdmcp_core.server import Server

ME = instances.INSTANCE_ID


def status(port, project, build, instance):
    return {"name": "tdmcp", "port": port, "project": project, "td_build": build, "instance": instance}


class FakeComp:
    def __init__(self, port=40500, listen=0):
        self.par = NS(Port=NS(eval=lambda: port), Listenport=Value(listen))


class Value:
    def __init__(self, value):
        self.value = value

    def eval(self):
        return self.value


class Base(unittest.TestCase):
    def setUp(self):
        self.saved = dict(instances.STATE)
        instances.STATE.clear()
        instances.STATE["id"] = ME

    def tearDown(self):
        instances.STATE.clear()
        instances.STATE.update(self.saved)


def make_comp(port=40500, listen=0):
    comp = FakeComp(port, listen)
    listen_value = comp.par.Listenport

    class Pars(NS):
        def __setattr__(self, name, value):
            if name == "Listenport" and not isinstance(value, Value):
                listen_value.value = value
            else:
                NS.__setattr__(self, name, value)
    pars = Pars(Port=comp.par.Port)
    NS.__setattr__(pars, "Listenport", listen_value)
    comp.par = pars
    return comp


class TickTests(Base):
    def setUp(self):
        super().setUp()
        self.where = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.where, True)

    def rival(self, port, project, build, started, instance="other", heartbeat=None):
        data = {"instance": instance, "pid": 1, "port": port, "base": 40500, "project": project, "td_build": build,
                "started": started, "heartbeat": time.time() if heartbeat is None else heartbeat, "name": "tdmcp"}
        with open(os.path.join(self.where, instance + ".json"), "w") as fh:
            json.dump(data, fh)

    def tick(self, comp, project="dev_2025_32820.4.toe", build="2025.33230"):
        return instances.tick(comp, {"project": project, "td_build": build}, where=self.where,
                              alive=lambda pid: True)

    def test_later_td_on_the_same_port_moves(self):
        self.rival(40500, "NewProject.1.toe", "2025.32820", started=instances.STARTED - 60)
        comp = make_comp()
        message = self.tick(comp)
        self.assertIn("NewProject.1 · 2025.32820", message)
        self.assertEqual(instances.listen_port(comp), 40501)
        with open(os.path.join(self.where, ME + ".json")) as fh:
            self.assertEqual(json.load(fh)["port"], 40501)
        self.assertIsNone(self.tick(comp))  # stays there

    def test_earlier_td_keeps_its_port(self):
        self.rival(40500, "NewProject.1.toe", "2025.32820", started=instances.STARTED + 60)
        comp = make_comp()
        self.assertIsNone(self.tick(comp))
        self.assertEqual(instances.listen_port(comp), 40500)

    def test_hub_sees_the_others(self):
        self.rival(40501, "dev.toe", "2025.33230", started=instances.STARTED + 5)
        comp = make_comp()
        self.tick(comp, project="NewProject.1.toe", build="2025.32820")
        self.assertEqual([(i["port"], i["hub"], i["me"]) for i in instances.known()],
                         [(40500, True, True), (40501, False, False)])
        self.assertEqual(instances.summary(), ["TouchDesigners: 2", "hub 40500 NewProject.1 · 2025.32820 (this one)",
                                               "    40501 dev · 2025.33230"])
        self.assertIn("<- this one", instances.describe())

    def test_member_takes_over_when_the_hub_closes(self):
        self.rival(40500, "NewProject.1.toe", "2025.32820", started=instances.STARTED - 60, heartbeat=time.time() - 60)
        comp = make_comp(listen=40501)
        message = self.tick(comp)
        self.assertIn("hub now", message)
        self.assertEqual(instances.listen_port(comp), 40500)
        self.assertEqual(sorted(os.listdir(self.where)), [ME + ".json"])  # the stale file is gone

    def test_alone(self):
        comp = make_comp()
        self.tick(comp)
        self.assertEqual(instances.summary(), [])
        self.assertIn("only this TouchDesigner runs tdmcp", instances.describe())

    def test_pid_alive_checks_real_processes_safely(self):
        import subprocess
        self.assertTrue(instances.pid_alive(os.getpid()))
        self.assertFalse(instances.pid_alive(0))
        self.assertFalse(instances.pid_alive(-1))
        self.assertFalse(instances.pid_alive("not-a-pid"))
        self.assertFalse(instances.pid_alive(None))
        proc = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(10)"])
        try:
            self.assertTrue(instances.pid_alive(proc.pid))
        finally:
            proc.terminate()
            proc.wait(timeout=5)
        self.assertFalse(instances.pid_alive(proc.pid))


class ResolveAndForwardTests(Base):
    found = [
        {"port": 40500, "label": "NewProject.1 · 2025.32820", "hub": True, "me": True},
        {"port": 40501, "label": "dev · 2025.33230", "hub": False, "me": False},
    ]

    def test_resolve(self):
        self.assertEqual(instances.resolve("40501", self.found)["port"], 40501)
        self.assertEqual(instances.resolve(40501, self.found)["port"], 40501)
        self.assertEqual(instances.resolve("dev", self.found)["port"], 40501)
        self.assertEqual(instances.resolve("32820", self.found)["port"], 40500)
        with self.assertRaises(instances.InstanceError):
            instances.resolve("2025", self.found)  # both
        with self.assertRaises(instances.InstanceError):
            instances.resolve("nope", self.found)
        with self.assertRaises(instances.InstanceError):
            instances.resolve("dev", [])

    def test_forward(self):
        sent = []

        class Reply:
            def __init__(self, data):
                self.data = data

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def read(self):
                return json.dumps(self.data).encode()

        def opener(request):
            sent.append((request.full_url, json.loads(request.data)))
            return Reply({"jsonrpc": "2.0", "id": 1, "result": {"content": [{"type": "text", "text": "hi"}],
                                                                 "isError": False}})
        result = instances.forward(40501, "get_context", {}, opener=opener)
        self.assertEqual(result["content"][0]["text"], "hi")
        self.assertEqual(sent[0][0], "http://127.0.0.1:40501/mcp")
        self.assertEqual(sent[0][1]["params"], {"name": "get_context", "arguments": {}})


class ProtocolTests(Base):
    def setUp(self):
        super().setUp()
        self.env = make_world()
        self.server = Server()
        sys.__dict__.pop("_tdmcp_undo_floor", None)

    def call(self, name, arguments):
        msg = {"jsonrpc": "2.0", "id": 7, "method": "tools/call", "params": {"name": name, "arguments": arguments}}
        return self.server.protocol.handle(msg, self.env)["result"]

    def test_every_tool_takes_instance(self):
        msg = {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}
        tools = self.server.protocol.handle(msg, self.env)["result"]["tools"]
        self.assertTrue(all("instance" in t["inputSchema"]["properties"] for t in tools))
        self.assertNotIn("instance", self.server.registry._tools["get_op"].properties)  # the copy, not the tool

    def test_call_goes_to_the_named_td(self):
        instances.STATE["base"] = 40500
        instances.STATE["me"] = status(40500, "NewProject.1.toe", "2025.32820", ME)
        instances.STATE["others"] = [status(40501, "dev.toe", "2025.33230", "other")]
        calls = []
        live = sys.modules.get("tdmcp_core.instances", instances)  # other tests may have reloaded the package
        saved = live.forward
        live.forward = lambda port, tool, args: calls.append((port, tool, args)) or {
            "content": [{"type": "text", "text": "from 40501"}], "isError": False}
        try:
            result = self.call("get_op", {"path": "/project1/noise1", "instance": "dev"})
            self.assertEqual(result["content"][0]["text"], "from 40501")
            self.assertEqual(calls, [(40501, "get_op", {"path": "/project1/noise1"})])
            here = self.call("get_op", {"path": "/project1/noise1", "instance": "40500"})  # this one: runs here
            self.assertIn("noise1", here["content"][0]["text"])
            self.assertFalse(here["isError"])
            wrong = self.call("get_op", {"path": "/project1/noise1", "instance": "nope"})
            self.assertTrue(wrong["isError"])
            self.assertIn("no TouchDesigner matches", wrong["content"][0]["text"])
        finally:
            live.forward = saved

    def test_frog_tooltip_lists_them(self):
        state, tip = toolbar.status(True, "Claude Code: connected (x)", "1.1.0", 40500,
                                    extra=["TouchDesigners: 2", "hub 40500 a · 1", "    40501 b · 2"])
        self.assertEqual(state, "ok")
        self.assertIn("TouchDesigners: 2", tip)
        self.assertTrue(tip.endswith("click: launcher"))


if __name__ == "__main__":
    unittest.main()
