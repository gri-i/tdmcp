"""Operator rows in their family's colour, as in TD's OP menu."""

import unittest

from fake_td import make_world  # noqa: F401  (puts src on sys.path)

from tdmcp_core.launcher import colors

from test_launcher import Base


class PaletteTests(unittest.TestCase):
    def test_pick_from_td_names(self):
        table = {"default.bg": (0, 0, 0), "nodes.TOP": (1, 0, 1, 1), "node.chop.bg": (0, 1, 0),
                 "chop.selected.highlight": (0.2, 0.2, 0.2), "desktop.bg": (0.5, 0.5, 0.5),
                 "pane.top.bar": (0.3, 0.3, 0.3)}
        found, names = colors.pick(table, lambda n: table[n])
        self.assertEqual(found["TOP"], (1.0, 0.0, 1.0))
        self.assertEqual(names["CHOP"], "node.chop.bg")  # the shortest name that has the word
        self.assertNotIn("SOP", found)
        self.assertEqual(len(found), 2)                 # 'desktop' and a pane's top bar are not TOPs
        self.assertNotIn("DAT", found)

    def test_rows(self):
        palette = dict(colors.DEFAULT)
        self.assertIsNone(colors.row("", False, palette))
        plain, text, _detail = colors.row("TOP", False, palette)
        bright, white, _ = colors.row("TOP", True, palette)
        self.assertGreater(sum(bright), sum(plain))     # the selected row is brighter
        self.assertEqual(white, (1.0, 1.0, 1.0))
        self.assertLess(max(plain), 0.35)                # dark enough for white text
        self.assertIsNone(colors.title("", palette))
        self.assertIsNotNone(colors.title("SOP", palette))


class LauncherFamilyTests(Base):
    def families(self):
        return [r[3] for r in self.l.view()["rows"] if r[0]]

    def test_create_rows_and_title(self):
        self.go("cre")
        self.assertEqual(self.families(), [n[-4:] if n.endswith("CHOP") or n.endswith("COMP") else n[-3:]
                                           for n in self.labels()])
        self.assertEqual(self.l.view()["title_family"], "")
        self.l.key("right")
        self.assertEqual(self.l.view()["title_family"], "TOP")
        self.assertEqual(set(self.families()), {"TOP"})

    def test_search_op_and_root(self):
        self.go("search op")
        self.type("noise")
        self.assertEqual(self.families()[0], "TOP")
        self.l.open()
        self.type("noi")
        rows = {r[0]: r[3] for r in self.l.view()["rows"] if r[0]}
        self.assertEqual(rows["noiseTOP"], "TOP")
        self.assertEqual(rows["/project1/noise1"], "TOP")
        self.assertEqual(rows.get("Create OP", ""), "")  # tools are not operators

    def test_search_code_is_dat(self):
        self.go("search code")
        self.type("speed")
        self.assertEqual(set(self.families()), {"DAT"})


if __name__ == "__main__":
    unittest.main()
