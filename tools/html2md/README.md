# html2md

Converts web pages to markdown for LLM use, keeping what markdown usually gets
wrong. Every step is a fixed rule: there are no LLM calls, and the same page
always gives the same output.

```bash
source ~/AIstudies/bin/activate        # this repo's venv (see CLAUDE.md)
uv pip install -e tools/html2md
python -m html2md https://example.org/page          # -> data/web/<slug>/
python -m html2md saved.html --base-url https://example.org/page --stdout
```

Each page gets a folder with `source.html` (the HTML as served), `page.md` (front
matter plus markdown) and `report.json` (every check result). Exit code 2 means
a check failed. `data/web/manifest.json` records each page's HTML hash and
converter version, so unchanged pages are skipped on the next run.

## How it works

1. **Fetch** the served HTML (`--render` runs JavaScript first; needs the
   `render` extra and a Playwright browser).
2. **Extract** the main content: `main`/`article`/common content ids, the
   largest one wins; navigation, headers, footers, sidebars, cookie banners,
   feedback widgets, empty menus, hidden elements and scripts are removed.
   Links become absolute.
3. **Detect and protect** the fragile parts, converting each straight from the
   HTML and leaving a placeholder token:

   | Content | Found by | Becomes |
   |---|---|---|
   | MathJax 2 | `script[type^=math/tex]` | `$...$` / `$$...$$` from the TeX source |
   | KaTeX | `annotation[encoding=application/x-tex]` | same |
   | MathJax 3, MathML | `mjx-container`, `math` | TeX annotation, else pandoc's MathML→TeX, else raw `<math>` |
   | TeX in text | `\( \)`, `\[ \]`, `$$ $$` (and `$ $` with `--dollar-math`) | `$...$` / `$$...$$` |
   | Equation images | math-server `src`, math classes, TeX in `alt` | `$alt$` |
   | Code | `pre`; language from `language-x`, `lang-x`, `sourceCode x`, `data-lang` | fenced block |
   | Data tables with merged cells, nested tables, block content in cells, uneven rows | `rowspan`/`colspan`, etc. | raw HTML (trimmed attributes) |
   | Layout tables | Readability's data-table rules | unwrapped to plain blocks |
   | Footnotes | `role=doc-noteref`, `#fn…` links in `sup` | `[^n]` plus definitions |
   | Line breaks or paragraphs in simple table cells | `br`, `p` in `td` | `<br>` inside the markdown table |
   | Callouts | class `note`/`tip`/`important`/`warning`/`caution`, `.admonition`, `.alert`, `role=note` | `> [!NOTE]`-style blockquote (GitHub alert syntax) |
   | Tabs | `[role=tabpanel]` (hidden panels included), labels from `[role=tab]` | every panel, each headed `**Tab: name**` |
   | `<placeholder>` text | `<` before a letter in prose | `\<placeholder>`, so renderers don't hide it |
   | `dl`, `details`, `sup`, `sub` | tag | raw HTML |
   | `abbr[title]`, embeds, figures | tag | `text (title)`, `[Embedded …](src)`, image plus italic caption |

4. **Convert** the rest with markdownify.
5. **Restore** the protected fragments, respecting list indentation and
   blockquotes; a display fragment inside a table row or heading uses its
   one-line form.
6. **Verify** against the HTML: every placeholder came back once; image, link,
   table and footnote counts match; 98% of the page's words are present;
   no invisible characters or stray math symbols in prose (signs of flattened
   math); every TeX expression is structurally sound; no leftover tags, entities
   or relative links; heading count and order match; table rows are even; the
   page isn't a bot check or error page; cleaning didn't delete the target of an
   in-page link.
7. **Fall back**: blocks named by a failed check are kept as raw HTML and the
   page is converted again (up to 3 attempts).

## Optimized layer (`html2md.optimize`)

A second pass over converted Microsoft Learn pages. It writes enriched pages,
heading-based chunks and corpus files. It uses fixed rules and makes no LLM calls,
and the same input always gives byte-identical output.

```bash
python -m html2md.optimize --batches batches.json --out OUT \
    [--previous OLD/report.json] [--only KEY ...]
```

`batches.json` lists the batches (key, name, tier, and the folders of converted
pages and HTML). The module docstring gives the format. The output is:

- `OUT/pages/<key>/<id>.md`
- `chunks.jsonl`, about 1,000 tokens per chunk with a cap of 1,500
- `manifest.jsonl`
- `links.jsonl`
- `report.json`, with counts, flagged source quirks and checks

`--previous` compares counts with an earlier run and fails when a count jumps
unexpectedly. `--only` rebuilds some batches, but links still resolve across all
of them. Tests are in `tests/test_optimize.py`.

## Site profiles

Included: Microsoft Learn (`learn.microsoft.com`), tested on 140 pages of the
Microsoft Purview docs (Get started, Shared capabilities, AI, DSPM).

When the generic rules pick the wrong content, add the site to
`html2md/profiles.py` (main-content selector, extra selectors to remove,
single-dollar math). The CLI flags `--main-selector`, `--remove` and
`--dollar-math` do the same for one run.

## Tests

```bash
uv pip install -e "tools/html2md[test]"
cd tools/html2md && python -m pytest -q
```

The fixtures are synthetic pages that copy real sites' math markup (MathJax 2/3,
KaTeX, MathML) and two pandoc-generated pages; none contain course material.
