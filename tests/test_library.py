"""Library folder, moving the library, the shared projects journal, Recent Projects rows."""

import json
import os
import shutil
import tempfile
import time
import unittest
from types import SimpleNamespace as NS

from fake_td import make_world  # noqa: F401  (puts src on sys.path)

from tdmcp_core.launcher import library, td_context

from test_launcher import Base


class Par:
    def __init__(self, val=""):
        self.val = val

    def eval(self):
        return self.val


def tmp(test):
    folder = tempfile.mkdtemp()
    test.addCleanup(shutil.rmtree, folder, True)
    return folder


class FolderTests(unittest.TestCase):
    def test_resolve(self):
        self.assertEqual(library.resolve("", "/repo"), os.path.join("/repo", "library"))
        self.assertTrue(library.resolve("", "").endswith(os.path.join("Documents", "tdmcp", "library")))
        self.assertEqual(library.resolve("~/Drive/lib"), os.path.join(os.path.expanduser("~"), "Drive", "lib"))

    def test_folder_of_component(self):
        root = tmp(self)
        os.makedirs(os.path.join(root, "src", "tdmcp_core"))
        comp = NS(par=NS(Repo=Par(root), Libraryfolder=Par("")))
        self.assertEqual(library.folder_of(comp), os.path.join(root, "library"))   # development
        comp.par.Repo.val = "/cache/abc"                                              # a release
        self.assertTrue(library.folder_of(comp).endswith(os.path.join("tdmcp", "library")))
        comp.par.Libraryfolder.val = os.path.join(root, "shared")
        self.assertEqual(library.folder_of(comp), os.path.join(root, "shared"))


class CopyTests(unittest.TestCase):
    def write(self, path, data):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as fh:
            fh.write(data)

    def test_copy_keeps_whats_there(self):
        root = tmp(self)
        old, new = os.path.join(root, "old"), os.path.join(root, "new")
        self.write(os.path.join(old, "rig.tox"), "rig")
        self.write(os.path.join(old, "kit.tox"), "kit")
        self.write(os.path.join(old, "assets", "clip.mov"), "movie")
        self.write(os.path.join(old, "assets", "sub", "a.glsl"), "shader")
        self.write(os.path.join(old, ".trash", "gone.tox"), "x")
        self.write(os.path.join(old, "notes.txt"), "x")
        self.write(os.path.join(new, "kit.tox"), "another kit")
        self.write(os.path.join(new, "assets", "clip.mov"), "movie")
        library.write(os.path.join(old, library.JOURNAL), [{"path": "/p/a.toe", "machine": "mac", "build": "1", "time": 5}])
        tox, files, conflicts = library.copy_library(old, new)
        self.assertEqual((tox, files), (1, 1))
        self.assertEqual(conflicts, ["kit.tox"])
        self.assertFalse(os.path.exists(os.path.join(new, ".trash")))
        self.assertFalse(os.path.exists(os.path.join(new, "notes.txt")))
        self.assertTrue(os.path.isfile(os.path.join(new, "assets", "sub", "a.glsl")))
        self.assertEqual([r["path"] for r in library.read(os.path.join(new, library.JOURNAL))], ["/p/a.toe"])


class JournalTests(unittest.TestCase):
    def test_remember_writes_rarely(self):
        journal = os.path.join(tmp(self), "lib", library.JOURNAL)
        self.assertTrue(library.remember(journal, "/p/show.toe", "2025.32820", "mac", now=1000))
        self.assertFalse(library.remember(journal, "/p/show.toe", "2025.32820", "mac", now=1100))
        self.assertTrue(library.remember(journal, "/p/show.toe", "2025.32820", "mac", now=1000 + library.REFRESH_SECONDS))
        self.assertTrue(library.remember(journal, "/p/show.toe", "2025.33230", "mac", now=1400))  # other build
        self.assertTrue(library.remember(journal, "/p/show.toe", "2025.32820", "pc", now=1500))   # other computer
        self.assertFalse(library.remember(journal, "/p/patch.tox", "1", "mac"))
        rows = library.read(journal)
        self.assertEqual([(r["machine"], r["build"]) for r in rows], [("pc", "2025.32820"), ("mac", "2025.33230")])

    def test_migrate_old_journal(self):
        root = tmp(self)
        old = os.path.join(root, "recent.json")
        with open(old, "w") as fh:
            json.dump(["/p/one.toe", "/p/two.toe"], fh)
        journal = os.path.join(root, "lib", library.JOURNAL)
        self.assertTrue(library.migrate(old, journal, "mac"))
        self.assertFalse(library.migrate(old, journal, "mac"))  # once
        self.assertEqual([(r["path"], r["machine"]) for r in library.read(journal)],
                         [("/p/one.toe", "mac"), ("/p/two.toe", "mac")])

    def test_detail(self):
        stamp = time.mktime((2026, 10, 8, 11, 50, 0, 0, 0, -1))
        self.assertEqual(library.detail({"time": stamp, "machine": "gri-is-MacBook-Pro", "build": "2025.32820"}),
                         "08.10 11:50 · gri-is-MacBoo… · 2025.32820")
        self.assertEqual(library.detail({"time": 0, "machine": "", "build": ""}), "")


class SettingTests(unittest.TestCase):
    def test_set_library_offers_the_move_then_copies(self):
        root = tmp(self)
        old, new = os.path.join(root, "old"), os.path.join(root, "new")
        os.makedirs(old)
        open(os.path.join(old, "rig.tox"), "w").close()
        comp = NS(par=NS(Repo=Par(""), Libraryfolder=Par(old)), path="/project1/tdmcp")
        ctx = td_context.TDContext.__new__(td_context.TDContext)
        ctx.comp, ctx.env = comp, NS(config={})
        td_context.PENDING.clear()
        message = ctx.change_setting("Libraryfolder", new)
        self.assertIn("the old one has 1 .tox", message)
        self.assertTrue(ctx.library_pending())
        message = ctx.change_setting("Libraryfolder", "")
        self.assertTrue(message.startswith("copied 1 .tox and 0 asset file(s)"), message)
        self.assertTrue(os.path.isfile(os.path.join(new, "rig.tox")))
        self.assertFalse(ctx.library_pending())
        self.assertEqual(ctx.change_setting("Libraryfolder", new), "library: %s" % td_context.short_path(new))


class RecentRowTests(Base):
    def test_rows(self):
        self.ctx.recent = lambda: [
            {"path": "/p/show.toe", "exists": True, "moved": None, "detail": "08.10 11:50 · mac · 2025.32820"},
            {"path": "/p/old.toe", "exists": True, "moved": None},
            {"path": "D:/pc/live.toe", "exists": False, "moved": "/Users/me/live.toe", "other": True,
             "machine": "pc", "detail": "07.10 20:00 · pc · 2025.33230"},
            {"path": "D:/pc/gone.toe", "exists": False, "moved": None, "other": True, "machine": "pc", "detail": ""},
        ]
        self.ctx.open_project = lambda path: self.ctx.calls.append(("open", path))
        self.go("recent")
        rows = [r[:2] for r in self.l.view()["rows"] if r[0]]
        self.assertEqual(rows, [("show.toe", "08.10 11:50 · mac · 2025.32820"), ("old.toe", "/p"),
                                ("live.toe · other computer", "07.10 20:00 · pc · found here"),
                                ("gone.toe · other computer", "not here")])
        self.l.index = 2
        self.assertTrue(self.l.key("enter"))
        self.assertEqual(self.ctx.calls[-1], ("open", "/Users/me/live.toe"))
        self.l.open()
        self.go("recent")
        self.l.index = 3
        self.assertFalse(self.l.key("enter"))
        self.assertIn("it was on pc", self.l.view()["footer"])


class LibraryFolderRowTests(Base):
    def test_enter_with_nothing_typed_opens_the_dialog(self):
        self.ctx.settings = lambda: [("Libraryfolder", "Library folder", "~/Documents/tdmcp/library")]
        self.ctx.library_pending = lambda: False
        self.ctx.choose_library = lambda: self.ctx.calls.append(("dialog",))
        self.go("settings")
        self.l.index = 1
        self.assertTrue(self.l.key("enter"))  # closes, so the dialog is in front
        self.assertEqual(self.ctx.calls[-1], ("dialog",))


if __name__ == "__main__":
    unittest.main()
