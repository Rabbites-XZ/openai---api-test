"""学习顺序：先看 hello，再看 manual 和 chain，最后对照 PAIRS。"""

MODEL = "gpt-6-luna"
HELLO = "请用一句中文向 Orbit 团队问好，并保留英文 Hello World。"
QUESTIONS = [
    "我叫小明，买了 5 个苹果。我买了什么水果？",
    "我又买了 3 个，现在一共有几个？",
    "我吃了 2 个，还剩几个？",
    "我送给妹妹 2 个，自己还剩几个？",
    "我叫什么名字？我买了什么水果？现在还剩几个？",
]
# 对照时只改一个字段。它们都是独立请求，不接上一次回复。
SCHEMA = {
    "type": "json_schema",
    "name": "satellite_report",
    "strict": True,
    "schema": {
        "type": "object",
        "properties": {"satellite": {"type": "string"}, "packets": {"type": "integer"}},
        "required": ["satellite", "packets"],
        "additionalProperties": False,
    },
}
PAIRS = [
    (
        "instructions",
        "卫星为什么可以一直绕地球运动？",
        "只用一句中文回答。",
        "只用一句英文回答。",
    ),
    (
        "max_output_tokens",
        "从 1 到 60 依次列出全部整数，用英文逗号分隔。只输出数字和逗号，不要省略。",
        32,
        256,
    ),
    (
        "text",
        "提取卫星名和数据包数。地面站记录显示，卫星青禾收到 3 个数据包。",
        {"format": {"type": "text"}},
        {"format": SCHEMA},
    ),
]
COUNTS = {
    "hello": 1,
    "manual": len(QUESTIONS),
    "chain": len(QUESTIONS),
    "compare": 2 * len(PAIRS),
}


def request_for(group, rows):
    """rows 只含当前实验已完成的轮次。返回下一次请求的参数。"""
    i = len(rows)
    args = {
        "model": MODEL,
        "store": False,
        "stream": False,
        "service_tier": "default",
        "max_output_tokens": 160,
        "reasoning": {"effort": "none"},
    }
    if group == "hello":
        args["input"] = HELLO
    elif group in ("manual", "chain"):
        # previous_response_id 不会沿用上一轮 instructions，所以每轮都明确传入。
        args["instructions"] = "请根据对话内容，用一句简短的中文回答。"
        if group == "manual":
            # 这里只用纯文本，不涉及工具结果或需要保留的推理项。
            history = []
            for j, row in enumerate(rows):
                history.append({"role": "user", "content": QUESTIONS[j]})
                history.append({"role": "assistant", "content": row["answer"]})
            history.append({"role": "user", "content": QUESTIONS[i]})
            args["input"] = history
        else:
            args["store"] = True
            args["input"] = QUESTIONS[i]
            if rows:
                args["previous_response_id"] = rows[-1]["id"]
    elif group == "compare":
        field, prompt, before, after = PAIRS[i // 2]
        args["input"] = prompt
        args[field] = (before, after)[i % 2]
    else:
        raise ValueError("未知实验")
    return args


def ask(client, group, rows):
    # 所有实验都走同一个入口。Hello World 只发一次请求。
    args = request_for(group, rows)
    response = client.responses.create(**args)
    return response
