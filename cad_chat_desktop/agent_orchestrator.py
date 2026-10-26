"""三阶段协同：规划 → 执行 → 复核。

三次独立的 run_tool_calling_chat，各带全新的消息列表：真机上「23 条用例挤一个会话后模型
开始只描述不调用、甚至编造导出结果」就是历史污染造成的，阶段之间不共享消息从结构上断掉这条路。

规划与复核是独立的 LLM 阶段，但它们不掌握判据：清单的数字只来自技能包的 requires 与用户话术里
明说的数量，规划器的产出只在技能包没写 requires 时才参与判定（并且限量封顶、标注来源）；
复核的输入是 drawing_checklist 的确定性做差结果。规划器与执行器共用同一个模型，共享同一个盲区。
"""

from __future__ import annotations

import json
import time
from typing import Any, Callable

from cad_chat_desktop.agent_runtime import ToolEvent, TurnResult, run_tool_calling_chat
from cad_chat_desktop.drawing_checklist import diff, expected_from, normalize_item
from cad_chat_desktop.skills_runtime import BUILDER_FLOOR, FORBIDDEN_TOOLS, render_skill_prompt, reviewer_tools, subset_tools

PLANNER_SYSTEM = """你是绘图规划器。你没有任何工具，也不许调用工具：只把用户的要求整理成一份完成清单。

输出格式：只输出一个 JSON 对象，不要解释、不要代码块之外的字。
{"checklist": [{"id": "英文短名", "label": "给用户看的中文名", "tool": "cad.draw_xxx", "expect": {"kind": "tool_called", "min": 1}}]}

规则：
1. tool 只能从下面给出的可用工具名里选，一个都不许猜、不许改写。
2. 清单要覆盖用户点名的每一类要素（几条线、几个文字、是否缩放），数量只按用户这句话里明说的数字填。
3. 不许把用户没提到的东西加进来，也不许省略用户提到的东西。
4. 参数不全（缺坐标、缺数量）时输出 {"need_input": "要问用户的一句话"}，不要自己编参数。
5. 「技能包固有清单」由程序直接判定，不需要你照抄，你也改不动它的数量；只列用户这句话额外点名的要素。
6. 你不画图形：不要说「已完成」「已画出」，只输出 JSON。
"""

REVIEWER_SYSTEM = """你是绘图复核员。你只能查看图纸，不许画、不许改、不许删。

本轮的「完成清单 vs 实际调用轨迹」已由程序算好放在下面，那份差值是权威判据：
- 你要做的是用只读工具核对它有没有漏（例如清单说 4 个文字标注，图里是否真有 4 个实体），
- 然后照实报告缺了什么、下一步该补什么。
- 程序说齐了就不许编造问题；程序说缺了就不许替执行阶段辩护。
"""

# 兜底值。真正生效的优先级是：技能包自带的 agent.builder_max_* > 用户配置 > 这里。
# 与 AppConfig 的同名默认值必须一致，门里锁着这条（三处同源）。
_BUILDER_MAX_ITERS = 120
_BUILDER_MAX_TOOL_CALLS = 120
_REVIEWER_MAX_ITERS = 3
_REVIEWER_MAX_TOOL_CALLS = 8
# 技能包没写 requires 时才用规划器的清单：限量 + 封顶，防止它把「画 55 个标注」变成硬判据
_PLANNER_MAX_ITEMS = 6
_PLANNER_MAX_MIN = 12


def _num(cfg: Any, field: str, default: float) -> float:
    try:
        v = float(getattr(cfg, field, default) or 0)
    except Exception:
        return default
    return v if v > 0 else default


def _builder_cap_src(cfg: Any, skill: Any, field: str, floor: int) -> tuple[int, str]:
    """执行阶段两个上限的取值优先级：技能包自带 > 用户配置 > 模块兜底，并把**来源**一起带出来。

    技能包赢过全局配置是有意的：包作者知道自己那套骨架要多少步（道路横断面一次 ~80 个实体），
    全局配置说的是"这台机器一般给多少"。两边都不给才落到 floor。
    来源必须一起回显：界面上显示成"你设的 120"而实际生效的是包里的 200，就是拿回显骗人。
    """

    agent = skill.get("agent") if isinstance(skill, dict) else None
    candidates: list[tuple[Any, str]] = []
    if isinstance(agent, dict):
        candidates.append((agent.get(field), "pack"))
    candidates.append((getattr(cfg, field, 0), "config"))
    for raw, source in candidates:
        try:
            v = int(raw or 0)
        except (TypeError, ValueError):
            continue
        if v > 0:
            return v, source
    return floor, "floor"


def _builder_cap(cfg: Any, skill: Any, field: str, floor: int) -> int:
    """只要数值的那一份读法（优先级与 _builder_cap_src 同源，不许有第二套判据）。"""

    return _builder_cap_src(cfg, skill, field, floor)[0]


def resolve_builder_caps(cfg: Any, skill: Any) -> tuple[int, int, str, str]:
    """单回路与三阶段必须走同一个入口取这两个上限。

    以前只有三阶段读了配置，没命中技能那条直接吃模块默认——用户把回合数调到 300，
    在"不使用技能"的时候一个字都没生效，界面上还显示着他填的那个值。
    """

    iters, iters_src = _builder_cap_src(cfg, skill, "builder_max_iters", _BUILDER_MAX_ITERS)
    calls, calls_src = _builder_cap_src(cfg, skill, "builder_max_tool_calls", _BUILDER_MAX_TOOL_CALLS)
    return iters, calls, iters_src, calls_src


def _parse_plan(text: str) -> list[dict[str, Any]]:
    """从规划器的回答里取 checklist；读不出来就交空清单，由调用方降级用技能包清单。"""

    raw = str(text or "")
    start, end = raw.find("{"), raw.rfind("}")
    if start < 0 or end <= start:
        return []
    try:
        obj = json.loads(raw[start : end + 1])
    except Exception:
        return []
    if not isinstance(obj, dict):
        return []
    items = obj.get("checklist")
    return [normalize_item(i) for i in items if isinstance(i, dict)] if isinstance(items, list) else []


def _merge_checklist(
    pack_items: list[dict[str, Any]], plan_items: list[dict[str, Any]], allowed_tools: set[str]
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """判据（merged）与仅供参考的建议（advisory）。

    技能包写了 requires 时，规划器一个字都进不了判据：真机上它给 4 个标注的场景报过 ×55、×20，
    而 4B 模型本就数不清自己要几个文字，把它的数字喂给做差模块只会让守卫一片假红。
    数字只有一个来源——技能包 + 用户话术里明说的数量（那一步在 expected_from 里已经做完）。
    技能包没写 requires 时才采纳规划器的建议，并且限量、封顶、标 source="planner"，
    守卫知道这不是需求，就不会拿它喊「声明已完成」。
    """

    out = [dict(i, source="pack") for i in pack_items]
    advisory: list[dict[str, Any]] = []
    if pack_items:
        ids = {i["id"] for i in out}
        for it in plan_items:
            if str(it.get("id") or "") not in ids:
                advisory.append(dict(it, source="planner"))
        return out, advisory
    by_key: dict[str, dict[str, Any]] = {}
    for it in plan_items:
        tool = str(it.get("tool") or "")
        if not tool or tool in FORBIDDEN_TOOLS or tool not in allowed_tools:
            continue
        rid = str(it.get("id") or tool)
        if rid in by_key:
            continue
        if len(by_key) >= _PLANNER_MAX_ITEMS:
            advisory.append(dict(it, source="planner"))
            continue
        by_key[rid] = {**it, "id": rid, "min": min(int(it.get("min") or 1), _PLANNER_MAX_MIN), "source": "planner"}
    return list(by_key.values()), advisory



def _checklist_block(merged: list[dict[str, Any]], advisory: list[dict[str, Any]]) -> str:
    """执行阶段看到的清单：判定用的与仅供参考的分开写，别让模型把建议当成硬指标去凑数。"""

    lines = ["## 本轮清单（程序按这份判定完成度）"]
    lines += [f"- {i['label']}：{i['tool']} 至少 {i['min']} 次" for i in merged]
    if advisory:
        lines.append("## 规划器另建议这些（不判定完成度，按需采用，不必凑数）")
        lines += [f"- {i['label']}：{i['tool']}" for i in advisory]
    return "\n".join(lines)


def _emit(on_event: Callable[[ToolEvent], None] | None, kind: str, name: str, payload: dict[str, Any], agent: str) -> None:
    if on_event is None:
        return
    on_event(ToolEvent(kind=kind, name=name, payload={**(payload or {}), "agent": agent}))


def run_phases(
    cfg: Any,
    *,
    tools: list[Any],
    skill: dict[str, Any] | None,
    user_input: str,
    user_images: list[str] | None = None,
    history: list[Any] | None = None,
    on_event: Callable[[ToolEvent], None] | None = None,
    confirm: Callable[[str, dict[str, Any]], bool] | None = None,
    on_delta: Callable[[str], None] | None = None,
    should_stop: Callable[[], bool] | None = None,
    checklist: list[dict[str, Any]] | None = None,
    turn_deadline_seconds: float | None = None,
    write_tools: set[str] | None = None,
    inert_tools: set[str] | None = None,
) -> TurnResult:
    """按 规划 → 执行 → 复核 跑完一轮；任何阶段被停止或超时都立刻收口，不再请求下一个模型。"""

    def stopped() -> bool:
        return should_stop is not None and bool(should_stop())

    skill = skill if isinstance(skill, dict) else {}
    turn_budget = float(turn_deadline_seconds) if turn_deadline_seconds is not None else _num(cfg, "turn_deadline_seconds", 600.0)
    ends_at = time.monotonic() + turn_budget if turn_budget > 0 else None

    def out_of_time() -> bool:
        return ends_at is not None and time.monotonic() >= ends_at

    def timed_out(already: str) -> TurnResult:
        """整轮时限到了：要说清是哪一阶段被掐、后面哪几步没跑，别把「没跑」演成「跑完了」。"""

        pending = "执行与复核" if already == "规划" else "复核"
        _emit(on_event, "turn_stopped", "", {"reason": "turn_deadline", "stage": already, "not_run": pending, "turn_deadline_seconds": turn_budget}, "整轮")
        return TurnResult(f"已达到整轮时间上限（{int(turn_budget)} 秒）：{already}阶段之后停止，{pending}没有执行。", stopped="turn_deadline")

    pack_items = expected_from(checklist if checklist is not None else (skill.get("requires") or []), user_input)
    declared = {str(t).strip() for t in (skill.get("tools") or []) if str(t).strip()}
    allowed_tools = (declared or set(BUILDER_FLOOR)) | set(BUILDER_FLOOR)

    # ---- 规划：不 bind 任何工具，所以它既不能幻觉工具名，也不能自称画完了 ----
    merged, advisory = _merge_checklist(pack_items, [], allowed_tools)
    if declared:
        plan_text = (
            render_skill_prompt(skill)
            + "\n\n## 用户原话\n"
            + str(user_input or "")
            + "\n\n## 技能包固有清单（由程序判定，你无权修改）\n"
            + json.dumps(pack_items, ensure_ascii=False)
        )
        planned = run_tool_calling_chat(
            cfg,
            user_input="请把上面的要求整理成完成清单 JSON。",
            tools=[],
            history=[],
            system_prompt_extra=PLANNER_SYSTEM + "\n" + plan_text,
            agent="规划",
            max_iters=1,
            max_tool_calls=0,
            should_stop=should_stop,
            deadline_seconds=_num(cfg, "planner_deadline_seconds", 60.0),
        )
        if planned.stopped:
            return planned
        got = _parse_plan(planned.text)
        # 读不出 JSON 就照原样用技能包清单继续：规划失败不许把整轮打断
        merged, advisory = _merge_checklist(pack_items, got, allowed_tools)
        _emit(
            on_event,
            "plan",
            "",
            {
                "items": merged,
                "plan_text": planned.text[:400],
                "parsed": bool(got),
                # 规划器的产出什么时候参与判定，界面必须能说清：有固有清单时它只是参考，不是承诺
                "advisory": advisory,
                "advisory_only": bool(pack_items),
                "pack_item_count": len(pack_items),
            },
            "规划",
        )

    if stopped():
        return TurnResult("已停止：执行阶段没有开始。", stopped="user_stop")
    if out_of_time():
        return timed_out("规划")

    # ---- 执行：今天这条回路，按技能收窄工具、注入玩法与清单，并且不回灌历史 ----
    builder_tools = subset_tools(tools, skill, extra_read_only=inert_tools or ())
    iters_cap, calls_cap, iters_src, calls_src = resolve_builder_caps(cfg, skill)
    built = run_tool_calling_chat(
        cfg,
        user_input=user_input,
        user_images=user_images,
        tools=builder_tools,
        history=[],
        on_event=on_event,
        confirm=confirm,
        on_delta=on_delta,
        should_stop=should_stop,
        max_iters=iters_cap,
        max_tool_calls=calls_cap,
        agent_limits={
            "builder_max_iters": iters_cap,
            "builder_max_tool_calls": calls_cap,
            "iters_source": iters_src,
            "calls_source": calls_src,
        },
        # 提示词里那份「本轮只允许调用这些工具」必须与 builder_tools 同一批名字
        system_prompt_extra=render_skill_prompt(
            skill, execution_turn=True,
            allowed_names=[getattr(t, "name", "") for t in builder_tools]
        ) + "\n\n" + _checklist_block(merged, advisory),
        checklist=merged,
        agent="执行",
        deadline_seconds=_num(cfg, "builder_deadline_seconds", 240.0),
        write_tools=write_tools,
    )
    if built.stopped:
        return built

    if stopped():
        return built
    if out_of_time():
        return timed_out("执行")

    review_on = bool(skill.get("review", True)) if not isinstance(skill.get("agent"), dict) else bool(skill.get("agent", {}).get("review", True))
    if not review_on:
        return built

    # ---- 复核：只读工具，输入是程序算好的差值；它没有改写清单的权力 ----
    gap = built.missing or diff(merged, built.trace)
    facts = {
        "清单": merged,
        "程序做差结果": gap,
        # 分开写：复核员拿规划器的建议去喊「缺了」，守卫就又被模型接管了
        "规划器建议（不判定完成度）": advisory,
        "实际调用": [{"tool": t.tool, "ok": t.ok, "entities": t.entity_count} for t in built.trace],
        "执行阶段的说法": built.text[:600],
    }
    checked = run_tool_calling_chat(
        cfg,
        user_input="请核对上面的差值，报告还缺什么、下一步补哪一步。",
        tools=reviewer_tools(tools),
        history=[],
        system_prompt_extra=REVIEWER_SYSTEM + "\n\n## 本轮事实（程序算出，权威）\n" + json.dumps(facts, ensure_ascii=False),
        agent="复核",
        max_iters=_REVIEWER_MAX_ITERS,
        max_tool_calls=_REVIEWER_MAX_TOOL_CALLS,
        should_stop=should_stop,
        on_event=on_event,
        confirm=confirm,
        on_delta=None,
        deadline_seconds=_num(cfg, "reviewer_deadline_seconds", 60.0),
    )
    if checked.stopped:
        # 复核没跑成不许抹掉执行阶段的成果：正文仍旧给用户，只是说明复核被中断
        return TurnResult(built.text + "\n\n（复核阶段被中断：" + str(checked.stopped) + "）", stopped=built.stopped, trace=built.trace, missing=built.missing)
    text = built.text if not checked.text.strip() else built.text + "\n\n复核：" + checked.text.strip()
    return TurnResult(text, stopped=None, trace=built.trace, missing=built.missing)
