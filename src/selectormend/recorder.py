"""Write selectors the way a click recorder does, so there is something to break.

Order: id, then field name, then a path of tags, classes and positions. This is
the brittle style that suites end up with, used here to make realistic checks.
"""
from __future__ import annotations

import random

from .page import Control, Page
from .selector import quote


def _ident(s: str) -> bool:
    return s.replace("-", "").replace("_", "").isalnum() and s[0].isalpha() and s.isascii()


def record(page: Page, control: Control) -> str | None:
    e = page.element(control)
    if e.get("id") and _ident(e.get("id")) and len(page.select(f"#{e.get('id')}")) == 1:
        return f"#{e.get('id')}"
    if e.get("name") and len(page.select(f"{e.tag}[name={quote(e.get('name'))}]")) == 1:
        return f"{e.tag}[name={quote(e.get('name'))}]"
    parts, node = [], e
    while node is not None and node.tag != "html":
        if node is not e and node.get("id") and _ident(node.get("id")):
            parts.insert(0, f"#{node.get('id')}")
        else:
            cls = [c for c in (node.get("class") or "").split() if _ident(c)][:1]
            step = node.tag + "".join(f".{c}" for c in cls)
            parent = node.getparent()
            if parent is not None:
                same = [x for x in parent if x.tag == node.tag]
                if len(same) > 1:
                    step += f":nth-of-type({same.index(node) + 1})"
            parts.insert(0, step)
        sel = " > ".join(parts)
        found = page.select(sel)
        if len(found) == 1 and found[0] is e:
            return sel
        node = node.getparent()
    return None


def sample_checks(page: Page, n: int, seed: str) -> list[dict]:
    """Pick n checks: a few form controls first, then links at random."""
    rng = random.Random(seed)
    named = [c for c in page.usable if c.name and len(c.name) < 90]
    forms = [c for c in named if c.role != "link"]
    links = [c for c in named if c.role == "link" and c.action.kind == "go"]
    rng.shuffle(forms)
    rng.shuffle(links)
    out, seen = [], set()
    for c in forms[:3] + links:
        key = (c.name, c.action)
        sel = record(page, c)
        if key in seen or not sel:
            continue
        seen.add(key)
        out.append({"name": c.name, "selector": sel})
        if len(out) == n:
            break
    return out
