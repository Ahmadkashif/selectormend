import json
import re
from pathlib import Path

import pytest

from selectormend import demo
from selectormend.baseline import heal
from selectormend.mend import mend
from selectormend.page import Page
from selectormend.recorder import record, sample_checks
from selectormend.study import break_page, key, outcome, tool_choice, wilson

ROOT = Path(__file__).resolve().parent.parent
EXAMPLES = json.loads((ROOT / "examples/example.json").read_text())


def pages(ex):
    return tuple(Page((ROOT / "examples" / ex[f"{s}_file"]).read_bytes(), ex[f"{s}_url"]) for s in ("old", "new"))


@pytest.mark.parametrize("ex", EXAMPLES, ids=lambda e: e["old_file"])
def test_every_repair_on_a_real_page_is_unique_and_does_the_same_job(ex):
    old, new = pages(ex)
    repairs = 0
    for check in sample_checks(old, 60, "property"):
        d = mend(old, new, check["selector"])
        assert (d.proposed is not None) == (d.status == "cosmetic")
        if d.proposed:
            repairs += 1
            found = new.select(d.proposed)
            assert len(found) == 1
            assert new.control(found[0]) == d.match and not d.match.blocked
    assert repairs > 10


def test_page_compared_with_itself_always_holds():
    old, _ = pages(EXAMPLES[1])
    for check in sample_checks(old, 60, "self"):
        assert mend(old, old, check["selector"]).status == "holds"


def test_real_lookalike_fools_similarity_but_not_the_tool():
    old, new = pages(EXAMPLES[0])
    d = mend(old, new, "#dol-bar-subscribe")
    wrong, score = heal(old, new, d.target)
    assert "Search" in wrong.name and score >= 0.5
    assert d.proposed is None


@pytest.mark.parametrize("how", ["removed", "broken"])
def test_planted_defect_on_a_real_page_stops_the_repair(how):
    old, new = pages(EXAMPLES[1])
    check = next(c for c in EXAMPLES[1]["checks"] if c["name"] == "Preservation")
    d = mend(old, new, check["selector"])
    assert d.status == "cosmetic"
    bad = break_page(new, {key(d.match)}, how)
    assert len(new.controls) >= len(bad.controls)
    assert tool_choice(mend(old, bad, check["selector"])) is None


def test_scoring_counts_a_repair_of_a_removed_feature_as_wrong():
    _, new = pages(EXAMPLES[1])
    c = new.usable[0]
    assert outcome(c, "gone", set()) == "wrong_repair"
    assert outcome(c, "same", {key(c)}) == "right_repair"
    assert outcome(c, "same", {"other|thing"}) == "wrong_repair"
    assert outcome(None, "gone", set()) == "right_stop"
    assert outcome(None, "same", {key(c)}) == "missed"
    assert wilson(0, 0) == (0.0, 1.0)


def test_recorded_selectors_find_their_own_control():
    old, _ = pages(EXAMPLES[0])
    for c in old.usable[:80]:
        sel = record(old, c)
        assert sel is None or old.select(sel) == [old.element(c)]


def test_demo_page_is_self_contained(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(ROOT)
    assert demo.run(tmp_path / "index.html") == 0
    page = (tmp_path / "index.html").read_text()
    assert not re.search(r"<(script|link|img|iframe)|url\(|@import", page)
    assert "BLS Subscribe Submit" in page and "Study: " in capsys.readouterr().out


def test_published_results_match_the_labels():
    r = json.loads((ROOT / "study/results.json").read_text())
    labels = json.loads((ROOT / "study/labels.json").read_text())
    assert r["checks"] == len(labels) == sum(r["tool"].values())
