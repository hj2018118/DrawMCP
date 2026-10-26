"""桌面端取数上限：把「一次取多少条 CAD 数据」这件事交给用户，而不是让模型每次自己猜。

只在模型**没有**写这个参数时补上；模型显式给了就按它给的（不覆盖明确的意图）。
所以这个旋钮现在的含义是"给模型设一个分页默认"，0（默认）= 不补 = 一次取全量。
"""

from __future__ import annotations

from typing import Any

# 只列"读回来可能很多条"的工具。写操作（画线、建层…）一律不在名单里：
# 把条数上限塞进写操作没有任何意义，却会让一次 batch 莫名其妙多出一个字段。
READ_SIZE_ARGS: dict[str, str] = {
    "cad.search_text": "max_results",
    "cad.list_entities": "limit",
    "cad.get_block_definition": "max_entities",
    "cad.expand_block_reference": "max_entities",
    "cad.get_document_tree": "max_nodes",
}


def apply_read_default(budget: Any, tool_name: str, args: dict[str, Any],
                       allowed_args: set[str] | None = None) -> tuple[dict[str, Any], dict[str, Any] | None]:
    """返回 (要真正下发的参数, 注入说明或 None)。

    `allowed_args` 是这份工具列表里该工具真实声明的参数名：
    参数不在 `args_schema` 里时，pydantic 把它**静默丢掉**（连 `max_results` 都会变成 None），
    服务端也收不到——所以列表不认这个参数时干脆不注入，更不能发一条"已注入"的事件骗人。
    桌面端只重启而 MCP 服务还是旧的那份时，这条就是唯一的防线。
    """

    try:
        n = int(budget or 0)
    except (TypeError, ValueError):
        n = 0
    if n <= 0:
        return args, None
    key = READ_SIZE_ARGS.get(str(tool_name or ""))
    if key is None:
        return args, None
    if not isinstance(args, dict):
        return args, None
    if args.get(key) is not None:
        # 模型自己写了就听它的：桌面端这个旋钮是补默认，不是代决定
        return args, None
    if allowed_args is not None and key not in allowed_args:
        return args, {
            "tool": str(tool_name),
            "arg": key,
            "value": n,
            "skipped": True,
            "why": f"当前工具列表里 {tool_name} 没有 {key} 这个参数，注入会被静默丢弃，所以本轮没有注入",
            "note": "这是服务端比桌面端旧（或没重启 MCP 服务）的信号：先重启服务端再调这个设置",
        }
    return _inject(args, n, key, tool_name)


def _inject(args: dict[str, Any], n: int, key: str, tool_name: str) -> tuple[dict[str, Any], dict[str, Any]]:
    """把上限写进这份参数并给出回显内容。"""

    filled = dict(args)
    filled[key] = n
    return filled, {
        "tool": str(tool_name),
        "arg": key,
        "value": n,
        "skipped": False,
        "why": "模型这条没给取数上限，按桌面端「单次取数上限」补上",
        "note": f"取数不设限制：不传就是全量；这条按你设的 {key} 分页，生效值回显在返回里的 {key}",
    }


_SOURCE_WORDS = {"pack": "技能包设定", "config": "你的设置", "floor": "模块兜底"}


def describe_read_default(info: dict[str, Any]) -> str:
    """一次注入（或没注入成的原因）说成一句人话。"""

    if not isinstance(info, dict):
        return ""
    note = str(info.get("note") or "").strip()
    if info.get("skipped"):
        return (f"⚠ {info.get('tool')}：当前工具列表里没有 {info.get('arg')} 这个参数，"
                f"所以「单次取数上限 {info.get('value')}」这条**没有生效**"
                + (f"；{note}" if note else ""))
    return (f"{info.get('tool')} 这一条没有写 {info.get('arg')}，已按桌面端「单次取数上限」补成 {info.get('value')}"
            + (f"；{note}" if note else ""))


def describe_builder_limits(payload: dict[str, Any]) -> str:
    """本轮真正生效的三样上限，连**来源**一起说。

    技能包里的 agent.builder_max_* 会赢过全局配置；只显示用户填的那份就是骗人。
    """

    if not isinstance(payload, dict):
        return ""
    iters_src = _SOURCE_WORDS.get(str(payload.get("iters_source") or ""), "来源未知")
    calls_src = _SOURCE_WORDS.get(str(payload.get("calls_source") or ""), "来源未知")
    read = int(payload.get("read_limit_default") or 0)
    ctx = int(payload.get("context_tokens") or 0)
    parts = [
        f"本轮执行上限：回合 {payload.get('builder_max_iters')}（{iters_src}）、"
        f"工具调用 {payload.get('builder_max_tool_calls')}（{calls_src}）"
    ]
    parts.append(
        f"单次取数上限 {read} 条（只补模型没写的参数；后端已不设上限）" if read
        else "单次取数上限未设（各工具一次取全量）"
    )
    parts.append(f"上下文预算 {ctx} token" if ctx else "上下文预算未设（不裁剪）")
    return "；".join(parts) + "。"
