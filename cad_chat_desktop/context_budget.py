"""上下文预算：估算一条消息列表占多少 token，越界时按整块丢弃最旧的轮次。

这是**客户端自己的估算**，不会把窗口告诉服务端、也不改服务端配置的真实窗口；
它只决定"这一次请求少带一点"。真实的分词器在服务端，这里取的是能对上数的保守口径。
"""

from __future__ import annotations

import json
from typing import Any

from langchain_core.messages import HumanMessage, SystemMessage

# 图片按固定额度算：客户端拿不到服务端分词器，把图片记成 0 token 会让"图越大越不触发预算"，
# 而带图纸截图的正是最容易撑爆的那一类请求。
IMAGE_TOKEN_ESTIMATE = 1024
# 估算口径写进回显里：界面上说的"N token"必须能被复算，不能是个无从对证的数字
METHOD_LABEL = "估算(cjk每字1/其余每4字符1/每张图1024)"


def _is_cjk(ch: str) -> bool:
    """执行_is_cjk相关逻辑。"""

    o = ord(ch)
    return (
        0x3000 <= o <= 0x303F
        or 0x3400 <= o <= 0x4DBF
        or 0x4E00 <= o <= 0x9FFF
        or 0xF900 <= o <= 0xFAFF
        or 0xFF00 <= o <= 0xFFEF
    )


_JSON_CHARS_PER_TOKEN = 2
_TEXT_CHARS_PER_TOKEN = 4


def _looks_structured(text: str) -> bool:
    """执行_looks_structured相关逻辑。"""

    stripped = text.lstrip()
    return bool(stripped) and stripped[0] in "{["


def estimate_text_tokens(text: str) -> int:
    """确定性估算：中日韩一个字算一个 token；其余按内容形状取字符/token 比。

    只保证两件事：字越多估算越大（单调），同样的输入永远算出同样的数（可复算）。
    真实分词在服务端，所以这里偏保守（宁可早触发分段/裁剪，也不要撞 400）。
    """

    if not text:
        return 0
    s = str(text)
    cjk = sum(1 for ch in s if _is_cjk(ch))
    other = len(s) - cjk
    per = _JSON_CHARS_PER_TOKEN if _looks_structured(s) else _TEXT_CHARS_PER_TOKEN
    return cjk + -(-other // per)


def _content_tokens(content: Any) -> int:
    """执行_content_tokens相关逻辑。"""

    if content is None:
        return 0
    if isinstance(content, str):
        return estimate_text_tokens(content)
    if isinstance(content, list):
        total = 0
        for part in content:
            if isinstance(part, dict):
                typ = str(part.get("type") or "")
                if typ in ("image_url", "image_path"):
                    total += IMAGE_TOKEN_ESTIMATE
                else:
                    total += _content_tokens(part.get("text") if typ == "text" else part)
            else:
                total += _content_tokens(part)
        return total
    if isinstance(content, dict):
        return estimate_text_tokens(json.dumps(content, ensure_ascii=False))
    return estimate_text_tokens(str(content))


def estimate_message_tokens(message: Any) -> int:
    """执行_estimate_message_tokens相关逻辑。"""

    total = _content_tokens(getattr(message, "content", None))
    for call in (getattr(message, "tool_calls", None) or []):
        if isinstance(call, dict):
            total += estimate_text_tokens(str(call.get("name") or ""))
            total += _content_tokens(call.get("args"))
        else:
            total += _content_tokens(call)
    return total


def estimate_messages_tokens(messages: list[Any]) -> int:
    """执行_estimate_messages_tokens相关逻辑。"""

    return sum(estimate_message_tokens(m) for m in (messages or []))


def describe_overflow(messages: list[Any], budget: int, error: str, est: int | None = None) -> str:
    """请求被模型服务端以"超出上下文窗口"拒掉时的那句人话。

    取全量之后这条一定会撞到（实测：500 条实体 = 164,507 token > n_ctx 131072）。
    预算守卫只能丢整轮历史，**本轮刚取回的工具结果属于最新一块，按设计不许截断**，
    所以这里不假装能自动救，而是把"谁撑大的、三条出路"说清。
    """

    est = estimate_messages_tokens(messages) if est is None else int(est)
    biggest = ""
    biggest_tokens = 0
    for m in messages:
        if str(getattr(m, "type", "") or "") == "tool":
            t = estimate_message_tokens(m)
            if t > biggest_tokens:
                biggest_tokens = t
                biggest = str(getattr(m, "name", None) or getattr(m, "tool_call_id", "") or "工具结果")
    parts = [
        f"请求被模型服务端拒绝：内容超出它的上下文窗口（{error}）。"
        f"桌面端估算这一份约 {est} token" + (f"，预算 {budget} token" if budget > 0 else "（未设预算）") + "。"
    ]
    if biggest_tokens > 0:
        parts.append(f"最大的一块是本轮的工具结果 {biggest}，估算约 {biggest_tokens} token——它属于当前这一问，裁剪历史救不了它。")
    parts.append(
        "三条出路：①把设置里的「单次取数上限」调小，或让模型加 type/layer 过滤、bounds 分区；"
        "②到模型服务端把上下文窗口（n_ctx）调大；"
        "③这类「把几百条列出来」的活不该让模型逐条抄——完整数据已经在工具结果里，看步骤行的「详情」。"
    )
    return "".join(parts)


def is_context_overflow(exc: BaseException) -> bool:
    """只认模型服务端那几种「窗口不够」的说法，别的异常一律照原样抛。"""

    text = f"{type(exc).__name__}: {exc}".lower()
    return any(word in text for word in (
        "exceed_context_size_error", "context_length_exceeded", "exceeds the available context size",
    ))


def _split_blocks(messages: list[Any], head: int) -> list[list[Any]]:
    """非系统部分按「一条 HumanMessage 起头」切块；工具回信跟着发它的那一问。

    AIMessage 的 tool_calls 与它的 ToolMessage 必然同块，所以按块丢不会出现
    "把工具的回信留下、把发起调用的那条丢了"这种悬空配对（模型端直接 400）。
    """

    blocks: list[list[Any]] = []
    for m in messages[head:]:
        if not blocks or isinstance(m, HumanMessage):
            blocks.append([m])
        else:
            blocks[-1].append(m)
    return blocks


def enforce_budget(messages: list[Any], budget: int) -> tuple[list[Any], dict[str, Any] | None]:
    """把发给模型的消息列表压进预算；返回 (保留的列表, 回显信息或 None)。

    budget<=0 表示不限，原样返回——默认就是这条，不设预算时今天的行为一字不变。
    只从最旧的块开始整块丢弃，最新一块（当前这一问连同本轮的工具轨迹）永不丢；
    丢到只剩最新一块还超预算时，不再削减内容，只报 over_budget：
    截断工具返回的 JSON 会把坐标与实体号切成半截，那比请求被服务端拒掉更坏。
    """

    try:
        budget_i = int(budget or 0)
    except (TypeError, ValueError):
        budget_i = 0
    if budget_i <= 0 or not messages:
        return list(messages), None

    before = estimate_messages_tokens(messages)
    if before <= budget_i:
        return list(messages), None

    head = 0
    while head < len(messages) and isinstance(messages[head], SystemMessage):
        head += 1

    blocks = _split_blocks(messages, head)
    kept_head = messages[:head]
    keep_from = 0
    kept = list(messages)
    while keep_from + 1 < len(blocks):
        candidate = kept_head + [m for b in blocks[keep_from + 1:] for m in b]
        keep_from += 1
        kept = candidate
        if estimate_messages_tokens(candidate) <= budget_i:
            break

    after = estimate_messages_tokens(kept)
    dropped_messages = len(messages) - len(kept)
    over_budget = after > budget_i
    if dropped_messages == 0 and not over_budget:
        return list(messages), None
    return kept, {
        "budget_tokens": budget_i,
        "estimated_tokens_before": before,
        "estimated_tokens_after": after,
        "dropped_blocks": keep_from,
        "dropped_messages": dropped_messages,
        "kept_messages": len(kept),
        "over_budget": over_budget,
        "method": METHOD_LABEL,
    }


def describe_trim(info: dict[str, Any], *, agent: str = "") -> str:
    """把一次预算动作写成给用户看的那句话（口径只在这里，界面与日志共用）。"""

    if not isinstance(info, dict):
        return ""
    budget = int(info.get("budget_tokens") or 0)
    before = int(info.get("estimated_tokens_before") or 0)
    after = int(info.get("estimated_tokens_after") or 0)
    dropped = int(info.get("dropped_messages") or 0)
    blocks = int(info.get("dropped_blocks") or 0)
    who = f"{agent}阶段" if agent else "本轮"
    if dropped > 0:
        return (
            f"上下文预算 {budget} token（{info.get('method') or METHOD_LABEL}）：{who}发给模型的这一份估算 "
            f"{before} token，整轮丢掉最旧的 {blocks} 轮（{dropped} 条消息）后按 {after} token 发送。"
            "丢的只是模型看到的消息，会话记录与工具轨迹仍旧完整。"
        )
    return (
        f"上下文预算 {budget} token（{info.get('method') or METHOD_LABEL}）：{who}只剩当前一问，"
        f"估算仍有 {after} token，没有再削减内容——截断工具返回会把坐标与实体号切成半截 JSON。"
        "这次按原样发送，模型端若报窗口不足，就是这个数撞上了它真实的上下文长度。"
    )
