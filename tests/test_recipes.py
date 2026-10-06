"""Stage 4: recipes and insert_recipe. The real parameter names are checked live in TD; here the fake TD
learns the names each recipe uses, so these tests cover the mechanics: options, steps, COMP, output."""

import copy
import unittest

import fake_td
from fake_td import FakePar, make_world

from tdmcp_core.recipes import RECIPES, options_of  # noqa: E402
from tdmcp_core.server import Server
from tdmcp_core.tools import inspect as inspect_tools


def teach_fake_td():
    """Give the fake TD every operator type and parameter the recipes use."""
    for recipe in RECIPES.values():
        defaults = {k: v[0] for k, v in options_of(recipe).items()}
        variants = [defaults]
        for key, (_default, _text, choices) in recipe.OPTIONS.items():
            variants += [dict(defaults, **{key: c}) for c in choices or ()]
        for options in variants:
            for step in recipe.steps(options):
                for node in step["nodes"]:
                    _teach(node)


def _teach(node):
    known = fake_td.TYPE_PARS.get(node["type"])
    pars = {p.name: p for p in known()} if known else {}
    for name, value in (node.get("pars") or {}).items():
        if name in pars:
            par = pars[name]
            if par.style == "Menu" and isinstance(value, str) and value not in par.menuNames:
                par.menuNames.append(value)
                par.menuLabels.append(value.capitalize())
            continue
        if isinstance(value, list):  # a parameter group such as resolution
            for index, suffix in enumerate(("w", "h") if name == "resolution" else ("x", "y", "z")):
                pars[name + suffix] = FakePar(name + suffix, 0, style="Float", page="P", group=name)
            continue
        if isinstance(value, dict):
            value = 0
        style = "Toggle" if isinstance(value, bool) else "Str" if isinstance(value, str) else "Float"
        pars[name] = FakePar(name, value if style != "Str" else "", style=style, page="P")
    frozen = list(pars.values())
    fake_td.TYPE_PARS[node["type"]] = lambda frozen=frozen: copy.deepcopy(frozen)


class RecipeTests(unittest.TestCase):
    def setUp(self):
        self.saved = dict(fake_td.TYPE_PARS)
        self.addCleanup(self.restore)
        teach_fake_td()
        for extra in ("baseCOMP", "outTOP", "torusPOP"):
            fake_td.TYPE_PARS.setdefault(extra, lambda: [])
        self.env = make_world()
        self.server = Server()
        inspect_tools._info_cache.clear()
        self.p1 = self.env.op("/project1")

    def restore(self):
        fake_td.TYPE_PARS.clear()
        fake_td.TYPE_PARS.update(self.saved)

    def call(self, **args):
        res = self.server.registry.call("insert_recipe", args, self.env)
        return res["isError"], res["content"][0]["text"]

    def test_catalogue(self):
        err, text = self.call()
        self.assertFalse(err)
        for name in ("feedback", "noise_displace", "glsl_time", "pops", "instancing", "audio"):
            self.assertIn("- %s:" % name, text)
        self.assertIn("source = 'device' [device|file|stream|ndi|movie|oscillator]", text)

    def test_every_recipe_builds(self):
        for name in RECIPES:
            # the editor moves into each new COMP, so name the parent instead of relying on *here
            err, text = self.call(name=name, parent="/project1")
            self.assertFalse(err, text)
            comp = self.p1.op(name)
            self.assertIsNotNone(comp, name)
            out = comp.op(RECIPES[name].OUTPUT)
            self.assertEqual(comp.op("out1").inputs, [out])
            self.assertIn("output: %s" % out.path, text)

    def test_geometry_steps_replace_the_default_torus(self):
        err, text = self.call(name="pops", options={"w": 1280, "h": 720, "detail": 50})
        self.assertFalse(err, text)
        geo = self.p1.op("pops/geo")
        self.assertEqual([c.name for c in geo.children], ["grid", "warp", "surface"])
        self.assertTrue(geo.op("surface").render)
        self.assertEqual(self.p1.op("pops/render").par.geometry.val, "/project1/pops/geo")
        self.assertEqual(self.p1.op("pops/render").par.resolutionw.val, 1280)
        self.assertEqual(self.env.ui.undo.calls, [("start", "tdmcp: insert_recipe"), ("end",)])

    def test_audio_sources_and_options(self):
        err, text = self.call(name="audio", options={"source": "ndi"})
        self.assertFalse(err, text)
        self.assertEqual(self.p1.op("audio/src").OPType, "audiondiCHOP")
        self.assertEqual(self.p1.op("audio/src").par.ndiintop.val, "/project1/audio/ndi_in")
        self.assertIn("pick the NDI source", text)
        self.assertIn("op('/project1/audio/drive')[0]", self.p1.op("audio/vis").par.amp.expr)
        err, text = self.call(name="audio", options={"source": "radio"})
        self.assertIn("source must be one of device, file", text)
        err, text = self.call(name="audio", options={"volume": 1})
        self.assertIn("unknown option(s) for audio: volume", text)
        err, text = self.call(name="audio", options={"source": "file"}, dry_run=True)
        self.assertIn("create src audiofileinCHOP: pars file, repeat", text)
        self.assertIsNone(self.p1.op("audio1"))

    def test_non_commercial_resolution_cap(self):
        self.env.td_globals["licenses"] = type("L", (), {"isNonCommercial": True})()
        err, text = self.call(name="glsl_time")
        self.assertIn("1920x1080 became 1280x720", text)
        self.assertEqual(self.p1.op("glsl_time/shader").par.resolutionw.val, 1280)
        err, text = self.call(name="glsl_time", options={"w": 1080, "h": 1920}, dry_run=True)
        self.assertIn("'w': 720, 'h': 1280", text)

    def test_unknown(self):
        err, text = self.call(name="lava")
        self.assertTrue(err)
        self.assertIn("recipes: feedback", text)


if __name__ == "__main__":
    unittest.main()


class HintsTests(unittest.TestCase):
    def setUp(self):
        self.env = make_world()
        self.server = Server()

    def call(self, **args):
        res = self.server.registry.call("get_hints", args, self.env)
        return res["isError"], res["content"][0]["text"]

    def test_topics_and_reading(self):
        err, text = self.call()
        self.assertFalse(err)
        lines = text.splitlines()
        self.assertTrue(lines[1].startswith("- basics"))
        for topic in ("feedback", "noise", "glsl", "pops", "instancing", "audio"):
            self.assertIn("- " + topic + " —", text)
        err, text = self.call(topic="glsl, audio")
        self.assertIn("# glsl", text)
        self.assertIn("# audio", text)
        err, text = self.call(topic="lava")
        self.assertTrue(err)
        self.assertIn("topics: basics, feedback", text)

    def test_every_recipe_has_a_topic_that_names_it(self):
        _err, everything = self.call(topic="basics,feedback,noise,glsl,pops,instancing,audio")
        for name in RECIPES:
            self.assertIn("insert_recipe name=%s" % name, everything)
