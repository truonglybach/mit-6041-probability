"""Command line: python -m html2md URL_OR_FILE [options]

Writes, per page, into OUT/<slug>/:
  source.html  the HTML as served (the original, kept for re-conversion)
  page.md      the markdown, with front matter
  report.json  every check result
Exit code: 0 pass or warnings, 2 flagged (an error-level check failed), 1 crash.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

from . import __version__
from .fetch import Manifest, fetch, fetch_rendered, sha256, slug_for
from .model import Profile
from .pipeline import convert_html
from .profiles import profile_for

DEFAULT_OUT = Path("data/web")


def _front_matter(fields: dict) -> str:
    lines = ["---"]
    for k, v in fields.items():
        lines.append(f"{k}: {json.dumps(v, ensure_ascii=False)}")
    lines.append("---\n")
    return "\n".join(lines)


def run(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="html2md", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("source", nargs="+", help="URL(s) or local .html file(s)")
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT, help=f"output folder (default {DEFAULT_OUT})")
    ap.add_argument("--base-url", help="for local files: the URL the page came from")
    ap.add_argument("--render", action="store_true", help="run JavaScript first (headless Chromium)")
    ap.add_argument("--main-selector", help="CSS selector for the main content")
    ap.add_argument("--remove", action="append", default=[], help="CSS selector to drop (repeatable)")
    ap.add_argument("--dollar-math", action="store_true", help="treat $...$ in text as math")
    ap.add_argument("--force", action="store_true", help="convert even if unchanged since last run")
    ap.add_argument("--stdout", action="store_true", help="print markdown instead of writing files")
    args = ap.parse_args(argv)

    manifest = Manifest(args.out / "manifest.json")
    worst = 0
    for src in args.source:
        is_url = src.startswith(("http://", "https://"))
        try:
            if is_url:
                html, url = (fetch_rendered if args.render else fetch)(src)
            else:
                html, url = Path(src).read_text(encoding="utf-8", errors="replace"), args.base_url
        except Exception as e:  # noqa: BLE001
            print(f"FAIL  {src}: {e}", file=sys.stderr)
            worst = max(worst, 1)
            continue

        site = profile_for(url)
        profile = Profile(
            main_selector=args.main_selector or site.main_selector,
            remove_selectors=site.remove_selectors + args.remove,
            dollar_math=args.dollar_math or site.dollar_math,
        )
        digest = sha256(html)
        key = url or str(Path(src).resolve())
        if not args.stdout and not args.force and manifest.unchanged(key, digest, __version__):
            print(f"skip  {src} (unchanged)")
            continue

        result = convert_html(html, base_url=url, profile=profile)
        fm = _front_matter({
            "title": result.title,
            "source_url": url or "",
            "fetched_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "source_sha256": digest,
            "converter": f"html2md {__version__}",
            "status": result.status,
        })
        if args.stdout:
            sys.stdout.write(fm + "\n" + result.markdown)
        else:
            slug = slug_for(url) if url else Path(src).stem
            folder = args.out / slug
            folder.mkdir(parents=True, exist_ok=True)
            (folder / "source.html").write_text(html, encoding="utf-8")
            (folder / "page.md").write_text(fm + "\n" + result.markdown, encoding="utf-8")
            (folder / "report.json").write_text(json.dumps({
                "status": result.status,
                "issues": [i.to_dict() for i in result.issues],
                "stats": result.stats,
                "forced_raw_blocks": result.forced_raw,
            }, indent=2) + "\n", encoding="utf-8")
            manifest.record(key, sha256=digest, converter_version=__version__, slug=slug,
                            status=result.status)
            print(f"{result.status:<8} {src} -> {folder / 'page.md'}")
        for i in result.issues:
            print(f"    {i.severity:<7} {i.check}: {i.message}", file=sys.stderr)
        if result.status == "flagged":
            worst = max(worst, 2)
    return worst


def main() -> None:
    sys.exit(run())
