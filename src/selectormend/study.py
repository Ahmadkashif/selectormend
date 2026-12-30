"""Score the tool and two simple healers on labelled checks from archived pages.

Labels live in study/labels.json. Each says whether the new page still offers
the same thing ("same", with what the right control does) or not ("gone").
"""
from __future__ import annotations

import copy
import json
from collections import Counter
from math import sqrt
from pathlib import Path

from lxml import etree

from . import baseline
from .mend import BEHAVIOURAL, COSMETIC, HOLDS, mend, name_closeness
from .page import Page

ROOT = Path.cwd()
THRESHOLDS = [round(0.30 + 0.05 * i, 2) for i in range(14)]


def wilson(k: int, n: int) -> tuple[float, float]:
    if not n:
        return 0.0, 1.0
    z, p = 1.96, k / n
    mid, half = p + z * z / (2 * n), z * sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return (mid - half) / (1 + z * z / n), (mid + half) / (1 + z * z / n)


def load(key: str, index: dict) -> Page:
    return Page((ROOT / f"data/pages/{key}.html").read_bytes(), index[key]["snapshot"])


def label_match(new: Page, target) -> object | None:
    """Second baseline: the first usable control with the same label."""
    return next((c for c in new.usable if name_closeness(target.name, c.name) >= 0.95), None)


def key(c) -> str:
    return f"{c.name}|{c.action.describe()}"


def outcome(chosen, truth: str, gold: set[str]) -> str:
    """How one answer turned out. 'chosen' is a control, or None for no repair."""
    if chosen is None:
        return "right_stop" if truth == "gone" else "missed"
    if truth == "same" and key(chosen) in gold:
        return "right_repair"
    return "wrong_repair"


def break_page(new: Page, gold: set[str], how: str) -> Page:
    """Plant a real defect: take away the working control the check depends on."""
    page = copy.copy(new)
    page.__dict__ = {k: v for k, v in new.__dict__.items() if k in ("url", "base")}
    page.root = copy.deepcopy(new.root)
    page.elements = [e for e in page.root.iter() if isinstance(e.tag, str)]
    page.order = {e: i for i, e in enumerate(page.elements)}
    jobs = {g.rsplit("|", 1)[-1] for g in gold}
    for c in new.controls:
        if c.action.describe() not in jobs:    # every control that does the job, under any label
            continue
        e = page.elements[c.index]
        if how == "removed":
            if e.getparent() is not None:
                etree.strip_elements(e.getparent(), _mark(e), with_tail=False)
        elif c.action.kind == "go":
            e.set("href", "/page-not-ready")
        else:
            e.set("disabled", "disabled")
    page.elements = [e for e in page.root.iter() if isinstance(e.tag, str)]
    page.order = {e: i for i, e in enumerate(page.elements)}
    return page


def _mark(e) -> str:
    e.tag = "selectormend-removed"
    return e.tag


def tool_choice(d):
    return d.match if d.status in (COSMETIC, HOLDS) else None


def evaluate(labels: list[dict], index: dict) -> dict:
    pages: dict[str, Page] = {}

    def get(k: str) -> Page:
        if k not in pages:
            pages[k] = load(k, index)
        return pages[k]

    tool, label_only = Counter(), Counter()
    sim = {t: Counter() for t in THRESHOLDS}
    seeded = {"tool": Counter(), "label": Counter(), **{t: Counter() for t in THRESHOLDS}}
    status = Counter()
    rows = []
    for item in labels:
        old, new = get(item["old"]), get(item["new"])
        gold = set(item.get("gold", []))
        d = mend(old, new, item["selector"])
        if d.proposed:
            found = new.select(d.proposed)
            assert len(found) == 1 and found[0] is new.element(d.match), d.proposed
        got = outcome(tool_choice(d), item["truth"], gold)
        tool[got] += 1
        status[(item["truth"], d.status)] += 1
        lab = label_match(new, d.target)
        label_only[outcome(lab, item["truth"], gold)] += 1
        c, s = baseline.heal(old, new, d.target)
        for t in THRESHOLDS:
            sim[t][outcome(c if s >= t else None, item["truth"], gold)] += 1
        rows.append({**{k: item[k] for k in ("old", "new", "name", "selector", "truth")},
                     "answer": d.status, "outcome": got, "proposed": d.proposed,
                     "similarity_score": round(s, 3),
                     "similarity_choice": f"{c.role} '{c.name[:60]}' {c.action.describe()}" if c else None,
                     "similarity_right": outcome(c, item["truth"], gold) == "right_repair"})
        if item["truth"] != "same":
            continue
        for how in ("removed", "broken"):
            bad = break_page(new, gold, how)
            sd = mend(old, bad, item["selector"])
            seeded["tool"]["healed" if tool_choice(sd) else "stopped"] += 1
            seeded["label"]["healed" if label_match(bad, d.target) else "stopped"] += 1
            _, bs = baseline.heal(old, bad, d.target)
            for t in THRESHOLDS:
                seeded[t]["healed" if bs >= t else "stopped"] += 1
    n = len(labels)
    same = sum(1 for x in labels if x["truth"] == "same")
    return {
        "checks": n, "same": same, "gone": n - same,
        "page_pairs": len({(x["old"], x["new"]) for x in labels}),
        "tool": dict(tool), "label_match": dict(label_only),
        "similarity": {str(t): dict(c) for t, c in sim.items()},
        "seeded": {str(k): dict(v) for k, v in seeded.items()},
        "answers": {f"{a}/{b}": v for (a, b), v in sorted(status.items())},
        "rows": rows,
    }


def line(name: str, c: dict, n: int) -> str:
    right, wrong = c.get("right_repair", 0), c.get("wrong_repair", 0)
    lo, hi = wilson(wrong, right + wrong)
    share = f"{wrong / (right + wrong):.0%} ({lo:.0%} to {hi:.0%})" if right + wrong else "none made"
    return (f"{name:<28}{right:>7}{wrong:>7}{c.get('right_stop', 0):>9}{c.get('missed', 0):>8}   {share}")


def run() -> int:
    index_path = ROOT / "data/pages/index.json"
    if not index_path.exists():
        print("The study needs the archived pages. Run: python scripts/fetch_pages.py")
        return 2
    labels = json.loads((ROOT / "study/labels.json").read_text())
    r = evaluate(labels, json.loads(index_path.read_text()))
    (ROOT / "study/results.json").write_text(json.dumps(r, indent=1) + "\n")
    print(f"{r['checks']} broken checks on {r['page_pairs']} page pairs: "
          f"{r['same']} where the page still does the job, {r['gone']} where it does not\n")
    print(f"{'':<28}{'right':>7}{'wrong':>7}{'right':>9}{'not':>8}   wrong share of repairs")
    print(f"{'':<28}{'repair':>7}{'repair':>7}{'stop':>9}{'helped':>8}   (95% interval)")
    print(line("selectormend", r["tool"], r["checks"]))
    print(line("same label", r["label_match"], r["checks"]))
    for t in ("0.3", "0.4", "0.5", "0.6", "0.7", "0.8"):
        print(line(f"most similar, cutoff {t}", r["similarity"][t], r["checks"]))
    print("\nPlanted defects (the right control removed, disabled or repointed): repaired anyway")
    for k in ("tool", "label", "0.5", "0.6", "0.7", "0.8"):
        c = r["seeded"][k]
        tot = sum(c.values())
        print(f"  {k:<10}{c.get('healed', 0):>5} of {tot}")
    print("\nAnswers by truth:", r["answers"])
    return 0
