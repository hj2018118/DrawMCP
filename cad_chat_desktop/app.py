"""模块功能封装。"""

from __future__ import annotations

import json
import logging
import os
import sys
import threading
import uuid
from pathlib import Path
from typing import Any

if __package__ is None and __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PySide6.QtCore import QThread, Signal
from PySide6.QtWidgets import QApplication, QDialog, QMessageBox

from langchain_core.messages import AIMessage, HumanMessage
from langchain_core.tools import BaseTool

from cad_chat_desktop.agent_orchestrator import resolve_builder_caps, run_phases
from cad_chat_desktop.agent_runtime import ToolEvent, run_tool_calling_chat
from cad_chat_desktop.answer_audit import audit_answer, completion_gap_note, record_write_call
from cad_chat_desktop.chat_history import (clear_history, record_to_display_text,
                                           records_to_messages_with_facts, tool_facts_line, tool_key_points)
from cad_chat_desktop.config import PROFILES, THINKING_MODES, AppConfig, activate_model, find_model_entry, load_config, profile_label, resolve_endpoint, save_config, split_effort_options
from cad_chat_desktop.context_budget import describe_trim
from cad_chat_desktop.drawing_checklist import expected_from, render_missing_note
from cad_chat_desktop.mcp_client import McpHttpClient
from cad_chat_desktop.mcp_tools import to_langchain_tools
from cad_chat_desktop.read_defaults import describe_builder_limits, describe_read_default
from cad_chat_desktop.runtime_env import ensure_python_supported
from cad_chat_desktop.sessions import SessionStore, sessions_root_for
from cad_chat_desktop.settings_dialog import SettingsDialog
from cad_chat_desktop.skills_runtime import build_checklist, match_skill, parse_mention, render_skill_prompt, resolve_turn_skill, subset_tools, workflow_runnable
from cad_chat_desktop.ui_main_window import MainWindow
from cad_chat_desktop.workflow_runner import StepEvent, parse_workflow, render_template, run_steps
from cad_chat_desktop.workflow_tool import build_workflow_tool, make_compute

logger = logging.getLogger("cad_desktop.app")

CONFIRM_TIMEOUT_SECONDS = 120.0
WORKER_SHUTDOWN_MS = 3000

# 确认卡只对这三类操作弹：保存文件、另存文件、关闭图纸（未保存的改动会随之丢弃）。
# 服务端 annotations.destructiveHint 仍按 MCP 语义如实标注删实体/批量/undo/redo 为破坏性，
# 那是给外部客户端的能力说明；「标了破坏性」不等于「每一轮都打扰用户」，弹不弹由这份名单说了算。
CONFIRM_TOOLS: frozenset[str] = frozenset(
    {
        "cad.save_document",
        "cad.save_document_as",
        "cad.close_document",
    }
)


def write_tools_from(tools_raw: Any) -> set[str]:
    """从同一份 annotations 推导「会动图纸」的工具：服务端没标 readOnlyHint=True 的都算。

    判完成度要有个不掺水的分母，所以宁可把未分类的算成写：它只会让护栏更爱响，
    不会让一次没画图的轮次蒙混过关——反过来（拿名字前缀猜读类）才会漏。
    """

    out: set[str] = set()
    for t in tools_raw or []:
        if not isinstance(t, dict):
            continue
        name = str(t.get("name") or "").strip()
        if not name:
            continue
        ann = t.get("annotations")
        if isinstance(ann, dict) and ann.get("readOnlyHint") is True:
            continue
        out.add(name)
    return out


def inert_tools_from(tools_raw: Any) -> set[str]:
    """不碰外部世界的工具（服务端把 openWorldHint 标成 false 的那批）。

    判完成度不算它们，技能收窄也不许裁掉它们；桌面端一个工具名都不写死——
    名单与 `write_tools_from` 同源（同一份 annotations）、同一时刻装配。
    """
    out: set[str] = set()
    for t in tools_raw or []:
        if not isinstance(t, dict):
            continue
        name = str(t.get("name") or "").strip()
        if not name:
            continue
        ann = t.get("annotations")
        if isinstance(ann, dict) and ann.get("openWorldHint") is False:
            out.add(name)
    return out


def overwritten_path(args: dict[str, Any]) -> str:
    """要覆盖的已存在目标文件；没有就返回空串。确认判据与确认卡文案共用这一份。"""

    output_path = args.get("output_path")
    if not isinstance(output_path, str) or not output_path:
        return ""
    return output_path if os.path.exists(output_path) else ""


def needs_confirm(name: str, args: dict[str, Any]) -> bool:
    """名单内的三类（保存/另存/关闭图纸）一律确认；其余只在目标文件已存在、继续会覆盖时确认。"""

    if name in CONFIRM_TOOLS:
        return True
    return bool(overwritten_path(args or {}))


def describe_tool_call(name: str, args: dict[str, Any]) -> str:
    """确认卡正文：说清楚要动什么，别只丢一坨 JSON。"""
    
    keys = ("entity_id", "name", "layer", "output_path", "path", "document", "block_name", "pattern", "boundary_entity_id")
    shown = ", ".join(f"{k}={args[k]}" for k in keys if isinstance(args.get(k), (str, int, float)) and str(args.get(k)).strip())
    ops = args.get("ops")
    if not shown and isinstance(ops, list) and ops:
        inner = {str(o.get("tool")) for o in ops if isinstance(o, dict) and o.get("tool")}
        shown = f"共 {len(ops)} 个操作：" + (", ".join(sorted(inner)) if inner else "（无工具名）")
    if not shown:
        shown = json.dumps(args, ensure_ascii=False)[:200]
    # 另存/导出会静默覆盖已有文件（实测留下 .bak 而无人知晓）：确认卡必须先把这件事说出口
    target = overwritten_path(args)
    if target:
        shown += f"\n注意：目标文件已存在，继续将覆盖 {target}"
    return f"{name} 会把改动写进文件，或丢弃当前图纸里未保存的内容：\n{shown}\n是否继续？"


def format_workflow_result(payload: str) -> str:
    """把 WorkflowWorker 的 done 载荷转成给用户看的话：取消、跳过都要如实说。"""
    
    obj: Any = None
    try:
        obj = json.loads(payload)
    except Exception:
        obj = None

    if isinstance(obj, dict) and obj.get("cancelled") is True:
        tool = str(obj.get("tool") or "")
        return f"工作流已取消：{tool} 未获得你的确认，后续步骤没有执行。"
    if not isinstance(obj, dict) and "已取消" in str(payload):
        return f"工作流已取消：{payload}"

    if isinstance(obj, dict):
        steps = obj.get("steps")
        skipped = obj.get("skipped", 0)
        head = f"工作流完成：执行 {steps} 步，跳过 {skipped} 步。"
        if skipped:
            head += "\n（有步骤被跳过，别当成全部成功）"
        return f"{head}\n{payload}"
    return f"工作流完成：\n{payload}"


_COMPLETION_CLAIMS = ("已完成", "已成功", "成功导出", "已保存", "完成了", "已绘制", "已创建",
                      # 真机上「我已经继续执行了下一批次的绘制工作」零调用却躲过了这条护栏（21:51 那轮）
                      "已经继续执行", "继续执行了", "已继续执行", "已下发", "已标注", "已添加", "已插入")


def unverified_completion_note(answer: str, steps: int) -> str:
    """自称执行却零工具调用时必须在界面上说破：这是最隐蔽的一种「看起来成功了」。

    判据只认第一人称的完成断言；实测「这将涉及大量工具调用」这类谈论工具的话不算自称完成。
    """

    text = answer or ""
    if steps != 0 or not text:
        return ""
    if any(k in text for k in _COMPLETION_CLAIMS):
        return "⚠ 本轮没有调用任何工具，上面说的结果未经 CAD 验证"
    return ""


def describe_tool_event(ev: dict[str, Any]) -> tuple[str, str | None]:
    """(日志行, 聊天行)。失败的工具调用必须在聊天区有交代，成功则只进日志。"""
    
    kind = str(ev.get("kind") or "")
    name = str(ev.get("name") or "")
    payload = ev.get("payload") if isinstance(ev.get("payload"), dict) else {}

    if kind == "tool_call":
        return f"→ {name} {json.dumps(payload.get('args') or {}, ensure_ascii=False)}", None

    if kind == "tool_result":
        result = payload.get("result") if isinstance(payload.get("result"), dict) else {}
        failed = result.get("ok") is False or result.get("isError") is True
        ms = payload.get("elapsed_ms")
        tail = f"（{ms} ms）" if isinstance(ms, int) else ""
        line = f"← {name}{tail} {json.dumps(result, ensure_ascii=False)[:400]}"
        if not failed:
            return line, None
        err = result.get("error") if isinstance(result.get("error"), dict) else {}
        reason = str(err.get("message") or result.get("data") or "未知错误")
        return line, f"⚠ 工具 {name} 失败：{reason}"

    return json.dumps(ev, ensure_ascii=False), None


class PendingConfirm:
    """worker 发给 GUI 的一次性确认闸门：超时即视为未授权，且只接受正在等待时的应答。"""

    def __init__(self, *, timeout_seconds: float = CONFIRM_TIMEOUT_SECONDS) -> None:
        """初始化对象。"""
        
        self._timeout_seconds = timeout_seconds
        self._lock = threading.Lock()
        self._event: threading.Event | None = None
        self._result = False
        self._answered = False

    def ask(self) -> bool | None:
        """阻塞等 GUI 应答；None 表示超时，调用方必须当作「未获同意」。"""
        
        ev = threading.Event()
        with self._lock:
            self._event = ev
            self._result = False
            self._answered = False
        answered = ev.wait(self._timeout_seconds)
        with self._lock:
            result = self._result
            self._event = None
        return result if answered else None

    def is_waiting(self) -> bool:
        """是否有人在等 GUI 应答（GUI 侧可据此避免重复弹窗）。"""
        
        with self._lock:
            return self._event is not None and not self._answered

    def answer(self, ok: bool) -> bool:
        """返回应答是否被接收；没有等待者或已答过时必须拒绝，否则会串到下一次确认。"""
        
        with self._lock:
            ev = self._event
            if ev is None or self._answered:
                return False
            self._answered = True
            self._result = ok
        ev.set()
        return True


class ChatWorker(QThread):
    """一轮对话的后台执行体：可中断，事件与增量都靠信号回 GUI。"""
    
    tool_event = Signal(str)
    text_delta = Signal(str)
    done = Signal(str)
    failed = Signal(str)
    confirm_request = Signal(str)

    def __init__(self, *, cfg: AppConfig, tools: list[BaseTool], history: list[Any], user_input: str, user_images: list[str], mcp: Any = None, skill_id: str = "", skills: list[dict[str, Any]] | None = None, skill_match: str = "", write_tools: set[str] | None = None, inert_tools: set[str] | None = None) -> None:
        """初始化对象。"""
        
        super().__init__()
        self.token = uuid.uuid4().hex
        self._cfg = cfg
        self._tools = tools
        self._history = history
        self._user_input = user_input
        self._user_images = user_images
        # 「哪些工具会动图纸」由服务端 annotations 判定，与确认卡同源；空集=这份列表没带 annotations，
        # 那就一条提醒都不发（宁可不说，也不许拿名字前缀猜成写类去误伤读类）
        self._turn_write_tools = set(write_tools or ())
        # 收窄要始终保留的那批：计算类工具不碰后端，技能命中那一轮也不能把它们藏掉
        self._inert_tools = set(inert_tools or ())
        # 技能明细要在后台线程取：UI 线程里发 HTTP 会冻界面（门 B2 锁的就是这条）
        self._mcp = mcp
        self._skill_id = str(skill_id or "").strip()
        # auto / none：徽章要说清技能是模型自己没接上、还是用户明确选了不用
        self._skill_match = str(skill_match or "").strip()
        # summary 列表：判断「有没有确定性骨架可推荐」只用得到 steps 与 inputs_schema，不必再拉明细
        self._skills = list(skills or [])
        self._gate = PendingConfirm()
        self._stop = threading.Event()
    def run(self) -> None:
        """执行run相关逻辑。"""
        
        try:
            def _on_event(ev: ToolEvent) -> None:
                """执行_on_event相关逻辑。"""
                
                self.tool_event.emit(json.dumps({"kind": ev.kind, "name": ev.name, "payload": ev.payload}, ensure_ascii=False))

            def _confirm(name: str, args: dict[str, Any]) -> bool:
                """执行_confirm相关逻辑。"""
                
                if not needs_confirm(name, args):
                    return True
                self.confirm_request.emit(
                    json.dumps(
                        {"token": self.token, "tool": name, "args": args, "message": describe_tool_call(name, args)},
                        ensure_ascii=False,
                    )
                )
                decision = self._gate.ask()
                if decision is None:
                    # 超时没人应答：卡片必须从「等待你确认」改成「未获授权」，不能留着假活
                    logger.warning("确认超时，%s 未执行", name)
                    self.tool_event.emit(json.dumps({"kind": "confirm_timeout", "name": name, "payload": {}}, ensure_ascii=False))
                    return False
                return bool(decision)

            skill = None
            if self._skill_id and self._mcp is not None:
                try:
                    got = self._mcp.skills_get(self._skill_id)
                    skill = got if isinstance(got, dict) and got.get("id") else None
                    if skill is not None and skill.get("enabled") is False:
                        # 停用的包即使被点名也不能用：停用是真的停用，不是界面打个标记
                        self.tool_event.emit(json.dumps({"kind": "skill_disabled", "name": self._skill_id, "payload": {
                            "skill_id": self._skill_id, "skill_name": str(skill.get("name") or self._skill_id)}}, ensure_ascii=False))
                        skill = None
                except Exception as e:
                    # 取不到明细就照实说，并按「不收窄、不注入」的旧行为继续，绝不静默换语义
                    logger.warning("技能明细获取失败：%s", e)
                    self.tool_event.emit(json.dumps({"kind": "skill_unavailable", "name": self._skill_id, "payload": {"error": f"{type(e).__name__}: {e}"}}, ensure_ascii=False))
            self._skill = skill

            # 有技能带确定性骨架时，给模型多一个「一次跑完固定前置步骤」的选项；调不调由它判断
            turn_tools = list(self._tools)
            wf_tool = build_workflow_tool(mcp=self._mcp, skills=self._skills, confirm=_confirm, should_stop=self._stop.is_set,
                                          default_skill_id=self._skill_id) if self._mcp is not None else None
            if wf_tool is not None and not any(getattr(t, "name", None) == wf_tool.name for t in turn_tools):
                turn_tools.append(wf_tool)

            phases_used = "planner/builder/reviewer" if (skill is not None and str(getattr(self._cfg, "agent_mode", "off")) == "phases") else ""
            # 徽章要说的是「本轮实际拿到的工具面」，所以按同一套收窄规则算，不用技能时就是全量
            turn_subset = (subset_tools(turn_tools, skill, extra_read_only=self._inert_tools)
                           if skill is not None else turn_tools)
            self.tool_event.emit(
                json.dumps(
                    {
                        "kind": "skill",
                        "name": self._skill_id,
                        "payload": {
                            "applied": skill is not None,
                            "skill_id": self._skill_id,
                            "skill_name": str((skill or {}).get("name") or self._skill_id),
                            "matched_by": self._skill_match or ("auto" if self._skill_id else "none"),
                            "origin": str((skill or {}).get("origin") or ""),
                            "bound_tools": len(turn_subset),
                            "total_tools": len(turn_tools),
                            # 判据要回显生效值：话术里明说的数量已经覆盖过包里的保守下限，卡片上显示的是最终那份
                            "requires": [{"label": i["label"], "tool": i["tool"], "min": i["min"]} for i in expected_from((skill or {}).get("requires") or [], self._user_input)],
                            # 可跑性判据与提示词同源：计算模块没获准执行时这里必须报 false，
                            # 否则徽标和「执行骨架」按钮会亮着，而调用必然在第 1 步失败
                            "has_workflow": workflow_runnable(skill or {}),
                            "workflow_declared": bool((skill or {}).get("workflow_steps")),
                            "phases": phases_used,
                            # 这份技能里哪些字段没生效要跟着本轮走：导入包的 compute 被信任档关掉时，
                            # 会话记录里得看得见，不能让用户以为几何由代码算
                            "ignored_keys": [str(k) for k in ((skill or {}).get("ignored_keys") or [])],
                        },
                    },
                    ensure_ascii=False,
                )
            )

            if skill is not None and phases_used:
                result = run_phases(
                    self._cfg,
                    tools=turn_tools,
                    skill=skill,
                    user_input=self._user_input,
                    user_images=self._user_images,
                    history=self._history,
                    on_event=_on_event,
                    confirm=_confirm,
                    on_delta=lambda t: self.text_delta.emit(t),
                    should_stop=self._stop.is_set,
                    write_tools=self._turn_write_tools,
                    inert_tools=self._inert_tools,
                )
            else:
                extra = (render_skill_prompt(skill, execution_turn=True,
                                             allowed_names=[getattr(t, "name", "") for t in turn_subset])
                         if skill is not None else "")
                checklist = build_checklist(skill, self._user_input) if skill is not None else None
                # 没命中技能这条路以前吃的是模块默认：用户把回合数调到 300，这里一个字没生效
                iters_cap, calls_cap, iters_src, calls_src = resolve_builder_caps(self._cfg, skill)
                result = run_tool_calling_chat(
                    self._cfg,
                    user_input=self._user_input,
                    user_images=self._user_images,
                    tools=turn_subset,
                    history=self._history,
                    on_event=_on_event,
                    confirm=_confirm,
                    on_delta=lambda t: self.text_delta.emit(t),
                    should_stop=self._stop.is_set,
                    system_prompt_extra=extra,
                    checklist=checklist,
                    max_iters=iters_cap,
                    max_tool_calls=calls_cap,
                    agent_limits={
                        "builder_max_iters": iters_cap,
                        "builder_max_tool_calls": calls_cap,
                        "iters_source": iters_src,
                        "calls_source": calls_src,
                    },
                    write_tools=self._turn_write_tools,
                )
            self.done.emit(
                json.dumps(
                    {
                        "text": result.text,
                        "stopped": result.stopped,
                        "missing": result.missing,
                        "skill": self._skill_id,
                        "phases": phases_used,
                        "tool_calls": len(result.trace),
                    },
                    ensure_ascii=False,
                )
            )
        except Exception as e:
            self.failed.emit(f"{type(e).__name__}: {e}")
    
    def resolve_confirm(self, ok: bool) -> bool:
        """执行resolve_confirm相关逻辑。"""
        
        return self._gate.answer(ok)

    def request_stop(self) -> None:
        """停止 = 不再打模型请求 + 剩余工具不执行 + 待决确认按未授权收口。"""
        
        self._stop.set()
        if self._gate.is_waiting():
            self._gate.answer(False)

    def stopping(self) -> bool:
        """执行_stopping相关逻辑。"""
        
        return self._stop.is_set()


class WorkflowWorker(QThread):
    """类型封装。"""
    
    log = Signal(str)
    done = Signal(str)
    failed = Signal(str)
    confirm_request = Signal(str)

    def __init__(self, *, cfg: AppConfig, mcp: McpHttpClient, skill_id: str, inputs: dict[str, Any]) -> None:
        """初始化对象。"""
        
        super().__init__()
        self.token = uuid.uuid4().hex
        self._cfg = cfg
        self._mcp = mcp
        self._skill_id = skill_id
        self._inputs = inputs
        self._gate = PendingConfirm()
        self._stop = threading.Event()

    def run(self) -> None:
        """执行run相关逻辑。"""

        def _emit(ev: StepEvent) -> None:
            payload = {"kind": ev.kind, "index": ev.index, "tool": ev.tool}
            payload.update(ev.payload or {})
            self.log.emit(json.dumps(payload, ensure_ascii=False))

        def _confirm(tool: str, args: dict[str, Any]) -> bool:
            return self._confirm_if_needed(tool, args)

        try:
            skill = self._mcp.skills_get(self._skill_id)
            if isinstance(skill, dict) and skill.get("enabled") is False:
                # 列表停用的包不该被「运行工作流」跑出去：界面已经藏了按钮，这里补最后一道
                self.failed.emit(f"技能 {self._skill_id} 已停用，运行工作流前请先在「技能」页恢复它。")
                return
            spec = parse_workflow(skill)
            summary = run_steps(
                spec,
                self._inputs,
                call_tool=self._mcp.tools_call,
                confirm=_confirm,
                should_stop=self._stop.is_set,
                on_event=_emit,
                compute=make_compute(self._mcp, self._skill_id),
            )
            self.done.emit(json.dumps(summary, ensure_ascii=False, indent=2))
        except Exception as e:
            self.failed.emit(f"{type(e).__name__}: {e}")

    def _render_template(self, tpl: Any, inputs: dict[str, Any]) -> Any:
        """留给旧测试与排障用：真正的渲染在 workflow_runner.render_template。"""

        return render_template(tpl, inputs)

    def _confirm_if_needed(self, tool: str, args: dict[str, Any]) -> bool:
        """执行_confirm_if_needed相关逻辑。"""
        
        if not needs_confirm(tool, args):
            return True
        self.confirm_request.emit(
            json.dumps({"token": self.token, "tool": tool, "args": args, "message": describe_tool_call(tool, args)}, ensure_ascii=False)
        )
        decision = self._gate.ask()
        if decision is None:
            logger.warning("工作流确认超时，%s 未执行", tool)
            self.log.emit(json.dumps({"kind": "confirm_timeout", "name": tool, "payload": {}}, ensure_ascii=False))
            return False
        return bool(decision)

    def resolve_confirm(self, ok: bool) -> bool:
        """执行resolve_confirm相关逻辑。"""
        
        return self._gate.answer(ok)

    def request_stop(self) -> None:
        """执行_request_stop相关逻辑。"""
        
        self._stop.set()
        if self._gate.is_waiting():
            self._gate.answer(False)


class BootstrapWorker(QThread):
    """在后台线程做 initialize + tools/list + /skills；服务没起时点"刷新工具"不再冻结界面。"""
    
    succeeded = Signal(object, object)
    failed = Signal(str)
    note = Signal(str)

    def __init__(self, *, mcp: McpHttpClient) -> None:
        """初始化对象。"""
        
        super().__init__()
        self._mcp = mcp

    def run(self) -> None:
        """执行run相关逻辑。"""
        
        try:
            self._mcp.initialize()
            try:
                # 先让服务端回插件重取能力，再拉 tools/list：服务端原本只在进程启动时取一次，
                # 插件比它晚起来（或重启过）这一档就永远过滤不上，模型会被递给它做不到的工具。
                code, caps = self._mcp.capabilities_refresh()
                note = _capabilities_note(code, caps)
                if note:
                    self.note.emit(note)
            except Exception as e:
                # 重取失败不许连带丢工具：服务端保留的是上一次的过滤，照旧能用
                self.note.emit(f"后端能力重取没成功（{type(e).__name__}），本轮沿用服务端当前的工具面")
            tools = self._mcp.tools_list()
            try:
                # 列表取全量（含停用）：技能页要能选中停用的包把它恢复回来；
                # 可用与停用怎么分由 App 再切，模型侧只吃可用那部分
                skills = self._mcp.skills_list(include_disabled=True)
            except Exception as e:
                # 技能拿不该连带丢工具
                logger.warning("skills 拉取失败: %s", e)
                skills = []
            self.succeeded.emit(tools, skills)
        except Exception as e:
            self.failed.emit(f"{type(e).__name__}: {e}")


def _capabilities_note(code: int, caps: dict) -> str:
    """把一次能力重取翻成一句给用户看的话；没话说就返回空串。"""

    if code >= 300 or not isinstance(caps, dict):
        return f"后端能力重取被拒（HTTP {code}），本轮沿用服务端当前的工具面"
    data = caps.get("data") if isinstance(caps.get("data"), dict) else {}
    if data.get("error"):
        return (f"插件这会儿问不到（{data['error']}），已保留上一次的工具过滤，"
                f"当前可见 {caps.get('visible_tools')} 个工具")
    hidden = int(len(caps.get("hidden_tools") or []))
    visible = int(caps.get("visible_tools") or 0)
    if not data.get("reported"):
        return f"插件没上报能力表，按全部可用处理：可见 {visible} 个工具"
    return f"按插件能力过滤完成：可见 {visible} 个工具，隐藏 {hidden} 个"


class SkillImportWorker(QThread):
    """读本地技能文件并 POST 给服务端：读盘与网络都在后台线程，点导入不许冻界面。"""

    succeeded = Signal(object)
    failed = Signal(str)

    def __init__(self, *, mcp: McpHttpClient, path: str, overwrite: bool = False) -> None:
        """初始化对象。"""

        super().__init__()
        self._mcp = mcp
        self._path = str(path or "")
        self._overwrite = bool(overwrite)

    def run(self) -> None:
        """执行run相关逻辑。"""

        try:
            p = Path(self._path)
            # utf-8-sig：带 BOM 的技能文件在服务端会整份解析失败，这里先吃掉 BOM
            content = p.read_text(encoding="utf-8-sig")
            code, body = self._mcp.skills_import(filename=p.name, content=content, overwrite=self._overwrite)
            self.succeeded.emit({"code": code, "body": body, "filename": p.name})
        except Exception as e:
            self.failed.emit(f"{type(e).__name__}: {e}")


class SkillPackageImportWorker(QThread):
    """读本地技能包（目录或 zip）并整包交给服务端；读盘与网络都不在 GUI 线程上做。

    只收什么由服务端判定：桌面端再猜一套规则，用户看到的就是「本地选得上、导入被拒」。
    """

    succeeded = Signal(object)
    failed = Signal(str)

    def __init__(self, *, mcp: McpHttpClient, path: str, overwrite: bool = False) -> None:
        """初始化对象。"""

        super().__init__()
        self._mcp = mcp
        self._path = str(path or "")
        self._overwrite = bool(overwrite)

    def run(self) -> None:
        """执行run相关逻辑。"""

        from cad_chat_desktop.skill_management import read_package

        pack = read_package(self._path)
        code, body = self._mcp.skills_import_package(files=pack.get("files") or [], zip_b64=str(pack.get("zip") or ""), overwrite=self._overwrite)
        self.succeeded.emit({"code": code, "body": body, "filename": str(pack.get("label") or ""), "file_count": len(pack.get("files") or [])})


class SkillManageWorker(QThread):
    """停用 / 恢复 / 卸载一个技能包：状态码与原因都交回 GUI 按服务端原话说。"""

    succeeded = Signal(object)
    failed = Signal(str)

    def __init__(self, *, mcp: McpHttpClient, action: str, skill_id: str) -> None:
        """初始化对象。"""

        super().__init__()
        self._mcp = mcp
        self._action = str(action or "").strip()
        self._skill_id = str(skill_id or "").strip()

    def run(self) -> None:
        """执行run相关逻辑。"""

        if self._action == "delete":
            code, body = self._mcp.skills_delete(self._skill_id)
        elif self._action == "disable":
            code, body = self._mcp.skills_disable(self._skill_id)
        elif self._action == "enable":
            code, body = self._mcp.skills_enable(self._skill_id)
        else:
            self.failed.emit(f"不知道要对技能 {self._skill_id} 做什么动作：{self._action}")
            return
        self.succeeded.emit({"code": code, "body": body, "action": self._action, "skill_id": self._skill_id})


class SkillComputeTrustWorker(QThread):
    """读 /health 或写 compute_trust：GUI 线程不发 HTTP（门 B2 的老规矩）。"""

    succeeded = Signal(object)
    failed = Signal(str)

    def __init__(self, *, mcp: McpHttpClient, enabled: "bool | None" = None) -> None:
        """enabled=None 表示只读当前档位。"""

        super().__init__()
        self._mcp = mcp
        self._enabled = None if enabled is None else bool(enabled)

    def run(self) -> None:
        """执行run相关逻辑。"""

        if self._enabled is None:
            h = self._mcp.health()
            self.succeeded.emit({"mode": "read", "enabled": bool(h.get("skill_compute_user_enabled")),
                                 "env_var_set": bool(h.get("skill_compute_user_env_set")), "code": 200, "body": h})
            return
        code, body = self._mcp.skills_compute_trust(self._enabled)
        self.succeeded.emit({"mode": "write", "code": code, "body": body, "asked": self._enabled})


class HealthCheckWorker(QThread):
    """类型封装。"""
    
    done = Signal(object)
    failed = Signal(str)

    def __init__(self, *, cfg: AppConfig) -> None:
        """初始化对象。"""
        
        super().__init__()
        self._cfg = cfg

    def run(self) -> None:
        """执行run相关逻辑。"""
        
        try:
            result = self._check()
            self.done.emit(result)
        except Exception as e:
            self.failed.emit(f"{type(e).__name__}: {e}")

    def _check(self) -> dict[str, Any]:
        """执行_check相关逻辑。"""
        
        import httpx
        import time
        from urllib.parse import urlparse

        result: dict[str, Any] = {"mcp": {}, "cad": {}, "llm": {}, "issues": []}
        issues: list[str] = []

        mcp_ok = False
        cad_ok: bool | None = None
        tools_count: int | None = None
        bridge_mode: str | None = None
        plugin_base_url: str | None = None

        mcp = McpHttpClient(self._cfg.mcp_endpoint_url, timeout_seconds=10.0)
        try:
            mcp.initialize()
            tools = mcp.tools_list()
            tools_count = len(tools)
            mcp_ok = True
        except Exception as e:
            issues.append(f"MCP 不可用：{type(e).__name__}: {e}")
            tools = []

        try:
            u = urlparse(self._cfg.mcp_endpoint_url)
            base = f"{u.scheme}://{u.netloc}"
            hr = httpx.get(f"{base}/health", timeout=3.0)
            if hr.status_code >= 200 and hr.status_code < 300:
                obj = hr.json()
                if isinstance(obj, dict):
                    bridge_mode = str(obj.get("bridge_mode") or "") or None
                    plugin_base_url = str(obj.get("plugin_base_url") or "") or None
        except Exception:
            pass

        if mcp_ok and (bridge_mode or "").lower() == "mock":
            # mock 桥的 cad.ping 永远 ok——那是模拟后端自证，不是探活。
            # 不显式判否的话，用户看到"CAD 插件正常"绿灯，CAD 里却什么都没发生。
            cad_ok = False
            if getattr(self._cfg, "developer_mode", False):
                issues.append("CAD 探活无效：当前 MCP 服务运行在 mock 桥，cad.ping 由模拟后端作答，不代表真实 CAD 插件在线。"
                              "要连真实 CAD 请用「一键启动.bat autocad」（或 zwcad / freecad）重启服务")
            else:
                # 客户界面不提 mock 桥与启动脚本，只说下一步该做什么
                issues.append(f"未检测到已连接的 CAD，请在「设置」中选择 CAD 后端，或确认对应 {profile_label(self._cfg.mcp_endpoint_profile)} 已启动。")
        elif mcp_ok:
            has_ping = any(str(t.get("name") or "") == "cad.ping" for t in tools if isinstance(t, dict))
            if not has_ping:
                cad_ok = None
                if getattr(self._cfg, "developer_mode", False):
                    issues.append("CAD 检查不可用：工具 cad.ping 不存在（MCP tools/list 未返回该工具）")
                else:
                    issues.append("CAD 状态无法确认：请在「设置」中选择 CAD 后端，并确认对应 CAD 已启动。")
            else:
                try:
                    mcp.timeout_seconds = 30.0
                    last_err: Exception | None = None
                    for i in range(2):
                        try:
                            r = mcp.tools_call("cad.ping", {})
                            cad_ok = bool(r.get("ok")) if isinstance(r, dict) else False
                            last_err = None
                            break
                        except httpx.TimeoutException as e:
                            last_err = e
                            time.sleep(0.2)
                    if last_err is not None:
                        cad_ok = None
                        if getattr(self._cfg, "developer_mode", False):
                            issues.append(f"CAD 插件检查超时：{type(last_err).__name__}: {last_err}"
                                          f"（{profile_label(self._cfg.mcp_endpoint_profile)} 忙时可能出现，不代表不可用）")
                        else:
                            issues.append(f"CAD 插件检查超时（{profile_label(self._cfg.mcp_endpoint_profile)} 可能正忙，不代表不可用）。请稍后重试。")
                    elif cad_ok is False:
                        if getattr(self._cfg, "developer_mode", False):
                            issues.append("CAD 插件不可用：cad.ping 返回 ok=false（请确认 "
                                          f"{profile_label(self._cfg.mcp_endpoint_profile)} 的插件已启动并监听 /health；"
                                          f"MCP 端点={self._cfg.mcp_endpoint_url}）")
                            if self._cfg.mcp_endpoint_note:
                                # 档位说连着中望、端点却被脚本写死的环境变量顶回 9100 —— 不说出来就只能靠截图猜
                                issues.append(self._cfg.mcp_endpoint_note)
                        else:
                            issues.append(f"CAD 插件未响应，请确认 {profile_label(self._cfg.mcp_endpoint_profile)} 已启动并加载 DrawMCP 插件。")
                except Exception as e:
                    cad_ok = False
                    if getattr(self._cfg, "developer_mode", False):
                        issues.append(f"CAD 插件不可用：{type(e).__name__}: {e}")
                    else:
                        issues.append("CAD 插件不可用，请确认对应 CAD 已启动并加载 DrawMCP 插件。")

        llm_ok = False
        llm_models: int | None = None
        llm_url = self._cfg.llm_base_url.rstrip("/")
        models_url = f"{llm_url}/models"
        try:
            headers: dict[str, str] = {}
            if self._cfg.llm_api_key:
                headers["Authorization"] = f"Bearer {self._cfg.llm_api_key}"
            r = httpx.get(models_url, headers=headers, timeout=5.0)
            r.raise_for_status()
            obj = r.json()
            data = obj.get("data") if isinstance(obj, dict) else None
            if isinstance(data, list):
                llm_ok = True
                llm_models = len(data)
            else:
                issues.append("LLM 不可用：/models 返回格式不符合 OpenAI 兼容规范（缺少 data 列表）")
        except httpx.HTTPStatusError as e:
            status = e.response.status_code if e.response is not None else "unknown"
            issues.append(f"LLM 不可用：HTTP {status}（{models_url}）")
        except Exception as e:
            issues.append(f"LLM 不可用：{type(e).__name__}: {e}")

        result["mcp"] = {
            "ok": mcp_ok,
            "endpoint": self._cfg.mcp_endpoint_url,
            "tools_count": tools_count,
            "bridge_mode": bridge_mode,
            "plugin_base_url": plugin_base_url,
        }
        result["cad"] = {"ok": cad_ok, "tool": "cad.ping"}
        result["llm"] = {
            "ok": llm_ok,
            "base_url": self._cfg.llm_base_url,
            "model": self._cfg.llm_model,
            "models_count": llm_models,
        }
        result["issues"] = issues
        return result


class App:
    """类型封装。"""
    
    def __init__(self) -> None:
        """初始化对象。"""
        
        self._config_path = Path(__file__).resolve().parent / "config.toml"
        self.cfg = load_config(self._config_path)
        # 开发模式由配置决定（默认 False=客户界面）：窗口按这个开关决定建不建工具页/日志页等开发项
        self.win = MainWindow(developer_mode=bool(getattr(self.cfg, "developer_mode", False)))
        self.win.set_cad_profile(self.cfg.mcp_endpoint_profile)
        self.win.set_model_label(self.cfg.llm_model)
        self._refresh_model_pickers()

        self.mcp = McpHttpClient(self.cfg.mcp_endpoint_url)
        self.mcp_initialized = False
        self.mcp_tools_raw: list[dict[str, Any]] = []
        self._write_tools: set[str] = set()
        # 不碰后端的计算类工具（openWorldHint=false）：命中技能那一轮也要留在工具面上
        self._inert_tools: set[str] = set()
        # 本轮的三件记账：发送路径每轮会重置，但事件不许因为「还没发过话」就把界面打崩
        # （工作流、外部注入的轮次都会直接送事件进来）
        self._turn_points: list[dict[str, Any]] = []
        self._turn_writes: dict[str, int] = {}
        self._turn_tool_records: list[dict[str, Any]] = []
        # call_id → 那一次调用实际发出去的参数：失败的那次要连参数一起存档，
        # 否则事后只看得到一句错误文案，没人知道模型到底发了什么形状
        self._call_args: dict[str, dict[str, Any]] = {}
        self.lc_tools: list[BaseTool] = []
        self.skills_raw: list[dict[str, Any]] = []
        # 含已停用的全量，只给技能页展示与恢复用；模型侧一律看 skills_raw
        self.skills_all_raw: list[dict[str, Any]] = []
        self._history_path = self._resolve_history_path(self.cfg.chat_history_path)
        self.store = SessionStore(sessions_root_for(self._history_path))
        self.current_sid = ""
        self._load_history_into_ui()
        self.worker: ChatWorker | None = None
        self.workflow_worker: WorkflowWorker | None = None
        self.bootstrap_worker: BootstrapWorker | None = None
        self.import_worker: SkillImportWorker | None = None
        self.package_worker: SkillPackageImportWorker | None = None
        self.manage_worker: SkillManageWorker | None = None
        self.trust_worker: SkillComputeTrustWorker | None = None
        self._last_import_path = ""
        self.health_worker: HealthCheckWorker | None = None
        self._last_health: dict[str, Any] | None = None
        self._status_extra: str = "ready"
        self._confirm_targets: dict[str, Any] = {}
        # 会话级技能绑定：模型反问一句、用户补数据时那句话里往往没有 @ 也没有关键词，
        # 不粘住就会掉绑定——工具面放回全量、骨架提示词消失，这是 N3 真机用例的故障链。
        self._session_skill: str = ""

        self.win.send_requested.connect(self.on_send)
        self.win.stop_requested.connect(self.on_stop_requested)
        self.win.refresh_tools_requested.connect(self.refresh_tools)
        self.win.check_health_requested.connect(self.check_health)
        self.win.open_settings_requested.connect(self.open_settings)
        self.win.clear_chat_requested.connect(self.clear_chat)
        self.win.refresh_skills_requested.connect(self.refresh_skills)
        self.win.import_skill_requested.connect(self.on_import_skill_requested)
        self.win.import_package_requested.connect(self.on_import_package_requested)
        self.win.skill_manage_requested.connect(self.on_skill_manage_requested)
        self.win.compute_trust_toggled.connect(self.on_compute_trust_toggled)
        self.win.run_workflow_requested.connect(self.run_workflow)
        self.win.cad_profile_changed.connect(self.on_cad_profile_changed)
        self.win.model_switch_requested.connect(self.on_model_switch)
        self.win.thinking_mode_changed.connect(self.on_thinking_mode_changed)
        self.win.close_requested.connect(self.on_close_requested)
        self.win.confirm_answered.connect(self.on_confirm_answered)
        self.win.session_new_requested.connect(self.new_session)
        self.win.session_activated.connect(self.switch_session)
        self.win.session_renamed.connect(self.rename_session)
        self.win.session_deleted_requested.connect(self.delete_sessions)
        self.win.session_delete_all_requested.connect(self.delete_all_sessions)
        self.win.set_busy(False)

    def _resolve_history_path(self, raw: str) -> Path:
        """执行_resolve_history_path相关逻辑。"""
        
        s = str(raw or "").strip()
        if not s:
            return Path(__file__).resolve().parent / "chat_history.jsonl"
        p = Path(s)
        if p.is_absolute():
            return p
        return (Path(__file__).resolve().parent / p).resolve()

    def _load_history_into_ui(self) -> None:
        """按当前会话重建界面与上下文：换会话后不能看着 A 的上下文写进 B 的文件。"""
        
        if not self.current_sid:
            migrated = self.store.migrate_legacy(self._history_path)
            first = self.store.ensure_first()
            self.current_sid = str(first.get("id") or "")
            if migrated and str(migrated.get("id") or "") != self.current_sid:
                self.current_sid = str(migrated.get("id") or "")
        records = self.store.load(self.current_sid, max_messages=int(self.cfg.chat_history_max_messages))
        self.history: list[Any] = records_to_messages_with_facts(records)
        self.win.clear_chat()
        turn_open = False
        for r in records:
            role = str(r.get("role") or "")
            if role not in ("user", "assistant", "tool", "context", "limits", "output", "guard"):
                continue
            if role == "user":
                self.win.add_user_message(record_to_display_text(r))
                turn_open = False
            elif role == "assistant":
                if not turn_open:
                    self.win.begin_turn(self.cfg.llm_model)
                    turn_open = True
                # 重放出来的轮次没有真实耗时，宁可空着也不能显示一个假数字
                self.win.end_turn(text=record_to_display_text(r), state="done", timed=False)
                turn_open = False
            else:
                self.win.add_note(record_to_display_text(r))
        self._refresh_session_list()

    def _refresh_session_list(self) -> None:
        """执行_refresh_session_list相关逻辑。"""
        
        self.win.set_sessions(self.store.sessions(), self.current_sid)

    def _reload_history(self) -> None:
        """执行_reload_history相关逻辑。"""
        
        self._load_history_into_ui()

    def _busy_now(self) -> bool:
        """线程是否还活着与界面是否处于忙态都要问一遍，只查一个迟早漂。"""
        
        return bool(self.win.is_busy() or (self.worker and self.worker.isRunning()) or (self.workflow_worker and self.workflow_worker.isRunning()))

    def new_session(self) -> None:
        """执行_new_session相关逻辑。"""
        
        row = self.store.create()
        self.current_sid = str(row.get("id") or "")
        self._session_skill = ""
        self._load_history_into_ui()
        self.update_status("新会话")

    def switch_session(self, sid: str) -> None:
        """执行_switch_session相关逻辑。"""
        
        sid = str(sid or "")
        if not sid or sid == self.current_sid:
            return
        if self._busy_now():
            self.win.add_note("上一条还在执行，先停止再切换会话（否则会把回答写进错误的会话）")
            self._refresh_session_list()
            return
        self._session_skill = ""
        self.current_sid = sid
        self._load_history_into_ui()

    def rename_session(self, sid: str, title: str) -> None:
        """执行_rename_session相关逻辑。"""
        
        self.store.rename(sid, title)
        self._refresh_session_list()

    def _confirm_dangerous(self, title: str, body: str) -> bool:
        """删会话是不可逆的：默认按钮必须是「否」。"""
        
        answer = QMessageBox.question(
            self.win,
            title,
            body,
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        return answer == QMessageBox.StandardButton.Yes

    def delete_sessions(self, ids: Any) -> None:
        """批量删除会话；删完必须还剩一个可用会话，界面不能停在无会话状态。"""
        
        picked = [str(i) for i in list(ids or []) if str(i)]
        if not picked:
            return
        if self._busy_now():
            self.win.add_note("正在执行，暂时不能删除会话")
            return
        n = len(picked)
        body = f"将删除 {n} 个会话及其全部消息记录，删除后不可恢复。\n是否继续？" if n > 1 else "将删除这个会话及其全部消息记录，删除后不可恢复。\n是否继续？"
        if not self._confirm_dangerous("删除会话" if n == 1 else f"删除 {n} 个会话", body):
            self.win.append_log("已取消删除会话")
            return
        for sid in picked:
            try:
                self.store.remove(sid)
            except Exception as e:
                self.win.append_log(f"删除会话失败 {sid}: {type(e).__name__}: {e}")
        remaining = self.store.sessions()
        if not remaining:
            self.new_session()
            return
        if not any(str(r.get("id") or "") == self.current_sid for r in remaining):
            self.current_sid = str(remaining[0].get("id") or "")
            self._load_history_into_ui()
        else:
            self._refresh_session_list()

    def delete_all_sessions(self) -> None:
        """执行_delete_all_sessions相关逻辑。"""
        
        rows = self.store.sessions()
        if not rows:
            return
        if self._busy_now():
            self.win.add_note("正在执行，暂时不能删除会话")
            return
        if not self._confirm_dangerous(
            f"删除全部会话（共 {len(rows)} 个）",
            f"将删除全部 {len(rows)} 个会话及其消息记录，删除后不可恢复。\n是否继续？",
        ):
            self.win.append_log("已取消删除全部会话")
            return
        for r in rows:
            sid = str(r.get("id") or "")
            if sid:
                try:
                    self.store.remove(sid)
                except Exception as e:
                    self.win.append_log(f"删除会话失败 {sid}: {type(e).__name__}: {e}")
        # 界面必须始终有一个可写的会话，否则下一条消息无处落盘
        self.new_session()

    def start(self) -> None:
        """执行start相关逻辑。"""
        
        self.win.show()
        self.refresh_tools()
        self.check_health()
        self.update_status("ready")

    def open_settings(self) -> None:
        """执行open_settings相关逻辑。"""
        
        dlg = SettingsDialog(self.cfg)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        self.cfg = dlg.get_config()
        save_config(self._config_path, self.cfg)
        new_path = self._resolve_history_path(self.cfg.chat_history_path)
        path_changed = new_path != self._history_path
        self._history_path = new_path
        self.win.set_model_label(self.cfg.llm_model)
        self._refresh_model_pickers()
        self._reset_mcp_client()
        self.win.set_cad_profile(self.cfg.mcp_endpoint_profile)
        if path_changed:
            self.store = SessionStore(sessions_root_for(self._history_path))
            self.current_sid = ""
            self._load_history_into_ui()
        else:
            self._reload_history()
        self.refresh_tools()
        self.check_health()

    def _refresh_model_pickers(self) -> None:
        """把模型库与 thinking 档位/强度选项同步到输入区右下的两个下拉。"""

        self.win.set_model_choices(self.cfg.llm_models, self.cfg.llm_active_model, self.cfg.llm_model)
        self.win.set_intensity_options(self._thinking_effort_options(), self.cfg.llm_thinking_mode, self.cfg.llm_thinking_effort)

    def _thinking_effort_options(self) -> list[str]:
        """当前可选的思考强度：激活预设 → 右下下拉当前显示的那条预设 → 顶层选项 → 顶层生效值。

        两处都不能省：
        - 用户没点过「使用此模型」时 llm_active_model 是空的，但模型下拉视觉上已选中某条预设；
          强度选项必须跟着视觉上那条走，否则「编辑所选里改了强度、保存后右下不变化」。
        - 不走模型库、只在设置里手填强度时，选项从顶层字段兜底
          （这正是「设置了但右下不跟着变」当初缺的那一环）。
        """

        name = str(self.cfg.llm_active_model or "").strip() or str(self.win.current_model_choice() or "")
        entry = find_model_entry(self.cfg, name) or {}
        opts = [str(o) for o in (entry.get("thinking_effort_options") or []) if str(o).strip()]
        if not opts:
            opts = [str(o) for o in (self.cfg.llm_thinking_effort_options or []) if str(o).strip()]
        if not opts:
            opts = split_effort_options(self.cfg.llm_thinking_effort)
        return opts

    def on_model_switch(self, name: str) -> None:
        """对话右下选了另一条模型：参数复制进顶层标量、落盘，下一句话就用它。"""

        if self._busy_now():
            self.win.set_hint("正在执行，先停止再切换模型")
            self._refresh_model_pickers()
            return
        if not activate_model(self.cfg, name):
            self.win.add_note(f"模型库里没有「{name}」，未切换；可能它在设置里被删了，重开设置刷新一下。")
            self._refresh_model_pickers()
            return
        save_config(self._config_path, self.cfg)
        self.win.set_model_label(self.cfg.llm_model)
        self._refresh_model_pickers()
        self.update_status(f"已切换模型：{name}（{self.cfg.llm_model}）")
        self.win.append_log(f"已切换到模型「{name}」：{self.cfg.llm_model} @ {self.cfg.llm_base_url}")
        # 换了模型必须重查健康：LLM 状态胶囊只由健康检查驱动，不重查就停在旧模型的颜色上
        self.check_health()

    def on_thinking_mode_changed(self, mode: str) -> None:
        """对话右下切 thinking：auto/on/off 档位之外，"on:low" 表示切到设置里配过的某个强度。"""

        data = str(mode or "").strip()
        effort = ""
        if data.startswith("on:"):
            m, effort = "on", data[3:].strip()
            if not effort:
                m, effort = "on", None
        else:
            m = data
            effort = None
        if m not in THINKING_MODES:
            self._refresh_model_pickers()
            return
        self.cfg.llm_thinking_mode = m
        if effort:
            # 选中的强度写回顶层生效值；整份选项列表仍在模型库预设里，下拉不会因此变窄
            self.cfg.llm_thinking_effort = effort
        save_config(self._config_path, self.cfg)
        label = f"{m}（{effort}）" if effort else m
        self.update_status(f"thinking 档位：{label}")
        self._refresh_model_pickers()

    def on_cad_profile_changed(self, profile: str) -> None:
        """执行CAD相关逻辑。"""
        
        p = str(profile or "").strip().lower()
        if p not in PROFILES:
            return
        self.cfg.mcp_endpoint_profile = p
        self.cfg.mcp_endpoint_url = resolve_endpoint(
            p,
            self.cfg.mcp_endpoint_autocad_url,
            self.cfg.mcp_endpoint_zwcad_url,
            self.cfg.mcp_endpoint_freecad_url,
        )
        save_config(self._config_path, self.cfg)
        self._reset_mcp_client()
        self.refresh_tools()
        # 换了 CAD 后端必须重查健康：MCP/CAD 状态胶囊只由健康检查驱动，
        # 不重查就停在旧 CAD 的颜色上（与切模型后刷新状态同一套规则）
        self.check_health()

    def _reset_mcp_client(self) -> None:
        """换端点后必须丢弃旧会话与旧工具，否则下一句话会打到上一个 CAD。"""
        
        self.mcp = McpHttpClient(self.cfg.mcp_endpoint_url)
        self.mcp_initialized = False
        self.mcp_tools_raw = []
        self.lc_tools = []
        self.skills_raw = []
        self.skills_all_raw = []
        self.win.set_tools([], CONFIRM_TOOLS)
        self.win.set_skills([])

    def refresh_tools(self) -> None:
        """执行刷新工具相关逻辑。"""
        
        if self.bootstrap_worker and self.bootstrap_worker.isRunning():
            return
        self.win.set_bootstrapping(True)
        self.update_status("连接中…")
        self.bootstrap_worker = BootstrapWorker(mcp=self.mcp)
        self.bootstrap_worker.succeeded.connect(self.on_bootstrap_succeeded)
        self.bootstrap_worker.failed.connect(self.on_bootstrap_failed)
        self.bootstrap_worker.note.connect(self.win.append_log)
        self.bootstrap_worker.start()

    def on_bootstrap_succeeded(self, tools: object, skills: object) -> None:
        """执行on_bootstrap_succeeded相关逻辑。"""
        
        try:
            self.mcp_initialized = True
            self.mcp_tools_raw = list(tools or [])  # type: ignore[arg-type]
            if getattr(self.mcp, "reconnects", 0):
                # 服务端换过实例（重启/切档）时旧 mcp-session-id 会变死号，客户端丢号重连了：
                # 这是"为什么刚才那句发不出去"的答案，不许只留在日志里让用户自己猜
                self.win.append_log(f"MCP 会话失效（服务端换过实例），已丢弃旧 session-id 重连 "
                                    f"{self.mcp.reconnects} 次；本轮工具表按新会话重取")
            self.lc_tools = to_langchain_tools(self.mcp, self.mcp_tools_raw)
            self.skills_all_raw = [s for s in (skills or []) if isinstance(s, dict)]  # type: ignore[arg-type]
            # 模型侧只吃可用的包：关键词匹配、工具收窄、骨架清单都从这份列表来。
            # 停用的留在 skills_all_raw 里只给界面看，否则「停用」只是界面上打个标记。
            self.skills_raw = [s for s in self.skills_all_raw if s.get("enabled") is not False]
            self.win.set_tools(self.mcp_tools_raw, CONFIRM_TOOLS)
            # 完成度对照的分母仍来自服务端 annotations（哪些工具会动图纸），与「弹不弹确认卡」是两件事：
            # 前者判这轮有没有干活，后者只在这三类操作上打扰用户
            self._write_tools = write_tools_from(self.mcp_tools_raw)
            self._inert_tools = inert_tools_from(self.mcp_tools_raw)
            # 步骤卡那一边也要同一份名单：计算类工具的得数只在正文里，白名单挑出来只会读成分页字段
            self.win.set_inert_tools(self._inert_tools)
            # 界面拿全量（含停用，才能选中它恢复），聊天与模型拿可用
            self.win.set_skills(self.skills_all_raw)
            self._read_compute_trust()
            if getattr(self.cfg, "developer_mode", False):
                self.win.append_log(f"tools loaded: {len(self.lc_tools)}, skills: {len(self.skills_raw)}" + (f"（另有 {len(self.skills_all_raw) - len(self.skills_raw)} 个已停用）" if len(self.skills_all_raw) > len(self.skills_raw) else ""))
                self.update_status(f"tools={len(self.lc_tools)}")
            else:
                # 客户界面不显示 tools=N 这类开发计数，状态栏只说连上了
                self.update_status("就绪")
        except Exception as e:
            self.on_bootstrap_failed(f"{type(e).__name__}: {e}")
            return
        finally:
            self.win.set_bootstrapping(False)
        self.check_health()

    def on_bootstrap_failed(self, err: str) -> None:
        """执行on_bootstrap_failed相关逻辑。"""
        
        self.mcp_initialized = False
        self.mcp_tools_raw = []
        self.lc_tools = []
        self.skills_raw = []
        self.skills_all_raw = []
        self.win.set_tools([], CONFIRM_TOOLS)
        self.win.set_skills([])
        self.win.set_bootstrapping(False)
        self.win.append_log(f"tools refresh failed: {err}")
        self.update_status("连接失败")
        self.win.add_note(f"MCP 连不上，工具没加载：{err}")
        self.check_health()

    def refresh_skills(self) -> None:
        """技能随 bootstrap 一起取；单独点"刷新技能"时走同一条后台路径。"""
        
        self.refresh_tools()

    def on_import_skill_requested(self) -> None:
        """选本地技能文件并交给后台线程导入；读盘与 POST 都不在 GUI 线程上做。"""

        if self.import_worker and self.import_worker.isRunning():
            self.win.set_hint("上一条导入还没结束")
            return
        from PySide6.QtWidgets import QFileDialog

        path, _ = QFileDialog.getOpenFileName(self.win, "选择技能文件", "", "技能文件 (*.md *.toml);;所有文件 (*)")
        if not str(path or "").strip():
            return
        self.win.append_log(f"开始导入技能文件：{Path(path).name}")
        self._start_import(path, overwrite=False)

    def _start_import(self, path: str, *, overwrite: bool) -> None:
        """执行_start_import相关逻辑。"""

        self.import_worker = SkillImportWorker(mcp=self.mcp, path=path, overwrite=overwrite)
        self.import_worker.succeeded.connect(self.on_import_done)
        self.import_worker.failed.connect(self.on_import_failed)
        self.import_worker.finished.connect(lambda _=False, w=self.import_worker: self._forget_worker(w))
        self._last_import_path = str(path)
        self.import_worker.start()

    def on_import_done(self, result: object) -> None:
        """执行_on_import_done相关逻辑：状态码与原因都按服务端原话回显。"""

        obj = result if isinstance(result, dict) else {}
        code = int(obj.get("code") or 0)
        body = obj.get("body") if isinstance(obj.get("body"), dict) else {}
        err = body.get("error") if isinstance(body.get("error"), dict) else {}
        msg = str(err.get("message") or f"服务端返回 {code}")

        if code == 200 and body.get("ok") is True:
            sid = str((body.get("skill") or {}).get("id") or "")
            ignored = body.get("ignored_keys") or []
            # 被忽略的字段必须说出来：静默吞掉第三方 SKILL.md 的键，用户只能靠猜哪些配置生效了
            extra = f"；已忽略未知字段：{'、'.join(str(k) for k in ignored)}" if ignored else ""
            overwrote = "（覆盖了同名技能）" if body.get("overwrote") else ""
            self.win.add_note(f"技能 {sid} 已导入{overwrote}：{body.get('path')}{extra}")
            self.win.append_log(f"导入完成：{sid}，清单 {body.get('requires_count')} 项，正文 {body.get('body_chars')} 字")
            self.refresh_skills()
            return

        if code == 409:
            answer = QMessageBox.question(
                self.win,
                "同名技能已存在",
                f"{msg}\n\n要用刚选的文件覆盖它吗？",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            )
            if answer == QMessageBox.StandardButton.Yes and self._last_import_path:
                self._start_import(self._last_import_path, overwrite=True)
            else:
                self.win.add_note(f"没有覆盖，导入已取消：{msg}")
            return

        self.win.add_note(f"导入失败：{msg}")
        self.win.append_log(f"导入被拒（{code}）：{msg}")

    def on_compute_trust_toggled(self, enabled: bool) -> None:
        """人工切换计算信任档：开之前必须二次确认，这是代码执行面。"""

        if enabled:
            answer = QMessageBox.question(
                self.win,
                "允许上传的技能包执行自带 Python？",
                "勾上以后，user_skills 里的技能包会在本服务进程内执行它自带的 .py"
                "（道路横断面的断面几何就靠这个）。\n\n"
                "这等于让上传的包在你这台机器上跑任意 Python。只在你信任这些包时开；"
                "设了 MCP_AUTH_TOKEN 才算有守卫，且改完会写进 skill_state.json，重启后仍然认。\n\n确认要开吗？",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if answer != QMessageBox.StandardButton.Yes:
                # 用户没同意：把勾选按服务端的真值摆回去，不能留一个假的「已开」
                self._read_compute_trust()
                return
        self._start_trust_worker(enabled=enabled)

    def _read_compute_trust(self) -> None:
        """从服务端读当前档位（开关显示的状态必须来自服务端，不靠界面自己猜）。"""

        self._start_trust_worker(enabled=None)

    def _start_trust_worker(self, *, enabled: "bool | None") -> None:
        if self.trust_worker and self.trust_worker.isRunning():
            return
        self.trust_worker = SkillComputeTrustWorker(mcp=self.mcp, enabled=enabled)
        self.trust_worker.succeeded.connect(self.on_compute_trust_done)
        self.trust_worker.failed.connect(lambda e: self.win.add_note(f"计算信任档没读到/没改成：{e}"))
        self.trust_worker.finished.connect(lambda _=False, w=self.trust_worker: self._forget_worker(w))
        self.trust_worker.start()

    def on_compute_trust_done(self, result: object) -> None:
        """执行_on_compute_trust_done相关逻辑：一切以服务端回显为准。"""

        obj = result if isinstance(result, dict) else {}
        body = obj.get("body") if isinstance(obj.get("body"), dict) else {}
        if str(obj.get("mode")) == "read":
            self.win.set_compute_trust_state(enabled=bool(obj.get("enabled")), env_var_set=bool(obj.get("env_var_set")))
            return
        code = int(obj.get("code") or 0)
        err = body.get("error") if isinstance(body.get("error"), dict) else {}
        if code != 200 or body.get("ok") is not True:
            msg = str(err.get("message") or f"服务端返回 {code}")
            self.win.add_note(f"计算信任档没改成：{msg}")
            self.win.append_log(f"计算信任档被拒（{code}）：{msg}")
            self._read_compute_trust()
            return
        enabled = bool(body.get("enabled"))
        packs = body.get("packs_with_executable_compute") or []
        note = f"现在能执行自带代码的包：{'、'.join(str(p) for p in packs) or '无'}"
        self.win.set_compute_trust_state(enabled=enabled, env_var_set=bool(body.get("env_var_set")), note=note)
        self.win.add_note(f"计算信任档已{'开' if enabled else '关'}：{note}。已按新档位重扫技能，"
                          f"{'道路横断面的几何回到由包自带代码算' if enabled else '骨架里的计算步不可用，模型要自己算坐标'}。")
        self.win.append_log(f"计算信任档 → {enabled}；状态文件 {body.get('state_path')}")
        # has_compute 变了会同时改变「候选标记」和「骨架能不能用」，必须重取技能列表
        self.refresh_skills()

    def on_import_failed(self, err: str) -> None:
        """执行_on_import_failed相关逻辑。"""

        self.win.add_note(f"导入没发出去：{err}")
        self.win.append_log(f"导入异常：{err}")

    def on_import_package_requested(self) -> None:
        """整包导入：先问是选目录还是选 zip。

        QFileDialog 的 FileMode 是枚举不是标志，没法一个对话框同时允许目录与文件，
        所以用两个明确的入口，而不是让用户猜「这次该选哪种」。
        """

        if self.package_worker and self.package_worker.isRunning():
            self.win.set_hint("上一条整包导入还没结束")
            return
        from PySide6.QtWidgets import QFileDialog, QMessageBox

        box = QMessageBox(self.win)
        box.setWindowTitle("导入技能包")
        box.setText("要导入哪一种？\n\n· 技能包目录：根目录里有 SKILL.md，同级放 workflow.json 与计算模块\n· zip：上面这些打成压缩包")
        dir_btn = box.addButton("选目录", QMessageBox.ButtonRole.AcceptRole)
        zip_btn = box.addButton("选 zip", QMessageBox.ButtonRole.ActionRole)
        box.addButton("取消", QMessageBox.ButtonRole.RejectRole)
        box.exec()
        clicked = box.clickedButton()
        path = ""
        if clicked is dir_btn:
            path = QFileDialog.getExistingDirectory(self.win, "选择技能包目录（根目录里要有 SKILL.md）", "")
        elif clicked is zip_btn:
            path, _ = QFileDialog.getOpenFileName(self.win, "选择技能包 zip", "", "技能包 (*.zip);;所有文件 (*)")
        if not str(path or "").strip():
            self.win.append_log("整包导入没有选中任何东西")
            return
        self.win.append_log(f"开始导入技能包：{Path(path).name}")
        self._start_package_import(path, overwrite=False)

    def _start_package_import(self, path: str, *, overwrite: bool) -> None:
        """执行_start_package_import相关逻辑。"""

        self.package_worker = SkillPackageImportWorker(mcp=self.mcp, path=path, overwrite=overwrite)
        self.package_worker.succeeded.connect(self.on_package_done)
        self.package_worker.failed.connect(self.on_import_failed)
        self.package_worker.finished.connect(lambda _=False, w=self.package_worker: self._forget_worker(w))
        self._last_import_path = str(path)
        self.package_worker.start()

    def on_package_done(self, result: object) -> None:
        """执行_on_package_done相关逻辑：整包收了什么、忽略了什么，都按服务端原话说。"""

        obj = result if isinstance(result, dict) else {}
        code = int(obj.get("code") or 0)
        body = obj.get("body") if isinstance(obj.get("body"), dict) else {}
        err = body.get("error") if isinstance(body.get("error"), dict) else {}
        msg = str(err.get("message") or f"服务端返回 {code}")
        label = str(obj.get("filename") or "")

        if code == 200 and body.get("ok") is True:
            sid = str((body.get("skill") or {}).get("id") or "")
            files = body.get("files_written") or []
            ignored = body.get("ignored_keys") or []
            steps = int(body.get("workflow_steps") or 0)
            bits = [f"技能包 {sid} 已导入：收了 {len(files)} 个文件（{'、'.join(str(f) for f in files) or '无'}）"]
            bits.append(f"骨架 {steps} 步" if steps else "没有工作流")
            if body.get("compute_executable"):
                bits.append("计算模块可执行")
            if ignored:
                bits.append(f"已忽略：{'、'.join(str(k) for k in ignored)}")
            self.win.add_note("；".join(bits))
            self.win.append_log(f"整包导入完成：{label} → {sid}，{body.get('path')}")
            self.refresh_skills()
            return

        if code == 409:
            answer = QMessageBox.question(
                self.win,
                "同名技能包已存在",
                f"{msg}\n\n要用 {label} 覆盖它吗？",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            )
            if answer == QMessageBox.StandardButton.Yes and self._last_import_path:
                self._start_package_import(self._last_import_path, overwrite=True)
            else:
                self.win.add_note(f"没有覆盖，导入已取消：{msg}")
            return

        self.win.add_note(f"技能包导入失败：{msg}")
        self.win.append_log(f"整包导入被拒（{code}）：{msg}")

    def on_skill_manage_requested(self, action: str, skill_id: str) -> None:
        """停用 / 恢复 / 卸载一个技能包；卸载要先确认，因为那是唯一会动磁盘上文件的动作。"""

        sid = str(skill_id or "").strip()
        act = str(action or "").strip()
        if not sid or not act:
            return
        if self.worker and self.worker.isRunning():
            self.win.set_hint("上一条还在执行，先停止它再改技能状态")
            return
        if act == "delete":
            answer = QMessageBox.question(
                self.win,
                "删除技能包",
                f"要删除技能包 {sid} 吗？\n\n文件会被移到用户技能目录下的 .removed/ 里（不会被粉碎），"
                "要彻底清理请自己删那个目录。",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            )
            if answer != QMessageBox.StandardButton.Yes:
                self.win.append_log(f"取消：没有删除 {sid}")
                return
        self.manage_worker = SkillManageWorker(mcp=self.mcp, action=act, skill_id=sid)
        self.manage_worker.succeeded.connect(self.on_manage_done)
        self.manage_worker.failed.connect(lambda e: self.win.add_note(f"技能状态没改成功：{e}"))
        self.manage_worker.finished.connect(lambda _=False, w=self.manage_worker: self._forget_worker(w))
        self.manage_worker.start()

    def on_manage_done(self, result: object) -> None:
        """执行_on_manage_done相关逻辑：状态码原样判，成功提示里带上服务端说的去处与恢复方式。"""

        obj = result if isinstance(result, dict) else {}
        code = int(obj.get("code") or 0)
        body = obj.get("body") if isinstance(obj.get("body"), dict) else {}
        act = str(obj.get("action") or "")
        sid = str(obj.get("skill_id") or "")
        err = body.get("error") if isinstance(body.get("error"), dict) else {}
        msg = str(err.get("message") or f"服务端返回 {code}")
        if code != 200 or body.get("ok") is not True:
            self.win.add_note(f"{'停用' if act == 'disable' else '恢复' if act == 'enable' else '删除'} {sid} 没成功：{msg}")
            self.win.append_log(f"技能管理被拒（{code}）：{msg}")
            return
        mode = str(body.get("mode") or "")
        if mode == "removed":
            self.win.add_note(f"技能包 {sid} 已删除：{body.get('note') or body.get('removed_to') or ''}")
        elif mode == "disabled":
            self.win.add_note(f"技能 {sid} 已停用：它不再进列表、不再参与匹配，文件保留，随时可恢复。")
        else:
            self.win.add_note(f"技能 {sid} 已恢复，重新可用。")
        self.refresh_skills()

    def on_send(self, text: str) -> None:
        """执行on_send相关逻辑。"""
        
        if self.worker and self.worker.isRunning():
            self.win.set_hint("上一条还在执行，可点「停止」")
            return
        if self.workflow_worker and self.workflow_worker.isRunning():
            self.win.set_hint("工作流正在运行，先停止它")
            return
        if not self.lc_tools:
            # 拒绝时不清输入：用户的长提示词必须还在框里
            self.win.set_hint("未加载到工具：先点「刷新工具」，确认 MCP 服务已启动")
            self.win.add_note("工具列表为空，这条没有发出。检查 MCP 服务是否在跑，然后点「刷新工具」。")
            return

        # 收下之后才清输入：拒绝时用户的字还在
        self.win.clear_input()
        # 技能选择在用户手上，优先级：话术 @点名 > 下拉「不使用技能」/关键词自动
        # 下拉只做自动/不使用的开关，点名具体技能包只有 @ 一条路
        choice = self.win.skill_choice()
        # 点名要拿全量列表去解析：只查可用包的话，@一个停用的包会被说成「不认识这个技能」
        turn = resolve_turn_skill(text, packs_all=self.skills_all_raw, packs_usable=self.skills_raw,
                                  choice=choice, session_skill=self._session_skill)
        mention = turn["mention"]
        skill_id = str(turn["skill_id"])
        skill_match = str(turn["matched_by"])
        send_text = str(turn["text"])
        self._session_skill = str(turn["session_skill"])
        for line in turn["notes"]:
            self.win.append_log(line)
        # @点名没落到可用包上时绝不静默降级：不认识与已停用是两句话，用户的下一步动作不一样
        for token in mention.get("unknown") or []:
            self.win.append_log(f"话术里 @{token} 不是可用的技能包（既没有这个 id 也没有这个技能名），这句话按没有点名处理。")
        for token in mention.get("disabled") or []:
            self.win.append_log(f"话术里 @{token} 对应的技能包已停用，本轮不会用它；要在「技能」页选中它点「恢复此技能」。")
        history_for_worker = list(self.history)
        # 本轮的取数事实（returned/truncated/…）攒在这里，收尾时与回答做对照
        self._turn_points: list[dict[str, Any]] = []
        # 本轮真发出去几次写操作，按工具记账：收尾时它是完成度对照的分母
        self._turn_writes: dict[str, int] = {}
        # 本轮的工具记录，收尾时压成一行「程序记账」喂回下一轮的上下文
        self._turn_tool_records: list[dict[str, Any]] = []
        self._call_args: dict[str, dict[str, Any]] = {}
        images = self.win.take_pending_images()
        text = send_text
        self.win.add_user_message(text, images)
        self._append_record_safe({"role": "user", "text": text, "images": images,
                                  "skill_mention": [f"@{t}" for t in (mention.get("mentions") or [])] or None})
        if images:
            self.history.append(HumanMessage(content=[{"type": "text", "text": text}, *[{"type": "image_path", "path": p} for p in images]]))
        else:
            self.history.append(HumanMessage(text))
        max_messages = int(self.cfg.chat_history_max_messages)
        if max_messages > 0 and len(self.history) > max_messages:
            self.history = self.history[-max_messages:]
        self.win.begin_turn(self.cfg.llm_model)
        self.win.set_busy(True)
        self.worker = ChatWorker(
            cfg=self.cfg,
            tools=self.lc_tools,
            history=history_for_worker,
            user_input=text,
            user_images=images,
            write_tools=self._write_tools,
            inert_tools=self._inert_tools,
            mcp=self.mcp,
            skills=self.skills_raw,
            skill_id=skill_id,
            skill_match=skill_match,
        )
        if skill_id:
            self.win.append_log(f"本轮技能：{skill_id}（工具已按技能收窄；三阶段={getattr(self.cfg, 'agent_mode', 'off')}）")
        self._confirm_targets[self.worker.token] = self.worker
        self.worker.tool_event.connect(self.on_tool_event)
        self.worker.text_delta.connect(self.on_text_delta)
        self.worker.done.connect(lambda ans: self.on_done(ans))
        self.worker.failed.connect(self.on_failed)
        self.worker.confirm_request.connect(self.on_confirm_request)
        self.worker.finished.connect(lambda _=False, w=self.worker: self._forget_worker(w))
        self.worker.start()

    def on_stop_requested(self) -> None:
        """执行_on_stop_requested相关逻辑。"""
        
        stopped_any = False
        if self.worker and self.worker.isRunning():
            self.worker.request_stop()
            stopped_any = True
        if self.workflow_worker and self.workflow_worker.isRunning():
            self.workflow_worker.request_stop()
            stopped_any = True
        if stopped_any:
            self.win.set_hint("正在停止：不再请求模型，剩余工具不会执行")
            self.win.append_log("用户请求停止本轮")
        else:
            self.win.set_hint("当前没有正在执行的任务")

    def run_workflow(self, skill_id: str, inputs_text: str) -> None:
        """执行run_workflow相关逻辑。"""
        
        if self.worker and self.worker.isRunning():
            QMessageBox.information(self.win, "提示", "正在处理上一条消息")
            return
        if self.workflow_worker and self.workflow_worker.isRunning():
            QMessageBox.information(self.win, "提示", "正在运行工作流")
            return
        if not self.mcp_initialized:
            try:
                self.mcp.initialize()
                self.mcp_initialized = True
            except Exception as e:
                QMessageBox.warning(self.win, "提示", f"MCP 未就绪：{type(e).__name__}: {e}")
                return
        try:
            inputs = json.loads(inputs_text or "{}")
        except Exception as e:
            QMessageBox.warning(self.win, "提示", f"inputs JSON 解析失败：{type(e).__name__}: {e}")
            return
        if not isinstance(inputs, dict):
            QMessageBox.warning(self.win, "提示", "inputs 必须是 JSON object")
            return
        self.win.begin_turn(f"工作流 {skill_id}")
        self.win.set_busy(True)
        self.workflow_worker = WorkflowWorker(
            cfg=self.cfg,
            mcp=self.mcp,
            skill_id=skill_id,
            inputs=inputs,
        )
        self._confirm_targets[self.workflow_worker.token] = self.workflow_worker
        self.workflow_worker.log.connect(self.on_workflow_log)
        self.workflow_worker.done.connect(self.on_workflow_done)
        self.workflow_worker.failed.connect(self.on_workflow_failed)
        self.workflow_worker.confirm_request.connect(self.on_confirm_request)
        self.workflow_worker.finished.connect(lambda _=False, w=self.workflow_worker: self._forget_worker(w))
        self.workflow_worker.start()

    def on_workflow_log(self, s: str) -> None:
        """工作流的每一步也走步骤卡，而不是只滚日志。"""
        
        self.win.append_log(s)
        try:
            ev = json.loads(s)
        except Exception:
            ev = {}
        if not isinstance(ev, dict):
            return
        kind = str(ev.get("kind") or "")
        if kind == "workflow_step":
            self.win.apply_event({"kind": "tool_call", "name": str(ev.get("tool") or ""), "payload": {"args": ev.get("args") or {}, "call_id": f"wf_{ev.get('index')}"}})
        elif kind == "workflow_result":
            self.win.apply_event({"kind": "tool_result", "name": str(ev.get("tool") or ""), "payload": {"result": ev.get("result"), "call_id": f"wf_{ev.get('index')}"}})

    def on_workflow_done(self, text: str) -> None:
        """执行on_workflow_done相关逻辑。"""
        
        try:
            self.win.end_turn(text=format_workflow_result(text), state="done")
        finally:
            self.win.set_busy(False)

    def on_workflow_failed(self, err: str) -> None:
        """执行on_workflow_failed相关逻辑。"""
        
        try:
            self.win.append_log(err)
            self.win.end_turn(text=None, state="failed", note=f"工作流错误：{err}")
        finally:
            self.win.set_busy(False)
            self.check_health()

    def _forget_worker(self, worker: Any) -> None:
        """回收线程对象：先断掉 App 上的引用，再 deleteLater。
        
        留着引用就会出现「C++ 对象已删但 App.worker 还指着它」，下一次点停止或
        切会话去问它 isRunning() 直接抛 RuntimeError。
        """
        
        if worker is None:
            return
        token = getattr(worker, "token", None)
        if isinstance(token, str):
            self._confirm_targets.pop(token, None)
        for attr in ("worker", "workflow_worker", "bootstrap_worker", "health_worker", "import_worker", "package_worker", "manage_worker", "trust_worker"):
            if getattr(self, attr) is worker:
                setattr(self, attr, None)
        try:
            worker.deleteLater()
        except RuntimeError:
            pass

    def on_text_delta(self, text: str) -> None:
        """执行_on_text_delta相关逻辑。"""
        
        if self.win.current_turn_active():
            self.win.apply_delta(text)

    def on_tool_event(self, s: str) -> None:
        """执行on_tool_event相关逻辑。"""
        
        try:
            ev = json.loads(s)
        except Exception:
            ev = {}
        ev = ev if isinstance(ev, dict) else {}
        kind = str(ev.get("kind") or "")
        if kind == "tool_call":
            # 先记下这一次真正发出去的参数（注入之后的那一份），tool_result 才知道是谁
            payload = ev.get("payload") if isinstance(ev.get("payload"), dict) else {}
            cid = str(payload.get("call_id") or "")
            if cid:
                self._call_args[cid] = payload.get("args") if isinstance(payload.get("args"), dict) else {}
        if kind == "confirm_timeout":
            self.win.close_confirm(timeout=True, tool=str(ev.get("name") or ""))
            self.win.append_log(f"确认超时：{ev.get('name')} 未获授权")
            return
        if kind == "skill_unavailable":
            # 明细没取到就不注入、不收窄，但必须让用户知道本轮跟他选的技能不是一回事
            self.win.add_note(f"技能 {ev.get('name')} 的明细取不到（{str((ev.get('payload') or {}).get('error') or '')}），本轮按不使用技能执行。")
            self.win.append_log(f"技能明细获取失败：{ev.get('name')}")
            return
        if kind == "skill_disabled":
            # 停用要单独说：报成「明细取不到」用户会去查服务，报成「未命中」他会去改话术，
            # 而正确动作是在技能页选中它点「恢复此技能」
            payload = ev.get("payload") if isinstance(ev.get("payload"), dict) else {}
            name = str(payload.get("skill_name") or ev.get("name") or "")
            self.win.add_note(f"技能 {name} 已停用，本轮按不使用技能执行。要在「技能」页选中它点「恢复此技能」。")
            self.win.append_log(f"技能已停用，本轮未使用：{ev.get('name')}")
            self._append_record_safe({"role": "skill", "text": f"技能 {name} 已停用，本轮未使用",
                                      "skill": {"applied": False, "matched_by": "disabled",
                                                "skill_id": str(ev.get("name") or ""), "skill_name": name}})
            return
        if kind == "skill":
            # 生效值要落进会话：只写在日志里，事后翻 JSONL 看不出这一轮到底按哪个技能走的
            payload = ev.get("payload") if isinstance(ev.get("payload"), dict) else {}
            self._append_record_safe({"role": "skill", "text": f"技能 {payload.get('skill_name') or payload.get('skill_id') or '未使用'}", "skill": payload})
            if not payload.get("applied") and str(payload.get("matched_by") or "") == "auto" and not self.skills_raw:
                self.win.append_log("技能列表是空的：本轮不可能命中技能。先点「刷新技能」，并确认服务端 /skills 有内容")
        if kind == "plan":
            payload = ev.get("payload") if isinstance(ev.get("payload"), dict) else {}
            items = payload.get("items") if isinstance(payload.get("items"), list) else []
            advisory = payload.get("advisory") if isinstance(payload.get("advisory"), list) else []
            self._append_record_safe(
                {
                    "role": "plan",
                    "text": f"清单 {len(items)} 项",
                    "items": items,
                    "parsed": bool(payload.get("parsed")),
                    "advisory": advisory,
                    "advisory_only": bool(payload.get("advisory_only")),
                }
            )
            if not payload.get("parsed"):
                self.win.append_log("规划阶段没给出可解析的清单，已降级用技能包自带清单继续（固有项一条没少）")
            if payload.get("advisory_only") and advisory:
                self.win.append_log(f"规划器另提了 {len(advisory)} 项建议，不参与完成判定：判据只来自技能包与你话术里明说的数量")
        if kind == "builder_limits":
            payload = ev.get("payload") if isinstance(ev.get("payload"), dict) else {}
            line = describe_builder_limits(payload)
            self.win.add_note(line)
            self.win.append_log(line)
            self._append_record_safe({"role": "limits", "text": line, "limits": payload})
            return
        if kind == "read_defaults":
            # 注入过的参数在步骤行里就看得见（tool_call 事件发的是注入后的那一份），
            # 这里再补一句它从哪来，免得用户以为数字是模型自己选的
            payload = ev.get("payload") if isinstance(ev.get("payload"), dict) else {}
            line = describe_read_default(payload)
            self.win.append_log(line)
            self._append_record_safe({"role": "limits", "text": line, "limits": payload})
            return
        if kind == "stream_end":
            payload = ev.get("payload") if isinstance(ev.get("payload"), dict) else {}
            reason = str(payload.get("finish_reason") or "无")
            self.win.append_log(f"模型这一笔结束：finish_reason={reason}，正文 {payload.get('chars')} 字")
            return
        if kind == "output_truncated":
            payload = ev.get("payload") if isinstance(ev.get("payload"), dict) else {}
            line = (f"⚠ 回答被截断：写到 {payload.get('chars')} 字时服务端停了笔"
                    "（finish_reason=length，输出长度上限）。上面这份**不是全部**——"
                    "要看完剩下的，把范围收窄（按图层/bounds 分区）或让它分批列（每次 50 条）；"
                    "想一次列更多要在模型服务端把最大输出长度调大，桌面端不替它设。")
            self.win.add_note(line)
            self.win.append_log(line)
            self._append_record_safe({"role": "output", "text": line, "output": payload})
            return
        if kind == "chunked_read":
            payload = ev.get("payload") if isinstance(ev.get("payload"), dict) else {}
            line = (f"结果太大（估算 {payload.get('estimated_tokens_before')} token，预算 "
                    f"{payload.get('budget_tokens')}）：{payload.get('tool')} 的 "
                    f"{payload.get('items_total')} 条按 {payload.get('chunks')} 段分段读取"
                    f"（每段 {payload.get('chunk_items')} 条），每段只抽取不下结论，最后由程序拼接整合。")
            self.win.add_note(line)
            self.win.append_log(line)
            self._append_record_safe({"role": "context", "text": line, "context": payload})
            return
        if kind == "chunked_merged":
            payload = ev.get("payload") if isinstance(ev.get("payload"), dict) else {}
            ran = int(payload.get("chunks_ran") or 0)
            planned = int(payload.get("chunks_planned") or 0)
            line = (f"分段读取完成：{ran}/{planned} 段，整合摘要约 {payload.get('estimated_tokens_after')} token"
                    f"（原 {payload.get('estimated_tokens_before')} token）。")
            if int(payload.get("chunks_dropped") or 0) > 0:
                line += f"⚠ 有 {payload.get('chunks_dropped')} 段没跑完，结论只覆盖已完成的 {ran} 段。"
            self.win.append_log(line)
            self._append_record_safe({"role": "context", "text": line, "context": payload})
            return
        if kind == "chunked_retry":
            payload = ev.get("payload") if isinstance(ev.get("payload"), dict) else {}
            line = (f"⚠ 模型服务端按窗口拒收了这一份（{str(payload.get('reason') or '')}）："
                    "桌面端的估算偏小，现改用分段读取后重试。")
            self.win.add_note(line)
            self.win.append_log(line)
            self._append_record_safe({"role": "context", "text": line, "context": payload})
            return
        if kind == "chunk_segment_overflow":
            payload = ev.get("payload") if isinstance(ev.get("payload"), dict) else {}
            line = (f"⚠ 分段读取在第 {payload.get('index')}/{payload.get('of')} 段仍被模型服务端按窗口拒收，"
                    "后面的段不再尝试；整合摘要会写明有几段没处理完。")
            self.win.add_note(line)
            self.win.append_log(line)
            self._append_record_safe({"role": "context", "text": line, "context": payload})
            return
        if kind == "payload_dedup":
            # 每次读类调用都可能触发，只进日志不进正文，否则日志被"去重"刷屏
            payload = ev.get("payload") if isinstance(ev.get("payload"), dict) else {}
            self.win.append_log(
                f"[dedup] {payload.get('tool')} 去掉协议副本 {payload.get('dropped')}："
                f"{payload.get('chars_before')} → {payload.get('chars_after')} 字符（同一份内容只送一次）")
            return
        if kind == "context_overflow":
            payload = ev.get("payload") if isinstance(ev.get("payload"), dict) else {}
            line = (f"⚠ 这一份要发的内容约 {payload.get('estimated_tokens')} token，"
                    "超过模型服务端的上下文窗口，请求已被拒（详见回答下方的人话说明）")
            self.win.append_log(line)
            self._append_record_safe({"role": "context", "text": line, "context": payload})
            return
        if kind == "context_trim":
            # 预算动过就要当场说：只进日志的话，用户看到的只是一句"它怎么不记得前面了"
            payload = ev.get("payload") if isinstance(ev.get("payload"), dict) else {}
            line = describe_trim(payload, agent=str(payload.get("agent") or ""))
            if line:
                self.win.add_note(line)
                self.win.append_log(line)
                self._append_record_safe({"role": "context", "text": line, "context": payload})
            return
        if kind == "position_warning":
            # 程序算出来的「这些坐标不像读来的」必须看得见：只进日志的话，
            # 用户看到的仍然只是"它把字画到别处去了"
            payload = ev.get("payload") if isinstance(ev.get("payload"), dict) else {}
            line = str(payload.get("hint") or "").strip()
            if line:
                self.win.add_note(line)
                self.win.append_log(line)
                self._append_record_safe({"role": "guard", "text": line,
                                          "writes": payload.get("writes"), "reads": payload.get("reads")})
            return
        log_line, chat_line = describe_tool_event(ev)
        self.win.append_log(log_line)
        self.win.apply_event(ev)
        if kind == "tool_result":
            payload = ev.get("payload") if isinstance(ev.get("payload"), dict) else {}
            raw_result = payload.get("result")
            if isinstance(raw_result, str) and raw_result.strip():
                # 桌面端注入的工具（cad.run_skill_workflow 就是）返回的是 JSON 字符串。
                # 以前这里只认 dict，于是 ok/isError/summary 一律记成 null/空 ——
                # 骨架在第 1 步就失败、图纸一个实体没多，会话里却长得像"什么都没发生"。
                try:
                    raw_result = json.loads(raw_result)
                except ValueError:
                    pass
            result = raw_result if isinstance(raw_result, dict) else {}
            self._count_write(str(ev.get("name") or ""), result)
            err = result.get("error") if isinstance(result.get("error"), dict) else {}
            summary = str(err.get("message") or "")[:200]
            if not summary and not result:
                # 解析不成 dict 也要把原文留下：宁可存一段没法结构化的文本，
                # 也不许把一次调用记成"没有结果"
                summary = str(payload.get("result") or "")[:200]
            record: dict[str, Any] = {
                "role": "tool",
                "tool": str(ev.get("name") or ""),
                "ok": result.get("ok"),
                "isError": result.get("isError"),
                "summary": summary,
            }
            called_args = self._call_args.pop(str(payload.get("call_id") or ""), None)
            if (record["ok"] is False or record["isError"] is True) and called_args:
                # 只给失败的那次存参数：一次 500 步的批量参数就有几十 KB，全存会把会话文件写爆，
                # 而"为什么失败"恰恰只有对着参数才看得出来（真机 15:1x 那三连败只能靠猜）
                blob = json.dumps(called_args, ensure_ascii=False)
                record["args"] = blob[:2000] + ("…（截断）" if len(blob) > 2000 else "")
            points = tool_key_points(result, headline_only=str(ev.get("name") or "") in self._inert_tools)
            if points:
                # 会话里只留 ok 的话，「这个圆画在哪、什么图层、用的哪个样式」事后一律查不到
                record["result"] = points
                self._turn_points.append({"tool": str(ev.get("name") or ""), **points})
            self._append_record_safe(record)
            self._turn_tool_records.append(record)

    def _count_write(self, name: str, result: dict[str, Any]) -> None:
        """把一次工具调用记进本轮的写操作账（判据见 answer_audit.record_write_call）。"""

        counts = getattr(self, "_turn_writes", None)
        if isinstance(counts, dict):
            record_write_call(counts, name, result, self._write_tools)

    def _append_record_safe(self, record: dict[str, Any]) -> bool:
        """写历史失败不能把界面永久锁死，记日志继续走。"""
        
        try:
            self.store.append(self.current_sid, record, max_messages=int(self.cfg.chat_history_max_messages))
            self._refresh_session_list()
            return True
        except Exception as e:
            logger.error("写入聊天历史失败: %s", e)
            self.win.append_log(f"历史写入失败：{type(e).__name__}: {e}")
            return False

    def on_done(self, payload: str) -> None:
        """执行on_done相关逻辑。"""
        
        try:
            obj = json.loads(payload)
        except Exception:
            obj = None
        if isinstance(obj, dict):
            answer = str(obj.get("text") or "")
            stopped = obj.get("stopped")
            missing = obj.get("missing") if isinstance(obj.get("missing"), list) else []
        else:
            answer = payload
            stopped = None
            missing = []

        try:
            if stopped:
                # 取消/停止/达上限不是模型的回答，写进 history 会被当成助手语气继续喂给模型
                self.win.end_turn(text=answer, state="stopped" if stopped in ("user_stop", "cancelled") else "failed", note=f"本轮提前结束：{stopped}")
                self.win.append_log(f"本轮提前结束：{stopped}")
                return
            # 自称执行却零工具调用：这是最危险的一种"看起来成功了"，必须在界面上说破
            turn = getattr(self.win, "_turn", None)
            steps = turn.step_count() if turn is not None else 0
            note = unverified_completion_note(answer, steps)
            if note:
                self.win.append_log("本轮零工具调用却输出了完成类措辞，已在回答上标注未经验证")
            # 清单 vs 实际调用轨迹是程序算的差值：模型说什么不算数，缺了就得标在卡上
            gap_note = render_missing_note(missing)
            if gap_note:
                note = f"{note}\n{gap_note}" if note else gap_note
                self._append_record_safe({"role": "guard", "text": gap_note, "missing": missing})
                self.win.append_log(gap_note)
            audit_note = audit_answer(answer, getattr(self, "_turn_points", []) or [])
            if audit_note:
                note = f"{note}\n{audit_note}" if note else audit_note
                self._append_record_safe({"role": "guard", "text": audit_note,
                                          "audit": {"points": getattr(self, "_turn_points", []) or []}})
                self.win.append_log(audit_note)
            # 声称的条数与本轮写操作记账做差：零调用那条护栏管不到「调了 3 次却报画了 10 个」
            gap_note = completion_gap_note(answer, getattr(self, "_turn_writes", None) or {},
                                           getattr(self, "_turn_points", None) or [])
            if gap_note:
                note = f"{note}\n{gap_note}" if note else gap_note
                self._append_record_safe({"role": "guard", "text": gap_note,
                                          "writes": getattr(self, "_turn_writes", None) or {}})
                self.win.append_log(gap_note)
            self.win.end_turn(text=answer, state="done", note=note)
            facts = tool_facts_line(getattr(self, "_turn_tool_records", None) or [])
            # 记账行与助手回答并成一条：连续两条 AIMessage 正是重建历史时特意合并掉的那种
            # （部分模型服务端直接 400），两条路径必须喂给模型同一份形状
            self.history.append(AIMessage(f"{answer}\n\n{facts}" if facts else answer))
            max_messages = int(self.cfg.chat_history_max_messages)
            if max_messages > 0 and len(self.history) > max_messages:
                self.history = self.history[-max_messages:]
            self._append_record_safe({"role": "assistant", "text": answer})
        finally:
            self.win.set_busy(False)

    def on_failed(self, err: str) -> None:
        """执行on_failed相关逻辑。"""
        
        try:
            self.win.append_log(err)
            self.win.end_turn(text=None, state="failed", note=f"错误：{err}")
        finally:
            self.win.set_busy(False)
            self.check_health()

    def clear_chat(self) -> None:
        """执行clear_chat相关逻辑。"""
        
        if self._busy_now():
            QMessageBox.information(self.win, "提示", "正在处理上一条消息，无法清空")
            return
        self.history.clear()
        self.win.clear_chat()
        self.store.clear(self.current_sid)
        self._refresh_session_list()
        self.update_status("会话已清空")
    
    def on_confirm_request(self, s: str) -> None:
        """执行on_confirm_request相关逻辑。"""
        
        try:
            obj = json.loads(s)
        except Exception:
            obj = {}
        token = str(obj.get("token") or "")
        target = self._confirm_targets.get(token)
        if target is None:
            self.win.append_log("收到已过期的确认请求，已忽略")
            return
        tool = str(obj.get("tool") or "")
        args = obj.get("args") if isinstance(obj.get("args"), dict) else {}
        message = str(obj.get("message") or "").strip()
        if not message:
            message = describe_tool_call(tool, args) if args else f"{tool} 需要你的确认，是否继续？"
        self.win.open_confirm(tool=tool, message=message, token=token, timeout_seconds=int(CONFIRM_TIMEOUT_SECONDS))

    def on_confirm_answered(self, token: str, ok: bool) -> None:
        """执行_on_confirm_answered相关逻辑。"""
        
        target = self._confirm_targets.get(token)
        if target is None:
            self.win.append_log("确认应答对应的工作线程已结束，应答未生效")
            return
        if not target.resolve_confirm(ok):
            self.win.append_log("确认请求已结束（可能超时），应答未生效")

    def update_status(self, extra: str) -> None:
        """更新update_status相关逻辑。"""
        
        self._status_extra = extra
        self.win.set_status(f"{self._status_prefix()} | {extra}")

    def _status_prefix(self) -> str:
        """执行_status_prefix相关逻辑。"""
        
        if not self._last_health:
            return f"MCP={self.cfg.mcp_endpoint_url}"
        mcp_ok = self._last_health.get("mcp", {}).get("ok")
        cad_ok = self._last_health.get("cad", {}).get("ok")
        llm_ok = self._last_health.get("llm", {}).get("ok")

        def _fmt(v: Any) -> str:
            """执行_fmt相关逻辑。"""
            
            if v is True:
                return "OK"
            if v is False:
                return "FAIL"
            return "N/A"

        return f"MCP:{_fmt(mcp_ok)} CAD:{_fmt(cad_ok)} LLM:{_fmt(llm_ok)}"

    def check_health(self) -> None:
        """执行check_health相关逻辑。"""
        
        if self.health_worker and self.health_worker.isRunning():
            return
        self.health_worker = HealthCheckWorker(cfg=self.cfg)
        self.health_worker.done.connect(self.on_health_done)
        self.health_worker.failed.connect(self.on_health_failed)
        self.health_worker.finished.connect(lambda _=False, w=self.health_worker: self._forget_worker(w))
        self.health_worker.start()

    def on_health_done(self, result: object) -> None:
        """执行on_health_done相关逻辑。"""
        
        if not isinstance(result, dict):
            return
        self._last_health = result
        self.win.set_health(result)
        issues = result.get("issues") if isinstance(result.get("issues"), list) else []
        if issues:
            for it in issues:
                self.win.append_log(f"[health] {it}")
        self.update_status(self._status_extra)

    def on_health_failed(self, err: str) -> None:
        """执行on_health_failed相关逻辑。"""
        
        self._last_health = None
        self.win.append_log(f"[health] {err}")
        self.win.set_health_text(f"检查失败：{err}")
        self.update_status(self._status_extra)

    def on_close_requested(self) -> None:
        """关窗时若还有后台任务在跑，先问一次，避免进程留尸。"""
        
        running = [w for w in (self.worker, self.workflow_worker, self.bootstrap_worker, self.health_worker, self.import_worker, self.package_worker, self.manage_worker, self.trust_worker) if w and w.isRunning()]
        if not running:
            self.win.force_close()
            return
        answer = QMessageBox.question(
            self.win,
            "还有任务在运行",
            f"当前有 {len(running)} 个后台任务在运行（对话/工作流/连接）。\n强行退出会中断它们，是否继续？",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer == QMessageBox.StandardButton.Yes:
            self.quit_workers()
            self.win.force_close()

    def quit_workers(self) -> None:
        """回收所有线程：requestInterruption + quit + wait，避免 QThread destroyed while running。"""
        
        for w in (self.worker, self.workflow_worker, self.bootstrap_worker, self.health_worker, self.import_worker, self.package_worker, self.manage_worker, self.trust_worker):
            if not w:
                continue
            try:
                if hasattr(w, "request_stop"):
                    w.request_stop()
                w.requestInterruption()
                w.quit()
                if not w.wait(WORKER_SHUTDOWN_MS):
                    logger.warning("线程 %s 未在 %dms 内退出", type(w).__name__, WORKER_SHUTDOWN_MS)
            except Exception as e:
                logger.error("回收线程失败 %s: %s", type(w).__name__, e)
        self._confirm_targets.clear()

    def _stop_server_processes(self) -> None:
        """退出时收回启动器拉起的 MCP 服务进程，不留孤儿。

        服务进程是启动器（DrawMCP.vbs）用隐藏窗口拉起的子进程，桌面端不主动收的话：
        退出后端口一直被占、下次安装/升级文件被占。服务启动时自写 PID（logs/server-<port>.pid），
        这里读文件并校验进程镜像确在本安装根目录之下才终止，避免 PID 被复用后误杀无关进程。
        """
        
        import ctypes
        from ctypes import wintypes
        try:
            log_dir = Path(os.environ.get("CAD_LOG_DIR") or (Path(__file__).resolve().parent.parent / "logs"))
            pids: list[int] = []
            for f in sorted(log_dir.glob("server-*.pid")):
                try:
                    pids.append(int(f.read_text(encoding="utf-8").strip()))
                except Exception:
                    pass
                try:
                    f.unlink()
                except Exception:
                    pass
            if not pids:
                return
            root = str(Path(sys.executable).resolve().parents[1])
            kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
            # QUERY_LIMITED_INFORMATION | TERMINATE：校验镜像路径与终止都够用，不要全权
            for pid in pids:
                try:
                    h = kernel32.OpenProcess(0x1001, False, pid)
                    if not h:
                        continue
                    try:
                        buf = ctypes.create_unicode_buffer(32768)
                        size = wintypes.DWORD(len(buf))
                        if kernel32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(size)):
                            if str(Path(buf.value)).startswith(root):
                                kernel32.TerminateProcess(h, 1)
                                kernel32.WaitForSingleObject(h, 2000)
                    finally:
                        kernel32.CloseHandle(h)
                except Exception:
                    continue
        except Exception:
            pass


def _set_windows_app_id() -> None:
    """设置 Windows AppUserModelID，让任务栏/Alt+Tab 显示品牌图标而非 pythonw.exe 默认图标。"""

    if sys.platform != "win32":
        return
    try:
        import ctypes
        shell32 = ctypes.windll.shell32
        # 与安装包快捷方式/开始菜单的 AppUserModelID 一致（DrawMCP）
        hr = shell32.SetCurrentProcessExplicitAppUserModelID("DrawMCP")
        if hr != 0:
            logger.warning("SetCurrentProcessExplicitAppUserModelID failed: hr=0x%08x", hr & 0xFFFFFFFF)
    except Exception as e:
        logger.warning("set AppUserModelID failed: %s", e)


def main() -> None:
    """执行main相关逻辑。"""
    
    _set_windows_app_id()
    ok, msg = ensure_python_supported()
    app = QApplication([])
    app.setStyle("Fusion")
    try:
        qss_path = Path(__file__).resolve().parent / "styles.qss"
        if qss_path.exists():
            app.setStyleSheet(qss_path.read_text(encoding="utf-8"))
    except Exception:
        pass
    if not ok:
        QMessageBox.critical(None, "环境错误", msg)
        return
    a = App()
    app.aboutToQuit.connect(a.quit_workers)
    # 事件循环退出前收回 MCP 服务进程：只回收线程不够，隐藏窗口的服务进程会留成孤儿
    app.aboutToQuit.connect(a._stop_server_processes)
    a.start()
    app.exec()


if __name__ == "__main__":
    main()
