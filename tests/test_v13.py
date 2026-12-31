"""v0.13: a second AI judges the same paper (chat packs, replies, comparison), and controls in the HTML report."""
import json
import random
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parents[1] / "ai-check" / "scripts"
ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / "examples"
sys.path.insert(0, str(SCRIPTS))

import ai_check  # noqa: E402
import chat_judge  # noqa: E402
import report_lang  # noqa: E402
import second_opinion  # noqa: E402

CJK = re.compile(r"[\u3000-\u303f\u3400-\u9fff\uff00-\uffef]")
SECRET = "第一位判断者的理由"


def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(data if isinstance(data, str) else json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return path


def pdf_text(path):
    pypdf = pytest.importorskip("pypdf")
    return "\n".join(page.extract_text() for page in pypdf.PdfReader(path).pages)


def body_of(html_path):
    """The document without the style and script blocks."""
    page = Path(html_path).read_text(encoding="utf-8")
    return re.sub(r"<(style|script)\b.*?</\1>", "", page, flags=re.S)


def results(values, judge="模型甲", reason=SECRET, first=1):
    """values: AIGC values of chunk-0001, chunk-0002 …; None leaves the passage out."""
    entries = [{"chunkId": f"chunk-{number:04d}", "aigcValue": value, "verdict": "ai" if value >= 0.75 else "suspicious" if value >= 0.3 else "human",
                "sensitivity": "medium", "reason": f"{reason}{number}", "signals": ["模板表达", "泛化套话"]} for number, value in enumerate(values, start=first) if value is not None]
    return {"judge": judge, "results": entries}


PARAGRAPH = "本文第{n}项实验在{n}号测点进行，采样间隔为{n}秒，共记录了{n}百组数据，其中有{n}组因为传感器掉线被删除，删除的原因写在实验记录里。"


@pytest.fixture()
def paper(tmp_path):
    """Two chapters with three passages each."""
    text = "# 泵站振动监测\n\n" + "".join(f"## 第{chapter}章 {title}\n\n" + "".join(PARAGRAPH.format(n=chapter * 10 + index) + "\n\n" for index in range(3))
                                    for chapter, title in ((1, "测点布置"), (2, "结果分析")))
    scan = ai_check.scan_docx(write(tmp_path / "paper.md", text), max_chars=70)
    assert len(scan["chunks"]) == 6 and len({chunk["charCount"] for chunk in scan["chunks"]}) == 1
    return scan, write(tmp_path / "scan.json", scan), tmp_path


def report(paper, first, second, **options):
    _scan, scan_path, folder = paper
    first_path = write(folder / "first.json", first)
    paths = [write(folder / "second.json", second)] if isinstance(second, dict) else second
    return ai_check.generate_report(scan_path, first_path, folder / "report", annotate=False, second=paths, **options)


# ---------------------------------------------------------------------------- packs


def test_chat_packs_are_self_contained_and_blind(paper):
    scan, _path, folder = paper
    scan["chunks"][0].update(previousValue=0.77, carried=False)
    scan["chunks"][0]["traceFeatures"].update(contextNotes=["步骤描述"], riskSignals=["模板表达:综上所述"], signalExamples={"模板表达:综上所述": "某个命中"})
    scan["chunks"][1]["ownWriting"] = {"habit": ["连接词密集"], "departs": ["破折号偏多"], "unclear": []}
    out = chat_judge.write_chat_packs(scan, folder / "packs")
    assert out["language"] == "zh" and out["chunks"] == 6 and len(out["packs"]) == 1
    text = Path(out["packs"][0]["pack"]).read_text(encoding="utf-8")
    assert all(chunk["text"] in text and f"[{chunk['chunkId']}]" in text for chunk in scan["chunks"])
    for needed in ("aigcValue 是 0 到 1", "学术、流畅、条理清楚，本身不是理由", "【不算依据】", "带参数的操作步骤", "以前的文章里也常这样写，不算依据：连接词密集", "judge 填你的模型名称"):
        assert needed in text
    # nothing of the first judgment, and none of the script's signals either
    for hidden in ("0.77", "previousValue", "上次", "某个命中", "风险信号", "破折号偏多", SECRET):
        assert hidden not in text
    form = json.loads(text[text.index('{"judge"'):])
    assert form["paper"] == ai_check.document_key(scan) and [item["chunkId"] for item in form["results"]] == [chunk["chunkId"] for chunk in scan["chunks"]]
    assert all(item["aigcValue"] is None for item in form["results"])
    assert Path(out["packs"][0]["saveReplyAs"]).name == "reply-01.txt" and not list((folder / "packs").glob("*.json"))


def test_chat_pack_size_language_and_only_changed(tmp_path):
    scan = ai_check.scan_docx(EXAMPLES / "load-forecast-en" / "paper.md")
    scan_path = write(tmp_path / "scan.json", scan)
    assert ai_check.main(["sheet", str(scan_path), "--for-chat", "--out-dir", str(tmp_path / "a")]) == 0
    text = (tmp_path / "a" / "chat-01.txt").read_text(encoding="utf-8")
    assert "A fluent, orderly academic style alone is no reason" in text and not CJK.search(text)
    assert ai_check.main(["sheet", str(scan_path), "--for-chat", "--lang", "zh", "--out-dir", str(tmp_path / "b")]) == 0
    assert "reason 用中文写" in (tmp_path / "b" / "chat-01.txt").read_text(encoding="utf-8")
    long = {"chunks": [{"chunkId": f"chunk-{n:04d}", "text": "字" * 800, "charCount": 800, "lang": "zh", "sectionPath": ["第一章"]} for n in range(1, 41)]}
    packs = chat_judge.write_chat_packs(long, tmp_path / "long")["packs"]
    assert len(packs) == 7 and max(item["messageChars"] for item in packs) < 8000
    with pytest.raises(ValueError, match="only-changed"):
        chat_judge.write_chat_packs(scan, tmp_path / "c", only_changed=True)
    scan["recheck"] = {"changedChunkIds": ["chunk-0003"]}
    assert chat_judge.write_chat_packs(scan, tmp_path / "c", only_changed=True)["chunks"] == 1


def test_a_saved_question_holds_no_judgment(paper):
    """People save the whole conversation: the empty answer form in it must not count."""
    scan, _path, folder = paper
    pack = Path(chat_judge.write_chat_packs(scan, folder / "packs")["packs"][0]["pack"])
    read = chat_judge.read_replies([folder / "packs"], scan)
    assert read["results"] == [] and read["problems"] == [] and read["judges"] == []
    answer = pack.read_text(encoding="utf-8") + '\n\n好的：\n{"judge": "DeepSeek", "results": [{"chunkId": "chunk-0002", "aigcValue": 0.4, "verdict": "suspicious", "reason": "空泛"}]}\n' + pack.read_text(encoding="utf-8")
    read = chat_judge.read_replies([write(folder / "all.txt", answer)], scan)
    assert [(item.chunkId, item.aigcValue) for item in read["results"]] == [("chunk-0002", 0.4)] and read["judges"] == ["DeepSeek"]


# ---------------------------------------------------------------------------- replies

ENTRY = '{"chunkId": "chunk-0002", "aigcValue": 0.62, "verdict": "suspicious", "reason": "有套话", "signals": ["甲"]}'


@pytest.mark.parametrize("reply", [
    ENTRY,
    f"当然可以！\n```json\n[{ENTRY}]\n```\n还需要别的吗？",
    '{"results": [' + ENTRY + ",]}",
    '{"results": [{"chunkId": "chunk-0002", "aigcValue": 0.62, "reason": "有套话",},],}',
    "{“chunkId”：“chunk-0002”，“aigcValue”：0.62，“verdict”：“suspicious”，“reason”：“有套话”}",
    "｛“chunkId”：“chunk-0002”，“aigcValue”：０．６２，“reason”：“有套话”｝",
    '{**"chunkId"**: "chunk-0002", **"aigcValue"**: **0.62**, "reason": "有套话"}',
    '{"chunkId": "**chunk-0002**", "aigcValue": "**0.62**", "reason": "有套话"}',
    "> {\n>   'chunkId': 'chunk-0002',\n>   'aigcValue': 0.62, // 中等\n>   'reason': '有套话'\n> }",
    '{chunkId: "Chunk_2", aigcValue: "62%", reason: "有套话"}',
    '{"chunk\\_id": "chunk-0002" "aigc\\_value": 0.62 "reason": "有套话"}',
    '{"judge": "X", "results": [' + ENTRY + ', {"chunkId": "chunk-0003", "aigcVal',  # cut off by the chat's length limit
    '{"answer": {"results": [' + ENTRY + "]}}",
    '先试一次 {"chunkId": "chunk-0002", "aigcValue": 0.1}\n更正：' + ENTRY,  # the later one counts
])
def test_replies_that_can_be_read(reply, paper):
    scan, _path, folder = paper
    read = chat_judge.read_replies([write(folder / "reply.txt", reply)], scan)
    assert [(item.chunkId, item.aigcValue, item.reason) for item in read["results"]] == [("chunk-0002", 0.62, "有套话")]


@pytest.mark.parametrize("quoted", ['用了"赋能"、"助力"等词，没有数据', '开头是"随着……"，结尾是"有力支撑"', "“赋能”，“助力”都是套话", '写着 {"a": 1} 这样的例子', "1. 有套话\\n2. 没有数据"])
def test_quotation_marks_inside_a_reason(quoted, paper):
    scan, _path, folder = paper
    reply = f'{{"chunkId": "chunk-0001", "aigcValue": 0.5, "reason": "{quoted}", "verdict": "suspicious"}},\n{{"chunkId": "chunk-0002", "aigcValue": 0.7, "verdict": "suspicious", "reason": "{quoted}"}}'
    read = chat_judge.read_replies([write(folder / "reply.txt", reply)], scan)
    assert [(item.chunkId, item.aigcValue) for item in read["results"]] == [("chunk-0001", 0.5), ("chunk-0002", 0.7)]
    assert {item.reason for item in read["results"]} == {quoted.replace("\\n", " ")}


@pytest.mark.parametrize("value", ['"中等"', '"0.3-0.5"', "0.3-0.5", '"约 0.6"', "6", '"0.6/1"', "-0.2", "140", "true", "[0.5]", "0，62", '"high"'])
def test_a_value_is_never_guessed(value, paper):
    scan, _path, folder = paper
    reply = f'{{"results": [{{"chunkId": "chunk-0001", "aigcValue": 0.2, "reason": "具体"}}, {{"chunkId": "chunk-0002", "aigcValue": {value}, "reason": "不确定"}}]}}'
    read = chat_judge.read_replies([write(folder / "reply.txt", reply)], scan)
    assert [item.chunkId for item in read["results"]] == ["chunk-0001"]
    assert [(item["kind"], item["chunkId"]) for item in read["problems"]] in ([("bad_value", "chunk-0002")], [("unreadable_entry", "chunk-0002")])


def test_percent_scale_only_when_it_is_certain(paper):
    scan, _path, folder = paper
    entry = '{{"chunkId": "chunk-000{}", "aigcValue": {}}}'
    read = chat_judge.read_replies([write(folder / "a.txt", "\n".join(entry.format(n, v) for n, v in ((1, 62), (2, 5), (3, 0), (4, 1))))], scan)
    assert [item.aigcValue for item in read["results"]] == [0.62, 0.05, 0.0, 0.01] and read["problems"] == [{"file": "a.txt", "kind": "percent_scale"}]
    # could be 0-10 as well, or two scales in one answer
    for values in ((6, 8, 0), (0.4, 62, 0.1)):
        read = chat_judge.read_replies([write(folder / "b.txt", "\n".join(entry.format(n, v) for n, v in enumerate(values, 1)))], scan)
        assert all(item.aigcValue <= 0.4 for item in read["results"]) and any(item["kind"] == "bad_value" for item in read["problems"])


def test_an_unclosed_text_does_not_take_the_value_of_the_next_passage(paper):
    scan, _path, folder = paper
    reply = ('{"results": [\n {"chunkId": "chunk-0001", "aigcValue": 0.6, "reason": "少了引号},\n {"chunkId": "chunk-0002", "aigcValue": 0.95, "reason": "正常"},\n'
             ' {"chunkId": "chunk-0003", "aigcValue": 0.4, "aigcValue": 0.8, "reason": "写了两次"}]}')
    read = chat_judge.read_replies([write(folder / "reply.txt", reply)], scan)
    assert [(item.chunkId, item.aigcValue) for item in read["results"]] == [("chunk-0002", 0.95)]
    assert {(item["kind"], item["chunkId"]) for item in read["problems"]} == {("unreadable_entry", "chunk-0001"), ("unreadable_entry", "chunk-0003")}


def test_damaged_replies_never_give_a_wrong_value():
    truth = {f"chunk-{number:04d}": round(0.05 + 0.07 * number, 2) for number in range(1, 13)}
    known = {**{item: item for item in truth}, **{str(int(item[-4:])): item for item in truth}}
    reasons = ['用了"赋能"、"助力"等词', "「首先」「其次」连用", '{具体}，有数据[3]', "", 'It says "in conclusion, we", then stops']
    marks, read = '"“”:：,，{}[]', 0
    for seed in range(250):
        rand = random.Random(seed)
        rows = [f'{{"chunkId": "{item}", "aigcValue": {value}, "reason": "{rand.choice(reasons)}", "signals": ["甲", "乙"]}}' for item, value in truth.items()]
        text = '说明\n{"judge": "X", "results": [\n' + ",\n".join(rows) + "\n]}\n完"
        for _ in range(rand.choice([0, 1, 1, 2, 3])):
            at = rand.choice([index for index, char in enumerate(text) if char in marks])
            text = text[:at] + rand.choice(["", text[at] * 2, rand.choice(marks)]) + text[at + 1:]
        for entry in chat_judge.find_entries(text):
            item = chat_judge.known_chunk(entry.get("chunkid"), known)
            try:
                number = chat_judge.read_number(entry["aigcvalue"])[0]
            except ValueError:
                continue
            if item and number is not None:
                read += 1
                assert number == truth[item], (seed, item, number)
    assert read > 0.85 * 250 * len(truth)


def test_which_files_are_read(paper):
    scan, _path, folder = paper
    packs = folder / "packs"
    first = write(packs / "results-01.json", results([0.9] * 6))
    write(packs / "AI-check-EasyIdea-AI-rate-summary-1.json", {"chunkValues": [{"chunkId": "chunk-0005", "aigcValue": 0.9}]})
    write(packs / "scan.json", scan)
    (packs / "reply-01.txt").write_bytes('{"judge": "豆包", "results": [{"chunkId": "chunk-0001", "aigcValue": 0.2, "reason": "具体"}]}'.encode("utf-16"))
    (packs / "reply-02.md").write_bytes('回答：{"chunkId": "chunk-0002", "aigcValue": 0.3, "reason": "空泛"}'.encode("gb18030"))
    write(packs / "reply-03.txt", "抱歉，我无法判断。")
    read = chat_judge.read_replies([packs], scan, [first])
    assert [(item.chunkId, item.aigcValue, item.reason) for item in read["results"]] == [("chunk-0001", 0.2, "具体"), ("chunk-0002", 0.3, "空泛")]
    assert read["judges"] == ["豆包"] and read["problems"] == [{"file": "reply-03.txt", "kind": "no_judgments"}]
    with pytest.raises(ValueError, match="both as the first and as the second"):
        chat_judge.read_replies([first], scan, [first])
    with pytest.raises(ValueError, match="another paper"):
        chat_judge.read_replies([write(folder / "other.txt", '{"paper": "12345678", "results": [{"chunkId": "chunk-0001", "aigcValue": 0.2}]}')], scan)
    (folder / "reply.docx").write_bytes(b"PK\x03\x04")
    with pytest.raises(ValueError, match="not a text file"):
        chat_judge.read_replies([folder / "reply.docx"], scan)
    unknown = chat_judge.read_replies([write(folder / "u.txt", '[{"chunkId": "chunk-0099", "aigcValue": 0.2}, {"id": 3, "aigcValue": 0.2}]')], scan)
    assert not unknown["results"] and [item["kind"] for item in unknown["problems"]] == ["unknown_chunk", "unknown_chunk"]


# ---------------------------------------------------------------------------- comparison


def test_numbers_of_the_comparison(paper):
    first, second = [0.8, 0.3, 0.1, 0.6, 0.05, 0.29], [0.9, 0.29, 0.5, 0.2, 0.05, 0.3]
    out = report(paper, results(first), results(second, "模型乙", "另一位的理由"))
    block = out["secondOpinion"]
    assert block["judges"] == {"first": "模型甲", "second": "模型乙"} and not block["sameJudge"] and block["sameFamily"] == ""
    # all passages have the same length, so the shares are sixths; 0.30 itself is flagged
    assert block["shares"] == {"both": 0.1667, "neither": 0.1667, "onlyFirst": 0.3333, "onlySecond": 0.3333}
    assert block["passages"] == {"both": 1, "neither": 1, "onlyFirst": 2, "onlySecond": 2}
    assert block["chunkIds"] == {"both": ["chunk-0001"], "onlyFirst": ["chunk-0002", "chunk-0004"], "onlySecond": ["chunk-0003", "chunk-0006"]}
    assert block["rates"]["first"]["aiRate"] == out["aiRate"] == pytest.approx((0.8 + 0.3 + 0.6) / 6, abs=1e-4)
    assert block["rates"]["second"] == {"aiRate": pytest.approx((0.9 + 0.5 + 0.3) / 6, abs=1e-4), "suspiciousAiRate": 0.5}
    assert block["meanAbsoluteDifference"] == pytest.approx((0.1 + 0.01 + 0.4 + 0.4 + 0 + 0.01) / 6, abs=1e-3)
    assert [(item["chapter"], item["first"], item["second"]) for item in block["chapters"]] == [("第1章 测点布置", 0.3667, 0.4667), ("第2章 结果分析", 0.2, 0.1)]
    assert [(item["chunkId"], item["flaggedBy"], item["difference"]) for item in block["disagreements"]] == [
        ("chunk-0003", "onlySecond", 0.4), ("chunk-0004", "onlyFirst", -0.4), ("chunk-0001", "both", 0.1), ("chunk-0002", "onlyFirst", -0.01), ("chunk-0006", "onlySecond", 0.01)]
    assert block["disagreements"][0]["first"]["reason"] == f"{SECRET}3" and block["disagreements"][0]["second"]["reason"] == "另一位的理由3"
    assert block["nearThreshold"] == 2 and block["coverage"]["complete"] and "warnings" not in block
    clean = json.loads(Path(block["resultsPath"]).read_text(encoding="utf-8"))
    assert clean["judge"] == "模型乙" and [item["aigcValue"] for item in clean["results"]] == second


def test_the_second_judgment_changes_no_other_number(paper):
    first, second = results([0.8, 0.3, 0.1, 0.6, 0.05, 0.29]), results([0.1, 0.9, 0.9, 0.2, 0.9, 0.3], "模型乙")
    alone, both = report(paper, first, None, target=0.1), report(paper, first, second, target=0.1)
    clock = ("createdAt", "htmlPath", "pdfPath", "reportPath", "summaryPath", "secondOpinion")
    assert {key: value for key, value in both.items() if key not in clock} == {key: value for key, value in alone.items() if key not in clock}
    assert "secondOpinion" not in alone


def test_html_and_pdf_show_the_comparison(paper):
    out = report(paper, results([0.8, 0.3, 0.1, 0.6, 0.05, 0.29]), results([0.9, 0.29, 0.5, 0.2, 0.05, None], "模型乙", "另一位的理由"))
    page, pdf = body_of(out["htmlPath"]), pdf_text(out["pdfPath"]).replace("\n", "")
    assert not out["pdfError"] and out["aiRate"] == 0.2833
    for text in (page, pdf):
        for needed in ("第二意见：两次判断对比", "第一次（模型甲）", "第二次（模型乙）", "只有第一次标出", "只有第二次标出", "两次都标出", "83.3%",
                       "不能证明文字是 AI 写的", f"{SECRET}4", "另一位的理由4", "第二次：0.900", "只是落在 0.30 的两边"):
            assert needed in text, needed
    assert 'data-second="both"' in page and page.count('data-second="onlyFirst"') == 2
    assert '<a href="#chunk-0004">' in page and '<a href="#chunk-0003">' not in page  # chunk-0003 has no row of its own
    assert "chunk-0006" in out["secondOpinion"]["warnings"][0]


def test_partial_second_with_partial_first(paper):
    out = report(paper, results([0.8, 0.4, 0.1, 0.6]), results([None, 0.2, 0.5, 0.6, 0.7], "模型乙"), allow_partial=True)
    block = out["secondOpinion"]
    assert block["common"]["chunks"] == 3 and block["common"]["ratio"] == 0.5 and not block["common"]["complete"]
    assert out["aiRate"] == pytest.approx((0.8 + 0.4 + 0.6) / 4, abs=1e-4)  # the headline keeps its own basis
    assert block["rates"]["first"]["aiRate"] == pytest.approx((0.4 + 0.6) / 3, abs=1e-4) and block["coverage"]["missingChunkIds"] == ["chunk-0001", "chunk-0006"]
    page = body_of(out["htmlPath"])
    assert "第二次没有判断" in page and 'data-second="none"' in page
    with pytest.raises(ai_check.IncompleteResults):
        report(paper, results([0.8]), results([0.8], "模型乙"))


@pytest.mark.parametrize("one, two, same, family", [
    ("claude-opus-5-6", "Claude Opus 5.6", True, ""),
    ("claude-opus-5-6", "anthropic/claude-opus-5-6-20261105", True, ""),
    ("claude-opus-5-5", "claude-opus-5-6", False, "Claude"),
    ("claude-opus-5-6", "DeepSeek-V3.2（深度思考）", False, ""),
    ("", "", False, ""),
])
def test_same_model_is_stability_not_a_second_opinion(one, two, same, family, paper):
    out = report(paper, results([0.8, 0.3, 0.1, 0.6, 0.05, 0.2], one), results([0.7, 0.3, 0.1, 0.6, 0.05, 0.2], two, "别的理由"))
    block, page = out["secondOpinion"], body_of(out["htmlPath"])
    assert (block["sameJudge"], block["sameFamily"]) == (same, family)
    assert ("不是第二意见" in block["note"]) == same and ("同一个模型判断两次的对比" in page) == same and ("第二意见：两次判断对比" in page) != same
    assert ("同属 Claude 系列" in block["note"]) == bool(family)
    assert ("没有写模型名称" in page) == (not two)


def test_the_name_can_be_given_by_hand(paper):
    out = report(paper, results([0.8, 0.3, 0.1, 0.6, 0.05, 0.2]), results([0.7, 0.3, 0.1, 0.6, 0.05, 0.2], "ChatGPT", "别的理由"), second_judge="DeepSeek")
    assert out["secondOpinion"]["judges"]["second"] == "DeepSeek"


def test_what_is_no_second_opinion(paper):
    first = results([0.8, 0.3, 0.1, 0.6, 0.05, 0.2])
    with pytest.raises(ValueError, match="it is a copy"):
        report(paper, first, {**first, "judge": "模型乙"})
    with pytest.raises(ValueError, match="no usable judgment"):
        report(paper, first, [write(paper[2] / "r.txt", '[{"chunkId": "chunk-0001", "aigcValue": "高"}]')])
    with pytest.raises(ValueError, match="no passage in common"):
        report(paper, results([0.8]), results([None, 0.8], "模型乙"), allow_partial=True)
    assert not list((paper[2] / "report").glob("*.html")) if (paper[2] / "report").exists() else True


def test_many_disagreements_are_cut_and_the_hidden_ones_are_named(paper, monkeypatch):
    monkeypatch.setattr(second_opinion, "REPORT_ROWS", 2)
    out = report(paper, results([0.8, 0.7, 0.1, 0.6, 0.05, 0.2]), results([0.1, 0.1, 0.5, 0.6, 0.4, 0.2], "模型乙", "别的理由"))
    page = body_of(out["htmlPath"])
    assert "另有 2 段没有列出" in page and "只有第二次标出的：chunk-0003 · 第1章 测点布置、chunk-0005 · 第2章 结果分析" in page
    assert len(out["secondOpinion"]["disagreements"]) == 4


def test_english_report_with_target_previous_and_partial(tmp_path):
    scan = ai_check.scan_docx(EXAMPLES / "load-forecast-en" / "paper.md")
    scan_path = write(tmp_path / "scan.json", scan)
    before = ai_check.generate_report(scan_path, EXAMPLES / "load-forecast-en" / "results.json", tmp_path / "before", annotate=False)
    second = json.loads((EXAMPLES / "load-forecast-en" / "results-second.json").read_text(encoding="utf-8"))
    second["results"], second["judge"] = second["results"][:5], "claude-opus-5-6"  # part of the paper, and the model of the first judgment
    out = ai_check.generate_report(scan_path, EXAMPLES / "load-forecast-en" / "results.json", tmp_path / "r", annotate=False, target=0.2, chapter_target=0.4,
                                   previous=Path(before["summaryPath"]), allow_partial=True, second=[write(tmp_path / "s.json", second)])
    assert out["reportLanguage"] == "en" and out["delta"] and out["revisionPlan"] and not out["pdfError"]
    page, pdf = body_of(out["htmlPath"]), pdf_text(out["pdfPath"])
    assert not CJK.search(Path(out["htmlPath"]).read_text(encoding="utf-8")) and not CJK.search(pdf)
    for text in (page, pdf):
        flat = re.sub(r"\s+", " ", text)
        assert "The same model, judged twice" in flat and "not a second opinion" in flat and "Not judged the second time" in flat and "5 of 8 passages" in flat
    chinese = ai_check.generate_report(scan_path, EXAMPLES / "load-forecast-en" / "results.json", tmp_path / "zh", annotate=False, lang="zh", second=[tmp_path / "s.json"])
    assert "同一个模型判断两次的对比" in body_of(chinese["htmlPath"])


def test_word_comments_and_the_annotate_command(tmp_path, capsys):
    from docx import Document

    document = Document()
    document.add_heading("第1章 测点布置", 1)
    for index in range(3):
        document.add_paragraph(PARAGRAPH.format(n=index + 11))
    document.save(tmp_path / "paper.docx")
    scan = ai_check.scan_docx(tmp_path / "paper.docx", max_chars=70)
    scan_path = write(tmp_path / "scan.json", scan)
    first, second = write(tmp_path / "first.json", results([0.8, 0.5, 0.6])), write(tmp_path / "second.json", results([0.62, 0.12, None], "DeepSeek", "别的理由"))
    out = ai_check.generate_report(scan_path, first, tmp_path / "report", second=[second])
    texts = [comment.text for comment in Document(out["annotatedDocxPath"]).comments]
    assert "第二次判断（DeepSeek）：参考值 62.0%，也标出了" in texts[0] and "第二次判断（DeepSeek）：参考值 12.0%，没有标出" in texts[1] and "第二次没有判断这一段" in texts[2]
    assert ai_check.main(["annotate", str(scan_path), str(first), "--out", str(tmp_path / "a.docx"), "--second", str(second)]) == 0
    assert [comment.text for comment in Document(str(tmp_path / "a.docx")).comments] == texts
    assert ai_check.main(["annotate", str(scan_path), str(first), "--out", str(tmp_path / "b.docx")]) == 0
    assert not any("第二次" in comment.text for comment in Document(str(tmp_path / "b.docx")).comments)


def test_report_command_names_what_is_missing(paper, capsys):
    _scan, scan_path, folder = paper
    first = write(folder / "first.json", results([0.8, 0.3, 0.1, 0.6, 0.05, 0.2]))
    write(folder / "replies" / "reply-01.txt", '{"judge": "Kimi", "results": [{"chunkId": "chunk-0001", "aigcValue": 0.4, "reason": "空"}, {"chunkId": "chunk-0002", "aigcValue": "偏高", "reason": "空"}]}')
    code = ai_check.main(["report", str(scan_path), str(first), "--second", str(folder / "replies"), "--out-dir", str(folder / "r"), "--no-annotate"])
    printed = capsys.readouterr()
    assert code == 0 and "第二次判断缺 5 段：chunk-0002" in printed.err and "chunk-0002 = 偏高 (reply-01.txt)" in printed.err
    assert json.loads(printed.out)["secondOpinion"]["disagreementCount"] == 1
    assert ai_check.main(["report", str(scan_path), str(first), "--second", str(folder / "nothing-here.txt"), "--out-dir", str(folder / "r2")]) == 1


def test_a_second_judgment_can_be_carried_to_a_new_version(paper):
    """Re-check: the saved second answers go through the normal --previous-results."""
    scan, _path, folder = paper
    out = report(paper, results([0.8, 0.3, 0.1, 0.6, 0.05, 0.2]), results([0.7, 0.3, 0.1, 0.6, 0.05, 0.2], "模型乙", "别的理由"))
    text = (folder / "paper.md").read_text(encoding="utf-8").replace("采样间隔为11秒", "采样间隔改成了十一秒半")
    again = ai_check.scan_docx(write(folder / "v2.md", text), max_chars=70, previous=scan, previous_results=json.loads(Path(out["secondOpinion"]["resultsPath"]).read_text(encoding="utf-8")))
    assert again["recheck"]["carriedChunks"] == 5 and len(again["recheck"]["changedChunkIds"]) == 1


# ---------------------------------------------------------------------------- examples


@pytest.mark.parametrize("name, source, limit, rates, shares, passages, mean, largest, listed, title", [
    ("insulator-demo", "thesis.md", 200, (0.3511, 0.3708), (0.4629, 0.5371), (15, 17), 0.083, 0.2, 4, "第二意见：两次判断对比"),
    ("load-forecast-en", "paper.md", 900, (0.521, 0.4367), (0.8327, 0.1673), (6, 2), 0.095, 0.24, 2, "Second opinion: two judgments compared"),
])
def test_the_example_numbers_in_the_docs(name, source, limit, rates, shares, passages, mean, largest, listed, title, tmp_path):
    folder = EXAMPLES / name
    scan_path = write(tmp_path / "scan.json", ai_check.scan_docx(folder / source, max_chars=limit))
    out = ai_check.generate_report(scan_path, folder / "results.json", tmp_path / "r", annotate=False, second=[folder / "results-second.json"])
    block = out["secondOpinion"]
    assert (block["rates"]["first"]["aiRate"], block["rates"]["second"]["aiRate"]) == rates and block["meanAbsoluteDifference"] == mean
    assert (block["shares"]["both"], block["shares"]["neither"]) == shares and (block["passages"]["both"], block["passages"]["neither"]) == passages
    assert block["passages"]["onlyFirst"] == block["passages"]["onlySecond"] == 0 and block["coverage"]["complete"] and "warnings" not in block
    assert abs(block["disagreements"][0]["difference"]) == largest and len(block["disagreements"]) == listed
    assert block["judges"]["second"] == "claude-sonnet-5-6" and not block["sameJudge"] and block["sameFamily"] == "Claude" and title in body_of(out["htmlPath"])


# ---------------------------------------------------------------------------- controls in the HTML report


def tools_of(page):
    return json.loads(re.search(r'<script type="application/json" id="ai-check-tools">(.*?)</script>', page, re.S).group(1))


def test_controls_are_built_by_the_script_only(paper):
    out = report(paper, results([0.8, 0.3, 0.1, 0.6, 0.05, 0.2]), None)
    page, plain = Path(out["htmlPath"]).read_text(encoding="utf-8"), body_of(out["htmlPath"])
    data = tools_of(page)
    assert data["key"] == f"ai-check:{ai_check.document_key(paper[0])}" and data["second"] is False and data["text"]["revised"] == "已改"
    # without JavaScript the page is the plain report: no control that does nothing, and nothing about a second judgment
    for control in ("<button", "<input", "已改", "data-second", "第二次", "two-rates"):
        assert control not in plain
    assert plain.count('class="original-text"') == 3 and "two-rates" not in page
    assert not re.search(r'(?:src|href)="(?!#|https://honeymeta\.com/easyidea/")', page) and "http" not in re.sub(r"https://honeymeta\.com/easyidea/", "", page)
    assert "gradient" not in page and "@media print { .tools, .revised, .tools-empty { display: none !important; } }" in page
    assert "@media screen {\n      table.passages tr.is-hidden { display: none; }" in page  # a filter never cuts the printed report


def test_no_controls_without_passages(paper):
    page = Path(report(paper, results([0.1] * 6, reason="具体"), None)["htmlPath"]).read_text(encoding="utf-8")
    assert "<script" not in page and "没有 AIGC 值在 0.30 以上的片段" in page


def test_key_follows_the_text(paper):
    scan = paper[0]
    key = ai_check.document_key(scan)
    assert key == ai_check.document_key(json.loads(json.dumps(scan))) and re.fullmatch(r"[0-9a-f]{8}", key)
    scan["chunks"][0]["textHash"] = "changed"
    assert ai_check.document_key(scan) != key


def test_script_data_cannot_close_the_script_block():
    import html_tools

    with report_lang.using("en"):
        text = html_tools.script("</script><b>", True)
    assert text.count("</script>") == 2 and tools_of(text)["key"] == "ai-check:</script><b>" and tools_of(text)["text"]["progress"] == "{done} of {all} revised"


def test_script_is_valid_javascript(tmp_path):
    import html_tools

    node = shutil.which("node")
    if not node:
        pytest.skip("node is not installed")
    path = write(tmp_path / "tools.js", html_tools.SCRIPT)
    done = subprocess.run([node, "--check", str(path)], capture_output=True, text=True)
    assert done.returncode == 0, done.stderr


def test_skill_description_length():
    text = (ROOT / "ai-check" / "SKILL.md").read_text(encoding="utf-8")
    assert len(re.search(r"^description: (.*)$", text, re.M).group(1)) <= 1024
