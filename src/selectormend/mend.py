"""Decide whether a check broke because the page looks different or acts different."""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from .page import Action, Control, Page, words
from .selector import write_selector

HOLDS = "holds"                # selector still finds the same behaviour
COSMETIC = "cosmetic"          # same behaviour, new markup: repair proposed
BEHAVIOURAL = "behavioural"    # the behaviour is gone or blocked: no repair
UNSURE = "unsure"              # evidence points both ways: a person decides
STATUSES = (HOLDS, COSMETIC, BEHAVIOURAL, UNSURE)

Homes = tuple[tuple[str, str], tuple[str, str]]   # (host, path) of the old and the new page

STOP = {"the", "a", "an", "of", "and", "to", "for", "our", "your", "in", "on", "us", "more", "all"}


class CheckError(ValueError):
    """The check does not point at one usable control on the old page."""


@dataclass
class Decision:
    status: str
    reason: str
    target: Control                              # what the check used on the old page
    selector: str
    old_selector_now: str                        # what the old selector finds today
    silent_pass: bool = False                    # old selector finds a different control
    match: Control | None = None
    proposed: str | None = None
    evidence: list[str] = field(default_factory=list)
    candidates: list[Control] = field(default_factory=list)

    def as_dict(self) -> dict:
        return {
            "status": self.status, "reason": self.reason, "selector": self.selector,
            "old_selector_now": self.old_selector_now, "silent_pass": self.silent_pass,
            "proposed_selector": self.proposed, "evidence": self.evidence,
            "target": self.target.as_dict(), "match": self.match.as_dict() if self.match else None,
            "candidates": [c.as_dict() for c in self.candidates],
        }


def name_closeness(a: str, b: str) -> float:
    """1 for the same words, 0 for none in common. Filler words count for little."""
    wa, wb = words(a), words(b)
    if wa == wb:
        return 1.0 if wa else 0.0
    sa, sb = set(wa) - STOP, set(wb) - STOP
    if not sa or not sb:
        return 0.0
    if sa == sb or "".join(wa) == "".join(wb):
        return 0.95
    return len(sa & sb) / len(sa | sb)


def same_action(a: Action, b: Action) -> bool:
    if a.kind != b.kind:
        return False
    if a.kind == "go":
        return (a.host, a.path.lower(), a.params) == (b.host, b.path.lower(), b.params)
    if a.purpose == b.purpose == "search" and a.kind in ("type", "submit"):
        return True            # a search box is a search box, whatever serves the results
    if a.kind == "script" or a.purpose != b.purpose:
        return False
    return (a.host, a.path.lower(), a.method, a.field) == (b.host, b.path.lower(), b.method, b.field)


def site(host: str) -> str:
    parts = host.split(".")
    keep = 3 if len(parts) > 2 and parts[-2] in ("gov", "co", "ac", "org", "com") else 2
    return ".".join(parts[-keep:])


def leaf(path: str) -> str:
    last = path.rstrip("/").rsplit("/", 1)[-1]
    return "".join(words(re.sub(r"\.\w{2,5}$", "", last)))


def moved(a: Action, b: Action, homes: Homes) -> bool:
    """Same site and same last part of the address, filed somewhere else.

    A site can change its own domain. So a link to "this site" on the old page
    matches a link to "this site" on the new one.
    """
    if "#" in a.path + b.path:
        return False           # a jump inside the page is not a visit to another page
    if a.kind != "go" or b.kind != "go":
        return False
    if (a.host, a.path, b.host, b.path) == (*homes[0], *homes[1]):
        return True            # the page's link to itself, usually the logo
    own = a.host == homes[0][0] and b.host == homes[1][0]
    return ((own or site(a.host) == site(b.host))
            and a.params == b.params and bool(leaf(a.path)) and leaf(a.path) == leaf(b.path))


def compare(target: Control, c: Control, homes: Homes) -> tuple[int, str]:
    """3 = same behaviour, 2 = same behaviour at a moved address, 1 = doubtful, 0 = unrelated."""
    close = name_closeness(target.name, c.name)
    a, b = target.action, c.action
    if same_action(a, b):
        if a.kind == "submit" and not a.purpose and close < 0.5:
            # "Close" and "Send" can sit in one form. The HTML cannot tell them apart.
            return 1, f"same form, but this button says '{c.name}'"
        return 3, "same action: " + b.describe()
    if close >= 0.5 and moved(a, b, homes):
        return 2, f"{'same' if close >= 0.95 else 'similar'} label and same page name, filed at a new address ({b.path})"
    if a.kind == b.kind == "script" and target.role == c.role and close >= 0.95:
        return 3, "same label on the same kind of scripted control"
    if close >= 0.95:
        return 1, f"same label, but it now {b.describe()}; before, it {a.describe()}"
    if a.kind == b.kind and moved(a, b, homes):
        return 1, f"similar address, but the label changed to '{c.name}'"
    if a.kind == b.kind and close >= 0.5:
        return 1, f"similar label '{c.name}', but it {b.describe()}"
    return 0, ""


def _rank(target: Control, c: Control, level: int) -> tuple:
    return (level, not c.blocked, name_closeness(target.name, c.name), bool(c.name),
            c.landmark == target.landmark, -c.index)


def mend(old: Page, new: Page, selector: str) -> Decision:
    hits = old.select(selector)
    if len(hits) != 1:
        raise CheckError(f"selector finds {len(hits)} elements on the old page, expected 1: {selector}")
    target = old.control(hits[0])
    if target is None:
        raise CheckError(f"selector finds <{hits[0].tag}>, which is not a link, button or field: {selector}")

    homes = (old.destination(old.url)[:2], new.destination(new.url)[:2])
    now = new.select(selector)
    now_control = new.control(now[0]) if len(now) == 1 else None
    if not now:
        found = "nothing"
    elif len(now) > 1:
        found = f"{len(now)} elements"
    elif now_control:
        found = f"{now_control.role} '{now_control.name}' which {now_control.action.describe()}"
    else:
        found = f"a <{now[0].tag}> that is not a control"
    d = Decision(UNSURE, "", target, selector, found)

    if now_control and not now_control.blocked:
        level, why = compare(target, now_control, homes)
        if level >= 2:
            d.status, d.reason, d.match, d.evidence = HOLDS, "selector still finds the same behaviour", now_control, [why]
            return d
    d.silent_pass = len(now) == 1

    ranked = []
    for c in new.controls:
        level, why = compare(target, c, homes)
        if level:
            ranked.append((_rank(target, c, level), c, why))
    ranked.sort(key=lambda r: r[0], reverse=True)
    d.candidates = [c for _, c, _ in ranked[:5]]

    if not ranked:
        d.status = BEHAVIOURAL
        d.reason = "nothing on the new page does this any more"
        d.evidence = [f"no control {target.action.describe()}", f"no control is labelled like '{target.name}'"]
        return d

    (level, *_), best, why = ranked[0]
    d.evidence = [why]
    if level == 1:
        d.reason = "a similar control exists, but it does not clearly do the same thing"
        return d
    if best.blocked == "disabled":
        d.status, d.match = BEHAVIOURAL, best
        d.reason = "the control is still there but it is disabled"
        return d
    if best.blocked and not target.blocked:
        d.match = best
        d.reason = "the control is still in the page but it is hidden"
        return d

    # Several controls may do the same job equally well. Take the easiest to point at.
    top = ranked[0][0][:5]
    twins = [c for rank, c, _ in ranked if rank[:5] == top][:8]
    options = [(write_selector(new, c), c) for c in twins]
    d.proposed, best = min(options, key=lambda o: len(o[0]))
    d.status, d.match = COSMETIC, best
    d.reason = "the page still does the same thing in different markup"
    if name_closeness(target.name, best.name) < 0.95:
        d.evidence.append(f"label changed from '{target.name}' to '{best.name}'")
    if best.landmark != target.landmark:
        d.evidence.append(f"moved from {target.landmark or 'page body'} to {best.landmark or 'page body'}")
    return d
