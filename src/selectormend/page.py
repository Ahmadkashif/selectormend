"""Read a saved HTML page as a list of things a user can act on."""
from __future__ import annotations

import re
import warnings
from dataclasses import asdict, dataclass, field
from functools import cached_property
from urllib.parse import parse_qsl, unquote, urljoin, urlsplit

import cssselect
import html5lib
from lxml import etree

WAYBACK = re.compile(r"^(?:https?://web\.archive\.org)?/web/\d+[a-z_]*/", re.I)
TEXT_INPUTS = {"text", "search", "email", "tel", "url", "password", "number", "date", ""}
BUTTON_INPUTS = {"submit", "button", "image", "reset"}
LANDMARK_TAGS = {"header": "header", "nav": "nav", "footer": "footer", "main": "main"}
LANDMARK_ROLES = {"banner": "header", "navigation": "nav", "contentinfo": "footer", "main": "main"}
SEARCH_WORD = re.compile(r"search|(?:^|[^a-z])(?:q|query)(?:$|[^a-z])", re.I)


def squash(text: str | None) -> str:
    return re.sub(r"\s+", " ", (text or "").replace("\u00ad", "")).strip()


def words(text: str) -> list[str]:
    return re.findall(r"[^\W_]+", text.casefold())


@dataclass(frozen=True)
class Action:
    """What happens when the user operates the element, as far as the HTML says."""

    kind: str                  # go, submit, type, choose, toggle, script
    host: str = ""
    path: str = ""
    params: tuple = ()
    method: str = ""
    field: str = ""
    purpose: str = ""          # "search" when the control belongs to a search form

    def describe(self) -> str:
        where = self.host + (self.path or "/")
        if self.params:
            where += "?" + "&".join(f"{k}={v}" for k, v in self.params)
        if self.kind == "go":
            return f"opens {where}"
        if self.kind == "submit":
            return f"submits {self.purpose or 'a form'} to {where} ({self.method or 'get'})"
        if self.kind == "script":
            return "runs a script (target not visible in the HTML)"
        extra = f" for {self.purpose}" if self.purpose else ""
        return f"{self.kind}s into field '{self.field}'{extra}, sent to {where}"


@dataclass(frozen=True)
class Control:
    """One element, reduced to what a user or a check can rely on."""

    index: int
    tag: str
    role: str
    name: str
    action: Action
    landmark: str
    blocked: str               # why a user cannot use it, or ""
    attrs: dict = field(hash=False, compare=False, default_factory=dict)

    def as_dict(self) -> dict:
        d = asdict(self)
        d["does"] = self.action.describe()
        return d


class SelectorError(ValueError):
    """The check's selector is not valid CSS."""


class Page:
    def __init__(self, html: str | bytes, url: str):
        self.url = WAYBACK.sub("", url)
        if isinstance(html, bytes):
            # Old pages often declare one encoding and use another.
            try:
                html = html.decode("utf-8")
            except UnicodeDecodeError:
                html = html.decode("cp1252", "replace")
        html = re.sub(r"^\s*<\?xml[^>]*\?>", "", html)
        html = re.sub(r"[\x00-\x08\x0b\x0e-\x1f\ufffe\uffff]", "", html)
        # html5lib follows the browser rules for unclosed and misplaced tags.
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            self.root = html5lib.parse(html, treebuilder="lxml", namespaceHTMLElements=False).getroot()
        etree.strip_elements(self.root, etree.Comment, with_tail=False)
        base = self.root.find(".//base[@href]")
        self.base = urljoin(self.url, WAYBACK.sub("", base.get("href"))) if base is not None else self.url
        self.elements = [e for e in self.root.iter() if isinstance(e.tag, str)]
        self.order = {e: i for i, e in enumerate(self.elements)}

    def select(self, selector: str) -> list:
        try:
            path = cssselect.HTMLTranslator().css_to_xpath(selector)
        except cssselect.SelectorError as err:
            raise SelectorError(f"cannot read selector {selector!r}: {err}") from err
        return self.root.xpath(path)

    @cached_property
    def by_id(self) -> dict:
        out: dict = {}
        for e in self.elements:
            if e.get("id"):
                out.setdefault(e.get("id"), e)
        return out

    @cached_property
    def controls(self) -> list[Control]:
        return [c for c in (self.control(e) for e in self.elements) if c]

    @cached_property
    def usable(self) -> list[Control]:
        return [c for c in self.controls if not c.blocked]

    def element(self, control: Control):
        return self.elements[control.index]

    # -- reading one element ------------------------------------------------

    def control(self, e) -> Control | None:
        role = self.role(e)
        if not role:
            return None
        return Control(self.order[e], e.tag, role, self.name(e), self.action(e, role),
                       self.landmark(e), self.blocked(e), dict(e.attrib))

    def role(self, e) -> str:
        tag, typ = e.tag, (e.get("type") or "").strip().lower()
        explicit = (e.get("role") or "").strip().lower()
        if tag == "a" and e.get("href") is not None:
            return "button" if explicit == "button" and self._scripted(e) else "link"
        if tag == "area" and e.get("href"):
            return "link"
        if tag == "button":
            return "button"
        if tag == "input":
            if typ == "hidden":
                return ""
            if typ in BUTTON_INPUTS:
                return "button"
            if typ in ("checkbox", "radio"):
                return typ
            return "textbox"
        if tag == "select":
            return "combobox"
        if tag == "textarea":
            return "textbox"
        if explicit in ("button", "link"):
            return explicit
        return ""

    def _scripted(self, e) -> bool:
        href = (e.get("href") or "").strip().lower()
        return href in ("", "#") or href.startswith("javascript:")

    def text(self, e) -> str:
        bits: list[str] = []

        def walk(n, top=False):
            if not isinstance(n.tag, str) or n.tag in ("script", "style", "noscript", "template"):
                return
            if not top and (n.get("aria-hidden") == "true" or n.get("hidden") is not None):
                return
            if n.tag == "img" or (n.tag == "input" and n.get("type") == "image"):
                bits.append(n.get("alt") or "")
            if n.tag == "svg":
                bits.extend(t.text or "" for t in n.iter("title"))
                return
            bits.append(n.text or "")
            for child in n:
                walk(child)
                bits.append(child.tail or "")
                if isinstance(child.tag, str) and child.tag not in ("b", "i", "em", "strong", "span", "a"):
                    bits.append(" ")

        walk(e, True)
        return squash("".join(bits))

    def name(self, e) -> str:
        """A short version of the accessible name rules."""
        by = [self.by_id[i] for i in (e.get("aria-labelledby") or "").split() if i in self.by_id]
        if by:
            got = squash(" ".join(self.text(x) for x in by))
            if got:
                return got
        if squash(e.get("aria-label")):
            return squash(e.get("aria-label"))
        if e.tag in ("input", "select", "textarea"):
            typ = (e.get("type") or "").lower()
            if typ in BUTTON_INPUTS:
                for a in ("alt", "value", "title"):
                    if squash(e.get(a)):
                        return squash(e.get(a))
                return {"submit": "Submit", "reset": "Reset"}.get(typ, "")
            if e.get("id") in self.labels:
                return self.labels[e.get("id")]
            wrap = next(e.iterancestors("label"), None)
            if wrap is not None and self.text(wrap):
                return self.text(wrap)
            return squash(e.get("title") or e.get("placeholder") or "")
        return self.text(e) or squash(e.get("title"))

    @cached_property
    def labels(self) -> dict:
        return {x.get("for"): self.text(x) for x in self.root.iter("label")
                if x.get("for") and self.text(x)}

    def destination(self, raw: str, depth: int = 0) -> tuple[str, str, tuple]:
        raw = WAYBACK.sub("", raw.strip())
        try:
            u = urlsplit(urljoin(self.base, raw))
        except ValueError:
            return "", raw, ()
        # Look through "you are leaving this site" links to where they really go.
        for key, value in parse_qsl(u.query):
            if key.lower() in ("url", "u", "dest", "target") and re.match(r"https?://", value, re.I) and depth < 3:
                return self.destination(value, depth + 1)
        host = (u.hostname or "").lower().removeprefix("www.")
        path = re.sub(r"/{2,}", "/", unquote(u.path)).rstrip("/")
        path = re.sub(r"/(?:index|default)\.(?:html?|php|aspx?|cfm|jsp)$", "", path, flags=re.I)
        return host, path, tuple(sorted(parse_qsl(u.query, keep_blank_values=True)))

    def form_of(self, e):
        if e.get("form") and e.get("form") in self.by_id:
            return self.by_id[e.get("form")]
        return next(e.iterancestors("form"), None)

    def _is_search(self, e, form) -> bool:
        if e.tag == "input" and (e.get("type") or "").lower() == "search":
            return True
        if form is None:
            return bool(SEARCH_WORD.search(" ".join([e.get("id") or "", e.get("name") or "", self.name(e)])))
        if form.get("role") == "search" or any(a.get("role") == "search" for a in form.iterancestors()):
            return True
        boxes = [x for x in form.iter("input") if (x.get("type") or "").lower() in TEXT_INPUTS]
        if len(boxes) != 1:
            return False
        b = boxes[0]
        return bool(SEARCH_WORD.search(" ".join(
            [b.get("name") or "", b.get("id") or "", self.name(b), form.get("action") or "", form.get("id") or ""])))

    def action(self, e, role: str) -> Action:
        if role == "link" or (e.tag == "a" and not self._scripted(e)):
            href = (e.get("href") or "").strip()
            if not href or self._scripted(e):
                return Action("script")
            if href.lower().startswith(("mailto:", "tel:")):
                return Action("go", path=href.lower().split("?")[0])
            host, path, params = self.destination(href)
            if href.startswith("#"):
                return Action("go", host, path + href, params)
            return Action("go", host, path, params)
        form = self.form_of(e)
        purpose = "search" if self._is_search(e, form) else ""
        kinds = {"textbox": "type", "combobox": "choose", "checkbox": "toggle", "radio": "toggle"}
        submits = role == "button" and form is not None and (e.get("type") or "submit").lower() in ("submit", "image")
        if role == "button" and not submits:
            return Action("script", purpose=purpose)
        host = path = method = ""
        params: tuple = ()
        if form is not None:
            host, path, params = self.destination(form.get("action") or "")
            method = (form.get("method") or "get").lower()
        return Action(kinds.get(role, "submit"), host, path, params, method, e.get("name") or "", purpose)

    def landmark(self, e) -> str:
        for a in e.iterancestors():
            mark = LANDMARK_ROLES.get(a.get("role") or "") or LANDMARK_TAGS.get(a.tag)
            if mark:
                return mark
            tokens = set(re.split(r"[^a-z]+", f"{a.get('id') or ''} {a.get('class') or ''}".lower()))
            for t in ("footer", "nav", "header"):
                if t in tokens:
                    return t
        return ""

    def blocked(self, e) -> str:
        """Only what the HTML itself says. Style sheets are not read."""
        if e.get("disabled") is not None or e.get("aria-disabled") == "true":
            return "disabled"
        if any(a.tag == "fieldset" and a.get("disabled") is not None for a in e.iterancestors()):
            return "disabled"
        for a in [e, *e.iterancestors()]:
            style = re.sub(r"\s", "", (a.get("style") or "").lower())
            if a.get("hidden") is not None or "display:none" in style or "visibility:hidden" in style:
                return "hidden"
            if a.tag in ("noscript", "template"):
                return "hidden"
        return ""
