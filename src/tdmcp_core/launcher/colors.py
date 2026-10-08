"""Operator family colours for the launcher's rows, as in TouchDesigner's own OP menu.

The colours come from TouchDesigner itself (ui.colors, the theme the user has) when it names them; any
family it does not name keeps the default palette below. A row is drawn in a dark shade of its family's
colour so the white text stays readable; the selected row in a brighter one."""

BG = (0.075, 0.078, 0.082)
FIELD_BG = (0.105, 0.11, 0.115)

# TouchDesigner's default family colours (close to its OP menu)
DEFAULT = {
    "TOP": (0.50, 0.36, 0.65),
    "CHOP": (0.33, 0.58, 0.27),
    "SOP": (0.27, 0.43, 0.66),
    "POP": (0.72, 0.47, 0.20),
    "DAT": (0.66, 0.31, 0.53),
    "COMP": (0.47, 0.47, 0.47),
    "MAT": (0.66, 0.61, 0.25),
}
FAMILIES = tuple(DEFAULT)

# a colour name must say it is about operators too: 'top' alone may be the top of a pane
NODE_WORDS = {"node", "nodes", "op", "ops", "operator", "operators", "family", "families", "tile", "tiles"}

ROW_MIX = 0.32         # how much of the family colour a row gets
SELECTED_MIX = 0.72    # and the selected row
TITLE_MIX = 0.55       # the title while Create OP shows one family

_cache = {}


def mix(a, b, amount):
    return tuple(round(x + (y - x) * amount, 4) for x, y in zip(a, b))


def pick(names, get):
    """{family: (r, g, b)} from TouchDesigner's colour names: a name that has the family and an operator
    word (node, op, family, tile) among its words (split on '.', '_', ' '); the shortest such name wins. Families it does not name are left out."""
    found = {}
    for name in names:
        words = [w for w in str(name).replace("_", ".").replace(" ", ".").lower().split(".") if w]
        for family in FAMILIES:
            if family.lower() in words and NODE_WORDS.intersection(words):
                best = found.get(family)
                if best is None or len(str(name)) < len(best):
                    found[family] = str(name)
    colors = {}
    for family, name in found.items():
        try:
            value = tuple(float(v) for v in tuple(get(name))[:3])
        except Exception:
            continue
        if len(value) == 3:
            colors[family] = value
    return colors, found


def palette():
    """Family colours: TouchDesigner's where it names them, else the defaults. Read once per process."""
    if "palette" not in _cache:
        colors = dict(DEFAULT)
        try:
            import td  # only inside TouchDesigner
            table = td.ui.colors
            theirs, names = pick(list(table), lambda n: table[n])
            colors.update(theirs)
            _cache["names"] = names
        except Exception:
            _cache["names"] = {}
        _cache["palette"] = colors
    return _cache["palette"]


def sources():
    """Which ui.colors name each family's colour came from (empty: the defaults)."""
    palette()
    return dict(_cache.get("names") or {})


def row(family, selected, colors=None):
    """(background, text, detail) for a row of that family, or None for rows without one."""
    colors = colors or palette()
    base = colors.get(family)
    if base is None:
        return None
    if selected:
        return mix(BG, base, SELECTED_MIX), (1.0, 1.0, 1.0), (0.95, 0.95, 0.95)
    return mix(BG, base, ROW_MIX), (0.9, 0.91, 0.92), mix((0.62, 0.64, 0.66), base, 0.35)


def title(family, colors=None):
    """Title background for Create OP filtered to one family, or None."""
    colors = colors or palette()
    base = colors.get(family)
    return None if base is None else mix(FIELD_BG, base, TITLE_MIX)
