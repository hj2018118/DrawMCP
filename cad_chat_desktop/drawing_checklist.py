"""确定性地拿「完成清单」与「本轮实际调用轨迹」做差。

真机上出现过：答「已完成绘图任务」而轨迹里根本没有画圆；话术要 7 个文字标签只落了 6 个；
说「最后缩放适配全图」而那一轮没调 zoom_extents。这里不靠模型自省，只按调用记录做差。
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Iterable

# 必须与 cad_mcp_server.skills.models.KNOWN_REQUIRE_KINDS 逐字相同，门里 A9 有漂移锁。
# 加一类判据要同时改两处 + 在这里实现一个算法，否则服务端收下、这里只会算前三类。
SUPPORTED_KINDS: tuple[str, ...] = ("tool_called", "entity_count", "measure")

# 话术里的数量说法 → 工具。只认这几个，认不出就不改清单，绝不猜。
# 完成度对照（answer_audit）用的是同一张表：一个判据不许有两份口径。
COUNT_KEYWORDS: tuple[tuple[str, str], ...] = (
    ("文字", "cad.add_text"),
    ("标注", "cad.add_text"),
    ("标签", "cad.add_text"),
    ("圆", "cad.draw_circle"),
    ("多段线", "cad.draw_polyline"),
    ("尺寸", "cad.add_dimension"),
)
_CN_NUMBERS = {"一": 1, "二": 2, "两": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9, "十": 10}


@dataclass(slots=True)
class NormalizedResult:
    """一次工具返回的归一化视图。"""

    count: int = 0
    entities: list[Any] = field(default_factory=list)
    ok: bool = True
    error: str = ""


@dataclass(slots=True)
class TraceEntry:
    """一次已完成的工具调用。"""

    tool: str
    call_id: str = ""
    ok: bool = True
    entity_count: int = 0
    error: str = ""


def _dig_entities(obj: Any) -> tuple[list[Any], int | None]:
    """从一层或两层 data 里取实体清单与计数：真实路径是 result.data.data，mock 是 result.data。"""

    ents: list[Any] = []
    counts: list[int] = []
    seen: set[int] = set()

    def walk(v: Any, depth: int) -> None:
        if depth > 3 or not isinstance(v, dict):
            return
        key = id(v)
        if key in seen:
            return
        seen.add(key)
        e = v.get("entities")
        if isinstance(e, list):
            ents.extend(x for x in e if isinstance(x, dict))
        c = v.get("count")
        if isinstance(c, int) and not isinstance(c, bool):
            counts.append(c)
        nested = v.get("data")
        if isinstance(nested, dict):
            walk(nested, depth + 1)

    walk(obj, 0)
    return ents, (max(counts) if counts else None)


def normalize_tool_result(raw: Any) -> NormalizedResult:
    """把任意形状的 tool 结果归一化；None/非字典都当成「没有实体」，绝不抛。"""

    if not isinstance(raw, dict):
        return NormalizedResult(count=0, ok=False, error="没有返回内容" if raw is None else f"返回不是对象（{type(raw).__name__}）")
    is_err = raw.get("isError") is True or raw.get("ok") is False
    err_txt = ""
    e = raw.get("error")
    if isinstance(e, dict):
        err_txt = str(e.get("message") or e.get("type") or "")
    elif isinstance(e, str):
        err_txt = e
    ents, count = _dig_entities(raw)
    if count is None:
        count = len(ents)
    return NormalizedResult(count=int(count), entities=ents, ok=not is_err, error=err_txt)


def build_trace(events: Iterable[Any]) -> list[TraceEntry]:
    """从 ToolEvent 流里重建调用轨迹：按 call_id 把 tool_call 与 tool_result 配成一条。"""

    order: list[str] = []
    by_id: dict[str, TraceEntry] = {}
    for ev in events:
        kind = getattr(ev, "kind", "")
        payload = getattr(ev, "payload", None)
        if not isinstance(payload, dict):
            continue
        cid = str(payload.get("call_id") or "")
        if kind == "tool_call":
            entry = TraceEntry(tool=str(getattr(ev, "name", "") or ""), call_id=cid, ok=True)
            key = cid or f"{entry.tool}#{len(order)}"
            by_id[key] = entry
            order.append(key)
        elif kind == "tool_result":
            key = cid or f"{getattr(ev, 'name', '') or ''}#{len(order)}"
            entry = by_id.get(key)
            if entry is None:
                entry = TraceEntry(tool=str(getattr(ev, "name", "") or ""), call_id=cid)
                by_id[key] = entry
                order.append(key)
            norm = normalize_tool_result(payload.get("result"))
            entry.ok = norm.ok
            entry.entity_count = norm.count
            entry.error = norm.error
    return [by_id[k] for k in order]


def count_claims(user_text: str) -> dict[str, int]:
    """话术里明说的数量：7 个文字标签 / 4 个标注。阿拉伯数字与一两三四都认，认不出就不改。"""

    text = str(user_text or "")
    out: dict[str, int] = {}
    pat = re.compile(r"(\d+|[一两二三四五六七八九十])\s*个\s*(" + "|".join(k for k, _ in COUNT_KEYWORDS) + ")")
    for m in pat.finditer(text):
        token = m.group(1)
        n = int(token) if token.isdigit() else _CN_NUMBERS.get(token, 0)
        tool = dict(COUNT_KEYWORDS)[m.group(2)]
        if n > 0:
            out[tool] = max(out.get(tool, 0), n)
    return out


def expected_from(requires: Any, user_text: str = "") -> list[dict[str, Any]]:
    """把技能包的完成清单转成做差用的条目，并按话术里明说的数量抬高下限。

    只会抬高，绝不会删掉或调低包里的固有项：规划器与执行器共用同一个模型，共享同一个盲区。
    """

    items: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    for r in requires or []:
        item = normalize_item(r)
        if not item["tool"] or item["id"] in seen_ids:
            continue
        seen_ids.add(item["id"])
        items.append(item)

    scanned = count_claims(user_text)
    by_tool = {i["tool"]: i for i in items}
    for tool, n in scanned.items():
        if tool in by_tool:
            # 用户话术里明说的数量是需求本身，要**覆盖**技能包里那个保守下限；
            # 「只抬高不降低」是拿来拦规划器偷删清单项的，不该拿来压用户的话
            by_tool[tool]["min"] = n
        else:
            items.append({"id": f"text.{tool}", "label": tool.split(".")[-1].replace("_", " "), "tool": tool, "kind": "tool_called", "min": n})
    return items


def normalize_item(r: Any) -> dict[str, Any]:
    """把清单项归一化：既吃技能包原始形状（expect 套在里面），也吃 expected_from 的输出。

    两种形状都会从不同调用方进来（服务端 SkillDef / 界面手改的清单），做差处不该假设只有一种。
    """

    if hasattr(r, "id") and not isinstance(r, dict):
        r = {"id": getattr(r, "id"), "label": getattr(r, "label"), "tool": getattr(r, "tool"), "expect": getattr(r, "expect", {})}
    r = r if isinstance(r, dict) else {}
    expect = r.get("expect") if isinstance(r.get("expect"), dict) else {}
    try:
        minimum = int(expect.get("min", r.get("min", 1)))
    except Exception:
        minimum = 1
    tool = str(r.get("tool") or "").strip()
    rid = str(r.get("id") or "").strip()
    return {
        "id": rid,
        "label": str(r.get("label") or rid or tool).strip(),
        "tool": tool,
        "kind": str(expect.get("kind") or r.get("kind") or "tool_called"),
        "min": max(1, minimum),
        # 判据来源决定守卫的语气：技能包/用户话术是需求，规划器的建议只是参考，
        # 拿后者喊「声明已完成但缺少」就是狼来了，喊两次用户就不再信这条红字了
        "source": str(r.get("source") or "pack"),
    }


def diff(checklist: Any, trace: Any) -> list[dict[str, Any]]:
    """清单 vs 轨迹：返回缺失项，每项带 reason 与实际/应有次数。"""

    entries = [t if isinstance(t, TraceEntry) else TraceEntry(tool=str(getattr(t, "tool", "") or "")) for t in (trace or [])]
    missing: list[dict[str, Any]] = []
    for raw in checklist or []:
        item = normalize_item(raw)
        tool = item["tool"]
        kind = item["kind"]
        want = int(item["min"])
        if not tool:
            continue
        hits = [t for t in entries if t.tool == tool]
        good = [t for t in hits if t.ok]
        base = {"id": item["id"], "label": item["label"], "tool": tool, "expected": want, "actual": len(good), "source": item["source"]}
        if kind not in SUPPORTED_KINDS:
            # 做不到就照实说做不到，不许当成「已通过」
            missing.append({**base, "reason": "这类判据桌面端不会算"})
            continue
        if not hits:
            missing.append({**base, "reason": "从未调用"})
            continue
        if not good:
            missing.append({**base, "reason": "调用失败"})
            continue
        if kind == "entity_count":
            # entity_count 数的是**落图实体数**，不是调用次数：一次 list_entities 带回 60 个实体就该算过。
            # 拿 want 去卡调用次数会让这条判据变成「逼模型重复调 55 次」，而它想拦的是「声称画完却图上是空的」。
            got = sum(t.entity_count for t in good)
            if got < want:
                missing.append({**base, "actual": got, "reason": "实体数不足"})
            continue
        if len(good) < want:
            missing.append({**base, "reason": "次数不足"})
            continue
    return missing


def render_missing_note(missing: Any) -> str:
    """轮次卡下的一行红字：模型说了什么不算数，缺了什么才算。

    技能包与用户话术里的判据缺了才喊红；规划器自己加的参考项缺了只附一句，
    免得它幻觉出的数字把守卫变成狼来了。
    """

    items = list(missing or [])
    if not items:
        return ""
    hard = [m for m in items if str(m.get("source") or "pack") != "planner"]
    soft = [m for m in items if str(m.get("source") or "pack") == "planner"]
    parts: list[str] = []
    for m in hard + soft:
        label = str(m.get("label") or m.get("tool") or "未知项")
        tool = str(m.get("tool") or "")
        reason = str(m.get("reason") or "")
        want = m.get("expected")
        got = m.get("actual")
        try:
            gap = f"（要 {int(want)} 次，只 {int(got)} 次）" if reason == "次数不足" else ""
        except Exception:
            gap = ""
        parts.append(f"{label}｜{tool}：{reason}{gap}")
    if not soft:
        return "声明已完成但缺少：" + "；".join(parts)
    if not hard:
        return "规划器建议未落实（程序不据此判定完成）：" + "；".join(parts)
    return "声明已完成但缺少：" + "；".join(parts[: len(hard)]) + f"。另有规划器建议 {len(soft)} 项未落实（不参与判定）"

