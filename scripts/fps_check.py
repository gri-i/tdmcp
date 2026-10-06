#!/usr/bin/env python3
"""Does tdmcp cost FPS? Measures TouchDesigner's average FPS with no calls, then while calls keep coming.

  scripts/fps_check.py            # 20 s quiet, 20 s of calls
  scripts/fps_check.py 30         # 30 s each

Read-only calls only (get_context, list_ops, get_errors), so the project is not changed.
Run it on the scene you care about: the comparison counts, not the absolute FPS.
"""

import re
import statistics
import sys
import time

sys.path.insert(0, __import__("os").path.dirname(__file__))
from mcp import call  # noqa: E402

CALLS = [("get_context", {}), ("list_ops", {"path": "/project1", "depth": 1}), ("get_errors", {"path": "/project1"})]
FPS = re.compile(r"average ([0-9.]+) fps")
TARGET = re.compile(r"target fps ([0-9.]+)")


def text(name, args):
    out = call(name, args)
    if "error" in out:
        raise SystemExit("RPC error from %s: %s" % (name, out["error"]))
    return "\n".join(i.get("text", "") for i in out["result"]["content"])


def sample():
    """Average FPS since the previous perf_top call (perf_top starts a new window each time)."""
    found = FPS.search(text("perf_top", {"path": "/", "n": 1}))
    return float(found.group(1)) if found else None


def main():
    seconds = float(sys.argv[1]) if len(sys.argv) > 1 else 20.0
    head = text("perf_top", {"path": "/", "n": 1})
    target = TARGET.search(head)
    print("target fps:", target.group(1) if target else "?")

    time.sleep(1.0)
    sample()  # start the quiet window
    time.sleep(seconds)
    quiet = sample()
    print("no calls:   %s fps over %.0f s" % (quiet, seconds))

    latencies, end, i = [], time.monotonic() + seconds, 0
    while time.monotonic() < end:
        name, args = CALLS[i % len(CALLS)]
        started = time.monotonic()
        text(name, args)
        latencies.append((time.monotonic() - started) * 1000.0)
        i += 1
    busy = sample()
    rate = len(latencies) / seconds
    print("with calls: %s fps over %.0f s, %d calls (%.1f per second), median %.0f ms, slowest %.0f ms" % (
        busy, seconds, len(latencies), rate, statistics.median(latencies), max(latencies)))
    if quiet and busy:
        drop = quiet - busy
        print("difference: %.1f fps (%.0f%%)" % (drop, 100.0 * drop / quiet))
        print("verdict:", "OK, calls do not cost noticeable FPS" if drop <= max(2.0, 0.05 * quiet)
              else "FPS drops while calls come in")


if __name__ == "__main__":
    main()
