"""Stage 14: autosave, alt + wheel over a parameter, Shift+Tab for Create OP."""

import os
import shutil
import tempfile
import unittest
from types import SimpleNamespace as NS

from fake_td import ParMode, make_world  # noqa: F401  (puts src on sys.path)

from tdmcp_core.launcher import backup, hotkey, wheel


class BackupTests(unittest.TestCase):
    def test_due_counts_from_start_and_needs_changes(self):
        state = {}
        self.assertFalse(backup.due(state, 10, (5, "a"), now=0))       # start: remember, do not save
        self.assertFalse(backup.due(state, 10, (6, "b"), now=300))     # changed, but 5 min only
        self.assertTrue(backup.due(state, 10, (6, "b"), now=600))
        state["since"], state["changes"] = 600, (6, "b")
        self.assertFalse(backup.due(state, 10, (6, "b"), now=5000))    # nothing new since the last save
        self.assertFalse(backup.due(state, 0, (7, "c"), now=9000))     # off

    def test_save_names_and_prune(self):
        where = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, where, True)
        saved = []
        project1 = NS(save=lambda path: (saved.append(path), open(path, "w").close()))
        state = {}
        for minute in range(25):
            backup.save(project1, where, "show.toe", state, (minute, ""), now=1_700_000_000 + minute * 60)
        files = sorted(os.listdir(os.path.join(where, "Backup")))
        self.assertEqual(len(files), backup.KEEP)
        self.assertTrue(all(f.startswith("show_tdmcp_") and f.endswith(".tox") for f in files))
        self.assertEqual(os.path.basename(saved[-1]), files[-1])
        open(os.path.join(where, "Backup", "show.7.toe"), "w").close()  # TD's own backups are not ours
        backup.prune(os.path.join(where, "Backup"))
        self.assertIn("show.7.toe", os.listdir(os.path.join(where, "Backup")))


class WheelTests(unittest.TestCase):
    def par(self, style="Float", val=0.5, low=0.0, high=1.0, clamp=False, mode=ParMode.CONSTANT):
        return NS(style=style, val=val, eval=lambda: val, normMin=low, normMax=high, min=low, max=high,
                  clampMin=clamp, clampMax=clamp, mode=mode, readOnly=False)

    def test_held(self):
        rows = [("alt", True), ("lalt", True), ("shift", True), ("shift", False)]
        self.assertEqual(wheel.held(rows), {"alt": True, "shift": False, "ctrl": False, "cmd": False})
        self.assertFalse(wheel.held(rows + [("alt", False), ("lalt", False)])["alt"])

    def test_steps(self):
        self.assertAlmostEqual(wheel.new_value(self.par(), 1, {}), 0.51)
        self.assertAlmostEqual(wheel.new_value(self.par(), -2, {"shift": True}), 0.498)
        self.assertAlmostEqual(wheel.new_value(self.par(), 1, {"cmd": True}), 0.6)
        self.assertEqual(wheel.new_value(self.par("Int", 3, 0, 10), 2, {}), 5)
        self.assertEqual(wheel.new_value(self.par(val=0.99, clamp=True), 5, {}), 1.0)

    def test_only_constant_numbers(self):
        self.assertTrue(wheel.adjustable(self.par()))
        self.assertFalse(wheel.adjustable(self.par(style="Menu")))
        self.assertFalse(wheel.adjustable(self.par(mode=ParMode.EXPRESSION)))
        self.assertFalse(wheel.adjustable(None))


class ShiftTabTests(unittest.TestCase):
    def test_shift_tab_opens_create_op(self):
        self.assertEqual(hotkey.spec_for("", "Hotkeytab"), ("tab", frozenset({"shift"})))
        self.assertEqual(hotkey.PARS["Hotkeytab"][0], "create")


if __name__ == "__main__":
    unittest.main()
