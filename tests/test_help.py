"""The launcher's help: topics in Settings, '?' in a tool, search, language, the first opening."""

import os
import shutil
import tempfile
import unittest

from fake_td import make_world  # noqa: F401  (puts src on sys.path)

from tdmcp_core.launcher import help_text

from test_launcher import Base


class Ctx(Base):
    def setUp(self):
        super().setUp()
        self.ctx.lang = "ru"
        self.ctx.help_lang = lambda: self.ctx.lang
        self.ctx.set_help_lang = lambda lang: setattr(self.ctx, "lang", lang) or "help language: %s" % lang


class ContentTests(unittest.TestCase):
    def test_every_topic_in_both_languages(self):
        for tid in help_text.topic_ids():
            ru, en = help_text.lines(tid, "ru"), help_text.lines(tid, "en")
            self.assertTrue(ru, tid)
            self.assertEqual(len(ru), len(en), tid)  # the same cheat sheet, line for line
            self.assertNotEqual(help_text.title(tid, "ru"), "", tid)
        for mode, tid in help_text.FOR_MODE.items():
            self.assertTrue(tid is None or tid in help_text.topic_ids(), mode)

    def test_wrap(self):
        line = "слово " * 40
        rows = help_text.wrap(line.strip(), 50)
        self.assertTrue(all(len(r) <= 50 for r in rows))
        self.assertTrue(all(r.startswith("    ") for r in rows[1:]))
        self.assertEqual(" ".join(r.strip() for r in rows), line.strip())
        self.assertEqual(help_text.wrap("short"), ["short"])

    def test_search(self):
        found = help_text.search("корзин", "ru")
        self.assertEqual(found, [])
        found = help_text.search("trash", "en")
        self.assertEqual([(t, i) for t, i, _ in found], [("local", 5)])
        self.assertEqual(help_text.search("create", "en")[0][:2], ("create", None))  # titles first


class PrefsTests(unittest.TestCase):
    def test_first_time_once_and_language(self):
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder, True)
        path = os.path.join(folder, "sub", "help.json")
        self.assertTrue(help_text.first_time(path))
        self.assertFalse(help_text.first_time(path))
        help_text.save_prefs({"lang": "en"}, path)
        self.assertEqual(help_text.load_prefs(path), {"seen": True, "lang": "en"})
        self.assertEqual(help_text.lang_of("de"), "ru")


class LauncherHelpTests(Ctx):
    def test_settings_help_lists_topics_and_reads_one(self):
        self.go("settings")
        self.assertEqual(self.labels()[0], "Help")
        self.l.key("enter")
        self.assertEqual(self.l.mode, "help")
        self.assertEqual(self.labels()[:3], ["Как начать", "Клавиши", "Create OP"])
        self.l.key("down")
        self.l.key("enter")
        self.assertEqual(self.l.mode, "help_topic")
        self.assertEqual(self.l.view()["title"], "Help · Клавиши")
        self.assertTrue(self.labels()[0].startswith("↑ ↓"))
        self.type("x")  # reading: typing does nothing
        self.assertEqual(self.l.query, "")
        self.assertFalse(self.l.key("enter"))
        self.l.key("left")
        self.assertEqual(self.l.mode, "help")
        self.l.key("backspace")
        self.assertEqual(self.l.mode, "settings")

    def test_question_mark_opens_the_tool_and_comes_back(self):
        self.go("search op")
        self.l.key("?", char="?")
        self.assertEqual(self.l.mode, "help_topic")
        self.assertEqual(self.l.view()["title"], "Help · Search OP")
        self.l.key("left")
        self.assertEqual(self.l.mode, "search_op")

    def test_question_mark_in_a_query_is_text(self):
        self.go("search code")
        self.type("a?")
        self.assertEqual(self.l.query, "a?")
        self.assertEqual(self.l.mode, "search_code")

    def test_question_mark_on_root_lists_topics_and_back(self):
        self.l.key("?", char="?")
        self.assertEqual(self.l.mode, "help")
        self.l.key("enter")
        self.assertEqual(self.l.mode, "help_topic")
        self.l.key("left")
        self.assertEqual(self.l.mode, "help")  # the topic goes back to the list
        self.l.key("left")
        self.assertEqual(self.l.mode, "root")  # the list goes back where ? was pressed

    def test_search_in_help(self):
        self.go("settings")
        self.l.key("enter")
        self.type("убрать")
        self.assertEqual(len(self.labels()), 1)
        self.ctx.lang = "en"
        self.l.query = "trash"
        self.l.refresh()
        self.assertEqual(len(self.labels()), 1)
        self.assertIn("trash", self.labels()[0])
        self.l.key("enter")
        self.assertEqual(self.l.mode, "help_topic")
        self.assertIn("trash", self.l.current.label)  # opened at that line

    def test_language_switch(self):
        self.go("settings")
        self.assertEqual(self.l.items[-1].detail, "русский")
        self.l.index = len(self.l.items) - 1
        self.l.key("enter")
        self.assertEqual(self.ctx.lang, "en")
        self.assertEqual(self.l.items[-1].detail, "English")
        self.assertEqual(self.l.view()["footer"], "help language: en")

    def test_root_search_finds_help(self):
        self.type("help")
        rows = [r for r in self.l.view()["rows"] if r[0]]
        self.assertIn(("Help", "Help"), [r[:2] for r in rows])
        self.l.index = [r[0] for r in rows].index("Help")
        self.l.key("enter")
        self.assertEqual(self.l.mode, "help")


if __name__ == "__main__":
    unittest.main()
