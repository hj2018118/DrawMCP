"""输入区的 @技能 选择：候选计算、弹出列表与待发送标记。

分成两半是有意的：
- 上半是纯函数（候选、过滤、光标处的 @ 查询、标记文案），自检门直接断言，不碰 Qt；
- 下半是弹层控件，只负责显示与键盘导航，数据一律由 MainWindow 把缓存喂进来——
  候选列表绝不能在下拉时去发 HTTP（门 B2 锁的就是 GUI 线程上的网络）。
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from PySide6.QtCore import QPoint, Qt, Signal
from PySide6.QtGui import QColor, QFont
from PySide6.QtWidgets import QFrame, QListWidget, QListWidgetItem, QVBoxLayout

MENTION_CHAR = "@"
# @ 只有在句首或空白之后才算点名；邮箱、@符号在词中间都不触发（避免误吞 a@b.com）
_QUERY_RE = re.compile(r"(?:^|[\s（(【])@([^\s@（）()]*)$")

_KIND_LABEL_BUILTIN = "内置"
_KIND_LABEL_USER = "导入"


@dataclass(slots=True)
class SkillPickItem:
    """一条候选：id、名字、来源，以及界面要拿来打标记的三件事（骨架、带不带 py、py 当前跑不跑）。"""

    skill_id: str
    name: str
    origin: str = "builtin"
    enabled: bool = True
    has_workflow: bool = False
    has_compute: bool = False
    compute_declared: bool = False
    compute_module: str = ""
    workflow_steps: int = 0
    triggers: list[str] = field(default_factory=list)
    description: str = ""
    python_lines: list[str] = field(default_factory=list)

    @property
    def kind_label(self) -> str:
        return _KIND_LABEL_USER if self.origin == "user" else _KIND_LABEL_BUILTIN

    @property
    def display_name(self) -> str:
        return self.name or self.skill_id

    def title(self) -> str:
        return f"{MENTION_CHAR}{self.display_name}"

    def marks(self) -> list[str]:
        """右侧标记：来源 → 骨架 → 计算，顺序固定，门按这个顺序断言。"""

        out = [self.kind_label]
        if self.has_workflow:
            out.append(f"骨架 {self.workflow_steps} 步" if self.workflow_steps else "带骨架")
        out.append(compute_badge(self.has_compute, self.compute_declared, self.compute_module))
        return [m for m in out if m]

    def detail(self) -> str:
        bits = [self.skill_id]
        if self.description:
            bits.append(self.description[:60])
        if self.triggers:
            bits.append("触发词：" + "、".join(self.triggers[:4]))
        return " · ".join(bits)

    def label(self) -> str:
        return f"{self.title()}    [{' · '.join(self.marks())}]"

    def tooltip(self) -> str:
        """候选行的悬停内容：明细 + 包内 Python 的函数表（不加常驻控件，见 python_tooltip_lines）。"""

        head = self.detail()
        return f"{head}\n\n" + "\n".join(self.python_lines) if self.python_lines else head


def compute_badge(has_compute: bool, declared: bool, module: str = "") -> str:
    """计算模块的三态徽标；不带 py 时返回空串（不占位，别给每个包都挂个「无」）。

    「带了 .py 但当前不获准执行」必须单独有一态：这一档下道路横断面的几何会退回模型手算坐标，
    用户看到图上数字不对要能立刻知道原因，而不是去怀疑算错。
    """

    if has_compute:
        return "几何由代码算"
    if declared:
        return "带 py·未获准执行"
    return ""


def compute_state_line(summary: dict[str, Any]) -> tuple[str, str]:
    """技能页明细那一行的 (文案, 状态)；状态给颜色用：ok / warn / none。

    三态都说清「现在归谁算坐标」，这是这批包真正区别所在。
    """

    if not isinstance(summary, dict):
        return "", "none"
    raw_compute = summary.get("compute") if isinstance(summary.get("compute"), dict) else {}
    module = str(summary.get("compute_module") or raw_compute.get("module") or "").strip()
    executable = bool(summary.get("compute_executable", summary.get("has_compute")))
    declared = bool(summary.get("compute_declared")) or bool(module)
    if executable:
        return (f"可运行的 Python：{module or '包内已声明计算模块'} —— 几何、尺寸与坐标由包自带代码算，模型不许自己凑", "ok")
    if declared:
        return (f"包内带可运行的 Python（{module or '模块名未写明'}），当前未获准执行 —— "
                "勾上「允许上传包执行自带 Python」再重扫技能，否则坐标退回由模型手算", "warn")
    return ("不带可运行的 Python —— 图形内容、坐标与数量由模型按技能正文一步步画", "none")


def _size_line(n: int) -> str:
    """字节数说人话：界面提示里 19555 这种数字没人读。"""

    n = int(n or 0)
    return f"{n / 1024:.1f} KB" if n >= 1024 else f"{n} B"


def python_tooltip_lines(summary: Any, *, max_funcs: int = 12) -> list[str]:
    """把包里每份 `.py` 的函数表与入口参数摊成 tooltip 行；没有 .py 就一行都不给。

    放 tooltip 而不是加控件：技能页/输入区都参与布局，任何按文本撑宽的常驻控件都会把中间面板顶宽
    （上一轮那条「本轮技能」QLabel 就是这么挤掉右栏 38px 的）。
    """

    if not isinstance(summary, dict):
        return []
    py = summary.get("python") if isinstance(summary.get("python"), dict) else {}
    files = py.get("files") if isinstance(py.get("files"), list) else []
    if not files:
        return []
    declared = str(py.get("declared_module") or "").strip()
    entry = str(py.get("declared_entry") or "").strip()
    risks = [str(r) for r in (py.get("risk_summary") or [])]
    out = [f"包内 Python：{len(files)} 份（信息来自语法树，未执行任何一行）"]
    for f in files:
        if not isinstance(f, dict):
            continue
        name = str(f.get("path") or "")
        head = f"· {name} {_size_line(f.get('bytes'))}"
        if declared and name.rsplit("/", 1)[-1] == declared.rsplit("/", 1)[-1]:
            found = f.get("entry_found", py.get("entry_found"))
            mark = "已找到入口" if found else "入口对不上"
            head += f"｜计算入口 {entry or '?'}（{mark}）"
        out.append(head)
        if str(f.get("parse_error") or "").strip():
            out.append(f"    语法读不出：{f['parse_error']}")
            continue
        funcs = [x for x in (f.get("functions") or []) if isinstance(x, dict)]
        declared_here = bool(f.get("is_declared_compute_module"))
        if declared_here and entry:
            # 入口必须看得见：截断把 `compute(inputs)` 藏进「另有 N 个」里，这个 tooltip 就白做了
            funcs = sorted(funcs, key=lambda x: 0 if str(x.get("name") or "") == entry else 1)
        for x in funcs[:max_funcs]:
            name = str(x.get("name") or "")
            args = ", ".join(str(a) for a in (x.get("args") or []))
            out.append(f"    → {name}({args})　计算入口" if (declared_here and name == entry) else f"    {name}({args})")
        hidden = int(f.get("functions_truncated") or 0) + max(0, len(funcs) - max_funcs)
        if hidden > 0:
            out.append(f"    …另有 {hidden} 个函数")
        classes = [str(c) for c in (f.get("classes") or [])]
        if classes:
            out.append(f"    类：{', '.join(classes[:6])}" + (f" 等 {len(classes)} 个" if len(classes) > 6 else ""))
        consts = [str(c) for c in (f.get("module_constants") or [])]
        if consts:
            out.append(f"    模块常量：{', '.join(consts[:6])}" + (f" 等 {len(consts)} 个" if len(consts) > 6 else ""))
        frisks = [str(r) for r in (f.get("risks") or [])]
        out.append(f"    会碰：{'、'.join(frisks)}" if frisks else "    会碰：无（没有系统命令/联网/动态执行这类调用）")
    if len(files) > 1:
        out.append(f"合计危险能力面：{'、'.join(risks)}" if risks else "合计危险能力面：无")
    return out


def picker_items(skills: Any) -> list[SkillPickItem]:
    """可用技能 → 候选；停用的一个都不给（给了就等于停用只是界面上的字）。"""

    out: list[SkillPickItem] = []
    for s in skills or []:
        if not isinstance(s, dict):
            continue
        if s.get("enabled") is False:
            continue
        sid = str(s.get("id") or s.get("skill_id") or "").strip()
        if not sid:
            continue
        steps = s.get("workflow_steps") if isinstance(s.get("workflow_steps"), list) else []
        marks = [st for st in steps if isinstance(st, dict) and (str(st.get("tool") or "").strip() or str(st.get("compute") or "").strip())]
        trig = [str(k).strip() for k in (s.get("triggers") or []) if str(k).strip()]
        routing = s.get("routing") if isinstance(s.get("routing"), dict) else {}
        trig += [str(k).strip() for k in (routing.get("keywords") or []) if str(k).strip()]
        out.append(
            SkillPickItem(
                skill_id=sid,
                name=str(s.get("name") or sid).strip() or sid,
                origin=str(s.get("origin") or "builtin"),
                enabled=True,
                has_workflow=bool(str((s.get("workflow") or {}).get("definition") if isinstance(s.get("workflow"), dict) else "").strip()) or bool(s.get("has_workflow")),
                has_compute=bool(s.get("has_compute")),
                compute_declared=bool(s.get("compute_declared")) or bool(str(s.get("compute_module") or "").strip()),
                compute_module=str(s.get("compute_module") or "").strip(),
                workflow_steps=len(marks),
                triggers=sorted(set(trig)),
                description=str(s.get("description") or "").strip(),
                python_lines=python_tooltip_lines(s),
            )
        )
    return sorted(out, key=lambda i: (i.origin != "builtin", i.display_name, i.skill_id))


def filter_items(items: list[SkillPickItem], query: str) -> list[SkillPickItem]:
    """按 @ 后已输入的内容过滤：前缀命中排在包含命中之前（打拼音头就能置顶）。"""

    q = str(query or "").strip().lower()
    if not q:
        return list(items)
    starts = [i for i in items if i.display_name.lower().startswith(q) or i.skill_id.lower().startswith(q)]
    contains = [
        i for i in items
        if i not in starts and (q in i.display_name.lower() or q in i.skill_id.lower() or any(q in t.lower() for t in i.triggers))
    ]
    return starts + contains


def mention_query(text: str, cursor_pos: int) -> tuple[bool, str]:
    """光标处是否正在输入一个 @ 点名：返回 (是否在进行, 已输入的查询串)。"""

    head = str(text or "")[: max(0, int(cursor_pos))]
    m = _QUERY_RE.search(head)
    if not m:
        return False, ""
    return True, m.group(1)


def insert_mention(text: str, cursor_pos: int, item: SkillPickItem) -> tuple[str, int]:
    """把光标处正在输入的 @query 换成 @技能名 + 一个空格；返回 (新文本, 新光标位置)。

    光标后面本来就有空格时不再补一个：双击选中一个词接着 @ 的场景很常见，
    多出来的那个空格会让话术里出现「@道路横断面  画个」这种难看的间隔。
    """

    raw = str(text or "")
    pos = max(0, min(int(cursor_pos), len(raw)))
    m = _QUERY_RE.search(raw[:pos])
    # 只有光标后面本来就是空白时才不补空格；句尾也要补，否则选完还得自己敲一个空格才能接着写
    if not m:
        token = f"{item.title()}{'' if raw[pos : pos + 1].isspace() else ' '}"
        return f"{raw[:pos]}{token}{raw[pos:]}", pos + len(token)
    at = raw[:pos].rindex(MENTION_CHAR)
    tail = raw[pos:]
    suffix = "" if tail[:1].isspace() else " "
    token = f"{MENTION_CHAR}{item.display_name}{suffix}"
    new_text = f"{raw[:at]}{token}{tail}"
    return new_text, at + len(token)


class SkillPickerPopup(QFrame):
    """输入框上方的技能候选层：鼠标点选、Up/Down 选、Enter/Tab 收，Esc 只关自己不碰别的。

    刻意做成**主窗口的内嵌子控件**而不是 `Qt.Popup`：Popup 会 grab 键盘，
    按键就不再经过输入框，整套「上下选 / 回车收 / Esc 只关候选」的路由会全部失灵，
    表现出来就是候选看得见却既点不动也选不了。
    """

    accepted = Signal(str)      # 技能 id
    dismissed = Signal()

    def __init__(self, parent=None) -> None:
        """初始化对象。"""

        super().__init__(parent)
        self.setObjectName("SkillPickerPopup")
        self.setFrameShape(QFrame.Shape.StyledPanel)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(6, 6, 6, 6)
        self.list = QListWidget(self)
        self.list.setObjectName("SkillPickerList")
        # 焦点必须留在输入框：候选层自己抢了焦点，打字与快捷键就都断了
        self.list.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.list.setUniformItemSizes(True)
        self.list.setMouseTracking(True)
        self.list.viewport().setMouseTracking(True)
        self.list.itemClicked.connect(self._on_row_picked)
        self.list.itemDoubleClicked.connect(self._on_row_picked)
        self.list.itemEntered.connect(self._on_row_entered)
        lay.addWidget(self.list)
        self._ids: list[str] = []
        self._open = False
        self.setStyleSheet(
            """
            /* 两头都必须是不透明底色：候选层是压在对话区上的浮层 */
            QFrame#SkillPickerPopup { background: #ffffff; border: 1px solid #d0d5dd; border-radius: 8px; }
            QListWidget#SkillPickerList { border: none; background: #ffffff; outline: none; }
            QListWidget#SkillPickerList::item { padding: 6px 8px; border-radius: 6px; color: #1d2939; background: transparent; }
            QListWidget#SkillPickerList::item:hover { background: #f2f4f7; }
            QListWidget#SkillPickerList::item:selected { background: #eef4ff; color: #175cd3; }
            """
        )
        # 样式表画的背景要靠这个属性才会生效，否则 QFrame 只走原生样式，浮层就是透明的
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setAutoFillBackground(True)
        pal = self.palette()
        pal.setColor(self.backgroundRole(), QColor("#ffffff"))
        self.setPalette(pal)
        self.list.setAutoFillBackground(True)
        list_pal = self.list.palette()
        list_pal.setColor(self.list.backgroundRole(), QColor("#ffffff"))
        self.list.setPalette(list_pal)
        self.hide()

    def _on_row_entered(self, row: QListWidgetItem) -> None:
        """鼠标划过就把选中跟着走：这样「移动鼠标 + 回车」和「直接点」结果一致。"""

        idx = self.list.row(row)
        if idx >= 0:
            self.list.setCurrentRow(idx)

    def _on_row_picked(self, row: QListWidgetItem) -> None:
        idx = self.list.row(row)
        if idx < 0:
            return
        self.list.setCurrentRow(idx)
        sid = self.current_skill_id()
        if sid:
            self.accepted.emit(sid)

    def replace_items(self, items: list[SkillPickItem]) -> None:
        """重填候选；空候选直接收起（不要留一个空框在输入框上方）。"""

        self.list.clear()
        self._ids = []
        for it in items:
            row = QListWidgetItem(it.label())
            f = QFont(row.font())
            f.setPointSize(max(8, f.pointSize() - 1))
            row.setFont(f)
            row.setToolTip(it.tooltip())
            row.setData(Qt.ItemDataRole.UserRole, it.skill_id)
            # 导入包用另一种颜色标出来：它的正文会被注入模型提示词，和内置约定不是一回事
            row.setForeground(QColor("#b54708") if it.origin == "user" else QColor("#1d2939"))
            self.list.addItem(row)
            self._ids.append(it.skill_id)
        if not self._ids:
            self.hide_list()
            return
        self.list.setCurrentRow(0)
        w = max(320, min(520, int(self.list.sizeHintForColumn(0) * 1.15)))
        h = min(240, self.list.sizeHintForRow(0) * len(self._ids) + 24)
        self.setFixedSize(w, max(56, h))

    def current_skill_id(self) -> str:
        row = self.list.currentRow()
        return self._ids[row] if 0 <= row < len(self._ids) else ""

    def move_selection(self, delta: int) -> None:
        if not self._ids:
            return
        n = len(self._ids)
        self.list.setCurrentRow((self.list.currentRow() + delta) % n)

    def accept_current(self) -> None:
        sid = self.current_skill_id()
        if sid:
            self.accepted.emit(sid)

    def hide_list(self) -> None:
        was = self._open
        self._open = False
        if was:
            self.dismissed.emit()
        self.hide()

    def open_list(self) -> None:
        """开候选层：状态自己记一份，不靠 Qt 的可见性。

        内嵌子控件在父窗口自己还没显示时 `isVisible()` 恒为 False，
        拿它当状态判据会让 offscreen 门空转、也让真机上刚启动的那次按键判断走错分支。
        """

        self._open = True
        self.raise_()
        self.show()

    def is_open(self) -> bool:
        return bool(self._open)

    def place_near(self, input_top_left_global: QPoint) -> None:
        """贴在**输入框上沿**之上：锚必须是输入框本身，不能是光标位置。

        锚到光标上时，光标在第一行 → 候选层会算到窗口中间去，压住正在看的回答；
        父级换成 central 后这里的坐标就是 central 内的坐标。
        """

        host = self.parentWidget()
        local = host.mapFromGlobal(input_top_left_global) if host is not None else input_top_left_global
        w, h = int(self.width()), int(self.height())
        x = int(local.x())
        if host is not None:
            x = max(0, min(x, int(host.width()) - w - 6))
        y = int(local.y()) - h - 6
        if host is not None:
            y = max(0, y)
        self.move(QPoint(max(0, x), y))
        self.raise_()


def chip_text(item: SkillPickItem) -> str:
    """输入框 tooltip 里的本轮技能说明：来源、骨架、以及**这一轮的坐标到底归谁算**。"""

    marks = " · ".join(item.marks())
    tail = ""
    if item.compute_declared and not item.has_compute:
        tail = f"｜包内 {item.compute_module or '计算模块'} 未获准执行，坐标将由模型手算"
    return f"本轮技能：{item.display_name}（{marks}）{tail}"


def warning_chip(kind: str, token: str) -> str:
    """点名落空时的标记文案：两种原因说的话不一样。"""

    if kind == "disabled":
        return f"点名的技能 {token} 已停用，本轮不会用它"
    return f"{token} 不是可用的技能包，本轮按没有点名处理"
