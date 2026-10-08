"""Start-up breadcrumbs for finding where TouchDesigner dies when faulthandler sees nothing (the crash is
in TD's own code, after Python returned). While ~/.tdmcp/trace.on exists, each step is appended to ~/.tdmcp/trace.log and flushed, so
the last line says what tdmcp did just before the crash. Also a switch to leave parts out:
~/.tdmcp/settings.json {"skip": ["frog", "wheel", ...]}."""

import json
import os
import time


def folder():
    return os.path.join(os.path.expanduser("~"), ".tdmcp")


def mark(step):
    """Only while ~/.tdmcp/trace.on exists."""
    try:
        if not os.path.exists(os.path.join(folder(), "trace.on")):
            return
        with open(os.path.join(folder(), "trace.log"), "a", encoding="utf-8") as fh:
            fh.write("%s pid %d %s\n" % (time.strftime("%H:%M:%S"), os.getpid(), step))
            fh.flush()
            os.fsync(fh.fileno())
    except Exception:
        pass


def skipped(part):
    try:
        with open(os.path.join(folder(), "settings.json"), encoding="utf-8") as fh:
            return part in (json.load(fh).get("skip") or [])
    except (OSError, ValueError, AttributeError):
        return False
