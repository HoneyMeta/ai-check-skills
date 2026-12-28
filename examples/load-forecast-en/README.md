# Example: load forecasting for campus buildings (fictional paper)

An English paper and its report. The paper, the numbers and the references are fictional; `results.json` holds the
assistant's judgment of each passage (`claude-opus-5-6`, no paid API calls). The reasons are written in English, so the
report is in English too.

```bash
python ai-check/scripts/ai_check.py scan examples/load-forecast-en/paper.md --out demo-scan.json
python ai-check/scripts/ai_check.py report demo-scan.json examples/load-forecast-en/results.json --out-dir demo-report
# with targets: the report adds the gap and the order in which to revise
python ai-check/scripts/ai_check.py report demo-scan.json examples/load-forecast-en/results.json --out-dir demo-report --target 20% --chapter-target 40%
# the same report in Chinese
python ai-check/scripts/ai_check.py report demo-scan.json examples/load-forecast-en/results.json --out-dir demo-report --lang zh
```

---

英文论文示例，论文内容、数字和参考文献都是虚构的。`results.json` 里的判断理由是英文，所以报告也是英文；加 `--lang zh` 可以生成中文报告。
