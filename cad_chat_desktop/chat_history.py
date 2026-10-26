"""模块功能封装。"""

from __future__ import annotations

import json
import logging
import os
from pathlib import Path
from typing import Any, Iterable

from langchain_core.messages import AIMessage, HumanMessage

logger = logging.getLogger("cad_desktop.history")


def _read_jsonl(path: Path) -> list[dict[str, Any]]:
    """执行_read_jsonl相关逻辑。"""
    
    if not path.exists():
        return []
    out: list[dict[str, Any]] = []
    bad = 0
    for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        s = line.strip()
        if not s:
            continue
        try:
            obj = json.loads(s)
        except Exception as e:
            bad += 1
            logger.warning("历史文件第 %d 行解析失败，已跳过（%s: %s）", n, type(e).__name__, e)
            continue
        if isinstance(obj, dict):
            out.append(obj)
    if bad:
        logger.warning("历史文件共跳过 %d 个坏行: %s", bad, path)
    return out


def _write_jsonl(path: Path, records: Iterable[dict[str, Any]]) -> None:
    """原子替换：中途失败不能把整本历史清空。"""
    
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    with tmp.open("w", encoding="utf-8") as f:
        for r in records:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


def _trim_whole_turns(records: list[dict[str, Any]], keep_at_least: int) -> list[dict[str, Any]]:
    """按**整轮**裁剪：一轮从 `role:user` 起头，只丢完整的旧轮次。

    原来按条数裁（`records[-max_messages:]`）。工具记录多的那一轮（真机 N3：43 条工具 + 骨架逐步落图）
    会把**自己这一轮**的用户原话、`role:skill` 回显和最终回答从文件里挤出去——
    事后查「这轮到底用了哪个技能」就查不到了，而「如实回显到会话记录」是这条链路的对外承诺。
    宁可文件暂时超过上限（模型侧的深度本来就由 `load_records(max_messages=)` 把），也不留半截轮次。
    """

    starts = [i for i, r in enumerate(records) if str(r.get("role") or "") == "user"]
    for s in reversed(starts):
        if len(records) - s >= keep_at_least and s > 0:
            return records[s:]
    return records


def append_record(path: Path, record: dict[str, Any], *, max_messages: int) -> None:
    """执行append_record相关逻辑。"""
    
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")
    if isinstance(max_messages, int) and max_messages > 0:
        records = _read_jsonl(path)
        # 滞回截断：超过 1.5 倍才重写一次，否则历史越长按每条都全量重写
        high_water = max_messages + max(max_messages // 2, 8)
        if len(records) > high_water:
            trimmed = _trim_whole_turns(records, max_messages)
            if len(trimmed) < len(records):
                _write_jsonl(path, trimmed)


def clear_history(path: Path) -> None:
    """执行clear_history相关逻辑。"""
    
    if path.exists():
        path.unlink()


def load_records(path: Path, *, max_messages: int) -> list[dict[str, Any]]:
    """加载load_records相关逻辑。"""
    
    records = _read_jsonl(path)
    if isinstance(max_messages, int) and max_messages > 0 and len(records) > max_messages:
        return records[-max_messages:]
    return records


def _coalesce_records(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """把连续同角色记录合成一条：连着两条 user 会被部分模型直接 400。"""
    
    out: list[dict[str, Any]] = []
    for r in records:
        role = str(r.get("role") or "")
        if role not in ("user", "assistant"):
            continue
        if out and str(out[-1].get("role") or "") == role:
            merged = dict(out[-1])
            prev_text = str(merged.get("text") or "")
            next_text = str(r.get("text") or "")
            merged["text"] = (prev_text + ("\n" if prev_text and next_text else "") + next_text).strip()
            images = list(merged.get("images") or []) + [p for p in (r.get("images") or []) if isinstance(p, str) and p]
            if images:
                merged["images"] = images
            out[-1] = merged
            continue
        out.append(dict(r))
    return out


def record_to_message(record: dict[str, Any]) -> Any | None:
    """执行record_to_message相关逻辑。"""
    
    role = str(record.get("role") or "")
    text = str(record.get("text") or "")
    if role == "assistant":
        return AIMessage(text)
    if role == "user":
        images = record.get("images")
        if isinstance(images, list) and images:
            parts: list[dict[str, Any]] = [{"type": "text", "text": text}]
            for p in images:
                if not isinstance(p, str) or not p:
                    continue
                parts.append({"type": "image_path", "path": p})
            return HumanMessage(content=parts)
        return HumanMessage(text)
    return None

def records_to_messages(records: list[dict[str, Any]]) -> list[Any]:
    """执行records_to_messages相关逻辑。"""
    
    out: list[Any] = []
    for r in _coalesce_records(records):
        m = record_to_message(r)
        if m is not None:
            out.append(m)
    return out


def records_to_messages_with_facts(records: list[dict[str, Any]]) -> list[Any]:
    """按轮重建历史，并在每轮末尾补一行**程序记账**的工具事实。

    以前只回放 user/assistant 两种文本：工具记录整条丢掉，于是第二轮起模型手里
    连「上一轮其实只画了 3 个」都不知道，只能照自己上一轮那句谎话接着编（真机 21:51 那轮）。
    这一行只给记账与计数，绝不给全量清单——把 500 条坐标抄回历史正是撑爆上下文的元凶。

    这里**只负责插入记账行**，角色合并与转换仍旧交给 records_to_messages：
    自己再走一遍 _coalesce_records 会把「连续两条 user 合并成一条」这条保证弄丢（门 B10 拦着）。
    """

    out_records: list[dict[str, Any]] = []
    turn: list[dict[str, Any]] = []

    def flush() -> None:
        if not turn:
            return
        out_records.extend(turn)
        facts = tool_facts_line(turn)
        if facts:
            out_records.append({"role": "assistant", "text": facts})
        # 护栏那句对照结论只写进了存档，下一轮却被 _coalesce_records 整条丢掉：
        # 上一轮明明被算出「声称 10 个、实际只成 3 个」，下一轮模型手里却没有这句话，谎就接着编。
        for r in turn:
            if str(r.get("role") or "") != "guard":
                continue
            text = str(r.get("text") or "").strip()
            if text:
                out_records.append({"role": "assistant", "text": f"[程序护栏·上一轮的对照结论] {text}"})
        turn.clear()

    for r in records:
        if str(r.get("role") or "") == "user" and turn:
            flush()
        turn.append(r)
    flush()
    return records_to_messages(out_records)


_FACTS_MAX_TOOLS = 8
_FACTS_MAX_IDS = 3
_FACTS_TEXT_LIMIT = 900


def tool_facts_line(turn: list[dict[str, Any]]) -> str:
    """把一轮里的工具记录压成一行：每个工具成功几次、关键数值是什么。"""

    order: list[str] = []
    agg: dict[str, dict[str, Any]] = {}
    for r in turn:
        if str(r.get("role") or "") != "tool":
            continue
        name = str(r.get("tool") or "").strip() or "(未命名工具)"
        entry = agg.setdefault(name, {"ok": 0, "failed": 0, "points": {}})
        if r.get("ok") is True:
            entry["ok"] += 1
        else:
            entry["failed"] += 1
        result = r.get("result")
        if isinstance(result, dict):
            for key, value in result.items():
                if key not in entry["points"] and not isinstance(value, (list, dict)):
                    entry["points"][key] = value
        if name not in order:
            order.append(name)
    if not order:
        return ""
    parts: list[str] = []
    for name in order[:_FACTS_MAX_TOOLS]:
        entry = agg[name]
        bits = [f"成功 {entry['ok']} 次"] if entry["ok"] else []
        if entry["failed"]:
            bits.append(f"失败 {entry['failed']} 次")
        points = entry["points"]
        shown: list[str] = []
        for key, value in list(points.items())[:6]:
            text = str(value)
            if len(text) > 40:
                text = text[:37] + "..."
            shown.append(f"{key}={text}")
        body = "，".join(bits + shown)
        parts.append(f"{name}：{body}" if body else f"{name}")
    if len(order) > _FACTS_MAX_TOOLS:
        parts.append(f"另有 {len(order) - _FACTS_MAX_TOOLS} 种工具未列出")
    line = "[程序记账·本轮实际发生的工具调用] " + "；".join(parts)
    return line if len(line) <= _FACTS_TEXT_LIMIT else line[:_FACTS_TEXT_LIMIT - 3] + "..."


_KEY_POINT_SCALARS = (
    "handle", "entity_id", "id", "name", "document", "layer", "text_style", "style",
    # 取数是不是被夹住了：这几个字段一进白名单，会话里就写得出「返回 200 / 共 523」，
    # 少了一半这件事不许只躺在插件返回体的一个布尔里
    "count", "total", "returned", "total_matched", "max_results", "next_offset",
    "limit", "offset", "nodes", "max_nodes", "max_entities", "depth_capped",
    "cap_arg", "cap_requested", "cap_applied", "cap_clamped",
    "truncated", "has_more",
    "units", "overwrote", "backup", "skipped", "applied", "message",
    "created", "existed", "changed", "deleted", "style_substituted",
    "color_aci", "color_aci_applied",
    # 批量下发的账：计划/送出/成功/失败 四个数不落进会话，事后就只剩模型那句「已完成」。
    # attempted/skipped 是断点续投的两个边界，rolled_back 落不进下一轮就会被当成真落下了几百条
    "planned", "sent", "succeeded", "failed", "failures_more", "not_reported",
    "attempted", "stopped_after_chunk", "rolled_back", "voided_steps",
    "chunk_size", "per_step_ms",
    "created_total", "dispatch", "dry_run",
)
_KEY_POINT_LISTS = ("layers", "blocks", "entities", "objects", "styles", "documents", "layouts", "items", "matches")
_KEY_POINT_TEXT_LISTS = ("style_warns", "warnings", "warns")


def _num(v: Any) -> float | int | None:
    """执行_num相关逻辑。"""

    if isinstance(v, bool):
        return None
    if isinstance(v, int):
        return v
    if isinstance(v, float):
        return round(v, 2)
    return None


def _bounds_points(bounds: dict[str, Any]) -> list[Any] | None:
    """bounds 历史上有 min/max 和 min_x/max_x 两种写法，先都归一成四元组（A8 才正式收敛）。"""

    mn, mx = bounds.get("min"), bounds.get("max")
    if isinstance(mn, (list, tuple)) and isinstance(mx, (list, tuple)) and len(mn) >= 2 and len(mx) >= 2:
        raw = [mn[0], mn[1], mx[0], mx[1]]
    else:
        raw = [bounds.get(k) for k in ("min_x", "min_y", "max_x", "max_y")]
    out: list[Any] = []
    for v in raw:
        n = _num(v)
        if n is None:
            return None
        out.append(n)
    return out


def headline_of(payload: Any) -> str:
    """取结果正文的第一句（`content[0].text`）——那是服务端写给人看的得数，不是错误文案。"""

    content = payload.get("content") if isinstance(payload, dict) else None
    if isinstance(content, list) and content and isinstance(content[0], dict):
        text = str(content[0].get("text") or "").strip()
        # 卡面这一行有长度上限，截了就要说破：悄悄少一个数比长一点更糟
        return text if len(text) <= 160 else text[:160] + "…（全文见详情）"
    return ""


def tool_key_points(data: Any, *, headline_only: bool = False) -> dict[str, Any]:
    """把工具返回里值得留档的字段挑出来：只存 ok/summary 的话，事后根本查不出画成了什么样。

    `headline_only=True` 给不碰外部世界的计算类工具（判据是服务端 `openWorldHint:false`）：
    那份白名单是为画图工具写的，`offset`/`count`/`name` 这类键在几何结果里是"偏距/点数/名称"，
    挑出来只会读成分页字段——真机 T32 的 `calc.station` 卡面就成了 `offset=3.0`。
    """

    if not isinstance(data, dict):
        return {}
    if headline_only:
        head = headline_of(data)
        return {"headline": head} if head else {}
    inner = data.get("data")
    if isinstance(inner, dict):
        # 插件返回有两套口径：字段直接挂在 data 下，或再包一层 data.data（A8 才收敛，这里两种都要读得出）
        data = {**data, **inner}
    out: dict[str, Any] = {}
    for key in _KEY_POINT_SCALARS:
        v = data.get(key)
        if isinstance(v, str):
            if v.strip():
                out[key] = v.strip()[:200]
        elif isinstance(v, bool):
            out[key] = v
        else:
            n = _num(v)
            if n is not None:
                out[key] = n
    for key in _KEY_POINT_LISTS:
        v = data.get(key)
        if isinstance(v, list):
            out[key] = len(v)
    for key in _KEY_POINT_TEXT_LISTS:
        v = data.get(key)
        if isinstance(v, list) and v:
            out[key] = [str(x)[:200] for x in v[:3]]
    if isinstance(data.get("bounds"), dict):
        bp = _bounds_points(data["bounds"])
        if bp is not None:
            out["bounds"] = bp
    by_type = data.get("by_type")
    if isinstance(by_type, dict) and by_type:
        out["by_type"] = {str(k): v for k, v in list(by_type.items())[:12] if isinstance(v, int) and not isinstance(v, bool)}
    if not out:
        # 白名单挑不出字段时退回正文那一句。计算类工具的得数只在正文里（返回合同钉着「正文永远写出得数」），
        # 落回「已返回结果」等于这一步干了什么没人看得见——真机 T32 的 calc.station 就是这样。
        head = headline_of(data)
        if head:
            out["headline"] = head
    return out


def format_key_points(points: dict[str, Any]) -> str:
    """执行_text相关逻辑。"""

    if not isinstance(points, dict):
        return ""
    parts: list[str] = []
    for k, v in points.items():
        if k == "headline":
            # 正文本来就是一整句人话，再挂个 headline= 前缀只会挡住得数
            parts.append(str(v))
        elif k == "bounds" and isinstance(v, list) and len(v) == 4:
            parts.append(f"bounds=({v[0]},{v[1]})-({v[2]},{v[3]})")
        elif k == "by_type" and isinstance(v, dict):
            parts.append("by_type=" + "/".join(f"{name}:{n}" for name, n in list(v.items())[:4]))
        elif isinstance(v, list):
            parts.append(f"{k}=" + "；".join(str(x) for x in v))
        else:
            parts.append(f"{k}={v}")
    return "，".join(parts)[:160]


def record_to_display_text(record: dict[str, Any]) -> str:
    """执行文字相关逻辑。"""
    
    role = str(record.get("role") or "")
    if role == "tool":
        tool = str(record.get("tool") or "")
        ok = record.get("ok")
        summary = str(record.get("summary") or "")
        mark = "成功" if ok is True else "失败"
        points = format_key_points(record.get("result") if isinstance(record.get("result"), dict) else {})
        line = f"⚙ 工具 {tool} {mark}" + (f"：{summary}" if summary else "")
        return line + (f"｜{points}" if points else "")

    text = str(record.get("text") or "")
    images = record.get("images")
    if isinstance(images, list) and images:
        names = [Path(p).name for p in images if isinstance(p, str) and p]
        if names:
            return (text + ("\n" if text else "")) + "[图片] " + ", ".join(names)
    return text
