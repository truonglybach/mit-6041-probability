"""Step 7: check the markdown against the HTML it came from. Pure rules, no model.

Each check returns Issues. An "error" means content was lost or broken; a
"warning" means something looks odd but may be fine.
"""

from __future__ import annotations

import re
from collections import Counter

from bs4 import Tag

from .protect import TOKEN_RE, Registry

COVERAGE_MIN = 0.98  # whole page
BLOCK_COVERAGE_MIN = 0.90  # one block, used to decide fallbacks

# Invisible operators that only MathML output produces (function application,
# invisible times, separator, plus). Zero-width spaces are stripped as noise.
ZERO_WIDTH = re.compile("[\u2061\u2062\u2063\u2064]")
MATH_SYMBOLS = re.compile("[∣∩∪∑∏∫≤≥∈∉⊂⊆⊃⊇∞⇒⇔≠≈≡±×÷√∂∇∀∃∅∧∨¬]")
TAG = re.compile(r"(?<!\\)</?[A-Za-z][A-Za-z0-9-]*(?:\s[^<>]*)?/?>")
ENTITY = re.compile(r"&(?:[a-zA-Z]{2,8}|#\d+|#x[0-9a-fA-F]+);")
FENCE = re.compile(r"^[ \t>]*(`{3,}|~{3,})")
MD_IMAGE = re.compile(r"!\[[^\]]*\]\([^)]*\)")
MD_LINK = re.compile(r"(?<!!)\[(?:[^\[\]]|!\[[^\]]*\])*\]\([^)]*\)|<https?://[^>\s]+>|<mailto:[^>\s]+>")
MD_LINK_TARGET = re.compile(r"(?<!!)\]\(([^)\s]+)")
# A heading may sit in a blockquote or a list item ("- ### Title" on hub pages).
HEADING = re.compile(r"^(?:[ \t]*>[ \t]?)*[ \t]{0,3}(?:(?:[-*+]|\d{1,9}[.)])[ \t]+)?(#{1,6})[ \t]+\S")
# Pages a server sends instead of the content: bot checks, logins, errors.
NOT_CONTENT = re.compile(
    r"client challenge|just a moment|attention required|access denied|are you a robot|"
    r"verify you are human|checking your browser|enable javascript and cookies|"
    r"please enable javascript|captcha|403 forbidden|404 not found|page not found|sign in to continue",
    re.I,
)
MIN_WORDS = 80

TABLE_SEP = re.compile(r"^[\s>]*\|?\s*:?-{3,}:?\s*(\|\s*:?-{3,}:?\s*)*\|?\s*$")


def words(text: str) -> Counter:
    return Counter(re.findall(r"[^\W_]+", text.lower()))


def mask_code(md: str, inline: bool = True) -> str:
    """Blank out fenced code and (unless inline=False) inline code, keeping line structure."""
    out, fence = [], None
    for ln in md.split("\n"):
        m = FENCE.match(ln)
        if fence:
            out.append("")
            if m and m.group(1)[0] == fence[0] and len(m.group(1)) >= len(fence):
                fence = None
            continue
        if m:
            fence = m.group(1)
            out.append("")
            continue
        out.append(re.sub(r"(`+)(?:(?!\1).)+?\1", " ", ln) if inline else ln)
    return "\n".join(out)


def coverage(src: Counter, out: Counter) -> float:
    total = sum(src.values())
    if not total:
        return 1.0
    return sum(min(n, out[w]) for w, n in src.items()) / total


def _table_rows(masked: str) -> list[list[str]]:
    tables, cur = [], []
    for ln in masked.split("\n"):
        if ln.strip().startswith("|"):
            cur.append(ln)
        elif cur:
            tables.append(cur)
            cur = []
    if cur:
        tables.append(cur)
    return tables


def _cells(row: str) -> int:
    row = row.strip()
    row = row[1:] if row.startswith("|") else row
    row = row[:-1] if row.endswith("|") and not row.endswith("\\|") else row
    return len(re.split(r"(?<!\\)\|", row))


def verify(*, reg: Registry, soup_main: Tag, pre_md: str, final_md: str, masked_md: str,
           source_words: Counter, block_words: dict[str, Counter], footnotes: int,
           table_stats: dict[str, int]) -> list:
    from .model import Issue

    issues: list[Issue] = []

    # 1. Placeholders: every one in the page reached the markdown once, none left over.
    expected = Counter(TOKEN_RE.findall(soup_main.get_text()))
    got = Counter(TOKEN_RE.findall(pre_md))
    lost = [t for t in expected if got[t] == 0]
    doubled = [t for t, n in got.items() if n > 1]
    if lost:
        ids = sorted({reg.fragments[t].block_id for t in lost if reg.fragments[t].block_id})
        kinds = Counter(reg.fragments[t].kind for t in lost)
        issues.append(Issue("placeholders", "error",
                            f"{len(lost)} protected fragment(s) lost in conversion: {dict(kinds)}", ids))
    if doubled:
        issues.append(Issue("placeholders", "error", f"{len(doubled)} fragment(s) appear twice"))
    if TOKEN_RE.search(final_md):
        issues.append(Issue("placeholders", "error", "placeholder text left in the output"))

    # 2. Counts: what reached markdownify vs. what came out of it.
    prose = mask_code(masked_md)
    n_img_src = len([i for i in soup_main.find_all("img") if i.get("src")])
    n_img_md = len(MD_IMAGE.findall(prose))
    if n_img_src != n_img_md:
        issues.append(Issue("counts", "error", f"images: {n_img_src} in HTML, {n_img_md} in markdown"))

    def _counts_as_link(a: Tag) -> bool:
        return bool(a.get("href")) and (a.get_text(strip=True) != "" or a.find("img") is not None)

    n_a_src = len([a for a in soup_main.find_all("a") if _counts_as_link(a)])
    n_a_md = len(MD_LINK.findall(prose))
    if n_a_src != n_a_md:
        issues.append(Issue("counts", "warning", f"links: {n_a_src} in HTML, {n_a_md} in markdown"))

    n_tables_md = sum(1 for ln in prose.split("\n") if TABLE_SEP.match(ln) and "|" in ln)
    if n_tables_md != table_stats.get("simple", 0):
        issues.append(Issue("counts", "error",
                            f"tables: {table_stats.get('simple', 0)} simple tables in HTML, "
                            f"{n_tables_md} markdown tables"))

    refs = len(set(re.findall(r"\[\^(\d+)\](?!:)", final_md)))
    defs = len(set(re.findall(r"^\[\^(\d+)\]:", final_md, re.M)))
    if refs != footnotes or defs != footnotes:
        issues.append(Issue("counts", "error",
                            f"footnotes: {footnotes} in HTML, {refs} references and {defs} definitions"))

    # 3. Text coverage: the words of the page should all be in the markdown.
    out_words = words(final_md)
    cov = coverage(source_words, out_words)
    if cov < COVERAGE_MIN:
        weak = [bid for bid, bw in block_words.items()
                if sum(bw.values()) >= 3 and coverage(bw, out_words) < BLOCK_COVERAGE_MIN]
        issues.append(Issue("coverage", "error",
                            f"only {cov:.1%} of the page's words are in the markdown", weak))

    # 4. Signs of flattened math in the prose.
    if ZERO_WIDTH.search(prose):
        n = len(ZERO_WIDTH.findall(prose))
        issues.append(Issue("math", "error", f"{n} invisible character(s) in prose: a sign of flattened math"))
    syms = MATH_SYMBOLS.findall(prose)
    if syms:
        issues.append(Issue("math", "warning",
                            f"math symbols outside math markup: {''.join(sorted(set(syms)))}"))

    # 5. LaTeX that would not render.
    for frag in reg.fragments.values():
        if frag.kind == "math" and frag.issues:
            where = f" (block {frag.block_id})" if frag.block_id else ""
            issues.append(Issue("latex", "error", f"{frag.detail}{where}: {'; '.join(frag.issues)}"))

    # 6. Leftovers from conversion.
    pre_prose = mask_code(pre_md)
    tags = sorted(set(m.group(0) for m in TAG.finditer(TOKEN_RE.sub(" ", pre_prose))))
    if tags:
        issues.append(Issue("leftovers", "error", f"HTML tags in markdown text: {', '.join(tags[:5])}"))
    ents = sorted(set(ENTITY.findall(pre_prose)))
    if ents:
        issues.append(Issue("leftovers", "warning", f"HTML entities in text: {', '.join(ents[:5])}"))
    rel = [t for t in MD_LINK_TARGET.findall(prose)
           if not re.match(r"^(https?:|mailto:|tel:|#|data:)", t)]
    if rel:
        issues.append(Issue("leftovers", "warning", f"{len(rel)} relative link(s), e.g. {rel[0]}"))

    # 7. Structure.
    src_levels = [int(h.name[1]) for h in soup_main.find_all(re.compile(r"^h[1-6]$"))
                  if h.get_text(strip=True)]
    # Count headings with inline code kept: a heading made only of code, such as
    # "## `cleanup blueprint`", would otherwise look empty and go uncounted.
    md_levels = [len(m.group(1)) for ln in mask_code(masked_md, inline=False).split("\n")
                 if (m := HEADING.match(ln))]
    if len(src_levels) != len(md_levels):
        issues.append(Issue("structure", "error",
                            f"headings: {len(src_levels)} in HTML, {len(md_levels)} in markdown"))
    elif src_levels != md_levels:
        issues.append(Issue("structure", "warning", "heading levels differ from the HTML"))
    for i, rows in enumerate(_table_rows(prose), 1):
        widths = {_cells(r) for r in rows}
        if len(widths) > 1:
            issues.append(Issue("structure", "error", f"markdown table {i} has rows of different widths"))

    return issues


def page_checks(title: str, text: str, n_words: int) -> list:
    """Is this the page we wanted at all? Catches bot checks and error pages."""
    from .model import Issue

    issues = []
    # An error or bot-check page says so in its title or opening lines. Look no further:
    # API docs list "404 Not Found" as a response code further down a short page.
    # In the title, only a short one counts ("Access Denied", "Page not found | Site"):
    # a long title such as "Troubleshoot resource access denied in PIM" is a real article.
    name = re.split(r"\s+[-|\u2013\u2014]\s+", title.strip(), maxsplit=1)[0]
    m = NOT_CONTENT.search(title) if len(name.split()) <= 6 else None
    m = m or NOT_CONTENT.search(text[:500])
    if m and n_words < 400:
        issues.append(Issue("page", "error",
                            f"looks like a '{m.group(0)}' page, not the content; try --render or "
                            "another source"))
    elif n_words < MIN_WORDS:
        issues.append(Issue("page", "warning", f"only {n_words} words of content; check the main-content selector"))
    return issues
