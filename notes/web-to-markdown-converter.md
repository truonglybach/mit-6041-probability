# Saving web pages as markdown: the html2md converter

*Built with Claude (Claude Code), December 2026. The design decisions are mine
from our discussion; Claude wrote the code and tests. Everything here describes
`tools/html2md/` and the `web-to-markdown` skill in `.claude/skills/`.*

## Why this exists

I save course pages and documentation as markdown so an LLM can work with them.
I started to wonder whether keeping the original HTML would be better. The answer:

- **Markdown is the better format to give a model.** Served HTML is often 5 to
  20 times larger than its content (menus, scripts, styling, tracking), which
  costs context and adds noise to search and chunking.
- **But markdown conversion silently breaks some things**, and the HTML is the
  only place they survive:
  - **Math.** MathJax and KaTeX pages flatten into nonsense like
    `P(A∣B)=P(B)P(A∩B)` unless the converter pulls out the original TeX, which
    the HTML still contains. This matters most for a probability course.
  - **Complex tables** (merged cells, lists in cells), footnotes, definition
    lists, callout boxes.
- **So: keep both.** The original HTML is archived as the source of truth, and
  the markdown is what the model reads. If the converter improves, the whole
  archive can be converted again.

## How it works

The goal was to spend no LLM calls on conversion. Every step is a fixed rule:

1. **Fetch** the page as served.
2. **Keep only the main content.** Drop navigation, headers, footers, cookie
   banners, feedback widgets and scripts.
3. **Detect the fragile parts with CSS selectors** and convert them straight from
   the HTML. Each kind of content has exactly one action:
   - math → `$...$` from the TeX source
   - code → a fenced block with its language
   - complex tables → kept as HTML
   - footnotes → `[^1]`
   - callouts → `> [!NOTE]`
4. **Convert the rest** with a standard HTML-to-markdown library, then put the
   protected parts back.
5. **Check the result against the HTML.** This includes:
   - nothing protected went missing
   - image, link, table and footnote counts match
   - 98% of the page's words are present
   - no signs of flattened math
   - every TeX expression is well formed
   - headings match
   - the page isn't a bot-check or error page
6. **Fall back to raw HTML** for any block that fails a check, and convert again.
   HTML inside markdown is always valid, so the model is never needed to rescue
   anything.

Each page ends up as `pass`, `warnings` or `flagged`. Only a `flagged` page needs
a person (or a model) to look at it, and then only at the blocks the report names.

## What testing taught me

- **Passing the checks doesn't mean the output is good.** The checks compare the
  markdown against the HTML the converter *chose to keep*. On Microsoft Learn,
  every page passed while still including "Was this page helpful?" boxes and
  empty menus. Reading real output is what found those, and they became new rules.
- **Real pages find bugs that hand-made examples don't.** Pandoc puts footnotes
  in an `<aside>`, which the cleanup step deleted as a sidebar. That led to a new
  check: if cleanup removes the target of an in-page link, the page is flagged.
- **The checks also caught mistakes in the converter itself** (a placeholder
  reused across a table cell) and in the source (a malformed link written into
  one of Microsoft's own pages).
- **Hidden doesn't always mean furniture.** Learn hides every tab but the first
  with `hidden`, so cleanup threw away the other tabs. The over-cleaning check
  caught it on the first page that had tabs.
- **Comparing against an independent conversion is a good audit.** On two pages
  of the Purview docs, the text matched Microsoft's own markdown export word for
  word, and ours kept a "See also" section that theirs dropped.
- **The built-in checks can't see what cleanup removed.** A final audit of all
  140 pages compared the markdown with the full source HTML using pandoc on both
  sides, an independent route. It found that headings whose anchor ids looked
  like furniture words (`id="related-content"`, `id="feedback-for-alerts-triaged"`)
  were deleted: 22 headings on 16 pages. Headings are now never removed by
  class or id. The same audit confirmed every code block, table and image made it
  through.

- **Escaping has to account for what's already there.** Microsoft's pages
  sometimes leak a markdown escape into the HTML (`<MDEP\|EXO>` inside a table
  cell). Escaping the pipe again produced `\\|`, which GFM reads as an escaped
  backslash followed by a cell break, so the row split in two. The built-in checks passed;
  the QA pass over the output found it.

## Test runs

| Source | Pages | Result |
|---|---|---|
| Synthetic pages with MathJax 2/3, KaTeX and MathML markup | test suite | 49 tests pass |
| Microsoft Purview docs: "Learn about", "What's new", "Get started" | 19 | 18 pass, 1 warning (a broken link in the source) |
| Microsoft Purview docs: "Shared capabilities", "AI", "DSPM" | 121 | 120 pass, 1 warning (a broken link in the source), after fixing hidden tabs and `<placeholder>` text |
| Final audit of all 140 Purview pages (converter 0.1.1) | 140 | 22 lost headings on 16 pages found and restored; code blocks 53/53, tables 145/145, images 357/357 |
| Microsoft Purview docs: "Data governance solutions" (converter 0.1.2) | 305 | 298 pass, 7 warnings (all faults in Microsoft's pages, or genuinely short pages); 1 false flag fixed: tables inside callouts weren't counted |
| Microsoft Purview docs: "Data security solutions" (converter 0.1.3) | 623 | 615 pass, 8 warnings (symbols outside math, links that are broken in the source, and links the link check miscounted, all verified present by hand); 1 real bug fixed: a backslash before `\|` in a table cell split the row |
| Microsoft Purview docs: "Data compliance solutions" (converter 0.1.3) | 298 | 298 pass, no warnings; 2 pages hit a dropped connection and passed on retry; no converter changes needed |
| Microsoft Purview docs: "Troubleshooting" (a separate docset under /troubleshoot/microsoft-365/purview, converter 0.1.3) | 57 | 57 pass, no warnings; low text-coverage scores on short pages come from page chrome (feedback widgets), not lost content |
| Microsoft Compliance site: US healthcare offerings + service assurance (converter 0.1.3) | 80 | 80 pass, no warnings; text the QA check reported missing is in tables (audit-report cells split by `<br>`), verified by hand |
| Tier 2, AI governance: Microsoft 365 Copilot hub + Microsoft Agent 365 (converter 0.1.4) | 277 | 274 pass, 3 warnings (`&amp;` double-escaped in Microsoft's source; `≤`/`≠` in ordinary prose); 2 false heading-check flags fixed: headings made only of inline code, and headings inside list items on hub pages |
| Tier 3: Exchange, SharePoint/OneDrive, Teams, Microsoft 365 Data Residency, Fabric governance, Power Platform security (converter 0.1.4) | 374 | 371 pass, 3 warnings, all in Microsoft's pages: a double-escaped `&quot;` in alt text (Fabric), a genuinely short stub page (Power Platform licenses), and `×`/`÷` in a prose formula (Power Platform); no converter changes needed |
| Tier 4A: Entra ID Governance, Entra Conditional Access, Intune compliance and Conditional Access (converter 0.1.4) | 301 | 300 pass, 1 warning: an `ms-settings:` Windows deep link that is in Microsoft's page; QA drift 0, and the text QA flagged was checked by hand and is present (only split across table cells or tabs); no converter changes needed |
| Tier 4B: Defender for Cloud Apps, Azure Policy, Defender for Cloud posture management (converter 0.1.4) | 325 | 324 pass, 1 warning: a link-count gap on the Azure Policy built-in packages page, from the GitHub "Edit" link the converter removes on purpose; one URL redirected to a page already in the batch, so it was converted once; QA drift 0, and every word QA flagged is present (the large CIS, STIG and guest-configuration baseline tables split text across cells); no converter changes needed |
| Tier 4C: Intune "Secure devices and data" (converter 0.1.4) | 145 | 137 pass, 8 warnings: each a small link-count gap or "relative link" leftover caused by broken markdown links that appear as literal text in Microsoft's own HTML (e.g. `[text](/ https:/...)`), which the converter keeps verbatim; QA drift 0, and every word QA flagged is present; no converter changes needed |
| Microsoft for Healthcare (converter 0.1.4) | 123 | all 123 pass; QA drift 0, and every word QA flagged is present; no converter changes needed |
| Defender XDR + Defender for Office 365 (converter 0.1.4) | 544 | 545 URLs, 544 unique pages (one redirect); 543 pass, 2 warnings (a "1×1" math false positive; a literal markdown link in Microsoft's HTML); QA drift 0, every flagged word present apart from the "Feedback in this article" chrome; no converter changes needed |
| US financial services: regulatory offerings + Microsoft for Financial Services (converter 0.1.4) | 37 | all 37 pass; QA drift 0, every flagged word present apart from page chrome (Ask Learn, reading mode, sign-in notice, feedback); no converter changes needed |
| Tier 1 remainder: US government, global offerings, FERPA, Priva (converter 0.1.4) | 37 | all 37 pass; QA drift 0, every flagged word present apart from page chrome; no converter changes needed |
| Microsoft Sentinel (converter 0.1.5) | 396 | 398 URLs, 396 unique pages (two redirects). On 0.1.4, 3 pages were flagged because Microsoft's HTML has image-only `<h2>` headings that broke lists; 0.1.5 turns an image-only heading into a paragraph (earlier batches have none, so nothing to redo). Rerun: 392 pass, 4 warnings (2 math false positives from ≥ and ×; 2 link-count warnings, all content links present, the missing ones are "Edit on GitHub" chrome); QA drift 0 |
| Microsoft Defender for Endpoint (converter 0.1.6) | 576 | 577 URLs, 576 unique pages (contact-support redirects to a Defender XDR page already converted). On 0.1.5, 16 API reference pages were flagged as error pages because "404 Not Found" appears in their response-code tables within the first 2,000 characters; 0.1.6 looks for error-page text only in the title and first 500 characters (this only narrows the check, so earlier batches need no redo). Rerun: 573 pass, 4 warnings (1 Edit-on-GitHub link count, 1 genuinely short page, 1 malformed link in Microsoft's own HTML, 1 ± math false positive); QA drift 0, complex tables kept as HTML intact |
| Microsoft Defender for Identity (converter 0.1.6) | 82 | 82 URLs, no redirects. 82 pass, 0 warnings; QA drift 0; the only text QA reports missing is from complex tables kept as HTML, checked intact |
| Microsoft Defender for Cloud, remaining sections (converter 0.1.6) | 388 | 393 URLs; redirects merge 5 of them (one onto a Tier 4B page, set aside). 389 pass + 3 warnings before dedupe. The 3 warnings are link counts: links whose text is the URL become `<https://...>` autolinks, which the link counter doesn't count; links checked present. Low QA kept scores are short video-episode pages. QA drift 0 |
| Defender Vulnerability Management + Defender for Cloud Apps API reference (converter 0.1.6) | 76 | 77 URLs, 77 pass, 0 warnings; one redirected onto a page converted earlier and was set aside. Low QA kept scores (0.45-0.6) are short API pages where Learn chrome outweighs the content; content checked intact. QA drift 0 |
| Compliance non-US: GDPR, regional offerings, ANZ, DORA (converter 0.1.6) | 121 | 121 URLs, no redirects. 119 pass + 2 warnings: two ANZ PSPF pages contain Microsoft's own unrendered markdown links in the page text (`[...](pspf-insider-risk.md#...)`), kept as written. QA drift 0; the lowest kept score (DORA + Entra, 0.12) is one large table kept as HTML, with content counts matching the source |
| Tier 5A: Entra PIM, ID Protection, monitoring and health (converter 0.1.7) | 153 | 154 URLs; one (`concept-sign-in-diagnostics-scenarios`) redirects to `howto-use-sign-in-diagnostics` and was skipped as a duplicate. 152 pass; `pim-troubleshoot` was flagged as an "access denied" error page because of its title ("Troubleshoot resource access denied in PIM"). Fixed in 0.1.7: error words in the title count only when the title's name part is 6 words or fewer; rerun passes. QA drift 0 |
| MIT OCW 6.041SC | not yet | blocked by the cloud environment's network settings |

## The optimized layer (L2)

The converted pages (L1, `page.md`) are faithful copies of the web pages. For Microsoft
Learn there is a second pass, `html2md.optimize` (package 0.2.0), that makes the pages
easier for any LLM to retrieve and read. It also uses only fixed rules, with no model calls.
The design is in `optimized-markdown-plan.md`. In short:

- **Enriched pages:** `pages/<batch key>/<id>.md`, one folder per batch. The front matter
  gets a doc type, product, breadcrumbs and headings. Links to pages in the corpus become
  relative (`../<key>/<id>.md`). Tracking parameters are stripped, and check-mark icons
  become "Yes". Icons with empty alt text are recognized by their file name.
- **Chunks:** `chunks.jsonl`. Pages are split at headings into chunks of about 1,000
  tokens (characters / 4), at most 1,500. Code blocks, tables, lists and callouts are never
  split. Each chunk carries its page, heading path and source URL, and its links stay
  absolute so a chunk works on its own.
- **Corpus files:** `manifest.jsonl` (one line per page), `links.jsonl` (every link, and
  whether it resolved to a local page and anchor) and `report.json` (counts and checks).

First full run (2026-12-17, all 25 batches):

- 5,454 pages and 41,176 chunks. 3 ids appear in two batches; each was kept once, and the
  report names them.
- 62 chunks are over the cap because one block can't be split: 34 lists, 24 code blocks,
  3 table rows and 1 details block. The largest, about 20,000 tokens, is one PowerShell sample
  script in the Defender for Cloud docs.
- 52,731 links were made local. Of the 14,615 links with an anchor, 12,223 point to a
  heading that exists.
- Tracking parameters removed: 2,098 `wt.mc_id`, 100 `msockid` and 11 `ocid`.
- 920 icons were replaced. Pages were flagged for source quirks (kept as published):
  duplicate paragraphs 172, oversized blocks 53, stray HTML 26, unrendered markdown
  links 20, and 1 bare callout.
- Two builds from the same input were byte-identical. All checks passed.
- Three new doc types were added for Learn pages that fit none of the earlier ones:
  `reference-architecture`, `end-user-help` and `topic-hub`.

Drive's connector rejects uploads over about 7 MB. That's why `chunks.jsonl` and
`links.jsonl` are stored in Drive as about 6 MB parts (`chunks-part-00` to `-17`,
`links-part-00` to `-04`). Concatenate them in order to get the whole file back.

## Where things live

- **Code and skill:** this repo (`tools/html2md/`, `.claude/skills/web-to-markdown/`).
- **Converted pages:** Google Drive, `web-to-markdown/`, one folder per batch. Each
  folder holds the `.md` pages plus a `.tar.gz` with the original HTML and the
  check reports. They are kept out of git because this repo is public and the
  content belongs to its publishers (OCW is CC BY-NC-SA).
- **Optimized layer:** Google Drive, `web-to-markdown-optimized/`, with one `pages/`
  subfolder per batch and the corpus files at the top.

## Usage

In the repo's AIstudies venv (cloud sessions install and activate it automatically):

```bash
uv pip install -e "tools/html2md[test]"  # only if it isn't installed yet
python -m html2md URL [URL ...]          # writes data/web/<slug>/
cd tools/html2md && python -m pytest -q  # tests
```

Ask Claude to "save this page as markdown" and the skill runs the converter,
reads the verdict, and uploads the result to Drive.
