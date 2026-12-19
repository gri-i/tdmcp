"""GitHub Releases updater: version check, zipball and .tox download, /ui and embedded updates, Settings."""

import io
import json
import os
import shutil
import sys
import tempfile
import unittest
import urllib.error
import zipfile
from types import SimpleNamespace as NS

from fake_td import make_world

from tdmcp_core import VERSION, install, updater
from tdmcp_core.launcher.td_context import PENDING, TDContext


class BytesResp:
    def __init__(self, data):
        self.data = data

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def read(self):
        return self.data


def make_zipball(version="1.4.0"):
    buf = io.BytesIO()
    prefix = "gri-i-tdmcp-abc1234/"
    files = {
        "bootstrap.py": "# bootstrap %s\n" % version,
        "src/tdmcp_core/__init__.py": 'VERSION = "%s"\n' % version,
        "src/tdmcp_core/__pycache__/junk.pyc": "ignored",
        "td/callbacks.py": "# callbacks %s\n" % version,
        "td/keys.py": "# keys\n",
        "td/parexec.py": "# parexec\n",
        "td/ticker.py": "# ticker\n",
        "agent/instructions.md": "# instructions\n",
        "skills/td-generative/SKILL.md": "# skill\n",
        "README.md": "ignored outside CODE_PARTS",
    }
    with zipfile.ZipFile(buf, "w") as zf:
        for rel, text in files.items():
            zf.writestr(prefix + rel, text)
    return buf.getvalue()


class VersionAndCheckTests(unittest.TestCase):
    def setUp(self):
        self.saved_state = dict(updater.STATE)
        updater.STATE.clear()

    def tearDown(self):
        updater.STATE.clear()
        updater.STATE.update(self.saved_state)

    def test_parse_and_compare(self):
        self.assertEqual(updater.parse_version("v1.3.2"), (1, 3, 2))
        self.assertEqual(updater.parse_version("1.10.0"), (1, 10, 0))
        self.assertTrue(updater.is_newer("1.3.2", "1.3.1"))
        self.assertTrue(updater.is_newer("v1.10.0", "1.3.1"))
        self.assertFalse(updater.is_newer("1.3.1", "1.3.1"))
        self.assertFalse(updater.is_newer("1.2.9", "1.3.1"))

    def test_check_parses_release_and_caches(self):
        payload = {
            "tag_name": "v9.9.0",
            "html_url": "https://github.com/gri-i/tdmcp/releases/tag/v9.9.0",
            "zipball_url": "https://api.github.com/repos/gri-i/tdmcp/zipball/v9.9.0",
            "assets": [
                {"name": "tdmcp-9.9.0.tox", "browser_download_url": "https://example/tdmcp-9.9.0.tox"},
                {"name": "tdmcp.tox", "browser_download_url": "https://example/tdmcp.tox"},
            ],
        }
        opener = lambda url, headers=None, timeout=10: BytesResp(json.dumps(payload).encode())
        info = updater.check(opener=opener)
        self.assertEqual(info["version"], "9.9.0")
        self.assertTrue(info["newer"])
        self.assertEqual(info["tox_asset"], ("tdmcp.tox", "https://example/tdmcp.tox"))
        self.assertEqual(updater.cached_latest(), info)

    def test_check_404_raises_update_error(self):
        def opener(url, headers=None, timeout=10):
            raise urllib.error.HTTPError(url, 404, "Not Found", {}, None)

        with self.assertRaises(updater.UpdateError) as ctx:
            updater.check(opener=opener)
        self.assertIn("no published GitHub release", str(ctx.exception))


class FetchAndApplyTests(unittest.TestCase):
    def setUp(self):
        self.home = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.home, True)

    def test_fetch_from_zipball(self):
        raw = make_zipball("9.9.0")
        release = {"version": "9.9.0", "zipball_url": "https://example/zip", "tox_asset": None, "newer": True}
        folder = updater.fetch_code(release, where=self.home, opener=lambda url, **kw: BytesResp(raw))
        self.assertEqual(folder, os.path.join(self.home, "app", "9.9.0"))
        self.assertTrue(os.path.isfile(os.path.join(folder, "src", "tdmcp_core", "__init__.py")))
        self.assertFalse(os.path.exists(os.path.join(folder, "README.md")))
        self.assertFalse(os.path.exists(os.path.join(folder, "src", "tdmcp_core", "__pycache__")))

    def test_fetch_falls_back_to_tox_asset(self):
        def opener(url, **kw):
            if "zip" in url:
                raise RuntimeError("zip failed")
            return BytesResp(b"FAKE_TOX")

        def fake_unpack(tox_path, version, where=None):
            self.assertTrue(os.path.isfile(tox_path))
            return updater._write_code_map(
                [("src/tdmcp_core/__init__.py", 'VERSION = "%s"\n' % version), ("bootstrap.py", "# b\n")],
                version, where=where,
            )

        release = {
            "version": "9.9.1",
            "zipball_url": "https://example/zip",
            "tox_asset": ("tdmcp.tox", "https://example/tdmcp.tox"),
            "newer": True,
        }
        folder = updater.fetch_code(release, where=self.home, opener=opener, tox_unpacker=fake_unpack)
        self.assertTrue(os.path.isfile(os.path.join(folder, "src", "tdmcp_core", "__init__.py")))

    def test_apply_release_dev_repo_refused(self):
        repo = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, repo, True)
        open(os.path.join(repo, "bootstrap.py"), "w").close()
        comp = NS(path="/project1/tdmcp", par=NS(Repo=NS(eval=lambda: repo)))
        msg = updater.apply_release(comp, {"version": "9.9.0", "newer": True}, repo=repo, where=self.home)
        self.assertIn("dev install", msg)

    def test_apply_release_updates_app_level_install(self):
        raw = make_zipball("9.9.0")
        release = {"version": "9.9.0", "zipball_url": "https://example/zip", "tox_asset": None, "newer": True}
        comp = NS(path="/ui/tdmcp", par=NS(Repo=NS(eval=lambda: os.path.join(self.home, "app", VERSION))))
        rebuilt = []
        saved_td = sys.modules.get("td")
        sys.modules["td"] = NS(app=NS(build="32460"))
        try:
            msg = updater.apply_release(
                comp, release, repo="", where=self.home,
                opener=lambda url, **kw: BytesResp(raw),
                run=lambda fn: fn(),
                build=lambda code: rebuilt.append(code),
            )
        finally:
            if saved_td is None:
                sys.modules.pop("td", None)
            else:
                sys.modules["td"] = saved_td
        self.assertIn("updated tdmcp to 9.9.0", msg)
        self.assertEqual(rebuilt, [os.path.join(self.home, "app", "9.9.0")])
        self.assertEqual(install.entry("32460", where=self.home)["version"], "9.9.0")

    def test_settings_two_enter_update_flow(self):
        env = make_world()
        comp = env.root
        comp.par = NS(
            Active=NS(eval=lambda: True),
            Port=NS(eval=lambda: 40500),
            Localonly=NS(eval=lambda: True),
            Execpython=NS(eval=lambda: True),
            Repo=NS(eval=lambda: ""),
        )
        ctx = TDContext(env)
        saved_check = updater.check
        saved_apply = updater.apply_release
        PENDING.pop("update", None)
        updater.check = lambda **kw: {"version": "9.9.0", "newer": True, "zipball_url": "u", "tox_asset": None}
        updater.apply_release = lambda c, rel, repo=None: "updated to %s" % rel["version"]
        try:
            self.assertIn("Update", [r[0] for r in ctx.settings()])
            first = ctx.change_setting("Update", "")
            self.assertIn("9.9.0 available", first)
            self.assertIn("Enter again", first)
            second = ctx.change_setting("Update", "")
            self.assertEqual(second, "updated to 9.9.0")
        finally:
            PENDING.pop("update", None)
            updater.check = saved_check
            updater.apply_release = saved_apply


if __name__ == "__main__":
    unittest.main()
