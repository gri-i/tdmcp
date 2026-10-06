"""Fuzzy matching by word pieces: 'a de ou' finds audiodeviceoutCHOP."""

FAMILIES = ("TOP", "CHOP", "SOP", "POP", "DAT", "COMP", "MAT")


def family_of(type_name):
    for suffix in FAMILIES:
        if type_name.endswith(suffix):
            return suffix
    return ""


def piece_score(text, pieces):
    """Lower is better; None when the pieces do not all appear in this order.

    Each piece must be found after the previous one. Gaps cost, a first piece at the start is cheap,
    and shorter names win ties."""
    text = text.lower()
    position, score = 0, 0
    for index, piece in enumerate(pieces):
        found = text.find(piece, position)
        if found < 0:
            return None
        gap = found - position
        score += gap * (3 if index == 0 else 1)
        position = found + len(piece)
    return score * 100 + len(text)


def rank(names, query, key=lambda n: n, limit=200):
    """names sorted by how well they match the space-separated pieces of query."""
    pieces = [p for p in query.lower().split() if p]
    if not pieces:
        return list(names)[:limit]
    scored = []
    for name in names:
        score = piece_score(key(name), pieces)
        if score is not None:
            scored.append((score, key(name), name))
    scored.sort(key=lambda item: (item[0], item[1]))
    return [name for _score, _key, name in scored[:limit]]
