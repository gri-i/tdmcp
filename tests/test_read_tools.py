"""Stage 2: read tools, console capture and exec_python."""

import base64
import io
import sys
import unittest

from fake_td import FakeOP, make_world

from tdmcp_core import console
from tdmcp_core.server import Server
from tdmcp_core.tools import inspect as inspect_tools


class Base(unittest.TestCase):
    def setUp(self):
        self.env = make_world()
        self.server = Server()
        inspect_tools._type_cache.clear()

    def call(self, tool, **args):
        res = self.server.registry.call(tool, args, self.env)
        return res, res["content"][0]["text"] if res["content"][0]["type"] == "text" else None

    def text(self, tool, **args):
        res, text = self.call(tool, **args)
        self.assertFalse(res["isError"], text)
        return text

    def error(self, tool, **args):
        res, text = self.call(tool, **args)
        self.assertTrue(res["isError"], text)
        return text


class GetOpTests(Base):
    def test_changed_pars_only_by_default(self):
        text = self.text("get_op", path="noise1")
        self.assertIn("/project1/noise1 noiseTOP", text)
        self.assertIn("outputs: blur1", text)
        self.assertIn("image: 1280x720", text)
        self.assertIn("pars (changed 3 of 5):", text)
        self.assertIn("type = 'random'", text)
        self.assertIn("period = expr absTime.seconds*0.1 -> 1.66", text)
        self.assertNotIn("seed", text)
        self.assertNotIn("resetpulse", text)  # pulses are noise

    def test_all_pars_grouped_by_page(self):
        text = self.text("get_op", path="/project1/noise1", all_pars=True)
        self.assertIn("pars (all 5):", text)
        self.assertIn(" page Noise:", text)
        self.assertIn("seed = 1", text)

    def test_geometry_info_ignores_unknown_pop_prim_count(self):
        pop = FakeOP("pop1", "gridPOP", self.env.op("/project1"))
        pop.numPoints, pop.numPrims = 121, -1  # 2025.32460: -1 when a POP mixes prim types
        self.assertEqual(inspect_tools._info_line(pop), "geometry: 121 points, ? prims")
        pop.numPrims = 120
        self.assertEqual(inspect_tools._info_line(pop), "geometry: 121 points, 120 prims")

    def test_current_op_and_several(self):
        self.assertIn("/project1/blur1 blurTOP [err]", self.text("get_op"))
        text = self.text("get_op", paths=["noise1", "base1/lfo1"])
        self.assertIn("channels: 2 x 600 samples", text)
        self.assertIn("errors: bad input", self.text("get_op", path="blur1"))
        self.assertIn("pars: all at defaults", self.text("get_op", path="null1"))


class DescribeTypeTests(Base):
    def test_describe_and_cleanup(self):
        text = self.text("describe_op_type", type="noiseTOP")
        self.assertIn("noiseTOP — 7 parameters, pages: Noise, Common", text)
        self.assertIn("type  Menu  default 'sparse'  [sparse|alligator|random]", text)
        self.assertIn("period  Float  default 1  range 0..10", text)
        self.assertIn("  amp  Float  default 1\n", text)  # an unclamped slider range is not a limit
        self.assertIn("  resolutionw  Int  default 256\n", text)  # numeric presets are not a menu
        self.assertNotIn("pageindex", text)
        scratch = self.env.root.op("scratch")
        self.assertFalse(scratch.allowCooking)
        self.assertEqual(scratch.children, [])  # probe destroyed

    def test_details_and_unknowns(self):
        text = self.text("describe_op_type", type="noiseTOP", pars=["period"])
        self.assertIn("Size of the noise.", text)
        self.assertIn("close: period", self.error("describe_op_type", type="noiseTOP", pars=["perod"]))
        self.assertIn("did you mean: noiseTOP", self.error("describe_op_type", type="noizeTOP"))
        self.assertIn("must look like", self.error("describe_op_type", type="noise TOP; rm"))


class FindAndSearchTests(Base):
    def test_find_ops(self):
        text = self.text("find_ops", type="TOP")
        self.assertIn("4 found under /project1", text)
        self.assertIn("/project1/blur1\tblurTOP\terr", text)
        self.assertNotIn("tdmcp", text)
        self.assertIn("/project1/base1/lfo1", self.text("find_ops", name="LFO"))
        self.error("find_ops")

    def test_search_code_expressions_and_count(self):
        text = self.text("search", query="foo_bar")
        self.assertIn("/project1/script1:2 [code] value = foo_bar", text)
        text = self.text("search", query='absTime "op(\'nope\')"', scope="expressions")
        self.assertIn("/project1/noise1 [expr] period = absTime.seconds*0.1", text)
        self.assertIn("/project1/level1 [expr] brightness1", text)
        self.assertIn("2 matches", self.text("search", query="absTime op", scope="expressions", count_only=True))
        text = self.text("search", query="foo_bar", context=1)
        self.assertIn("    1| def onCook(scriptOp):", text)
        self.assertIn("no matches", self.text("search", query="zzz"))
        # changed menu values are searchable, so are string parameters
        self.assertIn("/project1/noise1 [par] type = 'random'", self.text("search", query="random", scope="parameters"))


class DiagnoseTests(Base):
    def test_errors_broken_expressions_and_log(self):
        buffer = console.ConsoleBuffer()
        for line in ("Traceback (most recent call last):",
                     '  File "/project1/script1", line 2, in onCook',
                     "NameError: name 'foo_bar' is not defined") * 3:
            buffer.add("stderr", line + "\n")
        sys._tdmcp_console = buffer
        try:
            text = self.text("get_errors")
        finally:
            del sys._tdmcp_console
        self.assertIn("errors (1):", text)
        self.assertIn("/project1/blur1 (blurTOP): bad input", text)
        self.assertIn("broken expressions (1):", text)
        self.assertIn("level1 brightness1: op('nope').x -> AttributeError", text)
        self.assertIn("x3 NameError: name 'foo_bar' is not defined", text)

    def test_perf_top(self):
        text = self.text("perf_top", n=3)
        lines = text.splitlines()
        self.assertIn("target fps 60", lines[0])
        self.assertIn("last frame 33.3 ms (30 fps)", lines[0])
        self.assertIn("timeline playing", lines[0])
        self.assertIn("/project1/blur1", lines[3])
        full = self.text("perf_top", n=20)
        idle_at = full.index("not cooking now")
        self.assertGreater(idle_at, full.index("per-frame load"))
        self.assertIn("/project1/null1", full[idle_at:])  # idle ops listed apart, after the active ones
        self.assertNotIn("/project1/null1", full[:idle_at])


class DataTests(Base):
    def test_read_dat(self):
        text = self.text("read_dat", path="script1", start_line=2, end_line=3)
        self.assertIn("text, 3 lines, showing 2-3", text)
        self.assertIn("2|     value = foo_bar", text)
        self.assertIn("table 2 rows x 2 cols", self.text("read_dat", path="table1"))
        self.assertIn("is a noiseTOP, not a DAT", self.error("read_dat", path="noise1"))

    def test_read_chop(self):
        text = self.text("read_chop", path="base1/lfo1", channels=["chan1"], start=0, end=3)
        self.assertIn("chan1 [0..3]: 0 0.01 0.02 0.03", text)
        text = self.text("read_chop", path="base1/lfo1", max_samples=10)
        self.assertIn("(every 60.0th sample)", text)
        self.assertIn("available: chan1, chan2", self.error("read_chop", path="base1/lfo1", channels=["x"]))

    def test_textport(self):
        buffer = console.ConsoleBuffer()
        buffer.add("stdout", "hello\nworld\nhalf")
        buffer.add("stderr", "oops\n")
        sys._tdmcp_console = buffer
        try:
            text = self.text("read_textport", lines=10)
            self.assertIn(" hello", text)
            self.assertIn("! oops", text)
            self.assertIn("half", text)  # unfinished line still shown
            self.assertNotIn("hello", self.text("read_textport", contains="oop"))
            self.text("clear_textport")
            self.assertIn("console is empty", self.text("read_textport"))
        finally:
            del sys._tdmcp_console


class OneLineTests(unittest.TestCase):
    def test_td_error_text(self):
        from tdmcp_core.tools.common import one_line
        raw = "Error: AttributeError: 'NoneType' object has no attribute 'par' \n, line 1, in <module>\n" \
              "Context:(Parameter: Brightness 1) (/project1/level1)\n"
        self.assertEqual(one_line(raw), "Error: AttributeError: 'NoneType' object has no attribute 'par', "
                                        "line 1, in <module> | Context:(Parameter: Brightness 1) (/project1/level1)")


class ConsoleInstallTests(unittest.TestCase):
    def test_install_is_idempotent_and_tees(self):
        saved = sys.stdout, sys.stderr, getattr(sys, "_tdmcp_console", None)
        try:
            sys.stdout = io.StringIO()
            if hasattr(sys, "_tdmcp_console"):
                del sys._tdmcp_console
            first = console.install()
            wrapped = sys.stdout
            self.assertIs(console.install(), first)
            self.assertIs(sys.stdout, wrapped)
            print("captured line")
            self.assertEqual(first.tail(1)[0][2], "captured line")
            self.assertIn("captured line", wrapped._inner.getvalue())
        finally:
            sys.stdout, sys.stderr = saved[0], saved[1]
            if saved[2] is None and hasattr(sys, "_tdmcp_console"):
                del sys._tdmcp_console


class CaptureTests(Base):
    def test_screenshot(self):
        res, _ = self.call("screenshot_top", path="noise1", max_size=256)
        self.assertFalse(res["isError"])
        image, caption = res["content"]
        self.assertEqual(image["mimeType"], "image/png")
        self.assertTrue(base64.b64decode(image["data"]).startswith(b"\x89PNG"))
        self.assertIn("1280x720, shown at 256x144", caption["text"])
        helper = self.env.root.op("shot")
        self.assertEqual(helper.par.top.val, "")  # reference released
        self.assertEqual(helper.par.resolutionw.val, 256)
        self.assertEqual(helper.cooked, 1)

    def test_not_a_top(self):
        self.assertIn("only reads TOPs", self.error("screenshot_top", path="script1"))


class ExecPythonTests(Base):
    def test_result_stdout_and_undo_block(self):
        text = self.text("exec_python", code="print('hi')\nop('noise1')")
        self.assertEqual(text, "stdout:\nhi\nresult: /project1/noise1 (noiseTOP)")
        self.assertEqual(self.env.ui.undo.calls, [("start", "tdmcp: exec_python"), ("end",)])
        self.assertEqual(self.text("exec_python", code="x = 1"), "ok (no output)")
        self.assertIn("result: [/project1/noise1, /project1/blur1]", self.text("exec_python", code="selected"))
        self.assertIn("result: /project1/blur1", self.text("exec_python", code="this"))

    def test_errors(self):
        text = self.error("exec_python", code="print('before')\n1/0")
        self.assertIn("stdout:\nbefore", text)
        self.assertIn("ZeroDivisionError", text)
        self.assertNotIn("tdmcp_core", text)
        self.assertNotIn("compile(", text)  # no tdmcp source lines either
        self.assertTrue(text.split("stdout:\nbefore\n")[1].startswith("Traceback"), text)
        self.assertEqual(self.env.ui.undo.calls[-1], ("end",))  # block closed even on error
        self.assertIn("syntax error at line 1", self.error("exec_python", code="def ("))

    def test_switched_off(self):
        self.env.config["exec_python"] = False
        self.assertIn("switched off", self.error("exec_python", code="1"))


if __name__ == "__main__":
    unittest.main()
