"""alt + mouse wheel over a parameter in the parameter panel changes it: shift for a tenth of the step,
cmd/ctrl for ten times. TouchDesigner says which parameter is under the mouse (ui.rolloverPar); a Mouse In
CHOP counts the wheel; a CHOP Execute DAT calls turn(). Only plain numbers in constant mode change."""

NUMERIC = ("Float", "Int", "XY", "XYZ", "XYZW", "UV", "UVW", "WH", "RGB", "RGBA", "Integer")
MODS = ("alt", "shift", "ctrl", "cmd")


def held(rows):
    """{modifier: down} from Keyboard In DAT rows (key, pressed), oldest first."""
    state = {m: False for m in MODS}
    for key, pressed in rows:
        key = (key or "").lower()
        for m in MODS:
            if key in (m, "l" + m, "r" + m):
                state[m] = bool(pressed)
    return state


def step_of(par):
    style = str(getattr(par, "style", ""))
    if style in ("Int", "Integer"):
        return 1
    low, high = getattr(par, "normMin", None), getattr(par, "normMax", None)
    if low is not None and high is not None and high > low:
        return (high - low) / 100.0
    return 0.01


def new_value(par, ticks, mods):
    step = step_of(par)
    if mods.get("shift"):
        step = step / 10.0
    if mods.get("ctrl") or mods.get("cmd"):
        step = step * 10.0
    value = par.eval() + ticks * step
    if str(getattr(par, "style", "")) in ("Int", "Integer"):
        value = int(round(value))
    if getattr(par, "clampMin", False) and value < par.min:
        value = par.min
    if getattr(par, "clampMax", False) and value > par.max:
        value = par.max
    return value


def adjustable(par):
    from ..tools.common import par_mode
    return (par is not None and str(getattr(par, "style", "")) in NUMERIC and not getattr(par, "readOnly", False)
            and par_mode(par) == "CONSTANT")


def turn(comp, ticks):
    """A wheel move of ticks (signed) while TD is in front."""
    import td  # only inside TouchDesigner
    keys = comp.op("keys")
    rows = [(keys[i, "key"].val, keys[i, "state"].val == "1") for i in range(1, keys.numRows)] if keys else []
    mods = held(rows)
    if not mods["alt"] or not ticks:
        return None
    par = getattr(td.ui, "rolloverPar", None)
    if not adjustable(par):
        return None
    value = new_value(par, ticks, mods)
    par.val = value
    return par, value
