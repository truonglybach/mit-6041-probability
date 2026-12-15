"""Step 2: find the main content and strip page furniture. Pure rules, no model."""

from __future__ import annotations

import re
from urllib.parse import urljoin

from bs4 import BeautifulSoup, Comment, Tag

from .model import Profile

# Tried in order; the candidate holding the most text wins.
MAIN_SELECTORS = [
    "main",
    "[role=main]",
    "article",
    "#main-content",
    "#content",
    "#main",
    ".main-content",
    ".content",
    ".entry-content",
    ".post",
]

# Removed anywhere on the page before the main content is chosen.
GLOBAL_DROP = ["style", "noscript", "template", "link", "meta", "head > *"]

# Removed inside the main content.
LOCAL_DROP = [
    "nav",
    "aside",
    "form",
    "button",
    "input",
    "select",
    "textarea",
    "canvas",
    "[role=navigation]",
    "[role=banner]",
    "[role=contentinfo]",
    "[role=search]",
    "[role=complementary]",
    "[hidden]",
]

# class or id words that mark furniture
JUNK_WORD = re.compile(
    r"^(cookie\S*|consent|gdpr|breadcrumbs?|skip-?links?|skip-to-content|share|sharing|"
    r"social(-\S+)?|newsletter|subscribe|advert\S*|ads?|ad-\S+|promo\S*|sidebar|"
    r"related(-\S+)?|edit-?link|print-?link|site-header|site-footer|"
    r"\S*feedback\S*|\S*rating\S*|was-?this-?helpful\S*)$",
    re.I,
)
HIDDEN_STYLE = re.compile(r"display\s*:\s*none|visibility\s*:\s*hidden", re.I)

# Containers whose insides belong to a math renderer; cleaning leaves them alone.
MATH_CONTAINERS = re.compile(r"^(MathJax|katex|mjx)", re.I)

BLOCK_TAGS = {
    "p", "h1", "h2", "h3", "h4", "h5", "h6", "ul", "ol", "table", "pre",
    "blockquote", "dl", "figure", "details",
}


def parse(html: str) -> BeautifulSoup:
    return BeautifulSoup(html, "lxml")


def _classes_and_id(el: Tag) -> list[str]:
    words = list(el.get("class") or [])
    if el.get("id"):
        words.append(el["id"])
    return words


HEADINGS = ("h1", "h2", "h3", "h4", "h5", "h6")


def _is_junk(el: Tag) -> bool:
    """Furniture by class or id word.

    A heading is never furniture: its id is an anchor made from its own text, so a
    heading such as "Related content" or "Feedback for alerts" has id="related-content"
    or id="feedback-for-alerts". For the same reason a section whose id is made from
    its own heading isn't furniture (pandoc writes <section id="related-work"><h2>
    Related work</h2>...), while <section id="site-feedback"><h2>Feedback</h2> is.
    """
    if el.name in HEADINGS:
        return False
    if any(JUNK_WORD.match(c) for c in el.get("class") or []):
        return True
    eid = el.get("id")
    if not (eid and JUNK_WORD.match(eid)):
        return False
    head = el.find(HEADINGS)
    return head is None or _slug(head.get_text(" ", strip=True)) != _slug(eid)


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def in_math(el: Tag) -> bool:
    for node in [el, *el.parents]:
        if not isinstance(node, Tag):
            continue
        if node.name in ("math", "mjx-container"):
            return True
        if any(MATH_CONTAINERS.match(c) for c in node.get("class") or []):
            return True
    return False


def _is_math_script(el: Tag) -> bool:
    return el.name == "script" and str(el.get("type", "")).lower().startswith("math/tex")


def absolutize(soup: BeautifulSoup, base_url: str | None) -> None:
    base_tag = soup.find("base", href=True)
    if base_tag and base_url:
        base_url = urljoin(base_url, base_tag["href"])
    elif base_tag:
        base_url = base_tag["href"]

    for img in soup.find_all("img"):
        # Lazy-loaded images keep the real address in data-src.
        lazy = img.get("data-src") or img.get("data-original")
        if lazy and (not img.get("src") or str(img.get("src")).startswith("data:")):
            img["src"] = lazy
        if img.has_attr("srcset"):
            del img["srcset"]

    for tag, attr in (("a", "href"), ("img", "src"), ("iframe", "src"), ("video", "src"),
                      ("audio", "src"), ("source", "src"), ("embed", "src"), ("object", "data")):
        for el in soup.find_all(tag):
            val = el.get(attr)
            if not val:
                continue
            val = str(val).strip()
            if val.lower().startswith("javascript:"):
                del el[attr]
                continue
            if val.startswith("#") or re.match(r"^(mailto|tel|data):", val, re.I):
                continue
            if base_url:
                el[attr] = urljoin(base_url, val)


def _global_clean(soup: BeautifulSoup, profile: Profile) -> None:
    for c in soup.find_all(string=lambda s: isinstance(s, Comment)):
        c.extract()
    for el in soup.find_all("script"):
        if not _is_math_script(el):
            el.decompose()
    for sel in GLOBAL_DROP:
        for el in soup.select(sel):
            el.decompose()
    for sel in profile.remove_selectors:
        for el in soup.select(sel):
            el.decompose()


def _text_len(el: Tag) -> int:
    return len(el.get_text(" ", strip=True))


def select_main(soup: BeautifulSoup, profile: Profile) -> Tag:
    body = soup.body or soup
    if profile.main_selector:
        found = soup.select_one(profile.main_selector)
        if found is not None:
            return found
    candidates: list[Tag] = []
    for sel in MAIN_SELECTORS:
        candidates.extend(soup.select(sel))
    if not candidates:
        return body
    best = max(candidates, key=_text_len)
    total = _text_len(body)
    # A tiny "main" (a cookie notice in <article>, say) is not the content.
    if total and _text_len(best) < 0.25 * total:
        return body
    return best


FOOTNOTE_CONTAINER = "[role=doc-endnotes], .footnotes, .footnote, #footnotes, .references"


def _is_footnotes(el: Tag) -> bool:
    """Footnotes often sit in <aside> or <footer>; those must survive cleaning."""
    if el.get("role") == "doc-endnotes":
        return True
    if any(w in ("footnotes", "footnote", "references") for w in _classes_and_id(el)):
        return True
    return el.select_one(FOOTNOTE_CONTAINER) is not None


def _unfold_tabs(main: Tag) -> None:
    """Tabbed content: every panel but the first is hidden. Keep all panels,
    label each with its tab's name, and drop the tab bar."""
    panels = main.select("[role=tabpanel]")
    for panel in panels:
        for attr in ("hidden", "aria-hidden"):
            if panel.has_attr(attr):
                del panel[attr]
        pid = panel.get("id")
        tab = None
        if pid:
            tab = main.find(attrs={"role": "tab", "aria-controls": pid}) or main.find("a", href=f"#{pid}")
        if tab is None and panel.get("aria-labelledby"):
            tab = main.find(id=panel["aria-labelledby"])
        label = tab.get_text(" ", strip=True) if tab is not None else ""
        if label:
            p = BeautifulSoup("<p><strong></strong></p>", "html.parser").p
            p.strong.string = f"Tab: {label}"
            panel.insert(0, p)
    if panels:
        for tl in main.select("[role=tablist]"):
            tl.decompose()


def _local_clean(main: Tag) -> None:
    _unfold_tabs(main)
    for sel in LOCAL_DROP:
        for el in main.select(sel):
            if el.decomposed or el is main or in_math(el):
                continue
            if el.name in ("aside", "footer") and _is_footnotes(el):
                el.name = "section"  # keep the container so it can be removed once emptied
                continue
            el.decompose()

    # header/footer: drop page chrome, keep an article's own title and footnotes.
    for el in main.find_all(["header", "footer"]):
        if el is main:
            continue
        keep = el.find(["h1", "h2", "h3", "h4", "h5", "h6"]) if el.name == "header" else _is_footnotes(el)
        if not keep:
            el.decompose()
        else:
            el.unwrap()

    for el in main.find_all(True):
        if el.decomposed or el is main or in_math(el):
            continue
        if el.get("aria-hidden") == "true" or HIDDEN_STYLE.search(str(el.get("style", ""))):
            el.decompose()
            continue
        if _is_junk(el) and not _is_footnotes(el):
            el.decompose()

    for el in main.find_all("svg"):
        if not in_math(el):
            el.decompose()

    # A heading that holds only an image (an authoring slip, e.g. "## ![shot](...)")
    # is not a heading: keep the image as a paragraph so it doesn't break lists.
    for el in main.find_all(["h1", "h2", "h3", "h4", "h5", "h6"]):
        if el.decomposed or in_math(el) or el.get_text(strip=True):
            continue
        if el.find("img") is not None and el.find(["math", "script"]) is None:
            el.name = "p"
            el.attrs.pop("id", None)

    # Menus and toggles that are empty once their buttons are gone.
    for el in main.find_all("details"):
        if el.decomposed:
            continue
        body = [c for c in el.children if getattr(c, "name", None) != "summary"]
        if not any((c.get_text(strip=True) if hasattr(c, "get_text") else str(c).strip()) for c in body) \
                and el.find(["img", "table"]) is None:
            el.decompose()


def assign_block_ids(main: Tag) -> dict[str, Tag]:
    """Tag the outermost content blocks so failures can be traced to one of them."""
    blocks: dict[str, Tag] = {}

    def walk(el: Tag) -> None:
        for child in el.find_all(True, recursive=False):
            is_block = child.name in BLOCK_TAGS or (
                child.name in ("div", "section")
                and any(s.strip() for s in child.find_all(string=True, recursive=False))
            )
            if is_block and not in_math(child):
                bid = f"b{len(blocks) + 1}"
                child["data-h2m-id"] = bid
                blocks[bid] = child
            else:
                walk(child)

    walk(main)
    return blocks


def page_title(soup: BeautifulSoup) -> str:
    if soup.title and soup.title.string:
        return soup.title.string.strip()
    h1 = soup.find("h1")
    return h1.get_text(" ", strip=True) if h1 else ""


def _in_page_targets(main: Tag) -> set[str]:
    return {str(a["href"])[1:] for a in main.find_all("a", href=True)
            if str(a["href"]).startswith("#") and len(str(a["href"])) > 1}


def extract(html: str, base_url: str | None, profile: Profile) -> tuple[BeautifulSoup, Tag, str, list[str]]:
    """Returns the soup, the main content, the page title, and the in-page link
    targets that cleaning removed (a sign cleaning threw away real content)."""
    soup = parse(html)
    title = page_title(soup)
    absolutize(soup, base_url)
    _global_clean(soup, profile)
    main = select_main(soup, profile)
    before = {t for t in _in_page_targets(main) if main.find(id=t) is not None}
    _local_clean(main)
    lost = sorted(t for t in before if main.find(id=t) is None and t in _in_page_targets(main))
    return soup, main, title, lost
