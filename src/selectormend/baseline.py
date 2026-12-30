"""The method this tool is measured against: heal to the most similar element.

This is our own short version of the usual self-healing idea. It scores tag,
id, class, name, text, link and position, then takes the best score if it
passes a threshold. It is not a copy of any vendor's product.
"""
from __future__ import annotations

from difflib import SequenceMatcher

from .page import Control, Page

WEIGHTS = {"tag": 1.0, "id": 2.0, "class": 1.0, "field": 1.5, "text": 2.0, "href": 1.5, "path": 1.0}


def ratio(a: str, b: str) -> float:
    if a == b:
        return 1.0
    if not a or not b:
        return 0.0
    m = SequenceMatcher(None, a, b, autojunk=False)
    return m.ratio() if m.real_quick_ratio() > 0.3 else 0.0


def _path(page: Page, c: Control) -> list[str]:
    return [a.tag for a in page.element(c).iterancestors()]


def score(old: Page, target: Control, new: Page, c: Control, target_path: list[str]) -> float:
    a, b = target.attrs, c.attrs
    pairs = {
        "tag": (target.tag, c.tag), "id": (a.get("id", ""), b.get("id", "")),
        "field": (a.get("name", ""), b.get("name", "")),
        "text": (target.name.lower()[:80], c.name.lower()[:80]),
        "href": (a.get("href", ""), b.get("href", "")),
    }
    total = weight = 0.0
    for key, (x, y) in pairs.items():
        if x or y:
            total += WEIGHTS[key] * ratio(x, y)
            weight += WEIGHTS[key]
    ca, cb = set(a.get("class", "").split()), set(b.get("class", "").split())
    if ca or cb:
        total += WEIGHTS["class"] * len(ca & cb) / len(ca | cb)
        weight += WEIGHTS["class"]
    total += WEIGHTS["path"] * SequenceMatcher(None, target_path, _path(new, c), autojunk=False).ratio()
    weight += WEIGHTS["path"]
    return total / weight


def heal(old: Page, new: Page, target: Control) -> tuple[Control | None, float]:
    tp = _path(old, target)
    best, top = None, -1.0
    for c in new.usable:
        s = score(old, target, new, c, tp)
        if s > top:
            best, top = c, s
    return best, top
