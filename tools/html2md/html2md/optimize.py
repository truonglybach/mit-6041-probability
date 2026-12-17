"""Optimized layer (L2) for converted Microsoft Learn pages. No LLM calls.

Reads L1 pages (`<id>.md`, as html2md writes them) with their L0 page HTML and writes:

- pages/<batch key>/<id>.md  enriched pages: L1 frontmatter plus page metadata, cleanup
                             rules applied and counted, links into the corpus made local
- chunks.jsonl               heading-based chunks with breadcrumbs, for retrieval
- manifest.jsonl             one row per page: frontmatter, sizes, chunk count
- links.jsonl                one row per link: target, resolved page, anchor found
- report.json                counts per rule, quirks, checks, skipped duplicates

Rules follow the Data Curation Standard v0.5 (sections 7, 8, 10, 11 and 12.2) of the
compliance knowledge base. Usage:

    python -m html2md.optimize --batches batches.json --out DIR [--previous report.json]

`batches.json` is a list of {"key", "batch", "tier", "collection", "pages", "html"}: `pages`
holds the L1 `<id>.md` files of one batch, `html` the matching `<id>.html` L0 files. Batches
are read in the order given; a page id already seen in an earlier batch is skipped and
reported as a duplicate.
"""

from __future__ import annotations

import argparse
import html as htmllib
import json
import math
import os
import re
import sys
from collections import Counter
from dataclasses import dataclass, field

from . import __version__

OPTIMIZER = f"html2md.optimize {__version__}"

# Settings (Data Curation Standard section 11). Sizes are estimated tokens: ceil(chars / 4).
TARGET_TOKENS = 1000
CAP_TOKENS = 1500
MIN_TOKENS = 100
DUPLICATE_MIN_WORDS = 20
# Check 12.2.6: a rule's count fails the run when it exceeds
# JUMP_FACTOR * (previous count per page) * pages + JUMP_SLACK.
JUMP_FACTOR = 2.0
JUMP_SLACK = 20

L1_FIELDS = ["title", "source_url", "fetched_at", "source_sha256", "converter", "status"]
L2_FIELDS = ["id", "description", "product", "area", "doc_type", "doc_date", "updated_at",
             "tier", "batch", "collection", "quirks", "est_tokens", "authority",
             "curation_status", "optimizer"]
STATUS_VALUES = {"pass", "warnings", "flagged"}
QUIRKS = ["bare_callout", "duplicate_paragraphs", "agent_directed_text", "stray_html",
          "unrendered_md_links", "no_doc_date", "oversized_block"]
# ms.topic values listed in the Data Curation Standard section 10. Others are reported as new.
KNOWN_DOC_TYPES = {
    "how-to", "install-set-up-deploy", "tutorial", "quickstart", "get-started",
    "upgrade-and-migration-article", "checklist", "sample", "concept-article", "article",
    "best-practice", "example-scenario", "solution-overview", "feature-guide", "integration",
    "partner-tools", "product-comparison", "overview", "landing-page", "hub-page",
    "marketing-hub", "browse-hub", "reference", "generated-reference", "error-reference",
    "glossary", "feature-availability", "whats-new", "release-notes", "limits-and-quotas",
    "troubleshooting", "troubleshooting-general", "faq", "archived", "unknown",
    # First seen in the 2026-12-17 backfill; to be added to the standard's section 10 table.
    "reference-architecture", "end-user-help", "topic-hub",
}

# C-21: leftover Learn page chrome, removed only as whole lines outside code and tables.
CHROME_LINES = [
    "Ask Learn", "Feedback", "Summarize this article", "Was this page helpful?",
    "Is this page helpful?", "Yes No", "Provide product feedback", "Submit and view feedback for",
    "Exit focus mode", "Focus mode", "Read in English", "Table of contents",
]
# C-08: tracking parameters removed from URLs (names compared without case).
TRACKING_PARAMS = {"msockid", "wt.mc_id", "ocid"}
# C-13: images in table cells that mean "supported". Alt text compared without case and
# trailing period; images with empty alt text are matched by file name.
SUPPORTED_ALTS = {"check mark", "checkmark", "supported", "yes",
                  "check mark indicating this capability is supported",
                  "image of a checkmark for yes"}
SUPPORTED_FILES = {"yes-icon.png", "check-yes.svg", "check-yes.png", "green-check.png",
                   "check-mark.png", "checkmark.png", "e8-icon-yes.svg", "e8-icon-yes-small.svg",
                   "defender-portal-icon-check-mark.png"}
# C-24: presentation attributes stripped from HTML table tags.
TABLE_ATTR = re.compile(r'\s(class|style|id|data-[\w-]+)\s*=\s*("[^"]*"|\'[^\']*\'|[^\s>]+)')
# C-25: text addressed to AI agents (flagged, not removed).
AGENT_PATTERNS = [
    re.compile(r"\bignore (all |any )?(the )?(previous|prior|above) instructions\b", re.I),
    re.compile(r"\bas an ai (language )?model\b", re.I),
    re.compile(r"\byou are an? (ai|large language model|llm)\b", re.I),
    re.compile(r"\b(note|instructions?|message) (to|for) (ai|llms?|language models?|ai agents?|ai assistants?)\b", re.I),
]
# Section 8: HTML allowed in L1 to L3. Other HTML element names are flagged as stray_html.
ALLOWED_HTML = {"table", "thead", "tbody", "tr", "th", "td", "p", "ul", "ol", "li", "a", "code",
                "strong", "em", "br", "sup", "sub", "details", "summary"}
HTML_ELEMENTS = {
    "a", "abbr", "address", "article", "aside", "audio", "b", "bdi", "bdo", "blockquote",
    "body", "br", "button", "canvas", "caption", "cite", "code", "col", "colgroup", "data",
    "dd", "del", "details", "dfn", "dialog", "div", "dl", "dt", "em", "embed", "fieldset",
    "figcaption", "figure", "font", "footer", "form", "h1", "h2", "h3", "h4", "h5", "h6",
    "head", "header", "hr", "html", "i", "iframe", "img", "input", "ins", "kbd", "label",
    "legend", "li", "link", "main", "mark", "meta", "meter", "nav", "noscript", "object",
    "ol", "optgroup", "option", "output", "p", "picture", "pre", "progress", "q", "s", "samp",
    "script", "section", "select", "small", "source", "span", "strong", "style", "sub",
    "summary", "sup", "svg", "table", "tbody", "td", "template", "textarea", "tfoot", "th",
    "thead", "time", "title", "tr", "track", "u", "ul", "var", "video", "wbr",
}

FENCE = re.compile(r"^\s*(`{3,}|~{3,})")
HEADING = re.compile(r"^(#{1,6})\s+(.*?)\s*#*\s*$")
LIST_ITEM = re.compile(r"^(\s*)([-*+]|\d{1,9}[.)])(\s+|$)")
INLINE_CODE = re.compile(r"(`+)(?:(?!\1).)+?\1")
TAG = re.compile(r"</?([a-zA-Z][a-zA-Z0-9]*)(?=[\s/>])")
URL = re.compile(r"https?://[^\s<>\"'`)\]\x00]+")
BARE_CALLOUT = re.compile(r"^\**(Note|Important|Tip|Warning|Caution)\**:?\**$")
META = re.compile(r"<meta\s[^>]*>", re.I)
ATTR = re.compile(r'([\w.:-]+)\s*=\s*("([^"]*)"|\'([^\']*)\')')
ID_ATTR = re.compile(r'\sid\s*=\s*"([^"]+)"')
HEADING_HTML = re.compile(r"<h([2-6])\b[^>]*\bid=\"([^\"]+)\"[^>]*>(.*?)</h\1>", re.S | re.I)


def est_tokens(text: str) -> int:
    return math.ceil(len(text) / 4)


# ---------------------------------------------------------------- frontmatter

def parse_frontmatter(text: str) -> tuple[dict, str]:
    """Split a page into its frontmatter (JSON-quoted YAML values, as html2md writes them) and body."""
    if not text.startswith("---\n"):
        raise ValueError("no frontmatter")
    end = text.index("\n---\n", 4)
    fm = {}
    for line in text[4:end].split("\n"):
        if not line.strip():
            continue
        key, _, value = line.partition(":")
        value = value.strip()
        try:
            fm[key.strip()] = json.loads(value)
        except json.JSONDecodeError:
            fm[key.strip()] = value
    return fm, text[end + 5:]


def dump_frontmatter(fm: dict) -> str:
    lines = ["---"]
    for key, value in fm.items():
        lines.append(f"{key}: {json.dumps(value, ensure_ascii=False)}")
    lines.append("---")
    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------- page HTML

def read_html_meta(html: str) -> dict:
    """Learn's page metadata from the meta tags (DEC-0041)."""
    meta = {}
    head = html[: html.find("</head>")] if "</head>" in html else html
    for tag in META.findall(head):
        attrs = {m.group(1).lower(): htmllib.unescape(m.group(3) if m.group(3) is not None else m.group(4))
                 for m in ATTR.finditer(tag)}
        name = attrs.get("name") or attrs.get("property")
        if name and "content" in attrs and name not in meta:
            meta[name] = attrs["content"].strip()
    return meta


def html_anchors(html: str) -> tuple[set[str], dict[str, str]]:
    """All element ids in the page, and heading text -> heading id for h2 to h6."""
    ids = set(ID_ATTR.findall(html))
    headings = {}
    for _level, hid, inner in HEADING_HTML.findall(html):
        if hid.startswith("ms--"):
            continue
        headings.setdefault(norm_heading(htmllib.unescape(re.sub(r"<[^>]+>", "", inner))), hid)
    return ids, headings


def norm_heading(text: str) -> str:
    text = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", text)
    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", text)
    text = re.sub(r"[*_`\\]", "", text)
    return re.sub(r"\s+", " ", text).strip().lower()


def slugify(text: str) -> str:
    s = norm_heading(text)
    s = re.sub(r"[^\w\s-]", "", s)
    return re.sub(r"\s+", "-", s).strip("-")


# ---------------------------------------------------------------- URLs

LOCALE = re.compile(r"^/[a-z]{2}(-[a-z]{2,4})?(?=/)", re.I)


def compare_key(url: str) -> str | None:
    """learn.microsoft.com URL -> key without case, locale, query, fragment and trailing slash."""
    m = re.match(r"https?://learn\.microsoft\.com(/[^?#]*)?", url, re.I)
    if not m:
        return None
    path = LOCALE.sub("", m.group(1) or "/").rstrip("/").lower()
    return path or "/"


def strip_tracking(url: str, counts: Counter) -> str:
    if "?" not in url:
        return url
    base, _, rest = url.partition("?")
    query, hash_, frag = rest.partition("#")
    kept = []
    for part in query.split("&"):
        name = part.split("=", 1)[0].lower()
        if name in TRACKING_PARAMS:
            counts[f"C-08 tracking parameter {name}"] += 1
        else:
            kept.append(part)
    new = base + ("?" + "&".join(kept) if kept and any(kept) else "")
    return new + (hash_ + frag if hash_ else "")


# ---------------------------------------------------------------- blocks

@dataclass
class Block:
    kind: str  # heading, code, quote, table, htmltable, details, list, para, html
    start: int
    end: int  # inclusive line index
    level: int = 0
    text: str = ""


def parse_blocks(lines: list[str]) -> list[Block]:
    blocks, i, n = [], 0, len(lines)
    while i < n:
        line = lines[i]
        if not line.strip():
            i += 1
            continue
        m = FENCE.match(line)
        if m:
            j = _fence_end(lines, i, m.group(1))
            blocks.append(Block("code", i, j)); i = j + 1; continue
        h = HEADING.match(line)
        if h:
            blocks.append(Block("heading", i, i, len(h.group(1)), h.group(2))); i += 1; continue
        if line.startswith(">"):
            j = i
            while j + 1 < n and lines[j + 1].startswith(">"):
                j += 1
            blocks.append(Block("quote", i, j)); i = j + 1; continue
        stripped = line.lstrip()
        if stripped.lower().startswith("<table"):
            j = _until(lines, i, "</table>")
            blocks.append(Block("htmltable", i, j)); i = j + 1; continue
        if stripped.lower().startswith("<details"):
            j = _until(lines, i, "</details>")
            blocks.append(Block("details", i, j)); i = j + 1; continue
        if line.startswith("|"):
            j = i
            while j + 1 < n and lines[j + 1].startswith("|"):
                j += 1
            blocks.append(Block("table", i, j)); i = j + 1; continue
        if LIST_ITEM.match(line):
            j = _list_end(lines, i)
            blocks.append(Block("list", i, j)); i = j + 1; continue
        j = i
        while j + 1 < n and lines[j + 1].strip() and not _starts_block(lines[j + 1]):
            j += 1
        blocks.append(Block("para", i, j)); i = j + 1
    return blocks


def _starts_block(line: str) -> bool:
    return bool(FENCE.match(line) or HEADING.match(line) or line.startswith((">", "|"))
                or line.lstrip().lower().startswith(("<table", "<details")))


def _fence_end(lines: list[str], i: int, fence: str) -> int:
    char, size = fence[0], len(fence)
    for j in range(i + 1, len(lines)):
        m = FENCE.match(lines[j])
        if m and m.group(1)[0] == char and len(m.group(1)) >= size and not lines[j].strip()[len(m.group(1)):].strip():
            return j
    return len(lines) - 1


def _until(lines: list[str], i: int, closing: str) -> int:
    depth = 0
    opening = closing.replace("/", "")[:-1]  # "<table" or "<details"
    for j in range(i, len(lines)):
        low = lines[j].lower()
        depth += low.count(opening) - low.count(closing)
        if depth <= 0 and closing in low:
            return j
    return len(lines) - 1


def _list_end(lines: list[str], i: int) -> int:
    """A list runs over its items, indented continuation lines and blank lines between them."""
    n, j, in_code, fence = len(lines), i, False, ""
    k = i
    while k + 1 < n:
        nxt = lines[k + 1]
        m = FENCE.match(nxt)
        if in_code:
            k += 1
            if m and m.group(1)[0] == fence[0] and len(m.group(1)) >= len(fence):
                in_code = False
            j = k
            continue
        if not nxt.strip():
            k += 1
            continue
        if nxt.startswith((" ", "\t")) or LIST_ITEM.match(nxt):
            if m:
                in_code, fence = True, m.group(1)
            k += 1
            j = k
            continue
        break
    return j


def list_items(lines: list[str], block: Block) -> list[tuple[int, int]]:
    """Top-level item ranges of a list block."""
    base = len(LIST_ITEM.match(lines[block.start]).group(1))
    starts, in_code, fence = [], False, ""
    for k in range(block.start, block.end + 1):
        line = lines[k]
        m = FENCE.match(line)
        if in_code:
            if m and m.group(1)[0] == fence[0] and len(m.group(1)) >= len(fence):
                in_code = False
            continue
        if m:
            in_code, fence = True, m.group(1)
            continue
        li = LIST_ITEM.match(line)
        if li and len(li.group(1)) == base:
            starts.append(k)
    return [(s, (starts[x + 1] - 1 if x + 1 < len(starts) else block.end)) for x, s in enumerate(starts)]


# ---------------------------------------------------------------- body rules

def split_code(lines: list[str]) -> list[bool]:
    """True for lines inside fenced code blocks (fence lines included)."""
    flags, in_code, fence = [], False, ""
    for line in lines:
        m = FENCE.match(line)
        if in_code:
            flags.append(True)
            if m and m.group(1)[0] == fence[0] and len(m.group(1)) >= len(fence) and not line.strip()[len(m.group(1)):].strip():
                in_code = False
            continue
        if m:
            in_code, fence = True, m.group(1)
            flags.append(True)
            continue
        flags.append(False)
    return flags


def mask_inline_code(line: str) -> tuple[str, list[str]]:
    saved = []

    def keep(m):
        saved.append(m.group(0))
        return f"\x00{len(saved) - 1}\x00"

    return INLINE_CODE.sub(keep, line), saved


def unmask(line: str, saved: list[str]) -> str:
    return re.sub(r"\x00(\d+)\x00", lambda m: saved[int(m.group(1))], line)


def table_flags(lines: list[str], code: list[bool]) -> list[bool]:
    """True for lines inside HTML tables."""
    flags, depth = [], 0
    for line, is_code in zip(lines, code):
        if is_code:
            flags.append(False)
            continue
        low = line.lower()
        opened = low.count("<table")
        flags.append(depth > 0 or opened > 0)
        depth = max(0, depth + opened - low.count("</table>"))
    return flags


SUPPORTED_MD_IMAGE = re.compile(r"!\[([^\]]*)\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
IMG_TAG = re.compile(r"<img\b[^>]*>", re.I)


def is_supported_image(alt: str, src: str) -> bool:
    a = alt.strip().rstrip(".").strip().lower()
    if a:
        return a in SUPPORTED_ALTS
    return src.split("?")[0].split("#")[0].rsplit("/", 1)[-1].lower() in SUPPORTED_FILES


def apply_line_rules(body: str, counts: Counter) -> str:
    """C-21 chrome, C-08 tracking, C-13 supported images, C-24 table attributes, C-23 whitespace."""
    lines = body.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    code = split_code(lines)
    in_table = table_flags(lines, code)
    out = []
    for line, is_code, tbl in zip(lines, code, in_table):
        if is_code:
            out.append(line)
            continue
        stripped = line.rstrip()
        if stripped != line:
            counts["C-23 trailing whitespace"] += 1
        line = stripped
        if not tbl and not line.startswith("|") and line.strip() in CHROME_LINES:
            counts[f"C-21 chrome '{line.strip()}'"] += 1
            continue
        masked, saved = mask_inline_code(line)
        masked = URL.sub(lambda m: strip_tracking(m.group(0), counts), masked)
        if line.startswith("|") or tbl:
            def md_img(m):
                if is_supported_image(m.group(1), m.group(2)):
                    counts["C-13 supported image to Yes"] += 1
                    return "Yes"
                return m.group(0)

            def linked_img(m):
                inner = SUPPORTED_MD_IMAGE.match(m.group(1))
                return m.group(1) if inner and is_supported_image(inner.group(1), inner.group(2)) else m.group(0)

            # A supported image wrapped in a link to itself (lightbox) becomes the image, then Yes.
            masked = re.sub(r"\[(!\[[^\]]*\]\([^)]*\))\]\([^)]*\)", linked_img, masked)
            masked = SUPPORTED_MD_IMAGE.sub(md_img, masked)

            def img_tag(m):
                attrs = {a.group(1).lower(): (a.group(3) if a.group(3) is not None else a.group(4)) for a in ATTR.finditer(m.group(0))}
                if is_supported_image(htmllib.unescape(attrs.get("alt", "")), attrs.get("src", "")):
                    counts["C-13 supported image to Yes"] += 1
                    return "Yes"
                return m.group(0)

            masked = IMG_TAG.sub(img_tag, masked)
        if tbl:
            def drop_attr(a):
                counts[f"C-24 table attribute {a.group(1).split('-')[0]}"] += 1
                return ""

            def strip_attrs(m):
                return TABLE_ATTR.sub(drop_attr, m.group(0))

            masked = re.sub(r"<(table|thead|tbody|tr|th|td|p|ul|ol|li|a|code|strong|em|br|sup|sub|col|colgroup)\b[^>]*>", strip_attrs, masked, flags=re.I)
        out.append(unmask(masked, saved))
    # C-23: one blank line between blocks (outside code), no leading or trailing blank lines.
    result, blank = [], 0
    code = split_code(out)
    for line, is_code in zip(out, code):
        if not is_code and not line.strip():
            blank += 1
            if blank > 1:
                counts["C-23 extra blank line"] += 1
                continue
        else:
            blank = 0
        result.append(line)
    while result and not result[0].strip():
        result.pop(0)
    while result and not result[-1].strip():
        result.pop()
    return "\n".join(result) + "\n"


# ---------------------------------------------------------------- links

@dataclass
class Link:
    kind: str
    url: str
    resolved: str | None = None
    anchor: str | None = None
    anchor_found: bool | None = None
    local: str | None = None


def _md_link_targets(line: str):
    """Yield (start, end, url) for the target of every markdown link or image in a line."""
    i = 0
    while True:
        k = line.find("](", i)
        if k < 0:
            return
        start = k + 2
        depth, j = 0, start
        while j < len(line):
            c = line[j]
            if c == "(":
                depth += 1
            elif c == ")":
                if depth == 0:
                    break
                depth -= 1
            elif c.isspace():
                break
            j += 1
        yield start, j, line[start:j]
        i = j


def rewrite_links(body: str, page: "Page", corpus: "Corpus", links: list[Link], counts: Counter) -> str:
    """C-07: links into the corpus become relative links; every link is recorded."""
    lines = body.split("\n")
    code = split_code(lines)
    out = []
    for line, is_code in zip(lines, code):
        if is_code:
            out.append(line)
            continue
        masked, saved = mask_inline_code(line)
        pieces, pos = [], 0
        for s, e, url in _md_link_targets(masked):
            is_image = _is_image_target(masked, s)
            if is_image or not re.match(r"https?://", url, re.I):
                continue
            new = _resolve(url, "markdown", page, corpus, links, counts)
            if new is not None:
                pieces.append(masked[pos:s]); pieces.append(new); pos = e
        masked = "".join(pieces) + masked[pos:]

        def autolink(m):
            new = _resolve(m.group(1), "autolink", page, corpus, links, counts)
            return f"[{m.group(1)}]({new})" if new is not None else m.group(0)

        masked = re.sub(r"<(https?://[^>\s]+)>", autolink, masked)

        def href(m):
            new = _resolve(m.group(2), "href", page, corpus, links, counts)
            return f"{m.group(1)}{new}{m.group(3)}" if new is not None else m.group(0)

        masked = re.sub(r'(<a\b[^>]*\bhref=")(https?://[^"]+)(")', href, masked, flags=re.I)
        out.append(unmask(masked, saved))
    return "\n".join(out)


def _is_image_target(line: str, target_start: int) -> bool:
    """True when the `](` before target_start closes an image's alt text."""
    depth, i = 0, target_start - 3
    while i >= 0:
        c = line[i]
        if c == "]":
            depth += 1
        elif c == "[":
            if depth == 0:
                return i > 0 and line[i - 1] == "!"
            depth -= 1
        i -= 1
    return False


def _resolve(url: str, kind: str, page: "Page", corpus: "Corpus", links: list[Link], counts: Counter) -> str | None:
    key = compare_key(url)
    target = corpus.by_key.get(key) if key else None
    frag = url.split("#", 1)[1] if "#" in url else None
    link = Link(kind, url, anchor=frag or None)
    links.append(link)
    if target is None:
        return None
    link.resolved = target.id
    if frag:
        found = frag in target.anchors or frag.lower() in target.anchors_lower
        link.anchor_found = found
    if target.id == page.id and frag:
        local = f"#{frag}"
    else:
        local = f"../{target.key}/{target.id}.md" + (f"#{frag}" if frag else "")
    link.local = local
    counts["C-07 link made local"] += 1
    return local


# ---------------------------------------------------------------- quirks

def find_quirks(body: str, blocks: list[Block], lines: list[str], meta_date: str) -> dict[str, int]:
    found = Counter()
    code = split_code(lines)
    seen = Counter()
    for b in blocks:
        if b.kind == "para":
            text = "\n".join(lines[b.start:b.end + 1]).strip()
            if BARE_CALLOUT.match(text):
                found["bare_callout"] += 1
            if len(text.split()) >= DUPLICATE_MIN_WORDS:
                seen[re.sub(r"\s+", " ", text)] += 1
    found["duplicate_paragraphs"] = sum(c - 1 for c in seen.values() if c > 1)
    for line, is_code in zip(lines, code):
        if is_code:
            continue
        masked, _ = mask_inline_code(line)
        if any(p.search(masked) for p in AGENT_PATTERNS):
            found["agent_directed_text"] += 1
        for t in TAG.findall(masked):
            t = t.lower()
            if t in HTML_ELEMENTS and t not in ALLOWED_HTML:
                found["stray_html"] += 1
        for s, e, url in _md_link_targets(masked):
            if url and not re.match(r"(https?:|mailto:|#)", url, re.I):
                found["unrendered_md_links"] += 1
    if not meta_date:
        found["no_doc_date"] = 1
    return {k: v for k, v in found.items() if v}


# ---------------------------------------------------------------- chunks

@dataclass
class Part:
    lines: list[str]
    start: int = -1  # first and last body line (parts without repeated lines only)
    end: int = -1
    header_lines: int = 0  # repeated table header lines at the start (not in the page body)
    footer_lines: int = 0  # repeated closing lines at the end (not in the page body)
    path: list[str] = field(default_factory=list)  # headings above the part, H2 down
    anchor: str = ""
    oversized: bool = False

    @property
    def text(self) -> str:
        return "\n".join(self.lines).strip("\n")


def chunk_page(body: str, title: str, anchor_for, target=TARGET_TOKENS, cap=CAP_TOKENS,
               minimum=MIN_TOKENS) -> list[Part]:
    lines = body.rstrip("\n").split("\n")
    blocks = parse_blocks(lines)
    # Heading path and anchor in force at each block.
    path: list[tuple[int, str]] = []
    info = []
    for b in blocks:
        if b.kind == "heading" and b.level >= 2:
            path = [p for p in path if p[0] < b.level] + [(b.level, b.text)]
        info.append(list(path))
    # Leave room for the breadcrumb line that starts every chunk.
    crumb = max((est_tokens(" > ".join([title] + [t for _, t in p])) + 1 for p in info), default=0)
    target, cap = max(1, target - crumb), max(1, cap - crumb)

    def toks(seg: list[int]) -> int:
        return est_tokens("\n".join(lines[blocks[seg[0]].start:blocks[seg[-1]].end + 1]))

    def split_at(seg: list[int], level: int) -> list[list[int]]:
        groups, cur = [], []
        for idx in seg:
            b = blocks[idx]
            if b.kind == "heading" and b.level == level and cur:
                groups.append(cur); cur = []
            cur.append(idx)
        if cur:
            groups.append(cur)
        return groups

    all_idx = list(range(len(blocks)))
    if not all_idx:
        return []
    units = []
    for g in split_at(all_idx, 2):
        if toks(g) <= cap:
            units.append(g)
        else:
            for h in split_at(g, 3):
                units.append(h)
    units = merge_small_capped(units, toks, minimum, cap)

    parts: list[Part] = []
    for u in units:
        if toks(u) <= cap:
            parts.append(_make_part(lines, blocks[u[0]].start, blocks[u[-1]].end, info[u[0]], anchor_for))
        else:
            parts.extend(_pack(lines, blocks, u, info, anchor_for, target, cap))
    return parts


def merge_small_capped(groups, toks, minimum, cap):
    """Merge a group under `minimum` into the next one, or the last one into the previous one.

    A merged group over the cap is packed later, so the small group still travels with the
    start of the next section.
    """
    out, carry = [], None
    for i, g in enumerate(groups):
        if carry is not None:
            g = carry + g
            carry = None
        if toks(g) < minimum and i < len(groups) - 1:
            carry = g
            continue
        out.append(g)
    if carry is not None:
        out.append(carry)
    if len(out) > 1 and toks(out[-1]) < minimum and toks(out[-2] + out[-1]) <= cap:
        out[-2:] = [out[-2] + out[-1]]
    return out


def _make_part(lines, start, end, path, anchor_for, header=None, footer=None, oversized=False) -> Part:
    body = lines[start:end + 1]
    head = header or []
    foot = footer or []
    return Part(head + body + foot, -1 if head or foot else start, -1 if head or foot else end,
                len(head), len(foot), [t for _, t in path], anchor_for(path), oversized)


def _pack(lines, blocks, u, info, anchor_for, target, cap) -> list[Part]:
    """Greedy packing of blocks up to the target; oversized tables and lists are split."""
    parts: list[Part] = []
    cur: list[int] = []

    def flush():
        if cur:
            parts.append(_make_part(lines, blocks[cur[0]].start, blocks[cur[-1]].end, info[cur[0]], anchor_for))
            cur.clear()

    for idx in u:
        b = blocks[idx]
        size = est_tokens("\n".join(lines[b.start:b.end + 1]))
        if size > cap:
            # Headings just above the block travel with its first part.
            lead = []
            while cur and blocks[cur[-1]].kind == "heading":
                lead.insert(0, cur.pop())
            flush()
            split = _split_block(lines, b, info[idx], anchor_for, target, cap)
            if lead:
                first = split[0]
                hstart = blocks[lead[0]].start
                first.lines = lines[hstart:b.start] + first.lines
                if first.start >= 0:
                    first.start = hstart
                first.path, first.anchor = [t for _, t in info[lead[-1]]], anchor_for(info[lead[-1]])
            parts.extend(split)
            continue
        cur_size = est_tokens("\n".join(lines[blocks[cur[0]].start:b.end + 1])) if cur else size
        if cur and cur_size > target:
            # Keep a heading with what follows it.
            if blocks[cur[-1]].kind == "heading" and len(cur) > 1:
                last = cur.pop()
                flush()
                cur.append(last)
            else:
                flush()
        cur.append(idx)
    flush()
    return _merge_tails(parts, lines, cap)


def _merge_tails(parts: list[Part], lines: list[str], cap: int) -> list[Part]:
    """Join a part under the minimum to its neighbour (the next one first) within the cap.

    Only parts that are plain slices of the page body are joined.
    """
    def plain(p):
        return p.start >= 0 and not p.oversized

    changed = True
    while changed:
        changed = False
        for i, p in enumerate(parts):
            if not plain(p) or est_tokens(p.text) >= MIN_TOKENS:
                continue
            for j in (i + 1, i - 1):
                if 0 <= j < len(parts) and plain(parts[j]):
                    a, b = (p, parts[j]) if j > i else (parts[j], p)
                    if a.end < b.start and est_tokens("\n".join(lines[a.start:b.end + 1])) <= cap:
                        lo = min(i, j)
                        parts[lo:lo + 2] = [Part(lines[a.start:b.end + 1], a.start, b.end, 0, 0, a.path, a.anchor)]
                        changed = True
                        break
            if changed:
                break
    return parts


def _split_block(lines, b: Block, path, anchor_for, target, cap) -> list[Part]:
    if b.kind == "table" and b.end - b.start >= 3:
        header = lines[b.start:b.start + 2]
        rows = [(k, k) for k in range(b.start + 2, b.end + 1)]
        return _group_rows(lines, rows, header, [], path, anchor_for, target, cap, b.start, b.end)
    if b.kind in ("htmltable", "details"):
        seg = _container_rows(lines, b)
        if seg:
            header, rows, footer = seg
            return _group_rows(lines, rows, header, footer, path, anchor_for, target, cap, b.start, b.end)
    if b.kind == "list":
        items = list_items(lines, b)
        if len(items) > 1:
            return _group_items(lines, items, path, anchor_for, target, cap)
    return [_make_part(lines, b.start, b.end, path, anchor_for, oversized=True)]


def _group_rows(lines, rows, header, footer, path, anchor_for, target, cap, start, end) -> list[Part]:
    """Split a table into row groups; every part carries the header, and the footer closes it."""
    groups, cur = [], []
    base = est_tokens("\n".join(header + footer))
    for r in rows:
        size = est_tokens("\n".join(lines[r[0]:r[1] + 1]))
        if cur and base + sum(est_tokens("\n".join(lines[a:b + 1])) for a, b in cur) + size > target:
            groups.append(cur); cur = []
        cur.append(r)
    if cur:
        groups.append(cur)
    parts = []
    for x, g in enumerate(groups):
        first_line = start if x == 0 else g[0][0]
        last_line = end if x == len(groups) - 1 else g[-1][1]
        head = [] if x == 0 else header
        foot = [] if x == len(groups) - 1 else footer
        p = _make_part(lines, first_line, last_line, path, anchor_for, head, foot)
        if est_tokens(p.text) > cap and len(g) == 1:
            p.oversized = True
        parts.append(p)
    return parts


def _group_items(lines, items, path, anchor_for, target, cap) -> list[Part]:
    parts, cur = [], []
    for it in items:
        if cur and est_tokens("\n".join(lines[cur[0][0]:it[1] + 1])) > target:
            parts.append(_make_part(lines, cur[0][0], cur[-1][1], path, anchor_for)); cur = []
        cur.append(it)
    if cur:
        parts.append(_make_part(lines, cur[0][0], cur[-1][1], path, anchor_for))
    for p in parts:
        if est_tokens(p.text) > cap:
            p.oversized = True
    return parts


ROW_START = {
    "htmltable": re.compile(r"<tr\b", re.I),
    "details": re.compile(r"(<(li|p|tr|ul|ol|table|pre|h[1-6])\b)|([-*+]\s)|(\d{1,9}[.)]\s)|\|", re.I),
}
CLOSER = {"htmltable": ["</tbody>", "</table>"], "details": ["</details>"]}


def _container_rows(lines, b: Block):
    """Split an HTML table or a <details> block at its row (or item) lines.

    Returns (header lines, row line ranges, footer lines): the header is everything before the
    first row and is repeated at the start of later parts; the footer closes earlier parts.
    It is the block's own closing lines when they stand alone, otherwise the closing tags.
    """
    pattern = ROW_START[b.kind]
    first, extra = b.start + 1, []
    if b.kind == "htmltable":
        # Data rows start after <tbody> (or after </thead>); rows above it are the header.
        tb = next((k for k in range(b.start, b.end + 1) if "<tbody" in lines[k].lower()), None)
        if tb is None:
            tb = next((k for k in range(b.end, b.start - 1, -1) if "</thead>" in lines[k].lower()), b.start)
        if "<tr" in lines[tb].lower().split("<tbody", 1)[-1]:
            return None  # a row shares the line with <tbody>: keep the table whole
        first = tb + 1
    starts = [k for k in range(first, b.end + 1) if pattern.match(lines[k].lstrip())
              and not (b.kind == "details" and lines[k].startswith((" ", "\t")))]
    if len(starts) < 2 or (b.kind == "htmltable" and any(lines[k].strip() for k in range(first, starts[0]))):
        return None
    close = b.end
    while close > starts[-1] and lines[close].lstrip().startswith("</"):
        close -= 1
    footer = lines[close + 1:b.end + 1] or CLOSER[b.kind]
    rows = [(st, (starts[x + 1] - 1 if x + 1 < len(starts) else close)) for x, st in enumerate(starts)]
    return lines[b.start:starts[0]] + extra, rows, footer


# ---------------------------------------------------------------- corpus

@dataclass
class Page:
    id: str
    key: str
    batch: dict
    md_path: str
    html_path: str
    fm: dict = field(default_factory=dict)
    body: str = ""
    meta: dict = field(default_factory=dict)
    anchors: set = field(default_factory=set)
    anchors_lower: set = field(default_factory=set)
    heading_ids: dict = field(default_factory=dict)


@dataclass
class Corpus:
    pages: list[Page]
    by_key: dict[str, Page]
    duplicates: list[dict]


def load_corpus(batches: list[dict]) -> Corpus:
    pages, by_id, by_key, duplicates = [], {}, {}, []
    for b in batches:
        for name in sorted(os.listdir(b["pages"])):
            if not name.endswith(".md"):
                continue
            pid = name[:-3]
            if pid in by_id:
                duplicates.append({"id": pid, "kept_batch": by_id[pid].batch["batch"], "skipped_batch": b["batch"]})
                continue
            p = Page(pid, b["key"], b, os.path.join(b["pages"], name), os.path.join(b["html"], pid + ".html"))
            text = open(p.md_path, encoding="utf-8").read()
            p.fm, p.body = parse_frontmatter(text)
            html = open(p.html_path, encoding="utf-8", errors="replace").read()
            p.meta = read_html_meta(html)
            p.anchors, p.heading_ids = html_anchors(html)
            p.anchors_lower = {a.lower() for a in p.anchors}
            by_id[pid] = p
            pages.append(p)
            k = compare_key(p.fm.get("source_url", ""))
            if k and k not in by_key:
                by_key[k] = p
    return Corpus(pages, by_key, duplicates)


# ---------------------------------------------------------------- build

def build_page(p: Page, corpus: Corpus, counts: Counter, links: list[Link]):
    body = apply_line_rules(p.body, counts)  # absolute URLs: used for chunks
    lines = body.rstrip("\n").split("\n")
    blocks = parse_blocks(lines)
    doc_date = p.meta.get("ms.date", "")
    quirks = find_quirks(body, blocks, lines, doc_date)

    def anchor_for(path):
        if not path:
            return "top"
        text = path[-1][1]
        return p.heading_ids.get(norm_heading(text)) or slugify(text) or "top"

    title = next((b.text for b in blocks if b.kind == "heading" and b.level == 1), p.fm.get("title", ""))
    parts = chunk_page(body, title, anchor_for)
    if any(x.oversized for x in parts):
        quirks["oversized_block"] = sum(1 for x in parts if x.oversized)
    page_links: list[Link] = []
    local_body = rewrite_links(body, p, corpus, page_links, counts)
    links.extend(page_links)
    rewritten = []
    for lk in page_links:
        if lk.local and (lk.local, lk.url) not in rewritten:
            rewritten.append((lk.local, lk.url))
    if rewritten:
        local_body = local_body.rstrip("\n") + "\n\n## Source links\n\n" + "\n".join(
            f"- {local}: <{url}>" for local, url in rewritten) + "\n"
    fm = {k: p.fm[k] for k in L1_FIELDS if k in p.fm}
    for k, v in p.fm.items():
        fm.setdefault(k, v)
    fm.update({
        "id": p.id,
        "description": p.meta.get("description", ""),
        "product": p.meta.get("ms.service", ""),
        "area": p.meta.get("ms.subservice", ""),
        "doc_type": p.meta.get("ms.topic", "") or "unknown",
        "doc_date": doc_date or "unknown",
        "updated_at": p.meta.get("updated_at", "") or "unknown",
        "tier": p.batch["tier"],
        "batch": p.batch["batch"],
        "collection": p.batch["collection"],
        "quirks": [q for q in QUIRKS if q in quirks],
        "est_tokens": est_tokens(local_body),
        "authority": "solution-library",
        "curation_status": "cleaned",
        "optimizer": OPTIMIZER,
    })
    return fm, local_body, body, parts, quirks, title


def chunk_records(p: Page, fm: dict, parts: list[Part], title: str) -> list[dict]:
    recs, seen = [], Counter()
    url = fm.get("source_url", "")
    for seq, part in enumerate(parts, 1):
        seen[part.anchor] += 1
        crumbs = [title] + part.path
        text = " > ".join(crumbs) + "\n\n" + part.text
        rec = {
            "chunk_id": f"{p.id}#{part.anchor}-{seen[part.anchor]}",
            "page_id": p.id,
            "seq": seq,
            "source_url": url if part.anchor == "top" else f"{url.split('#')[0]}#{part.anchor}",
            "breadcrumb": crumbs,
            "text": text,
            "est_tokens": est_tokens(text),
            "product": fm["product"], "area": fm["area"], "doc_type": fm["doc_type"],
            "tier": fm["tier"], "doc_date": fm["doc_date"], "updated_at": fm["updated_at"],
            "authority": "solution-library", "curation_status": "cleaned",
        }
        if part.header_lines or part.footer_lines:
            rec["repeated_lines"] = [part.header_lines, part.footer_lines]
        if part.oversized:
            rec["oversized"] = True
        recs.append(rec)
    return recs


def rejoin(records: list[dict]) -> list[str]:
    """Non-blank lines of a page body rebuilt from its chunks (check 12.2.3)."""
    out = []
    for r in records:
        lines = r["text"].split("\n")[2:]  # drop the breadcrumb line and the blank line after it
        head, foot = r.get("repeated_lines", [0, 0])
        lines = lines[head:len(lines) - foot if foot else None]
        out.extend(l for l in lines if l.strip())
    return out


def run(batches: list[dict], out_dir: str, previous: dict | None = None, only: list[str] | None = None) -> dict:
    """Optimize every batch, or only the batches in `only` (links still resolve across all)."""
    corpus = load_corpus(batches)
    if only:
        corpus = Corpus([p for p in corpus.pages if p.key in only], corpus.by_key, corpus.duplicates)
        batches = [b for b in batches if b["key"] in only]
    counts: Counter = Counter()
    links: list[Link] = []
    quirk_pages: Counter = Counter()
    failures: list[str] = []
    new_doc_types: Counter = Counter()
    pages_dir = os.path.join(out_dir, "pages")
    os.makedirs(pages_dir, exist_ok=True)
    n_chunks = 0
    oversized = 0
    max_chunk = 0
    with open(os.path.join(out_dir, "chunks.jsonl"), "w", encoding="utf-8", newline="\n") as fc, \
         open(os.path.join(out_dir, "manifest.jsonl"), "w", encoding="utf-8", newline="\n") as fmf, \
         open(os.path.join(out_dir, "links.jsonl"), "w", encoding="utf-8", newline="\n") as fl:
        for p in corpus.pages:
            start = len(links)
            fm, local_body, abs_body, parts, quirks, title = build_page(p, corpus, counts, links)
            for q in quirks:
                quirk_pages[q] += 1
            if fm["doc_type"] not in KNOWN_DOC_TYPES:
                new_doc_types[fm["doc_type"]] += 1
            if fm.get("status") not in STATUS_VALUES:
                failures.append(f"{p.id}: status {fm.get('status')!r}")
            recs = chunk_records(p, fm, parts, title)
            want = [l for l in abs_body.split("\n") if l.strip()]
            if rejoin(recs) != want:
                failures.append(f"{p.id}: chunks do not rebuild the page body")
            for r in recs:
                max_chunk = max(max_chunk, r["est_tokens"])
                if r.get("oversized"):
                    oversized += 1
                elif r["est_tokens"] > CAP_TOKENS:
                    failures.append(f"{r['chunk_id']}: {r['est_tokens']} tokens over the cap and not flagged")
                fc.write(json.dumps(r, ensure_ascii=False) + "\n")
            n_chunks += len(recs)
            text = dump_frontmatter(fm) + "\n" + local_body
            os.makedirs(os.path.join(pages_dir, p.key), exist_ok=True)
            with open(os.path.join(pages_dir, p.key, p.id + ".md"), "w", encoding="utf-8", newline="\n") as f:
                f.write(text)
            row = dict(fm)
            row.update({"path": f"pages/{p.key}/{p.id}.md", "chars": len(local_body),
                        "lines": local_body.count("\n"), "chunks": len(recs)})
            fmf.write(json.dumps(row, ensure_ascii=False) + "\n")
            for lk in links[start:]:
                fl.write(json.dumps({"from": p.id, "kind": lk.kind, "target": lk.url,
                                     "resolved": lk.resolved, "anchor": lk.anchor,
                                     "anchor_found": lk.anchor_found}, ensure_ascii=False) + "\n")
    # Check 12.2.1: frontmatter parses as YAML with every field present.
    failures.extend(check_pages(out_dir, corpus))
    # Check 12.2.5: rewritten links point to files that exist (in this run or, with --only,
    # in the corpus the run resolves against).
    ids = {p.id: p.key for p in corpus.by_key.values()}
    resolved = [lk for lk in links if lk.resolved]
    for lk in resolved:
        target = os.path.join(out_dir, "pages", ids.get(lk.resolved, "?"), lk.resolved + ".md")
        if lk.resolved not in ids or (not only and not os.path.exists(target)):
            failures.append(f"link to missing page {lk.resolved}")
    learn = [lk for lk in links if compare_key(lk.url)]
    report = {
        "optimizer": OPTIMIZER,
        "settings": {"target_tokens": TARGET_TOKENS, "cap_tokens": CAP_TOKENS, "min_tokens": MIN_TOKENS,
                     "duplicate_min_words": DUPLICATE_MIN_WORDS, "jump_factor": JUMP_FACTOR, "jump_slack": JUMP_SLACK},
        "batches": len(batches),
        "pages": len(corpus.pages),
        "duplicates_skipped": corpus.duplicates,
        "chunks": n_chunks,
        "oversized_chunks": oversized,
        "largest_chunk_tokens": max_chunk,
        "counts": dict(sorted(counts.items())),
        "quirk_pages": dict(sorted(quirk_pages.items())),
        "new_doc_types": dict(new_doc_types),
        "links": {"total": len(links), "learn": len(learn), "resolved_local": len(resolved),
                  "with_anchor": sum(1 for lk in resolved if lk.anchor),
                  "anchor_found": sum(1 for lk in resolved if lk.anchor_found),
                  "anchor_not_found": sum(1 for lk in resolved if lk.anchor and not lk.anchor_found)},
    }
    # Check 12.2.6: counts per page must not jump compared with the previous run.
    if previous:
        prev_pages = max(1, previous.get("pages", 1))
        for key, count in counts.items():
            limit = JUMP_FACTOR * previous.get("counts", {}).get(key, 0) / prev_pages * len(corpus.pages) + JUMP_SLACK
            if count > limit:
                failures.append(f"count jump: {key} = {count} (limit {limit:.0f} from the previous run)")
    report["checks"] = {"failures": failures, "passed": not failures}
    with open(os.path.join(out_dir, "report.json"), "w", encoding="utf-8", newline="\n") as f:
        json.dump(report, f, ensure_ascii=False, indent=1)
        f.write("\n")
    return report


def check_pages(out_dir: str, corpus: Corpus) -> list[str]:
    try:
        import yaml
    except ImportError:  # pragma: no cover
        yaml = None
    failures, seen = [], set()
    for p in corpus.pages:
        path = os.path.join(out_dir, "pages", p.key, p.id + ".md")
        text = open(path, encoding="utf-8").read()
        head = text[4:text.index("\n---\n", 4)]
        fm = yaml.safe_load(head) if yaml else parse_frontmatter(text)[0]
        missing = [k for k in L1_FIELDS + L2_FIELDS if k not in fm]
        if missing:
            failures.append(f"{p.id}: missing {missing}")
        if fm.get("curation_status") != "cleaned" or fm.get("authority") != "solution-library":
            failures.append(f"{p.id}: curation_status or authority")
        if any(q not in QUIRKS for q in fm.get("quirks", [])):
            failures.append(f"{p.id}: unknown quirk")
        if fm.get("id") in seen:
            failures.append(f"{p.id}: id not unique")
        seen.add(fm.get("id"))
    return failures


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m html2md.optimize", description=__doc__.split("\n\n")[0])
    ap.add_argument("--batches", required=True, help="JSON list of batches (see module docstring)")
    ap.add_argument("--out", required=True, help="output folder")
    ap.add_argument("--previous", help="report.json of the previous run, for the count-jump check")
    ap.add_argument("--only", nargs="*", help="batch keys to optimize (links still resolve across all batches)")
    args = ap.parse_args(argv)
    batches = json.load(open(args.batches, encoding="utf-8"))
    previous = json.load(open(args.previous, encoding="utf-8")) if args.previous else None
    report = run(batches, args.out, previous, args.only)
    c = report["checks"]
    print(f"{report['pages']} pages, {report['chunks']} chunks ({report['oversized_chunks']} oversized), "
          f"{report['links']['resolved_local']} links made local; checks "
          + ("passed" if c["passed"] else f"FAILED ({len(c['failures'])})"))
    for f in c["failures"][:20]:
        print("  " + f)
    return 0 if c["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
