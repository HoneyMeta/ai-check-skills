<div align="center">

<img src="docs/assets/banner-zh.gif" alt="AI-check Skills：论文 AI 率自查报告 · 降 AI 写作痕迹" width="100%" />

<h3>论文 AI 率自查报告 · 降 AI 写作痕迹 · 前后重复表述清理</h3>

<p>给 Claude Code、Codex、OpenCode 等 AI 助手用的开源 Skill：读 Word / LaTeX / Markdown / PDF 论文，<br/>
逐段给出<b>看得见依据</b>的 AI 写作风险，生成 PDF / HTML 报告，你确认后才改写到新文件。</p>

[![Stars](https://img.shields.io/github/stars/HoneyMeta/ai-check-skills?style=flat-square&logo=github&color=yellow)](https://github.com/HoneyMeta/ai-check-skills/stargazers)
[![Release](https://img.shields.io/github/v/release/HoneyMeta/ai-check-skills?style=flat-square&color=blue)](https://github.com/HoneyMeta/ai-check-skills/releases)
[![Python](https://img.shields.io/badge/python-3.10%2B-3776AB?style=flat-square&logo=python&logoColor=white)](requirements.txt)
[![Agent Skill](https://img.shields.io/badge/Agent%20Skill-Claude%20Code%20%7C%20Codex%20%7C%20OpenCode-7C5CFF?style=flat-square)](ai-check/SKILL.md)
[![License](https://img.shields.io/github/license/HoneyMeta/ai-check-skills?style=flat-square)](LICENSE)
[![Last commit](https://img.shields.io/github/last-commit/HoneyMeta/ai-check-skills?style=flat-square)](https://github.com/HoneyMeta/ai-check-skills/commits)

**中文** · [English](README_EN.md) · [Gitee 镜像](https://gitee.com/honeymeta/ai-check-skills)

[快速开始](#-快速开始) · [报告示例](#-报告示例) · [功能亮点](#-功能亮点) · [工作流程](#-工作流程) · [示例提示词](#-示例提示词) · [注意事项](#️-注意事项)

</div>

> [!TIP]
> **v0.13 更新**：可以让另一个 AI 也判一遍，和第一次对比了。两次都标出的段落先改，只有一次标出的自己读一遍再决定。
> HTML 报告里也能按风险筛选、给改过的段落打勾。[看详情 →](#-最近更新)

AI-check Skills 是一个面向 Codex、Claude Code、OpenCode 等 AI 编程助手的开源 Skill，用于
Word（DOCX、DOC）、WPS、Markdown、LaTeX、PDF 论文的 AI 率自查报告、降低 AI 写作痕迹、前后重复表述清理与确认后改写。
它是写作质量自查工具：帮你找到模板化、空泛、缺数据的句子并改具体，不承诺"通过"任何检测平台。

> 该功能是 [EasyIdea 科研工作台](https://honeymeta.com/easyidea) 的一小部分。如果你需要完整
> 的论文写作、DOCX 工作台、报告导入、标注修改、批量审阅和一键采纳/放弃能力，欢迎下载使用：
> https://honeymeta.com/easyidea

<p align="center">
  <img src="docs/assets/architecture-zh.webp" alt="AI-check Skills 工作流程：读取论文 → 脚本提取信号 → AI 助手逐段判断 → 生成报告 → 确认后改写" width="100%" />
</p>

## 📸 报告示例

![AI-check report preview](docs/assets/ai-check-report-preview.png?v=20261227)

截图来自 [examples/insulator-demo](examples/insulator-demo)（虚构论文），可以自己生成一遍。英文报告长这样：[预览](docs/assets/ai-check-report-preview-en.png)，
示例在 [examples/load-forecast-en](examples/load-forecast-en)。

## 📦 安装

在 Claude Code、Codex、OpenCode、Cursor、GitHub Copilot 等 AI 编程助手中直接发送：

```text
帮我安装 https://github.com/HoneyMeta/ai-check-skills
```

国内连 GitHub 不稳定时，发 Gitee 镜像地址也一样（内容与 GitHub 同步）：

```text
帮我安装 https://gitee.com/honeymeta/ai-check-skills
```

安装完成后，重启客户端让新安装的 skill 生效。
也可以手动用通用的 skills 安装器：`npx skills add HoneyMeta/ai-check-skills`，或把 `ai-check/` 文件夹
复制到所用客户端的 skills 目录，例如 `~/.claude/skills/`（Claude Code）、`~/.agents/skills/` 或项目内
`.agents/skills/`（Codex、Gemini CLI 等支持 Agent Skills 标准的客户端）、`~/.config/opencode/skills/`（OpenCode）。
各客户端的目录以其官方文档为准。

依赖（Python 3.10+，缺少时 AI 会按 SKILL.md 自动安装）：

```bash
python -m pip install -U "python-docx>=1.2" "reportlab>=4"
```

批注版 Word 需要 python-docx 1.2 及以上。检测 PDF 还需要 `python -m pip install pypdf`（可选）。

## 🚀 快速开始

在 AI 编程助手中发送：

```text
使用 ai-check-skills 帮我为 XXXX（文档路径）生成 AI率检测报告
```

例如：

```text
使用 ai-check-skills 帮我为 F:\papers\main.docx 生成 AI率检测报告
使用 ai-check-skills 帮我检查 F:\papers\thesis\main.tex 的 AI 写作痕迹
使用 ai-check-skills 帮我检查 F:\papers\投稿版.pdf 的 AI 写作痕迹
```

AI 助手会读取文档，生成可解释的片段信号，并输出：

- 可选择文本的 PDF 报告
- HTML 报告
- summary JSON
- （DOCX）批注版 Word：`<文件名>.AI-check-comments.docx`

如果需要继续降 AI 率，可以在报告生成后让 AI 助手先列出改写方案；用户确认后再写入新的 DOCX。
原始 DOCX 不会被原地修改。

## ✨ 功能亮点

- 支持 `.docx`、`.md`、`.tex`、`.txt`、`.pdf`：按文档顺序读取摘要、正文、结论（DOCX 含内容控件里的段落，
  表格默认跳过；Markdown 跳过代码块和表格；LaTeX 跳过注释、图表环境、公式环境和参考文献；
  PDF 只支持有文字层的，会去掉页眉页脚和页码、接回断行，扫描件不做 OCR）。
- 认得学位论文和期刊论文的结构：Word 标题样式和大纲级别、Markdown `#` 层级、LaTeX `\chapter`/`\section`、
  `第一章`/`一、`/`（一）`/`1.1`/`Chapter 3` 编号标题都能分出“章 › 节”；附录、原创性声明与授权书、
  在学期间成果、致谢、符号表、基金项目/作者简介/分类号等不计入检测，报告里写明跳过了什么、多少字。
  可用 `--only-section` / `--exclude-section` 只查或不查某几章，`--include-appendix` 把附录也算进去（LaTeX 同样支持）。
- **和作者以往文章对比**（`--own-writing`）：把作者以前没用 AI 写的论文、学位论文或报告一起给它，逐个信号比较以往和本文的频率。
  以往就常用的写法不算 AI 痕迹，明显变多的提醒细看。旧文只统计次数，不会写进报告。
- **让另一个 AI 也判一遍**（`--second`）：生成可以直接发给其他 AI 的判断包，把回复存下来，报告里多一节两次判断的对比。
  AI 率仍按第一次算。两次一致不能证明文字是谁写的，只能帮你决定先看哪几段。
- **HTML 报告可以边看边改**：按风险筛选段落，点位置条跳到原文，改完一段勾一段，进度存在自己的浏览器里。
- 英文摘要单独成段、按英文信号判断；论文结构说明、实验步骤、符号说明、大段引文、本章小结
  这类“格式要求就该这么写”的段落会带上上下文提示，不会因为套路化被误判。
- 支持中文与英文论文，报告可以是中文或英文。
- 自动切分长文本，生成适合 AI 助手逐段判断的 chunk。
- 提取可解释的 AI 写作风险信号，例如模板化表达、连接词密集、泛化套话、句式节奏过于均匀，
  以及近年大模型常见的"赋能/助力/至关重要"、破折号堆叠、英文 delve / pivotal / underscore 等用语。
- v0.3 新增信号："不是……而是……"反转句、"扮演着……角色"、"为……提供了新的思路"式收尾、
  同一开头词反复出现（句首重复，如"本文……本文……本文……"）、"显著提升"但整句没有数据
  （效果表述缺少数据）；英文 "It's not just X, it's Y"、"In the realm of"、"serves as a testament"、
  foster / leverage / holistic 等。每个信号都只是证据，不直接等于分数。
- 同时记录缓和信号，例如引用编号、实验指标、模型/方法名、领域方法细节和定量结果支撑。
- 由当前 AI 助手在可见对话中判断 `aigcValue`、verdict、reason 和 signals，脚本本身不黑箱打分。
- 生成美观、可选择文本的 AI 率检测 PDF/HTML 报告，包含：
  - **结论区**：AI 率大数字、一句话结论（由脚本按数字生成）、疑似 AI 率 / 人写作率 / 字数，给了目标时显示还差多少；
  - **全文位置条**：从左到右是全文，每块是一个片段，宽度按字数，越高越红越可疑，下面标出各章起点；
  - **章节分布**：每章的字数、疑似字数和 AI 率，按对全文的贡献排序，章下列出贡献最大的小节，先改哪章一目了然；
  - **高频写作模式**：全文最常出现的风险信号及示例片段，便于一次性改掉写作习惯；
  - **前后重复表述**：同一篇论文里几乎相同的句子（如摘要原样搬进结论、各章小结重复绪论）。
    这只是同文自比，不是知网/维普查重结果。
- 在用户确认后，将改写方案写入新的 DOCX，不会原地修改原文档；只改动有变化的字符，
  原段落的加粗、上标引用、公式、图片、域代码都会保留。
- 可选以 **Word 修订（Track Changes）** 形式写入，在 Word 里逐条接受/拒绝。
- DOCX 报告附带**批注版 Word**：每个疑似片段一条批注，写明参考值、原因和信号，正文不变。
- 多文件 LaTeX 论文（`\input` / `\include` / `\subfile` / `\import`）整体检测、跨文件改写。
- 批量模式：一个文件夹的论文一次检测，输出汇总表（HTML / Excel 可读的 CSV / JSON）。
- 长论文分包判断（`sheet`）：按章切成若干判断包，每包配一个待填的结果文件，可以分几次对话做完；
  `report` 要求每一段都有判断，漏判会直接提示缺哪几段，而不是悄悄把 AI 率算低。
- 改完再查：新版本和上次的扫描比对，没改的段落沿用上次判断，只判断改过的；报告给出前后 AI 率、
  各章变化和“已消除 / 仍在 / 新出现”的片段数。
- Markdown/LaTeX/TXT 改写写入新文件，同时生成 `.diff` 供审阅；LaTeX 的 `\cite{}`、`\ref{}`、`$x$`，
  Markdown 的链接、脚注、行内代码必须原样保留。
- 改写校验：丢失引用编号（如 `[4]`）、数字（如 `2.1`）或上述标记的替换会被拒绝。
- 改写后自查（`compare`）：对比改写前后的信号数量、句式均匀片段、引用标记数和字数；
  如果改写把文字改得更"顺"更模板化、丢了引用或删了大段内容，会给出警告。
- 支持 Codex、Claude Code、OpenCode，以及其他能运行本地脚本的 agent runtime。

## 🧭 工作流程

脚本只做确定性的信号提取，不调用模型、不给最终概率；逐段判断由你正在用的 AI 助手在对话里完成，依据你都看得到（流程图见页首）。

### 独立 DOCX/PDF 管线

检测 DOCX、Markdown、LaTeX、TXT、PDF 和生成报告都不需要 Word、LibreOffice，也不做 DOCX 转 PDF 或截图渲染。
只有 `.doc`、`.wps`、`.rtf`、`.odt` 这些旧格式，要用电脑上已装的 Word、WPS 或 LibreOffice 先转成 `.docx`。

- DOCX 解析和写回：`python-docx`
- PDF 报告生成：`reportlab`
- 确定性信号提取：仓库内置 Python 脚本

脚本不会调用 AI 模型，也不会自行输出最终 AI 概率。AI 助手负责逐段判断与改写，用户可以看到判断依据。

## 💬 示例提示词

- `使用 ai-check-skills 帮我为 F:\papers\main.docx 生成 AI率检测报告`
- `根据 AI-check 报告，先给我看需要修改的片段和改写方案，确认后再写出新的 Word。`
- `确认后用修订模式写入新的 Word，我要在 Word 里逐条接受。`
- `只检测，不改 Word。`
- `检查 F:\papers\paper_en.docx，给我英文报告，要发给合作者看。`
- `检查 F:\papers\main.docx，和我以前自己写的论文对比一下，在 F:\papers\旧论文 文件夹里，看看哪些是我的写作习惯。`
- `让另一个 AI 也判一遍，对比一下。`
- `另一个 AI 的回复存在 F:\papers\第二意见 文件夹里了，是 DeepSeek 判的，重新出一份报告。`
- `使用 ai-check-skills 检查 F:\papers\thesis\main.tex，各章在 chapters 文件夹里。`
- `使用 ai-check-skills 批量检查 F:\papers\2026届 文件夹里的所有论文，给我一张汇总表。`
- `把批注版 Word 发给我，我在 Word 里对着批注改。`
- `把改写后的 main.revised.docx 和原文对比一下，看看改写有没有引入新的套话或丢引用。`
- `报告里的前后重复表述，帮我看看哪一处该保留、哪一处该改写。`
- `我按报告改完了，帮我再查一遍 F:\papers\main.v2.docx，只看改过的地方，和上次比一比。`
- `这篇博士论文很长，分几次判断也行，但每一段都要判断到。`
- `只检测第三章和第四章。`
- `学校要求 AI 率 20% 以下，帮我看看差多少、先改哪几段。`

## 🆕 最近更新

**v0.13**

可以让另一个 AI 独立判一遍，看两次在哪里一致、在哪里不同。分段和 AI 率算法没变；不用这个功能时，JSON、PDF、批注版 Word 都与 v0.12 一样，
HTML 只多了筛选和打勾。

- **怎么用**：对 AI 说“让另一个 AI 也判一遍，对比一下”。它会生成 `chat-01.txt`、`chat-02.txt`……每个文件就是一条消息（中文约 5000 字，英文约 9000 个字符），
  里面有判断规则、段落和要填的格式，没有第一次的分数和理由。每个文件新开一个对话发给另一家的 AI，把整条回复存成 `reply-01.txt`……放回同一个文件夹，再让它重新出报告。
  命令是 `sheet scan.json --for-chat --out-dir 第二意见` 和 `report scan.json results.json --second 第二意见 --out-dir 报告`。
- **回复不用整理**：前后有客套话、代码框、分成几段、多了逗号、用了中文引号都能读。看不清的值不会猜，会告诉你缺哪几段。只判了一部分也能对比，报告会写明覆盖了多少正文。
- **看什么**：报告多一节“第二意见：两次判断对比”，有两次的 AI 率、多少正文两次都标出、只有一次标出或都没标出、各章对比，以及差别较大的段落和两边的理由。
  原文表和 Word 批注里也写上第二次的值。
- **怎么理解**：两次一致不能证明文字是 AI 写的，也不能证明是人写的，两个模型可能有相同的偏差。两次都标出的先改；只有一次标出的，作者自己读一遍再决定。
  同一个模型判两次只能看它稳不稳定，不算第二意见，报告会写明。
- **注意**：把判断包发给网页上的 AI，就是把论文内容交给那家公司，未发表或涉密的论文请先想清楚。批量检测暂不支持。各家聊天网站还没有逐个实测，
  我们用手写的和随机弄乱的回复测过，遇到读不出的回复请提 issue。
- **HTML 报告可以边看边改**：段落表上方可以按高、中、低风险筛选，有第二意见时还能只看两次都标出的；点位置条直接跳到那一段；改完一段勾“已改”，
  上面显示改了几段，关掉再打开还在。勾选只存在这个浏览器里，不会随文件带走，也不改变 AI 率。不联网；打印时不显示这些按钮。

![第二意见：两次判断对比](docs/assets/second-opinion.png)

上图来自 [examples/insulator-demo](examples/insulator-demo)（虚构论文），第二次由另一个 Claude 模型判断，只给它看了判断包，没有看到第一次的结果。
这个例子里两次标出的段落完全相同，因为论文里的套话段和有数据的段落分得很开，两个模型又都是 Claude。真实论文里的分歧可能会更多。

**v0.12**

可以和作者自己以前写的文章对比，减少误判。分段和 AI 率算法没变；不用这个功能时，输出和 v0.11 完全一样。

- **怎么用**：对 AI 说“和我以前写的论文对比一下”并给出文件或文件夹，或者 `scan 论文.docx --own-writing 旧论文1.docx 旧论文2.pdf 旧论文文件夹`。
  能检测的格式都能用。请给本人写的、没用过 AI 的文章，工具没法核实这一点。
- **看什么**：报告多一节“与作者以往文章对比”，列出以往就常用的写法、这篇明显变多的写法（各占多少段落），以及以往和现在的平均句长。
  AI 判断每一段时也能看到这些：以往就常用的不算 AI 痕迹；明显变多的只是要细看，换了题材、合作者或请人润色也会这样，不能证明用了 AI。
- **要多少旧文**：中文至少 8000 字，英文至少 15000 个字符（不算空格，约 3000 词）。再少，大多数信号看不出是不是习惯，工具会直接说明，不硬比。
  只和同一种语言的旧文比。两三篇比一篇可靠。
- **不会混进来的**：这篇论文自己的草稿或副本、重复的旧文会被排除并说明；旧的学位论文里如果包含这篇论文，只去掉相同的段落；读不出来的文件会列出来。旧文的内容不会写进扫描结果或报告，只有次数和文件名。
- **准不准**：用 2021 年以前的公开文章测过。英文 30 位作者、131 篇：同一位作者后来的论文里，70% 的信号被认作习惯，4% 被标成“明显变多”，
  其余不下结论；换成别人的旧文，是 57% 和 23%。这些信号有三分之二是“句式节奏过于均匀”，不算它，同一位作者是 33% 和 6%，
  别人的旧文是 22% 和 23%，单个用词多半判断不了。所以它能减少误判，但分不出文章是谁写的。中文只有 22 位作者、文字也少（50% 和 0%，换成别人是 21% 和 12%），
  结论没有英文可靠。
- 已经检测过的论文也能补做：加上旧文和 `--previous` 再扫一遍，只重新判断受影响的段落。批量检测暂不支持。
- 顺带修复：PDF 里有的行以上标数字（如 `¹`）开头或结尾时，扫描会报错退出，现在正常。

<details>
<summary><b>v0.11</b></summary>

英文论文可以出英文报告了。判断标准和 AI 率算法没变，中文报告的内容也没变。

- **HTML、PDF、批注版 Word、批量汇总表都有英文版**：标题、说明、信号名称、章节分布、修改清单全部是英文，不再是英文论文配中文报告。
- **自动选语言**：AI 用什么语言写判断理由，报告就用什么语言，不会中英混排。用中文交流、查英文论文，报告还是中文。
- **也可以指定**：对 AI 说“给我英文报告”，或加 `--lang en` / `--lang zh`。这只切换报告自己的文字；已经写好的判断理由不会被翻译，需要让 AI 重写一遍。
- 改完再查时，前后两次报告语言不同也能对比。
- 英文文字按单词换行；PDF 里“高风险 / 中风险 / 低风险”标签和数值居中对齐，小节标题不会单独落在页底。
- 新增英文示例 [examples/load-forecast-en](examples/load-forecast-en)；测试在 Windows、macOS、Linux 上自动运行。

</details>

<details>
<summary><b>v0.10</b></summary>

旧格式的论文可以直接检测了。判断标准和 AI 率算法没变，`.docx` 等原来就支持的格式读法也没变。

- **支持 `.doc`、`.wps`、`.rtf`、`.odt`**：Windows 上依次尝试 Microsoft Word、WPS、LibreOffice，macOS / Linux 上用 LibreOffice，
  macOS 还可以用系统自带的 `textutil`。一个失败就换下一个，都没有时会提示另存为 `.docx`。
- **不动原文件**：先复制一份再转换（禁用宏），得到 `论文.converted.docx`，放在扫描结果旁边。批注版 Word 和确认后的改写都基于这份副本，
  报告开头会写明原稿是哪个文件、用什么转换的。
- **按内容认格式**：后缀是 `.doc`、其实是 RTF 或网页的文件，以及改了后缀的 `.docx`，都能读。损坏的文件和被公司加密软件加密的文件会直接说明原因，不会当成乱码去检测。
- **批量检测**：文件夹里的旧格式文件一起检测；同名的 `.docx` 已经在时只检测 `.docx`，不会重复算。
- `textutil` 不保留标题样式和表格，用它转换时报告里会提示章节分布可能不准，建议用 Word、WPS 或 Pages 另存为 `.docx`。
- 在 Word 2010、新版 Word、LibreOffice 和 `textutil` 上用真实文件测过；WPS 的转换写好了，但还没在装了 WPS 的电脑上实测，有问题请提 issue。

</details>

<details>
<summary><b>v0.9</b></summary>

报告重新设计，判断标准和 AI 率算法都没变。

- **一眼看结论**：开头是 AI 率大数字和一句话结论，例如“共标出 16 个疑似片段（高风险 9 个、中风险 7 个），第1章 绪论贡献最多”；
  疑似 AI 率、人写作率、字数排在旁边，并写明两个比例怎么算。大数字默认是黑色，用 `--target` 给了目标时按是否达标变红或变绿。
- **全文位置条**：按全部正文画，不只画被标出的片段，所以位置是真的；高度和颜色都表示风险，黑白打印也看得出。部分判断时，未判断的段落是虚线框。
- **章节分布**改成比例条；**原文表**每段左边按风险上色，旁边是风险标签，`AIGC值：0.xxx` 原样保留，原因、信号、命中分行写。
- **PDF 和 HTML 一致**：小节标题不会单独落在页底；一段太长放不下一页时才在段内分页；作者为空时不再显示 “unknown”；
  没有中文粗体也靠字号和颜色分层次。
- 新增示例 [examples/insulator-demo](examples/insulator-demo)：README 截图就是用它生成的。

</details>

<details>
<summary><b>v0.8</b></summary>

这一版只修读取问题，不改判断标准。用 20 篇公开论文的 LaTeX 和 PDF 各测一遍，旧版有 7/40 次读错正文，现在都对了；
64 份原来就读得对的本地文档，切分结果完全不变。

- **LaTeX 不再丢正文**：公式换行 `\\[4pt]` 以前会被当成公式开头，后面的内容连同章节一起丢掉（有一篇从 19,261 字符恢复到 34,015）。
  `\section{方法}\label{sec:m}` 的标题不再带上标签名，`\paragraph{设置}` 后面的句子、`\end{equation}` 同一行后面的文字都会保留。
  图表环境忘了写 `\end` 时，从下一个 `\section` 起照常读，并给出提示。
- **参考文献不再算进 AI 率**：PDF、TXT 和没套样式的 Word 里，“8 References”“VI. REFERENCES”“七、参考文献”“5 Acknowledgements”都能认出来
  （有一篇 PDF 原来把 3.6 万字符的参考文献当正文判）。参考文献后面的编号条目也不再被当成新的一章；每章都有参考文献的学位论文照常读完。
- **LaTeX 附录**：`\appendix` 和参考文献命令之后的内容以前直接丢掉，现在会列在“跳过内容”里，加 `--include-appendix` 就一起检测。
  每章各有一个 `\printbibliography` 的论文，请加上这个参数。
- **小改进**：报告标题不再带 `\vspace` 之类的排版命令；文件里没有可检测的正文时（文字在图片或文本框里）会提示。
- 有上面这些问题的论文，AI 率会和旧版不同。用 `--previous` 复查时，没变的段落沿用旧判断，只需要判断恢复出来的段落。

</details>

<details>
<summary><b>v0.7</b></summary>

- **章节识别更准**：Word 没套标题样式、TXT、PDF 里的编号标题，按编号是否连续来判断：“1.2 人工智能发展现状”“2.3 类别不平衡问题”
  “第 1 章 绪论”（带空格）都能认出，表格行（“4 STFT … 90.82 0.9073”）、“0 dB”、正文里的“1. 数据采集”不再被当成章。
  只有“2.1 …”没有“第 2 章”时，补出“第 2 章（未识别到章标题）”；关键词一行结束摘要，后面没有标题的正文不再算进摘要；
  带点线的目录行和表格行跳过不计；繁体论文的“緒論、結論、討論、實驗”也能对上章节类型。
- **PDF 读得更干净**：投稿稿每行末尾的行号（“Abstract5”“underwa-461 ter”）自动去掉；论文隔页不同的页眉（左页论文题目、
  右页章名）不再粘进正文；“1. Introduction”“2.1. Constant Q Transform”这类标题能拆出来；两端对齐导致的
  “特 征 做 自 适 应”会合并成“特征做自适应”；标题不再取成“Microsoft Word - …”或日期。
  实测一篇 85 页硕士论文：原来只认出摘要和两行表格，现在 6 章全部正确，目录 53 段跳过；带行号的投稿稿去掉 536 个行号，8 节全部找到。
- **写出命中的原文**：每个信号都带上触发它的原文（最多 36 字），判断包里有“命中片段”，报告“高频写作模式”多一列“原文示例”，
  每段疑似内容和 Word 批注下面写“命中：「…」”。不影响 AI 率。
- **结构提示**：扫描结果新增 `structureWarnings`（没识别到章节、章标题是补出来的、摘要过长、几乎全归在一章、去掉了 PDF 行号），
  命令行和报告都会提示，章节分布要结合它看。批量检测时文件夹里的 `.doc`、`.wps`、`.rtf` 会列出来，提示另存为 `.docx`，不再悄悄漏掉。

</details>

<details>
<summary><b>v0.6</b></summary>

- **生成痕迹残留**：报告最前面单列“生成痕迹残留（提交前请处理）”：对话回复语（“以下是为您润色后的…”
  “希望以上内容对您有所帮助”“Here is the revised version”）、从 AI 助手复制过来的引用标记（`oaicite`、
  `contentReference[…]`、`turn0search3`、`【4†source】`、`utm_source=chatgpt.com`）、没填的占位符
  （【此处插入…】、（此处需补充…）、`[insert citation]`），以及 Word/PDF 里残留的 Markdown 符号。
  引号里的引用不算，“XX大学”这类匿名写法也不算。这些不计入 AI 率，但无论 AI 率高低，提交前都该删掉。
- **目标 AI 率与修改顺序**：`report … --target 20`（可加 `--chapter-target 30`）在报告里加“达标差距与优先修改清单”：
  离目标还差多少、哪几章超标、按贡献从大到小先改哪几段，以及每改一段后全文大约降到多少。
  批量模式 `ai_batch.py report <目录> --target 20` 在汇总表里加“达标”列。这只是按本工具参考值的估算。
- **新模型写法信号**：设问自答（“为什么…？这是因为…”）、冒号揭示句（“关键在于：”“The key insight is simple:”）、
  意义拔高尾句（“，充分彰显了…的重要性”“, highlighting the need for…”）、否定递进句（“does not merely X; it Y”）、
  句首评价副词（Crucially / Importantly…）、“底层逻辑 / 归根结底 / 究其本质”，以及方法/结果/讨论里
  200 字以上却没有任何数字、引用、方法名或公式的段落（缺少具体信息）。每段最多列 12 个信号（原来 8 个）。
  英文句子不再在 `Fig.`、`et al.`、`e.g.`、`No.` 处被切断。
- **判断自检**：`report` 会检查助手给出的判断：高分却没写理由或信号太少、证据很充分却给了高分、
  verdict 和数值对不上、几乎每段都给同一个值，提示助手先复核再出报告。结果文件可写 `"judge": "模型名"`，
  报告里注明由哪个模型判断；两次自查换了模型时，对比块会提示数值变化可能来自判断者不同。

</details>

<details>
<summary><b>v0.5</b></summary>


- **改完再查**：`scan 新版本 --previous 上次的scan.json --previous-results 上次的results.json`，没改过的段落
  直接沿用上次判断，只需判断改过的段落；`report … --previous 上次的summary.json` 在报告里加一块
  “与上次自查对比”：AI 率前后变化、各章变化、已消除 / 仍在 / 新出现的疑似片段数。
- **学位论文 / 期刊论文结构**：识别章 › 节层级（Word 大纲级别、Markdown `#` 层级、LaTeX `\chapter`、
  `第一章`/`一、`/`（一）`/`1.1` 编号）；附录、原创性声明与授权书、在学期间成果、致谢、符号表、
  基金项目和作者简介等自动排除，报告里列出跳过了什么。章节分布改为按章统计，章下列出贡献最大的小节。
  支持 `--only-section`、`--exclude-section`、`--include-appendix`。
- **漏判不再拉低 AI 率**：`report` 要求每段都有判断结果，缺了会列出缺哪几段并退出；确实只想看一部分时
  加 `--allow-partial`，报告顶部写明只判断了多少正文。长论文用 `sheet` 生成分章判断包，结果可以分多个文件
  或一个文件夹交给 `report`。批量模式里没判断完的论文标为“部分判断”。
- **上下文提示**：论文结构说明、带参数的实验步骤、符号说明、大段引文、本章小结会被标出来，
  判断时不把这些格式性写法当成 AI 痕迹。英文摘要单独成段。
- **PDF 输入**（只出报告）：用 pypdf 读文字层，去掉页眉页脚页码、接回断行；扫描件会被拒绝。
  PDF 不能直接改写，改写仍需要 Word / LaTeX 原文件。

</details>

<details>
<summary><b>v0.4</b></summary>


- **多文件 LaTeX 论文**：只给主文件 `main.tex`，自动跟进 `\input`、`\include`、`\subfile`、`\import`，
  按阅读顺序把各章一起检测；找不到的章节文件会列出来。改写时用 `--out-dir`：在各章文件里定位原句，
  把整套 `.tex` 写到新文件夹，所有改动合成一个 `ai-check-changes.diff`（可直接 `git apply`）。
- **批注版 Word**：DOCX 出报告时同时生成 `<文件名>.AI-check-comments.docx`，每个疑似片段上挂一条
  Word 批注（参考值、原因、信号），正文一个字不改。打开 Word 就能边看批注边改，不用在报告和论文之间来回翻。
- **批量自查**：`ai_batch.py scan <文件夹>` 一次扫描整个文件夹的论文（跳过 Word 临时文件、AI-check 输出、
  被主文件引用的章节 `.tex`），助手逐篇判断后 `ai_batch.py report` 生成每篇的报告和一张汇总表
  （`batch-summary.html` / `.csv` / `.json`，按 AI 率排序，CSV 可直接用 Excel 打开）。适合导师一次看一批、
  或者每章单独一个 Word 文件的情况。

</details>

完整记录见 [CHANGELOG.md](CHANGELOG.md)。

## 📁 目录结构

```text
ai-check/
  SKILL.md
  agents/openai.yaml
  scripts/
    ai_check.py          # scan / sheet / report / annotate / compare / features
    ai_rewrite_docx.py   # dry-run / apply（DOCX、Markdown、LaTeX、TXT；LaTeX 多文件用 --out-dir）
    ai_batch.py          # scan / report：整个文件夹批量检测 + 汇总表
    docx_annotate.py     # 批注版 Word
    own_writing.py       # 和作者以往文章对比（scan --own-writing）
    chat_judge.py        # 给其他 AI 的判断包（sheet --for-chat）、读取它的回复
    second_opinion.py    # 两次判断对比（report --second）
    html_tools.py        # HTML 报告里的筛选和“已改”勾选
    report_lang.py       # 报告的中英文文字
    legacy_doc.py        # .doc / .wps / .rtf / .odt 转成 .docx
    source_formats.py    # Markdown / LaTeX（含 \input/\include）/ TXT 读取
    pdf_source.py        # PDF 文字层读取（pypdf，可选）
  references/
    ai_rate_signals.md
    report_format.md
docs/
  assets/
    ai-check-report-preview.png
    second-opinion.png
examples/
  insulator-demo/        # 虚构论文 + 两次逐段判断结果，README 截图由它生成
  load-forecast-en/      # 英文虚构论文 + 两次逐段判断结果
tests/
  fixtures/              # 学位论文 / 期刊论文结构样例
  test_*.py
```

## ⚠️ 注意事项

- 报告仅供参考。
- 不要宣称结果等同于知网、维普、万方、Turnitin 或其他闭源检测平台；各平台结果本身就可能相差很大，
  学校用哪个平台、阈值是多少，以学校正式通知为准。
- 本工具不保证改写后能通过任何平台的检测，也不应以"规避检测"为目标。不要为了"像人写的"故意加错字、口语或无意义改写。
- 改写时应保留事实、术语、公式、数字、引用编号和结论方向。
- 如果原文缺少证据，不要编造实验、数据、案例或引用；应降低语气、补充边界，或使用已有上下文。

## ⭐ Star History

<a href="https://star-history.com/#HoneyMeta/ai-check-skills&Date">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://api.star-history.com/svg?repos=HoneyMeta/ai-check-skills&type=Date&theme=dark" />
    <img alt="Star History Chart" src="https://api.star-history.com/svg?repos=HoneyMeta/ai-check-skills&type=Date" width="600" />
  </picture>
</a>

## 📄 License

MIT
