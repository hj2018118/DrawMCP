"""输入区底部的「模型 / 思考强度 / 技能」选择弹层。

和 widgets_skill_picker 一样分两半：
- 上半是纯函数（卡片数据、思考档位标签、按钮文案），不碰 Qt，能被离线自检直接断言；
- 下半是浮层控件，只负责显示与选择，数据一律由 MainWindow 把缓存喂进来——
  弹层打开时绝不发 HTTP，也不读配置。

刻意做成**主窗口的内嵌子控件**而不是 `Qt.Popup`：Popup 会 grab 键盘，按键就不再经过输入框，
`MainWindow.eventFilter` 里那套「上下选 / 回车收 / Esc 只关弹层」的路由会全部失灵。

模型模式是**左右两栏**：左栏模型卡片，右栏「思考强度」子菜单——鼠标移到（或键盘上下到）
哪条模型，右栏就换成那条模型自己的强度选项；点右栏某项时，若它挂的不是当前选中模型，
会先补发一次模型切换，再发强度，两步在 App 侧就是原来的两个信号，编码不变。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from PySide6.QtCore import QPoint, Qt, QSize, Signal
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QStyledItemDelegate,
    QStyle,
    QVBoxLayout,
)

# 单行行高兜底：真实行高运行时按视图字体度量算（硬编码偏移 + 字号变大就叠字是踩过的坑）
OPTION_H = 24
# 各段的最大高度，超出走滚动：叠起来必须在窗口里放得下
CARD_LIST_MAX_H = 240
OPTION_LIST_MAX_H = 240
SKILL_LIST_MAX_H = 150
# 两栏宽度（弹层总宽 = 左 + 右 + 边距；列表宽度定死，文本只省略不撑宽）
LEFT_COL_W = 330
RIGHT_COL_W = 200

_THINK_LABEL_AUTO = "思考：默认（跟随模型）"
_THINK_LABEL_OFF = "思考：关闭（最快）"
# 当前项的勾选标记：右对齐矢量对勾，勾列定宽（系统菜单同款），行首文本不随选中移动
_CHECK_GUTTER = 24
_CURRENT_ACCENT = "#175cd3"

_ROLE_VALUE = Qt.ItemDataRole.UserRole
_ROLE_CURRENT = Qt.ItemDataRole.UserRole + 1


@dataclass(slots=True)
class ModelCard:
    """模型库里的一条预设，摊成卡片要显示的三行。"""

    name: str
    model_id: str = ""
    base_url: str = ""
    temperature: float = 0.2
    thinking_mode: str = "auto"
    thinking_effort: str = ""
    effort_options: list[str] = field(default_factory=list)

    def subtitle(self) -> str:
        return f"{self.model_id or '（无模型 id）'} @ {self.base_url or '（未配服务地址）'}"

    def badges(self) -> list[str]:
        out = [f"T={self.temperature:g}"]
        out.append(thinking_label(self.thinking_mode, self.thinking_effort))
        return out

    def tooltip(self) -> str:
        bits = [f"{self.name}｜{self.subtitle()}"] + self.badges()
        opts = [str(o).strip() for o in self.effort_options if str(o).strip()]
        if opts:
            bits.append("可切强度：" + "/".join(opts))
        return "\n".join(bits)


def model_cards(entries: Any) -> list[ModelCard]:
    """把 `cfg.llm_models` 那批 dict 洗成卡片；脏条目直接丢，不猜默认。

    「当前选中」不记在卡片上：浮层打开时按 choice 现算（`_ROLE_CURRENT`），
    卡片只带数据，避免两处各打一个勾叠成「✓ ✓」。
    """

    out: list[ModelCard] = []
    for entry in entries or []:
        if not isinstance(entry, dict):
            continue
        name = str(entry.get("name") or "").strip()
        if not name:
            continue
        try:
            temp = float(entry.get("temperature", 0.2))
        except (TypeError, ValueError):
            temp = 0.2
        opts = [str(o).strip() for o in (entry.get("thinking_effort_options") or []) if str(o).strip()]
        out.append(
            ModelCard(
                name=name,
                model_id=str(entry.get("model") or "").strip(),
                base_url=str(entry.get("base_url") or "").strip(),
                temperature=temp,
                thinking_mode=str(entry.get("thinking_mode") or "auto"),
                thinking_effort=str(entry.get("thinking_effort") or "").strip(),
                effort_options=opts,
            )
        )
    return out


def thinking_label(mode: str, effort: str = "") -> str:
    """按钮与卡片上的一条 thinking 文案：默认 / 关闭 / 思考：low。"""

    m = str(mode or "auto")
    eff = str(effort or "").strip()
    if m == "off":
        return "思考：关闭"
    if m == "on":
        return f"思考：{eff}" if eff else "思考：开"
    return "思考：默认"


def thinking_choices(options: Any) -> list[tuple[str, str]]:
    """思考段的 (文案, data)：默认 → 设置里填过的强度 → 关闭。

    data 就是原来下拉里那份 `auto` / `on:<opt>` / `off`，编码不许变——
    `App.on_thinking_mode_changed` 按 `on:` 前缀拆档位与强度。
    """

    out: list[tuple[str, str]] = [(_THINK_LABEL_AUTO, "auto")]
    seen: set[str] = set()
    for opt in options or []:
        o = str(opt or "").strip()
        if not o or o in seen:
            continue
        seen.add(o)
        out.append((f"思考：{o}", f"on:{o}"))
    out.append((_THINK_LABEL_OFF, "off"))
    return out


def resolve_thinking_choice(options: Any, mode: str, effort: str) -> str:
    """当前该显示成选中的那一项：`on:<effort>` 仅当 effort 在选项里，否则回落到档位。"""

    m = str(mode or "auto")
    eff = str(effort or "").strip()
    opts = [str(o).strip() for o in (options or []) if str(o).strip()]
    if m == "on" and eff and eff in opts:
        return f"on:{eff}"
    return m if m in ("auto", "off") else "auto"


def thinking_panel_for(
    card: ModelCard | None,
    is_active: bool,
    fallback_options: Any,
    fallback_choice: str,
) -> tuple[list[tuple[str, str]], str]:
    """右栏子菜单的内容：鼠标停在谁身上，就按谁的强度选项与选中项填。

    - 停在当前选中模型：用实时配置（fallback_options / fallback_choice），所见即当前生效值；
    - 停在别的预设：用那条预设自己存的 options / mode / effort；预设没存选项就借用全局那份；
    返回的 (选项表, 选中项) 与 `thinking_choices` / `resolve_thinking_choice` 同源，编码不变。
    """

    if card is None:
        return thinking_choices(fallback_options), str(fallback_choice or "auto")
    if is_active:
        opts = [str(o).strip() for o in (fallback_options or []) if str(o).strip()]
        return thinking_choices(opts), str(fallback_choice or "auto")
    opts = list(card.effort_options) or [str(o).strip() for o in (fallback_options or []) if str(o).strip()]
    cur = resolve_thinking_choice(opts, card.thinking_mode, card.thinking_effort)
    return thinking_choices(opts), cur


def thinking_choice_label(data: str) -> str:
    """把 `auto` / `off` / `on:<effort>` 翻回按钮上的短文案（与 `thinking_choices` 的标签同源）。"""

    v = str(data or "auto")
    if v.startswith("on:"):
        eff = v[3:].strip()
        return f"思考：{eff}" if eff else "思考：开"
    if v == "off":
        return "思考：关闭"
    return "思考：默认"


def skill_choices() -> list[tuple[str, str]]:
    """技能段的 (文案, data)：与原来那个两项下拉一一对应（"" = 自动，"__none__" = 不使用）。"""

    return [
        ("技能：自动（按关键词匹配）", ""),
        ("不使用技能（本轮谁都不匹配）", "__none__"),
    ]


def skill_choice_label(choice: str) -> str:
    return "不使用技能" if str(choice or "") == "__none__" else "技能：自动"


def footer_model_label(cards: list[ModelCard], choice: str) -> str:
    """模型按钮上的文案：只显示完整模型名，不省略、不加前后缀。

    按钮宽度跟着文案走（`_refresh_model_button` 里按 sizeHint 重贴下限），
    名字多长按钮就多宽——服务地址 / thinking 这些在浮层与 tooltip 里看。
    """

    if not cards:
        return "未配置"
    for c in cards:
        if c.name == choice:
            return c.name
    return choice if choice else "未配置"


def option_row_height(font: QFont) -> int:
    fm = QFontMetrics(font)
    return max(OPTION_H, fm.height() + 8)


class ChoiceDelegate(QStyledItemDelegate):
    """背景与文本全部自己画：单行文本按字体度量放基线，右端省略。

    绝不走 `super().paint` 再补文本：QSS 的 item 背景是透明的，hover/选中切换时
    视图只局部重绘，旧文字不清屏，补画一次就叠一层鬼影（重叠 bug 的根因）。
    这里先把整格填成不透明底色（选中 #eef4ff / 其余白），文本永远只画一遍。
    当前项照系统菜单的惯例：右对齐矢量对勾 + 强调色文本、不加粗；
    勾列定宽且每行都预留，文本起点不随选中移动，也不会再叠出第二个勾。
    """

    def __init__(self, row_height: int, parent=None) -> None:
        super().__init__(parent)
        self._row_h = int(row_height)

    def sizeHint(self, _option, _index) -> QSize:  # noqa: N802 - Qt 命名
        return QSize(0, self._row_h)

    def paint(self, painter: QPainter, option, index) -> None:  # noqa: N802 - Qt 命名
        rect = option.rect
        current = str(index.data(_ROLE_CURRENT) or "") == "1"
        selected = bool(option.state & QStyle.StateFlag.State_Selected)
        painter.save()
        if selected:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor("#eef4ff"))
            painter.drawRoundedRect(rect.adjusted(1, 1, -1, -1), 6, 6)
        else:
            painter.fillRect(rect, QColor("#ffffff"))
        fm = QFontMetrics(painter.font())
        # 右侧勾列对所有行都预留定宽：文本起点与可用宽度和是否当前项无关
        avail = max(16, rect.width() - 8 - _CHECK_GUTTER - 4)
        x = rect.left() + 8
        painter.setPen(QColor(_CURRENT_ACCENT) if current else QColor("#1d2939"))
        y = rect.top() + max(4, (rect.height() - fm.height()) // 2) + fm.ascent()
        painter.drawText(x, y, fm.elidedText(str(index.data() or ""), Qt.TextElideMode.ElideRight, avail))
        if current:
            self._paint_check(painter, rect)
        painter.restore()

    @staticmethod
    def _paint_check(painter: QPainter, rect) -> None:
        """勾列内右对齐的矢量对勾：比文本字形「✓」更挺，任意 DPI 不发虚，也不占文本排版。"""

        cx = rect.right() - 8 - _CHECK_GUTTER // 2
        cy = rect.center().y()
        pen = QPen(QColor(_CURRENT_ACCENT), 2.0)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        painter.save()
        painter.setPen(pen)
        path = QPainterPath()
        path.moveTo(cx - 5.0, cy)
        path.lineTo(cx - 1.5, cy + 3.5)
        path.lineTo(cx + 5.0, cy - 4.0)
        painter.drawPath(path)
        painter.restore()


class ComposerPickerPopup(QFrame):
    """贴在工具条按钮上方的选择面板：左栏模型卡片 + 右栏思考强度子菜单，或技能两选项。"""

    model_picked = Signal(str)      # 模型预设名
    thinking_picked = Signal(str)   # "auto" / "off" / "on:<effort>"
    skill_picked = Signal(str)      # "" / "__none__"
    dismissed = Signal()

    def __init__(self, parent=None) -> None:
        """初始化对象。"""

        super().__init__(parent)
        self.setObjectName("ComposerPicker")
        self.setFrameShape(QFrame.Shape.StyledPanel)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(6, 6, 6, 6)
        lay.setSpacing(8)
        col_left = QVBoxLayout()
        col_left.setContentsMargins(0, 0, 0, 0)
        col_left.setSpacing(4)
        col_right = QVBoxLayout()
        col_right.setContentsMargins(0, 0, 0, 0)
        col_right.setSpacing(4)

        self._opt_h = option_row_height(self.font())

        self.lbl_model = QLabel("模型")
        self.lbl_model.setObjectName("PickerSection")
        self.list_model = self._make_list("PickerModelList", self._opt_h)
        self.lbl_skill = QLabel("技能")
        self.lbl_skill.setObjectName("PickerSection")
        self.list_skill = self._make_list("PickerSkillList", self._opt_h)
        self.lbl_skill.setVisible(False)
        self.list_skill.setVisible(False)

        self.lbl_think = QLabel("思考强度")
        self.lbl_think.setObjectName("PickerSection")
        self.list_think = self._make_list("PickerThinkList", self._opt_h)

        for w in (self.lbl_model, self.list_model, self.lbl_skill, self.list_skill):
            col_left.addWidget(w)
        for w in (self.lbl_think, self.list_think):
            col_right.addWidget(w)
        col_left.addStretch(1)
        col_right.addStretch(1)
        lay.addLayout(col_left, 0)
        lay.addLayout(col_right, 0)
        self._col_left = col_left
        self._col_right = col_right

        self._open = False
        self._section = "model"      # 键盘上下/回车当前作用于哪一段
        self._cards: list[ModelCard] = []
        self._choice = ""
        self._fallback_options: list[str] = []
        self._fallback_choice = "auto"
        self._think_owner = ""
        self.list_model.currentRowChanged.connect(self._on_model_row_changed)
        self.setStyleSheet(
            """
            /* 两头都必须是不透明底色：这是压在对话区上的浮层；
               item 背景/选中色由委托自己画，QSS 再画一层就是重影来源 */
            QFrame#ComposerPicker { background: #ffffff; border: 1px solid #d9dee8; border-radius: 10px; }
            QLabel#PickerSection { color: #8b94a3; font-size: 8pt; padding-left: 2px; }
            QListWidget { border: none; background: transparent; outline: none; }
            """
        )
        # 样式表画的背景要靠这个属性才会生效，否则 QFrame 只走原生样式，浮层就是透明的
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setAutoFillBackground(True)
        pal = self.palette()
        pal.setColor(self.backgroundRole(), QColor("#ffffff"))
        self.setPalette(pal)
        self.hide()

    def _make_list(self, object_name: str, row_h: int) -> QListWidget:
        lst = QListWidget(self)
        lst.setObjectName(object_name)
        # 焦点必须留在输入框：浮层自己抢了焦点，打字与快捷键就都断了
        lst.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        lst.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        lst.setUniformItemSizes(True)
        lst.setMouseTracking(True)
        lst.viewport().setMouseTracking(True)
        lst.setItemDelegate(ChoiceDelegate(row_h, lst))
        lst.itemClicked.connect(self._on_row_picked)
        lst.itemDoubleClicked.connect(self._on_row_picked)
        lst.itemEntered.connect(lambda row, src=lst: src.setCurrentRow(src.row(row)))
        return lst

    # ---------- 填内容 ----------

    def set_model_section(self, cards: list[ModelCard], choice: str) -> None:
        self._cards = list(cards or [])
        self._choice = str(choice or "")
        self.list_model.clear()
        for c in self._cards:
            # 行文本只放模型名；「当前」由委托在右侧勾列里画，不再往文本里拼 ✓
            row = QListWidgetItem(c.name)
            row.setData(_ROLE_VALUE, c.name)
            row.setData(_ROLE_CURRENT, 1 if c.name == self._choice else 0)
            # 行上只画模型名；地址 / 温度 / thinking 收进 tooltip，悬停才看
            row.setToolTip(c.tooltip())
            self.list_model.addItem(row)
            if c.name == self._choice:
                self.list_model.setCurrentRow(self.list_model.count() - 1)
        if self._cards and self.list_model.currentRow() < 0:
            self.list_model.setCurrentRow(0)
        self.list_model.setFixedHeight(min(CARD_LIST_MAX_H, max(self._opt_h, self._opt_h * max(1, len(self._cards))) + 4))

    def set_thinking_section(self, choices: list[tuple[str, str]], current: str) -> None:
        self._fill_options(self.list_think, choices, current)

    def set_skill_section(self, choices: list[tuple[str, str]], current: str) -> None:
        self._fill_options(self.list_skill, choices, current)

    def _fill_options(self, lst: QListWidget, choices: list[tuple[str, str]], current: str) -> None:
        lst.clear()
        for label, data in choices or []:
            row = QListWidgetItem("")
            # DisplayRole 只给委托画一行，不写进 QSS 的 item 文本宽度计算
            row.setData(Qt.DisplayRole, label)
            row.setData(_ROLE_VALUE, data)
            row.setData(_ROLE_CURRENT, 1 if str(data) == str(current) else 0)
            row.setToolTip(label)
            lst.addItem(row)
            if str(data) == str(current):
                lst.setCurrentRow(lst.count() - 1)
        row_h = lst.itemDelegate().sizeHint(None, None).height()
        lst.setFixedHeight(min(OPTION_LIST_MAX_H, row_h * max(1, len(choices or [])) + 4))

    def show_model_mode(self, cards: list[ModelCard], choice: str, fallback_options: Any, fallback_choice: str) -> None:
        self._fallback_options = [str(o).strip() for o in (fallback_options or []) if str(o).strip()]
        self._fallback_choice = str(fallback_choice or "auto")
        self.lbl_model.setVisible(True)
        self.list_model.setVisible(True)
        self.set_model_section(cards, choice)
        has_cards = bool(self._cards)
        self.lbl_think.setVisible(has_cards)
        self.list_think.setVisible(has_cards)
        self.lbl_skill.setVisible(False)
        self.list_skill.setVisible(False)
        self._section = "model"
        self._refresh_think_panel()
        self._fit()

    def show_skill_mode(self, current: str) -> None:
        self.lbl_model.setVisible(False)
        self.list_model.setVisible(False)
        self.lbl_think.setVisible(False)
        self.list_think.setVisible(False)
        self.lbl_skill.setVisible(True)
        self.list_skill.setVisible(True)
        self.set_skill_section(skill_choices(), current)
        self._section = "skill"
        self._fit()

    def _on_model_row_changed(self, row: int) -> None:
        if row < 0:
            return
        self._refresh_think_panel()

    def _refresh_think_panel(self) -> None:
        """右栏跟着左栏高亮走：停在谁身上，就显示谁的强度选项与选中项。"""

        row = self.list_model.currentRow()
        if row < 0 or row >= len(self._cards):
            return
        card = self._cards[row]
        self._think_owner = card.name
        choices, cur = thinking_panel_for(
            card, card.name == self._choice, self._fallback_options, self._fallback_choice
        )
        self.set_thinking_section(choices, cur)

    def _col_height(self, col) -> int:
        """只累加**可见**控件的高度：Qt 的 sizeHint/adjustSize 会把隐藏控件的缓存几何也算进去，
        两栏模式里模型列表与思考列表互为隐藏，靠 adjustSize 算高必虚胖。"""

        total, n = 0, 0
        for i in range(col.count()):
            w = col.itemAt(i).widget() if col.itemAt(i) is not None else None
            if w is None or w.isHidden():
                continue
            if w.minimumHeight() == w.maximumHeight():
                total += w.minimumHeight()  # 列表定高：直接取，QAbstractScrollArea 的 sizeHint 会虚胖
            else:
                total += w.minimumSizeHint().height()
            n += 1
        if n > 1:
            total += col.spacing() * (n - 1)
        return total

    def _fit(self) -> None:
        # 上一轮的 setFixedSize 会把本轮尺寸顶死：先解锁，再按当前可见的那几栏重算
        self.setMinimumSize(0, 0)
        self.setMaximumSize(16777215, 16777215)
        show_right = not self.list_think.isHidden()
        self.list_model.setFixedWidth(LEFT_COL_W)
        self.list_skill.setFixedWidth(LEFT_COL_W)
        self.list_think.setFixedWidth(RIGHT_COL_W if show_right else 1)
        margins, spacing, frame = 6, 8, 2
        w = LEFT_COL_W + (RIGHT_COL_W + spacing if show_right else 0) + margins * 2 + frame
        h = max(self._col_height(self._col_left), self._col_height(self._col_right)) + margins * 2 + frame
        host = self.parentWidget()
        if host is not None:
            w = min(w, int(host.width()) - 24)
        self.setFixedSize(max(120, w), max(56, min(460, h)))

    # ---------- 键盘 / 鼠标 ----------

    def _active_list(self) -> QListWidget | None:
        if self._section == "model" and not self.list_model.isHidden():
            return self.list_model
        if self._section == "think" and not self.list_think.isHidden():
            return self.list_think
        if not self.list_skill.isHidden():
            return self.list_skill
        return None

    def current_mode(self) -> str:
        """当前浮层在显示哪一套内容（"model" / "skill"），入口按钮靠它判断是不是"再点一下收起"。

        判可见一律用 `isHidden()`：`isVisible()` 会把父链也算进去，主窗口还没 show 的那一瞬
        它会全线返回 False，选择就路由不到任何一段。
        """

        return "skill" if not self.list_skill.isHidden() else "model"

    def toggle_section(self) -> None:
        if self._section == "model" and not self.list_think.isHidden():
            self._section = "think"
        elif self._section == "think":
            self._section = "model"

    def move_selection(self, delta: int) -> None:
        lst = self._active_list()
        if lst is None or lst.count() == 0:
            return
        n = lst.count()
        lst.setCurrentRow((lst.currentRow() + delta) % n)

    def accept_current(self) -> None:
        lst = self._active_list()
        if lst is None:
            return
        row = lst.currentRow()
        if row < 0:
            return
        item = lst.item(row)
        value = item.data(_ROLE_VALUE) if item is not None else None
        if self._section == "model":
            if isinstance(value, str) and value:
                self.model_picked.emit(value)
        elif self._section == "think":
            if isinstance(value, str) and value:
                # 强度挂在别的预设名下：先补发模型切换，再发强度——App 侧收到的就是
                # 原来「先点模型卡片、再选强度」的同一对信号，顺序也一致
                owner = str(self._think_owner or "")
                if owner and owner != self._choice:
                    self.model_picked.emit(owner)
                self.thinking_picked.emit(value)
        elif isinstance(value, str):
            self.skill_picked.emit(value)

    def _on_row_picked(self, row: QListWidgetItem) -> None:
        src = self.sender()
        if src is self.list_model:
            self._section = "model"
        elif src is self.list_think:
            self._section = "think"
        else:
            self._section = "skill"
        self.accept_current()

    # ---------- 开关与定位 ----------

    def open_list(self) -> None:
        self._open = True
        self.raise_()
        self.show()

    def is_open(self) -> bool:
        return bool(self._open)

    def hide_list(self) -> None:
        was = self._open
        self._open = False
        self.hide()
        if was:
            self.dismissed.emit()

    def place_near(self, button_top_left_global: QPoint) -> None:
        """贴在**按钮上沿**之上：锚是按钮本身，不是光标。"""

        host = self.parentWidget()
        local = host.mapFromGlobal(button_top_left_global) if host is not None else button_top_left_global
        w, h = int(self.width()), int(self.height())
        x = int(local.x())
        if host is not None:
            x = max(0, min(x, int(host.width()) - w - 6))
        y = int(local.y()) - h - 6
        if host is not None:
            y = max(0, y)
        self.move(QPoint(max(0, x), max(0, y)))
        self.raise_()
