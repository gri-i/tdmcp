"""screenshot_top and snapshot: what operators look like, returned to the agent as pictures.

screenshot_top reads a TOP. snapshot shows any operator the way its viewer does: a TOP's image, a CHOP's
channels drawn as lines, a SOP's, POP's or Geometry COMP's geometry rendered from a 3/4 view framed on its
bounds, a DAT's text, and a panel COMP's panel through an OP Viewer TOP (which renders panels at once, but
not the other viewers). Several come back as one grid with the paths over each cell; perform=true adds
what the Perform window shows. Everything happens within the call, through helper operators inside the
tdmcp component."""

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


BACKGROUND = (0.11, 0.115, 0.12)
CHANNEL_COLORS = ((0.95, 0.35, 0.3), (0.3, 0.85, 0.45), (0.35, 0.55, 1.0), (0.95, 0.8, 0.25),
                  (0.8, 0.4, 0.95), (0.3, 0.85, 0.9), (0.95, 0.55, 0.2), (0.85, 0.85, 0.85))
MAX_CHANNELS = len(CHANNEL_COLORS)


def chop_graph(values, width, height):
    """Channels as lines, the way a CHOP viewer draws them: values [n_chans x n_samples], one colour per
    channel, a line at zero, a margin. TouchDesigner orientation (row 0 at the bottom), RGBA floats."""
    import numpy as np
    canvas = np.empty((height, width, 4), np.float32)
    canvas[:] = BACKGROUND + (1.0,)
    values = np.asarray(values, dtype=np.float64)[:MAX_CHANNELS]
    if values.size == 0:
        return canvas
    lo, hi = float(np.nanmin(values)), float(np.nanmax(values))
    if hi - lo < 1e-9:
        lo, hi = lo - 1.0, hi + 1.0
    margin = max(4, height // 12)

    def row_of(v):
        return np.clip(np.round(margin + (v - lo) / (hi - lo) * (height - 1 - 2 * margin)), 0, height - 1).astype(int)

    if lo < 0 < hi:
        canvas[row_of(0.0), :, :3] = (0.3, 0.31, 0.33)
    for index, channel in enumerate(values):
        samples = np.interp(np.linspace(0, len(channel) - 1, width), np.arange(len(channel)), channel) \
            if len(channel) > 1 else np.full(width, channel[0])
        rows = row_of(samples)
        color = CHANNEL_COLORS[index % len(CHANNEL_COLORS)]
        for x in range(width):
            previous = rows[x - 1] if x else rows[x]  # join to the previous column: steep parts stay solid
            low, high = min(rows[x], previous), max(rows[x], previous)
            canvas[max(0, low - 1):high + 2, x, :3] = color
    return canvas


def _over_background(array):
    """A render with transparent background over the viewer grey."""
    import numpy as np
    out = array.astype(np.float32).copy()
    alpha = out[:, :, 3:4]
    out[:, :, :3] = out[:, :, :3] + np.array(BACKGROUND, np.float32) * (1.0 - alpha)
    out[:, :, 3] = 1.0
    return out


def _render_geometry(env, target, width, height):
    """A SOP, POP or Geometry COMP rendered from above and to the side, framed on its bounds."""
    stage = env.root.op("snap3d")
    if stage is None:
        stage = env.root.create(env.optype("baseCOMP") or "baseCOMP", "snap3d")
        stage.nodeX, stage.nodeY = 1000, -450
        stage.comment = "tdmcp: renders SOPs, POPs and geometry for snapshot"
    geo = stage.op("geo") or stage.create(env.optype("geometryCOMP"), "geo")
    for child in list(geo.children):
        if child.name not in ("src_sop", "src_pop"):
            child.destroy()
    cam = stage.op("cam") or stage.create(env.optype("cameraCOMP"), "cam")
    light = stage.op("light") or stage.create(env.optype("lightCOMP"), "light")
    aim = stage.op("aim") or stage.create(env.optype("nullCOMP"), "aim")
    render = stage.op("render") or stage.create(env.optype("renderTOP"), "render")
    fam = family(target)
    if fam == "COMP":
        render.par.geometry = target.path
        bounded = target
    else:
        name, kind, par = ("src_pop", "selectPOP", "pop") if fam == "POP" else ("src_sop", "selectSOP", "sop")
        for other in ("src_sop", "src_pop"):
            if other != name and geo.op(other) is not None:
                geo.op(other).destroy()
        source = geo.op(name) or geo.create(env.optype(kind), name)
        setattr(source.par, par, target.path)
        source.display = source.render = True
        render.par.geometry = geo.path
        bounded = source
    try:
        target.cook(force=True)
        bounded.cook(force=True)
        bounds = bounded.computeBounds()
        center = [float(c) for c in bounds.center]
        size = max(float(v) for v in bounds.size) or 1.0
    except Exception:
        center, size = [0.0, 0.0, 0.0], 2.0
    aim.par.tx, aim.par.ty, aim.par.tz = center
    distance = size * 1.8
    cam.par.tx, cam.par.ty, cam.par.tz = center[0] + distance * 0.55, center[1] + distance * 0.45, center[2] + distance * 0.7
    cam.par.lookat = aim.path
    light.par.tx, light.par.ty, light.par.tz = center[0] + distance, center[1] + distance, center[2] + distance
    render.par.camera, render.par.lights = cam.path, light.path
    _custom_size(render, width, height)
    render.cook(force=True)
    return _over_background(render.numpyArray(delayed=False))


def _render_text(env, text, width, height):
    note = _helper_op(env, "dat_text", "textTOP", 600, -600, "tdmcp: a DAT's text for snapshot")
    _custom_size(note, width, height)
    note.par.text = text
    for name, value in (("fontsizex", 12), ("alignx", "left"), ("aligny", "top"), ("bgalpha", 1), ("wordwrap", False)):
        if hasattr(note.par, name):
            try:
                setattr(note.par, name, value)
            except Exception:
                pass
    for channel, value in zip("rgb", BACKGROUND):
        if hasattr(note.par, "bgcolor" + channel):
            setattr(note.par, "bgcolor" + channel, value)
    for name, value in (("positionx", 10), ("positiony", -10)):
        if hasattr(note.par, name):
            setattr(note.par, name, value)
    note.cook(force=True)
    return note.numpyArray(delayed=False).copy()


def _dat_text(target, lines=40):
    try:
        if getattr(target, "isTable", False):
            rows = [" | ".join(str(c.val) for c in target.row(i)) for i in range(min(target.numRows, lines))]
            return "\n".join(rows)
        return "\n".join(str(target.text).splitlines()[:lines])
    except Exception as exc:
        return "(cannot read %s: %s)" % (target.path, exc)


def _render(env, target, max_size):
    """(RGBA array in TouchDesigner's orientation, caption, the TOP holding it or None)."""
    fam = family(target)
    if fam == "TOP":
        width, height = target.width, target.height
        out_w, out_h = target_size(width, height, max_size)
        helper = _helper(env)
        helper.par.top = target.path
        _custom_size(helper, out_w, out_h)
        helper.cook(force=True)
        return None, "%s (%s) %dx%d" % (target.path, target.OPType, width, height), helper
    out_w, out_h = viewer_size(target, max_size)
    if fam == "CHOP":
        target.cook(force=True)
        values = target.numpyArray()
        names = [c.name for c in target.chans()][:MAX_CHANNELS]
        extra = target.numChans - len(names)
        caption = "%s (%s) %d channel(s), %d sample(s): %s%s" % (
            target.path, target.OPType, target.numChans, target.numSamples, ", ".join(names),
            " and %d more" % extra if extra > 0 else "")
        if values.size:
            caption += "; range %.4g .. %.4g" % (float(values.min()), float(values.max()))
        return chop_graph(values, out_w, out_h), caption, None
    if fam in ("SOP", "POP") or (fam == "COMP" and str(target.OPType) == "geometryCOMP"):
        return _render_geometry(env, target, out_w, out_h), "%s (%s) rendered" % (target.path, target.OPType), None
    if fam == "DAT":
        return _render_text(env, _dat_text(target), out_w, out_h), "%s (%s) text" % (target.path, target.OPType), None
    viewer = _helper_op(env, "viewer", "opviewerTOP", 400, -450, "tdmcp: an operator's viewer for snapshot")
    viewer.par.opviewer = target.path
    if hasattr(viewer.par, "allowpanel"):
        viewer.par.allowpanel = True
    _custom_size(viewer, out_w, out_h)
    viewer.cook(force=True)
    return None, "%s (%s) viewer" % (target.path, target.OPType), viewer


def _release(env):
    stage = env.root.op("snap3d")
    if stage is not None:
        for name, par in (("geo/src_sop", "sop"), ("geo/src_pop", "pop"), ("render", "geometry")):
            helper = stage.op(name)
            if helper is not None and hasattr(helper.par, par):
                setattr(helper.par, par, "")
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
            array, caption, top = _render(env, targets[0], max_size)
            data = top.saveByteArray(".png") if top is not None else _png_of(env, array)
            if not data:
                raise ToolError("TouchDesigner returned no image for %s" % targets[0].path)
            return image_result(base64.b64encode(bytes(data)).decode("ascii"), caption)
        cols, _rows = grid_shape(len(targets))
        cells, captions = [], []
        for index, target in enumerate(targets, 1):
            array, caption, top = _render(env, target, max_size)
            image = array if top is None else top.numpyArray(delayed=False).copy()
            cells.append((image, _label(env, "%d  %s" % (index, caption.split(";")[0][:90]), image.shape[1])))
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
