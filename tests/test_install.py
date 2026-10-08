"""Installing tdmcp into TouchDesigner: install file, code copy, loader text, settings, project copies."""

import os
import shutil
import tempfile
import unittest
from types import SimpleNamespace as NS

from fake_td import make_world  # noqa: F401  (puts src on sys.path)

from tdmcp_core import boot, install, settings


def tmp(test):
    folder = tempfile.mkdtemp()
    test.addCleanup(shutil.rmtree, folder, True)
    return folder


class InstallFileTests(unittest.TestCase):
    def test_entries_per_build(self):
        home = tmp(self)
        self.assertIsNone(install.entry("2025.32820", home))
        install.remember("2025.32820", "/code/a", "1.4.0", True, home)
        install.remember("2025.33230", "/code/b", "1.4.0", False, home)
        self.assertEqual(install.entry("2025.32820", home), {"code": "/code/a", "version": "1.4.0", "dev": True})
        self.assertTrue(install.forget("2025.32820", home))
        self.assertFalse(install.forget("2025.32820", home))
        self.assertEqual(list(install.read(home)["builds"]), ["2025.33230"])

    def test_copy_code(self):
        home, repo = tmp(self), tmp(self)
        for rel in ("src/tdmcp_core/__init__.py", "src/tdmcp_core/__pycache__/x.pyc", "td/callbacks.py",
                    "agent/instructions.md", "bootstrap.py", "tests/test_x.py", "release/tdmcp.tox"):
            path = os.path.join(repo, *rel.split("/"))
            os.makedirs(os.path.dirname(path), exist_ok=True)
            open(path, "w").close()
        code = install.copy_code(repo, "1.4.0", home)
        self.assertEqual(code, os.path.join(home, "app", "1.4.0"))
        self.assertEqual(sorted(os.listdir(code)), ["agent", "bootstrap.py", "src", "td"])
        self.assertFalse(os.path.exists(os.path.join(code, "src", "tdmcp_core", "__pycache__")))
        with self.assertRaises(FileNotFoundError):
            install.copy_code(tmp(self), "1.4.1", home)

    def test_dev_repo_or_installed_copy(self):
        home, repo = tmp(self), tmp(self)
        open(os.path.join(repo, "bootstrap.py"), "w").close()
        self.assertTrue(install.is_dev_repo(repo, home))
        inside = os.path.join(home, "cache", "abc")
        os.makedirs(inside)
        open(os.path.join(inside, "bootstrap.py"), "w").close()
        self.assertFalse(install.is_dev_repo(inside, home))
        self.assertFalse(install.is_dev_repo("", home))

    def test_ui_tox_and_backup(self):
        app = tmp(self)
        mac = os.path.join(app, "Contents", "Resources", "tfs", "Config", "System", "ui.tox")
        os.makedirs(os.path.dirname(mac))
        with open(mac, "w") as fh:
            fh.write("original")
        self.assertEqual(install.ui_tox(app), mac)
        backup = install.keep_original(mac)
        with open(mac, "w") as fh:
            fh.write("with loader")
        install.keep_original(mac)  # not again: the first copy is the original
        with open(backup) as fh:
            self.assertEqual(fh.read(), "original")

    def test_loader_text_compiles(self):
        compile(install.LOADER_TEXT, "loader", "exec")
        self.assertIn("boot.start(code, me.parent().parent())", install.LOADER_TEXT)


class Par:
    def __init__(self, name, val):
        self.name, self.val = name, val

    def eval(self):
        return self.val


class SettingsTests(unittest.TestCase):
    def comp(self, **values):
        pars = [Par(n, v) for n, v in values.items()]
        return NS(customPars=pars, par=NS(**{p.name: p for p in pars}))

    def test_save_and_apply(self):
        home = tmp(self)
        comp = self.comp(Active=True, Port=40600, Hotkeycreate="alt+shift+c", Version="1.4.0", Requests=12,
                         Listenport=0)
        settings.save(comp, home)
        self.assertEqual(settings.load(home), {"Active": True, "Port": 40600, "Hotkeycreate": "alt+shift+c"})
        other = self.comp(Active=True, Port=40500, Libraryfolder="")
        self.assertEqual(sorted(settings.apply(other, home)), ["Active", "Port"])  # Hotkeycreate: not yet made
        self.assertEqual(other.par.Port.val, 40600)

    def test_watch_matches_bootstrap(self):
        with open(os.path.join(os.path.dirname(__file__), "..", "bootstrap.py"), encoding="utf-8") as fh:
            self.assertIn('WATCH = "%s"' % settings.WATCH, fh.read())


class FakeComp:
    def __init__(self, path, children=(), version=True, server=True):
        self.path, self.isCOMP = path, True
        self._children = list(children)
        self.par = NS(Active=Par("Active", True)) if version else NS()
        if version:
            self.par.Version = Par("Version", "1.3.0")
        self.dats = {name: NS(par=NS(active=Par("active", True))) for name in ("keys", "ticker")}
        if server:
            self.dats["webserver"] = NS()
            self.dats["callbacks"] = NS()
        self.stored = {}

    def op(self, name):
        if name.startswith("/"):
            return ROOT.get(name)
        return self.dats.get(name)

    def findChildren(self, maxDepth=1):
        return list(self._children)


ROOT = {}


class ProjectCopyTests(unittest.TestCase):
    def test_quiet_project_copies(self):
        dev = FakeComp("/project1/tdmcp")
        plain = FakeComp("/project1/geo1", version=False)
        lookalike = FakeComp("/project1/thing", server=False)
        project1 = FakeComp("/project1", [dev, plain, lookalike], version=False)
        root = NS(op=lambda name: {"project1": project1}.get(name))
        installed = FakeComp("/ui/tdmcp")
        self.assertEqual(boot.quiet_project_copies(root, installed), ["/project1/tdmcp"])
        self.assertFalse(dev.par.Active.val)
        self.assertFalse(dev.dats["keys"].par.active.val)
        self.assertEqual(boot.quiet_project_copies(root, installed), [])  # already off

    def test_project_store(self):
        project1 = FakeComp("/project1", version=False)
        ROOT["/project1"] = project1
        self.addCleanup(ROOT.clear)
        saved_comp = FakeComp("/project1/tdmcp")
        installed = FakeComp("/ui/tdmcp")
        self.assertIs(boot.project_store(saved_comp), saved_comp)
        self.assertIs(boot.project_store(installed), project1)


if __name__ == "__main__":
    unittest.main()


class ElevatedTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def test_script_quotes_paths(self):
        text = install.elevated_script([("copy", r"C:\Users\me\.tdmcp\staging\ui.tox", r"C:\Program Files\D's\ui.tox"),
                                        ("delete", r"C:\x\ui.tox.tdmcp-original")])
        self.assertIn(r"Copy-Item -LiteralPath 'C:\Users\me\.tdmcp\staging\ui.tox' -Destination 'C:\Program Files\D''s\ui.tox' -Force", text)
        self.assertIn(r"Remove-Item -LiteralPath 'C:\x\ui.tox.tdmcp-original' -Force", text)

    def test_refused_steps_go_elevated_once(self):
        src = os.path.join(self.tmp, "staged.tox")
        dst = os.path.join(self.tmp, "ui.tox")
        with open(src, "w") as fh:
            fh.write("new")
        calls = []
        real = install._do
        def refuse(step):
            raise PermissionError("Program Files")
        def runner(cmd):
            calls.append(cmd)
            shutil.copy2(src, dst)  # what the elevated PowerShell does
        install._do = refuse
        saved_home = install.home
        install.home = lambda: self.tmp
        try:
            self.assertEqual(install.apply([("copy", src, dst)], nt=True, runner=runner), "elevated")
            self.assertEqual(len(calls), 1)
            self.assertIn("RunAs", calls[0][-1])
            with self.assertRaises(PermissionError):  # declined: nothing changed
                install.apply([("copy", src, dst + "2")], nt=True, runner=lambda cmd: None)
            with self.assertRaises(PermissionError):  # macOS: no elevation
                install.apply([("copy", src, dst)], nt=False)
        finally:
            install._do = real
            install.home = saved_home

    def test_direct(self):
        src = os.path.join(self.tmp, "a")
        with open(src, "w") as fh:
            fh.write("x")
        self.assertEqual(install.apply([("copy", src, src + "b"), ("delete", src)], nt=True), "direct")
        self.assertFalse(os.path.exists(src))
