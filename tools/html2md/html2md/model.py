"""Shared data types: protected fragments, verification issues and results."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class Fragment:
    """A piece of the page converted directly from HTML and held out of markdownify.

    The page keeps a placeholder token where the fragment was. After markdownify
    runs, the token is swapped for one of the three renderings below, chosen by
    where the token ended up.
    """

    token: str
    kind: str  # math, code, table, raw, footnote, embed
    block: bool  # True: needs its own paragraph. False: sits inside a line.
    markdown: str  # rendering in normal markdown flow
    inline: str  # one-line rendering, for table rows and headings
    html: str  # rendering inside a raw HTML block
    block_id: str | None = None  # id of the page block it came from
    detail: str = ""  # where it came from, e.g. "katex annotation"
    issues: list[str] = field(default_factory=list)


@dataclass
class Issue:
    check: str
    severity: str  # "error" or "warning"
    message: str
    block_ids: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        d = {"check": self.check, "severity": self.severity, "message": self.message}
        if self.block_ids:
            d["block_ids"] = self.block_ids
        return d


@dataclass
class Profile:
    """Per-site settings. Everything is optional."""

    main_selector: str | None = None  # CSS selector for the main content
    remove_selectors: list[str] = field(default_factory=list)  # extra things to drop
    dollar_math: bool = False  # treat single $...$ in text as inline math


@dataclass
class Result:
    markdown: str
    title: str
    status: str  # pass, warnings, flagged
    issues: list[Issue]
    stats: dict
    forced_raw: list[str]
