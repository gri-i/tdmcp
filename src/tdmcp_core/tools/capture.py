"""screenshot_top and snapshot: what operators look like, returned to the agent as pictures.

screenshot_top reads a TOP. snapshot shows any operator as its viewer does (an OP Viewer TOP: a CHOP's
graph, a SOP's or POP's geometry, a DAT's text, a panel COMP's panel), several at once as one grid with
the paths written over each cell, and the Perform window's contents."""

import base64
import math
import sys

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


# -- snapshot -----------------------------------------------------------------------------------

MAX_ITEMS = 9
LABEL_H = 22
GRID_KEY = "_tdmcp_grid"
GRID_SCRIPT = (
    "def onCook(scriptOp):\n"
    "    import sys\n"
    "    array = sys.__dict__.get(%r)\n"
    "    if array is not None:\n"
    "        scriptOp.copyNumpyArray(array)\n"
    "    return\n" % GRID_KEY
)


def _helper_op(env, name, type_name, x, y, comment):
    helper = env.root.op(name)
    if helper is None:
        helper = env.root.create(env.optype(type_name) or type_name, name)
        helper.nodeX, helper.nodeY = x, y
        helper.comment = comment
    return helper


def _custom_size(top, width, height):
    top.par.outputresolution = "custom"
    top.par.resolutionw, top.par.resolutionh = width, height
    try:
        top.par.format = "rgba8fixed"
    except Exception:
        pass


def viewer_size(target, max_size):
    """Pixels for an operator's viewer: a panel keeps its proportions, everything else is 4:3."""
    width = height = None
    if getattr(target, "isPanel", False) and hasattr(target.par, "w"):
        try:
            width, height = float(target.par.w.eval()), float(target.par.h.eval())
        except Exception:
            width = height = None
    if not width or not height:
        width, height = 4.0, 3.0
    scale = float(max_size) / max(width, height)  # a viewer has no pixels of its own: fill max_size
    return max(1, int(round(width * scale))), max(1, int(round(height * scale)))


def _render(env, target, max_size):
    """(top that holds the picture, caption). TOPs are copied at their own proportions."""
    if family(target) == "TOP":
        width, height = target.width, target.height
        out_w, out_h = target_size(width, height, max_size)
        helper = _helper(env)
        helper.par.top = target.path
        _custom_size(helper, out_w, out_h)
        helper.cook(force=True)
        return helper, "%s (%s) %dx%d" % (target.path, target.OPType, width, height)
    out_w, out_h = viewer_size(target, max_size)
    viewer = _helper_op(env, "viewer", "opviewerTOP", 400, -450, "tdmcp: an operator's viewer for snapshot")
    viewer.par.opviewer = target.path
    if hasattr(viewer.par, "allowpanel"):
        viewer.par.allowpanel = True
    _custom_size(viewer, out_w, out_h)
    viewer.cook(force=True)
    return viewer, "%s (%s) viewer" % (target.path, target.OPType)


def _release(env):
    for name, par in (("shot", "top"), ("viewer", "opviewer")):
        helper = env.root.op(name)
        if helper is not None and hasattr(helper.par, par):
            setattr(helper.par, par, "")  # do not keep the targets cooking through the helpers


def grid_shape(count):
    cols = min(3, int(math.ceil(math.sqrt(count))))
    return cols, int(math.ceil(count / float(cols)))


def compose(cells, cols, background=(0.09, 0.09, 0.1, 1.0)):
    """One picture from [(image, label)] arrays in TouchDesigner's layout (row 0 at the bottom, RGBA
    floats). Each cell is its label strip above its image; cells fill rows left to right, top to bottom."""
    import numpy as np
    flip = [(np.flipud(image), np.flipud(label) if label is not None else None) for image, label in cells]
    cell_w = max(max(i.shape[1], l.shape[1] if l is not None else 0) for i, l in flip)
    cell_h = max(i.shape[0] + (l.shape[0] if l is not None else 0) for i, l in flip)
    rows = int(math.ceil(len(flip) / float(cols)))
    gap = 4
    canvas = np.empty((rows * cell_h + (rows - 1) * gap, cols * cell_w + (cols - 1) * gap, 4), dtype=np.float32)
    canvas[:] = background
    for index, (image, label) in enumerate(flip):
        top = (index // cols) * (cell_h + gap)
        left = (index % cols) * (cell_w + gap)
        y = top
        if label is not None:
            canvas[y:y + label.shape[0], left:left + label.shape[1]] = label[:, :, :4]
            y += label.shape[0]
        canvas[y:y + image.shape[0], left:left + image.shape[1]] = image[:, :, :4]
    return np.flipud(canvas).copy()


def _label(env, text, width):
    label = _helper_op(env, "label", "textTOP", 600, -450, "tdmcp: captions for snapshot grids")
    _custom_size(label, width, LABEL_H)
    label.par.text = text
    for name, value in (("fontsizex", 13), ("alignx", "left"), ("aligny", "center"), ("bgalpha", 1)):
        if hasattr(label.par, name):
            setattr(label.par, name, value)
    for channel, value in zip("rgb", (0.16, 0.17, 0.18)):
        if hasattr(label.par, "bgcolor" + channel):
            setattr(label.par, "bgcolor" + channel, value)
    if hasattr(label.par, "positionx"):
        label.par.positionx = 8
    label.cook(force=True)
    return label.numpyArray(delayed=False).copy()


def _png_of(env, array):
    grid = _helper_op(env, "grid", "scriptTOP", 800, -450, "tdmcp: the picture of a snapshot grid")
    script = env.root.op("grid_script")
    if script is None:
        script = _helper_op(env, "grid_script", "textDAT", 800, -600, "tdmcp: callbacks of the grid TOP")
    if script.text != GRID_SCRIPT:
        script.text = GRID_SCRIPT
    if grid.par.callbacks.eval() != script:
        grid.par.callbacks = script.name
    _custom_size(grid, array.shape[1], array.shape[0])
    sys.__dict__[GRID_KEY] = array
    try:
        grid.cook(force=True)
        return grid.saveByteArray(".png")
    finally:
        sys.__dict__.pop(GRID_KEY, None)


def perform_target(env):
    """What the Perform window shows."""
    path = getattr(env.project, "performWindowPath", None) or "/perform"
    window = env.op(path)
    if window is None or not hasattr(window.par, "winop"):
        raise ToolError("no Perform window found (%s)" % path)
    shown = window.par.winop.eval()
    if shown is None or isinstance(shown, str):
        shown = env.op(str(shown)) if shown else None
    if shown is None:
        raise ToolError("the Perform window %s shows nothing (its Operator parameter is empty)" % window.path)
    return shown


def snapshot(env, path=None, paths=None, perform=False, max_size=512):
    targets = resolve_many(env, path, paths) if (path or paths or not perform) else []
    if perform:
        targets.append(perform_target(env))
    if len(targets) > MAX_ITEMS:
        raise ToolError("at most %d operators per snapshot (got %d)" % (MAX_ITEMS, len(targets)))
    try:
        if len(targets) == 1:
            top, caption = _render(env, targets[0], max_size)
            data = top.saveByteArray(".png")
            if not data:
                raise ToolError("TouchDesigner returned no image for %s" % targets[0].path)
            return image_result(base64.b64encode(bytes(data)).decode("ascii"), caption)
        cols, _rows = grid_shape(len(targets))
        cells, captions = [], []
        for index, target in enumerate(targets, 1):
            top, caption = _render(env, target, max_size)
            image = top.numpyArray(delayed=False).copy()
            cells.append((image, _label(env, "%d  %s" % (index, caption), image.shape[1])))
            captions.append("%d: %s" % (index, caption))
        data = _png_of(env, compose(cells, cols))
    finally:
        _release(env)
    if not data:
        raise ToolError("TouchDesigner returned no image for the grid")
    return image_result(base64.b64encode(bytes(data)).decode("ascii"), "\n".join(captions))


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
    reg.tool(
        "snapshot",
        "Look at any operators the way their viewers show them: a TOP's image, a CHOP's channels as a graph, "
        "a SOP's or POP's geometry, a DAT's text, a panel COMP's panel. Several paths come back as one grid "
        "with numbered captions; perform=true adds what the Perform window shows. Each picture is at most "
        "max_size on its longer side. Without path or paths it uses *this.",
        properties={
            "path": {"type": "string", "description": "One operator, absolute or relative to *here."},
            "paths": {"type": "array", "items": {"type": "string"}, "description": "Up to 9 operators."},
            "perform": {"type": "boolean", "default": False, "description": "Include the Perform window."},
            "max_size": {"type": "integer", "minimum": 16, "maximum": 2048, "default": 512},
        },
    )(snapshot)
