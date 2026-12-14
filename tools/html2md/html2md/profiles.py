"""Per-site settings, keyed by host name.

Add an entry when a site's main content isn't found by the generic rules, or
when it has furniture the generic rules miss. Check a page's report.json first:
a "coverage" or "headings" error is usually the sign a profile is needed.

Example:
    "example.org": Profile(main_selector="#article-body",
                           remove_selectors=[".author-bio"],
                           dollar_math=True),
"""

from __future__ import annotations

from urllib.parse import urlparse

from .model import Profile

PROFILES: dict[str, Profile] = {
    # Microsoft Learn (docs for Purview, Azure, Microsoft 365, ...)
    "learn.microsoft.com": Profile(
        main_selector="[data-main-column]",
        remove_selectors=[
            "#article-header",  # breadcrumbs and the page-actions bar
            "#article-metadata-footer",  # "Last updated" and contributors
            "#site-user-feedback-footer",  # "Was this page helpful?"
            "#ms--inline-notifications",
            ".content-header-controls",
        ],
    ),
}


def profile_for(url: str | None) -> Profile:
    if not url:
        return Profile()
    host = (urlparse(url).hostname or "").lower()
    while host:
        if host in PROFILES:
            return PROFILES[host]
        host = host.partition(".")[2]  # try the parent domain
    return Profile()
