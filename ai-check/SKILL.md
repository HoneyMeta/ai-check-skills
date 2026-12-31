---
name: ai-check
description: Generate reference AI-writing-rate self-check reports for Word (DOCX, DOC), WPS, RTF, ODT, Markdown, LaTeX (including multi-file theses), TXT or text-layer PDF papers (Chinese or English, journal papers and theses), with a per-chapter breakdown, frequent writing patterns, repeated sentences, leftover chatbot text (reply phrases, citation markers, placeholders), an optional target rate with a revision order, reports in Chinese or English, a Word copy with one comment per flagged passage, a comparison with the author's earlier writing, and a second opinion by another AI; check a whole folder of papers with one summary table; re-check a revised version and show what changed; and, after explicit user confirmation, apply AI-assisted revisions to a new file (Word tracked changes for DOCX, a .diff for text sources). Use when the user asks to check a paper's AI-writing rate (AI率/AIGC率), create an AI-rate PDF/HTML report, reduce AI-writing style (降AI率) based on that report, or compare a revision with the original.
license: MIT
compatibility: Requires Python 3.10+ with python-docx>=1.2 and reportlab>=4; PDF input also needs pypdf (optional). No network access needed. Only .doc, .wps, .rtf and .odt input needs Word, WPS or LibreOffice (or macOS textutil) for a local conversion to .docx.
---

# AI-check

AI-check turns a DOCX, Markdown (.md), LaTeX (.tex), TXT or PDF paper into a reference AI-writing-rate
report, then optionally helps revise suspicious passages after the user confirms. Treat it as a
writing-quality self-check: the goal is specific, well-supported prose, not evading any detector.

## Core Rules

- Assistant-judged: you (the assistant) judge `aigcValue`, `verdict`, reasons, and rewrites in the
  visible conversation. Bundled Python scripts only read/write DOCX, JSON, HTML/PDF, and
  deterministic text signals; they never call a model or output a probability.
- Independent document pipeline: do not use LibreOffice, `soffice`, Office automation, DOCX-to-PDF
  rendering, or screenshot-based document rendering for AI-check reports. The one exception is built in: the
  scripts convert old formats to `.docx` themselves; do not convert files by hand. DOCX is read through
  `python-docx`; PDF is produced directly with `reportlab` as selectable text.
- Never claim alignment with CNKI, VIP, Wanfang, Turnitin, or any closed detector, and never promise
  that a revision will pass one. Say the report is for reference; schools choose their own platforms
  and thresholds.
- Do not modify the original file in place. Write reports and rewritten DOCX files beside the source
  or under a user-provided output directory (`ai_rewrite_docx.py` refuses `--out` equal to the source).
- Ask for confirmation before applying revisions to Word.
- Preserve facts, terminology, numbers, formulas, citation markers, and conclusion direction.

## Workflow

0. If `python-docx` (>= 1.2) or `reportlab` is missing, run `python -m pip install -U "python-docx>=1.2" "reportlab>=4"`.
   For a PDF also install `pypdf` (`python -m pip install pypdf`).
1. Run `scripts/ai_check.py scan <file> --out <scan.json>` to extract chunks in document order.
   `<file>` may be `.docx`, `.doc`, `.wps`, `.rtf`, `.odt`, `.md`, `.tex`, `.txt` or `.pdf`.
   `.doc`, `.wps`, `.rtf` and `.odt` are converted to `<name>.converted.docx` next to `--out` with the Word, WPS or
   LibreOffice on this computer (it can take a minute); the original is not touched. The output then has `convertedFrom`
   and `sourcePath`, the converted copy: use that `sourcePath` for `annotate` and for revisions. If the conversion
   fails, pass the message on: the user should save the file as `.docx`. With the warning `converted_without_styles`
   (macOS textutil) headings and tables are lost: tell the user the chapter figures are unreliable.
   Word heading styles and outline levels, Markdown `#` levels, LaTeX `\chapter`/`\section`/
   `\subsection`, and numbered headings (`第一章`, `一、`/`（一）`, `1.1`, `Chapter 3`) set each
   chunk's `chapterTitle` and `sectionPath` (chapter › subsection), so chunks never mix chapters.
   Each chunk also has `lang` (`zh`/`en`, an English abstract is its own chunk), `sectionRole`
   (abstract, introduction, related-work, methods, results, discussion, conclusion, other) and
   `textHash`. In unstyled text (TXT, PDF, a Word file without heading styles) a numbered line counts as a
   heading only when it continues the numbering; `2.1 …` without a chapter-2 heading gives
   `第 2 章（未识别到章标题）`, and a keywords line ends the abstract. Numbered `8 References` and
   `5 Acknowledgements` headings are recognised; inside the last reference list only the next chapter number
   reopens the body. Read `structureWarnings` (no headings,
   inferred chapters, an abstract that is too long, one chapter holding almost everything, PDF line numbers
   removed, `latex_unclosed_environment`, `no_body_text`) and tell the user: the chapter figures depend on it, and the Word/LaTeX source with heading
   styles is the fix. Code blocks, tables, figures, display math, references, the table of contents, fund/author
   lines (基金项目、作者简介、分类号、DOI), keywords and the back matter (appendix, originality
   declaration and authorization, publications during study, acknowledgements, symbol and figure lists)
   are skipped; `skipped` lists each kind with paragraph and character counts and a sample. Tell the
   user what was skipped when it is large or surprising.
   Options: `--include-tables` (DOCX table text), `--include-appendix` (judge the appendix too;
   in LaTeX that is everything after `\appendix` or the bibliography command, so a thesis with one
   bibliography per chapter needs it),
   `--only-section 第三章` / `--exclude-section 1.4` (repeatable; matches any part of the section path).
   `--own-writing <old files or folders>` compares the signals with papers, theses or reports the same author wrote
   earlier without AI (put it after the paper's path; see "The Author's Own Earlier Writing"). Use it when the user gives
   such files; offer it when the user says a flagged style is simply how they write.
   PDF: only PDFs with a text layer (exported from Word/LaTeX) work; scanned PDFs are refused (no OCR).
   Running headers, footers, page numbers and margin line numbers (submission manuscripts) are removed,
   spaced-out Chinese ("特 征 提 取") is closed up and wrapped lines rejoined, but extraction is
   never perfect: say the result is from a PDF (`extraction` in the scan), prefer the DOCX/LaTeX source
   when the user has it, and remember a PDF can be checked but not revised.
   The scan also lists `internalRepetition`: near-identical sentences that appear twice in the paper.
   For LaTeX, pass the main file (the one with `\documentclass`): `\input`, `\include`, `\subfile`,
   `\import` and `\subimport` are followed in reading order and the scan lists `includedFiles`. Tell the
   user about any `missingIncludes` (usually a wrong path or a chapter not saved yet).
2. Judge chunks in order. Use each chunk's `traceFeatures.riskSignals` and
   `traceFeatures.mitigatingSignals` as evidence, but do not treat them as a score;
   `traceFeatures.contextNotes` explain formulaic but legitimate wording (see Detection Guidance).
   `traceFeatures.signalExamples` holds the words behind each signal (at most 36 characters); look at them
   before trusting a signal, and quote them in the reason when they decide the value.
   Long paper (more than about 60 chunks): run `scripts/ai_check.py sheet <scan.json> --out-dir <packs>`.
   It writes judging packs `judge-01.md`, `judge-02.md`, … (about 12,000 characters each, split at
   chapter boundaries) and a `results-NN.json` skeleton beside each with `aigcValue: null`. Read one
   pack, fill its skeleton, then go on to the next; the work can span several sessions.
3. Save the results JSON. **Every chunk needs an entry, low values included** (a skipped chunk would
   make the overall rate too low, so `report` refuses incomplete results):

   ```json
   {"results": [{"chunkId": "chunk-0001", "sensitivity": "medium", "aigcValue": 0.62,
                 "verdict": "suspicious", "reason": "模板化收束，缺少方法边界", "signals": ["模板表达", "泛化套话"]}]}
   ```

   `aigcValue` is 0–1, `verdict` is `ai` / `suspicious` / `human`, `sensitivity` is `low` / `medium` / `high`.
   Write `reason` and `signals` in the language the user speaks with you, the same one for every chunk: the report, the
   PDF and the Word comments come out in the language of the reasons (Chinese or English).
   Add a top-level `"judge": "<your model name>"` next to `results`: the report shows it, and a later
   `report --previous` notes when the two runs were judged by different models.
4. Run `scripts/ai_check.py report <scan.json> <results.json> --out-dir <dir>` to generate an
   HTML report and a polished selectable-text PDF (A4, summary cards, distribution chart, per-chapter
   breakdown with the top subsections, frequent writing patterns, repeated sentences, what was skipped,
   repeated table headers, page numbers). Several results files or a folder are accepted
   (`report scan.json packs/` or `report scan.json a.json b.json`; a later file wins for the same chunk).
   If chunks are missing, `report` exits with code 2 and prints `coverage` with `missingChunkIds`:
   judge those chunks and run it again. Only when the user explicitly wants a partial report, add
   `--allow-partial`: the rate is then over the judged text only and the report says so in a banner.
   For a DOCX source it also writes `<name>.AI-check-comments.docx`: a copy where every flagged passage
   carries a Word comment (批注) with the reference value, reason and signals, text unchanged
   (`annotatedDocxPath`; `--no-annotate` skips it). To make only that copy later, run
   `scripts/ai_check.py annotate <scan.json> <results.json> --out <copy.docx>`.
   The report language follows the reasons; `summary.reportLanguage` says which one was used. `--lang zh` or `--lang en`
   forces it, for example when an English report is needed for a co-author. It translates the report's own texts and signal
   names, not the reasons: rewrite those in the results file as well.
   When the user names a target (e.g. "学校要求 20% 以下"), add `--target 0.2` (and `--chapter-target 0.3`
   for a per-chapter limit): the report adds `达标差距与优先修改清单` and the summary has `target`
   (gap, chapters over the limit) and `revisionPlan` (chunks to revise first, by flagged characters ×
   value, with the estimated rate after each). It is an estimate on this tool's values only.
   The printed summary leaves out `chunkValues`; the file at `summaryPath` has it.
   The HTML report is also the place to work through the passages: filter them by risk, jump from the position strip, tick
   `已改` / `Revised` (kept in the user's browser only; you cannot read it, and it changes no value). Tell the user about it.
   Read `judgmentWarnings` in the output (also printed to stderr): a high value without reasons or with
   strong evidence and no risk signal, a high value resting only on the author's habits, verdicts that contradict values, or
   nearly identical values for every chunk. Re-judge those chunks and run `report` again before showing the report.
5. If `generationResidue` is not empty, show it first: chatbot reply phrases (以下是为您润色后的…,
   "Here is the revised version"), citation markers pasted from an assistant (`oaicite`,
   `contentReference`, `turn0search3`, `【4†source】`, `utm_source=chatgpt.com`), unfilled placeholders
   (【此处插入…】, `[insert citation]`) and leftover Markdown (`**…**`, `## `) in Word/PDF. They must be
   removed before submission whatever the rate is; they are not counted in the rate.
   Then show the report path and summary: overall rate, the 2-3 chapters that contribute most
   (`sectionBreakdown`, with their `subsections`), the most frequent patterns (`topSignals`) and any
   repeated sentences. For
   DOCX, point to the annotated copy so the user can read each comment in Word. Ask whether to revise
   the document. When the user doubts the values or asks whether another AI would say the same, offer a second opinion
   (see "A Second Opinion by Another AI").
6. If the user confirms, prepare a replacements JSON from the report and source chunks:

   ```json
   {"replacements": [{"chunkId": "chunk-0001", "sourceText": "原文中的一句或一段（逐字复制）",
                      "replacementText": "改写后的文字", "reason": "去掉模板化收束"}]}
   ```

   `sourceText` must be copied verbatim from the chunk text (whitespace and line-wrap differences are
   tolerated). Add `"occurrence": N` when the same text appears in several paragraphs. For a
   repeated-sentence pair, ask the user which copy to keep and rephrase or shorten the other.
7. Run `scripts/ai_rewrite_docx.py dry-run <file> <replacements.json>` and fix every item whose
   `willApply` is false (not found, ambiguous, missing citation marks, numbers, or LaTeX/Markdown
   markup such as `\cite{..}`, `\ref{..}`, `$x$`, links and footnotes).
8. DOCX: run `scripts/ai_rewrite_docx.py apply <docx> <replacements.json> --out <new.docx> --track-changes`
   so the user can accept or reject each edit in Word. Omit `--track-changes` only if the user wants
   a clean copy. Only the changed characters are rewritten; formatting, superscript citations,
   equations, images and fields elsewhere in the paragraph are preserved.
   Markdown/LaTeX/TXT: run the same `apply` with `--out <new.md|new.tex|new.txt>` (same extension);
   it writes the new file plus `<new file>.diff` for review.
   LaTeX main file that includes chapter files: use `--out-dir <folder>` instead of `--out`. Matches are
   searched in every included file (dry-run shows `file` per match; `occurrence` counts in reading
   order), every project `.tex` file is written under the folder at its relative path, and all edits
   go into one `ai-check-changes.diff` that `git apply` accepts in the project folder.
9. Run `scripts/ai_check.py compare <original> <revised> --out <compare.json>` and show the user the
   signal changes and every `warnings` entry (more uniform rhythm, new template phrases, lost
   citations, large deletions). Fix flagged items before calling the revision done. Say that this is
   a script self-check, not a detector score.

## The Author's Own Earlier Writing

`scan <paper> --out <scan.json> --own-writing old1.docx old2.pdf old-papers/` runs the same signal scan on the old documents
and counts how often each signal occurs there. The scan then has `ownWriting` (documents used and left out, one row per
signal with both frequencies, sentence length then and now), every passage has `ownWriting` with three lists, the judging
packs show them, and the report gets the section `与作者以往文章对比` / `Compared with the author's earlier writing`. It is only a
hint for you: no value or rate changes by itself.

- `habit` (作者以往就常用): in the old writing at least half as often as in this paper. This signal is not evidence of AI:
  do not count it, and do not name it as the reason for a value. Judge what remains (generic claims, nothing specific to the
  study). A passage whose signals are all habits needs another concrete reason for a medium or high value.
- `departs` (比作者以往明显多): at least twice as often as in the old writing, and too often for chance. Something to look at,
  not proof: another topic, genre, co-author or a language editor also changes a style. Read the passage; when it is
  concrete, the value stays low. Never write that a departure shows AI use.
- `unclear` (出现太少): too rare to compare. It means nothing in either direction; judge as usual.
- Only text in the paper's main language is compared, so the English abstract of a Chinese thesis has no `ownWriting`.
- Read `ownWriting.status` and `ownWriting.warnings` in the output and tell the user which documents were used. With
  `not_compared` (at least 8,000 Chinese or 15,000 English characters of old text are needed; old text in another
  language does not count; a draft or copy of this paper is left out, a much longer thesis only loses the passages it shares
  with the paper) judge without the comparison and pass the reason on.
  At the minimum about half of the signals (English) or a quarter (Chinese) can be decided; two or three papers are better.
- Old files can be any format the scanner reads. A file that cannot be read is listed with the reason: tell the user.
  The old text is not copied anywhere, only counts and file names; do not quote it either.
- Ask whether the old documents are the author's own and written without AI (papers from before 2023 are the safest). The
  tool cannot check that. Papers with several authors show a mixed style.
- Sentence length is shown for orientation only. Two papers of one person often differ by 2 to 4 words (English) or 8 to 11
  characters (Chinese) on average.
- After a check without old writing, run `scan` again with `--own-writing` and `--previous`/`--previous-results`: passages
  for which the comparison says something come back in `changedChunkIds` with the earlier value as `previousValue`; the
  others keep their judgment. Pass `--own-writing` again at every later re-check. `ai_batch.py` does not have the option.
- It does not tell who wrote a text: papers by other people share many of the same habits.

## A Second Opinion by Another AI

The rate comes from one model reading the text. Use this when the user asks "would another AI say the same?" or wants to know
which passages to revise first. The rate, the thresholds and the formulas stay those of the first judgment.

1. Finish the first judgment and keep its `scan.json` and results.
2. `scripts/ai_check.py sheet <scan.json> --for-chat --out-dir <folder>` writes `chat-01.txt`, `chat-02.txt`, …: each is one
   message with the short rules, some passages (about 5,000 Chinese or 9,000 English characters, `--pack-chars` changes it) and
   the JSON to fill in. It holds none of your values or reasons, nor the script's signals. `--lang zh|en` sets the language of
   the rules and of the reasons asked for (default: the language of the paper); use the language of your own reasons.
3. The user sends each file in a **new** chat with a different AI, on a website or in another assistant, and saves the whole
   reply as `reply-01.txt`, `reply-02.txt`, … in the same folder. Say first that this hands the text to that provider; an
   unpublished or confidential paper may not allow it.
   - Never write the second judgment yourself: you know the first one. Do not hand your report or values to the second judge.
   - The same model in a new session only shows how stable it is. Prefer a model from another vendor.
   - A long thesis needs many messages. Some of them are enough: the comparison covers what both judged and says how much.
4. `scripts/ai_check.py report <scan.json> <results.json> --out-dir <dir> --second <folder>` (files work too, also a normal
   results JSON; all other options as usual). Chat models often do not know their own name: ask the user which one it was, and
   pass `--second-judge "<name>"` when the reply has none or a wrong one.
5. Text around the JSON, code fences, several blocks, trailing commas, full-width punctuation and Markdown are read. Whatever
   is not clear is left out, never guessed: `secondOpinion.warnings` (also on stderr) names the missing passages and the values
   not used. Tell the user; do not fill them in or repair values yourself. The user can ask for them in the same chat, save
   that reply too, and you run `report` again. A reply that belongs to another paper or another version is refused.
6. Show from `secondOpinion`: both rates (`rates`), the share of the text flagged both times, neither time and only once
   (`shares`), and the `disagreements` with both reasons. Say what it means:
   - Agreement does not prove that a text was written by AI or by a person; two models can share the same bias, the more so
     within one family (`sameFamily`).
   - Flagged both times: revise these first. Flagged only once: the author reads the passage and decides. Passages flagged the
     second time only are not in the passages table and carry no Word comment; they are listed in this section.
   - `sameJudge: true`: the stability of one model, not a second opinion.
   - Do not average the two rates and do not change your values to match the other judge. If its reason shows that you misread a
     passage, tell the user, correct that value in your results and run `report` again.
7. The report gets the section `第二意见：两次判断对比` / `Second opinion: two judgments compared`, a note on each flagged passage and a
   line in each Word comment (`annotate … --second` too). `AI-check-second-results.json` in the report folder holds the second
   judgment in the normal results format. For a re-check, run one more `scan <new file> --out <second-scan2.json>
   --previous <scan1.json> --previous-results <that file>`; its `<second-scan2>.carried-results.json` and the new replies
   together go to `--second`. `ai_batch.py` does not have the option.

## Re-check a Revised Version

Use when the user revised the paper (by hand or with step 8) and wants to see what changed:

1. `scripts/ai_check.py scan <new file> --out <scan2.json> --previous <scan1.json> --previous-results <results1.json>`.
   Chunks whose text is unchanged (same `textHash`) keep the earlier judgment: they go to
   `<scan2>.carried-results.json`, and `changedChunkIds` lists the chunks to judge again. A lightly
   edited chunk shows the earlier value as `previousValue`; it is a hint, judge the new text afresh.
   When the first scan used `--own-writing`, give the same files again.
2. Judge only the changed chunks (`sheet <scan2.json> --out-dir <packs> --only-changed` writes packs for
   just those) and save them, e.g. `results2-new.json`.
3. `scripts/ai_check.py report <scan2.json> <scan2>.carried-results.json results2-new.json --out-dir <dir> --previous <first report's summary JSON>`.
   The report adds a comparison block: overall rate before and after, per-chapter changes, and how many
   flagged passages were resolved, remain or are new. Say that this compares two runs of this
   self-check, not two detector results.

## Batch Mode (a folder of papers)

Use when the user wants several documents checked at once (a class's theses, chapters saved as
separate Word files, several drafts):

1. `scripts/ai_batch.py scan <folder> --out-dir <dir> [--recursive]` scans every `.docx/.md/.tex/.txt/.pdf`
   file and writes `<dir>/<id>.scan.json` plus `<dir>/batch.json`. Word lock files (`~$…`), AI-check
   outputs and `.tex` chapter files included by a main file are skipped (listed under `skipped`).
2. Judge each document's chunks exactly as above and save `<dir>/<id>.results.json` (the path is
   `resultsPath` in the scan output). Large batches can be done in several sessions; documents
   without results stay `pending`.
3. `scripts/ai_batch.py report <dir>` renders each judged document into `<dir>/<id>/` (HTML, PDF,
   annotated DOCX) and writes `batch-summary.html`, `batch-summary.csv` (opens in Excel) and
   `batch-summary.json`, sorted by reference AI rate. Show the summary path and the top rows.
   A document whose results do not cover every chunk is reported over its judged text and marked
   `partial` (部分判断) with its coverage; finish judging it when the user wants a full result.
   `--target 0.2` (and `--chapter-target`) adds a 达标 column and each paper's revision order.
   Each report follows the language of its own reasons; the summary is in English only when every report is.
   `--lang zh` or `--lang en` forces one language for all.

## Detection Guidance

- Initial sensitivity is `medium`.
- Do not include titles, keywords, table-of-contents entries, references, cover pages, declarations,
  or short metadata-like text in the final report.
- `aigcValue < 0.30` is recorded but not shown as a suspicious report fragment.
- High scores require concrete, revisable risks: template phrases, contribution-list style,
  uniformly smooth rhythm, dense connectors, generic value claims or buzzwords (赋能/助力/至关重要,
  "pivotal", "underscore", "delve"), stacked dashes, "不是…而是…" / "not just X, it's Y" reframing,
  "扮演…角色", "为…提供了新的思路" closers, the same sentence opener again and again (句首重复),
  strong effect claims with no number (效果表述缺少数据), missing boundaries, or weak source-specific
  evidence. Newer model habits also count: a question answered at once (设问自答: "为什么…？这是因为…"),
  colon reveals (冒号揭示句: "关键在于：", "The key insight is simple:"), sentence tails that inflate
  significance (意义拔高尾句: "，充分彰显了…的重要性", ", highlighting the need for…"), "does not merely
  X; it Y" (否定递进句), two or more sentences opening with Crucially/Importantly/Notably (句首评价副词),
  底层逻辑/归根结底/究其本质 buzzwords, and a long methods/results/discussion passage with no number,
  citation, method name or formula (缺少具体信息).
- Current models avoid the classic tells (首先/其次/最后, "delve"). A passage with few signals is not
  therefore human: judge whether it says anything specific to this study (data, setting, choices,
  numbers). Generic but fluent prose with no source-specific detail can still deserve a medium value.
- Do not score high only because the writing is academic, technical, citation-heavy, or structurally
  orderly. Citations, model names, metrics, statistics, experiments, data, limitations, and concrete
  method details are mitigating signals.
- For `aigcValue >= 0.70`, include at least two risk signals and explain why mitigating signals do
  not fully offset them.
- `contextNotes` mark wording that is formulaic because the genre requires it. They never change a
  value by themselves, but do not count the matching pattern as evidence:
  `论文结构说明` (a chapter roadmap such as "第一章…第二章…"), `步骤描述` (a procedure with
  concrete parameters, so 首先/其次/最后 are steps, not connectors), `符号说明` (symbol definitions),
  `引文占比高` (mostly quoted interview or source text), `本章小结` (a chapter summary that restates
  the chapter). Judge what remains: generic value claims or buzzwords in such a paragraph still count.
- Judge English chunks (`lang: en`, e.g. the English abstract) with the English signals; do not
  compare them with the Chinese text.

## Revision Guidance

- Read the report reason/signals and convert them into rewrite goals.
- Medium rewriting should remove the actual risk signals rather than making text smoother and more
  templated.
- For generic value claims, lower the tone and add boundaries from the source context.
- For contribution-list style, vary sentence rhythm and integrate claims into local context.
- For dense connectors or uniform rhythm, reduce obvious connectors and allow natural variation.
- If the source lacks evidence, do not invent evidence. Use limitation, scope, or author-choice
  language instead.
- For `效果表述缺少数据`, use the numbers the paper already reports for that result, or soften the
  claim. Never invent a number.
- Do not add typos, slang, filler or random rewording to look "human"; that lowers quality and is not
  the goal.
- Keep every citation marker and every number. The rewrite script skips replacements that drop a
  citation such as `[4]` or a number such as `2.1`; set `"allowNumberChange": true` on an item only
  when the user explicitly approved changing that number.

## References

- Read `references/ai_rate_signals.md` for the shared risk/mitigation signal vocabulary.
- Read `references/report_format.md` when changing report output expectations.
