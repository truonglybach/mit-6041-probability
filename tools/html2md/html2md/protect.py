"""Steps 3-4: find what markdown gets wrong and convert it straight from the HTML.

Every rule here is a CSS selector or a plain check on the element. Each kind of
content has one fixed action, so the same page always gives the same output.
"""

from __future__ import annotations

import copy
import html as htmllib
import re
import shutil
import subprocess

from bs4 import BeautifulSoup, NavigableString, Tag

from .extract import in_math
from .latex import latex_issues
from .model import Fragment, Profile

TOKEN_RE = re.compile(r"H2MTOK\d{5}X")

# Parents in which a block placeholder can sit as its own paragraph.
BLOCK_PARENTS = {
    "div", "section", "article", "main", "body", "blockquote", "figure", "details",
    "header", "footer", "html", "[document]",
}

RAW_ATTRS = {
    "href", "src", "alt", "title", "rowspan", "colspan", "scope", "headers", "open",
    "start", "reversed", "span", "datetime", "cite", "abbr", "lang", "dir",
}

BLOCKY_IN_CELL = ["ul", "ol", "pre", "dl", "blockquote", "h1", "h2", "h3",
                  "h4", "h5", "h6", "table", "hr"]

MATH_IMG_SRC = re.compile(r"codecogs|latex\.php|mathtex|/math/render|chart\.apis\.google\.com.*cht=tx|"
                          r"wikimedia\.org/api/rest_v1/media/math", re.I)
MATH_IMG_CLASS = re.compile(r"latex|tex|math|equation|formula", re.I)
TEX_COMMAND = re.compile(r"\\[a-zA-Z]+")

LANG_CLASS = re.compile(r"^(?:language|lang|highlight-source|highlight|brush:?|sourceCode)-?(\w[\w+#.-]*)$")
CODE_LANGS_NOISE = {"sourceCode", "highlight", "code", "hljs", "notranslate", "plaintext", "none", "text"}

# \( \) and \[ \] always mean math; $$ $$ nearly always. Single $ only on request.
DELIM_BLOCK = re.compile(r"\$\$(.+?)\$\$|\\\[(.+?)\\\]", re.S)
DELIM_INLINE = re.compile(r"\\\((.+?)\\\)", re.S)
DELIM_DOLLAR = re.compile(r"(?<![\\$\w])\$(?!\s)([^$\n]+?)(?<!\s)\$(?![\w$])")

# class word -> GitHub alert type
CALLOUT_KINDS = {
    "note": "NOTE", "info": "NOTE", "tip": "TIP", "hint": "TIP", "important": "IMPORTANT",
    "warning": "WARNING", "caution": "CAUTION", "danger": "CAUTION", "error": "CAUTION",
}

FOOTNOTE_HREF = re.compile(r"^#(fn|footnote|note|endnote|cite_note)[-:_]?\w*", re.I)
BACKLINK_TEXT = {"↩", "↩︎", "^", "↑", "back", "return"}


class Registry:
    def __init__(self) -> None:
        self.fragments: dict[str, Fragment] = {}
        self.counts: dict[str, int] = {}

    def add(self, kind: str, *, block: bool, markdown: str, inline: str | None = None,
            html: str | None = None, block_id: str | None = None, detail: str = "",
            issues: list[str] | None = None) -> str:
        token = f"H2MTOK{len(self.fragments) + 1:05d}X"
        self.fragments[token] = Fragment(
            token=token, kind=kind, block=block, markdown=markdown,
            inline=inline if inline is not None else markdown,
            html=html if html is not None else htmllib.escape(inline or markdown, quote=False),
            block_id=block_id, detail=detail, issues=list(issues or []),
        )
        self.counts[kind] = self.counts.get(kind, 0) + 1
        return token

    def html_form(self, text: str) -> str:
        """Put nested fragments back, in their HTML form, into a raw HTML string."""
        for _ in range(5):
            if not TOKEN_RE.search(text):
                break
            text = TOKEN_RE.sub(lambda m: self.fragments[m.group(0)].html, text)
        return text

    def plain(self, text: str) -> str:
        """Text with tokens removed: what the reader actually sees as prose."""
        return TOKEN_RE.sub(" ", text)


def _block_id(el: Tag) -> str | None:
    for node in [el, *el.parents]:
        if isinstance(node, Tag) and node.get("data-h2m-id"):
            return node["data-h2m-id"]
    return None


def _place(el: Tag, token: str, block: bool, soup: BeautifulSoup) -> None:
    parent_name = el.parent.name if el.parent is not None else "div"
    if block and parent_name in BLOCK_PARENTS:
        p = soup.new_tag("p")
        p.string = token
        el.replace_with(p)
    else:
        el.replace_with(NavigableString(f" {token} " if block else token))


def _one_line(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip()


# ---------------------------------------------------------------- math

def _math_fragment(reg: Registry, tex: str, display: bool, detail: str, block_id: str | None,
                   extra_issues: list[str] | None = None) -> str:
    tex = tex.strip()
    issues = latex_issues(tex) + list(extra_issues or [])
    flat = _one_line(tex)
    if display:
        md, inline = f"$$\n{tex}\n$$", f"$${flat}$$"
    else:
        md = inline = f"${flat}$"
    return reg.add("math", block=display, markdown=md, inline=inline,
                   html=htmllib.escape(inline, quote=False), block_id=block_id,
                   detail=detail, issues=issues)


def _tex_annotation(el: Tag) -> str | None:
    ann = el.find("annotation", attrs={"encoding": re.compile(r"^application/x-tex$", re.I)})
    return ann.get_text() if ann else None


def _mathml_display(math: Tag) -> bool:
    return str(math.get("display", "")).lower() == "block" or str(math.get("mode", "")).lower() == "display"


def mathml_to_tex(maths: list[str]) -> list[str | None]:
    """Convert MathML snippets to LaTeX with one pandoc call. None where it fails."""
    if not maths:
        return []
    if not shutil.which("pandoc"):
        return [None] * len(maths)
    parts = []
    for i, m in enumerate(maths):
        parts.append(f"<p>H2MSEP{i:05d}</p><p>{m}</p>")
    try:
        out = subprocess.run(
            ["pandoc", "-f", "html", "-t", "markdown", "--wrap=none"],
            input="\n".join(parts), capture_output=True, text=True, timeout=60, check=True,
        ).stdout
    except (subprocess.SubprocessError, OSError):
        return [None] * len(maths)
    results: list[str | None] = [None] * len(maths)
    chunks = re.split(r"H2MSEP(\d{5})", out)
    for idx, body in zip(chunks[1::2], chunks[2::2]):
        m = re.search(r"\$\$(.+?)\$\$|\$(.+?)\$", body, re.S)
        if m:
            results[int(idx)] = (m.group(1) or m.group(2)).strip()
    return results


def protect_math(soup: BeautifulSoup, main: Tag, reg: Registry, profile: Profile) -> None:
    # KaTeX: the TeX source sits in an <annotation> inside .katex-mathml.
    for el in main.select(".katex-display"):
        tex = _tex_annotation(el)
        if tex is not None:
            _place(el, _math_fragment(reg, tex, True, "katex annotation", _block_id(el)), True, soup)
    for el in main.select(".katex"):
        if el.decomposed or el.parent is None:
            continue
        tex = _tex_annotation(el)
        if tex is not None:
            _place(el, _math_fragment(reg, tex, False, "katex annotation", _block_id(el)), False, soup)

    # MathJax 2: TeX source in <script type="math/tex">; the rendered spans are noise.
    scripts = main.find_all("script", type=re.compile(r"^math/tex", re.I))
    if scripts:
        for el in main.find_all(class_=re.compile(r"^MathJax")):
            if not el.decomposed:
                el.decompose()
        for el in scripts:
            display = "mode=display" in str(el.get("type", "")).replace(" ", "").lower()
            _place(el, _math_fragment(reg, el.get_text(), display, "mathjax script", _block_id(el)),
                   display, soup)

    # Explicit data attributes some sites use.
    for el in main.select("[data-latex], [data-tex]"):
        tex = el.get("data-latex") or el.get("data-tex")
        display = el.name == "div" or "display" in " ".join(el.get("class") or [])
        _place(el, _math_fragment(reg, str(tex), display, "data attribute", _block_id(el)), display, soup)

    # MathJax 3 output and bare MathML.
    pending: list[tuple[Tag, Tag, bool]] = []  # (element to replace, <math>, display)
    for el in main.find_all("mjx-container"):
        math = el.find("math")
        display = str(el.get("display", "")).lower() == "true"
        if math is None:
            reg_tok = reg.add("math", block=display, markdown="", inline="", html="",
                              block_id=_block_id(el), detail="mathjax3 without source",
                              issues=["rendered MathJax 3 output has no TeX or MathML to recover"])
            _place(el, reg_tok, display, soup)
        else:
            pending.append((el, math, display))
    for math in main.find_all("math"):
        if any(math is m for _, m, _ in pending) or math.find_parent("math") is not None:
            continue
        pending.append((math, math, _mathml_display(math)))

    need_pandoc = [(i, str(m)) for i, (_, m, _) in enumerate(pending) if _tex_annotation(m) is None
                   or latex_issues(_tex_annotation(m) or "")]
    converted = dict(zip([i for i, _ in need_pandoc], mathml_to_tex([s for _, s in need_pandoc])))

    for i, (el, math, display) in enumerate(pending):
        bid = _block_id(el)
        ann = _tex_annotation(math)
        if ann is not None and not latex_issues(ann):
            tok = _math_fragment(reg, ann, display, "mathml tex annotation", bid)
        elif converted.get(i):
            tok = _math_fragment(reg, converted[i], display, "mathml via pandoc", bid)
        else:
            raw = _clean_raw(math)
            tok = reg.add("math", block=display, markdown=raw, inline=_one_line(raw), html=raw,
                          block_id=bid, detail="mathml kept as html")
        _place(el, tok, display, soup)

    # Equations served as images: use the alt text when it is TeX.
    for img in main.find_all("img"):
        src, alt = str(img.get("src", "")), str(img.get("alt", "")).strip()
        looks_math = MATH_IMG_SRC.search(src) or any(MATH_IMG_CLASS.search(c) for c in img.get("class") or [])
        if not (looks_math or (alt.startswith("$") and alt.endswith("$"))):
            continue
        tex = alt.strip("$").strip()
        if tex and (TEX_COMMAND.search(tex) or looks_math) and not latex_issues(tex):
            _place(img, _math_fragment(reg, tex, False, "math image alt text", _block_id(img)), False, soup)


def protect_text_delimiters(soup: BeautifulSoup, main: Tag, reg: Registry, profile: Profile) -> None:
    """TeX written straight into the text: \\( \\), \\[ \\], $$ $$ (and $ $ if enabled)."""
    patterns = [(DELIM_BLOCK, True), (DELIM_INLINE, False)]
    if profile.dollar_math:
        patterns.append((DELIM_DOLLAR, False))
    for node in list(main.find_all(string=True)):
        if not isinstance(node, NavigableString) or node.parent is None:
            continue
        if node.find_parent(["pre", "code", "script", "style", "textarea"]):
            continue
        text = str(node)
        if not any(p.search(text) for p, _ in patterns):
            continue
        bid = _block_id(node.parent)
        for pat, display in patterns:
            text = pat.sub(
                lambda m, d=display: (" {} " if d else "{}").format(
                    _math_fragment(reg, next(g for g in m.groups() if g is not None), d,
                                   "tex delimiters in text", bid)),
                text,
            )
        node.replace_with(NavigableString(text))


# ---------------------------------------------------------------- code

def _code_language(el: Tag) -> str:
    for node in [el, *el.find_all("code", limit=1), el.parent]:
        if not isinstance(node, Tag):
            continue
        if node.get("data-lang"):
            return str(node["data-lang"])
        classes = list(node.get("class") or [])
        for c in classes:
            m = LANG_CLASS.match(c)
            if m and m.group(1) not in CODE_LANGS_NOISE:
                return m.group(1)
        # pandoc style: class="sourceCode python"
        if "sourceCode" in classes:
            rest = [c for c in classes if c not in CODE_LANGS_NOISE]
            if rest:
                return rest[0]
    return ""


def protect_code(soup: BeautifulSoup, main: Tag, reg: Registry) -> None:
    for pre in main.find_all("pre"):
        if pre.decomposed or pre.find_parent("pre"):
            continue
        for br in pre.find_all("br"):
            br.replace_with("\n")
        code = pre.get_text().strip("\n")
        lang = _code_language(pre)
        longest = max((len(r) for r in re.findall(r"`+", code)), default=0)
        fence = "`" * max(3, longest + 1)
        md = f"{fence}{lang}\n{code}\n{fence}"
        lang_attr = f' class="language-{lang}"' if lang else ""
        html = f"<pre><code{lang_attr}>{htmllib.escape(code, quote=False)}</code></pre>"
        tok = reg.add("code", block=True, markdown=md, inline=f"`{_one_line(code)}`", html=html,
                      block_id=_block_id(pre), detail=lang or "no language")
        _place(pre, tok, True, soup)


# ---------------------------------------------------------------- raw HTML

def _clean_raw(el: Tag) -> str:
    el = copy.copy(el)
    for t in [el, *el.find_all(True)]:
        t.attrs = {k: v for k, v in t.attrs.items() if k in RAW_ATTRS}
    s = str(el)
    # One row or item per line, for readability; no blank lines, which would end the HTML block.
    s = re.sub(r"\s*(<(?:tr|thead|tbody|tfoot|caption|li|dt|dd)\b|</(?:table|ul|ol|dl)>)", r"\n\1", s)
    s = re.sub(r"[ \t]*\n\s*\n+", "\n", s)
    return s.strip()


def keep_raw(soup: BeautifulSoup, el: Tag, reg: Registry, kind: str, detail: str,
             block: bool = True) -> None:
    raw = reg.html_form(_clean_raw(el))
    raw = re.sub(r"[ \t]*\n\s*\n+", "\n", raw)
    tok = reg.add(kind, block=block, markdown=raw, inline=_one_line(raw), html=raw,
                  block_id=_block_id(el), detail=detail)
    _place(el, tok, block, soup)


def protect_forced(soup: BeautifulSoup, main: Tag, reg: Registry, ids: set[str]) -> None:
    for bid in sorted(ids):
        el = main.find(attrs={"data-h2m-id": bid})
        if el is not None:
            keep_raw(soup, el, reg, "raw", "fallback: verification failed on markdown")


# ---------------------------------------------------------------- footnotes

def protect_footnotes(soup: BeautifulSoup, main: Tag, reg: Registry, convert) -> list[str]:
    """Turn footnote references into [^n] and collect the definitions.

    `convert` turns an HTML string into markdown (passed in to avoid an import loop).
    Returns the definition lines to append at the end of the page.
    """
    labels: dict[str, int] = {}
    targets: dict[str, Tag] = {}
    for a in main.find_all("a", href=True):
        href = str(a["href"])
        if not href.startswith("#") or len(href) < 2:
            continue
        is_ref = (
            a.get("role") == "doc-noteref"
            or any(re.search(r"footnote-ref|fnref|noteref", c, re.I) for c in a.get("class") or [])
            or (FOOTNOTE_HREF.match(href) and (a.parent.name == "sup" or a.find_parent("sup")))
            or (a.parent.name == "sup" and FOOTNOTE_HREF.match(href))
        )
        if not is_ref:
            continue
        target = main.find(id=href[1:])
        if target is None:
            continue
        key = href[1:]
        if key not in labels:
            labels[key] = len(labels) + 1
            targets[key] = target
        n = labels[key]
        host = a.parent if a.parent.name == "sup" and a.parent.get_text(strip=True) == a.get_text(strip=True) else a
        tok = reg.add("footnote", block=False, markdown=f"[^{n}]", inline=f"[^{n}]",
                      html=f"<sup>{n}</sup>", block_id=_block_id(host), detail="reference")
        host.replace_with(NavigableString(tok))

    defs: list[str] = []
    containers = set()
    for key, n in labels.items():
        target = targets[key]
        for back in target.select("a[href^='#fnref'], a[href^='#ref'], [role=doc-backlink], "
                                  ".footnote-back, .footnote-backref, .reversefootnote"):
            back.decompose()
        for a in target.find_all("a"):
            if a.get_text(strip=True) in BACKLINK_TEXT:
                a.decompose()
        body = convert(target.decode_contents()).strip()
        lines = body.splitlines() or [""]
        text = f"[^{n}]: {lines[0]}" + "".join(f"\n    {ln}" if ln.strip() else "\n" for ln in lines[1:])
        defs.append(text)
        container = target.find_parent(["ol", "ul", "section", "div", "aside", "footer"])
        target.decompose()
        if container is not None:
            containers.add(container)
    for c in containers:
        if not c.decomposed and not c.get_text(strip=True):
            outer = c.find_parent(["section", "div", "footer", "aside"])
            c.decompose()
            # Drop the emptied footnote section too, with its <hr> separator.
            if outer is not None and not outer.decomposed and not outer.get_text(strip=True) \
                    and outer is not main and outer.find(["img", "table"]) is None:
                outer.decompose()
    return defs


# ---------------------------------------------------------------- small things

def protect_embeds(soup: BeautifulSoup, main: Tag, reg: Registry) -> None:
    for el in main.find_all(["iframe", "video", "audio", "object", "embed"]):
        if el.decomposed:
            continue
        src = el.get("src") or el.get("data")
        if not src:
            s = el.find("source", src=True)
            src = s["src"] if s else None
        if not src:
            el.decompose()
            continue
        label = el.get("title") or el.get("aria-label") or el.name
        md = f"[Embedded {el.name}: {_one_line(str(label))}]({src})"
        tok = reg.add("embed", block=True, markdown=md, inline=md,
                      html=f'<a href="{htmllib.escape(str(src))}">{htmllib.escape(md)}</a>',
                      block_id=_block_id(el), detail=el.name)
        _place(el, tok, True, soup)


def tidy_images_and_figures(soup: BeautifulSoup, main: Tag) -> None:
    for img in main.find_all("img"):
        src = str(img.get("src", ""))
        alt = str(img.get("alt", "")).strip()
        if not src or src.startswith("data:"):
            img.replace_with(NavigableString(f"[Image: {alt}]" if alt else ""))
    for fig in main.find_all("figure"):
        for cap in fig.find_all("figcaption"):
            p = soup.new_tag("p")
            em = soup.new_tag("em")
            em.extend(list(cap.contents))
            p.append(em)
            cap.replace_with(p)
        if fig.get("data-h2m-id"):
            fig.name = "div"  # keep the block (and its id) for fallback
        else:
            fig.unwrap()


def protect_misc(soup: BeautifulSoup, main: Tag, reg: Registry) -> None:
    for el in main.find_all("abbr", title=True):
        text, title = el.get_text(" ", strip=True), str(el["title"]).strip()
        el.replace_with(NavigableString(text if title.lower() == text.lower() else f"{text} ({title})"))
    for el in main.find_all(["dl", "details"]):
        if not el.decomposed and el.find_parent(["dl", "details"]) is None:
            keep_raw(soup, el, reg, "raw", f"<{el.name}> has no markdown form")


# ---------------------------------------------------------------- tables

def _own(table: Tag, names) -> list[Tag]:
    return [e for e in table.find_all(names) if e.find_parent("table") is table]


def is_data_table(table: Tag, cells: list[Tag]) -> bool:
    """Data table or layout table? The same rules Mozilla's Readability uses."""
    if str(table.get("role", "")).lower() in ("presentation", "none") or table.get("datatable") == "0":
        return False
    cap = table.find("caption")
    if table.get("summary") or (cap is not None and cap.get_text(strip=True)):
        return True
    if _own(table, ["col", "colgroup", "tfoot", "thead", "th"]):
        return True
    if table.find("table"):
        return False
    rows = _own(table, "tr")
    n_rows = len(rows)
    n_cols = max((sum(int(re.sub(r"\D", "", str(c.get("colspan", "1"))) or 1)
                      for c in r.find_all(["td", "th"], recursive=False)) for r in rows), default=0)
    if n_rows <= 1 or n_cols <= 1:
        return False
    if n_rows >= 10 or n_cols > 4:
        return True
    return n_rows * n_cols > 10


def _effective_widths(table: Tag) -> list[int]:
    return [len(tr.find_all(["td", "th"], recursive=False)) for tr in table.find_all("tr")
            if tr.find_parent("table") is table]


def protect_tables(soup: BeautifulSoup, main: Tag, reg: Registry) -> dict[str, int]:
    stats = {"layout": 0, "simple": 0, "complex": 0}
    # Innermost first, so a nested layout table is unwrapped before its parent is judged.
    tables = main.find_all("table")
    for table in reversed(tables):
        if table.decomposed or table.parent is None:
            continue
        cells = [c for c in table.find_all(["td", "th"]) if c.find_parent("table") is table]

        if not is_data_table(table, cells):
            stats["layout"] += 1
            div = soup.new_tag("div")
            if table.get("data-h2m-id"):
                div["data-h2m-id"] = table["data-h2m-id"]
            for c in cells:
                inner = soup.new_tag("div")
                inner.extend(list(c.contents))
                div.append(inner)
            table.replace_with(div)
            continue

        reasons = []
        if any(int(re.sub(r"\D", "", str(c.get(a, "1"))) or 1) > 1 for c in cells for a in ("rowspan", "colspan")):
            reasons.append("merged cells")
        if table.find("table"):
            reasons.append("nested table")
        thead = table.find("thead")
        if thead is not None and len(thead.find_all("tr")) > 1:
            reasons.append("several header rows")
        if any(c.find(BLOCKY_IN_CELL) for c in cells):
            reasons.append("block content in a cell")
        # Paragraphs and divs in a cell are fine if they hold only inline content:
        # they become <br>-separated lines. Anything deeper is block content.
        if any(d.find(["p", "div"]) for c in cells for d in c.find_all(["p", "div"])):
            reasons.append("nested blocks in a cell")
        if any(reg.fragments[t].block for c in cells for t in re.findall(TOKEN_RE, c.get_text())):
            reasons.append("display math or code in a cell")
        widths = _effective_widths(table)
        if len(set(widths)) > 1:
            reasons.append("rows of different lengths")
        if any(tr.find("th", recursive=False) and tr.find("td", recursive=False) is None
               for tr in table.find_all("tr")[1:] if tr.find_parent("table") is table):
            reasons.append("header row below the first row")

        if reasons:
            stats["complex"] += 1
            keep_raw(soup, table, reg, "table", ", ".join(reasons))
            continue

        stats["simple"] += 1
        for c in cells:
            _flatten_cell(soup, c, reg)
            for s in list(c.find_all(string=True)):
                if "|" in s:
                    s.replace_with(NavigableString(_escape_cell_pipes(str(s), s.find_parent("code") is not None)))
        cap = table.find("caption")
        if cap is not None:
            p = soup.new_tag("p")
            em = soup.new_tag("em")
            em.string = cap.get_text(" ", strip=True)
            p.append(em)
            table.insert_before(p)
            cap.decompose()
    return stats


def _escape_cell_pipes(text: str, in_code: bool) -> str:
    """Escape | so GFM doesn't split the cell, even when a backslash already precedes it.

    GFM reads a backslash pair as one escape, so a literal "\\|" escaped naively becomes
    "\\\\|", which ends the cell. Outside code each such backslash is doubled as well.
    Inside a code span GFM can't spell a backslash before a pipe at all; there the
    backslash is a markdown escape that leaked into the page (Microsoft Learn has
    "<A \\| B>"), so the escaped pipe alone shows what the author meant.
    """
    if in_code:
        return re.sub(r"\\*\|", r"\\|", text)
    return re.sub(r"(\\*)\|", lambda m: m.group(1) * 2 + "\\|", text)


def _flatten_cell(soup: BeautifulSoup, cell: Tag, reg: Registry) -> None:
    """Make a cell one line: paragraphs and <br> become an inline <br> (GFM tables allow it)."""
    def br_tok() -> str:
        return reg.add("raw", block=False, markdown="<br>", inline="<br>", html="<br/>",
                       detail="br in table cell")

    blocks = cell.find_all(["p", "div"], recursive=False)
    for i, b in enumerate(blocks):
        if i:
            b.insert_before(NavigableString(br_tok()))
        b.unwrap()
    for br in cell.find_all("br"):
        br.replace_with(NavigableString(br_tok()))


def protect_callouts(soup: BeautifulSoup, main: Tag) -> None:
    """Note/tip/warning boxes become blockquotes, with GitHub alert syntax where it fits."""
    for el in main.find_all(["div", "aside", "section", "blockquote"]):
        if el.decomposed or el.parent is None:
            continue
        classes = [c.lower() for c in el.get("class") or []]
        kind = next((c for c in classes if c in CALLOUT_KINDS), None)
        generic = any(c in ("alert", "admonition", "callout", "markdown-alert", "notice") for c in classes) \
            or el.get("role") == "note"
        if not kind and not generic:
            continue
        # The title: an element with "title" in its class, or a first paragraph that is just a label.
        title_el = el.find(class_=re.compile("title", re.I))
        first = el.find(["p", "div", "span", "strong"])
        if title_el is None and first is not None and first.get_text(strip=True).lower().rstrip(":") in CALLOUT_KINDS:
            title_el = first
        title = title_el.get_text(" ", strip=True).rstrip(":") if title_el is not None else ""
        if title_el is not None:
            title_el.decompose()
        label = (kind or title.lower() or "note")
        quote = soup.new_tag("blockquote")
        head = soup.new_tag("p")
        alert = CALLOUT_KINDS.get(label)
        if alert and (not title or title.lower() == label):
            head.string = f"[!{alert}]"
        else:
            strong = soup.new_tag("strong")
            strong.string = title or label.capitalize()
            head.append(strong)
        quote.append(head)
        quote.extend(list(el.contents))
        if el.get("data-h2m-id"):
            quote["data-h2m-id"] = el["data-h2m-id"]
        el.replace_with(quote)


def protect_supsub(soup: BeautifulSoup, main: Tag, reg: Registry) -> None:
    for el in main.find_all(["sup", "sub"]):
        if el.decomposed or el.find_parent(["sup", "sub"]):
            continue
        text = el.get_text()
        if not text.strip():
            el.decompose()
            continue
        raw = f"<{el.name}>{reg.html_form(htmllib.escape(text.strip(), quote=False))}</{el.name}>"
        tok = reg.add("raw", block=False, markdown=raw, inline=raw, html=raw,
                      block_id=_block_id(el), detail=el.name)
        el.replace_with(NavigableString(tok))
