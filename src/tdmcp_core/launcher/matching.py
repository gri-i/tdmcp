"""Fuzzy matching for the launcher: 'a de ou' finds 'audiodeviceoutCHOP'."""


def fuzzy(query, name):
    """A score (higher is better) when every word of query occurs in name in order, else None.

    Words that follow each other directly, a first word at the very start and short names rank higher."""
    words = query.lower().split()
    text = name.lower()
    if not words:
        return 0.0
    pos, gaps = 0, 0
    for index, word in enumerate(words):
        found = text.find(word, pos)
        if found < 0:
            return None
        gaps += found - pos if index else (0 if found == 0 else 3 + found)
        pos = found + len(word)
    return -float(gaps) - 0.01 * len(text)


def rank(query, entries, key=lambda e: e, limit=200):
    """entries matching query, best first."""
    scored = []
    for order, entry in enumerate(entries):
        score = fuzzy(query, key(entry))
        if score is not None:
            scored.append((-score, order, entry))
    scored.sort(key=lambda s: (s[0], s[1]))
    return [entry for _s, _o, entry in scored[:limit]]
