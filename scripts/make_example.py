"""Cut two archived page pairs down to the small copies used by the demo."""
import json
from pathlib import Path

from lxml import etree

from selectormend.mend import mend
from selectormend.page import Page

ROOT = Path(__file__).resolve().parent.parent
PAIRS = [
    {"old": "bls-2019", "new": "bls-2023", "title": "Bureau of Labor Statistics, June 2019 to June 2023",
     "note": "Real pages. Two of these features were dropped, and a lookalike sits close by.",
     "want": ["BLS Subscribe Submit", "Benefits.gov website", "go button", "American Time Use Survey", "Media"]},
    {"old": "archives-2015", "new": "archives-2019", "title": "National Archives, June 2015 to June 2019",
     "note": "Real pages. The last answer is a mistake, kept here on purpose: a news item linked to the news page, so the tool settled for the general news link.",
     "want": ["Preservation", "The National Archives Foundation is offering", "All research rooms will be closed"]},
]


def trim(page: Page) -> bytes:
    etree.strip_elements(page.root, "script", "style", "link", "meta", "iframe", with_tail=False)
    for e in page.root.iter():
        for a in list(e.attrib):
            if a.startswith("on") or a in ("srcset", "src"):
                del e.attrib[a]
    return b"<!doctype html>\n<meta charset=utf-8>\n" + etree.tostring(page.root, method="html", encoding="utf-8")


def main() -> None:
    index = json.loads((ROOT / "data/pages/index.json").read_text())
    labels = json.loads((ROOT / "study/labels.json").read_text())
    out = []
    for p in PAIRS:
        full, small, files = {}, {}, {}
        for side in ("old", "new"):
            key = p[side]
            raw = (ROOT / f"data/pages/{key}.html").read_bytes()
            full[side] = Page(raw, index[key]["snapshot"])
            body = trim(Page(raw, index[key]["snapshot"]))
            files[side] = f"{key}.html"
            (ROOT / "examples" / files[side]).write_bytes(body)
            small[side] = Page(body, index[key]["snapshot"])
        checks = []
        for want in p["want"]:
            x = next(x for x in labels if x["new"] == p["new"] and x["name"].startswith(want))
            a, b = (mend(s["old"], s["new"], x["selector"]) for s in (full, small))
            assert (a.status, a.reason, a.evidence) == (b.status, b.reason, b.evidence), want
            checks.append({"name": x["name"], "selector": x["selector"], "truth": x["truth"]})
        out.append({"title": p["title"], "note": p["note"], "old_file": files["old"], "new_file": files["new"],
                    "old_url": index[p["old"]]["snapshot"], "new_url": index[p["new"]]["snapshot"], "checks": checks})
    (ROOT / "examples/example.json").write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    main()
