"""screenshot_top: a TOP's image, downscaled, returned to the agent as a picture."""

import base64

from ..registry import ToolError, image_result
from .common import family, resolve_many

HELPER = "shot"


def _helper(env):
    helper = env.root.op(HELPER)
    if helper is None:
        helper = env.root.create(env.optype("selectTOP") or "selectTOP", HELPER)
        helper.nodeX, helper.nodeY = 200, -300
        helper.comment = "tdmcp: copies a TOP for screenshot_top"
    return helper


def target_size(width, height, max_size):
    if width <= 0 or height <= 0:
        raise ToolError("the TOP has no image yet (0x0); is it cooking?")
    scale = min(1.0, float(max_size) / max(width, height))
    return max(1, int(round(width * scale))), max(1, int(round(height * scale)))


def screenshot_top(env, path=None, max_size=512):
    target = resolve_many(env, path)[0]
    if family(target) != "TOP":
        raise ToolError("%s is a %s; screenshot_top only reads TOPs" % (target.path, target.OPType))
    width, height = target.width, target.height
    out_w, out_h = target_size(width, height, max_size)

    helper = _helper(env)
    helper.par.top = target.path
    helper.par.outputresolution = "custom"
    helper.par.resolutionw = out_w
    helper.par.resolutionh = out_h
    try:
        helper.par.format = "rgba8fixed"
    except Exception:
        pass
    try:
        helper.cook(force=True)
        data = helper.saveByteArray(".png")
    finally:
        helper.par.top = ""  # do not keep the target alive through the helper
    if not data:
        raise ToolError("TouchDesigner returned no image for %s" % target.path)
    caption = "%s (%s) %dx%d, shown at %dx%d" % (target.path, target.OPType, width, height, out_w, out_h)
    return image_result(base64.b64encode(bytes(data)).decode("ascii"), caption)


def register(reg):
    reg.tool(
        "screenshot_top",
        "Look at a TOP: returns its current image as a PNG, downscaled so the longer side is at most max_size. "
        "Use it after building or changing a network to check the result. Without path it uses *this.",
        properties={
            "path": {"type": "string", "description": "TOP path, absolute or relative to *here. Default: *this."},
            "max_size": {"type": "integer", "minimum": 16, "maximum": 2048, "default": 512},
        },
    )(screenshot_top)
