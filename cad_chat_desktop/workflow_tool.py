"""把「技能自带的确定性骨架」做成一个模型可以调用的工具。

要不要调用由模型判断：描述里写清「什么时候该用、什么时候别用」，
它判断对了就一次做完固定前置步骤，判断错了也只是多花一次调用，不会改坏图。
"""

from __future__ import annotations

import json
from typing import Any, Callable

from langchain_core.tools import StructuredTool

from cad_chat_desktop.agent_runtime import emit_skeleton_step
from cad_chat_desktop.workflow_runner import (
    StepEvent,
    WorkflowError,
    WorkflowSpec,
    describe_workflow_for_model,
    input_fields,
    parse_workflow,
    run_steps,
    step_label,
)

WORKFLOW_TOOL_NAME = "cad.run_skill_workflow"


def _forward_step(ev: StepEvent) -> None:
    """把骨架内部的每一步转成本轮轨迹里的一条 tool_call/tool_result。

    不转的话，复核阶段看到的只有「cad.run_skill_workflow 调了一次」，
    里面真正落图的几十步在轨迹里不存在，完成清单会指着一次成功的骨架说「从未调用」。
    """

    cid = f"wf{ev.index}"
    if ev.kind == "workflow_step":
        emit_skeleton_step("tool_call", ev.tool, {"args": ev.payload.get("args"), "call_id": cid, "skeleton": True})
    elif ev.kind == "workflow_result":
        emit_skeleton_step("tool_result", ev.tool, {"result": ev.payload.get("result"), "call_id": cid, "skeleton": True})
    elif ev.kind == "workflow_error":
        emit_skeleton_step(
            "tool_result", ev.tool,
            {"result": {"ok": False, "isError": True, "error": {"message": str(ev.payload.get("error") or "")}}, "call_id": cid, "skeleton": True},
        )


def spec_from_summary(summary: dict[str, Any]) -> WorkflowSpec | None:
    """列表接口给的 summary 就够造出 spec（带 workflow_steps 与 inputs_schema），不必再拉明细。

    但骨架里有计算步、而这个包的计算模块又没获准执行时，**这条骨架根本不能跑**：
    道路横断面迁成上传包后就是这个样子——steps 里写着 compute，服务端却按信任档拒执行。
    把它继续交给模型只会得到「第 1 步失败」，所以这里直接判成没有可用骨架。
    """

    if not isinstance(summary, dict):
        return None
    steps = summary.get("workflow_steps")
    if not isinstance(steps, list) or not steps:
        return None
    has_compute_step = any(isinstance(s, dict) and str(s.get("compute") or "").strip() for s in steps)
    if has_compute_step and not summary.get("has_compute"):
        return None
    return WorkflowSpec(
        skill_id=str(summary.get("id") or ""),
        name=str(summary.get("name") or summary.get("id") or ""),
        description=str(summary.get("description") or ""),
        steps=[s for s in steps if isinstance(s, dict)],
        inputs_schema=summary.get("inputs_schema") if isinstance(summary.get("inputs_schema"), dict) else {},
    )


def workflow_specs(skills: Any) -> dict[str, WorkflowSpec]:
    out: dict[str, WorkflowSpec] = {}
    for s in skills or []:
        spec = spec_from_summary(s if isinstance(s, dict) else {})
        if spec is None or not spec.skill_id:
            continue
        out[spec.skill_id] = spec
    return out


def _describe(spec: WorkflowSpec) -> str:
    fields = input_fields(spec)
    steps = " → ".join(step_label(st) for st in spec.steps)
    need = "、".join(f"{f.name}{'(必填)' if f.required else '(可选)'}" for f in fields) or "无参数"
    return f"{spec.skill_id}：{steps}；参数：{need}"


def make_compute(mcp: Any, skill_id: str) -> Callable[[str, dict[str, Any]], dict[str, Any]]:
    """服务端计算面的调用适配器：模型调骨架与界面「运行工作流」按钮共用同一条实现。

    两条路径的语义必须一模一样，否则同一个骨架会出现「按钮能跑、模型不能跑」。
    """

    def compute(name: str, inputs: dict[str, Any]) -> dict[str, Any]:
        fn = getattr(mcp, "skills_compute", None)
        if fn is None:
            raise RuntimeError("当前连接的客户端没有服务端计算面接口，请升级桌面端")
        code, obj = fn(skill_id, inputs)
        if code != 200:
            msg = str(((obj or {}).get("error") or {}).get("message") or "") if isinstance(obj, dict) else ""
            raise RuntimeError(msg or f"服务端计算面返回 HTTP {code}")
        return obj if isinstance(obj, dict) else {}

    return compute


def build_workflow_tool(
    *,
    mcp: Any,
    skills: Any,
    confirm: Callable[[str, dict[str, Any]], bool] | None = None,
    should_stop: Callable[[], bool] | None = None,
    default_skill_id: str = "",
) -> StructuredTool | None:
    """有带骨架的技能才造这个工具；一个都没有就返回 None（不给模型多余的选择）。

    `default_skill_id` 是本轮已绑定的技能：模型在补参数那一轮常常只写「skill_id 我上一句说过了」，
    缺它只会拿到一句参数校验失败，然后它就去手搓坐标。这里替它补上，并在返回里如实说补了谁。
    """

    specs = workflow_specs(skills)
    if not specs:
        return None

    catalog = "\n".join(_describe(spec) for spec in specs.values())
    fallback = str(default_skill_id or "").strip() if str(default_skill_id or "").strip() in specs else ""

    def run_skill_workflow(skill_id: str = "", inputs: dict | None = None) -> str:
        """按技能包里声明的确定性骨架跑固定前置步骤。"""

        sid = str(skill_id or "").strip()
        substituted = ""
        if not sid and fallback:
            sid = fallback
            substituted = fallback
        spec = specs.get(sid)
        if spec is None:
            known = "、".join(sorted(specs)) or "（当前没有带工作流的技能）"
            extra = "" if sid else "本轮也没绑定技能，所以没得默认。"
            return json.dumps(
                {
                    "ok": False,
                    "isError": True,
                    "error": {"type": "unknown_workflow", "message": f"技能 {sid or '<空>'} 没有可用的确定性骨架。{extra}可用的有：{known}".replace("{known}", known)},
                    "hint": "只有列出来的 skill_id 能调；没有骨架就直接按普通工具一步步画。",
                },
                ensure_ascii=False,
            )
        vals = inputs if isinstance(inputs, dict) else {}

        try:
            summary = run_steps(
                spec,
                vals,
                call_tool=mcp.tools_call,
                confirm=confirm,
                should_stop=should_stop,
                on_event=_forward_step,
                compute=make_compute(mcp, sid),
            )
        except WorkflowError as e:
            return json.dumps(
                {"ok": False, "isError": True, "error": {"type": "workflow_failed", "message": str(e)}, "skill_id": sid,
                 **({"skill_id_substituted": substituted} if substituted else {}),
                 "hint": "按 message 补齐参数或改用普通工具逐步画。"},
                ensure_ascii=False,
            )
        cancelled = bool(summary.get("cancelled"))
        payload = {
            "ok": not cancelled and int(summary.get("failed") or 0) == 0,
            "isError": cancelled or int(summary.get("failed") or 0) > 0,
            "skill_id": sid,
            "executed": summary.get("steps"),
            "skipped": summary.get("skipped"),
            "failed": summary.get("failed"),
            "failed_tools": summary.get("failed_tools"),
            "cancelled": cancelled,
        }
        if substituted:
            # 生效值必须回显：模型要知道是它没传、系统替它补的，别以为骨架自己认识这条路
            payload["skill_id_substituted"] = substituted
        # 算出来的数必须回给模型：它要照实报路基宽/坡脚位置，而不是再自己编一遍
        if summary.get("computed"):
            payload["computed"] = summary["computed"]
        if cancelled:
            payload["error"] = {"type": "cancelled", "message": "这一步没获授权或被停止，骨架没有跑完"}
            payload["hint"] = "别原样重试：先问用户要不要继续，或改用普通工具。"
        return json.dumps(payload, ensure_ascii=False)

    description = (
        "运行某个技能包里**已声明的确定性骨架**。\n"
        "两种步骤：`tool` 步按顺序发固定的 MCP 调用；`compute` 步先让服务端把工程参数**算成**几十个实体步骤"
        "（坐标、尺寸、标注全由代码算，不靠你手算），再逐条落图。\n"
        "什么时候用：用户点名的正是这套步骤，且工程参数你已经给全——一次调用做完，比你自己算坐标逐步画少出错。\n"
        "什么时候别用：参数还缺（先问用户，别填猜的值），或用户要的是骨架之外的零散修改。\n"
        "skill_id：一般要显式给；本轮已经绑定技能时可以不填，会按绑定的那个骨架跑，返回里的 "
        "skill_id_substituted 会说明是系统替你补的。\n"
        "返回里的 computed.derived 是**算出来的真实数字**，回答用户时照它说，不要另编。\n"
        f"可用骨架：\n{catalog}"
    )

    return StructuredTool.from_function(
        func=run_skill_workflow,
        name=WORKFLOW_TOOL_NAME,
        description=description,
    )


def workflow_catalog(skills: Any) -> str:
    """给提示词用的一行式清单（模型在技能注入里也要看得见骨架）。"""

    specs = workflow_specs(skills)
    if not specs:
        return ""
    return describe_workflow_for_model([(sid, spec.name, spec) for sid, spec in sorted(specs.items())])
