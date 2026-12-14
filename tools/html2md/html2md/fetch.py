"""Step 1: get the served HTML, and remember what was already converted."""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from urllib.parse import urlparse
from urllib.request import Request, urlopen

USER_AGENT = "html2md/0.1 (personal study notes)"


def fetch(url: str, timeout: int = 30) -> tuple[str, str]:
    """Return (html, final_url) as served, without running JavaScript."""
    req = Request(url, headers={"User-Agent": USER_AGENT, "Accept": "text/html,*/*;q=0.5"})
    with urlopen(req, timeout=timeout) as resp:
        raw = resp.read()
        charset = resp.headers.get_content_charset()
        final_url = resp.geturl()
    if not charset:
        m = re.search(rb'<meta[^>]+charset=["\']?([\w-]+)', raw[:4096], re.I)
        charset = m.group(1).decode() if m else "utf-8"
    return raw.decode(charset, errors="replace"), final_url


def fetch_rendered(url: str, timeout: int = 30) -> tuple[str, str]:
    """Return the HTML after JavaScript runs. For pages that build their content in the
    browser. Avoid it for MathJax 3 pages: rendering throws away the TeX source."""
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(user_agent=USER_AGENT)
        page.goto(url, wait_until="networkidle", timeout=timeout * 1000)
        html, final_url = page.content(), page.url
        browser.close()
    return html, final_url


def sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def slug_for(url: str) -> str:
    u = urlparse(url)
    path = u.path.strip("/") or "index"
    s = re.sub(r"[^A-Za-z0-9._-]+", "-", f"{u.netloc}-{path}").strip("-")
    return s[:150]


class Manifest:
    """data/web/manifest.json: url -> hash of the HTML and converter version used."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self.data: dict = json.loads(path.read_text()) if path.exists() else {}

    def unchanged(self, key: str, digest: str, version: str) -> bool:
        e = self.data.get(key)
        return bool(e) and e.get("sha256") == digest and e.get("converter_version") == version

    def record(self, key: str, **entry) -> None:
        self.data[key] = entry
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(self.data, indent=2, sort_keys=True) + "\n")
