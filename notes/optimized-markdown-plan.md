# Plan: optimized versions of the converted Learn pages

Status: proposed 2026-12-16, not started.

## Goal

Build a second, derived layer on top of the converted pages that closes the gaps listed below,
without changing the converted pages themselves. `page.md` stays the canonical conversion (it
is what QA checks against the source). The optimized layer is regenerated from it, so it can be
rebuilt at any time.

Same rules as the converter: deterministic code, no LLM calls, no converted content in git.

## Where things stand (measured 2026-12-16)

Measured on the 5,215 pages still in this session's scratchpad:

| Measure | Value |
|---|---|
| Total size | 70.7 MB of markdown |
| Median page | 8 KB |
| 95th percentile | 35 KB |
| Pages over 40 KB | 195 |
| Largest page | 1.86 MB |
| Median `##` sections per page | 5 |
| Links in total | 111,078 |
| Links to learn.microsoft.com | 93,427 |
| Learn links that point to a page we already have | 52% |
| Tables kept as HTML | 754 |

Every `source.html` already carries the metadata the pages lack: `description`, `ms.service`,
`ms.subservice`, `ms.topic` (how-to, concept, reference…), `ms.date` and `updated_at`.

## The gaps and how to close them

| Gap | Fix |
|---|---|
| No chunking | Split by heading into chunks of bounded size |
| Thin metadata | Read Learn's own meta tags from `source.html`, and add our tier, batch and product |
| Links go back to the web | Point links at local files when the target is in the corpus |
| Source quirks kept as written | Keep the text, but record the quirk in metadata |
| A little Learn chrome | One more cleanup pass using phrases QA has already found |

## Design

A new module `tools/html2md/html2md/optimize.py`, run as `python -m html2md.optimize <batch dirs> --out <dir>`.
It reads each `page.md` with its `source.html`, and makes three outputs.

### 1. Enriched pages (`pages/<slug>.md`)

These are for long-context prompts and for reading. Each is the same body as `page.md`, with
these changes:

- **Richer front matter.** Added fields:
  - `id` (the slug)
  - `description`
  - `product` (`ms.service`)
  - `area` (`ms.subservice`)
  - `doc_type` (`ms.topic`)
  - `doc_date` (`ms.date`)
  - `updated_at`
  - `tier`, `batch` and `collection`, taken from a small table that maps each batch to its roadmap row
  - `quirks` (for example `unrendered_md_links`)
  - `est_tokens`
- **Local links.**
  - A learn.microsoft.com link whose target is in the corpus becomes a relative link to `<slug>.md#anchor`.
  - Every other link keeps its URL.
  - The original URL is kept in a reference list at the end of the page, so citations still work.
- **Chrome cleanup.** Remove any leftover Learn chrome lines ("Ask Learn", "Feedback", "Summarize this article", rating widgets).
  - Use an explicit pattern list, built from QA's "missing" findings.
  - Count each removal, so nothing disappears silently.
- **Leaner HTML tables.** Strip attributes (`class`, `style`, `id`, `data-*`) from tables kept as HTML. They stay HTML, but cost fewer tokens.

### 2. Chunks (`chunks.jsonl`)

These are for RAG. Each line is one chunk:

```json
{"chunk_id": "<slug>#<anchor>-<n>", "page_id": "...", "source_url": "...#anchor",
 "breadcrumb": ["Page title", "H2", "H3"], "text": "...", "est_tokens": 612,
 "product": "...", "doc_type": "...", "tier": "...", "updated_at": "..."}
```

Splitting rules:

1. Split at `##`. If a section is still over the size limit, split it again at `###`, then at
   paragraph boundaries.
2. Never split inside a code block, a list item or a table.
3. Split a table that is over the limit by groups of rows, repeating the header row in each
   part.
4. Default target is about 500–1,000 tokens per chunk, with a hard cap of about 1,500. Both are
   settings.
5. Start each chunk's `text` with its breadcrumb, for example `Entra ID Protection > Risk reports > Access the risk reports`,
   so a chunk makes sense on its own.
6. Merge a section shorter than about 100 tokens into the next section, so there are no
   chunks that are only a heading.

### 3. Corpus files

- `manifest.jsonl`: one row per page, with its metadata, size, chunk count and status. This is
  for filtering and for finding things.
- `links.jsonl`: one row per link, from page to page. It shows which pages link to which, and
  which links point outside the corpus, which hints at the next doc sets worth converting.

## Checks

These are pass/fail, the same as the converter's checks.

- **Nothing is lost.** Joining the chunks of a page gives back the page body, apart from the
  breadcrumbs.
- **Sizes.** Every chunk is under the hard cap, or is one block that can't be split and is
  marked as such.
- **Links.** Every rewritten link points to a file that exists. If its anchor exists in that
  file, it is counted as resolved; otherwise it is counted as unresolved.
- **Cleanup is counted.** Chrome removals are counted per pattern. A pattern that suddenly matches
  real text, such as a jump in its count, fails the run.
- **Tests.** Unit tests with small made-up pages, for splitting, tables, links and front matter.

## Running it

1. **Build and test it on 5A.** Tier 5A has 153 pages and every page type: concept, how-to,
   reference and FAQ. Check a sample of chunks by hand once. After that, only the checks.
2. **Backfill all batches.**
   - 5,215 pages are still in the scratchpad. The rest can be rebuilt with the same converter
     from the `_sources-and-reports.tar.gz` archives in Drive.
   - Rebuilding everything from the archives gives one converter version across the corpus.
     That is cleaner, but slower.
   - The scratchpad is cleared when the session ends, so the backfill should run soon.
3. **Upload to Drive.**
   - Put everything in one new folder, `web-to-markdown-optimized`.
   - It holds one subfolder of enriched pages per batch, and `chunks.jsonl`, `manifest.jsonl`
     and `links.jsonl` for the whole corpus, split into parts if a file gets large.
   - The original batch folders stay as they are.
4. **New batches from 5B on.** Run optimize right after conversion and QA, and upload both
   layers. When the corpus grows, rerun local links across all of it, because a new batch can
   resolve older pages' links.
5. **Notes.**
   - Add a section on the optimized layer to `notes/web-to-markdown-converter.md`.
   - Add a "Optimized" column to the roadmap's Done table.

## Decisions needed

- **Main use: long-context prompts, RAG or fine-tuning.**
  - Long-context prompts need only the enriched pages.
  - RAG needs the chunks, and the chunk size depends on the embedding model.
  - Fine-tuning would need a different output (question and answer pairs) and is not covered
    here.
- **Embeddings.** Whether to compute embeddings here. That would need an embedding model and
  an API key, so it is left out of this plan for now.
- **Backfill source: scratchpad or Drive archives.** The scratchpad is faster but mixes
  converter versions. The Drive archives are slower but give one consistent version.
