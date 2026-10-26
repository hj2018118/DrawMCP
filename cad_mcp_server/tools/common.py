"""模块功能封装。"""

from __future__ import annotations

from typing import Any, Awaitable, Callable

from cad_mcp_server.tools.validation import InvalidArguments

QUOTE_CHARS = "\"" + "'"


def unquote_keys(obj: dict[str, Any], name: str, notes: list[str] | None = None) -> dict[str, Any]:
    """键名被多包了一层引号时剥掉：真机见过 `{"\"by\"": ...}`、`{"\"min_x\"": 499650.8}`。

    这是纯形状问题，不是语义问题——收下并把怎么理解的写进 notes，比拒三次让模型放弃这条路好。
    真写错的键（剥完仍不认识）照样会被下游的 unknown 判据拦下，不放过。
    批量展开与计算工具共用这一份：同一判据写两处早晚分家。
    """

    out: dict[str, Any] = {}
    fixed: list[str] = []
    for key, value in obj.items():
        clean = str(key).strip()
        while len(clean) >= 2 and clean[0] == clean[-1] and clean[0] in ("\"", "'"):
            clean = clean[1:-1].strip()
            if str(key) not in fixed:
                fixed.append(str(key))
        out[clean] = value
    if fixed and notes is not None:
        cleaned = "、".join(sorted({k.strip(QUOTE_CHARS).strip() for k in fixed}))
        notes.append(f"{name}的键名带了多余引号，已去掉引号按 {cleaned} 理解")
    return out


_NOT_FOUND_HINTS = (
    ("entity", "先用 cad.list_entities（可按 type/layer 过滤）查真实句柄，不要向用户索要，也不要凭空编造"),
    ("layer", "先用 cad.list_layers 查现有图层名"),
    ("block", "先用 cad.list_blocks 查现有块名"),
    ("linetype", "先用 cad.list_linetypes 查可用线型"),
)

# AutoCAD 运行时错误码：插件把它原样放进 message，模型读不懂这种词。
# 只收真机上实际撞到的（eKeyNotFound 来自往不存在的图层写实体），别预设没见过的码。
_ACAD_CODE_HINTS = (
    ("ekeynotfound",
     "AutoCAD 查不到这个符号表键——通常是**图层/块/线型名在当前图纸里不存在**："
     "先用 cad.list_layers / cad.list_blocks / cad.list_linetypes 查真实名字，或先 cad.create_layer 把它建出来，"
     "不要照抄上游声明的名字直接画"),
)


def validated(handler: Callable[[dict[str, Any]], Awaitable[dict[str, Any]]]) -> Callable[[dict[str, Any]], Awaitable[dict[str, Any]]]:
    """把 InvalidArguments 统一转成 invalid_arguments 工具错误，不让它冒成 KeyError/TypeError。"""

    async def wrapped(args: dict[str, Any]) -> dict[str, Any]:
        try:
            return await handler(args)
        except InvalidArguments as e:
            return text_result(
                e.message,
                is_error=True,
                ok=False,
                error={"type": "invalid_arguments", "message": e.message, "details": e.as_details()},
            )

    return wrapped


def _tool_error(error_type: str, message: str, *, details: dict[str, Any] | None = None) -> dict[str, Any]:
    """执行_tool_error相关逻辑。"""
    
    obj: dict[str, Any] = {"type": error_type, "message": message}
    if details is not None:
        obj["details"] = details
    return obj

def text_result(text: str, *, is_error: bool, **extra: Any) -> dict[str, Any]:
    """执行文字相关逻辑。"""
    
    ok = extra.pop("ok", not is_error)
    data = extra.pop("data", None)
    request_id = extra.pop("request_id", None)
    error = extra.pop("error", None)
    if is_error and error is None:
        error = _tool_error("tool_error", text)
    obj: dict[str, Any] = {
        "ok": bool(ok),
        "isError": bool(is_error),
        "content": [{"type": "text", "text": text}],
        "data": data,
        "error": error,
        "request_id": request_id,
    }
    obj.update(extra)
    return obj

def _path_denied_hint(data: dict[str, Any]) -> str | None:

    allowed = str(data.get("allowed_dir") or "").strip()
    rejected = str(data.get("rejected_path") or "").strip()
    if not allowed:
        # 老插件没带 allowed_dir：至少说明这条口径去哪查，别假装知道目录
        return (
            "输出路径不在插件白名单内。允许目录写在插件 DLL 同目录的 config.json → "
            "`export_whitelist_dir`（改完要重启 CAD 才生效），或把 output_path 换到该目录下再试"
        )
    return (
        f"只能写到插件白名单目录 `{allowed}` 下面：把 output_path 换到该目录内的路径再试一次"
        f"（本次被拒的是 `{rejected}`）。白名单改法：插件 DLL 同目录 config.json 的 "
        "`export_whitelist_dir`，改完重启 CAD 生效。别原样重试同一条路径"
    )


def bridge_result(r, *, ok_text: str = "ok") -> dict[str, Any]:
    """执行CAD Bridge相关逻辑。"""
    
    if getattr(r, "ok", False):
        return text_result(ok_text, is_error=False, ok=True, data=getattr(r, "data", None), request_id=getattr(r, "request_id", None))
    data = getattr(r, "data", None)
    msg = "error"
    if isinstance(data, dict):
        msg = str(data.get("error") or data.get("message") or msg)
        low = msg.lower()
        # 错误文案保持后端原话（如实回显），下一步该查什么放在 data.hint 里，口径见 docs/integration
        hint = next((h for kw, h in _NOT_FOUND_HINTS if f"{kw} not found" in low), None)
        if hint is None:
            hint = next((h for kw, h in _ACAD_CODE_HINTS if kw in low), None)
        if hint is None and "path not allowed" in low:
            hint = _path_denied_hint(data)
        if hint:
            data = {**data, "hint": hint}
    return text_result(msg, is_error=True, ok=False, data=data, request_id=getattr(r, "request_id", None))


# 读接口「少给了」要能被算出来：光有一个 truncated 不算说完
_TRUNC_KEYS = ("truncated", "has_more", "returned", "next_offset", "total_matched",
               "limit", "offset", "max_results", "max_nodes", "max_entities", "depth_capped")


def annotate_truncation(payload: dict[str, Any], *, list_key: str | tuple[str, ...] | None = None,
                        hint: Callable[[dict[str, Any]], str] | None = None,
                        requested: dict[str, Any] | None = None) -> dict[str, Any]:
    """把插件给的取数字段提到 data 顶层，并在真的少给了时补一条人话出路。

    字段可能直接挂在 data 下、也可能再包一层 data.data（两套装，与桌面端存档同口径），两种都要读得出。
    老插件没给 `returned` 时用列表长度兜底：任何版本的插件都不该「一个数字都没有」。
    同一条工具在不同后端里列表名不一定相同（块的两种返回就分别是 entities / children），
    所以兜底按键顺序找第一个真的是列表的字段。
    """

    data = payload.get("data")
    if not isinstance(data, dict):
        return payload
    inner = data.get("data") if isinstance(data.get("data"), dict) else {}
    merged = {**inner, **data}
    keys = (list_key,) if isinstance(list_key, str) else tuple(list_key or ())
    if "returned" not in merged:
        for k in keys:
            if isinstance(merged.get(k), list):
                merged["returned"] = len(merged[k])
                break
    out = dict(data)
    for k in _TRUNC_KEYS:
        if k in merged and k not in out:
            out[k] = merged[k]
    # 夹取必须点名：真机上出现过「桌面端设了 1000、插件夹回 500、双方都不吭声」，
    # 用户只看得到 limit=500，以为设置没生效（其实生效了，是被上限截了）
    clamp_note = ""
    for k, want in (requested or {}).items():
        if want is None:
            continue
        got = out.get(k)
        if isinstance(got, int) and not isinstance(got, bool) and isinstance(want, int) and got < want:
            # 固定字段名（不是 limit_requested 那种动态键）：桌面端存档白名单接不住动态键
            out["cap_arg"] = k
            out["cap_requested"] = want
            out["cap_applied"] = got
            out["cap_clamped"] = True
            clamp_note = (f"注意：这条要的 {k}={want} 被后端夹到 {got}（该后端的硬上限就是 {got}），"
                          f"所以本次最多返回 {got} 条。要更多只能提高后端上限，或按 next_offset 翻页取。")
    if (out.get("truncated") or out.get("has_more") or clamp_note) and not str(out.get("hint") or "").strip() and hint is not None:
        out["hint"] = clamp_note + hint(out)
    elif clamp_note:
        out["hint"] = clamp_note + str(out.get("hint") or "")
    payload["data"] = out
    return payload


def exception_result(exc: Exception, *, request_id: str | None = None) -> dict[str, Any]:
    """执行exception_result相关逻辑。"""
    
    return text_result(
        f"{type(exc).__name__}: {exc}",
        is_error=True,
        ok=False,
        request_id=request_id,
        error=_tool_error(type(exc).__name__, str(exc)),
    )
