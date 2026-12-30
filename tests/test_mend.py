import json

import pytest

from selectormend.cli import main
from selectormend.mend import CheckError, mend
from selectormend.page import Page, SelectorError

URL = "https://shop.example/"
OLD = """<html><body>
<div class="top"><ul><li><a href="/">Home</a></li><li><a class="lnk" href="/contact">Contact us</a></li>
<li><a href="/sale">Sale</a></li></ul></div>
<form action="/find"><input id="sb" name="q" title="Search"><input type="submit" id="go" value="Go"></form>
<form action="/pay" method="post"><select name="ship" title="Shipping"><option>1</select>
<select name="gift" title="Gift wrap"><option>1</select>
<button id="buy">Buy now</button></form>
<a href="#help" id="h">Help</a>
</body></html>"""


def judge(new, selector, old=OLD, new_url=URL):
    page = Page(new, new_url)
    return mend(Page(old, URL), page, selector), page


def test_same_link_in_new_markup_is_repaired_and_unique():
    d, page = judge('<nav><a href="/x">X</a><a href="https://www.shop.example/contact/" class="btn">Contact Us</a></nav>', "a.lnk")
    assert d.status == "cosmetic"
    found = page.select(d.proposed)
    assert len(found) == 1 and found[0].text == "Contact Us"
    assert d.evidence


def test_removed_feature_gets_no_repair_even_with_a_lookalike():
    # Same class, same position, different job: the trap for similarity healing.
    d, _ = judge('<div class="top"><ul><li><a href="/">Home</a></li><li><a class="lnk" href="/careers">Careers</a></li></ul></div>', "a.lnk")
    assert d.status == "behavioural" and d.proposed is None
    assert d.silent_pass and "Careers" in d.old_selector_now


def test_same_label_with_new_destination_goes_to_a_person():
    d, _ = judge('<a href="/newsletter">Contact us</a>', "a.lnk")
    assert d.status == "unsure" and d.proposed is None


def test_selector_still_matching_a_repointed_link_does_not_hold():
    d, _ = judge('<a class="lnk" href="/newsletter">Contact us</a>', "a.lnk")
    assert d.status == "unsure" and d.silent_pass


@pytest.mark.parametrize("state,expected", [
    ("disabled", "behavioural"), ("hidden", "unsure"), ('style="display: none"', "unsure"),
])
def test_blocked_control_is_never_repaired(state, expected):
    d, _ = judge(f'<form action="/pay" method="post"><button {state}>Buy now</button></form>', "#buy")
    assert d.status == expected and d.proposed is None


def test_blocked_by_parent_even_when_old_selector_matches():
    d, _ = judge('<form action="/pay" method="post"><fieldset disabled><button id="buy">Buy now</button></fieldset></form>', "#buy")
    assert d.status == "behavioural"


def test_button_that_posts_elsewhere_is_not_repaired():
    d, _ = judge('<form action="/wishlist" method="post"><button>Buy now</button></form>', "#buy")
    assert d.status == "unsure" and d.proposed is None


def test_search_box_survives_a_new_search_backend():
    d, _ = judge('<form role="search" action="https://search.example/s"><input type="search" name="query" aria-label="Search"></form>', "#sb")
    assert d.status == "cosmetic"


def test_neighbouring_field_is_not_a_substitute():
    d, _ = judge('<form action="/pay" method="post"><select name="gift" title="Gift wrap"></select></form>', '[name="ship"]')
    assert d.status == "behavioural"


def test_neighbouring_field_inside_a_search_form_is_not_a_substitute():
    old = '<form action="/search"><input name="q"><select name="year" title="Year"></select></form>'
    new = '<form action="/search"><input name="q"><select name="topic" title="Topic"></select></form>'
    d, _ = judge(new, "select", old=old)
    assert d.status == "behavioural" and d.silent_pass


def test_moved_address_with_same_label_is_repaired():
    d, _ = judge('<a href="/about/contact.html">Contact us</a>', "a.lnk")
    assert d.status == "cosmetic" and "new address" in d.evidence[0]


def test_same_page_name_on_another_company_is_not_the_same_link():
    d, _ = judge('<a href="https://evil.example/contact">Contact us</a>', "a.lnk")
    assert d.status == "unsure"


def test_in_page_jump_is_not_a_page_visit():
    d, _ = judge('<a href="/help">Help</a>', "#h")
    assert d.status == "unsure"


def test_unchanged_page_holds():
    for sel in ("a.lnk", "#sb", "#go", "#buy", '[name="ship"]', "#h"):
        d, _ = judge(OLD, sel)
        assert d.status == "holds" and d.proposed is None and not d.silent_pass


def test_duplicate_match_gets_a_unique_selector():
    d, page = judge('<div><a class="lnk" href="/contact">Contact us</a></div><footer><a class="lnk" href="/contact">Contact us</a></footer>', "a.lnk")
    assert d.status == "cosmetic" and len(page.select(d.proposed)) == 1


@pytest.mark.parametrize("sel", ["li", "a", ".nothing", "div.top"])
def test_bad_target_is_an_error(sel):
    with pytest.raises(CheckError):
        judge(OLD, sel)


def test_bad_selector_is_an_error():
    with pytest.raises(SelectorError):
        judge(OLD, "a[")


def test_empty_new_page_means_gone():
    d, _ = judge("", "#buy")
    assert d.status == "behavioural"


def test_wayback_links_are_read_as_the_original_address():
    d, _ = judge('<a href="/web/20230101000000/https://shop.example/contact">Contact us</a>', "a.lnk")
    assert d.status == "cosmetic"


def test_other_button_in_the_same_form_is_not_a_substitute():
    old = '<form action="/survey" method="post"><button id="c">Close</button><button>Send me the survey</button></form>'
    new = '<form action="/survey" method="post"><button>Send me the survey</button></form>'
    d, _ = judge(new, "#c", old=old)
    assert d.status == "unsure" and d.proposed is None


def test_exit_page_links_are_followed_to_their_target():
    old = '<a id="t" href="/exit?url=https%3A//social.example/shop">Social</a>'
    d, _ = judge('<a href="https://social.example/shop">Social</a>', "#t", old=old)
    assert d.status == "cosmetic"


def test_site_that_changed_its_own_domain():
    new = '<a href="/">Shop</a><a href="/help/contact">Contact us</a>'
    d, _ = judge(new, "a.lnk", new_url="https://newshop.example/")
    assert d.status == "cosmetic"


def test_command_line_json_and_exit_code(tmp_path, capsys):
    (tmp_path / "o.html").write_text(OLD)
    (tmp_path / "n.html").write_text('<a href="/contact">Contact us</a>')
    args = ["compare", str(tmp_path / "o.html"), str(tmp_path / "n.html"), "--url", URL, "--json"]
    assert main([*args, "--selector", "a.lnk"]) == 1
    out = json.loads(capsys.readouterr().out)
    assert out[0]["status"] == "cosmetic" and out[0]["target"]["does"] == "opens shop.example/contact"
    assert main([*args, "--selector", "li"]) == 2
