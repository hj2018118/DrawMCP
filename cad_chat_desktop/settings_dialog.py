"""模块功能封装。"""

from __future__ import annotations

from typing import Any

from PySide6.QtCore import QThread, Qt, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from cad_chat_desktop.config import (
    AppConfig,
    THINKING_MODES,
    normalize_model_entry,
    resolve_endpoint,
    split_effort_options,
)
from cad_chat_desktop.mcp_client import McpHttpClient


class ModelEditDialog(QDialog):
    """子窗口：新增 / 编辑一条模型预设。

    字段与「模型服务」一致再加名称；新增时用当前表单值做默认，编辑时回填预设值。
    确定只把干净的一条交回父对话框写模型库，不直接碰主表单或运行配置。
    """

    def __init__(self, parent, entry: dict | None, seed: dict) -> None:
        """初始化对象。entry=被编辑的预设（新增为 None），seed=新增时的默认参数。"""

        super().__init__(parent)
        self.setWindowTitle("编辑模型" if entry else "新增模型")
        self.resize(560, 330)
        src = dict(entry or seed or {})

        root = QVBoxLayout(self)
        root.setContentsMargins(14, 14, 14, 12)
        root.setSpacing(10)
        form = QFormLayout()
        form.setSpacing(8)
        form.setLabelAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        root.addLayout(form)

        self.ed_name = QLineEdit(str(src.get("name") or src.get("model") or ""))
        self.ed_name.setPlaceholderText("给这套模型参数起的名字（对话右下就按它切换）")
        self.ed_base_url = QLineEdit(str(src.get("base_url") or ""))
        self.ed_api_key = QLineEdit(str(src.get("api_key") or ""))
        self.ed_api_key.setEchoMode(QLineEdit.EchoMode.Password)
        self.btn_key_toggle = QPushButton("显示")
        self.btn_key_toggle.setCheckable(True)
        key_row = QHBoxLayout()
        key_row.setSpacing(8)
        key_row.addWidget(self.ed_api_key, 1)
        key_row.addWidget(self.btn_key_toggle)
        key_wrap = QWidget()
        key_wrap.setLayout(key_row)
        self.ed_model = QLineEdit(str(src.get("model") or ""))
        self.sp_temperature = QDoubleSpinBox()
        self.sp_temperature.setRange(0.0, 2.0)
        self.sp_temperature.setSingleStep(0.1)
        self.sp_temperature.setDecimals(2)
        try:
            self.sp_temperature.setValue(float(src.get("temperature", 0.2)))
        except (TypeError, ValueError):
            pass
        self.cb_thinking_mode = QComboBox()
        self.cb_thinking_mode.addItem("Auto（跟随模型默认）", "auto")
        self.cb_thinking_mode.addItem("思考（显式开启）", "on")
        self.cb_thinking_mode.addItem("不思考（关闭，最快）", "off")
        want_mode = str(src.get("thinking_mode") or "auto")
        idx = self.cb_thinking_mode.findData(want_mode if want_mode in THINKING_MODES else "auto")
        self.cb_thinking_mode.setCurrentIndex(max(idx, 0))
        # 强度框回填整份选项（逗号分隔）：首个是默认生效值，其余在对话右下可切
        opts = [str(o) for o in (src.get("thinking_effort_options") or []) if str(o).strip()]
        eff = str(src.get("thinking_effort") or "").strip()
        if eff and eff not in opts:
            opts = [eff] + opts
        self.ed_effort = QLineEdit(",".join(opts))
        self.ed_effort.setPlaceholderText("留空 = 不发；多个用逗号分隔（如 low,high），首个为默认")

        form.addRow("名称", self.ed_name)
        form.addRow("服务地址 Base URL", self.ed_base_url)
        form.addRow("API Key", key_wrap)
        form.addRow("模型 id", self.ed_model)
        form.addRow("Temperature", self.sp_temperature)
        form.addRow("Thinking Mode", self.cb_thinking_mode)
        form.addRow("思考强度（可多个）", self.ed_effort)

        self.lbl_err = QLabel("")
        self.lbl_err.setObjectName("SettingsMsg")
        self.lbl_err.setWordWrap(True)
        self.lbl_err.setStyleSheet("color:#b42318;")
        root.addWidget(self.lbl_err)

        btns = QHBoxLayout()
        btns.addStretch(1)
        self.btn_cancel = QPushButton("取消")
        self.btn_ok = QPushButton("保存")
        self.btn_ok.setObjectName("BtnSend")
        btns.addWidget(self.btn_cancel)
        btns.addWidget(self.btn_ok)
        root.addLayout(btns)
        self.btn_cancel.clicked.connect(self.reject)
        self.btn_ok.clicked.connect(self._on_ok)
        self.btn_key_toggle.toggled.connect(self._on_toggle_key)
        self.cb_thinking_mode.currentIndexChanged.connect(
            lambda: self.ed_effort.setEnabled(self.cb_thinking_mode.currentData() != "off")
        )
        self.ed_effort.setEnabled(self.cb_thinking_mode.currentData() != "off")

    def _on_toggle_key(self, shown: bool) -> None:
        """执行_on_toggle_key相关逻辑。"""

        self.ed_api_key.setEchoMode(QLineEdit.EchoMode.Normal if shown else QLineEdit.EchoMode.Password)
        self.btn_key_toggle.setText("隐藏" if shown else "显示")

    def values(self) -> dict | None:
        """把表单洗成一条干净预设（含思考强度选项列表）；由 normalize_model_entry 统一规则。"""

        return normalize_model_entry({
            "name": self.ed_name.text(),
            "base_url": self.ed_base_url.text(),
            "api_key": self.ed_api_key.text(),
            "model": self.ed_model.text(),
            "temperature": self.sp_temperature.value(),
            "thinking_mode": self.cb_thinking_mode.currentData(),
            "thinking_effort": self.ed_effort.text(),
        })

    def _on_ok(self) -> None:
        """必填与格式先在这里挡住，别让脏预设进模型库。"""

        if not self.ed_name.text().strip():
            self.lbl_err.setText("名称不能为空")
            return
        base_url = self.ed_base_url.text().strip()
        if not base_url.startswith(("http://", "https://")):
            self.lbl_err.setText("服务地址必须以 http:// 或 https:// 开头")
            return
        if not self.ed_model.text().strip():
            self.lbl_err.setText("模型 id 不能为空")
            return
        self.accept()


class _ProbeWorker(QThread):
    """探测必须离 GUI 线程：模型服务挂住时，设置窗口不能跟着冻住。"""
    
    ok = Signal(str, object)
    err = Signal(str, str)

    def __init__(self, *, kind: str, cfg: AppConfig) -> None:
        """初始化对象。"""
        
        super().__init__()
        self.kind = kind
        self._cfg = cfg

    def run(self) -> None:
        """执行run相关逻辑。"""
        
        try:
            if self.kind == "models":
                import httpx

                headers: dict[str, str] = {}
                if self._cfg.llm_api_key:
                    headers["Authorization"] = f"Bearer {self._cfg.llm_api_key}"
                r = httpx.get(self._cfg.llm_base_url.rstrip("/") + "/models", headers=headers, timeout=8.0)
                r.raise_for_status()
                data = (r.json() or {}).get("data") or []
                ids = [str(d.get("id")) for d in data if isinstance(d, dict) and d.get("id")]
                self.ok.emit("models", ids)
            else:
                mcp = McpHttpClient(self._cfg.mcp_endpoint_url, timeout_seconds=8.0)
                mcp.initialize()
                tools = mcp.tools_list()
                self.ok.emit("mcp", len(tools))
        except Exception as e:
            self.err.emit(self.kind, f"{type(e).__name__}: {e}")


class SettingsDialog(QDialog):
    """类型封装。"""
    
    def __init__(self, cfg: AppConfig) -> None:
        """初始化对象。"""
        
        super().__init__()
        self.setWindowTitle("设置")
        self.resize(660, 620)
        self._cfg = cfg
        self._probe: _ProbeWorker | None = None
        # 开发者模式：默认 False=客户界面，执行规模/协同超时这些带内部术语的段不显示，
        # 端点与探测控件也不摆出来。控件照旧建出来（_draft 还要读它们），只是不进布局/不显示。
        self._dev = bool(getattr(cfg, "developer_mode", False))
        # 客户界面里不进表单的控件（三行端点、探测按钮）要留着引用：宿主被 Python 回收时
        # 它们也一起没了，而 _draft / _refresh_urls / _probe_* 照旧要读写这些控件
        self._dev_only_widgets: list[QWidget] = []
        # 模型库的编辑副本：列表里增删改都动这份，点「保存」才写回配置
        self._model_entries: list[dict[str, Any]] = [dict(e) for e in (getattr(cfg, "llm_models", None) or [])]
        self._active_model_name = str(getattr(cfg, "llm_active_model", "") or "")

        root = QVBoxLayout(self)
        root.setContentsMargins(14, 14, 14, 12)
        root.setSpacing(10)

        self.tabs = QTabWidget()
        root.addWidget(self.tabs, 1)
        self.tabs.addTab(self._tab_model(), "模型与执行")
        self.tabs.addTab(self._tab_conn(), "CAD 连接")
        self.tabs.addTab(self._tab_store(), "会话存储")

        row = QHBoxLayout()
        self.lbl_msg = QLabel("")
        self.lbl_msg.setObjectName("SettingsMsg")
        self.lbl_msg.setWordWrap(True)
        self.btn_cancel = QPushButton("取消")
        self.btn_ok = QPushButton("保存")
        self.btn_ok.setObjectName("BtnSend")
        row.addWidget(self.lbl_msg, 1)
        row.addStretch(1)
        row.addWidget(self.btn_cancel)
        row.addWidget(self.btn_ok)
        root.addLayout(row)

        self.btn_cancel.clicked.connect(self.reject)
        self.btn_ok.clicked.connect(self._on_save)
        self._refresh_urls()

    def _section(self, title: str) -> tuple[QGroupBox, QFormLayout]:
        """一个分组框 + 框内的表单：设置项按用途分段，不再是一列到底的流水账。"""

        box = QGroupBox(title)
        box.setObjectName("SettingsSection")
        form = QFormLayout(box)
        form.setContentsMargins(12, 16, 12, 12)
        form.setSpacing(8)
        form.setLabelAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        return box, form

    def _note(self, text: str) -> QLabel:
        """分组或字段下面那行灰字说明。"""

        lbl = QLabel(text)
        lbl.setObjectName("PanelMeta")
        lbl.setWordWrap(True)
        return lbl

    def _page(self, *sections: QWidget) -> QScrollArea:
        """分组框竖排进一个可滚动的页：段数多了不许把窗口撑到屏幕外。"""

        inner = QWidget()
        col = QVBoxLayout(inner)
        col.setContentsMargins(14, 12, 14, 12)
        col.setSpacing(12)
        for box in sections:
            col.addWidget(box)
        col.addStretch(1)
        page = QScrollArea()
        page.setObjectName("SettingsPage")
        page.setFrameShape(QFrame.Shape.NoFrame)
        page.setWidgetResizable(True)
        page.setWidget(inner)
        return page

    def _tab_model(self) -> QWidget:
        """模型与执行页：模型服务 → 上下文预算 → 执行规模 → 协同与时限。"""

        svc_box, svc = self._section("模型服务")
        self.ed_llm_base_url = QLineEdit(self._cfg.llm_base_url)
        self.ed_llm_api_key = QLineEdit(self._cfg.llm_api_key)
        self.ed_llm_api_key.setEchoMode(QLineEdit.EchoMode.Password)
        self.btn_key_toggle = QPushButton("显示")
        self.btn_key_toggle.setCheckable(True)
        key_row = QHBoxLayout()
        key_row.setSpacing(8)
        key_row.addWidget(self.ed_llm_api_key, 1)
        key_row.addWidget(self.btn_key_toggle)
        key_wrap = QWidget()
        key_wrap.setLayout(key_row)
        self.cb_model = QComboBox()
        self.cb_model.setEditable(True)
        self.cb_model.addItem(self._cfg.llm_model)
        self.btn_probe_models = QPushButton("读取模型列表")
        self.lbl_models = QLabel("未读取；直接手输模型 id 也可以")
        self.lbl_models.setObjectName("PanelMeta")
        self.sp_temperature = QDoubleSpinBox()
        self.sp_temperature.setRange(0.0, 2.0)
        self.sp_temperature.setSingleStep(0.1)
        self.sp_temperature.setDecimals(2)
        self.sp_temperature.setValue(self._cfg.llm_temperature)

        model_row = QHBoxLayout()
        model_row.setSpacing(8)
        model_row.addWidget(self.cb_model, 1)
        model_row.addWidget(self.btn_probe_models)
        model_wrap = QWidget()
        model_wrap.setLayout(model_row)

        svc.addRow("服务地址 Base URL", self.ed_llm_base_url)
        svc.addRow("API Key", key_wrap)
        svc.addRow("模型", model_wrap)
        svc.addRow("", self.lbl_models)
        svc.addRow("Temperature", self.sp_temperature)

        # thinking 档位：固定的只有「思考/不思考」；强度各模型认的值不一样，不做下拉，
        # 留一个人工填写的输入框（空=不发）。实测 thinking 是一轮耗时的主因
        # （builder 单步 65–90s，关掉后 0.6–13s），所以放模型配置里给选。
        self.cb_thinking_mode = QComboBox()
        self.cb_thinking_mode.addItem("Auto（跟随模型默认）", "auto")
        self.cb_thinking_mode.addItem("思考（显式开启）", "on")
        self.cb_thinking_mode.addItem("不思考（关闭，最快）", "off")
        want_mode = str(getattr(self._cfg, "llm_thinking_mode", "auto") or "auto")
        idx = self.cb_thinking_mode.findData(want_mode if want_mode in THINKING_MODES else "auto")
        self.cb_thinking_mode.setCurrentIndex(max(idx, 0))

        # 强度框展示整份选项（逗号分隔）：顶层 llm_thinking_effort 只是其中生效的那个
        _cur_opts = [str(o) for o in (getattr(self._cfg, "llm_thinking_effort_options", None) or []) if str(o).strip()]
        _cur_eff = str(getattr(self._cfg, "llm_thinking_effort", "") or "").strip()
        if _cur_eff and _cur_eff not in _cur_opts:
            _cur_opts = [_cur_eff] + _cur_opts
        self.ed_thinking_effort = QLineEdit(",".join(_cur_opts))
        self.ed_thinking_effort.setPlaceholderText("留空 = 不发；可填多个用逗号分隔（如 low,high），首个为默认，其余在对话右下可切")
        self.ed_thinking_effort.setEnabled(self.cb_thinking_mode.currentData() != "off")

        thinking_hint = self._note(
            "本机实测：thinking 是一轮耗时的主因（执行阶段单步开着思考 65–90 秒，关掉后 0.6–13 秒）。\n"
            "「不思考」走网关实测唯一认的 thinking.type=disabled；服务不认这些参数时不会报错，只是照旧。\n"
            "思考强度各模型认的值不一样（low/medium/high 或别的写法），所以不预设选项，人工填什么就发什么；\n"
            "强度实测只能降约三成，介于思考与不思考之间；选了「不思考」时强度框停用，不参与发参。\n"
            "关掉思考后模型选工具会更保守（先查状态再动手），复杂图若变笨可切回 Auto 或填个强度。"
        )
        svc.addRow("Thinking Mode", self.cb_thinking_mode)
        svc.addRow("思考强度", self.ed_thinking_effort)
        svc.addRow("", thinking_hint)

        # 上下文预算：0=不限（默认）。它只管"发给模型的这份消息列表少带一点"，
        # 服务端的真实窗口不在这里改，界面不许把它说成设置了窗口。
        ctx_box, ctx = self._section("上下文预算")
        self.sp_context_tokens = QSpinBox()
        self.sp_context_tokens.setRange(0, 2000000)
        self.sp_context_tokens.setSingleStep(1024)
        self.sp_context_tokens.setValue(int(getattr(self._cfg, "llm_context_tokens", 0)))
        ctx_hint = self._note(
            "0 = 不限，也是默认：客户端读不到服务端的真实窗口，不猜、不改。\n"
            "填一个明知小于服务端的值（例如服务端配 8192 就填 6000），每次请求超过它时"
            "整轮丢掉最旧的几轮再发，界面上会出现一条「上下文预算」说明。\n"
            "丢的只是模型看到的消息；会话记录、工具轨迹、图纸落图结果都不受影响。"
        )
        ctx.addRow("上下文预算（token）", self.sp_context_tokens)
        ctx.addRow("", ctx_hint)

        # 执行阶段的两个上限 + 单次取数上限：以前只能手改 config.toml，界面上没有控件
        caps_box, caps = self._section("执行规模上限")
        self.sp_builder_iters = QSpinBox()
        self.sp_builder_iters.setRange(1, 2000)
        self.sp_builder_iters.setValue(int(getattr(self._cfg, "builder_max_iters", 120)))
        self.sp_builder_calls = QSpinBox()
        self.sp_builder_calls.setRange(1, 4000)
        self.sp_builder_calls.setValue(int(getattr(self._cfg, "builder_max_tool_calls", 120)))
        self.sp_read_limit = QSpinBox()
        self.sp_read_limit.setRange(0, 10000)
        self.sp_read_limit.setSingleStep(100)
        self.sp_read_limit.setValue(int(getattr(self._cfg, "read_limit_default", 0)))
        caps_hint = self._note(
            "回合数≈一轮能画多少个东西（本地模型基本一轮只发一个工具调用）；一幅路基横断面实测 70 实体 / 81 次调用。\n"
            "技能包自己写了 agent.builder_max_* 时**以包里那份为准**（包作者知道自己要多少步），本轮生效值与来源会写在会话里。\n"
            "单次取数上限：后端已**取数不设限制**——0 = 不补，模型不写条数就一次取全量；"
            "设了正数就是给模型一个分页默认（它自己写了条数仍按它的）。\n"
            "一次取太多会撞两处天花板：CAD 侧的队列超时（实测 500 条 751ms，上万条会报 deadline_expired）"
            "与模型侧的上下文/输出长度；两者都会在会话里说破，不会静默少给。"
        )
        caps.addRow("执行回合上限", self.sp_builder_iters)
        caps.addRow("执行工具调用上限", self.sp_builder_calls)
        caps.addRow("单次取数上限（条）", self.sp_read_limit)
        caps.addRow("", caps_hint)
        # 这一段整页都是内部口径（回合数、CAD 队列超时、deadline_expired）：客户界面整段不显示。
        # 控件仍然建出来并由 _draft 原样带回去，保存不会把已配好的值打回默认
        caps_box.setVisible(self._dev)

        # 协同与时限：命中技能要不要拆三阶段、每阶段最多允许跑多久
        sync_box, sync = self._section("协同模式与超时")
        self.cb_agent_mode = QComboBox()
        self.cb_agent_mode.addItem("随技能自动三阶段（规划/执行/复核）", "phases")
        # 「今天的老行为」是开发侧的对照说法，客户界面上只留功能描述
        self.cb_agent_mode.addItem("单回路（一次对话内直接调工具）" if not self._dev
                                   else "单回路（一次对话内直接调工具，今天的老行为）", "off")
        want_mode = str(self._cfg.agent_mode or "phases")
        idx = self.cb_agent_mode.findData(want_mode)
        self.cb_agent_mode.setCurrentIndex(idx if idx >= 0 else 0)

        def _spin(value: float, *, maximum: float, step: float = 30.0) -> QDoubleSpinBox:
            sp = QDoubleSpinBox()
            sp.setDecimals(0)
            sp.setRange(1.0, maximum)
            sp.setSingleStep(step)
            sp.setSuffix(" 秒")
            sp.setValue(float(value))
            return sp

        self.sp_llm_timeout = _spin(getattr(self._cfg, "llm_timeout_seconds", 300.0), maximum=300.0)
        self.sp_planner_deadline = _spin(getattr(self._cfg, "planner_deadline_seconds", 60.0), maximum=900.0)
        self.sp_builder_deadline = _spin(getattr(self._cfg, "builder_deadline_seconds", 1200.0), maximum=7200.0)
        self.sp_reviewer_deadline = _spin(getattr(self._cfg, "reviewer_deadline_seconds", 60.0), maximum=900.0)
        self.sp_turn_deadline = _spin(getattr(self._cfg, "turn_deadline_seconds", 2400.0), maximum=14400.0)
        time_hint = self._note(
            "读空闲超时问的是「多久没吐出新字」，上限 300 秒（再高就等于没有超时，界面会一直转圈）。\n"
            "阶段墙钟与整轮上限管的是另一种挂：模型每秒挤一个字、永远挤不完，这种读空闲超时抓不到。\n"
            "三阶段最坏是三次模型往返，本机首步实测 3.9–22.5 秒，把整轮上限调小可以先止损。"
        )
        sync.addRow("复杂图协同", self.cb_agent_mode)
        sync.addRow("请求读空闲超时", self.sp_llm_timeout)
        sync.addRow("规划阶段上限", self.sp_planner_deadline)
        sync.addRow("执行阶段上限", self.sp_builder_deadline)
        sync.addRow("复核阶段上限", self.sp_reviewer_deadline)
        sync.addRow("整轮上限", self.sp_turn_deadline)
        sync.addRow("", time_hint)
        # 三阶段/墙钟/读空闲超时同属调参与排障口径：客户界面整段不显示，值仍由 _draft 原样带回
        sync_box.setVisible(self._dev)

        self.btn_probe_models.clicked.connect(lambda: self._probe_start("models"))
        self.btn_key_toggle.toggled.connect(self._on_toggle_key)
        self.ed_llm_base_url.editingFinished.connect(self._refresh_urls)
        self.ed_llm_api_key.editingFinished.connect(self._refresh_urls)
        self.cb_thinking_mode.currentIndexChanged.connect(
            lambda: self.ed_thinking_effort.setEnabled(self.cb_thinking_mode.currentData() != "off")
        )

        # 已存模型：多条模型预设存在这里，对话输入区右下的下拉切换的就是这份列表。
        # 增改都在子窗口（ModelEditDialog）里做，不再借「模型服务」表单当编辑器。
        lib_box, lib = self._section("已存模型（对话右下可切换）")
        self.lst_models = QListWidget()
        self.lst_models.setMaximumHeight(140)
        self.btn_model_add = QPushButton("新增模型…")
        self.btn_model_edit = QPushButton("编辑所选…")
        self.btn_model_delete = QPushButton("删除")
        self.btn_model_use = QPushButton("使用此模型")
        lib_btns = QHBoxLayout()
        lib_btns.setSpacing(8)
        lib_btns.addWidget(self.btn_model_add)
        lib_btns.addWidget(self.btn_model_edit)
        lib_btns.addWidget(self.btn_model_delete)
        lib_btns.addStretch(1)
        lib_btns.addWidget(self.btn_model_use)
        lib_btns_wrap = QWidget()
        lib_btns_wrap.setLayout(lib_btns)
        lib.addRow("模型列表", self.lst_models)
        lib.addRow("", lib_btns_wrap)
        lib.addRow("", self._note(
            "每条都是一套完整预设（服务地址 / Key / 模型 id / 温度 / thinking 档位与强度），新增和编辑都在子窗口里做。\n"
            "「使用此模型」把它的参数填进下面的表单，保存后它就是当前模型；对话右下也能随时切。\n"
            "改了下面「模型服务」的参数并保存时，当前激活那条预设会自动同步更新，对话右下的思考强度选项也跟着变。"
        ))
        self._refresh_model_list()
        self.btn_model_add.clicked.connect(self._add_model)
        self.btn_model_edit.clicked.connect(self._edit_selected_model)
        self.btn_model_delete.clicked.connect(self._delete_selected_model)
        self.btn_model_use.clicked.connect(self._use_selected_model)

        return self._page(lib_box, svc_box, ctx_box, caps_box, sync_box)

    # ---------- 已存模型列表 ----------
    def _refresh_model_list(self, select_name: str = "") -> None:
        """按 self._model_entries 重建列表；激活那条打 ✓。"""

        self.lst_models.blockSignals(True)
        self.lst_models.clear()
        for entry in self._model_entries:
            name = str(entry.get("name") or "")
            mark = "✓ " if name == self._active_model_name else ""
            item = QListWidgetItem(f"{mark}{name}  ·  {entry.get('model') or '（无模型 id）'}")
            item.setData(Qt.ItemDataRole.UserRole, name)
            self.lst_models.addItem(item)
            if name == select_name:
                self.lst_models.setCurrentRow(self.lst_models.count() - 1)
        self.lst_models.blockSignals(False)

    def _selected_model_name(self) -> str:
        """执行_model相关逻辑。"""

        item = self.lst_models.currentItem()
        return str(item.data(Qt.ItemDataRole.UserRole) or "") if item else ""

    def _form_model_values(self) -> dict[str, Any]:
        """把「模型服务」表单当前的六项读成一条预设。"""

        effort_opts = split_effort_options(self.ed_thinking_effort.text())
        return {
            "name": "",
            "base_url": self.ed_llm_base_url.text().strip(),
            "api_key": self.ed_llm_api_key.text().strip(),
            "model": self.cb_model.currentText().strip(),
            "temperature": float(self.sp_temperature.value()),
            "thinking_mode": str(self.cb_thinking_mode.currentData() or "auto"),
            # 预设里存整份选项列表；生效值是首个（对话右下可切到其余）
            "thinking_effort": effort_opts[0] if effort_opts else "",
            "thinking_effort_options": effort_opts,
        }

    def _load_entry_into_form(self, entry: dict[str, Any]) -> None:
        """把一条预设填进「模型服务」表单：选中列表某条时先看一眼它配的是什么。"""

        self.ed_llm_base_url.setText(str(entry.get("base_url") or ""))
        self.ed_llm_api_key.setText(str(entry.get("api_key") or ""))
        self.cb_model.setCurrentText(str(entry.get("model") or ""))
        try:
            self.sp_temperature.setValue(float(entry.get("temperature", 0.2)))
        except (TypeError, ValueError):
            pass
        mode = str(entry.get("thinking_mode") or "auto")
        idx = self.cb_thinking_mode.findData(mode if mode in THINKING_MODES else "auto")
        self.cb_thinking_mode.setCurrentIndex(max(idx, 0))
        # 表单里回填整份选项（逗号分隔）；老预设只有单值时原样显示
        opts = [str(o) for o in (entry.get("thinking_effort_options") or []) if str(o).strip()]
        eff = str(entry.get("thinking_effort") or "").strip()
        if eff and eff not in opts:
            opts = [eff] + opts
        self.ed_thinking_effort.setText(",".join(opts))
        self.ed_thinking_effort.setEnabled(self.cb_thinking_mode.currentData() != "off")

    def _add_model(self) -> None:
        """新增预设：字段在子窗口里填，默认值取「模型服务」当前表单。"""

        dlg = ModelEditDialog(self, None, self._form_model_values())
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        entry = dlg.values()
        if entry is None:
            return
        name = entry["name"]
        if any(str(e.get("name") or "") == name for e in self._model_entries):
            self.lbl_msg.setText(f"已有一条叫「{name}」的模型，换个名字，或选中它点「编辑所选」")
            self.lbl_msg.setStyleSheet("color:#b42318;")
            return
        self._model_entries.append(entry)
        self._refresh_model_list(select_name=name)
        self.lbl_msg.setText(f"已新增模型「{name}」，点「保存」写入配置")
        self.lbl_msg.setStyleSheet("color:#15803d;")

    def _edit_selected_model(self) -> None:
        """编辑所选：整条参数在子窗口里改；改名会跟着换激活名；改的正是激活那条时表单同步刷新。"""

        name = self._selected_model_name()
        idx = next((i for i, e in enumerate(self._model_entries) if str(e.get("name") or "") == name), -1)
        if idx < 0:
            self.lbl_msg.setText("先在列表里选中要编辑的模型")
            self.lbl_msg.setStyleSheet("color:#b42318;")
            return
        dlg = ModelEditDialog(self, self._model_entries[idx], {})
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        new = dlg.values()
        if new is None:
            return
        new_name = new["name"]
        if new_name != name and any(str(e.get("name") or "") == new_name for e in self._model_entries):
            self.lbl_msg.setText(f"已有一条叫「{new_name}」的模型，换个名字")
            self.lbl_msg.setStyleSheet("color:#b42318;")
            return
        self._model_entries[idx] = new
        if self._active_model_name == name:
            self._active_model_name = new_name
            self._load_entry_into_form(new)
        self._refresh_model_list(select_name=new_name)
        self.lbl_msg.setText(f"已修改模型「{new_name}」，点「保存」写入配置")
        self.lbl_msg.setStyleSheet("color:#15803d;")

    def _delete_selected_model(self) -> None:
        """删预设；删的正是当前激活那条时把激活名清掉（顶层标量仍保留，不会把运行配置掏空）。"""

        name = self._selected_model_name()
        if not name:
            self.lbl_msg.setText("先在列表里选中要删除的模型")
            self.lbl_msg.setStyleSheet("color:#b42318;")
            return
        self._model_entries = [e for e in self._model_entries if str(e.get("name") or "") != name]
        if name == self._active_model_name:
            self._active_model_name = ""
        self._refresh_model_list()
        self.lbl_msg.setText(f"已删除模型「{name}」（当前使用的参数不受影响）")
        self.lbl_msg.setStyleSheet("color:#15803d;")

    def _use_selected_model(self) -> None:
        """把所选预设标为当前模型并把参数填进表单；真正生效在点「保存」之后。"""

        name = self._selected_model_name()
        entry = next((e for e in self._model_entries if str(e.get("name") or "") == name), None)
        if entry is None:
            self.lbl_msg.setText("先在列表里选中要使用的模型")
            self.lbl_msg.setStyleSheet("color:#b42318;")
            return
        self._active_model_name = name
        self._load_entry_into_form(entry)
        self._refresh_model_list(select_name=name)
        self.lbl_msg.setText(f"当前模型已选「{name}」，点「保存」后生效")
        self.lbl_msg.setStyleSheet("color:#15803d;")

    def _on_toggle_key(self, shown: bool) -> None:
        """执行_on_toggle_key相关逻辑。"""
        
        self.ed_llm_api_key.setEchoMode(QLineEdit.EchoMode.Normal if shown else QLineEdit.EchoMode.Password)
        self.btn_key_toggle.setText("隐藏" if shown else "显示")

    def _tab_conn(self) -> QWidget:
        """CAD 连接页：后端档位与三个 MCP 端点。"""

        box, form = self._section("MCP 端点" if self._dev else "CAD 连接")
        self.cb_mcp_profile = QComboBox()
        self.cb_mcp_profile.addItem("AutoCAD", "autocad")
        self.cb_mcp_profile.addItem("中望CAD", "zwcad")
        self.cb_mcp_profile.addItem("FreeCAD", "freecad")
        cur = str(self._cfg.mcp_endpoint_profile or "autocad").strip().lower()
        idx = self.cb_mcp_profile.findData(cur)
        self.cb_mcp_profile.setCurrentIndex(max(idx, 0))
        self.ed_mcp_autocad = QLineEdit(self._cfg.mcp_endpoint_autocad_url)
        self.ed_mcp_zwcad = QLineEdit(self._cfg.mcp_endpoint_zwcad_url)
        self.ed_mcp_freecad = QLineEdit(self._cfg.mcp_endpoint_freecad_url)
        self.btn_probe_mcp = QPushButton("测试连接")
        self.lbl_mcp = QLabel("未测试")
        self.lbl_mcp.setObjectName("PanelMeta")

        mcp_row = QHBoxLayout()
        mcp_row.setSpacing(8)
        mcp_row.addWidget(self.btn_probe_mcp)
        mcp_row.addWidget(self.lbl_mcp, 1)
        probe_wrap = QWidget()
        probe_wrap.setLayout(mcp_row)
        if not self._dev:
            self._dev_only_widgets.append(probe_wrap)

        form.addRow("当前后端", self.cb_mcp_profile)
        if self._dev:
            # 原始端点与「测试连接 / 将探测：…」是开发/自检入口；客户只选后端档位。
            # 端点控件照样创建（_draft 与 _refresh_urls 还要读写），只是不进这个表单
            form.addRow("MCP（AutoCAD）", self.ed_mcp_autocad)
            form.addRow("MCP（中望CAD）", self.ed_mcp_zwcad)
            form.addRow("MCP（FreeCAD）", self.ed_mcp_freecad)
            form.addRow("探测", probe_wrap)
            form.addRow("", self._note("三行端点各存各的，切换「当前后端」只改变哪一行生效，不会把另外两行清空。"))
        else:
            form.addRow("", self._note("选「当前后端」就会连到对应的 CAD；连接地址由程序自动配好，不需要手填。"))

        self.btn_probe_mcp.clicked.connect(lambda: self._probe_start("mcp"))
        self.cb_mcp_profile.currentIndexChanged.connect(self._refresh_urls)
        self.ed_mcp_autocad.editingFinished.connect(self._refresh_urls)
        self.ed_mcp_zwcad.editingFinished.connect(self._refresh_urls)
        self.ed_mcp_freecad.editingFinished.connect(self._refresh_urls)
        return self._page(box)

    def _tab_store(self) -> QWidget:
        """会话存储页：只管会话文件放在哪、往回带多少条，模型与执行参数一律不在这页。"""

        box, form = self._section("会话文件")
        path_row = QHBoxLayout()
        path_row.setSpacing(8)
        self.ed_history_path = QLineEdit(self._cfg.chat_history_path)
        self.btn_browse = QPushButton("选择…")
        path_row.addWidget(self.ed_history_path, 1)
        path_row.addWidget(self.btn_browse)
        path_wrap = QWidget()
        path_wrap.setLayout(path_row)

        self.sp_history_max = QSpinBox()
        self.sp_history_max.setRange(0, 10000)
        self.sp_history_max.setValue(int(self._cfg.chat_history_max_messages))

        form.addRow("会话历史文件", path_wrap)
        form.addRow("上下文保留条数", self.sp_history_max)
        form.addRow("", self._note(
            "会话文件放在该历史文件同级的 sessions 目录里，一个会话一份。\n"
            "上下文保留条数管的是「打开这个会话时往回带多少条旧消息」，0 表示不限制条数；"
            "它只影响这里读出来的历史，不动磁盘上已有的记录。"
        ))

        self.btn_browse.clicked.connect(self._browse)
        return self._page(box)

    def _browse(self) -> None:
        """执行_browse相关逻辑。"""
        
        p, _ = QFileDialog.getSaveFileName(self, "选择会话历史文件", self.ed_history_path.text(), "JSONL (*.jsonl)")
        if p:
            self.ed_history_path.setText(p)

    def _refresh_urls(self) -> None:
        """让探测结果始终对着用户当前选中的那个端点说。"""
        
        profile = str(self.cb_mcp_profile.currentData() or "autocad")
        url = resolve_endpoint(
            profile,
            self.ed_mcp_autocad.text().strip(),
            self.ed_mcp_zwcad.text().strip(),
            self.ed_mcp_freecad.text().strip(),
        )
        self.lbl_mcp.setText(f"将探测：{url or '（端点为空）'}")

    def _draft(self) -> AppConfig:
        """执行_draft相关逻辑。"""
        
        profile = str(self.cb_mcp_profile.currentData() or "autocad").strip().lower()
        autocad_url = self.ed_mcp_autocad.text().strip()
        zwcad_url = self.ed_mcp_zwcad.text().strip()
        freecad_url = self.ed_mcp_freecad.text().strip()
        active = resolve_endpoint(profile, autocad_url, zwcad_url, freecad_url)
        # 思考强度：表单里是整份选项；生效值优先保住当前正在用的那个（右下下拉切出来的），
        # 它已被用户从选项里删掉时才回退到首个
        effort_opts = split_effort_options(self.ed_thinking_effort.text())
        cur_effort = str(self._cfg.llm_thinking_effort or "").strip()
        effort = cur_effort if cur_effort in effort_opts else (effort_opts[0] if effort_opts else "")
        # 模型库：用户在「模型服务」里改的参数保存时同步进当前激活那条预设，
        # 两边不一致就是「设置了但右下不跟着变」的根源
        draft_models = [dict(e) for e in self._model_entries]
        if self._active_model_name:
            seed = self._form_model_values()
            seed["name"] = self._active_model_name
            for i, e in enumerate(draft_models):
                if str(e.get("name") or "") == self._active_model_name:
                    merged = dict(e)
                    merged.update(seed)
                    draft_models[i] = merged
                    break
        return AppConfig(
            llm_provider=self._cfg.llm_provider,
            llm_base_url=self.ed_llm_base_url.text().strip(),
            llm_api_key=self.ed_llm_api_key.text().strip(),
            llm_model=self.cb_model.currentText().strip(),
            llm_temperature=float(self.sp_temperature.value()),
            mcp_endpoint_url=active,
            mcp_endpoint_autocad_url=autocad_url,
            mcp_endpoint_zwcad_url=zwcad_url,
            mcp_endpoint_freecad_url=freecad_url,
            mcp_endpoint_profile=profile,
            chat_history_path=self.ed_history_path.text().strip(),
            chat_history_max_messages=int(self.sp_history_max.value()),
            # 这六项必须一起带上：漏任何一项，用户点「保存」就会把协同与时限悄悄打回默认值
            agent_mode=str(self.cb_agent_mode.currentData() or "phases"),
            llm_timeout_seconds=float(self.sp_llm_timeout.value()),
            planner_deadline_seconds=float(self.sp_planner_deadline.value()),
            builder_deadline_seconds=float(self.sp_builder_deadline.value()),
            reviewer_deadline_seconds=float(self.sp_reviewer_deadline.value()),
            turn_deadline_seconds=float(self.sp_turn_deadline.value()),
            llm_context_tokens=int(self.sp_context_tokens.value()),
            # 这两个以前是 getattr(self._cfg, ...)：界面上没控件、点保存就把用户手改的值原样带过去还算好，
            # 现在有了控件，必须读控件，否则改了界面等于没改
            builder_max_iters=int(self.sp_builder_iters.value()),
            builder_max_tool_calls=int(self.sp_builder_calls.value()),
            read_limit_default=int(self.sp_read_limit.value()),
            llm_thinking_mode=str(self.cb_thinking_mode.currentData() or "auto"),
            # 顶层生效值是单值；整份选项另存 llm_thinking_effort_options，右下下拉与发参各取所需
            llm_thinking_effort=effort,
            llm_thinking_effort_options=effort_opts,
            # 模型库与激活名必须一起带上：漏了任何一次保存都会把用户存的模型清掉
            llm_models=draft_models,
            llm_active_model=self._active_model_name,
            # 开发模式界面上没有控件，但保存时必须原样带回去，否则一点保存就把它关掉了
            developer_mode=bool(getattr(self._cfg, "developer_mode", False)),
        )

    def _on_save(self) -> None:
        """执行_on_save相关逻辑。"""
        
        cfg = self._draft()
        bad = []
        for label, value in (("服务地址", cfg.llm_base_url), ("MCP 端点", cfg.mcp_endpoint_url)):
            if not value:
                bad.append(f"{label} 不能为空")
            elif not value.startswith(("http://", "https://")):
                bad.append(f"{label} 必须以 http:// 或 https:// 开头")
        if not cfg.llm_model:
            bad.append("模型 id 不能为空")
        if not cfg.chat_history_path:
            bad.append("会话历史文件路径不能为空")
        if bad:
            self.lbl_msg.setText("；".join(bad))
            self.lbl_msg.setStyleSheet("color:#b42318;")
            return
        self._cfg = cfg
        self.accept()

    def get_config(self) -> AppConfig:
        """获取get_config相关逻辑。"""
        
        return self._draft()

    def _probe_start(self, kind: str) -> None:
        """执行_probe_start相关逻辑。"""
        
        if self._probe and self._probe.isRunning():
            return
        cfg = self._draft()
        if kind == "models" and not cfg.llm_base_url.startswith(("http://", "https://")):
            self.lbl_models.setText("服务地址不合法，先填 http:// 开头的地址")
            return
        if kind == "mcp" and not cfg.mcp_endpoint_url.startswith(("http://", "https://")):
            self.lbl_mcp.setText("MCP 端点不合法")
            return
        self.btn_probe_models.setEnabled(kind != "models")
        self.btn_probe_mcp.setEnabled(kind != "mcp")
        if kind == "models":
            self.lbl_models.setText("正在读取…")
        else:
            self.lbl_mcp.setText("正在探测…")
        self._probe = _ProbeWorker(kind=kind, cfg=cfg)
        self._probe.ok.connect(self._on_probe_ok)
        self._probe.err.connect(self._on_probe_err)
        self._probe.start()

    def _on_probe_ok(self, kind: str, payload: Any) -> None:
        """执行_on_probe_ok相关逻辑。"""
        
        self.btn_probe_models.setEnabled(True)
        self.btn_probe_mcp.setEnabled(True)
        if kind == "models":
            ids = list(payload or [])
            current = self.cb_model.currentText()
            self.cb_model.blockSignals(True)
            self.cb_model.clear()
            self.cb_model.addItems(ids if ids else [current])
            self.cb_model.setCurrentText(current)
            self.cb_model.blockSignals(False)
            self.lbl_models.setText(f"服务上有 {len(ids)} 个模型，可直接在下拉里选")
        else:
            self.lbl_mcp.setText(f"MCP 正常，可见工具 {payload} 个")

    def _on_probe_err(self, kind: str, err: str) -> None:
        """执行_on_probe_err相关逻辑。"""
        
        self.btn_probe_models.setEnabled(True)
        self.btn_probe_mcp.setEnabled(True)
        if kind == "models":
            self.lbl_models.setText(f"读取失败：{err}")
        else:
            self.lbl_mcp.setText(f"连接失败：{err}")
