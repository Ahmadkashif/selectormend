"""Command line: selectormend compare | demo | study."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .mend import CheckError, Decision, mend
from .page import Page, SelectorError

MARK = {"holds": "HOLDS", "cosmetic": "REPAIR", "behavioural": "BROKEN", "unsure": "REVIEW"}


def show(name: str, d: Decision) -> str:
    lines = [f"[{MARK[d.status]}] {name}", f"    was: {d.selector}", f"    why: {d.reason}"]
    lines += [f"         {e}" for e in d.evidence]
    if d.proposed:
        lines.append(f"    new: {d.proposed}")
    if d.silent_pass:
        lines.append(f"    warning: the old selector now finds {d.old_selector_now}")
    if d.status == "unsure":
        for c in d.candidates[:3]:
            lines.append(f"    maybe: {c.role} '{c.name}' {c.action.describe()}")
    return "\n".join(lines)


def compare(args) -> int:
    old = Page(Path(args.old).read_bytes(), args.url)
    new = Page(Path(args.new).read_bytes(), args.new_url or args.url)
    checks = [{"name": s, "selector": s} for s in args.selector]
    if args.checks:
        checks += json.loads(Path(args.checks).read_text())
    if not checks:
        print("Give at least one --selector or a --checks file.", file=sys.stderr)
        return 2
    results, worst = [], 0
    for c in checks:
        try:
            d = mend(old, new, c["selector"])
        except (CheckError, SelectorError) as err:
            results.append({"name": c["name"], "status": "error", "reason": str(err)})
            if not args.json:
                print(f"[ERROR] {c['name']}\n    {err}")
            worst = 2
            continue
        results.append({"name": c["name"], **d.as_dict()})
        if not args.json:
            print(show(c["name"], d))
        if d.status != "holds":
            worst = max(worst, 1)
    if args.json:
        print(json.dumps(results, indent=2))
    return worst


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="selectormend", description=__doc__)
    sub = p.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("compare", help="judge checks against an old and a new copy of a page")
    c.add_argument("old")
    c.add_argument("new")
    c.add_argument("--url", required=True, help="address the page was served from")
    c.add_argument("--new-url", help="address of the new page, if it changed")
    c.add_argument("--selector", action="append", default=[])
    c.add_argument("--checks", help='JSON list of {"name", "selector"}')
    c.add_argument("--json", action="store_true")
    c.set_defaults(run=compare)
    d = sub.add_parser("demo", help="run the bundled example and write demo/index.html")
    d.add_argument("--out", default="demo/index.html")
    d.set_defaults(run=lambda a: __import__("selectormend.demo", fromlist=["run"]).run(Path(a.out)))
    s = sub.add_parser("study", help="score the tool and the baseline on the labelled test pages")
    s.set_defaults(run=lambda a: __import__("selectormend.study", fromlist=["run"]).run())
    args = p.parse_args(argv)
    return args.run(args)


if __name__ == "__main__":
    sys.exit(main())
