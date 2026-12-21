# 示例：输电线路绝缘子缺陷检测（虚构论文）

README 里的报告截图就是用这份示例生成的。论文内容、作者、统计数字和参考文献都是虚构的，只用来演示报告的样子；`results.json` 是助手逐段判断的结果（`claude-opus-5-5` 判断，未调用任何付费接口）。

自己生成一遍：

```bash
python ai-check/scripts/ai_check.py scan examples/insulator-demo/thesis.md --author 示例作者 --max-chars 200 --out demo-scan.json
python ai-check/scripts/ai_check.py report demo-scan.json examples/insulator-demo/results.json --out-dir demo-report
# 加上目标，报告会多出“达标差距与优先修改清单”，大数字按是否达标变色
python ai-check/scripts/ai_check.py report demo-scan.json examples/insulator-demo/results.json --out-dir demo-report --target 20%
```

`--max-chars 200` 要和 `results.json` 一起用：它决定了分段，分段变了 `chunkId` 就对不上。

---

The report screenshots in the README come from this example. The thesis, author, figures and references
are fictional and only show what a report looks like; `results.json` holds the assistant's per-passage
judgments. Run the commands above (keep `--max-chars 200`, otherwise the chunk ids no longer match).
