# Changelog

## 0.5.0 (2026-12-08)

- Re-check a revision: `scan --previous <scan.json> --previous-results <results.json>` keeps the earlier
  judgment for every chunk whose text is unchanged (`textHash`), writes `<scan>.carried-results.json`
  and lists `changedChunkIds`; a lightly edited chunk shows `previousValue` as a hint.
  `report --previous <summary.json>` adds a before/after block (overall and per-chapter rate, flagged
  passages resolved / remaining / new). The summary JSON now keeps `chapterRates` and `chunkValues`.
- Thesis and journal structure: heading levels from Word outline levels and heading styles, Markdown `#`
  levels, LaTeX `\chapter`/`\section`/`\subsection`, and numbered headings (`第一章`, `一、`, `（一）`,
  `1.1`, `Chapter 3`, Roman numerals). Chunks carry `chapterTitle`, `sectionPath`, `sectionRole`, `lang`
  and `textHash`, and never merge across chapters or languages. Fund/author/classification lines,
  keywords, inline 【摘要】 labels, the appendix, originality declarations, publications during study,
  acknowledgements and symbol/figure lists are skipped and listed in `skipped` (also shown in the report).
  New scan options `--include-appendix`, `--only-section`, `--exclude-section`. The document title no
  longer becomes "摘 要".
- Coverage: `report` refuses results that miss chunks (exit code 2 with `coverage` and
  `missingChunkIds`); `--allow-partial` reports over the judged text with a banner. `report` accepts
  several results files or a folder. New `sheet` command writes chapter-sized judging packs
  (`judge-NN.md`) with `results-NN.json` skeletons (`--only-changed` for re-checks). Batch mode marks
  unfinished papers `partial` with a coverage column.
- Per-chapter breakdown with the top three subsections under each chapter.
- Context notes (`traceFeatures.contextNotes`): `论文结构说明`, `步骤描述`, `符号说明`, `引文占比高`,
  `本章小结` explain formulaic but legitimate wording; thesis roadmaps and symbol lists no longer raise
  the uniform-rhythm signal.
- PDF input (report only, optional `pypdf`): text layer only, running headers/footers and page numbers
  removed, wrapped lines rejoined; scanned PDFs are refused and rewrites refuse PDF sources. Batch mode
  skips a PDF that has a same-name source file beside it.
- Scan JSON `schemaVersion` 2.

## 0.4.0 (2026-11-22)

- Multi-file LaTeX theses: `scan main.tex` follows `\input`, `\include`, `\subfile`, `\import` and
  `\subimport` in reading order (cycle-safe, non-`.tex` inputs such as `.tikz` are not read) and lists
  `includedFiles` / `missingIncludes`.
- Rewrites across a LaTeX project: `ai_rewrite_docx.py apply main.tex … --out-dir <folder>` finds each
  sentence in whichever file holds it (`occurrence` counts in reading order), writes the project's
  `.tex` files to the folder and one `ai-check-changes.diff` for `git apply`. `--out-dir` also works for
  single Markdown/LaTeX/TXT files.
- Annotated Word copy: `report` on a DOCX also writes `<name>.AI-check-comments.docx` with one Word
  comment (reference value, reason, signals) on each flagged passage; the text is unchanged.
  `--no-annotate` skips it; `ai_check.py annotate` makes it on its own.
- Batch mode: `ai_batch.py scan <folder> --out-dir <dir> [--recursive]` and `ai_batch.py report <dir>`
  produce one report per paper plus `batch-summary.html` / `.csv` / `.json`. Word lock files, AI-check
  outputs and included chapter `.tex` files are skipped.
- Scripts write UTF-8 to stdout/stderr, so JSON with Chinese text no longer crashes on a non-Chinese
  Windows console or pipe.
- Requires python-docx 1.2+ (for Word comments).

## 0.3.0 (2026-11-12)

- Markdown, LaTeX and TXT input; safe text rewrites with a `.diff`.
- New writing-pattern signals, per-section breakdown, frequent patterns, in-document repetition.
- `compare` self-check for a revision.

## 0.2.0 (2026-10-08)

- Valid skill name, document-order scanning, formatting-safe DOCX rewrites, Word tracked changes.
