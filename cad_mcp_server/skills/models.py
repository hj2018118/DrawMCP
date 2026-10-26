"""模块功能封装。"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any

# 完成清单里认得的判据种类。桌面端 drawing_checklist.SUPPORTED_KINDS 必须与这里逐字相同，
# 门里 A9 有一条漂移锁；加一类要同时改两处，否则服务端收下、复核装会算。
KNOWN_REQUIRE_KINDS: tuple[str, ...] = ("tool_called", "entity_count", "measure")


@dataclass(slots=True)
class SkillPrompt:
    """类型封装。"""
    
    system: str = ""
    notes: str = ""
    risk: str = ""
    def as_dict(self) -> dict[str, Any]:
        """执行as_dict相关逻辑。"""
        
        return {"system": self.system, "notes": self.notes, "risk": self.risk}


@dataclass(slots=True)
class SkillWorkflow:
    """类型封装。"""
    
    kind: str = ""
    definition: str = ""
    definition_path: str = ""

    def as_dict(self) -> dict[str, Any]:
        """执行as_dict相关逻辑。"""
        
        return {"kind": self.kind, "definition": self.definition, "definition_path": self.definition_path}
@dataclass(slots=True)
class SkillExample:
    """类型封装。"""
    
    title: str
    input: dict[str, Any]
    expected: dict[str, Any]

    def as_dict(self) -> dict[str, Any]:
        """执行as_dict相关逻辑。"""
        
        return {"title": self.title, "input": self.input, "expected": self.expected}


@dataclass(slots=True)
class SkillRequirement:
    """完成清单里的一项：复核阶段拿它和实际调用轨迹做差。"""

    id: str = ""
    label: str = ""
    tool: str = ""
    expect: dict[str, Any] = field(default_factory=dict)

    def as_dict(self) -> dict[str, Any]:
        """执行as_dict相关逻辑。"""

        return {"id": self.id, "label": self.label, "tool": self.tool, "expect": dict(self.expect)}


@dataclass(slots=True)
class SkillRouting:
    """命中判定：话术里出现这些词就用本技能。绝不许靠模型自己决定要不要加载。"""

    keywords: list[str] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        """执行as_dict相关逻辑。"""

        return {"keywords": list(self.keywords)}


@dataclass(slots=True)
class SkillAgentPolicy:
    """技能自带的三阶段策略；未设置的字段一律不下发，交给桌面端默认值。"""

    review: bool = True
    builder_max_iters: int = 0
    builder_max_tool_calls: int = 0

    def as_dict(self) -> dict[str, Any]:
        """执行as_dict相关逻辑。"""

        return {"review": self.review, "builder_max_iters": self.builder_max_iters, "builder_max_tool_calls": self.builder_max_tool_calls}


@dataclass(slots=True)
class SkillDef:
    """类型封装。"""
    
    skill_id: str
    name: str
    version: str
    description: str
    tags: list[str]
    tools: list[str]
    prompt: SkillPrompt
    workflow: SkillWorkflow
    examples: list[SkillExample]
    source_path: str = ""
    body: str = ""
    body_path: str = ""
    requires: list[SkillRequirement] = field(default_factory=list)
    routing: SkillRouting = field(default_factory=SkillRouting)
    agent: SkillAgentPolicy = field(default_factory=SkillAgentPolicy)
    origin: str = "builtin"
    source_kind: str = "toml"
    ignored_keys: list[str] = field(default_factory=list)
    # 技能自带的确定性计算模块（{"module": "x.py", "entry": "fn"}）；导入包要显式开关才执行
    compute: dict[str, Any] = field(default_factory=dict)
    # 包里**声明**了计算模块（哪怕因为信任档没获准执行）：界面要靠它区分
    # 「不带 py」与「带了 py 但当前不执行」——这两件事用户要做的动作完全不同。
    compute_declared: bool = False
    compute_module: str = ""
    # 包内 .py 的展示信息（全部来自语法树，绝不含执行结果）：界面要靠它把函数表、入口参数、
    # 危险能力放进 tooltip——鼠标路径上不许发 HTTP
    python_info: dict[str, Any] = field(default_factory=dict)
    # 按插件管理的当前状态：停用中的包不进列表、不参与匹配、不能跑，但文件还在、可恢复
    enabled: bool = True

    def workflow_steps_summary(self) -> list[dict[str, Any]]:
        """把 definition 里的 steps 摊成界面能直接渲染的清单。

        列表页只给 summary：不带这个，技能页的「步骤」树和参数表单就只能再去拉一次明细，
        而那一下是发在 GUI 线程上的（界面会冻）。
        """

        try:
            obj = json.loads(self.workflow.definition) if str(self.workflow.definition or "").strip() else {}
        except Exception:
            return []
        steps = obj.get("steps") if isinstance(obj, dict) else None
        if not isinstance(steps, list):
            return []
        out: list[dict[str, Any]] = []
        for i, step in enumerate(steps):
            if not isinstance(step, dict):
                continue
            out.append(
                {
                    "index": i,
                    "name": str(step.get("name") or f"步骤 {i + 1}"),
                    "tool": str(step.get("tool") or ""),
                    # 计算步没有 tool：它先让服务端算，再把算出来的 ops 摊成后续步骤
                    "compute": str(step.get("compute") or ""),
                    "inputs": step.get("inputs") if isinstance(step.get("inputs"), (dict, str)) else {},
                    "on_error": str(step.get("on_error") or ""),
                    "arguments_template": step.get("arguments_template") if isinstance(step.get("arguments_template"), (dict, list)) else {},
                }
            )
        return out

    def workflow_inputs_schema(self) -> dict[str, Any]:
        try:
            obj = json.loads(self.workflow.definition) if str(self.workflow.definition or "").strip() else {}
        except Exception:
            return {}
        schema = obj.get("inputs_schema") if isinstance(obj, dict) else None
        return schema if isinstance(schema, dict) else {}

    def as_summary(self) -> dict[str, Any]:
        """执行as_summary相关逻辑。"""
        
        return {
            "id": self.skill_id,
            "name": self.name,
            "version": self.version,
            "description": self.description,
            "tags": list(self.tags),
            "tools": list(self.tools),
            # 来源必须可标注：导入的技能正文会被注入模型提示词，它不是内置约定
            "origin": self.origin,
            "has_body": bool(self.body.strip()),
            "requires_count": len(self.requires),
            "triggers": list(self.routing.keywords),
            # 列表页只有 summary，界面要靠这个字段决定「运行工作流」显示不显示；
            # 少了它，界面只能去读 summary 里根本不存在的 workflow，会把每个包都判成没工作流
            "has_workflow": bool(str(self.workflow.definition or "").strip()),
            "workflow_steps": self.workflow_steps_summary(),
            "inputs_schema": self.workflow_inputs_schema(),
            # 计算模块是否随本包生效；界面按它决定要不要提示「几何由代码算」
            "has_compute": bool(self.compute.get("module")),
            "compute": dict(self.compute),
            # 三态判据：declared=包里写了 compute，executable=当前这档信任允许跑
            "compute_declared": bool(self.compute_declared),
            "compute_module": self.compute_module,
            "compute_executable": bool(self.compute.get("module")),
            "python": self.python_summary(),
            # 插件化管理：界面要靠这两个字段决定按钮是「删除」还是「停用/恢复」
            "enabled": self.enabled,
            "deletable": self.origin == "user",
        }

    def python_summary(self) -> dict[str, Any]:
        """包内每份 `.py` 的函数表、入口参数与危险能力清单；没有 .py 就回空对象。

        这些全部来自 `ast.parse`（见 `py_inspect`），**不含任何执行结果**：
        上传面与计算执行面是两道独立的闸，为了显示信息去 import 用户的代码等于从后门放开执行面。
        """

        info = self.python_info if isinstance(self.python_info, dict) else {}
        files = info.get("python_files") if isinstance(info.get("python_files"), list) else []
        if not files:
            return {}
        return {
            "files": files,
            "count": int(len(files)),
            "declared_module": str(info.get("declared_module") or self.compute_module or ""),
            "declared_entry": str(info.get("declared_entry") or ""),
            "entry_found": info.get("entry_found"),
            "risk_summary": [str(r) for r in (info.get("risk_summary") or [])],
        }

    def as_dict(self) -> dict[str, Any]:
        """执行as_dict相关逻辑。"""
        
        return {
            **self.as_summary(),
            "prompt": self.prompt.as_dict(),
            "workflow": self.workflow.as_dict(),
            "examples": [e.as_dict() for e in self.examples],
            "body": self.body,
            "body_path": self.body_path,
            "requires": [r.as_dict() for r in self.requires],
            "routing": self.routing.as_dict(),
            "agent": self.agent.as_dict(),
            "ignored_keys": list(self.ignored_keys),
            "source_path": self.source_path,
        }


