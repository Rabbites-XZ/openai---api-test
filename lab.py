"""uv run lab.py hello 先试一次。换题后可用 uv run lab.py repair 归档旧对话。"""

import argparse
import csv
import json
import logging
import os
import re
import shutil
import tempfile
from datetime import datetime
from pathlib import Path

from accounting import estimated_usd, money
from experiments import COUNTS, HELLO, MODEL, PAIRS, QUESTIONS, ask, request_for

ROOT = Path(__file__).resolve().parent
RESULTS = ROOT / "results"
CHATS = ("manual", "chain")
TITLES = {
    "hello": "Hello World",
    "manual": "手动发送历史",
    "chain": "previous_response_id",
    "compare": "三组字段对照",
}


def read_state():
    p = RESULTS / "session.json"
    if p.exists():
        return json.loads(p.read_text(encoding="utf-8"))
    return {"model": MODEL, "errors": [], **{name: [] for name in COUNTS}}


def now():
    return datetime.now().astimezone().isoformat(timespec="seconds")


def chat_plan(group):
    """记住整套问题和请求设置。只存首次请求的固定部分，不含密钥和响应 ID。"""
    settings = request_for(group, [])
    settings.pop("input")
    return {"questions": list(QUESTIONS), "settings": settings}


def needs_archive(data, group):
    if group not in CHATS:
        return False
    recorded = (
        data[group]
        or any(row.get("group") == group for row in data.get("partial", []))
        or any(err[1] == group for err in data.get("errors", []))
    )
    saved = data.get("chat_plans", {}).get(group)
    return bool(recorded) and (
        saved != chat_plan(group) or len(data[group]) > len(QUESTIONS)
    )


def repair(data, groups):
    """只归档题目发生变化或没有记录原题的对话。保留其他任务及其使用量。"""
    stale = [g for g in groups if needs_archive(data, g)]
    if not stale:
        print("所选对话没有需要归档的旧记录。未改动文件，未调用 API。")
        return

    root = RESULTS / "backups"
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S-")
    backup = Path(tempfile.mkdtemp(prefix=stamp, dir=root))
    print(f"备份位置  results/backups/{backup.name}/")
    for name in ("session.json", "usage.csv"):
        src = RESULTS / name
        if src.is_file():
            shutil.copy2(src, backup / name)

    # 避免报告自动插入旧截图，保留 hello 和其他组的截图。
    for group in stale:
        screenshot = ROOT / "screenshots" / f"{group}.png"
        if screenshot.is_file():
            (backup / "screenshots").mkdir(exist_ok=True)
            shutil.move(screenshot, backup / "screenshots" / screenshot.name)
    report = RESULTS / "Orbit-Responses.docx"
    if report.is_file():
        shutil.move(report, backup / report.name)

    for group in stale:
        data[group] = []
        data.setdefault("chat_plans", {}).pop(group, None)
    if "partial" in data:
        data["partial"] = [r for r in data["partial"] if r.get("group") not in stale]
    data["errors"] = [e for e in data.get("errors", []) if e[1] not in stale]
    save(data)
    print("已归档旧对话  " + "、".join(stale))
    print("保留了 Hello World 和参数对照记录。未调用 API。")
    for group in stale:
        print(f"重新运行  uv run lab.py {group}")


def save(data):
    # 每次响应后落盘，中断再启动时跳过已完成的轮次。
    RESULTS.mkdir(mode=0o700, exist_ok=True)
    tmp = RESULTS / ".session.tmp"
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(RESULTS / "session.json")
    with (RESULTS / "usage.csv").open("w", encoding="utf-8-sig", newline="") as f:
        out = csv.writer(f)
        out.writerow(
            [
                "group",
                "round",
                "time",
                "model",
                "status",
                "input_tokens",
                "cached_tokens",
                "cache_write_tokens",
                "output_tokens",
                "reasoning_tokens",
                "total_tokens",
                "estimated_usd",
            ]
        )
        for name in COUNTS:
            for i, r in enumerate(data[name], 1):
                u = r["usage"]
                d = u.get("input_tokens_details") or {}
                out.writerow(
                    [
                        name,
                        i,
                        r["time"],
                        r["model"],
                        r["status"],
                        u.get("input_tokens"),
                        d.get("cached_tokens"),
                        d.get("cache_write_tokens"),
                        u.get("output_tokens"),
                        (u.get("output_tokens_details") or {}).get("reasoning_tokens"),
                        u.get("total_tokens"),
                        r["usd"],
                    ]
                )


def safe_error(exc):
    # 不打印原始异常、响应体、请求头或 API Key。
    code = getattr(exc, "code", None)
    status = getattr(exc, "status_code", None)
    if code in {
        "insufficient_quota",
        "credit_balance_exhausted",
        "organization_spend_limit_exceeded",
        "project_spend_limit_exceeded",
    }:
        return "额度或预算不足", "在平台核对项目余额与预算，确认后再继续。"
    if code == "previous_response_not_found":
        return (
            "上轮 ID 无法使用",
            "确认项目和存储权限，若记录已过期，请归档本次结果后重做。",
        )
    cases = {
        400: "核对请求字段、模型兼容性及上一条响应是否仍可读取。",
        401: "核对本地 .env 的密钥与所属项目，确认密钥未失效。",
        403: "核对项目权限、模型访问权和存储策略。",
        404: "检查模型可用性和上轮响应 ID 是否仍有效。",
        429: "检查余额和速率限制，若为限流，等待后再运行。",
    }
    if isinstance(status, int):
        return f"HTTP {status}", cases.get(
            status, "核对服务状态，检查平台用量后再重试。"
        )
    if type(exc).__name__ in ("APITimeoutError", "APIConnectionError"):
        return "连接失败或超时", "检查网络和代理，先查看用量确认请求是否已计费。"
    return "本地或 SDK 异常", "检查依赖版本和网络设置。请勿分享密钥或完整异常内容。"


def collect(client, group, data):
    from openai import OpenAIError

    if needs_archive(data, group):
        print(f"旧记录与当前题目无法匹配。请先运行 uv run lab.py repair {group}")
        return False
    if group in CHATS:
        data.setdefault("chat_plans", {})[group] = chat_plan(group)
    rows = data[group]
    while len(rows) < COUNTS[group]:
        n = len(rows) + 1
        print(f"请求 {group} {n}/{COUNTS[group]}", flush=True)
        try:
            r = ask(client, group, rows)
        except OpenAIError as exc:
            title, hint = safe_error(exc)
            data["errors"].append([now(), group, n, title, hint])
            save(data)
            print(f"已暂停。{title}。{hint}")
            return False
        usage = r.usage.model_dump(exclude_none=True) if r.usage else {}
        price = estimated_usd(usage, r.model, getattr(r, "service_tier", None))
        reason = getattr(getattr(r, "incomplete_details", None), "reason", None)
        row = {
            "time": now(),
            "model": r.model,
            "id": r.id,
            "status": r.status,
            "reason": reason,
            "answer": r.output_text.strip(),
            "usage": usage,
            "usd": format(price, "f") if price is not None else None,
        }
        # 仅 32 token 对照允许故意截断，不用截断或空白的结果继续对话。
        capped = (
            group == "compare"
            and n == 3
            and r.status == "incomplete"
            and reason == "max_output_tokens"
        )
        if not capped and (r.status != "completed" or not row["answer"]):
            title = "未完成或没有文本"
            hint = "请检查响应状态及输出上限，确认用量后再继续。"
            data["errors"].append([now(), group, n, title, hint])
            data.setdefault("partial", []).append({**row, "group": group, "round": n})
            save(data)
            print(title, hint)
            return False
        rows.append(row)
        save(data)
    return True


def show(group, rows):
    print(f"\n{TITLES[group]}  |  {MODEL}  |  {len(rows)}/{COUNTS[group]}")
    for i, r in enumerate(rows):
        u = r["usage"]
        usage = "  ".join(
            f"{s} {u.get(k + '_tokens', '—')}"
            for s, k in [("输入", "input"), ("输出", "output"), ("合计", "total")]
        )
        answer = " ".join(r["answer"].split()) or "（未生成文本）"
        if group in CHATS:
            print(f"{i + 1}. {QUESTIONS[i]}")
        if group == "compare":
            print(PAIRS[i // 2][0], "AB"[i % 2])
        if group == "hello":
            print("提问", HELLO)
            print("响应", r["id"][:10] + "…", r["status"])
        print("   " + answer)
        print(
            f"   {usage}  {money([r])}"
            + (f"  {r['status']}" if group == "compare" else "")
        )
    if len(rows) > 1:
        print("本组估算", money(rows))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "action", choices=[*COUNTS, "all", "show", "report", "check", "repair"]
    )
    p.add_argument(
        "part", nargs="?", choices=list(COUNTS), help="show 或 repair 后指定实验组"
    )
    args = p.parse_args()
    if args.part and args.action not in ("show", "repair"):
        p.error("只有 show 和 repair 可以加组名")
    data = read_state()
    if args.action == "repair":
        if args.part and args.part not in CHATS:
            p.error("repair 只支持 manual 或 chain")
        repair(data, [args.part] if args.part else CHATS)
        return 0
    # 统计剩余调用次数、回放或生成报告前先核对旧题，避免新题配旧答案。
    if args.action in ("all", "report", "show"):
        groups = [args.part] if args.part else list(COUNTS)
    else:
        groups = [args.action]
    stale = [g for g in groups if needs_archive(data, g)]
    if stale:
        print("以下对话已换题或缺少原题记录，无法继续使用  " + "、".join(stale))
        command = "uv run lab.py repair"
        if len(stale) == 1:
            command += " " + stale[0]
        print(f"请先备份并归档旧对话，运行 {command}")
        print("未调用 API。归档后请重新运行相应的对话。")
        return 1
    if args.action == "report":
        from report import make_report

        RESULTS.mkdir(exist_ok=True)
        make_report(data, RESULTS / "Orbit-Responses.docx")
        print(
            "报告已生成 results/Orbit-Responses.docx。重新生成会覆盖这份文件，请在副本上编辑。"
        )
        return 0
    if args.action == "show":
        for group in groups:
            show(group, data[group])
        return 0

    from dotenv import dotenv_values

    key = (
        dotenv_values(ROOT / ".env", interpolate=False).get("OPENAI_API_KEY") or ""
    ).strip()
    if not key or not key.startswith("sk-") or len(key) < 20 or re.search(r"\s", key):
        print(
            "未找到可用的本地 OPENAI_API_KEY。请在项目根目录的 .env 中设置，勿发送密钥。没有发起请求。"
        )
        return 1
    if args.action == "check":
        print("本地 .env 基本格式检查通过。未调用 API，尚未验证密钥和余额。")
        return 0

    count = sum(COUNTS[g] - len(data[g]) for g in groups)
    print(f"本次最多发出 {count} 个新请求。已有记录直接读取。")
    if count == 0:
        for g in groups:
            show(g, data[g])
        return 0
    os.environ.pop("OPENAI_LOG", None)
    from openai import OpenAI

    logging.disable(logging.CRITICAL)
    with OpenAI(
        api_key=key, base_url="https://api.openai.com/v1", timeout=60, max_retries=0
    ) as client:
        for group in groups:
            if not collect(client, group, data):
                return 1
            show(group, data[group])
    print("逐轮用量已保存到 results/usage.csv。用 uv run lab.py report 生成报告。")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        raise SystemExit("已中断，已记录的轮次会保留。继续前可查看平台用量。") from None
    except (PermissionError, OSError):
        raise SystemExit(
            "文件无法读写。请先关闭打开的报表，并检查 results 目录权限。"
        ) from None
    except json.JSONDecodeError:
        raise SystemExit(
            "无法读取本地记录，先备份 results 后再检查 session.json。"
        ) from None
    except Exception as exc:  # noqa: BLE001 — 最外层不回显可能包含密钥的异常
        raise SystemExit(" ".join(safe_error(exc))) from None
