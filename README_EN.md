<div align="center">

<img src="docs/assets/banner-en.gif" alt="AI-check Skills: AI-writing self-check reports for papers" width="100%" />

<h3>AI-writing self-check reports for papers, with reasons you can see</h3>

<p>An open-source skill for Claude Code, Codex, OpenCode and other AI assistants: it reads Word, LaTeX or Markdown,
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
> **New in v0.4**: multi-file LaTeX theses (just pass `main.tex`), an annotated Word copy (one comment per flagged
> passage, text untouched), and batch mode for a whole folder with a summary table. [Read more →](#-new-in-v04)

AI-check Skills is an open-source agent skill (Codex, Claude Code, OpenCode, …) for AI-writing
self-check reports, AI-writing style reduction, and cleanup of repeated sentences in academic papers.
It reads Word/DOCX, Markdown, LaTeX or TXT, generates a polished, selectable-text PDF/HTML report, and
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

![AI-check report preview](docs/assets/ai-check-report-preview.png?v=20260628)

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
`python -m pip install -U "python-docx>=1.2" "reportlab>=4"` (the annotated Word copy needs python-docx 1.2+).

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
```

## ✨ Highlights

- Reads `.docx`, `.md`, `.tex` and `.txt` in document order (DOCX content controls included, tables
  skipped by default; Markdown code blocks/tables and LaTeX comments, floats, display math and the
  bibliography are skipped). Word heading styles, Markdown `#` headings and LaTeX `\section{}` become
  section titles, and acknowledgements are excluded. Works for Chinese and English papers.
- Splits long academic text into reviewable chunks.
- Extracts explainable AI-writing signals such as template phrases, dense connectors, generic
  claims, and uniform sentence rhythm. New in v0.3: "不是…而是…" / "It's not just X, it's Y"
  reframing, "扮演…角色" and "provides new ideas" closers, repeated sentence openers, strong effect
  claims with no number in the sentence, and more English LLM vocabulary (foster, leverage, holistic…).
- Keeps mitigating evidence such as citations, metrics, method names, domain details, and
  quantitative results.
- Lets the active AI assistant judge `aigcValue`, verdict, reason, and signals in the visible
  conversation.
- Generates a polished AI-rate report as HTML and selectable-text PDF, with a per-section breakdown
  ranked by contribution, the most frequent writing patterns, and repeated sentences inside the same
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
- Supports Codex, Claude Code, OpenCode, and similar agent runtimes that can run local scripts.

## 🧭 Independent pipeline

AI-check Skills does not require LibreOffice, `soffice`, Microsoft Word automation, DOCX-to-PDF
rendering, or screenshot rendering.

- DOCX parsing and rewriting: `python-docx`
- PDF report generation: `reportlab`
- Deterministic signal extraction: bundled Python scripts

The scripts do not call AI models and do not produce a final AI probability by themselves. The AI
assistant remains responsible for judgment and rewriting so the user can see the reasoning.

## 🆕 New in v0.4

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
