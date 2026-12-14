"""Run the steps in order, check the result, and fall back to raw HTML where needed."""

from __future__ import annotations

import re
from collections import Counter

from bs4 import NavigableString, Tag

from . import __version__
from .convert import restore, tidy, to_markdown
from .extract import assign_block_ids, extract
from .model import Issue, Profile, Result
from .protect import (
    Registry, protect_callouts, protect_code, protect_embeds, protect_footnotes, protect_forced, protect_math,
    protect_misc, protect_supsub, protect_tables, protect_text_delimiters, tidy_images_and_figures,
)
from .verify import page_checks, verify, words

MAX_ATTEMPTS = 3
NOISE_CHARS = re.compile("[\\u200b\\u2060\\ufeff]")  # zero-width space, word joiner, BOM


def collapse_whitespace(main: Tag) -> None:
    """Source line breaks inside prose are layout, not content: make them spaces.
    Code is already held out, so nothing here is whitespace-sensitive."""
    for s in list(main.find_all(string=True)):
        if s.find_parent(["pre", "code", "textarea"]):
            continue
        new = re.sub(r"\s+", " ", NOISE_CHARS.sub("", str(s)))
        if new != str(s):
            s.replace_with(NavigableString(new))


def _convert_once(html: str, base_url: str | None, profile: Profile, forced: set[str]):
    soup, main, title, lost_targets = extract(html, base_url, profile)
    blocks = assign_block_ids(main)
    reg = Registry()

    protect_math(soup, main, reg, profile)
    protect_code(soup, main, reg)
    protect_text_delimiters(soup, main, reg, profile)
    collapse_whitespace(main)  # code is held out by now, so this is safe

    # Word counts are taken here: after math and code are held out, before
    # anything else could lose text.
    source_words = words(reg.plain(main.get_text(" ")))
    block_words = {bid: words(reg.plain(el.get_text(" "))) for bid, el in blocks.items()
                   if not el.decomposed}

    protect_forced(soup, main, reg, forced)
    footnote_defs = protect_footnotes(soup, main, reg, to_markdown)
    protect_embeds(soup, main, reg)
    tidy_images_and_figures(soup, main)
    protect_misc(soup, main, reg)
    protect_callouts(soup, main)
    table_stats = protect_tables(soup, main, reg)
    protect_supsub(soup, main, reg)

    for el in main.find_all(attrs={"data-h2m-id": True}):
        del el["data-h2m-id"]

    pre_md = to_markdown(str(main))
    if footnote_defs:
        pre_md = pre_md.rstrip() + "\n\n" + "\n\n".join(footnote_defs) + "\n"
    final_md = tidy(restore(pre_md, reg))
    masked_md = restore(pre_md, reg, masked=True)

    issues = verify(reg=reg, soup_main=main, pre_md=pre_md, final_md=final_md, masked_md=masked_md,
                    source_words=source_words, block_words=block_words,
                    footnotes=len(footnote_defs), table_stats=table_stats)
    issues += page_checks(title, final_md, sum(words(final_md).values()))
    if lost_targets:
        issues.append(Issue("cleaning", "error",
                            f"cleaning removed the target of {len(lost_targets)} in-page link(s), "
                            f"e.g. #{lost_targets[0]}: real content may be gone; add a site profile"))
    stats = {
        "fragments": dict(reg.counts),
        "tables": table_stats,
        "footnotes": len(footnote_defs),
        "words": sum(source_words.values()),
        "blocks": len(blocks),
    }
    return final_md, title, issues, stats


def convert_html(html: str, base_url: str | None = None, profile: Profile | None = None) -> Result:
    profile = profile or Profile()
    forced: set[str] = set()
    for _attempt in range(MAX_ATTEMPTS):
        md, title, issues, stats = _convert_once(html, base_url, profile, forced)
        errors = [i for i in issues if i.severity == "error"]
        new = {bid for i in errors for bid in i.block_ids} - forced
        if not errors or not new:
            break
        # Keep the blocks that failed as raw HTML and try again.
        forced |= new

    if forced:
        issues.append(Issue("fallback", "warning",
                            f"{len(forced)} block(s) kept as raw HTML after a failed check", sorted(forced)))
    if any(i.severity == "error" for i in issues):
        status = "flagged"
    elif issues:
        status = "warnings"
    else:
        status = "pass"
    stats["converter_version"] = __version__
    return Result(markdown=md, title=title, status=status, issues=issues, stats=stats,
                  forced_raw=sorted(forced))


def summarize(issues: list[Issue]) -> Counter:
    return Counter(i.severity for i in issues)
