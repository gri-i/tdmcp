"""A small stand-in for TouchDesigner's Python API, enough for unit tests."""

import enum
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from tdmcp_core.env import Env  # noqa: E402

SUFFIXES = ("COMP", "CHOP", "TOP", "SOP", "DAT", "MAT", "POP")
MULTI_INPUT = ("compositeTOP", "glslTOP", "mergeCHOP")


class PaneType(enum.Enum):
    NETWORKEDITOR = 1
    PANEL = 2


class ParMode(enum.Enum):
    CONSTANT = 0
    EXPRESSION = 1
    EXPORT = 2
    BIND = 3


class FakePage:
    def __init__(self, name):
        self.name = name


class FakePar:
    def __init__(self, name, default, style="Float", page="Common", val=None, expr=None, evaluator=None,
                 menu=None, custom=False, low=None, high=None, clamp=False, help_text="", group=None,
                 labels=None, target=None):
        self.name = name
        self.label = name.capitalize()
        self.default = default
        self.val = default if val is None else val
        self.style = style
        self.page = FakePage(page)
        self.mode = ParMode.EXPRESSION if expr else ParMode.CONSTANT
        self.expr = expr or ""
        self.bindExpr = ""
        self._evaluator = evaluator
        self.menuNames = menu or []
        self.menuLabels = labels or [m.capitalize() for m in self.menuNames]
        self.parGroup = FakePage(group or name)
        self.target = target  # the operator a DAT/TOP/OP parameter points to
        self.pulses = 0
        self.pulse_calls = []  # (value, frames, seconds) of every .pulse()
        self.isCustom = custom
        self.min, self.max = low, high
        self.clampMin = self.clampMax = clamp
        self.help = help_text

    @property
    def isDefault(self):
        return self.mode == ParMode.CONSTANT and self.val == self.default

    def eval(self):
        if self.mode == ParMode.EXPRESSION:
            return self._evaluator() if self._evaluator else 0
        return self.target if self.target is not None else self.val

    def pulse(self, value=1, frames=0, seconds=0):
        self.pulses += 1
        self.pulse_calls.append((value, frames, seconds))

    def reset(self):
        self.mode = ParMode.CONSTANT
        self.val = self.default


class FakeParGroup(list):
    @property
    def name(self):
        return self[0].parGroup.name

    @property
    def val(self):
        return tuple(p.val for p in self)

    @val.setter
    def val(self, values):
        for par, value in zip(self, values):
            par.val = value


class FakeParGroups:
    def __init__(self, owner):
        self._owner = owner

    def __getattr__(self, name):
        pars = [p for p in self._owner._pars if p.parGroup.name == name]
        if not pars:
            raise AttributeError(name)
        return FakeParGroup(pars)


class FakeConnector:
    def __init__(self, owner, index, is_input):
        self.owner = owner
        self.index = index
        self.isInput = is_input

    @property
    def connections(self):
        if self.isInput:
            src = self.owner.inputs[self.index] if self.index < len(self.owner.inputs) else None
            return [src.outputConnectors[0]] if src is not None else []
        return [o.inputConnectors[o.inputs.index(self.owner)] for o in self.owner.outputs]

    def connect(self, target):
        if not self.isInput:
            (target if isinstance(target, FakeConnector) else target.inputConnectors[0]).connect(self.owner)
            return
        src = target.owner if isinstance(target, FakeConnector) else target
        if src.family != self.owner.family and self.owner.family != "COMP":
            raise RuntimeError("Cannot connect %s to %s" % (src.OPType, self.owner.OPType))
        while len(self.owner.inputs) <= self.index:
            self.owner.inputs.append(None)
        self.owner.inputs[self.index] = src

    def disconnect(self):
        inputs = self.owner.inputs
        if self.isInput and self.index < len(inputs):
            inputs[self.index] = None
            while inputs and inputs[-1] is None:
                inputs.pop()


class FakeParCollection:
    def __init__(self, owner):
        object.__setattr__(self, "_owner", owner)

    def __getattr__(self, name):
        for par in self._owner._pars:
            if par.name == name:
                return par
        raise AttributeError(name)

    def __setattr__(self, name, value):
        try:
            getattr(self, name).val = value
        except AttributeError:
            self._owner._pars.append(FakePar(name, value))


class FakeChan:
    def __init__(self, name, vals):
        self.name = name
        self.vals = vals


class FakeType:
    def __init__(self, name):
        self.__name__ = name


# Default parameters that a freshly created operator of a type gets.
TYPE_PARS = {
    "noiseTOP": lambda: [
        FakePar("type", "sparse", style="Menu", page="Noise", menu=["sparse", "alligator", "random"]),
        FakePar("period", 1.0, page="Noise", low=0.0, high=10.0, clamp=True, help_text="Size of the noise."),
        FakePar("amp", 1.0, page="Noise", low=0.0, high=1.0),  # slider range only, not clamped
        FakePar("resetpulse", False, style="Pulse", page="Noise"),
        FakePar("outputresolution", "useinput", style="Menu", page="Common", menu=["useinput", "custom"]),
        FakePar("resolutionw", 256, style="Int", page="Common", menu=["1280 720", "1920 1080"],  # presets
                group="resolution"),
        FakePar("resolutionh", 256, style="Int", page="Common", group="resolution"),
        FakePar("pageindex", 0, style="Int", page=""),  # internal, no page
    ],
    "levelTOP": lambda: [FakePar("brightness1", 1.0, page="Pre"), FakePar("opacity", 1.0, page="Post")],
    "nullTOP": lambda: [],
    "feedbackTOP": lambda: [FakePar("top", "", style="TOP", page="Feedback")],
    "compositeTOP": lambda: [FakePar("operand", "over", style="Menu", page="Composite",
                                     menu=["over", "add", "multiply"])],
    "glslTOP": lambda: [FakePar("pixeldat", "", style="DAT", page="GLSL"),
                        FakePar("computedat", "", style="DAT", page="GLSL")],
    "lfoCHOP": lambda: [FakePar("frequency", 1.0, page="LFO"),
                        FakePar("wavetype", "sine", style="Menu", page="LFO", menu=["sine", "square"])],
    "textDAT": lambda: [],
    "selectTOP": lambda: [
        FakePar("top", "", style="TOP", page="Select"),
        FakePar("outputresolution", "useinput", style="Menu", page="Common"),
        FakePar("resolutionw", 256, style="Int", page="Common", group="resolution"),
        FakePar("resolutionh", 256, style="Int", page="Common", group="resolution"),
        FakePar("format", "useinput", style="Menu", page="Common"),
    ],
    "baseCOMP": lambda: [],
}


class FakeOP:
    def __init__(self, name, optype, parent=None, is_comp=None, errors="", warnings="", pars=None):
        self.name = name
        self.OPType = optype
        self.family = next((s for s in SUFFIXES if optype.endswith(s)), "")
        self._parent = parent
        self.isCOMP = self.family == "COMP" if is_comp is None else is_comp
        self.children = []
        self.inputs = []
        self.docked = []
        self.dock = None
        self.bypass = False
        self.lock = False
        self.viewer = False
        self.allowCooking = True
        self.selected = False
        if self.family in ("SOP", "POP", "COMP"):
            self.display = self.render = False
        self.nodeX = self.nodeY = 0
        self.nodeWidth, self.nodeHeight = (160, 130) if self.family == "COMP" else (130, 90)
        self.parGroup = FakeParGroups(self)
        self.extensions = []
        self.ext_inits = 0
        self.comment = ""
        self._errors = errors
        self._warnings = warnings
        self._pars = list(pars or [])
        self.par = FakeParCollection(self)
        self.currentChild = None
        self.cpuCookTime = 0.0
        self.gpuCookTime = 0.0
        self.cookAbsFrame = 1000
        self.cooked = 0
        self.destroyed = False
        # family data
        self.text = ""
        self.isTable = False
        self.numRows = self.numCols = 0
        self._chans = []
        self.rate = 60.0
        self.width = self.height = 0
        if parent is not None:
            parent.children.append(self)

    # -- tree --
    @property
    def path(self):
        if self._parent is None:
            return "/"
        base = self._parent.path
        return (base if base != "/" else "") + "/" + self.name

    def parent(self):
        return self._parent

    @property
    def selectedChildren(self):
        return [c for c in self.children if c.selected]

    @property
    def current(self):
        return self._parent is not None and self._parent.currentChild is self

    @current.setter
    def current(self, value):
        if value and self._parent is not None:
            self._parent.currentChild = self

    @property
    def inputConnectors(self):
        count = len(self.inputs) + 1 if self.OPType in MULTI_INPUT else 1
        return [FakeConnector(self, i, True) for i in range(count)]

    @property
    def outputConnectors(self):
        return [FakeConnector(self, 0, False)]

    def initializeExtensions(self):
        self.ext_inits += 1
        return self.extensions

    @property
    def outputs(self):
        siblings = self._parent.children if self._parent is not None else []
        return [o for o in siblings if self in o.inputs]

    def op(self, rel):
        node = self
        for part in rel.split("/"):
            if part in ("", "."):
                continue
            if part == "..":
                node = node._parent
                continue
            node = next((c for c in node.children if c.name == part), None)
            if node is None:
                return None
        return node

    def create(self, optype, name=None):
        type_name = optype if isinstance(optype, str) else optype.__name__
        base = name or type_name[:-3].lower()
        name = base if name and self.op(base) is None else None
        number = 1
        while name is None:
            candidate = "%s%d" % (base.rstrip("0123456789"), number)
            name = candidate if self.op(candidate) is None else None
            number += 1
        made = FakeOP(name, type_name, self, pars=TYPE_PARS.get(type_name, lambda: [])())
        if type_name == "geometryCOMP":  # TD 2025 puts a torus POP into a new Geometry COMP
            torus = FakeOP("torus1", "torusPOP", made)
            torus.display = torus.render = True
        if type_name == "glslTOP":  # TD docks shader DATs to a new GLSL TOP
            for suffix, par in (("pixel", "pixeldat"), ("compute", "computedat")):
                dat = FakeOP("%s_%s" % (name, suffix), "textDAT", self)
                dat.dock = made
                dat.nodeY = -110
                made.docked.append(dat)
                getattr(made.par, par).val = dat.path
                getattr(made.par, par).target = dat
            info = FakeOP("%s_info" % name, "infoDAT", self)
            info.dock = made
            made.docked.append(info)

            def compile_shader(made=made, info=info):
                pixel = made.par.pixeldat.target
                if "oops" in pixel.text:
                    line = pixel.text[:pixel.text.index("oops")].count("\n") + 1
                    info.text = ("Pixel Shader Compile Results:\nERROR: %s:%d: 'oops' : undeclared identifier \n"
                                 "ERROR: 1 compilation errors.  No code generated.\n" % (pixel.path, line))
                    made._warnings = ("Warning: The GLSL Shader has compile errors (Use Info DAT to see details). "
                                      "(%s)" % made.path)
                else:
                    info.text = "Pixel Shader Compile Results:\nCompiled Successfully\n"
                    made._warnings = ""
            made._on_cook = compile_shader
        return made

    def destroy(self):
        self.destroyed = True
        if self._parent is not None:
            self._parent.children.remove(self)

    # -- state --
    def errors(self, recurse=False):
        return self._errors

    def warnings(self, recurse=False):
        return self._warnings

    def pars(self, *patterns):
        return list(self._pars)

    def chans(self):
        return list(self._chans)

    @property
    def numChans(self):
        return len(self._chans)

    @property
    def numSamples(self):
        return len(self._chans[0].vals) if self._chans else 0

    def cook(self, force=False):
        self.cooked += 1
        if getattr(self, "_on_cook", None):
            self._on_cook()

    def saveByteArray(self, filetype):
        return bytearray(b"\x89PNG\r\n\x1a\nfake")


class FakePane:
    def __init__(self, pane_id, owner, pane_type=PaneType.NETWORKEDITOR):
        self.id = pane_id
        self.owner = owner
        self.type = pane_type
        self.homes = []

    def home(self, zoom=True, op=None):
        self.homes.append(("home", zoom, op.path if op is not None else None))

    def homeSelected(self, zoom=True):
        self.homes.append(("selected", zoom))


class FakePanes(list):
    current = None


class FakeUndo:
    def __init__(self):
        self.calls = []
        self.undoStack = ["Move Node", "Create noise1"]  # newest first, as in TD
        self.redoStack = []

    def startBlock(self, name):
        self.calls.append(("start", name))
        self.undoStack.insert(0, name)

    def endBlock(self):
        self.calls.append(("end",))

    def undo(self):
        self.calls.append(("undo",))
        self.redoStack.insert(0, self.undoStack.pop(0))

    def redo(self):
        self.calls.append(("redo",))
        self.undoStack.insert(0, self.redoStack.pop(0))


class FakeUI:
    def __init__(self, panes, current=None):
        self.panes = FakePanes(panes)
        self.panes.current = current
        self.undo = FakeUndo()


class FakeApp:
    version = "2025"
    build = "33230"
    osName = "macOS"


class FakeProject:
    name = "dev.toe"
    folder = "/tmp/proj"
    cookRate = 60


class FakeAbsTime:
    frame = 1000
    seconds = 16.6
    stepSeconds = 1 / 30.0


class FakeTime:
    play = True


def make_world():
    """/project1: noise1 -> blur1 -> null1, level1 with a broken expression, script1, table1,
    base1 with lfo1, and the tdmcp component."""
    root = FakeOP("", "root", is_comp=True)
    root.time = FakeTime()
    for name in ("local", "sys", "ui", "perform"):
        FakeOP(name, "baseCOMP", root)
    project1 = FakeOP("project1", "containerCOMP", root)

    noise = FakeOP("noise1", "noiseTOP", project1, pars=[
        FakePar("type", "sparse", style="Menu", page="Noise", val="random", menu=["sparse", "random"]),
        FakePar("amp", 1.0, page="Noise", val=1.5),
        FakePar("period", 1.0, page="Noise", expr="absTime.seconds*0.1", evaluator=lambda: 1.66),
        FakePar("seed", 1.0, page="Noise"),
        FakePar("resetpulse", False, style="Pulse", page="Noise", val=True),
    ])
    noise.width, noise.height = 1280, 720
    noise.cpuCookTime = 0.5

    blur = FakeOP("blur1", "blurTOP", project1, errors="bad input")
    blur.inputs = [noise]
    blur.cpuCookTime, blur.gpuCookTime = 2.0, 1.0
    null = FakeOP("null1", "nullTOP", project1)
    null.inputs = [blur]
    null.cookAbsFrame = 100  # idle

    def broken():
        raise AttributeError("'NoneType' object has no attribute 'x'")

    level = FakeOP("level1", "levelTOP", project1, pars=[
        FakePar("brightness1", 1.0, page="Pre", expr="op('nope').x", evaluator=broken),
    ])
    level.inputs = [null]

    script = FakeOP("script1", "textDAT", project1)
    script.text = "def onCook(scriptOp):\n    value = foo_bar\n    return value\n"
    table = FakeOP("table1", "tableDAT", project1)
    table.isTable = True
    table.text = "name\tvalue\nspeed\t0.5\n"
    table.numRows, table.numCols = 2, 2

    base = FakeOP("base1", "baseCOMP", project1)
    lfo = FakeOP("lfo1", "lfoCHOP", base)
    lfo._chans = [FakeChan("chan1", [i / 100.0 for i in range(600)]), FakeChan("chan2", [1.0] * 600)]

    tdmcp = FakeOP("tdmcp", "baseCOMP", project1)
    noise.selected = blur.selected = True
    project1.currentChild = blur
    for operator, x, y in ((noise, 0, 0), (blur, 200, 0), (null, 400, 0), (level, 600, 0), (script, 0, -200),
                           (table, 200, -200), (base, 400, -200), (tdmcp, -400, 200)):
        operator.nodeX, operator.nodeY = x, y

    def find(path):
        return root.op(path) if path != "/" else root

    pane = FakePane(1, project1)
    other = FakePane(2, base)
    ui = FakeUI([pane, other, FakePane(3, root, PaneType.PANEL)], current=pane)
    logged = []
    td_globals = {name: FakeType(name) for name in set(TYPE_PARS) | {"lfoCHOP", "textDAT", "tableDAT"}}
    td_globals["ParMode"] = ParMode
    env = Env(
        op=find, ui=ui, app=FakeApp(), project=FakeProject(), PaneType=PaneType,
        root=tdmcp, config={"port": 40500, "local_only": True, "exec_python": True},
        log=lambda *row: logged.append(row), td_globals=td_globals, absTime=FakeAbsTime(),
    )
    env.logged = logged
    return env
