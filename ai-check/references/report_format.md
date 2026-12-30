# Report Format

The generated report should be usable without EasyIdea and still familiar to EasyIdea users.

Language: the labels below are those of the Chinese report. `scripts/report_lang.py` holds the English ones; the scan,
results and summary JSON always keep the Chinese labels, so a re-check works across languages. `report --lang auto` (default)
uses the language of the reasons (without any reason, the language of the paper), `--lang zh|en` forces one, and
`reportLanguage` in the summary says which was used. New visible text needs both languages, through `L(zh, en)` or a label
in `EN`. English text wraps at spaces and shortened quotes end between words.

Required visible fields:

- Report title: `AI-check / EasyIdea 论文AI率检测报告`
- Detection time
- Document title
- Author when available (an empty or `unknown` author is not shown)
- Detection type: `AIGC 写作检测`, followed by `（判断模型：…）` when the results carry a `judge`
- AI rate, suspicious AI rate, human-writing rate
- Suspicious AI-writing character count and total character count
- Conclusion block: the AI rate as one large number (ink colour; green/red only when a target is given, with
  `目标 ≤xx%，还差 x 个百分点` or `已达标` under it), one sentence built by the script from the numbers
  (`共标出 N 个疑似片段（高风险 a 个、…）…`, N being the same fragment count as the passages table title), the
  other rates and counts, and how the two rates are computed. The model never writes this sentence.
- Fragment distribution (`疑似片段分布`): a position strip over every detectable chunk in document order (not only
  the flagged rows), width by characters, colour and bar height by tier — not flagged (< 0.30, thin grey line),
  低风险 0.30–0.45, 中风险 0.45–0.75, 高风险 ≥ 0.75; unjudged chunks of a partial report are dashed boxes. Chapter starts
  are marked below, with the name, a shortened name or the chapter number, whichever fits. In HTML a block links to
  the first row of its chunk in the passages table (`id="chunk-0001"`); no script.
- Generation residue (`生成痕迹残留（提交前请处理）`, n 处) when the scan found any: one row per
  residue with its kind and the surrounding text; placed first, before the chapter breakdown
- Target block (`达标差距与优先修改清单`) when `report --target` / `--chapter-target` is given: the gap,
  the chapters over the chapter target, then a table (order, chunk and chapter with an excerpt, value,
  estimated overall rate after revising it) and the note that this is an estimate on this tool's values
- Chapter breakdown (`章节分布`), one row per chapter ranked by weighted contribution, at most 12
  rows; under each chapter up to three indented subsection rows (`tr.sub` in HTML)
- Skipped content (`未纳入检测的内容`) in one line: each kind (references, appendix, declaration,
  acknowledgements, fund/author lines, …) with its character count
- Partial-coverage banner when `report --allow-partial` ran on incomplete results:
  `仅判断了 xx% 的正文（judged/chunks 段），本报告的比例只针对已判断的部分，未判断的段落不计入。`
  It appears above the conclusion block in HTML and PDF, and the summary JSON carries `coverage`
- Re-check comparison (`与上次自查对比`) when `report --previous` is given: overall rate before → after,
  per-chapter before/after, resolved / remaining / new flagged passages, carried and re-judged chunk
  counts, and the note that this compares two runs of this self-check, not detector results
- Frequent writing patterns (`高频写作模式`) from deterministic signals, at most 10 rows, with an
  `原文示例` column: the words that triggered the signal (`traceFeatures.signalExamples`)
- Comparison with earlier writing (`与作者以往文章对比`) when the scan was made with `--own-writing`: the documents used with their
  character counts, a table (`信号`, `以往`, `本文`, `对比`) of at most 12 signals that could be decided, `明显变多` before `以往就常用`,
  each with the share of passages and the counts; then how many signals were too rare, the sentence length then and now, the
  documents left out and why, and the note that a difference proves nothing. When nothing could be compared, only the
  reason. Never any text of the old documents.
- `结构提示：…` lines under the skipped-content note when the scan has `structureWarnings`
- Repeated sentences (`前后重复表述`) when the scan found any, labelled as an in-document check
  rather than a plagiarism result
- A table with `原文内容` and `疑似AI写作率` (title `原文内容 / 疑似AI写作率（N 个片段）`)
- Each suspicious row should keep `AIGC值：0.xxx` in a stable text format; the risk label (高/中/低风险) and a left
  edge in the tier colour are added next to it, never instead of it
- Reason notes may appear below the original text and must not replace the original content
- `命中：「…」「…」` below the reason lists up to three signal excerpts that lie inside that row's text;
  Word comments carry the same line
- EasyIdea link: `https://honeymeta.com/easyidea/`

PDF output should contain selectable text. If a PDF backend is unavailable, write HTML and clearly
report that PDF generation was skipped.

PDF layout requirements:

- Generate PDF directly with `reportlab`; do not use LibreOffice, `soffice`, Word automation, or
  DOCX-to-PDF rendering.
- Use A4 pages with readable margins: a small product line, the document title over an accent rule, one metadata line,
  the conclusion block, the position strip, then the same sections as the HTML report; repeated table headers across
  pages, and a footer with the report name, the document title and the page number (no page header).
- Colour: one accent (title rule, links); risk colours only in the strip, the chapter bars, the passage edges and the
  labels. There is no bold CJK face, so hierarchy comes from size and colour; the large numbers use Helvetica-Bold.
- A section title is never left alone at the bottom of a page.
- Avoid absolute-position body text for the report table; long fragments must wrap naturally. A passage row stays
  on one page; only a row taller than a page is split inside, without overlapping the score column or footer.

Annotated Word copy (DOCX sources, written by `report` unless `--no-annotate`):

- File name `<source stem>.AI-check-comments.docx` in the report folder; the source DOCX is never
  modified.
- One Word comment per flagged chunk, anchored on exactly the flagged sentences (runs are split at the
  boundaries; text and formatting stay as they were). Author `AI-check`.
- Comment text: `AI-check 参考值 xx.x%（verdict）`, then `原因：…` and `信号：…`; the first comment also
  says the result is a writing-quality reference, not a CNKI/VIP/Turnitin result.

Summary JSON (`AI-check-EasyIdea-AI-rate-summary-<time>.json`) keeps `chapterRates`, `chunkValues`
(chunkId, textHash, aigcValue, chapter), `skipped`, `coverage` and `createdAt`, so a later
`report --previous` can compare against it. Since 0.6 it also has `generationResidue`,
`judgmentWarnings`, `judge` (when given) and, with a target, `target` and `revisionPlan`. With `--own-writing` it also has
`ownWriting`, copied from the scan.

Batch summary (`ai_batch.py report`): `batch-summary.html`, `batch-summary.csv` (UTF-8 with BOM so
Excel shows Chinese correctly) and `batch-summary.json`, one row per document sorted by reference AI
rate, with relative links to each document's report folder. A document with incomplete results is
reported over its judged text with status `partial` (部分判断) and a coverage column. Every row shows
the number of residue items (`生成痕迹`); with `--target` the table adds `达标` (met, or not met with the
number of chunks to revise) and the CSV adds `达标 / meets target` and `需改段数 / chunks to revise`.
