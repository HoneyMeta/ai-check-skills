<div align="center">

<img src="docs/assets/banner-en.gif" alt="AI-check Skills: AI-writing self-check reports for papers" width="100%" />

<h3>AI-writing self-check reports for papers, with reasons you can see</h3>

<p>An open-source skill for Claude Code, Codex, OpenCode and other AI assistants: it reads Word, LaTeX, Markdown or PDF,
<br/>flags template-like, vague or unsupported passages with explainable signals, writes a PDF / HTML report, and
rewrites only after you confirm.</p>

[![Stars](https://img.shields.io/github/stars/HoneyMeta/ai-check-skills?style=flat-square&logo=github&color=yellow)](https://github.com/HoneyMeta/ai-check-skills/stargazers)
[![Release](https://img.shields.io/github/v/release/HoneyMeta/ai-check-skills?style=flat-square&color=blue)](https://github.com/HoneyMeta/ai-check-skills/releases)
[![Python](https://img.shields.io/badge/python-3.10%2B-3776AB?style=flat-square&logo=python&logoColor=white)](requirements.txt)
[![Agent Skill](https://img.shields.io/badge/Agent%20Skill-Claude%20Code%20%7C%20Codex%20%7C%20OpenCode-7C5CFF?style=flat-square)](ai-check/SKILL.md)
[![License](https://img.shields.io/github/license/HoneyMeta/ai-check-skills?style=flat-square)](LICENSE)
[![Last commit](https://img.shields.io/github/last-commit/HoneyMeta/ai-check-skills?style=flat-square)](https://github.com/HoneyMeta/ai-check-skills/commits)

[中文](README.md) · **English**

[Install](#-install) · [Quick Start](#-quick-start) · [Report preview](#-report-preview) · [Highlights](#-highlights) · [Safety notes](#️-safety-notes)

</div>

> [!TIP]
> **New in v0.13**: a second opinion. Let another AI judge the same passages and compare: revise first what both flag, and read for
> yourself what only one flags. The HTML report can now be filtered, and you can tick off what you have revised. [Read more →](#-new-in-v013)

AI-check Skills is an open-source agent skill (Codex, Claude Code, OpenCode, …) for AI-writing
self-check reports, AI-writing style reduction, and cleanup of repeated sentences in academic papers.
It reads Word (DOCX, DOC), WPS, Markdown, LaTeX, TXT or text-layer PDF, generates a polished, selectable-text PDF/HTML report, and
applies confirmed revisions to a new file only after user approval. It is a writing-quality tool: it
points at template-like, vague or unsupported sentences so you can make them specific. It does not
promise to pass any detector.

This project is a small part of [EasyIdea Research Workbench](https://honeymeta.com/easyidea). For a
full research-writing workflow with a live DOCX workbench, report import, annotations, batch review,
and one-click accept/reject, download EasyIdea: https://honeymeta.com/easyidea

<p align="center">
  <img src="docs/assets/architecture-en.webp" alt="How AI-check Skills works: read the paper, scripts extract signals, the assistant judges each passage, report, rewrite after you confirm" width="100%" />
</p>

## 📸 Report preview

![AI-check report preview](docs/assets/ai-check-report-preview-en.png?v=20261227)

The screenshot comes from [examples/load-forecast-en](examples/load-forecast-en) (a fictional paper); you can generate it
yourself. A Chinese report looks [like this](docs/assets/ai-check-report-preview.png).

## 📦 Install

Ask your AI coding assistant (Claude Code, Codex, OpenCode, Cursor, GitHub Copilot, …):

```text
Install https://github.com/HoneyMeta/ai-check-skills
```

Restart the assistant afterwards so the new skill is loaded. To install manually, use the cross-agent
skills installer `npx skills add HoneyMeta/ai-check-skills`, or copy the `ai-check/` folder into your
client's skills directory, e.g. `~/.claude/skills/` (Claude Code), `~/.agents/skills/` or a project's
`.agents/skills/` (Codex, Gemini CLI and other Agent Skills clients), `~/.config/opencode/skills/`
(OpenCode). Check your client's docs for the exact path. Dependencies (Python 3.10+):
`python -m pip install -U "python-docx>=1.2" "reportlab>=4"` (the annotated Word copy needs python-docx 1.2+). PDF input also needs `python -m pip install pypdf` (optional).

## 🚀 Quick Start

Send a prompt like:

```text
Use ai-check-skills to generate an AI-rate report for C:\papers\main.docx.
```

For Chinese workflows, you can use:

```text
使用 ai-check-skills 帮我为 XXXX（文档路径）生成 AI率检测报告
```

The assistant will scan the DOCX, produce an explainable PDF/HTML report plus an annotated Word copy,
and only write a rewritten DOCX after you approve the replacement plan. Other prompts:

```text
Use ai-check-skills on C:\papers\thesis\main.tex (chapters are in the chapters folder).
Use ai-check-skills to check every paper in C:\papers\class-2026 and give me a summary table.
I revised the paper per the report: re-check C:\papers\main.v2.docx, judge only what changed and compare with last time.
Check C:\papers\main.docx and compare it with my own earlier papers in C:\papers\old: which of these are just my habits?
Let another AI judge it too, and compare the two.
The replies of the other AI are in C:\papers\second (it was Gemini). Make the report again with them.
Check only chapters 3 and 4.
```

## ✨ Highlights

- Reads `.docx`, `.md`, `.tex`, `.txt` and `.pdf` in document order (DOCX content controls included, tables
  skipped by default; Markdown code blocks/tables and LaTeX comments, floats, display math and the
  bibliography are skipped; PDFs need a text layer, running headers, footers and page numbers are removed
  and wrapped lines rejoined, scanned PDFs are refused). Works for Chinese and English papers,
  with the report in either language.
- Understands thesis and journal layouts: Word heading styles and outline levels, Markdown `#` levels,
  LaTeX `\chapter`/`\section`, and numbered headings (`第一章`, `一、`, `（一）`, `1.1`, `Chapter 3`) give each
  passage its chapter › section. Appendix, originality declaration, publications during study,
  acknowledgements, symbol lists and fund/author lines are left out, and the report says what was skipped.
  `--only-section`, `--exclude-section` and `--include-appendix` narrow or widen the check.
- Context notes for formulaic but legitimate wording (thesis roadmaps, procedures with parameters, symbol
  definitions, quotation-heavy passages, chapter summaries), so genre conventions are not mistaken for AI
  style. The English abstract of a Chinese thesis is judged on its own.
- **Comparison with the author's earlier writing** (`--own-writing`): give it papers, theses or reports the author wrote without
  AI, and every signal is compared then and now. A habit is not counted as a sign of AI; something clearly more frequent is
  marked for a closer look. Only counts of the old text are kept.
- **A second opinion by another AI** (`--second`): writes messages you can send to any other AI, reads the saved replies and adds a
  section that compares the two judgments. The AI rate stays the first one's. Agreement does not prove who wrote a text; it helps to
  decide what to look at first.
- **The HTML report as a work list**: filter the passages by risk, jump from the position strip to a passage, and tick what
  you have revised. The ticks stay in your own browser.
- Splits long academic text into reviewable chunks.
- Extracts explainable AI-writing signals such as template phrases, dense connectors, generic
  claims, and uniform sentence rhythm. New in v0.3: "不是…而是…" / "It's not just X, it's Y"
  reframing, "扮演…角色" and "provides new ideas" closers, repeated sentence openers, strong effect
  claims with no number in the sentence, and more English LLM vocabulary (foster, leverage, holistic…).
- Keeps mitigating evidence such as citations, metrics, method names, domain details, and
  quantitative results.
- Lets the active AI assistant judge `aigcValue`, verdict, reason, and signals in the visible
  conversation.
- Generates a polished AI-rate report as HTML and selectable-text PDF: a conclusion block (the AI rate, one sentence
  built from the numbers, the gap to your target if you gave one), a position strip of the whole paper, a per-chapter breakdown
  ranked by contribution (top subsections under each chapter), the most frequent writing patterns, and repeated sentences inside the same
  paper (an in-document check, not a plagiarism check).
- Applies user-confirmed replacements to a new DOCX without modifying the original document. Only the
  changed characters are rewritten, so bold text, superscript citations, equations, images and fields
  survive; `--track-changes` writes the edits as Word revisions you can accept or reject.
- Markdown/LaTeX/TXT rewrites go to a new file plus a `.diff`; `\cite{}`, `\ref{}`, `$x$`, links and
  footnotes must survive.
- Rejects rewrites that drop a citation marker such as `[4]`, a number such as `2.1`, or that markup.
- `compare` checks a revision against the original: signal counts, uniform-rhythm passages, citation
  marks and length, with warnings when a rewrite becomes more template-like or loses citations.
- DOCX reports come with an annotated Word copy: one comment per flagged passage, text unchanged.
- Multi-file LaTeX projects are scanned and rewritten as a whole; a folder of papers can be checked in
  one batch with a summary table.
- Long papers: `sheet` writes judging packs split at chapter boundaries, each with a results skeleton,
  so the work can span several sessions. `report` requires a result for every passage and names the
  missing ones, instead of reporting a rate that is too low.
- Re-check: a new version is compared with the previous scan; unchanged passages keep their earlier
  judgment and the report shows the rate before and after, per-chapter changes and how many flagged
  passages were resolved, remain or are new.
- Supports Codex, Claude Code, OpenCode, and similar agent runtimes that can run local scripts.

## 🧭 Independent pipeline

Checking DOCX, Markdown, LaTeX, TXT and PDF and writing the report need neither Word nor LibreOffice, and there is no
DOCX-to-PDF or screenshot rendering. Only the old formats `.doc`, `.wps`, `.rtf` and `.odt` are first converted to
`.docx` with the Word, WPS or LibreOffice on the computer.

- DOCX parsing and rewriting: `python-docx`
- PDF report generation: `reportlab`
- Deterministic signal extraction: bundled Python scripts

The scripts do not call AI models and do not produce a final AI probability by themselves. The AI
assistant remains responsible for judgment and rewriting so the user can see the reasoning.

## 🆕 New in v0.13

Another AI can judge the paper independently, and the report shows where the two agree and where they do not. The chunking and the rate
formula are unchanged. Without the option the JSON files, the PDF and the annotated Word copy are the same as in v0.12, and the HTML report only
gains the filter and the tick boxes.

- **How**: tell the assistant "let another AI judge it too, and compare". It writes `chat-01.txt`, `chat-02.txt`, …; each file is one
  message (about 9,000 English or 5,000 Chinese characters of text) with the rules, the passages and the form to fill in, without the first values and
  reasons. Send each file in a new chat to an AI from another vendor, save the whole replies as `reply-01.txt`, … in the same folder, and
  ask for the report again. The commands are `sheet scan.json --for-chat --out-dir second` and
  `report scan.json results.json --second second --out-dir report`.
- **No need to clean up the replies**: polite text around the JSON, code fences, several blocks, extra commas and curly or full-width
  quotes are read. A value that is not clear is not guessed; you are told which passages are missing. Part of the paper is enough, and the
  report says how much of the text the comparison covers.
- **What you get**: a section with both rates, the share of the text flagged both times, only once and neither time, both rates per section, and the
  passages that differ most with both reasons. The passages table and the Word comments give the second value too.
- **What it means**: agreement does not prove that a text was written by AI, nor that it was not; two models can share a bias. Revise first
  what both flag; when only one flags a passage, read it and decide. The same model twice only shows how stable it is, and the
  report says so.
- **Keep in mind**: sending the messages to a chat website hands the text to that company, so think first about unpublished or
  confidential papers. Batch mode does not have the option yet. We tested with hand-written and randomly damaged replies, not with
  the chat websites themselves; if a reply cannot be read, please open an issue.
- **The HTML report as a work list**: filter the passages by high, medium or low risk, or show only those flagged both times when there is a
  second judgment; click the position strip to jump to a passage; tick `Revised` and see how many are done, also after closing the page.
  The ticks stay in this browser, do not travel with the file and do not change the rate. No network access; the controls are not printed.

![Second opinion: two judgments compared](docs/assets/second-opinion-en.png)

The picture comes from [examples/load-forecast-en](examples/load-forecast-en) (a fictional paper). The second judge is another Claude model that
saw only the pack, not the first results. Both flag the same passages, which is easier here than in a real paper: the text puts stock
phrases next to concrete passages, and both models are Claude. Real papers may well show more differences.

## 🆕 New in v0.12

A paper can be compared with what its author wrote earlier, to reduce false alarms. The chunking and the rate formula are
unchanged, and without the option all output is the same as in v0.11.

- **How**: tell the assistant "compare it with my earlier papers" and name files or a folder, or run
  `scan paper.docx --own-writing old1.docx old2.pdf old-papers/`. Every format that can be checked works. Use texts you wrote
  yourself without AI; the tool cannot verify that.
- **What you get**: a report section with the signals that were already common before, those that are clearly more frequent now
  (with the share of passages), and the sentence length then and now. The assistant sees the same for every passage: a habit
  is no evidence of AI, and a change only calls for a closer look. Another topic, a co-author or a language editor can cause
  it, so it proves nothing.
- **How much old text**: at least 15,000 characters in English (without spaces, about 3,000 words) or 8,000 in Chinese. With less,
  most signals cannot be called a habit or not, and the tool says so instead of comparing. Only text in the same language counts.
  Two or three papers are better than one.
- **What is kept out**: drafts and copies of the paper itself and duplicates are left out and named; an old thesis that contains the paper
  only loses the common passages; unreadable files are listed. The old text is not written to the scan or the report, only counts and file names.
- **How well it works**: tested on open-access texts from before 2021. English, 30 authors and 131 papers: in a later paper by
  the same author 70% of the signals are recognised as habits and 4% are marked as clearly more frequent; against another
  author's papers it is 57% and 23%. Two thirds of these signals are the even sentence rhythm; without it the figures are 33%
  and 6% against 22% and 23%, so most single phrases stay undecided. So it reduces false alarms but cannot tell who wrote a text. The Chinese test had only 22
  authors with little text (50% and 0%; another author 21% and 12%), so it is less certain.
- A paper that was already checked can be compared later: scan again with the old files and `--previous`, and only the affected
  passages are judged again. Batch mode does not have the option yet.
- Also fixed: a PDF with a line that starts or ends with a superscript digit (`¹`) stopped the scan with an error.

<details>
<summary><b>New in v0.11</b></summary>

Reports in English. Judging and the rate formula are unchanged, and so is the content of Chinese reports.

- **HTML, PDF, the annotated Word copy and the batch summary** have an English version: titles, notes, signal names, the
  section breakdown and the revision order. An English paper no longer gets a Chinese report.
- **The language follows the assistant's reasons**, so a report never mixes two. Talk to it in English and the report is in
  English.
- **Or choose it**: ask for "an English report", or pass `--lang en` or `--lang zh`. This switches the report's own texts;
  reasons that are already written are not translated, so ask the assistant to rewrite them.
- A re-check compares two reports even when their languages differ.
- English text wraps between words, quotes are not cut inside a word, and in the PDF the risk tag is centred over the value.
- New example [examples/load-forecast-en](examples/load-forecast-en), which produced the screenshot above. The tests now run
  on Windows, macOS and Linux.

</details>

<details>
<summary><b>New in v0.10</b></summary>

Papers in old formats can be checked directly. Judging and the rate formula are unchanged, and `.docx` and the other
formats are read exactly as before.

- **`.doc`, `.wps`, `.rtf`, `.odt`**: Windows tries Microsoft Word, WPS and LibreOffice in that order; macOS and Linux use
  LibreOffice, and macOS can fall back to its own `textutil`. When none is installed, the message asks for a `.docx`.
- **The original stays untouched**: a copy is converted, with macros disabled, to `paper.converted.docx` next to the scan
  result. The annotated Word copy and confirmed revisions work on that file, and the report header names the original and
  the program that converted it.
- **Format by content**: `.doc` files that are really RTF or HTML and renamed `.docx` files work. Damaged files and files
  encrypted by a company's file protection are refused with the reason instead of being checked as garbage characters.
- **Batch**: old files in the folder are checked too; when a `.docx` with the same name is there, only that one is.
- `textutil` drops heading styles and tables, so the report warns that chapter figures may be wrong and suggests saving
  the paper as `.docx` in Word, WPS or Pages.
- Tested with real files on Word 2010, current Word, LibreOffice and `textutil`. The WPS conversion is written but has not
  been tried on a computer with WPS yet; please open an issue if it fails.

</details>

<details>
<summary><b>New in v0.9</b></summary>

A redesigned report; judging and the rate formula are unchanged.

- **The conclusion first**: one big AI-rate number and one sentence built by the script from the numbers ("16 flagged
  passages, 9 high and 7 medium risk; chapter 1 contributes most"), with the suspicious rate, the human-writing rate and
  the character counts next to it and a line on how the two rates are computed. The number stays black unless
  `--target` is given; then it turns green or red.
- **Position strip**: drawn from every judged chunk, not only the flagged ones, so positions are true. Height and colour
  both carry the risk, so it still reads in black-and-white print; with partial results unjudged chunks are dashed boxes.
- Chapter rates are bars; each passage has a risk edge and tag, and keeps `AIGC值：0.xxx` verbatim.
- **PDF matches HTML**: section titles never sit alone at the bottom of a page; a passage splits inside only when it
  is taller than a page; an empty author no longer prints "unknown".
- New example [examples/insulator-demo](examples/insulator-demo), which produced the README screenshot.

</details>

<details>
<summary><b>New in v0.8</b></summary>

This release fixes reading, not judging. On 20 open-access papers, each scanned as LaTeX and as PDF, the old version read
7 of 40 wrongly; all 7 are right now. The chunks of 64 local documents that already worked are unchanged.

- **LaTeX text no longer disappears**: the line break `\\[4pt]` was taken for the start of a formula and the text after it
  was dropped, sections included (one paper went from 19,261 to 34,015 characters). `\section{Method}\label{sec:m}` no
  longer adds the label to the title; the sentence after `\paragraph{Setup.}` and the words after `\end{equation}` stay.
  When a figure or table has no `\end`, reading resumes at the next `\section`, with a warning.
- **References stay out of the rate**: "8 References", "VI. REFERENCES", "七、参考文献" and "5 Acknowledgements" are recognised in
  PDF, TXT and unstyled Word files (one PDF had 36,000 characters of references judged as body text). Numbered items
  after the references no longer open a new chapter, and theses with a reference list per chapter are read to the end.
- **LaTeX appendix**: the text after `\appendix` or the bibliography command used to vanish. It is now listed as skipped,
  and `--include-appendix` judges it. Use that option for a thesis with one `\printbibliography` per chapter.
- **Smaller fixes**: report titles without `\vspace` and similar commands; a warning when a file has no text to judge
  (for example, when it is all pictures or text boxes).
- The rate of a paper that had one of these problems will differ from the old version. With `--previous`, unchanged
  passages keep their earlier judgment and only the recovered ones need a new one.

</details>

<details>
<summary><b>New in v0.7</b></summary>

- **Chapters in unstyled text**: numbered headings in Word files without heading styles, TXT and PDF count only when
  they continue the numbering. "1.2 人工智能发展现状", "2.3 类别不平衡问题" and "第 1 章 绪论" (with spaces) are found;
  table rows ("4 STFT … 90.82 0.9073"), "0 dB" and a "1. 数据采集" list item are not chapters. "2.1 …" with no
  chapter-2 heading gives "第 2 章（未识别到章标题）"; a keywords line ends the abstract; dot-leader contents lines
  and table rows are skipped; Traditional Chinese chapter names (緒論, 結論, 討論, 實驗) get their section roles.
- **Cleaner PDF text**: margin line numbers in submission manuscripts ("Abstract5", "underwa-461 ter") are removed;
  running headers that alternate between pages (thesis title left, chapter right) no longer land mid-sentence;
  "1. Introduction" / "2.1. Constant Q Transform" are split out as headings; justified "特 征 做 自 适 应" is closed
  up; titles are no longer "Microsoft Word - …" or a date. On an 85-page master's thesis the chapters went from
  "ABSTRACT plus two table rows" to all six, with 53 contents lines skipped; a line-numbered manuscript lost 536
  line numbers and all 8 sections were found.
- **The words behind a signal**: every signal keeps the text that triggered it (at most 36 characters). Judging
  packs list "命中片段", the report's frequent-patterns table gains an "原文示例" column, and each flagged passage and
  Word comment ends with "命中：「…」". The rate does not change.
- **Structure warnings**: scans carry `structureWarnings` (no headings, inferred chapters, an abstract that is too
  long, one chapter holding almost everything, PDF line numbers removed), shown by the CLI and in the report. Batch
  scans list `.doc`, `.wps` and `.rtf` files with "save as .docx" instead of leaving them out silently.

</details>

<details>
<summary><b>New in v0.6</b></summary>

- **Generation residue**: the report opens with "生成痕迹残留（提交前请处理）": chatbot reply phrases
  ("以下是为您润色后的…", "Here is the revised version", "I hope this helps"), citation markers pasted from an
  assistant (`oaicite`, `contentReference[…]`, `turn0search3`, `【4†source】`, `utm_source=chatgpt.com`),
  unfilled placeholders (【此处插入…】, `[insert citation]`, `[citation needed]`) and Markdown left in Word/PDF
  text. Quoted text and anonymised names such as "XX大学" are ignored. Residue never changes the rate, but it
  should go before submission whatever the rate is.
- **Target rate and revision order**: `report … --target 20` (optionally `--chapter-target 30`) adds the gap to
  the target, the chapters over it, and the passages to revise first (largest contribution first) with the
  estimated overall rate after each. Batch mode: `ai_batch.py report <dir> --target 20` adds a "达标" (meets
  target) column. An estimate on this tool's reference values only.
- **Signals for newer models**: rhetorical Q&A ("Why…? The answer is…"), colon reveals ("The key insight is
  simple:"), significance tails (", highlighting the need for…"), "does not merely X; it Y", evaluative openers
  (Crucially / Importantly …), Chinese 底层逻辑/归根结底 buzzwords, and long methods/results/discussion passages
  with no number, citation, method name or formula. Up to 12 signals per passage (was 8). English sentences
  no longer break at `Fig.`, `et al.`, `e.g.`, `No.`.
- **Judgment checks**: `report` flags high values with no reason or too few signals, high values despite strong
  evidence, verdicts that contradict values, and near-identical values everywhere, so the assistant re-judges
  before showing the report. A results file may carry `"judge": "<model>"`; the report shows it and a re-check
  notes when the two runs were judged by different models.

</details>

<details>
<summary><b>New in v0.5</b></summary>


- **Re-check a revision**: `scan new.docx --previous scan1.json --previous-results results1.json` carries the
  earlier judgment over for every unchanged passage, so only edited passages are judged again.
  `report … --previous <first summary.json>` adds a comparison block: overall and per-chapter rate before
  and after, and flagged passages resolved / remaining / new.
- **Thesis and journal structure**: chapter › section levels from Word outline levels, Markdown `#` levels,
  LaTeX `\chapter` and numbered headings (`第一章`, `一、`, `（一）`, `1.1`, `Chapter 3`). Back matter
  (appendix, declarations, publications, acknowledgements, symbol lists) and fund/author/classification lines
  are skipped and listed in the report. The breakdown is per chapter with its top subsections.
  New options: `--only-section`, `--exclude-section`, `--include-appendix`.
- **No silent gaps**: `report` refuses results that miss passages and lists them; `--allow-partial` reports
  over the judged text only, with a banner. `sheet` writes chapter-sized judging packs; `report` accepts
  several results files or a folder. In batch mode an unfinished paper is marked `partial`.
- **Context notes**: thesis roadmaps, procedures, symbol definitions, quotations and chapter summaries are
  marked so their formulaic wording is not counted as AI style. English abstracts are their own passages.
- **PDF input** (report only): reads the text layer with pypdf, removes running headers, footers and page
  numbers, rejoins wrapped lines; scanned PDFs are refused. Rewrites still need the Word/LaTeX source.

</details>

<details>
<summary><b>New in v0.4</b></summary>


- **Multi-file LaTeX theses**: pass `main.tex` and `\input`, `\include`, `\subfile` and `\import` are
  followed in reading order; missing chapter files are listed. Rewrites take `--out-dir`: sentences are
  found in whichever chapter file holds them, the project's `.tex` files are written to a new folder,
  and every edit lands in one `ai-check-changes.diff` that `git apply` accepts.
- **Annotated Word copy**: a DOCX report also writes `<name>.AI-check-comments.docx`, where every
  flagged passage carries a Word comment with the reference value, reason and signals. The text itself
  is unchanged, so you can work through the report inside Word.
- **Batch mode**: `ai_batch.py scan <folder>` scans every paper in a folder (skipping Word lock files,
  AI-check outputs and chapter `.tex` files that a main file includes); after the assistant judges
  them, `ai_batch.py report` writes each report plus one summary table (`batch-summary.html` / `.csv`
  for Excel / `.json`), sorted by reference AI rate.

</details>

Full history: [CHANGELOG.md](CHANGELOG.md).

## ⚠️ Safety notes

- The report is for reference only.
- Do not claim that it is equivalent to CNKI, VIP, Wanfang, Turnitin, or another closed detector.
  Those platforms often disagree with each other; your school decides which one and which threshold apply.
- It does not guarantee passing any detector and should not be used to evade one. Do not add typos,
  slang or random rewording to look "human".
- Preserve facts, terminology, formulas, numbers, citation markers, and conclusion direction during
  rewriting.
- If the source lacks evidence, do not invent experiments, data, cases, or citations.

## ⭐ Star History

<a href="https://star-history.com/#HoneyMeta/ai-check-skills&Date">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://api.star-history.com/svg?repos=HoneyMeta/ai-check-skills&type=Date&theme=dark" />
    <img alt="Star History Chart" src="https://api.star-history.com/svg?repos=HoneyMeta/ai-check-skills&type=Date" width="600" />
  </picture>
</a>

## 📄 License

MIT
