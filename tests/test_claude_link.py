"""Stage 5: Connect / Disconnect buttons — registering tdmcp with Claude Code."""

import json
import os
import shutil
import tempfile
import unittest

from fake_td import make_world  # noqa: F401  (puts src on sys.path)

from tdmcp_core import claude_link as link


def load(path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def save(path, data):
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=2)


def write_text(path, text):
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)


class FakeCLI:
    """Stands in for `claude mcp add/remove --scope user`, editing the same config file."""

    def __init__(self, config, fail_add=False):
        self.config = config
        self.fail_add = fail_add
        self.calls = []

    def __call__(self, args, **kwargs):
        self.calls.append(args[1:])
        data = load(self.config) if os.path.exists(self.config) else {}
        servers = data.setdefault("mcpServers", {})
        code, out = 0, ""
        if args[2] == "add":
            if self.fail_add:
                code, out = 1, "Error: something went wrong"
            else:
                servers[args[-2]] = {"type": "http", "url": args[-1]}
        elif args[2] == "remove":
            if servers.pop(args[3], None) is None:
                code, out = 1, "No MCP server found"
        save(self.config, data)
        return type("Proc", (), {"returncode": code, "stdout": out, "stderr": ""})()


class LinkTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.config = os.path.join(self.tmp, ".claude.json")
        save(self.config, {"numStartups": 7, "projects": {"/x": {"a": 1}}, "mcpServers": {"other": {"url": "u"}}})

    def data(self):
        return load(self.config)

    def test_connect_through_cli(self):
        cli = FakeCLI(self.config)
        text = link.connect(40500, runner=cli, finder=lambda: "/usr/local/bin/claude", config=self.config)
        self.assertIn("connected: Claude Code has tdmcp at http://localhost:40500/mcp", text)
        self.assertEqual(cli.calls[-1], ["mcp", "add", "--transport", "http", "--scope", "user", "tdmcp",
                                         "http://localhost:40500/mcp"])
        self.assertIn("already connected", link.connect(40500, runner=cli, finder=lambda: "x", config=self.config))
        self.assertEqual(link.describe(40500, self.config), "Claude Code: connected (http://localhost:40500/mcp)")
        self.assertIn("press Connect", link.describe(40501, self.config))
        self.assertIn("disconnected: tdmcp removed", link.disconnect(runner=cli, finder=lambda: "x",
                                                                     config=self.config))
        self.assertEqual(link.describe(40500, self.config), "Claude Code: not connected")

    def test_fallback_edits_only_our_entry(self):
        text = link.connect(40501, finder=lambda: None, config=self.config)
        self.assertIn("by editing ~/.claude.json (claude CLI not found)", text)
        data = self.data()
        self.assertEqual(data["mcpServers"]["tdmcp"], {"type": "http", "url": "http://localhost:40501/mcp"})
        self.assertEqual(data["mcpServers"]["other"], {"url": "u"})
        self.assertEqual((data["numStartups"], data["projects"]), (7, {"/x": {"a": 1}}))
        self.assertTrue(os.path.exists(self.config + ".tdmcp-backup"))
        self.assertIn("by editing", link.disconnect(finder=lambda: None, config=self.config))
        self.assertNotIn("tdmcp", self.data()["mcpServers"])
        self.assertIn("not connected", link.disconnect(finder=lambda: None, config=self.config))

    def test_failed_cli_falls_back(self):
        cli = FakeCLI(self.config, fail_add=True)
        text = link.connect(40500, runner=cli, finder=lambda: "claude", config=self.config)
        self.assertIn("claude mcp add failed (Error: something went wrong)", text)
        self.assertEqual(link.registered(self.config), "http://localhost:40500/mcp")

    @unittest.skipIf(os.name == "nt", "the folders searched outside PATH are macOS ones")
    def test_cli_is_found_outside_tds_path(self):
        bindir = os.path.join(self.tmp, "bin")
        os.makedirs(bindir)
        exe = os.path.join(bindir, "claude")
        write_text(exe, "#!/bin/sh\n")
        os.chmod(exe, 0o755)
        saved = link.POSIX_DIRS, os.environ.get("PATH")
        try:
            os.environ["PATH"] = "/usr/bin:/bin"
            link.POSIX_DIRS = (bindir,)
            self.assertEqual(link.find_claude(), exe)
        finally:
            link.POSIX_DIRS, os.environ["PATH"] = saved[0], saved[1]

    def test_connect_installs_the_skill_once(self):
        repo = os.path.join(self.tmp, "repo")
        os.makedirs(os.path.join(repo, "skills", "td-generative"))
        write_text(os.path.join(repo, "skills", "td-generative", "SKILL.md"), "---\nname: td-generative\n---\n")
        home = os.path.join(self.tmp, "home")
        text = link.connect(40500, finder=lambda: None, config=self.config, repo=repo, home=home)
        self.assertIn("skill td-generative installed", text)
        self.assertTrue(os.path.isfile(os.path.join(home, ".claude", "skills", "td-generative", "SKILL.md")))
        text = link.connect(40500, finder=lambda: None, config=self.config, repo=repo, home=home)
        self.assertEqual(text, "already connected: Claude Code has tdmcp at http://localhost:40500/mcp")

    def test_broken_config_is_left_alone(self):
        write_text(self.config, "[1, 2]")
        with self.assertRaises(ValueError):
            link.connect(40500, finder=lambda: None, config=self.config)
        with open(self.config, encoding="utf-8") as fh:
            self.assertEqual(fh.read(), "[1, 2]")


if __name__ == "__main__":
    unittest.main()
