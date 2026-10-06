"""Everything a tool may touch in TouchDesigner, passed in by the callbacks DAT."""


class Env:
    def __init__(self, op, ui, app, project, PaneType=None, root=None, config=None, log=None):
        self.op = op              # td op(): path -> OP or None
        self.ui = ui              # td ui: panes, undo, status
        self.app = app            # td app: version, build, osName
        self.project = project    # td project: name, folder
        self.PaneType = PaneType  # td PaneType enum
        self.root = root          # the tdmcp COMP itself
        self.config = config or {}
        self.log = log            # log(kind, name, ms, status) or None
