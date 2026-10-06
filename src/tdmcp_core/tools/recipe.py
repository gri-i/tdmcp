"""insert_recipe: build a checked generative network (a recipe) into its own COMP."""

from ..recipes import RECIPES, options_of
from ..registry import ToolError
from .build import Plan, summary
from .common import clip, destroy, resolve_comp, show, undo_block
from .layout import free_origin, move


def _catalogue():
    lines = ["recipes (insert_recipe name=..., options={...}); every recipe also takes w, h (default 1920x1080):"]
    for recipe in RECIPES.values():
        lines.append("- %s: %s" % (recipe.NAME, recipe.SUMMARY))
        for key, (default, text, choices) in recipe.OPTIONS.items():
            pick = (" [%s]" % "|".join(choices)) if choices else ""
            lines.append("    %s = %r%s — %s" % (key, default, pick, text))
    return "\n".join(lines)


def _options(recipe, given):
    known = options_of(recipe)
    unknown = sorted(set(given or {}) - set(known))
    if unknown:
        raise ToolError("unknown option(s) for %s: %s; options: %s" % (
            recipe.NAME, ", ".join(unknown), ", ".join(known)))
    chosen = {}
    for key, (default, _text, choices) in known.items():
        value = (given or {}).get(key, default)
        if choices and value not in choices:
            raise ToolError("%s must be one of %s" % (key, ", ".join(choices)))
        if isinstance(default, (int, float)) and not isinstance(default, bool):
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise ToolError("%s must be a number" % key)
        chosen[key] = value
    if chosen["w"] < 1 or chosen["h"] < 1:
        raise ToolError("w and h must be positive")
    return chosen


NON_COMMERCIAL_MAX = 1280


def _fit_license(env, chosen):
    """Non-Commercial TD caps textures at 1280 px a side: scale w x h down, keeping the aspect. Returns a note."""
    licenses = env.lookup("licenses")
    w, h = int(chosen["w"]), int(chosen["h"])
    if not getattr(licenses, "isNonCommercial", False) or max(w, h) <= NON_COMMERCIAL_MAX:
        return None
    scale = NON_COMMERCIAL_MAX / float(max(w, h))
    chosen["w"], chosen["h"] = max(2, int(round(w * scale / 2)) * 2), max(2, int(round(h * scale / 2)) * 2)
    return "Non-Commercial TD limits textures to %d px a side: %dx%d became %dx%d" % (
        NON_COMMERCIAL_MAX, w, h, chosen["w"], chosen["h"])


def insert_recipe(env, name=None, parent=None, options=None, dry_run=False, navigate=True):
    if not name:
        return _catalogue()
    recipe = RECIPES.get(name)
    if recipe is None:
        raise ToolError("no recipe '%s'; recipes: %s" % (name, ", ".join(RECIPES)))
    chosen = _options(recipe, options)
    license_note = _fit_license(env, chosen)
    steps = recipe.steps(chosen)
    plans = []
    for step in steps:
        plan = Plan(env, None, step["nodes"], step.get("connections"), False)
        plan.check()
        plans.append((step, plan))
    if dry_run:
        lines = ["%s (dry run, nothing changed), options %s:" % (recipe.NAME, chosen)]
        for step, plan in plans:
            where = step.get("parent") or "the new COMP"
            lines.append("in %s:" % where)
            lines.extend(plan.describe().splitlines()[1:])
        return "\n".join(lines)

    host = resolve_comp(env, parent)
    refs, done, wired = {}, [], []
    with undo_block(env, "insert_recipe"):
        try:
            x, top = free_origin(host)
            comp = host.create(env.optype("baseCOMP"), recipe.NAME)
            move(comp, x, top - (getattr(comp, "nodeHeight", 0) or 130))
            comp.comment = "tdmcp recipe %s: %s" % (recipe.NAME, recipe.SUMMARY)
            for step, plan in plans:
                target = comp if step.get("parent") in (None, ".") else refs[step["parent"]]
                if step.get("clear"):
                    for child in list(target.children):
                        destroy(child)
                plan.parent = target
                step_done, step_wired = plan.execute(refs)
                done.extend(step_done)
                wired.extend(step_wired)
            output = refs[recipe.OUTPUT]
            out_top = comp.create(env.optype("outTOP"), "out1")
            out_top.inputConnectors[0].connect(output)
            move(out_top, output.nodeX + 200, output.nodeY)
        except Exception as exc:
            raise ToolError("insert_recipe stopped while %s: %s\nwhat was done so far is one undo step: "
                            "undo_last reverts it" % (plans[-1][1].step if plans else "start", exc))

    lines = ["built recipe %s in %s (options %s), one undo step:" % (recipe.NAME, comp.path, chosen)]
    lines.extend(summary(done, wired))
    if license_note:
        lines.append("note: " + license_note)
    lines.extend("note: " + n for n in recipe.NOTES(chosen))
    lines.append("output: %s (also the COMP's output connector via out1)" % output.path)
    if navigate:
        line = show(env, [made for _n, made, _c in done if made.parent().path == comp.path])
        if line:
            lines.append(line)
    lines.append("next: get_errors on %s, then screenshot_top on %s" % (comp.path, output.path))
    return clip("\n".join(lines))


def register(reg):
    reg.tool(
        "insert_recipe",
        "Build a checked generative network (feedback, noise displace, GLSL with time, POPs, instancing, "
        "audio-reactive with any TD audio source) into its own COMP, one undo step, shown in the editor. "
        "Without name it lists recipes and their options. Start from a recipe, then adjust with set_pars, "
        "set_dat_text and build_network.",
        properties={
            "name": {"type": "string", "description": "Recipe name; omit to list them."},
            "parent": {"type": "string", "description": "Where to put the recipe's COMP. Default: *here."},
            "options": {"type": "object", "description": "Recipe options, e.g. {\"w\": 1280, \"h\": 720}."},
            "dry_run": {"type": "boolean", "default": False},
            "navigate": {"type": "boolean", "default": True},
        },
        read_only=False,
    )(insert_recipe)
