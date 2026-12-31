# 示例：输电线路绝缘子缺陷检测（虚构论文）

README 里的报告截图就是用这份示例生成的。论文内容、作者、统计数字和参考文献都是虚构的，只用来演示报告的样子；`results.json` 是助手逐段判断的结果（`claude-opus-5-5` 判断，未调用任何付费接口）。

自己生成一遍：

```bash
python ai-check/scripts/ai_check.py scan examples/insulator-demo/thesis.md --author 示例作者 --max-chars 200 --out demo-scan.json
python ai-check/scripts/ai_check.py report demo-scan.json examples/insulator-demo/results.json --out-dir demo-report
# 加上目标，报告会多出“达标差距与优先修改清单”，大数字按是否达标变色
python ai-check/scripts/ai_check.py report demo-scan.json examples/insulator-demo/results.json --out-dir demo-report --target 20%
# 加上另一个模型的判断，报告会多出“第二意见：两次判断对比”
python ai-check/scripts/ai_check.py report demo-scan.json examples/insulator-demo/results.json --out-dir demo-report --second examples/insulator-demo/results-second.json
```

`--max-chars 200` 要和 `results.json` 一起用：它决定了分段，分段变了 `chunkId` 就对不上。

`results-second.json` 是另一个 Claude 模型 `claude-sonnet-5-6` 的判断：只给它看 `sheet --for-chat` 生成的判断包，没有看到第一次的结果；分数和理由照原样保存。
两次的 AI 率是 35.1% 和 37.1%，标出的段落完全相同（15 段），每段的值平均相差 0.08，最大相差 0.20。
请不要把它当成一般情况：这篇虚构论文里，套话段和有数据的段落分得很开，比真实论文容易看法一致；两个模型又都是 Claude。

---

The report screenshots in the README come from this example. The thesis, author, figures and references
are fictional and only show what a report looks like; `results.json` holds the assistant's per-passage
judgments. Run the commands above (keep `--max-chars 200`, otherwise the chunk ids no longer match).

`results-second.json` holds the judgment of another Claude model, `claude-sonnet-5-6` (the first is by `claude-opus-5-5`). It saw only
the packs made by `sheet --for-chat`, not the first results; its values and reasons are kept as they were. The rates are 35.1% and
37.1%, the same 15 passages are flagged, and the values differ by 0.08 on average and 0.20 at most. Do not take this as typical: the
fictional text puts stock phrases next to concrete passages, which makes agreement easier than in a real paper, and both models are Claude.
