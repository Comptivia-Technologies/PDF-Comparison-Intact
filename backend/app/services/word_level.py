"""Word-level summaries for span/text diffs (whitespace-separated tokens)."""

from __future__ import annotations

import re
from dataclasses import dataclass
from difflib import SequenceMatcher

_MAX_PAIRS = 80


def _words(s: str) -> list[str]:
    s = (s or "").strip()
    if not s:
        return []
    return [w for w in re.split(r"\s+", s) if w]


@dataclass(frozen=True)
class WordChangePair:
    old: str | None
    new: str | None


def word_change_pairs(*, change_type: str, old: str | None, new: str | None) -> list[WordChangePair]:
    """List concrete word-level edits for API/UI. Empty when not applicable or no token differences."""
    if change_type == "style_changed":
        return []

    if change_type == "added":
        return [WordChangePair(old=None, new=w) for w in _words(new or "")][:_MAX_PAIRS]

    if change_type == "removed":
        return [WordChangePair(old=w, new=None) for w in _words(old or "")][:_MAX_PAIRS]

    if change_type != "modified":
        return []

    o, n = (old or "").strip(), (new or "").strip()
    if not o and not n:
        return []
    ow, nw = _words(o), _words(n)
    if ow == nw:
        return []

    out: list[WordChangePair] = []
    sm = SequenceMatcher(a=ow, b=nw, autojunk=False)
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == "equal":
            continue
        if tag == "replace":
            ol, nl = ow[i1:i2], nw[j1:j2]
            m = min(len(ol), len(nl))
            for k in range(m):
                if ol[k] != nl[k]:
                    out.append(WordChangePair(old=ol[k], new=nl[k]))
            for k in range(m, len(ol)):
                out.append(WordChangePair(old=ol[k], new=None))
            for k in range(m, len(nl)):
                out.append(WordChangePair(old=None, new=nl[k]))
        elif tag == "delete":
            for w in ow[i1:i2]:
                out.append(WordChangePair(old=w, new=None))
        elif tag == "insert":
            for w in nw[j1:j2]:
                out.append(WordChangePair(old=None, new=w))
        if len(out) >= _MAX_PAIRS:
            break

    return out[:_MAX_PAIRS]
