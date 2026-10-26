"""大结果分段进模型：把一条取回几百条记录的工具结果切成结构化的段，逐段抽取，再用整合摘要替换原文。

为什么需要它：取数不设限制之后，一次 `cad.list_entities` 就能回 500 条 ≈ 164,507 token，
直接撞穿模型服务端的窗口（实测 `exceed_context_size_error`）。而按"宁可超也不截断内容"的口径，
预算守卫不许把工具 JSON 切成半截——那会留下残缺的坐标与实体号。
所以这里做的不是截断，是**分段**：每段都是结构完整的 JSON（条数、总条数、第几段都写在里面），
模型每段只做"就这一段回答"，最后由程序把各段结果拼成一份摘要放回上下文。

三条硬约束：
1. 只对**读类**工具生效（写操作分段会让副作用翻 N 倍）；
2. 段内不许调工具（`tools=[]`），所以它既不能中途画图，也不能自称画完了；
3. 切不开就明说切不开（回落到 `context_overflow` 那条人话），绝不假装处理完了。
"""

from __future__ import annotations

import json
from typing import Any

from cad_chat_desktop.context_budget import estimate_message_tokens, estimate_text_tokens

# 各读接口装记录的字段名（与服务端/三端插件同一份，别在这里另起一套）
LIST_KEYS = ("entities", "matches", "children", "items", "layers", "blocks", "styles", "documents", "layouts")
# 段数上限：本地模型一段就是十几到几十秒，超过这个数就该改过滤条件而不是继续切
MAX_CHUNKS = 8
# 每段留给"正文之外"（信封字段、段号说明）的余量，按 token 算
_ENVELOPE_SLACK = 400


def _find_list(data: dict[str, Any], path: tuple[str, ...] = ()) -> tuple[str, list[Any], tuple[str, ...]] | None:
    """返回 (列表字段名, 数组, 从根到该数组所在层的键路径)。

    路径必须带出来：实测把段写进外层信封、而完整数组还留在 `data` 里，
    结果每一段都带着全部记录去请求模型——分段等于没分，还白跑 N 次。
    """

    for key in LIST_KEYS:
        value = data.get(key)
        if isinstance(value, list):
            return key, value, path
    inner = data.get("data")
    if isinstance(inner, dict):
        return _find_list(inner, path + ("data",))
    return None


def split_tool_content(content: str) -> tuple[str, list[Any], dict[str, Any], tuple[str, ...]] | None:
    """把一条工具返回拆成 (列表字段名, 记录数组, 根信封, 所在层的键路径)。

    拆不开（不是 JSON、或里面没有记录数组）就返回 None：调用方必须据此放弃分段，
    而不是硬切字符串。
    """

    if not isinstance(content, str) or not content.strip():
        return None
    try:
        envelope = json.loads(content)
    except Exception:
        return None
    if not isinstance(envelope, dict):
        return None
    found = _find_list(envelope)
    if found is None:
        return None
    key, items, path = found
    if not isinstance(items, list) or len(items) < 2:
        return None
    return key, items, envelope, path


def drop_mirror(out: Any) -> tuple[Any, bool]:
    """去掉 MCP 协议里那份与正文同内容的副本 `structuredContent`。

    实测（ 真机 PP-COM 1000 条实体）：`structuredContent` 是整份结果的深拷贝，
    一条工具返回 366,851 字符里 **正好一半**是这份副本。模型只要一份就够，
    留着它等于把窗口白烧一半，还会让"分段"切完仍撞墙。
    只在两边真的等值时才丢，并且把丢了什么写进结果里。
    """

    if not isinstance(out, dict):
        return out, False
    mirror = out.get("structuredContent")
    if not isinstance(mirror, dict):
        return out, False
    rest = {k: v for k, v in out.items() if k != "structuredContent"}
    inner = out.get("data")
    if mirror != rest and mirror != inner:
        return out, False
    kept = dict(rest)
    kept["mirror_dropped"] = "structuredContent（与这份结果同内容的协议副本，已只保留一份）"
    return kept, True


def plan_chunks(items: list[Any], *, budget_tokens: int, per_item_tokens: int) -> list[list[Any]]:
    """按预算决定每段装几条： allowance 取预算的四分之一（其余留给系统提示、用户原话与摘要）。"""

    per_item = max(1, int(per_item_tokens or 1))
    allowance = max(2000, int(budget_tokens or 0) // 4)
    size = max(1, allowance // per_item)
    chunks = 1 + (len(items) - 1) // size
    if chunks > MAX_CHUNKS:
        # 段数超上限：把每段放大到刚好切成 MAX_CHUNKS 段。
        # 代价是每段可能仍偏大，但绝不会静默丢尾段——丢了就又在下面报出来
        size = -(-len(items) // MAX_CHUNKS)
        chunks = 1 + (len(items) - 1) // size
    out: list[list[Any]] = []
    for i in range(0, len(items), size):
        out.append(items[i:i + size])
    return out


def build_chunk_content(root: dict[str, Any], path: tuple[str, ...], list_key: str, chunk: list[Any], *,
                        index: int, total_chunks: int, all_items: int) -> str:
    """一段的完整 JSON：照抄信封（`ok`/`error` 等都在），只把**所在层**的记录数组换成这一段。"""

    import copy

    payload = copy.deepcopy(root)
    payload.pop("structuredContent", None)   # 副本没切，段就会带着全量去请求模型
    holder = payload
    for step in path:
        nxt = holder.get(step)
        if not isinstance(nxt, dict):
            raise ValueError(f"分段路径断了：{path}")
        holder = nxt
    holder[list_key] = list(chunk)
    holder["chunk"] = {"index": index + 1, "total_chunks": total_chunks,
                       "items_in_chunk": len(chunk), "items_total": all_items}
    return json.dumps(payload, ensure_ascii=False)


def map_prompt(user_input: str, *, index: int, total_chunks: int, chunk_items: int, all_items: int,
               chunk_json: str) -> str:
    """逐段那一问：指令与数据合成**一条 HumanMessage**。

    服务端不认——它要求 tool 消息必须由前一条 assistant 的 tool_calls 发起。
    结果模型答"该返回内容似乎是流程指导而非数据本身"，也就是**它根本没看到那 86 条**。
    所以数据走 Human 正文：既不需要伪造 tool_call 配对，也不会留下连续同角色消息。
    """

    return (
        f"这是**分段读取的第 {index + 1}/{total_chunks} 段**，本段 {chunk_items} 条，全部 {all_items} 条分 {total_chunks} 段给出。\n"
        f"用户的原始要求：{user_input}\n"
        f"请只针对**本段**这 {chunk_items} 条完成要求中与该段有关的部分，逐条给出结果，条数必须等于 {chunk_items} 条。\n"
        "硬性要求：①不要下全局结论、不要说「所有/全部」（后面还有段）；②不要调用工具，本段之外你什么都看不到；"
        "③本段里没有的就写「本段无」，不要凭别的段猜。\n\n"
        f"本段数据（JSON，共 {chunk_items} 条，字段 `chunk` 里有段号）：\n{chunk_json}"
    )


def merge_note(chunks_meta: list[dict[str, Any]], extracts: list[str], *, dropped: int) -> str:
    """程序拼装的整合摘要：各段条数、各段结果、以及"是不是每段都跑了"。"""

    ran = len(extracts)
    planned = len(chunks_meta)
    total = sum(int(c.get("items") or 0) for c in chunks_meta)
    head = (f"【分段读取整合】共 {total} 条，分 {planned} 段，实际完成 {ran} 段。"
            "以下是各段各自的结果，由程序按段号拼接，不是模型的一次性总结。")
    if dropped > 0:
        head += f" 有 {dropped} 段没有处理完，结论只覆盖已处理的 {ran} 段。"
    body = []
    for i, text in enumerate(extracts):
        items = int(chunks_meta[i].get("items") or 0) if i < len(chunks_meta) else 0
        body.append(f"—— 第 {i + 1}/{planned} 段（{items} 条）——\n{text}")
    return head + "\n" + "\n".join(body)


def chunk_plan_summary(list_key: str, chunks: list[list[Any]], per_item_tokens: int) -> dict[str, Any]:
    """回显用的计划：段数、每段条数、单条估算 token。数字都要能被复核。"""

    return {
        "list_key": list_key,
        "chunks": len(chunks),
        "chunk_items": [len(c) for c in chunks],
        "items_total": sum(len(c) for c in chunks),
        "per_item_tokens": int(per_item_tokens),
        "chunk_token_estimate": [estimate_text_tokens(json.dumps(c, ensure_ascii=False)) for c in chunks[: MAX_CHUNKS]],
    }


def estimate_item_tokens(items: list[Any]) -> int:
    """用第一条估单条体积：够准、且不必把整份序列化一遍。"""

    if not items:
        return 1
    return max(1, estimate_text_tokens(json.dumps(items[0], ensure_ascii=False)))


__all__ = [
    "LIST_KEYS", "MAX_CHUNKS", "_ENVELOPE_SLACK",
    "build_chunk_content", "chunk_plan_summary", "estimate_item_tokens", "map_prompt",
    "merge_note", "plan_chunks", "split_tool_content",
]
