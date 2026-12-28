"""从本地记录生成可编辑的飞书导入稿。本模块不发任何网络请求。"""

import json
from pathlib import Path

from docx import Document
from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.opc.constants import RELATIONSHIP_TYPE as RT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

from accounting import money
from experiments import COUNTS, HELLO, MODEL, QUESTIONS

ROOT = Path(__file__).resolve().parent
BLUE = "183958"
GRAY = "435B6B"


def node(tag, **attrs):
    x = OxmlElement("w:" + tag)
    for k, v in attrs.items():
        x.set(qn("w:" + k), str(v))
    return x


def run(p, text, size=10.5, bold=False, color="202D39"):
    r = p.add_run(str(text))
    r.font.name = "Calibri"
    r.font.size = Pt(size)
    r.font.bold = bold
    r.font.color.rgb = RGBColor.from_string(color)
    r._element.rPr.rFonts.set(qn("w:eastAsia"), "Noto Sans CJK SC")
    return r


def para(d, text, small=False, bold=False):
    p = d.add_paragraph()
    p.paragraph_format.space_after = Pt(5)
    p.paragraph_format.line_spacing = Pt(14.5 if small else 16.5)
    run(p, text, 9.5 if small else 10.5, bold, GRAY if small else "202D39")
    return p


def heading(d, text, level=2):
    p = d.add_paragraph(style=["Title", "Heading 1", "Heading 2"][level])
    f = p.paragraph_format
    f.keep_with_next = True
    f.space_before = Pt(9 if level == 2 else 0)
    f.space_after = Pt(6 if level == 2 else 9)
    f.line_spacing = Pt([32, 27, 20][level])
    if level == 1:
        f.page_break_before = True
    run(p, text, [22, 18, 13][level], True, "000000")


def table(d, heads, rows, widths, small=False):
    t = d.add_table(rows=0, cols=len(widths))
    t.autofit = False
    for c, w in zip(t.columns, widths, strict=False):
        c.width = Cm(w)
    b = node("tblBorders")
    for side in ("top", "bottom", "left", "right", "insideH", "insideV"):
        b.append(node(side, val="single", sz=5, color="D9D9D9"))
    t._tbl.tblPr.append(b)
    m = node("tblCellMar")
    for side, w in [("top", 53), ("bottom", 53), ("left", 85), ("right", 85)]:
        m.append(node(side, w=w, type="dxa"))
    t._tbl.tblPr.append(m)
    for n, values in enumerate([heads, *rows]):
        row = t.add_row()
        props = row._tr.get_or_add_trPr()
        props.append(node("cantSplit"))
        if not n:
            props.append(node("tblHeader"))
        for c, w, v in zip(row.cells, widths, values, strict=False):
            c.width = Cm(w)
            c.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
            bg = BLUE if n == 0 else ("FFFFFF" if n % 2 else "F2F6FA")
            c._tc.get_or_add_tcPr().append(node("shd", fill=bg))
            p = c.paragraphs[0]
            p.paragraph_format.space_after = Pt(0)
            p.paragraph_format.line_spacing = Pt(13.4 if small else 14.5)
            run(p, v, 9.1 if small else 9.75, n == 0, "FFFFFF" if n == 0 else "1B2D40")


def setup():
    d = Document()
    s = d.sections[0]
    s.page_width = Cm(21)
    s.page_height = Cm(29.7)
    s.left_margin = s.right_margin = Cm(1.85)
    s.top_margin = Cm(2.05)
    s.bottom_margin = Cm(1.9)
    s.header_distance = s.footer_distance = Cm(0.85)
    d.core_properties.title = "Orbit 的 OpenAI Responses API 实验记录"
    d.core_properties.author = "Orbit"
    for name in ("Normal", "Title", "Heading 1", "Heading 2"):
        style = d.styles[name]
        style.font.name = "Calibri"
        style.font.color.rgb = RGBColor.from_string("000000")
        style.font.size = Pt(10.5)
        for x in style.element.xpath("./w:pPr/w:pBdr"):
            x.getparent().remove(x)
    h = s.header.paragraphs[0]
    run(
        h,
        "ORBIT     /     PYTHON     +     OPENAI   RESPONSES   API",
        9,
        True,
        "000000",
    )
    p = s.footer.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    run(p, "Orbit     •     Python 实验记录       /       ", 9, False, GRAY)
    p._p.append(node("fldSimple", instr="PAGE"))
    return d


def abridge(value, n=50):
    value = " ".join(value.split())
    return value if len(value) <= n else value[: n - 1] + "…"


def intro(d, data):
    done = sum(len(data[g]) for g in COUNTS)
    heading(d, "Orbit 的 OpenAI Responses API 实验记录", 0)
    para(
        d,
        "聊到第 5 轮，模型还记得我叫什么、买了什么、还剩几个吗？本实验用 Python 分别发送完整问答和上轮响应 ID，逐轮核对回答、token 用量及费用。",
    )
    para(
        d,
        f"模型  {MODEL}     /     已记录  {done} / 17  次请求     /     官方资料核对日期  2026 年 12 月 28 日",
        True,
        True,
    )
    heading(d, "第一条请求")
    para(
        d,
        "程序从本地 .env 读取密钥，用 client.responses.create 提问并打印 response.output_text。",
    )
    r = data["hello"][0] if data["hello"] else None
    table(
        d,
        ["Hello World", "请求和运行结果"],
        [
            ["输入", HELLO],
            [
                "模型回复",
                abridge(r["answer"], 105) if r else "待在本地运行 hello 后填入",
            ],
            [
                "状态与用量",
                f"{r['status']}    输入 {r['usage'].get('input_tokens', '—')}    输出 {r['usage'].get('output_tokens', '—')}    估算 {money([r])}"
                if r
                else "尚无实测数据",
            ],
        ],
        [3.6, 13.7],
    )
    heading(d, "两种方法如何延续对话")
    table(
        d,
        ["比较项", "手动发送历史", "引用上轮响应"],
        [
            [
                "每轮发送",
                "已选的问答加上本轮问题。",
                "首轮只发问题，后续加上上轮 ID。",
            ],
            [
                "保存方式",
                "程序保留问答，设置 store=False。",
                "设置 store=True，记录上轮的 id。",
            ],
            [
                "适用场景",
                "要删去某轮、摘要压缩或自己管理聊天记录。",
                "允许服务端存储时，适合连续追问。",
            ],
            [
                "主要限制",
                "历史增长会扩大请求体，漏发会丢失上下文。",
                "上轮响应必须可访问。请求体变短，历史输入仍会计费。",
            ],
        ],
        [2.8, 7.15, 7.35],
    )
    heading(d, "小明买苹果的五轮对话")
    expected = [
        "苹果。第一轮还给出了姓名和起始数量。",
        "8 个。原有 5 个，又买了 3 个。",
        "6 个。从 8 个里减去吃掉的 2 个。",
        "4 个。从 6 个里减去送给妹妹的 2 个。",
        "小明，苹果，还剩 4 个。",
    ]
    table(
        d,
        ["轮次", "发送给模型的问题", "参考答案和计算过程"],
        [
            [str(i), question, answer]
            for i, (question, answer) in enumerate(
                zip(QUESTIONS, expected, strict=True), 1
            )
        ],
        [1.45, 8.55, 7.30],
        True,
    )
    para(
        d,
        "最后一问需要记住第一轮的姓名、水果和第四轮的剩余数量。两组实际回答见逐轮记录。",
        True,
    )


def fields(d, data):
    heading(d, "请求和返回字段", 1)
    para(
        d,
        "以下说明依据 OpenAI 官方文档。两组五轮对话使用相同的 instructions，均将 reasoning.effort 设为 none。",
    )
    heading(d, "发送给模型的 12 个字段")
    table(
        d,
        ["请求字段", "它控制什么", "何时使用"],
        [
            ["model", "选择接收请求的模型。", "本实验用 gpt-6-luna 完成短文本任务。"],
            [
                "input",
                "本轮问题或按顺序排列的消息。",
                "单次提问可用字符串，手动对话传消息列表。",
            ],
            [
                "instructions",
                "规定任务、语言与输出要求。",
                "引用上轮 ID 时需重发固定指令。",
            ],
            [
                "max_output_tokens",
                "限制输出量，含推理 token。",
                "控制耗时和费用。太小可能导致 incomplete。",
            ],
            [
                "temperature",
                "调节随机性，较低时用词更集中。",
                "需要比较回答变化时使用。先确认模型和推理设置支持。",
            ],
            [
                "top_p",
                "按累计概率筛选候选词元。",
                "想控制采样范围时使用。通常只调它或 temperature 其中一个。",
            ],
            [
                "reasoning",
                "通过 effort 设置推理投入。",
                "复杂题可调高投入，再比较用量。",
            ],
            [
                "text",
                "设置回复格式或详细程度。",
                "人读用 text，供程序解析时可用 text.format 设置 JSON Schema。",
            ],
            [
                "tools",
                "声明可供模型调用的工具。",
                "需要检索或让应用执行函数时使用。",
            ],
            [
                "stream",
                "决定是否逐个接收生成事件。",
                "逐段显示用 true，一次返回用 false。",
            ],
            [
                "store",
                "控制响应是否保存供后续 API 取用。",
                "本实验仅 ID 组传 true。false 不等于所有平台日志都不保留。",
            ],
            [
                "previous_response_id",
                "引用上一轮响应的 id。",
                "每轮更新，无需再传同一段历史。",
            ],
        ],
        [4.25, 5.65, 7.4],
        True,
    )
    heading(d, "先检查状态再读取回复")
    table(
        d,
        ["返回字段", "我会怎样使用"],
        [
            ["id", "标识这一次响应。ID 对话下一轮要用它，本地记录不公开完整 ID。"],
            [
                "status",
                "先检查 completed、incomplete 或 failed。输出不完整时再查 incomplete_details。",
            ],
            [
                "output",
                "包含消息、工具调用等不同项目。纯文本任务可用 Python SDK 的 output_text 汇总正文。",
            ],
            ["usage", "查看本次输入、输出、总量以及缓存、推理明细。不同类型单价不同。"],
        ],
        [4.25, 13.05],
        True,
    )
    para(
        d,
        "仅查阅文档的功能包括采样参数、实际工具调用和流式事件。本流程没有发出带 temperature 或 top_p 的请求，也没有启用工具或流式回复。",
        True,
    )


def recorded(d, data):
    heading(d, "逐轮回复和用量", 1)
    groups = (("manual", "手动"), ("chain", "引用"))
    para(
        d,
        "两组分别从空对话开始，用相同的 5 个问题。输入和输出列来自该轮 usage，总量读取 total_tokens。金额按美元估算。破折号表示尚无可核对的数据。",
    )
    lines = []
    for key, name in groups:
        for j in range(len(QUESTIONS)):
            r = data[key][j] if len(data[key]) > j else None
            u = r["usage"] if r else {}
            lines.append(
                [
                    f"{name} {j + 1}",
                    abridge(r["answer"], 26) if r else "待运行",
                    *(u.get(k + "_tokens", "—") for k in ("input", "output", "total")),
                    money([r]) if r else "—",
                ]
            )
    table(
        d,
        ["组别", "模型回复节选", "输入", "输出", "总量", "估算美元"],
        lines,
        [2.05, 6.05, 1.65, 1.65, 1.9, 4],
    )
    heading(d, "五轮合计")

    def total(rs, k):
        return (
            sum(r["usage"][k] for r in rs)
            if len(rs) == 5 and all(k in r["usage"] for r in rs)
            else "—"
        )

    table(
        d,
        ["方式", "输入 token", "输出 token", "总 token", "估算美元"],
        [
            [
                label,
                *(total(data[k], x + "_tokens") for x in ("input", "output", "total")),
                money(data[k]) if len(data[k]) == 5 else "—",
            ]
            for k, label in (("manual", "手动历史"), ("chain", "引用 ID"))
        ],
        [3.5, 3.1, 3.1, 3.2, 4.4],
    )
    a, b = [total(data[k], "input_tokens") for k, _ in groups]
    if isinstance(a, int) and isinstance(b, int):
        diff = b - a
        note = (
            f"本次 ID 组比手动组多用 {diff} 个输入 token。"
            if diff > 0
            else (
                f"本次 ID 组比手动组少用 {-diff} 个输入 token。"
                if diff < 0
                else "本次两组的输入 token 数相同。"
            )
        )
        para(
            d,
            note + "各轮回答可能不同。只凭这一组结果不能判断哪种方式长期更省钱。",
            True,
        )
    else:
        para(
            d,
            "两组各完成五轮后，比较累计输入量和第 5 轮的回答。请求体更小不代表模型处理的上下文更短。",
            True,
        )
    heading(d, "如何从 usage 估算费用")
    para(
        d,
        "按 GPT-6 Luna 标准文本短请求计价。每 100 万 token 的美元单价为普通输入 0.10、缓存读取 0.01、30 分钟写入 0.125、12 小时写入 0.25、输出 0.50。",
    )
    para(
        d,
        "普通输入量等于输入总量减去缓存读取和写入量。将这四类输入和输出分别乘以对应单价，求和后除以 1,000,000。输出已经包含推理 token，不重复加算。",
    )
    para(
        d,
        "举例说明，100 个普通输入和 20 个输出、没有缓存时，费用为 0.000020 美元。此例是手算演示。缓存明细未返回时按无缓存估算，未细分的写入按默认 30 分钟估算。实际费用以平台账单为准。",
        True,
    )
    all_rows = [r for k in COUNTS for r in data[k]] + data.get("partial", [])
    para(
        d,
        f"全部已记录响应的费用估算    {money(all_rows)}    ·    含首次请求及字段对照，不含没有返回用量的失败请求。",
        True,
        True,
    )


def compare(d, data):
    heading(d, "三个字段的对照实验", 1)
    para(
        d,
        "每组发出两个独立请求，使用同一条输入，只改变标题中的字段。下方按记录展示回复和输出 token，完整回答保存在本地。单次对照只说明本次观察。",
    )
    details = [
        (
            "instructions",
            "卫星为什么可以一直绕地球运动？",
            "一句中文",
            "一句英文",
            "比较回答语言和核心解释是否一致。",
        ),
        (
            "max_output_tokens",
            "依次列出 1 至 60 的所有整数，用英文逗号分隔。",
            "32",
            "256",
            "观察是否输出到 60。若因上限而提前停止，检查 incomplete_details.reason。",
        ),
        (
            "text",
            "提取青禾卫星收到 3 个数据包这条记录中的名称和数量。",
            "普通文本",
            "严格 JSON Schema",
            "比较自然语言和 JSON，检查 satellite 是否为青禾，packets 是否为整数 3。",
        ),
    ]
    for n, (field, prompt, a, b, tip) in enumerate(details):
        heading(d, field)
        para(d, prompt)
        segment = data["compare"][2 * n : 2 * n + 2]
        cells = []
        for j, setting in enumerate([a, b]):
            r = segment[j] if j < len(segment) else None
            cells.append(
                [
                    ("A  " if j == 0 else "B  ") + setting,
                    r["status"] if r else "—",
                    r["usage"].get("output_tokens", "—") if r else "—",
                    (abridge(r["answer"], 59) or "无可见文本") if r else "待运行",
                ]
            )
        table(
            d, ["条件", "状态", "输出量", "回答节选"], cells, [4.2, 2.8, 1.9, 8.4], True
        )
        if len(segment) == 2:
            if n == 1:

                def reaches_end(r):
                    return (
                        "完整"
                        if r["answer"].replace(" ", "").strip()
                        == ",".join(str(k) for k in range(1, 61))
                        else "未严格列全"
                    )

                tip = f"逐项核对 1 至 60 并忽略空格，A 组{reaches_end(segment[0])}，B 组{reaches_end(segment[1])}。"
            elif n == 2:
                try:
                    obj = json.loads(segment[1]["answer"])
                    ok = (
                        obj == {"satellite": "青禾", "packets": 3}
                        and type(obj["packets"]) is int
                    )
                except (ValueError, TypeError, KeyError):
                    ok = False
                tip = (
                    "B 组已通过 JSON 解析，卫星名和整数包数均符合原记录。"
                    if ok
                    else "B 组未通过预期的 JSON 字段值检查，请核对原回复。"
                )
            else:
                a_text, b_text = (r["answer"] for r in segment)

                def chinese(s):
                    return any("一" <= c <= "龥" for c in s)

                tip = (
                    "A 组含有汉字，B 组含英文字母且没有汉字，符合本次语言切换的预期。"
                    if chinese(a_text)
                    and not chinese(b_text)
                    and any(c.isascii() and c.isalpha() for c in b_text)
                    else "语言特征与预期不完全一致，请核对两条实际回答。"
                )
        para(d, tip, True)
    heading(d, "实际遇到的问题")
    if data["errors"]:
        for when, group, n, title, hint in data["errors"][-3:]:
            para(
                d,
                f"{when[:16].replace('T', ' ')}   {group} 第 {n} 次请求遇到{title}。建议排查方式为{hint}",
                True,
            )
        para(
            d,
            "待补充我实际采取的操作和复测结果。以上为最近三条以内的记录和排查建议。",
            True,
        )
    elif any(data[k] for k in COUNTS):
        para(
            d,
            "本次已保存的记录中没有意外的请求错误。若遇到本地配置问题，请补记实际操作和复测结果。",
        )
    else:
        para(
            d,
            "还没有本地 API 记录。实测后写明报错发生在哪一步、采取了什么操作以及重试结果。",
        )
    para(
        d,
        "小输出上限可能触发 incomplete，这是预设实验。更多错误说明见 README。",
        True,
    )


def link(p, label, url):
    h = node("hyperlink")
    h.set(qn("r:id"), p.part.relate_to(url, RT.HYPERLINK, is_external=True))
    r = run(p, label, 9.5, False, "145B82")
    r.underline = True
    h.append(r._r)
    p._p.append(h)


def evidence(d, data):
    three = all(
        (ROOT / "screenshots" / (g + ".png")).is_file() and len(data[g]) == COUNTS[g]
        for g in ("hello", "manual", "chain")
    )
    heading(d, "运行截图" if three else "运行证据和资料来源", 1)
    para(
        d,
        "运行截图只展示命令、问题、模型回复与用量。请先检查图片没有密钥、账户信息或其他私人内容。",
    )
    for key, caption in [
        ("hello", "Hello World"),
        ("manual", "手动拼接历史的五轮对话"),
        ("chain", "引用上轮响应的五轮对话"),
    ]:
        heading(d, caption)
        path = ROOT / "screenshots" / (key + ".png")
        if path.is_file() and len(data[key]) == COUNTS[key]:
            p = d.add_paragraph()
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            pic = p.add_run().add_picture(str(path), width=Cm(16.8))
            limit = (
                Cm(4.0 if key == "hello" else 6.8)
                if three
                else Cm(3.4 if key == "hello" else 5.25)
            )
            if pic.height > limit:
                pic.width = round(pic.width * limit / pic.height)
                pic.height = limit
        else:
            para(
                d,
                f"在此处插入运行截图。用 uv run lab.py show {key} 回看已保存的结果。",
                True,
            )
    heading(d, "验证范围和资料来源" if three else "验证范围", 1 if three else 2)
    if three:
        rows = []
        for k, topic in [
            ("hello", "一次问候"),
            ("manual", "手动发送历史"),
            ("chain", "引用上轮响应"),
            ("compare", "三个字段对照"),
        ]:
            rs = data[k]
            rows.append(
                [
                    topic,
                    f"{len(rs)} / {COUNTS[k]}",
                    rs[0]["time"][:16].replace("T", " ") if rs else "—",
                    money(rs),
                ]
            )
        table(
            d,
            ["实测范围", "已记录次数", "首次运行时间", "估算美元"],
            rows,
            [4.4, 3.15, 5.45, 4.3],
        )
        heading(d, "实测记录与文档说明")
    ran = [
        label
        for k, label in [
            ("hello", "首次调用"),
            ("manual", "手动历史"),
            ("chain", "引用 ID"),
            ("compare", "三个字段对照"),
        ]
        if len(data[k]) == COUNTS[k]
    ]
    para(
        d,
        "有完整本地记录的项目为" + "、".join(ran) + "。"
        if ran
        else "当前没有完成的 API 实验。手算示例、测试夹具和预期结果均不计入实测。",
    )
    para(
        d,
        "官方资料用于核对字段含义、模型支持、计价及错误处理。离线测试仅检查程序逻辑。未测试真实的工具调用、流式返回或采样参数变化。",
        True,
    )
    if three:
        heading(d, "复核方法")
        para(
            d,
            "通过命令 uv run lab.py show 回看记录，对照 usage.csv 中的输入、输出及总量。核对第 5 轮是否答对了姓名（小明）、水果（苹果）和剩余数量（4 个）。",
        )
        para(
            d,
            "程序使用 Python 版 OpenAI SDK。运行 uv run python -m unittest discover -s tests -v 只验证本地逻辑，不发起付费请求。",
        )
    heading(d, "OpenAI 官方资料")
    base = "https://developers.openai.com/api/"
    for items in [
        [
            ("Python 快速开始", base + "docs/quickstart"),
            (
                "Responses 字段参考",
                base + "reference/python/resources/responses/methods/create",
            ),
            ("对话状态", base + "docs/guides/conversation-state"),
        ],
        [
            ("GPT-6 Luna", base + "docs/models/gpt-6-luna"),
            ("API 价格", base + "docs/pricing"),
            ("缓存读写", base + "docs/guides/prompt-caching"),
            ("数据留存", base + "docs/guides/your-data"),
        ],
        [
            ("结构化输出", base + "docs/guides/structured-outputs"),
            ("流式输出", base + "docs/guides/streaming-responses"),
            ("错误码", base + "docs/guides/error-codes"),
            (
                "预付费设置",
                "https://help.openai.com/en/articles/8264644-setting-up-and-managing-prepaid-api-billing",
            ),
        ],
    ]:
        p = d.add_paragraph()
        p.paragraph_format.space_after = Pt(4)
        for i, (title, url) in enumerate(items):
            if i:
                run(p, "     /     ", 9, False, GRAY)
            link(p, title, url)
    heading(d, "代码仓库")
    para(d, "在飞书中补充个人 GitHub 仓库链接。")


def make_report(data, path):
    d = setup()
    for section in (intro, fields, recorded, compare, evidence):
        section(d, data)
    d.save(str(path))
