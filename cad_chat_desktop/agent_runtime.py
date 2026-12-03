"""模块功能封装。"""

from __future__ import annotations

import base64
import json
import logging
import mimetypes
import time
from pathlib import Path
from contextvars import ContextVar
from dataclasses import dataclass, field
from typing import Any, Callable, Iterable

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_core.tools import BaseTool

from cad_chat_desktop.chunked_reads import (build_chunk_content, chunk_plan_summary, drop_mirror,
                                           estimate_item_tokens, map_prompt, merge_note, plan_chunks,
                                           split_tool_content)
from cad_chat_desktop.answer_audit import fabricated_positions, read_positions
from cad_chat_desktop.config import AppConfig
from cad_chat_desktop.context_budget import (describe_overflow, enforce_budget, estimate_messages_tokens,
                                             estimate_text_tokens, is_context_overflow)
from cad_chat_desktop.drawing_checklist import build_trace, diff
from cad_chat_desktop.llm_factory import create_llm
from cad_chat_desktop.prompts import build_system_prompt
from cad_chat_desktop.read_defaults import apply_read_default

logger = logging.getLogger("cad_mcp.desktop.runtime")


@dataclass(slots=True)
class ToolEvent:
    """类型封装。"""
    
    kind: str
    name: str
    payload: dict[str, Any]


@dataclass(slots=True)
class TurnResult:
    """一轮对话的结果。stopped 非空表示是被取消/上限打断，不是模型的回答。"""
    
    text: str
    stopped: str | None = None
    trace: list[Any] = field(default_factory=list)
    missing: list[Any] = field(default_factory=list)


EventSink = Callable[[ToolEvent], None]
ConfirmHook = Callable[[str, dict[str, Any]], bool]
DeltaSink = Callable[[str], None]
ShouldStop = Callable[[], bool]

MAX_ITERS_DEFAULT = 25
MAX_TOOL_CALLS_DEFAULT = 60
# 同一个工具 + 同一个错误，连着几次就收口：这是回路断路器，不是功能上限，所以不做成配置项
MAX_IDENTICAL_FAILURES = 3
# 逐个重复发同一个写类工具到第几次开始提醒。只提醒、不拦：真有 20 个对象就是要发 20 次，
# 拦下来就是把能力堵死；提醒放在第 3 次和第 8 次各一次，不刷屏。
BATCH_NUDGE_AT = (3, 8)
# 一轮最多对几条巨型工具结果做分段读取（每条都是若干次模型往返）
_MAX_CHUNKED_READS = 3
# 只保留最近一条用户消息里的图片，历史轮次的图片每轮重新 base64 会把上下文撑爆
IMAGE_HISTORY_KEEP = 1


def _tool_map(tools: Iterable[BaseTool]) -> dict[str, BaseTool]:
    """执行_tool_map相关逻辑。"""
    
    return {t.name: t for t in tools if getattr(t, "name", None)}


def _image_path_to_data_url(path: str) -> str | None:
    """执行_image_path_to_data_url相关逻辑。"""
    
    p = Path(path)
    if not p.exists() or not p.is_file():
        return None
    mime, _ = mimetypes.guess_type(str(p))
    if not mime:
        mime = "application/octet-stream"
    b64 = base64.b64encode(p.read_bytes()).decode("ascii")
    return f"data:{mime};base64,{b64}"


def _degrade_image_parts(parts: list[Any], *, keep_images: bool) -> list[dict[str, Any]]:
    """把 image_path 部件转成最终发给模型的部件；keep_images=False 时降级成文字说明。"""
    
    out: list[dict[str, Any]] = []
    for it in parts:
        if not isinstance(it, dict):
            continue
        typ = str(it.get("type") or "")
        if typ == "text":
            out.append({"type": "text", "text": str(it.get("text") or "")})
        elif typ == "image_path":
            path = str(it.get("path") or "")
            if not keep_images:
                out.append({"type": "text", "text": f"[图片 {Path(path).name or path} 已在早前消息中提供，此处略去]"})
                continue
            url = _image_path_to_data_url(path)
            if url:
                out.append({"type": "image_url", "image_url": {"url": url}})
            else:
                # 静默丢图会让模型以为没有附件却不说，用户看到的是「它无视了我的图」
                out.append({"type": "text", "text": f"[图片 {Path(path).name or path} 文件不存在或已丢失，本轮无法读取]"})
    return out


def _normalize_messages(messages: list[Any]) -> list[Any]:
    """执行_normalize_messages相关逻辑。"""
    
    last_image_index = -1
    for i, m in enumerate(messages):
        if isinstance(m, HumanMessage) and isinstance(getattr(m, "content", None), list):
            if any(isinstance(p, dict) and str(p.get("type") or "") == "image_path" for p in m.content):
                last_image_index = i

    out: list[Any] = []
    for i, m in enumerate(messages):
        if isinstance(m, HumanMessage) and isinstance(getattr(m, "content", None), list):
            parts = _degrade_image_parts(list(m.content), keep_images=(i == last_image_index))
            out.append(HumanMessage(content=parts))
            continue
        out.append(m)
    return out


def _emit(on_event: EventSink | None, kind: str, name: str, payload: dict[str, Any]) -> None:
    """执行_emit相关逻辑。"""
    
    if on_event is not None:
        on_event(ToolEvent(kind=kind, name=name, payload=payload))


def _chunk_text(chunk: Any) -> str:
    """取增量正文。多模态模型会把 content 切成块列表，reasoning 块不是给用户看的字。"""
    
    content = getattr(chunk, "content", None)
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        out: list[str] = []
        for p in content:
            if isinstance(p, dict) and str(p.get("type") or "") == "text":
                out.append(str(p.get("text") or ""))
        return "".join(out)
    return ""


def _rate_limit_wait_seconds(err: Exception) -> float:
    """不是限流类异常返回 0；是则给出该等的秒数。

    实测网关（并行请求数按 key 限死）的 429 报文带 "Limit resets at: YYYY-MM-DD HH:MM:SS UTC" 绝对时间：
    等到点上再发最省墙钟；解析不了就退到固定 10 秒。上限 45 秒——阶段墙钟（planner 60s）扛不住更长的等待。
    """

    text = f"{type(err).__name__} {err}"
    if "ratelimit" not in type(err).__name__.lower() and "429" not in text and "rate limit" not in text.lower():
        return 0.0
    import datetime
    import re

    m = re.search(r"resets at:\s*(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2})\s*UTC", text)
    if m:
        try:
            target = datetime.datetime.strptime(m.group(1), "%Y-%m-%d %H:%M:%S").replace(tzinfo=datetime.timezone.utc)
            delta = (target - datetime.datetime.now(datetime.timezone.utc)).total_seconds()
            if delta > 0:
                return min(delta + 1.0, 45.0)
        except Exception:
            pass
    return 10.0


def _invoke_rate_limited(model: Any, messages: list[Any]) -> Any:
    """非流式补发也要扛并行配额：槽被上一条掐断的流占着时，等过重置点再试最后一次，不打无限循环。"""

    try:
        return model.invoke(messages)
    except Exception as e:
        wait = _rate_limit_wait_seconds(e)
        if wait <= 0:
            raise
        logger.warning("非流式补发仍撞限流，等 %s 秒后最后试一次：%s", int(wait), str(e)[:160])
        time.sleep(wait)
        return model.invoke(messages)


def _stream_reply(model: Any, messages: list[Any], on_delta: DeltaSink | None, should_stop: ShouldStop | None = None, deadline_at: float | None = None) -> tuple[Any, str]:
    """流式收一轮回复：逐段吐正文，累加后由 AIMessageChunk 合并出 tool_calls。
    
    停止必须在流式途中也生效：模型连说几十秒时，只在轮次开头查停止位等于停止键没用。
    同理，读空闲超时（llm_factory 那条）只问「多久没吐新块」，一个每秒挤一个字的模型永远触发不了它；
    deadline_at 是本阶段墙钟，治的正是这种挤字型挂住。返回 (累加响应, 收口原因)，空串表示正常收完。
    """
    
    resp: Any = None

    def _consume() -> tuple[Any, str]:
        """执行_consume相关逻辑。"""

        nonlocal resp
        stream = model.stream(messages)
        try:
            for chunk in stream:
                text = _chunk_text(chunk)
                if text and on_delta is not None:
                    on_delta(text)
                resp = chunk if resp is None else resp + chunk
                if should_stop is not None and should_stop():
                    return resp, "user_stop"
                if deadline_at is not None and time.monotonic() >= deadline_at:
                    return resp, "phase_timeout"
        finally:
            close = getattr(stream, "close", None)
            if callable(close):
                # 底层 HTTP 流被掐断时 close 自己会抛，不能让收口动作再把异常顶回 GUI
                try:
                    close()
                except Exception:
                    pass
        return resp, ""

    def _via_invoke() -> Any:
        """执行_via_invoke相关逻辑。"""

        nonlocal resp
        resp = _invoke_rate_limited(model, messages)
        text = _chunk_text(resp)
        if text and on_delta is not None:
            on_delta(text)
        return resp

    try:
        return _consume()
    except json.JSONDecodeError as e:
        # 实测网关（openai 兼容流式）在排队/限流时吐非标准 SSE 帧——空 data 行与 `: keepalive` 注释——
        # openai SDK 的流解析器对空 payload 直接 json.loads("") 抛 JSONDecodeError，0.1s 即掐断整轮。
        # 只要一个 chunk 都没收到，就安全地退回非流式 invoke 重发一次：只丢逐字流式显示，
        # 不会重复任何工具副作用（此时还没有半截回答落地）。已经吐过字则不许重发，原样抛出。
        if resp is not None:
            raise
        logger.warning("流式帧解析失败，改用非流式重发一次：%s", str(e)[:200])
        return _via_invoke(), ""
    except Exception as e:
        # 实测网关按 API key 限「并行请求数」（max_parallel_requests=1）：上一条流被掐断后生成侧仍占着槽，
        # 本轮排队到被拒（429），报文里带 "Limit resets at"。等过重置点重发一次是本配额下唯一正确的客户端行为。
        wait = _rate_limit_wait_seconds(e)
        if resp is not None or wait <= 0:
            raise
        if should_stop is not None and should_stop():
            raise
        if deadline_at is not None and time.monotonic() + wait >= deadline_at:
            raise
        logger.warning("撞上网关并行请求限流，等 %s 秒后改非流式重发一次：%s", int(wait), str(e)[:200])
        time.sleep(wait)
        return _via_invoke(), ""


def format_tool_error(name: str, tool: BaseTool | None, exc: Exception) -> dict[str, Any] | None:
    """把参数校验异常翻成模型照着就能改的人话；不是校验类异常就返回 None，让上层按原样回。

    原来这里是 `"message": str(exc)`，模型收到的是
    `2 validation errors for Mcp_cad.draw_line_Args / y1 Field required` —— 实测它读不懂，
    只会把同一个错调用原样重发（T24 因此整条用例失败）。
    """

    errors = getattr(exc, "errors", None)
    if not callable(errors):
        return None
    try:
        items = errors() or []
    except Exception:
        return None

    missing: list[str] = []
    unknown: list[str] = []
    bad: list[str] = []
    for it in items:
        if not isinstance(it, dict):
            continue
        loc = [str(x) for x in (it.get("loc") or []) if str(x) not in ("__root__", "")]
        field = loc[0] if loc else ""
        typ = str(it.get("type") or "")
        if typ.endswith("missing"):
            missing.append(field)
        elif typ.endswith("extra_forbidden"):
            unknown.append(field)
        else:
            bad.append(f"{field}（{typ or '格式不对'}）" if field else typ)

    try:
        arg_props = getattr(tool, "args", None) or {}
        allowed = sorted(arg_props.keys())
    except Exception:
        arg_props = {}
        allowed = []

    parts: list[str] = []
    if missing:
        parts.append("缺少必填参数 " + "、".join(missing))
    if unknown:
        parts.append("不认识的参数 " + "、".join(unknown))
    if bad:
        # 「参数取值不合法：mirror（string_type）」这种写法救不了模型：真机 T88 三次被拒后直接空答。
        # 字段自己的说明（例：mirror 只认 x、y、both 或 axis）在这里最省事也最准，能取到就带上。
        detail: list[str] = []
        for entry in bad:
            field = entry.split("（")[0]
            desc = ""
            if isinstance(arg_props, dict):
                spec = arg_props.get(field)
                if isinstance(spec, dict):
                    desc = str(spec.get("description") or spec.get("enum") or "")
            detail.append(f"{entry}" + (f"——{desc}" if desc else ""))
        parts.append("参数取值不合法：" + "、".join(detail))
    if not parts:
        return None
    if allowed:
        parts.append("可用参数：" + ", ".join(allowed))
    message = f"{name} 参数校验失败：" + "；".join(parts)
    return {
        "ok": False,
        "isError": True,
        "error": {
            "type": "invalid_arguments",
            "message": message,
            "details": {"missing": missing, "unknown": unknown, "invalid": bad, "allowed": allowed},
        },
    }


# 本轮的 emit 函数。技能骨架在自己内部执行的每一步都必须回流到这里，
# 否则那几十步在 build_trace 里根本不存在，复核会指着一次成功的骨架说「从未调用」。
_step_emit: ContextVar[Callable[[str, str, dict[str, Any]], None] | None] = ContextVar("cad_skeleton_step_emit", default=None)


def emit_skeleton_step(kind: str, name: str, payload: dict[str, Any]) -> None:
    """把骨架内部的一步转给本轮的 emit；不在轮次里（自检、界面按钮直调）就什么也不做。"""

    fn = _step_emit.get()
    if fn is not None:
        try:
            fn(kind, name, payload)
        except Exception as e:
            logger.warning("骨架步骤回流失败: %s: %s", type(e).__name__, e)


def _arg_names(tool: Any) -> set[str] | None:
    """这份工具列表里该工具真实声明了哪些参数；读不出来就返回 None。

    读不出来时照旧注入（不许因为自查失败就悄悄不生效），但读得出来就必须自查：
    实测过参数不在 args_schema 里时 pydantic 静默丢弃，注入会变成一句谎报。
    """

    model = getattr(tool, "args_schema", None)
    if isinstance(model, dict):
        return set(model.keys()) or None
    fields = getattr(model, "model_fields", None)
    if isinstance(fields, dict):
        return set(fields.keys())
    return None


def run_tool_calling_chat(
    cfg: AppConfig,
    *,
    user_input: str,
    user_images: list[str] | None = None,
    tools: list[BaseTool],
    history: list[Any] | None = None,
    on_event: EventSink | None = None,
    confirm: ConfirmHook | None = None,
    on_delta: DeltaSink | None = None,
    should_stop: ShouldStop | None = None,
    max_iters: int = MAX_ITERS_DEFAULT,
    max_tool_calls: int = MAX_TOOL_CALLS_DEFAULT,
    system_prompt_extra: str = "",
    checklist: list[dict[str, Any]] | None = None,
    agent: str = "助手",
    deadline_seconds: float = 0.0,
    agent_limits: dict[str, Any] | None = None,
    write_tools: set[str] | None = None,
) -> TurnResult:
    """跑一轮 tool-calling；技能注入、阶段墙钟与完成清单做差都从这里进。

    system_prompt_extra 是**追加**的第二条系统提示，绝不替换 SYSTEM_PROMPT；
    deadline_seconds=0 表示不设墙钟（与今天行为一致），慢而不挂的模型不该被误伤。
    """
    
    model = create_llm(cfg).bind_tools(tools)
    tool_by_name = _tool_map(tools)
    # 客户默认不带排障那条规则（data/request_id），开发者模式下才原样带上
    system_prompt = build_system_prompt(bool(getattr(cfg, "developer_mode", False)))

    messages: list[Any] = [SystemMessage(system_prompt)]
    if str(system_prompt_extra or "").strip():
        messages.append(SystemMessage(system_prompt_extra))
    if history:
        messages.extend(history)
    if user_images:
        parts: list[dict[str, Any]] = [{"type": "text", "text": user_input}]
        for p in user_images:
            if isinstance(p, str) and p:
                parts.append({"type": "image_path", "path": p})
        messages.append(HumanMessage(content=parts))
    else:
        messages.append(HumanMessage(user_input))
    messages = _normalize_messages(messages)

    collected: list[ToolEvent] = []
    # 每个事件都要说清是谁在说话：三阶段共用一条轮次卡，用户看步骤行得分得出规划/执行/复核
    deadline_at = time.monotonic() + float(deadline_seconds) if float(deadline_seconds or 0) > 0 else None

    def emit(kind: str, name: str, payload: dict[str, Any]) -> None:
        """执行emit相关逻辑。"""

        stamped = {**(payload or {}), "agent": agent}
        ev = ToolEvent(kind=kind, name=name, payload=stamped)
        collected.append(ev)
        if on_event is not None:
            on_event(ev)

    # 本轮的 emit 在这里交出去：任何工具（现在是技能骨架）在自己内部执行的步骤都要回流到 collected，
    # 否则 build_trace 看不见它们，复核会对着一次成功的骨架报「从未调用」。
    _step_emit.set(emit)

    def _done(text: str, *, stopped: str | None = None) -> TurnResult:
        """收尾：自然结束时才做差，被停止/上限掐断的那轮不许报缺失。"""

        _step_emit.set(None)
        trace = build_trace(collected)
        missing = diff(checklist, trace) if (checklist and stopped is None) else []
        return TurnResult(text, stopped=stopped, trace=trace, missing=missing)

    def _stopped() -> bool:
        """执行_stopped相关逻辑。"""
        
        return should_stop is not None and bool(should_stop())

    def _tool_names(messages: list[Any]) -> dict[str, str]:
        """call_id → 工具名：ToolMessage 自己不带名字，段摘要要点名是哪条工具的结果。"""

        out: dict[str, str] = {}
        for m in messages:
            for call in (getattr(m, "tool_calls", None) or []):
                if isinstance(call, dict) and call.get("id"):
                    out[str(call["id"])] = str(call.get("name") or "")
        return out

    def _chunk_big_read(messages: list[Any]) -> bool:
        """把最大的一条可分段工具结果切成段逐段抽取，用整合摘要**原位替换**它。

        原位替换保住 `tool_call_id`，所以不会出现"没人回信的调用"；
        段内那次请求不绑工具（`create_llm` 不 bind_tools），所以模型在分段阶段既不能画图也不能自称画完。
        返回 False 表示这份数据切不开或不必切——调用方要据此回落到 context_overflow 那句人话。
        """

        idx = -1
        biggest = 0
        for i, m in enumerate(messages):
            if str(getattr(m, "type", "") or "") != "tool":
                continue
            content = getattr(m, "content", None)
            if not isinstance(content, str):
                continue
            t = estimate_text_tokens(content)
            if t > biggest:
                idx, biggest = i, t
        if idx < 0:
            return False
        target = messages[idx]
        split = split_tool_content(target.content)
        if split is None:
            return False
        list_key, items, root, path = split
        per_item = estimate_item_tokens(items)
        chunks = plan_chunks(items, budget_tokens=context_budget, per_item_tokens=per_item)
        if len(chunks) < 2:
            return False
        cid = str(getattr(target, "tool_call_id", "") or "")
        tool_name = _tool_names(messages).get(cid, "") or "读类工具"
        emit("chunked_read", "", {"tool": tool_name, "estimated_tokens_before": biggest,
                                  "budget_tokens": context_budget,
                                  **chunk_plan_summary(list_key, chunks, per_item)})
        meta = [{"items": len(c)} for c in chunks]
        extracts: list[str] = []
        plain_model = create_llm(cfg)
        for i, chunk in enumerate(chunks):
            if _stopped():
                break
            if deadline_at is not None and time.monotonic() >= deadline_at:
                break
            seg = build_chunk_content(root, path, list_key, chunk, index=i,
                                      total_chunks=len(chunks), all_items=len(items))
            # 一条 System + 一条 Human（指令与数据合一）：段请求里没有 assistant 发起的
            # tool_call，所以绝不能塞孤立的 ToolMessage（服务端不认，模型就看不到数据）
            seg_messages = [
                SystemMessage(system_prompt),
                HumanMessage(map_prompt(user_input, index=i, total_chunks=len(chunks),
                                        chunk_items=len(chunk), all_items=len(items),
                                        chunk_json=seg)),
            ]
            try:
                resp, _stopped_reason = _stream_reply(plain_model, _normalize_messages(seg_messages),
                                                      None, should_stop, deadline_at)
            except Exception as e:
                # 段也可能被服务端拒收（估算偏小时的兜底）：剩下的段不再跑，由整合摘要如实报
                # "有几段没处理完"，绝不把裸 400 抛到界面上；其余异常照原样抛
                if not is_context_overflow(e):
                    raise
                emit("chunk_segment_overflow", "", {"index": i + 1, "of": len(chunks),
                                                    "items": len(chunk), "error": str(e)[:200]})
                break
            extracts.append(_chunk_text(resp) if resp is not None else "")
            emit("chunk_done", "", {"index": i + 1, "of": len(chunks), "items": len(chunk),
                                    "tool": tool_name})
        if not extracts:
            # 一段都没跑完：不许拿一句「完成 0 段」的摘要替换掉原始结果再让模型照着答，
            # 那是把失败伪装成一次正常回答。原样交回调用方，由它回落到 context_overflow 那句人话。
            return False
        dropped = len(chunks) - len(extracts)
        merged = merge_note(meta, extracts, dropped=dropped)
        messages[idx] = ToolMessage(merged, tool_call_id=cid or f"chunk_{i}", name=tool_name)
        emit("chunked_merged", "", {"tool": tool_name, "chunks_ran": len(extracts), "chunks_planned": len(chunks),
                                    "chunks_dropped": dropped, "items_total": len(items),
                                    "estimated_tokens_before": biggest,
                                    "estimated_tokens_after": estimate_text_tokens(merged)})
        return len(extracts) > 0

    iters = 0
    tool_calls_total = 0
    identical_failures: dict[tuple[str, str], int] = {}
    # 本轮每个写类工具被逐个发了几次：用来在第 3 次把批量这条路递过去
    write_calls: dict[str, int] = {}
    # 本轮读到的对象中心 vs 写下去的落点：真机出现过模型把 500 个中心坐标抄成等差数列
    # （0/50 命中、中位偏 161 个单位），逐条发的时候当场把这句话递到它眼前
    read_pts: list[tuple[float, float]] = []
    written_pts: list[tuple[float, float]] = []
    position_notes_sent = 0
    # 上下文预算在每次请求前查一次：0（默认）= 不限，今天的行为一字不变。
    # 越界时丢的是"模型看到的消息"，collected 里的工具轨迹与会话记录仍旧完整。
    context_budget = int(getattr(cfg, "llm_context_tokens", 0) or 0)
    over_budget_reported = False
    # 单次取数上限（桌面端设置）：0 = 不补，交给服务端默认；补了也只补模型没写的参数
    read_budget = int(getattr(cfg, "read_limit_default", 0) or 0)
    # 一轮最多分几段巨型结果：每段都是一次模型往返，本地模型十几秒起步，不能无限切
    chunked_this_turn = 0
    if isinstance(agent_limits, dict):
        # 生效值与来源一起说破：技能包的 agent.builder_max_* 会赢过全局配置，
        # 界面上显示"你设的 120"而实际跑的是包里的 200，就是拿回显骗人
        emit("builder_limits", "", {
            **agent_limits,
            "read_limit_default": read_budget,
            "context_tokens": context_budget,
        })
    while True:
        if _stopped():
            emit("turn_stopped", "", {"reason": "user_stop", "iter": iters})
            return _done("已停止：本轮没有继续调用模型。", stopped="user_stop")
        if max_iters > 0 and iters >= max_iters:
            return _done(f"达到最大对话回合数（{max_iters}），已停止。"
                         f"要放开：配置项 builder_max_iters，或技能包里写 agent.builder_max_iters。",
                         stopped="max_iters")
        if deadline_at is not None and time.monotonic() >= deadline_at:
            return _done("已达到本阶段时间上限，已停止。", stopped="phase_timeout")
        iters += 1
        emit("thinking", "", {"iter": iters})
        if context_budget > 0:
            kept, trim_info = enforce_budget(messages, context_budget)
            if trim_info is not None:
                if int(trim_info.get("dropped_messages") or 0) > 0:
                    messages = kept
                    emit("context_trim", "", trim_info)
                elif not over_budget_reported:
                    # 只剩当前一问仍超预算：先试**分段读取**（把本轮那条巨型工具结果切成段逐段抽取）；
                    # 切不开才说破一次，后面的请求继续按这份发
                    if chunked_this_turn < _MAX_CHUNKED_READS and _chunk_big_read(messages):
                        chunked_this_turn += 1
                        continue
                    over_budget_reported = True
                    emit("context_trim", "", trim_info)
        try:
            resp, stream_stopped = _stream_reply(model, messages, on_delta, should_stop, deadline_at)
        except Exception as e:
            # 取全量之后这是必然会撞的墙：服务端按窗口拒收（实测 500 条实体 = 164,507 token > n_ctx 131072）。
            # 预算守卫只能丢整轮历史，本轮工具结果属于当前一问、按设计不许截断，
            # 所以这里不假装能自动救，只把裸 400 换成带数字的出路；其余异常照原样抛。
            if not is_context_overflow(e):
                raise
            # 服务端报的 n_prompt_tokens / n_ctx 才是权威数字：估算偏小时上面那道检查会漏过，
            # 所以撞墙后先试一次分段重试，切不开才把这句话交出去
            if chunked_this_turn < _MAX_CHUNKED_READS and _chunk_big_read(messages):
                chunked_this_turn += 1
                emit("chunked_retry", "", {"reason": "服务端按窗口拒收，改用分段后重试",
                                           "error": str(e)[:300]})
                continue
            est = estimate_messages_tokens(messages)
            note = describe_overflow(messages, context_budget, str(e)[:200], est)
            emit("context_overflow", "", {"estimated_tokens": est, "budget_tokens": context_budget,
                                          "error": str(e)[:300]})
            return _done(note, stopped="context_overflow")
        if resp is None and not stream_stopped:
            raise RuntimeError("模型没有返回任何内容（流式响应为空）")
        if stream_stopped == "phase_timeout":
            # 挤字型挂住：半截正文留给用户，但绝不能当成完整回答写进 history
            partial = _chunk_text(resp) if resp is not None else ""
            emit("turn_stopped", "", {"reason": "phase_timeout", "iter": iters, "stage": "streaming", "deadline_seconds": float(deadline_seconds or 0)})
            return _done(partial or "已达到本阶段时间上限，已停止。", stopped="phase_timeout")
        if stream_stopped == "user_stop" or _stopped():
            # 半截回答要留给用户看，但不能当成完整助手回答写进 history
            partial = _chunk_text(resp) if resp is not None else ""
            emit("turn_stopped", "", {"reason": "user_stop", "iter": iters, "stage": "streaming"})
            return _done(partial or "已停止：模型输出被中断。", stopped="user_stop")
        tool_calls = list(getattr(resp, "tool_calls", None) or []) if isinstance(resp, AIMessage) else []
        invalid = list(getattr(resp, "invalid_tool_calls", None) or []) if isinstance(resp, AIMessage) else []

        # 模型确实想调工具但参数 JSON 没拼完整时，不能把半句话当最终回答发出去
        if not tool_calls and invalid:
            names = ", ".join([str(c.get("name") or "?").strip() or "?" for c in invalid])
            emit("tool_parse_failed", "", {"names": names, "iter": iters})
            return _done(f"模型的工具调用参数无法解析（{names}），本轮未执行任何操作。", stopped="invalid_tool_call")

        messages.append(resp)

        if not tool_calls:
            content = getattr(resp, "content", None)
            text = content if isinstance(content, str) else json.dumps(content, ensure_ascii=False)
            # 被服务端掐断的回答长得像写完了：真机上出现过 500 条只列到 118 行、
            # 最后一行断在半截表格符上，而界面与模型都不吭声。finish_reason 是唯一的客观证据。
            meta = getattr(resp, "response_metadata", None) or {}
            reason = str(meta.get("finish_reason") or "")
            emit("stream_end", "", {"finish_reason": reason or None, "chars": len(text), "iter": iters})
            if reason == "length":
                emit("output_truncated", "", {
                    "chars": len(text),
                    "finish_reason": reason,
                    "note": "回答在服务端说完之前被掐断了（输出长度上限），这不是它写完了",
                })
            return _done(text)

        for call in tool_calls:
            if max_tool_calls > 0 and tool_calls_total >= max_tool_calls:
                return _done(f"达到最大工具调用次数（{max_tool_calls}），已停止。"
                             f"要放开：配置项 builder_max_tool_calls，或技能包里写 agent.builder_max_tool_calls。",
                             stopped="max_tool_calls")
            tool_calls_total += 1
            name = call.get("name")
            call_id = str(call.get("id") or "")
            args = call.get("args") or {}
            if not isinstance(name, str) or not name:
                # 必须补一条 ToolMessage，否则这条 tool_call 悬空，下一次请求会被模型端拒掉
                messages.append(
                    ToolMessage(
                        content=json.dumps({"ok": False, "isError": True, "error": {"type": "invalid_tool_call", "message": "工具名缺失"}}, ensure_ascii=False),
                        tool_call_id=call_id or f"invalid_{tool_calls_total}",
                    )
                )
                continue
            if _stopped():
                emit("turn_stopped", "", {"reason": "user_stop", "iter": iters, "skipped": len(tool_calls)})
                return _done("已停止：剩余的工具调用没有执行。", stopped="user_stop")
            if deadline_at is not None and time.monotonic() >= deadline_at:
                emit("turn_stopped", "", {"reason": "phase_timeout", "iter": iters, "skipped": len(tool_calls), "stage": "before_tool"})
                return _done("已达到本阶段时间上限，剩余工具没有执行。", stopped="phase_timeout")
            cid = call_id or f"call_{tool_calls_total}"
            # 注入必须发生在 tool_call 事件之前：回显的参数与实际下发的参数得是同一份
            args, injected = apply_read_default(read_budget, name, args, allowed_args=_arg_names(tool_by_name.get(name)))
            if injected is not None:
                emit("read_defaults", name, injected)
            # 先发事件再等授权：用户要在点「允许」之前就看到这一步要动什么，而不是只读一个弹窗标题
            emit("tool_call", name, {"args": args, "call_id": cid, "iter": iters})
            if confirm and not confirm(name, args if isinstance(args, dict) else {}):
                emit("tool_skipped", name, {"call_id": cid, "reason": "denied_or_timeout"})
                return _done("已取消操作。", stopped="cancelled")
            t0 = time.perf_counter()
            tool = tool_by_name.get(name)
            if tool is None:
                out: Any = {"ok": False, "isError": True, "error": {"type": "unknown_tool", "message": f"unknown tool: {name}"}}
            else:
                try:
                    out = tool.invoke(args)
                except Exception as e:
                    # 漏参数/校验失败只是这一次调用失败，要回给模型让它能改，而不是炸掉整轮对话
                    out = format_tool_error(name, tool, e) or {
                        "ok": False, "isError": True,
                        "error": {"type": type(e).__name__, "message": str(e)},
                    }
            # MCP 协议要求带 structuredContent，桌面端拿到的那份结果是同一内容的两份拷贝
            # （实测 1000 条实体 = 366,851 字符，正好一半是副本）。协议副本照旧回给协议，
            # 送给模型的这一份只留一遍，并把"丢了哪一份"写在结果里。
            # 界面「详情」也按去重后的这一份显示：用户核对的必须就是模型看到的。
            deduped, mirror_dropped = drop_mirror(out) if isinstance(out, dict) else (out, False)
            # 通用重复检测：不指望模型读提示词，在它逐个发到第 3 次的那一刻把批量这条路递过去。
            # 只提醒不拦——真有 20 个对象就是要发 20 次，拦下来等于把能力堵死。
            # 判据与操作、与模型都无关：写类身份来自服务端 annotations，形状让模型去看该工具自己的参数说明。
            if write_tools and name in write_tools and isinstance(deduped, dict):
                write_calls[name] = write_calls.get(name, 0) + 1
                # 到第 8 次之后**每次**都提醒：真机 00:27 那一轮，提醒在第 3、8 次各发过一次，
                # 模型看完继续逐个发，53 个跑了 30 分钟还没到 1/9——只在两个点上说一声等于没说。
                # 仍然只提醒不拦：真有 20 个对象就是要发 20 次。
                nudge_now = write_calls[name] in BATCH_NUDGE_AT or write_calls[name] > max(BATCH_NUDGE_AT)
                if nudge_now and "cad.batch" in tool_by_name and not deduped.get("isError"):
                    deduped = {**deduped, "batch_nudge": (
                        f"你已经逐个调用 {name} {write_calls[name]} 次了（每次约 0.3~0.4 秒往返，"
                        "几百个对象光靠逐个发跑不完）。改用 cad.batch 一次整批下发："
                        "对象清单由服务端自己取、排序和编号也由服务端填，参数形状见该工具自己的参数说明。")}
                    emit("batch_nudge", name, {"count": write_calls[name],
                                               "hint": str(deduped["batch_nudge"])})
            # 落点对照：读到的对象中心攒起来，写下去的 x,y 逐个比一遍。
            # 只在"没有一个落点与读到的对象重合、且中位距离大于对象间距"时说话，
            # 且一轮最多说两次——这是提醒不是拦截，有意的偏移（引线标注）该被忽略掉。
            if isinstance(deduped, dict) and not deduped.get("isError"):
                got = read_positions(deduped)
                if got and len(read_pts) < 4000:
                    read_pts.extend(got[:4000 - len(read_pts)])
            if write_tools and name in write_tools and isinstance(args, dict):
                try:
                    written_pts.append((float(args.get("x")), float(args.get("y"))))
                except (TypeError, ValueError):
                    # 没写 x/y（用 on_entity_id 锚到对象中心）或写成了非数字：这条不参与对照
                    pass
                if position_notes_sent < 2 and len(read_pts) >= 20 and len(written_pts) >= 5:
                    pos_note = fabricated_positions(read_pts, written_pts)
                    if pos_note:
                        position_notes_sent += 1
                        deduped = {**deduped, "position_warning": pos_note}
                        emit("position_warning", name, {"writes": len(written_pts),
                                                        "reads": len(read_pts), "hint": pos_note})
            emit(
                "tool_result",
                name,
                {"result": deduped, "call_id": cid, "iter": iters, "elapsed_ms": int((time.perf_counter() - t0) * 1000)},
            )
            if mirror_dropped:
                emit("payload_dedup", "", {"tool": name, "call_id": cid,
                                           "dropped": "structuredContent",
                                           "chars_before": len(json.dumps(out, ensure_ascii=False)),
                                           "chars_after": len(json.dumps(deduped, ensure_ascii=False))})
            content = deduped if isinstance(deduped, str) else json.dumps(deduped, ensure_ascii=False)
            messages.append(ToolMessage(content=content, tool_call_id=cid))
            # 同一个工具、同一个错误原样重发：真机 10:48 那轮 cad.batch 连发 6 次，
            # 每一轮都把上下文往上撑，最后撞穿窗口。三次之后就该收口说破，不是继续喂
            if isinstance(out, dict) and (out.get("ok") is False or out.get("isError") is True):
                err = out.get("error") if isinstance(out.get("error"), dict) else {}
                signature = (str(name), str(err.get("message") or out.get("message") or content)[:160])
                identical_failures[signature] = identical_failures.get(signature, 0) + 1
                if identical_failures[signature] >= MAX_IDENTICAL_FAILURES:
                    emit("repeated_failure", str(name),
                         {"count": identical_failures[signature], "error": signature[1][:200],
                          "iter": iters})
                    return _done(
                        f"{name} 连续 {identical_failures[signature]} 次收到同一个错误，本轮停止："
                        f"{signature[1][:200]}\n"
                        "再原样发一次不会有别的结果。要么按上面那句改参数，要么换做法"
                        "（对象很多就用 cad.batch 的 from+each，让服务端自己取对象）。",
                        stopped="repeated_failure")
