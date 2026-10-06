"""get_errors and perf_top: what is broken and what is slow."""

import time

from .. import console
from .common import clip, compile_errors, one_line, par_mode, resolve, walk

MAX_LISTED = 60
_fps_sample = {}  # last (absTime.frame, wall time) seen by perf_top, for a measured frame rate


def _operators(env, target, recursive):
    yield target
    if recursive and getattr(target, "isCOMP", False):
        yield from walk(env, target)


def get_errors(env, path=None, recursive=True, include_log=True):
    target = resolve(env, path)
    errors, warnings, broken = [], [], []
    checked = 0
    for operator in _operators(env, target, recursive):
        checked += 1
        try:
            err = operator.errors(recurse=False)
            warn = operator.warnings(recurse=False)
        except Exception:
            err, warn = "", ""
        label = "%s (%s)" % (operator.path, operator.OPType)
        details = compile_errors(operator) if "compile error" in (err or warn or "") else []
        details = "".join("\n      " + line for line in details)
        if err:
            errors.append("  %s: %s%s" % (label, one_line(err), details))
        elif warn:
            warnings.append("  %s: %s%s" % (label, one_line(warn), details))
        if not err:
            for par in operator.pars():
                if par_mode(par) == "EXPRESSION":
                    try:
                        par.eval()
                    except Exception as exc:
                        broken.append("  %s %s: %s -> %s: %s" % (
                            operator.path, par.name, par.expr, type(exc).__name__, exc))

    lines = ["checked %d operators under %s" % (checked, target.path)]
    for title, items in (("errors", errors), ("broken expressions", broken), ("warnings", warnings)):
        if items:
            lines.append("%s (%d):" % (title, len(items)))
            lines.extend(items[:MAX_LISTED])
            if len(items) > MAX_LISTED:
                lines.append("  … %d more" % (len(items) - MAX_LISTED))

    if include_log:
        buffer = console.get_buffer()
        if buffer is not None:
            groups = console.tracebacks(buffer.lines)
            if groups:
                since = time.strftime("%H:%M:%S", time.localtime(buffer.cleared_at))
                lines.append("script errors in the console since %s (%d kinds):" % (since, len(groups)))
                for message, location, count in groups[:15]:
                    lines.append("  x%d %s%s" % (count, message, ("  @ " + location) if location else ""))

    if len(lines) == 1:
        lines.append("no errors, warnings or broken expressions")
    return clip("\n".join(lines))


def _measured_fps(env):
    abs_time = env.absTime
    frame = getattr(abs_time, "frame", None)
    if frame is None:
        return None
    now = time.monotonic()
    previous = _fps_sample.get("last")
    _fps_sample["last"] = (frame, now)
    if previous is None:
        return None
    frames, seconds = frame - previous[0], now - previous[1]
    if seconds < 0.25 or seconds > 120:
        return None
    return frames / seconds


def perf_top(env, path=None, n=15):
    target = resolve(env, path)
    rows = []
    frame_now = getattr(env.absTime, "frame", None)
    for operator in _operators(env, target, True):
        if operator is target and getattr(target, "isCOMP", False):
            continue
        cpu = getattr(operator, "cpuCookTime", None)
        if cpu is None:
            cpu = getattr(operator, "cookTime", 0.0) or 0.0
        gpu = getattr(operator, "gpuCookTime", 0.0) or 0.0
        last = getattr(operator, "cookAbsFrame", None)
        stale = frame_now is not None and last is not None and frame_now - last > 30
        rows.append((float(cpu) + float(gpu), float(cpu), float(gpu), operator, stale))
    rows.sort(key=lambda row: -row[0])

    header = []
    rate = getattr(env.project, "cookRate", None)
    if rate is not None:
        header.append("target fps %s" % rate)
    step = getattr(env.absTime, "stepSeconds", None)
    if step:
        header.append("last frame %.1f ms (%.0f fps)" % (step * 1000.0, 1.0 / step))
    measured = _measured_fps(env)
    if measured is not None:
        header.append("average %.1f fps since the previous perf_top call" % measured)
    timeline = getattr(env.op("/"), "time", None)
    if timeline is not None and hasattr(timeline, "play"):
        header.append("timeline %s" % ("playing" if timeline.play else "PAUSED (nothing cooks per frame)"))

    active = [r for r in rows if not r[4]]
    idle = [r for r in rows if r[4]]
    lines = [", ".join(header),
             "%d operators under %s cook every frame, slowest first:" % (len(active), target.path),
             "cpu ms   gpu ms   path   type"]
    for total, cpu, gpu, operator, stale in active[:n]:
        lines.append("%7.3f  %7.3f   %s   %s" % (cpu, gpu, operator.path, operator.OPType))
    if active:
        lines.append("per-frame load of these: cpu %.2f ms, gpu %.2f ms" % (
            sum(r[1] for r in active), sum(r[2] for r in active)))
    if idle:
        lines.append("not cooking now (%d): their time is their last single cook, often the first one after "
                     "creation or a change; it is not a per-frame cost:" % len(idle))
        for total, cpu, gpu, operator, stale in idle[:max(3, n // 3)]:
            lines.append("%7.3f  %7.3f   %s   %s" % (cpu, gpu, operator.path, operator.OPType))
    return clip("\n".join(lines))


def register(reg):
    reg.tool(
        "get_errors",
        "Errors and warnings of operators, parameter expressions that fail to evaluate, and Python tracebacks "
        "seen in the console (grouped, with counts). Without path it checks the network the user is looking at "
        "(*here); use '/' for the whole project. Use clear_textport before reproducing a script error.",
        properties={
            "path": {"type": "string", "description": "Operator or COMP to check. Default: *here. '/' = whole project."},
            "recursive": {"type": "boolean", "default": True},
            "include_log": {"type": "boolean", "default": True, "description": "Add tracebacks from the console."},
        },
    )(get_errors)
    reg.tool(
        "perf_top",
        "Slowest operators by last cook time (CPU and GPU, ms), with the target FPS, the last frame time, the "
        "average FPS since the previous perf_top call and the timeline play state. Without path it profiles "
        "*here; '/' = whole project. Operators that did not cook in the last frames are listed apart: their time is "
        "a one-off cook (often the first after creation), not per-frame load.",
        properties={
            "path": {"type": "string", "description": "COMP to profile. Default: *here."},
            "n": {"type": "integer", "minimum": 1, "maximum": 100, "default": 15},
        },
    )(perf_top)
