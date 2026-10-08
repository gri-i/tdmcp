"""Stage 6: the launcher's logic, with a fake TouchDesigner context."""

import os
import shutil
import tempfile
import unittest

from fake_td import make_world  # noqa: F401  (puts src on sys.path)

from tdmcp_core.launcher import hotkey
from tdmcp_core.launcher.core import VISIBLE, Launcher
from tdmcp_core.launcher.match import rank

TYPES = ["audiodeviceinCHOP", "audiodeviceoutCHOP", "audiofileinCHOP", "noiseTOP", "noiseCHOP", "noiseSOP",
         "nullTOP", "nullCHOP", "levelTOP", "geometryCOMP", "textDAT", "constantMAT", "gridPOP"]


class Op:
    def __init__(self, path, optype, text="", is_comp=False):
        self.path, self.OPType, self.text, self.isCOMP = path, optype, text, is_comp
        self.name = path.rsplit("/", 1)[-1]


class FakeContext:
    def __init__(self, library):
        self.lib = library
        self.calls = []
        net = Op("/project1", "containerCOMP", is_comp=True)
        self.net = net
        self.ops = [Op("/project1/noise1", "noiseTOP"), Op("/project1/fx", "baseCOMP", is_comp=True),
                    Op("/project1/fx/blur2", "blurTOP"),
                    Op("/project1/script1", "textDAT", "def run():\n    speed = 2\n    return speed\n")]
        self.pars = {"Active": True, "Port": 40500, "Hotkey": "alt+space"}
        self.saved = {}
        self.change_rows = []

    def op_types(self):
        return TYPES

    def network(self):
        return self.net

    def project_root(self):
        return self.net

    def walk(self, root):
        return [o for o in self.ops if o.path.startswith(root.path.rstrip("/") + "/")]

    def selected(self):
        return self.ops[1]

    def navigate(self, operator):
        self.calls.append(("navigate", operator.path))

    def create(self, name):
        self.calls.append(("create", name))
        return ""

    def default_types(self):
        return set(self.saved)

    def save_default(self, operator):
        self.saved[operator.OPType] = operator.path
        return "saved the default for %s" % operator.OPType

    def forget_default(self, name):
        self.saved.pop(name, None)
        return "forgot the default for %s" % name

    def changes(self):
        return list(self.change_rows)

    def clear_changes(self):
        count = len(self.change_rows)
        self.change_rows = []
        return "cleared %d change(s)" % count

    def open_dat(self, dat, line):
        self.calls.append(("open", dat.path, line))

    def copy_paths(self):
        return "copied 1 path(s): fx"

    def library(self):
        return sorted(os.path.join(self.lib, f) for f in os.listdir(self.lib) if f.endswith(".tox"))

    def save_tox(self, name):
        open(os.path.join(self.lib, name + ".tox"), "w").close()
        return "saved /project1/fx as %s.tox" % name

    def load_tox(self, path):
        self.calls.append(("load", os.path.basename(path)))

    def delete_tox(self, path):
        os.remove(path)
        return "deleted %s" % os.path.basename(path)

    def settings(self):
        return [(k, k, str(v)) for k, v in self.pars.items()]

    def change_setting(self, key, typed):
        if key == "Active":
            self.pars["Active"] = not self.pars["Active"]
        elif key == "Port":
            self.pars["Port"] = int(typed)
        return "%s changed" % key


class Base(unittest.TestCase):
    def setUp(self):
        self.lib = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.lib, True)
        for name in ("glitch_kit", "audio_rig", "feedback_trails"):
            open(os.path.join(self.lib, name + ".tox"), "w").close()
        self.ctx = FakeContext(self.lib)
        self.l = Launcher(self.ctx)

    def type(self, text):
        for char in text:
            self.l.key("space" if char == " " else char, char)

    def labels(self):
        return [r[0] for r in self.l.view()["rows"] if r[0]]

    def go(self, mode_label):
        self.type(mode_label)
        self.assertFalse(self.l.key("enter"))


class MatchTests(unittest.TestCase):
    def test_word_pieces(self):
        self.assertEqual(rank(TYPES, "a de ou")[0], "audiodeviceoutCHOP")
        self.assertEqual(rank(TYPES, "noi to")[0], "noiseTOP")
        self.assertEqual(rank(TYPES, "nu ch"), ["nullCHOP"])
        self.assertEqual(rank(TYPES, "zzz"), [])


class HotkeyTests(unittest.TestCase):
    def test_parse_and_match(self):
        spec = hotkey.parse("Alt + Space")
        self.assertEqual(spec, ("space", frozenset({"alt"})))
        self.assertTrue(hotkey.matches(spec, "space", hotkey.pressed_mods(alt=True)))
        self.assertFalse(hotkey.matches(spec, "space", hotkey.pressed_mods(alt=True, shift=True)))
        self.assertEqual(hotkey.parse("option+cmd+k"), ("k", frozenset({"alt", "cmd"})))
        self.assertEqual(hotkey.effective(""), hotkey.DEFAULT)
        self.assertEqual(hotkey.effective(" cmd+k "), "cmd+k")
        self.assertIsNone(hotkey.conflict(hotkey.parse(hotkey.DEFAULT)))

    def test_td_shortcuts(self):
        self.assertEqual(hotkey.conflict(hotkey.parse("alt+k"), windows=False), "Dialogs > Key Manager")
        self.assertIsNone(hotkey.conflict(hotkey.parse("alt+shift+k"), windows=False))
        self.assertEqual(hotkey.conflict(hotkey.parse("cmd+s"), windows=False), "File > Save")
        self.assertIsNone(hotkey.conflict(hotkey.parse("ctrl+s"), windows=False))
        self.assertEqual(hotkey.conflict(hotkey.parse("ctrl+s"), windows=True), "File > Save")

        for bad in ("space", "ctrl+a+b", ""):
            with self.assertRaises(ValueError):
                hotkey.parse(bad)


class RootAndCreateTests(Base):
    def test_root_lists_the_tools(self):
        view = self.l.view()
        self.assertEqual(view["title"], "tdmcp")
        self.assertEqual(self.labels(), ["Create OP", "Search OP", "Search Code", "Local", "Locations",
                                         "Recent Projects", "Palette", "Changes", "Copy paths", "Settings"])
        self.assertTrue(view["rows"][0][2])
        self.l.key("down")
        self.assertTrue(self.l.view()["rows"][1][2])
        self.l.key("enter")
        self.assertEqual(self.l.mode, "search_op")
        self.l.key("backspace")
        self.assertEqual(self.l.mode, "root")
        for _ in range(8):
            self.l.key("down")
        self.l.key("enter")
        self.assertEqual(self.l.view()["footer"], "copied 1 path(s): fx")
        self.assertTrue(self.l.key("esc"))

    def test_create_by_pieces_and_family(self):
        self.go("cre")
        self.assertEqual(self.l.mode, "create")
        self.type("noi")
        self.assertEqual(self.labels(), ["noiseSOP", "noiseTOP", "noiseCHOP"])
        self.l.key("right")  # family TOP
        self.assertEqual(self.l.view()["title"], "Create OP · TOP")
        self.assertEqual(self.labels(), ["noiseTOP"])
        self.l.key("left")
        self.l.key("left")  # back past "all" to MAT
        self.assertEqual(self.l.view()["title"], "Create OP · MAT")
        self.assertEqual(self.labels(), [])
        self.l.key("right")
        self.l.key("backspace")
        self.l.key("backspace")
        self.l.key("backspace")
        self.type("a de ou")
        self.assertTrue(self.l.key("enter"))
        self.assertEqual(self.ctx.calls[-1], ("create", "audiodeviceoutCHOP"))

    def test_scrolling_keeps_selection_visible(self):
        self.go("cre")
        for _ in range(VISIBLE + 2):
            self.l.key("down")
        rows = self.l.view()["rows"]
        self.assertTrue(rows[-1][2])
        self.assertEqual(self.l.top, len(TYPES) - VISIBLE)


class SearchTests(Base):
    def test_search_op_follows_and_goes_deeper(self):
        self.go("search op")
        self.type("blur - top")
        self.assertEqual(self.labels(), ["fx/blur2"])
        self.assertEqual(self.ctx.calls[-1], ("navigate", "/project1/fx/blur2"))
        for _ in range(len("blur - top")):
            self.l.key("backspace")
        self.type("fx")
        self.l.key("right")
        self.assertEqual(self.l.view()["title"], "Search OP · /project1/fx")
        self.assertEqual(self.labels(), ["blur2"])
        self.l.key("left")
        self.assertIn("noise1", self.labels())
        self.assertTrue(self.l.key("enter"))

    def test_search_root_stays_while_the_editor_follows(self):
        def navigate(operator):
            self.ctx.calls.append(("navigate", operator.path))
            self.ctx.net = Op("/project1/fx", "baseCOMP", is_comp=True)  # the editor moved into fx
        self.ctx.navigate = navigate
        self.go("search op")
        self.type("noise")
        self.type("1")
        self.assertEqual(self.labels(), ["noise1"])

    def test_search_code(self):
        self.go("search code")
        self.type("s")
        self.assertEqual(self.labels(), ["type at least two characters"])
        self.type("peed")
        self.assertEqual(self.labels(), ["/project1/script1:2  speed = 2", "/project1/script1:3  return speed"])
        self.assertTrue(self.l.key("enter"))
        self.assertEqual(self.ctx.calls[-1], ("open", "/project1/script1", 2))


class LocalAndSettingsTests(Base):
    def test_library(self):
        self.go("local")
        self.assertEqual(self.labels(), ["audio_rig", "feedback_trails", "glitch_kit"])
        self.type("fe tr")
        self.assertTrue(self.l.key("enter"))
        self.assertEqual(self.ctx.calls[-1], ("load", "feedback_trails.tox"))

    def test_save_and_delete_twice(self):
        self.go("local")
        self.type("+my_fx")
        self.assertEqual(self.labels(), ["save /project1/fx as my_fx.tox"])
        self.assertFalse(self.l.key("enter"))
        self.assertIn("my_fx", self.labels())
        self.l.key("backspace", ctrl=True)
        self.assertIn("press cmd/ctrl+delete again", self.l.view()["footer"])
        self.assertEqual(len(os.listdir(self.lib)), 4)
        self.l.key("delete", cmd=True)
        self.assertEqual(len(os.listdir(self.lib)), 3)
        self.assertEqual(self.l.view()["footer"], "deleted audio_rig.tox")

    def test_settings(self):
        self.go("settings")
        self.assertEqual(self.labels(), ["Help", "Active", "Port", "Hotkey", "Help language"])
        self.l.key("down")
        self.l.key("enter")
        self.assertFalse(self.ctx.pars["Active"])
        self.l.key("down")
        self.type("40600")
        self.l.key("enter")
        self.assertEqual(self.ctx.pars["Port"], 40600)
        self.assertEqual(self.l.index, 2)  # stays on the row
        self.assertEqual(self.l.view()["footer"], "Port changed")


if __name__ == "__main__":
    unittest.main()


class ToolbarTests(unittest.TestCase):
    def test_status(self):
        from tdmcp_core.launcher import toolbar
        state, tip = toolbar.status(True, "Claude Code: connected (http://127.0.0.1:40500/mcp)", "1.1.0", 40500)
        self.assertEqual(state, "ok")
        self.assertIn("tdmcp 1.1.0 — port 40500", tip)
        self.assertIn("Claude Code: connected", tip)
        self.assertEqual(toolbar.status(True, "Claude Code: not connected", "1.1.0", 40500)[0], "error")
        self.assertEqual(toolbar.status(True, "Claude Code: connected (x)", "1.1.0", 40500, last_failed=True)[0],
                         "error")
        state, tip = toolbar.status(False, "Claude Code: connected (x)", "1.1.0", 40500)
        self.assertEqual(state, "off")
        self.assertIn("server off", tip)

    def test_icons_written_once(self):
        from tdmcp_core.launcher import toolbar
        folder = tempfile.mkdtemp()
        try:
            toolbar.write_icons(folder)
            names = sorted(os.listdir(folder))
            self.assertEqual(names, ["frog_error.png", "frog_off.png", "frog_ok.png"])
            with open(os.path.join(folder, "frog_ok.png"), "rb") as fh:
                self.assertEqual(fh.read(8), b"\x89PNG\r\n\x1a\n")
            stamp = os.path.getmtime(os.path.join(folder, "frog_ok.png"))
            toolbar.write_icons(folder)
            self.assertEqual(os.path.getmtime(os.path.join(folder, "frog_ok.png")), stamp)
        finally:
            shutil.rmtree(folder)


    def test_icons_match_the_button(self):
        import base64
        import struct
        from tdmcp_core.launcher import frog_icons, toolbar
        bw, bh = toolbar.SIZE
        for state in toolbar.STATES:
            data = base64.b64decode(frog_icons.PNG[state])
            w, h = struct.unpack(">II", data[16:24])
            self.assertEqual(w * bh, h * bw, state)  # the button's shape: no stretching
            self.assertEqual(w % bw, 0, state)       # whole screen pixels per icon pixel


class HotkeyWarningTests(unittest.TestCase):
    def test_wrong_hotkey_warns_once(self):
        import contextlib
        import io
        from types import SimpleNamespace as NS
        from tdmcp_core.launcher import bridge, ui

        hotkey_par = NS(eval=lambda: "n")
        env = NS(root=NS(par=NS(Hotkey=hotkey_par)), ui=NS(status=""), config={})
        info = NS(key="a", character="a", ctrl=False, cmd=False, alt=False, shift=False)
        saved = ui.ensure, ui.keys_file
        ui.ensure, ui.keys_file = (lambda *a: NS(isOpen=False)), (lambda env: "")
        try:
            state, out = {}, io.StringIO()
            with contextlib.redirect_stdout(out):
                for _ in range(5):
                    bridge.handle_key(env, info, state)
            self.assertEqual(out.getvalue().count("launcher hotkey"), 1)
            hotkey_par.eval = lambda: "alt+space"  # fixed: the next wrong value warns again
            bridge.handle_key(env, info, state)
            self.assertNotIn("hotkey_warning", state)
        finally:
            ui.ensure, ui.keys_file = saved

    def test_td_shortcut_warns_once_and_still_opens(self):
        import contextlib
        import io
        from types import SimpleNamespace as NS
        from tdmcp_core.launcher import bridge, hotkey as hk, ui

        hotkey_par = NS(eval=lambda: "alt+k")
        env = NS(root=NS(par=NS(Hotkey=hotkey_par)), ui=NS(status=""), config={})
        info = NS(key="k", character="k", ctrl=False, cmd=False, alt=True, shift=False)
        opened = []
        saved = ui.ensure, ui.keys_file, bridge.open_launcher, hk.conflict
        ui.ensure, ui.keys_file = (lambda *a: NS(isOpen=False)), (lambda env: "")
        bridge.open_launcher = lambda env, state, win=None, mode="root": opened.append(mode)
        hk.conflict = lambda spec, windows=False: saved[3](spec, windows=False)
        try:
            state, out = {}, io.StringIO()
            with contextlib.redirect_stdout(out):
                for _ in range(3):
                    bridge.handle_key(env, info, state)
            self.assertEqual(out.getvalue().count("Key Manager"), 1)
            self.assertEqual(len(opened), 3)
        finally:
            ui.ensure, ui.keys_file, bridge.open_launcher, hk.conflict = saved
