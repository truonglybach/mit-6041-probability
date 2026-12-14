---
name: web-to-markdown
description: Save a web page as markdown for later LLM use, keeping math, code, complex tables and footnotes intact, with the original HTML archived beside it. Use when the user asks to save, capture, clip, archive or convert a web page or URL to markdown, or to add a page to their notes or sources. Runs a deterministic converter (tools/html2md); no model calls are needed for the conversion itself.
---

# Web page to markdown

The converter in `tools/html2md` does all the work with fixed rules. Your job is
to run it, read its verdict, and only look at content yourself when a check
fails and the fixes below don't help.

## Run it

The converter lives in the repo's default venv, **AIstudies** (`~/AIstudies`),
which cloud sessions build and activate automatically (see `CLAUDE.md`). If
`echo $VIRTUAL_ENV` is empty, run `source ~/AIstudies/bin/activate` first. If
`python -c "import html2md"` fails, run `uv pip install -e tools/html2md`.

```bash
python -m html2md URL [URL ...]   # writes data/web/<slug>/{source.html,page.md,report.json}
```

For a page already saved to disk: `python -m html2md page.html --base-url URL`.
Pages unchanged since the last run are skipped (`--force` to redo them).
`data/` is gitignored: converted pages are never committed (this repo is public).

## Read the verdict

The command prints one status per page, and the same status is in the page's
front matter and `report.json`:

- `pass`: done. Tell the user where the file is.
- `warnings`: done. Mention any warning that matters (for example, a block kept as
  raw HTML after a fallback, or a very short page).
- `flagged`: an error-level check failed. Apply the matching fix below and rerun.

| Check that failed | Likely cause | Fix (no model needed) |
|---|---|---|
| `page` (challenge or error page) | The site served a bot check, login or error | `--render`, or find another source for the same content |
| `page` warning (few words), `coverage`, `cleaning`, `structure` (headings) | The main content was mis-identified or over-cleaned | Rerun with `--main-selector "CSS"` and/or `--remove "CSS"`; if it works, add the site to `tools/html2md/html2md/profiles.py` |
| `math` (invisible characters) or `latex` "mathjax3 without source" | Math exists only as rendered output; no TeX or MathML in the HTML | Don't use `--render` on this site (rendering discards the TeX source); look for the page's PDF or LaTeX source instead |
| `latex` (unbalanced braces etc.) | The site's own TeX is malformed | Usually leave it; tell the user which expression |
| Text in `$...$` not picked up as math | Site writes inline math with single dollars | `--dollar-math` (off by default because of prices) |

## Save the results to Google Drive

The container is temporary, so converted pages are kept in the user's Google
Drive, not in git. Use the Google Drive connector:

1. Find the folder `web-to-markdown` in My Drive (search by title); create it if
   it's missing. Inside it, create one subfolder per batch, named
   `<site> - <topic> (<YYYY-MM-DD>)`.
2. Upload each `page.md` as `<slug>.md` (`text/markdown`, conversion to Google
   Docs turned off).
3. Bundle every `source.html` and `report.json` into one
   `<topic>_sources-and-reports.tar.gz` and upload that too, so a better
   converter can redo the batch later.
4. Upload by file reference (`sha256:<hash>:<absolute path>`), never by pasting
   content: the files don't need to pass through the conversation.

## When to read the page yourself

Only after the fixes above fail. Open `report.json`, take just the blocks or
expressions it names, and compare them with `source.html`. Never feed whole pages
to a model to "check" a conversion that passed.

## Rules

- Keep `source.html`. It is the original; the markdown can always be regenerated
  from it with a better converter.
- Course material from MIT OCW is CC BY-NC-SA: keep it in `data/web/` (local only),
  and link or cite it in notes rather than pasting it into committed files.
