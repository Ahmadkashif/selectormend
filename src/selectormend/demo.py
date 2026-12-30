"""Run the bundled real example and draw the result as one offline HTML page."""
from __future__ import annotations

import html
import json
from pathlib import Path

from . import baseline
from .cli import MARK, show
from .mend import mend
from .page import Page

ROOT = Path.cwd()
TITLE = {"holds": "Still works", "cosmetic": "Looks different", "behavioural": "Really broken", "unsure": "Ask a person"}
esc = lambda s: html.escape(str(s), quote=True)

CSS = """
:root{--ink:#1d2430;--soft:#5d6675;--line:#d5d9e0;--bg:#eef1f5;--card:#fff;--ok:#0b6e4f;--bad:#b3261e;--ask:#8a5a00;--hold:#3a5a92}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.5 "Avenir Next",Avenir,"Segoe UI",Ubuntu,sans-serif}
main{max-width:1020px;margin:0 auto;padding:40px 20px 64px}h1{font-size:clamp(28px,5vw,42px);line-height:1.12;letter-spacing:-.02em;margin:0 0 12px;max-width:19ch}
h2{font-size:22px;margin:48px 0 6px}p{margin:0 0 12px;max-width:68ch}.soft{color:var(--soft)}
code{font:13px/1.45 ui-monospace,"Cascadia Mono",Menlo,Consolas,monospace;overflow-wrap:anywhere}
.scores{display:grid;gap:14px;margin:18px 0 8px}.row{display:grid;grid-template-columns:190px 1fr;gap:14px;align-items:center}
.row b{font-weight:600}.bar{display:flex;height:34px}.bar span{display:flex;align-items:center;justify-content:center;color:#fff;font-weight:600;font-size:14px;min-width:26px;margin-right:2px}
.right{background:var(--ok)}.wrong{background:var(--bad)}.key{display:flex;gap:18px;font-size:14px;color:var(--soft);flex-wrap:wrap}.key i{display:inline-block;width:12px;height:12px;margin-right:6px;vertical-align:-1px}
.case{background:var(--card);border:1px solid var(--line);border-top:5px solid var(--c);margin:16px 0;padding:18px 20px}
.cosmetic{--c:var(--ok)}.behavioural{--c:var(--bad)}.unsure{--c:var(--ask)}.holds{--c:var(--hold)}
.head{display:flex;justify-content:space-between;gap:12px;flex-wrap:wrap;align-items:baseline}.head h3{margin:0;font-size:18px}.v{color:var(--c);font-weight:700}
.pair{display:grid;grid-template-columns:1fr 1fr;gap:12px;margin:14px 0}.side{overflow-wrap:anywhere;background:#f6f7f9;padding:12px 14px;min-width:0}.side small{display:block;color:var(--soft)}
.side strong{display:block;overflow-wrap:anywhere}.changed .old code{text-decoration:line-through;text-decoration-color:var(--bad)}.why{margin:0}.sim{margin:10px 0 0;padding-top:10px;border-top:1px dashed var(--line);font-size:15px}
.sim b{color:var(--bad)}.sim b.fine{color:var(--ok)}footer{margin-top:44px;color:var(--soft);font-size:14px}
@media(max-width:640px){.pair{grid-template-columns:1fr}.row{grid-template-columns:1fr;gap:4px}main{padding-top:26px}}
"""


def bars(r: dict) -> str:
    rows = [("selectormend", r["tool"]), ("Same label", r["label_match"]),
            ("Most similar, cutoff 0.5", r["similarity"]["0.5"]),
            ("Most similar, cutoff 0.7", r["similarity"]["0.7"]),
            ("Most similar, cutoff 0.8", r["similarity"]["0.8"])]
    top = max(c.get("right_repair", 0) + c.get("wrong_repair", 0) for _, c in rows) or 1
    out = []
    for name, c in rows:
        right, wrong = c.get("right_repair", 0), c.get("wrong_repair", 0)
        spans = "".join(f'<span class="{k}" style="width:{100 * v / top:.1f}%">{v}</span>'
                        for k, v in (("right", right), ("wrong", wrong)) if v)
        out.append(f'<div class="row"><b>{name}</b><div class="bar" role="img" aria-label="{right} right repairs, {wrong} wrong repairs">{spans}</div></div>')
    return "".join(out)


def card(check: dict, d, sim, sim_score: float) -> str:
    t = d.target
    if d.proposed:
        right = f"<small>New page</small><strong>{esc(d.match.name)}</strong>{esc(d.match.action.describe())}<br><code>{esc(d.proposed)}</code>"
    elif d.status == "holds":
        right = f"<small>New page</small><strong>{esc(d.match.name)}</strong>{esc(d.match.action.describe())}<br>Same selector still works."
    elif d.candidates:
        c = d.candidates[0]
        right = f"<small>Closest on the new page</small><strong>{esc(c.name)}</strong>{esc(c.action.describe())}<br>No repair proposed."
    else:
        right = "<small>New page</small><strong>Nothing does this job</strong>No repair proposed."
    note = ""
    if sim is not None and sim_score >= 0.5 and d.status in ("behavioural", "unsure"):
        fine = check.get("truth") == "same"
        note = (f'<p class="sim">A similarity-only healer would move this check to <b{" class=fine" if fine else ""}>{esc(sim.name or sim.tag)}</b>, '
                f'which {esc(sim.action.describe())}. Our reviewer judged that move {"right, so asking here cost time" if fine else "wrong"}.</p>')
    return f"""<article class="case {d.status}{'' if d.status == 'holds' else ' changed'}"><div class="head"><h3>{esc(check['name'])}</h3><span class="v">{TITLE[d.status]}</span></div>
<div class="pair"><div class="side old"><small>Old page</small><strong>{esc(t.name)}</strong>{esc(t.action.describe())}<br><code>{esc(d.selector)}</code></div>
<div class="side">{right}</div></div><p class="why">{esc(d.reason[0].upper() + d.reason[1:])}. {esc('. '.join(e[0].upper() + e[1:] for e in d.evidence))}.</p>{note}</article>"""


def run(out: Path) -> int:
    case_dir = ROOT / "examples"
    if not (case_dir / "example.json").exists():
        print("Run this from the project folder: examples/example.json was not found.")
        return 2
    cards = []
    for ex in json.loads((case_dir / "example.json").read_text()):
        old = Page((case_dir / ex["old_file"]).read_bytes(), ex["old_url"])
        new = Page((case_dir / ex["new_file"]).read_bytes(), ex["new_url"])
        print(f"{ex['title']}\n")
        cards.append(f"<h2>{esc(ex['title'])}</h2><p class=soft>{esc(ex['note'])}</p>")
        for check in ex["checks"]:
            d = mend(old, new, check["selector"])
            sim, s = baseline.heal(old, new, d.target)
            print(show(check["name"], d) + "\n")
            cards.append(card(check, d, sim, s))
    r = json.loads((ROOT / "study/results.json").read_text())
    c, s5 = r["tool"], r["similarity"]["0.5"]
    summary = (f"Study: {r['checks']} broken checks on {r['page_pairs']} real page pairs. "
               f"selectormend made {c.get('right_repair', 0)} right and {c.get('wrong_repair', 0)} wrong repairs; "
               f"a similarity healer (cutoff 0.5) made {s5.get('right_repair', 0)} right and {s5.get('wrong_repair', 0)} wrong.")
    print(summary)
    page = f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>selectormend demo</title><style>{CSS}</style></head><body><main>
<h1>Did the page break, or only the check?</h1>
<p>A browser check finds a button by its place in the page. After a redesign the place changes and the check fails. selectormend compares what the control <em>does</em> on the old and new page, and repairs the check only if the new page still does the same thing.</p>
<h2>{r['checks']} checks disturbed by real redesigns</h2>
<p class="soft">{r['page_pairs']} pairs of archived home pages. On {r['same']} checks the page still did the job; on {r['gone']} it did not, so any repair is wrong.</p>
<div class="scores">{bars(r)}</div>
<div class="key"><span><i class="right"></i>right repair</span><span><i class="wrong"></i>wrong repair: the check now passes on something else</span></div>
<p style="margin-top:16px">selectormend did not repair {c.get('missed', 0)} of the {r['same']} checks it could have: {r['answers'].get('same/unsure', 0)} went to a person and {r['answers'].get('same/behavioural', 0)} were wrongly called broken. A strict similarity cutoff also avoids wrong repairs, but it fixes fewer checks.</p>
{''.join(cards)}
<footer>Pages: copies kept by the Internet Archive's Wayback Machine, with scripts and styles removed. Only the HTML is read, so anything done by scripts or style sheets is not seen. No language model is used.</footer>
</main></body></html>"""
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(page)
    print(f"Wrote {out}")
    return 0
