"""Stage 3: tools that change the project."""

import sys
import unittest

from fake_td import FakePar, make_world

from tdmcp_core.server import Server
from tdmcp_core.tools import inspect as inspect_tools


class Base(unittest.TestCase):
    def setUp(self):
        self.env = make_world()
        self.server = Server()
        sys.__dict__.pop("_tdmcp_undo_floor", None)  # kept per TD process; each test is a fresh "process"
        inspect_tools._type_cache.clear()
        inspect_tools._info_cache.clear()
        self.p1 = self.env.op("/project1")
        self.pane = self.env.ui.panes[0]

    def call(self, tool, **args):
        res = self.server.registry.call(tool, args, self.env)
        return res, res["content"][0]["text"]

    def text(self, tool, **args):
        res, text = self.call(tool, **args)
        self.assertFalse(res["isError"], text)
        return text

    def error(self, tool, **args):
        res, text = self.call(tool, **args)
        self.assertTrue(res["isError"], text)
        return text

    def blocks(self):
        return [c[1] for c in self.env.ui.undo.calls if c[0] == "start"]


class SetParsTests(Base):
    def test_values_specs_and_one_undo_block(self):
        text = self.text("set_pars", path="noise1", pars={
            "amp": 2, "type": "Sparse", "period": {"expr": "absTime.seconds"}, "seed": {"default": True},
            "resetpulse": True}, flags={"bypass": True}, comment="from agent")
        noise = self.p1.op("noise1")
        self.assertEqual(noise.par.amp.val, 2)
        self.assertEqual(noise.par.type.val, "sparse")  # label mapped to the menu name
        self.assertEqual(noise.par.period.expr, "absTime.seconds")
        self.assertEqual(noise.par.resetpulse.pulses, 1)
        self.assertTrue(noise.bypass)
        self.assertEqual(noise.comment, "from agent")
        self.assertIn("amp: 1.5 -> 2", text)
        self.assertIn("type: 'random' -> 'sparse'", text)
        self.assertIn("period: expr absTime.seconds*0.1 -> expr absTime.seconds", text)
        self.assertIn("resetpulse: pulsed", text)
        self.assertEqual(self.blocks(), ["tdmcp: set_pars"])

    def test_momentary_parameter_is_held_for_one_frame(self):
        noise = self.p1.op("noise1")
        noise._pars.append(FakePar("reset", 0, style="Momentary", page="Common"))
        text = self.text("set_pars", path="noise1", pars={"reset": True})
        par = noise.par.reset
        self.assertEqual(par.pulses, 1)
        self.assertEqual(par.pulse_calls, [(1, 1, 0)])  # 2025.32460 ignores a bare .pulse()
        self.assertIn("reset: pulsed", text)

    def test_constant_value_leaves_expression_mode(self):
        self.text("set_pars", path="noise1", pars={"period": 3})
        par = self.p1.op("noise1").par.period
        self.assertEqual((par.val, par.mode.name), (3, "CONSTANT"))

    def test_typo_changes_nothing(self):
        text = self.error("set_pars", paths=["noise1", "level1"], pars={"amp": 3, "perod": 1})
        self.assertIn("nothing changed", text)
        self.assertIn("noise1: no parameter 'perod'; close: period", text)
        self.assertEqual(self.p1.op("noise1").par.amp.val, 1.5)
        self.assertEqual(self.blocks(), [])
        text = self.error("set_pars", path="noise1", pars={"type": "wobbly"})
        self.assertIn("no entry 'wobbly'; entries: sparse, random", text)
        self.assertIn("unknown flag 'hidden'", self.error("set_pars", path="noise1", flags={"hidden": True}))
        self.assertIn("no display flag", self.error("set_pars", path="noise1", flags={"display": True}))

    def test_ops_form_and_groups(self):
        select = self.p1.create("selectTOP", "sel1")
        self.text("set_pars", ops=[{"path": "sel1", "pars": {"resolution": [640, 360], "top": "noise1"}},
                                  {"path": "noise1", "flags": {"viewer": True}}])
        self.assertEqual((select.par.resolutionw.val, select.par.resolutionh.val), (640, 360))
        self.assertTrue(self.p1.op("noise1").viewer)
        self.assertIn("has 2 values", self.error("set_pars", path="sel1", pars={"resolution": [1]}))
        self.assertIn("either ops", self.error("set_pars", ops=[{"path": "sel1"}], pars={"a": 1}))


class CreateTests(Base):
    def test_create_in_free_space_wired_and_shown(self):
        text = self.text("create_op", type="levelTOP", name="level1", pars={"opacity": 0.5},
                         input="null1", output="level1")
        made = self.p1.op("level2")
        self.assertIn("created /project1/level2 (levelTOP) (level1 was taken)", text)
        # right of the rightmost node (level1 at x 600 + width 130) plus the gap; top edge at the network's top
        self.assertEqual((made.nodeX, made.nodeY), (870, 330 - 90))
        self.assertEqual(made.inputs, [self.p1.op("null1")])
        self.assertEqual(self.p1.op("level1").inputs, [made])  # replaced null1 on level1's input
        self.assertEqual(made.par.opacity.val, 0.5)
        self.assertTrue(made.selected and made.current)
        self.assertFalse(self.p1.op("noise1").selected)
        self.assertEqual(self.pane.homes[-1], ("home", False, "/project1/level2"))
        self.assertIn("editor: showing /project1", text)

    def test_insert_into_existing_wire(self):
        comp = self.p1.create("compositeTOP", "comp1")
        self.text("connect", source="null1", target="comp1")
        self.text("connect", source="noise1", target="comp1")
        text = self.text("create_op", type="levelTOP", name="tone", input="noise1", output="comp1")
        self.assertIn("output: tone -> comp1 input 1 (inserted into the noise1 wire)", text)
        self.assertEqual(comp.inputs, [self.p1.op("null1"), self.p1.op("tone")])

    def test_checks_before_creating(self):
        self.assertIn("did you mean: levelTOP", self.error("create_op", type="levelTOOP"))
        self.assertIn("no parameter 'opacty'", self.error("create_op", type="levelTOP", pars={"opacty": 1}))
        self.assertIsNone(self.p1.op("level2"))
        self.assertIn("letters, digits", self.error("create_op", type="levelTOP", name="my level"))


class WiringTests(Base):
    def test_connect_disconnect(self):
        comp = self.p1.create("compositeTOP", "comp1")
        self.text("connect", source="noise1", target="comp1")
        text = self.text("connect", source="null1", target="comp1")
        self.assertIn("null1 -> comp1 input 1", text)
        self.assertIn("inputs of comp1 now: noise1, null1", text)
        text = self.text("connect", source="noise1", target="level1")
        self.assertIn("(replaced null1)", text)
        self.assertIn("Cannot connect", self.error("connect", source="base1/lfo1", target="null1"))
        text = self.text("disconnect", target="comp1", source="noise1")
        self.assertEqual(comp.inputs, [None, self.p1.op("null1")])
        self.assertIn("disconnected input(s) 0", text)
        self.assertIn("not wired into", self.error("disconnect", target="comp1", source="blur1"))


class DeleteAndTextTests(Base):
    def test_delete_with_docked(self):
        glsl = self.p1.create("glslTOP", "glsl1")
        text = self.text("delete_ops", paths=["glsl1", "table1"])
        self.assertIn("deleted 2: /project1/glsl1 (glslTOP), /project1/table1 (tableDAT)", text)
        self.assertIsNone(self.p1.op("glsl1_pixel"))
        self.assertTrue(glsl.destroyed)
        self.assertEqual(self.blocks(), ["tdmcp: delete_ops"])

    def test_set_dat_text(self):
        self.assertIn("4 lines now (was 3)", self.text("set_dat_text", path="script1", append="print(value)"))
        text = self.text("set_dat_text", path="script1", find="foo_bar", replace="42")
        self.assertIn("first at line 2", text)
        self.assertIn("value = 42", self.p1.op("script1").text)
        self.assertIn("not found", self.error("set_dat_text", path="script1", find="nope", replace=""))
        self.text("set_dat_text", path="script1", text="a\na\n")
        self.assertIn("occurs 2 times", self.error("set_dat_text", path="script1", find="a", replace="b"))
        self.text("set_dat_text", path="script1", find="a", replace="b", all=True)
        self.assertEqual(self.p1.op("script1").text, "b\nb\n")
        self.assertIn("not a DAT", self.error("set_dat_text", path="noise1", text="x"))
        self.assertIn("exactly one", self.error("set_dat_text", path="script1", text="x", append="y"))
        # TD's undo does not cover DAT text; set_dat_text keeps the earlier texts itself
        self.assertIn("restored", self.text("set_dat_text", path="script1", restore=True))
        self.assertEqual(self.p1.op("script1").text, "a\na\n")
        self.assertEqual(self.blocks(), [])

    def test_shader_errors_come_back_at_once(self):
        self.p1.create("glslTOP", "glsl1")
        self.text("set_dat_text", path="glsl1_pixel", text="void main()\n{\n    fragColor = vec4(1);\n}\n")
        text = self.text("set_dat_text", path="glsl1_pixel", find="vec4(1)", replace="vec4(oops)")
        self.assertIn("/project1/glsl1 after the change:", text)
        self.assertIn("warnings: Warning: The GLSL Shader has compile errors", text)
        self.assertIn("ERROR: /project1/glsl1_pixel:3: 'oops' : undeclared identifier", text)
        self.assertNotIn("compilation errors", text)
        self.assertIn("ERROR: /project1/glsl1_pixel:3", self.text("get_errors", path="glsl1"))
        self.assertIn("ERROR: /project1/glsl1_pixel:3", self.text("get_op", path="glsl1"))
        text = self.text("set_dat_text", path="glsl1_pixel", restore=True)
        self.assertIn("/project1/glsl1 compiled without errors", text)


class BuildTests(Base):
    NODES = [
        {"id": "src", "type": "noiseTOP", "pars": {"amp": 0.8, "resolution": [512, 512]}},
        {"id": "fb", "type": "feedbackTOP", "pars": {"top": "$out"}},
        {"id": "mix", "type": "compositeTOP", "pars": {"operand": "add"}},
        {"id": "shade", "type": "glslTOP", "code": {"pixeldat": "// reads $src\nout vec4 fragColor;"}},
        {"id": "out", "name": "out1", "type": "nullTOP"},
        {"id": "notes", "type": "textDAT", "text": "built for $out", "x": 0, "y": -600},
    ]
    WIRES = [["src", "mix"], ["fb", "mix"], ["mix", "shade"], {"from": "shade", "to": "out"}]

    def test_dry_run_changes_nothing(self):
        before = [c.name for c in self.p1.children]
        text = self.text("build_network", nodes=self.NODES, connections=self.WIRES, dry_run=True)
        self.assertIn("create src noiseTOP: pars amp, resolution", text)
        self.assertIn("wire fb -> mix", text)
        self.assertEqual([c.name for c in self.p1.children], before)

    def test_build(self):
        text = self.text("build_network", nodes=self.NODES, connections=self.WIRES)
        out, mix, shade = self.p1.op("out1"), self.p1.op("mix"), self.p1.op("shade")
        self.assertIn("built 6 operator(s) in /project1, one undo step", text)
        self.assertEqual(self.p1.op("fb").par.top.val, "/project1/out1")  # $out resolved
        self.assertEqual(mix.inputs, [self.p1.op("src"), self.p1.op("fb")])
        self.assertEqual(out.inputs, [shade])
        self.assertEqual(self.p1.op("shade_pixel").text, "// reads /project1/src\nout vec4 fragColor;")
        self.assertEqual(self.p1.op("notes").text, "built for /project1/out1")
        self.assertEqual(self.p1.op("src").par.resolutionw.val, 512)
        # chain: sources in the first column, then mix, shade, out; notes stays where asked
        xs = {n: self.p1.op(n).nodeX for n in ("src", "fb", "mix", "shade", "out1", "notes")}
        self.assertEqual(xs["src"], xs["fb"])
        self.assertTrue(xs["src"] < xs["mix"] < xs["shade"] < xs["out1"])
        self.assertEqual(xs["src"], 870)
        self.assertEqual((xs["notes"], self.p1.op("notes").nodeY), (0, -600))
        self.assertGreater(self.p1.op("src").nodeY, self.p1.op("fb").nodeY)  # stacked downward
        self.assertEqual(self.p1.op("shade_pixel").nodeX, shade.nodeX)  # docked DAT moved along
        self.assertEqual(self.blocks(), ["tdmcp: build_network"])
        self.assertEqual(self.pane.homes[-1], ("selected", True))

    def test_problems_change_nothing(self):
        before = len(self.p1.children)
        nodes = [{"id": "noise1", "type": "noiseTOP"}, {"id": "lv", "type": "levelTOP", "pars": {"gamma": 2}},
                 {"id": "x", "type": "nopeTOP"}, {"id": "d", "type": "nullTOP", "text": "hi"}]
        text = self.error("build_network", nodes=nodes, connections=[["noise1", "ghost"]])
        self.assertIn("noise1: /project1/noise1 already exists (replace=true rebuilds it)", text)
        self.assertIn("lv: no parameter 'gamma'", text)
        self.assertIn("x: unknown operator type 'nopeTOP'", text)
        self.assertIn("d: text is for DATs", text)
        self.assertIn("no node or operator 'ghost'", text)
        self.assertEqual(len(self.p1.children), before)

    def test_replace_rebuilds(self):
        old = self.p1.op("null1")
        text = self.text("build_network", nodes=[{"id": "null1", "type": "nullTOP"}],
                         connections=[["blur1", "null1"]], replace=True)
        self.assertTrue(old.destroyed)
        self.assertIn("replaced: null1", text)
        self.assertEqual(self.p1.op("null1").inputs, [self.p1.op("blur1")])


class LayoutUndoNavigateTests(Base):
    def test_layout_rows_follow_wiring(self):
        # two chains and a loner: noise1 -> blur1 -> null1 -> level1, and table1 alone
        p1 = self.p1
        for name in ("noise1", "blur1", "null1", "level1", "script1", "table1"):
            p1.op(name).nodeX = p1.op(name).nodeY = 0
        lfo_src = p1.create("noiseTOP", "src2")
        tail = p1.create("levelTOP", "tail2")
        tail.inputs = [lfo_src]
        self.text("layout", paths=["table1", "src2", "tail2", "noise1", "blur1", "null1", "level1"])
        self.assertEqual(p1.op("noise1").nodeY, p1.op("blur1").nodeY)  # the long chain on the top row
        self.assertEqual(p1.op("src2").nodeY, p1.op("tail2").nodeY)  # the short chain level with itself
        self.assertGreater(p1.op("noise1").nodeY, p1.op("src2").nodeY)
        self.assertGreater(p1.op("src2").nodeY, p1.op("table1").nodeY)  # unwired last

    def test_layout_chain(self):
        noise, blur, null = (self.p1.op(n) for n in ("noise1", "blur1", "null1"))
        noise.nodeX, blur.nodeX, null.nodeX = 500, 100, 300
        self.text("layout", paths=["noise1", "blur1", "null1"])
        self.assertTrue(noise.nodeX < blur.nodeX < null.nodeX)
        self.assertEqual(noise.nodeX, 100)
        self.assertEqual(self.blocks(), ["tdmcp: layout"])

    def test_undo_redo(self):
        self.text("set_pars", path="noise1", pars={"amp": 2})
        self.assertEqual(self.text("undo_last"), "undone: tdmcp: set_pars")
        self.assertEqual(self.text("undo_last", redo=True), "redone: tdmcp: set_pars")
        # TD adds 'Move Node' after some changes; it is folded into the real step
        self.env.ui.undo.undoStack.insert(0, "Move Node")
        self.assertEqual(self.text("undo_last"), "undone: tdmcp: set_pars")
        self.assertEqual(self.env.ui.undo.redoStack, ["tdmcp: set_pars", "Move Node", ])
        self.assertEqual(self.text("undo_last", redo=True), "redone: tdmcp: set_pars")
        self.assertEqual(self.env.ui.undo.undoStack[:2], ["Move Node", "tdmcp: set_pars"])
        self.assertEqual(self.text("undo_last", steps=3), "undone: tdmcp: set_pars; Create noise1")
        self.assertEqual(self.text("undo_last"), "nothing to undo")

    def test_undo_stops_before_steps_older_than_the_server(self):
        import sys
        from tdmcp_core.tools.common import undo_floor
        sys.__dict__.pop("_tdmcp_undo_floor", None)
        try:
            undo_floor(self.env, record=True)  # what the first request does: 2 steps exist already
            self.text("set_pars", path="noise1", pars={"amp": 2})
            text = self.text("undo_last", steps=5)
            self.assertTrue(text.startswith("undone: tdmcp: set_pars\nstopped before 'Create noise1'"), text)
            self.assertEqual(self.env.ui.undo.undoStack, ["Move Node", "Create noise1"])
            self.env.ui.undo.undo()  # the user undoes one of them by hand: the floor follows
            self.assertEqual(undo_floor(self.env), 1)
        finally:
            sys.__dict__.pop("_tdmcp_undo_floor", None)

    def test_navigate_and_extensions(self):
        self.assertIn("showing /project1/base1", self.text("navigate_to", path="base1/lfo1"))
        self.assertEqual(self.pane.owner.path, "/project1/base1")
        self.text("navigate_to", path="/project1", enter=True)
        self.assertEqual(self.pane.owner.path, "/project1")
        self.assertIn("re-initialized extensions of /project1/base1", self.text("reinit_extension", path="base1"))
        self.assertEqual(self.p1.op("base1").ext_inits, 1)


if __name__ == "__main__":
    unittest.main()
