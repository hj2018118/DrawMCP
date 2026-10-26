"""模块功能封装。"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from PySide6.QtCore import QDateTime, QEvent, QPoint, Qt, QTimer, Signal
from PySide6.QtGui import QGuiApplication, QTextCursor
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMenu,
    QPushButton,
    QPlainTextEdit,
    QScrollArea,
    QSizePolicy,
    QSplitter,
    QStyle,
    QTabWidget,
    QTextEdit,
    QToolButton,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from cad_chat_desktop.widgets_chat import AttachmentStrip, TurnWidget, UserBubble
from cad_chat_desktop.widgets_skill_picker import (
    compute_badge,
    compute_state_line,
    SkillPickerPopup,
    chip_text,
    filter_items,
    insert_mention,
    mention_query,
    picker_items,
    python_tooltip_lines,
    warning_chip,
)

# None 表示「没查过」，与「查过且不可用」必须区分开，否则状态面板会假绿
_OK_TEXT: dict[Any, str] = {True: "正常", False: "不可用"}


def _state_dot(color: str):
    """列表项前面的状态色点：绿=代码算图、橙=带 py 但未获准、灰=已停用；不带 py 就不画。"""

    if not color:
        return None
    from PySide6.QtCore import QRectF
    from PySide6.QtGui import QColor, QIcon, QPixmap
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance()
    if app is None:
        return None
    pm = QPixmap(14, 14)
    pm.fill(QColor(0, 0, 0, 0))
    painter = None
    try:
        from PySide6.QtGui import QPainter

        painter = QPainter(pm)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setBrush(QColor(color))
        painter.setPen(QColor(color).darker(120))
        painter.drawEllipse(QRectF(3, 3, 8, 8))
    finally:
        if painter is not None:
            painter.end()
    return QIcon(pm)


def _std_icon(win: QMainWindow, name: str):
    """执行_std_icon相关逻辑。"""
    
    return win.style().standardIcon(getattr(QStyle.StandardPixmap, name))


class ChatInput(QPlainTextEdit):
    """输入框：支持 Ctrl+V 直接粘贴截图（存成临时 png 后当附件）。"""
    
    images_pasted = Signal(object)

    def insertFromMimeData(self, source) -> None:
        """执行insertFromMimeData相关逻辑。"""
        
        if source is not None and source.hasImage():
            img = source.imageData()
            if img is not None and not img.isNull():
                import tempfile
                import uuid

                from PySide6.QtGui import QImage

                d = tempfile.mkdtemp(prefix="cad_chat_paste_")
                p = str(Path(d) / f"paste_{uuid.uuid4().hex[:8]}.png")
                qimg = img if isinstance(img, QImage) else QImage(img)
                if qimg.save(p, "PNG"):
                    self.images_pasted.emit([p])
                    return
        super().insertFromMimeData(source)


class ChatColumn(QScrollArea):
    """一列消息：宽度受控的气泡栈，滚动只在用户本来贴底时才跟随。"""
    
    def __init__(self, parent: QWidget | None = None) -> None:
        """初始化对象。"""
        
        super().__init__(parent)
        self.setObjectName("ChatColumn")
        self.setWidgetResizable(True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.verticalScrollBar().setSingleStep(24)

        self._holder = QWidget()
        self._holder.setObjectName("ChatHolder")
        self._box = QVBoxLayout(self._holder)
        self._box.setContentsMargins(12, 12, 12, 12)
        self._box.setSpacing(10)
        # 撑开的空间要放在消息【上面】：对话比视口短时，最新卡片贴着输入框；
        # 内容一旦超过视口，这个 stretch 自己缩到 0，退回正常的自上而下滚动。
        self._box.addStretch(1)
        # 空会话不该是一片空白：给一句明确的下一步
        self.hint = QLabel("还没有对话。直接描述你要画什么，例如「新建一张图，画 10000×8000 的外墙并加隔墙」。")
        self.hint.setObjectName("ChatEmptyHint")
        self.hint.setWordWrap(True)
        self.hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.hint.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self._box.addWidget(self.hint)
        self._insert_at = self._box.count()
        self.setWidget(self._holder)

        self._stick = True
        self._sync_pending = False
        self._scroll_pending = False
        self._items: list[QWidget] = []
        sb = self.verticalScrollBar()
        # 光在 add() 里安排滚动是不够的：流式文字和步骤卡会让已有气泡长高，
        # 那时没有任何 add() 调用，视图就停在原地（滚动条看着不在底、新字看不见）
        sb.valueChanged.connect(self._on_scroll_value)
        sb.rangeChanged.connect(self._on_range_changed)

    def _on_scroll_value(self, value: int) -> None:
        """贴底标志跟着用户手势走：他往上翻了就不再拽回来。"""
        
        self._stick = self.verticalScrollBar().maximum() - value <= 24

    def _on_range_changed(self, _min: int, maximum: int) -> None:
        """内容变高（滚动范围变大）时，贴底的用户继续贴底。"""
        
        if self._stick and maximum > 0:
            self.verticalScrollBar().setValue(maximum)

    def add(self, w: QWidget) -> None:
        """执行_add相关逻辑。"""
        
        self._stick = self.at_bottom()
        self.hint.setVisible(False)
        # 气泡不该铺满整个超宽窗口，宽度上限按视口算
        w.setMaximumWidth(self._item_width())
        self._box.insertWidget(self._insert_at, w)
        self._insert_at += 1
        self._items.append(w)
        self._schedule_chat_size_sync(scroll_to_bottom=True)

    def _item_width(self) -> int:
        """执行_item_width相关逻辑。"""
        
        vp = max(self.viewport().width() - 24, 320)
        return min(vp, 900)

    def at_bottom(self) -> bool:
        """用户是否本来就停在底部（否则不该把他拽回去）。"""
        
        sb = self.verticalScrollBar()
        return sb.maximum() - sb.value() <= 24

    def clear_messages(self) -> None:
        """执行_clear_messages相关逻辑。"""
        
        for w in list(self._items):
            self._box.removeWidget(w)
            w.deleteLater()
        self._items.clear()
        self._insert_at = self._box.indexOf(self.hint) + 1
        self.hint.setVisible(True)

    def resizeEvent(self, event) -> None:
        """执行resizeEvent相关逻辑。"""
        
        super().resizeEvent(event)
        self._schedule_chat_size_sync(scroll_to_bottom=self._stick)

    def _schedule_chat_size_sync(self, *, scroll_to_bottom: bool) -> None:
        """执行_schedule_chat_size_sync相关逻辑。"""
        
        if scroll_to_bottom:
            self._scroll_pending = True
        if self._sync_pending:
            return
        self._sync_pending = True
        QTimer.singleShot(0, self._run_chat_size_sync)

    def _run_chat_size_sync(self) -> None:
        """执行_run_chat_size_sync相关逻辑。"""
        
        self._sync_pending = False
        width = self._item_width()
        for w in self._items:
            w.setMaximumWidth(width)
        if self._scroll_pending:
            self._scroll_pending = False
            if self._stick or self.at_bottom():
                self.verticalScrollBar().setValue(self.verticalScrollBar().maximum())


class ServiceChip(QToolButton):
    """连接状态胶囊：颜色只由健康检查结果驱动，没检查过时明说。"""
    
    def __init__(self, label: str, parent: QWidget | None = None) -> None:
        """初始化对象。"""
        
        super().__init__(parent)
        self.setObjectName("ServiceChip")
        self._label = label
        self._state = "na"
        self.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._refresh()

    def set_state(self, ok: Any, detail: str = "") -> None:
        """执行_set_state相关逻辑。"""
        
        self._state = "ok" if ok is True else ("fail" if ok is False else "na")
        tip = f"{self._label}：{ {'ok':'正常','fail':'不可用','na':'未检查'}[self._state] }"
        if detail:
            tip += f"\n{detail}"
        self.setToolTip(tip)
        self._refresh()

    def _refresh(self) -> None:
        """执行_refresh相关逻辑。"""
        
        mark = {"ok": "●", "fail": "●", "na": "○"}[self._state]
        self.setText(f"{mark} {self._label}")
        self.setObjectName(f"ServiceChip_{self._state}")
        self.style().unpolish(self)
        self.style().polish(self)


class SessionRail(QFrame):
    """左栏会话列表：新建、搜索、重命名、多选删除、全部删除。"""
    
    new_requested = Signal()
    activated = Signal(str)
    renamed = Signal(str, str)
    deleted = Signal(object)
    delete_all_requested = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        """初始化对象。"""
        
        super().__init__(parent)
        self.setObjectName("SessionRail")
        self.setMinimumWidth(200)
        self._silent = False

        root = QVBoxLayout(self)
        root.setContentsMargins(12, 12, 10, 10)
        root.setSpacing(8)

        head = QHBoxLayout()
        head.setSpacing(6)
        title = QLabel("会话")
        title.setObjectName("RailTitle")
        self.btn_new = QToolButton()
        self.btn_new.setObjectName("BtnNewSession")
        self.btn_new.setText("＋ 新建")
        head.addWidget(title)
        head.addStretch(1)
        head.addWidget(self.btn_new)
        root.addLayout(head)

        self.edit_search = QLineEdit()
        self.edit_search.setObjectName("RailSearch")
        self.edit_search.setPlaceholderText("搜索会话")
        self.edit_search.setClearButtonEnabled(True)
        root.addWidget(self.edit_search)

        self.list = QListWidget()
        self.list.setObjectName("SessionList")
        # 多选：Ctrl 点选 / Shift 连选；删除走右键，避免误触
        self.list.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        # 长标题靠省略号处理，不该在栏底漏出一条横向滚动条
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.list.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        root.addWidget(self.list, 1)

        self.foot = QLabel("单击切换 · 双击重命名 · Ctrl/Shift 多选后右键删除")
        self.foot.setObjectName("RailHint")
        self.foot.setWordWrap(True)
        root.addWidget(self.foot)

        self.btn_new.clicked.connect(self.new_requested.emit)
        self.edit_search.textChanged.connect(self._filter)
        # 这里刻意不用 currentItemChanged：多选时 Ctrl 点第二项也会改 current，
        # 那会在用户还没删之前就把会话（连同上下文）切走了
        self.list.itemClicked.connect(self._on_item_clicked)
        self.list.itemDoubleClicked.connect(lambda _: self._rename_current())
        self.list.customContextMenuRequested.connect(self._on_menu)

    def set_sessions(self, rows: list[dict[str, Any]], current_id: str) -> None:
        """执行_set_sessions相关逻辑。"""
        
        self._silent = True
        self.list.clear()
        for r in rows:
            sid = str(r.get("id") or "")
            title = str(r.get("title") or "会话")
            n = int(r.get("message_count") or 0)
            label = title if n == 0 else f"{title}  ·  {n} 条"
            item = QListWidgetItem(label)
            item.setData(Qt.ItemDataRole.UserRole, sid)
            ts = float(r.get("updated_at") or 0)
            if ts:
                item.setToolTip(QDateTime.fromSecsSinceEpoch(int(ts)).toString("yyyy-MM-dd HH:mm"))
            self.list.addItem(item)
            if sid == current_id:
                self.list.setCurrentItem(item)
        if self.list.currentItem() is None and self.list.count():
            self.list.setCurrentRow(0)
        self._silent = False
        self._filter(self.edit_search.text())

    def _current_mods(self) -> Qt.KeyboardModifier:
        """单独抽出来：门要能在不真按键盘的情况下喂修饰键。"""
        
        return QApplication.keyboardModifiers()

    def _on_item_clicked(self, item: QListWidgetItem) -> None:
        """只有不带修饰键的单击才切会话：Ctrl/Shift 点选是在多选，不是要换上下文。"""
        
        if self._silent or item is None:
            return
        mods = self._current_mods()
        if mods & (Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.ShiftModifier):
            return
        sid = str(item.data(Qt.ItemDataRole.UserRole) or "")
        if sid:
            self.activated.emit(sid)

    def selected_ids(self) -> list[str]:
        """执行_selected_ids相关逻辑。"""
        
        return [str(i.data(Qt.ItemDataRole.UserRole) or "") for i in self.list.selectedItems() if str(i.data(Qt.ItemDataRole.UserRole) or "")]

    def _filter(self, text: str) -> None:
        """执行_filter相关逻辑。"""
        
        needle = str(text or "").strip().lower()
        for i in range(self.list.count()):
            it = self.list.item(i)
            it.setHidden(bool(needle) and needle not in it.text().lower())

    def current_id(self) -> str:
        """执行_current_id相关逻辑。"""
        
        it = self.list.currentItem()
        return str(it.data(Qt.ItemDataRole.UserRole) or "") if it is not None else ""

    def _rename_current(self) -> None:
        """执行_rename_current相关逻辑。"""
        
        sid = self.current_id()
        it = self.list.currentItem()
        if not sid or it is None:
            return
        old = it.text().split("  ·  ")[0]
        text, ok = QInputDialog.getText(self, "重命名会话", "名称：", text=old)
        if ok and text.strip():
            self.renamed.emit(sid, text.strip())

    def _build_menu(self, sel: list[str], total: int) -> tuple[QMenu, dict[str, Any]]:
        """把菜单形状与动作拆出来：exec 是阻塞的，门要能单独验文案与意图。
        
        刻意不提供「全选会话」：批量删除只作用于人工选定的集合；
        但保留「删除全部会话」这个显式入口（用户点名要），它同样要过确认框。
        """
        
        m = QMenu(self)
        acts: dict[str, Any] = {}
        if sel and len(sel) <= 1:
            acts["rename"] = m.addAction("重命名")
        if sel:
            acts["delete"] = m.addAction(f"删除所选 {len(sel)} 个会话" if len(sel) > 1 else "删除会话")
        if total:
            m.addSeparator()
            acts["delete_all"] = m.addAction(f"删除全部会话（共 {total} 个）")
        return m, acts

    def _run_menu_action(self, key: str, sel: list[str]) -> None:
        """执行_run_menu_action相关逻辑。"""
        
        if key == "rename":
            self._rename_current()
        elif key == "delete" and sel:
            self.deleted.emit(sel)
        elif key == "delete_all":
            self.delete_all_requested.emit()

    def _on_menu(self, pos) -> None:
        """执行_on_menu相关逻辑。"""
        
        it = self.list.itemAt(pos)
        if it is not None and not it.isSelected():
            # 右键落在没选中的项上：按 Windows 习惯把它变成唯一选中项
            self.list.setCurrentItem(it)
            self.list.clearSelection()
            it.setSelected(True)
        sel = self.selected_ids()
        m, acts = self._build_menu(sel, self.list.count())
        chosen = m.exec(self.list.mapToGlobal(pos))
        for key, act in acts.items():
            if chosen is act:
                self._run_menu_action(key, sel)
                return


def _skill_badge_text(p: dict[str, Any]) -> str:
    """徽章文案：用了技能就说哪个、工具面收窄到多少、走没走三阶段；没用就说清为什么没用。

    「自动匹配未命中」与「你选择了不使用」是两件事，混成一句「未使用」会让人以为技能包坏了，
    也会让人以为是模型自己拒绝了技能。
    """

    if not isinstance(p, dict):
        return ""
    matched = str(p.get("matched_by") or "")
    sid = str(p.get("skill_id") or "")
    if p.get("applied"):
        bits = [f"技能：{str(p.get('skill_name') or sid or '技能')}"]
        how = {"auto": "自动匹配", "mention": "你点名", "sticky": "沿用上文"}.get(matched, "")
        if how:
            bits.append(how)
        if str(p.get("origin") or "") == "user":
            bits.append("导入")
        try:
            bits.append(f"工具 {int(p.get('bound_tools'))}/{int(p.get('total_tools'))}")
        except Exception:
            pass
        if p.get("has_workflow"):
            bits.append("带骨架")
        req = p.get("requires") if isinstance(p.get("requires"), list) else []
        if req:
            bits.append(f"判据 {len(req)} 项")
        bits.append("三阶段" if str(p.get("phases") or "") else "单轮")
        return " · ".join(bits)
    if sid:
        return f"技能：{sid} 明细取不到，本轮未使用"
    if matched == "none":
        return "技能：按你的选择未使用"
    return "技能：自动匹配未命中，本轮不使用技能"


class MainWindow(QMainWindow):
    """类型封装。"""
    
    send_requested = Signal(str)
    stop_requested = Signal()
    refresh_tools_requested = Signal()
    check_health_requested = Signal()
    open_settings_requested = Signal()
    clear_chat_requested = Signal()
    refresh_skills_requested = Signal()
    run_workflow_requested = Signal(str, str)
    # 技能包管理：整包导入，以及对选中包执行 disable / enable / delete
    import_package_requested = Signal()
    skill_manage_requested = Signal(str, str)
    # 人工切换「上传包能否执行自带 Python」：这是代码执行面，只能由人点，且要二次确认
    compute_trust_toggled = Signal(bool)
    cad_profile_changed = Signal(str)
    close_requested = Signal()
    confirm_answered = Signal(str, bool)
    session_new_requested = Signal()
    session_activated = Signal(str)
    session_renamed = Signal(str, str)
    session_deleted_requested = Signal(object)
    session_delete_all_requested = Signal()
    skill_selected = Signal(str)
    # 输入区技能下拉的选择（空串=自动，__none__=不使用技能）与技能文件导入请求
    skill_choice_changed = Signal(str)
    import_skill_requested = Signal()

    def __init__(self) -> None:
        """初始化对象。"""
        
        super().__init__()
        self.setWindowTitle("CAD 绘图工作台")
        self.setWindowIcon(self.style().standardIcon(QStyle.StandardPixmap.SP_ComputerIcon))
        # 顶栏一排控件要 680，中栏按 minimumWidth 排开才刚好放得下（再窄就截按钮文字）
        self.setMinimumSize(1280, 760)

        self._right_min_width = 330
        self._right_last_size = 420
        self._busy = False
        self._bootstrapping = False
        self._allow_close = False
        self._pending_images: list[str] = []
        self._turn: TurnWidget | None = None
        self._pending_confirm_token = ""
        self.cfg_model_label = "模型"
        # 不碰外部世界的那批工具（服务端 openWorldHint:false）：步骤卡对它们只显正文得数。
        # 名单由 App 装配时推进来，与「弹不弹确认卡」那份名单是两件事，这里不自己判 annotations
        self._inert_tools: set[str] = set()
        self._skills_raw: dict[str, dict[str, Any]] = {}

        central = QWidget()
        self.setCentralWidget(central)
        outer = QVBoxLayout(central)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        self._build_menus()

        self.splitter = QSplitter(Qt.Orientation.Horizontal)
        self.splitter.setObjectName("MainSplitter")
        outer.addWidget(self.splitter, 1)

        self.rail = SessionRail()
        self.splitter.addWidget(self.rail)

        center = QWidget()
        center.setObjectName("ChatPane")
        cl = QVBoxLayout(center)
        cl.setContentsMargins(12, 12, 12, 12)
        cl.setSpacing(10)
        cl.addWidget(self._build_top_bar())

        self.chat = ChatColumn()
        cl.addWidget(self.chat, 1)
        cl.addWidget(self._build_composer())
        self.splitter.addWidget(center)

        self.right_panel = self._build_right_panel()
        self.splitter.addWidget(self.right_panel)

        self.splitter.setStretchFactor(0, 0)
        self.splitter.setStretchFactor(1, 1)
        self.splitter.setStretchFactor(2, 0)
        self.splitter.setCollapsible(0, False)
        self.splitter.setCollapsible(1, True)
        self.splitter.setCollapsible(2, False)
        self.splitter.setSizes([240, 900, self._right_last_size])
        self._apply_initial_size()

        self.status_label = QLabel("就绪")
        self.status_label.setObjectName("StatusLabel")
        self.status_busy = QLabel("")
        self.status_busy.setObjectName("StatusBusy")
        self.statusBar().addPermanentWidget(self.status_busy)
        self.statusBar().addWidget(self.status_label, 1)

        self._wire()
        self.setAcceptDrops(True)
        self.chat.setObjectName("ChatColumn")
        QTimer.singleShot(0, lambda: self.input_edit.setFocus())

    # ---------- 结构 ----------

    def _build_menus(self) -> None:
        """执行_menus相关逻辑。"""
        
        menu_session = self.menuBar().addMenu("会话(&S)")
        self.act_new_session = menu_session.addAction("新建会话")
        self.act_clear_chat = menu_session.addAction("清空当前会话")
        menu_session.addSeparator()
        self.act_delete_all_sessions = menu_session.addAction("删除全部会话…")
        menu_session.addSeparator()
        self.act_close = menu_session.addAction("退出")

        menu_view = self.menuBar().addMenu("查看(&V)")
        self.act_toggle_rail = menu_view.addAction("会话栏")
        self.act_toggle_rail.setCheckable(True)
        self.act_toggle_rail.setChecked(True)
        self.act_toggle_right = menu_view.addAction("运行状态面板")
        self.act_toggle_right.setCheckable(True)
        self.act_toggle_right.setChecked(True)
        menu_view.addSeparator()
        for label, tab in (("状态页", 0), ("工具页", 1), ("技能页", 2), ("日志页", 3)):
            act = menu_view.addAction(label)
            act.triggered.connect(lambda _=False, i=tab: self.right_tabs.setCurrentIndex(i))

    def _build_top_bar(self) -> QWidget:
        """执行_bar相关逻辑。"""
        
        bar = QFrame()
        bar.setObjectName("TopBar")
        row = QHBoxLayout(bar)
        row.setContentsMargins(12, 8, 12, 8)
        row.setSpacing(8)

        self.chip_mcp = ServiceChip("MCP")
        self.chip_cad = ServiceChip("CAD")
        self.chip_llm = ServiceChip("LLM")
        self.cmb_cad = QComboBox()
        self.cmb_cad.setObjectName("ProfilePick")
        self.cmb_cad.addItem("AutoCAD", "autocad")
        self.cmb_cad.addItem("中望CAD", "zwcad")
        self.cmb_cad.addItem("FreeCAD", "freecad")
        self.cmb_cad.setToolTip("切换当前操作的 CAD 后端")
        row.addWidget(self.chip_mcp)
        row.addWidget(self.chip_cad)
        row.addWidget(self.chip_llm)
        row.addWidget(self.cmb_cad)
        row.addStretch(1)

        self.btn_refresh_tools = QPushButton("刷新工具")
        self.btn_refresh_tools.setIcon(_std_icon(self, "SP_BrowserReload"))
        self.btn_check_health = QPushButton("检查状态")
        self.btn_check_health.setIcon(_std_icon(self, "SP_DialogApplyButton"))
        self.btn_settings = QPushButton("设置")
        self.btn_settings.setIcon(_std_icon(self, "SP_FileDialogDetailedView"))
        row.addWidget(self.btn_refresh_tools)
        row.addWidget(self.btn_check_health)
        row.addWidget(self.btn_settings)
        return bar

    def _build_composer(self) -> QWidget:
        """执行_composer相关逻辑。"""
        
        box = QFrame()
        box.setObjectName("Composer")
        root = QVBoxLayout(box)
        root.setContentsMargins(10, 8, 10, 8)
        root.setSpacing(6)

        self.attach_host = QWidget()
        self.attach_layout = QHBoxLayout(self.attach_host)
        self.attach_layout.setContentsMargins(0, 0, 0, 0)
        self.attach_layout.setSpacing(0)
        self.attach_host.setVisible(False)
        root.addWidget(self.attach_host)

        self.input_edit = ChatInput()
        self.input_edit.setObjectName("ChatInput")
        self.input_edit.setFixedHeight(76)
        self.input_edit.setPlaceholderText("描述你要画的图纸内容；Enter 发送，Shift+Enter 换行，可直接 Ctrl+V 粘贴截图")
        self.input_edit.installEventFilter(self)
        root.addWidget(self.input_edit)

        row = QHBoxLayout()
        row.setSpacing(8)
        self.lbl_hint = QLabel("Enter 发送 · Shift+Enter 换行 · 打 @ 或点「@ 技能」挂技能包")
        self.lbl_hint.setObjectName("ComposerHint")
        # 下拉只做「自动 / 不使用技能」这一个开关；点名某个技能包只有 @ 一条路，两处入口不抢同一件事
        self.cmb_skill = QComboBox()
        self.cmb_skill.setObjectName("CmbSkill")
        self.cmb_skill.addItem("技能：自动")
        self.cmb_skill.addItem("不使用技能")
        self.cmb_skill.setToolTip("「技能：自动」按你这句话的关键词匹配技能包，命中后走规划/执行/复核三阶段并把工具收窄；「不使用技能」本轮谁都不匹配。要用指定的技能包请打 @ 或点「@ 技能」")
        # 父级必须是 central widget 而不是 QMainWindow：QMainWindow 的布局不接管任意子控件，
        self.skill_picker = SkillPickerPopup(self.centralWidget())
        self.skill_picker.setObjectName("SkillPicker")
        self.skill_picker.accepted.connect(self._accept_skill_pick)
        self.skill_picker.dismissed.connect(lambda: self.skill_picker.hide())
        self.btn_image = QPushButton("添加图片")
        # @ 点名的常驻入口：不靠用户自己想到打 @，点了就把全部可用技能摊出来
        self.btn_pick_skill = QPushButton("@ 技能")
        self.btn_pick_skill.setObjectName("BtnPickSkill")
        self.btn_pick_skill.setToolTip("从技能包里选一个挂到这一轮：候选按 @技能名 写进话术，输入区会标出「本轮技能」；停用的包不在候选里")
        self.btn_pick_skill.clicked.connect(self._on_pick_skill_clicked)
        self.btn_image.setIcon(_std_icon(self, "SP_FileIcon"))
        self.btn_stop = QPushButton("停止")
        self.btn_stop.setObjectName("BtnStop")
        self.btn_stop.setIcon(_std_icon(self, "SP_BrowserStop"))
        self.btn_stop.setToolTip("中断本轮：不再请求模型，也不再执行剩余工具")
        self.btn_stop.setEnabled(False)
        self.btn_send = QPushButton("发送")
        self.btn_send.setObjectName("BtnSend")
        self.btn_send.setIcon(_std_icon(self, "SP_ArrowForward"))
        row.addWidget(self.lbl_hint)
        row.addWidget(self.cmb_skill)
        row.addStretch(1)
        row.addWidget(self.btn_image)
        row.addWidget(self.btn_stop)
        row.addWidget(self.btn_send)
        root.addLayout(row)
        # 光标移动也要重算：只在 textChanged 上刷新的话，把光标移回 @ 中间时候选不会出来
        self.input_edit.textChanged.connect(self._refresh_skill_entry)
        self.input_edit.cursorPositionChanged.connect(self._refresh_skill_entry)
        return box

    def _build_right_panel(self) -> QWidget:
        """执行_panel相关逻辑。"""
        
        panel = QWidget()
        panel.setObjectName("RightPanel")
        lay = QVBoxLayout(panel)
        lay.setContentsMargins(10, 10, 10, 10)
        lay.setSpacing(8)

        self.right_tabs = QTabWidget()
        self.right_tabs.setObjectName("RightTabs")
        lay.addWidget(self.right_tabs, 1)

        # 状态
        self.health_host = QWidget()
        hl = QVBoxLayout(self.health_host)
        hl.setContentsMargins(4, 6, 4, 4)
        hl.setSpacing(8)
        self.health_cards = QVBoxLayout()
        self.health_cards.setSpacing(8)
        self.lbl_health_checked = QLabel("尚未检查")
        self.lbl_health_checked.setObjectName("HealthCheckedAt")
        self.lbl_health_issues = QLabel("")
        self.lbl_health_issues.setObjectName("HealthIssues")
        self.lbl_health_issues.setWordWrap(True)
        hl.addLayout(self.health_cards)
        hl.addWidget(self.lbl_health_checked)
        hl.addWidget(self.lbl_health_issues)
        hl.addStretch(1)
        self.right_tabs.addTab(self.health_host, "状态")

        # 工具
        tools_host = QWidget()
        tl = QVBoxLayout(tools_host)
        tl.setContentsMargins(4, 6, 4, 4)
        tl.setSpacing(6)
        self.edit_tool_search = QLineEdit()
        self.edit_tool_search.setPlaceholderText("搜索工具名或参数")
        self.edit_tool_search.setClearButtonEnabled(True)
        self.lbl_tools_count = QLabel("工具 0 个")
        self.lbl_tools_count.setObjectName("PanelMeta")
        self.tools_tree = QTreeWidget()
        self.tools_tree.setObjectName("ToolsTree")
        # 「类型」列每一行都是 tool，纯占地方还把名字挤成 cad.add_…，去掉
        self.tools_tree.setHeaderLabels(["名称 / 参数", "必填"])
        self.tools_tree.setRootIsDecorated(True)
        self.tools_tree.header().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.tools_tree.header().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        tl.addWidget(self.edit_tool_search)
        tl.addWidget(self.lbl_tools_count)
        tl.addWidget(self.tools_tree, 1)
        self.right_tabs.addTab(tools_host, "工具")

        # 技能
        self.skills_panel = QWidget()
        sl = QVBoxLayout(self.skills_panel)
        sl.setContentsMargins(4, 6, 4, 4)
        sl.setSpacing(6)
        self.skills_list = QListWidget()
        self.skills_list.setObjectName("SkillsList")
        self.lbl_skill_compute = QLabel("")
        self.lbl_skill_compute.setObjectName("SkillComputeState")
        self.lbl_skill_compute.setWordWrap(True)
        self.lbl_skill_compute.setMinimumWidth(0)
        self.lbl_skill_compute.setVisible(False)
        self.skills_steps = QTreeWidget()
        self.skills_steps.setObjectName("SkillsSteps")
        self.skills_steps.setHeaderLabels(["步骤", "工具 / 计算", "失败时"])
        self.skills_steps.setColumnWidth(0, 150)
        # 参数表单：按技能包 inputs_schema 生成，用户不该为了跑一条工作流去手写 JSON
        self.workflow_form_host = QWidget()
        self.workflow_form_host.setObjectName("WorkflowForm")
        wf_col = QVBoxLayout(self.workflow_form_host)
        wf_col.setContentsMargins(0, 0, 0, 0)
        wf_col.setSpacing(4)
        self.lbl_workflow_inputs = QLabel("（这个包没有需要填的参数）")
        self.lbl_workflow_inputs.setObjectName("WorkflowFormTitle")
        wf_col.addWidget(self.lbl_workflow_inputs)
        self.workflow_form_scroll = QScrollArea()
        self.workflow_form_scroll.setObjectName("WorkflowFormScroll")
        self.workflow_form_scroll.setWidgetResizable(True)
        self.workflow_form_scroll.setMaximumHeight(168)
        self.workflow_form = QWidget()
        self.workflow_form_layout = QFormLayout(self.workflow_form)
        self.workflow_form_layout.setContentsMargins(2, 2, 6, 2)
        self.workflow_form_layout.setSpacing(5)
        self.workflow_form_scroll.setWidget(self.workflow_form)
        wf_col.addWidget(self.workflow_form_scroll)
        self._wf_fields: dict[str, tuple[Any, Any]] = {}

        adv_row = QHBoxLayout()
        adv_row.setSpacing(8)
        self.btn_workflow_advanced = QToolButton()
        self.btn_workflow_advanced.setObjectName("BtnWorkflowAdvanced")
        self.btn_workflow_advanced.setText("高级：直接改 JSON")
        self.btn_workflow_advanced.setCheckable(True)
        self.btn_workflow_advanced.setToolTip("参数是数组/嵌套对象、或表单没覆盖到时，直接编辑 JSON")
        self.workflow_input = QPlainTextEdit()
        self.workflow_input.setObjectName("WorkflowInput")
        self.workflow_input.setPlaceholderText("工作流 inputs，JSON 对象，可为空 {}")
        self.workflow_input.setMaximumHeight(96)
        self.workflow_input.setVisible(False)
        adv_row.addWidget(self.btn_workflow_advanced)
        adv_row.addStretch(1)
        wf_col.addLayout(adv_row)
        wf_col.addWidget(self.workflow_input)
        btn_row = QHBoxLayout()
        btn_row.setSpacing(8)
        self.btn_refresh_skills = QPushButton("刷新技能")
        self.btn_refresh_skills.setIcon(_std_icon(self, "SP_BrowserReload"))
        self.btn_run_workflow = QPushButton("运行工作流")
        self.btn_run_workflow.setIcon(_std_icon(self, "SP_MediaPlay"))
        self.btn_import_skill = QPushButton("导入技能文件")
        self.btn_import_skill.setIcon(_std_icon(self, "SP_DialogOpenButton"))
        self.btn_import_skill.setToolTip("把本地 SKILL.md / .toml 技能包导入用户技能目录（服务端未开启导入时会被拒）")
        # 整包才配叫「包」：SKILL.md + workflow.json + 自带计算模块一起收，单文件那条路带不进工作流
        self.btn_import_package = QPushButton("导入技能包")
        self.btn_import_package.setIcon(_std_icon(self, "SP_DirIcon"))
        self.btn_import_package.setToolTip("选择一个技能包目录（根目录里要有 SKILL.md），整包导入；比单文件多了 workflow.json 与计算模块")
        # 计算信任档：以前只能靠环境变量 + 重启，桌面端上根本看不见当前是哪一档
        trust_row = QHBoxLayout()
        trust_row.setSpacing(6)
        self.chk_compute_trust = QCheckBox("允许上传包执行自带 Python")
        self.chk_compute_trust.setObjectName("ChkComputeTrust")
        self.chk_compute_trust.setToolTip(
            "勾上=允许 user_skills 里的技能包执行它自带的 .py（道路横断面的几何就靠这个）。"
            "这等于让上传的包在本机进程里跑任意 Python，只有你信任这些包时才开；"
            "对应服务端 CAD_SKILL_COMPUTE_USER_ENABLED，改完写进 skill_state.json，重启后仍然认。"
        )
        self.lbl_compute_trust = QLabel("计算档：未知")
        self.lbl_compute_trust.setObjectName("PanelMeta")
        trust_row.addWidget(self.chk_compute_trust)
        trust_row.addWidget(self.lbl_compute_trust)
        trust_row.addStretch(1)
        btn_row.addWidget(self.btn_refresh_skills)
        btn_row.addWidget(self.btn_import_skill)
        btn_row.addWidget(self.btn_import_package)
        # 管理动作只有一个按钮：文案跟着选中的包变（删除 / 停用 / 恢复），点了就是那件事
        manage_row = QHBoxLayout()
        manage_row.setSpacing(8)
        self.btn_skill_manage = QPushButton("停用此技能")
        self.btn_skill_manage.setIcon(_std_icon(self, "SP_TrashIcon"))
        self.btn_skill_manage.setVisible(False)
        self.btn_skill_manage.setToolTip("导入的包直接从磁盘上移除；内置的包属于版本树，只停用、文件保留，随时可恢复")
        manage_row.addWidget(self.btn_skill_manage)
        manage_row.addWidget(self.btn_run_workflow)
        manage_row.addStretch(1)
        sl.addLayout(trust_row)
        sl.addWidget(self.skills_list, 2)
        sl.addWidget(self.lbl_skill_compute, 0)
        sl.addWidget(self.skills_steps, 2)
        sl.addWidget(self.workflow_form_host, 2)
        sl.addLayout(btn_row)
        sl.addLayout(manage_row)
        self.right_tabs.addTab(self.skills_panel, "技能")

        # 日志
        log_host = QWidget()
        ll = QVBoxLayout(log_host)
        ll.setContentsMargins(4, 6, 4, 4)
        ll.setSpacing(6)
        lrow = QHBoxLayout()
        self.cmb_log_level = QComboBox()
        self.cmb_log_level.addItems(["全部", "工具", "错误"])
        self.btn_log_clear = QPushButton("清空")
        self.btn_log_save = QPushButton("导出")
        lrow.addWidget(QLabel("筛选"))
        lrow.addWidget(self.cmb_log_level)
        lrow.addStretch(1)
        lrow.addWidget(self.btn_log_clear)
        lrow.addWidget(self.btn_log_save)
        self.log_view = QTextEdit()
        self.log_view.setObjectName("LogView")
        self.log_view.setReadOnly(True)
        self.log_view.setLineWrapMode(QTextEdit.LineWrapMode.NoWrap)
        ll.addLayout(lrow)
        ll.addWidget(self.log_view, 1)
        self.right_tabs.addTab(log_host, "日志")

        self._raw_logs: list[str] = []
        panel.setMinimumWidth(self._right_min_width)
        return panel

    def _wire(self) -> None:
        """执行_wire相关逻辑。"""
        
        self.btn_send.clicked.connect(self._on_send_clicked)
        self.btn_stop.clicked.connect(self.stop_requested.emit)
        self.btn_image.clicked.connect(self._on_pick_image)
        self.input_edit.images_pasted.connect(self.add_images)
        self.btn_refresh_tools.clicked.connect(self.refresh_tools_requested.emit)
        self.btn_check_health.clicked.connect(self.check_health_requested.emit)
        self.btn_settings.clicked.connect(self.open_settings_requested.emit)
        self.cmb_cad.currentIndexChanged.connect(self._on_cad_profile_changed)
        self.btn_refresh_skills.clicked.connect(self.refresh_skills_requested.emit)
        self.btn_import_skill.clicked.connect(self.import_skill_requested.emit)
        self.btn_import_package.clicked.connect(self.import_package_requested.emit)
        self.btn_skill_manage.clicked.connect(self._on_skill_manage_clicked)
        self.chk_compute_trust.toggled.connect(self._on_compute_trust_toggled)
        self.cmb_skill.currentIndexChanged.connect(self._on_skill_choice_changed)
        self.btn_run_workflow.clicked.connect(self._on_run_workflow_clicked)
        self.btn_workflow_advanced.toggled.connect(self._on_workflow_advanced_toggled)
        self.skills_list.currentItemChanged.connect(self._on_skill_selected)
        self.act_toggle_right.toggled.connect(self._on_toggle_right_panel)
        self.act_toggle_rail.toggled.connect(self._on_toggle_rail)
        self.act_new_session.triggered.connect(self.session_new_requested.emit)
        self.act_clear_chat.triggered.connect(self.clear_chat_requested.emit)
        self.act_close.triggered.connect(self.close)
        self.rail.new_requested.connect(self.session_new_requested.emit)
        self.rail.activated.connect(self.session_activated.emit)
        self.rail.renamed.connect(self.session_renamed.emit)
        self.rail.deleted.connect(self.session_deleted_requested.emit)
        self.rail.delete_all_requested.connect(self.session_delete_all_requested.emit)
        self.act_delete_all_sessions.triggered.connect(self.session_delete_all_requested.emit)
        self.edit_tool_search.textChanged.connect(self._filter_tools)
        self.cmb_log_level.currentIndexChanged.connect(self._render_logs)
        self.btn_log_clear.clicked.connect(self.clear_logs)
        self.btn_log_save.clicked.connect(self._save_logs)

    # ---------- 会话栏 ----------

    def set_sessions(self, rows: list[dict[str, Any]], current_id: str) -> None:
        """执行_set_sessions相关逻辑。"""
        
        self.rail.set_sessions(rows, current_id)

    # ---------- 附件 ----------

    def _is_image_path(self, p: str) -> bool:
        """执行_is_image_path相关逻辑。"""
        
        return Path(str(p)).suffix.lower() in (".png", ".jpg", ".jpeg", ".webp", ".gif")

    def add_images(self, paths: list[str]) -> None:
        """添加add_images相关逻辑。"""
        
        added = False
        for p in paths:
            if not isinstance(p, str) or not p or p in self._pending_images:
                continue
            if not self._is_image_path(p):
                continue
            self._pending_images.append(p)
            added = True
        if added:
            self._sync_attachments_ui()

    def take_pending_images(self) -> list[str]:
        """执行take_pending_images相关逻辑。"""
        
        imgs = list(self._pending_images)
        self._pending_images.clear()
        self._sync_attachments_ui()
        return imgs

    def _sync_attachments_ui(self) -> None:
        """执行_sync_attachments_ui相关逻辑。"""
        
        while self.attach_layout.count():
            it = self.attach_layout.takeAt(0)
            w = it.widget()
            if w is not None:
                w.deleteLater()
        if not self._pending_images:
            self.attach_host.setVisible(False)
            return
        strip = AttachmentStrip(self._pending_images, removable=True)
        strip.removed.connect(self._remove_image)
        self.attach_layout.addWidget(strip)
        self.attach_host.setVisible(True)

    def _remove_image(self, p: str) -> None:
        """执行_remove_image相关逻辑。"""
        
        if p in self._pending_images:
            self._pending_images.remove(p)
        self._sync_attachments_ui()

    def _on_pick_image(self) -> None:
        """执行_on_pick_image相关逻辑。"""
        
        if self._busy:
            return
        p, _ = QFileDialog.getOpenFileName(self, "选择图片", "", "Images (*.png *.jpg *.jpeg *.webp *.gif)")
        if p:
            self.add_images([p])

    # ---------- 发送 / 输入 ----------

    def _on_send_clicked(self) -> None:
        """执行_on_send_clicked相关逻辑。"""
        
        if self._busy:
            self.set_hint("正在执行上一条，可点「停止」中断")
            return
        text = self.input_edit.toPlainText().strip()
        if not text and not self._pending_images:
            self.set_hint("输入内容或粘贴图片后才能发送")
            return
        # 不在这里清空：App 可能因为「未加载到工具」拒绝，那样长提示词就被吞了
        self.send_requested.emit(text)

    def clear_input(self) -> None:
        """由 App 在确认收下这条消息后调用。"""
        
        self.input_edit.clear()
        self.input_edit.setFocus()
        # 话术已经发出去了：@ 弹层与输入框里的技能高亮都跟着收掉，别留着让人以为还在选
        self.skill_picker.hide_list()
        self._apply_input_skill_mark("")
        self.set_hint("Enter 发送 · Shift+Enter 换行 · 打 @ 或点「@ 技能」挂技能包")

    def set_hint(self, text: str) -> None:
        """执行_set_hint相关逻辑。"""
        
        self.lbl_hint.setText(text)

    def eventFilter(self, obj, event) -> bool:
        """执行eventFilter相关逻辑。"""
        
        if obj is self.input_edit and event.type() == QEvent.Type.KeyPress:
            key = event.key()
            mods = event.modifiers()
            if self.skill_picker.is_open():
                # 弹层开着时按键先归它：上下选、回车/Tab 收下、Esc 只关弹层。
                # 尤其 Esc：原来它是「忙时停止 / 空闲时全选」，弹层正挡在中间时两条都不该发生。
                if key == Qt.Key.Key_Up:
                    self.skill_picker.move_selection(-1)
                    return True
                if key == Qt.Key.Key_Down:
                    self.skill_picker.move_selection(1)
                    return True
                if key in (Qt.Key.Key_Tab, Qt.Key.Key_Backtab, Qt.Key.Key_Return, Qt.Key.Key_Enter):
                    self.skill_picker.accept_current()
                    return True
                if key == Qt.Key.Key_Escape:
                    self.skill_picker.hide_list()
                    return True
            if key == Qt.Key.Key_Escape:
                if self._busy:
                    self.stop_requested.emit()
                    return True
                # 全选而不是清空：接着打字即替换，Ctrl+Z 也还在
                cursor = self.input_edit.textCursor()
                cursor.select(cursor.SelectionType.Document)
                self.input_edit.setTextCursor(cursor)
                return True
            if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                if mods & Qt.KeyboardModifier.ShiftModifier:
                    return False
                self._on_send_clicked()
                return True
        return super().eventFilter(obj, event)

    # ---------- 对话流 ----------

    def begin_turn(self, model_label: str) -> TurnWidget:
        """执行_begin_turn相关逻辑。"""
        
        self._turn = TurnWidget(model_label=model_label, ts=QDateTime.currentDateTime())
        self.chat.add(self._turn)
        return self._turn

    def add_user_message(self, text: str, images: list[str] | None = None) -> None:
        """执行_add_user_message相关逻辑。"""
        
        bubble = UserBubble(text, QDateTime.currentDateTime(), images or [])
        bubble.setMaximumWidth(self.chat._item_width())
        self.chat.add(bubble)

    def add_note(self, text: str) -> None:
        """历史里的工具轨迹等不属于任何一轮的消息。"""
        
        note = QLabel(text)
        note.setObjectName("ChatNote")
        note.setWordWrap(True)
        note.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.chat.add(note)

    def apply_delta(self, text: str) -> None:
        """执行_apply_delta相关逻辑。"""
        
        if self._turn is not None:
            self._turn.append_delta(text)

    def apply_event(self, ev: dict[str, Any]) -> None:
        """把运行时事件落到当前这一轮的步骤卡上；一轮里没别的地方可去。"""
        
        kind = str(ev.get("kind") or "")
        turn = self._turn
        if turn is None and kind not in ("thinking", "tool_call"):
            return
        if kind == "thinking" and turn is not None:
            turn.set_state("thinking")
            return
        if turn is None:
            return
        name = str(ev.get("name") or "")
        payload = ev.get("payload") if isinstance(ev.get("payload"), dict) else {}
        if kind == "tool_call":
            cid = str(payload.get("call_id") or f"call_{name}_{turn.step_count()}")
            row = turn.step_for_call(cid, name, payload.get("args") or {}, agent=str(payload.get("agent") or ""))
            row.set_running()
            turn.set_state("running")
        elif kind == "plan":
            items = payload.get("items") if isinstance(payload.get("items"), list) else []
            labels = "、".join(f"{str((it or {}).get('label') or '')}×{str((it or {}).get('min') or 1)}" for it in items[:8])
            head = f"规划：判定清单 {len(items)} 项（{labels}）" if labels else f"规划：判定清单 {len(items)} 项"
            adv = payload.get("advisory") if isinstance(payload.get("advisory"), list) else []
            if payload.get("advisory_only") and adv:
                head += f"；规划器另建议 {len(adv)} 项，不参与判定"
            turn.phase_header(head)
        elif kind == "skill":
            turn.set_skill_badge(_skill_badge_text(payload))
        elif kind == "tool_result":
            cid = str(payload.get("call_id") or "")
            row = turn._steps.get(cid) or turn.open_step_by_name(name)
            if row is not None:
                row.set_result(payload.get("result"), payload.get("elapsed_ms"),
                               headline_only=str(name or "") in self._inert_tools)
            turn.set_state("answering")
        elif kind == "tool_skipped":
            row = turn._steps.get(str(payload.get("call_id") or ""))
            if row is not None:
                row.set_denied()
        elif kind == "tool_parse_failed":
            turn.set_state("failed", note=f"模型给出的工具参数无法解析：{payload.get('names')}")
        elif kind == "turn_stopped":
            turn.set_state("stopped")

    def open_confirm(self, *, tool: str, message: str, token: str, timeout_seconds: int) -> None:
        """执行_open_confirm相关逻辑。"""
        
        turn = self._turn
        if turn is None:
            turn = self.begin_turn(self.cfg_model_label)
        row = turn.open_step_by_name(tool)
        if row is None:
            row = turn.step_for_call(f"confirm_{token}", tool, {})
        row.attach_confirm(message=message, token=token, timeout_seconds=timeout_seconds)
        if row.confirm is not None:
            row.confirm.answered.connect(lambda ok, tk=token: self._on_confirm_answered(tk, ok))
        self._pending_confirm_token = token
        turn.set_state("running", note="这一步在等你授权，剩余时间显示在卡片上")

    def _on_confirm_answered(self, token: str, ok: bool) -> None:
        """执行_on_confirm_answered相关逻辑。"""
        
        self._pending_confirm_token = ""
        if self._turn is not None:
            self._turn.clear_note()
        self.confirm_answered.emit(token, ok)

    def close_confirm(self, *, timeout: bool, tool: str = "") -> None:
        """worker 侧超时或已被别处答复时，卡片必须跟着改状态，不能停在「等待你确认」。"""
        
        turn = self._turn
        if turn is None:
            return
        row = turn.open_step_by_name(tool) if tool else None
        if row is not None and row.confirm is not None:
            if timeout:
                row.set_timeout()
                row.confirm.mark_timeout()
                turn.clear_note()

    def end_turn(self, *, text: str | None, state: str, note: str = "", timed: bool = True) -> None:
        """执行_end_turn相关逻辑。"""
        
        if self._turn is not None:
            self._turn.finish(text=text, state=state, note=note, timed=timed)
        self._turn = None

    def current_turn_active(self) -> bool:
        """执行_turn_active相关逻辑。"""
        
        return self._turn is not None

    # ---------- 右面板 ----------

    def set_health(self, r: dict[str, Any]) -> None:
        """执行_set_health相关逻辑。"""
        
        mcp = r.get("mcp") if isinstance(r.get("mcp"), dict) else {}
        cad = r.get("cad") if isinstance(r.get("cad"), dict) else {}
        llm = r.get("llm") if isinstance(r.get("llm"), dict) else {}
        while self.health_cards.count():
            it = self.health_cards.takeAt(0)
            w = it.widget()
            if w is not None:
                w.deleteLater()
        self.chip_mcp.set_state(mcp.get("ok"), str(mcp.get("endpoint") or ""))
        self.chip_cad.set_state(cad.get("ok"), f"via {cad.get('tool') or 'cad.ping'}")
        self.chip_llm.set_state(llm.get("ok"), f"{llm.get('base_url') or ''} / {llm.get('model') or ''}")
        loaded = int(getattr(self, "_loaded_tool_count", 0) or 0)
        probed = mcp.get("tools_count")
        for label, obj, extra in (
            ("MCP 服务", mcp, f"检查到 {probed if isinstance(probed, int) else '?'} 个 · 会话已加载 {loaded} 个 · 模式 {mcp.get('bridge_mode') or '未知'}"),
            ("CAD 插件", cad, f"经 {cad.get('tool') or 'cad.ping'} 探活"),
            ("大模型", llm, f"{llm.get('model') or ''} · 可见模型 {llm.get('models_count') if isinstance(llm.get('models_count'), int) else '?'} 个"),
        ):
            self.health_cards.addWidget(self._health_card(label, obj.get("ok"), extra))
        issues = r.get("issues") if isinstance(r.get("issues"), list) else []
        issues = list(issues)
        if isinstance(probed, int) and probed > 0 and loaded == 0:
            # 旁路数得到工具不等于聊天能发出去：这条不一致必须显式挂在"问题"里，
            # 否则用户只看到"正常"，却不知道为什么输入框发不动
            issues.append(f"工具没加载到会话里（检查到 {probed} 个，会话 0 个），聊天发不出去：点「刷新工具」")
        self.lbl_health_issues.setText("问题：" + ("\n".join(f"· {i}" for i in issues) if issues else "无"))
        self._set_issues_severity(bool(issues))
        self.lbl_health_checked.setText("检查时间：" + QDateTime.currentDateTime().toString("HH:mm:ss"))

    def _set_issues_severity(self, bad: bool) -> None:
        """「问题：无」不该用告警红，否则每次检查都像出事了。"""
        
        self.lbl_health_issues.setProperty("severity", "bad" if bad else "ok")
        self.lbl_health_issues.style().unpolish(self.lbl_health_issues)
        self.lbl_health_issues.style().polish(self.lbl_health_issues)

    def _health_card(self, label: str, ok: Any, extra: str) -> QWidget:
        """执行_card相关逻辑。"""
        
        card = QFrame()
        card.setObjectName("HealthCard")
        row = QHBoxLayout(card)
        row.setContentsMargins(10, 8, 10, 8)
        row.setSpacing(8)
        dot = QLabel("●" if ok is True else ("●" if ok is False else "○"))
        dot.setObjectName(f"Dot_{'ok' if ok is True else ('fail' if ok is False else 'na')}")
        text = QVBoxLayout()
        text.setSpacing(2)
        t1 = QLabel(label)
        t1.setObjectName("HealthCardTitle")
        t2 = QLabel(extra)
        t2.setObjectName("HealthCardMeta")
        t2.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        text.addWidget(t1)
        text.addWidget(t2)
        state = QLabel(_OK_TEXT.get(ok, "未检查"))
        state.setObjectName(f"State_{'ok' if ok is True else ('fail' if ok is False else 'na')}")
        row.addWidget(dot)
        row.addLayout(text, 1)
        row.addWidget(state)
        return card

    def set_health_text(self, text: str) -> None:
        """执行文字相关逻辑。"""
        
        self.lbl_health_issues.setText(text)
        self._set_issues_severity(True)
        self.lbl_health_checked.setText("本次检查未完成，以下为最近一次已知状态之前的结果")
        # 检查器自己抛错时没人知道哪个服务坏了，一律回到「未检查」而不是保留上次的绿
        for chip in (self.chip_mcp, self.chip_cad, self.chip_llm):
            chip.set_state(None, "")

    def set_inert_tools(self, names: set[str]) -> None:
        """App 每次装配工具表后推进来：判据只有服务端那一份 annotations，界面不另数一遍。"""

        self._inert_tools = set(names or ())

    def set_tools(self, tools: list[dict[str, Any]], confirm_tools: frozenset[str]) -> None:
        """执行_set_tools相关逻辑。标签只认传入的确认名单，不许另拿 annotations 判一遍。"""
        
        self.tools_tree.clear()
        for tdef in tools:
            name = str(tdef.get("name") or "")
            schema = tdef.get("inputSchema") if isinstance(tdef.get("inputSchema"), dict) else {}
            required = schema.get("required") if isinstance(schema.get("required"), list) else []
            risky = "（需确认）" if name in confirm_tools else ""
            root = QTreeWidgetItem([f"{name}{risky}", ", ".join([str(x) for x in required])])
            root.setData(0, Qt.ItemDataRole.UserRole, name)
            props = schema.get("properties") if isinstance(schema.get("properties"), dict) else {}
            for k, v in props.items():
                if not isinstance(v, dict):
                    continue
                typ = str(v.get("type") or "")
                desc = str(v.get("description") or "")
                child = QTreeWidgetItem([f"{k}    {typ}".strip(), ""])
                if desc:
                    child.setToolTip(0, desc)
                root.addChild(child)
            self.tools_tree.addTopLevelItem(root)
            root.setExpanded(False)
        self.lbl_tools_count.setText(f"工具 {len(tools)} 个")
        # 状态卡的数字是"检查旁路"自己数的，和这份"会话真拿来发送的"是两条路。
        # 两者不一致时必须说出来：曾经右侧写着「正常 · 工具 33 个」而输入框钉着「未加载到工具」。
        self._loaded_tool_count = len(tools)
        self._filter_tools(self.edit_tool_search.text())

    def _filter_tools(self, text: str) -> None:
        """执行_filter_tools相关逻辑。"""
        
        needle = str(text or "").strip().lower()
        for i in range(self.tools_tree.topLevelItemCount()):
            top = self.tools_tree.topLevelItem(i)
            hit = (not needle) or needle in str(top.text(0)).lower()
            if not hit:
                for j in range(top.childCount()):
                    if needle in str(top.child(j).text(0)).lower():
                        hit = True
                        break
            top.setHidden(not hit)

    def skill_choice(self) -> str:
        """输入区技能下拉的当前选择："" = 自动匹配，"__none__" = 不使用技能。

        下拉只有这两项——点名具体技能包是 @ 的活，不在这个开关里重复一份。
        """

        return "" if self.cmb_skill.currentIndex() <= 0 else "__none__"

    def _on_skill_choice_changed(self, _idx: int) -> None:
        """执行_skill_choice_changed相关逻辑。"""

        self.skill_choice_changed.emit(self.skill_choice())

    # ---------- 输入区的 @技能 选择 ----------

    def _picker_pool(self) -> list[Any]:
        return list(getattr(self, "_picker_items", []) or [])

    def _refresh_skill_entry(self) -> None:
        """随打字更新两件事：@ 候选弹层，以及「本轮技能」标记。

        候选只从 set_skills 缓存的那份列表来，绝不在这条路径上发 HTTP：
        下拉候选是每个按键都触发的，联网会把输入卡住（门 B2 锁的就是 GUI 线程上的请求）。
        """

        text = self.input_edit.toPlainText()
        pos = self.input_edit.textCursor().position()
        active, query = mention_query(text, pos)
        if not active:
            self.skill_picker.hide_list()
            self._apply_input_skill_mark(text)
            return
        items = filter_items(self._picker_pool(), query)
        # 已经写全的点名不再弹候选：刚用弹层选完、或用户自己把整个技能名打完时，
        # 光标就停在名字末尾，不判这一条候选会立刻又糊回来
        q = str(query or "").strip().lower()
        complete = bool(q) and any(q == i.display_name.lower() or q == i.skill_id.lower() for i in self._picker_pool())
        if not items or complete:
            # 一个都不匹配时不把空框糊在输入框上：让用户继续打字，标记会说清这条 @ 还不认识
            self.skill_picker.hide_list()
            self._apply_input_skill_mark(text)
            return
        self.skill_picker.replace_items(items)
        # 锚在输入框上沿，不是光标：光标在第一行时按光标算会把候选层甩到窗口中间压住回答
        self.skill_picker.place_near(self.input_edit.mapToGlobal(QPoint(0, 0)))
        self.skill_picker.open_list()
        self._apply_input_skill_mark(text)

    def _apply_input_skill_mark(self, text: str) -> None:
        """把「这一轮挂的是哪个技能」直接画在输入框里：高亮那段 @技能名，输入框跟着描边。

        原来那是输入区下方的一条 QLabel：文字一长就把中间面板的最小宽度顶上去，
        画进输入框的富文本选区不占布局，宽度影响为零。
        三种实话各用各的颜色：命中=蓝底、点名的包已停用/不认识=橙底，全文案放 tooltip。
        """

        from PySide6.QtGui import QColor, QTextCharFormat, QTextCursor
        from PySide6.QtWidgets import QTextEdit

        from cad_chat_desktop.skills_runtime import mention_ranges

        ranges = mention_ranges(text, list(getattr(self, "_skills_raw", {}).values()))
        picks: list[Any] = []
        state = ""
        tips: list[str] = []
        for r in ranges:
            kind = str(r.get("kind") or "")
            fmt = QTextCharFormat()
            if kind == "ok":
                fmt.setBackground(QColor("#e8f1ff"))
                fmt.setForeground(QColor("#175cd3"))
                state = "ok"
                item = next((i for i in self._picker_pool() if i.skill_id == str(r.get("skill_id") or "")), None)
                tips.append(chip_text(item) if item is not None else "本轮技能：" + str(r.get("token")))
            else:
                fmt.setBackground(QColor("#fef0c7"))
                fmt.setForeground(QColor("#b54708"))
                state = state or "warn"
                tips.append(warning_chip(kind, "@" + str(r.get("token") or "")))
            cur = QTextCursor(self.input_edit.document())
            cur.setPosition(int(r.get("start") or 0))
            cur.setPosition(int(r.get("end") or 0), QTextCursor.MoveMode.KeepAnchor)
            sel = QTextEdit.ExtraSelection()
            sel.cursor = cur
            sel.format = fmt
            picks.append(sel)
        self.input_edit.setExtraSelections(picks)
        self.input_edit.setToolTip("；".join(tips[:3]))
        if str(self.input_edit.property("skillState") or "") != state:
            self.input_edit.setProperty("skillState", state)
            style = self.input_edit.style()
            if style is not None:
                style.unpolish(self.input_edit)
                style.polish(self.input_edit)

    def _on_pick_skill_clicked(self) -> None:
        """常驻入口：把全部可用技能摊出来选，不要求用户知道要打 @。

        光标处没有正在输入的 @ 时，选完就按 `insert_mention` 的补写分支插到光标位置。
        """

        pool = self._picker_pool()
        if not pool:
            self.set_hint("还没拿到技能包：先点顶栏「刷新工具」，确认 MCP 服务在跑")
            return
        self.skill_picker.replace_items(pool)
        if not self.skill_picker.is_open():
            self.skill_picker.place_near(self.input_edit.mapToGlobal(QPoint(0, 0)))
            self.skill_picker.open_list()
        self.input_edit.setFocus()

    def _accept_skill_pick(self, skill_id: str) -> None:
        """选中候选：把光标处正在输入的 @query 换成 @技能名，标记与话术一起更新。"""

        item = next((i for i in self._picker_pool() if i.skill_id == str(skill_id)), None)
        if item is None:
            self.skill_picker.hide_list()
            return
        text = self.input_edit.toPlainText()
        pos = self.input_edit.textCursor().position()
        new_text, new_pos = insert_mention(text, pos, item)
        self.input_edit.setPlainText(new_text)
        cursor = self.input_edit.textCursor()
        cursor.setPosition(min(new_pos, len(new_text)))
        self.input_edit.setTextCursor(cursor)
        self.skill_picker.hide_list()
        self.input_edit.setFocus()
        # 直接按选完的结果刷标记：这时候光标正停在写全的技能名末尾，重算会把候选再糊回来
        self._apply_input_skill_mark(new_text)

    def set_skills(self, skills: list[dict[str, Any]]) -> None:
        """执行_set_skills相关逻辑。"""

        self.skills_list.clear()
        self._skills_raw: dict[str, dict[str, Any]] = {}
        for s in skills:
            if not isinstance(s, dict):
                continue
            sid = str(s.get("id") or s.get("skill_id") or "").strip()
            name = str(s.get("name") or sid).strip() or sid
            if not sid:
                continue
            self._skills_raw[sid] = s
            desc = str(s.get("description") or "").strip()
            disabled = s.get("enabled") is False
            item = QListWidgetItem(name if name != sid else sid)
            item.setData(Qt.ItemDataRole.UserRole, sid)
            if str(s.get("origin") or "") == "user":
                # 导入的技能要看得出来：它的正文会被注入模型提示词，不是内置约定
                item.setText(f"{item.text()}（导入）")
            # 带不带可运行的 py、当前跑不跑：一眼可见，且与「不带 py」区分开
            module = str(s.get("compute_module") or "").strip()
            badge = compute_badge(bool(s.get("has_compute")), bool(s.get("compute_declared")) or bool(module), module)
            if badge:
                item.setText(f"{item.text()}  · {badge}")
            dot = _state_dot("#98a2b3" if disabled else ("#067647" if s.get("has_compute") else ("#b54708" if badge else "")))
            if dot is not None:
                item.setIcon(dot)
            if disabled:
                item.setText(f"{item.text()}（已停用）")
            tip = desc or sid
            if badge:
                state_line, _state = compute_state_line(s)
                tip = f"{tip}\n{state_line}"
            py_lines = python_tooltip_lines(s)
            if py_lines:
                # 函数表与入口参数只走 tooltip：这里加常驻控件会把中间面板顶宽
                tip = f"{tip}\n\n" + "\n".join(py_lines)
            item.setToolTip(tip)
            self.skills_list.addItem(item)
        # 下拉不参与点名技能包，所以列表变化不动它；@ 候选池只收可用的包，来源与骨架标记由 picker 统一算
        self._picker_items = picker_items(skills)
        self._refresh_skill_entry()
        if self.skills_list.count() > 0:
            self.skills_list.setCurrentRow(0)
        if not self.workflow_input.toPlainText().strip():
            self.workflow_input.setPlainText("{}")

    def _on_skill_selected(self, item: QListWidgetItem | None, _prev) -> None:
        """执行_on_skill_selected相关逻辑。"""
        
        self.skills_steps.clear()
        self.lbl_skill_compute.setVisible(False)
        self.btn_run_workflow.setVisible(False)
        self.btn_skill_manage.setVisible(False)
        self._skill_manage_action = ""
        self._clear_workflow_form()
        if item is None:
            return
        sid = str(item.data(Qt.ItemDataRole.UserRole) or "")
        self.skill_selected.emit(sid)
        raw = getattr(self, "_skills_raw", {}).get(sid) or {}
        self._apply_manage_button(raw, sid)
        line, state = compute_state_line(raw)
        if line:
            self.lbl_skill_compute.setText(line)
            self.lbl_skill_compute.setProperty("state", state)
            style = self.lbl_skill_compute.style()
            if style is not None:
                style.unpolish(self.lbl_skill_compute)
                style.polish(self.lbl_skill_compute)
            self.lbl_skill_compute.setVisible(True)
        steps = raw.get("workflow_steps") if isinstance(raw.get("workflow_steps"), list) else []
        if not steps:
            # 兼容旧服务端：没有 workflow_steps 时退回解析 definition
            wf = raw.get("workflow") if isinstance(raw.get("workflow"), dict) else {}
            definition = wf.get("definition")
            try:
                obj = json.loads(definition) if isinstance(definition, str) else (definition or {})
            except Exception:
                obj = {}
            steps = obj.get("steps") if isinstance(obj.get("steps"), list) else []
        from cad_chat_desktop.workflow_runner import step_label

        for i, step in enumerate(steps):
            if not isinstance(step, dict):
                continue
            QTreeWidgetItem(
                self.skills_steps,
                [str(step.get("name") or f"步骤 {i + 1}"), step_label(step), str(step.get("on_error") or "中止")],
            )
        self.skills_steps.expandAll()
        self._build_workflow_form(raw, steps)
        # 没有 workflow 的包点运行只会抛「workflow definition is empty」，按钮要消失而不是灰着留个坑。
        # 判据必须用 summary 里的字段：列表接口不带 workflow definition，只读它会把每个包都误判成没工作流
        # 停用的包同样要藏：服务端对它的 compute 与骨架一律 409，留着按钮就是给了一个点了必失败的动作
        self.btn_run_workflow.setVisible((bool(raw.get("has_workflow")) or bool(steps)) and raw.get("enabled") is not False)

    def _apply_manage_button(self, raw: dict[str, Any], sid: str) -> None:
        """管理按钮只有一个，文案跟着选中的包走：删除 / 停用 / 恢复三选一。

        内置包不许删文件（属于版本树，删了没法恢复），所以对它显示的是「停用」；
        这不是把同一个动作做成两套口径，而是磁盘上那份文件还在不在的区别。
        """

        if not sid or not raw:
            self.btn_skill_manage.setVisible(False)
            self._skill_manage_action = ""
            self._skill_manage_id = ""
            return
        enabled = raw.get("enabled") is not False
        if "deletable" in raw:
            deletable = bool(raw.get("deletable"))
        else:
            # 旧服务端没这个字段：来源是 user 就是用户根下的文件，才可以动
            deletable = str(raw.get("origin") or "") == "user"
        if not enabled:
            text, action = "恢复此技能", "enable"
        elif deletable:
            text, action = "删除此技能", "delete"
        else:
            text, action = "停用此技能", "disable"
        self.btn_skill_manage.setText(text)
        self.btn_skill_manage.setVisible(True)
        self._skill_manage_action = action
        self._skill_manage_id = sid

    def _on_compute_trust_toggled(self, enabled: bool) -> None:
        """执行_compute_trust_toggled相关逻辑。"""

        self.compute_trust_toggled.emit(bool(enabled))

    def set_compute_trust_state(self, *, enabled: bool, env_var_set: bool = False, note: str = "") -> None:
        """按服务端的回显摆开关，绝不用界面自己的猜测当状态。

        blockSignals 是必需的：程序性回填也会走 toggled，不挡住就等于用户没点却发了请求。
        """

        self.chk_compute_trust.blockSignals(True)
        self.chk_compute_trust.setChecked(bool(enabled))
        self.chk_compute_trust.blockSignals(False)
        label = "计算档：上传包可执行自带代码" if enabled else "计算档：上传包不执行代码（默认）"
        if env_var_set:
            label += "（环境变量已设，重启后以它为准）"
        if note:
            label += f"｜{note}"
        self.lbl_compute_trust.setText(label)

    def _on_skill_manage_clicked(self) -> None:
        """执行_skill_manage_clicked相关逻辑。"""

        sid = str(getattr(self, "_skill_manage_id", "") or "")
        action = str(getattr(self, "_skill_manage_action", "") or "")
        if not sid or not action:
            return
        self.skill_manage_requested.emit(action, sid)

    def _workflow_fields(self, raw: dict[str, Any], steps: list[Any]) -> list[Any]:
        """按 summary 造出参数清单：与 runner 用同一套规则，界面和模型看到的字段一致。"""

        from cad_chat_desktop.workflow_runner import WorkflowSpec, input_fields

        spec = WorkflowSpec(
            skill_id=str(raw.get("id") or ""),
            name=str(raw.get("name") or ""),
            description=str(raw.get("description") or ""),
            steps=[s for s in steps if isinstance(s, dict)],
            inputs_schema=raw.get("inputs_schema") if isinstance(raw.get("inputs_schema"), dict) else {},
        )
        return input_fields(spec)

    def _clear_workflow_form(self) -> None:
        """执行_clear_workflow_form相关逻辑。"""

        self._wf_fields = {}
        while self.workflow_form_layout.rowCount() > 0:
            self.workflow_form_layout.removeRow(0)
        self.lbl_workflow_inputs.setText("（这个包没有需要填的参数）")
        self.workflow_form_scroll.setVisible(False)

    def _build_workflow_form(self, raw: dict[str, Any], steps: list[Any]) -> None:
        """执行_build_workflow_form相关逻辑：给每个参数生成一行控件。"""

        self._clear_workflow_form()
        fields = self._workflow_fields(raw, steps)
        if not fields:
            return
        self.lbl_workflow_inputs.setText("运行参数（* 为必填）")
        self.workflow_form_scroll.setVisible(True)
        for f in fields:
            title = f"{f.label}{' *' if f.required else ''}"
            widget: Any
            if f.choices:
                widget = QComboBox()
                widget.addItem("（选一个）", None)
                for ch in f.choices:
                    widget.addItem(str(ch), ch)
                if f.default is not None:
                    idx = widget.findData(f.default)
                    if idx >= 0:
                        widget.setCurrentIndex(idx)
            elif f.type == "boolean":
                widget = QCheckBox()
                if f.default is not None:
                    widget.setChecked(bool(f.default))
            else:
                widget = QLineEdit()
                placeholder = f.description or ("必填" if f.required else "可选")
                widget.setPlaceholderText(placeholder)
                if f.default is not None:
                    widget.setText(str(f.default))
                if f.type in ("integer", "number"):
                    widget.setToolTip(f"只接受{'整数' if f.type == 'integer' else '数字'}")
            widget.setObjectName(f"WfField_{f.name}")
            self.workflow_form_layout.addRow(title, widget)
            self._wf_fields[f.name] = (f, widget)

    def _on_workflow_advanced_toggled(self, on: bool) -> None:
        """执行_workflow_advanced切换：JSON 框只作为数组/嵌套参数的逃生口。"""

        self.workflow_input.setVisible(bool(on))
        self.workflow_form_scroll.setVisible(not on and bool(self._wf_fields))
        if on:
            self.lbl_workflow_inputs.setText("高级模式：直接写 JSON（关掉才会用上面的表单）")
        else:
            self.lbl_workflow_inputs.setText("运行参数（* 为必填）" if self._wf_fields else "（这个包没有需要填的参数）")

    def collect_workflow_inputs(self) -> tuple[dict[str, Any], str]:
        """从表单收参数；返回 (inputs, 错误文案)。错误非空表示不许开跑。

        空着没填的必填项要当场点名，不要让它变成一次注定失败的调用。
        """

        if self.btn_workflow_advanced.isChecked():
            text = self.workflow_input.toPlainText().strip() or "{}"
            try:
                obj = json.loads(text)
            except Exception as e:
                return {}, f"高级 JSON 读不出来：{e}"
            if not isinstance(obj, dict):
                return {}, "inputs 必须是 JSON 对象"
            return obj, ""

        out: dict[str, Any] = {}
        lack: list[str] = []
        for name, (f, widget) in self._wf_fields.items():
            if isinstance(widget, QCheckBox):
                out[name] = widget.isChecked()
                continue
            if isinstance(widget, QComboBox):
                v = widget.currentData()
            else:
                v = widget.text().strip()
            if v in (None, ""):
                if f.required:
                    lack.append(name)
                continue
            if f.type == "integer":
                try:
                    v = int(float(v))
                except Exception:
                    return {}, f"{name} 要填整数，现在填的是 {v!r}"
            elif f.type == "number":
                try:
                    v = float(v)
                except Exception:
                    return {}, f"{name} 要填数字，现在填的是 {v!r}"
            out[name] = v
        if lack:
            return {}, "还没填：" + "、".join(lack)
        return out, ""

    def _on_run_workflow_clicked(self) -> None:
        """执行_on_run_workflow_clicked相关逻辑。"""
        
        item = self.skills_list.currentItem()
        if item is None:
            self.append_log("技能列表为空：先点「刷新技能」，或确认服务端 /skills 有内容")
            self.right_tabs.setCurrentIndex(2)
            return
        sid = str(item.data(Qt.ItemDataRole.UserRole) or "").strip()
        if not sid:
            return
        inputs, err = self.collect_workflow_inputs()
        if err:
            # 参数没填齐就不发出去：省一次注定失败的调用，也省一条失败步骤卡
            self.set_hint(err)
            self.append_log(f"工作流没启动：{err}")
            return
        self.run_workflow_requested.emit(sid, json.dumps(inputs, ensure_ascii=False))

    def append_log(self, text: str) -> None:
        """执行append_log相关逻辑。"""
        
        self._raw_logs.append(f"[{QDateTime.currentDateTime().toString('HH:mm:ss')}] {text}")
        self._render_logs()

    def clear_logs(self) -> None:
        """执行_clear_logs相关逻辑。"""
        
        self._raw_logs.clear()
        self._render_logs()

    def _render_logs(self) -> None:
        """执行_render_logs相关逻辑。"""
        
        mode = self.cmb_log_level.currentText()
        out = []
        for line in self._raw_logs[-2000:]:
            if mode == "工具" and "→" not in line and "←" not in line:
                continue
            if mode == "错误" and ("失败" not in line and "error" not in line.lower() and "RED" not in line):
                continue
            out.append(line)
        self.log_view.setPlainText("\n".join(out))
        cur = self.log_view.textCursor()
        cur.movePosition(QTextCursor.MoveOperation.End)
        self.log_view.setTextCursor(cur)

    def _save_logs(self) -> None:
        """执行_save_logs相关逻辑。"""
        
        p, _ = QFileDialog.getSaveFileName(self, "导出日志", "cad_chat.log", "日志 (*.log *.txt)")
        if not p:
            return
        try:
            Path(p).write_text("\n".join(self._raw_logs), encoding="utf-8")
            self.set_hint(f"日志已导出：{Path(p).name}")
        except Exception as e:
            self.set_hint(f"日志导出失败：{type(e).__name__}: {e}")

    # ---------- 状态 / 面板开关 ----------

    def set_status(self, text: str) -> None:
        """执行set_status相关逻辑。"""
        
        self.status_label.setText(text)

    def set_busy_note(self, text: str) -> None:
        """执行set_busy_note相关逻辑。"""
        
        self.status_busy.setText(text)

    def _on_toggle_right_panel(self, visible: bool) -> None:
        """执行_on_toggle_right_panel相关逻辑。"""
        
        if visible:
            self.right_panel.setVisible(True)
            sizes = self.splitter.sizes()
            if len(sizes) >= 3:
                total = sum(sizes)
                right = max(self._right_last_size, self._right_min_width)
                self.splitter.setSizes([sizes[0], max(total - sizes[0] - right, 380), right])
        else:
            sizes = self.splitter.sizes()
            if len(sizes) >= 3:
                self._right_last_size = int(sizes[2])
            self.right_panel.setVisible(False)

    def _on_toggle_rail(self, visible: bool) -> None:
        """执行_on_toggle_rail相关逻辑。"""
        
        self.rail.setVisible(visible)

    def _apply_initial_size(self) -> None:
        """执行_apply_initial_size相关逻辑。"""
        
        # 三栏按 240+900+420 排开才不挤对话列，窗口低于 1560 时 splitter 会等比缩
        width, height = 1560, 900
        screen = QGuiApplication.primaryScreen()
        if screen is not None:
            avail = screen.availableGeometry()
            width = min(width, avail.width() - 60)
            height = min(height, avail.height() - 60)
        self.resize(max(width, self.minimumWidth()), max(height, self.minimumHeight()))

    def resizeEvent(self, event) -> None:
        """执行resizeEvent相关逻辑。"""
        
        super().resizeEvent(event)
        # 拖动窗口时不逐个气泡同步算高度，合并到一次延时里
        self.chat._schedule_chat_size_sync(scroll_to_bottom=self.chat.at_bottom())

    def _chat_at_bottom(self) -> bool:
        """执行_chat_at_bottom相关逻辑。"""
        
        return self.chat.at_bottom()

    def _schedule_chat_size_sync(self, *, scroll_to_bottom: bool) -> None:
        """执行_schedule_chat_size_sync相关逻辑。"""
        
        self.chat._schedule_chat_size_sync(scroll_to_bottom=scroll_to_bottom)

    def _run_chat_size_sync(self) -> None:
        """执行_run_chat_size_sync相关逻辑。"""
        
        # 兼容旧入口：真正的同步在 ChatColumn 里做，那里才知道 at_bottom 的真实值
        if self.chat.at_bottom():
            self.chat.verticalScrollBar().setValue(self.chat.verticalScrollBar().maximum())

    # ---------- 忙态 / 生命周期 ----------

    def is_busy(self) -> bool:
        """界面忙态与线程是否活着是两件事，护栏要能同时看到这两个事实。"""
        
        return bool(self._busy)

    def set_busy(self, busy: bool) -> None:
        """执行set_busy相关逻辑。"""
        
        self._busy = busy        # 主入口不能因为忙就变成死键：发送禁用、停止可用，两个动作分开
        self.btn_send.setEnabled(not busy)
        self.btn_stop.setEnabled(busy)
        self.btn_image.setEnabled(not busy)
        self.btn_refresh_tools.setEnabled(not busy and not self._bootstrapping)
        self.btn_check_health.setEnabled(not busy)
        self.btn_settings.setEnabled(not busy and not self._bootstrapping)
        self.cmb_cad.setEnabled(not busy and not self._bootstrapping)
        self.btn_refresh_skills.setEnabled(not busy and not self._bootstrapping)
        self.btn_run_workflow.setEnabled(not busy and not self._bootstrapping)
        self.btn_import_skill.setEnabled(not busy and not self._bootstrapping)
        # 一轮里不许改技能选择：中途换会让步骤卡和实际 bind 的工具对不上
        self.cmb_skill.setEnabled(not busy)
        turn = getattr(self, "_turn", None)
        if turn is not None:
            turn.set_busy(busy)
        # 等待期间不锁输入框：用户可以先把下一条想好
        self.input_edit.setReadOnly(False)
        self.set_hint("正在执行，Enter 无效；可点「停止」或按 Esc 中断" if busy else "Enter 发送 · Shift+Enter 换行 · 打 @ 或点「@ 技能」挂技能包")
        self.set_busy_note("● 运行中" if busy else "")

    def set_bootstrapping(self, busy: bool) -> None:
        """连接中：禁用刷新/设置/切档，避免重复点击把请求排成一串冻结。"""
        
        self._bootstrapping = busy
        for b in (self.btn_refresh_tools, self.btn_refresh_skills, self.btn_settings, self.cmb_cad, self.btn_run_workflow):
            b.setEnabled(not busy and not self._busy)

    def clear_chat(self) -> None:
        """执行clear_chat相关逻辑。"""
        
        self.chat.clear_messages()
        self._pending_images.clear()
        self._sync_attachments_ui()
        self._turn = None

    def force_close(self) -> None:
        """执行force_close相关逻辑。"""
        
        self._allow_close = True
        self.close()

    def closeEvent(self, event) -> None:
        """有后台任务时先问用户，避免关窗后线程仍在跑 LLM/HTTP。"""
        
        if not self._allow_close and (self._busy or self._bootstrapping):
            event.ignore()
            self.close_requested.emit()
            return
        super().closeEvent(event)

    def set_cad_profile(self, profile: str) -> None:
        """设置CAD相关逻辑。"""
        
        p = str(profile or "").strip().lower()
        # 档位名单以这个下拉框自身为准：再加一档不必回头改这里第二份元组
        if self.cmb_cad.findData(p) < 0:
            p = "autocad"
        i = self.cmb_cad.findData(p)
        if i >= 0:
            self.cmb_cad.blockSignals(True)
            self.cmb_cad.setCurrentIndex(i)
            self.cmb_cad.blockSignals(False)

    def _on_cad_profile_changed(self, _: int) -> None:
        """执行CAD相关逻辑。"""
        
        p = self.cmb_cad.currentData()
        if isinstance(p, str) and p:
            self.cad_profile_changed.emit(p)

    def set_model_label(self, label: str) -> None:
        """执行_set_model_label相关逻辑。"""
        
        self.cfg_model_label = str(label or "模型")
