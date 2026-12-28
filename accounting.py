"""GPT-6 Luna 纯文本 Standard 估算。单价复核日期 2026-12-28。
https://developers.openai.com/api/docs/pricing
https://developers.openai.com/api/docs/guides/prompt-caching
"""

from decimal import Decimal

from experiments import MODEL


def estimated_usd(usage, model=MODEL, tier="default"):
    """返回美元 Decimal。只对本实验可识别的模型和计费档位估算。"""
    if not (model == MODEL or model.startswith(MODEL + "-")):
        return None
    if tier not in (None, "default", "standard") or not usage:
        return None
    i, o = usage.get("input_tokens"), usage.get("output_tokens")
    details = usage.get("input_tokens_details") or {}
    read = details.get("cached_tokens") or 0
    written = details.get("cache_write_tokens") or 0
    ttls = details.get("cache_write_tokens_details") or {}
    long_write = ttls.get("ttl_12h_tokens") or 0
    short_write = ttls.get("ttl_30m_tokens", written - long_write)
    counts = (i, o, read, written, short_write, long_write)
    if any(not isinstance(n, int) or n < 0 for n in counts):
        return None
    plain = i - read - written
    if plain < 0 or short_write + long_write != written:
        return None
    # 四类输入互斥。output_tokens 已含推理 token，不再加一次。
    input_cost = (
        plain * Decimal("0.10")
        + read * Decimal("0.01")
        + short_write * Decimal("0.125")
        + long_write * Decimal("0.25")
    )
    output_cost = o * Decimal("0.50")
    if i > 272_000:
        input_cost *= 2
        output_cost *= Decimal("1.5")
    return (input_cost + output_cost) / 1_000_000


def money(rows):
    if not rows or any(r.get("usd") is None for r in rows):
        return "—"
    return "$" + format(sum(Decimal(r["usd"]) for r in rows), ".9f")
