"""Write a selector that finds exactly one element and leans on meaning, not layout."""
from __future__ import annotations

import re

from .page import Control, Page

GENERATED = re.compile(r"\d{3,}|[0-9a-f]{8,}|(?:^|[-_])(?:ember|react|yui|ext|ui-id|radix)|--\d+$", re.I)
HANDLES = ("data-testid", "data-test", "data-qa", "data-cy")


def quote(value: str) -> str:
    return '"' + value.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\a ") + '"'


def stable_id(value: str | None) -> bool:
    return bool(value) and not GENERATED.search(value) and bool(re.fullmatch(r"[A-Za-z][\w-]*", value))


def _own(e) -> list[str]:
    out = [f"[{h}={quote(e.get(h))}]" for h in HANDLES if e.get(h)]
    if stable_id(e.get("id")):
        out.append(f"#{e.get('id')}")
    if e.tag in ("input", "select", "textarea", "button") and e.get("name"):
        out.append(f"{e.tag}[name={quote(e.get('name'))}]")
    if e.get("aria-label"):
        out.append(f"{e.tag}[aria-label={quote(e.get('aria-label'))}]")
    if e.tag in ("a", "area") and e.get("href") and e.get("href") != "#":
        out.append(f"{e.tag}[href={quote(e.get('href'))}]")
    if e.tag == "input" and e.get("type"):
        out.append(f"input[type={quote(e.get('type'))}]")
    out.append(e.tag)
    return out


def _step(e) -> str:
    parent = e.getparent()
    same = [x for x in parent if x.tag == e.tag] if parent is not None else [e]
    return e.tag if len(same) == 1 else f"{e.tag}:nth-of-type({same.index(e) + 1})"


def write_selector(page: Page, control: Control) -> str:
    e = page.element(control)

    def only(sel: str) -> bool:
        found = page.select(sel)
        return len(found) == 1 and found[0] is e

    own = _own(e)
    for sel in own:
        if only(sel):
            return sel
    scopes = []
    for a in e.iterancestors():
        if stable_id(a.get("id")):
            scopes.append(f"#{a.get('id')}")
        elif a.tag in ("header", "nav", "footer", "main", "form"):
            scopes.append(a.tag)
    for sel in own[:-1]:
        for scope in scopes:
            if only(f"{scope} {sel}"):
                return f"{scope} {sel}"
    # Last resort: a path. It breaks easily, but it is exact today.
    path, node = [_step(e)], e
    while (node := node.getparent()) is not None:
        path.insert(0, f"#{node.get('id')}" if stable_id(node.get("id")) else _step(node))
        if only(" > ".join(path)):
            return " > ".join(path)
    return " > ".join(path)
