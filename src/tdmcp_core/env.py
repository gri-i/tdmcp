"""Everything a tool may touch in TouchDesigner, passed in by the callbacks DAT."""


def td_module():
    """TouchDesigner's own `td` module, or None outside TD (tests)."""
    try:
        import td  # noqa: F401  (exists only inside TouchDesigner)
        return td
    except ImportError:
        return None


class Env:
    def __init__(self, op, ui, app, project, PaneType=None, root=None, config=None, log=None,
                 td_globals=None, absTime=None, families=None):
        self.op = op              # td op(): path -> OP or None
        self.ui = ui              # td ui: panes, undo, status
        self.app = app            # td app: version, build, osName
        self.project = project    # td project: name, folder, cookRate
        self.PaneType = PaneType  # td PaneType enum
        self.root = root          # the tdmcp COMP itself
        self.config = config or {}
        self.log = log            # log(kind, name, ms, status) or None
        self.td_globals = td_globals or {}  # names a DAT script sees: op classes, ParMode, tdu...
        self.absTime = absTime if absTime is not None else self.lookup("absTime")
        self.families = families if families is not None else self.lookup("families")

    def lookup(self, name):
        """A TouchDesigner global such as 'noiseTOP', 'ParMode' or 'absTime', or None."""
        if name in self.td_globals:
            return self.td_globals[name]
        td = td_module()
        return getattr(td, name, None) if td is not None else None

    def optype(self, name):
        """Operator class for a type name such as 'noiseTOP', or None."""
        return self.lookup(name)
