"""Turn the reviewer's notes in study/judgements.json into study/labels.json."""
import json
import re
from pathlib import Path

from selectormend.page import Page

ROOT = Path(__file__).resolve().parent.parent


def main() -> None:
    notes = json.loads((ROOT / "study/judgements.json").read_text())
    drawn = json.loads((ROOT / "data/unlabelled.json").read_text())
    index = json.loads((ROOT / "data/pages/index.json").read_text())
    out, unclear = [], 0
    for site, rows in drawn.items():
        if not rows:
            continue
        marks = notes[site]
        assert len(marks) == len(rows), (site, len(marks), len(rows))
        key = rows[0]["new"]
        page = Page((ROOT / f"data/pages/{key}.html").read_bytes(), index[key]["snapshot"])
        lines = {f"{c.name}|{c.action.describe()}" for c in page.controls}
        for i, row in enumerate(rows):
            mark = marks[str(i)]
            if mark == "unclear":
                unclear += 1
                continue
            item = {**row, "truth": "gone" if mark == "gone" else "same", "gold": []}
            if mark != "gone":
                item["gold"] = sorted(x for x in lines if any(re.search(m, x) for m in mark))
                assert item["gold"], (site, i, mark)
            out.append(item)
    (ROOT / "study/labels.json").write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n")
    used = {x[k] for x in out for k in ("old", "new")}
    (ROOT / "study/snapshots.json").write_text(json.dumps({k: index[k] for k in sorted(used)}, indent=1) + "\n")
    print(len(out), "labelled,", unclear, "unclear and left out")


if __name__ == "__main__":
    main()
