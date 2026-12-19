"""Support for third-party AI clients: Codex and Antigravity alongside Claude Code."""

import json
import os
import shutil
import tempfile
import tomllib
import unittest
from types import SimpleNamespace as NS

from fake_td import make_world

from tdmcp_core import ai_clients, claude_link
from tdmcp_core.launcher import toolbar
from tdmcp_core.launcher.td_context import TDContext


def write_text(path, text):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)


def read_text(path):
    with open(path, encoding="utf-8") as fh:
        return fh.read()


class CodexClientTests(unittest.TestCase):
    def setUp(self):
        self.home = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.home, True)
        self.config = os.path.join(self.home, ".codex", "config.toml")
        write_text(
            self.config,
            '# user comment\nmodel = "gpt-5"\n\n[mcp_servers.other]\nurl = "http://localhost:9999/mcp"\n',
        )
        self.repo = os.path.join(self.home, "repo")
        write_text(os.path.join(self.repo, "skills", "td-generative", "SKILL.md"), "---\nname: td-generative\n---\n")

    def test_codex_fallback_preserves_toml_and_installs_skill(self):
        msg = ai_clients.connect_client(
            "codex", 40500, finder=lambda: None, config=self.config, repo=self.repo, home=self.home
        )
        self.assertIn("connected Codex by editing ~/.codex/config.toml", msg)
        self.assertIn("skill td-generative installed", msg)
        self.assertTrue(os.path.isfile(os.path.join(self.home, ".agents", "skills", "td-generative", "SKILL.md")))

        text = read_text(self.config)
        self.assertIn("# user comment", text)
        parsed = tomllib.loads(text)
        self.assertEqual(parsed["model"], "gpt-5")
        self.assertEqual(parsed["mcp_servers"]["other"]["url"], "http://localhost:9999/mcp")
        self.assertEqual(parsed["mcp_servers"]["tdmcp"]["url"], "http://localhost:40500/mcp")
        self.assertTrue(os.path.isfile(self.config + ".tdmcp-backup"))

        self.assertEqual(ai_clients.registered("codex", config=self.config), "http://localhost:40500/mcp")
        self.assertEqual(
            ai_clients.describe_client("codex", 40500, config=self.config),
            "Codex: connected (http://localhost:40500/mcp)",
        )
        self.assertIn("press Connect", ai_clients.describe_client("codex", 40501, config=self.config))

        # Update port cleanly replaces old section without duplicating it
        ai_clients.connect_client("codex", 40501, finder=lambda: None, config=self.config, home=self.home)
        self.assertEqual(read_text(self.config).count("[mcp_servers.tdmcp]"), 1)
        self.assertEqual(ai_clients.registered("codex", config=self.config), "http://localhost:40501/mcp")

        # Disconnect removes only [mcp_servers.tdmcp]
        disc = ai_clients.disconnect_client("codex", finder=lambda: None, config=self.config, home=self.home)
        self.assertIn("disconnected Codex", disc)
        parsed_after = tomllib.loads(read_text(self.config))
        self.assertNotIn("tdmcp", parsed_after["mcp_servers"])
        self.assertEqual(parsed_after["mcp_servers"]["other"]["url"], "http://localhost:9999/mcp")

    def test_codex_cli_invocation(self):
        calls = []

        def fake_runner(args, **_kwargs):
            calls.append(args)
            if args[2] == "add":
                write_text(self.config, '[mcp_servers.tdmcp]\nurl = "%s"\n' % args[-1])
                return NS(returncode=0, stdout="Added", stderr="")
            if args[2] == "remove":
                write_text(self.config, "")
                return NS(returncode=0, stdout="Removed", stderr="")
            return NS(returncode=1, stdout="", stderr="err")

        msg = ai_clients.connect_client(
            "codex", 40500, runner=fake_runner, finder=lambda: "codex", config=self.config, home=self.home
        )
        self.assertIn("connected: Codex has tdmcp at http://localhost:40500/mcp", msg)
        self.assertEqual(calls[-1], ["codex", "mcp", "add", "tdmcp", "--url", "http://localhost:40500/mcp"])
        disc = ai_clients.disconnect_client(
            "codex", runner=fake_runner, finder=lambda: "codex", config=self.config, home=self.home
        )
        self.assertIn("disconnected: tdmcp removed from Codex", disc)

    def test_broken_toml_is_left_alone(self):
        write_text(self.config, "[broken\n")
        with self.assertRaises(ValueError):
            ai_clients.connect_client("codex", 40500, finder=lambda: None, config=self.config, home=self.home)
        self.assertEqual(read_text(self.config), "[broken\n")


class AntigravityClientTests(unittest.TestCase):
    def setUp(self):
        self.home = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.home, True)
        self.config = os.path.join(self.home, ".gemini", "config", "mcp_config.json")
        write_text(self.config, "")  # agy's mcp_config.json starts empty
        self.repo = os.path.join(self.home, "repo")
        write_text(os.path.join(self.repo, "skills", "td-generative", "SKILL.md"), "---\nname: td-generative\n---\n")

    def test_antigravity_fallback_and_cli_and_skill(self):
        msg = ai_clients.connect_client(
            "antigravity", 40500, finder=lambda: None, config=self.config, repo=self.repo, home=self.home
        )
        self.assertIn("connected Antigravity by editing ~/.gemini/config/mcp_config.json", msg)
        self.assertIn("skill td-generative installed", msg)
        self.assertTrue(
            os.path.isfile(os.path.join(self.home, ".gemini", "config", "skills", "td-generative", "SKILL.md"))
        )
        data = json.loads(read_text(self.config))
        self.assertEqual(
            data["mcpServers"]["tdmcp"],
            {"disabled": False, "serverUrl": "http://localhost:40500/mcp"},
        )
        self.assertEqual(ai_clients.registered("antigravity", config=self.config), "http://localhost:40500/mcp")

        # Disabled entry counts as disconnected
        data["mcpServers"]["tdmcp"]["disabled"] = True
        write_text(self.config, json.dumps(data))
        self.assertIsNone(ai_clients.registered("antigravity", config=self.config))

        # CLI add
        calls = []

        def fake_runner(args, **_kwargs):
            calls.append(args)
            if args[2] == "add":
                write_text(self.config, json.dumps({"mcpServers": {"tdmcp": {"serverUrl": args[-1]}}}))
                return NS(returncode=0, stdout="Added", stderr="")
            if args[2] == "remove":
                write_text(self.config, json.dumps({"mcpServers": {}}))
                return NS(returncode=0, stdout="Removed", stderr="")
            return NS(returncode=1, stdout="", stderr="")

        msg = ai_clients.connect_client(
            "antigravity", 40502, runner=fake_runner, finder=lambda: "agy", config=self.config, home=self.home
        )
        self.assertIn("connected: Antigravity has tdmcp at http://localhost:40502/mcp", msg)
        self.assertEqual(calls[-1], ["agy", "mcp", "add", "--type", "http", "tdmcp", "http://localhost:40502/mcp"])
        disc = ai_clients.disconnect_client(
            "antigravity", runner=fake_runner, finder=lambda: "agy", config=self.config, home=self.home
        )
        self.assertIn("disconnected: tdmcp removed from Antigravity", disc)


class MultiClientAndToolbarTests(unittest.TestCase):
    def setUp(self):
        self.home = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.home, True)
        self._saved_find = ai_clients.find_cli
        ai_clients.find_cli = lambda _cmd: None

    def tearDown(self):
        ai_clients.find_cli = self._saved_find

    def test_detect_connect_describe_and_toolbar_frog(self):
        os.makedirs(os.path.join(self.home, ".codex"))
        os.makedirs(os.path.join(self.home, ".gemini", "config"))
        self.assertEqual(ai_clients.detected_clients(home=self.home), ["codex", "antigravity"])

        summary = ai_clients.connect_all(40500, home=self.home)
        self.assertIn("Codex", summary)
        self.assertIn("Antigravity", summary)

        desc = ai_clients.describe_all(40500, home=self.home)
        self.assertEqual(desc, "AI: connected (Codex, Antigravity — http://localhost:40500/mcp)")
        state, tip = toolbar.status(True, desc, "1.3.1", 40500)
        self.assertEqual(state, "ok")
        self.assertIn("Codex, Antigravity", tip)

        wrong = ai_clients.describe_all(40501, home=self.home)
        self.assertEqual(toolbar.status(True, wrong, "1.3.1", 40501)[0], "error")

        rows = ai_clients.status_rows(40500, home=self.home)
        self.assertEqual([r[0] for r in rows], ["claude", "codex", "antigravity"])
        self.assertEqual(rows[1][2], "connected (http://localhost:40500/mcp)")
        self.assertEqual(rows[2][2], "connected (http://localhost:40500/mcp)")

        ai_clients.disconnect_all(home=self.home)
        self.assertEqual(ai_clients.describe_all(40500, home=self.home), "AI: not connected")

    def test_launcher_settings_toggles_individual_client(self):
        env = make_world()
        comp = env.root
        comp.par = NS(
            Active=NS(eval=lambda: True),
            Port=NS(eval=lambda: 40500),
            Localonly=NS(eval=lambda: True),
            Execpython=NS(eval=lambda: True),
            Claudecode=type("Par", (), {"val": "", "eval": lambda self: self.val})(),
        )
        saved = ai_clients._home
        ai_clients._home = lambda home=None: home or self.home
        saved_codex_home = os.environ.get("CODEX_HOME")
        os.environ["CODEX_HOME"] = os.path.join(self.home, ".codex")
        try:
            ctx = TDContext(env, claude_link)
            rows = ctx.settings()
            keys = [r[0] for r in rows]
            self.assertIn("Client:codex", keys)
            self.assertIn("Client:antigravity", keys)
            msg = ctx.change_setting("Client:antigravity", "")
            self.assertIn("Antigravity", msg)
            self.assertEqual(comp.par.Claudecode.val, "AI: connected (Antigravity — http://localhost:40500/mcp)")
            # Pressing Enter again toggles Antigravity off
            msg2 = ctx.change_setting("Client:antigravity", "")
            self.assertIn("disconnected", msg2)
            self.assertIn("not connected", comp.par.Claudecode.val)
        finally:
            ai_clients._home = saved
            if saved_codex_home is None:
                os.environ.pop("CODEX_HOME", None)
            else:
                os.environ["CODEX_HOME"] = saved_codex_home


if __name__ == "__main__":
    unittest.main()
