# AI-rate Signal Vocabulary

Use these signals to keep detection and reduction self-consistent. They are evidence for the
assistant, not an automatic probability.

## Risk Signals

- Template phrase: `首先...其次...最后`, `综上所述`, `由此可见`, `值得注意的是`, `不可否认`,
  `毋庸置疑`, `显而易见`, `众所周知`, `不言而喻`.
- Contribution-list style: `主要研究工作如下`, `本文提出...实验结果表明`, or several claims with
  the same sentence skeleton.
- Uniform rhythm: many sentences with similar length and a polished, frictionless cadence.
- Dense connectors: frequent `因此`, `然而`, `同时`, `此外`, `另外`, `进一步`, `具体而言`, `一方面`,
  `另一方面`.
- Generic value claims: broad claims about important significance, broad prospects, theoretical and
  practical value, reliable/intelligent systems, or a series of challenges without local detail.
- Generic closure: paragraph ends with broad praise or a one-size-fits-all conclusion.
- Missing boundary: no limitation, condition, method choice, data source, or local research context.
- Trend openers and closers: `随着…的快速发展`, `在…背景下`, `总而言之`, `总的来说`, `值得一提的是`, `需要指出的是`.
- Enumerations: `一是…二是…三是`, `不仅…更…`.
- Buzzwords: `赋能`, `助力`, `深度融合`, `全方位`, `多维度`, `新范式`, `至关重要`, `发挥着重要作用`,
  `提供了有力支撑`, `奠定了坚实基础`, `日益凸显`.
- Stacked dashes: two or more `——` (or English em dashes `—`) used as clause glue in one passage.
- Reframing contrast: `不是…而是…`, `并非…而是…` used to dramatise an ordinary point.
- Role and closer formulas: `扮演着…角色`, `为…提供了新的思路/视角/参考`, `具有一定的参考价值`,
  `从…到…再到…` staged ranges.
- Policy-report jargon in a paper: `抓手`, `提质增效`, `降本增效`, `全链条`, `多措并举`.
- Repeated sentence openers (句首重复): three or more sentences in one passage (and at least 40% of
  them) start with the same word, e.g. `本文…本文…本文…`.
- Unquantified effect claims (效果表述缺少数据): `显著提升`, `有效降低`, `大幅改善` in a sentence
  that contains no number.
- Rhetorical question answered at once (设问自答): `为什么…？这是因为…`, `…？答案是：…`. A list of
  research questions (`本文拟回答以下问题：…？…？`) does not count.
- Colon reveal (冒号揭示句): `关键在于：`, `核心是：`, `问题在于：`.
- Inflated sentence tail (意义拔高尾句): `，充分彰显了…的重要性`, `，体现了…的价值`.
- Deep-logic buzzwords (泛化套话:深层逻辑流行语): `底层逻辑`, `深层逻辑`, `核心要义`, `归根结底`,
  `究其本质`, `本质上，`.
- No specifics (缺少具体信息): a methods, results or discussion passage of 200+ characters with no
  digit, citation, method/model name, formula or quotation. Procedures with parameters and symbol lists
  are exempt (see Context Notes).

## English Risk Signals

- Template phrases: `In conclusion`, `In summary`, `It is worth noting that`, `It is important to note`,
  `not only … but also`, `Firstly … Secondly … Finally`, `In today's rapidly evolving …`.
- Dense connectors: `moreover`, `furthermore`, `additionally`, `however`, `therefore`, `consequently`,
  `notably`, `overall`.
- LLM-flavoured vocabulary: `delve`, `tapestry`, `pivotal`, `underscore`, `showcase`, `intricate`,
  `multifaceted`, `realm`, `seamless`, `cutting-edge`, `paving the way`, `shed light on`,
  `plays a crucial role`, `significant implications`.
- Contribution lists: `Our main contributions are …`.
- Reframing: `It's not just X, it's Y`; scene-setting: `In the realm/landscape of …`;
  `serves as a testament/cornerstone`; `highlights the importance of`.
- More LLM-flavoured vocabulary: `foster`, `leverage`, `holistic`, `nuanced`, `meticulous`,
  `interplay`, `a myriad of`, `plethora`, `bolster`, `elucidate`, `unveil`, `harness`.
- Unquantified effect claims: `significantly improves`, `substantially reduces` with no number in the
  sentence.
- Rhetorical Q&A: `…? The answer is …`, `…? Simply put, …`.
- Colon reveal: `The key insight is simple:`, `The real lesson here is:`.
- Participial significance tail: `, highlighting the need for …`, `, underscoring how …`,
  `, showcasing its …` (`, suggesting that …` reporting a result does not count).
- Negated escalation: `does not merely memorize; it generalizes` (`not just X, but also Y` does not
  count).
- Evaluative sentence openers: two or more sentences in one passage starting with `Crucially,`,
  `Importantly,`, `Notably,`, `Ultimately,`, `Fundamentally,`.

Each English signal is weak evidence on its own; many of these words are legitimate in technical prose.

## Few Signals Is Not Evidence of Human Writing

Models released in 2026 rarely produce the classic tells (首先/其次/最后, `delve`, `tapestry`). A passage
with no risk signal can still be generic: fluent, balanced, and true of any study. Ask what in the
passage could only come from this paper (its data, site, sample, parameters, choices, failures). When
nothing does, a medium value is reasonable even without signals; say so in the reason.

Abbreviations such as `Fig.`, `Eq.`, `et al.`, `e.g.`, `i.e.`, `No.`, `vs.` no longer end a sentence, so
English sentence counts and rhythm are measured on real sentences.

## Mitigating Signals

- Citation markers such as `[4]`, `[20-22]`, `[3, 5]`.
- Citation markers in author-year form such as `(Smith et al., 2024)`, LaTeX `\cite{key}` /
  `\citep{..}` and Pandoc `[@key]`.
- Concrete metrics such as `%`, FLOPs, ms, Hz, kHz, dB, AUC, F1, MB, GB, mAP, mIoU, BLEU, PSNR, SSIM.
- Statistics such as `p < 0.05`, `±`, `95% CI`, `n = 30`, 标准差, 置信区间.
- Named methods or models such as CNN, LSTM, Transformer, ResNet-50, YOLOv8, Grad-CAM, XGBoost, CQT, and
  any CamelCase/acronym model name; two or more distinct names in one passage add `领域方法细节`.
- Experiment traces: datasets, comparison experiments, ablation, accuracy, computational complexity,
  evaluation protocol, failure cases.
- Explicit scope or limitations: constraints, scenarios, selected method boundaries, or authorial
  tradeoffs.

## Context Notes

`traceFeatures.contextNotes` explain wording that is formulaic because the genre requires it. They
are not mitigating signals and never change a value by themselves; they tell the judge not to count
the matching pattern as evidence.

| Note | When it is set | Consequence |
| --- | --- | --- |
| `论文结构说明` | three or more chapter references (第一章…, Chapter 2…) in one passage | a thesis roadmap; the uniform-rhythm signal is not raised |
| `步骤描述` | sequence words (首先/其次/最后, first/then/finally, 第N步) on steps that carry numbers, units or method names | a procedure, so the sequence words are not template connectors |
| `符号说明` | three or more definitions such as `x 表示…`, `W 为…`, `σ denotes…` | symbol lists are uniform by nature; the uniform-rhythm signal is not raised |
| `引文占比高` | at least 40% of the passage is inside quotation marks | interview quotes or quoted sources: judge the author's own sentences |
| `本章小结` | the section title is 本章小结 / 小结 / Summary | a summary restates the chapter; restating is expected, generic value claims are not |

## Self-consistency Rule

Reduction should remove the risk signals that caused high scores. A medium reduction that simply
makes prose more formal, smoother, and more balanced is a failure mode because it may preserve or
increase AI-writing style.


## Document-level Checks

- Generation residue (生成痕迹残留): chatbot reply phrases (`以下是为您润色后的`, `希望以上内容对您有所帮助`,
  `Here is the revised version`, `As an AI language model`), citation markers pasted from an assistant
  (`oaicite`, `contentReference[…]`, `turn0search3`, `【4†source】`, `utm_source=chatgpt.com`), unfilled
  placeholders (`【此处插入…】`, `（此处需补充…）`, `[insert citation]`, `[citation needed]`) and, in Word or
  PDF sources only, Markdown left in the text (two `**bold**` spans in a paragraph, a line starting `## `).
  Matches inside quotation marks are ignored. These are listed in the report and never change the rate.
- Target and revision order (`report --target`, `--chapter-target`): gap between the reference rate and
  the target, chapters above the chapter target, and the chunks to revise first (largest flagged
  characters × value first) with the estimated rate after each. An estimate on this tool's values only.
- Judgment warnings (`judgmentWarnings`): checks on the assistant's own values: `high_value_few_signals`
  (≥ 0.70 with no reason or fewer than two signals), `high_value_strong_evidence` (≥ 0.70, three or more
  mitigating signals and no risk signal), `flat_values` (80% or more of 10+ chunks share one value) and
  `verdict_value_mismatch` (`human` at ≥ 0.45 or `ai` below 0.45). With `--own-writing` also `high_value_only_habits`
  (≥ 0.70 although every signal the script found is a habit of the author).
- Own earlier writing (`scan --own-writing`): share of passages with each signal in the old documents and in the paper.
  Habit: at least two old passages and at least half the paper's share. Departure: at least twice the old share, with less than
  a 5% chance of so many hits at the old frequency. Everything else is undecided. A single template phrase or stock claim that is
  too rare follows its group (all template phrases, all stock claims). `泛化套话:LLM 高频词` is a habit only when every listed word
  of the passage occurs in the old writing: `leverage` in an old paper does not explain `delve`. `缺少具体信息` is never called a
  departure, because it depends on recognising the section titles of the old file.

- Second opinion (`report --second`): each judge flags a passage at 0.30 or more, the same threshold as everywhere. Agreement of
  two models is no proof of authorship, and two runs of one model are no second opinion.

- Internal repetition (前后重复表述): near-identical sentences of similar length that appear twice in
  the same paper (shingle containment >= 0.8). Common causes are the abstract copied into the
  conclusion and chapter summaries repeating the introduction. This compares the paper with itself
  only; it is not a similarity/plagiarism check against other sources.
- Chapter breakdown: suspicious characters and weighted rate per chapter (with its top three
  subsections), ranked by contribution to the overall rate, so the user knows which chapter to revise
  first.
- Re-check delta (`report --previous`): overall and per-chapter rate before and after, and how many
  flagged passages were resolved, remain or are new. Unchanged chunks keep their earlier judgment, so
  the delta reflects the edited text only.
- Before/after comparison (`compare`): signal counts, uniform-rhythm passages, citation marks and
  length before and after a revision. A revision that removes template phrases but adds uniform
  rhythm or drops citations is flagged.
