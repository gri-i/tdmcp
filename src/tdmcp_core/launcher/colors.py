"""Operator family colours for the launcher's rows, as in TouchDesigner's own OP menu.

The colours come from TouchDesigner itself (ui.colors, the theme the user has) when it names them; any
family it does not name keeps the default palette below. A row is drawn in a dark shade of its family's
colour so the white text stays readable; the selected row in a brighter one."""

BG = (0.075, 0.078, 0.082)
FIELD_BG = (0.105, 0.11, 0.115)

# TouchDesigner's default theme (ui.colors['TOP'] ... in 2025.32820)
DEFAULT = {
    "TOP": (0.41, 0.36, 0.575),
    "CHOP": (0.385, 0.55, 0.275),
    "SOP": (0.29, 0.5, 0.7),
    "POP": (0.315, 0.305, 0.75),
    "DAT": (0.575, 0.36, 0.5),
    "COMP": (0.19, 0.19, 0.19),
    "MAT": (0.625, 0.58, 0.28),
}
FAMILIES = tuple(DEFAULT)

# a colour name must say it is about operators too: 'top' alone may be the top of a pane
NODE_WORDS = {"node", "nodes", "op", "ops", "operator", "operators", "family", "families", "tile", "tiles"}

MIN_BRIGHT = 0.45      # COMP is nearly black in TD's theme: lift dark colours so the row still shows

SATURATION = 1.35      # TD's theme colours are muted; rows get them richer
ROW_MIX = 0.62         # how much of the family colour a row gets
SELECTED_LIGHTEN = 0.18  # the selected row: the full colour, a little lighter
TITLE_MIX = 0.85       # the title while Create OP shows one family

_cache = {}


def mix(a, b, amount):
    return tuple(round(x + (y - x) * amount, 4) for x, y in zip(a, b))


def pick(names, get):
    """{family: (r, g, b)} from TouchDesigner's colour names: a name that has the family and an operator
    word (node, op, family, tile) among its words (split on '.', '_', ' '); the shortest such name wins. Families it does not name are left out."""
    found = {}
    names = list(names)
    for family in FAMILIES:  # TD names them by the family itself: ui.colors['TOP']
        if family in names:
            found[family] = family
    for name in names:
        words = [w for w in str(name).replace("_", ".").replace(" ", ".").lower().split(".") if w]
        for family in FAMILIES:
            if family not in found.values() and family.lower() in words and NODE_WORDS.intersection(words):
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


def saturate(color, factor=SATURATION):
    """The same hue and brightness, further from grey."""
    import colorsys
    h, s, v = colorsys.rgb_to_hsv(*color)
    return tuple(round(c, 4) for c in colorsys.hsv_to_rgb(h, min(1.0, s * factor), v))


def visible(color):
    """A dark colour lifted (same hue) until its brightest channel reaches MIN_BRIGHT."""
    top = max(color)
    if top >= MIN_BRIGHT:
        return color
    if top <= 0:
        return (MIN_BRIGHT,) * 3
    return tuple(round(c * MIN_BRIGHT / top, 4) for c in color)


def row(family, selected, colors=None):
    """(background, text, detail) for a row of that family, or None for rows without one."""
    colors = colors or palette()
    base = colors.get(family)
    if base is None:
        return None
    base = saturate(visible(base))
    if selected:
        return mix(base, (1.0, 1.0, 1.0), SELECTED_LIGHTEN), (1.0, 1.0, 1.0), (1.0, 1.0, 1.0)
    return mix(BG, base, ROW_MIX), (0.95, 0.96, 0.97), mix((0.85, 0.86, 0.87), base, 0.25)


def title(family, colors=None):
    """Title background for Create OP filtered to one family, or None."""
    colors = colors or palette()
    base = colors.get(family)
    return None if base is None else mix(FIELD_BG, saturate(visible(base)), TITLE_MIX)
