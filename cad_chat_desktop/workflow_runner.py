"""确定性工作流的执行核：解析、参数渲染、必填校验、按步执行。

桌面端的「运行工作流」按钮与模型自己判断要不要调用的 `cad.run_skill_workflow` 工具
共用这一份实现——两条路径的语义（缺参数怎么说、失败怎么算、确认怎么走）必须一模一样。
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any, Callable, Iterable

# 「这个输入没给」的哨兵：不能拿 None 当哨兵，None 也可能是用户显式填的值
class _Missing:
    def __repr__(self) -> str:  # pragma: no cover - 只用于报错文案
        return "<缺失>"


_MISS = _Missing()


class WorkflowError(RuntimeError):
    """工作流层面的失败：消息要能直接给用户看。"""


class _Stopped(Exception):
    """内部信号：用户在某一步前按了停止。不是失败，整条按已取消收尾。"""


class _Denied(Exception):
    """内部信号：这一步没拿到确认授权。args 里带工具名，取消摘要要点名是哪一步。"""


def render_template(tpl: Any, inputs: dict[str, Any]) -> Any:
    """把 arguments_template 渲染成真实参数。

    对象键缺值 → 整个键丢掉（可选参数就是这个语义）；
    数组元素缺值 → 当场报错：丢掉一个点会让整条几何悄悄错位，发 null 更糟。
    """

    def walk(v: Any, *, in_list: bool) -> Any:
        if isinstance(v, dict):
            out: dict[str, Any] = {}
            for k, sub in v.items():
                rv = walk(sub, in_list=False)
                if rv is _MISS:
                    continue
                out[str(k)] = rv
            return out
        if isinstance(v, list):
            return [walk(it, in_list=True) for it in v]
        if isinstance(v, str):
            s = v.strip()
            if s.startswith("{{") and s.endswith("}}") and len(s) >= 4:
                key = s[2:-2].strip()
                if not key:
                    if in_list:
                        raise WorkflowError("模板里有空的占位符 {{}}")
                    return _MISS
                if key not in inputs or inputs[key] is None:
                    if in_list:
                        raise WorkflowError(f"数组里引用了没有的输入 {key!r}")
                    return _MISS
                return inputs[key]
            return v
        return v

    return walk(tpl, in_list=False)


@dataclass(slots=True)
class InputField:
    """一个参数输入项：界面按它生成表单，模型按它填 inputs。"""

    name: str
    label: str = ""
    type: str = "string"
    required: bool = False
    description: str = ""
    default: Any = None
    choices: list[Any] = field(default_factory=list)


@dataclass(slots=True)
class WorkflowSpec:
    skill_id: str
    name: str
    description: str
    steps: list[dict[str, Any]]
    inputs_schema: dict[str, Any] = field(default_factory=dict)


def parse_workflow(skill: Any) -> WorkflowSpec:
    """从 /skills/{id} 的明细里取出 workflow；形状不对就说人话。"""

    if not isinstance(skill, dict):
        raise WorkflowError("技能明细不是对象，取不到工作流")
    sid = str(skill.get("id") or skill.get("skill_id") or "").strip()
    wf = skill.get("workflow") if isinstance(skill.get("workflow"), dict) else {}
    definition = wf.get("definition")
    if not isinstance(definition, str) or not definition.strip():
        raise WorkflowError(f"技能 {sid or '?'} 没有可用的工作流定义（workflow definition is empty）")
    try:
        obj = json.loads(definition)
    except Exception as e:
        raise WorkflowError(f"技能 {sid or '?'} 的工作流定义不是合法 JSON：{e}") from e
    steps = obj.get("steps") if isinstance(obj, dict) else None
    if not isinstance(steps, list) or not steps:
        raise WorkflowError(f"技能 {sid or '?'} 的工作流没有任何步骤（workflow steps is empty）")
    return WorkflowSpec(
        skill_id=sid,
        name=str(skill.get("name") or sid),
        description=str(obj.get("description") or skill.get("description") or ""),
        steps=[s for s in steps],
        inputs_schema=obj.get("inputs_schema") if isinstance(obj.get("inputs_schema"), dict) else {},
    )


def referenced_inputs(spec: WorkflowSpec) -> list[str]:
    """steps 里所有 {{key}} 用到的输入名（schema 没写全时的兜底）。"""

    found: list[str] = []

    def walk(v: Any) -> None:
        if isinstance(v, dict):
            for sub in v.values():
                walk(sub)
        elif isinstance(v, list):
            for it in v:
                walk(it)
        elif isinstance(v, str):
            s = v.strip()
            if s.startswith("{{") and s.endswith("}}") and len(s) >= 4:
                key = s[2:-2].strip()
                if key and key not in found:
                    found.append(key)

    for step in spec.steps:
        walk(step.get("arguments_template") if isinstance(step, dict) else None)
    return found


def input_fields(spec: WorkflowSpec) -> list[InputField]:
    """生成表单/工具说明用的输入清单：以 inputs_schema 为准，schema 漏写的按模板里出现的补。"""

    props = spec.inputs_schema.get("properties") if isinstance(spec.inputs_schema.get("properties"), dict) else {}
    required = {str(k) for k in (spec.inputs_schema.get("required") or [])}
    out: list[InputField] = []
    seen: set[str] = set()
    for name, meta in props.items():
        m = meta if isinstance(meta, dict) else {}
        key = str(name)
        seen.add(key)
        choices = m.get("enum") if isinstance(m.get("enum"), list) else []
        out.append(
            InputField(
                name=key,
                label=str(m.get("title") or key),
                type=str(m.get("type") or "string"),
                required=key in required,
                description=str(m.get("description") or ""),
                default=m.get("default"),
                choices=list(choices),
            )
        )
    for key in referenced_inputs(spec):
        if key in seen:
            continue
        out.append(InputField(name=key, label=key, type="string", required=key in required, description="（schema 没声明，按模板推出来的）"))
    return out


def missing_required(spec: WorkflowSpec, inputs: dict[str, Any]) -> list[str]:
    """缺哪些必填输入（空字符串也算没填）。"""

    return [f.name for f in input_fields(spec) if f.required and (f.name not in inputs or inputs[f.name] in (None, ""))]


@dataclass(slots=True)
class StepEvent:
    """给上层转成 UI 事件/日志的一步通知。"""

    kind: str  # workflow_step | workflow_result | workflow_error
    index: int
    tool: str
    payload: dict[str, Any]


def run_steps(
    spec: WorkflowSpec,
    inputs: dict[str, Any],
    *,
    call_tool: Callable[[str, dict[str, Any]], Any],
    confirm: Callable[[str, dict[str, Any]], bool] | None = None,
    should_stop: Callable[[], bool] | None = None,
    on_event: Callable[[StepEvent], None] | None = None,
    compute: Callable[[str, dict[str, Any]], dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """按 steps 顺序执行。

    返回的摘要里 steps/skipped/failed 三个数互不重复计：失败的一步既不算执行也不算跳过。
    抛 WorkflowError 表示整条中止（必填缺失、没标 continue 的步骤失败、模板引用了不存在的输入）。

    两种步骤：`{"tool": ...}` 直接发一次 MCP 调用；`{"compute": ...}` 先让服务端把工程参数
    换算成一串 ops，再逐条走与 tool 步完全相同的执行路径（同一套 confirm/should_stop/on_event）。
    """

    lack = missing_required(spec, inputs)
    if lack:
        raise WorkflowError("缺少必填输入：" + "、".join(lack))

    results: list[dict[str, Any]] = []
    skipped = 0
    failed_tools: list[str] = []
    computed: dict[str, Any] = {}

    def _fail_step(out: Any) -> str:
        msg = ""
        if isinstance(out, dict):
            err = out.get("error")
            msg = str((err or {}).get("message") if isinstance(err, dict) else (out.get("message") or ""))[:200]
        return msg

    def _exec(index: int, tool: str, args: dict[str, Any], on_error: str) -> str:
        """执行一步，回 'done'（已执行）/'failed'（失败但被 continue 容忍）/'skipped'（没执行）。

        三者不许混：failed 的一步既不算执行也不算跳过，否则三个数会重复计同一件事。
        抛 WorkflowError 表示整条中止。
        """

        if should_stop is not None and should_stop():
            raise _Stopped()
        if confirm is not None and not confirm(tool, args):
            raise _Denied(tool)
        if on_event is not None:
            on_event(StepEvent("workflow_step", index, tool, {"args": args}))
        try:
            out = call_tool(tool, args)
        except Exception as e:
            if on_error == "continue":
                failed_tools.append(tool)
                if on_event is not None:
                    on_event(StepEvent("workflow_error", index, tool, {"error": f"{type(e).__name__}: {e}"}))
                return "failed"
            raise WorkflowError(f"第 {index + 1} 步（{tool}）调用失败：{e}") from e
        if on_event is not None:
            on_event(StepEvent("workflow_result", index, tool, {"result": out}))
        if isinstance(out, dict) and (out.get("ok") is False or out.get("isError") is True):
            msg = _fail_step(out)
            failed_tools.append(tool)
            if on_error == "continue":
                if on_event is not None:
                    on_event(StepEvent("workflow_error", index, tool, {"error": msg or "工具返回失败"}))
                return "failed"
            raise WorkflowError(f"tool failed: {tool}" + (f"（{msg}）" if msg else ""))
        results.append({"tool": tool, "result": out})
        return "done"

    def _stopped_summary(tool: str) -> dict[str, Any]:
        return {"cancelled": True, "stopped": True, "tool": tool, "skill_id": spec.skill_id,
                "steps": len(results), "skipped": skipped, "failed": len(failed_tools),
                "failed_tools": failed_tools, "results": results[-3:], "computed": computed}

    cursor = 0
    for i, step in enumerate(spec.steps):
        if not isinstance(step, dict):
            skipped += 1
            continue
        compute_name = str(step.get("compute") or "").strip()
        tool = str(step.get("tool") or "").strip()
        on_error = str(step.get("on_error") or "").strip().lower()

        if compute_name:
            if compute is None:
                raise WorkflowError(f"第 {i + 1} 步要跑计算模块 {compute_name!r}，但当前连接不支持服务端计算")
            tpl = step.get("inputs")
            vals = render_template(tpl, inputs) if isinstance(tpl, dict) and tpl else dict(inputs)
            if should_stop is not None and should_stop():
                return _stopped_summary("（用户停止）")
            try:
                res = compute(compute_name, vals if isinstance(vals, dict) else {})
            except Exception as e:
                if on_error == "continue":
                    skipped += 1
                    continue
                raise WorkflowError(f"第 {i + 1} 步（计算 {compute_name}）失败：{e}") from e
            if not isinstance(res, dict) or res.get("ok") is False or res.get("isError") is True:
                msg = str(((res or {}).get("error") or {}).get("message")) if isinstance(res, dict) else ""
                if on_error == "continue":
                    skipped += 1
                    continue
                raise WorkflowError(f"计算 {compute_name} 没成功：{msg or '服务端未给出原因'}")
            computed[compute_name] = {k: res.get(k) for k in
                                      ("derived", "warnings", "defaults_applied", "linetype_applied", "linetype_ignored", "linetype_unverified")
                                      if res.get(k)}
            ops = res.get("ops")
            if not isinstance(ops, list) or not ops:
                raise WorkflowError(f"计算 {compute_name} 没返回任何步骤（ops 为空）")
            emitted = 0
            for op in ops:
                if not isinstance(op, dict):
                    continue
                op_tool = str(op.get("tool") or "").strip()
                if not op_tool:
                    continue
                op_args = op.get("arguments") if isinstance(op.get("arguments"), dict) else {}
                op_err = str(op.get("on_error") or "").strip().lower() or on_error
                try:
                    if _exec(cursor, op_tool, op_args, op_err) == "done":
                        emitted += 1
                except _Stopped:
                    return _stopped_summary("（用户停止）")
                except _Denied as e:
                    return _stopped_summary(str(e) or "（未获授权）")
                cursor += 1
            computed[compute_name] = {**computed.get(compute_name, {}), "emitted": emitted}
            continue

        if not tool:
            skipped += 1
            continue
        if should_stop is not None and should_stop():
            return _stopped_summary("（用户停止）")
        tpl = step.get("arguments_template")
        if not isinstance(tpl, (dict, list)):
            tpl = {}
        try:
            args = render_template(tpl, inputs)
        except WorkflowError as e:
            raise WorkflowError(f"第 {i + 1} 步（{tool}）：{e}；数组元素不能靠丢键绕过") from e
        if not isinstance(args, dict):
            args = {}
        try:
            _exec(cursor, tool, args, on_error)
        except _Stopped:
            return _stopped_summary("（用户停止）")
        except _Denied as e:
            return _stopped_summary(str(e) or "（未获授权）")
        cursor += 1

    return {"skill_id": spec.skill_id, "steps": len(results), "skipped": skipped, "failed": len(failed_tools),
            "failed_tools": failed_tools, "results": results[-3:], "computed": computed}


def step_label(step: Any) -> str:
    """给模型和界面看的步骤名：计算步没有 tool，不能显示成 '?'。"""

    s = step if isinstance(step, dict) else {}
    tool = str(s.get("tool") or "").strip()
    if tool:
        return tool
    name = str(s.get("compute") or "").strip()
    return f"compute:{name}" if name else "?"


def describe_workflow_for_model(specs: Iterable[tuple[str, str, WorkflowSpec]]) -> str:
    """给模型看的骨架清单：哪条技能带哪几步、要哪些参数。"""

    lines: list[str] = []
    for sid, skill_name, spec in specs:
        fields = input_fields(spec)
        steps = " → ".join(step_label(s) for s in spec.steps)
        need = "、".join(f"{f.name}{'' if f.required else '(可选)'}" for f in fields) or "无参数"
        lines.append(f"- {sid}（{skill_name}）：{steps}；参数：{need}")
    return "\n".join(lines)
