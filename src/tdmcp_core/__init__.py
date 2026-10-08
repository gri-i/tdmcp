"""tdmcp: MCP server that runs inside TouchDesigner.

The package never imports TouchDesigner's `td` module. Everything TD-specific
arrives through an `Env` object built by the Web Server DAT callbacks, so the
core can be tested with plain Python.
"""

VERSION = "1.3.0"
SERVER_NAME = "tdmcp"

# Oldest TouchDesigner build we support: 2025.32050 fixed a CPU regression in
# the Web Server DAT that 2025.31550 introduced.
MIN_BUILD = (2025, 32050)


def _crash_log():
    """If TouchDesigner dies inside a Python call, faulthandler writes where to ~/.tdmcp/fault.log.
    Once per TD process (the file stays open; it must not be closed while TD runs)."""
    import os
    import sys
    if sys.__dict__.get("_tdmcp_fault"):
        return
    try:
        import faulthandler
        folder = os.path.join(os.path.expanduser("~"), ".tdmcp")
        os.makedirs(folder, exist_ok=True)
        log = open(os.path.join(folder, "fault.log"), "a", encoding="utf-8")
        faulthandler.enable(file=log, all_threads=True)
        sys.__dict__["_tdmcp_fault"] = log
    except Exception:
        pass


_crash_log()
