"""Draw the test checks and print a labelling sheet.

A check is drawn if its recorded selector no longer finds one control with the
same label and same action. The tool's answers are not used and not shown.
"""
import json
import sys
from pathlib import Path

from selectormend.page import Page
from selectormend.recorder import sample_checks

ROOT = Path(__file__).resolve().parent.parent
PER_PAIR = 14


def main() -> None:
    plan = json.loads((ROOT / "scripts/pages.json").read_text())["test"]
    index = json.loads((ROOT / "data/pages/index.json").read_text())
    only = sys.argv[1:]
    todo_path = ROOT / "data/unlabelled.json"
    todo = json.loads(todo_path.read_text()) if todo_path.exists() else {}
    for site, spec in plan.items():
        if only and site not in only:
            continue
        a, b = (f"{site}-{d[:4]}" for d in spec["dates"])
        if a not in index or b not in index:
            print(f"## {site}: pages missing\n")
            continue
        old, new = (Page((ROOT / f"data/pages/{k}.html").read_bytes(), index[k]["snapshot"]) for k in (a, b))
        rows = []
        for c in sample_checks(old, PER_PAIR, site):
            was = old.control(old.select(c["selector"])[0])
            now = [new.control(e) for e in new.select(c["selector"])]
            if len(now) == 1 and now[0] and (now[0].name, now[0].action) == (was.name, was.action):
                continue
            rows.append({"old": a, "new": b, **c, "did": was.action.describe()})
        todo[site] = rows
        print(f"## {site} ({a} to {b}): {len(rows)} broken\n")
        for i, r in enumerate(rows):
            print(f"{i}. {r['name'][:80]} | {r['did'][:140]}")
        print("\nNew page controls:")
        seen = set()
        home = new.destination(new.url)[0]
        for c in new.controls:
            text = f"{c.name[:44]}|{c.action.describe().replace('opens ' + home, '').removeprefix('opens ')[:75]}{'|' + c.blocked if c.blocked else ''}"
            if text not in seen:
                seen.add(text)
                print(text)
        print()
    todo_path.write_text(json.dumps(todo, indent=1))


if __name__ == "__main__":
    main()
