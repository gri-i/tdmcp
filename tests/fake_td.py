"""A tiny stand-in for TouchDesigner's Python API, enough for unit tests."""

import enum
import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from tdmcp_core.env import Env  # noqa: E402


class PaneType(enum.Enum):
    NETWORKEDITOR = 1
    PANEL = 2


class FakeOP:
    def __init__(self, name, optype, parent=None, is_comp=False, errors="", warnings=""):
        self.name = name
        self.OPType = optype
        self._parent = parent
        self.isCOMP = is_comp
        self.children = []
        self.inputs = []
        self.bypass = False
        self.lock = False
        self.allowCooking = True
        self._errors = errors
        self._warnings = warnings
        self.selectedChildren = []
        self.currentChild = None
        if parent is not None:
            parent.children.append(self)

    @property
    def path(self):
        if self._parent is None:
            return "/"
        base = self._parent.path
        return (base if base != "/" else "") + "/" + self.name

    def parent(self):
        return self._parent

    def errors(self, recurse=False):
        return self._errors

    def warnings(self, recurse=False):
        return self._warnings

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


class FakePane:
    def __init__(self, pane_id, owner, pane_type=PaneType.NETWORKEDITOR):
        self.id = pane_id
        self.owner = owner
        self.type = pane_type


class FakePanes(list):
    current = None


class FakeUI:
    def __init__(self, panes, current=None):
        self.panes = FakePanes(panes)
        self.panes.current = current


class FakeApp:
    version = "2025"
    build = "33230"
    osName = "macOS"


class FakeProject:
    name = "dev.toe"
    folder = "/tmp/proj"


def make_world():
    """/project1 with noise1 -> blur1 -> null1, a COMP base1 with a child, and tdmcp."""
    root = FakeOP("", "root", is_comp=True)
    for name in ("local", "sys", "ui", "perform"):
        FakeOP(name, "baseCOMP", root, is_comp=True)
    project1 = FakeOP("project1", "containerCOMP", root, is_comp=True)
    noise = FakeOP("noise1", "noiseTOP", project1)
    blur = FakeOP("blur1", "blurTOP", project1, errors="bad input")
    null = FakeOP("null1", "nullTOP", project1)
    blur.inputs = [noise]
    null.inputs = [blur]
    base = FakeOP("base1", "baseCOMP", project1, is_comp=True)
    FakeOP("lfo1", "lfoCHOP", base)
    tdmcp = FakeOP("tdmcp", "baseCOMP", project1, is_comp=True)
    project1.selectedChildren = [noise, blur]
    project1.currentChild = blur

    def find(path):
        return root.op(path) if path != "/" else root

    pane = FakePane(1, project1)
    other = FakePane(2, base)
    ui = FakeUI([pane, other, FakePane(3, root, PaneType.PANEL)], current=pane)
    logged = []
    env = Env(
        op=find, ui=ui, app=FakeApp(), project=FakeProject(), PaneType=PaneType,
        root=tdmcp, config={"port": 40500, "local_only": True, "exec_python": True},
        log=lambda *row: logged.append(row),
    )
    env.logged = logged
    return env
