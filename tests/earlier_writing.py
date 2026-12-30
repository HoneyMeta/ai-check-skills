"""Fictional earlier writing for the tests: sentences put together from word lists, the same text for the same seed."""
import random

EN_THINGS = ("pump", "valve", "meter", "boiler", "relay", "sensor", "duct", "fan", "chiller", "battery", "feeder", "transformer", "heat exchanger", "motor", "inverter")
EN_PLACES = ("library", "workshop", "greenhouse", "swimming hall", "canteen", "archive", "sports centre", "laboratory", "bakery", "museum", "dairy", "car park")
EN_WHO = ("caretaker", "plant manager", "electrician", "student assistant", "contractor", "night guard", "supplier", "technician")
EN_PLAIN = (
    "The {t} in the {p} was read every {n} minutes for {m} days.",
    "We lost {n} readings when the {w} unplugged the logger by mistake.",
    "After {m} hours the {t} drew {n} watts, which is what the {w} had told us to expect.",
    "The {p} has {n} rooms, and only {m} of them are used in winter.",
    "Table {k} gives the values for the {t}; the {p} is left out because its {t2} was replaced in week {n}.",
    "One {w} kept a paper log, and it agrees with the {t} to within {n} units on {m} of the days we compared.",
    "Nobody knows why the {t2} of the {p} stopped on day {m}.",
    "At {n} degrees the {t} switches off.",
    "The {w} asked us to leave the {t2} alone, so there are no data from the {p} for the last {m} days of the test.",
)
EN_LINKED = (
    "However, the {t} of the {p} needed {n} minutes to settle.",
    "Therefore, we moved the {t2} to the {p} after {m} days and started the count again with the help of the {w}.",
    "Moreover, the {w} checked the {t} on {m} mornings.",
    "Thus, the {n} values from the {p} are not used.",
    "Hence, a second {t2} was mounted next to the {t}, about {n} centimetres above the floor of the {p}.",
)
ZH_THINGS = ("水泵", "阀门", "电表", "锅炉", "继电器", "传感器", "风机", "冷水机", "蓄电池", "变压器", "换热器", "电机", "逆变器", "流量计")
ZH_PLACES = ("图书馆", "车间", "温室", "游泳馆", "食堂", "档案室", "体育馆", "实验楼", "面包房", "博物馆", "停车场", "宿舍楼")
ZH_WHO = ("管理员", "值班师傅", "电工", "学生助理", "施工队", "供应商", "技术员", "保安")
ZH_PLAIN = (
    "{p}的{t}每 {n} 分钟读一次数，连续读了 {m} 天。",
    "{w}误拔了记录仪的插头，丢了 {n} 条数据。",
    "运行 {m} 小时以后，{t}的功率是 {n} 瓦，和{w}事先说的差不多。",
    "{p}一共 {n} 个房间，冬天只用其中 {m} 个。",
    "表 {k} 列出了{t}的数值，{p}没有列入，因为那里的{t2}在第 {n} 周换过一次。",
    "{w}自己记了一本纸质台账，和{t}的读数对过 {m} 天，最多差 {n} 个单位。",
    "第 {m} 天{p}的{t2}停过一次，原因没有查到。",
    "温度到 {n} 度，{t}就自动停机。",
)
ZH_LINKED = (
    "然而，{p}的{t}要 {n} 分钟才稳定下来。",
    "因此，我们在第 {m} 天把{t2}搬到了{p}，请{w}帮忙从头开始计数。",
    "此外，{w}在 {m} 个早上检查过{t}。",
    "同时，{p}的 {n} 个读数没有采用。",
    "进一步检查{t}时，又在离地 {n} 厘米的地方加装了一只{t2}。",
)
ZH_PAIRED = "{p}不仅换了{t}，而且给{t2}加了 {n} 小时的备用电源，{w}每 {m} 天去看一次。"


def earlier_text(lang: str, chars: int, seed: int, linked: float = 0.5) -> str:
    """Markdown with ``chars`` characters or a little more; ``linked`` is the share of the text full of connectors."""
    rnd = random.Random(seed)
    zh = lang == "zh"
    things, places, people = (ZH_THINGS, ZH_PLACES, ZH_WHO) if zh else (EN_THINGS, EN_PLACES, EN_WHO)

    def sentence(templates) -> str:
        first, second = rnd.sample(things, 2)
        return rnd.choice(templates).format(t=first, t2=second, p=rnd.choice(places), w=rnd.choice(people), n=rnd.randint(11, 989), m=rnd.randint(2, 97), k=rnd.randint(1, 9))

    lines, size, number = [f"# {'旧报告' if zh else 'Report'} {seed}", ""], 0, 0
    count, mixed = 0, False
    while size < chars:
        if len(lines) % 24 == 2:
            number += 1
            lines += [f"## {number} {'运行记录' if zh else 'Operation of the'} {rnd.choice(places)}", ""]
        if count % 4 == 0:
            mixed = rnd.random() < linked  # four paragraphs in a row: a Chinese passage holds three or four of these
        count += 1
        sentences = [sentence(ZH_LINKED if zh else EN_LINKED) if mixed and index % 3 else sentence(ZH_PLAIN if zh else EN_PLAIN) for index in range(rnd.randint(7, 10))]
        if zh and rnd.random() < 0.25:
            sentences.append(sentence((ZH_PAIRED,)))
        paragraph = ("" if zh else " ").join(sentences)
        lines += [paragraph, ""]
        size += len("".join(paragraph.split()))
    return "\n".join(lines) + "\n"
