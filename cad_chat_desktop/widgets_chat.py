"""对话区组件：Markdown 气泡、执行步骤时间线、内联确认卡、附件缩略条。

这里的每个状态都由事件驱动，界面上不许出现「看着像实时其实是写死」的文案。
"""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

from PySide6.QtCore import QDateTime, Qt, QTimer, Signal
from PySide6.QtGui import QFont, QGuiApplication, QPixmap, QTextDocument
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QMenu,
    QPlainTextEdit,
    QPushButton,
    QSizePolicy,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from cad_chat_desktop.chat_history import format_key_points, headline_of, tool_key_points

STEP_WAIT = "wait_confirm"
STEP_RUNNING = "running"
STEP_OK = "ok"
STEP_FAIL = "fail"
STEP_DENIED = "denied"
STEP_TIMEOUT = "timeout"

# (objectName 后缀, 状态文字)
_STEP_STATES: dict[str, tuple[str, str]] = {
    STEP_WAIT: ("Wait", "等待你确认"),
    STEP_RUNNING: ("Run", "执行中"),
    STEP_OK: ("Ok", "成功"),
    STEP_FAIL: ("Fail", "失败"),
    STEP_DENIED: ("Denied", "未授权，已跳过"),
    STEP_TIMEOUT: ("Timeout", "确认超时，未执行"),
}

_TURN_STATES: dict[str, str] = {
    "thinking": "思考中",
    "running": "执行中",
    "answering": "输出中",
    "done": "已完成",
    "stopped": "已停止",
    "failed": "出错",
}

_ARGS_KEYS = ("entity_id", "name", "layer", "output_path", "path", "document", "block_name", "pattern", "x", "y", "radius", "text")


def _pretty(obj: Any) -> str:
    """执行_pretty相关逻辑。"""
    
    try:
        return json.dumps(obj, ensure_ascii=False, indent=2, sort_keys=False)
    except Exception:
        return str(obj)


def _args_summary(args: dict[str, Any]) -> str:
    """一行看清这步要动什么：挑常用键，剩下的只说个数。"""
    
    if not isinstance(args, dict) or not args:
        return "（无参数）"
    shown = [f"{k}={args[k]}" for k in _ARGS_KEYS if k in args and str(args.get(k) or "").strip()]
    if not shown:
        shown = [f"{k}={args[k]}" for k in list(args)[:3] if str(args.get(k) or "").strip()]
    rest = len(args) - len(shown)
    text = "，".join(shown[:4])
    if rest > 0:
        text += f"（另有 {rest} 项）"
    return text or "（参数为空）"


def md_to_html(text: str) -> str:
    """Markdown 子集转 rich text：用 Qt 自带导入器，转义与标签闭合都交给它。"""
    
    doc = QTextDocument()
    doc.setDefaultFont(QFont("Microsoft YaHei UI", 10))
    doc.setMarkdown(str(text or ""))
    return doc.toHtml()


class RichLabel(QLabel):
    """显示 Markdown 正文的标签；宽度变化时自己重算高度。"""
    
    def __init__(self, parent: QWidget | None = None) -> None:
        """初始化对象。"""
        
        super().__init__(parent)
        self.setObjectName("ChatContent")
        self.setWordWrap(True)
        self.setTextFormat(Qt.TextFormat.RichText)
        self.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse | Qt.TextInteractionFlag.LinksAccessibleByMouse)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)
        self._md = ""

    def set_markdown(self, text: str) -> None:
        """执行_markdown相关逻辑。"""
        
        self._md = str(text or "")
        self.setText(md_to_html(self._md))
        self.updateGeometry()

    def plain_text(self) -> str:
        """执行_text相关逻辑。"""
        
        return self._md


class _Copyable:
    """气泡右键给一个「复制文本」，用户拿模型原话去别处粘贴时不必逐字选。"""
    
    def plain_text(self) -> str:
        """执行_text相关逻辑。"""
        
        return ""

    def contextMenuEvent(self, event) -> None:
        """执行contextMenuEvent相关逻辑。"""
        
        m = QMenu()
        act_copy = m.addAction("复制文本")
        act_md = m.addAction("复制原始 Markdown")
        chosen = m.exec(event.globalPos())
        text = self.plain_text()
        if chosen == act_copy:
            doc = QTextDocument()
            doc.setHtml(md_to_html(text))
            QGuiApplication.clipboard().setText(doc.toPlainText())
        elif chosen == act_md:
            QGuiApplication.clipboard().setText(text)
        event.accept()


class StepRow(QFrame):
    """一次工具调用：状态、耗时、可展开的参数与返回。"""
    
    confirm_answered = Signal(bool)

    def __init__(self, *, call_id: str, name: str, args: dict[str, Any], agent: str = "") -> None:
        """初始化对象。"""
        
        super().__init__()
        self.call_id = call_id
        self.name = name
        self.agent = agent
        self._args = args if isinstance(args, dict) else {}
        self._state = STEP_RUNNING
        self.setObjectName("StepRow")
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)

        root = QVBoxLayout(self)
        root.setContentsMargins(10, 7, 10, 7)
        root.setSpacing(6)

        head = QHBoxLayout()
        head.setSpacing(8)
        self.dot = QLabel()
        self.dot.setObjectName("StepDotRun")
        self.dot.setFixedSize(10, 10)
        self.lbl_name = QLabel(name)
        self.lbl_name.setObjectName("StepName")
        # 三阶段共用一张轮次卡，步骤行必须自己说清是规划/执行/复核哪一步在动工具
        self.lbl_agent = QLabel(agent)
        self.lbl_agent.setObjectName("StepAgent")
        self.lbl_agent.setVisible(bool(agent))
        self.lbl_state = QLabel("执行中")
        self.lbl_state.setObjectName("StepState")
        self.lbl_time = QLabel("")
        self.lbl_time.setObjectName("StepTime")
        self.btn_toggle = QToolButton()
        self.btn_toggle.setObjectName("StepToggle")
        self.btn_toggle.setText("详情")
        self.btn_toggle.setCursor(Qt.CursorShape.PointingHandCursor)
        head.addWidget(self.dot)
        head.addWidget(self.lbl_agent)
        head.addWidget(self.lbl_name)
        head.addWidget(self.lbl_state)
        head.addStretch(1)
        head.addWidget(self.lbl_time)
        head.addWidget(self.btn_toggle)
        root.addLayout(head)

        self.lbl_args = QLabel(_args_summary(self._args))
        self.lbl_args.setObjectName("StepArgs")
        self.lbl_args.setWordWrap(True)
        root.addWidget(self.lbl_args)

        self.detail = QPlainTextEdit()
        self.detail.setObjectName("StepDetail")
        self.detail.setReadOnly(True)
        self.detail.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self.detail.setPlainText("参数：\n" + _pretty(self._args))
        self.detail.setVisible(False)
        self.detail.setMaximumHeight(180)
        root.addWidget(self.detail)

        self.confirm = None
        self.btn_toggle.clicked.connect(lambda: self.detail.setVisible(not self.detail.isVisible()))
        self._apply_state()

    def _apply_state(self) -> None:
        """执行_apply_state相关逻辑。"""
        
        suffix, label = _STEP_STATES.get(self._state, _STEP_STATES[STEP_RUNNING])
        self.dot.setObjectName(f"StepDot{suffix}")
        self.lbl_state.setText(label)
        self.lbl_state.setObjectName(f"StepState{suffix}")
        # objectName 变了要重新 polish，否则新 QSS 状态不生效
        for w in (self.dot, self.lbl_state):
            w.style().unpolish(w)
            w.style().polish(w)

    def set_running(self) -> None:
        """执行set_running相关逻辑。"""
        
        self._state = STEP_RUNNING
        self._apply_state()

    def set_waiting_confirm(self) -> None:
        """执行_set_waiting_confirm相关逻辑。"""
        
        self._state = STEP_WAIT
        self._apply_state()

    def set_result(self, result: Any, elapsed_ms: int | None, *, headline_only: bool = False) -> None:
        """执行_set_result相关逻辑。"""
        
        obj = result if isinstance(result, dict) else {}
        failed = obj.get("ok") is False or obj.get("isError") is True
        self._state = STEP_FAIL if failed else STEP_OK
        if isinstance(elapsed_ms, int):
            self.lbl_time.setText(f"{elapsed_ms} ms" if elapsed_ms < 1000 else f"{elapsed_ms / 1000:.1f} s")
        self.lbl_args.setText(self._result_summary(obj, failed, headline_only))
        self.detail.setPlainText("参数：\n" + _pretty(self._args) + "\n\n返回：\n" + _pretty(result))
        self._apply_state()

    def _result_summary(self, obj: dict[str, Any], failed: bool, headline_only: bool = False) -> str:
        """一步干了什么要说清楚，光写「已返回结果」等于没交代。"""
        
        if failed:
            err = obj.get("error") if isinstance(obj.get("error"), dict) else {}
            return "失败：" + str(err.get("message") or obj.get("data") or "未知错误")
        points = tool_key_points(obj, headline_only=headline_only)
        return format_key_points(points) or headline_of(obj) or "已返回结果"

    def set_denied(self) -> None:
        """执行_set_denied相关逻辑。"""
        
        self._state = STEP_DENIED
        self._apply_state()

    def set_timeout(self) -> None:
        """执行_set_timeout相关逻辑。"""
        
        self._state = STEP_TIMEOUT
        self._apply_state()

    def attach_confirm(self, *, message: str, token: str, timeout_seconds: int) -> None:
        """把确认卡挂在真正等授权的那一步上，而不是弹一个看不到上下文的模态框。"""
        
        if self.confirm is not None:
            return
        self.confirm = ConfirmPanel(message=message, token=token, timeout_seconds=timeout_seconds)
        self.confirm.answered.connect(self.confirm_answered.emit)
        self.confirm.answered.connect(self._on_answered)
        self.insertWidget_line(self.confirm)
        self.set_waiting_confirm()

    def insertWidget_line(self, w: QWidget) -> None:
        """执行insertWidget_line相关逻辑。"""
        
        self.layout().insertWidget(self.layout().count() - 1, w)

    def _on_answered(self, ok: bool) -> None:
        """执行_on_answered相关逻辑。"""
        
        self._state = STEP_RUNNING if ok else STEP_DENIED
        self._apply_state()


class ConfirmPanel(QFrame):
    """非阻塞确认：剩余秒数走真实倒计时，超时即按未授权收口。"""
    
    answered = Signal(bool)

    def __init__(self, *, message: str, token: str, timeout_seconds: int) -> None:
        """初始化对象。"""
        
        super().__init__()
        self.token = token
        self._left = max(1, int(timeout_seconds))
        self._answered = False
        self.setObjectName("ConfirmPanel")

        root = QVBoxLayout(self)
        root.setContentsMargins(12, 10, 12, 10)
        root.setSpacing(8)

        self.lbl_msg = QLabel(message)
        self.lbl_msg.setObjectName("ConfirmMessage")
        self.lbl_msg.setWordWrap(True)
        root.addWidget(self.lbl_msg)

        row = QHBoxLayout()
        row.setSpacing(8)
        self.lbl_count = QLabel(f"剩余 {self._left} 秒")
        self.lbl_count.setObjectName("ConfirmCount")
        self.btn_deny = QPushButton("拒绝")
        self.btn_allow = QPushButton("允许执行")
        self.btn_allow.setObjectName("BtnAllow")
        row.addWidget(self.lbl_count)
        row.addStretch(1)
        row.addWidget(self.btn_deny)
        row.addWidget(self.btn_allow)
        root.addLayout(row)

        self.btn_allow.clicked.connect(lambda: self._answer(True))
        self.btn_deny.clicked.connect(lambda: self._answer(False))
        self._timer = QTimer(self)
        self._timer.setInterval(1000)
        self._timer.timeout.connect(self._tick)
        self._timer.start()

    def _tick(self) -> None:
        """执行_tick相关逻辑。"""
        
        if self._answered:
            return
        self._left -= 1
        if self._left <= 0:
            self._timer.stop()
            self.mark_timeout()
            return
        self.lbl_count.setText(f"剩余 {self._left} 秒")

    def _answer(self, ok: bool) -> None:
        """执行_answer相关逻辑。"""
        
        if self._answered:
            return
        self._answered = True
        self._timer.stop()
        self.btn_allow.setEnabled(False)
        self.btn_deny.setEnabled(False)
        self.lbl_count.setText("已同意，正在执行" if ok else "已拒绝")
        self.answered.emit(ok)

    def mark_timeout(self) -> None:
        """执行_mark_timeout相关逻辑。"""
        
        if self._answered:
            return
        self._answered = True
        self._timer.stop()
        self.btn_allow.setEnabled(False)
        self.btn_deny.setEnabled(False)
        self.lbl_count.setText("已超时，未获授权")

    def answered_externally(self) -> bool:
        """执行_answered相关逻辑。"""
        
        return self._answered


class UserBubble(_Copyable, QFrame):
    """类型封装。"""
    
    def __init__(self, text: str, ts: QDateTime, images: list[str] | None = None) -> None:
        """初始化对象。"""
        
        super().__init__()
        self.setObjectName("BubbleUser")
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)
        self._text = text

        root = QVBoxLayout(self)
        root.setContentsMargins(12, 10, 12, 10)
        root.setSpacing(6)

        head = QHBoxLayout()
        head.setSpacing(8)
        role = QLabel("你")
        role.setObjectName("ChatRole")
        t = QLabel(ts.toString("HH:mm"))
        t.setObjectName("ChatTime")
        head.addWidget(role)
        head.addStretch(1)
        head.addWidget(t)
        root.addLayout(head)

        body = RichLabel()
        body.setObjectName("ChatContentUser")
        body.set_markdown(text)
        root.addWidget(body)
        self.body = body

        if images:
            strip = AttachmentStrip(images)
            root.addWidget(strip)

    def plain_text(self) -> str:
        """执行_text相关逻辑。"""
        
        return self._text


class AttachmentStrip(QWidget):
    """图片附件缩略条：缩略图 + 文件名；待发送时可逐个移除。"""
    
    removed = Signal(str)

    def __init__(self, paths: list[str], *, removable: bool = False) -> None:
        """初始化对象。"""
        
        super().__init__()
        self.setObjectName("AttachmentStrip")
        root = QHBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(8)
        for p in paths:
            root.addWidget(self._tile(p, removable))
        root.addStretch(1)

    def _tile(self, p: str, removable: bool) -> QWidget:
        """执行_tile相关逻辑。"""
        
        tile = QFrame()
        tile.setObjectName("AttachTile")
        lay = QVBoxLayout(tile)
        lay.setContentsMargins(6, 6, 6, 6)
        lay.setSpacing(4)

        thumb = QLabel()
        thumb.setObjectName("AttachThumb")
        thumb.setFixedSize(72, 72)
        thumb.setAlignment(Qt.AlignmentFlag.AlignCenter)
        thumb.setToolTip(p)
        pm = QPixmap(p)
        if pm.isNull():
            thumb.setText("读不到")
        else:
            thumb.setPixmap(pm.scaled(72, 72, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
        lay.addWidget(thumb)

        foot = QHBoxLayout()
        foot.setContentsMargins(0, 0, 0, 0)
        foot.setSpacing(2)
        name = QLabel(Path(p).name)
        name.setObjectName("AttachName")
        name.setFixedWidth(58)
        f = name.font()
        f.setPointSize(8)
        name.setFont(f)
        foot.addWidget(name)
        if removable:
            btn = QToolButton()
            btn.setObjectName("AttachRemove")
            btn.setText("×")
            btn.setFixedSize(18, 18)
            btn.setToolTip("不移除这张图")
            btn.clicked.connect(lambda _=False, path=p: self.removed.emit(path))
            foot.addWidget(btn)
        lay.addLayout(foot)
        return tile


class TurnWidget(_Copyable, QFrame):
    """助手的一轮：状态头 + 步骤时间线 + 流式正文。"""
    
    def __init__(self, *, model_label: str, ts: QDateTime) -> None:
        """初始化对象。"""
        
        super().__init__()
        self.setObjectName("BubbleAssistant")
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)
        self._started = ts
        self._state = "thinking"
        self._streaming = ""
        self._final = ""
        self._steps: dict[str, StepRow] = {}
        self._step_order: list[str] = []
        self._step_names: dict[str, list[str]] = {}
        self._phase_labels: dict[str, QLabel] = {}

        root = QVBoxLayout(self)
        root.setContentsMargins(12, 10, 12, 10)
        root.setSpacing(8)

        head = QHBoxLayout()
        head.setSpacing(8)
        role = QLabel("助手")
        role.setObjectName("ChatRole")
        self.lbl_state = QLabel("思考中…")
        self.lbl_state.setObjectName("TurnState")
        # 本轮到底按哪个技能在走，要在卡头上直说：用户不必翻执行日志才能确认技能有没有生效
        self.lbl_skill = QLabel("")
        self.lbl_skill.setObjectName("TurnSkill")
        self.lbl_skill.setVisible(False)
        self.lbl_skill.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.lbl_model = QLabel(model_label)
        self.lbl_model.setObjectName("TurnModel")
        t = QLabel(ts.toString("HH:mm"))
        t.setObjectName("ChatTime")
        head.addWidget(role)
        head.addWidget(self.lbl_state)
        head.addWidget(self.lbl_skill)
        head.addStretch(1)
        head.addWidget(self.lbl_model)
        head.addWidget(t)
        root.addLayout(head)

        self.steps_box = QVBoxLayout()
        self.steps_box.setContentsMargins(0, 0, 0, 0)
        self.steps_box.setSpacing(6)
        self.steps_wrap = QWidget()
        self.steps_wrap.setObjectName("StepList")
        self.steps_wrap.setLayout(self.steps_box)
        self.steps_wrap.setVisible(False)
        root.addWidget(self.steps_wrap)

        self.body = RichLabel()
        self.body.setVisible(False)
        root.addWidget(self.body)

        self.lbl_note = QLabel("")
        self.lbl_note.setObjectName("TurnNote")
        self.lbl_note.setWordWrap(True)
        self.lbl_note.setVisible(False)
        root.addWidget(self.lbl_note)

        # 卡片底部的实时计时：跑着的时候一直在跳，收尾后停在本轮最终用时
        foot = QHBoxLayout()
        foot.setContentsMargins(0, 0, 0, 0)
        foot.setSpacing(8)
        self.lbl_timer = QLabel("已用 0.0 s")
        self.lbl_timer.setObjectName("TurnTimerRun")
        foot.addWidget(self.lbl_timer)
        foot.addStretch(1)
        root.addLayout(foot)
        self._t0 = time.monotonic()
        self._timer_frozen = False
        self._ticker = QTimer(self)
        self._ticker.setInterval(200)
        self._ticker.timeout.connect(self._on_tick)
        self._ticker.start()

    def _on_tick(self) -> None:
        """执行_on_tick相关逻辑。"""
        
        if self._timer_frozen:
            self._ticker.stop()
            return
        self.lbl_timer.setText(f"已用 {time.monotonic() - self._t0:.1f} s")

    def freeze_timer(self, *, show: bool = True) -> None:
        """停表；历史重放出来的轮次没有真实耗时，宁可什么都不显示。"""
        
        self._timer_frozen = True
        self._ticker.stop()
        if not show:
            self.lbl_timer.setVisible(False)
            return
        self.lbl_timer.setText(f"用时 {time.monotonic() - self._t0:.1f} s")
        self.lbl_timer.setObjectName("TurnTimerDone")
        self.lbl_timer.style().unpolish(self.lbl_timer)
        self.lbl_timer.style().polish(self.lbl_timer)

    def set_state(self, state: str, note: str = "") -> None:
        """执行_set_state相关逻辑。"""
        
        self._state = state
        label = _TURN_STATES.get(state, state)
        self.lbl_state.setText(f"{label}…" if state in ("thinking", "running", "answering") else label)
        self.lbl_state.setObjectName(f"TurnState_{state}")
        self.lbl_state.style().unpolish(self.lbl_state)
        self.lbl_state.style().polish(self.lbl_state)
        # 提示以本次事件为准：不传就等于「上一条作废」，否则「等你授权」会挂到已收尾的轮次上
        self.lbl_note.setText(note)
        self.lbl_note.setVisible(bool(note))

    def clear_note(self) -> None:
        """授权一有答复就该撤掉提示，不能等下一个事件才想起来。"""
        
        self.lbl_note.setText("")
        self.lbl_note.setVisible(False)

    def set_skill_badge(self, text: str) -> None:
        """技能徽章：空文本就整枚藏掉，不许留一个写着「未使用」的空壳占位。"""

        t = str(text or "").strip()
        self.lbl_skill.setText(t)
        self.lbl_skill.setVisible(bool(t))

    def skill_badge_text(self) -> str:
        """执行_skill_badge_text相关逻辑。"""

        return self.lbl_skill.text() if self.lbl_skill.isVisible() else ""

    def set_busy(self, busy: bool) -> None:
        """等模型的时候别在卡上挂「思考中…」骗人：底部状态条的 ● 运行中 才是真话。

        步骤区只在还没有任何步骤时收起——三阶段跑起来时步骤行是用户唯一能看见的进度，不许跟着忙一并藏掉。
        """

        self.lbl_state.setVisible(not busy)
        if busy and not self._steps and not self._phase_labels:
            self.steps_wrap.setVisible(False)
        elif not busy and (self._steps or self._phase_labels):
            self.steps_wrap.setVisible(True)

    def phase_header(self, title: str) -> None:
        """阶段分隔行：三阶段共用一张卡，靠这一行分段。同一个阶段只出现一次。"""

        key = str(title or "").strip()
        if not key or key in self._phase_labels:
            return
        lbl = QLabel(key)
        lbl.setObjectName("PhaseHeader")
        lbl.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self._phase_labels[key] = lbl
        self.steps_box.addWidget(lbl)
        self.steps_wrap.setVisible(True)

    def clear_steps(self) -> None:
        """换会话/开新轮要把上一轮的执行痕迹真正清掉，留着会让人以为上一轮还在跑。"""

        for row in list(self._steps.values()):
            try:
                self.steps_box.removeWidget(row)
                row.setParent(None)
                row.deleteLater()
            except Exception:
                pass
        self._steps = {}
        self._step_order = []
        self._step_names = {}
        for lbl in list(self._phase_labels.values()):
            try:
                self.steps_box.removeWidget(lbl)
                lbl.setParent(None)
                lbl.deleteLater()
            except Exception:
                pass
        self._phase_labels = {}
        self.steps_wrap.setVisible(False)

    def step_for_call(self, call_id: str, name: str, args: dict[str, Any], agent: str = "") -> StepRow:
        """执行_step_for_call相关逻辑。"""
        
        row = self._steps.get(call_id)
        if row is None:
            row = StepRow(call_id=call_id, name=name, args=args, agent=agent)
            self._steps[call_id] = row
            self._step_order.append(call_id)
            self._step_names.setdefault(name, []).append(call_id)
            self.steps_box.addWidget(row)
            self.steps_wrap.setVisible(True)
        return row

    def open_step_by_name(self, name: str) -> StepRow | None:
        """确认请求没有 call_id：绑到该工具名下第一个还没收尾的步骤。"""
        
        for cid in self._step_names.get(name, []):
            row = self._steps.get(cid)
            if row is not None and row._state in (STEP_RUNNING, STEP_WAIT):
                return row
        return None

    def append_delta(self, text: str) -> None:
        """流式增量：正文边到边显示，末尾用省略号表示还没完。"""
        
        self._streaming += text
        self.body.setVisible(True)
        self.body.set_markdown(self._streaming + " …")

    def set_answer(self, text: str) -> None:
        """执行_set_answer相关逻辑。"""
        
        self._final = text
        self._streaming = ""
        self.body.setVisible(True)
        self.body.set_markdown(text)

    def finish(self, *, text: str | None = None, state: str = "done", note: str = "", timed: bool = True) -> None:
        """执行_finish相关逻辑。"""
        
        if text is not None:
            self.set_answer(text)
        elif not self._final and not self._streaming:
            self.body.setVisible(False)
        else:
            self.body.set_markdown(self._final or self._streaming)
            self._streaming = ""
        for cid in self._step_order:
            row = self._steps[cid]
            if row._state == STEP_WAIT:
                row.set_timeout()
        self.set_state(state, note)
        self.freeze_timer(show=timed)

    def step_count(self) -> int:
        """执行_count相关逻辑。"""
        
        return len(self._step_order)

    def plain_text(self) -> str:
        """执行_text相关逻辑。"""
        
        return self._final or self._streaming
