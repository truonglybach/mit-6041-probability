"""Steps 5-6: plain markdown conversion, then put the protected fragments back."""

from __future__ import annotations

import re

from markdownify import ATX, BACKSLASH, MarkdownConverter

from .protect import TOKEN_RE, Registry

INLINE_IMAGE_PARENTS = [
    "a", "p", "span", "li", "td", "th", "strong", "em", "b", "i", "h1", "h2", "h3",
    "h4", "h5", "h6", "div", "figure", "dd", "dt", "blockquote", "caption", "label",
]

class _Converter(MarkdownConverter):
    def escape(self, text, parent_tags):
        # Text like "<upn>" would read as an HTML tag and vanish when rendered.
        return re.sub(r"<(?=[A-Za-z/!?])", r"\\<", super().escape(text, parent_tags))


_converter = _Converter(
    heading_style=ATX,
    bullets="-",
    newline_style=BACKSLASH,
    escape_misc=False,
    table_infer_header=True,
    keep_inline_images_in=INLINE_IMAGE_PARENTS,
    strip=["script", "style"],
)


def to_markdown(html: str) -> str:
    return _converter.convert(html)


# Prefix of a markdown line: blockquote markers, indent, list marker.
_PREFIX = re.compile(r"^((?:[ \t]*>[ \t]?)*)([ \t]*)((?:[-*+]|\d+[.)])[ \t]+)?")


def _restore_block(md: str, token: str, content: str, inline: str) -> str:
    idx = md.find(token)
    start = md.rfind("\n", 0, idx) + 1
    end = md.find("\n", idx)
    end = len(md) if end == -1 else end
    line = md[start:end]
    stripped = line.lstrip(" >")
    # A table row or heading cannot hold a block; use the one-line form.
    if stripped.startswith("|") or stripped.startswith("#"):
        return md.replace(token, inline, 1)

    m = _PREFIX.match(line)
    quote, indent, marker = m.group(1), m.group(2), m.group(3) or ""
    prefix = m.group(0)
    cont = quote + indent + " " * len(marker)
    quote_blank = quote.rstrip()
    pos = idx - start
    before = line[len(prefix):pos].strip() if pos >= len(prefix) else ""
    after = line[pos + len(token):].strip()

    out: list[str] = []
    first_prefix = prefix
    if before:
        out += [prefix + before, quote_blank]
        first_prefix = cont
    body = content.split("\n")
    out.append(first_prefix + body[0])
    out += [(cont + ln) if ln.strip() else cont.rstrip() for ln in body[1:]]
    if after:
        out += [quote_blank, cont + after]
    block = "\n".join(out)
    return md[:start] + quote_blank + "\n" + block + "\n" + quote_blank + md[end:]


def restore(md: str, reg: Registry, *, masked: bool = False) -> str:
    """Swap tokens for fragments. With masked=True every fragment becomes blank,
    which gives the prose-only text the checks scan for leftovers."""
    for _ in range(5):
        tokens = TOKEN_RE.findall(md)
        if not tokens:
            break
        for tok in dict.fromkeys(tokens):
            frag = reg.fragments.get(tok)
            if frag is None:
                md = md.replace(tok, "")
                continue
            content = " " if masked else frag.markdown
            inline = " " if masked else frag.inline
            if frag.block:
                while tok in md:
                    md = _restore_block(md, tok, content, inline)
            else:
                md = md.replace(tok, inline)
    return md


def tidy(md: str) -> str:
    md = "\n".join(ln.rstrip() for ln in md.split("\n"))
    md = re.sub(r"\n{3,}", "\n\n", md)
    return md.strip() + "\n"
