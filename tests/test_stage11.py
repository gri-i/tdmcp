"""Stage 11: search everything from the root page, row actions, library files, reload, labelled paths."""

import os
import shutil
import sys
import tempfile
import unittest
from types import SimpleNamespace as NS

from fake_td import ParMode, make_world  # noqa: F401  (puts src on sys.path)

from tdmcp_core import instances, maintenance
from tdmcp_core.launcher import assets, ui
from tdmcp_core.launcher.td_context import project_label

from test_launcher import Base as LauncherBase


class Ctx(LauncherBase):
    def setUp(self):
        super().setUp()
        self.ctx.copied = []
        self.ctx.copy_text = lambda text: self.ctx.copied.append(text) or "copied %s" % text
        self.ctx.open_params = lambda operator: self.ctx.calls.append(("params", operator.path))
        self.ctx.reveal = lambda path: "showing %s" % os.path.basename(path)


class GlobalSearchTests(Ctx):
    def test_types_operators_library_in_one_list(self):
        self.type("noi")
        rows = {r[0]: r[1] for r in self.l.view()["rows"] if r[0]}
        self.assertEqual(rows["noiseTOP"], "Create OP · TOP")
        self.assertEqual(rows["/project1/noise1"], "operator · noiseTOP")
        self.l.index = self.labels().index("/project1/noise1")
        self.assertTrue(self.l.key("enter"))
        self.assertEqual(self.ctx.calls[-1], ("navigate", "/project1/noise1"))

    def test_tools_come_first_and_library_is_found(self):
        self.type("fe tr")
        self.assertEqual(self.l.view()["rows"][0][:2], ("feedback_trails", "Local · tox"))
        self.assertTrue(self.l.key("enter"))
        self.assertEqual(self.ctx.calls[-1], ("load", "feedback_trails.tox"))
        self.l.open()
        self.type("cre")
        self.assertEqual(self.labels()[0], "Create OP")

    def test_create_from_the_root(self):
        self.type("a de ou")
        self.assertEqual(self.labels()[0], "audiodeviceoutCHOP")
        self.assertTrue(self.l.key("enter"))
        self.assertEqual(self.ctx.calls[-1], ("create", "audiodeviceoutCHOP"))


class ActionTests(Ctx):
    def test_operator_actions_and_back(self):
        self.go("search op")
        self.type("blur")
        self.l.key("tab")
        self.assertEqual(self.l.mode, "actions")
        self.assertEqual(self.l.view()["title"], "Actions · blur2")
        self.assertEqual(self.labels(), ["Go to", "Copy path", "Open parameters"])
        self.l.key("down")
        self.assertFalse(self.l.key("enter"))
        self.assertEqual(self.ctx.copied, ["/project1/fx/blur2"])
        self.assertEqual(self.l.mode, "search_op")       # back where Tab was pressed
        self.assertEqual(self.l.query, "blur")
        self.assertEqual(self.l.view()["footer"], "copied /project1/fx/blur2")
        self.l.key("tab")
        self.l.key("tab")                                # Tab again: back
        self.assertEqual(self.l.mode, "search_op")
        self.l.key("tab")
        self.l.key("down")
        self.l.key("down")
        self.assertTrue(self.l.key("enter"))
        self.assertEqual(self.ctx.calls[-1], ("params", "/project1/fx/blur2"))

    def test_library_delete_needs_two_enters(self):
        self.go("local")
        self.l.key("tab")
        self.assertEqual(self.labels(), ["Insert", "Show in Finder / Explorer", "Delete"])
        self.l.key("down")
        self.assertFalse(self.l.key("enter"))
        self.assertEqual(self.l.view()["footer"], "showing audio_rig.tox")
        self.l.key("tab")
        self.l.key("down")
        self.l.key("down")
        self.l.key("enter")
        self.assertIn("press Enter again", self.l.view()["footer"])
        self.assertEqual(len(os.listdir(self.lib)), 3)
        self.l.key("enter")
        self.assertEqual(len(os.listdir(self.lib)), 2)
        self.assertEqual(self.l.mode, "local")

    def test_type_actions(self):
        self.go("cre")
        self.type("geo")
        self.l.key("tab")
        self.assertEqual(self.labels(), ["Create", "Save the selected operator as its default"])
        self.l.key("down")
        self.l.key("enter")  # the selection (fx) is a baseCOMP, not a geometryCOMP
        self.assertEqual(self.l.view()["footer"], "select a geometryCOMP set up the way you like first")
        geo = type(self.ctx.ops[0])("/project1/geo1", "geometryCOMP")
        self.ctx.selected = lambda: geo
        self.l.key("tab")
        self.l.key("down")
        self.l.key("enter")
        self.assertEqual(self.ctx.saved, {"geometryCOMP": "/project1/geo1"})
        self.l.key("tab")
        self.assertIn("Forget its default", self.labels())

    def test_nothing_to_do(self):
        self.l.key("tab")  # root tool rows have no actions
        self.assertEqual(self.l.mode, "root")
        self.assertEqual(self.l.view()["footer"], "nothing to do with this row")


class ClickTests(Ctx):
    def test_row_at(self):
        self.assertIsNone(ui.row_at(0.999))   # the query line
        self.assertIsNone(ui.row_at(0.01))    # the footer
        first = (ui.HEIGHT - ui.QUERY_H - 2 - ui.ROW_H / 2) / ui.HEIGHT
        self.assertEqual(ui.row_at(first), 0)
        self.assertEqual(ui.row_at(first - ui.ROW_H / ui.HEIGHT), 1)

    def test_click_selects_and_right_click_lists_actions(self):
        self.go("local")
        self.assertTrue(self.l.select_visible(2))
        self.assertEqual(self.l.current.label, "glitch_kit")
        self.assertFalse(self.l.select_visible(5))  # an empty row
        self.l.open_actions()
        self.assertEqual(self.l.mode, "actions")


class FakePar:
    def __init__(self, name, val, style="File", mode=ParMode.CONSTANT):
        self.name, self.val, self.style, self.mode = name, val, style, mode
        self.page = NS(name="Page")


class FakeNode:
    def __init__(self, path, pars, children=()):
        self.path, self._pars, self._children = path, pars, list(children)

    def pars(self):
        return self._pars

    def findChildren(self):
        found = []
        for child in self._children:
            found.append(child)
            found.extend(child.findChildren())
        return found


class AssetTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.lib = os.path.join(self.tmp, "library", "assets")
        os.makedirs(os.path.join(self.tmp, "media"))
        self.clip = self.write("media/clip.mov", b"movie")

    def write(self, rel, data):
        path = os.path.join(self.tmp, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as fh:
            fh.write(data)
        return path

    def test_collect_copies_once_and_points_there(self):
        other = self.write("other/clip.mov", b"another movie")
        a, b = FakePar("file", self.clip), FakePar("file", self.clip)
        c = FakePar("file", other)
        expr = FakePar("file", "x.mov", mode=ParMode.EXPRESSION)
        missing = FakePar("file", "/nope/gone.mov")
        out = FakePar("file", "/tmp/out.mov", style="FileSave")
        comp = FakeNode("/project1/rig", [], [FakeNode("/project1/rig/m1", [a]), FakeNode("/project1/rig/m2", [b, c]),
                                              FakeNode("/project1/rig/m3", [expr, missing, out])])
        copied, skipped = assets.collect(comp, self.lib)
        self.assertEqual(sorted(os.listdir(self.lib)), sorted(["clip.mov", [n for n in os.listdir(self.lib)
                                                                            if n != "clip.mov"][0]]))
        self.assertEqual(len(os.listdir(self.lib)), 2)  # one copy of clip.mov, the other renamed with a hash
        self.assertEqual(a.val, b.val)
        self.assertTrue(a.val.endswith("/library/assets/clip.mov"))
        self.assertNotEqual(c.val, a.val)
        self.assertEqual(len(copied), 3)
        self.assertEqual([why.split(":")[0] for _p, _n, why in skipped], ["an expression decides the file", "not found"])
        self.assertEqual(out.val, "/tmp/out.mov")
        again, _ = assets.collect(comp, self.lib)  # already in the library: nothing to do
        self.assertEqual(again, [])

    def test_relink_to_this_machine(self):
        os.makedirs(self.lib)
        shutil.copy(self.clip, os.path.join(self.lib, "clip.mov"))
        par = FakePar("file", "/Users/someone/Drive/library/assets/clip.mov")
        comp = FakeNode("/project1/rig", [par])
        self.assertEqual(assets.relink(comp, self.lib), [("/project1/rig", "file")])
        self.assertEqual(par.val, os.path.join(self.lib, "clip.mov").replace(os.sep, "/"))


class ReloadTests(unittest.TestCase):
    def test_scripts_follow_the_current_folder_or_get_its_text(self):
        repo = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, repo, True)
        os.makedirs(os.path.join(repo, "td"))
        for name in ("callbacks.py", "keys.py", "ticker.py"):
            with open(os.path.join(repo, "td", name), "w") as fh:
                fh.write("# new %s\n" % name)
        synced = NS(name="callbacks", par=NS(syncfile=NS(eval=lambda: True), file=NS(eval=lambda: "/old/td/callbacks.py")),
                    text="old")
        embedded = NS(name="keys_callbacks", par=NS(syncfile=NS(eval=lambda: False), file=NS(eval=lambda: "")),
                      text="old keys")
        comp = NS(op=lambda name: {"callbacks": synced, "keys_callbacks": embedded}.get(name))
        env = NS(root=comp, config={"repo": repo})
        bridge = sys.__dict__.setdefault("_tdmcp_bridge", {})
        saved = dict(bridge)
        try:
            message = maintenance.reload(env, run=lambda job: job())
        finally:
            bridge.clear()
            bridge.update(saved)
        self.assertIn("callbacks, keys_callbacks", message)
        self.assertEqual(synced.par.file, os.path.join(repo, "td", "callbacks.py"))
        self.assertEqual(embedded.text, "# new keys.py\n")


class LabelTests(unittest.TestCase):
    def test_label_only_with_several_tds(self):
        env = NS(project=NS(name="NewProject.1.toe"))
        saved = dict(instances.STATE)
        try:
            instances.STATE["others"], instances.STATE["me"] = [], {"port": 40500, "instance": instances.INSTANCE_ID}
            self.assertEqual(project_label(env), "")
            instances.STATE["others"] = [{"port": 40501, "instance": "x"}]
            self.assertEqual(project_label(env), "NewProject.1:")
        finally:
            instances.STATE.clear()
            instances.STATE.update(saved)


if __name__ == "__main__":
    unittest.main()
