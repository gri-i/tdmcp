"""Recipes: generative networks checked on our TD build, described as code and built by insert_recipe.

A recipe module has NAME, SUMMARY, OPTIONS ({name: (default, description, choices or None)}),
OUTPUT (id of the TOP that shows the result), NOTES(options) -> [str], and steps(options) -> a list of
{"parent": "." or a node id from an earlier step, "clear": bool, "nodes": [...], "connections": [...]}
in build_network's format. Every recipe also takes w and h (output resolution).
"""

from . import audio, feedback, glsl_time, instancing, noise_displace, pops

COMMON = {
    "w": (1920, "output width in pixels", None),
    "h": (1080, "output height in pixels", None),
}
RECIPES = {m.NAME: m for m in (feedback, noise_displace, glsl_time, pops, instancing, audio)}


def options_of(recipe):
    merged = dict(COMMON)
    merged.update(recipe.OPTIONS)
    return merged
