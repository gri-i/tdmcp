"""Stage 12: snapshots of any operator, grids, the Perform window."""

import unittest
from types import SimpleNamespace as NS

try:
    import numpy as np
except ImportError:  # TouchDesigner ships numpy; a plain Python may not
    np = None

from fake_td import make_world  # noqa: F401  (puts src on sys.path)

from tdmcp_core.registry import ToolError
from tdmcp_core.tools import capture


@unittest.skipIf(np is None, "numpy is not installed")
class GridTests(unittest.TestCase):
    def test_shape(self):
        self.assertEqual(capture.grid_shape(1), (1, 1))
        self.assertEqual(capture.grid_shape(2), (2, 1))
        self.assertEqual(capture.grid_shape(4), (2, 2))
        self.assertEqual(capture.grid_shape(5), (3, 2))
        self.assertEqual(capture.grid_shape(9), (3, 3))

    def test_compose_keeps_td_orientation(self):
        # TD arrays: row 0 is the bottom. A red image whose bottom row is green.
        image = np.zeros((4, 6, 4), np.float32)
        image[:] = (1, 0, 0, 1)
        image[0] = (0, 1, 0, 1)
        label = np.zeros((2, 6, 4), np.float32)
        label[:] = (0, 0, 1, 1)
        out = capture.compose([(image, label), (image, label), (image, label)], cols=2)
        self.assertEqual(out.shape, (2 * 6 + 4, 2 * 6 + 4, 4))
        top_down = np.flipud(out)
        self.assertEqual(tuple(top_down[0, 0]), (0, 0, 1, 1))      # first cell: label on top
        self.assertEqual(tuple(top_down[2, 0]), (1, 0, 0, 1))      # then the image
        self.assertEqual(tuple(top_down[5, 0]), (0, 1, 0, 1))      # its bottom row stays at the bottom
        self.assertEqual(tuple(top_down[0, 6 + 4]), (0, 0, 1, 1))  # second cell to the right, after the gap
        self.assertEqual(tuple(top_down[6 + 4, 0]), (0, 0, 1, 1))  # third cell on the next row
        self.assertAlmostEqual(float(top_down[6 + 4, 6 + 4, 0]), 0.09, places=5)  # empty fourth cell


@unittest.skipIf(np is None, "numpy is not installed")
class ChopGraphTests(unittest.TestCase):
    def test_lines_in_their_colours(self):
        values = np.array([np.linspace(-1, 1, 50), np.full(50, 0.5)])
        graph = capture.chop_graph(values, 100, 60)
        self.assertEqual(graph.shape, (60, 100, 4))
        first, second = capture.CHANNEL_COLORS[:2]
        def has(colour):
            return bool(np.all(np.isclose(graph[:, :, :3], colour, atol=1e-3), axis=-1).any())
        self.assertTrue(has(first))
        self.assertTrue(has(second))
        rising = [int(np.argmax(np.all(np.isclose(graph[:, x, :3], first, atol=1e-3), axis=1))) for x in (5, 50, 95)]
        self.assertLess(rising[0], rising[1])
        self.assertLess(rising[1], rising[2])  # row 0 is the bottom: a rising channel climbs

    def test_flat_and_empty(self):
        self.assertEqual(capture.chop_graph(np.array([[3.0]]), 20, 10).shape, (10, 20, 4))
        self.assertEqual(capture.chop_graph(np.zeros((0, 0)), 20, 10).shape, (10, 20, 4))


class SizeTests(unittest.TestCase):
    def test_viewer_size(self):
        chop = NS(isPanel=False, par=NS())
        self.assertEqual(capture.viewer_size(chop, 512), (512, 384))
        panel = NS(isPanel=True, par=NS(w=NS(eval=lambda: 1920), h=NS(eval=lambda: 1080)))
        self.assertEqual(capture.viewer_size(panel, 512), (512, 288))


class PerformTests(unittest.TestCase):
    def test_what_the_perform_window_shows(self):
        out = NS(path="/project1/out")
        window = NS(path="/perform", par=NS(winop=NS(eval=lambda: out)))
        env = NS(project=NS(performWindowPath="/perform"), op=lambda p: window if p == "/perform" else None)
        self.assertIs(capture.perform_target(env), out)
        empty = NS(path="/perform", par=NS(winop=NS(eval=lambda: "")))
        env.op = lambda p: empty if p == "/perform" else None
        with self.assertRaises(ToolError):
            capture.perform_target(env)


if __name__ == "__main__":
    unittest.main()
