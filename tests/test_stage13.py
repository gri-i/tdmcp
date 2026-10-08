"""Stage 13: Locations, Recent Projects, Palette."""

import os
import shutil
import tempfile
import unittest
from types import SimpleNamespace as NS

from fake_td import make_world  # noqa: F401  (puts src on sys.path)

from tdmcp_core.launcher import places

from test_launcher import Base as LauncherBase


def top(name, optype, x=0):
    return NS(name=name, OPType=optype, family="TOP", nodeX=x, nodeY=0, path="/project1/" + name)


class PlacesTests(unittest.TestCase):
    def test_output_top(self):
        self.assertIsNone(places.output_top(NS(children=[])))
        chain = [top("noise1", "noiseTOP", 0), top("level1", "levelTOP", 200), top("null3", "nullTOP", 400)]
        self.assertEqual(places.output_top(NS(children=chain)).name, "null3")  # the right end
        chain.append(top("final", "nullTOP", 100))
        self.assertEqual(places.output_top(NS(children=chain)).name, "final")
        chain.append(top("out1", "outTOP", -100))
        self.assertEqual(places.output_top(NS(children=chain)).name, "out1")

    def test_locations_replace_by_name(self):
        rows = places.add_location([], "glass", "/project1/glass", 10.0, 20.0, 0.5)
        rows = places.add_location(rows, "glass", "/project1/glass_new", 1.0, 2.0, 1.0)
        self.assertEqual([(r["name"], r["network"]) for r in rows], [("glass", "/project1/glass_new")])
        comp = NS()
        places.save_locations(comp, rows)
        self.assertEqual(places.load_locations(comp)[0]["zoom"], 1.0)

    def test_journal_and_merge(self):
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder, True)
        path = os.path.join(folder, "recent.json")
        self.assertTrue(places.remember("/a/one.toe", path))
        self.assertFalse(places.remember("/a/one.toe", path))   # already on top: no write
        self.assertTrue(places.remember("/a/two.toe", path))
        self.assertFalse(places.remember("/a/not_a_project.tox", path))
        self.assertEqual(places.read_journal(path), ["/a/two.toe", "/a/one.toe"])
        self.assertEqual(places.merged(["/a/three.toe", "/a/one.toe"], ["/a/two.toe", "/a/one.toe"]),
                         ["/a/three.toe", "/a/one.toe", "/a/two.toe"])

    def test_find_moved(self):
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder, True)
        moved = os.path.join(folder, "show.toe")
        open(moved, "w").close()
        found = places.find_moved("/old/place/show.toe", runner=lambda cmd: moved + "\n/x/show.toe.bak\n")
        if os.name != "nt":
            self.assertEqual(found, [moved])

    def test_palette_items(self):
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder, True)
        os.makedirs(os.path.join(folder, "Tools"))
        open(os.path.join(folder, "Tools", "kantanMapper.tox"), "w").close()
        open(os.path.join(folder, "readme.txt"), "w").close()
        self.assertEqual(places.palette_items(folder),
                         [("kantanMapper", "Tools", os.path.join(folder, "Tools", "kantanMapper.tox"))])


class LauncherPlacesTests(LauncherBase):
    def setUp(self):
        super().setUp()
        self.ctx.rows = [{"name": "glass", "network": "/project1/glass", "x": 0, "y": 0, "zoom": 1}]
        self.ctx.locations = lambda: list(self.ctx.rows)
        self.ctx.save_location = lambda name: self.ctx.rows.append(
            {"name": name, "network": "/project1", "x": 0, "y": 0, "zoom": 1}) or "saved %s" % name
        self.ctx.go_location = lambda row: self.ctx.calls.append(("go", row["name"])) or ""
        self.ctx.delete_location = lambda name: self.ctx.rows.clear() or "forgot %s" % name
        self.ctx.preview = lambda row: "/project1/glass/out1"
        self.ctx.recent = lambda: [{"path": "/p/show.toe", "exists": True, "moved": None},
                                   {"path": "/p/old.toe", "exists": False, "moved": "/q/old.toe"},
                                   {"path": "/p/gone.toe", "exists": False, "moved": None}]
        self.ctx.open_project = lambda path: self.ctx.calls.append(("open", path))
        self.ctx.palette = lambda: [("kantanMapper", "Tools", "/pal/kantanMapper.tox"), ("bloom", "ImageFilters", "/pal/bloom.tox")]
        self.ctx.load_palette = lambda path: self.ctx.calls.append(("palette", path))

    def test_locations(self):
        self.go("locations")
        self.assertEqual(self.labels(), ["glass"])
        self.assertEqual(self.l.view()["preview"], "/project1/glass/out1")
        self.type("+stage")
        self.assertEqual(self.labels(), ["save this view as stage"])
        self.assertIsNone(self.l.view()["preview"])
        self.assertFalse(self.l.key("enter"))
        self.assertEqual(self.labels(), ["glass", "stage"])
        self.assertTrue(self.l.key("enter"))
        self.assertEqual(self.ctx.calls[-1], ("go", "glass"))
        self.l.open()
        self.go("locations")
        self.l.key("delete", cmd=True)
        self.l.key("delete", cmd=True)
        self.assertEqual(self.l.view()["footer"], "forgot glass")

    def test_recent(self):
        self.go("recent")
        rows = [(r[0], r[1]) for r in self.l.view()["rows"] if r[0]]
        self.assertEqual(rows, [("show.toe", "/p"), ("old.toe", "moved → /q"), ("gone.toe", "missing")])
        self.l.key("down")
        self.assertTrue(self.l.key("enter"))
        self.assertEqual(self.ctx.calls[-1], ("open", "/q/old.toe"))
        self.l.open()
        self.go("recent")
        self.l.key("down")
        self.l.key("down")
        self.assertFalse(self.l.key("enter"))
        self.assertIn("no file with its name", self.l.view()["footer"])

    def test_palette(self):
        self.go("palette")
        self.type("kan")
        self.assertEqual(self.labels(), ["kantanMapper"])
        self.assertTrue(self.l.key("enter"))
        self.assertEqual(self.ctx.calls[-1], ("palette", "/pal/kantanMapper.tox"))


if __name__ == "__main__":
    unittest.main()
