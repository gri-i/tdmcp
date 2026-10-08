"""Stage 8: Create OP's own defaults, a hotkey per tool, the agent's changes."""

import os
import shutil
import sys
import tempfile
import unittest
from types import SimpleNamespace as NS

from fake_td import ParMode, make_world

from tdmcp_core import changes
from tdmcp_core.launcher import bridge, defaults, hotkey, ui
from tdmcp_core.launcher.core import Launcher
from tdmcp_core.server import Server

from test_launcher import Base as LauncherBase


class OwnDefaultsTests(unittest.TestCase):
    def setUp(self):
        self.env = make_world()
        self.folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.folder, True)

    def test_capture_keeps_what_differs(self):
        noise = self.env.op("/project1/noise1")
        noise.bypass = True
        data = defaults.capture(noise)
        self.assertEqual(data["type"], "noiseTOP")
        self.assertEqual(data["pars"], {"type": "random", "amp": 1.5, "period": {"expr": "absTime.seconds*0.1"}})
        self.assertNotIn("resetpulse", data["pars"])  # pulses are actions, not settings
        self.assertNotIn("seed", data["pars"])        # at TD's default
        self.assertEqual(data["flags"], {"bypass": True, "viewer": False, "allowCooking": True})

    def test_save_load_apply_forget(self):
        noise = self.env.op("/project1/noise1")
        defaults.save(noise, self.folder)
        self.assertEqual(defaults.saved_types(self.folder), {"noiseTOP"})
        data = defaults.load("noiseTOP", self.folder)
        made = self.env.op("/project1").create(self.env.optype("noiseTOP"))
        self.assertEqual(defaults.apply(self.env, made, data), [])
        self.assertEqual(made.par.type.val, "random")
        self.assertEqual(made.par.amp.val, 1.5)
        self.assertEqual(made.par.period.mode, ParMode.EXPRESSION)
        self.assertEqual(made.par.period.expr, "absTime.seconds*0.1")
        self.assertTrue(defaults.forget("noiseTOP", self.folder))
        self.assertIsNone(defaults.load("noiseTOP", self.folder))
        self.assertFalse(defaults.forget("noiseTOP", self.folder))

    def test_apply_reports_what_did_not_take(self):
        made = self.env.op("/project1").create(self.env.optype("noiseTOP"))
        failed = defaults.apply(self.env, made, {"pars": {"amp": 0.5, "nosuchpar": 1}, "flags": {}})
        self.assertEqual(failed, ["nosuchpar"])
        self.assertEqual(made.par.amp.val, 0.5)


class CreateDefaultsInLauncherTests(LauncherBase):
    def test_equals_saves_and_forgets(self):
        self.go("cre")
        self.type("=")
        self.assertEqual(self.labels(), ["save /project1/fx as the default for baseCOMP"])
        self.assertFalse(self.l.key("enter"))
        self.assertEqual(self.l.view()["footer"], "saved the default for baseCOMP")
        self.assertEqual(self.l.query, "")
        self.type("=")
        self.assertIn("forget the default for baseCOMP", self.labels())
        self.ctx.saved["noiseTOP"] = "/x"
        self.l.key("backspace")
        self.type("noi")
        rows = {r[0]: r[1] for r in self.l.view()["rows"] if r[0]}
        self.assertEqual(rows["noiseTOP"], "TOP · own default")
        self.assertEqual(rows["noiseCHOP"], "CHOP")

    def test_cmd_delete_twice_forgets_a_default(self):
        self.ctx.saved["noiseTOP"] = "/x"
        self.go("cre")
        self.type("noise t")
        self.assertEqual(self.l.current.value, "noiseTOP")
        self.l.key("delete", cmd=True)
        self.assertIn("press cmd/ctrl+delete again", self.l.view()["footer"])
        self.assertIn("noiseTOP", self.ctx.saved)
        self.l.key("delete", cmd=True)
        self.assertNotIn("noiseTOP", self.ctx.saved)

    def test_nothing_selected(self):
        self.ctx.selected = lambda: None
        self.go("cre")
        self.type("=")
        self.assertEqual(self.labels(), ["select an operator set up the way you like, then type ="])
        self.assertFalse(self.l.key("enter"))


class ChangesInLauncherTests(LauncherBase):
    def rows(self):
        noise = self.ctx.ops[0]
        return [
            {"path": "/project1/feedback1", "action": "created", "time": "2026-10-08 07:51:02", "op": None},
            {"path": noise.path, "action": "changed", "time": "2026-10-08 07:50:10", "op": noise},
        ]

    def test_list_follow_go_and_clear(self):
        self.ctx.change_rows = self.rows()
        self.go("changes")
        self.assertEqual(self.labels(), ["/project1/feedback1", "/project1/noise1"])
        self.assertEqual(self.l.view()["rows"][0][1], "created 07:51 · gone")
        self.assertFalse(self.l.key("enter"))  # gone: nothing to go to
        self.assertIn("is gone", self.l.view()["footer"])
        self.l.key("down")
        self.assertEqual(self.ctx.calls[-1], ("navigate", "/project1/noise1"))  # the editor follows
        self.l.key("backspace", ctrl=True)
        self.assertIn("clear the whole Changes list", self.l.view()["footer"])
        self.l.key("backspace", ctrl=True)
        self.assertEqual(self.l.view()["footer"], "cleared 2 change(s)")
        self.assertEqual(self.labels(), [])

    def test_empty(self):
        self.go("changes")
        self.assertEqual(self.l.view()["footer"].split("   ")[0], "Claude has not changed anything yet")

    def test_open_at_a_tool(self):
        launcher = Launcher(self.ctx)
        launcher.enter_mode("search_op")
        self.assertEqual(launcher.view()["title"], "Search OP")


class ToolHotkeyTests(unittest.TestCase):
    def test_defaults_and_off(self):
        self.assertEqual(hotkey.default_for("Hotkeycreate", windows=False), "alt+shift+n")
        self.assertEqual(hotkey.default_for("Hotkeycreate", windows=True), "off")
        self.assertIsNone(hotkey.spec_for("off", "Hotkey"))
        self.assertIsNone(hotkey.spec_for("", "Hotkeychanges"))
        self.assertEqual(hotkey.spec_for(" Alt+Shift+F ", "Hotkeysearchop"), ("f", frozenset({"alt", "shift"})))
        defaults_mac = [hotkey.default_for(p, windows=False) for p, *_ in hotkey.TOOLS]
        on = [d for d in defaults_mac if d != "off"]
        self.assertEqual(len(on), len(set(on)))  # no two tools share a hotkey
        for text in on:
            self.assertIsNone(hotkey.conflict(hotkey.parse(text), windows=False), text)

    def test_tool_hotkey_opens_that_tool_and_switches_while_open(self):
        win = NS(isOpen=False, par=NS(winclose=NS(pulse=lambda: None)))
        env = NS(root=NS(par=NS(Hotkey=NS(eval=lambda: "alt+shift+k"), Hotkeycreate=NS(eval=lambda: "alt+shift+n"), Hotkeysearchop=NS(eval=lambda: "alt+shift+f"),
                                Hotkeylocal=NS(eval=lambda: "off"))), ui=NS(status=""), config={})
        opened = []
        saved = ui.ensure, ui.keys_file, ui.render, bridge.open_launcher
        ui.ensure, ui.keys_file, ui.render = (lambda *a: win), (lambda env: ""), (lambda comp, view: None)
        bridge.open_launcher = lambda env, state, win=None, mode="root": opened.append(mode)
        try:
            press = lambda key, **mods: NS(key=key, character=key, ctrl=False, cmd=False,  # noqa: E731
                                           alt=mods.get("alt", False), shift=mods.get("shift", False))
            state = {}
            bridge.handle_key(env, press("n", alt=True, shift=True), state)
            bridge.handle_key(env, press("k", alt=True, shift=True), state)
            bridge.handle_key(env, press("l", alt=True, shift=True), state)  # Local's hotkey is off
            self.assertEqual(opened, ["create", "root"])

            win.isOpen = True
            calls = []
            state["launcher"] = NS(enter_mode=lambda m: calls.append(m), open=lambda: calls.append("root"),
                                   view=lambda: {}, key=lambda *a, **k: calls.append("typed"))
            bridge.handle_key(env, press("f", alt=True, shift=True), state, "keys_launcher")
            bridge.handle_key(env, press("n", alt=True, shift=True), state, "keys_launcher")
            bridge.handle_key(env, press("n"), state, "keys_launcher")
            self.assertEqual(calls, ["search_op", "create", "typed"])
        finally:
            ui.ensure, ui.keys_file, ui.render, bridge.open_launcher = saved


class AgentChangesTests(unittest.TestCase):
    def setUp(self):
        self.env = make_world()
        self.server = Server()
        sys.__dict__.pop("_tdmcp_undo_floor", None)
        sys.__dict__.pop("_tdmcp_changes", None)

    def call(self, tool, **args):
        res = self.server.registry.call(tool, args, self.env)
        self.assertFalse(res["isError"], res["content"][0]["text"])

    def rows(self):
        return [(r["action"], r["path"], r["tool"]) for r in changes.load(self.env)]

    def test_created_changed_deleted(self):
        self.call("create_op", type="levelTOP", name="glow", parent="/project1")
        self.call("set_pars", path="/project1/glow", pars={"opacity": 0.5})
        self.call("set_pars", path="/project1/noise1", pars={"amp": 0.2})
        self.assertEqual(self.rows(), [("created", "/project1/glow", "set_pars"),
                                       ("changed", "/project1/noise1", "set_pars")])
        self.call("delete_ops", path="/project1/null1")
        self.assertEqual(self.rows()[-1], ("deleted", "/project1/null1", "delete_ops"))
        self.call("get_op", path="/project1/noise1")  # reading changes nothing
        self.assertEqual(len(self.rows()), 3)
        self.assertEqual(changes.clear(self.env), 3)
        self.assertEqual(self.rows(), [])

    def test_failed_call_records_nothing(self):
        res = self.server.registry.call("set_pars", {"path": "/project1/noise1", "pars": {"nope": 1}}, self.env)
        self.assertTrue(res["isError"])
        self.assertEqual(self.rows(), [])


if __name__ == "__main__":
    unittest.main()
