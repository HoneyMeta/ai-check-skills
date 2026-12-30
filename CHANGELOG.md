# Changelog

## 0.12.0 (2026-12-30)

Comparison with the author's own earlier writing, to reduce false alarms: a natural style is easily taken for AI writing.
The chunking and the rate formulas are unchanged; without the new option every output is the same as in 0.11.0.

- `scan <paper> --own-writing old1.docx old2.pdf old-papers/` runs the same signal scan on papers, theses or reports the author
  wrote earlier without AI (any format the scanner reads; folders with their subfolders). The scan gets `ownWriting`: for
  every signal the share of passages and the number per 10,000 characters then and now, and the sentence length then and now.
  Only the main language of the paper is compared. The new code is in `own_writing.py`.
- Each passage lists which of its signals are a `habit` of the author, which `departs` from the earlier writing and which are too
  rare to compare (`unclear`). The judging packs show the lists with the counts. The assistant still judges: a habit is not
  evidence of AI, a departure is something to look at, not proof.
- The report (HTML and PDF, both languages) has one more section with the comparison. `judgmentWarnings` has
  `high_value_only_habits`: a value of 0.70 or more although every signal the script found is a habit.
- With `--previous`, unchanged passages for which the comparison is new or different are judged again; the earlier value is shown
  as a hint.
- Not compared, with the reason: less than 8,000 Chinese or 15,000 English characters of old text, or old text in another
  language. Left out and listed: a draft or copy of the paper itself (40% or more common text), the shorter one of two old documents
  with the same text, files that cannot be read. An old document at least twice as long that contains the paper (a thesis), or only a
  few passages of it, is used without the common passages. The old text is never written to the scan, the packs or the report,
  only counts and file names.
- How the limits were chosen. Material: open-access papers from before 2021, 30 authors with one to six single-author papers
  each in English; for Chinese 22 authors, mostly articles of a statistics site and only a few journal papers, with little text
  per author. Each paper was compared with the earlier papers of the same author and with those of other authors (five in English,
  all in Chinese):

  | Signals found in the paper | habit | departs | undecided |
  | --- | --- | --- | --- |
  | English, same author (131 papers) | 70% | 4% | 25% |
  | English, another author | 57% | 23% | 20% |
  | Chinese, same author (22 comparisons) | 50% | 0% | 50% |
  | Chinese, another author | 21% | 12% | 68% |

  The limits (habit: two old passages and half the share; departure: twice the share and less than a 5% chance) were set on 17 of
  the English authors; the other 13 gave 71% / 3% / 25% and 55% / 23% / 21%. The two exceptions below were decided on all 30. Two
  thirds of the English signals are the even sentence rhythm; without it the shares are 33% / 6% / 62% for the same author and
  22% / 23% / 55% for another, so most single phrases stay undecided. In the two fictional AI-written examples of this
  repository 95% (English) and 56% (Chinese) of the signals depart from the writing of these authors; those texts were written to
  show the signals, so this is not a detection rate.
- What the data did not support: `缺少具体信息` (no specific details) looked new in 31% of its occurrences in genuine papers of the same
  author, because it depends on recognising section titles, so it is never called a departure. `泛化套话:LLM 高频词` (words LLMs overuse)
  as one signal hardly told authors apart (a habit in 40% against 29%); it is now a habit only when the same words occur in the old
  writing (22% against 6%). In Chinese the even sentence rhythm did not tell authors apart. Many habits are shared by most
  authors, so the comparison cannot say who wrote a text.
- PDF: a text line starting or ending with a superscript digit (`¹`) no longer stops the scan with an error.

## 0.11.0 (2026-12-27)

Reports in English. Judging, the chunking and the rate formulas are unchanged, and Chinese reports say the same as before.

- The HTML report, the PDF, the comments in the annotated Word copy and the batch summary (HTML and CSV) have an English
  version: titles, notes, signal names, the breakdown per section, the revision order, the comparison with the last check, and
  warnings.
- The report language follows the language of the assistant's `reason` texts, so a report never mixes two; without any reason it
  is the language of the paper. `--lang zh|en` for `report`, `annotate` and `ai_batch.py report` forces one. The reasons
  themselves are not translated. The batch summary is in English only when every report in it is.
- The summary JSON has `reportLanguage`. Scan, results and summary files keep their labels, so `--previous` works across
  languages and with files from earlier versions.
- English text wraps between words in the PDF and uses a Latin font when one is installed (Arial, Liberation Sans, DejaVu Sans).
  The words behind a signal are cut between words, at most 72 characters instead of 36; Chinese ones are unchanged.
- PDF, both languages: the risk tag is centred over the value, and the title of the passages table is no longer left alone at
  the bottom of a page.
- `examples/load-forecast-en`: a fictional English paper with judgments; the English README shows its report.
- Tests run on GitHub (Windows, macOS, Linux; Python 3.10 and 3.13).

## 0.10.0 (2026-12-23)

Old Word and WPS files no longer need to be saved as `.docx` by hand. Judging, the chunking and the rate formulas are
unchanged; `.docx`, Markdown, LaTeX, TXT and PDF input is read exactly as before.

- `scan`, `compare` and `ai_batch.py scan` accept `.doc`, `.wps`, `.rtf` and `.odt`. The new `legacy_doc.py` (standard
  library only) converts them with a program that is already installed: on Windows Microsoft Word, then WPS, then
  LibreOffice; on macOS and Linux LibreOffice, then macOS's own `textutil`. The next one is tried when one fails or takes
  longer than 3 minutes.
- The original is never opened: a temporary copy is converted, with macros disabled, to `<name>.converted.docx` next to
  `--out` (batch: `<out-dir>/converted/<id>/`). That copy is what the scan, the annotated Word copy and a confirmed revision
  work on. The scan JSON names both files (`sourcePath`, `convertedFrom`), the report header says which program converted the
  paper, and a copy newer than the original is reused.
- The format is read from the content, not the name: `.doc` files that are really RTF or HTML, and a `.docx` renamed to
  `.doc` or `.wps`, work. Damaged files and files encrypted by a company's file protection are refused with an
  explanation (LibreOffice would have opened them as garbage characters).
- `textutil` drops heading styles and turns table cells into paragraphs, so its results carry the structure warning
  `converted_without_styles` in the command output and in the report.
- Batch: a `.doc` next to a `.docx` of the same name is listed as skipped, so no paper is counted twice; without a converter the
  old files are listed with the reason, as before.
- Tested with real files on Word 2010, current Word, LibreOffice 26 and `textutil`. WPS automation is implemented but was not
  tested on a computer with WPS.

## 0.9.0 (2026-12-20)

A redesigned HTML and PDF report. Judging, the chunking and the rate formulas are unchanged; summary JSON files keep the
same fields, so `--previous` works with reports from earlier versions.

- One report model feeds both formats: the conclusion sentence, the position strip and the section rows are computed
  once, so HTML and PDF no longer drift apart.
- Conclusion block: the AI rate as one large number with a sentence built by the script from the numbers
  ("共标出 16 个疑似片段（高风险 9 个、中风险 7 个），第1章 绪论贡献最多。"), counting the same fragments as the passages
  table; then the suspicious rate, the human-writing rate, the character counts and how the two rates are computed.
  The number is ink-coloured; with `--target` it turns green or red and says how far it is from the target.
- Position strip instead of the bar chart: every detectable chunk in document order, width by characters, colour and
  height by tier (not flagged, 低/中/高风险), chapter starts below. The old chart drew only the flagged rows, so its
  positions were not positions. Unjudged chunks of a partial report are dashed boxes; above 160 chunks neighbours of the
  same tier and chapter are merged. In HTML each block links to its passage.
- Chapter rates as bars, subsections indented (`tr.sub`); frequent patterns, repetition, target and re-check sections
  restyled as plain tables; passages with a risk edge and label next to `AIGC值：0.xxx`, the reason, signals and
  `命中` on separate lines.
- PDF: no page header (the page number is in the footer only); a section title is never left at the bottom of a page;
  passage rows stay whole and only a row taller than a page splits inside; tables fit the text width; an empty or
  `unknown` author is not printed (HTML too).
- HTML: a centred 920 px page, print CSS (A4, colours kept), a narrow-screen layout.
- New `examples/insulator-demo`: a fictional thesis and its per-passage results, which produce the README screenshot.

## 0.8.0 (2026-12-15)

Text that was silently lost or silently judged in LaTeX sources and PDFs. On 20 open-access papers, each scanned as
LaTeX and as PDF, 0.7 read 7 of the 40 wrongly; all 7 are right now. The chunks of 64 local documents that already
worked (48 Word files, 12 PDFs, 4 others) are unchanged.

- LaTeX: `\\[4pt]` (a line break with a length) was taken for the start of display math, and everything up to the next
  `\]` was deleted, often with the sections after it (one paper: 19,261 → 34,015 characters). A heading's title ends
  at its own brace: `\section{X}\label{y}` no longer gives "Xy", and the sentence after `\paragraph{Setup.}` stays
  in the text. Words after `\end{equation}` on the same line are kept. A figure, table or math environment that is
  never closed stops at the next `\section` and gives the structure warning `latex_unclosed_environment`.
- LaTeX appendix: what follows `\appendix`, `\bibliography` or `\printbibliography` used to be dropped without a word.
  It is now listed under `skipped` as appendix, and `--include-appendix` judges it. In a thesis with one
  `\printbibliography` per chapter everything after the first one is in that entry: use `--include-appendix` there.
- PDF, TXT and unstyled Word: "8 References", "5 Acknowledgements", "VI. REFERENCES" and "七、参考文献" are recognised with their
  number, so the reference list is not judged as body text (one PDF: 87,380 → 50,519 characters; its LaTeX source has
  47,800). Inside the last reference list a numbered line opens a chapter only when it is the next chapter number and
  has no comma, colon or year. Theses with a reference list per chapter keep the old rule. A short list item that
  carries exactly the next chapter number can still open a chapter; the chapter list in the report shows it.
- The AI rate of papers that had these problems changes, mostly because reference lists are no longer judged. A
  re-check with `--previous` carries over every unchanged chunk and lists the recovered ones under `changedChunkIds`.
- Document titles from LaTeX no longer keep layout commands (`\vspace`, `\raisebox`, `center`, icons); `\icmltitle` is read.
- Structure warning `no_body_text` when a file has nothing to judge (text in pictures or text boxes, an empty file).
- `report` prints its summary without `chunkValues` (one entry per chunk, up to 70,000 characters for a long thesis);
  the summary file still has it.

## 0.7.0 (2026-12-13)

- Headings in unstyled text (TXT, PDF, Word without heading styles): `第 1 章` with spaces is normalised;
  "N.M 人工智能…" style headings whose word starts with a measure character are accepted (dotted number + count
  noun, or a list of words such as 人工/类别/组件/项目/位置); plain "N Title" needs N ≤ 30, parts of at most two
  digits, a title that is not lower-case, not a bare unit (dB, Hz, ms …) and not two or more bare numbers (a
  table row). An unmarked numbered heading must continue the chapter number (`chapter_no` ≤ N ≤ `chapter_no` + 3);
  a dotted heading whose chapter was never seen opens `第 N 章（未识别到章标题）` / `Section N (heading not
  detected)`. Marked headings (Word styles, `#`, `\section`) are unchanged, so DOCX/Markdown/LaTeX chunks and
  `textHash` stay the same (checked on eight real documents).
- A keywords line closes the abstract; dot-leader lines (`……3`, `......5`) are contents entries and contents mode
  ends at the first long paragraph; space-separated rows that are at least 40% bare numbers with at most one
  sentence mark are skipped as `table` (表格内容). Traditional Chinese section names map to section roles.
- PDF (`pdf_source.py`): margin line numbers are found per page as the longest run of numbered lines counting up
  by one (leading or trailing, any width) and removed when at least 60% of text pages carry such a run
  (`extraction.lineNumbersRemoved`); running headers seen on at least 3 pages and 15% of pages, or twice when
  heading-shaped, are dropped (a heading-shaped one is kept once); headings `第 N 章`, `N.M. Title`, `目录`,
  `Contents`; dot-leader lines end a paragraph; spaced CJK runs are closed up and `deep -learning` fixed.
- `traceFeatures.signalExamples` ({signal: excerpt}, at most 36 characters, first 16 … last 16 when longer) for
  template and generic-claim signals, 贡献罗列结构, 目标表述泛化 and 效果表述缺少数据. Judging packs list
  `命中片段`; `topSignals` rows carry `sample` (report column `原文示例`); report rows and Word comments add
  `命中：「…」` for up to three excerpts inside the row's text. Older scans without the field still render;
  rates are unchanged.
- `structureWarnings` in the scan ({code, message}: `no_headings`, `chapters_inferred`, `abstract_too_long`,
  `single_chapter`, `line_numbers_removed`), printed by `scan` and shown as `结构提示` in the report.
- `ai_batch.py scan` lists `.doc`, `.wps` and `.rtf` files under `skipped` with a save-as-.docx note.

## 0.6.0 (2026-12-12)

- Generation residue: the scan lists `generationResidue` (kind, match, surrounding text, paragraph index):
  chatbot reply phrases, citation markers pasted from an assistant (`oaicite`, `contentReference[…]`,
  `turn0search3`, `【4†source】`, `utm_source=chatgpt.com`), unfilled placeholders, and Markdown left in Word
  or PDF text. Quoted text is ignored. The report shows it first as `生成痕迹残留（提交前请处理）`; it never
  changes the rate. Batch rows count it.
- Target rate: `report --target <rate>` and `--chapter-target <rate>` (0.2, 20 or 20%) add `target` (gap,
  chapters over the limit, rate after the plan) and `revisionPlan` (chunks by flagged characters × value,
  with the estimated rate after each) and a report block `达标差距与优先修改清单`. `ai_batch.py report
  --target` adds `达标` and `需改段数` columns.
- New risk signals: `模板表达:设问自答`, `模板表达:冒号揭示句`, `模板表达:意义拔高尾句`, `模板表达:否定递进句`,
  `句首评价副词`, `泛化套话:深层逻辑流行语`, and `缺少具体信息` (methods/results/discussion passage of 200+
  characters with no digit, citation, method name, formula or quotation; the scan now passes `sectionRole`
  to the feature scan). Up to 12 risk signals per chunk (was 8).
- Sentence statistics no longer split English sentences at `Fig.`, `Eq.`, `Tab.`, `et al.`, `e.g.`, `i.e.`,
  `No.`, `vs.`, `etc.`, `cf.`. Chunk boundaries and `textHash` are unchanged, so 0.5 re-checks still match.
- Judgment checks: the summary has `judgmentWarnings` (`high_value_few_signals`,
  `high_value_strong_evidence`, `flat_values`, `verdict_value_mismatch`), also printed to stderr.
- Optional top-level `judge` in results files: shown in the report header and kept in the summary;
  `report --previous` notes when the two runs had different judges (`delta.judgeChanged`).
- Docs: "few signals is not evidence of human writing" guidance for 2026 models.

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
